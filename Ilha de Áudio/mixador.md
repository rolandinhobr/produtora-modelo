# Mixador: regras gerais da casa

Vale para todo trabalho desta área na produtora. Só regras gerais e curtas, principalmente o que não fazemos. O que é
específico de um projeto vai para a `documentação/` do projeto, nunca aqui.

## Inegociáveis

- Música e efeitos só de biblioteca licenciada, de repositório que a casa paga (Artlist, Epidemic) ou de uso comercial livre.
- **NUNCA usar a ElevenLabs para isolamento de voz**. Limpeza e isolamento de voz rodam local, no PC pela Ponte (ex.: DeepFilterNet em `C:\voz\venv`) ou no Resolve
  Studio. Vale para qualquer projeto, sessão ou agente; quem delega repassa no briefing.

## Não fazemos

- **Fala recortada sem passar pelo ouvido.** Narração gerada em blocos e recortada em falas, locução cortada de uma
  gravação, voz de apresentador remontada: todo recorte de fala passa pelo `ouvido` da skill `/cortes-de-fala`
  (`Ilha de Edição/cortes-de-fala.md`), com a primeira e a última palavra de cada fala declaradas, antes de ir à
  mixagem e ao dono. O modelo não ouve, e retranscrever o recorte completa a palavra que falta.
- Usar a mix L/R do gravador multipista como voz por padrão: escolha a faixa de voz pelo ouvido e pela medição (ruído,
  sibilância).
- Pôr efeito de ação ritmada (passos, digitação, toques no celular, batidas, cliques) solto por cima, do jeito que
  veio do banco: meça o quadro de cada batida na imagem e ponha um golpe do efeito em cada uma, no quadro certo. O
  arquivo longo vira golpes separados; batida sem som ou som sem batida é erro.
- Lapela de dono trocado ou nível copiado: antes de montar, confira de quem é cada lapela pela boca na imagem (o número
  do transmissor muda entre gravações). Uma trilha mono por pessoa (trilha mono no bus estéreo cai −3 dB pela lei de
  pan do Resolve: compense no master); vozes no mesmo nível percebido, com a compensação medida a cada gravação.
  Vazamento de uma voz na outra lapela: sidechain disparado por quem fala, não gate.
- Publicar sem crédito ou com canal desconectado: cada faixa e efeito licenciado ganha crédito num `CREDITOS.md` da
  pasta de som (título, id, onde entra), e antes de publicar com música do Epidemic confira que o canal está conectado
  à conta, senão vem reivindicação de Content ID.
- Trilha contra o gênero da obra. Em terror, do neutro para baixo (tensão, suspense, sombrio, atmosférico), mesmo com
  o corte leve ou engraçado: nada alegre, animado, excêntrico ou sentimental. Ao pedir a trilha, escreva a faixa de
  clima e o que está proibido.
- Escolher trilha só pelo gênero ou por um rótulo pronto ("levada", "épica"): ela se delibera pelo tipo de vídeo e pelo
  momento. Sob fala longa (ensaio, comentário para a câmera), a música traz o clima do assunto de leve e é agradável
  de ouvir por muitos minutos: pouca marcação, sem subir, sem pico que puxe a atenção.

## Costume

- Em clipagens de inserts, sempre que couber, as edições são ritmadas com a trilha.
- Aproveitar os altos e baixos da trilha para criar climas.
- Usar buildups entre as transições de seção do vídeo, ou J-cut de trilha: um elemento distinto da próxima trilha entra antes e antecipa a virada de página.
- Preferir assets reais baixados a assets gerados por código; gerar por código só quando não se encontra o asset real.
