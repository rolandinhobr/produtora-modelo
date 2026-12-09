# Instalação leve

A produtora completa traz um departamento por área (roteiro, edição, animação, áudio, arte, redes, arquivos,
atendimento). A **instalação leve** traz só o que é preciso para organizar trabalho: a área **Projetos** (a porta de
entrada, onde todo projeto nasce), o documento-mãe e as ferramentas. Sem as outras áreas, sem uma sessão por área na
barra lateral e sem o que pertence a elas.

## Como pedir

Na primeira sessão, no lugar do "oi", escreva: **"instalação leve"** (ou rode `/onboarding leve`). O onboarding
pula a escolha de áreas e faz só o que está abaixo. Quem já instalou a completa pode pedir "passa para o leve", e quem
está no leve pode pedir "ativa a área <nome>" a qualquer hora (ver "Ligar uma área depois").

## O que fica e o que sai

| Fica | Sai |
|---|---|
| `CLAUDE.md` (documento-mãe, com o Mapa reduzido a Projetos) | Sala de Roteiro, Ilha de Edição, Ilha de Animação, Ilha de Áudio |
| `Projetos/` e o `CLAUDE.md` dela | Estúdio de Arte, Gestão de Redes, Gestão de Arquivos, Atendimento |
| `_modelos/` (ficha de projeto, de entrega, pedido) | `REVISOR-GERAL.md`, `Referências/` |
| `Ferramentas/` (inclui `cadeia`, `atualizar-modelo`, `onboarding`) | linhas das áreas em `Ferramentas/areas.tsv` |
| `.claude/` (skills e gatilhos) | |

As ferramentas de código ficam todas (a caixa, o `cortes-de-fala`, o `motor-render` etc.): elas não dependem de
a área existir. Só se usam quando alguém as pede.

## O que o Claude faz no modo leve

1. Confirma em uma frase o que vai acontecer ("só Projetos; as outras áreas saem desta cópia, e dá para ligá-las
   depois") e segue.
2. Escolhe onde a produtora mora (passo 2 do onboarding) e prepara as pastas (passo 3), mas só com `Projetos/`,
   `_modelos/`, `Ferramentas/` e `.ferramentas/`.
3. **Tira as outras áreas desta cópia, sem apagar história:** `git rm -r` das pastas fora do leve, um commit
   ("instalação leve: só Projetos"). Tudo continua no histórico do Git e no repositório-modelo, então nada se perde.
   Se a pasta não for um repositório Git, move as pastas para `.ferramentas/areas-desligadas/` em vez de apagar.
4. No `CLAUDE.md` da raiz, reduz a tabela "Mapa" às linhas de `Projetos/` e `Ferramentas/`; troca as menções a "DEDICADA", "LEVE" e "Onde abrir a sessão de uma área" por uma nota: "Instalação
   leve: todo o trabalho acontece dentro da tarefa do projeto, sem sessões por área". Em `Ferramentas/areas.tsv`,
   mantém só o cabeçalho.
5. **Pula o passo 4 do onboarding** (uma sessão por área na barra lateral). Abre no máximo uma sessão de boas-vindas em
   `Projetos/`.
6. Grava `.ferramentas/modo-leve` com a data. Enquanto esse arquivo existir, nenhuma sessão deve propor área
   DEDICADA nem abrir sessão em pasta de área: o trabalho de roteiro, edição, arte etc. é feito dentro da tarefa do
   projeto, seguindo o que a ficha do projeto disser.
7. Fecha como o onboarding normal: onde ficou, que o primeiro projeto começa pedindo "cadastra um projeto" numa
   sessão em `Projetos/`.

## Ligar uma área depois

"Ativa a área Ilha de Edição": o Claude restaura a pasta da área a partir do repositório-modelo
(`/atualizar-modelo`, adotando só aquela pasta), devolve a linha em `Ferramentas/areas.tsv` e a linha no Mapa do
`CLAUDE.md`. Quando a última área voltar, apague `.ferramentas/modo-leve`.

## Para quem edita o modelo

O modo leve é só instrução para o Claude (este arquivo e o bloco "1c" do `Ferramentas/onboarding/SKILL.md`, que só
existe no modelo): nada no Git é removido do modelo em si.
