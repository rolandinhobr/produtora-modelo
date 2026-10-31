#!/usr/bin/env python3
"""Coleta barata para a engenharia reversa de um vídeo: tudo o que dá para medir sem gastar olho nem token.

  coletar <link ou arquivo> [--inicio T] [--fim T] [--saida PASTA] [--limiar 0.3] [--sem-previa]
      Baixa (yt-dlp) quando é link, lê os metadados da página, mede o arquivo, acha os cortes, tira um quadro por plano,
      monta folhas de contato, mede paleta, luz e movimento por plano, mede o som e faz a prévia leve e a capa.
      Grava analise.json, metadados.json (link), quadros/, folha_NN.jpg, capa.jpg, previa.mp4 e um esboço de
      ficha.json na pasta de trabalho, e imprime um resumo curto.
  tira <vídeo> --inicio T --fim T [--fps 6] [--colunas 6] [--saida arquivo.jpg]
      Quadros seguidos de um trecho numa imagem só: para ler movimento, transição ou animação sem abrir o vídeo.
  lado <referência> <tentativa> --tempos T1,T2,... [--tempos-b ...] [--saida arquivo.jpg]
      Referência em cima, tentativa embaixo, nos mesmos instantes: para comparar uma rodada de teste.

T aceita 12, 12.5, 01:12 ou 00:01:12.5. Só biblioteca padrão + ffmpeg/ffprobe (+ yt-dlp para link).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
TRABALHO = os.path.join(RAIZ, ".ferramentas", "engenharia-reversa")
MAX_QUADROS = 48
POR_FOLHA = (6, 5)
NICE = ["nice", "-n", "10"]


def tempo(t):
    if t is None or t == "":
        return None
    partes = [float(p) for p in str(t).split(":")]
    s = 0.0
    for p in partes:
        s = s * 60 + p
    return s


def hms(s):
    s = max(0.0, s)
    return f"{int(s // 60):02d}:{s % 60:05.2f}"


def slug(texto, limite=40):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:limite].strip("-") or "referencia"


def roda(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ytdlp():
    local = os.path.join(RAIZ, ".ferramentas", "venv", "bin", "yt-dlp")
    return local if os.path.exists(local) else (shutil.which("yt-dlp") or sys.exit("falta o yt-dlp (Ferramentas/caixa/instalar.sh)"))


def eh_link(x):
    return bool(re.match(r"^https?://", x))


# ---------- coleta

def metadados(link):
    meta = {}
    r = roda([ytdlp(), "-J", "--no-playlist", "--no-warnings", link])
    if r.returncode == 0:
        try:
            j = json.loads(r.stdout)
            meta = {k: j.get(k) for k in ("title", "uploader", "channel", "uploader_url", "description", "tags",
                                          "duration", "upload_date", "webpage_url", "view_count", "like_count",
                                          "chapters", "extractor", "categories")}
        except json.JSONDecodeError:
            pass
    return meta


def baixa(link, pasta, inicio, fim):
    cmd = [ytdlp(), "--no-playlist", "--no-warnings", "-f", "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
           "--merge-output-format", "mp4", "-o", os.path.join(pasta, "original.%(ext)s"), link]
    if inicio is not None or fim is not None:
        cmd[1:1] = ["--download-sections", f"*{inicio or 0}-{fim if fim is not None else 'inf'}", "--force-keyframes-at-cuts"]
    r = roda(cmd)
    arquivos = [a for a in glob.glob(os.path.join(pasta, "original.*")) if not a.endswith((".part", ".ytdl"))]
    if r.returncode != 0 or not arquivos:
        erro = (r.stderr or r.stdout).strip().splitlines()[-3:]
        sys.exit("Não deu para baixar o link. " + " | ".join(erro) +
                 "\nSe for Instagram/TikTok com login, peça o arquivo ao dono (ou o link de outro lugar).")
    return arquivos[0], (inicio is not None or fim is not None)


def sonda(video):
    r = roda(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", video])
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den or 0) else 0
    return {
        "duracao": float(j.get("format", {}).get("duration") or v.get("duration") or 0),
        "largura": v.get("width"), "altura": v.get("height"), "fps": round(fps, 3),
        "codec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"),
        "cor": {k: v.get(k) for k in ("color_primaries", "color_transfer", "color_space") if v.get(k)},
        "audio": {"codec": a.get("codec_name"), "canais": a.get("channels"), "taxa": a.get("sample_rate")} if a else None,
        "bitrate_kbps": round(int(j.get("format", {}).get("bit_rate") or 0) / 1000),
    }


def janela(inicio, fim):
    """Argumentos de entrada para analisar só o trecho (busca rápida antes do -i)."""
    args = []
    if inicio:
        args += ["-ss", str(inicio)]
    if fim is not None:
        args += ["-t", str(fim - (inicio or 0))]
    return args


def cortes(video, inicio, fim, limiar):
    r = roda(NICE + ["ffmpeg", "-hide_banner", "-nostats"] + janela(inicio, fim) +
             ["-i", video, "-an", "-vf", f"scale=320:-2,select='gt(scene,{limiar})',showinfo", "-f", "null", "-"])
    ts = [float(m) + (inicio or 0) for m in re.findall(r"Parsed_showinfo.*?pts_time:([\d.]+)", r.stderr)]
    return sorted(ts)


def movimento(video, inicio, fim):
    """Diferença média entre quadros (YDIF do signalstats) a 10 qps: (tempo, valor)."""
    r = roda(NICE + ["ffmpeg", "-hide_banner", "-nostats"] + janela(inicio, fim) +
             ["-i", video, "-an", "-vf", "fps=10,scale=160:-2,signalstats,metadata=print:key=lavfi.signalstats.YDIF",
              "-f", "null", "-"])
    pontos, t = [], None
    for linha in r.stderr.splitlines():
        m = re.search(r"pts_time:([\d.]+)", linha)
        if m:
            t = float(m.group(1)) + (inicio or 0)
        m = re.search(r"YDIF=([\d.]+)", linha)
        if m and t is not None:
            pontos.append((t, float(m.group(1))))
    return pontos


def quadro(video, t, saida, largura=480):
    roda(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
          "-vf", f"scale={largura}:-2", "-q:v", "4", saida])
    return os.path.exists(saida)


def pixels(img, lado=8):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", img, "-vf", f"scale={lado}:{lado}", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True)
    b = r.stdout
    return [(b[i], b[i + 1], b[i + 2]) for i in range(0, len(b) - 2, 3)]


def hexa(c):
    return "#%02x%02x%02x" % tuple(int(x) for x in c)


def luz(px):
    lum = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in px]
    sat = [(max(p) - min(p)) / max(p) if max(p) else 0 for p in px]
    return {"brilho": round(statistics.mean(lum) / 255, 3), "contraste": round(statistics.pstdev(lum) / 255, 3),
            "saturacao": round(statistics.mean(sat), 3)}


def paleta(px, n=6):
    caixas = {}
    for p in px:
        k = tuple(c >> 5 for c in p)
        caixas.setdefault(k, []).append(p)
    top = sorted(caixas.values(), key=len, reverse=True)[:n]
    total = len(px) or 1
    return [{"cor": hexa([sum(c[i] for c in g) / len(g) for i in range(3)]), "peso": round(len(g) / total, 3)} for g in top]


def som(video, inicio, fim, tem_audio):
    if not tem_audio:
        return None
    r = roda(NICE + ["ffmpeg", "-hide_banner", "-nostats"] + janela(inicio, fim) +
             ["-i", video, "-vn", "-af", "ebur128=framelog=quiet,silencedetect=n=-45dB:d=0.4", "-f", "null", "-"])
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    lra = re.findall(r"LRA:\s+([\d.]+) LU", r.stderr)
    silencios = [float(x) for x in re.findall(r"silence_duration: ([\d.]+)", r.stderr)]
    return {"lufs": float(lufs[-1]) if lufs else None, "lra": float(lra[-1]) if lra else None,
            "silencio_s": round(sum(silencios), 2), "trechos_de_silencio": len(silencios)}


def folhas(pasta):
    imgs = sorted(glob.glob(os.path.join(pasta, "quadros", "*.jpg")))
    col, lin = POR_FOLHA
    saidas = []
    for i in range(0, len(imgs), col * lin):
        lote = imgs[i:i + col * lin]
        lista = os.path.join(pasta, f".folha_{len(saidas) + 1:02d}.txt")
        with open(lista, "w") as f:
            f.writelines(f"file '{p}'\n" for p in lote)
        colunas = min(col, len(lote))
        linhas = -(-len(lote) // colunas)
        saida = os.path.join(pasta, f"folha_{len(saidas) + 1:02d}.jpg")
        roda(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista,
              "-vf", f"scale=320:-2,tile={colunas}x{linhas}:padding=4:margin=4:color=0x202020", "-frames:v", "1",
              "-q:v", "4", saida])
        os.remove(lista)
        if os.path.exists(saida):
            saidas.append({"arquivo": os.path.basename(saida), "planos": [i + 1, i + len(lote)]})
    return saidas


def previa(video, inicio, fim, altura, saida):
    escala = "scale=-2:480" if (altura or 0) > 480 else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    dur = min(120.0, (fim - (inicio or 0)) if fim is not None else 120.0)
    roda(NICE + ["ffmpeg", "-hide_banner", "-v", "error", "-y"] + (["-ss", str(inicio)] if inicio else []) +
         ["-i", video, "-t", f"{dur:.2f}", "-vf", escala, "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", saida])
    return os.path.exists(saida)


def coletar(a):
    inicio, fim = tempo(a.inicio), tempo(a.fim)
    link = a.entrada if eh_link(a.entrada) else None
    if not link and not os.path.isfile(a.entrada):
        sys.exit(f"Arquivo não encontrado: {a.entrada}")
    meta = metadados(link) if link else {}
    # link curto (vt.tiktok.com/ZSg...) não diz nada: o nome vem do título da página
    nome = meta.get("title") or (link.split("?")[0].rstrip("/").split("/")[-1] if link else
                                 os.path.splitext(os.path.basename(a.entrada))[0])
    pasta = a.saida or os.path.join(TRABALHO, dt.date.today().isoformat() + "-" + slug(nome))
    os.makedirs(os.path.join(pasta, "quadros"), exist_ok=True)
    recortado = False
    if link:
        video, recortado = baixa(link, pasta, inicio, fim)
        with open(os.path.join(pasta, "metadados.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
    else:
        video = os.path.abspath(a.entrada)
    # baixado só o trecho: o arquivo já começa no início pedido
    ini, fi = (None, None) if recortado else (inicio, fim)
    info = sonda(video)
    if fi is None:
        fi = info["duracao"]
    ini = ini or 0.0
    dur = fi - ini

    ts = [t for t in cortes(video, ini, fi, a.limiar) if ini + 0.05 < t < fi - 0.05]
    limites = [ini] + ts + [fi]
    planos = [{"n": i + 1, "inicio": round(limites[i], 3), "fim": round(limites[i + 1], 3),
               "dur": round(limites[i + 1] - limites[i], 3)} for i in range(len(limites) - 1)]
    mov = movimento(video, ini, fi)

    escolhidos = planos if len(planos) <= MAX_QUADROS else \
        [planos[round(i * (len(planos) - 1) / (MAX_QUADROS - 1))] for i in range(MAX_QUADROS)]
    todos_px = []
    for p in planos:
        valores = [v for t, v in mov if p["inicio"] <= t < p["fim"]]
        p["movimento"] = round(statistics.mean(valores), 2) if valores else None
    for p in escolhidos:
        meio = (p["inicio"] + p["fim"]) / 2
        nome = f"p{p['n']:03d}_{meio:07.2f}s.jpg".replace(":", "")
        if quadro(video, meio, os.path.join(pasta, "quadros", nome)):
            p["quadro"] = nome
            px = pixels(os.path.join(pasta, "quadros", nome))
            if px:
                todos_px += px
                p.update(luz(px))
                p["cor"] = paleta(px, 1)[0]["cor"]

    longo = max(planos, key=lambda p: p["dur"])
    quadro(video, (longo["inicio"] + longo["fim"]) / 2, os.path.join(pasta, "capa.jpg"), 960)
    tem_previa = False if a.sem_previa else previa(video, ini, fi, info["altura"], os.path.join(pasta, "previa.mp4"))

    durs = [p["dur"] for p in planos]
    movs = [p["movimento"] for p in planos if p.get("movimento") is not None]
    analise = {
        "entrada": link or video, "arquivo": video, "trecho": [round(ini, 3), round(fi, 3)] if (inicio or fim) else None,
        "arquivo_ja_recortado": recortado, "tecnico": info,
        "ritmo": {"planos": len(planos), "cortes_por_minuto": round(len(ts) / dur * 60, 1) if dur else 0,
                  "plano_medio_s": round(statistics.mean(durs), 2), "plano_mediano_s": round(statistics.median(durs), 2),
                  "plano_min_s": round(min(durs), 2), "plano_max_s": round(max(durs), 2),
                  "limiar_de_corte": a.limiar},
        "imagem": {**(luz(todos_px) if todos_px else {}), "paleta": paleta(todos_px) if todos_px else []},
        "movimento": {"medio": round(statistics.mean(movs), 2) if movs else None,
                      "leitura": "YDIF médio a 10 qps em 160 px: perto de 0 = imagem parada; acima de ~8 = movimento forte ou muita textura"},
        "som": som(video, ini, fi, bool(info["audio"])),
        "planos": planos,
        "folhas": folhas(pasta),
        "capa": "capa.jpg", "previa": "previa.mp4" if tem_previa else None,
    }
    with open(os.path.join(pasta, "analise.json"), "w", encoding="utf-8") as f:
        json.dump(analise, f, ensure_ascii=False, indent=1)
    esboco = os.path.join(pasta, "ficha.json")
    if not os.path.exists(esboco):
        with open(esboco, "w", encoding="utf-8") as f:
            json.dump({"titulo": meta.get("title") or os.path.splitext(os.path.basename(video))[0], "tipo": "video",
                       "origem": {"via": "engenharia-reversa", "link": link, "arquivo": None if link else video,
                                  "autor": meta.get("uploader") or meta.get("channel"),
                                  "trecho": f"{hms(inicio or 0)}–{hms(fim)}" if (inicio or fim) else None},
                       "foco": "", "resumo": "", "tags": [], "veredito": None, "faltando": [], "fontes": []},
                      f, ensure_ascii=False, indent=1)

    r = analise["ritmo"]
    t = info
    print(f"pasta: {pasta}")
    if meta:
        print(f"página: {meta.get('title')} · {meta.get('uploader') or meta.get('channel')} · {meta.get('upload_date')}"
              f" · descrição e tags em metadados.json")
    print(f"arquivo: {t['largura']}x{t['altura']} {t['fps']} qps {t['codec']} {t['pix_fmt']} {t['cor'] or ''}"
          f" · {hms(dur)} analisados · áudio {'sim' if t['audio'] else 'não'}")
    print(f"ritmo: {r['planos']} planos · {r['cortes_por_minuto']} cortes/min · plano médio {r['plano_medio_s']} s"
          f" (de {r['plano_min_s']} a {r['plano_max_s']})")
    im = analise["imagem"]
    if im:
        print(f"imagem: brilho {im['brilho']} · contraste {im['contraste']} · saturação {im['saturacao']} · paleta "
              + " ".join(f"{c['cor']}({c['peso']:.0%})" for c in im["paleta"]))
    print(f"movimento médio: {analise['movimento']['medio']}")
    if analise["som"]:
        s = analise["som"]
        print(f"som: {s['lufs']} LUFS · LRA {s['lra']} · {s['silencio_s']} s de silêncio")
    print("folhas: " + ", ".join(f"{f['arquivo']} (planos {f['planos'][0]}–{f['planos'][1]})" for f in analise["folhas"])
          + f"{'' if len(escolhidos) == len(planos) else f' · amostra de {len(escolhidos)} de {len(planos)} planos'}")
    print("detalhe por plano em analise.json")


# ---------- tira e lado

def grade(entradas, saida, colunas, largura=320):
    """entradas: [(vídeo, tempo)] em ordem → uma imagem em grade."""
    tmp = saida + ".tmp"
    os.makedirs(tmp, exist_ok=True)
    feitos = []
    for i, (video, t) in enumerate(entradas):
        p = os.path.join(tmp, f"{i:04d}.jpg")
        if quadro(video, t, p, largura):
            feitos.append(p)
    if not feitos:
        shutil.rmtree(tmp)
        sys.exit("nenhum quadro extraído")
    linhas = -(-len(feitos) // colunas)
    roda(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-framerate", "1", "-i", os.path.join(tmp, "%04d.jpg"),
          "-vf", f"scale={largura}:-2,tile={colunas}x{linhas}:padding=4:margin=4:color=0x202020", "-frames:v", "1",
          "-q:v", "3", saida])
    shutil.rmtree(tmp)
    print(saida)


def tira(a):
    ini, fim = tempo(a.inicio), tempo(a.fim)
    n = max(2, min(60, int((fim - ini) * a.fps)))
    ts = [ini + i * (fim - ini) / (n - 1) for i in range(n)]
    saida = a.saida or os.path.join(os.path.dirname(os.path.abspath(a.video)), f"tira_{ini:.2f}-{fim:.2f}.jpg")
    grade([(a.video, t) for t in ts], saida, a.colunas)
    print("tempos: " + " ".join(hms(t) for t in ts))


def lado(a):
    ta = [tempo(x) for x in a.tempos.split(",")]
    tb = [tempo(x) for x in a.tempos_b.split(",")] if a.tempos_b else ta
    if len(ta) != len(tb):
        sys.exit("--tempos e --tempos-b precisam ter o mesmo tamanho")
    saida = a.saida or os.path.join(os.path.dirname(os.path.abspath(a.tentativa)), "lado_a_lado.jpg")
    grade([(a.referencia, t) for t in ta] + [(a.tentativa, t) for t in tb], saida, len(ta))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("coletar")
    c.add_argument("entrada"); c.add_argument("--inicio"); c.add_argument("--fim"); c.add_argument("--saida")
    c.add_argument("--limiar", type=float, default=0.3); c.add_argument("--sem-previa", action="store_true")
    t = sub.add_parser("tira")
    t.add_argument("video"); t.add_argument("--inicio", required=True); t.add_argument("--fim", required=True)
    t.add_argument("--fps", type=float, default=6); t.add_argument("--colunas", type=int, default=6); t.add_argument("--saida")
    l = sub.add_parser("lado")
    l.add_argument("referencia"); l.add_argument("tentativa"); l.add_argument("--tempos", required=True)
    l.add_argument("--tempos-b"); l.add_argument("--saida")
    a = ap.parse_args()
    {"coletar": coletar, "tira": tira, "lado": lado}[a.cmd](a)


if __name__ == "__main__":
    main()
