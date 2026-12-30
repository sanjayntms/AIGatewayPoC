#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${1:-https://github.com/sanjayntms/AIGatewayPoC.git}"
REPO_BRANCH="${2:-main}"
WEB_USERNAME="${3:-admin}"
WEB_PASSWORD="${4:-Ntms@2026!}"
VM_FQDN="${5:-}"

APP_DIR="/opt/ntms-ai-chat"
DATA_DIR="/var/lib/ntms-ai-chat"
ENV_DIR="/etc/ntms-ai-chat"

export DEBIAN_FRONTEND=noninteractive
export HOME=/root
while fuser /var/lib/dpkg/lock-frontend >/dev/null 2>&1; do sleep 3; done
rm -f /etc/apt/apt.conf.d/50command-not-found
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx git openssl curl certbot python3-certbot-nginx

# Add 2GB swapfile for CPU-only low-cost VMs (e.g., 1 GiB RAM)
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if [ -d "$APP_DIR/.git" ]; then
  git -c safe.directory="$APP_DIR" -C "$APP_DIR" fetch --all
  git -c safe.directory="$APP_DIR" -C "$APP_DIR" checkout "$REPO_BRANCH"
  git -c safe.directory="$APP_DIR" -C "$APP_DIR" pull origin "$REPO_BRANCH"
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
AIGATEWAY_BASE_URL=http://127.0.0.1:11434/v1
AIGATEWAY_API_KEY=ollama
AIGATEWAY_MODEL=qwen2.5:0.5b
DIRECT_AZURE_OPENAI_ENDPOINT=http://127.0.0.1
DIRECT_AZURE_OPENAI_API_KEY=ollama
DIRECT_AZURE_OPENAI_DEPLOYMENT=qwen2.5:0.5b
DIRECT_AZURE_OPENAI_API_VERSION=2024-10-21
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

# Install Ollama (CPU-only) and pull lightweight qwen2.5:0.5b model
if ! command -v ollama >/dev/null 2>&1; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
systemctl enable --now ollama
sleep 3
ollama pull qwen2.5:0.5b

cat > /etc/nginx/sites-available/ntms-ai-chat <<'EOF'
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;

    client_max_body_size 4m;

    # OpenAI-compatible endpoint for local Ollama (used by Azure AI Gateway custom provider)
    location /v1/ {
        proxy_pass http://127.0.0.1:11434/v1/;
        proxy_http_version 1.1;
        proxy_set_header Host 127.0.0.1:11434;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
    }

    # Azure OpenAI-compatible rewrite for local Direct Foundry testing
    location /openai/deployments/ {
        rewrite ^/openai/deployments/[^/]+/chat/completions$ /v1/chat/completions break;
        proxy_pass http://127.0.0.1:11434;
        proxy_http_version 1.1;
        proxy_set_header Host 127.0.0.1:11434;
        proxy_read_timeout 300s;
    }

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
if [ -n "$VM_FQDN" ]; then
  sed -i "s/server_name _;/server_name ${VM_FQDN};/" /etc/nginx/sites-available/ntms-ai-chat
fi

systemctl daemon-reload
systemctl enable --now ntms-ai-chat
systemctl restart ntms-ai-chat
nginx -t
systemctl enable --now nginx
systemctl restart nginx

if [ -n "$VM_FQDN" ]; then
  certbot --nginx -d "$VM_FQDN" --non-interactive --agree-tos -m "admin@${VM_FQDN}" --no-redirect || true
fi
