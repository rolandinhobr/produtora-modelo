# Render na GPU

Documento geral da produtora para render, encode e processamento pesado de vídeo e áudio. Vale para todas as áreas.
A ferramenta é esta pasta (`/gpu`, comando `Ferramentas/gpu/gpu`); como rodar está no `SKILL.md` e no `LEIA-ME.md`.

## Inegociáveis

- **GPU sempre que possível.** A CPU só se justifica em dois casos: a GPU está totalmente ocupada, ou o processo
  perde qualidade de forma notável na GPU.
  - GPU totalmente ocupada: as duas vagas de GPU do PC tomadas e o Mac sem como rodar aquele trabalho na GPU dele.
  - A perda tem de ser medida, não suposta.
- **Na GPU, a imagem sai igual à da CPU.** Igual quer dizer a mesma imagem, ou diferença imperceptível medida.

## Não fazemos

- Escolher GPU ou CPU de memória. Mede-se na máquina: `gpu sondar`, `gpu validar`.
- `-tune uhq` ou filtro temporal no NVENC com grão. É um denoise e come a textura (guia do NVENC 13, cap. 8.21).
- `prores_videotoolbox` com entrada 8 bits 4:2:0. Desloca a cor (medido na Ilha antiga, `render-no-mac.md`).
  Converta antes para `p210le`.
- Medir tempo com Vulkan de software (llvmpipe, lavapipe) como se fosse GPU.

## Costume

- **Troca medida.** Processo com visual aprovado só passa da CPU para a GPU depois de o validador dizer "igual"
  naquela máquina e com aquele ffmpeg. A ferramenta já faz assim: sem o registro do validador, a textura e o encode
  ficam na CPU, com aviso.
- **Decode por hardware conferido.** `gpu decode` compara o MD5 de 30 quadros com o do software e só devolve o
  hardware quando bate.
- **No PC, decode por `-hwaccel cuda`.** O `-hwaccel vulkan` não volta para o CUDA, e há relato de defeito no H.264
  das RTX 50 (fórum da NVIDIA, out/2026, no Linux).
- **ffmpeg 9.0.2 ou mais novo no PC.** É a versão em que a receita CUDA ↔ Vulkan foi validada (issue público, RTX
  4090). O NVDEC 4:2:2 pede 8.0 ou mais, e o `prores_ks_vulkan` pede 8.1 ou mais.

## Receitas por tarefa

O que já foi medido; o resto é ponto de partida. Como fazer em cada caso continua se decidindo testando, com o
validador.

| Tarefa | PC (RTX 5080) | Mac (M3 Max) | Observação |
|---|---|---|---|
| Decode H.264, HEVC | `-hwaccel cuda` (NVDEC; 4:2:2 10 bits só com ffmpeg 8.0 ou mais) | `-hwaccel videotoolbox` (HEVC; H.264 4:2:2 10 bits não confirmado) | sempre por `gpu decode <arquivo>` |
| Encode H.264, HEVC | `h264_nvenc`, `hevc_nvenc`: p7, hq, multipass, AQ, `b_ref_mode middle` | `h264_videotoolbox`, `hevc_videotoolbox` | `gpu encode <perfil>`; o veredito do validador decide por perfil |
| ProRes 422 HQ | `prores_ks_vulkan` (ffmpeg 8.1 ou mais), validar contra `prores_ks` | `prores_videotoolbox -profile:v hq`, entrada `p210le` | |
| Montagem (linha do tempo → arquivo) | motor de render: NVDEC + CUDA + NVENC (validado em 28/10; encoder pelo veredito) | motor de render: Metal + VideoToolbox | `/motor-render` |
| Textura de película | `textura_gpu_pc.sh` (shader no libplacebo, modo `cuda`) | `gpu textura`, se o ffmpeg tiver libplacebo com Vulkan; senão manda ao PC | ver "A textura de película" |
| Filtro novo por pixel (look, efeito) | shader do libplacebo (`custom_shader_path`), como a textura | o mesmo pelo MoltenVK, ou no motor (Metal) | medir contra a versão da CPU |
| Detecção de cena, folha numa passada | decode por `gpu decode`; escala e `select` na CPU, iguais | idem | folha com um `-ss` por quadro fica na CPU: abrir o hardware custa mais |
| Transcrição | Whisper pela Ponte: CTranslate2 4.6.3 ou mais, CUDA 12.8, `float16` (INT8 não roda no Blackwell) | `mlx-whisper` (Metal) | `caixa/transcrever.py` |
| Limpeza de voz (DeepFilterNet) | venv `dfn` do PC, `pc roda --gpu` | CPU | ganho pequeno; na CPU é o mesmo modelo |
| Grafismo em HTML | Chrome com GPU (`--gl=angle`), a testar | idem | o gargalo é a captura, não o encode |

No Mac, o `ffmpeg` do Homebrew não tem libplacebo; o `ffmpeg-full` tem (com `molten-vk` para o Vulkan sobre Metal,
não confirmado). `GPU_FFMPEG` e `GPU_FFPROBE` apontam a ferramenta para outro ffmpeg sem trocar o do sistema.

## Como medir qualidade

- **Conta sem aleatoriedade** (cor, halation, conversões): PSNR e SSIM do ffmpeg quadro a quadro e ΔE2000 por pixel.
  Igual: PSNR 50 dB ou mais, SSIM 0,998 ou mais, ΔE00 p99 até 1 (abaixo do perceptível em 99% dos pixels).
- **Aleatório** (grão, ruído): compara estatística, não pixel.
  - Desvio por plano (Y, U, V) e por faixa de luz dentro de 6%, ou de 1/4 de código de 10 bits.
  - A mesma correlação com o vizinho, entre planos e no tempo.
  - Régua: a GPU não fica mais longe da CPU do que a CPU fica dela mesma com outra semente (somada à diferença sem
    grão, que já foi julgada).
- **Encode**: VMAF (libvmaf), PSNR e SSIM contra a fonte sem perda, com o encoder de software da mesma família no
  mesmo bitrate. Perda notável = VMAF 1 ponto abaixo (sem libvmaf: SSIM 0,002 ou PSNR 0,5 dB abaixo).
- **Decode**: MD5 de cada quadro (`-f framemd5`) com e sem hardware.
- O `validar.py` faz tudo isso e imprime o veredito. Com `--gravar`, registra o resultado da máquina, que a
  ferramenta passa a seguir.

## Como a Ponte decide

1. `pc onde <tipo>` escolhe a máquina pela folga e pela velocidade (skill `ponte-pc`).
2. No PC, o trabalho de GPU ocupa uma das 2 vagas (`pc roda --gpu`).
3. As duas vagas tomadas: espere a vaga ou leve para a GPU do Mac, se o trabalho tiver caminho lá. Sem isso, CPU
   (`textura_gpu_pc.sh --cpu`).
4. Na máquina escolhida, a ferramenta acha o modo sozinha (`--modo auto`) e o encoder pelo veredito gravado
   (`.ferramentas/gpu/veredito.json`; no PC, `%LOCALAPPDATA%\Ponte\gpu\`). Sem veredito, CPU com aviso, até rodar
   o validador.

## A textura de película

O grão e a halation de um projeto anterior (`textura.py`, nível `media` escolhido pelo dono em 27/10) viraram um shader do
libplacebo. A matemática do ffmpeg foi conferida no código-fonte dele, e o resultado medido contra a CPU. O
`textura_gpu.py` explica a conta no topo e no código.

- **Medido na nuvem** (Vulkan por software, ffmpeg 6.1, 1080p e 4K, trailer e quadro sintético):
  - sem grão: PSNR de 62 a 65 dB, SSIM 0,9999, ΔE00 médio de 0,11 a 0,18 e p99 até 0,68;
  - grão com o mesmo desvio por faixa e plano, a mesma correlação e a mesma cor;
  - a GPU fica tão perto da CPU quanto a CPU fica dela mesma com outra semente: 42,7 × 42,7 dB em 1080p e 47,1 ×
    47,1 dB em 4K;
  - o tempo só vale medido no PC.
- **Medido no PC** (RTX 5080, ffmpeg 9.0.2, modo cuda, corte de 20 s do intermediário da v4 e quadro sintético,
  1080p e 4K, 28/10/2026): textura **igual** pelo validador. Sem grão PSNR 62 a 64 dB, SSIM 0,9999, ΔE00 p99 até
  0,69; correlação entre planos do grão igual à da CPU (corte 1080p, Y-U/Y-V/U-V: GPU -0,074/0,012/-0,021 × CPU
  -0,073/0,014/-0,025); duas tiragens 42,04 × 42,06 dB (1080p) e 46,72 × 46,70 dB (4K). 20:38 de vídeo: 5,4 min
  contra 16,4 na CPU em 1080p e 16,1 contra 77,7 em 4K. Encode: NVENC nos três perfis.
- **O que o filtro antigo faz e o shader repete:**
  - o grão "cinza" é colorido: o `lutyuv` converte para YUV e o `noise` põe ruído em Y, U e V;
  - o ruído RGB sai do mesmo sorteio do primeiro (mesma semente), o que soma 10% ao desvio;
  - a força e a média de cada plano vêm das tabelas exatas do ffmpeg.
- **O que não repete, de propósito:**
  - a tabela de 5120 valores do `noise`: a GPU sorteia de novo a cada pixel e quadro;
  - em 4K, o ruído que se repete a cada 2048 colunas.
- **Semente do grão:** cada arquivo de entrada tem a sua, pelo nome; `--semente` muda. Pedaços de um mesmo render
  que vão ser emendados precisam de sementes diferentes.
- **Diferença conhecida:** o swscale da CPU converte YUV ↔ RGB com ganho 0,34% fora (o branco vira 943, não 940); a
  GPU faz a conta exata. Dá até 1 código de 10 bits na imagem e, perto do branco, menos de 1/4 de código no grão.
- **Matriz do grão de cor:** o filtro antigo converte o YUV do grão para RGB com a matriz que o ffmpeg negocia para
  aquele quadro. No ffmpeg 6.1 o quadro saía sem etiqueta (BT.601); do 7.1 em diante o filtergraph herda a etiqueta
  da entrada, e com o intermediário BT.709 a conta vira BT.709. Com o BT.601 fixo no shader, o grão de U e V da GPU
  vazava para o Y de saída (correlação Y-U -0,17, Y-V -0,15, U-V 0,15 contra ~0 da CPU no PC, 28/10/2026). Agora a
  ferramenta roda 1 quadro do filtro da CPU com a mesma entrada, lê no log do ffmpeg a matriz e a faixa do grão e
  gera o shader com elas (sem a informação, BT.601 limitado, como no 6.1).
- **Cor do 4:2:0:** entra e sai pelo mesmo filtro do swscale (bicúbico, C = 0,6), sem pontilhado. Com o padrão do
  libplacebo, o grão de cor saía 17% mais fraco.
