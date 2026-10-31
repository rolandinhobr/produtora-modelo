#!/usr/bin/env python3
"""Compara esta produtora com o repositório-modelo e adota só o que a pessoa aceitar.

  atualizar_modelo.py conectar URL   põe o remoto `modelo` (uma vez)
  atualizar_modelo.py mudancas       o que mudou no modelo desde a última versão adotada; marca o que você também alterou
  atualizar_modelo.py ver ARQUIVO    o que mudou no modelo naquele arquivo (modelo antigo -> novo)
  atualizar_modelo.py adotar ARQ...  traz a versão nova do modelo para esses arquivos (sobrescreve o seu: veja antes)
  atualizar_modelo.py fechar         grava a versão atual do modelo em .modelo-versao (depois de decidir tudo)
"""
import re, subprocess, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
VERSAO = RAIZ / ".modelo-versao"
REMOTO, RAMO = "modelo", "modelo/main"


def git(*a, ok=False):
    r = subprocess.run(["git", "-C", str(RAIZ), *a], capture_output=True, text=True)
    if r.returncode and not ok:
        sys.exit(r.stderr.strip() or "git falhou")
    return r.stdout


def ultima():
    m = re.search(r"^modelo: (\w+)", VERSAO.read_text(), re.M) if VERSAO.exists() else None
    return m.group(1) if m else None


def novo():
    return git("rev-parse", RAMO).strip()


def mudancas():
    git("fetch", REMOTO)
    a, b = ultima(), novo()
    if not a:  # primeira vez: o ponto de partida é o commit onde a cópia nasceu do template
        a = git("rev-list", "--max-parents=0", RAMO).split()[0]
    if a == b:
        return print("nada novo no modelo.")
    arqs = [x for x in git("diff", "--name-only", "-z", a, b).split("\0") if x]
    print(f"modelo: {a[:8]} -> {b[:8]}  ({len(arqs)} arquivo(s))\n")
    for f in arqs:
        existe = (RAIZ / f).exists()
        antigo = git("show", f"{a}:{f}", ok=True)
        local = (RAIZ / f).read_text() if existe and (RAIZ / f).is_file() else None
        if not existe:
            marca = "novo no modelo (você não tem)"
        elif local == antigo:
            marca = "mudou no modelo; você não mexeu (adoção segura)"
        else:
            marca = "mudou no modelo E você alterou: confira com `ver` antes de adotar"
        print(f"  {f}\n      {marca}")


if __name__ == "__main__":
    c = sys.argv[1:2]
    if c == ["conectar"] and len(sys.argv) == 3:
        git("remote", "remove", REMOTO, ok=True); git("remote", "add", REMOTO, sys.argv[2]); print("remoto `modelo` configurado")
    elif c == ["mudancas"]:
        mudancas()
    elif c == ["ver"] and len(sys.argv) == 3:
        a = ultima() or git("rev-list", "--max-parents=0", RAMO).split()[0]
        print(git("diff", a, RAMO, "--", sys.argv[2]))
    elif c == ["adotar"] and len(sys.argv) > 2:
        git("checkout", RAMO, "--", *sys.argv[2:]); print("adotado:", *sys.argv[2:])
    elif c == ["fechar"]:
        git("fetch", REMOTO)
        VERSAO.write_text(f"modelo: {novo()}\n"); print("versão gravada")
    else:
        sys.exit(__doc__)
