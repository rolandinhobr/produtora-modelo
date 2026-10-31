# cortes_fala

Ponto exato de entrada e saída de cada trecho de fala, e QA das emendas, por critérios combinados. O método, os
limites numéricos e o que cada critério quer dizer estão em `Ilha de Edição/cortes-de-fala.md`: leia lá antes de
usar.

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
