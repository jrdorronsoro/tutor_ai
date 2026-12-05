#!/bin/bash
# Instala la voz castellana en un volumen propio del servicio (tutor-voz),
# para que el tutor no dependa del home del asistente.
set -euo pipefail
VOLUMEN="${VOLUMEN:-tutor-voz}"
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium"

if sg docker -c "docker run --rm -v $VOLUMEN:/voz alpine sh -c 'test -s /voz/es_ES-davefx-medium.onnx'" 2>/dev/null; then
  echo "la voz ya está en el volumen $VOLUMEN"; exit 0
fi

echo "descargando modelo al volumen $VOLUMEN…"
sg docker -c "docker run --rm -v $VOLUMEN:/voz alpine sh -c '
  apk add --no-cache curl >/dev/null &&
  curl -sL -o /voz/es_ES-davefx-medium.onnx      $BASE/es_ES-davefx-medium.onnx &&
  curl -sL -o /voz/es_ES-davefx-medium.onnx.json $BASE/es_ES-davefx-medium.onnx.json &&
  ls -l /voz'"
