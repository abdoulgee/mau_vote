#!/bin/sh
# TLS certificates for Nginx (docs/DEPLOY.md). Run from the directory with compose.yaml.
#
#   deploy/tls.sh self-signed                 placeholder so Nginx can start
#   LE_AGREE_TOS=yes deploy/tls.sh issue vote.example.edu.ng you@example.edu.ng
#   deploy/tls.sh renew                       from cron, twice a day
#
# Nginx reads deploy/certs/fullchain.pem and privkey.pem. Let's Encrypt keeps its
# own copy in the `letsencrypt` volume; after issuing or renewing, the current
# certificate is copied into deploy/certs and Nginx is reloaded.
set -eu
COMPOSE="${COMPOSE:-docker compose}"
CERTS=deploy/certs

self_signed() {
  # Never overwrites an existing certificate.
  [ -f "$CERTS/fullchain.pem" ] && return 0
  mkdir -p "$CERTS"
  openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "/CN=${1:-localhost}" \
    -keyout "$CERTS/privkey.pem" -out "$CERTS/fullchain.pem" 2>/dev/null
  chmod 600 "$CERTS/privkey.pem"
  echo "Temporary self-signed certificate written to $CERTS (valid 7 days)."
}

install_current() {
  # Copy the live certificate for $1 out of the letsencrypt volume.
  $COMPOSE run --rm --no-deps --entrypoint sh certbot -c \
    "cp -L /etc/letsencrypt/live/$1/fullchain.pem /etc/letsencrypt/live/$1/privkey.pem /certs/ && chmod 644 /certs/fullchain.pem && chmod 600 /certs/privkey.pem"
  $COMPOSE exec -T nginx nginx -s reload
}

case "${1:-}" in
  self-signed)
    self_signed "${2:-localhost}"
    ;;
  issue)
    DOMAIN="${2:?usage: deploy/tls.sh issue DOMAIN EMAIL}"
    EMAIL="${3:?usage: deploy/tls.sh issue DOMAIN EMAIL}"
    if [ "${LE_AGREE_TOS:-}" != "yes" ]; then
      echo "Read the Let's Encrypt Subscriber Agreement (https://letsencrypt.org/repository/)" >&2
      echo "and run again with LE_AGREE_TOS=yes to accept it." >&2
      exit 1
    fi
    self_signed "$DOMAIN"
    $COMPOSE up -d nginx
    $COMPOSE run --rm --no-deps certbot certonly --webroot -w /var/www/certbot \
      -d "$DOMAIN" --email "$EMAIL" --agree-tos --no-eff-email --non-interactive
    echo "$DOMAIN" > "$CERTS/domain"
    install_current "$DOMAIN"
    echo "Certificate for $DOMAIN installed. Renewal: deploy/tls.sh renew (see deploy/cron)."
    ;;
  renew)
    DOMAIN="$(cat "$CERTS/domain")"
    $COMPOSE run --rm --no-deps certbot renew --webroot -w /var/www/certbot --quiet
    install_current "$DOMAIN"
    ;;
  *)
    sed -n '2,10p' "$0" >&2
    exit 2
    ;;
esac
