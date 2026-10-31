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
- Todo vídeo do YouTube sobe com thumb aplicada pela API; sem thumb, avisar e não postar.
- Nunca soltar vídeo sem monetização confirmada (exceção: canal Cortes, enquanto não for monetizado).
- Dois publicadores nunca olham a mesma fila (Mac e NAS: ver o LEIA-ME).

## Não fazemos

- TikTok, por enquanto: só Instagram e YouTube.
- Gravar no painel antigo (`2TD8…`, aposentado).

## Costume

- A parte mecânica (montar pasta, subir, Studio, agendar, atualizar o painel) vai para um subagente com brief
  autossuficiente; o despachante fica com as decisões fora do padrão.
- Depois de gravar no painel, sempre reler e conferir antes de avisar o dono.
- Depois do upload pela API, conferir no Studio publi, uso de IA, playlist e tags: a API deixa publi e IA em branco.
- Aprovação feita no painel não avisa ninguém: toda tarefa de postagem começa lendo os pedidos com status "novo" ou
  "enviado" e as decisões do painel.
- Estado de post se confere na plataforma (`sync_painel.py`, API do Instagram e do YouTube), não no `.publicado` nem
  no que o painel mostra, antes de responder qualquer coisa sobre ele.
- Pedido "revisar" é para ver: a mídia vai no próprio chat (SendUserFile) e nada se aprova. No celular, só chega
  arquivo de até 30 MiB: vídeo maior vai junto de uma cópia leve (720×1280), e o 4K continua sendo o de aprovação.
- Pedido "corrigir" ou "preencher" vai para o chat que criou o post (campo `sessao`), que tem os arquivos; se ele
  estiver fechado, o despachante faz e avisa o dono. Pedido "livre": o despachante faz ou encaminha ao `sessao`.
