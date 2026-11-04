#!/usr/bin/env bash
# Refaz os downloads dos pacotes 3D (todos CC0) do motor ASCII e a limpeza.
# Pacotes: Kenney Nature Kit, Kenney Mini Characters, Quaternius Stylized Nature MegaKit (Standard, grátis).
# Destino: .ferramentas/motor-ascii/assets/<kenney-nature|kenney-chars|quaternius-nature>/
# Só fica o modelo (glb/gltf+bin+texturas) e a licença. Nada que vem nos zips é executado.
# Uso: baixar.sh [pasta-destino-assets]   (padrão: o assets/ do motor, na raiz da Produtora)
# O inventario.json (categorias e animações) foi gerado à parte; ele não é refeito aqui.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
DEST="${1:-$RAIZ/.ferramentas/motor-ascii/assets}"
TMP="$(mktemp -d)"
UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
mkdir -p "$DEST/kenney-nature" "$DEST/kenney-chars" "$DEST/quaternius-nature"

# ---------------------------------------------------------------- Kenney
# kenney.nl não tem URL fixa do zip: a página tem um botão "Continue without donating" que chama
# /download-link/<id>, onde <id> = hex de "assets/<slug>". A chamada só responde com o cookie da
# página e o Referer dela (é o fluxo normal do navegador; não há captcha nem login).
kenney() {  # $1 = slug (nature-kit | mini-characters)
  local slug="$1" jar="$TMP/jar-$1" id url
  curl -sL -c "$jar" -A "$UA" "https://kenney.nl/assets/$slug" -o /dev/null
  id="$(printf 'assets/%s' "$slug" | xxd -p | tr -d '\n')"
  url="$(curl -s -b "$jar" -A "$UA" -H "Referer: https://kenney.nl/assets/$slug" \
        "https://kenney.nl/download-link/$id" | python3 -I -c 'import sys,json;print(json.load(sys.stdin)["url"])')"
  curl -sL -A "$UA" "$url" -o "$TMP/$slug.zip"
  mkdir -p "$TMP/$slug"
  unzip -q -o "$TMP/$slug.zip" -d "$TMP/$slug"
}

kenney nature-kit
cp "$TMP/nature-kit/Models/GLTF format/"*.glb "$DEST/kenney-nature/"   # a pasta "GLTF format" já traz .glb
cp "$TMP/nature-kit/License.txt" "$DEST/kenney-nature/LICENSE.txt"

kenney mini-characters
cp "$TMP/mini-characters/Models/GLB format/"*.glb "$DEST/kenney-chars/"
cp "$TMP/mini-characters/License.txt" "$DEST/kenney-chars/LICENSE.txt"

# ---------------------------------------------------------------- Quaternius (itch.io)
# Página: https://quaternius.com/packs/stylizednaturemegakit.html -> https://quaternius.itch.io/stylized-nature-megakit
# Download grátis anônimo do itch.io, em 3 passos (o mesmo do botão "Download Now" > "No thanks"):
#   1) POST <jogo>/download_url com o csrf_token da página  -> URL da página de downloads
#   2) abrir essa página e pegar o csrf_token e o upload_id do "[Standard].zip"
#   3) POST <jogo>/file/<upload_id>?source=game&as_props=1&after_download_lightbox=true -> URL assinada do zip
# Passo manual se o itch mudar o fluxo: abrir a página no navegador, "Download Now", "No thanks, just take me
# to the downloads" e baixar "Stylized Nature MegaKit[Standard].zip" (~99 MB) para a pasta temporária.
G="https://quaternius.itch.io/stylized-nature-megakit"
J="$TMP/jar-itch"
curl -sL -c "$J" -A "$UA" "$G" -o "$TMP/q1.html"
CSRF="$(grep -oE 'csrf_token" value="[^"]+' "$TMP/q1.html" | head -1 | sed 's/.*value="//')"
DU="$(curl -s -b "$J" -c "$J" -A "$UA" -H "Referer: $G" -H "X-Requested-With: XMLHttpRequest" \
      --data-urlencode "csrf_token=$CSRF" "$G/download_url" | python3 -I -c 'import sys,json;print(json.load(sys.stdin)["url"])')"
curl -sL -b "$J" -c "$J" -A "$UA" "$DU" -o "$TMP/q2.html"
CSRF2="$(grep -oE 'csrf_token" value="[^"]+' "$TMP/q2.html" | head -1 | sed 's/.*value="//')"
UPID="$(grep -oE 'data-upload_id="[0-9]+"' "$TMP/q2.html" | head -1 | grep -oE '[0-9]+')"
ZURL="$(curl -s -b "$J" -c "$J" -A "$UA" -H "Referer: $DU" -H "X-Requested-With: XMLHttpRequest" \
      --data-urlencode "csrf_token=$CSRF2" "$G/file/$UPID?source=game&as_props=1&after_download_lightbox=true" \
      | python3 -I -c 'import sys,json;print(json.load(sys.stdin)["url"])')"
curl -sL -A "$UA" "$ZURL" -o "$TMP/quaternius.zip"
mkdir -p "$TMP/quaternius"
unzip -q -o "$TMP/quaternius.zip" -d "$TMP/quaternius"
# O .gltf aponta para os PNG na mesma pasta: gltf + bin + texturas ficam juntos (FBX, OBJ e previews descartados).
cp "$TMP/quaternius/glTF/"*.gltf "$TMP/quaternius/glTF/"*.bin "$TMP/quaternius/Textures/"*.png "$DEST/quaternius-nature/"
cp "$TMP/quaternius/License_Standard.txt" "$DEST/quaternius-nature/LICENSE.txt"

echo "Pronto em $DEST. Temporários em $TMP (apague à mão quando quiser)."
du -sh "$DEST"/*
