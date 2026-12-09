#!/usr/bin/env python3
"""Prepara a revisão remota de um vídeo: a página do artefato e o vídeo em pedaços, prontos para publicar.

O vídeo vira HLS em fMP4 (init.mp4 + seg_NNN.mp4 + video.txt, a playlist com extensão de texto) dentro de
<saída>/<versão>/, porque o artefato só toca mídia publicada junto com ele. A qualidade se ajusta para a versão caber
no artefato (cada versão do artefato guarda no máximo 511 arquivos e 256 MB, somando as versões do vídeo que ficam).
A cópia em qualidade cheia vai para o Google Drive do Mac, e o link entra na página.

Uso: python3 preparar.py VIDEO --saida PASTA --versao v01 --titulo "Projeto · Peça" [--subtitulo S] [--aviso A]
       [--drive "Projeto/peça"] [--sem-drive] [--alvo-mb 110]
Imprime um JSON com os arquivos a publicar, o tamanho e o link do Drive.
"""
import argparse
import glob
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))


def ferramenta(nome):
    achado = shutil.which(nome) or next((p for p in (f"/opt/homebrew/bin/{nome}", f"/usr/local/bin/{nome}")
                                         if os.path.exists(p)), None)
    if not achado:
        raise SystemExit(f"preparar: {nome} não encontrado (instale o ffmpeg)")
    return achado


def info(video):
    out = subprocess.run([ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=r_frame_rate,width,height:stream_side_data=rotation:format=duration",
                          "-of", "json", video], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    n, d = (st.get("r_frame_rate") or "30/1").split("/")
    w, h = st["width"], st["height"]
    if any(abs(int(s.get("rotation", 0))) in (90, 270) for s in st.get("side_data_list", [])):
        w, h = h, w
    return {"fps": round(float(n) / float(d or 1), 3), "w": w, "h": h, "dur": float(j["format"]["duration"])}


def copia_web(video, destino, i):
    """A cópia leve (720p, MP4 com o índice no começo) que a página do site toca do nosso próprio servidor."""
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    kbps = int(max(500, min(1500, 600 * 8 * 1000 / i["dur"] - 128)))  # teto de ~600 MB
    curto = min(720, min(i["w"], i["h"]))
    escala = f"scale={curto}:-2" if i["w"] < i["h"] else f"scale=-2:{curto}"
    codec = ["-c:v", "h264_videotoolbox"] if sys.platform == "darwin" else ["-c:v", "libx264", "-preset", "veryfast"]
    parcial = destino + ".parcial.mp4"
    subprocess.run([ferramenta("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", video,
                    "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"{escala},format=yuv420p", *codec, "-profile:v", "high",
                    "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.5)}k", "-bufsize", f"{kbps * 3}k",
                    "-g", str(round(i["fps"] * 2)), "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                    "-movflags", "+faststart", parcial], check=True)
    os.replace(parcial, destino)
    return destino


def pasta_drive():
    raizes = sorted(glob.glob(os.path.expanduser("~/Library/CloudStorage/GoogleDrive-*/Meu Drive")) +
                    glob.glob(os.path.expanduser("~/Library/CloudStorage/GoogleDrive-*/My Drive")))
    return raizes[0] if raizes else None


def id_no_drive(arquivo, espera=180):
    """O Google Drive do Mac grava o id do arquivo num atributo estendido assim que o registra."""
    fim = time.time() + espera
    while time.time() < fim:
        r = subprocess.run(["xattr", "-p", "com.google.drivefs.item-id#S", arquivo], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
        time.sleep(3)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--saida", required=True, help="pasta do artefato (a página fica em <saída>/index.html)")
    ap.add_argument("--versao", required=True)
    ap.add_argument("--titulo", required=True)
    ap.add_argument("--subtitulo", default="")
    ap.add_argument("--aviso", default="", help="o que mudou nesta versão, para quem revisa")
    ap.add_argument("--drive", help="subpasta em 'Meu Drive/Revisões remotas/' (padrão: o título)")
    ap.add_argument("--sem-drive", action="store_true")
    ap.add_argument("--alvo-mb", type=float, default=110, help="tamanho máximo desta versão do vídeo no artefato")
    a = ap.parse_args()

    video = os.path.abspath(os.path.expanduser(a.video))
    saida = os.path.abspath(os.path.expanduser(a.saida))
    versao = re.sub(r"[^A-Za-z0-9_.-]+", "_", a.versao)
    pasta = os.path.join(saida, versao)
    if os.path.exists(pasta):
        shutil.rmtree(pasta)
    os.makedirs(pasta)
    i = info(video)

    # 1. cópia cheia no Drive primeiro: o Drive registra o arquivo enquanto o vídeo é cortado
    copia, drive_url = None, ""
    if not a.sem_drive:
        raiz = pasta_drive()
        if raiz:
            sub = re.sub(r'[\\:*?"<>|]+', "-", a.drive or a.titulo)
            destino = os.path.join(raiz, "Revisões remotas", sub)
            os.makedirs(destino, exist_ok=True)
            copia = os.path.join(destino, f"{versao} · {os.path.basename(video)}")
            shutil.copy2(video, copia)
        else:
            print("preparar: Google Drive do Mac não encontrado; sem cópia cheia", file=sys.stderr)

    # 2. qualidade pelo orçamento: cabe em alvo-mb e em ~230 pedaços
    # vídeo longo (episódio de 1h30) não cabia com o piso de 600 kbps: o artefato aceita 256 MB por versão (EP08, 04/11)
    audio_k = 128 if a.alvo_mb * 8 * 1000 / i["dur"] >= 900 else 64
    kbps = max(220, min(4500, a.alvo_mb * 8 * 1000 / i["dur"] - audio_k))
    curto = 1080 if kbps >= 3000 else 720 if kbps >= 1200 else 540 if kbps >= 550 else 360
    curto = min(curto, min(i["w"], i["h"]))
    escala = f"scale={curto}:-2" if i["w"] < i["h"] else f"scale=-2:{curto}"
    seg = max(2, math.ceil(i["dur"] / 230))
    if sys.platform == "darwin":
        codec = ["-c:v", "h264_videotoolbox", "-b:v", f"{int(kbps)}k", "-maxrate", f"{int(kbps * 1.4)}k"]
    else:
        codec = ["-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{int(kbps)}k",
                 "-maxrate", f"{int(kbps * 1.4)}k", "-bufsize", f"{int(kbps * 2)}k"]
    cmd = [ferramenta("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", video,
           "-vf", f"{escala},format=yuv420p", *codec, "-profile:v", "high",
           "-force_key_frames", f"expr:gte(t,n_forced*{seg})",
           "-c:a", "aac", "-b:a", f"{audio_k}k", "-ac", "2",
           "-f", "hls", "-hls_time", str(seg), "-hls_playlist_type", "vod", "-hls_segment_type", "fmp4",
           "-hls_fmp4_init_filename", "init.mp4", "-hls_segment_filename", os.path.join(pasta, "seg_%03d.mp4"),
           os.path.join(pasta, "video.m3u8")]
    subprocess.run(cmd, check=True)
    os.replace(os.path.join(pasta, "video.m3u8"), os.path.join(pasta, "video.txt"))

    web = copia_web(video, os.path.join(saida, "web", f"video_{versao}.mp4"), i)

    # 3. link do Drive
    if copia:
        item = id_no_drive(copia)
        if item:
            drive_url = f"https://drive.google.com/file/d/{item}/view"
        else:
            print("preparar: o Drive ainda não registrou a cópia; publique sem link e acrescente depois",
                  file=sys.stderr)

    # 4. página
    config = {"titulo": a.titulo, "subtitulo": a.subtitulo, "versao": versao, "aviso": a.aviso, "drive": drive_url,
              "fps": i["fps"], "largura": i["w"], "altura": i["h"]}
    with open(os.path.join(AQUI, "pagina.html"), encoding="utf-8") as f:
        pagina = f.read()
    pagina = pagina.replace("{{TITULO}}", html.escape(a.titulo)).replace(
        "{{CONFIG}}", json.dumps(config, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(saida, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)

    arquivos = sorted(os.path.relpath(p, saida) for p in glob.glob(os.path.join(pasta, "*")))
    mb = sum(os.path.getsize(os.path.join(saida, p)) for p in arquivos) / 1e6
    outras = sorted(d for d in os.listdir(saida) if os.path.isdir(os.path.join(saida, d)) and d != versao)
    print(json.dumps({"pagina": os.path.join(saida, "index.html"), "versao": versao, "arquivos": arquivos,
                      "n_arquivos": len(arquivos), "mb": round(mb, 1), "qualidade": f"{curto}p {int(kbps)} kbps",
                      "pedaco_s": seg, "copia_web": web, "drive": drive_url, "copia_drive": copia, "outras_versoes": outras},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
