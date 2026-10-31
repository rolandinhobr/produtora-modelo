#!/usr/bin/env python3
"""Teste de regressão: roda o `cortar` em cada caso de casos_exemplo.json e confere se o fade inteiro da ponta
(ponto − x a ponto + x) cabe na janela de som limpo medida à mão.

Uso: rodar_casos.py --audio C5638=... --audio C5639=... --palavras C5638=... --palavras C5639=...
"""
import argparse
import json
import os
import sys

AQUI = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import cortes_fala  # noqa: E402
import sinais  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", action="append", required=True)
    ap.add_argument("--palavras", action="append", required=True)
    ap.add_argument("--casos", default=os.path.join(AQUI, "casos_exemplo.json"))
    a = ap.parse_args()
    au = dict(x.split("=", 1) for x in a.audio)
    pa = dict(x.split("=", 1) for x in a.palavras)
    casos = json.load(open(a.casos, encoding="utf-8"))["casos"]
    clipes = {n: sinais.Clipe(n, au[n], pa[n]) for n in sorted({c["clipe"] for c in casos})}
    falhas = 0
    for caso in casos:
        tr = {k: caso[k] for k in ("clipe", "inicio", "fim") if k in caso}
        for k in ("primeira", "ultima"):
            if k in caso:
                tr[k] = caso[k]
        r = cortes_fala.cortar(clipes, [tr], fps=30000 / 1001)[0]
        p = r[f"ponta_{caso['lado']}"]
        ini, fim = p["ponto"] - p["x"], p["ponto"] + p["x"]
        ok = caso["min"] - 1e-4 <= ini and fim <= caso["max"] + 1e-4
        falhas += not ok
        print(f"{'ok   ' if ok else 'FALHA'} {caso['nome']}: {caso['lado']} {p['ponto']:.3f} (fade {ini:.3f} a "
              f"{fim:.3f}), janela limpa {caso['min']:.3f} a {caso['max']:.3f}, confiança {p['confianca']}")
    print(f"{len(casos) - falhas} de {len(casos)} casos dentro da janela")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
