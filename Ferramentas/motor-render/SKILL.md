---
name: motor-render
description: Motor de render da Produtora Rolandinho. Recebe uma linha do tempo em JSON (clipes, faixas de áudio, enquadramento, cor por item, sobreposições, formato de entrega) e entrega o arquivo final pela GPU numa passada, no Mac (AVFoundation, Metal, VideoToolbox) ou no PC (NVDEC, CUDA, NVENC). Não toma decisão estética e avalia cada bruto. Use quando uma entrega precisar virar arquivo final a partir de uma montagem decidida, quando pedirem para renderizar, exportar ou "tirar o master", ou para avaliar brutos (etiquetas de cor, HDR, log, quadro variável) antes de montar.
---

# Motor de render

`<mr>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), em `Ferramentas/motor-render/`
da produtora. O comando é `<mr>/motor`.

O motor só atua na hora do render. Toda decisão vem da linha do tempo (`FORMATO.md`): sem pedido, imagem e som saem
como vieram, só convertidos para o formato de entrega. Look, LUT, curva, nitidez, grão, loudness, fades e transições
vêm da peça (briefing, ficha, documentação da área e do projeto), nunca do motor. Conversões técnicas que mudam o
resultado de forma visível sem decisão na linha fazem o motor parar e pedir.

Render na GPU segue a regra da casa em `Ferramentas/gpu/GPU.md` (GPU sempre que possível; CPU só com a GPU ocupada ou
perda notável medida). O motor lê o veredito do validador do `/gpu` para escolher o encoder. **A textura de película
(grão + halation) não é do motor**: ela entra depois, sobre o arquivo que o motor entrega, pelo `/gpu`
(`Ferramentas/gpu/textura_gpu_pc.sh` no PC, `gpu textura` no Mac), quando a peça pedir.

## Fluxo

1. **Avaliar os brutos** antes de montar a linha: `<mr>/motor avaliar <arquivos...>`. O relatório diz, por bruto, o
   que leu (codec, bits, subamostragem, etiquetas de cor, HDR, log de câmera, quadro variável, rotação,
   entrelaçamento, alfa, áudio), o que deduziu quando faltou etiqueta (e por quê) e por onde vai ler (hardware ou
   reserva pelo ffmpeg).
2. **Escrever a linha do tempo** (`FORMATO.md`) com o que foi decidido para a peça. Dedução com confiança baixa no
   relatório: confirme e, se for o caso, corrija em `fontes.<x>.etiquetas`.
3. **Conferir sem renderizar**: `<mr>/motor plano <linha.json>`. Código 3 = decisões pendentes, listadas com as
   opções e a chave. Decisão estética ou de conversão visível é do dono (ou da documentação do projeto): pergunte,
   não escolha.
4. **Renderizar**: `<mr>/motor render <linha.json>`. O `--onde auto` (padrão) pergunta ao `pc onde render` e,
   dando PC, manda o render inteiro pela Ponte; `--onde mac|pc` força. Saem o arquivo e `<saída>.relatorio.md`
   (no PC, voltam pelo espelho para a mesma pasta do Mac).
5. **Conferir a entrega** (ffprobe, quadros, duração, relatório) antes de dizer que está pronta. Na entrega, cite o
   relatório e os avisos dele.

Códigos de saída: 0 pronto, 2 erro de linha ou de bruto (a mensagem diz o quê), 3 decisão pendente.

## Como funciona

- `motor.py` avalia os brutos (`bruto.py`), resolve a linha num plano quadro a quadro (`linha.py`) e assa a cor de
  cada fonte numa LUT 3D (`cor.py`): a cadeia pedida roda exatamente sobre uma grade de códigos da fonte, e a GPU só
  consulta a LUT. Sem cadeia, uma matriz exata.
- Mac: `mac/motor.swift`, compilado sozinho em `.ferramentas/motor-render/build/` quando o fonte muda. O quadro fica
  na GPU do decode ao encode; as partes (cortadas no início de itens que cobrem o quadro) rodam em paralelo e se juntam
  por cópia de stream. O áudio é mixado no ffmpeg enquanto a imagem renderiza.
- PC: `pc/motor_pc.py` (NVDEC + PyTorch CUDA + NVENC), no Python `motor-gpu` da Ponte
  (`%LOCALAPPDATA%\Ponte\venvs\motor-gpu`: PyTorch CUDA, PyNvVideoCodec, numpy). Do Mac, o render vai inteiro: a
  Ponte espelha o código do motor e uma pasta própria do render (`.ferramentas/motor-render/pc/<hash>/`): a linha com
  cada arquivo no caminho que o PC lê, os arquivos que só existem no disco do Mac (como link físico, sem ocupar espaço)
  e a saída. O que está no Google Drive o PC lê pelo Drive dele (`G:\Meu Drive\`, ou `MOTOR_DRIVE_PC`) quando o
  arquivo de lá tem o mesmo tamanho; o que ainda não subiu vai pelo espelho, então o render nunca espera a
  sincronização. O que está no NAS, pela rede. Não existe caso em que o PC recuse por causa de onde os arquivos estão. Roda numa vaga de GPU (`pc roda --espelho --gpu`), traz a saída e o relatório e os põe onde a linha
  pediu. Não
  precisa da produtora instalada no PC; `pc_python` em `.ferramentas/motor-render/config.json` troca o Python. Nunca
  rode `pc atualiza` nem `pc instalar` por causa do motor.
- **Encoder pelo veredito do `/gpu`** (`encode.py`), por perfil: H.264 até 1080p é `previa`, acima é `master`, HEVC é
  `master-hevc`, ProRes é `prores`. Veredito "gpu": VideoToolbox no Mac, NVENC no PC (receita do GPU.md: p7, alta
  qualidade, multipass), `prores_ks_vulkan` para ProRes no PC. Veredito "cpu" **ou sem veredito para o perfil**:
  libx264, libx265 ou prores_ks num ffmpeg que recebe o quadro pronto por um pipe, com aviso no relatório (troca medida,
  GPU.md). O veredito do Mac fica em `.ferramentas/gpu/veredito.json`; o do PC, em `%LOCALAPPDATA%\Ponte\gpu\`. Enquanto
  o Mac não tiver veredito, o motor do Mac codifica na CPU. `--encoder gpu|cpu` força.
- Cache, LUTs assadas, PTS dos brutos e o build ficam em `.ferramentas/motor-render/` (fora do Git).

## Validado

- **Testes curtos** (`testes/rodar.py`) no Mac e no PC: casos 1 e 3 passam nas duas máquinas, com os mesmos números
  (ProRes pelo `prores_ks`, sem veredito de ProRes). Caso 2 (LUT + CDL × ffmpeg) segue pendente, igual nas duas.
- **Prévia real, PC × Mac**: dois trechos da A7 IV (H.264 4:2:2 10 bits, 4K, faixa cheia, 48 s) numa prévia H.264
  1080p a 12 Mb/s, 1439 quadros.
  - PC (RTX 5080): NVDEC 4:2:2, Lanczos e cor em CUDA, NVENC. Render em 22,5 s; 32,5 s o comando inteiro a partir do
    Mac, com o espelho já enviado (o primeiro envio de ~1 GB de bruto somou 18 s).
  - Mac (M3 Max): 19,3 s com AVFoundation e VideoToolbox; 109,5 s codificando no libx264 (sem veredito no Mac); 38,4 s
    lendo pelo ffmpeg (estes trechos cortados por cópia têm lista de edição, ver abaixo).
  - Imagem: os dois mostram o quadro certo nos dois trechos (casado quadro a quadro com o decode do ffmpeg). PC × Mac:
    PSNR Y 49,6 dB, SSIM 0,991, a mesma distância que VideoToolbox × libx264 têm entre si no Mac (49,9 dB, 0,991):
    sobra só a perda dos encoders. Com a mesma entrada e saída ProRes, a escala 4K→1080p do PC e a do Mac ficam a 58 dB
    uma da outra e a 57–60 dB do Lanczos do ffmpeg.
- **Corrigido na validação:** a entrada contava do primeiro pacote, não do `start_time` (em arquivo cortado por cópia,
  13 quadros adiantados); no Mac, fonte em faixa cheia tinha a faixa comprimida duas vezes; etiqueta de cor só na saída
  do ffmpeg fazia ele converter a matriz no meio; MKV com base de 1 ms lia 30,3 em vez de 29,97 q/s.

## Limites conhecidos

- **Lista de edição no Mac:** arquivo cujo início está escondido por lista de edição (corte por cópia de stream, alguns
  exports) é lido pelo ffmpeg no Mac, mais devagar: o AVFoundation não esconde esses quadros do mesmo jeito (fica até
  14 quadros fora). O NVDEC do PC respeita a lista. Bruto original de câmera não tem isso.
- `prores_ks_vulkan` (ProRes na GPU do PC) não foi testado com o motor: só entra com veredito "gpu" para `prores`.
- Mac e PC não saem bit a bit iguais (encoders e escala diferentes); a diferença medida está acima.

## Testes

`Ferramentas/caixa/py <mr>/testes/rodar.py`: quatro brutos sintéticos de 2 s em 640×360 e três casos, cada um rodado
uma vez (as tolerâncias estão no topo do arquivo). Leva segundos. Sem benchmark, sem 4K, sem material real.
`MOTOR_ONDE=mac|pc` escolhe a máquina dos testes (sem ela, vale o `--onde auto`).

## Dois PCs ao mesmo tempo

Render no PC se divide sozinho entre os PCs com a GPU livre, em H.264, HEVC e ProRes (desde 07/12/2026, sem recodificar);
é a estratégia padrão, salvo quando perde qualidade ou fica mais lento que uma máquina só. Sem divisão, vai ao PC que
o `pc onde render` escolher: a 5080 (MONOBLOCO) se está parada; com ela já trabalhando, a 3090 (hierarquia,
skill `ponte-pc`). Regras e conferência: `FORMATO.md`, "Render dividido entre
máquinas".
