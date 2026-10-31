#!/usr/bin/env python3
"""Acervo de referências pela linha de comando. A galeria (galeria/server.py) faz o mesmo pela tela.

Uso:
  ref salvar <pasta de trabalho> [--pasta "Motion/Tipografia"]   guarda (ficha.json, receita.md, capa, prévia, quadros)
  ref listar [--pasta P] [--busca termo] [--lixeira]
  ref ver <id>                       resumo da ficha e caminhos da receita e dos quadros
  ref usar                           a última seleção feita na galeria ("Usar no chat"), em resumo
  ref mover <id> <pasta>             pasta vazia ("") = nível de cima
  ref apagar <id>                    vai para a lixeira
  ref restaurar <id>
  ref pastas | ref criar-pasta <nome>

Estantes dos projetos (referências juntadas, ainda não analisadas; ver LEIA-ME.md):
  ref estante [--de PASTA] [--criar]  a estante que vale para uma pasta de sessão (padrão: a pasta atual)
  ref estantes                       todas as estantes da produtora
  ref varrer [--de PASTA]            cadastra o que está na pasta de referências e tira o que sumiu
  ref adicionar <link ou arquivo>... [--de PASTA] [--pasta SUB] [--nota TXT] [--sem-baixar]
  ref editar <id> [--de PASTA] [--titulo T] [--nota N] [--tags a,b] [--analisada <id no acervo>]
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acervo  # noqa: E402
import estante as est  # noqa: E402


def estante_ou_sai(de, criar=False):
    e, area = est.estante_de(os.path.abspath(de), criar=criar)
    if not e:
        lugar, projeto = est.projeto_de(os.path.abspath(de))
        if projeto and not any(os.path.isdir(os.path.join(est.RAIZ, l, projeto)) for l in (lugar, "Projetos")):
            sys.exit(f"ref: o projeto {projeto} não está cadastrado (o cadastro é em Projetos/, com o produtor)")
        if projeto:
            sys.exit(f"ref: o projeto {projeto} ainda não tem pasta de referências (use --criar)")
        sys.exit("ref: esta pasta não é de um projeto; use --de 'Projetos/<PROJETO>'")
    return e, area


def casa(f, termo):
    termo = termo.lower()
    alvo = " ".join([f.get("titulo", ""), f.get("resumo", ""), f.get("foco", ""), " ".join(f.get("tags", []))])
    return termo in alvo.lower()


def main():
    ap = argparse.ArgumentParser(prog="ref", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("salvar"); s.add_argument("trabalho"); s.add_argument("--pasta")
    s = sub.add_parser("listar"); s.add_argument("--pasta"); s.add_argument("--busca"); s.add_argument("--lixeira", action="store_true")
    s = sub.add_parser("ver"); s.add_argument("id")
    sub.add_parser("usar")
    s = sub.add_parser("mover"); s.add_argument("id"); s.add_argument("pasta")
    s = sub.add_parser("apagar"); s.add_argument("id")
    s = sub.add_parser("restaurar"); s.add_argument("id")
    sub.add_parser("pastas")
    s = sub.add_parser("criar-pasta"); s.add_argument("nome")
    s = sub.add_parser("estante"); s.add_argument("--de", default="."); s.add_argument("--criar", action="store_true")
    sub.add_parser("estantes")
    s = sub.add_parser("varrer"); s.add_argument("--de", default=".")
    s = sub.add_parser("adicionar"); s.add_argument("entradas", nargs="+"); s.add_argument("--de", default=".")
    s.add_argument("--pasta", default=""); s.add_argument("--nota", default=""); s.add_argument("--sem-baixar", action="store_true")
    s = sub.add_parser("editar"); s.add_argument("id"); s.add_argument("--de", default=".")
    for campo in ("titulo", "nota", "tags", "analisada"):
        s.add_argument("--" + campo)
    a = ap.parse_args()

    try:
        if a.cmd == "salvar":
            f = acervo.salva(a.trabalho, a.pasta)
            print(json.dumps({"id": f["id"], "pasta": f["pasta"], "caminho": acervo.caminho(f["id"])}, ensure_ascii=False))
        elif a.cmd == "listar":
            fichas = acervo.lista(lixeira=a.lixeira)
            if a.pasta is not None:
                p = acervo.limpa_pasta(a.pasta)
                fichas = [f for f in fichas if f.get("pasta", "") == p or f.get("pasta", "").startswith(p + "/")]
            if a.busca:
                fichas = [f for f in fichas if casa(f, a.busca)]
            for f in fichas:
                v = f.get("veredito") or {}
                nota = f"{v.get('grau', '-')}/5 · cx {v.get('complexidade', '-')}/5" if v else "sem veredito"
                print(f"{f['id']}\t{f.get('pasta') or '-'}\t{nota}\t{f.get('titulo')}")
            if not fichas:
                print("(nada)")
        elif a.cmd == "ver":
            print(acervo.resumo(acervo.ficha(a.id) | {"id": a.id}))
        elif a.cmd == "usar":
            sel = acervo.ler_json(acervo.SELECAO)
            if not sel:
                print("Nenhuma seleção feita na galeria ainda.")
                return
            print(f"Seleção de {sel['hora']}" + (f" · estante {sel['estante']}" if sel.get("estante") else " · acervo")
                  + (f" · pedido: {sel['pedido']}" if sel.get("pedido") else ""))
            if sel.get("estante"):
                caminho = est.abre(sel["estante"])
                itens = est.indice(caminho)["itens"]
                for i in sel["ids"]:
                    print("\n" + (est.resumo(caminho, itens[i]) if i in itens else f"## {i}: não está mais na estante"))
                return
            for i in sel["ids"]:
                try:
                    print("\n" + acervo.resumo(acervo.ficha(i) | {"id": i}))
                except (FileNotFoundError, ValueError):
                    print(f"\n## {i}: não está mais no acervo")
        elif a.cmd == "mover":
            print(acervo.move(a.id, a.pasta).get("pasta") or "(nível de cima)")
        elif a.cmd == "apagar":
            acervo.apaga(a.id); print("na lixeira")
        elif a.cmd == "restaurar":
            acervo.restaura(a.id); print("restaurada")
        elif a.cmd == "pastas":
            print("\n".join(acervo.pastas()) or "(nenhuma)")
        elif a.cmd == "criar-pasta":
            print(acervo.cria_pasta(a.nome))
        elif a.cmd == "estante":
            e, area = estante_ou_sai(a.de, a.criar)
            print(json.dumps({"estante": os.path.relpath(e, est.RAIZ), "caminho": e, "area": area}, ensure_ascii=False))
        elif a.cmd == "estantes":
            for i, rotulo, caminho in est.estantes():
                n = sum(1 for x in est.indice(caminho)["itens"].values() if not x.get("lixeira"))
                print(f"{i}\t{rotulo}\t{n} no índice")
        elif a.cmd == "varrer":
            e, area = estante_ou_sai(a.de)
            r = est.varre(e, area)
            itens = est.indice(e)["itens"]
            print(f"estante: {os.path.relpath(e, est.RAIZ)} · {r['total']} referências · {len(r['novas'])} novas"
                  + (f" · saíram {len(r['sumiram'])}: {', '.join(r['sumiram'])}" if r["sumiram"] else ""))
            for i in r["novas"]:
                x = itens[i]
                print(f"+ {x['tipo']}\t{x.get('caminho') or x.get('link')}")
        elif a.cmd == "adicionar":
            e, area = estante_ou_sai(a.de, criar=True)
            for entrada in a.entradas:
                try:
                    if entrada.startswith(("http://", "https://")):
                        x = est.adiciona_link(e, entrada, a.pasta, a.nota, area, baixar=not a.sem_baixar)
                    else:
                        x = est.adiciona_arquivo(e, entrada, a.pasta, a.nota, area)
                    print(f"+ {x['tipo']}\t{x.get('titulo')}\t{x.get('caminho') or x.get('link')}")
                except Exception as erro:  # um item ruim não derruba os outros
                    print(f"! {entrada}: {erro}")
            print(f"estante: {os.path.relpath(e, est.RAIZ)}")
        elif a.cmd == "editar":
            e, _ = estante_ou_sai(a.de)
            campos = {k: getattr(a, k) for k in ("titulo", "nota", "analisada") if getattr(a, k) is not None}
            if a.tags is not None:
                campos["tags"] = [t.strip() for t in a.tags.split(",") if t.strip()]
            try:
                print(est.resumo(e, est.edita(e, a.id, **campos)))
            except KeyError:
                sys.exit(f"ref: {a.id} não está nesta estante")
    except (ValueError, FileNotFoundError, FileExistsError) as e:
        sys.exit(f"ref: {e}")


if __name__ == "__main__":
    main()
