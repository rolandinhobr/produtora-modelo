# NAS da Produtora

Regra geral: `Gestão de Arquivos/CLAUDE.md` (Padrão: o NAS é a casa da mídia). Aqui ficam as ferramentas e o passo a
passo da rotina mensal.

- `nas-monta.sh`: mantém `/Volumes/NAS ROLANDINHO` montado no Mac (LaunchAgent `br.rolandinho.nas-monta`, a cada
  2 min; log em `~/Library/Logs/nas-monta.log`). Fora de casa não faz nada.
- `nas.py`: `estado`, `candidatos`, `conferir`, `limpar`, `aprovar` (ver `nas.py -h`). Fala com o NAS por SSH
  (`rolandinho@<IP-DO-NAS>`, chave já instalada no Mac). Nunca apaga: o que sai vai para `#recycle`.
- `nas-renovar.py`: regrava em NFD os atalhos de `Projetos/` que apontam para o NAS e diz quais não abrem. Rode
  depois de criar ou trocar atalhos (motivo em `Gestão de Arquivos/CLAUDE.md`, Padrão, passo 1).
- Os planos e relatórios de cada mês ficam em `Gestão de Arquivos/rotina-nas/` (no Git).

## Rotina mensal (dia 1, tarefa agendada "NAS · limpeza mensal")

1. `Ferramentas/nas/nas.py estado`. Se disser **PARE**, a tarefa do Cloud Sync mudou: mostre ao dono e não siga.
   Depois, `nas.py repetidas`: pasta ou arquivo que ficou duas vezes no Drive. Vai para o relatório (passo 5). Na
   correção fica sempre a cópia "usada pelo NAS" (a outra o Cloud Sync não acompanha), com o mesmo conteúdo
   conferido antes; arquivos mudam de pasta dentro do Drive com `mv` (o id não muda), e o que sobra vai para a
   lixeira do Drive com o sim do dono. Se a cópia do NAS estiver com nome "X 2", ela é renomeada para "X" depois.
2. `Ferramentas/nas/nas.py candidatos` (padrão: parado há 30 dias). Grava `rotina-nas/AAAA-MM-DD.json`.
3. Separe: entram só itens terminados (entrega aprovada ou publicada, frente encerrada, pasta de mídia de projeto
   parado). Item de projeto em andamento fica, mesmo parado. Na dúvida, fica e vira pergunta.
4. `nas.py conferir --plano <json> --itens <os que entram>`. Leva tempo (calcula o md5 de cada arquivo no NAS): rode
   em segundo plano. Item que falhar não sai; anote o motivo (arquivo que não subiu, tamanho ou md5 diferente).
5. Escreva `rotina-nas/AAAA-MM-DD.md`: tabela com número, item, tamanho, parado desde, estado da entrega, conferido
   ou não, e o total que sai. Mostre ao dono e **pergunte item por item** (pela ferramenta de pergunta). Silêncio
   não vale. A tarefa agendada roda sem ele: nesse caso ela para aqui e deixa o relatório e o aviso para a próxima
   conversa.
6. Com o sim, e na mesma conversa: `nas.py limpar --plano <json> --itens <os aprovados> --sim`. Ele confere a tarefa
   do Cloud Sync de novo, move para `#recycle/PRODUTORA ROLANDINHO/ACERVO/...` e faz os atalhos de `Projetos/` que
   apontavam para lá apontarem para a mesma pasta no Drive (somente on-line).
7. Anote no relatório o que saiu, e em `documentação/Gestão de Arquivos.md` de cada frente uma linha com a data.
8. A Lixeira do NAS só libera espaço quando se esvazia (regra no DSM, escolha do dono).

## Aprovação de uma entrega

`nas.py aprovar "Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>"`: o `trabalho/` passa da `BANCADA` ao `ACERVO`
(renomeio no NAS, instantâneo), o atalho troca e o Cloud Sync sobe. Antes, a limpeza com o sim do dono e nada
gravando na pasta (passo 5 da Padrão).
