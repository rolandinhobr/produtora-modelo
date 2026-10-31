# Trabalho em multiagente

Toda tarefa da produtora, de um cadastro a uma entrega inteira, é pensada como trabalho de uma equipe de agentes: para
andar mais rápido e gastar menos tokens, **sem perder nada de qualidade**. Não existe receita fixa. Quem recebe a
tarefa decide, tarefa a tarefa, quais agentes chamar e como organizá-los, usando os critérios daqui.

## Inegociáveis

- **Qualidade primeiro.** Se dividir piora o resultado (perde contexto, quebra a unidade de estilo, gera pedaços que
  não conversam), não divide. Economia que gera retrabalho não é economia.
- **Toda tarefa passa pela deliberação** (abaixo), mesmo quando a resposta é "faço sozinho".
- **A estrutura se pergunta ao dono antes de tocar a tarefa.** Quando a tarefa vai ser dividida (agente ajudante,
  sessão, Codex, nuvem, PC), a sessão mostra a estrutura completa e espera o sim antes de abrir qualquer coisa:
  quantos agentes ou sessões, de qual área e com qual papel (operador ou revisor, com a cadeia de qual área), em qual
  pasta abrem, o modelo e quantas rodadas de revisão. A pergunta deixa ele corrigir item por item (de preferência pela
  ferramenta de pergunta), e silêncio não vale como sim. Só a tarefa que a sessão faz sozinha, sem abrir nada, segue
  com o aviso de uma linha.
- **Quem executa recebe a cadeia do script** (`Ferramentas/cadeia`), nunca um resumo de memória, e diz na volta
  quais documentos leu.
- **Quem faz não se revisa.** O revisor é um agente separado, de contexto limpo, que não viu o raciocínio do
  operador, e usa um modelo pelo menos tão capaz quanto o do operador.
- **Trabalho delegado a outra área nasce em Opus, esforço Médio.** Vale para o agente ajudante e para a sessão aberta
  na pasta da área: modelo Opus e esforço `medium` já na abertura. Se a ferramenta não deixar abrir nesse nível (a
  sessão nova não passa do esforço de quem abre), suba o esforço logo depois de abrir, antes do trabalho começar.
- **A sessão principal decide e integra.** Ajudantes trazem material, propostas e pareceres; decisão estética,
  costura final e conversa com o dono ficam com a sessão que recebeu a tarefa.
- **Antes de abrir agentes**, `pc lembrete delegacao`: um modo da Ponte ligado pode mandar a parte
  para o Codex, a nuvem ou o PC.

## A deliberação

Antes de começar, a sessão responde para si, em poucas linhas:

1. **O que dá para separar?** Partes que não dependem uma da outra e não escrevem nos mesmos arquivos.
2. **O que é mecânico e o que é gosto?** Mecânico: buscar, ler muito, transcrever, medir, extrair quadros, converter,
   conferir lista. Gosto: roteiro, corte, ritmo, direção de arte, mixagem, parecer de revisão.
3. **Quanto contexto cada parte pede?** O que depende da conversa inteira fica na sessão (ou num agente bifurcado
   dela). O que cabe num briefing curto vai para um agente novo.
4. **Compensa?** Abrir um agente custa o briefing e a leitura da cadeia. Tarefa de poucos passos, ou cujo contexto a
   sessão já tem, se faz ali mesmo.

Tarefa grande ou nova, em que a própria divisão não é óbvia: a sessão pode delegar a deliberação a um agente de
planejamento, que devolve a estrutura proposta; a sessão confere, ajusta e segue.

A estrutura escolhida vai para o dono como pergunta, antes do trabalho ("roteiro aqui; transcrição e quadros num
ajudante Sonnet; revisores de edição e áudio em paralelo, Opus: pode ser?"), e o trabalho só começa com o sim dele
(ver Inegociáveis). Ela não é fixa: se no meio aparecer uma parte separável, ou a divisão se mostrar ruim, a mudança
volta a ele como pergunta antes de abrir o que for novo.

## Cardápio de estruturas

Ponto de partida, não receita. Combinar é normal (uma esteira com etapas paralelas dentro).

| Estrutura | Quando | Exemplo |
|---|---|---|
| **Sozinho** | Tarefa curta, contexto já na sessão, ou peça que perde unidade se dividida | Ajustar uma fala do roteiro |
| **Batedor** | É preciso ler ou procurar muito e só interessa a conclusão | Achar em quais entregas um asset aparece |
| **Paralelo independente** | Partes sem dependência entre si | Revisores das áreas (`REVISOR-GERAL.md`); pedidos a áreas diferentes |
| **Material uma vez** | Vários agentes precisariam da mesma preparação | Transcrição, quadros e medições em `revisao/vN/material/` |
| **Esteira** | Etapas em sequência, cada uma consome a anterior | Transcrever → marcar trechos → montar linha do tempo → render |
| **Operador + revisor** | Toda peça que vai ao dono | O operador da área faz; um revisor de contexto limpo cobra |
| **Propostas concorrentes** | Decisão criativa aberta, vale ver caminhos diferentes | Três aberturas de roteiro; a sessão compara e o dono escolhe |
| **Sessão própria** | Trabalho longo de uma área DEDICADA, ou o dono pediu | Sessão aberta na pasta da área e posta no grupo "Produtora · <Área>" (`CLAUDE.md`, "Onde abrir a sessão de uma área") |
| **Fora do Mac** | Um modo da Ponte está ligado, ou o trabalho é pesado | Codex no mecânico e verificável; nuvem; PC para render e transcrição |

## Economia sem perder qualidade

- **Modelo por tipo de trabalho**: gosto, decisão e revisão no modelo mais capaz; busca, leitura, conferência e
  tarefa mecânica de apoio num modelo menor. O trabalho que uma área recebe do projeto não entra nessa economia:
  é sempre Opus, esforço Médio.
- **Briefing curto e completo**: o que fazer, a lista da cadeia, os caminhos dos arquivos, como é o "pronto" e o
  formato da volta. Não cole o que o agente pode ler sozinho.
- **Volta em conclusão, não em despejo**: resultado, caminhos e dúvidas. Arquivo grande fica no disco e volta como
  caminho.
- **Gerar uma vez**: o que mais de um agente usa é gerado uma vez e compartilhado.
- **Não refazer o delegado**: a sessão espera o resultado em vez de fazer a mesma busca, e confere antes de passar
  adiante.
- **Continuar quem já sabe**: um ajuste vai para o mesmo agente, não para um novo que teria de reler tudo.
- **Orquestração grande** (workflow com muitos agentes) só quando o dono pede; o normal são ajudantes avulsos.

## Não fazemos

- Dividir por dividir, para parecer rápido.
- Picotar uma peça criativa entre agentes sem uma passada final de uma mão só.
- Dois agentes escrevendo nos mesmos arquivos ao mesmo tempo.
- Passar ao dono o que um ajudante devolveu sem conferir.
- Revisor que lê o parecer de outro antes de escrever o seu.

## Costume

Quando uma estrutura funcionou bem (ou mal) numa aprovação, a Lição de Casa registra no nível certo, quase sempre no
projeto ("nesta série, a revisão de áudio corre em paralelo com a de edição"). Este documento só ganha regra nova
quando ela vale para a produtora inteira.
