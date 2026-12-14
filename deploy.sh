#!/usr/bin/env bash
# Production deploy for deadletter_mailproject.
#
# **This file is the source; the copy that runs lives outside the checkout.**
# `PRODUCTION_DEPLOYMENT.md` installs it at /home/enigma/app/deploy.sh, and `docs/README.md`
# records the rule: new lines are copied by hand. A `git pull` updates
# /home/enigma/app/src/deploy.sh -- it does **not** update the copy that runs. After a pull:
#
#     cp /home/enigma/app/src/deploy.sh /home/enigma/app/deploy.sh
#     chmod +x /home/enigma/app/deploy.sh
#
# Usage: deploy.sh [expected-commit]
#   Given a commit, the deploy stops unless the pulled branch is exactly that commit, so a
#   promotion can be pinned to the sha that was reviewed rather than to "whatever is latest".
set -euo pipefail

APP_DIR="${APP_DIR:-/home/enigma/app}"
SRC_DIR="${SRC_DIR:-$APP_DIR/src}"
VENV="${VENV:-$APP_DIR/.venv}"
BRANCH="${BRANCH:-production-readiness}"
BACKUP_DIR="${DJANGO_BACKUP_DIR:-/home/enigma/backups}"
BACKUP_SCRIPT="${BACKUP_SCRIPT:-$APP_DIR/backup.sh}"
EXPECTED_COMMIT="${1:-}"

# ---------------------------------------------------------------------------
# 0. Validate the environment -- before touching anything
# ---------------------------------------------------------------------------
# **The settings guard.** `manage.py` falls back to the *development* settings when
# DJANGO_SETTINGS_MODULE is unset, and the development settings hard-code sqlite at
# BASE_DIR/db.sqlite3 and ignore DJANGO_DB_* entirely. A deploy that ran with the wrong settings
# would therefore open a fresh, empty database inside the checkout and serve it -- while every
# step below reported success. The systemd units load the same .env (EnvironmentFile=), so a .env
# missing this line would start the running app the same way. Refuse rather than serve the wrong
# database.
if [ ! -f "$APP_DIR/.env" ]; then
    echo "ERROR: $APP_DIR/.env not found. Create it from .env.example before deploying."
    exit 1
fi
if ! grep -qE '^[[:space:]]*(export[[:space:]]+)?DJANGO_SETTINGS_MODULE=deadletter_mailproject\.settings_production' "$APP_DIR/.env"; then
    echo "ERROR: $APP_DIR/.env must set DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production"
    exit 1
fi

set -a
source "$APP_DIR/.env"
set +a

export DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production
echo "==> Validating the production environment..."
echo "    settings: $DJANGO_SETTINGS_MODULE | debug: ${DJANGO_DEBUG:-unset} | db: ${DJANGO_DB_ENGINE:-unset}"

if [ "${DJANGO_DEBUG:-}" = "true" ]; then
    echo "ERROR: DJANGO_DEBUG=true in $APP_DIR/.env. Production must run with DEBUG off."
    exit 1
fi
case "${DJANGO_DB_ENGINE:-}" in
    django.db.backends.mysql)
        : ;;
    django.db.backends.sqlite3)
        echo "    WARNING: DJANGO_DB_ENGINE is sqlite3. This host is expected to use MariaDB."
        ;;
    *)
        echo "ERROR: DJANGO_DB_ENGINE is '${DJANGO_DB_ENGINE:-unset}'; expected django.db.backends.mysql."
        exit 1
        ;;
esac

# ---------------------------------------------------------------------------
# 1. Code
# ---------------------------------------------------------------------------
cd "$SRC_DIR"

echo "==> Fetching and pulling latest commits from $BRANCH..."
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git pull --ff-only origin "$BRANCH"
DEPLOYED_COMMIT="$(git rev-parse HEAD)"
git log --oneline -1

if [ -n "$EXPECTED_COMMIT" ]; then
    case "$DEPLOYED_COMMIT" in
        "$EXPECTED_COMMIT"*) : ;;
        *)
            echo "ERROR: expected $EXPECTED_COMMIT but $BRANCH is at $DEPLOYED_COMMIT. Stopping."
            exit 1
            ;;
    esac
fi

echo "==> Installing/updating Python dependencies..."
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install -r requirements-prod.txt

# ---------------------------------------------------------------------------
# 2. Backup -- before the first write
# ---------------------------------------------------------------------------
# The rows on this host are curated by hand, so a deploy is the one moment a restore point is worth
# having. The host already has one: /home/enigma/app/backup.sh dumps enigma_deadletter and archives
# the media and the .env into /home/enigma/backups with a 14-day retention window, and the nightly
# cron runs it at 03:15. That script is used rather than a second dump written here, so the database
# credentials stay in one place and the retention policy stays in one place. A nightly dump is not a
# pre-deploy one: this runs immediately before the migration.
echo "==> Backing up before any write..."
if [ -x "$BACKUP_SCRIPT" ]; then
    "$BACKUP_SCRIPT"
    echo "    backup: taken by $BACKUP_SCRIPT"
    ls -lt "$BACKUP_DIR" 2>/dev/null | head -3 || true
else
    echo "    WARNING: $BACKUP_SCRIPT is missing or not executable - no backup was taken before the"
    echo "             migration. The nightly copy predates any edits made since it ran."
fi

# ---------------------------------------------------------------------------
# 3. Schema, content, assets
# ---------------------------------------------------------------------------
echo "==> Running Django deployment checks..."
"$VENV/bin/python" manage.py check --deploy

echo "==> Applying database migrations..."
"$VENV/bin/python" manage.py migrate --noinput

echo "==> Loading the content that is missing..."
# **Additive forms only.** `--create-only` creates rows that are absent and never rewrites a row
# that is present, so a row edited in the admin - or by hand, on a server whose data is curated -
# survives every deploy. The plain form of each command is a *publish*: it `update_or_create`s the
# fields it owns and resets hand-edited titles, descriptions, colours, sort orders, severities,
# difficulties, rez values, prerequisites and is_active flags. That is a deliberate act, not a
# deploy step (docs/ec2-deployment-guide.md, section 3.1). This script used to run
# `seed_narrative_conditions` in the plain form, which would reset exactly those fields here.
"$VENV/bin/python" manage.py seed_hex_bingo --create-only
"$VENV/bin/python" manage.py seed_ep2_data --create-only
"$VENV/bin/python" manage.py seed_lifepath_data --create-only
"$VENV/bin/python" manage.py seed_meshnet_data --create-only
"$VENV/bin/python" manage.py seed_narrative_conditions --create-only

# Characters that predate provisioning have no hub page; this gives each the one it should have
# had. Idempotent, and it never touches a character that already has one.
"$VENV/bin/python" manage.py provision_dossier_hubs

echo "==> Collecting static files..."
"$VENV/bin/python" manage.py collectstatic --noinput

# ---------------------------------------------------------------------------
# 4. Restart and verify
# ---------------------------------------------------------------------------
echo "==> Restarting Gunicorn web server and Discord bot..."
sudo systemctl restart deadletter-web deadletter-discord
systemctl is-active deadletter-web deadletter-discord

echo "==> Verifying..."
"$VENV/bin/python" manage.py showmigrations spacemarches | tail -3

for host in https://deadletter.info/ https://spacemarches.space/; do
    if command -v curl >/dev/null 2>&1; then
        code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 20 "$host" || echo 000)"
    else
        code="curl-absent"
    fi
    case "$code" in
        000|curl-absent|4*|5*) echo "    WARNING: $host returned $code" ;;
        *) echo "    $host -> $code" ;;
    esac
done

if command -v journalctl >/dev/null 2>&1; then
    # `sudo -n` so this can never block on a password prompt: the only NOPASSWD rule on this host
    # is the systemctl restart above.
    echo "    --- deadletter-web ---"
    sudo -n journalctl -u deadletter-web -n 8 --no-pager 2>&1 || true
    echo "    --- deadletter-discord ---"
    sudo -n journalctl -u deadletter-discord -n 8 --no-pager 2>&1 || true
fi

echo "==> Deployment complete: $DEPLOYED_COMMIT"
