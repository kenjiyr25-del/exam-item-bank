#!/usr/bin/env bash
# One-time setup on a fresh Hostinger VPS (Ubuntu 22.04/24.04). Run as root:
#   bash deploy/hostinger-vps/setup.sh your-domain.com
set -euo pipefail
DOMAIN="${1:?Usage: setup.sh your-domain.com}"
APP_DIR=/var/www/exam-item-bank

apt-get update
apt-get install -y python3 python3-venv python3-pip nginx certbot python3-certbot-nginx

mkdir -p "$APP_DIR"
cp -r . "$APP_DIR"
cd "$APP_DIR"

python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(32))')|" .env
  echo ">> Edit $APP_DIR/.env and set APP_PASSWORD, then run: systemctl restart itembank"
fi
mkdir -p data
chown -R www-data:www-data "$APP_DIR"

cp deploy/hostinger-vps/itembank.service /etc/systemd/system/itembank.service
sed "s/example.com/$DOMAIN/g" deploy/hostinger-vps/nginx-itembank.conf > /etc/nginx/sites-available/itembank
ln -sf /etc/nginx/sites-available/itembank /etc/nginx/sites-enabled/itembank
rm -f /etc/nginx/sites-enabled/default

systemctl daemon-reload
systemctl enable --now itembank
nginx -t && systemctl reload nginx

certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect || \
  echo ">> HTTPS not set up yet. Point your domain's A record to this VPS, then run: certbot --nginx -d $DOMAIN"

echo "Done. Open http://$DOMAIN"
