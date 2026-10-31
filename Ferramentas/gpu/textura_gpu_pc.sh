#!/bin/zsh
# Textura de película na GPU do PC (RTX 5080) pela Ponte: o substituto do textura_pc.sh de um projeto anterior, com a mesma
# interface. Manda o intermediário e o textura_gpu.py ao PC, roda numa vaga de GPU (decode NVDEC, shader em Vulkan,
# encode NVENC) e traz a entrega. O áudio do intermediário é copiado sem recodificar, como antes.
# Prévia: H.264 1080p 12 Mb/s. --4k: H.264 4K 80 Mb/s (o arquivo de upload de hoje). --4k-hevc: HEVC 10 bits 4K
# 80 Mb/s. --prores: ProRes 422 HQ. --cpu: o caminho antigo (filtro na CPU + libx264), para GPU ocupada.
# O encoder segue o veredito do validar.py no PC (CPU só no perfil em que o NVENC perdeu qualidade de forma notável).
# Uso: textura_gpu_pc.sh <intermediario_limpo.mp4> <saida> [--4k|--4k-hevc|--prores] [--nivel media] [--cpu]
set -e
AQUI="${0:A:h}"
PC=~/.local/bin/pc
ENT="$1"; SAI="$2"; shift 2
PERFIL=previa; NIVEL=media; MODO=auto
while [ $# -gt 0 ]; do
  case "$1" in
    --4k) PERFIL=master ;;
    --4k-hevc) PERFIL=master-hevc ;;
    --prores) PERFIL=prores ;;
    --nivel) NIVEL="$2"; shift ;;
    --cpu) MODO=cpu ;;
    --modo) MODO="$2"; shift ;;
    *) echo "textura_gpu_pc: opção desconhecida $1" >&2; exit 2 ;;
  esac
  shift
done
NOME=$(basename "$ENT"); SNOME=$(basename "$SAI")
VAGA=--gpu; [ "$MODO" = cpu ] && VAGA=
$PC envia "$ENT" >/dev/null && $PC envia "$AQUI/textura_gpu.py" >/dev/null
# Python do PC: PC_PYTHON, senão o python do PATH (o textura_gpu.py só usa a biblioteca padrão)
PY=${PC_PYTHON:-python}
$PC roda --nome "textura-gpu-$NOME" $VAGA --espera -- "\$a=\"\$env:LOCALAPPDATA\\Ponte\\area\"; \$env:PYTHONUTF8=1; \$env:GPU_FERRAMENTAS=\"\$env:LOCALAPPDATA\\Ponte\\gpu\"; & \"$PY\" \"\$a\\textura_gpu.py\" \"\$a\\$NOME\" \"\$a\\$SNOME\" --nivel $NIVEL --perfil $PERFIL --modo $MODO; \$r=\$LASTEXITCODE; Remove-Item \"\$a\\$NOME\"; exit \$r"
$PC traz "C:\\Users\\rolan\\AppData\\Local\\Ponte\\area\\$SNOME" "$SAI" >/dev/null
ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,pix_fmt -of compact "$SAI"
