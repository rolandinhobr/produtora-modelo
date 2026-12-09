# Cortes de fala

Onde cortar a fala do apresentador para não comer palavra nem deixar sobra, respiração, hesitação ou repetição. Vale
para quem edita e para quem revisa, em todo projeto da Ilha de Edição. Detalha as regras de áudio da fala do
`editor.md` (palavra cortada, repetição, junção seca, preparação antes da fala). Ferramenta:
`Ferramentas/caixa/cortes_fala/` (como rodar no LEIA-ME de lá), pela skill `/cortes-de-fala`. Os números são de
partida: ajuste com o dono.

São três peças, nesta ordem: o **mapa de fala** diz onde cabe corte e qual tentativa vale (Entonação, abaixo); o
`cortar` acha o ponto exato de cada ponta (Como se acha cada ponta); o **ouvido** confere toda emenda pelo som, na
lista de cortes e de novo na voz do render, e é quem decide se a emenda está limpa (O ouvido, abaixo).

## Não fazemos

- **Cortar pelo tempo da transcrição.** O Whisper erra o tempo da palavra por dezenas a centenas de ms e estica
  palavra por cima de pausa. A transcrição diz o que foi dito; o ponto de corte sai do som.
- **Cortar no vale de energia sem olhar o agudo e a voz.** Fricativa ("s", "x", o [tʃ] do "-te" falado "tchi") tem
  pouca energia total e parece silêncio; o fechamento de oclusiva ("k" de "que") é silêncio dentro da fala. As duas
  coisas comeram palavra num projeto anterior ("pra frent-", "sofistica-").
- **Fade que começa antes de a voz cair**, ou de entrada que termina depois do ataque. O cruzamento come palavra tanto
  quanto o corte.
- **Ponta de plano com respiração, hesitação ("é…", "ã…"), estalo de boca, ruído ou começo de palavra abandonado.**
  Nem no plano, nem sob o fade (só a cauda do fade pode encostar nos primeiros ou últimos 20 ms de uma respiração).
- **A mesma palavra de ligação dos dois lados da emenda** ("dela, e- | e aí").
- **Dar emenda por limpa porque o Whisper transcreveu o render certo.** Transcrição de trecho curto completa a palavra
  que falta. A prova é o som (Para quem revisa).
- **Mandar "ouvir" a emenda, ou dizer que ouviu.** O modelo não ouve. Dúvida de som se resolve com o `ouvido`
  (veredito, ponto sugerido, figura) ou vai ao dono apontada, com timecode. No um projeto de filmes, as emendas "a ouvir"
  foram dadas por limpas pela transcrição do render, e "memoráveis" e "diferentes" chegaram comidas ao dono.
- **Corte que não passou pelo ouvido.** Vale para todo corte de fala, feito onde for: script do projeto, DaVinci
  Resolve, locução recortada, narração gerada em blocos, emenda escondida por insert ou cartela, áudio que para antes
  do fim do plano. De 28/10 a 26/11, quase toda palavra comida que chegou ao dono veio de corte que nenhuma
  conferência viu (em projetos reais).
- **Cortar no meio de um grupo de fala com a voz no ar.** Plano que sai entre duas palavras ditas sem pausa, com a
  voz ainda alta ou subindo, seguido de assunto novo, cartela, insert ou publi, soa cortado, mesmo com a frase
  parecendo completa no texto. Pausa curta no meio de um nome ("Only… Fans") também não é fim.
- **Montar a frase com pedaços de tentativas diferentes quando existe uma tentativa inteira.** Cada tentativa tem
  altura e ritmo próprios, e a emenda no meio da frase denuncia. (A TELA LARGA, v14: "essa fala ficou horrível porque
  tá dita numa entonação errada. Eu devo ter feito a opção certa em que eu falo tudo de uma vez".)

## Entonação: onde cabe o corte

A transcrição não diz como a frase foi dita. `entonacao.py mapa` mede a altura da voz, as pausas e as retomadas do
bruto e escreve o **mapa de fala**: um grupo de fala por linha (o que foi dito entre duas pausas), com o tempo, o jeito
que a voz termina, a pausa depois e a altura em que começa. A altura é relativa à própria voz de quem fala naquele
arquivo: 0% é o chão (onde as frases dele terminam), 100% o teto.

- **O fim de um grupo é o ponto natural de corte**: ali o próprio falante parou. Corte dentro de um grupo (entre duas
  palavras ditas sem pausa) interrompe a entonação dele, e é onde mora o erro.
- `↘ fecha` (termina abaixo de ~27% e sem subir): a frase acabou. Depois dele cabe qualquer coisa.
- `→ no ar` (acima de ~45%) e `↗ sobe` (3 semitons ou mais nos últimos 0,3 s): a voz não desceu. No fim de um grupo
  pode ser pergunta, "né?" ou enumeração, e continua natural se o que vem depois responde ou segue a ideia; para
  fechar bloco, capítulo ou vídeo, prefira um grupo que fecha.
- `✂ interrompida` e `T1/3x→0007`: tentativa largada no meio, retomada no grupo 0007. A última tentativa da família
  é a que vale (`T3/3ok`). `↻0007`: o grupo refaz só o fim do 0007 (usa-se o refeito, e o 0007 sai antes do trecho
  repetido). O Whisper junta as tentativas numa frase só; o mapa não.
- Decupa-se em cima do mapa, não da transcrição crua. Na dúvida entre dois pontos de corte, vence o que fica depois
  de um `↘`.
- Em cada emenda, o `ouvido` mede como a voz de A termina, como a de B começa, o degrau entre as duas e quanto o
  falante demorou, no bruto, para seguir falando depois do ponto em que A sai (e quanto fazia que tinha parado antes
  do ponto em que B entra). Menos de 0,18 s quer dizer que o corte caiu no meio de um grupo de fala (pausa para
  respirar já é fronteira que ele mesmo fez). Ele avisa em
  dois casos: A sai no meio de um grupo com a voz no ar ou subindo e B começa frase nova (soa cortado: é o
  "Only… Fans"); ou os dois lados estão no meio de um grupo (frase montada de pedaços) com degrau de 5 semitons ou de
  12 dB. Onde o falante fez a pausa, a entonação é a dele e não há aviso. São avisos (`CONFERIR`): a decisão é de quem
  edita, olhando o mapa atrás de outro ponto ou de outra tentativa.
- Os limites de altura são de partida, medidos em poucas gravações do dono. Entonação errada que passar vira caso
  novo e ajuste do número, como nos cortes.

## O ouvido

`ouvido.py` confere emendas sem depender do texto da transcrição. O modelo de letras (o mesmo wav2vec2 do
alinhamento, sem dicionário) escreve o que o som tem, letra a letra, e marca onde cada palavra acaba. Ele não completa
palavra: no bruto do um projeto de filmes ele escreve "memorá|veis" atravessando o corte que o Whisper dizia estar depois
da palavra.

Cada ponta é olhada no bruto, em volta do corte:
- **comida**: letras da mesma palavra dos dois lados do corte; o "s" ou o chiado final aparado; a voz da última letra
  seguindo depois do corte; voz atravessando o corte sem palavra nova começando (palavra estrangeira que o modelo não
  escreve, como "wire|less").
- **dentro**: corte no meio de uma palavra sem dar para dizer se ela devia entrar ou sair ("pa|recia"). Quem edita
  decide; o `ajustar` não mexe.
- **sobra**: começo ou fim da palavra vizinha dentro do plano; palavra a mais depois da última que a lista declara
  (`ultima`), ou antes da primeira (`primeira`); palavra de ligação solta na ponta.
- **sujeira**: respiração (inclusive a fraca, que só enche o agudo e aparece depois da compressão), estalo de boca,
  hesitação seguida de pausa na entrada.
- **repetição**: a mesma palavra dos dois lados da emenda; gaguejo na entrada ("as… as histórias"); e, no miolo,
  trecho dito duas vezes em poucos segundos e palavra abandonada e retomada.

Depois a emenda é montada com o cruzamento e escrita de novo pelo mesmo modelo: o que se ouve tem de ser o lado A até
o corte mais o lado B depois dele. Letra que some ou aparece ali confirma o achado.

Vereditos: `ERRO` (corrige-se; dois critérios vendo fala na mesma ponta também dão erro), `CONFERIR` (olha-se a
figura: letra ou voz no lado escurecido, colada no corte, é erro), `sujeira`, `ritmo` (espera longa, frase que fecha
sem respiro) e `limpa`. Cada emenda não limpa traz o ponto sugerido e uma figura com o espectro, a altura da voz, as
letras e o corte. O relatório termina com a **leitura das emendas**: o que se ouve em cada uma, para ler como texto.
Frase quebrada ou palavra a mais ali é erro de corte que nenhuma medida de som vê ("acompanha essa ‖ a transformação").

Três jeitos de entrar:
- `ajustar`: recebe a lista, move sozinho as pontas com `ERRO` ou sujeira de conserto objetivo, confere de novo (até
  3 vezes) e grava a lista nova, as mudanças e o relatório. Não decide dúvida (`CONFERIR`, entonação, corte "dentro"),
  e ponta que um critério empurra para cada lado fica como está, listada como "sem ponto limpo". É o passo depois do
  `cortar`. Na v6 do um projeto de filmes, rodado depois do fato, ele sozinho levava "memoráveis" de 1900,00 para 1900,38
  (o dono aprovou 1900,32), "diferentes" de 1971,69 para 1971,75 e tirava o "as… as" da entrada do plano 79.
- `conferir`: só confere uma lista (a do `cortar`, planos de uma montagem, a trilha de voz do Resolve tirada com
  `de_resolve.py`, falas recortadas de uma locução). Basta `clipe`, entrada e saída em segundos do bruto.
- `final`: recebe a voz do render e os brutos, descobre as emendas sozinho comparando um com o outro, e confere. É a
  prova do que saiu, e pega o que mudou depois da lista.

## Como se acha cada ponta

Cada medida erra sozinha; o ponto sai de duas ou mais concordando.

- **Alinhamento forçado letra a letra** (wav2vec2 em português, o modelo do WhisperX): onde cai cada letra da palavra
  que fica e da vizinha que sai, em quadros de 20 ms. A letra marca o começo do som: o fim real vem depois.
- **Som**, quadro a quadro (5 ms), acima do piso da sala: energia total, **banda aguda** (onde a fricativa aparece),
  **chiado** (agudo muito acima da média: "s", "x", [tʃ]; a respiração tem agudo espalhado), **voz** (Praat),
  **ataque** (fluxo espectral). O VAD (Silero) só vale em vão largo: segura a fala por 0,1 a 0,2 s.

Saída (o fim real da última palavra):
1. Com silêncio depois: o fim do som, contando a vogal que morre devagar, a cauda fraca (até 6 dB acima do piso) e a
   consoante final surda (o "s", o [tʃ]).
2. Respiração grudada no fim, sem silêncio no meio: o fim é onde a voz e o chiado da palavra acabam (mais 40 ms se a
   palavra termina em sílaba surda, 80 ms se termina em "r" dito [h]); a respiração fica fora.
3. Hesitação grudada (voz sem letra por mais de 0,3 s, com troca de timbre): fica fora. Sem troca de timbre é vogal
   arrastada da própria palavra e fica.
4. Sem silêncio de sala mas com **vão relativo** (25 dB abaixo da voz em volta, sem voz, sem chiado, sem estouro: o
   fechamento de oclusiva numa sala com eco): o corte vai dentro dele.
5. **Fala corrida** (nenhum vão): o corte vai no primeiro ataque forte entre a última letra de uma palavra e a primeira
   da outra. Chiado só conta como ataque se a palavra seguinte começa com fricativa (inclusive "te", "de", "ti", "di").
   Palavra em ditongo com [w] ("-ão", "-am", "-ou", "-u") seguida de vogal ("imersão, o"): não há ataque, o ditongo
   morre num [w] escuro, e o corte vai no vale da banda média dessa passagem (5 dB ou mais abaixo dos dois lados),
   nunca antes do ataque. Sem esse vale, fica o ataque. O "-o" átono
   ("empenho, a") se funde com a vogal seguinte e fica com o ataque, que é mais seco e soa melhor ali.

Entrada: o espelho. Ruído só grave antes do ataque (pancada, boca), respiração e hesitação grudadas ficam fora.
Consoante surda inicial é da palavra ("s", "f", "ch", "p", "t", "c", e o "r" dito [h]): até 150 ms antes da voz.
Na entrada de um plano, palavra de ligação arrastada ou repetida ("e…", "e se…", "então…") seguida de pausa é
hesitação, mesmo que a transcrição a escreva como palavra: a entrada vai para a primeira palavra dita de uma vez, e a
imagem do plano entra junto com ela, sem J-cut sobre a hesitação.

## Ponto, respiro e cruzamento

O cruzamento é centrado no corte: x é a metade dele, e o fade vai de ponto − x a ponto + x.

| | Com sala limpa | Sem sala limpa (exceção) |
|---|---|---|
| Respiro depois do fim da voz | 0,15 s (o mínimo do `editor.md`) | o que couber, com o fade inteiro antes do som seguinte |
| Sala antes do ataque | 0,06 s | o que couber |
| Cruzamento | 100 ms, 3 quadros (x = 0,05) | o espaço dividido por 3; na fala corrida, 8 ms |
| Distância do fade ao som vizinho | 15 ms | 15 ms |

- **Exceção da fala corrida e da respiração grudada.** Sem sala limpa, o cruzamento fica abaixo dos 2 quadros do
  `editor.md` e o respiro abaixo de 0,15 s. É a única exceção, e toda emenda assim se ouve. No um projeto anterior, metade das
  pontas caiu nela: entre duas tomadas quase sempre há respiração ou tentativa abandonada.
- **Pausa ouvida na emenda** (respiro depois da saída + sala antes da entrada), pelo que vem antes dela: fim de frase
  0,30 s, vírgula 0,20 s, meio de frase 0,12 s, nunca menos de 0,09 s (soa atropelada). Quando a respiração tirada
  deixa a pausa curta (num projeto anterior, a mediana ficou em 56 ms), completa-se com **som de sala** do mesmo clipe entre os
  dois planos; o `cortar` diz quanto e de onde tirar. Nunca com a respiração.
- **Montagem**: o som de cada trecho encosta no do anterior pelo ponto de áudio exato; a imagem vai na grade de
  quadros, e a diferença (até meio quadro) fica com a imagem.

## Palavra repetida e miolo

- Se a palavra que vem logo depois da saída no bruto é a mesma que abre o trecho seguinte, a saída fica antes dela.
  Se essa emenda sai colada, testa-se a troca do editor: a palavra fica do lado de cá e o trecho seguinte entra depois
  da dele (o texto ouvido é o mesmo).
- No miolo do trecho, entre as palavras: respiração e estalo se **atenuam** (12 a 15 dB, só no áudio, sem cortar a
  imagem); hesitação (voz sem letra e com altura parada) e fragmento de palavra se **cortam**; pausa de mais de 0,8 s
  se encurta; o resto vai para **conferir**.

## Para quem edita

1. Rode o mapa de fala de cada bruto e decupe em cima dele, em trechos aproximados, com a primeira e a última palavra
   de cada trecho; não afine a ponta à mão.
2. Rode o `cortar` (com o fps do bruto). `--limpar-dentro` aplica os cortes de miolo, quando o vídeo pede ritmo enxuto.
3. Rode o `ouvido ajustar` sobre a lista do `cortar` e leia o relatório inteiro: `ERRO` se corrige, `CONFERIR` se
   resolve pela figura, a leitura das emendas e as repetições se leem como texto. Para discordar, `ouvido ponto` e a
   tabela do `ver`.
4. Monte com `entrada_audio`, `saida_audio`, `x_entrada`, `x_saida`, `atenuar` e, em cada emenda, o som de sala de
   `emenda_seguinte` (`sala_a_inserir` segundos, tirados de `sala_de`) entre os dois planos.
5. Depois do render ou da mixagem, rode o `ouvido final` sobre a faixa de voz. O vídeo só vai ao dono sem `ERRO`;
   as emendas `CONFERIR` que ficaram vão listadas na entrega, com timecode, para ele ouvir só esses pontos.
6. Ajuste feito à mão e nota do dono viram caso de teste (`testes/casos_ouvido.json`: ponto recusado e ponto
   corrigido).

## Para quem revisa

Rode você mesmo o `ouvido final` sobre a voz do render (ou o `conferir` sobre a lista final de planos): `ERRO` volta ao
editor com o ponto sugerido, e a leitura das emendas e as repetições se leem inteiras. O `qa` abaixo segue valendo
como medida fina de respiro, cruzamento e pausa.

O `qa` mede, emenda por emenda, as linhas Palavra cortada, Fala emendada, Repetição e Junção seca do `revisor.md`, e
a parte sonora da Preparação antes da fala (a parte visual, olhar para baixo, ele não vê). Rode com `--ouvir`, sobre
os planos como a montagem os juntou, com a primeira e a última palavra de cada plano na lista (o `cortar` já grava).
- `limpa`, `sujeira na ponta` (respiração, estalo, ruído ou hesitação dentro do plano: erro, volta ao editor com o
  ponto sugerido), `conferir` (um critério vê palavra comida ou sobra) ou `SUSPEITA FORTE` (dois critérios diferentes
  na mesma emenda). Toda suspeita e todo conferir se ouve no WAV da emenda.
- Critérios: acústico (o fade começa antes de a voz cair ou pega o som seguinte), voz ou chiado dentro do fade,
  letras do lado errado do corte, a mesma palavra dos dois lados, e o **áudio emendado** (a emenda montada é alinhada
  de novo, letra a letra; palavra que some ali perto do que tinha no bruto foi comida). Fora da conta da suspeita, o
  ritmo: pausa ouvida abaixo de 0,09 s (atropelada) ou acima de 0,6 s, e cruzamento abaixo de 2 quadros.
- Os quatro primeiros usam as mesmas medidas do `cortar`: sobre um corte feito pela própria ferramenta, eles conferem
  a montagem, não o método. O independente é o áudio emendado, e o ouvido.

## Limites conhecidos

- **Palavra estrangeira e nome de marca**: o modelo de letras é de português e escreve mal "wireless" ou "OnlyFans".
  Nesses pontos valem o critério da voz atravessando o corte e, com a transcrição, o aviso de corte dentro da palavra.
  Declare `ultima` e `primeira` na lista quando a ponta cai num nome assim.
- **Música por cima da voz**: as letras rareiam. O `final` quer a faixa de voz; na mixagem com trilha ele avisa quando
  menos de 85% da fala casou com os brutos.
- **O `final` acha as emendas sozinho, mas não todas**: no um projeto de filmes v8 ele pôs 113 de 121 no ponto exato com a
  voz tratada (116 com a crua), sem inventar nenhuma; no render real do RELATO DO LIVRO, 169 de 180, com 2 inventadas. Plano com menos de ~1,5 s de fala pode passar sem ser achado, e
  numa cauda fraca coberta pelo ruído do tratamento a ponta pode ficar até 0,2 s antes do corte real (falso alarme de
  palavra comida). O relatório lista a fala que não casou com nenhum bruto. Havendo lista de cortes, o `conferir`
  sobre ela é a medida exata, e o `final` é a prova de que nada mudou depois.
- **A lista que se confere é a que o render lê.** No RELATO DO LIVRO a montagem alargava cada peça de voz em até
  50 ms de cada lado para o cruzamento, e a lista de planos não tinha essa folga: 50 ms bastam para trazer de volta o
  fim de uma palavra ou o começo da seguinte. Confira a linha do render (com `em`, o relatório sai no tempo do
  vídeo), ou a voz do render pelo `final`.
- **`ERRO` de um lado só.** Erro que aparece na lista e some na voz do render (ou o contrário) pode ser ponta mal
  achada pelo `final`, respiração ou hesitação tomada por voz, ou erro de verdade que a outra medida não viu: trate
  como `CONFERIR` e abra a figura. O que aparece nos dois é erro (RELATO DO LIVRO: 21 de 21 se sustentaram).
- **Fala de improviso repete de propósito.** Anáfora ("tantas pessoas que… tantas pessoas que…") e ênfase
  ("péssimos. Péssimos.") têm a cara de tentativa refeita. O mapa marca `~→` quando as duas frases começam igual e
  seguem para lados diferentes, e a lista de repetições deixa de fora o eco (duas ou três palavras que voltam
  segundos depois, com outra frase no meio). O que sobra na lista ainda se decide lendo.
- **Respiração muito baixa no áudio cru** (menos de ~15 dB acima do piso) só aparece depois da compressão: confira
  sobre a voz tratada.
- **Diferença de menos de ~30 ms** numa ponta não se separa com segurança.
- O `ouvido` não vê o que não é fala: sincronia, clique de emenda sem palavra por perto e nível seguem nas outras
  linhas do `revisor.md`.

- A análise é em 16 kHz mono: acima de 8 kHz não se mede (o "s" ainda aparece entre 3 e 8 kHz). Use o mesmo canal
  que vai para a montagem (`--canal`).
- Vogal com vogal sem vão ("dela, e", "né, e") não tem ponto limpo: o script acha a troca de timbre, com
  cruzamento de 8 ms. Só os ditongos com [w] ("-ão", "-ou", "-u") têm o vale para apoiar o corte.
- Rode o método sobre o mesmo áudio em que os casos de teste foram medidos (o WAV de análise). Na voz tratada do
  um projeto anterior (redução de ruído) o código de antes já errava 4 dos 12 casos: o tratamento muda o piso e as bandas.
- Vogal final ensurdecida longa e o "r" final dito [h] podem ser tomados por respiração quando ela vem grudada: a
  guarda de 40 a 80 ms cobre o comum, não o arrastado.
- O alinhamento depende do texto: palavra errada na transcrição alinha mal (a confiança baixa avisa).
- Buraco de mais de 0,15 s entre duas letras da mesma palavra só conta como pausa se atravessa um silêncio ("né" com
  o "é" no meio de um "ééé"). Dentro de um som só, sem pausa, é o alinhamento que se atrasou, e a saída vai até a
  última letra.
