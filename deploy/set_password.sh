#!/bin/bash
# Cambia la contraseña del tutor sin imprimirla y reinicia el contenedor.
#
#   ./deploy/set_password.sh            # genera 20 caracteres (minúsculas y dígitos)
#
# Usa solo minúsculas y dígitos a propósito: en el teclado de una tablet la
# mayúscula inicial y el autocompletado son la causa número uno de errores.
set -euo pipefail

ENV_FILE="${ENV_FILE:-/home/hermes/.hermes/tutor.env}"
NOMBRE="${NOMBRE:-tutor-ai}"
PUERTO="${PUERTO:-8032}"
LARGO="${LARGO:-20}"

[[ -r "$ENV_FILE" ]] || { echo "falta $ENV_FILE"; exit 1; }

NUEVA="${TUTOR_NUEVA:-$(python3 -c "import secrets,string;print(''.join(secrets.choice(string.ascii_lowercase+string.digits) for _ in range($LARGO)))")}"

case "$NUEVA" in
  *[A-Z]*) echo "la clave no puede llevar mayúsculas"; exit 1 ;;
  *[^a-z0-9]*) echo "la clave solo admite minúsculas y dígitos"; exit 1 ;;
esac
[[ ${#NUEVA} -ge 12 ]] || { echo "usa al menos 12 caracteres"; exit 1; }

TMP="$(mktemp)"; chmod 600 "$TMP"
grep -v '^TUTOR_PASSWORD=' "$ENV_FILE" > "$TMP" 2>/dev/null || true
printf 'TUTOR_PASSWORD=%s\n' "$NUEVA" >> "$TMP"
mv "$TMP" "$ENV_FILE"; chmod 600 "$ENV_FILE"

# El contenedor lee el entorno al arrancar: hay que recrearlo.
sg docker -c "docker rm -f $NOMBRE" >/dev/null 2>&1 || true
sg docker -c "docker run -d --name $NOMBRE --restart unless-stopped \
  -p 127.0.0.1:$PUERTO:8000 --env-file '$ENV_FILE' -v tutor-datos:/data \
  -v /home/hermes/.hermes/voces:/app/voces:ro \
  --memory 384m --cpus 0.4 --pids-limit 128 \
  --security-opt no-new-privileges:true --cap-drop ALL tutor-ai:latest" >/dev/null

for i in $(seq 1 20); do
  sleep 1
  curl -fsS -o /dev/null "http://127.0.0.1:$PUERTO/entrar" 2>/dev/null && break
done

# Verificación sin revelar la clave: entra y comprueba que también rechaza otra.
codigo_ok="$(curl -s -o /dev/null -w '%{http_code}' -d "clave=$NUEVA" "http://127.0.0.1:$PUERTO/entrar")"
codigo_mal="$(curl -s -o /dev/null -w '%{http_code}' -d "clave=incorrecta" "http://127.0.0.1:$PUERTO/entrar")"
echo "longitud ${#NUEVA} · con la nueva: $codigo_ok · con una falsa: $codigo_mal"
[[ "$codigo_ok" == "303" && "$codigo_mal" == "401" ]] || { echo "algo no cuadra"; exit 1; }
echo "hecho. Léela con:  sudo grep TUTOR_PASSWORD $ENV_FILE"
