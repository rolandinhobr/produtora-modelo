#!/usr/bin/env python3
"""Transcrição com o tempo de cada palavra, a base para cortar e revisar fala.

Usa a Ponte (a global do Mac) quando ela está configurada (Whisper no PC, com volta automática para o Mac); senão o
mlx-whisper (Mac Apple Silicon); senão o faster-whisper. Escreve <saída>/<nome>.json (segmentos com as palavras e seus tempos) e
<saída>/<nome>.txt (texto com timecode por frase).

O tempo de cada palavra erra por dezenas a centenas de ms: antes de cortar em cima de uma palavra, confira a energia
do áudio em volta (regra de palavra cortada da Ilha de Edição).

Uso: python3 transcrever.py ARQUIVO --saida PASTA [--idioma pt]
"""
import argparse
import json
import os
import sys


def transcrever(arquivo, idioma):
    ponte = os.path.expanduser("~/.local/share/ponte")
    config = os.environ.get("PONTE_CONFIG") or os.path.expanduser("~/.config/ponte/config.json")
    try:
        with open(config, encoding="utf-8") as f:
            ponte_ok = bool(json.load(f).get("host")) and os.path.isfile(os.path.join(ponte, "ponte_whisper.py"))
    except (OSError, ValueError):
        ponte_ok = False
    if ponte_ok:
        sys.path.insert(0, ponte)
        import ponte_whisper
        return "ponte", ponte_whisper.transcribe(arquivo, word_timestamps=True, language=idioma)
    try:
        import mlx_whisper
        return "mlx-whisper", mlx_whisper.transcribe(arquivo, path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                                                     word_timestamps=True, language=idioma)
    except ImportError:
        pass
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise SystemExit("transcrever: nenhum Whisper instalado. Rode Ferramentas/caixa/verificar.sh --instalar")
    modelo = WhisperModel("large-v3-turbo", device="auto", compute_type="auto")
    segs, _ = modelo.transcribe(arquivo, word_timestamps=True, language=idioma)
    return "faster-whisper", {"segments": [
        {"start": s.start, "end": s.end, "text": s.text,
         "words": [{"word": w.word, "start": w.start, "end": w.end, "probability": w.probability} for w in s.words]}
        for s in segs]}


def tc(t):
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arquivo")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--idioma", default="pt")
    a = ap.parse_args()
    arquivo = os.path.abspath(os.path.expanduser(a.arquivo))
    os.makedirs(a.saida, exist_ok=True)
    via, r = transcrever(arquivo, a.idioma)
    segs = [{"start": round(s["start"], 3), "end": round(s["end"], 3), "text": s["text"].strip(),
             "words": [{"word": w["word"].strip(), "start": round(w["start"], 3), "end": round(w["end"], 3)}
                       for w in s.get("words") or []]} for s in r["segments"]]
    nome = os.path.splitext(os.path.basename(arquivo))[0]
    with open(os.path.join(a.saida, f"{nome}.json"), "w", encoding="utf-8") as f:
        json.dump({"arquivo": arquivo, "via": via, "idioma": a.idioma, "segments": segs}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.saida, f"{nome}.txt"), "w", encoding="utf-8") as f:
        f.write("".join(f"[{tc(s['start'])}–{tc(s['end'])}] {s['text']}\n" for s in segs))
    print(json.dumps({"via": via, "segmentos": len(segs), "palavras": sum(len(s["words"]) for s in segs),
                      "json": os.path.join(a.saida, f"{nome}.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
