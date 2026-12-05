#!/bin/bash
# Descarga la voz castellana (Piper, es_ES) a ~/.hermes/voces. Una sola vez.
set -euo pipefail
DESTINO="${DESTINO:-/home/hermes/.hermes/voces}"
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium"
mkdir -p "$DESTINO"
for f in es_ES-davefx-medium.onnx es_ES-davefx-medium.onnx.json; do
  [[ -s "$DESTINO/$f" ]] && { echo "ya está $f"; continue; }
  echo "bajando $f…"; curl -sL --max-time 600 -o "$DESTINO/$f" "$BASE/$f"
done
ls -lh "$DESTINO"
