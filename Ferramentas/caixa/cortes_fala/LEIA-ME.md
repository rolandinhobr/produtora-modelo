# cortes_fala

Cortar, remontar e conferir fala sem comer palavra, sem sobra e sem quebrar a entonação. O passo a passo é a skill
`/cortes-de-fala` (`SKILL.md` desta pasta); o método, os limites numéricos e o que cada critério quer dizer estão em
`Ilha de Edição/cortes-de-fala.md`: leia lá antes de usar.

| Arquivo | O que faz |
|---|---|
| `entonacao.py` | `mapa`: o mapa de fala de um bruto (grupos de fala, como a voz termina, tentativas abandonadas). Também mede a entonação de cada emenda para o `ouvido` |
| `cortes_fala.py` | `cortar` (ponto exato, respiro, cruzamento, som de sala), `qa` (medida fina das emendas) e `ver` |
| `ouvido.py` | `ajustar` (move as pontas com problema e confere de novo), `conferir` (lista de cortes de qualquer origem), `final` (voz do render + brutos, sem lista), `ponto` (sonda de um instante) |
| `casar_final.py` | Descobre, só pelo som, de que pedaço de qual bruto veio cada trecho da voz final (usado pelo `final`) |
| `de_resolve.py` | Lista de planos da trilha de voz da timeline aberta no DaVinci Resolve |
| `figura.py` | Figura de cada emenda não limpa: espectro, altura da voz, letras e corte |
| `sinais.py`, `alinhar.py` | Medidas acústicas e modelo de letras (wav2vec2 em português) |
| `testes/` | `rodar_ouvido.py` (casos reais: ponto recusado e ponto corrigido), `testar_casamento.py` (prova do `final`), `rodar_casos.py` (pontas do `cortar`) |

## Ouvido e mapa de fala

```
P=Ferramentas/caixa/py; D=Ferramentas/caixa/cortes_fala
$P $D/entonacao.py mapa --audio audio/C5638.wav --palavras transcricao/C5638.json -o mapa_C5638.json
$P $D/ouvido.py ajustar  --audio C5638=audio/C5638.wav --palavras C5638=transcricao/C5638.json cortes.json -o cortes_ok.json --fig figs/
$P $D/ouvido.py conferir --audio C5638=audio/C5638.wav cortes_ok.json -o ouvido.json --fig figs/
$P $D/ouvido.py final    --final voz_final.wav --audio C5638=audio/C5638.wav --audio C5639=audio/C5639.wav -o ouvido_final.json --fig figs_final/ --mapa planos_achados.json
$P $D/ouvido.py ponto    --audio audio/C5638.wav 145.86
$P $D/de_resolve.py --saida resolve/ --trilhas 1 [--video]   # depois: ouvido.py conferir resolve/planos_A1.json
```

- **Lista de cortes** (`conferir`, `ajustar`): lista de planos na ordem em que tocam, cada um com `clipe`, entrada
  e saída em segundos do bruto (`entrada_audio`/`saida_audio`, `entrada`/`saida`, `inicio`/`fim` ou `in`/`out`).
  Opcionais: `x_entrada` e `x_saida` (metade do cruzamento centrado no corte), `fade_entrada` e `fade_saida` (fade
  inteiro que começa ou termina no corte), `primeira` e `ultima` (a palavra que abre e a que fecha o plano), `n`.
  `--audio` aceita WAV ou vídeo (o áudio é extraído uma vez, em cache). Quando o `clipe` já é o caminho do arquivo
  (lista do Resolve), `--audio` é dispensável.
- **Saídas**: `.json` e `.md` com o resumo, cada emenda não limpa (o que o bruto tem em volta do corte, o que se ouve
  na emenda montada, os problemas, o ponto sugerido, a figura), a leitura de todas as emendas e as repetições. O
  `ajustar` grava também `.mudancas.json`.
- **Tempo**: `conferir` e `ajustar`, segundos por emenda. `mapa` e `final` escrevem o bruto inteiro com o modelo de
  letras e medem a altura da voz (guardado em `~/.cache/ouvido`; a segunda vez sobre o mesmo áudio é imediata).
- **Regressão**: `$P $D/testes/rodar_ouvido.py` (os áudios ficam no NAS; em outra máquina, `--raiz-nas`). Nota nova do
  o dono sobre corte de fala entra em `testes/casos_ouvido.json` antes de qualquer ajuste de critério.

## Estado dos testes

- `rodar_ouvido.py`: 34 casos reais de 6 projetos (vários projetos), cada um com o ponto recusado e, quase sempre, o corrigido. 30 passam: o ponto recusado é acusado e
  o corrigido não sai `ERRO`. 4 são limite conhecido e não reprovam (18 ms de diferença; ruído de 42 ms sob o fade;
  respiração de entrada muito baixa no áudio cru; vogal colada em vogal).
- um projeto de filmes v8 inteiro (123 emendas, a versão que o dono viu antes de aprovar): 2 `ERRO`, 5 `CONFERIR`, 13
  sujeira, 2 ritmo, 101 limpas. É o tamanho da lista que sobra para olhar num vídeo de 23 min já polido.
- `ajustar` sobre a v6 do mesmo vídeo (a das notas "memoráveis", "diferentes", do gaguejo e do "tsk"): 17 pontas
  movidas sem ninguém decidir nada, as quatro notas resolvidas, e sobra 1 `ERRO` para quem edita (o "e|ssa" depois de
  "acompanha", que tanto pode entrar quanto sair).
- Tempos no PC (5080 dividida com outros trabalhos): `conferir` de 123 emendas com figuras, 1 min 45 s; `ajustar`,
  2 min 40 s; `final` de 23 min de áudio, 1 min 40 s; mapa de fala de um bruto de 35 min, 30 s com as letras em cache.
- `final` sobre a MIXAGEM real da v9 (com trilha e som dos inserts, contra a voz tratada do bruto): achou 122 planos e
  casou 94% da fala, mas acusou 9 `ERRO` num vídeo aprovado. Não se sabe quantos são alarme falso (ninguém ouviu);
  pelo menos um cai onde entra som de insert por cima da voz. Na mixagem cheia o `final` serve para localizar, não
  para decidir: a faixa de voz é a entrada certa.
- `testar_casamento.py` (o `final` achando as emendas sozinho, um projeto de filmes v8, 121 emendas): com a voz crua,
  116 no mesmo ponto; com a voz tratada (filtro, compressão e ruído), 111. Nenhuma emenda inventada. As que escapam
  são planos com menos de ~1,5 s de fala (sem âncora); o relatório lista a "fala do final que não casou com nenhum
  bruto", que é onde ele está cego.
- **RELATO DO LIVRO v2, o primeiro vídeo de fala livre a passar pelo ouvido** (61 min de fala remontada
  em 183 planos, já conferida por transcrição e pelo revisor, ainda sem nota do dono sobre a fala). Três conferências
  independentes: a linha do render sobre a voz crua (25 `ERRO`), a mesma linha sobre a voz tratada (24) e o `final`
  sobre o áudio do render (25). **21 emendas saem `ERRO` nas três.** Das 14 que são palavra cortada ou sobra, todas
  foram olhadas na figura e todas mostram o defeito (13 claras, 1 sobra de 65 ms); as outras 7 são palavra dobrada
  ou trecho repetido na emenda. Dos 7 erros acusados por uma conferência só, 3 foram abertos na figura: um
  falso (hesitação depois da palavra, lida como voz atravessando o corte), uma respiração tomada por voz (regra
  corrigida no mesmo dia) e um plausível (o começo de "Na época" aparado, 09:24); dois dos que só o `final` acusa
  caem em pontas que ele achou fora do lugar. Regra prática: `ERRO` que aparece na lista e na voz do render é erro; o
  que aparece num lado só vale `CONFERIR`. Quem ouve os 23 pontos é o dono
  (marcas em `revisao/v2-ouvido/` da entrega); o que ele confirmar ou recusar vira caso de teste.
- `ajustar` no RELATO: 98 pontas movidas; os `ERRO` caem de 24 para 18. O que sobra é corte no meio de palavra que
  pede decisão (entra ou sai), não ponta fora do lugar.
- `testar_casamento.py --final` (novo: o render de verdade contra a linha dele): no RELATO o `final` acha 169 de 180
  emendas no mesmo ponto, com 2 inventadas. Antes da correção de 29/11 ele esticava a ponta por cima do som de sala
  posto entre os planos e acusava palavra cortada que não existia. No um projeto de filmes a mesma correção levou a voz
  tratada de 111 para 113 de 121 (crua: 116, igual).
- Mapa de fala do bruto do RELATO (98 min): 1.941 grupos, 161 tentativas abandonadas, 10 reformuladas, 26 fins
  refeitos; 64 s no PC. Numa amostra de 40 tentativas lidas, 36 eram retomada de verdade.
- `de_resolve.py`: a leitura da timeline foi conferida no projeto do EP 09 (363 itens na V1); ainda não rodou uma
  conferência completa a partir do Resolve.
- A entonação foi calibrada só no um projeto de filmes (uma gravação, uma voz): os limites são de partida.

## cortar, qa e ver

## Instalar (uma vez por máquina)

```
.ferramentas/venv/bin/python -m pip install -r Ferramentas/caixa/cortes_fala/requisitos.txt
```

Na primeira execução o modelo de alinhamento (wav2vec2 em português, 1,2 GB) baixa do Hugging Face para o cache
da máquina. Roda em CPU (cerca de 1 min por minuto de fala, com a varredura do miolo); usa GPU (CUDA ou MPS) quando
houver. Trabalho pesado vai pela Ponte, como o resto da caixa.

## Usar

O áudio de cada clipe (WAV de voz, qualquer taxa; o mesmo canal que vai para a montagem) e a transcrição do Whisper
com palavras (`transcrever.py` da caixa) entram por nome de clipe. O fps é obrigatório: é o do bruto principal.

```
P=Ferramentas/caixa/py; C=Ferramentas/caixa/cortes_fala/cortes_fala.py
$P $C cortar --fps 29.97 --audio C5638=audio/C5638.wav --palavras C5638=transcricao/C5638.json trechos.json -o cortes.json
$P $C qa     --fps 29.97 --audio C5638=audio/C5638.wav --palavras C5638=transcricao/C5638.json cortes.json -o qa.json --ouvir qa_emendas/
$P $C ver    --audio audio/C5638.wav --palavras transcricao/C5638.json 145.3 146.3
```

- `trechos.json`: lista de `{"clipe", "inicio", "fim"}` em segundos do clipe (a decupagem), com `id`, `primeira` e
  `ultima` opcionais (o texto da palavra que abre ou fecha o trecho, quando o tempo aproximado não decide).
- `cortar` grava, por trecho: `entrada_audio` e `saida_audio` exatos; `entrada` e `saida` na grade de quadros;
  `x_entrada` e `x_saida` (metade do cruzamento: o fade vai de ponto − x a ponto + x); `ponta_entrada` e
  `ponta_saida` (confiança, critérios, o ramo da decisão e o porquê); `atenuar` (respirações e estalos do miolo,
  para baixar o volume sem cortar a imagem); `miolo` (tudo o que a varredura achou entre as palavras); `emenda_seguinte` (a pausa que se ouve na emenda com o
  trecho seguinte, o alvo pela pontuação e, quando falta, `sala_a_inserir` e `sala_de`: quanto som de sala pôr entre
  os dois planos e de que pedaço quieto do mesmo clipe tirar). Com
  `--limpar-dentro`, hesitação, fragmento e pausa longa do miolo viram corte e o trecho se divide (`12.1`, `12.2`).
  Trecho que não se resolve (palavra pedida que não está lá, trecho invertido) sai com `erro` e o lote continua.
- `qa` lê uma lista final de cortes (a do `cortar` ou a de um projeto antigo, com os mesmos campos; de preferência os
  planos como a montagem os juntou) e julga cada emenda (saída de um trecho, entrada do seguinte e o áudio da
  junção): `limpa`, `sujeira na ponta`, `conferir` ou `SUSPEITA FORTE`, com a sugestão do método para as duas
  pontas. Quando a lista traz `primeira` e `ultima` (o `cortar` traz), o QA confere essas palavras; sem elas, acha
  as palavras das pontas pelo alinhamento, o que é menos firme. `--ouvir` grava o áudio de cada emenda não limpa,
  montado com o cruzamento, para ouvir.
- `ver` imprime a tabela quadro a quadro (5 ms) de um pedaço: energia por banda acima do piso, voz, VAD, fluxo, som
  e as letras alinhadas. É o que se olha antes de discordar do script.
- `--canal N` (cortar e qa) analisa só um canal do arquivo; sem ele, a média dos canais.

Arquivos: `cortes_fala.py` (decisão e linha de comando), `sinais.py` (medidas acústicas), `alinhar.py`
(alinhamento forçado). Teste de regressão: `testes/rodar_casos.py` com os casos medidos à mão de um projeto anterior em
`testes/casos_exemplo.json` (o áudio fica no Drive do projeto, fora do Git):

```
$P Ferramentas/caixa/cortes_fala/testes/rodar_casos.py --audio C5638=... --audio C5639=... --palavras C5638=... --palavras C5639=...
```
