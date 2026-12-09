"""Render dividido entre os PCs da Ponte: cada PC apto renderiza uma faixa de quadros (MOTOR_FAIXA), o
áudio sai uma vez só (MOTOR_SO_AUDIO) e o Mac junta tudo por cópia de stream, conferindo quadros e emendas.

Entra sozinho quando há 2 PCs com a GPU livre, a linha tem MOTOR_DIVIDIR_MIN quadros ou mais (2400) e o encoder é o
mesmo nos dois (veredito do /gpu de cada um). H.264, HEVC e ProRes. MOTOR_DIVIDIR=0 desliga. Se não der
para dividir, o motor segue num PC só (o que o `pc onde render` escolher).

HEVC (medido em 07/12/2026): a RTX 5080 grava sign_data_hiding_enabled_flag=1 no PPS e a 3090 grava 0; VPS e SPS são
iguais. Juntando por concat com cópia, o MP4 fica com o PPS da primeira faixa e a segunda não decodifica. A junção
passa as faixas a Annex B (cada IRAP leva o próprio VPS/SPS/PPS), junta os bytes, remuxa como hev1 (o muxer mantém os
parâmetros dentro do stream) e troca a etiqueta da amostra para hvc1, que é a que a Apple abre. Medido: 288 de 288
quadros idênticos às faixas no ffmpeg e no AVFoundation (VideoToolbox), inclusive com busca no meio da segunda faixa."""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import encode as EN
from comum import AQUI, FERR, MotorErro

PONTE = Path.home() / ".local" / "bin" / "pc"
PY = r"$env:LOCALAPPDATA\Ponte\venvs\motor-gpu\Scripts\python.exe"


def levar_codigo(pasta: Path) -> None:
    """O código do motor viaja dentro da pasta do render. Nunca se espelha a pasta do motor: no PC ela é o mesmo
    caminho do repositório, e a faxina de disco da Ponte a apagava (04/11 e 10/11/2026)."""
    (pasta / "motor").mkdir(exist_ok=True)
    for f in AQUI.glob("*.py"):
        shutil.copy2(f, pasta / "motor" / f.name)
    shutil.copytree(AQUI / "pc", pasta / "motor" / "pc", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))


def _pc(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(PONTE), *args], capture_output=True, text=True, **kw)


def _sonda(nome: str) -> dict | None:
    """O PC está livre, com NAS, com o ambiente do motor? Devolve o veredito do /gpu e o disco livre, ou None."""
    e = None
    for _ in range(3):  # o estado de um PC às vezes não responde de primeira (medido em 07/12 no PresenteBranco)
        try:
            e = json.loads(_pc("onde", "render", "--pc", nome, "--json", timeout=60).stdout)["pc"]
        except (ValueError, KeyError, TypeError):
            pass
        if e:
            break
    if not e or e.get("pausado") or not e.get("nas_ok") or e.get("na_fila") or e.get("reserva_gpu") \
            or (e.get("maquina") or {}).get("davinci", {}).get("rendering") or not _gpu_livre(e):
        return None
    # disco: onde o espelho mora de fato (no PresenteBranco, C:\Users\<USUARIO> é um link para E:\Ponte\espelho)
    q = (f'if (-not (Test-Path "{PY}")) {{ exit 7 }}; '
         '$r = Get-Item "$env:SystemDrive\\Users\\<USUARIO>" -Force -EA SilentlyContinue; '
         '$d = if ($r -and $r.LinkType) { @($r.Target)[0] } else { $env:SystemDrive }; '
         '"DISCO=" + (Get-PSDrive $d.Substring(0,1)).Free; '
         'Get-Content "$env:LOCALAPPDATA\\Ponte\\gpu\\veredito.json" -Raw -EA SilentlyContinue')
    r = _pc("roda", "--pc", nome, "--espera", "--nome", "motor-sonda", "--", q, timeout=120)
    if r.returncode or "DISCO=" not in r.stdout:
        return None
    resto = r.stdout.split("DISCO=", 1)[1]
    disco, _, corpo = resto.partition("\n")
    ver = {}
    if "{" in corpo:
        try:
            ver = json.JSONDecoder().raw_decode(corpo[corpo.index("{"):])[0]
        except ValueError:
            pass
    return {"nome": nome, "disco": int(disco.strip()), "veredito": ver}


def _gpu_livre(e: dict) -> bool:
    """A GPU daquele PC aguenta uma faixa agora? Antes valia "nenhum job rodando", e um job de CPU qualquer (uma
    listagem, uma voz) deixava a 3090 parada o render inteiro. Agora conta a GPU: uso abaixo de
    MOTOR_GPU_USO_MAX (50%) e pelo menos MOTOR_VRAM_MIN_MB livres (6000). A vaga de GPU da Ponte (--gpu) ainda põe a
    faixa na fila se as vagas estiverem cheias."""
    g = (e.get("maquina") or {}).get("gpu") or {}
    if not g:
        return not e.get("rodando")
    livre = (g.get("vram_total_mb") or 0) - (g.get("vram_usada_mb") or 0)
    return (g.get("uso") or 0) < float(os.environ.get("MOTOR_GPU_USO_MAX", "50")) \
        and livre >= float(os.environ.get("MOTOR_VRAM_MIN_MB", "6000"))


def _encoder(P, pl: dict, ver: dict, pedido: str) -> dict:
    """O encoder que aquele PC escolheria, pela mesma regra do motor (encode.escolher com o veredito de lá)."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "veredito.json").write_text(json.dumps(ver))
        antes = os.environ.get("GPU_FERRAMENTAS")
        os.environ["GPU_FERRAMENTAS"] = d
        try:
            return EN.escolher(P.codec, P.W, P.H, pl["fps"], P.bitrate, P.cor_saida, "pc", pedido)[0]
        finally:
            if antes is None:
                os.environ.pop("GPU_FERRAMENTAS")
            else:
                os.environ["GPU_FERRAMENTAS"] = antes


def planejar(P, pl: dict, args) -> list[dict] | None:
    """Quem renderiza que faixa, ou None para seguir sem dividir (dizendo o motivo)."""
    if os.environ.get("MOTOR_DIVIDIR") == "0" or os.environ.get("MOTOR_FAIXA") or os.environ.get("MOTOR_SO_AUDIO"):
        return None
    if P.codec not in ("h264", "hevc", "hevc10", "prores422", "prores422hq", "prores4444"):
        print(f"motor: sem divisão ({P.codec}: a junção entre placas não foi medida nesse codec)", flush=True)
        return None
    total = pl["quadros"]
    if total < int(os.environ.get("MOTOR_DIVIDIR_MIN", "2400")):
        return None
    cad = _pc("pcs", timeout=30).stdout
    nomes = [ln.split()[0] for ln in cad.splitlines() if "capacidades:" in ln]
    with ThreadPoolExecutor(max(1, len(nomes))) as ex:
        aptos = [s for s in ex.map(_sonda, nomes) if s]
    if len(aptos) < 2:
        print(f"motor: sem divisão ({len(aptos)} PC livre e pronto de {len(nomes)})", flush=True)
        return None
    encs = [json.dumps(_encoder(P, pl, s["veredito"], args.encoder), sort_keys=True) for s in aptos]
    if len(set(encs)) > 1:
        print("motor: sem divisão (os PCs usariam encoders diferentes; rode o validador do /gpu no que falta)",
              flush=True)
        return None
    try:
        lote = json.loads(_pc("onde", "render", "--lote", "100", "--json", timeout=60).stdout)["lote"]
    except (ValueError, KeyError):
        lote = {}
    pesos = [max(1, lote.get(s["nome"], 1)) for s in aptos]
    a, soma = 0, 0
    for s, p in zip(aptos, pesos):
        soma += p
        b = total if s is aptos[-1] else round(total * soma / sum(pesos))
        s["faixa"], a = (a, b), b
        # disco: a parte fica duas vezes no PC (blocos e saída), mais o que sobe do Mac e uma folga
        precisa = P.bitrate / 8 * (s["faixa"][1] - s["faixa"][0]) * pl["fps"][1] / pl["fps"][0] * 2.5 + 0.7e9
        if s["disco"] < precisa:
            print(f"motor: sem divisão ({s['nome']} tem {s['disco'] / 1e9:.1f} GB livres; precisa de "
                  f"{precisa / 1e9:.1f})", flush=True)
            return None
    return aptos


def _job(s: dict, pasta: Path, linha: Path, extra: str, amb: dict, gpu: bool, nome: str) -> None:
    env = {"PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "MOTOR_PC_PY": PY, "MOTOR_RENDER_FERRAMENTAS": str(FERR), **amb}
    # MOTOR_PC_PY e o caminho do Python levam $env:, que só expande entre aspas duplas
    cmd = "".join(f'$env:{k}="{v}"; ' for k, v in env.items()) + f'& "{PY}" motor\\motor.py render "{linha.name}" --onde pc{extra}'
    r = subprocess.run([str(PONTE), "roda", "--pc", s["nome"], "--espelho", str(pasta), *(["--gpu"] if gpu else []),
                        "--espera", "--nome", nome, "--", cmd], capture_output=True, text=True)
    if r.returncode:
        raise MotorErro(f"{nome} falhou em {s['nome']}:\n{(r.stdout + r.stderr)[-1500:]}")


def _quadros(arq: Path) -> int:
    r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                        "stream=nb_read_packets", "-of", "csv=p=0", str(arq)], capture_output=True, text=True)
    return int(r.stdout.strip().rstrip(",") or 0)


def _md5(arq: Path, de: float, n: int) -> list[str]:
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{max(0.0, de):.6f}", "-i", str(arq), "-map", "0:v:0",
                        "-frames:v", str(n), "-f", "framemd5", "-"], capture_output=True, text=True)
    if r.returncode or r.stderr.strip():
        raise MotorErro(f"erro ao decodificar a emenda em {arq.name}: {r.stderr[-600:]}")
    return [ln.split(",")[-1].strip() for ln in r.stdout.splitlines() if ln and not ln.startswith("#")]


def _hev1_para_hvc1(arq: Path) -> None:
    """Troca a etiqueta da amostra HEVC de hev1 para hvc1 no stsd (4 bytes no lugar, nada mais muda). O hev1 permite
    os parâmetros dentro do stream, e é assim que o muxer os mantém; o AVFoundation só abre hvc1 (medido: hev1 não
    abre; hvc1 com o PPS de cada faixa em banda decodifica todos os quadros iguais)."""
    trocas = []
    with open(arq, "r+b") as f:
        def caixas(ini: int, fim: int):
            pos = ini
            while pos + 8 <= fim:
                f.seek(pos)
                tam, tipo = struct.unpack(">I4s", f.read(8))
                cab = 8
                if tam == 1:
                    tam, cab = struct.unpack(">Q", f.read(8))[0], 16
                elif tam == 0:
                    tam = fim - pos
                if tam < cab:
                    return
                yield pos, tam, cab, tipo
                pos += tam

        def desce(ini: int, fim: int) -> None:
            for pos, tam, cab, tipo in list(caixas(ini, fim)):
                if tipo in (b"moov", b"trak", b"mdia", b"minf", b"stbl"):
                    desce(pos + cab, pos + tam)
                elif tipo == b"stsd":          # versão/flags (4) e quantidade (4), depois as entradas
                    for p2, _t2, _c2, tipo2 in list(caixas(pos + cab + 8, pos + tam)):
                        if tipo2 == b"hev1":
                            trocas.append(p2 + 4)

        f.seek(0, 2)
        desce(0, f.tell())
        for p in trocas:
            f.seek(p)
            f.write(b"hvc1")
    if len(trocas) != 1:
        raise MotorErro(f"esperava uma amostra hev1 em {arq.name}, achei {len(trocas)}")


def _juntar_hevc(partes: list[Path], som: Path | None, saida: Path, P, pl: dict, tmp: Path) -> None:
    """Junta faixas HEVC de placas diferentes sem recodificar (ver o topo deste arquivo)."""
    es = []
    for i, p in enumerate(partes):
        e = tmp / f"faixa_{i:02d}.hevc"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-i", str(p), "-map", "0:v:0", "-c", "copy",
                            "-bsf:v", "hevc_mp4toannexb", "-f", "hevc", str(e)], capture_output=True, text=True)
        if r.returncode:
            raise MotorErro(f"não deu para passar a faixa {p.name} a Annex B: {r.stderr[-600:]}")
        es.append(e)
    mux = ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "hevc", "-framerate", f"{pl['fps'][0]}/{pl['fps'][1]}",
           "-i", "concat:" + "|".join(str(e) for e in es)]
    if som:
        mux += ["-i", str(som), "-map", "0:v", "-map", "1:a"]
    mux += ["-c", "copy", "-t", f"{P.total:.6f}", "-tag:v", "hev1"]
    if P.cont == "mp4":
        mux += ["-movflags", "+faststart"]
    r = subprocess.run(mux + [str(saida)], capture_output=True, text=True)
    if r.returncode:
        raise MotorErro(f"não deu para juntar as faixas HEVC: {r.stderr[-800:]}")
    _hev1_para_hvc1(saida)
    for e in es:
        e.unlink(missing_ok=True)


def render_dividido(arq_linha: Path, P, pl: dict, args, aptos: list[dict], preparar) -> int:
    ext = ".mov" if P.cont == "mov" else ".mp4"
    base, linha_base = preparar(arq_linha, P)           # a pasta que o motor já monta para o PC
    pastas = []
    try:
        tem_som = bool(P.audio_itens)
        # o áudio vai numa pasta só dele: dois jobs na mesma pasta trariam arquivo pela metade um do outro
        donos = [(s, "img") for s in aptos] + ([(aptos[-1], "som")] if tem_som else [])
        for s, tipo in donos:
            pasta = base.with_name(f"{base.name}-{s['nome']}-{tipo}")
            shutil.rmtree(pasta, ignore_errors=True)   # sobra de uma tentativa que falhou (só links e saída parcial)
            shutil.copytree(base, pasta, copy_function=os.link, dirs_exist_ok=True)
            levar_codigo(pasta)
            d = json.loads(linha_base.read_text().replace(str(base) + "/", str(pasta) + "/"))
            d["entrega"]["arquivo"] = str(pasta / "saida" / f"{tipo}{ext}")
            (pasta / f"{tipo}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
            pastas.append(pasta)
        extra = f" --encoder {args.encoder}" + (f" --partes {args.partes}" if args.partes else "")
        amb = {k: os.environ[k] for k in ("MOTOR_VIGIA",) if os.environ.get(k)}
        print("motor: render dividido: " + ", ".join(f"{s['nome']} {s['faixa'][0]}-{s['faixa'][1]}" for s in aptos), flush=True)
        with ThreadPoolExecutor(len(aptos) + 1) as ex:
            fut = [ex.submit(_job, s, p, p / "img.json", extra, {**amb, "MOTOR_FAIXA": "%d:%d" % s["faixa"]}, True,
                             "motor-render") for s, p in zip(aptos, pastas[:len(aptos)])]
            if tem_som:
                fut.append(ex.submit(_job, aptos[-1], pastas[-1], pastas[-1] / "som.json", extra,
                                     {**amb, "MOTOR_SO_AUDIO": "1"}, False, "motor-audio"))
            for f in fut:
                f.result()
        partes = [p / "saida" / f"img{ext}" for p in pastas[:len(aptos)]]
        for s, arq in zip(aptos, partes):
            quer = s["faixa"][1] - s["faixa"][0]
            if not arq.exists() or _quadros(arq) != quer:
                raise MotorErro(f"a faixa de {s['nome']} não voltou com {quer} quadros: {arq}")
        P.saida.parent.mkdir(parents=True, exist_ok=True)
        junto_arq = P.saida.with_name(P.saida.stem + ".juntando" + P.saida.suffix)
        som = pastas[-1] / "saida" / f"som{ext}" if tem_som else None
        if P.codec in ("hevc", "hevc10"):
            _juntar_hevc(partes, som, junto_arq, P, pl, base)
        else:
            lista = base / "partes.txt"
            lista.write_text("".join(f"file '{p}'\n" for p in partes))
            mux = ["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "concat", "-safe", "0", "-i", str(lista)]
            if som:
                mux += ["-i", str(som), "-map", "0:v", "-map", "1:a"]
            mux += ["-c", "copy", "-t", f"{P.total:.6f}"]
            if P.cont == "mp4":
                mux += ["-movflags", "+faststart"]
            r = subprocess.run(mux + [str(junto_arq)], capture_output=True, text=True)
            if r.returncode:
                raise MotorErro(f"não deu para juntar as faixas: {r.stderr[-800:]}")
        if _quadros(junto_arq) != pl["quadros"]:
            raise MotorErro(f"o vídeo juntado tem {_quadros(junto_arq)} quadros; a linha pede {pl['quadros']}")
        # emenda: os quadros de cada lado, decodificados do arquivo juntado, têm que ser os das faixas
        fps = pl["fps"][0] / pl["fps"][1]
        for i in range(len(partes) - 1):
            corte = aptos[i]["faixa"][1]
            n_ant = corte - aptos[i]["faixa"][0]
            junto = _md5(junto_arq, (corte - 12.5) / fps, 24)
            sep = _md5(partes[i], (n_ant - 12.5) / fps, 12) + _md5(partes[i + 1], 0, 12)
            if len(junto) != 24 or junto != sep:
                raise MotorErro(f"a emenda no quadro {corte} não bate com as faixas ({junto_arq})")
        # o arquivo inteiro decodifica sem erro (no HEVC, foi assim que a junção por cópia falhava)
        r = subprocess.run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-nostdin", "-i", str(junto_arq), "-map", "0:v:0",
                            "-f", "null", "-"], capture_output=True, text=True)
        if r.returncode or r.stderr.strip():
            raise MotorErro(f"o vídeo juntado tem erro de decodificação: {r.stderr[-800:]}")
        os.replace(junto_arq, P.saida)
        rel = P.saida.with_name(P.saida.stem + ".relatorio.md")
        txt = [f"# Render dividido entre PCs\n\n{pl['quadros']} quadros; emendas conferidas por framemd5.\n"]
        for s, p in zip(aptos, pastas):
            txt.append(f"\n## {s['nome']}: quadros {s['faixa'][0]}-{s['faixa'][1]}\n\n"
                       + (p / "saida" / "img.relatorio.md").read_text())
        rel.write_text("".join(txt))
        print(f"motor: saída em {P.saida}", flush=True)
    except Exception:
        print(f"motor: render dividido falhou; as pastas ficaram em {base.parent} ({base.name}*)", flush=True)
        raise
    # limpeza do que o próprio render criou, como no render de um PC só
    for (s, _), pasta in zip(donos, pastas):
        # pelo agente de cada PC (tira também do registro de espelhos dele); antes o PC extra apagava o caminho na mão
        _pc("espelho", "apaga", str(pasta), "--pc", s["nome"], "--motivo", "render entregue")
    for pasta in [*pastas, base]:
        shutil.rmtree(pasta, ignore_errors=True)   # do lado do Mac são links físicos e as saídas já juntadas
    return 0
