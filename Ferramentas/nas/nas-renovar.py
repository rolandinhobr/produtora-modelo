#!/usr/bin/env python3
"""Atalhos para o NAS sempre em NFD (Mac).

O cliente SMB do macOS lista os nomes do NAS em NFD (acento separado da letra) e, depois que uma pasta é criada ou
movida no NAS por SSH, pode deixar de achar o mesmo nome escrito em NFC (o "EDIÇÃO" digitado). Pelo NFD ele acha
sempre. Por isso todo atalho de `Projetos/` (e `~/Movies/RENDERS`) que aponta para `/Volumes/NAS ROLANDINHO` guarda o
destino em NFD. Descoberto na migração para o NAS: o atalho de um projeto anterior quebrou com o destino em NFC.
Criar e apagar pasta para "renovar o cache" piora: não use.

    nas-renovar.py          regrava em NFD os atalhos que estiverem em NFC e diz quais não abrem

O `nas.py` (aprovar, limpar) já grava os atalhos em NFD. No PC nada disso importa: o NAS guarda em NFC e o Windows
acha normal; a Ponte converte o caminho para NFC sozinha.
"""
import os, subprocess, sys, unicodedata
from pathlib import Path

PRODUTORA = Path(__file__).resolve().parents[2]
RAIZES = [PRODUTORA / "Projetos", Path.home() / "Movies"]


def atalhos_nas():
    for raiz in RAIZES:
        for d, ds, fs in os.walk(raiz):
            for nome in ds + fs:
                p = Path(d) / nome
                if p.is_symlink() and os.readlink(p).startswith("/Volumes/NAS ROLANDINHO/"):
                    yield p
            ds[:] = [x for x in ds if not (Path(d) / x).is_symlink() and x not in (".git", ".venv", "node_modules")]
            if raiz.name == "Movies":
                ds[:] = []


def main():
    if not os.path.ismount("/Volumes/NAS ROLANDINHO"):
        sys.exit("NAS não montado no Mac")
    trocados, ruins = 0, []
    for p in atalhos_nas():
        t = os.readlink(p)
        nfd = unicodedata.normalize("NFD", t)
        if nfd != t:
            subprocess.run(["ln", "-shf", nfd, str(p)], check=True)
            trocados += 1
        if not os.path.exists(p):
            ruins.append(str(p))
    print("%d atalhos regravados em NFD; %d não abrem" % (trocados, len(ruins)))
    for r in ruins:
        print("  NÃO ABRE:", r)
    sys.exit(1 if ruins else 0)


if __name__ == "__main__":
    main()
