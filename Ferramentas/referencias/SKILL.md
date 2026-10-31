---
name: referencias
description: Referências de um projeto, ainda não analisadas. Com links ou arquivos na mensagem, guarda cada um na pasta de referências do projeto (na área da sessão) e cadastra no painel; sem nada, varre a pasta de referências, cadastra o que foi solto lá e abre o painel, onde o dono organiza em pastas, apaga e escolhe as que valem para a sessão e manda para o chat. Use quando ele invocar /referencias, disser "sobe essas referências", "guarda essas refs", "refs do projeto", "abre as referências", "quais referências temos", ou mandar links e arquivos de inspiração para um projeto.
---

# /referencias [links ou arquivos] · painel · usar

`<ref>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), em `Ferramentas/referencias/` da
produtora. O comando é `<ref>/ref`; o formato está em `<ref>/LEIA-ME.md`.

**Estante** é a pasta de referências de um projeto: `Projetos/<PROJETO>/referencias/` (os projetos moram inteiros
em `Projetos/`; estantes antigas em `<Área>/<Projeto>/referencias/` ainda são lidas). A pasta manda: os arquivos moram nela, em
subpastas se ele quiser, e o que ele soltar pelo Finder entra na próxima varredura. Referência aprendida (analisada
pela `/engenharia-reversa`) é outra coisa: fica no acervo, `Referências/` na raiz. O painel mostra as duas.

## Qual estante

`<ref>/ref estante --de "<pasta da sessão>"` diz qual vale:
- sessão em `Projetos/<PROJETO>/...` (qualquer nível): a estante do projeto;
- sessão de uma área DEDICADA: a mesma estante; quando a referência for só dessa área, diga a área na `--nota`.

Sessão fora de um projeto (raiz, `Ferramentas/`): pergunte o projeto e a área numa pergunta só, com os projetos de
`Projetos/` como opções, e use `--de "Projetos/<PROJETO>"`. Projeto que não está cadastrado não ganha pasta
aqui: o cadastro é com o produtor.

## Com links ou arquivos na mensagem

1. **Arquivos** chegam como caminho (arrastados para o chat). Imagem colada direto no chat não tem arquivo: peça para
   arrastar o arquivo ou soltá-lo na pasta de referências.
2. `<ref>/ref adicionar <cada link e arquivo> --de "<pasta da sessão>" [--pasta "<subpasta>"] [--nota "<o que ele
   disse dela>"]`. Cria a pasta `referencias/` se o projeto não tiver. Arquivo é copiado (o original fica onde
   estava). Link de vídeo (YouTube, TikTok, Instagram, Vimeo...) é baixado com o título como nome; vídeo que pede login
   e página comum viram um atalho `.webloc` com título e miniatura. Uma linha por referência na saída (`+` entrou,
   `!` falhou).
3. **Título**: se o automático for legenda de post ("Comment 'learn' if...") ou nome de arquivo sem sentido
   (`IMG_2041`), dê um título curto e descritivo com `<ref>/ref editar <id> --de ... --titulo "..."`, a partir do que a
   página e o nome dizem. Não abra nem analise a referência para isso.
4. **Subpastas** só quando ele disser para que serve cada uma ("essas são de luz") ou quando a estante já tiver
   pastas que caibam. Não invente organização.
5. Responda em poucas linhas: o que entrou, em qual estante, o que falhou e por quê, e que o painel é
   `/referencias painel`.

## Sem nada (`/referencias`) e `/referencias painel`

1. `<ref>/ref varrer --de "<pasta da sessão>"` (sem nada) cadastra o que foi solto na pasta e tira o que sumiu.
   Diga quantas entraram e quantas saíram. Sem pasta de referências no projeto, diga onde criar
   (`<projeto>/referencias/`) e que dá para mandar links e arquivos no chat.
2. **Abra o painel**: `preview_start` com o nome `galeria-referencias`, do `.claude/launch.json` da pasta da sessão.
   Se não existir, acrescente (mesclando, sem apagar as outras): `{"name": "galeria-referencias",
   "runtimeExecutable": "python3", "runtimeArgs": ["<ref>/galeria/server.py", "--port", "8768"], "port": 8768}`.
3. Gere um id curto para a sessão (6 letras ao acaso) e navegue o painel para
   `http://localhost:8768/?estante=<id da estante, URL-encoded>&sessao=<id>`.
4. Ligue o vigia em segundo plano (Bash com `run_in_background`): `python3 <ref>/vigia.py --sessao <id>`. Com o
   `--sessao`, só esta sessão acorda com o que ele mandar deste painel.
5. Explique em 2 ou 3 linhas: à esquerda, as estantes dos projetos e as aprendidas; o quadrado no canto marca;
   com marcadas, "Usar no chat" (manda para esta sessão), "Analisar" (engenharia reversa), "Mover para…" e "Apagar"
   (lixeira da estante); "Atualizar da pasta" cadastra o que ele soltar pelo Finder. Depois não mexa no painel.

## Quando o vigia acordar

Com `referencias_escolhidas`: `<ref>/ref usar` lista as escolhidas, com caminho, link, nota e miniatura.
- Elas são as referências que **valem para esta sessão**: diga em uma linha quais entraram e trabalhe com elas até
  ele mudar a escolha.
- Olhe só o que o trabalho pede: imagem, o arquivo; vídeo, a miniatura ou uma tira
  (`Ferramentas/engenharia-reversa/analisar.py tira`) quando o movimento importa; link, a miniatura e a página.
- Siga o `pedido` que veio junto; sem pedido, pergunte o que fazer com elas.
- Pedido de análise ("Analisar"): rode a `/engenharia-reversa` em cada uma, uma por vez, começando pela pergunta
  dela. Ao guardar no acervo, marque na estante: `<ref>/ref editar <id> --de ... --analisada <id no acervo>`.

Ligue o vigia de novo enquanto o painel estiver em uso. Com `tempo_esgotado`, ligue de novo só se ele ainda estiver
aberto.

## Regras

- Mexer na estante é pelo `ref` ou pelo painel: mover e apagar mexem nos arquivos e no índice juntos. Pelo Finder
  também vale (a varredura acompanha), mas nunca apague nem renomeie arquivo de referência por conta própria.
- Referência de terceiros é material de estudo: não entra em entrega.
- Juntar não é analisar: esta skill não destrincha nada. Análise é a `/engenharia-reversa`, só quando ele pedir.
