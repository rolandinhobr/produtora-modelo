---
name: gpu
description: Render na GPU da Produtora Rolandinho, para todas as áreas. A regra (GPU sempre que possível; CPU só com a GPU ocupada ou com perda notável de qualidade, medida), as receitas de decode, encode e filtro por máquina (PC com RTX 5080, Mac M3 Max), a textura de película na GPU (grão e halation iguais aos da CPU) e o validador que mede GPU contra CPU. Use antes de qualquer render, encode, conversão, detecção de cena ou filtro pesado de vídeo, quando pedirem textura de película, grão ou halation, quando um processo estiver lento na CPU, ou para saber o que a máquina tem.
---

# Render na GPU

`<g>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), em `Ferramentas/gpu/` da
produtora. O comando é `<g>/gpu`. A regra e as receitas estão em `GPU.md`: leia antes de escolher como rodar.

A ferramenta não decide estética. Look, intensidade da textura e formato de entrega vêm da peça (briefing, ficha,
documentação); daqui sai só o jeito mais rápido de executar sem mudar a imagem.

## Margem do computador principal

O computador que o dono está usando não pode travar por excesso de processamento. `<g>/margem` fica
ligado por padrão (80%) e só existe no Mac: o PC que recebe tarefas pela Ponte pode ir no talo. Quando o uso total passa do
limite, processos de trabalho pesados andam mais devagar, em pulsos; nada é encerrado. Apps em `/Applications`, o sistema
e o Claude ficam de fora, e ela não limita GPU nem memória. Pedidos como "desliga a margem" ou "sobe o limite para 90":
`<g>/margem desligar` ou `<g>/margem ligar --limite 90`.

## Fluxo

1. **Onde roda**: pela Ponte, `pc onde render` (ou o tipo da tarefa), como manda a regra da casa. PC com vaga de GPU
   livre: o trabalho vai para lá (`pc roda --gpu`). As duas vagas tomadas: espere a vaga ou use a GPU do Mac, se o
   trabalho tiver caminho lá; sem isso, CPU. É o único caso, além de perda medida, em que a CPU vale.
2. **O que a máquina tem**: `<g>/gpu sondar` (placa Vulkan, decoders e encoders que funcionam de verdade, veredito do
   encode). Vulkan com "software" no nome não é GPU.
3. **Receita**: decode `<g>/gpu decode <arquivo>` (só devolve o decode por hardware quando ele sai bit a bit igual ao
   software), encode `<g>/gpu encode <perfil>` (prévia, master, master-hevc, prores; segue o veredito do validador).
4. **Textura de película** (grão + halation de um projeto anterior, níveis sutil, media, marcada):
   - no PC, do Mac: `<g>/textura_gpu_pc.sh <intermediário> <saída> [--4k|--4k-hevc|--prores] [--nivel media]`
     (substitui o `textura_pc.sh`: a mesma chamada, mais opções);
   - na própria máquina: `<g>/gpu textura <entrada> <saída> --nivel media --perfil previa|master|master-hevc|prores`;
   - o shader sozinho, para outro fluxo: `<g>/gpu shader <nivel> <altura>`.
5. **Validar antes de confiar**: numa máquina nova, num ffmpeg novo ou num processo novo na GPU,
   `<g>/validar_pc.sh <vídeo>` (no PC, pela Ponte) ou `<g>/gpu validar <vídeo> --gravar` (local). Só vale "IGUAL".
   O registro fica na máquina e o `textura_gpu` só usa a GPU, no automático, depois dele; antes, roda na CPU e avisa.
   O encoder segue o veredito por perfil (perfil sem medida fica na CPU).
6. **Conferir a entrega** (ffprobe, duração, quadros, o relatório) antes de dizer que está pronta. Na entrega, diga
   por onde rodou (modo e encoder, que o `textura_gpu` imprime) e o tempo.

## Modos da textura

`cuda` (PC: NVDEC → Vulkan → NVENC sem passar pela CPU), `hw` (decode por hardware para a memória), `sw` (decode em
software, shader na GPU), `cpu` (o filtro antigo e libx264). `--modo auto` testa 10 quadros em cada um e usa o
primeiro que funciona; se ele falha no meio, passa ao seguinte. O que não deu aparece no aviso. Um modo explícito
roda sem conferir a validação (para teste).

## Testes

`<g>/gpu validar` sem vídeo usa só o quadro sintético. Aqui na nuvem (sem GPU) ele roda com Vulkan por software
(lavapipe): confere a lógica e a fidelidade, nunca o tempo.
