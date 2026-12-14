# Production Deployment & Infrastructure Runbook

This document captures the complete production architecture, bootstrap procedure, verification checks, and day-to-day deployment workflow for **Deadletter Mail** (`deadletter.info`) and **Spacemarches** (`spacemarches.space`).

---

## 1. Production Architecture Overview

Both domains run out of a single Django codebase (`deadletter_mailproject`) hosted on an AlmaLinux 8 VPS managed with Control Web Panel (CWP).

* **Operating System:** AlmaLinux 8 (`vps143752.inmotionhosting.com`)
* **Service User:** `enigma` (non-root application owner)
* **Python Runtime:** `/opt/python/cpython-3.13.*/bin/python3.13` with isolated `venv` at `/home/enigma/app/.venv`
* **Application Stack:**
  * **Reverse Proxy & TLS:** Nginx (managed via CWP AutoSSL / Let's Encrypt)
  * **WSGI Application Server:** Gunicorn (3 sync workers bound to `127.0.0.1:8000`, managed by `deadletter-web.service`)
  * **Discord Bot Worker:** `manage.py run_discord_bot` (managed by `deadletter-discord.service`)
  * **Database:** MariaDB (`enigma_deadletter` database, `enigma_dlapp` user on `127.0.0.1:3306`)
  * **Cache / Sessions / Rate-Limiting:** Redis (`redis://127.0.0.1:6379/1`)
* **Multi-Domain Routing:** `deadletter_mailproject.host_routing.DomainRoutingMiddleware` inspects `request.get_host()` and routes `spacemarches.space` / `www.spacemarches.space` (and `spacemarches.localhost` in dev) to `deadletter_mailproject.spacemarches_urls`, while `deadletter.info` defaults to `deadletter_mailproject.urls`.

### Filesystem Layout on VPS

```text
/home/enigma/
├── app/
│   ├── .env                 # Production secrets & config (chmod 600, owned by enigma)
│   ├── .venv/               # Python 3.13 virtual environment
│   ├── deploy.sh            # Zero-downtime git pull + migrate + collectstatic + restart script
│   ├── backup.sh            # Nightly MariaDB + media + .env backup script
│   └── src/                 # Git clone of enigma-infrastructure/deadletter_mailproject (production-readiness)
├── backups/                 # Automated rolling 14-day SQL + media snapshots
├── media/                   # User-uploaded media files (DJANGO_MEDIA_ROOT)
└── staticfiles/             # Collected static assets served by Nginx (DJANGO_STATIC_ROOT)
```

---

## 2. Clean-Server Bootstrap Procedure (Repeatable Build)

If rebuilding from a fresh AlmaLinux + CWP VPS, execute these steps in order.

### Step 1: System Dependencies (`root`)
Install C headers required to compile `mysqlclient` from source against MariaDB and OpenSSL:

```bash
dnf install -y openssl-devel MariaDB-devel
```

### Step 2: Database & Redis Provisioning
1. In **CWP → MySQL Manager**, create database `enigma_deadletter` and user `enigma_dlapp` with full privileges on `enigma_deadletter`.
2. Ensure Redis is running and enabled on boot:
   ```bash
   systemctl enable --now redis
   ```

### Step 3: SSH Deploy Key & Repository Clone (`enigma`)
Configure GitHub SSH over port `443` (to bypass outbound port `22` blocks) and clone the `production-readiness` branch:

```bash
su - enigma
mkdir -p /home/enigma/app /home/enigma/staticfiles /home/enigma/media /home/enigma/backups

# Generate GitHub deploy key and add public key to GitHub Repo -> Settings -> Deploy keys
ssh-keygen -t ed25519 -f /home/enigma/.ssh/id_ed25519_github -N ""

cat <<'EOF' > /home/enigma/.ssh/config
Host github.com
    HostName ssh.github.com
    Port 443
    User git
    IdentityFile ~/.ssh/id_ed25519_github
    IdentitiesOnly yes
EOF
chmod 700 /home/enigma/.ssh
chmod 600 /home/enigma/.ssh/id_ed25519_github /home/enigma/.ssh/config

# Verify GitHub connection and clone repository
ssh -T git@github.com
git clone -b production-readiness git@github.com:enigma-infrastructure/deadletter_mailproject.git /home/enigma/app/src
```

### Step 4: Python Virtual Environment & Dependencies (`enigma`)

```bash
/opt/python/cpython-3.13.*/bin/python3.13 -m venv /home/enigma/app/.venv
/home/enigma/app/.venv/bin/pip install --upgrade pip
/home/enigma/app/.venv/bin/pip install -r /home/enigma/app/src/requirements-prod.txt

cp /home/enigma/app/src/deploy.sh /home/enigma/app/deploy.sh
chmod +x /home/enigma/app/deploy.sh
```

### Step 5: Environment Configuration (`/home/enigma/app/.env`)
Generate a fresh 50+ byte secret key and populate `/home/enigma/app/.env` (`chmod 600`):

```bash
/home/enigma/app/.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))'
cp /home/enigma/app/src/.env.example /home/enigma/app/.env
chmod 600 /home/enigma/app/.env
```

Required production keys in `/home/enigma/app/.env`:

```ini
DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production
DJANGO_SECRET_KEY=<GENERATED_SECRET_KEY>
DJANGO_DEBUG=false

DJANGO_ALLOWED_HOSTS=deadletter.info,www.deadletter.info,spacemarches.space,www.spacemarches.space
DJANGO_CSRF_TRUSTED_ORIGINS=[https://deadletter.info](https://deadletter.info),[https://www.deadletter.info](https://www.deadletter.info),[https://spacemarches.space](https://spacemarches.space),[https://www.spacemarches.space](https://www.spacemarches.space)
DJANGO_TRUST_PROXY_HTTPS=true
DJANGO_SECURE_HSTS_SECONDS=31536000

DJANGO_STATIC_ROOT=/home/enigma/staticfiles
DJANGO_MEDIA_ROOT=/home/enigma/media

DJANGO_DB_ENGINE=django.db.backends.mysql
DJANGO_DB_NAME=enigma_deadletter
DJANGO_DB_USER=enigma_dlapp
DJANGO_DB_PASSWORD=<MARIADB_PASSWORD>
DJANGO_DB_HOST=127.0.0.1
DJANGO_DB_PORT=3306

DJANGO_REDIS_URL=redis://127.0.0.1:6379/1

# Abuse limits (allauth + letters.ratelimit) and the JSON API ceiling are enforced
# through Django's cache, so worker processes must share one: with only the default
# per-process cache the limits apply per worker instead of per site. Pointing
# DJANGO_REDIS_URL at Redis above is what makes them meaningful in production.
DJANGO_API_THROTTLE_MAX_REQUESTS=120
DJANGO_API_THROTTLE_WINDOW_SECONDS=60

# Mail. The console backend prints mail to the log and needs no relay, but
# django-allauth sends verification and password-reset mail, so set the SMTP
# block below before switching ACCOUNT_EMAIL_VERIFICATION to "mandatory".
# A relay that is down logs an error and lets the request finish instead of
# returning a 500 (deadletter_mailproject/mail_backends.py).
DJANGO_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
# DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
# DJANGO_EMAIL_HOST=127.0.0.1
# DJANGO_EMAIL_PORT=587
# DJANGO_EMAIL_USE_TLS=true
# DJANGO_EMAIL_HOST_USER=noreply@enigmainfrastructure.com
# DJANGO_EMAIL_HOST_PASSWORD=<SMTP_PASSWORD>
# DJANGO_DEFAULT_FROM_EMAIL="Enigma Infrastructure <noreply@enigmainfrastructure.com>"

DISCORD_BOT_TOKEN=<DISCORD_BOT_TOKEN>
DISCORD_GUILD_ID=1281029197921521748
```

### Step 6: Database Migrations, Seed Data & Static Assets (`enigma`)

```bash
cd /home/enigma/app/src
set -a && source /home/enigma/app/.env && set +a

/home/enigma/app/.venv/bin/python manage.py check --deploy
/home/enigma/app/.venv/bin/python manage.py migrate
/home/enigma/app/.venv/bin/python manage.py seed_ep2_data
/home/enigma/app/.venv/bin/python manage.py seed_meshnet_data
/home/enigma/app/.venv/bin/python manage.py collectstatic --noinput
/home/enigma/app/.venv/bin/python manage.py createsuperuser
```

---

## 3. Systemd Daemons & Passwordless Sudo (`root`)

### Web Server Unit (`/etc/systemd/system/deadletter-web.service`)

```ini
[Unit]
Description=Deadletter Mail & Spacemarches Gunicorn Web Server
After=network.target mariadb.service redis.service

[Service]
User=enigma
Group=enigma
WorkingDirectory=/home/enigma/app/src
EnvironmentFile=/home/enigma/app/.env
ExecStart=/home/enigma/app/.venv/bin/gunicorn \
    --workers 3 \
    --bind 127.0.0.1:8000 \
    --access-logfile - \
    --error-logfile - \
    deadletter_mailproject.wsgi:application
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

### Discord Bot Unit (`/etc/systemd/system/deadletter-discord.service`)

```ini
[Unit]
Description=Spacemarches Discord Bot
After=network.target mariadb.service redis.service

[Service]
User=enigma
Group=enigma
WorkingDirectory=/home/enigma/app/src
EnvironmentFile=/home/enigma/app/.env
ExecStart=/home/enigma/app/.venv/bin/python manage.py run_discord_bot
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### Enable Services & Grant Deploy Restart Permission

```bash
echo "enigma ALL=(root) NOPASSWD: /usr/bin/systemctl restart deadletter-web deadletter-discord" > /etc/sudoers.d/enigma-deploy
chmod 440 /etc/sudoers.d/enigma-deploy

systemctl daemon-reload
systemctl enable --now deadletter-web deadletter-discord
```

---

## 4. Nginx & CWP SSL Configuration Notes

1. **SSL Certificates (AutoSSL):** CWP generates placeholder `Self-signed` certificates when new domains are added. Delete the `Self-signed` entry in **CWP → WebServer Settings → SSL Certificates** before running **AutoSSL** for `deadletter.info` and `spacemarches.space`.
2. **Proxy Headers:** Both Nginx SSL vHosts (`/etc/nginx/conf.d/vhosts/deadletter.info.ssl.conf` and `/etc/nginx/conf.d/vhosts/spacemarches.space.ssl.conf`) must forward the original `Host` header and HTTPS scheme to Gunicorn:
   ```nginx
   proxy_pass [http://127.0.0.1:8000](http://127.0.0.1:8000);
   proxy_set_header Host $host;
   proxy_set_header X-Real-IP $remote_addr;
   proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
   proxy_set_header X-Forwarded-Proto $scheme;
   ```
3. **Static & Media Aliases:** Nginx serves `/static/` directly from `/home/enigma/staticfiles/` and `/media/` from `/home/enigma/media/`.
4. **CWP ModSecurity Note:** Default CWP WAF rules block bare `curl` User-Agents with HTTP `406`. Always pass `-A "Mozilla/5.0"` when smoke-testing public HTTPS endpoints with `curl`.

---

## 5. Production Verification Checklist

Run these commands to confirm every layer of the stack is healthy:

```bash
# 1. Verify systemd services are active
systemctl status deadletter-web deadletter-discord --no-pager

# 2. Verify Gunicorn local response and SSL redirect
curl -I -H "Host: deadletter.info" [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
curl -I -H "Host: spacemarches.space" [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

# 3. Verify public HTTPS endpoints (with browser User-Agent)
curl -ILs -A "Mozilla/5.0" -o /dev/null -w "%{http_code} %{url_effective}\n" [https://deadletter.info/](https://deadletter.info/)
curl -ILs -A "Mozilla/5.0" -o /dev/null -w "%{http_code} %{url_effective}\n" [https://spacemarches.space/](https://spacemarches.space/)

# 4. Verify Discord Gateway connection
journalctl -u deadletter-discord -n 25 --no-pager
```

---

## 6. Routine Deployment & Backup Operations

### Deploying Updates (`enigma`)
1. Push changes from local dev to the `production-readiness` branch on GitHub.
2. SSH into the VPS, switch to `enigma` (`su - enigma`), and update the checkout **and the copy of
   the script that actually runs**:
   ```bash
   cd /home/enigma/app/src
   git pull --ff-only origin production-readiness
   cp deploy.sh /home/enigma/app/deploy.sh
   chmod +x /home/enigma/app/deploy.sh
   /home/enigma/app/deploy.sh
   ```
   `deploy.sh` in this repository is the source; `/home/enigma/app/deploy.sh` is the copy that runs,
   and a `git pull` does not update it (`docs/README.md`, "the copy that runs lives outside the
   checkout"). The `cp` is not optional.
3. Give the script the commit you reviewed, and it stops unless the branch is exactly that commit:
   ```bash
   /home/enigma/app/deploy.sh ddd557d
   ```

The script validates the environment **before it touches the box**, backs the database up through the
host's own `backup.sh`, applies migrations, loads no content, collects static files, restarts both units, and reports the
last log lines plus an HTTP probe of both domains. See *Loading Content By Hand* below for the seeds.

It refuses to run when:

* `.env` is missing;
* `DJANGO_SETTINGS_MODULE` is not `deadletter_mailproject.settings_production` - the *development*
  settings ignore `DJANGO_DB_*` entirely and open a local `db.sqlite3` inside the checkout, so the
  server would come up on an empty database while every deploy step reported success;
* `DJANGO_DEBUG=true`;
* `DJANGO_DB_ENGINE` is not `django.db.backends.mysql`.



### Loading Content By Hand (`enigma`)

`deploy.sh` loads no content. Every `seed_*` command writes authored rows, and the deploy runs after
*every* pull, so seeding from the script would load content on each deploy - an editorial decision
made once, silently, as a side effect of shipping code. Run them when you mean to:

```bash
cd /home/enigma/app/src
set -a; source /home/enigma/app/.env; set +a
export DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production

/home/enigma/app/.venv/bin/python manage.py seed_hex_bingo --create-only
/home/enigma/app/.venv/bin/python manage.py seed_ep2_data --create-only
/home/enigma/app/.venv/bin/python manage.py seed_lifepath_data --create-only
/home/enigma/app/.venv/bin/python manage.py seed_meshnet_data --create-only
/home/enigma/app/.venv/bin/python manage.py seed_narrative_conditions --create-only
```

The three lines above the seeds are not optional. `manage.py` reads `DJANGO_SETTINGS_MODULE` from the
environment and falls back to the *development* settings, which open a local `db.sqlite3` - so a
seed run without them would write to an empty file inside the checkout and report success. If a
command finishes suspiciously fast on an empty-looking database, that is what happened.

`--create-only` creates rows that are absent and never modifies one that already exists, so it is safe
to re-run against this host. The **plain form of each seed is a publish**: all five use
`update_or_create`, which resets titles, descriptions, colours, sort orders, severities, difficulties,
rez values, prerequisites and `is_active` flags. Omitting `--create-only` is how you deliberately
republish a seed's canonical copy over the live one - a decision, not a step to take by accident
(`docs/ec2-deployment-guide.md`, section 3.1).

One writing command does stay in the deploy: `provision_dossier_hubs`. It loads nothing, derives a hub
from a character that already exists, and has no overwrite path at all - so a character with no hub
page, which 404s, is closed by the deploy that could open it.

### Automated Nightly Backups (`enigma` crontab)
`/home/enigma/app/backup.sh` runs nightly at `03:15` via `crontab`, dumping `enigma_deadletter` and archiving `/home/enigma/media` + `/home/enigma/app/.env` into `/home/enigma/backups/` with a 14-day retention window:

```bash
# View or edit enigma's cron schedule
crontab -l

# Manually trigger an on-demand backup before major migrations
/home/enigma/app/backup.sh
```