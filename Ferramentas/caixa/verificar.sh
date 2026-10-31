#!/bin/bash
# Confere a caixa de ferramentas de Edição e Animação nesta máquina. Para instalar o que falta: instalar.sh
# Uso: Ferramentas/caixa/verificar.sh

AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"
STAGE="$RAIZ/Ferramentas/revisar/editor/stage"
PY="$RAIZ/.ferramentas/venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
falta=0

ok()     { printf "  ok     %-14s %s\n" "$1" "$2"; }
faltou() { printf "  FALTA  %-14s %s\n" "$1" "$2"; falta=$((falta + 1)); }
tem()    { command -v "$1" >/dev/null 2>&1 || [ -x "$RAIZ/.ferramentas/venv/bin/$1" ]; }

echo "Caixa de ferramentas · $(hostname -s)"
for c in ffmpeg ffprobe node npm yt-dlp; do
  if tem "$c"; then ok "$c" "$(command -v "$c" || echo "$RAIZ/.ferramentas/venv/bin/$c")"; else faltou "$c" ""; fi
done
if [ -d "/Applications/Google Chrome.app" ]; then ok "Chrome" "para o Puppeteer"; else faltou "Chrome" "instale o Google Chrome"; fi
if [ -d "$STAGE/node_modules/puppeteer-core" ]; then ok "Puppeteer" "revisar/editor/stage"; else faltou "Puppeteer" ""; fi
if [ -x "$RAIZ/.ferramentas/node/node_modules/.bin/hyperframes" ]; then ok "HyperFrames" "motor ($("$AQUI/hyperframes" --version 2>/dev/null))"
else faltou "HyperFrames" ""; fi
if "$PY" -c "import PIL" 2>/dev/null; then ok "Pillow" "$PY"; else faltou "Pillow" ""; fi
if "$PY" -c "import mlx_whisper" 2>/dev/null; then ok "Transcricao" "mlx-whisper (pasta)"
elif "$PY" -c "import faster_whisper" 2>/dev/null; then ok "Transcricao" "faster-whisper (pasta)"
else faltou "Transcricao" ""; fi

if "$PY" -c "import numpy" 2>/dev/null && [ -x "$RAIZ/.ferramentas/motor-render/build/motor-mac" ]; then ok "Motor render" "Mac compilado (motor-render/motor)"
elif "$PY" -c "import numpy" 2>/dev/null && command -v swiftc >/dev/null 2>&1; then ok "Motor render" "compila no primeiro uso"
else faltou "Motor render" "numpy na pasta e swiftc (Xcode)"; fi

if [ -x "$HOME/.local/bin/pc" ] && grep -q '"host": *"[^"]' "${PONTE_CONFIG:-$HOME/.config/ponte/config.json}" 2>/dev/null; then ok "Ponte" "configurada (pc global; transcrição e trabalho pesado no PC)"
else printf "  -      %-14s %s\n" "Ponte" "não configurada: tudo roda neste Mac (Ponte global, skill ponte-pc)"; fi

if [ $falta = 0 ]; then echo "Tudo no lugar."
else echo "$falta item(ns) faltando. Para instalar: $AQUI/instalar.sh"; fi
