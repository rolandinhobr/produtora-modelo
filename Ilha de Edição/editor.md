# Editor: regras gerais da casa

Vale para todo trabalho desta área na produtora. Só regras gerais e curtas, principalmente o que não fazemos. O que é
específico de um projeto vai para a `documentação/` do projeto, nunca aqui.

O revisor da área cobra exatamente estas regras (`revisor.md` diz como mede cada uma). Os números em quadros e ms são
valores de partida: ajuste com o dono quando a prática pedir.

## Inegociáveis

- **Formato.** Sempre perguntar se o vídeo é 16:9 ou 9:16. Formato incomum, o dono avisa.
- **Frame rate.** Sempre respeitar o fps do bruto principal: a sequência e a entrega saem no mesmo fps dele.

## Não fazemos

### Áudio na montagem

- **Entrega sem mixagem.** Nenhuma entrega sai sem mixagem de som em padrão profissional. O padrão é documentado
  na Ilha de Áudio (`Ilha de Áudio/`), não aqui.
- **Efeito solto em ação ritmada.** Som de batida que acompanha uma ação ritmada na tela (passos, digitação, toques
  no celular, batidas, cliques) nunca entra como o arquivo baixado, solto por cima. Meça o quadro de cada batida na
  imagem (cada pé que toca o chão, cada dedo que toca a tela) e ponha um golpe do efeito em cada uma, no quadro certo.
  O arquivo longo vira golpes separados; batida sem som ou som sem batida é erro.

### Áudio da fala

- **Palavra cortada.** Nenhum corte cai dentro de uma palavra, no começo ou no fim da fala. O ponto de cada corte
  de fala sai do método de `cortes-de-fala.md` desta área (ferramenta `Ferramentas/caixa/cortes_fala`), nunca só do
  tempo da transcrição. Cuidado com a palavra que termina caindo e com a consoante final surda ("s", o "-te" dito
  "tchi"): o silêncio aparente pode ser a palavra ainda morrendo. Corte só depois que a voz cai de verdade, com um
  respiro de pelo menos 4 a 6 quadros (150 a 200 ms) depois disso quando há sala limpa.
- **Repetição e falso começo.** Quando o apresentador erra e repete o trecho logo em seguida, ou começa uma ideia,
  desiste e refraseia, fica só a versão boa. Nada da tentativa anterior sobra no corte, nem meia sílaba. Material com
  várias tomadas de cada frase: a melhor de cada frase, e cada peça se confere transcrita sozinha, porque frase
  recomeçada depois de silêncio é retomada, não hesitação.
- **Fala que não serve ao vídeo.** Saem falinha prolixa, hesitação longa, falso começo e fala fora do ar (combinação de
  pauta, recado à equipe, microfone, assistente de voz), a não ser que a proposta do vídeo use isso de propósito, para
  efeito cômico ou documental. No Reels, silêncio longo é ponto de saída do feed: nenhuma pausa acima de ~0,6 s fora
  as de efeito (`cortes-de-fala.md`). (triagem do Meu Projeto, o dono 2026-10-28)
- **Corte que perde o contexto.** Num corte, promessa de "falar depois" e referência a algo dito fora do trecho
  ("aquilo que comentei") saem ou ganham contexto: o espectador do corte não viu o resto.
- **Quem fala pelo rótulo da transcrição.** O rótulo de falante automático (A/B) erra: atribuição de fala (gancho,
  teaser, cortes, GCs, pautas) se confere pela energia de cada microfone e pela imagem.
- **Junção de falas seca.** Toda emenda entre duas falas (inclusive a frase interrompida para economizar tempo e
  retomada com outro trecho) leva cruzamento de áudio, de 2 a 4 quadros (80 a 130 ms) quando há sala limpa. Sem sala
  limpa (fala corrida, respiração grudada na palavra), o cruzamento é o que cabe sem encostar no som vizinho.
  Exceção: corte seco intencional (um jump cut de humor, por exemplo), marcado como tal na entrega.
- **Corte de fala com fração de quadro.** Em montagem por script, o que um corte tira da fala é um número inteiro de
  quadros: com fração, a voz anda e a imagem não, e os planos seguintes saem até 1 quadro fora da versão aprovada.
- **Preparação antes da fala, e sons depois dela.** O plano não começa na preparação do apresentador (respiração,
  lambida, olhar para baixo, hesitação "é…", "ã…") nem termina em respiração, estalo ou começo de palavra
  abandonado: nada disso fica no plano nem sob o fade. Respiração no meio da fala se atenua, não se corta (cortar
  vira jump cut). Pausa que fica curta na emenda se completa com som de sala, nunca com a respiração.

### Imagem

- **Frame preto ou sobra de cena.** Nenhum quadro preto acidental. Na ponta de um insert (trailer, filme, série), não
  sobra pedaço de outra cena: menos de 6 quadros de uma cena diferente no começo ou no fim do insert pula na tela e é
  erro. Leve o ponto de corte para dentro da cena.
- **Take curto em insert.** Dentro de um insert, cada take (cada plano da fonte entre dois cortes dela) fica na
  tela tempo bastante para ser lido: nunca menos de 1,5 s, e o insert inteiro pelo menos 2 s. Take que "pisca" entre
  dois outros parece pulo: corte antes dele ou escolha outro trecho da fonte. Exceção, a **clipagem oficial**: quando
  a fonte já monta de propósito uma sequência de planos curtos que formam uma cena maior (trailer, timelapse, montagem
  de bastidor), o take é o conjunto: ele entra como um bloco, com pelo menos 1,5 s na tela, de preferência inteiro, e
  não se corta um pedaço curto dele no começo ou no fim do insert.
- **Quadro que pisca.** Nenhuma imagem aparece por poucos quadros: sobra de insert por baixo de um grafismo ou de uma
  cartela quando ela entra ou sai, lasca do apresentador entre duas coberturas, plano de fonte com menos de 1,5 s.
  Toda edição e toda revisão procuram isso de propósito, junto com o quadro preto (`revisor.md`).
- **Quadro sobrando.** Nenhum clipe de 1 a 5 quadros em trilha alguma, inclusive desativadas e herdadas de versões
  antigas. Plano curto ou clarão que é da própria cena (fogo, raio, luz) fica, justificado com tira de quadros.
- **Barra preta.** Via de regra, sai: insert com barra preta (em cima e embaixo, ou dos lados) leva zoom até a barra
  sumir, principalmente dentro de moldura ou de outro asset, onde até uma fileirinha de borda preta denuncia.
  Exceção: a barra faz parte da proposta (um filme em 21:9 mostrado como filme); aí o critério é o mesmo em todos os
  inserts do vídeo. Todo reenquadramento (zoom + Pan/Tilt) também fica dentro da imagem: confira as 4 bordas no início
  e no fim de cada plano.
- **Rosto cortado.** Rosto nunca cortado pela borda do quadro.
- **Apresentador olhando para baixo** (lendo roteiro, celular), a não ser que seja encenação ou motivado pelo texto:
  meça o olhar, cubra com insert e confira os 10 primeiros e últimos quadros de cada plano; se cair no fim, corte a
  imagem antes e deixe a frase terminar sob o insert. Recorte de pessoa sem franja da cor do fundo na borda e sem
  salto de escala com o fundo parado.
- **Troca de câmera colada no insert.** Nenhuma troca de ângulo logo antes ou logo depois de um insert ou moldura
  (partida: 12 quadros antes e 6 depois da entrada, 6 antes e 12 depois da saída): leve o corte para dentro do insert
  ou para longe da borda. O último plano antes de um insert é o de quem fala, sem troca no 1,5 s anterior. Evite três
  eventos de imagem em menos de 1 s.
- **Insert jogado no vertical.** Antes de pôr um insert 16:9 num vídeo 9:16, pense o quadro vertical: quem ou o que
  segura a cena, onde fica o rosto. A pessoa da cena fica centralizada, e o recorte se reposiciona (ou acompanha, com
  movimento) quando ela se mexe ou a cena troca. Nunca o crop central fixo por padrão. No sobe-som, o quadro fica em
  quem fala: o rastreio automático (rosto maior) não decide sozinho, e o quadro não anda enquanto a pessoa fala.
- **Grafismo sobre rosto.** Emoji, sticker ou ícone nunca na frente de rosto (do apresentador ou de personagem do
  insert) nem em cima de outro grafismo (cabeçalho, tag, legenda).
- **Recorte de pessoa que pisca.** Para compor algo atrás de quem fala, a segmentação de pessoas do macOS (Vision)
  pisca roupa e mãos em movimento: o recorte vai pelo CorridorKey 2.0 (no PC), com dica quadro a quadro tirada da
  máscara do Vision; só com a dica do primeiro quadro ele perde as mãos.

### Inserts

- **Insert sujo.** O insert é a coisa citada, reconhecível de cara, de preferência em movimento. Sem letreiro ou
  cartela de trailer, logo de canal, legenda queimada, cartão preto ou transição da fonte no meio: recorte a área
  útil. Trecho nunca começa nem termina em fade da fonte (meça a luminância, rode `blackdetect` e `freezedetect`).
  Clipe 1440x1080 com SAR 4:3 é 16:9 anamórfico: corrija o PAR antes de recortar.
- **Insert sem conferir.** Antes de montar, olhe 3 a 5 quadros de cada trecho: obra, episódio, cena e personagem
  certos. Insert que não é a cena exata entra declarado como contexto na entrega; sem fonte segura, fica sem insert e
  vai para a lista de revisão. Depois do export, folha de contato contra a tabela da pesquisa (tempo, cena, spoiler,
  nada cobrindo rosto, legenda ou mote).
- **Insert esticado.** Insert entra sempre que a fala cita algo visual, ~0,5 s antes da menção e só durante ela: sem
  material, volta para a câmera, sem esticar o vizinho. O mesmo plano nunca se repete. Pessoa real pode ser em vídeo
  (filme, making of, entrevista) ou em foto; sem material, sem insert.
- **Trailer congelado.** Plano curto de trailer entra em câmera lenta suave com push-in e nunca congela no fim (abaixo
  de ~0,4x a mistura de quadros aparece). Fonte com menos de ~1 s útil vira still escolhido de propósito, com push-in
  desde o quadro 0. Logo oficial da obra sem a caixa do quadro de origem e legível no celular.
- **Material de insert pesado ou espalhado.** Peça só o trecho necessário (até ~15 s com margem) em codec leve,
  agrupado por obra. Antes de cada aquisição pelo Media Resolver, confira o disco livre e pare num limite combinado,
  sem nunca apagar cache ou outro projeto para abrir espaço; prefira a versão na resolução de entrega do vídeo (entrega
  4K pede insert 4K, e assim por diante), sem baixar maior que isso. Insert tirado de outro projeto é copiado para
  dentro deste.

### Texto na tela

- **Chavão de IA.** Texto na tela segue a lista do `Sala de Roteiro/roteirista.md` (Não fazemos).
- **Numeração de figura e separador de ponto.** Nada de "FIG. 1", "FIG. 2", "PRANCHA I" ou qualquer número que só
  enumera o elemento. Texto de apoio que junta informações (lugar e data, nome e papel) separa com hífen ("PALO ALTO -
  1878"), nunca com ponto ou ponto médio ("PALO ALTO · 1878").
- **Texto secundário miúdo.** A linha de apoio (lugar, data, papel embaixo de um nome) tem que ler no celular: um pouco
  maior do que parece suficiente na tela do computador.
- **Legenda infiel ou mal posta.** Legenda igual ao falado, nomes próprios certos, atraso máximo de 0,3 s, nunca sobre
  rosto, boca ou janela de câmera. O .srt sai com início de frase em maiúscula, sem cue vazio ou de duração zero. Em
  Reels e Shorts, nenhum texto nem janela na coluna de botões da direita (x 940 a 1080, y 1000 a 1500 em 1080x1920).
- **Pessoa citada sem nome.** Gente citada que não está no set recebe GC com nome e função ou @ sobre o insert dela,
  nunca sobre câmera nem sobre a geral (o nome gruda na pessoa errada). Perfil de rede citado no ar entra como captura
  de tela rolando, sem a barra de login, e vai também na descrição. Os GCs de quem está no set entram no primeiro
  close de cada um, nunca na geral, e não cruzam moldura nem insert; o close fica na tela do primeiro ao último quadro
  da animação.
- **Publi sem conferir.** Cada captura da publi se confere contra a fala e o briefing da marca (produto proibido,
  desconto diferente do falado); textos, números e grafia vêm deles. Captura de site, do site oficial, com a URL
  registrada, sem interface do navegador e sem fingir resolução. Nada de login, carrinho ou aceite de cookies.
- **Publi no meio do raciocínio.** A publi entra quando uma ideia termina (troca de assunto ou de capítulo), nunca
  entre uma frase e a que a completa.
- **Cartela fora do tempo da fala.** A cartela entra quando a fala chega à informação que ela mostra, não na primeira
  menção do assunto, e fica o tempo de ler o texto inteiro com folga.

### Conferência e entrega

- **Export sem conferir.** Depois de cada export, `ffprobe`: vídeo e áudio presentes e bitrate real (o
  `h264_videotoolbox` entrega abaixo do pedido). AAC com `aac_at`, não o AAC nativo do ffmpeg (estalo), e o MP4
  conferido contra o WAV master no vídeo inteiro.
- **Bruto sem conferir.** Antes de editar, confira por conteúdo (correlação de áudio, transcrição) que cada arquivo é
  daquela gravação: data do arquivo não prova nada. Arquivos contínuos da mesma câmera se emendam sem margem.
- **Sincronia multicâmera a olho.** Áudio de cada câmera contra a lapela por correlação, com deriva por clipe, em
  blocos de até ~20 min, conferida em 3 pontos (25, 50, 75%). Câmera a 30,000 fps numa timeline 29,97 tem o quadro de
  origem convertido, nunca tratado como 29,97. Depois disso, não ressincronizar.
- **Relatório que confunde medido com visto.** O relatório separa o medido, o visto por amostra e o assistido inteiro
  em velocidade normal. Amostra e medição nunca viram aprovação; teste que falhou não vira aprovado nem muda de
  limiar: registre a falha e deixe a decisão para quem libera.
- **Plano gerado sem olhar.** Antes de mandar uma versão com planos gerados ou refeitos, olhe ao menos alguns quadros
  ampliados de cada plano novo: o fundo foi trocado, o que se pediu para corrigir está lá, e nada do estúdio sobrou
  (recorte, fundo branco, objeto em dobro). É uma olhada por plano, não pente fino.
- **Publicar sem a lista de trechos sensíveis.** Com o vídeo pronto, um agente lê a legenda final e lista, por
  gravidade, os trechos que o dono talvez queira cortar (generalização sem dado, vida pessoal e de terceiros, dado
  incerto, planejamento dito no ar, spoiler, piada interna), com tempo, citação e motivo. Nada se corta sem ele.
- **Trocar de projeto no Resolve com o do dono aberto.** Abrir outro projeto pela API (para ler uma transcrição,
  por exemplo) fecha o dele: salve antes e reabra o dele depois.

## Costume

- **Apresentador falando para a câmera:** zoom leve e lento no plano (push in de poucos por cento), e as emendas da
  fala escondidas com diferença de enquadramento entre um plano e o seguinte (aberto, médio, fechado) e com J-cut (a
  voz do plano seguinte entra um pouco antes da imagem). Dois planos seguidos com o mesmo enquadramento, sem
  movimento, são jump cut.
- **Corte de fala:** o método de achar o ponto de corte sem comer palavra nem deixar respiro, e de conferir, está em
  `cortes-de-fala.md` desta área, com a ferramenta `Ferramentas/caixa/cortes_fala`.
- **Emenda escondida:** em conversa com várias câmeras, toda emenda coincide com uma troca de câmera ou fica sob
  moldura fechada ou insert opaco, nunca com dissolve terminando colado num corte. Troca de câmera ou de zoom
  (punch-in) só na emenda, nunca no meio de uma palavra.
- **Geral com duração variada:** plano de geral ou de reação sem duração fixa (2 a 5 s, fechando no fim da frase): a
  mesma duração repetida vira automatismo.
- **Sem câmera de close:** onde o close de alguém acabou, o close dessa pessoa pode sair recortado da geral, até ~2×,
  só se ficar nítido numa folha de contato; sem nitidez, corte entre o close do outro e a geral.
- **Cor da câmera:** correção natural, sem look (efeito só quando a proposta pede), por câmera e por segmento, com
  prioridade nos closes e a pele da mesma pessoa igual entre câmeras. Cada vídeo mede a própria cor (neutro e pele),
  sem herdar a curva de outro. Luz que muda na gravação se corrige no tempo, mirando a pele de um trecho de
  referência. Luz quente da noite não se neutraliza até a pele ficar cinza: meia correção. Quando a cor depende de
  gosto, folha com opções numeradas para o dono escolher.
- **Versão de revisão leve:** conferência interna com trechos curtos em 1080p; render final inteiro só depois da
  aprovação. A versão de revisão vai em 1080p com um `PONTOS_DE_ATENCAO.md` (o que mudou, inserts aproximados ou
  ausentes, o que olhar), aberta no `/revisar`. As notas do dono viram tabela com o tempo dele e o da versão nova, e
  um revisor independente confere nota por nota.

- **Referência de cena do roteiro é sugestão.** Quando o roteiro aponta um trecho (uma cena, um TC de trailer), ele
  mostra a intenção. Procure o melhor momento que cumpre essa intenção, mais engraçado ou mais forte, mesmo que seja
  outro; diga na entrega qual trocou e por quê.
- **Trecho de filme ou série pelo Media Resolver** (`/media-resolver`): a cena certa, no episódio certo, na versão de
  áudio que o projeto pede, em vez de clipe solto da internet.
- **Assets extras.** Quando a fala cita uma coisa que dá imagem (um plano, um preço, um objeto), entra um ícone ou um
  asset pequeno animado, pedido à Animação ou à Arte conforme o diagnóstico.
- **Emulação de filme é opcional.** Look de película (Osmo) só quando o dono pede ou quando a estética serve ao
  vídeo; como e quando em `Ferramentas/emulacao-de-filme/EMULACAO.md`.
