#!/bin/bash
# Prepara a caixa de ferramentas da Produtora Rolandinho numa máquina nova (Mac com chip Apple). Pode rodar de novo.
# Dentro da pasta: .ferramentas/venv (Python com yt-dlp, Pillow, numpy e o Whisper), o motor de render compilado em
# .ferramentas/motor-render/build e revisar/editor/stage/node_modules
# (Puppeteer). Fora dela, só o que é programa do sistema: FFmpeg e Node pelo Homebrew; o Chrome é o do sistema.
# Uso: Ferramentas/caixa/instalar.sh
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"
VENV="$RAIZ/.ferramentas/venv"

echo "== Programas do sistema"
if command -v brew >/dev/null 2>&1; then
  command -v ffmpeg >/dev/null 2>&1 || brew install ffmpeg
  command -v node >/dev/null 2>&1 || brew install node
else
  command -v ffmpeg >/dev/null 2>&1 && command -v node >/dev/null 2>&1 || {
    echo "Falta o Homebrew para instalar FFmpeg e Node: https://brew.sh (depois rode este script de novo)"; exit 1; }
fi
[ -d "/Applications/Google Chrome.app" ] || echo "Aviso: instale o Google Chrome (o Puppeteer usa o do sistema)."

echo "== Python da pasta ($VENV)"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
pacotes="yt-dlp pillow numpy"
# o Whisper local também serve de reserva quando a Ponte manda transcrever no PC e ele está fora
if [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ]; then pacotes="$pacotes mlx-whisper"
else pacotes="$pacotes faster-whisper"; fi
"$VENV/bin/python" -m pip install --quiet --upgrade $pacotes

echo "== Motor do HyperFrames ($RAIZ/.ferramentas/node)"
npm install --prefix "$RAIZ/.ferramentas/node" --no-audit --no-fund --loglevel=error hyperframes@0.8.136
# o Chrome de render vai para dentro da pasta (sem isso o motor baixaria em ~/.cache)
"$RAIZ/.ferramentas/node/node_modules/.bin/browsers" install chrome-headless-shell@152.0.7977.30 \
  --path "$RAIZ/.ferramentas/chrome" >/dev/null

echo "== Motor de render (compila o motor do Mac em .ferramentas/motor-render/build)"
if command -v swiftc >/dev/null 2>&1; then
  "$VENV/bin/python" -c "import sys; sys.path.insert(0, '$RAIZ/Ferramentas/motor-render'); import motor; print(motor.motor_mac())"
else
  echo "Aviso: falta o swiftc (instale as Command Line Tools do Xcode: xcode-select --install) para o motor de render."
fi

echo "== Puppeteer (editor)"
(cd "$RAIZ/Ferramentas/revisar/editor/stage" && npm install --no-audit --no-fund --loglevel=error)

echo
"$AQUI/verificar.sh"
