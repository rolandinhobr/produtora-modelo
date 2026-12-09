# Instalação leve

A produtora completa traz um departamento por área (roteiro, edição, animação, áudio, arte, redes, arquivos,
atendimento). A **instalação leve** traz só o que é preciso para organizar trabalho: a área **Projetos** (a porta de
entrada, onde todo projeto nasce), o documento-mãe e as ferramentas. Sem as outras áreas, com uma única pasta na
barra lateral, **Projetos**, e sem o que pertence às outras áreas.

## Como pedir

Na primeira sessão, no lugar do "oi", escreva: **"instalação leve"** (ou rode `/onboarding leve`). O onboarding
pula a escolha de áreas e faz só o que está abaixo. Quem já instalou a completa pode pedir "passa para o leve", e quem
está no leve pode pedir "adiciona a área <nome>" a qualquer hora (ver "Adicionar áreas depois").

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
5. **Faz o passo 4 do onboarding só para a pasta `Projetos/`** (a barra lateral só mostra uma pasta depois que existe
   uma sessão nela). Sempre, não é opcional: abre uma sessão de boas-vindas em `Projetos/` (`start_session` com
   `cwd` = o caminho completo de `Projetos/`, `use_worktree: false`, `initiation: "user_asked"`, `context: "fresh"`,
   título "Projetos · boas-vindas", um Sonnet, **com o prompt abaixo: sem prompt a sessão nasce muda**), destaca-a
   com `detach_session` e guarda-a numa seção chamada **Projetos** (`create_section` se não existir, depois
   `move_sessions`). Nenhuma outra pasta ganha sessão. Se o app não oferecer essas ferramentas (terminal), diz que a
   pasta `Projetos/` está pronta e que basta abrir o Claude Code nela. Se a pessoa recusar a confiança na pasta, avisa.
   **Prompt da sessão de boas-vindas** (copie inteiro, trocando `<raiz>` pelo caminho da produtora):

   > Esta é a sessão de boas-vindas da pasta Projetos da produtora, em instalação leve (só esta área). Leia
   > `<raiz>/CLAUDE.md`, `<raiz>/Projetos/CLAUDE.md` e `<raiz>/INSTALACAO-LEVE.md`. Depois, escreva ao usuário, em
   > português, frases curtas e sem jargão:
   > 1. Em até cinco linhas: o que é a pasta Projetos (a porta de entrada, onde todo trabalho nasce), como um projeto
   >    se organiza (Projeto, Ano, Frente, Entrega) e que ele só precisa pedir "cadastra um projeto" para começar.
   > 2. Em duas linhas: que esta instalação é a leve, só com a área Projetos, e que ele pode adicionar as outras
   >    (roteiro, edição, animação, áudio, arte, redes, arquivos, atendimento) quando quiser, pedindo "adiciona a
   >    área <nome>".
   > 3. Uma única pergunta: "Qual é o seu primeiro projeto? Me diga o nome e o que você quer produzir."
   > Não crie nem altere nada antes da resposta. Com a resposta, cadastre o projeto seguindo o `Projetos/CLAUDE.md` e
   > mostre o que criou.

   `background` do `start_session`: "Primeira vez da produtora nesta máquina, instalação leve. Esta sessão apresenta
   a pasta Projetos e pergunta pelo primeiro projeto."
6. Grava `.ferramentas/modo-leve` com a data. Enquanto esse arquivo existir, nenhuma sessão deve propor área
   DEDICADA nem abrir sessão em pasta de área: o trabalho de roteiro, edição, arte etc. é feito dentro da tarefa do
   projeto, seguindo o que a ficha do projeto disser.
7. Fecha como o onboarding normal: onde ficou, que o primeiro projeto começa pedindo "cadastra um projeto" numa
   sessão em `Projetos/`.

## Adicionar áreas depois

Quem está no leve pode **adicionar áreas** quando quiser, uma a uma, sem refazer a instalação. Basta pedir, em uma
sessão da produtora:

- "adiciona a área Ilha de Edição" (ou "adicionar Estúdio de Arte", "quero também roteiro e áudio");
- "quais áreas posso adicionar?": o Claude lista as que estão fora (Sala de Roteiro, Ilha de Edição, Ilha de
  Animação, Ilha de Áudio, Estúdio de Arte, Gestão de Redes, Gestão de Arquivos, Atendimento) com uma linha do que cada
  uma faz.

Para cada área pedida, o Claude:

1. Traz a pasta da área do repositório-modelo (`/atualizar-modelo`, adotando só aquela pasta) ou, se ela foi só
   movida, devolve de `.ferramentas/areas-desligadas/`.
2. Devolve a linha da área em `Ferramentas/areas.tsv` e a linha dela na tabela "Mapa" do `CLAUDE.md`.
3. Anota a área em `.ferramentas/modo-leve` (a lista das áreas já adicionadas). A área adicionada passa a valer
   inteira: operador, revisor, níveis DEDICADA e LEVE e sessão própria, como na instalação completa.
4. Oferece abrir a sessão de boas-vindas da área (passo 4 do onboarding, só para ela). Se a pessoa recusar, a área
   fica pronta do mesmo jeito.
5. Avisa se a área depende de outra: quem adiciona uma área que gera arquivos de mídia (edição, animação, áudio, arte)
   é lembrado de adicionar também a **Gestão de Arquivos**, que diz onde a mídia mora e como se limpa.

O que continua igual para as áreas que ainda não foram adicionadas: nenhuma sessão propõe nível DEDICADA nem abre
sessão nelas. Quando a última área voltar, o Claude apaga `.ferramentas/modo-leve` e a produtora passa a ser a
completa.

## Para quem edita o modelo

O modo leve é só instrução para o Claude (este arquivo e o bloco "1c" do `Ferramentas/onboarding/SKILL.md`, que só
existe no modelo): nada no Git é removido do modelo em si.
