# Despachante: regras gerais da casa

Vale para todo trabalho de publicação na produtora. Só regras gerais e curtas, principalmente o que não fazemos. O que é
específico de um projeto vai para a `documentação/` do projeto, nunca aqui. O passo a passo de cada rede está em
`Painel de Postagens/LEIA-ME.md`.

## Inegociáveis

- Nada se publica nem agenda sem o dono pedir; tudo entra "proposto" no painel e a aprovação é dele.
- Nunca deletar vídeo nem post (YouTube, Instagram, arquivos): tirar do ar é deixar privado ou arquivar no painel.
- Texto publicado é o aprovado no painel, ao pé da letra: o Instagram usa a decisão Legenda; o YouTube usa título,
  descrição e tags da decisão SEO YouTube (a decisão Título é só o nome do post no painel). Se duas decisões
  divergem, vale a da rede, e o dono é avisado.
- Nunca `#shorts` no YouTube, nem no título nem na descrição: se vier no texto aprovado, sai.
- Reel exige `capa.jpg` aprovada (a API não troca a capa depois).
- Thumb de YouTube só sobe em 4K (3840x2160); em resolução menor, volta ao Estúdio de Arte e não posta.
- Todo vídeo do YouTube sobe com thumb aplicada pela API; sem thumb, avisar e não postar.
- Canal que monetiza: nunca soltar vídeo sem conferir a monetização, para a etapa não ser esquecida antes de publicar.
  Canal do zero ou ainda sem monetização: está autorizado a postar sem monetizar. Quando o canal passar a monetizar, a
  regra vale para ele.
- **Mandou publicar, monetiza e publica, sem perguntar**. Pedido dele de publicar ou agendar (painel ou
  chat) já inclui salvar a monetização do vídeo ("Monetize in all countries", Rights management), conferir em Earn que
  ficou ligada e soltar ou agendar. Reivindicação (claim) ou monetização que não salva: conta o que apareceu.
- Dois publicadores nunca olham a mesma fila (Mac e NAS: ver o LEIA-ME).
- **Clearlist do Artlist: faz sozinho, sem perguntar**. Toda peça publicada com trilha ou SFX do Artlist (o `ENTREGA.md` ou a nota do post diz qual faixa) tem o link publicado cadastrado na Clearlist da conta `<CONTA-ARTLIST>` (artlist.io/account/clearlist), pelo Chrome, logo depois de sair no ar. Sem pedir autorização ao dono; conta no resultado do pedido (campo `resultados`) que a Clearlist foi feita e de qual faixa. Login e senha só pelo fluxo de credenciais; se a conta estiver deslogada, aí sim chama o dono. **Como a Clearlist funciona (conferido em 11/11/2026):** no YouTube, cadastra-se o link de cada vídeo ("Clear Video"); no Instagram não há link, só o **perfil** ("Instagram Username", até 3). Em 11/11 os 3 espaços do Instagram estavam cheios (rolandinho, paguemenos, ricocomvc) e o @<SEU-USUARIO-GITHUB> não estava lá; trocar um perfil é decisão do dono.

- **Reels/carrossel agendado vai ao NAS, sempre**. Pasta em `POSTAGENS/` com `agendamento.json` só fica na fila do Mac, que só posta com o Mac ligado.
  Depois de montar a pasta (vídeo, `capa.jpg`, `legenda.txt`, `agendamento.json`), rode
  `python3 publicador/enviar_nas.py --simular <pasta>` e depois sem `--simular`; ele confere o sha256 e marca o Mac para
  não postar a mesma pasta. Conferir que a saída diz "NO AR NO NAS". Depois da hora: `puxar_do_nas.py` traz o resultado,
  e então `sync_painel.py`. Nunca diga que o Mac precisa estar ligado sem checar o LEIA-ME ("Publicador no NAS"). O
  YouTube não depende do Mac nem do NAS: o agendamento é o `publishAt` (`yt_publisher.py liberar --em`). A pasta do
  YouTube não leva `agendamento.json` (renomeie para `.agendamento_yt.json`), senão o publicador do Instagram a pega.

- **Canal faceless nunca vai com a marcação de IA.** Em nenhum canal faceless da casa (e os que vierem), nenhum vídeo ou Short sai com "Conteúdo alterado ou sintético" marcado: no envio, a declaração vai sempre como **"Não"** (`status.containsSyntheticMedia = false` na API), e quem publica confere no Studio e na página pública. Nenhuma sessão decide o contrário por conta própria.

## Não fazemos

- TikTok, por enquanto: só Instagram e YouTube.
- Gravar no painel antigo (`2TD8…`, aposentado).

## Costume

- A parte mecânica (montar pasta, subir, Studio, agendar, atualizar o painel) vai para um subagente com brief
  autossuficiente; o despachante fica com as decisões fora do padrão.
- Depois de gravar no painel, sempre reler e conferir antes de avisar o dono.
- Depois do upload pela API, conferir no Studio publi, uso de IA, playlist e tags: a API deixa publi e IA em branco. Em canal faceless, IA é sempre "Não" (Inegociáveis). A API não devolve `containsSyntheticMedia` na leitura: a conferência é sempre no Studio, seção "AI use".
- Aprovação feita no painel não avisa ninguém: toda tarefa de postagem começa lendo os pedidos com status "novo" ou
  "enviado" e as decisões do painel.
- Estado de post se confere na plataforma (`sync_painel.py`, API do Instagram e do YouTube), não no `.publicado` nem
  no que o painel mostra, antes de responder qualquer coisa sobre ele.
- Pedido "revisar" é para ver: a mídia vai no próprio chat (SendUserFile) e nada se aprova. No celular, só chega
  arquivo de até 30 MiB: vídeo maior vai junto de uma cópia leve (720×1280), e o 4K continua sendo o de aprovação. Mídia que mora no NAS vai pelo link do `Ferramentas/nas/video-link` (original,
  sempre), com a cópia leve de celular como extra opcional (`../CLAUDE.md`, "Link de arquivo para o dono").
- Pedido "corrigir" ou "preencher" vai para o chat que criou o post (campo `sessao`), que tem os arquivos; se ele
  estiver fechado, o despachante faz e avisa o dono. Pedido "livre": o despachante faz ou encaminha ao `sessao`.

## Agendamento e publicação por agentes Haiku

Cada pedido PUBLICAR (um por post) vai para **um agente Haiku próprio**, em vez de o despachante fazer um a um. O
despachante lê o pedido e o post, confere que mídia, texto e destino estão aprovados, e então abre o agente com um brief
autossuficiente. Vários pedidos = vários agentes ao mesmo tempo (um por post, nunca dois no mesmo post).
- **Agente:** `general-purpose`, `model: haiku`, em segundo plano. O despachante não repete o trabalho dele.
- **O brief traz tudo, sem "veja acima":** id do post e do pedido, painel a usar (o da conta do chat), caminho da mídia
  (NAS por NFC/NFD, cópia local com `cp -X`), título, descrição, tags e capa aprovados, canal e conta (`--conta`),
  data e hora, e os passos abaixo.
- **Passos do agente:** montar a pasta em `POSTAGENS/<post>-<rede>/` (Reel IG: `agendamento.json` com `quando` e `conta`,
  `capa.jpg`, `legenda.txt`; YouTube: `titulo.txt`, `descricao.txt`, `tags.txt`, `thumb.jpg`, sem `#shorts` no título);
  subir privado com `yt_publisher.py now`; no Studio, publi "No" e IA "No" quando não houver patrocínio nem IA, e A/B
  antes de soltar quando o post tem 2 thumbs; agendar (`yt_publisher.py liberar --em`, e `--confirmei-monetizacao`
  depois de conferir no Studio; em canal sem monetização, depois de ver que ele não está habilitado); gravar `entregas`
  no post (painel e `BANCO/docs/posts/`);
  fechar o pedido (`status`, `resposta`, `resultados`); responder e resolver a thread; e, se a trilha for Artlist,
  avisar para a Clearlist.
- **Chrome:** cada agente abre a própria aba (nunca reusa a de outro) e fecha no fim. Se o Chrome recusar uma ação, o
  agente para, conta o que falta e não contorna.
- **O que o agente nunca faz:** apagar, publicar ou agendar o que o dono não aprovou, mexer em login, senha, conta ou
  nas configurações de monetização do canal (salvar a monetização do vídeo que ele mandou publicar faz parte do passo),
  decidir texto ou thumb. Dúvida ou algo fora do padrão volta ao despachante, que decide.
- **O despachante confere a entrega:** relê o pedido e o post no painel e a página pública ou o agendamento na
  plataforma (`yt_publisher.py` com a API) antes de dizer ao dono que está feito. O relatório do agente não prova nada.
- **Checagem de trilha antes de postar, em todo post de vídeo.** O despachante (e o agente, no brief)
  lê o `ENTREGA.md` e confere a origem de **cada** faixa, inclusive a das peças herdadas (vinheta, selo, fecho, tela
  final, peças animadas com música embutida): a origem tem que estar no repositório autorizado **daquele projeto**
  (ver `../CLAUDE.md`, "Música e efeitos"). Sem origem registrada
  ou fora da lista: não sobe, não agenda, volta à sessão da edição. Faixa Artlist: avisar a Clearlist. O que o
  YouTube mostra como claim depois (aba Conteúdo > Claims) é a segunda checagem, e claim de titular fora do projeto é
  **EXCEÇÃO DO BRUNO: "tudo que eu for aprovando e tiver Epidemic, deixa como está e sobe assim mesmo".**
  Peça com Epidemic que o dono aprovou no painel (o arquivo aprovado, p.ex. o corte com a tela final "Bloom") sobe e
  agenda **exatamente como foi aprovado**, sem trocar por versão "sem Epidemic" e sem segurar o pedido para perguntar.
  Anote no `resultados` do pedido que a peça tem Epidemic (risco de claim, decisão dele) e siga. Vale só para o que ele
  aprova daqui para frente; peça não aprovada por ele continua bloqueada.
  falha desta, não do canal.
- **Quando fica no despachante:** pedido que exige julgamento (conflito de versão, mídia que não bate com o painel,
  pergunta aberta do revisor) e a conversa com o dono.
- **Lições do primeiro dia do esquema:** (1) o despachante não executa o que delegou: se o agente
  travar, resolve o bloqueio (login, capa errada) e reabre o agente, em vez de fazer no lugar dele. (2) O Chrome do
  Mac precisa estar logado no Google na conta dos canais; depois de trocar de conta do Claude ele pode ficar
  deslogado, e todo agente que usa o Studio para na tela de login. Peça o login ao dono antes de abrir os agentes.
  (3) Para o vídeo já enviado, `yt_publisher.py liberar --em` e o `videos.update` da API podem não gravar o
  agendamento (devolve sem `publishAt`): agende pelo diálogo de Visibilidade do Studio (Schedule, data, hora, Done) e
  confira o `publishAt` pela API. (4) Capa do NAS tem que bater com a do painel; se não bater, o agente para e o
  despachante pede a capa certa à sessão da edição.

- **Reels agendado: conferir tamanho e conferir o horário.** Mp4 acima de 285 MB trava no NAS (limite de 300 MB da Meta). Recomprima antes de enviar e, passada a hora, confirme `PUBLICADO` em `puxar_do_nas.py`; não diga "agendado" sem isso.

- **Painel sempre com o chat certo ouvindo.** O aviso "Pedido registrado, mas NÃO chegou ao Claude" quer dizer que nenhum chat está vigiando o painel daquela conta. Todo chat despachante, **ao abrir e depois de qualquer troca de conta**, faz sem pedir: (1) `ArtifactComments watch` no painel da conta logada (A `<ID-DO-PAINEL>` na contato@, B `78pSft38GFt2LzZr2iHefM` na comercial@; confira a conta em `~/.claude.json` e no `Artifact list`); (2) lê os `pedidos` com status "novo" ou "enviado" desse painel e executa os que já estavam parados; (3) roda o `banco_sync.py` para o painel ficar igual ao `BANCO/docs/`. A vigia não sobrevive a reinício do app nem a troca de conta: refazer sempre.
