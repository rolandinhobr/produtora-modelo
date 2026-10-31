#!/bin/bash
# Gatilho do modo automático da Lição de Casa (hook UserPromptSubmit em .claude/settings.json da produtora).
# Só fala quando o modo está ligado (.automatico existe) e a sessão está dentro da Produtora Rolandinho.

PASTA="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$PASTA/../.." && pwd)"
[ -f "$PASTA/.automatico" ] || exit 0

cwd=$(python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("cwd",""))' 2>/dev/null)
[ -n "$cwd" ] || cwd=$PWD
case "$cwd/" in "$RAIZ"/*) ;; *) exit 0 ;; esac

echo "LIÇÃO DE CASA AUTOMÁTICA LIGADA (até desligarem). Quando um material for aprovado nesta conversa depois de idas e voltas de feedback, rode a skill licao-de-casa antes de encerrar o turno, começando pelo aviso em destaque dela. Aprovado de primeira: diga em uma linha que não há lição. Se o dono disser \"dessa vez não registra\", pule."
