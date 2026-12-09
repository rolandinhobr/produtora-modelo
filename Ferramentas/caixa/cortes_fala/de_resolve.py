#!/usr/bin/env python3
"""Lista de planos de fala tirada da timeline aberta no DaVinci Resolve, no formato do `ouvido conferir`.

Cada item de uma trilha vira um plano: o arquivo de origem, o tempo de entrada e de saída NO ARQUIVO (em segundos,
contados do começo dele) e onde ele está na timeline. Só lê; não muda nada no projeto.

Dois jeitos de rodar:
  1. pelo conector do Resolve (run_script_unsafe): `exec(open("<este arquivo>").read()); gravar(resolve, "/saida", [1])`
  2. direto, com o Resolve aberto:  de_resolve.py --saida pasta/ [--trilhas 1,2] [--video] [--timeline NOME]

Sai um JSON por trilha (`planos_A1.json`, ou `planos_V1.json` com `--video`: timeline montada só com os clipes de
câmera, com o áudio embutido). Trilha de música, de efeito ou de insert não serve ao ouvido: passe só as de fala.

Limites: a API dá o ponto de origem em QUADROS do clipe, então cada ponta tem a precisão de um quadro (uns 40 ms);
para a medida exata, exporte a trilha de voz e use o `ouvido final`. Clipe com velocidade alterada não casa. Fade e
transição de áudio não aparecem na API (a conferência assume cruzamento curto). Clipe composto ou aninhado não tem
arquivo e é pulado. (O `GetSourceStartTime` devolve o timecode do clipe, não o tempo dentro do arquivo: não serve.)
"""
import json
import os
import sys


def planos(resolve, trilhas=None, timeline=None, tipo="audio"):
    proj = resolve.GetProjectManager().GetCurrentProject()
    tl = proj.GetCurrentTimeline()
    if timeline:
        for i in range(1, proj.GetTimelineCount() + 1):
            t = proj.GetTimelineByIndex(i)
            if t.GetName() == timeline:
                tl = t
                break
        else:
            raise SystemExit(f'timeline "{timeline}" não existe no projeto aberto')
    fps = float(tl.GetSetting("timelineFrameRate"))
    zero = tl.GetStartFrame()
    saida = {}
    for i in range(1, tl.GetTrackCount(tipo) + 1):
        if trilhas and i not in trilhas:
            continue
        itens, pulados = [], 0
        for it in tl.GetItemListInTrack(tipo, i) or []:
            mp = it.GetMediaPoolItem()
            arq = mp.GetClipProperty("File Path") if mp else ""
            try:
                fps_clipe = float(mp.GetClipProperty("FPS")) if mp else 0.0
            except (TypeError, ValueError):
                fps_clipe = 0.0
            if not arq or fps_clipe <= 0:
                pulados += 1
                continue
            itens.append({"n": len(itens) + 1, "clipe": arq, "nome": it.GetName(),
                          "entrada_audio": round(it.GetSourceStartFrame() / fps_clipe, 4),
                          "saida_audio": round((it.GetSourceEndFrame() + 1) / fps_clipe, 4),
                          "em": round((it.GetStart() - zero) / fps, 3), "ate": round((it.GetEnd() - zero) / fps, 3)})
        itens.sort(key=lambda d: d["em"])
        for k, d in enumerate(itens):
            d["n"] = k + 1
        saida[i] = {"timeline": tl.GetName(), "fps": fps, "trilha": i, "sem_arquivo": pulados, "planos": itens}
    return saida


def gravar(resolve, pasta, trilhas=None, timeline=None, tipo="audio"):
    os.makedirs(pasta, exist_ok=True)
    feitos = []
    for i, d in planos(resolve, trilhas, timeline, tipo).items():
        arq = os.path.join(pasta, f"planos_{'A' if tipo == 'audio' else 'V'}{i}.json")
        json.dump(d["planos"], open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        feitos.append((arq, len(d["planos"]), d["sem_arquivo"]))
        print(f'{"A" if tipo == "audio" else "V"}{i}: {len(d["planos"])} planos ({d["sem_arquivo"]} itens sem arquivo) → {arq}')
    return feitos


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--trilhas", help="ex.: 1,2 (padrão: todas)")
    ap.add_argument("--timeline")
    ap.add_argument("--video", action="store_true", help="ler as trilhas de vídeo (clipes de câmera com áudio embutido)")
    a = ap.parse_args()
    for p in ("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/Modules",
              os.path.expandvars(r"%PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\Developer\Scripting\Modules")):
        if os.path.isdir(p):
            sys.path.append(p)
    import DaVinciResolveScript as dvr
    r = dvr.scriptapp("Resolve")
    if not r:
        raise SystemExit("o Resolve não respondeu: ele precisa estar aberto, com o script externo ligado")
    gravar(r, a.saida, [int(x) for x in a.trilhas.split(",")] if a.trilhas else None, a.timeline,
           "video" if a.video else "audio")
