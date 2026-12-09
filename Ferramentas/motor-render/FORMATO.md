# Linha do tempo do motor de render

A linha do tempo é um JSON e é a fonte de toda decisão. O motor não tem padrão estético: look, LUT, curva,
saturação, nitidez, grão, desfoque, loudness, fades e transições só existem se estiverem aqui. Sem pedido, imagem e
som saem como vieram, só convertidos para o formato de entrega. Caminhos relativos partem da pasta do JSON. Tempos em
segundos.

```json
{
  "entrega": {"arquivo": "saida/final.mp4", "largura": 1920, "altura": 1080, "fps": "30000/1001",
              "codec": "hevc10", "cor": "rec709", "bitrate": "40M",
              "audio": {"taxa": 48000, "canais": 2, "codec": "aac", "bitrate": "320k"}},
  "decisoes": {"escala": "lanczos", "fps": "repetir"},
  "fontes": {"cam": "brutos/C0001.MP4", "tela": {"arquivo": "brutos/tela.mov", "etiquetas": {"matriz": "bt709"}}},
  "video": [
    [{"fonte": "cam", "em": 0, "entrada": 12.5, "duracao": 4.0, "cor": [{"lut": "luts/slog3_709.cube", "resulta": "rec709"}]},
     {"fonte": "tela", "em": 4.0, "entrada": 0, "saida": 6.0, "encaixe": "conter"}],
    [{"fonte": "arte/titulo.png", "em": 1.0, "duracao": 2.0, "fade_in": 0.3, "fade_out": 0.3}]
  ],
  "audio": [
    [{"fonte": "cam", "em": 0, "entrada": 12.5, "duracao": 4.0},
     {"fonte": "tela", "em": 3.8, "entrada": 0, "duracao": 2.2, "cruzamento": 0.2}],
    [{"fonte": "trilha.wav", "em": 0, "duracao": 6.0, "ganho_db": -18, "fade_out": 1.5}]
  ]
}
```

## entrega (obrigatória)

| Chave | Valores | Sem ela |
|---|---|---|
| `arquivo` | caminho da saída (`.mp4` para H.264/HEVC, `.mov` para ProRes) | erro |
| `largura`, `altura` | pixels (pares em 4:2:0 e 4:2:2) | erro |
| `fps` | `25`, `"30000/1001"`, `"24000/1001"`... | erro |
| `codec` | `h264` (8 bits 4:2:0), `hevc` (8 bits), `hevc10` (10 bits 4:2:0), `prores422`, `prores422hq` (10 bits 4:2:2), `prores4444` (4:4:4, sem alfa na saída) | erro |
| `cor` | `rec709`, `rec2020-pq`, `rec2020-hlg` (HDR pede 10 bits) | `rec709`, anotado no relatório |
| `bitrate` | `"40M"`, `"8000k"` (H.264/HEVC) | 0,20 bit por pixel no H.264, 0,12 no HEVC (×1,25 em 10 bits), anotado |
| `duracao` | segundos | fim do último item |
| `audio.taxa`, `audio.canais` | Hz, 1/2/6/8 | 48000, 2 |
| `audio.codec`, `audio.bitrate` | `aac` (mp4) ou `pcm` (24 bits, mov) | `aac` 320k no mp4, `pcm` no mov |
| `audio.loudness` | `{"alvo_lufs": -14, "pico_dbtp": -1, "limitar": false}` | nenhum ajuste de volume |

Onde não há imagem, o quadro é preto; onde não há som, silêncio.

## fontes (opcional)

Apelidos para os brutos. `etiquetas` sobrepõe o que o arquivo diz (ou não diz): `faixa` (`tv`/`pc`), `matriz`,
`primarias`, `curva` (nomes do ffmpeg; aceita `pq`, `hlg`, `srgb`, `bt601`, `p3`). Use quando o relatório disser que
deduziu com confiança baixa ou quando o arquivo mente.

## video

Lista de faixas; a primeira fica embaixo. Cada faixa é uma lista de itens.

| Chave | O que é |
|---|---|
| `fonte` | apelido ou caminho (vídeo ou imagem) |
| `em` | início na linha do tempo |
| `entrada` | ponto de entrada na fonte (0 = primeiro quadro) |
| `duracao` ou `saida` | duração na linha, ou ponto de saída na fonte; sem os dois, até o fim da fonte (imagem pede `duracao`) |
| `velocidade` | 1 = normal; 2 = o dobro (quadros pulados ou repetidos; para misturar, peça `fps_conversao`) |
| `retangulo` | `[x, y, w, h]` de destino no quadro de saída, em pixels (padrão: o quadro todo) |
| `recorte` | `[x, y, w, h]` da fonte em pixels, ou `"auto"` para medir a barra preta no trecho (cropdetect) e tirá-la |
| `encaixe` | quando a proporção do recorte e a do retângulo diferem: `cobrir` (corta, centrado no `foco`), `conter` (cabe inteiro; o resto mostra o que está embaixo), `esticar`. Sem ele, com proporções diferentes, o motor para e pede |
| `zoom`, `foco` | zoom fixo ≥ 1 dentro do recorte, centrado em `foco` `[fx, fy]` (frações) |
| `anim` | chaves de enquadramento `[{"t": 0, "zoom": 1, "foco": [0.5, 0.5]}, {"t": 3, "zoom": 1.2}]` (t no item); `anim_curva`: `linear` (padrão) ou `suave` |
| `escala` | filtro deste item: `lanczos`, `bilinear`, `vizinho` (sobrepõe `decisoes.escala`) |
| `cor` | cadeia de cor, na ordem (abaixo) |
| `filtros` | cadeia do ffmpeg espacial ou temporal (nitidez, grão, desfoque, estabilização...), aplicada aos quadros da fonte **antes** da cor, sem mudar o tamanho; leva o item para a leitura pela reserva |
| `opacidade` | 0–1 |
| `fade_in`, `fade_out` | rampa linear de opacidade, em segundos (sobre o que está embaixo, ou preto) |
| `alfa` | `false` ignora o alfa da fonte (o padrão é usar quando a fonte tem) |
| `fps_conversao`, `desentrelacar` | sobrepõem as decisões gerais neste item |

Dissolve = dois itens sobrepostos em faixas diferentes, o de cima com `fade_in`. Transições de outros tipos (cortina,
deslize, flash) ainda não existem no motor.

### cor

Lista de etapas, aplicadas em R'G'B' da fonte (decodificado pela matriz e faixa dela), na ordem:

- `{"lut": "arquivo.cube"}`: LUT 3D (tetraédrica) ou 1D, com DOMAIN_MIN/MAX.
- `{"cdl": {"slope": [r, g, b], "offset": [...], "power": [...], "sat": 1.0}}` ou `{"cdl": "arquivo.cc"}`: ASC CDL
  (clamp depois do SOP; saturação com os pesos do Rec.709; clamp no fim).
- `{"ffmpeg": "eq=contrast=1.1,curves=..."}`: filtros pontuais do ffmpeg (só olham o próprio pixel: lut3d, lutrgb,
  eq, curves, colorchannelmixer, colorbalance, colorlevels, hue, huesaturation, selectivecolor, vibrance, exposure,
  colortemperature, colorize, monochrome, negate...). Filtro espacial aqui é erro: vai em `filtros`.

Cada etapa pode dizer em que espaço o sinal fica depois dela: `"resulta": "rec709"` (ou `rec2020-pq`,
`rec2020-hlg`, ou `{"primarias": ..., "curva": ...}`). Sem `resulta`, o sinal continua no espaço da fonte. Do espaço
final da cadeia, o motor converte para o de entrega (só o necessário).

A cadeia inteira, com a conversão de entrega, é assada numa LUT 3D sobre a grade de códigos da fonte e consultada na
GPU. Sem cadeia e sem mudança de primárias ou curva, é uma matriz exata.

## audio

Lista de faixas de itens; todas são somadas com ganho unitário (sem normalização automática).

| Chave | O que é |
|---|---|
| `fonte`, `em`, `entrada`, `duracao`/`saida` | como no vídeo |
| `trilha` | qual trilha de áudio do arquivo (0, 1...); obrigatória quando há mais de uma |
| `canais` | mapa de canais na sintaxe do `pan` do ffmpeg (`"c0=c0\|c1=c0"`) |
| `ganho_db` | ganho fixo |
| `fade_in`, `fade_out`, `curva` | fades (curva do `afade`: `tri` linear é o padrão, `qsin`, `esin`, `log`...) |
| `cruzamento` | segundos de cruzamento com o item anterior da mesma faixa: este item tem de começar esse tanto antes do fim do anterior; os dois ganham o fade |

O áudio de um vídeo só entra se estiver aqui. Mono numa saída estéreo vai igual para os dois canais, sem mudar o
nível.

## decisoes

Conversões técnicas que não são neutras. As de diferença invisível o motor faz pelo padrão mais fiel e avisa no
relatório; as de diferença visível ou audível só acontecem com a decisão aqui (sem ela, o motor para com código 3 e
lista o que decidir).

| Chave | Quando é pedida | Valores |
|---|---|---|
| `hdr_para_sdr` | fonte PQ/HLG em entrega SDR | `{"operador": "bt2390" \| "hable" \| "reinhard" \| "mobius" \| "recortar", "pico_nits": 1000, "branco_nits": 203}` ou `{"lut": "pq_para_709.cube"}`. Sem MaxCLL no bruto, `pico_nits` é obrigatório |
| `sdr_para_hdr` | fonte SDR em entrega HDR | `{"branco_nits": 203}` |
| `hdr_para_hdr` | PQ ↔ HLG | `{"pico_hlg_nits": 1000}` |
| `gamut` | primárias largas (Rec.2020, P3) em entrega Rec.709 | `"recortar"` |
| `fps` | cadência de razão não inteira (ex.: 24 → 30) | `repetir`, `misturar` (framerate), `interpolar` (minterpolate) ou `{"ffmpeg": "..."}` |
| `escala` | ampliação acima de 1,5× | `lanczos`, `bilinear`, `vizinho` |
| `desentrelacar` | fonte entrelaçada | `{"filtro": "bwdif" \| "yadif", "modo": "quadro" \| "campo"}` |
| `downmix` | mais canais na fonte que na saída | `"ffmpeg"` (matriz padrão) ou expressão do `pan` |

Feitas sem perguntar, com aviso: matriz e faixa (exatas), conversão colorimétrica entre primárias próximas (601 ↔
709) ou para um gamut maior, escala até 1,5× (Lanczos-3), cadência de razão inteira (repete ou pula por igual),
quadro variável (o quadro que estava na tela no instante), reamostragem de áudio (soxr), mono para estéreo, pixel não
quadrado (desenhado na proporção de exibição), rotação do arquivo (aplicada).

## Relatório

O encoder não é da linha do tempo: o motor segue o veredito do `/gpu` da máquina (`Ferramentas/gpu/GPU.md`) e diz no
relatório qual usou e por quê. Cada render grava `<saída>.relatorio.md`: por bruto, o que leu, o que deduziu (com o motivo) e o que fez; os avisos e
as decisões pendentes. `motor avaliar` faz só a parte dos brutos; `motor plano` resolve tudo sem renderizar.

## Travamento no Mac

**O que aconteceu.** No master 4K da v9 do um projeto de filmes ASSUSTADORES, o `motor-mac` parou cinco vezes (3 partes,
2 partes e 1 parte): motor e ffmpeg em 0% de CPU, a parte sem crescer. Contando os quadros gravados (`icpf` no
ProRes), cada parte parou exatamente no quadro em que um item lido por hardware terminava (trailer ou clipe 1080p sob
o PNG preto com crédito), e o log do sistema de cada processo para em `FigAssetReaderTrackFinalize / Invalidate`: o
motor ficava preso desmontando o `AVAssetReader` (`cancelReading()` e a liberação), na thread principal, que nunca
atendia a fila principal. Não reproduziu fora daquela hora (o PC lia o mesmo NAS ao mesmo tempo): é uma corrida
que depende de carga. Uma outra parte (a parte_01 do caso 1, 184 bytes) não travou, caiu: uma gravura de 4488x6666
lida pela reserva pedia uma textura de 4 × 6666 = 26664 de altura, acima do limite de 16384 do Metal ("failed
assertion Texture Descriptor Validation").

**Correção (motor.swift e motor.py).**
- O leitor por hardware desmonta numa fila de fundo (`desmonta()`): o render não espera o `cancelReading()`.
- O render roda numa thread de trabalho, e a thread principal fica em `dispatchMain()`, atendendo a fila principal
  que o AVFoundation pode pedir.
- O leitor pela reserva fecha o pipe antes de encerrar o ffmpeg e, se ele não sair em 5 s, `SIGKILL`: o ffmpeg que
  ainda tem quadros fica preso no `write()` do pipe cheio, e o SIGTERM dele é reiniciado ali (reproduzido isolado).
- Os 4 planos da reserva vão em grade (2 ou 4 colunas) quando 4 × a altura passaria de 16384.
- Vigia no `motor.py` (`MOTOR_VIGIA`, padrão 300 s): parte que não cresce nesse tempo tem o grupo de processos
  morto e é refeita uma vez; na segunda, o motor para com erro (nunca espera sem prazo).

Conferido: a mesma faixa sai idêntica quadro a quadro (framemd5) antes e depois da correção; as gravuras altas saem
certas; as faixas que travaram rodaram inteiras com 1 e com 3 partes.

`MOTOR_FAIXA="a:b"` renderiza só os quadros [a, b), sem áudio (render dividido entre máquinas); `MOTOR_SO_AUDIO=1`
faz só o áudio, com o loudness da linha inteira, num vídeo preto mínimo.

## Falha de leitura do NAS
A leitura por SMB às vezes some por um instante e o AVFoundation diz "sem trilha de vídeo" num arquivo bom (v1 a v3
de Jogos Vorazes). Sem copiar mídia para o disco local:
- `motor-mac` reabre o arquivo até 6 vezes, com espera crescente (2,5 s, 5 s, ...), antes de desistir.
- `motor.py` roda cada parte em blocos de `MOTOR_BLOCO` quadros (padrão 2400), um arquivo por bloco. Bloco que falha
  ou trava é refeito sozinho (até 4 vezes, com espera); os prontos ficam, e no fim os blocos se juntam na parte.

## Render dividido entre máquinas

o dono: "pq vc nunca quebra esses renders em 2 pra usar os 2 pcs juntos?". Dividir o vídeo em partes para renderizar
em mais de uma máquina é a estratégia padrão. Só não se divide quando prejudica a qualidade ou fica mais lento que
uma máquina só (vídeo curto, em que preparar e enviar pesa mais que o render).

O motor faz sozinho (`divide.py`) quando o destino é o PC e há 2 PCs com a GPU livre:
- cada PC renderiza uma faixa (`MOTOR_FAIXA`), pelo peso de `pc onde render --lote`; o áudio sai uma vez
  (`MOTOR_SO_AUDIO`); o Mac junta sem recodificar;
- confere a contagem de quadros, por framemd5 12 quadros de cada lado de cada emenda, e decodifica o arquivo juntado
  inteiro (`ffmpeg -v error ... -f null -`) antes de ele virar a saída;
- **H.264, HEVC e ProRes.** H.264 e ProRes se juntam por concat com cópia de stream. ProRes medido em 07/12/2026
  (422 HQ 1080p, 288 quadros, 5080: 0-78, 3090: 78-288): sem erro, 288 quadros no ffmpeg e no AVFoundation, um só
  `stsd`. Nos dois PCs o ProRes sai no `prores_ks` (sem veredito de ProRes na GPU); se um ganhar veredito e o outro
  não, os encoders diferem e o motor não divide.
- **HEVC entre a 5080 e a 3090 (medido em 07/12/2026):** a única diferença de cabeçalho é o
  `sign_data_hiding_enabled_flag` do PPS (5080 = 1, 3090 = 0; VPS e SPS iguais). Por concat com cópia, o MP4 guardava
  só o PPS da primeira faixa e a segunda não decodificava (ffmpeg: `cu_qp_delta` fora da faixa; AVFoundation parava
  no último quadro da primeira faixa). A junção agora passa cada faixa a Annex B (cada IRAP leva o próprio
  VPS/SPS/PPS), junta os bytes, remuxa como `hev1` (o muxer mantém os parâmetros dentro do stream) e troca a etiqueta
  da amostra para `hvc1` (4 bytes no `stsd`), que é a que a Apple abre (`hev1` puro o AVFoundation recusa). Sem
  recodificar, sem perda. Medido num render 4K HEVC 10 bits de 288 quadros (5080: 0-119, 3090: 119-288): o ffmpeg
  decodifica tudo sem erro; o AVFoundation (VideoToolbox) dá os 288 quadros idênticos bit a bit aos do ffmpeg e às
  faixas, inclusive buscando no meio da segunda faixa; cor Rec.709 e áudio inteiros;
- **PC livre = GPU livre**: uso da GPU abaixo de `MOTOR_GPU_USO_MAX` (50%) e `MOTOR_VRAM_MIN_MB` livres (6000).
  Antes valia "nenhum job rodando", e qualquer job de CPU deixava a 3090 parada. A vaga `--gpu` da Ponte ainda põe a
  faixa na fila se as vagas estiverem cheias;
- não divide se a linha tem menos de `MOTOR_DIVIDIR_MIN` quadros (2400; vídeo curto fica mais lento dividido: 288
  quadros levaram 46 s em dois PCs e 28 s num só), sem disco (medido onde o espelho mora de fato), sem o ambiente
  `motor-gpu`, ou se os PCs usariam encoders diferentes (veredito do `/gpu`);
- **sem divisão, o PC é o que o `pc onde render` escolher**, pela hierarquia: a 5080 do
  MONOBLOCO se está parada; com ela já trabalhando, a 3090 do PRESENTEBRANCO parada, para não pôr dois renders
  juntos na 5080. Dividido, a 5080 pega a primeira faixa e as faixas seguem a velocidade medida (3090 = 0,74 da 5080
  em 4K HEVC; `velocidade_pcs` no `pc.py`). `MOTOR_PC=monobloco|presentebranco` fixa um;
- a limpeza do espelho de cada PC passa pelo agente dele (`pc espelho apaga --pc <nome>`);
- `MOTOR_DIVIDIR=0` desliga. O Mac não entra na divisão: o motor dele é outro (Metal) e a emenda mudaria a imagem.
- Caminho `/Users/...` no PC ganha a letra do disco do sistema (`comum.local`): a raiz do espelho pode ser um link
  para outro disco (no PresenteBranco, `C:\Users\<USUARIO>` → `E:\Ponte\espelho`), e sem a letra o Windows
  completava com o disco do processo (`E:\Users\...`, fonte "não existe").
- Vigia: no PC a imagem cresce no `.h264`/`.hevc` e o vigia conta esses arquivos também.
- Onde o motor mora: `Ferramentas/motor-render/`. O código viaja dentro da pasta de cada render; não espelhe a pasta
  do motor no PC.
