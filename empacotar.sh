#!/bin/sh
# Monta estaleiro.m3dapp. Uso: sh empacotar.sh
set -e
cd "$(dirname "$0")"
rm -rf estaleiro.m3dapp; find app -name __pycache__ -type d -prune -exec rm -rf {} +
zip -qr -X estaleiro.m3dapp m3dapp.json README.md LICENSE-pdfjs.txt app
PYTHONDONTWRITEBYTECODE=1 python3 app/verificador.py estaleiro.m3dapp
