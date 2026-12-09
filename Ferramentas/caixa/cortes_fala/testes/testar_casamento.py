#!/usr/bin/env python3
"""Prova do `casar_final`: monta uma voz final a partir de uma lista de planos conhecida (com cruzamento e, se pedido,
ganho, ruído e filtro, como uma voz tratada), manda descobrir as emendas só pelo som e compara com a lista.

  testar_casamento.py --audio C5741=bruto.wav planos.json [--tratar] [--wav saida.wav] [--max 40]
  testar_casamento.py --audio LAPELA=voz.wav linha.json --final render.wav     (render de verdade contra a linha dele)

Passa quando toda emenda verdadeira é achada sem nenhuma letra de diferença entre o ponto achado e o real (a ponta
achada é a borda do som na voz final; a real pode incluir som de sala, que a voz tratada apaga).
"""
import argparse
import json
import os
import sys

import numpy as np

AQUI = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import casar_final  # noqa: E402
import ouvido  # noqa: E402
import sinais  # noqa: E402
from sinais import TAXA  # noqa: E402


def sintetizar(clipes, planos):
    partes, t = [], 0.0
    marcas = []
    for k, p in enumerate(planos):
        c = clipes[p["clipe"]]
        x = c.x[int(p["ent"] * TAXA):int(p["sai"] * TAXA)].copy()
        n = int(min(p["xe"], 0.02) * 2 * TAXA)
        if n > 1 and len(x) > 2 * n:
            r = np.linspace(0, 1, n, dtype=np.float32)
            x[:n] *= np.sin(r * np.pi / 2)
            x[-n:] *= np.cos(r * np.pi / 2)
        marcas.append((t, t + len(x) / TAXA))
        partes.append(x)
        t += len(x) / TAXA
    return np.concatenate(partes), marcas


def tratar(y):
    """Imita uma voz tratada: ganho, passa-altas, compressão leve e um pouco de ruído."""
    from scipy.signal import butter, sosfilt
    y = sosfilt(butter(2, 90, "hp", fs=TAXA, output="sos"), y) * 1.8
    y = np.tanh(y * 2.0) / 2.0
    rng = np.random.default_rng(1)
    return (y + rng.normal(0, 0.0006, len(y))).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", action="append", required=True)
    ap.add_argument("lista")
    ap.add_argument("--tratar", action="store_true")
    ap.add_argument("--wav")
    ap.add_argument("--max", type=int, default=0, help="só os primeiros N planos")
    ap.add_argument("--final", help="em vez de montar a voz, usa este áudio (o render de verdade); a lista é a linha "
                                    "real do render e cada plano traz `em` (onde começa no final)")
    a = ap.parse_args()
    clipes = {n: ouvido.clipe(n, arq) for n, arq in (x.split("=", 1) for x in a.audio)}
    planos = ouvido.normalizar_lista(json.load(open(a.lista, encoding="utf-8")), clipes)
    if a.max:
        planos = planos[:a.max]
    if a.final:
        y = ouvido.clipe("final", a.final).x
        marcas = [(p["em"], p["em"] + p["sai"] - p["ent"]) for p in planos]
    else:
        y, marcas = sintetizar(clipes, planos)
    if a.tratar:
        y = tratar(y)
    if a.wav:
        import soundfile as sf
        sf.write(a.wav, y, TAXA)
    fin = sinais.Clipe.__new__(sinais.Clipe)
    fin.nome, fin.x, fin.dur = "final", y.astype(np.float32), len(y) / TAXA
    fin.b = sinais._bandas(fin.x)
    fin.piso = {k: float(np.percentile(v, 10)) for k, v in fin.b.items()}
    fin.voz = float(np.percentile(fin.b["tot"], 90))
    fin.palavras = []
    achados, info = casar_final.mapear(fin, clipes)
    # emendas verdadeiras (planos contínuos no bruto não contam)
    reais = [(planos[k]["sai"], planos[k + 1]["ent"], marcas[k][1]) for k in range(len(planos) - 1)
             if not (planos[k]["clipe"] == planos[k + 1]["clipe"] and abs(planos[k + 1]["ent"] - planos[k]["sai"]) < 0.03)]
    vistas = [(achados[k]["saida_audio"], achados[k + 1]["entrada_audio"], achados[k]["ate"])
              for k in range(len(achados) - 1)]
    # A ponta achada é a borda do som no final; a real pode incluir sala (que a voz tratada apaga). Vale quando não
    # há nenhuma letra do bruto entre o ponto achado e o real: é o mesmo corte, palavra por palavra.
    letras = {n: [t for ch, t, _ in casar_final.letras(c) if ch != "|"] for n, c in clipes.items()}

    def mesma(nome, a, b):
        lo, hi = min(a, b), max(a, b)
        return hi - lo <= 0.04 or (hi - lo <= 1.5 and not any(lo + 0.02 < t < hi - 0.02 for t in letras[nome]))

    por_real = [(planos[k]["clipe"], planos[k + 1]["clipe"]) for k in range(len(planos) - 1)
                if not (planos[k]["clipe"] == planos[k + 1]["clipe"] and abs(planos[k + 1]["ent"] - planos[k]["sai"]) < 0.03)]
    ok, erros = 0, []
    for (sai, ent, tf), (ca, cb) in zip(reais, por_real):
        perto = [v for v in vistas if abs(v[2] - tf) < 1.6]
        if not perto:
            erros.append(f"emenda em {tf:8.2f} (saída {sai:.3f} → entrada {ent:.3f}): NÃO ACHADA")
            continue
        v = min(perto, key=lambda v: abs(v[0] - sai) + abs(v[1] - ent))
        ds, de = v[0] - sai, v[1] - ent
        if mesma(ca, v[0], sai) and mesma(cb, v[1], ent):
            ok += 1
        else:
            erros.append(f"emenda em {tf:8.2f}: saída {ds * 1000:+.0f} ms, entrada {de * 1000:+.0f} ms (há letra entre o "
                         "ponto achado e o real)")
    falsas = [v for v in vistas if not any(abs(v[2] - r[2]) < 1.6 for r in reais)]
    print(f"\n{len(reais)} emendas reais: {ok} achadas no mesmo ponto (nenhuma letra de diferença), {len(erros)} com problema; "
          f"{len(falsas)} emendas inventadas; cobertura {info['cobertura']:.0%}")
    for e in erros[:30]:
        print("  ", e)
    for v in falsas[:15]:
        print(f"   inventada em {v[2]:8.2f}: saída {v[0]:.3f} → entrada {v[1]:.3f}")
    sys.exit(0 if not erros and not falsas else 1)


if __name__ == "__main__":
    main()
