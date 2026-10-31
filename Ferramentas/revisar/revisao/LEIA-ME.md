# Revisão LA — aprovação de vídeo dentro do Claude Code

Uma página local, tipo Frame.io, para revisar um vídeo com o Claude: player com passo de frame, desenho sobre
o quadro (caneta, círculo, seta, retângulo), comentários por timecode, trechos com início e fim, decisão final
(Aprovado / Com ajustes / Nova versão). Tudo é gravado em arquivos que o Claude lê e transforma em mudanças no corte.

Feita por Lucas (@apenasnuvens) com o Claude. Só precisa de **Python 3** (sem instalar pacote nenhum).
`ffprobe` (ffmpeg) é opcional: sem ele o passo de frame assume 30 fps.

## Instalar (o jeito fácil, sem Terminal)
1. Descompacte o zip e solte a pasta `revisao-la` **dentro da pasta do seu projeto**.
2. Abra o projeto no **Claude Code de desktop** (a versão só na nuvem não enxerga seus vídeos locais).
3. Cole no Claude: `Leia revisao-la/INSTALAR_CLAUDE.md e faça o que ele diz.`
   Ele instala a skill `/revisar`, cria o `launch.json` e já abre a página de revisão.

## Instalar pelo Terminal (alternativa)
Dentro da pasta `revisao-la`: `bash instalar.sh` (projeto = pasta de cima) ou `bash instalar.sh /caminho/do/projeto`
(copia a ferramenta para `<projeto>/_ferramentas/revisao-la/`).

## Usar
- Digite `/revisar /caminho/do/video.mp4` (ou só `/revisar`: aparece um seletor). O Claude abre a página no
  painel do navegador. A mesma página funciona no Chrome em `http://localhost:8765/`.
- Pause num momento, desenhe se quiser, escreva e dê Enter. Cada comentário guarda timecode, frame e desenho.
- Teclas: `espaço` play · `←`/`→` um frame · `Shift+←/→` 1 s · `J`/`L` 5 s · `C` comentar · `[` início do trecho ·
  `]` fim do trecho · `V P O A R` ferramentas · `1–5` cores · `⌘Z` desfaz o traço · `Esc` sai da edição.
- Clique num comentário para voltar ao momento dele; arraste a bolinha na linha do tempo para mover o início.
- No topo escolha a decisão e clique **Enviar para o Claude**. Depois diga ao Claude "terminei a revisão".

## O que é gravado (e onde)
Na pasta `destino` da URL, quando houver (na produtora: `EDIÇÃO/<ENTREGA>/revisao/<versão>/` do projeto); sem
ela, em `~/EDIT_WORK/<SLUG>/revisao/` (ou `~/EDIT_WORK/_revisao/<nome do vídeo>/` sem SLUG):
- `revisao_<ID>.json` — estado completo (fonte de verdade).
- `revisao_<ID>.md` — resumo legível, com os desenhos descritos em pixels do vídeo.
- `stills/<ID>/<comentario>.jpg` — o frame de cada comentário com o desenho e o timecode queimados.
- `~/EDIT_WORK/_revisao/ultima.json` — ponteiro para a última sessão.
Para gravar noutro lugar: `python3 server.py --saida /outra/pasta` (ajuste também o `launch.json`).

## Sem Claude Code
Funciona sozinha como página de anotação: `python3 server.py` e abra `http://localhost:8765/`.
Vídeos precisam estar em h264/aac (mp4). Se for HEVC/ProRes, converta:
`ffmpeg -i entrada.mov -c:v h264_videotoolbox -b:v 12M -c:a aac saida.mp4` (Mac).
