#!/usr/bin/env python3
"""Linha do tempo básica do editor a partir de um vídeo pronto (quando o projeto não tem os assets separados).

Corta a imagem nos planos (detecção de cena do ffmpeg) e põe o som do vídeo numa trilha só. O editor mostra e
reproduz o corte, e o dono pode mover, aparar e desligar planos e mexer no volume; as mudanças ficam em edits.json
para o Claude aplicar. Quando o projeto tem os assets (voz, trilha, efeitos, planos renderizados), monte a linha do
tempo a partir deles em vez disto: a skill revisar explica.

Uso: python3 montar_editor.py VIDEO --saida PASTA [--titulo T] [--limiar 0.3]
Escreve PASTA/timeline.json e PASTA/som.wav e imprime o caminho da timeline.
"""
import argparse
import json
import os
import re
import shutil
import subprocess


def ferramenta(nome):
    achado = shutil.which(nome) or next((p for p in (f"/opt/homebrew/bin/{nome}", f"/usr/local/bin/{nome}")
                                         if os.path.exists(p)), None)
    if not achado:
        raise SystemExit(f"montar_editor: {nome} não encontrado (instale o ffmpeg)")
    return achado


def info(video):
    out = subprocess.run([ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=r_frame_rate,width,height:format=duration", "-of", "json", video],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    n, d = (st.get("r_frame_rate") or "30/1").split("/")
    return {"fps": round(float(n) / float(d or 1), 3), "w": st["width"], "h": st["height"],
            "dur": float(j["format"]["duration"])}


def cortes(video, limiar):
    proc = subprocess.run([ferramenta("ffmpeg"), "-hide_banner", "-nostats", "-i", video, "-an",
                           "-vf", f"scale=320:-2,select='gt(scene,{limiar})',showinfo", "-f", "null", "-"],
                          capture_output=True, text=True)
    return sorted({round(float(t), 3) for t in re.findall(r"pts_time:([0-9.]+)", proc.stderr)})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--titulo")
    ap.add_argument("--limiar", type=float, default=0.3, help="sensibilidade da detecção de plano (0–1)")
    a = ap.parse_args()
    video = os.path.abspath(os.path.expanduser(a.video))
    saida = os.path.abspath(os.path.expanduser(a.saida))
    os.makedirs(saida, exist_ok=True)
    i = info(video)

    marcos = [0.0] + [t for t in cortes(video, a.limiar) if 0.4 < t < i["dur"] - 0.4] + [i["dur"]]
    planos = []
    for n, (ini, fim) in enumerate(zip(marcos, marcos[1:]), 1):
        if fim - ini < 0.2:
            continue
        planos.append({"id": f"plano.{n:03d}", "start": round(ini, 3), "end": round(fim, 3), "label": f"Plano {n}",
                       "src": video, "src_from": round(ini, 3)})

    som = os.path.join(saida, "som.wav")
    subprocess.run([ferramenta("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vn",
                    "-ac", "2", "-ar", "48000", som], check=True)
    faixas = [{"id": "picture", "kind": "picture", "clips": planos}]
    if os.path.getsize(som) > 1024:
        faixas.append({"id": "som", "kind": "audio", "label": "Som", "clips": [
            {"id": "som.original", "src": som, "from": 0, "to": round(i["dur"], 3), "at": 0, "gain_db": 0,
             "label": "Som do vídeo"}]})
    faixas.append({"id": "markers", "kind": "markers", "items": []})

    timeline = {"schema": "super-parallax/timeline/1",
                "title": a.titulo or os.path.splitext(os.path.basename(video))[0],
                "fps": i["fps"], "length": round(i["dur"], 3), "frame": [i["w"], i["h"]],
                "proxy": {"video": video}, "tracks": faixas}  # o PLAN.md mostra texto, mas o editor lê {"video": …}
    destino = os.path.join(saida, "timeline.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(timeline, f, ensure_ascii=False, indent=1)
    print(destino)


if __name__ == "__main__":
    main()
