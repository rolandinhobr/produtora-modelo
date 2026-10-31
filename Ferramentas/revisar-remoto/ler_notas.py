#!/usr/bin/env python3
"""Lê as notas da revisão remota (coleção `rev` do artefato) e escreve o resumo e os stills com o desenho.

Entrada: a pasta que o ArtifactData `list` com `out_dir` cria (um <id>.json por pessoa), ou um JSON único com a
coleção. Cada documento é uma pessoa: {comentarios: [...], decisoes: {versão: {d, em}}}. Os nomes vêm de
--nomes, um JSON {id: nome} montado com o ArtifactData `profiles`; sem ele, as pessoas viram Pessoa A, B...

Uso: python3 ler_notas.py NOTAS(.json|pasta) --versao v01 --saida PASTA [--video ORIGINAL] [--nomes NOMES.json]
Escreve PASTA/notas_<versão>.md e, com --video, PASTA/stills_<versão>/<id>.jpg (quadro com o desenho por cima).
"""
import argparse
import json
import os
import shutil
import subprocess


def documentos(bruto):
    if isinstance(bruto, dict):
        for chave in ("docs", "documents", "items", "results"):
            if isinstance(bruto.get(chave), list):
                bruto = bruto[chave]
                break
        else:
            return [(k, v) for k, v in bruto.items() if isinstance(v, dict)]
    out = []
    for d in bruto:
        dados = d.get("data") if isinstance(d.get("data"), dict) else d
        out.append((d.get("id") or d.get("doc_id") or dados.get("id") or "?", dados))
    return out


def fmt(t):
    m = int(t // 60)
    return f"{m:02d}:{t - m * 60:05.2f}"


def still(video, t, desenho, destino):
    tmp = destino + ".tmp.jpg"
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", video,
                    "-frames:v", "1", "-q:v", "3", tmp], check=True)
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("ler_notas: sem Pillow, o still sai sem o desenho (pip install pillow; não rode com python3 -I)",
              file=__import__("sys").stderr)
        os.replace(tmp, destino)
        return
    im = Image.open(tmp).convert("RGB")
    dr = ImageDraw.Draw(im)
    W, H = im.size
    lw = max(3, round(min(W, H) / 220))
    for tr in desenho or []:
        pts = [(x * W, y * H) for x, y in tr.get("p", [])]
        if len(pts) < 2:
            continue
        cor, f = tr.get("c", "#ff3b30"), tr.get("f")
        (x0, y0), (x1, y1) = pts[0], pts[-1]
        caixa = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
        if f == "caneta":
            dr.line(pts, fill=cor, width=lw, joint="curve")
        elif f == "ret":
            dr.rectangle(caixa, outline=cor, width=lw)
        elif f == "circulo":
            dr.ellipse(caixa, outline=cor, width=lw)
        elif f == "seta":
            import math
            dr.line([pts[0], pts[1]], fill=cor, width=lw)
            ang, L = math.atan2(y1 - y0, x1 - x0), lw * 6
            for da in (-0.45, 0.45):
                dr.line([(x1, y1), (x1 - L * math.cos(ang + da), y1 - L * math.sin(ang + da))], fill=cor, width=lw)
    im.save(destino, quality=88)
    os.remove(tmp)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("notas")
    ap.add_argument("--versao", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--video")
    ap.add_argument("--nomes")
    a = ap.parse_args()
    if os.path.isdir(a.notas):
        docs = []
        for arq in sorted(os.listdir(a.notas)):
            if arq.endswith(".json"):
                with open(os.path.join(a.notas, arq), encoding="utf-8") as f:
                    docs.append((arq[:-5], json.load(f)))
    else:
        with open(a.notas, encoding="utf-8") as f:
            docs = documentos(json.load(f))
    nomes_ids = {}
    if a.nomes:
        with open(a.nomes, encoding="utf-8") as f:
            nomes_ids = json.load(f)
    os.makedirs(a.saida, exist_ok=True)
    rotulo = {pid: nomes_ids.get(pid) or f"Pessoa {chr(65 + n)}" for n, (pid, _) in enumerate(docs)}
    nomes = {"aprovado": "Aprovado", "ajustes": "Com ajustes", "nova": "Nova versão"}

    linhas = [f"# Revisão remota · {a.versao}", ""]
    decs = [(rotulo[pid], (d.get("decisoes") or {}).get(a.versao, {}).get("d")) for pid, d in docs]
    linhas += ["## Decisões", ""] + [f"- {p}: {nomes.get(x, x)}" for p, x in decs if x] + [""]
    notas = sorted(((pid, c) for pid, d in docs for c in d.get("comentarios") or [] if c.get("versao") == a.versao),
                   key=lambda pc: (pc[1].get("t", 0), pc[1].get("criado", 0)))
    linhas += [f"## Notas ({len(notas)})", ""]
    pasta_stills = os.path.join(a.saida, f"stills_{a.versao}")
    for pid, c in notas:
        faixa = fmt(c["t"]) + (f"–{fmt(c['t_fim'])}" if c.get("t_fim") is not None else "")
        extra = ""
        if a.video:
            os.makedirs(pasta_stills, exist_ok=True)
            arq = os.path.join(pasta_stills, f"{c['id']}.jpg")
            still(a.video, c["t"], c.get("desenho"), arq)
            extra = f" · still: `{os.path.relpath(arq, a.saida)}`"
        des = f" · desenho: {', '.join(t.get('f', '?') for t in c.get('desenho') or [])}" if c.get("desenho") else ""
        linhas.append(f"- **{faixa}** (q{c.get('q')}) · {rotulo[pid]}{des}{extra}\n  {c.get('texto', '').strip()}")
    destino = os.path.join(a.saida, f"notas_{a.versao}.md")
    with open(destino, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\n")
    print(destino)


if __name__ == "__main__":
    main()
