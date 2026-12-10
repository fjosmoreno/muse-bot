#!/usr/bin/env bash
# Prepara o Chromium empacotado do JHOW no Mac (perfil separado).
set -euo pipefail
DEST="$HOME/.jhow/chromium"
mkdir -p "$DEST"
npx -y playwright@latest install chromium
SRC="$(find "$HOME/Library/Caches/ms-playwright" -maxdepth 5 -type d -name "Google Chrome for Testing.app" | sort | tail -1)"
if [ -z "$SRC" ]; then echo "Chromium nao encontrado."; exit 1; fi
rm -rf "$DEST/Google Chrome for Testing.app"
cp -R "$SRC" "$DEST/"
echo "$DEST/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing" > "$HOME/.jhow/browser.txt"
echo "Pronto: $HOME/.jhow/browser.txt"
