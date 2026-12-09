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

## Limpeza automática (semanal, desde 15/11/2026)

O launchd roda `nas.py auto --executar` todo domingo às 4h, sem perguntar (LaunchAgent `br.rolandinho.nas-auto`, cópia
em `br.rolandinho.nas-auto.plist` aqui ao lado; log em `~/Library/Logs/nas-auto.log`; se o Mac estiver dormindo, roda
quando acordar). As tarefas agendadas "NAS · conferência da limpeza semanal" (comercial@, domingo 8h) e
`nas-limpeza-mensal` (registro antigo da contato@) só leem o relatório e chamam o dono em alerta; se a rodada não
aconteceu, rodam ela. Regra
em `Gestão de Arquivos/CLAUDE.md`, Padrão, passo 6. Ordem:
1. `estado` (PARE se a tarefa 22 mudou) e checagem de subida ao Drive do ACERVO (alerta);
2. BANCADA parada há 30 dias → ACERVO (`aprovar` da unidade, atalho trocado);
3. ACERVO parado há 30 dias e conferido (md5) → Lixeira, atalho para o Drive;
4. `purgar`: esvazia a Lixeira da Produtora e da Ponte (o que entrou há 7 dias ou mais), antes resgatando ao Drive
   final, bruto e projeto que não estão lá (voltam ao ACERVO em `_RESGATE DA LIXEIRA` e o Cloud Sync sobe);
5. relatório em `Gestão de Arquivos/rotina-nas/AAAA-MM-DD.md`.
Simular: `nas.py auto`. Só a Lixeira: `nas.py purgar [--executar]`. Duplicata no Drive: `nas.py repetidas`, manual.

## Aprovação de uma entrega

`nas.py aprovar "Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>"`: o `trabalho/` passa da `BANCADA` ao `ACERVO`
(renomeio no NAS, instantâneo), o atalho troca e o Cloud Sync sobe. Antes, a limpeza com o sim do dono e nada
gravando na pasta (passo 5 da Padrão).
