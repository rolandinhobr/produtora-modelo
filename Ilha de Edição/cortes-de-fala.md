# Cortes de fala

Onde cortar a fala do apresentador para não comer palavra nem deixar sobra, respiração, hesitação ou repetição. Vale
para quem edita e para quem revisa, em todo projeto da Ilha de Edição. Detalha as regras de áudio da fala do
`editor.md` (palavra cortada, repetição, junção seca, preparação antes da fala). Ferramenta:
`Ferramentas/caixa/cortes_fala/` (como rodar no LEIA-ME de lá). Os números são de partida: ajuste com o dono.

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

1. Decupe em trechos aproximados; não afine a ponta à mão.
2. Rode o `cortar` (com o fps do bruto). `--limpar-dentro` aplica os cortes de miolo, quando o vídeo pede ritmo enxuto.
3. Ouça toda ponta de confiança baixa e toda palavra repetida. Para discordar do script, olhe antes a tabela do `ver`.
4. Monte com `entrada_audio`, `saida_audio`, `x_entrada`, `x_saida`, `atenuar` e, em cada emenda, o som de sala de
   `emenda_seguinte` (`sala_a_inserir` segundos, tirados de `sala_de`) entre os dois planos.
5. Ajuste feito à mão vira caso de teste (`testes/casos_exemplo.json` mostra como).

## Para quem revisa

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
