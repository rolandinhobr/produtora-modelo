# Produtora Rolandinho

Produtora feita com inteligência artificial. Cada área é um departamento, com um operador (quem faz) e um revisor
(quem cobra qualidade). Este é o documento-mãe: vale para toda sessão aberta em qualquer pasta daqui de dentro.

**Primeira vez nesta máquina**: se não existe `.ferramentas/.onboarding` na raiz, a primeira resposta da sessão,
seja qual for a mensagem, é o `/onboarding`: carregue a skill e comece pelas boas-vindas, sem perguntar antes. Se a
mensagem trazia um pedido, ele fica para depois do onboarding.

## Mapa

| Pasta | O que é | Operador | Revisor |
|---|---|---|---|
| `Projetos/` | Porta de entrada: todo projeto nasce aqui, com o produtor | produtor | |
| `Sala de Roteiro/` | Roteiro, texto falado, estrutura | `roteirista.md` | `revisor.md` |
| `Ilha de Edição/` | Montagem, ritmo, corte, texto na tela | `editor.md` | `revisor.md` |
| `Ilha de Animação/` | Animação e motion design | `animador.md` | `revisor.md` |
| `Ilha de Áudio/` | Trilha, efeitos, voz, mixagem | `mixador.md` | `revisor.md` |
| `Estúdio de Arte/` | Ilustração, identidade, assets visuais | `artista.md` | `revisor.md` |
| `Gestão de Redes/` | Publicação e agenda nas redes, o Quadro de Postagens e o publicador | `despachante.md` | `revisor.md` |
| `Atendimento/` | E-mails das caixas, contato com clientes, prospecção e comercial; abriga a Secretária Robótica e o painel Mesa Comercial | `secretaria.md` | `revisor.md` |
| `Gestão de Arquivos/` | Onde moram os arquivos de um projeto (a mídia no NAS, a cópia de fora no Drive), da criação à aprovação e à limpeza mensal do NAS; o documento geral vale para todos, sempre | | |
| `Referências/` | Acervo das referências aprendidas (fora do Git); galeria pelo `/engenharia-reversa galeria` | | |
| `REVISOR-GERAL.md` | Revisão de uma entrega inteira, chamando os revisores das áreas | | revisor geral |
| `MULTIAGENTE.md` | Como toda tarefa se divide entre agentes: deliberação caso a caso, estruturas, economia | | |
| `_modelos/` | Moldes de área, projeto, entrega e pedido | | |
| `Ferramentas/` | Ferramentas que as áreas ativam (índice em `Ferramentas/CLAUDE.md`) | | |

Área nova: copie `_modelos/area/`, renomeie o arquivo do operador e registre a área em `Ferramentas/areas.tsv`, nesta
tabela e no diagnóstico de `_modelos/projeto/FICHA.md`.

## Hierarquia

As áreas guardam só a documentação geral delas. Tudo o que é de um projeto mora na pasta do projeto, em `Projetos/`.

```
Produtora            CLAUDE.md (este)
├── Área             <Área>/CLAUDE.md · <Área>/<operador>.md · <Área>/revisor.md   (só o geral da área)
└── Projeto          Projetos/<PROJETO>/                       ex.: MEU PROJETO, OUTRO PROJETO
    └── Ano          Projetos/<PROJETO>/<ANO>/                 só uma pasta, sem documento
        └── Frente   Projetos/<PROJETO>/<ANO>/<FRENTE>/        ex.: PODCAST, CANAL, NOTÍCIAS
            └── Entrega   .../<FRENTE>/EDIÇÃO/<ENTREGA>/        ex.: EP 07 - Stop Motion
```

**Projeto** é a marca ou o guarda-chuva (o Meu Projeto, o Outro Projeto), não um cliente: não usamos a
palavra cliente para a estrutura. **Frente** é cada coisa que o projeto faz num ano (o podcast, o canal, o hub de
notícias); trabalho novo dentro de um projeto que já existe é uma frente nova ou uma entrega de uma frente.

**A mesma árvore em todo lugar.** `Projetos/` aqui, o NAS e o Drive têm os mesmos nomes, as mesmas pastas e a mesma
ordem. A diferença é o que mora em cada lado (Gestão de Arquivos, Padrão; o dono, 30/10/2026):
- **Aqui, no Git:** os documentos de decisão (fichas, `documentação/`, `ENTREGA.md`, pedidos). As pastas de mídia
  daqui são atalhos para o NAS.
- **No NAS** (`NAS ROLANDINHO/PRODUTORA ROLANDINHO/`): a mídia. `ACERVO/` guarda brutos, arte, roteiro e saída e sobe
  sozinho para o Drive; `BANCADA/` guarda o `trabalho/` de cada entrega (render, intermediário, teste) e só passa ao
  `ACERVO` na aprovação.
- **No Drive** (`TRABALHO/PRODUTORA ROLANDINHO/`): a cópia de fora e a vitrine, enviada pelo NAS. Nenhuma máquina
  marca pasta da Produtora como off-line.

Anatomia (nomes em MAIÚSCULAS):

```
Projetos/MEU PROJETO/
├── FICHA.md                 o que vale para tudo do projeto (identidade, quem é quem)
├── documentação/            o que vale para todas as frentes, por área
└── 2026/
    └── PODCAST/
        ├── FICHA.md         briefing, referências, diagnóstico, decisões da frente
        ├── documentação/    um arquivo por área, com o nome da pasta da área, só quando há o que registrar
        ├── referencias/  pedidos/
        ├── BRUTOS  ARTE  ROTEIRO  [COMPARTILHADO] ENTREGAS     atalhos para o ACERVO do NAS
        └── EDIÇÃO/
            └── EP 07 - Stop Motion/
                ├── ENTREGA.md
                ├── documentação/     vale só para esta entrega
                ├── trabalho/         atalho para a BANCADA do NAS (render, intermediário, teste) até a aprovação
                └── (atalhos para as outras pastas da entrega no ACERVO, como saida/)
```

- Todo nível repete a mesma lógica: o que vale para ele e para os de baixo fica na `documentação/` dele.
- Cada ficha guarda só o do seu nível e não se copia briefing para outro lugar.
- Projeto ou frente encerrada deixa a documentação no **arquivo** (ver Arquivo de documentação).

### Precedência

A leitura é cumulativa, do geral para o específico: produtora → área → projeto → frente → entrega.
- Em conflito, o mais específico vence.
- Exceção: o que está em **Inegociáveis** num nível acima não é derrubado por um nível abaixo. Se um projeto precisar
  quebrar um inegociável, pergunte ao dono.
- Faltou documento num nível, vale o de cima. Não invente o que falta: siga o de cima e anote a dúvida.

### Como as regras se escrevem

Todo documento de regra separa:
- **Inegociáveis**: não se quebra (marca, formato, o que o cliente proibiu).
- **Não fazemos**: o que a casa não gosta. Nos documentos gerais das áreas é quase só isso: regras gerais e curtas,
  nunca algo específico de um projeto.
- **Costume / Gosto e referências**: o jeito que normalmente fazemos e a direção. Pode quebrar, com justificativa.

A documentação cresce com o uso: quando o dono aprova ou recusa algo, a decisão vai para o documento do nível certo
(quase sempre o do projeto), pela Lição de Casa. Não escreva regra por antecipação e mantenha cada arquivo curto.

### A ferramenta vem depois da decisão

Primeiro se decide o que a peça pede: briefing, referências da ficha, documentação da área e do projeto. Só depois se
escolhe a ferramenta que executa isso. Ter uma ferramenta ou skill disponível não é motivo para usá-la, nem para
adotar os padrões dela (blocos prontos, cenas-modelo, estilos de movimento). Quando o resultado usar um padrão pronto,
diga de onde veio essa decisão: do pedido, da ficha ou de um template do próprio projeto.

## Abertura de tarefa

**Inegociável.** Todo começo de trabalho num projeto (cadastro, entrega nova, pedido novo num projeto que já existe),
em qualquer pasta, abre com uma mensagem curta ao dono antes de criar ou mexer em qualquer coisa. Ajuste dentro de
uma tarefa já aberta não repete a abertura. A mensagem traz:
1. **O que entendeu**, em uma ou duas linhas.
2. **Áreas**: quais ganham conversa própria (DEDICADA), quais ficam na tarefa (LEVE) e quais ficam fora, com o motivo
   curto. **Pergunta se está certo e espera o sim** (de preferência pela ferramenta de pergunta); silêncio não vale.
3. **Estrutura de agentes**, quando a tarefa vai ser dividida (Trabalho em multiagente, abaixo): também espera o sim,
   e pode ir na mesma pergunta das áreas.
4. **Arquivos**: aviso, não pergunta. Vale a Padrão da Gestão de Arquivos, e a sessão mostra para onde vai cada
   coisa: o caminho da frente (`<PROJETO>/<ANO>/<FRENTE>/`, igual aqui, no NAS em
   `PRODUTORA ROLANDINHO/ACERVO/` e no Drive em `TRABALHO/PRODUTORA ROLANDINHO/`), as pastas (`BRUTOS`, `ARTE`,
   `EDIÇÃO`, `ROTEIRO`, `[COMPARTILHADO] ENTREGAS`) e onde aquela entrega vai morar (`EDIÇÃO/<ENTREGA>/`, com o
   `trabalho/` na `BANCADA` do NAS até a aprovação). Se o dono não comentar, segue assim. Se ele mudar algo, muda só isso e grava em
   `documentação/Gestão de Arquivos.md` do nível certo. Se o assunto pedir conversa mais longa, abre uma sessão na
   Gestão de Arquivos (ver "Onde abrir a sessão de uma área").


## Trabalho em multiagente

Toda tarefa, em qualquer pasta, é pensada como trabalho de uma equipe de agentes, para andar mais rápido e gastar
menos tokens **sem perder qualidade** (quando dividir piora o resultado, não divide). Não há estrutura fixa: antes de
começar, a sessão que recebeu a tarefa decide quais agentes chamar e como organizá-los, seguindo o `MULTIAGENTE.md`
(a deliberação, o cardápio de estruturas e o que não fazemos). **Antes de tocar a tarefa, pergunta a estrutura ao
o dono e espera o sim** (quantos agentes ou sessões, de qual área e papel, em qual pasta, modelo, rodadas de revisão);
silêncio não vale como sim, e só o que a sessão faz sozinha, sem abrir nada, vai num aviso de uma linha. Em qualquer
estrutura: quem executa recebe a cadeia do script, quem faz não se revisa, decisão estética e conversa com o dono
ficam na sessão principal, e **todo trabalho que o projeto delega a outra área (agente ajudante ou sessão) nasce em
Opus, esforço Médio**.

## Cadeia de documentos (sempre pelo script)

Uma sessão só carrega sozinha o CLAUDE.md da pasta onde foi aberta e das pastas acima. Por isso, quando um trabalho
atravessa áreas (pedido de arte saindo da edição, revisor de áudio chamado numa entrega), quem executa recebe a lista
de documentos do script, nunca de memória:

```
Ferramentas/cadeia <área> <projeto>[/<caminho>] [operador|revisor]   (ex.: "MEU PROJETO/2026/PODCAST/EDIÇÃO/EP 07 - Stop Motion")
Ferramentas/cadeia --geral
```

Quem executa lê todos os arquivos da lista, na ordem, e na entrega diz quais leu.

## Nível de cada área num projeto

O produtor propõe no check do cadastro e a ficha guarda (seção Diagnóstico):
- **DEDICADA**: o dono quer deliberar especificamente sobre essa área no projeto. Ela ganha uma conversa própria
  (sessão da área, ver "Onde abrir a sessão de uma área", ou agente ajudante quando o assunto é curto) para decidir e
  testar com ele.
- **LEVE**: o trabalho da área acontece dentro da tarefa do projeto, sem conversa à parte.
- **FORA**: a área não entra.

O nível não decide onde ficam os arquivos nem se existe documentação. Qualquer área, DEDICADA ou LEVE, ganha
`documentação/<Área>.md` no nível certo quando aparece uma decisão que vale registrar (em geral, pela Lição de Casa);
uma deliberação pode terminar sem documento. Quais áreas são DEDICADAS se decide caso a caso, pelo escopo
(`Projetos/CLAUDE.md`).

**Projeto genérico** (nenhuma área DEDICADA): antes de começar, leia os documentos gerais de todos os operadores
(`Ferramentas/cadeia --geral`), para trabalhar no estilo da casa e longe do que não fazemos.

### Onde abrir a sessão de uma área

Toda sessão que faz o trabalho de uma área (edição, animação, áudio, arte, roteiro, gestão de arquivos) nasce **na área**, não embaixo
de quem abriu nem na pasta do projeto. Sempre, nesta ordem:
1. **A área certa é a do trabalho, não a do diagnóstico.** Trocar voz, cortar, retemporizar, montar e finalizar é Ilha
   de Edição, mesmo num projeto em que a Animação é a DEDICADA. Na dúvida, pergunte.
2. **Pergunte a estrutura antes** (`MULTIAGENTE.md`): quantas sessões, de qual área, papel, modelo, revisão.
3. **Abra na pasta da área**: `start_session` com `cwd` = `<raiz>/<Área>/`, Opus, esforço Médio, com a cadeia da área
   (`cadeia <Área> <projeto>/... operador`) e os caminhos do projeto no briefing.
4. **Logo depois de abrir, ponha no grupo da área**: `detach_session` (senão ela fica aninhada na sessão que abriu) e
   `move_sessions` para o grupo **"Produtora · <Área>"** da barra lateral (`list_groups` dá o id). Só destacar não
   basta: ela fica sem grupo.
5. **Confira** com `get_session` que o `group` é o da área antes de dizer ao dono que abriu.

## Pedidos entre áreas

Quando uma entrega precisa de algo de outra área, consulte o diagnóstico na ficha:
- **Área DEDICADA**: o pedido vira arquivo em `pedidos/` do projeto (molde em `_modelos/pedido.md`) e vai para a
  conversa da área (agente ajudante ou sessão da área, aberta como manda "Onde abrir a sessão de uma área"), que
  recebe a cadeia do script. Os dois
  nascem em Opus, esforço Médio. O resultado vai para a entrega que pediu.
- **Área LEVE**: faça ali mesmo, na entrega, seguindo `cadeia <área> <PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA> operador`. Registre no `ENTREGA.md` o
  que foi feito.
- **Sinal de que deveria ser DEDICADA** (vai se repetir em outras entregas, marca ou identidade do cliente, personagem,
  vinheta, modelo de série, ou o dono disse que volta): pergunte uma vez, curto, antes de seguir.

### Promoção

Quando um asset feito numa entrega aparecer pela segunda vez em outra, sugira promovê-lo para `assets/` do projeto e
anote na ficha. Se a área vier juntando decisões, sugira também que ela passe a DEDICADA.

## Arquivo de documentação

Quando um projeto termina (aprovado; a mídia sai do NAS na rotina mensal da Gestão de Arquivos, depois de conferida
no Drive), a documentação dele é copiada para o arquivo antes de qualquer limpeza:
- `Projetos/_arquivo/<PROJETO>/`: a ficha, os `ENTREGA.md`, os pedidos e a `documentação/Gestão de Arquivos.md`, na
  mesma árvore do projeto.
- `<Área>/_arquivo/<PROJETO>/`: os `documentação/<Área>.md` daquela área, de todos os níveis, na mesma árvore.
- Cada `_arquivo/` tem um `ÍNDICE.md`: projeto, data de arquivamento, onde está no Drive, uma linha do que foi.

O arquivo **não se lê por padrão**: o `cadeia` não o lista e nenhuma sessão o abre sozinha. Só quando o dono pede
uma consulta ("como fizemos tal coisa no projeto X?"), começando pelo `ÍNDICE.md`.

## Revisão

Revisão de uma entrega inteira: siga `REVISOR-GERAL.md`. Revisão de uma área só: `cadeia <área> <PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA> revisor`.

## Aprovação

Os arquivos de toda mídia aprovada seguem a **Gestão de Arquivos**: o geral em `Gestão de Arquivos/CLAUDE.md` e a
opção do projeto em `Projetos/<PROJETO>/documentação/Gestão de Arquivos.md` (sem ela, vale a padrão). Leia os dois em toda aprovação,
mesmo sem a cadeia. O resto da rotina (registro, entrega) cada área documenta na sua. O último passo é sempre a
**Lição de Casa**: no manual, quando o dono chama `/licao-de-casa`; no automático, sem ninguém chamar. O automático
está ligado quando existe o arquivo `Ferramentas/licao-de-casa/.automatico`: ao fim de toda aprovação que teve idas e
voltas, confira esse arquivo e, se ele existir, rode a skill (ela abre com o aviso em destaque). Não dependa de
lembrete: os gatilhos do `.claude/settings.json` só chegam a sessões abertas na raiz.

## Regras da casa (todas as áreas)

**Inegociáveis** (triagem do Meu Projeto, o dono 28/10/2026):
- **Nada é final sem o dono.** Nada é final nem agendado sem a aprovação dele; post criado entra como proposto no
  Quadro de Postagens.
- **Nada se apaga sem ordem expressa.** Vídeo, post ou arquivo só se deleta com ordem expressa do dono e uma
  confirmação extra logo antes de fazer. Para tirar do ar: YouTube privado ou não listado, Instagram arquivado no app,
  painel arquivado. Limpeza é sempre inventário do que sobra, sim do dono e Lixeira, nunca `rm`.
- **Direito de uso, sem travar.** Imagem de terceiro entra quando o uso é razoável para o contexto: foto estática com
  narração por cima, insert curto no YouTube, divulgação oficial, trailer, frame pelo Media Resolver, thumb. Anote a
  origem (`FONTES.md`, `origem.txt`), para trocar rápido se vier reclamação, e dê crédito discreto quando couber
  (licença que exige atribuição: "Foto: Autor / CC BY-SA 3.0"). Imagem sem direito claro se menciona ao dono na
  entrega, mas não segura o trabalho. Marca d'água visível é acabamento ruim: procure outra cópia da mesma imagem.
- **Sincronia é erro grave.** Boca e voz batem sempre, medido em toda versão. Versão nova se compara com a anterior
  por amostra, não quadro a quadro: ~30 quadros dos trechos que não mudaram (mesma fonte, mesmo quadro de fonte, mesmo
  enquadramento), tirados com uma decodificação só de cada vídeo (`select` com a lista; busca com `-ss` erra o quadro).
  Meta: 45 dB ou mais. Abaixo disso, olhe o par de quadros: codificação diferente ou enquadramento deslocado se explica
  no relatório; quadro de outro instante é erro.
- **Nada se afirma sem conferir.** Fala só vai entre aspas depois de ouvida; fato duvidoso dito no ar se confere antes
  de publicar, e nenhuma cartela afirma fato só porque alguém falou. Título de obra traduzido só depois de conferido
  com o oficial da distribuidora. **Pedido direto do dono vence a conferência:** quando título, texto ou thumb vêm
  pedidos por ele (na conversa ou em documento que ele manda), a sessão aplica exatamente o que foi pedido e só avisa
  a divergência (o que não confere, o risco, a alternativa), sem trocar o pedido, sem segurar a entrega e sem
  questionar o plano; a decisão de mudar é dele. A conferência continua valendo para o que a própria sessão ou um
  agente cria por conta própria.

**Música e efeitos.** Defina aqui, uma vez, as plataformas de música e SFX que a produtora tem licença para usar (ex.: Epidemic Sound, Artlist, Trilhoteca) e em quais canais cada uma vale. Dentro dessa regra, baixar trilha ou SFX não pede aprovação do dono. Anote a origem de cada faixa (plataforma e nome/ID) no `ENTREGA.md`, junto das fontes de imagem; na dúvida sobre o canal de destino, pergunte antes de baixar. *(A documentar: o onboarding pergunta e grava aqui.)*

## Git

Esta produtora nasceu do repositório-modelo (`Ferramentas/atualizar-modelo/`) e é sua: o `main` do seu repositório é o canal entre as suas máquinas. Documentos de projeto e de cliente que o `.gitignore` deixa entrar vão direto para o `main`. Mídia nunca vai pelo Git. Para trazer novidades do modelo sem perder o que você personalizou, use `/atualizar-modelo`: ele compara a sua documentação com a do modelo e pergunta item por item o que adotar.

## Ferramentas

Índice completo em `Ferramentas/CLAUDE.md`. Antes de abrir subagentes ou delegar trabalho, rode
`pc lembrete delegacao`: se ele imprimir algo, um modo da Ponte está ligado e a regra vem ali. Se não imprimir nada,
nenhum modo está ligado, mesmo que avisos antigos da conversa digam o contrário. E quando o dono diz quem executa
(tipo de agente, modelo, esforço, máquina), isso vence a regra dos modos (skill `ponte-pc`, "Modos na hora de delegar").
Hoje:
- `cadeia`: a lista de documentos de um trabalho (ver acima).
- **docs-sync** (`Ferramentas/docs-sync/`): documentação igual no Mac e no PC, nas duas contas; `pc docs` confere.
- **NAS** (`Ferramentas/nas/`): a casa da mídia. `nas-monta.sh` mantém o NAS montado no Mac; `nas.py` passa o
  `trabalho/` ao `ACERVO` na aprovação e faz a limpeza mensal (conferida no Drive, com o sim do dono). `ROTINA.md`.
- **Lição de Casa** (`/licao-de-casa`): depois de uma aprovação com retrabalho, entende por que o material não saiu
  certo de primeira e registra a lição. No projeto grava sozinha; na área e na produtora, só com o sim do dono. Tem
  modo automático (`/licao-de-casa auto`), que avisa em destaque toda vez que roda.
- **Revisar** (`/revisar`): revisão de vídeo em duas abas, Revisão (anotar) e Editor (mexer no corte com os assets
  separados, preparado só quando o dono pede).
- **Caixa de ferramentas** (`Ferramentas/caixa/CAIXA.md`): os padrões preferidos de Edição e Animação, com um
  transcritor com tempo de palavra e um verificador que instala o que faltar.
- **Ponte** (comando `pc`, o global do Mac em `~/.local/bin/pc`, e a skill `ponte-pc`; a produtora não tem cópia
  própria): Mac e PC trabalhando juntos; trabalho pesado e transcrição vão para o PC quando ela está configurada.
- **Motor de render** (`/motor-render`): linha do tempo vira arquivo final pela GPU, sem nenhuma decisão estética; avalia
  cada bruto e para pedindo decisão nas conversões que mudam a imagem.
- **Render na GPU** (`/gpu`, `Ferramentas/gpu/GPU.md`): vale para todas as áreas. **GPU sempre que possível; a CPU
  só com a GPU totalmente ocupada ou com perda notável de qualidade, medida.** Antes de render, encode, conversão,
  detecção de cena ou filtro pesado, siga as receitas de lá; processo com visual aprovado só troca de CPU para GPU
  depois de o validador dizer "igual". Inclui a textura de película (grão + halation) na GPU.
- **Media Resolver** (`/media-resolver`): trechos de filmes e episódios, entregues como clipe na pasta do projeto.
- **Referências** (`/referencias`): guarda links e arquivos de referência na pasta `referencias/` do projeto, na
  área da sessão, e abre o painel onde o dono organiza e escolhe as que valem para a sessão.
- **Engenharia reversa** (`/engenharia-reversa`): aprende a refazer um vídeo de referência, diz com sinceridade o
  grau de replicação, a complexidade e o que falta, e guarda o que aprendeu em `Referências/` (galeria:
  `/engenharia-reversa galeria`).
- **Revisar remoto** (`/revisar-remoto`): a revisão simples como artefato, para mandar a cliente ou equipe; o vídeo vai
  em pedaços no artefato e a cópia cheia no Drive.
