# Retomada pós-limite de 5h

Pedido do dono em 06/11/2026: quando o limite de 5h do plano acaba, as sessões ativas (e as que elas abriram) param,
e precisam voltar sozinhas quando o limite volta, sem ele acordar para dar o start. O limite também derruba os
subagentes e os processos em segundo plano, então "retomar" inclui reenviar o que morreu.

## Como funciona

- **Tarefa agendada `retomada-pos-limite`** (app Claude, aba Agendadas; roda no Mac com o app aberto): a cada 30 min
  (minutos 7 e 37), em Sonnet. O arquivo dela é `~/.claude/scheduled-tasks/retomada-pos-limite/SKILL.md` (fora do Git).
- **Disparo único `retomada-pos-limite-reset`**: roda a mesma tarefa logo depois do reset de 06/11 (08:23 local), para
  não esperar o ciclo de 30 min. Para outras noites, crie outro igual com `fireAt` em `resetsAt + 3 min`.
- **Gate barato** (`~/.local/bin/retomada-limite`): a tarefa lê o uso (`get_usage`) e pergunta ao script se deve
  varrer. O script guarda o estado em `~/.local/state/retomada-limite/estado.json` e só manda varrer (a) depois que o
  reset esperado passou, uma vez, e (b) duas repetições de reforço, 12 min depois, para pegar quem parou de novo ou
  voltou tarde. Limite de 5h acima de 95% ou semanal acima de 97%: não faz nada (o semanal pede o dono).
- **Varredura**: sessões não arquivadas, paradas, com atividade nas últimas 10 h. Lê o fim de cada uma e classifica:
  parou no meio (retoma), terminou (pula), espera o dono (pula e lista). A mensagem enviada é condicional, então
  enganar-se por excesso só custa uma resposta "ok, nada a retomar". Cada envio fica registrado (sessão + última
  atividade) para não repetir.
- **Sessões abertas por outras**: aparecem na mesma lista e entram na mesma varredura; a mensagem também manda cada
  sessão retomar as que ela abriu.
- **Mac acordado**: `caffeinate -i -t 36000` rodado na noite do pedido (10 h). O "manter acordado enquanto trabalha"
  do app solta o Mac quando tudo está parado, e o `pmset` desta máquina dorme com 1 min de ociosidade.

## Desligar

Aba Agendadas do app: pausar `retomada-pos-limite`. Ou `~/.local/bin/retomada-limite zerar` para limpar o estado.
Log em `~/.local/state/retomada-limite/log.txt`.
