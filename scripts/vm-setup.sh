#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${1:-https://github.com/sanjayntms/AIGatewayPoC.git}"
REPO_BRANCH="${2:-main}"
WEB_USERNAME="${3:-admin}"
WEB_PASSWORD="${4:-Ntms@2026!}"

APP_DIR="/opt/ntms-ai-chat"
DATA_DIR="/var/lib/ntms-ai-chat"
ENV_DIR="/etc/ntms-ai-chat"

export DEBIAN_FRONTEND=noninteractive
while fuser /var/lib/dpkg/lock-frontend >/dev/null 2>&1; do sleep 3; done
rm -f /etc/apt/apt.conf.d/50command-not-found
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx git openssl

if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch --all
  git -C "$APP_DIR" checkout "$REPO_BRANCH"
  git -C "$APP_DIR" pull origin "$REPO_BRANCH"
else
  rm -rf "$APP_DIR"
  git clone --branch "$REPO_BRANCH" --depth 1 "$REPO_URL" "$APP_DIR"
fi

python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

mkdir -p "$DATA_DIR" "$ENV_DIR"
chown -R www-data:www-data "$DATA_DIR" "$APP_DIR"
chmod 700 "$DATA_DIR"

SESSION_SECRET="$(openssl rand -hex 32)"
cat > "$ENV_DIR/env" <<EOF
WEB_USERNAME=$WEB_USERNAME
WEB_PASSWORD=$WEB_PASSWORD
SESSION_SECRET=$SESSION_SECRET
DATA_DIR=$DATA_DIR
EOF
chown www-data:www-data "$ENV_DIR/env"
chmod 600 "$ENV_DIR/env"

cat > /etc/systemd/system/ntms-ai-chat.service <<EOF
[Unit]
Description=NTMS Azure AI Gateway PoC Web Chat
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_DIR/env
ExecStart=$APP_DIR/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/nginx/sites-available/ntms-ai-chat <<'EOF'
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;

    client_max_body_size 4m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
EOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/ntms-ai-chat /etc/nginx/sites-enabled/ntms-ai-chat

systemctl daemon-reload
systemctl enable --now ntms-ai-chat
systemctl restart ntms-ai-chat
nginx -t
systemctl enable --now nginx
systemctl restart nginx
