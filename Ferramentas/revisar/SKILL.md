---
name: revisar
description: Abre a revisão de vídeo da Produtora Rolandinho no painel do navegador, com duas abas. Revisão é para anotar (desenho sobre o quadro e comentários por timecode); Editor é para mexer no corte com os assets separados, e o Claude só o prepara quando o dono pede. Depois lê o que ele marcou ou mexeu. Use quando ele pedir para revisar ou aprovar um vídeo, disser "abre a revisão", "quero marcar coisas no vídeo", "abre o editor", "terminei a revisão", ou quando o vigia da revisão acordar a sessão.
---

# /revisar [caminho do vídeo] · [ler]

`<revisar>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), que fica em
`Ferramentas/revisar/` da produtora:
- `revisao/`: página e servidor da revisão (só Python 3), porta 8766. Feita por Lucas (@apenasnuvens), ver `LEIA-ME.md`.
- `editor/`: o editor (o corte em faixas de imagem, voz, trilha, efeitos), comando `editor/bin/editor`, porta 4760.
  Guia completo em `editor/GUIA.md` (seção "The editor view"); formato da linha do tempo em `editor/PLAN.md`.
- `vigia.py`: espera a página chamar e sai, para a sessão acordar.
- `montar_editor.py`: linha do tempo básica a partir de um vídeo pronto.

**Dentro da produtora, a revisão mora na entrega**: `Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>/revisao/<versão>/`
(ex.: `revisao/v4/`), passada na URL como `destino`, e o caminho vai para o `ENTREGA.md` (Versões e revisões). Nada
de projeto em `~/EDIT_WORK` (Gestão de Arquivos, o dono 28/10/2026). Só vídeo fora da produtora usa
`~/EDIT_WORK/<SLUG>/revisao/` (ou `~/EDIT_WORK/_revisao/<ID>/` sem SLUG). Os avisos ao vigia e o `ultima.json`
ficam sempre em `~/EDIT_WORK/_revisao/`.

## Modo 1 · abrir (padrão)

1. **Vídeo**: argumento explícito > vídeo em discussão > mp4 mais recente do projeto. Precisa ser h264/aac (o painel
   não decodifica HEVC/ProRes). SLUG = nome curto do projeto, sem espaços, **com a versão** quando o arquivo tem sempre
   o mesmo nome (ex.: `ligaai-ep03-v08`): a sessão é slug + nome do arquivo, e sem a versão a prévia nova abre com os
   comentários da rodada anterior.
2. **Servidor**: `preview_start` com o nome `revisar`, do `.claude/launch.json` da pasta da sessão. Se não existir,
   acrescente (mesclando, sem apagar as outras): `{"name": "revisar", "runtimeExecutable": "python3", "runtimeArgs":
   ["<revisar>/revisao/server.py", "--port", "8766"], "port": 8766}`.
3. **Navegue** o painel para `http://localhost:8766/?video=<caminho absoluto URL-encoded>&slug=<SLUG>&destino=<pasta
   da revisão na entrega, URL-encoded>` e confira com um screenshot que o vídeo carregou. Sem `video`, a página mostra
   um seletor. Fora da produtora, sem `destino`.
4. **Ligue o vigia** em segundo plano (Bash com `run_in_background`): `python3 <revisar>/vigia.py --slug <SLUG>`
   (o mesmo SLUG da URL), mais `--edits <edits.json>` para cada editor aberto nesta revisão. Sem `--slug` ele pega o
   aviso de qualquer revisão e rouba o de outra sessão que esteja com revisão aberta; com ele, os avisos das outras
   ficam na fila para elas. Quando ele sair, a sessão acorda com uma linha JSON: siga "Quando o vigia acordar". Depois
   de agir, ligue de novo, sempre com o `--slug`, até a revisão fechar.
   **Versão nova depois de pedido de ajuste:** antes de abrir, grave `mudancas.json` na pasta `destino` da revisão, uma lista
   `[{"t": 508.8, "fim": 530.9, "texto": "Banguela: fala e cena novas"}]` em segundos do vídeo que vai abrir. O painel desenha
   cada mudança em âmbar na linha do tempo, com um botão que leva até ela. Conte os tempos desta versão: fala nova empurra tudo o que vem depois.
5. **Explique** em 3–4 linhas: pausa, desenha, escreve, Enter; `[`/`]` marcam início e fim de um trecho; a decisão é
   o botão no topo; "Enviar para o Claude" fecha a rodada; a aba Editor só é preparada se ele pedir, e leva alguns
   minutos. Depois não mexa no painel.

## Quando o vigia acordar

| `tipo` | O que fazer |
|---|---|
| `revisao_enviada` | Modo 2 |
| `editor_pedido` | Modo 3 (o campo `estado` é o arquivo de estado do editor) |
| `editor_enviado` | Modo 4 |
| `alternativas_pedidas` | Modo 5 (o campo `pedidos` traz um arquivo por clipe) |
| `tempo_esgotado` | Ligue de novo só se a revisão ainda estiver aberta |

## Modo 2 · ler a revisão (`/revisar ler`, ou o vigia)

1. Acordado pelo vigia, leia o `md` do aviso (o resumo desta revisão). Sem o vigia, leia
   `~/EDIT_WORK/_revisao/ultima.json` (ponteiro para a revisão enviada por último, que pode ser de outra sessão:
   confira o `slug`) e o `revisao_<ID>.md` que ele aponta. O `.json` ao lado é a fonte de verdade (coordenadas
   0–1, `t`/`t_fim` em segundos, `frame`).
2. **Olhe cada still** com desenho (`stills/<ID>/<comentario>.jpg`, com o desenho e o timecode queimados).
   Círculo = "isto aqui"; seta = "para cá / isto".
3. Traduza cada comentário numa mudança concreta (timecode, o quê, como), mostre a lista e **comece a executar na
   mesma hora, sem pedir confirmação**: as notas são pedidos dele. Pergunta só com dúvida válida ou contradição importante ("Só quando tiver uma dúvida válida ou alguma contradição
   importante"), e sem parar o resto.
4. A decisão manda: Aprovado → rotina de aprovação da área (e, no fim, a Lição de Casa). Com ajustes → aplica e
   gera nova versão. Nova versão → volta ao corte.

## Modo 3 · preparar o editor (só quando ele clica)

Nada do editor roda antes do clique: quem só usa a revisão não paga esse esforço. Depois do clique, o objetivo é o
corte com os assets **o mais separados possível**: cada plano, cada fala, cada trilha e cada efeito sonoro como um
clipe próprio, com id estável (`plano.porto`, `nar.04`, `mus.tema`, `sfx.porta.2`).

1. Avise no chat, em uma linha, que começou, e grave no arquivo de estado
   `{"estado": "preparando", "mensagem": "<o que está fazendo>"}`: a aba mostra a mensagem.
2. **Levante o que existe** (só leitura, rápido). No projeto do vídeo, procure de onde a montagem saiu: EDL ou JSON
   de montagem do pipeline, composição em HTML, linha do tempo do DaVinci, pastas de voz, trilha
   e SFX, planos renderizados, a mixagem e os stems, se houver.
3. **Aproveite o que existe, sem perguntar:** separe o que já está separado no projeto e respeite os blocos como eles
   vêm. Uma sequência de animação que chegou pronta, num bloco só, entra como um clipe só; os efeitos, a trilha e a
   voz em volta dela, que costumam ter arquivo próprio, entram cada um no seu clipe. Achar os arquivos, ler as
   posições e dispor na linha do tempo é trabalho leve: faça direto. Destrinchar um bloco pronto (renderizar as
   camadas de uma animação, por exemplo) só quando o dono pedir.
   - **Pergunte só quando a separação básica depende de trabalho pesado**, isto é, quando não existe arquivo
     separado e seria preciso refazer assets. Por exemplo: só existe a mixagem final e separar voz, trilha e efeitos
     pede IA; ou o corte só existe dentro do DaVinci e precisa ser reexportado; ou passa de ~10 min de máquina. Grave
     `{"estado": "pergunta", "mensagem": "<resumo em uma linha>"}` (a aba avisa que a decisão está no chat) e
     pergunte uma vez: o que vai refazer, por quê, quanto tempo leva, onde roda (`pc onde`, se a Ponte estiver configurada) e o que dá para abrir já.
     Só faça com o sim dele.
   - **Misto:** abra já com o que é leve e pergunte só a parte pesada.
4. **Monte o `timeline.json`** (schema `super-parallax/timeline/1`; formato em `editor/PLAN.md`; o `proxy` é
   `{"video": "<caminho>"}`): faixa `picture` com cada plano (`src` = o render dele), `narracao` com cada fala,
   `musica`, `sfx` com cada efeito em clipe próprio, e `markers`. O que não deu para separar fica numa faixa
   `restante`, com o nome dizendo o que tem dentro. Se o projeto tem script de plano, ligue pelo adapter
   (`superparallax.json` com `timeline` e `plan`), para as mudanças dele valerem sozinhas (`editor/GUIA.md`,
   "How a project plugs in").
   - **Modo básico** (só o vídeo pronto, e o dono não quer o trabalho pesado agora):
     `python3 <revisar>/montar_editor.py <vídeo> --saida <pasta da revisão>/editor`. Separa os planos pela detecção
     de cena e deixa o som numa faixa só.
5. **Abra**: `<revisar>/editor/bin/editor edit open <timeline.json> --no-browser`. A primeira linha é a URL.
6. Grave `{"estado": "pronto", "url": "<URL>", "timeline": "<caminho>", "modo": "projeto" | "básico"}` no arquivo de
   estado. A aba Editor abre sozinha. No chat, diga em poucas linhas o que ficou separado e o que não.
7. Ligue o vigia de novo com `--slug <SLUG> --edits <pasta da timeline>/edits.json`.
8. Se falhar: `{"estado": "erro", "mensagem": "<o que houve, curto>"}`. A aba oferece tentar de novo.

## Modo 4 · o que ele mexeu no editor

`<revisar>/editor/bin/editor edit inbox <pasta da timeline>` dá o resumo e marca a rodada como lida.
- Modo projeto: o plano já aplicou as mudanças. Olhe as consequências (sobreposições, um corte que andou), renderize
  de novo o que ficou desatualizado.
- Modo básico: as mudanças são uma marcação sobre o vídeo pronto. Traduza cada uma numa mudança no corte de verdade
  e execute sem pedir confirmação, como no Modo 2.

## Modo 5 · alternativas de um som (botão "Encontrar alternativas")

Num clipe de áudio do editor, o dono pede alternativas. O pedido fica em `<pasta da timeline>/alternativas/<clipe>.json`
com `clip`, `faixa`, `label`, `src`, `from`, `to` e `mais` (true quando ele pede mais, com as anteriores em
`candidatos`). A página só lê esse arquivo: tudo o que você grava nele aparece lá sozinho.

1. Grave `"estado": "buscando"` (e uma `mensagem` curta) no arquivo, e avise no chat em uma linha.
2. **Entenda o que o som faz na peça:** a faixa (trilha, efeito, voz), o rótulo, o trecho usado (`from`/`to`), o
   nome e os metadados do arquivo original, a ficha do projeto. A alternativa cumpre a mesma função; não é um gosto
   novo. Se a função não estiver clara, pergunte no chat antes de buscar.
3. **Busque nos bancos de áudio disponíveis nesta sessão** (conectores de trilha e de efeitos) e nas pastas de assets
   do projeto. Respeite as condições de cada banco: se um deles pede uso (publicidade, monetização, patrocínio),
   pergunte uma vez por projeto e anote na ficha. Voz: alternativas são outras tomadas da mesma fala no material do
   projeto, não um som de banco.
4. **Baixe de 4 a 6 candidatos** para `<pasta da timeline>/alternativas/<clipe>/` (convertidos para WAV 48 kHz se o
   formato não tocar no navegador). Para trilha, aponte em `from` o trecho que mais combina com o original, para a
   alternativa já soar no lugar certo.
5. Grave o arquivo com `"estado": "pronto"` e `candidatos`: uma lista de `{src (caminho absoluto), from, titulo, fonte,
   licenca, link, nota (por que serve, em uma linha)}`. Em `mais`, mantenha os anteriores e acrescente os novos. Se
   falhar: `"estado": "erro"` e `mensagem`.
6. Ligue o vigia de novo (`--slug <SLUG> --edits <edits.json>`). Na página, o dono cicla entre as alternativas
   (cada uma toca no lugar do original, com o mesmo comprimento) e escolhe. A escolha vira a edição `src` (com `src_from`) do clipe, como qualquer outra mudança.
7. Quando a troca chegar no Modo 4: aplique no corte de verdade e registre o crédito e a licença do som no `ENTREGA.md`.

## Levar o corte para outro editor (um processo por programa)

Só quando pedirem. Cada programa tem o seu pacote; se o pedido não disser qual, pergunte: Premiere ou DaVinci
Resolve. Os comandos são `<revisar>/editor/bin/editor edit export <timeline.json> [--for resolve]`, ou `edit share`
com as mesmas opções para mandar um link do Drive. Detalhes em `editor/GUIA.md` ("Export for Premiere and Resolve").

**De onde sai o `timeline.json`.** Do Editor (Modo 3) ou do script que monta a peça. Peça montada por script grava a
linha do tempo junto do mp4, a cada versão, e o pacote sai num comando, sem montar XML à mão: cada plano e cada parte
como clipe com a mídia de origem e o quadro de entrada que o render usou, pretos como `black`, cartela e título como
imagens (o título numa faixa `overlay`, por cima), fades e fusões, o som em faixas (cada som no seu lugar quando a mix
solta os arquivos, senão os stems no ganho que bate com a mix) e o mp4 e a mix desligados para comparar (formato em
`editor/PLAN.md`, "Cuts assembled by a script"). O primeiro foi o `montar_cena.py` do piloto do um projeto anterior
(`<saída>_timeline/timeline.json`; `--so-timeline` grava só a linha do tempo de um mp4 que já existe ou de uma
variante). Essa linha do tempo serve ao pacote: o Editor da revisão não a liga às edições, e as fontes em ProRes não
tocam no navegador.

**Pacote para colega**
1. **Pasta:** dentro da entrega, `EDIÇÃO/<ENTREGA>/<PROGRAMA> - PROJETO COMPARTILHADO/` (ex.: `PREMIERE - PROJETO
   COMPARTILHADO`), link para a pasta de mesmo nome em `EDIÇÃO/<ENTREGA>/` no Drive, como a `saida/` (Gestão de
   Arquivos; o `trabalho/` não, que fica no disco até a aprovação). A mídia que o XML usa e mora no `trabalho/` é copiada
   para `media/` dentro do pacote, como manda o passo 2. Exporte direto nela: `edit export <timeline.json> --out "<pasta>" [--for resolve]`. O Drive
   sobe sozinho; conte os arquivos que faltam subir antes de passar o link.
2. **Mídia junta:** tudo o que o XML usa vai copiado para `media/`, numa pasta só, para religar uma vez. O export não
   apaga nada fora de `media/` e, dentro dela, só o que nenhum XML da pasta usa mais.
3. **Timelines paralelas, quando houver** (opção B, plano alternativo): uma linha do tempo por variante, cada uma
   pelo script com a troca, e todas exportadas juntas: `edit export <v5.json> <variante.json> --out "<pasta>"`. Sai um
   XML por variante com a mídia em comum, e o LEIA-ME lista todas. Nome da variante pelo que muda
   (`..._plano23_aberto`).
4. **Confira antes de passar:** a duração do XML igual à do mp4, os planos na ordem, os pretos e as fusões nos
   quadros certos, e todo arquivo citado dentro de `media/` (o `export.json` e o LEIA-ME mostram). Pretos, imagens,
   título por cima e fades por opacidade foram conferidos por programa contra o mp4, ainda não abertos num Premiere ou
   Resolve: avise o colega para mandar print se algo abrir diferente.
5. **O link:** quem libera é o dono. A pasta está no Drive dele; a sessão entrega o caminho e o resumo do que vai
   dentro, e o dono compartilha a pasta com quem ele escolher. Não mexa no compartilhamento do Drive nem rode `edit
   share` (que sobe uma cópia à parte e cria link de "qualquer pessoa com o link") sem ele pedir. Com o link na mão,
   anote no `ENTREGA.md` (Versões e revisões) o pacote, a pasta e para quem foi.

**Premiere** (testado no 2026)
1. `edit export` gera `premiere/` ao lado da linha do tempo: o XML, o `LEIA-ME.txt` e a `media/` toda junta.
2. Para quem recebe: Arquivo › Importar e escolher o XML. Se a mídia vier offline, religar pelo primeiro arquivo
   da `media/` (o LEIA-ME explica).

**DaVinci Resolve** (testado no 21.1)
1. `edit export --for resolve` gera `resolve/`: o mesmo XML, com pan em cada lado do estéreo (sem isso o Resolve
   toca tudo no centro), o `resolve_names.py` e um LEIA-ME próprio.
2. **Se o Resolve está neste Mac** e o dono quer que fique aberto nele: importe pelo conector do DaVinci
   (`MediaPool.ImportTimelineFromFile`), rode o conteúdo do `resolve_names.py` pelo `run_script` (nomes e cores das
   faixas e clipes) e confira as faixas e o som antes de dizer que está pronto.
3. **Se vai para outra pessoa:** mande a pasta (ou o link do `edit share --for resolve`). O LEIA-ME ensina a importar,
   religar a mídia e rodar o `resolve_names.py` no console do Resolve.
4. Limite que fica: o Resolve arredonda o início dos sons para o quadro, então um som pode cair até meio quadro
   (cerca de 20 ms a 24 fps) fora do lugar exato. Avise se o corte depende disso.

## Regras

- Nunca edite ou apague os arquivos de `revisao/` nem o `edits.json`: são do dono.
- O editor só é preparado quando ele pede. A revisão simples não espera por ele.
