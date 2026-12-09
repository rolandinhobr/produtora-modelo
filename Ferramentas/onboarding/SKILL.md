---
name: onboarding
description: Primeira vez da Produtora Rolandinho numa máquina. Dá as boas-vindas, pergunta se a produtora fica na pasta onde foi aberta ou em outro endereço, prepara as pastas e, no app do Claude, abre uma sessão em cada área para elas aparecerem na barra lateral. Use quando alguém abrir a produtora pela primeira vez (não existe `.ferramentas/.onboarding`), disser "onboarding", "primeira vez", "instala a produtora", "como começo", ou invocar /onboarding.
---

# /onboarding

`<raiz>` = a raiz da produtora onde esta sessão foi aberta (a pasta com o `CLAUDE.md` que fala em "documento-mãe").
Se a sessão não estiver dentro de uma produtora, diga isso e pare.

A conversa é com alguém que acabou de chegar: frases curtas, sem jargão, uma pergunta por vez.

## 1. Boas-vindas

Em poucas linhas, nas suas palavras (leia o `<raiz>/CLAUDE.md` antes):
- o que é a produtora: uma produtora feita com IA, organizada em departamentos, cada um com quem faz e quem revisa;
- as áreas (tabela "Mapa" do documento-mãe) e que todo projeto nasce em `Projetos/`;
- o que vai acontecer agora: escolher onde a produtora mora, preparar as pastas e abrir uma sessão em cada área.

Se `<raiz>/.ferramentas/.onboarding` já existir, avise que esta máquina já passou pelo onboarding e pergunte se
quer refazer.

## 1b. Quem é você e o que você tem

Só no repositório-modelo. Uma pergunta por vez, depois das boas-vindas e antes de escolher o endereço.

1. **Nome.** Pergunte em texto, no chat: "Como você quer ser chamado nos documentos?" e espere. Nos documentos, o
   autor original aparece como "o dono". Troque em todos os `.md` de `<raiz>` (menos `Ferramentas/*/README` de código):
   "o dono" → "o <Nome>", "do dono" → "do <Nome>", "ao dono" → "ao <Nome>", "pelo dono" → "pelo <Nome>", "no dono" →
   "no <Nome>"; mostre quantos arquivos mudaram. Grave o nome em `.ferramentas/perfil.md`.
2. **Infraestrutura**, com o AskUserQuestion (uma pergunta por vez), gravando as respostas em `.ferramentas/perfil.md`:
   - **"Você tem um NAS?"** Sim: pergunte o endereço, o nome do compartilhamento e a conta do Drive que recebe a cópia,
     e troque `<IP-DO-NAS>` e `<SEU-EMAIL-DO-DRIVE>` em `Ferramentas/nas/` e `Gestão de Arquivos/CLAUDE.md`. Não: diga
     que o capítulo de NAS não vale; em `Gestão de Arquivos/CLAUDE.md`, escreva no topo de "Opções" a opção
     "Disco local" (mídia numa pasta `MÍDIA/` fora do Git, com a mesma árvore de `Projetos/`), e pergunte onde ela fica.
   - **"Você tem um PC com placa NVIDIA para dividir o render?"** Sim: explique que a Ponte (Mac ↔ PC) é um
     módulo à parte, que não vem no Git, e que as receitas de `Ferramentas/gpu/GPU.md` valem para os dois lados. Não:
     tudo roda no Mac e as receitas de GPU do PC são ignoradas.
   - **"Onde você compra ou tem licença de música e efeitos?"** (Epidemic Sound, Artlist, Trilhoteca, outra, nenhuma),
     e em quais canais cada uma vale. Preencha o parágrafo "Música e efeitos" do `CLAUDE.md` da raiz e a linha de licença
     em `Ilha de Áudio/CLAUDE.md`.
   - **"Você publica em Instagram e YouTube por esta produtora?"** Sim: `Gestão de Redes/` vale, mas o painel de
     postagens não vem no modelo (peça-o ao autor). Não: a área fica sem uso até você precisar.
3. **Receber novidades do modelo.** Leia a URL em `<raiz>/.modelo-url` e rode
   `Ferramentas/atualizar-modelo/atualizar_modelo.py conectar "<URL>"` e depois `... fechar`. Se falhar por permissão,
   diga que é preciso ser colaborador do repositório-modelo e siga: o onboarding não depende disso.

## 1c. Instalação leve

Só no repositório-modelo. Se a pessoa disse "instalação leve" ou "leve" (na mensagem que abriu a sessão ou em
`/onboarding leve`), siga `<raiz>/INSTALACAO-LEVE.md` em vez dos passos 3 e 4 normais: só a área **Projetos** (mais
`_modelos/`, `Ferramentas/` e `.claude/`), as outras áreas saem da cópia (`git rm -r` e um commit; fora de Git,
movidas para `.ferramentas/areas-desligadas/`), o Mapa do `CLAUDE.md` e o `Ferramentas/areas.tsv` ficam só com
Projetos, o passo 4 roda só para `Projetos/` (uma sessão de boas-vindas **com o prompt de `INSTALACAO-LEVE.md`: sem prompt ela nasce muda**, destacada e guardada na seção "Projetos": é ela que faz a pasta aparecer na barra lateral; não pule), nenhuma outra pasta ganha sessão e `.ferramentas/modo-leve` é gravado. Os passos 1, 1b, 2 e 5 valem como estão.
Quem está no leve pode pedir "adiciona a área <nome>" a qualquer hora: siga "Adicionar áreas depois" do `INSTALACAO-LEVE.md`.
Na dúvida entre completa e leve, pergunte com o AskUserQuestion: "Completa (todas as áreas) ou leve (só Projetos)?".

## 2. Onde a produtora mora

Pergunte com o AskUserQuestion: **"Instalo a produtora aqui mesmo ou em outro endereço?"**, mostrando o caminho
completo de `<raiz>`. Opções: "Aqui mesmo (Recomendado)" e "Em outro endereço" (a pessoa digita o caminho em Outro).

- **Aqui mesmo**: `<destino>` = `<raiz>`.
- **Outro endereço**: `<destino>` = o caminho dado (expanda `~`). Se ele já existir e não estiver vazio, use
  `<caminho>/PRODUTORA ROLANDINHO`. Antes de copiar, confirme o caminho final em uma linha.
  - `<raiz>` é um repositório Git: `git clone "<raiz>" "<destino>"` e depois
    `git -C "<destino>" remote set-url origin "$(git -C "<raiz>" remote get-url origin)"`, para continuar puxando
    as atualizações do GitHub.
  - Não é (veio de um .zip): `ditto "<raiz>" "<destino>"`.
  - A pasta original fica onde está. Diga que, conferido o novo endereço, ela pode ser apagada. Não apague.

## 3. Preparar as pastas

Em `<destino>`:
- confira que existem `Projetos/`, as pastas das áreas (`Ferramentas/areas.tsv`), `Gestão de Arquivos/`,
  `Referências/`, `Ferramentas/` e `_modelos/`; crie a que faltar com `mkdir -p` (vazia: os documentos vêm do Git);
- crie `.ferramentas/` (de cada máquina, fora do Git);
- confira os atalhos das skills: cada item de `.claude/skills/` aponta para `Ferramentas/<ferramenta>/`. Se o clone
  veio sem os atalhos (Windows, .zip), recrie com `ln -s ../../Ferramentas/<ferramenta> .claude/skills/<ferramenta>`.

Pergunte se quer instalar a caixa de ferramentas agora (FFmpeg, Node e o Python da pasta; leva alguns minutos e usa o
Homebrew). Sim: rode `<destino>/Ferramentas/caixa/instalar.sh` em segundo plano e siga. Não: diga que dá para rodar
depois. Ponte e Media Resolver são opcionais: só cite que existem (o `LEIA-ME.md` explica).

## 4. As pastas na barra lateral

A barra lateral do app agrupa as sessões pelo repositório Git, não pela subpasta: todas as áreas caem no mesmo grupo
`produtora-do-futuro`. Para cada área ter a sua pasta na barra lateral, o onboarding abre uma sessão de boas-vindas
em cada pasta de trabalho e a guarda numa seção com o nome da área.

**Confira se está no app**: carregue com o ToolSearch `select:mcp__ccd_session__start_session,mcp__ccd_session_mgmt__detach_session,mcp__ccd_sidebar__list_sections,mcp__ccd_sidebar__create_section,mcp__ccd_sidebar__move_sessions`.
Se não vierem, é o terminal (lá não há barra lateral): diga que as pastas estão prontas e que basta abrir o Claude
Code em cada uma; pule para o passo 5.

**Avise antes de abrir**, em uma frase: vão aparecer na barra lateral uma pasta por área, cada uma com a sua sessão,
e o app pode pedir para confiar em cada pasta (é só aceitar).

Pastas, nesta ordem: `<destino>` (só se for outro endereço; se for aqui mesmo, esta sessão já está nela),
`Projetos/`, cada pasta de `Ferramentas/areas.tsv` e `Gestão de Arquivos/` (fica fora do `areas.tsv` por não ter
operador, mas é área e ganha a sua pasta). Para cada uma, `start_session` com:
- `initiation`: `"user_asked"`, `context`: `"fresh"`, `cwd`: o caminho completo da pasta, `use_worktree`: `false`;
- `title`: `"<Nome da pasta> · boas-vindas"`; `model`: um Sonnet;
- `prompt`: "Esta é a sessão de boas-vindas desta pasta da Produtora Rolandinho. Leia o documento-mãe da raiz e todos
  os documentos desta pasta (o CLAUDE.md, o do operador e o do revisor, quando existirem). Depois:
  1. Apresente em até cinco linhas o que esta área faz, quem opera e quem revisa, e como pedir um trabalho aqui.
  2. Diga o que ainda falta na documentação desta área: seções vazias ou marcadas '(a documentar)', documento de
     operador ou de revisor que não existe, e o que o operador precisaria saber para trabalhar sem perguntar.
  3. Faça as perguntas gerais que preencheriam essas lacunas para o operador, uma lista curta e numerada: o que é
     inegociável, o que a casa não faz, o costume e as referências de gosto da área. Só perguntas gerais, que valem
     para todo projeto, nunca sobre um projeto específico.
  Não altere nada antes das respostas. Quando a pessoa responder, registre cada resposta, curta, na seção certa do
  documento desta área (Inegociáveis, Não fazemos, Costume / Gosto e referências) e mostre o que escreveu. Pergunta
  sem resposta continua como lacuna.";
  Para `Gestão de Arquivos/`, acrescente ao fim do `prompt`: "Esta área não tem operador nem revisor e não entra no
  Ferramentas/areas.tsv, de propósito: ela é o conjunto de regras sobre os arquivos depois da aprovação, quem segue é
  o operador de cada área, e o cadeia já a inclui em toda lista. Não aponte isso como lacuna nem sugira criar esses
  documentos ou a linha no areas.tsv. As lacunas dela são só as seções do CLAUDE.md (Inegociáveis, Não fazemos e
  Opções: a padrão e as alternativas), e as respostas vão para lá.";
- `background`: "Primeira vez da Produtora Rolandinho nesta máquina. O onboarding abre uma sessão em cada pasta para
  ela aparecer na barra lateral do app; esta sessão apresenta a área, aponta o que falta documentar e pergunta o que
  falta saber para o operador."

Assim que cada uma começar:
1. `detach_session` com o id dela (sem isso ela fica aninhada nesta sessão);
2. a seção da área: procure em `list_sections` uma seção `manual` com o nome da pasta e, se não houver, crie com
   `create_section` (nome = o nome da pasta, como `Ilha de Edição`);
3. `move_sessions` com a sessão para essa seção.

Se uma pasta for recusada (a pessoa não confiou nela), siga com as outras e diga qual ficou de fora.

## 5. Fechar

- Grave `<destino>/.ferramentas/.onboarding` com a data e o endereço escolhido.
- Diga, curto: onde a produtora ficou, quais sessões abriram na barra lateral, se a caixa de ferramentas foi
  instalada, e que o primeiro projeto começa numa sessão em `Projetos/` pedindo "cadastra um projeto".
- Se a produtora foi para outro endereço, lembre que esta sessão continua na pasta antiga: o trabalho segue nas
  sessões novas.
