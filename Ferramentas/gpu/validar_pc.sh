#!/bin/zsh
# Roda o validar.py no PC (RTX 5080) pela Ponte, numa vaga de GPU, e traz o relatório para o Mac.
# Grava no PC o veredito (textura e encode), que o textura_gpu.py de lá passa a seguir. Instala o numpy se faltar.
# Uso: validar_pc.sh <vídeo de teste> [--destino <pasta local do relatório>] [opções do validar.py, ex.: --inicio 300]
# O vídeo pode ser qualquer um; o ideal é o intermediário limpo do motor (HEVC 10 bits), como na entrega real.
set -e
AQUI="${0:A:h}"
PC=~/.local/bin/pc
VID="$1"; shift
DEST="$PWD/validacao_pc"
OPC=()
while [ $# -gt 0 ]; do
  if [ "$1" = --destino ]; then DEST="$2"; shift 2; else OPC+=("$1"); shift; fi
done
NOME=$(basename "$VID")
PASTA="validacao_$(date +%Y%m%d-%H%M%S)"     # uma por rodada: duas validações não apagam uma à outra
for f in "$VID" "$AQUI/textura_gpu.py" "$AQUI/validar.py"; do $PC envia "$f" >/dev/null; done
PY=${PC_PYTHON:-python}
set +e
$PC roda --nome "validar-gpu" --gpu --espera -- "\$a=\"\$env:LOCALAPPDATA\\Ponte\\area\"; \$env:PYTHONUTF8=1; \$env:GPU_FERRAMENTAS=\"\$env:LOCALAPPDATA\\Ponte\\gpu\"; & \"$PY\" -c 'import numpy' 2>\$null; if (\$LASTEXITCODE) { & \"$PY\" -m pip install --user --quiet numpy }; & \"$PY\" \"\$a\\validar.py\" \"\$a\\$NOME\" --saida \"\$a\\$PASTA\" --gravar ${OPC[*]}; \$r=\$LASTEXITCODE; Remove-Item \"\$a\\$NOME\"; exit \$r"
R=$?
set -e
# 0 = IGUAL, 1 = DIFERENTE (o relatório diz o quê); outro código = o validador nem terminou
if [ $R -gt 1 ]; then echo "validar_pc: o validador falhou no PC (código $R); veja a saída acima" >&2; exit $R; fi
mkdir -p "$DEST"
for f in relatorio.md relatorio.json; do
  $PC traz "C:\\Users\\rolan\\AppData\\Local\\Ponte\\area\\$PASTA\\$f" "$DEST/$f" >/dev/null
done
echo "relatório: $DEST/relatorio.md"
grep -E "^- veredito" "$DEST/relatorio.md" || true
exit $R
