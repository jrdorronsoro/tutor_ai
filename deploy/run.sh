#!/bin/bash
# Construye y levanta el contenedor del tutor. Sin sudo: usa sg docker.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ENV_FILE:-/home/hermes/.hermes/tutor.env}"
NOMBRE="${NOMBRE:-tutor-ai}"
PUERTO="${PUERTO:-8032}"

[[ -r "$ENV_FILE" ]] || { echo "falta $ENV_FILE (TUTOR_PASSWORD, TUTOR_PIN)"; exit 1; }

sg docker -c "docker build -q -t tutor-ai:latest -f '$RAIZ/deploy/Dockerfile' '$RAIZ'" >/dev/null || { echo "build falló"; exit 1; }
sg docker -c "docker rm -f $NOMBRE" >/dev/null 2>&1 || true
sg docker -c "docker run -d --name $NOMBRE --restart unless-stopped \
  -p 127.0.0.1:$PUERTO:8000 \
  --env-file '$ENV_FILE' \
  -v tutor-datos:/data \
  -v /home/hermes/.hermes/voces:/app/voces:ro \
  --memory 384m --cpus 0.4 --pids-limit 128 \
  --security-opt no-new-privileges:true --cap-drop ALL \
  tutor-ai:latest" >/dev/null

for i in $(seq 1 25); do
  sleep 1
  if curl -fsS -o /dev/null "http://127.0.0.1:$PUERTO/entrar"; then
    echo "OK: tutor en http://127.0.0.1:$PUERTO"
    exit 0
  fi
done
echo "no responde; logs:"; sg docker -c "docker logs --tail 30 $NOMBRE"
exit 1
