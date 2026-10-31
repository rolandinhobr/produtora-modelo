#!/usr/bin/env python3
"""Vigia da galeria de referências: espera o dono clicar "Usar no chat" e sai, para a sessão que o rodou em segundo
plano acordar.

Sai com uma linha JSON quando aparece um aviso novo em Referências/.eventos/ (que vai para .eventos/lidos/).
Avisos que chegaram com o vigia parado não se perdem, desde que tenham menos de um dia.

Com --sessao, só acorda com avisos daquela sessão (a galeria aberta com ?sessao=<o mesmo valor>), para duas sessões
com a galeria aberta não acordarem uma à outra.

Uso: python3 vigia.py [--sessao ID] [--horas 8]
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acervo  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=8)
    ap.add_argument("--sessao")
    a = ap.parse_args()
    lidos = os.path.join(acervo.EVENTOS, "lidos")
    fim = time.time() + a.horas * 3600
    while time.time() < fim:
        for arq in sorted(glob.glob(os.path.join(acervo.EVENTOS, "*.json"))):
            velho = time.time() - os.path.getmtime(arq) > 24 * 3600
            if not velho and (acervo.ler_json(arq, {}) or {}).get("sessao") != a.sessao:
                continue  # aviso de outra sessão
            os.makedirs(lidos, exist_ok=True)
            destino = os.path.join(lidos, os.path.basename(arq))
            shutil.move(arq, destino)
            ev = acervo.ler_json(destino)
            if not ev or time.time() - os.path.getmtime(destino) > 24 * 3600:
                continue
            print(json.dumps({**ev, "aviso": destino}, ensure_ascii=False), flush=True)
            return
        time.sleep(2)
    print(json.dumps({"tipo": "tempo_esgotado", "horas": a.horas}), flush=True)


if __name__ == "__main__":
    main()
