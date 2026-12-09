#!/usr/bin/env python3
"""Regressão do ouvido: cada caso tem um ponto recusado (pelo dono ou pelo revisor) e, quase sempre, o ponto que
ficou depois da correção. Passa quando o recusado NÃO sai limpo e o corrigido NÃO sai ERRO.

  rodar_ouvido.py [--audio ROTULO=arquivo ...] [--raiz-nas "\\\\servidor\\NAS ROLANDINHO"] [--so trecho-do-id] [-v]

Os áudios ficam no NAS (fora do Git); os caminhos do Mac estão em casos_ouvido.json ("audios"). Em outra máquina,
--raiz-nas troca o começo "/Volumes/NAS ROLANDINHO". Caso sem áudio ao alcance é pulado.
"""
import argparse
import collections
import json
import os
import sys

AQUI = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import ouvido  # noqa: E402

NAS = "/Volumes/NAS ROLANDINHO"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", action="append", default=[])
    ap.add_argument("--casos", default=os.path.join(AQUI, "casos_ouvido.json"))
    ap.add_argument("--raiz-nas")
    ap.add_argument("--so")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    d = json.load(open(a.casos, encoding="utf-8"))
    arqs = dict(d.get("audios", {}))
    if a.raiz_nas:
        arqs = {k: (os.path.join(a.raiz_nas, *v[len(NAS):].strip("/").split("/")) if v.startswith(NAS) else v)
                for k, v in arqs.items()}
    arqs.update(dict(x.split("=", 1) for x in a.audio))
    pals = dict(d.get("palavras", {}))
    if a.raiz_nas:
        pals = {k: (os.path.join(a.raiz_nas, *v[len(NAS):].strip("/").split("/")) if v.startswith(NAS) else v)
                for k, v in pals.items()}
    pals = {k: v for k, v in pals.items() if os.path.exists(ouvido.achar(v))}
    clipes, ok, falhas, pulados = {}, 0, [], 0
    placar = collections.Counter()
    for c in d["casos"]:
        if a.so and a.so not in c["id"]:
            continue
        arq = ouvido.achar(arqs[c["audio"]]) if c["audio"] in arqs else None
        if not arq or not os.path.exists(arq):
            print(f'pulado {c["id"]}: sem áudio ({arq})')
            pulados += 1
            continue
        chave = (c["audio"], c.get("canal"))
        if chave not in clipes:
            clipes[chave] = ouvido.clipe(c["audio"], arq, pals.get(c["audio"]), canal=c.get("canal"))
        cl = clipes[chave]
        f = ouvido.examinar_saida if c["lado"] == "saida" else ouvido.examinar_entrada
        decl = c.get("ultima") or c.get("primeira")
        pe, se, ce, _ = f(cl, c["errado"], c.get("x", 0.01), decl)
        ve = ouvido.veredito(pe)
        linha = f'{c["id"]:34s} {c["lado"]:7s} {c.get("tipo", ""):9s} errado {c["errado"]:9.3f} → {ve:8s}'
        passou = ve != "limpa"
        placar["recusado:" + ve] += 1
        pc = []
        if c.get("corrigido") is not None:
            pc, sc, cc, _ = f(cl, c["corrigido"], c.get("x_corrigido", 0.01), decl)
            vc = ouvido.veredito(pc)
            placar["corrigido:" + vc] += 1
            linha += f' | corrigido {c["corrigido"]:9.3f} → {vc:8s}'
            passou = passou and vc != "ERRO"
        linha += f' | sugerido {se}'
        if not passou and c.get("limite"):
            print("limite " + linha + f'  ({c["limite"]})')
            placar["limite conhecido"] += 1
            continue
        placar[("bruno" if c.get("origem") == "bruno" else "revisor") + (":pego" if passou else ":escapou")] += 1
        print(("ok    " if passou else "FALHA ") + linha)
        if a.v or not passou:
            for _, g, m in pe:
                print(f"         recusado: [{g}] {m}")
            print(f'         bruto: {ce["antes"]} [{ce["atravessa"]}] {ce["depois"]}')
            for _, g, m in pc:
                print(f"         corrigido: [{g}] {m}")
        ok += passou
        if not passou:
            falhas.append(c["id"])
    print(f"\n{ok} passaram, {len(falhas)} falharam, {pulados} pulados (sem áudio)" + (": " + ", ".join(falhas) if falhas else ""))
    print("placar:", dict(sorted(placar.items())))
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
