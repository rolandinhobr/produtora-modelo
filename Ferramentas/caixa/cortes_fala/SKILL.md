---
name: cortes-de-fala
description: Cortar, remontar e conferir fala sem comer palavra, sem sobra e sem quebrar a entonação. Dá a quem edita um ouvido que não depende de ouvir: o mapa de fala do bruto (onde a voz fecha a frase, onde fica no ar, quais tentativas foram abandonadas), o ajuste automático das pontas e a conferência de toda emenda pelo som, em lista de cortes de qualquer origem (script, DaVinci Resolve, narração gerada) ou direto na voz do render. Use SEMPRE que um trabalho cortar ou juntar fala (apresentador, podcast, entrevista, locução gravada ou gerada), antes de mandar ao dono qualquer vídeo ou áudio com emenda de fala, em toda revisão de vídeo com fala, e quando ele falar em palavra cortada ou comida, fim ou começo de palavra, respiração, gaguejo, fala repetida, corte seco, entonação, "ficou no ar", ou invocar /cortes-de-fala.
---

# Cortes de fala

`<c>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), em `Ferramentas/caixa/cortes_fala/`
da produtora. Python: `Ferramentas/caixa/py` no Mac; no PC, o venv `dfn` da Ponte
(`$env:LOCALAPPDATA\Ponte\venvs\dfn\Scripts\python.exe`). O método, os critérios e os limites estão em
`Ilha de Edição/cortes-de-fala.md`: leia antes da primeira vez.

**O modelo não ouve.** "Ouvir a emenda" não é um passo que exista: quem ouve é o `ouvido`. E transcrever o render
com o Whisper não prova nada, porque ele completa a palavra que falta. Toda dúvida de som se resolve com o
`ouvido` (veredito, ponto sugerido, figura) ou vai ao dono apontada, com timecode.

## Onde roda

Antes de rodar, `pc onde cuda --min <minutos>` (skill `ponte-pc`) e siga a resposta. Conta de tempo: o mapa e o `final`
escrevem o bruto inteiro com o modelo de letras (no PC, cerca de 1 min para cada 10 de fala; guardado em
`~/.cache/ouvido`, a segunda vez é imediata); `conferir` e `ajustar` gastam poucos segundos por emenda. No PC, os
caminhos do NAS vão no formato do Mac, entre aspas.

## Para quem edita

1. **Mapa de fala de cada bruto, antes de decupar.**
   `py <c>/entonacao.py mapa --audio bruto.wav --palavras transcricao.json -o mapa_C0001.json`
   Leia o `.md` que sai ao lado, e decupe em cima dele, não da transcrição crua. Cada linha é um grupo de fala (o que
   foi dito entre duas pausas) com o jeito que a voz termina:
   - O fim de um grupo é o ponto natural de corte: ali o próprio falante parou. Corte dentro de um grupo interrompe
     a entonação dele; só quando não há outro jeito, e então o `ouvido` mede o degrau.
   - `↘ fecha`: a frase acabou. É onde cabe corte seguido de assunto novo, cartela, insert ou publi.
   - `→ no ar` e `↗ sobe`: a voz não desceu. No fim de um grupo pode ser pergunta, "né?" ou enumeração, e segue
     natural se o que entra depois responde ou continua a ideia. Para fechar bloco, capítulo ou vídeo, prefira um
     grupo que fecha.
   - `✂` e `T1/2x→0007`: tentativa que o apresentador largou (retomada no grupo 0007). Não entra. A que vale é a
     marcada `ok`. `T1/2~→0007`: começa igual ao 0007 e segue para outro lado (reformulação, anáfora ou ênfase de
     quem fala de improviso): leia as duas e decida se as duas ficam. `↻0007`: este grupo refaz o fim do 0007; use o refeito e corte o 0007 antes do trecho repetido.
   - Havendo um grupo que diz a frase inteira de uma vez, ele vence a frase montada de pedaços de tentativas
     diferentes: pedaço de outra tentativa traz outra altura e outro ritmo.
   - A transcrição do Whisper junta tentativas e esconde repetição; entre «» o mapa mostra o que foi dito de fato.
   - O mapa se lê inteiro, no lugar da transcrição crua (custa quase o mesmo). A legenda das colunas está no topo
     do arquivo.
2. **Pontas.** Decupagem → `cortes_fala.py cortar` (respiro, cruzamento e som de sala, como antes) e, em seguida,
   `py <c>/ouvido.py ajustar --audio C0001=bruto.wav --palavras C0001=transcricao.json cortes.json -o cortes_ok.json --fig figs/`
   O `ajustar` move sozinho as pontas com `ERRO` ou sujeira de conserto objetivo (palavra comida, cauda cortada,
   sobra, respiração, estalo, gaguejo na entrada), confere de novo (até 3 vezes) e grava a lista nova, as mudanças e
   o relatório. Ele não decide dúvida: `CONFERIR`, corte no meio de uma palavra que tanto pode entrar quanto sair,
   entonação e a ponta "sem ponto limpo" (um critério empurra para cada lado) ficam para você. Lista de qualquer
   formato serve: basta `clipe`, entrada e saída em segundos do bruto (com `em`, o segundo do vídeo em que o plano
   começa, o relatório fala no tempo do vídeo). **A lista conferida é a que o render lê:** se a montagem alarga as
   pontas depois (folga de cruzamento, respiro), confira a linha do render, não a da decupagem (no RELATO DO LIVRO
   eram 50 ms de cada lado, o bastante para voltar um fim de palavra). Ainda sobre a lista: `primeira` e `ultima` (a palavra que abre e a
   que fecha o plano) deixam a conferência mais firme, e com elas uma palavra a mais na ponta vira erro certo.
3. **Ler o relatório** (`cortes_ok.ouvido.md`), inteiro:
   - `ERRO`: corrija. Não existe "ouvi e está bom".
   - `CONFERIR`: abra a figura da emenda. Há letra ou voz no lado escurecido, colada no corte? Então é erro: mova o
     ponto, troque a tomada ou cubra de outro jeito. Se a figura mostra a palavra inteira do lado claro, fica, e a
     emenda entra na lista "sem ponto limpo" da entrega.
   - **Leitura das emendas**: leia a lista como texto corrido. Frase quebrada, palavra a mais ("acompanha essa ‖ a
     transformação"), concordância que não fecha ou ideia cortada no meio é erro de corte, mesmo com o som limpo.
   - **Repetições**: decida uma a uma se é ênfase do apresentador ou tentativa que ficou. Os ecos (palavras que
     voltam segundos depois, com outra frase no meio) ficam só no `.json`.
   - Avisos de entonação (plano que sai no meio de um grupo de fala com a voz no ar e é seguido de frase nova;
     degrau de altura ou de volume em emenda no meio da frase): volte ao mapa e procure outro ponto ou outra
     tentativa antes de aceitar.
4. **Depois do render ou da mixagem, a prova do que saiu.**
   `py <c>/ouvido.py final --final voz_final.wav --audio C0001=bruto.wav -o ouvido_final.json --fig figs_final/`
   Ele descobre as emendas sozinho, comparando a voz final com os brutos, e confere cada uma. Use a faixa de voz (com
   o tratamento, sem música); a mixagem com trilha só serve se a voz dominar. Vale para o que o `cortar` nunca viu:
   corte mexido à mão, emenda sob insert ou cartela, áudio que para antes do fim do plano, ponto de mudo. Ele acha
   mais de 9 em cada 10 emendas no ponto exato; plano com menos de ~1,5 s de fala pode escapar, e o relatório lista a
   "fala que não casou com nenhum bruto". Por isso, havendo a lista final de planos, rode também o `conferir` sobre
   ela: os dois juntos fecham a conta (a lista dá a medida exata; o `final` prova que nada mudou depois dela).
   `ERRO` que os dois acusam no mesmo ponto é erro. `ERRO` de um lado só vale `CONFERIR`: abra a figura.
5. **Entrega.** Vídeo com fala só vai ao dono com o `conferir` da lista final e o `final` da voz do render sem `ERRO`
   (sem lista, só o `final`; sem faixa de voz, só o `conferir`, dito na entrega). No
   `ENTREGA.md`: o resumo do relatório e as emendas `CONFERIR` que ficaram, com timecode e o motivo. Na mensagem a
   ele, essas emendas vão listadas, para ele ouvir três pontos em vez de procurar no vídeo inteiro. Quando a versão
   abre no `/revisar`, os pontos vão como marcas (`mudancas.json` na pasta da revisão, um item por emenda, de 1,2 s
   antes a 1,6 s depois dela).

## Corte feito fora do script

- **DaVinci Resolve:** `py <c>/de_resolve.py --saida pasta/ --trilhas 1` grava a lista de planos da trilha de fala
  (`--video` quando a timeline só tem os clipes de câmera, com o áudio embutido); depois
  `ouvido.py conferir pasta/planos_A1.json`. O clipe de cada plano já é o caminho do arquivo: não precisa de
  `--audio`. A API do Resolve dá a ponta em quadros (uns 40 ms): serve para achar o problema; a medida exata sai do
  `final`, com a trilha de voz exportada.
- **Locução recortada, narração gerada em blocos:** monte a lista `{clipe, entrada_audio, saida_audio, primeira,
  ultima}` de cada fala recortada e rode o `conferir`. `primeira` e `ultima` saem do roteiro e aqui são obrigatórias:
  sem elas, uma palavra inteira que ficou fora do recorte (uma palavra curta no fim da fala) parece corte de propósito.
- **Só existe o arquivo final:** `final`, com todos os brutos de onde a fala pode ter vindo.

## Para quem revisa

Rode você mesmo o `final` sobre a voz do render (ou o `conferir` sobre a lista final de planos), sem reaproveitar o
relatório do editor. `ERRO` volta ao editor com o ponto sugerido. Leia a "Leitura das emendas" e as repetições. Não
aceite como prova: transcrição do render, "ouvido e aprovado", nem relatório de versão anterior quando a fala mudou.

## Conferir um ponto

`py <c>/ouvido.py ponto --audio bruto.wav 1971.69` mostra as letras que o modelo ouve em volta daquele instante,
as medidas quadro a quadro e o veredito do ponto como saída e como entrada. É o que se olha antes de discordar.

## Quando o dono marcar um corte de fala

A nota vira caso de teste na hora: ponto recusado, ponto corrigido e a frase dele em `<c>/testes/casos_ouvido.json`.
Depois `py <c>/testes/rodar_ouvido.py`. Se o `ouvido` não acusava o ponto recusado, o defeito é da ferramenta: ajuste
o critério até acusar, sem quebrar os outros casos, e registre em `Ilha de Edição/cortes-de-fala.md`.
