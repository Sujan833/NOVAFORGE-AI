#!/usr/bin/env bash
# NovaForge one-command install for an Oracle Cloud "Always Free" VM (Ubuntu 22.04 / 24.04, ARM or x86).
#
#   curl -fsSL https://raw.githubusercontent.com/Sujan833/NOVAFORGE-AI/main/deploy/oracle-install.sh | sudo bash -s -- your.domain.com
#
# Without a domain it serves plain HTTP on the VM's public IP (Google sign-in then needs the IP added to
# Firebase authorized domains; a free domain such as DuckDNS is recommended so you get HTTPS).
# Safe to run again: it updates the code, keeps your .env, database and projects.
#
# Installs: PostgreSQL (data on the VM disk), Python venv + gunicorn as a systemd service, Caddy (automatic
# HTTPS), firewall rules for ports 80/443, and a daily database backup (last 7 kept).
set -euo pipefail

DOMAIN="${1:-}"
REPO="${NOVAFORGE_REPO:-https://github.com/Sujan833/NOVAFORGE-AI.git}"
BRANCH="${NOVAFORGE_BRANCH:-main}"
APP_DIR=/opt/novaforge
DATA_DIR=/var/lib/novaforge
ENV_FILE="$APP_DIR/backend/.env"
SVC_USER=novaforge
DB_NAME=novaforge
DB_USER=novaforge

say() { printf '\n\033[1;35m==> %s\033[0m\n' "$*"; }
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
export DEBIAN_FRONTEND=noninteractive

say "Installing system packages"
apt-get update -y
apt-get install -y git curl ca-certificates gnupg postgresql postgresql-contrib \
  python3 python3-venv python3-pip iptables-persistent debian-keyring debian-archive-keyring apt-transport-https

PY=python3
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  say "Python 3.11+ needed: installing Python 3.12"
  apt-get install -y software-properties-common
  add-apt-repository -y ppa:deadsnakes/ppa
  apt-get update -y
  apt-get install -y python3.12 python3.12-venv
  PY=python3.12
fi

if ! command -v caddy >/dev/null; then
  say "Installing Caddy (automatic HTTPS)"
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
fi

say "Creating the novaforge user and folders"
id -u "$SVC_USER" >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin "$SVC_USER"
mkdir -p "$DATA_DIR" /var/backups/novaforge
chown -R "$SVC_USER:$SVC_USER" "$DATA_DIR"

say "Getting the code"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" fetch --depth 1 origin "$BRANCH"
  git -C "$APP_DIR" reset --hard "origin/$BRANCH"
else
  git clone --depth 1 --branch "$BRANCH" "$REPO" "$APP_DIR"
fi

say "Python environment"
[ -x "$APP_DIR/backend/.venv/bin/python" ] || "$PY" -m venv "$APP_DIR/backend/.venv"
"$APP_DIR/backend/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/backend/.venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt" gunicorn

say "PostgreSQL database"
systemctl enable --now postgresql
touch "$ENV_FILE"
if ! grep -q '^DATABASE_URL=' "$ENV_FILE"; then
  DB_PASS="$(openssl rand -hex 24)"
  if sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1; then
    sudo -u postgres psql -qc "ALTER ROLE $DB_USER WITH LOGIN PASSWORD '$DB_PASS'"
  else
    sudo -u postgres psql -qc "CREATE ROLE $DB_USER WITH LOGIN PASSWORD '$DB_PASS'"
  fi
  sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 \
    || sudo -u postgres createdb -O "$DB_USER" "$DB_NAME"
  echo "DATABASE_URL=postgresql://$DB_USER:$DB_PASS@127.0.0.1:5432/$DB_NAME" >> "$ENV_FILE"
fi

set_env() { grep -q "^$1=" "$ENV_FILE" || echo "$1=$2" >> "$ENV_FILE"; }
set_env NOVAFORGE_DATA_DIR "$DATA_DIR"
set_env HOST 127.0.0.1
set_env PORT 8000
set_env NOVAFORGE_NO_REEXEC 1
set_env NOVAFORGE_BEHIND_PROXY 1
for k in GEMINI_API_KEY FIREBASE_API_KEY FIREBASE_AUTH_DOMAIN FIREBASE_PROJECT_ID FIREBASE_APP_ID NOVAFORGE_ADMIN_EMAILS; do
  set_env "$k" ""
done
# Until Firebase sign-in is set up, lock the site with an access token so strangers can't use your AI key.
if ! grep -q '^FIREBASE_PROJECT_ID=..*' "$ENV_FILE" && ! grep -q '^NOVAFORGE_API_TOKEN=..*' "$ENV_FILE"; then
  sed -i '/^NOVAFORGE_API_TOKEN=/d' "$ENV_FILE"
  echo "NOVAFORGE_API_TOKEN=$(openssl rand -hex 16)" >> "$ENV_FILE"
fi
if [ -n "$DOMAIN" ]; then
  sed -i '/^CORS_ORIGINS=/d' "$ENV_FILE"
  echo "CORS_ORIGINS=https://$DOMAIN" >> "$ENV_FILE"
fi
chown "$SVC_USER:$SVC_USER" "$ENV_FILE"
chmod 600 "$ENV_FILE"
chown -R "$SVC_USER:$SVC_USER" "$APP_DIR"

say "App service (gunicorn, restarts automatically, starts on boot)"
cat > /etc/systemd/system/novaforge.service <<EOF
[Unit]
Description=NovaForge AI web application builder
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
User=$SVC_USER
WorkingDirectory=$APP_DIR/backend
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/backend/.venv/bin/gunicorn wsgi:app --bind 127.0.0.1:8000 --workers 1 --threads 8 --timeout 600
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable novaforge
systemctl restart novaforge

say "Web server (Caddy)"
if [ -n "$DOMAIN" ]; then SITE="$DOMAIN"; else SITE=":80"; fi
cat > /etc/caddy/Caddyfile <<EOF
$SITE {
    encode gzip
    reverse_proxy 127.0.0.1:8000 {
        transport http {
            read_timeout 10m
        }
    }
}
EOF
systemctl enable caddy
systemctl reload caddy || systemctl restart caddy

say "Firewall: allowing ports 80 and 443"
# Oracle's Ubuntu images block everything except SSH with iptables; open web ports before the REJECT rule.
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null \
    || iptables -I INPUT 6 -p tcp --dport "$port" -m state --state NEW -j ACCEPT
done
netfilter-persistent save >/dev/null 2>&1 || true

say "Daily database backup (03:15, last 7 kept in /var/backups/novaforge)"
cat > /etc/cron.d/novaforge-backup <<'EOF'
15 3 * * * postgres pg_dump -Fc novaforge > /var/backups/novaforge/novaforge-$(date +\%a).dump
EOF

sleep 3
if curl -fsS http://127.0.0.1:8000/api/health >/dev/null; then
  say "NovaForge is running"
else
  echo "The app did not answer yet. Check: journalctl -u novaforge -n 50"
fi
IP="$(curl -fsS https://api.ipify.org 2>/dev/null || echo your-vm-ip)"
cat <<EOF

Open:     ${DOMAIN:+https://$DOMAIN}${DOMAIN:-http://$IP}
Settings: sudo nano $ENV_FILE   (add GEMINI_API_KEY and the FIREBASE_* values), then
          sudo systemctl restart novaforge
Access:   until sign-in is set up the site asks for this token:
          $(grep '^NOVAFORGE_API_TOKEN=' "$ENV_FILE" | cut -d= -f2-)
          After adding the FIREBASE_* values you can delete the NOVAFORGE_API_TOKEN line.
Logs:     journalctl -u novaforge -f
Update:   run this script again

Also in the Oracle console: Networking > VCN > Security List > add Ingress rules for TCP 80 and 443
(source 0.0.0.0/0), and in Firebase add ${DOMAIN:-$IP} to Authentication > Settings > Authorized domains.
EOF
