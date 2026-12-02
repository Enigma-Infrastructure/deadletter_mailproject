#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/home/enigma/app"
SRC_DIR="$APP_DIR/src"
VENV="$APP_DIR/.venv"
BRANCH="production-readiness"

if [ ! -f "$APP_DIR/.env" ]; then
    echo "ERROR: $APP_DIR/.env not found. Create it from .env.example before deploying."
    exit 1
fi

cd "$SRC_DIR"

echo "==> Fetching and pulling latest commits from $BRANCH..."
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"

echo "==> Installing/updating Python dependencies..."
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install -r requirements-prod.txt

echo "==> Loading production environment..."
set -a
source "$APP_DIR/.env"
set +a

echo "==> Running Django deployment checks, migrations, and collectstatic..."
"$VENV/bin/python" manage.py check --deploy
"$VENV/bin/python" manage.py migrate --noinput
# The sheet's state vocabulary is data, not code: without this a deployed sheet reports an
# unknown condition and nothing can be moved into one. Idempotent, so it runs every deploy.
"$VENV/bin/python" manage.py seed_narrative_conditions
# Characters that predate provisioning have no hub page; this gives each the one it should have
# had. Idempotent, and it never touches a character that already has one.
"$VENV/bin/python" manage.py provision_dossier_hubs
"$VENV/bin/python" manage.py collectstatic --noinput

echo "==> Restarting Gunicorn web server and Discord bot..."
sudo systemctl restart deadletter-web deadletter-discord

echo "==> Verifying service status..."
systemctl is-active deadletter-web deadletter-discord
echo "==> Deployment complete."