#!/bin/bash
# Publica el tutor en tutor.jrdorronsoro.com detrás de nginx con TLS propio.
#
#   sudo bash deploy/publicar.sh
#
# Requisitos: el contenedor escuchando en 127.0.0.1:8032 (deploy/run.sh) y el
# DNS del subdominio apuntando a este servidor. No toca otros vhosts: escribe
# su propio fichero y hace rollback si `nginx -t` falla.
set -euo pipefail

DOMINIO="${DOMINIO:-tutor.jrdorronsoro.com}"
PUERTO="${PUERTO:-8032}"
CONF="/etc/nginx/sites-available/tutor.conf"
ACTIVO="/etc/nginx/sites-enabled/tutor.conf"
LIMITE="/etc/nginx/conf.d/tutor-limite.conf"

[[ $EUID -eq 0 ]] || { echo "hace falta sudo"; exit 1; }

# --- 1. el contenedor responde -------------------------------------------------
if ! curl -fsS -o /dev/null "http://127.0.0.1:$PUERTO/entrar"; then
  echo "el tutor no responde en 127.0.0.1:$PUERTO — ejecuta deploy/run.sh primero"; exit 1
fi

# --- 2. el DNS apunta aquí -----------------------------------------------------
IP_SERVIDOR="$(curl -fsS -4 https://api.ipify.org || true)"
IP_DNS="$(getent ahostsv4 "$DOMINIO" | awk 'NR==1{print $1}' || true)"
if [[ -n "$IP_SERVIDOR" && -n "$IP_DNS" && "$IP_SERVIDOR" != "$IP_DNS" ]]; then
  echo "AVISO: $DOMINIO resuelve a $IP_DNS y este servidor sale como $IP_SERVIDOR."
  echo "Si el DNS aún propaga, espera; si es otro servidor, este script no sirve."
  read -rp "¿Seguir de todas formas? [s/N] " ok; [[ "${ok,,}" == "s" ]] || exit 1
fi

# --- 3. certificado propio -----------------------------------------------------
if [[ ! -f "/etc/letsencrypt/live/$DOMINIO/fullchain.pem" ]]; then
  echo "pidiendo certificado para $DOMINIO…"
  certbot certonly --nginx -d "$DOMINIO" --non-interactive --agree-tos \
    --keep-until-expiring --redirect || { echo "certbot falló"; exit 1; }
fi

# --- 4. límite de peticiones (contexto http) -----------------------------------
cat > "$LIMITE" <<EOF
limit_req_zone \$binary_remote_addr zone=tutor_entrar:10m rate=6r/m;
EOF

# --- 5. vhost ------------------------------------------------------------------
RESPALDO=""
if [[ -f "$CONF" ]]; then RESPALDO="$(mktemp)"; cp "$CONF" "$RESPALDO"; fi

cat > "$CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $DOMINIO;
    return 301 https://\$host\$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name $DOMINIO;

    ssl_certificate     /etc/letsencrypt/live/$DOMINIO/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMINIO/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_session_cache shared:tutor_ssl:5m;

    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Robots-Tag "noindex, nofollow" always;
    add_header X-Content-Type-Options "nosniff" always;

    client_max_body_size 1m;

    location = /entrar {
        limit_req zone=tutor_entrar burst=4 nodelay;
        proxy_pass http://127.0.0.1:$PUERTO;
        include /etc/nginx/proxy_params;
    }

    location / {
        proxy_pass http://127.0.0.1:$PUERTO;
        proxy_http_version 1.1;
        include /etc/nginx/proxy_params;
    }

    location /static/ {
        proxy_pass http://127.0.0.1:$PUERTO;
        expires 7d;
    }
}
EOF

ln -sf "$CONF" "$ACTIVO"

if ! nginx -t 2>/tmp/nginx-tutor.err; then
  echo "nginx -t falló:"; cat /tmp/nginx-tutor.err
  if [[ -n "$RESPALDO" ]]; then cp "$RESPALDO" "$CONF"; else rm -f "$ACTIVO" "$CONF"; fi
  rm -f "$LIMITE"
  echo "cambios revertidos"; exit 1
fi

systemctl reload nginx
echo "nginx recargado"

# --- 6. verificación ------------------------------------------------------------
echo -n "comprobando https… "
for i in $(seq 1 10); do
  codigo="$(curl -s -o /dev/null -w '%{http_code}' "https://$DOMINIO/entrar" || true)"
  [[ "$codigo" == "200" ]] && break
  sleep 1
done
echo "HTTP $codigo"
if [[ "$codigo" != "200" ]]; then
  echo "el sitio no responde; revisa: tail -30 /var/log/nginx/error.log"; exit 1
fi

echo -n "certificado servido: "
echo | openssl s_client -servername "$DOMINIO" -connect "$DOMINIO:443" 2>/dev/null \
  | openssl x509 -noout -subject | sed 's/subject=//'

echo
echo "Publicado: https://$DOMINIO"
echo "Contraseña del tutor:  sudo grep TUTOR_PASSWORD /home/hermes/.hermes/tutor.env"
echo "PIN del panel adulto:  sudo grep TUTOR_PIN /home/hermes/.hermes/tutor.env"
