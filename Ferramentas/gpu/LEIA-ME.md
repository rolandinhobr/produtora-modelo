# Render na GPU · arquivos

A regra e as receitas: `GPU.md`. Como usar numa sessão: `SKILL.md` (`/gpu`).

| Arquivo | O que é |
|---|---|
| `gpu` | o comando (`sondar`, `decode`, `encode`, `textura`, `shader`, `validar`), com o Python da pasta |
| `gpu.py` | sondagem da máquina, decode por hardware conferido por MD5, encode por perfil |
| `textura_gpu.py` | textura de película na GPU: gera o shader (`shader <nivel> <altura>`, o par do `textura.py`) e aplica (`<entrada> <saída> --nivel media --perfil previa`) |
| `textura_gpu_pc.sh` | do Mac, roda a textura no PC pela Ponte; substitui o `textura_pc.sh` (a mesma chamada, mais opções; o `--cpu` é o caminho antigo, com `-profile:v high` explícito, que é o padrão do x264 em 8 bits) |
| `margem`, `margem.py` | protege o computador principal: acima do limite (80% por padrão), pausa em pulsos curtos os processos de trabalho pesados. `margem ligar [--limite N]`, `desligar`, `estado` |
| `validar.py` | GPU × CPU nesta máquina: imagem, grão, tempo e encode, com veredito |
| `validar_pc.sh` | do Mac, roda o `validar.py` no PC pela Ponte e traz o relatório |

## Dependências

- ffmpeg com libplacebo e Vulkan (`gpu sondar` diz). PC: 9.0.2 ou mais novo (`GPU.md`, Costume), o build cheio do
  Gyan pelo winget (`winget install Gyan.FFmpeg`). Mac: `brew install ffmpeg-full molten-vk` (não confirmado) e
  `GPU_FFMPEG=/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg`, se não quiser trocar o ffmpeg do sistema.
- Python 3.8 ou mais. O `textura_gpu.py` e o `gpu.py` só usam a biblioteca padrão; o `validar.py` precisa de numpy
  (`pip install numpy`; o `validar_pc.sh` instala no PC se faltar).
- Nada de serviço on-line.

## O que fica de cada máquina (fora do Git)

`.ferramentas/gpu/` (no PC pela Ponte, `%LOCALAPPDATA%\Ponte\gpu\`): `veredito.json` (textura validada ou não, com a
versão do ffmpeg, e o encoder por perfil, gravados pelo `validar.py --gravar`), `decode.json` (que tipo de arquivo o
hardware decodifica igual ao software) e `validacao/` (relatórios).

## Exemplos

```
Ferramentas/gpu/validar_pc.sh <entrega>/trabalho/render/<vídeo_limpo>.mp4 --destino <entrega>/trabalho/render/validacao_gpu --inicio 300
Ferramentas/gpu/textura_gpu_pc.sh <intermediário_limpo.mp4> <saída.mp4> --4k
Ferramentas/gpu/gpu textura entrada.mp4 saida.mp4 --nivel media --perfil master-hevc
ffmpeg $(Ferramentas/gpu/gpu decode bruto.mp4) -i bruto.mp4 ...
```
