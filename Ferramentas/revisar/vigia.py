#!/usr/bin/env python3
"""Vigia da revisão: espera a página chamar o Claude e sai, para a sessão que o rodou em segundo plano acordar.

Sai com uma linha JSON quando:
  - aparece um aviso novo em <saída>/_revisao/eventos/ (revisão enviada, editor pedido), que vai para eventos/lidos/;
  - um edits.json do editor tem uma rodada enviada e ainda não lida (o `editor edit inbox` marca como lida);
  - o editor pediu alternativas de um som (alternativas/<clipe>.json ao lado do edits.json, com estado "pedido").
Avisos que chegaram com o vigia parado não se perdem: ele os entrega assim que volta.

Com --slug, só pega os avisos daquelas revisões (o `slug` da URL da página); os de outras revisões ficam na fila para
o vigia da sessão delas, e assim duas sessões com revisão aberta não roubam o aviso uma da outra. Aviso de mais de um
dia sai da fila, seja de quem for: já não espera ninguém. Sem --slug, pega qualquer aviso.

Uso: python3 vigia.py [--saida ~/EDIT_WORK] [--slug SLUG ...] [--edits caminho/edits.json ...] [--horas 8]
"""
import argparse
import glob
import json
import os
import shutil
import time


def rodada_pendente(p):
    try:
        with open(p, encoding="utf-8") as f:
            rodadas = json.load(f).get("rounds", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    return next((r for r in rodadas if r.get("sent") and not r.get("read")), None)


def alternativas_pedidas(p):
    pasta = os.path.join(os.path.dirname(p), "alternativas")
    pedidos = []
    for arq in sorted(glob.glob(os.path.join(pasta, "*.json"))):
        try:
            with open(arq, encoding="utf-8") as f:
                if json.load(f).get("estado") == "pedido":
                    pedidos.append(arq)
        except (OSError, json.JSONDecodeError):
            continue
    return pedidos


def slug_do_aviso(p):
    try:
        with open(p, encoding="utf-8") as f:
            ev = json.load(f)
    except (OSError, ValueError):
        return None  # sumiu (outro vigia levou) ou ainda está sendo gravado: olha de novo na próxima volta
    return ev.get("slug") if isinstance(ev, dict) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=os.environ.get("REVISAO_SAIDA") or "~/EDIT_WORK")
    ap.add_argument("--slug", nargs="+", action="extend", help="só os avisos destas revisões (o slug da URL)")
    ap.add_argument("--edits", nargs="*", default=[], help="edits.json de editores abertos")
    ap.add_argument("--horas", type=float, default=8)
    a = ap.parse_args()
    pasta = os.path.join(os.path.expanduser(a.saida), "_revisao", "eventos")
    lidos = os.path.join(pasta, "lidos")
    fim = time.time() + a.horas * 3600
    while time.time() < fim:
        for arq in sorted(glob.glob(os.path.join(pasta, "*.json"))):
            if a.slug and slug_do_aviso(arq) not in a.slug:
                try:
                    velho = time.time() - os.path.getmtime(arq) > 24 * 3600
                except FileNotFoundError:
                    continue
                if not velho:
                    continue  # aviso de outra revisão: fica para o vigia dela
            os.makedirs(lidos, exist_ok=True)
            destino = os.path.join(lidos, os.path.basename(arq))
            try:
                shutil.move(arq, destino)
            except FileNotFoundError:
                continue  # outro vigia levou antes
            try:
                with open(destino, encoding="utf-8") as f:
                    ev = json.load(f)
            except json.JSONDecodeError:
                continue
            if time.time() - os.path.getmtime(destino) > 24 * 3600:
                continue  # aviso de mais de um dia: já não espera ninguém
            print(json.dumps({**ev, "aviso": destino}, ensure_ascii=False), flush=True)
            return
        for p in a.edits:
            pedidos = alternativas_pedidas(p)
            if pedidos:
                print(json.dumps({"tipo": "alternativas_pedidas", "edits": p, "pedidos": pedidos}, ensure_ascii=False),
                      flush=True)
                return
            r = rodada_pendente(p)
            if r:
                print(json.dumps({"tipo": "editor_enviado", "edits": p, "rodada": r.get("n"), "enviado": r.get("sent")},
                                 ensure_ascii=False), flush=True)
                return
        time.sleep(2)
    print(json.dumps({"tipo": "tempo_esgotado", "horas": a.horas}), flush=True)


if __name__ == "__main__":
    main()
