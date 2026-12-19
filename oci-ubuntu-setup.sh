#!/usr/bin/env bash
set -euo pipefail

# Run on a fresh Ubuntu 22.04/24.04 OCI Always Free VM (ARM64 or AMD64).
# Upload/extract the AURORA source archive to /opt/aurora first.
APP_DIR="/opt/aurora"
DATA_DIR="/var/lib/aurora"
SERVICE_USER="aurora"

if [[ $EUID -ne 0 ]]; then
  echo "Run as root: sudo bash deploy/oci-ubuntu-setup.sh"
  exit 1
fi

apt-get update
apt-get install -y python3 python3-venv unzip curl ca-certificates nginx certbot python3-certbot-nginx openjdk-17-jre-headless

id -u "$SERVICE_USER" >/dev/null 2>&1 || useradd --system --home "$DATA_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
mkdir -p "$DATA_DIR" /etc/aurora
chown -R "$SERVICE_USER:$SERVICE_USER" "$DATA_DIR"

if [[ ! -f "$APP_DIR/aurora_server/server.py" ]]; then
  echo "Missing $APP_DIR/aurora_server/server.py. Extract the AURORA source into /opt/aurora first."
  exit 2
fi

python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m compileall -q "$APP_DIR/aurora_server"

if [[ ! -f /etc/aurora/aurora.env ]]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
  cat > /etc/aurora/aurora.env <<EOF
AURORA_TOKEN=$TOKEN
EOF
  chmod 600 /etc/aurora/aurora.env
  echo "Generated API token saved in /etc/aurora/aurora.env"
  echo "Retrieve it securely with: sudo cat /etc/aurora/aurora.env"
fi

chown -R root:root "$APP_DIR"
chmod -R go-w "$APP_DIR"

cat > /etc/systemd/system/aurora.service <<EOF
[Unit]
Description=AURORA 0.2 J2ME Workbench
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=/etc/aurora/aurora.env
ExecStart=$APP_DIR/.venv/bin/python -m aurora_server --host 127.0.0.1 --port 8765 --data $DATA_DIR
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
ReadWritePaths=$DATA_DIR
ReadOnlyPaths=$APP_DIR

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable aurora
systemctl restart aurora

cat <<'EOF'

AURORA service installed and started on 127.0.0.1:8765.
NEXT: configure a DNS name and HTTPS reverse proxy (see docs/ANDROID_ONLY_DEPLOY.md).
Do not expose port 8765 directly to the Internet.
EOF
