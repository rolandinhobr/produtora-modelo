"""Motor de render da Produtora Rolandinho: linha do tempo -> arquivo final, pela GPU, numa passada.

  motor avaliar <arquivo>...            relatório de cada bruto (o que leu, o que deduziu, por onde vai ler)
  motor plano <linha.json>              resolve a linha sem renderizar: relatório e decisões pendentes
  motor render <linha.json> [--onde auto|mac|pc] [--encoder auto|gpu|cpu] [--partes N]

O motor não toma decisão estética: sem pedido, imagem e som saem como vieram, só convertidos para o formato de
entrega. Conversões que mudam o resultado de forma visível sem decisão na linha param o motor (código 3) com a lista
do que decidir. Erro de linha ou de bruto: código 2. Formato da linha: FORMATO.md.

Mac: mac/motor.swift (AVFoundation + Metal + VideoToolbox), compilado em .ferramentas/motor-render/build/.
PC: pc/motor_pc.py (NVDEC + CUDA + NVENC), no Python motor-gpu da Ponte; do Mac, vai inteiro pelo espelho da Ponte.
Encoder: o veredito do /gpu por perfil (encode.py); sem veredito, CPU com aviso.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bruto import Bruto, chave_arquivo                          # noqa: E402
from comum import AQUI, CACHE, DRIVE_MAC, DRIVE_PC, FERR, RAIZ, DecisaoPendente, MotorErro, texto_pendencias  # noqa: E402
import encode as EN                                             # noqa: E402
import linha as LN                                              # noqa: E402

PONTE = Path.home() / ".local" / "bin" / "pc"


def encurtar(cmd: list[str], pasta: Path) -> tuple[list[str], dict]:
    """O comando de ffmpeg dentro do limite do Windows (32 767 caracteres; a mixagem tem uma entrada por item de áudio,
    cada uma com o caminho inteiro): o grafo vai por arquivo e cada entrada vira um atalho de nome curto na pasta de
    trabalho, que passa a ser o diretório atual. No Mac (sem esse limite) o comando fica como está."""
    if sys.platform != "win32" or len(subprocess.list2cmdline(cmd)) < 30000:
        return cmd, {}
    pasta.mkdir(parents=True, exist_ok=True)
    out, nomes, i = [], {}, 0
    while i < len(cmd):
        if cmd[i] == "-filter_complex":
            (pasta / "grafo.txt").write_text(cmd[i + 1], encoding="utf-8")
            out += ["-/filter_complex", "grafo.txt"]
            i += 2
        elif cmd[i] == "-i":
            src = cmd[i + 1]
            if src not in nomes:
                nome = f"{len(nomes)}{Path(src).suffix}"
                try:
                    os.symlink(src, pasta / nome)
                except OSError:
                    nome = src
                nomes[src] = nome
            out += ["-i", nomes[src]]
            i += 2
        else:
            out.append(cmd[i])
            i += 1
    return out, {"cwd": str(pasta)}


def rodar(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        raise MotorErro(f"falhou: {' '.join(cmd[:6])} ...\n{r.stderr[-2000:]}")
    return r


VIGIA_S = float(os.environ.get("MOTOR_VIGIA", "300"))   # segundos sem a parte crescer = travada


BLOCO = int(os.environ.get("MOTOR_BLOCO", "2400"))   # quadros por bloco dentro de cada parte


def rodar_parte(cmd: list[str], saida: Path, tentativas: int = 4) -> str:
    """Roda a parte em blocos de BLOCO quadros, cada um num arquivo, e junta no fim. Se um bloco falha (leitura do
    NAS que some por um instante, 04/12/2026) ou trava, refaz só aquele bloco, com espera, até `tentativas` vezes;
    os blocos prontos ficam. Sem copiar mídia para o disco local."""
    i_de, i_ate, i_sai = cmd.index("--de") + 1, cmd.index("--ate") + 1, cmd.index("--saida") + 1
    a, b = int(cmd[i_de]), int(cmd[i_ate])
    cortes = list(range(a, b, BLOCO)) + [b]
    blocos = list(zip(cortes[:-1], cortes[1:]))
    if len(blocos) <= 1:
        return _rodar_com_retentativa(cmd, saida, tentativas)
    logs, arqs = [], []
    for j, (x, y) in enumerate(blocos):
        arq = saida.with_name(f"{saida.stem}_b{j:03d}{saida.suffix}")
        c = list(cmd); c[i_de], c[i_ate], c[i_sai] = str(x), str(y), str(arq)
        logs.append(_rodar_com_retentativa(c, arq, tentativas))
        arqs.append(arq)
    lista = saida.with_name(f"{saida.stem}_blocos.txt")
    lista.write_text("".join(f"file '{p.name}'\n" for p in arqs))
    rodar(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
           str(saida)])
    for p in arqs:
        p.unlink(missing_ok=True)   # intermediário do próprio render, já dentro da parte juntada
    return "\n".join(logs)


def _rodar_com_retentativa(cmd: list[str], saida: Path, tentativas: int) -> str:
    for t in range(tentativas):
        try:
            return _rodar_parte(cmd, saida)
        except (ParteTravada, MotorErro) as e:
            if t + 1 == tentativas:
                raise MotorErro(str(e))
            espera = 5 * (t + 1)
            print(f"motor: {saida.name} falhou ({str(e).splitlines()[0][:120]}); refazendo só este trecho em "
                  f"{espera} s ({t + 2}/{tentativas})", flush=True)
            time.sleep(espera)
    raise AssertionError


class ParteTravada(Exception):
    pass


def _rodar_parte(cmd: list[str], saida: Path) -> str:
    """Roda uma parte da imagem com vigia: se o arquivo da parte não cresce por VIGIA_S segundos, mata o grupo de
    processos (o motor e os ffmpeg filhos) e falha com erro, em vez de esperar para sempre. Saídas vão para arquivo,
    não para pipe."""
    log = saida.with_suffix(".log")
    with open(log, "w") as lg:
        p = subprocess.Popen(cmd, stdout=lg, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        tam, visto = -1, time.time()
        while p.poll() is None:
            time.sleep(5)
            # no PC (NVENC) a imagem cresce no .h264/.hevc ao lado e o .mp4 só nasce no fim
            vivos = (saida, saida.with_suffix(".h264"), saida.with_suffix(".hevc"))
            t = sum(f.stat().st_size for f in vivos if f.exists())
            if t != tam:
                tam, visto = t, time.time()
            elif time.time() - visto > VIGIA_S:
                try:
                    os.killpg(p.pid, 9)   # só POSIX; no Windows cai no kill do processo
                except (OSError, AttributeError):
                    p.kill()
                p.wait()
                raise ParteTravada(f"parte travada (sem crescer há {VIGIA_S:.0f} s, {tam} bytes): {saida.name}\n"
                                f"{log.read_text()[-1500:]}")
    txt = log.read_text()
    if p.returncode:
        raise MotorErro(f"falhou: {' '.join(cmd[:6])} ...\n{txt[-2000:]}")
    linhas = [x for x in txt.splitlines() if not x.startswith("[") or " quadros em " in x]
    return "\n".join(linhas).strip()


# ------------------------------------------------------------------ Mac
def motor_mac() -> Path:
    """Compila o motor do Mac quando o fonte muda (swiftc -O; ~30 s na primeira vez)."""
    fonte = AQUI / "mac" / "motor.swift"
    exe = FERR / "build" / "motor-mac"
    marca = hashlib.sha1(fonte.read_bytes()).hexdigest()[:12]
    selo = exe.with_suffix(".selo")
    if exe.exists() and selo.exists() and selo.read_text() == marca:
        return exe
    exe.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["swiftc", "-O", "-o", str(exe), str(fonte)], capture_output=True, text=True)
    if r.returncode:
        raise MotorErro("o motor do Mac não compilou:\n" + r.stderr[-3000:])
    selo.write_text(marca)
    return exe


def sonda_mac(b: Bruto, fmt: str) -> dict:
    """O AVFoundation abre e decodifica este arquivo no formato pedido? (um quadro; em cache por arquivo)"""
    disco = CACHE / "sonda" / f"{chave_arquivo(b.arq)}_{fmt}.json"
    if disco.exists():
        return json.loads(disco.read_text())
    r = subprocess.run([str(motor_mac()), "--sonda", b.arq, fmt], capture_output=True, text=True, timeout=60)
    d = {"ok": r.returncode == 0, "msg": (r.stdout + r.stderr)[-300:]}
    disco.parent.mkdir(parents=True, exist_ok=True)
    disco.write_text(json.dumps(d))
    return d


# ------------------------------------------------------------------ PC
def python_pc() -> str:
    """O Python do motor no PC: MOTOR_PC_PY, senão o mesmo que roda o motor.py (o venv motor-gpu da Ponte)."""
    return os.environ.get("MOTOR_PC_PY") or sys.executable


PY_PC = r"$env:LOCALAPPDATA\Ponte\venvs\motor-gpu\Scripts\python.exe"   # PyTorch CUDA, PyNvVideoCodec, numpy


def ponte_configurada() -> bool:
    config = Path(os.environ.get("PONTE_CONFIG") or Path.home() / ".config" / "ponte" / "config.json")
    try:
        return PONTE.exists() and bool(json.loads(config.read_text()).get("host"))
    except (OSError, ValueError):
        return False


def pc_mais_livre(entradas: list[str]) -> tuple[str, str]:
    """("mac" ou "pc", nome do PC) pelo `pc onde render`, que pesa folga x velocidade de cada PC cadastrado. Antes o
    motor só perguntava "Mac ou PC" e mandava sempre ao principal (MONOBLOCO), deixando a 3090 parada."""
    r = subprocess.run([str(PONTE), "onde", "render", "--json", *sum((["--entrada", e] for e in entradas[:8]), [])],
                       capture_output=True, text=True)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        return ("pc" if re.match(r"\s*PC\b", r.stdout or "") else "mac"), ""
    return ("pc" if d.get("onde") == "pc" else "mac"), (d.get("pc_nome") or "")


def onde_rodar(pedido: str, entradas: list[str]) -> str:
    if pedido != "auto":
        return pedido
    if sys.platform == "win32":
        return "pc"
    if not ponte_configurada():
        return "mac"
    return pc_mais_livre(entradas)[0]


def drive_no_pc(reais: list[str]) -> set[str]:
    """Quais arquivos do Google Drive o PC já tem iguais (mesmo tamanho) no Drive dele. Arquivo recém-gravado no Mac
    que ainda não subiu (ou subiu pela metade) fica de fora e vai pelo espelho: o render nunca depende da sincronização.
    Pergunta por pasta (uma listagem cada), não por arquivo: o Windows recusa comando longo demais."""
    if not reais:
        return set()
    pastas: dict[str, list[str]] = {}
    for r in reais:
        pastas.setdefault(os.path.dirname(r), []).append(r)
    ids = {str(i): d for i, d in enumerate(sorted(pastas))}
    linhas = []
    for i, d in ids.items():
        pc = (DRIVE_PC + unicodedata.normalize("NFC", d[DRIVE_MAC.match(d + "/").end():])).replace("/", "\\")
        pc = pc.replace(chr(39), chr(39) * 2)
        linhas.append(f"Get-ChildItem -LiteralPath '{pc}' -File -EA SilentlyContinue | % {{ '{i}|' + $_.Length + '|' + $_.Name }}")
    tem: dict[str, int] = {}
    for k in range(0, len(linhas), 25):
        r = subprocess.run([str(PONTE), "roda", "--espera", "--nome", "motor-drive", "--", "; ".join(linhas[k:k + 25])],
                           capture_output=True, text=True, timeout=300)
        for ln in (r.stdout or "").splitlines():
            i, _, resto = ln.strip().partition("|")
            tam, _, nome = resto.partition("|")
            if i in ids and tam.isdigit():
                tem[unicodedata.normalize("NFC", os.path.join(ids[i], nome))] = int(tam)
    return {r for r in reais if tem.get(unicodedata.normalize("NFC", r)) == os.path.getsize(r)}


def preparar_pc(arq_linha: Path, P: LN.Plano) -> tuple[Path, Path]:
    """Monta a pasta que vai ao PC: uma cópia da linha com cada arquivo no caminho que o PC lê. O que está no Google
    Drive o PC lê pelo Drive dele e o que está no NAS, pela rede; o que só existe no disco do Mac entra na pasta como
    link físico (não ocupa espaço) e vai pelo espelho da Ponte, que só manda o que mudou. A saída nasce dentro da
    pasta e volta pelo espelho."""
    pasta = FERR / "pc" / hashlib.sha1(str(P.saida).encode()).hexdigest()[:12]
    (pasta / "arq").mkdir(parents=True, exist_ok=True)
    (pasta / "saida").mkdir(parents=True, exist_ok=True)
    base = arq_linha.parent
    usados: set[str] = set()

    def levar(v: str) -> str:
        q = Path(v).expanduser()
        q = q if q.is_absolute() else base / q
        if not q.is_file():
            return v
        real = os.path.realpath(q)
        if real.startswith("/Volumes/") or real in no_pc:
            return real
        nome = hashlib.sha1(real.encode()).hexdigest()[:8] + "_" + q.name
        alvo = pasta / "arq" / nome
        usados.add(nome)
        if not (alvo.exists() and os.path.samefile(alvo, real)):
            alvo.unlink(missing_ok=True)
            try:
                os.link(real, alvo)
            except OSError:
                shutil.copy2(real, alvo)
        return str(alvo)

    def trocar(x):
        if isinstance(x, dict):
            return {k: trocar(v) for k, v in x.items()}
        if isinstance(x, list):
            return [trocar(v) for v in x]
        return levar(x) if isinstance(x, str) and ("/" in x or "." in x) and len(x) < 1024 else x

    bruto = json.loads(arq_linha.read_text())

    def achar(x, saida: list):
        if isinstance(x, dict):
            [achar(v, saida) for v in x.values()]
        elif isinstance(x, list):
            [achar(v, saida) for v in x]
        elif isinstance(x, str) and ("/" in x or "." in x) and len(x) < 1024:
            q = Path(x).expanduser()
            q = q if q.is_absolute() else base / q
            if q.is_file() and DRIVE_MAC.match(os.path.realpath(q)):
                saida.append(os.path.realpath(q))
        return saida

    entrega = bruto["entrega"].pop("arquivo")
    no_drive = sorted(set(achar(bruto, [])))
    no_pc = drive_no_pc(no_drive)
    if len(no_pc) < len(no_drive):
        print(f"motor: {len(no_drive) - len(no_pc)} arquivo(s) do Drive ainda não estão iguais no PC; vão pelo espelho",
              flush=True)
    d = trocar(bruto)
    d["entrega"]["arquivo"] = str(pasta / "saida" / Path(entrega).name)
    for velho in (pasta / "arq").iterdir():   # arquivo de render antigo que a linha não usa mais
        if velho.name not in usados:
            velho.unlink()
    linha_pc = pasta / "linha.json"
    linha_pc.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    return pasta, linha_pc


def delegar_pc(arq_linha: Path, P: LN.Plano, args) -> int:
    """Roda o motor inteiro no PC pela Ponte, numa vaga de GPU: leva o código do motor e a pasta do PC
    (preparar_pc), roda com o Python motor-gpu da Ponte, traz a saída e o relatório e põe os dois onde a linha pediu.
    Não precisa da produtora instalada no PC."""
    cfg_arq = FERR / "config.json"
    cfg = json.loads(cfg_arq.read_text()) if cfg_arq.exists() else {}
    py = cfg.get("pc_python") or PY_PC
    pasta, linha_pc = preparar_pc(arq_linha, P)
    import divide
    divide.levar_codigo(pasta)
    extra = f" --encoder {args.encoder}" + (f" --partes {args.partes}" if args.partes else "")
    amb = "".join(f'$env:{k}="{os.environ[k]}"; ' for k in ("MOTOR_FAIXA", "MOTOR_SO_AUDIO", "MOTOR_VIGIA") if os.environ.get(k))  # RELATO DO LIVRO (26/11): o vigia de 300 s matava partes longas no PC
    cmd = (f'$env:PYTHONUTF8=1; $env:PYTHONDONTWRITEBYTECODE=1; $env:MOTOR_PC_PY="{py}"; '
           f'$env:MOTOR_RENDER_FERRAMENTAS="{FERR}"; {amb}& "{py}" "{pasta / "motor" / "motor.py"}" render "{linha_pc}" '
           f"--onde pc{extra}")
    # o PC do pc onde render (a 5080 se parada, senão a 3090); MOTOR_PC fixa um ("monobloco", "presentebranco")
    nome_pc = os.environ.get("MOTOR_PC") or pc_mais_livre([b.arq for b in P.brutos.values()])[1] or "monobloco"
    print(f"motor: render no PC {nome_pc} (pasta {pasta})", flush=True)
    r = subprocess.run([str(PONTE), "roda", "--pc", nome_pc, "--espelho", str(pasta), "--gpu", "--espera", "--nome",
                        "motor-render", "--", cmd])
    if r.returncode:
        return r.returncode
    feito = pasta / "saida" / P.saida.name
    if not feito.exists():
        raise MotorErro(f"o PC terminou mas a saída não voltou: {feito}")
    P.saida.parent.mkdir(parents=True, exist_ok=True)
    for f in (pasta / "saida").iterdir():
        shutil.move(str(f), str(P.saida.parent / f.name))
    print(f"motor: saída em {P.saida}", flush=True)
    # a cópia no PC do que foi pelo espelho (o que ainda não estava no Drive) não fica duplicando espaço lá
    subprocess.run([str(PONTE), "espelho", "apaga", str(pasta), "--pc", nome_pc, "--motivo", "render entregue"],
                   capture_output=True, text=True)
    shutil.rmtree(pasta, ignore_errors=True)   # do lado do Mac são só links físicos e a linha
    return 0


# ------------------------------------------------------------------ render
def partes(pl: dict, k: int) -> list[tuple[int, int]]:
    """Corta a linha em k partes de tamanho parecido, sempre no início de um item que cobre o quadro (cada parte só
    decodifica o que mostra); as partes se juntam por cópia de stream."""
    total = pl["quadros"]
    if k <= 1 or total < 300:
        return [(0, total)]
    cortes = sorted({it["n0"] for it in pl["itens"] if it["cobre"]} | {total})
    out, a = [], 0
    for i in range(1, k):
        alvo = total * i / k
        c = min(cortes, key=lambda x: abs(x - alvo))
        if a < c < total:
            out.append((a, c))
            a = c
    out.append((a, total))
    return out


def loudness(P: LN.Plano, wav: Path) -> tuple[Path, list[str]]:
    """Só quando a linha pede: ganho linear até o alvo (integrado EBU R128); limitador só com limitar: true."""
    ld = P.loudness
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", str(wav), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr[r.stderr.rfind("Summary:"):]
    integ = float(re.search(r"I:\s+(-?[\d.]+) LUFS", txt).group(1))
    pico = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", txt).group(1))
    alvo = float(ld["alvo_lufs"])
    ganho = alvo - integ
    teto = float(ld.get("pico_dbtp", -1))
    notas = [f"loudness: {integ:.1f} → {alvo:.1f} LUFS (ganho linear {ganho:+.2f} dB, pedido da linha)"]
    af = [f"volume={ganho:.3f}dB"]
    if pico + ganho > teto:
        if ld.get("limitar"):
            lim = 10 ** (teto / 20)
            af += [f"aresample={P.taxa * 4}", f"alimiter=limit={lim:.5f}:attack=5:release=50:level=disabled",
                   f"aresample={P.taxa}"]
            notas.append(f"limitador a {teto} dBTP (pico iria a {pico + ganho:.1f}; pedido da linha)")
        else:
            notas.append(f"⚠️ o pico vai a {pico + ganho:.1f} dBTP, acima do teto {teto}: peça limitar: true ou aceite")
    sai = wav.with_name("audio_loudness.wav")
    rodar(["ffmpeg", "-v", "error", "-y", "-nostdin", "-i", str(wav), "-af", ",".join(af), "-c:a", "pcm_f32le", str(sai)])
    return sai, notas


def render(arq_linha: Path, args) -> int:
    maquina = "pc" if sys.platform == "win32" else "mac"
    P = LN.Plano(str(arq_linha), maquina, sonda=sonda_mac if maquina == "mac" else None)
    rel = P.saida.with_name(P.saida.stem + ".relatorio.md")
    try:
        pl = P.resolver()
    except DecisaoPendente:
        rel.parent.mkdir(parents=True, exist_ok=True)
        rel.write_text(P.relatorio())
        print(texto_pendencias(P.pend))
        print(f"\nrelatório: {rel}")
        return 3
    onde = onde_rodar(args.onde, [b.arq for b in P.brutos.values()])
    if onde == "pc" and maquina == "mac":
        import divide
        aptos = divide.planejar(P, pl, args)
        if aptos:
            return divide.render_dividido(arq_linha, P, pl, args, aptos, preparar_pc)
        return delegar_pc(arq_linha, P, args)
    enc, nota_enc = EN.escolher(P.codec, P.W, P.H, pl["fps"], P.bitrate, P.cor_saida, maquina, args.encoder)
    pl["saida_enc"] = enc
    P.notas.append(nota_enc)
    t0 = time.time()
    trab = Path(args.trabalho or (CACHE / "trabalho" / hashlib.sha1(str(P.saida).encode()).hexdigest()[:12]))
    if trab.exists():
        shutil.rmtree(trab)
    trab.mkdir(parents=True)
    arq_plano = trab / "plano.json"
    arq_plano.write_text(json.dumps(pl))
    # áudio na CPU enquanto a imagem renderiza
    ex = ThreadPoolExecutor(1)
    wav = trab / "audio.wav"
    cmd_a = P.comando_audio(P.audio_itens, P.total, wav)
    if P.pend:
        rel.write_text(P.relatorio())
        print(texto_pendencias(P.pend))
        return 3
    if cmd_a:
        cmd_a, kw_a = encurtar(cmd_a, trab / "entradas")
    # MOTOR_FAIXA="a:b" renderiza só os quadros [a, b) e sem áudio (render dividido entre máquinas);
    # MOTOR_SO_AUDIO=1 faz só o áudio (com o loudness da linha inteira) num vídeo preto mínimo
    faixa = os.environ.get("MOTOR_FAIXA")
    so_audio = os.environ.get("MOTOR_SO_AUDIO") == "1"
    if faixa:
        cmd_a = None
    f_audio = ex.submit(rodar, cmd_a, **kw_a) if cmd_a else None
    ext = ".mov" if P.cont == "mov" else ".mp4"
    k = args.partes or (3 if maquina == "mac" else 2)
    pedacos = partes(pl, k)
    if faixa:
        fa, fb = (int(x) for x in faixa.split(":"))
        n = max(1, k)
        passo = (fb - fa) / n
        pedacos = [(fa + round(i * passo), fa + round((i + 1) * passo)) for i in range(n)]
    if so_audio:
        pedacos = []
    arqs = [trab / f"parte_{i:02d}{ext}" for i in range(len(pedacos))]
    if maquina == "mac":
        exe = motor_mac()
        cmds = [["nice", "-n", "10", str(exe), str(arq_plano), "--de", str(a), "--ate", str(b), "--saida", str(x)]
                for (a, b), x in zip(pedacos, arqs)]
    else:
        cmds = [[python_pc(), str(AQUI / "pc" / "motor_pc.py"), str(arq_plano), "--de", str(a), "--ate", str(b),
                 "--saida", str(x)] for (a, b), x in zip(pedacos, arqs)]
    logs = []
    if cmds:
        with ThreadPoolExecutor(len(cmds)) as ex2:
            logs = list(ex2.map(lambda cx: rodar_parte(*cx), zip(cmds, arqs)))
    t_img = time.time() - t0
    video = trab / f"imagem{ext}"
    if so_audio:
        rodar(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i", f"color=c=black:s=64x36:r=24000/1001:d={P.total:.6f}",
               "-c:v", "libx264", "-preset", "ultrafast", str(video)])
    elif len(arqs) == 1:
        video = arqs[0]
    else:
        lista = trab / "partes.txt"
        lista.write_text("".join(f"file '{p.name}'\n" for p in arqs))
        rodar(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
               str(video)])
    notas_a = []
    if f_audio:
        f_audio.result()
        if P.loudness:
            wav, notas_a = loudness(P, wav)
    ex.shutdown()
    P.saida.parent.mkdir(parents=True, exist_ok=True)
    mux = ["ffmpeg", "-v", "error", "-y", "-nostdin", "-i", str(video)]
    if f_audio:
        if P.codec_audio == "aac":
            ca = ["-c:a", "aac_at" if maquina == "mac" else "aac", "-b:a", str(P.bitrate_audio)]
        else:
            ca = ["-c:a", "pcm_s24le"]
        mux += ["-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", *ca]
    else:
        mux += ["-map", "0:v", "-c:v", "copy"]
    if P.cont == "mp4":
        mux += ["-movflags", "+faststart"]
    if P.codec in ("hevc", "hevc10"):
        mux += ["-tag:v", "hvc1"]
    if P.codec in ("hevc", "hevc10") and so_audio:
        mux = [x for x in mux if x not in ("-tag:v", "hvc1")]
    rodar(mux + ([] if faixa else ["-t", f"{P.total:.6f}"]) + [str(P.saida)])
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(P.saida)], capture_output=True, text=True)
    nq = r.stdout.strip()
    if nq.isdigit() and int(nq) != pl["quadros"] and not (faixa or so_audio):
        P.avisos.append(f"o vídeo saiu com {nq} quadros; a linha pede {pl['quadros']}")
    P.notas += notas_a
    P.notas.append(f"render em {maquina.upper()}: {pl['quadros']} quadros em {len(pedacos)} parte(s), imagem "
                   f"{t_img:.1f} s, total {time.time() - t0:.1f} s")
    P.notas += [f"motor: {x}" for x in logs if x]
    rel.write_text(P.relatorio())
    if not args.manter:
        shutil.rmtree(trab, ignore_errors=True)
    print(f"{P.saida}\nrelatório: {rel}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="motor", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("avaliar", help="relatório de cada bruto")
    a1.add_argument("arquivos", nargs="+")
    a2 = sub.add_parser("plano", help="resolve a linha sem renderizar")
    a2.add_argument("linha")
    a2.add_argument("--json", help="grava o plano resolvido neste arquivo")
    a3 = sub.add_parser("render", help="renderiza a linha")
    a3.add_argument("linha")
    a3.add_argument("--onde", choices=["auto", "mac", "pc"], default=os.environ.get("MOTOR_ONDE", "auto"))
    a3.add_argument("--partes", type=int, default=0, help="partes em paralelo (padrão: 3 no Mac, 2 no PC)")
    a3.add_argument("--trabalho", help="pasta de trabalho (padrão: .ferramentas/motor-render/cache/trabalho)")
    a3.add_argument("--manter", action="store_true", help="não apaga a pasta de trabalho (plano, partes)")
    a3.add_argument("--encoder", choices=["auto", "gpu", "cpu"], default=os.environ.get("MOTOR_ENCODER", "auto"),
                    help="auto segue o veredito do /gpu por perfil (CPU enquanto não houver)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "avaliar":
            maq = "pc" if sys.platform == "win32" else "mac"
            for arq in a.arquivos:
                b = Bruto(arq)
                if b.v:
                    via, info = b.caminho(maq, [])
                    if via == "hw" and maq == "mac" and not sonda_mac(b, info)["ok"]:
                        via, info = "ff", "o decode por hardware não abriu este arquivo"
                    b.fez.append(f"leitura: {'hardware, formato ' + info if via == 'hw' else 'reserva (ffmpeg): ' + info}")
                print(b.relatorio())
            return 0
        if a.cmd == "plano":
            maq = "pc" if sys.platform == "win32" else "mac"
            P = LN.Plano(a.linha, maq, sonda=sonda_mac if maq == "mac" else None)
            try:
                pl = P.resolver()
            except DecisaoPendente:
                print(P.relatorio())
                return 3
            if a.json:
                Path(a.json).write_text(json.dumps(pl, indent=1))
            print(P.relatorio())
            return 0
        return render(Path(a.linha).expanduser().resolve(), a)
    except MotorErro as e:
        print(f"motor: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
