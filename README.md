# deadletter_mailproject

Multi-domain Django application powering **Deadletter Mail** (`deadletter.info`) and **Spacemarches** (`spacemarches.space`) from a single codebase.

## Running locally

The project runs on **Python 3.13**. Two ways to set up the environment:

### Option A — conda env (current local dev setup)

```bash
conda create -n DeadletterMail python=3.13
conda activate DeadletterMail
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Or run the env's Python directly (no activation needed):

```cmd
C:\Users\Prism\anaconda3\envs\DeadletterMail\python.exe manage.py runserver
```

If you prefer `conda activate`, initialize it once in cmd:
`C:\Users\Prism\anaconda3\Scripts\conda.exe init cmd.exe`, open a new
window, then `conda activate DeadletterMail` and `python manage.py runserver`.

In Git Bash:
```bash
source /c/Users/Prism/anaconda3/etc/profile.d/conda.sh && conda activate DeadletterMail
```

### Option B — venv (used in production)

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Unix / AlmaLinux VPS
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

### Multi-domain routing in local dev

`deadletter_mailproject.host_routing.DomainRoutingMiddleware` switches the active URLconf based on the incoming `Host` header:
- `http://127.0.0.1:8000/` → routes to `deadletter_mailproject.urls` (**Deadletter Mail** root, with Spacemarches also mounted under `/spacemarches/`)
- `http://spacemarches.localhost:8000/` → routes to `deadletter_mailproject.spacemarches_urls` (**Spacemarches** root, matching `https://spacemarches.space/` in production)

### Secret key & environment variables

The secret key is read from the environment, never hardcoded. If `DJANGO_SECRET_KEY` is unset locally, a random per-process key is generated so the dev server runs without manual setup. Set it for a stable key (production, or to persist sessions across restarts):

```cmd
set DJANGO_SECRET_KEY=<a-long-random-string>       # Windows cmd
# export DJANGO_SECRET_KEY=<a-long-random-string>  # Unix
```

`DEBUG` defaults to `true` for local development; in production `DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings_production` enforces `DEBUG=false`, HTTPS proxy headers, MariaDB, and Redis.

## Production deployment

Production runs on AlmaLinux 8 + CWP using Python 3.13 (`venv`), Gunicorn (`deadletter-web.service`), Nginx reverse proxy with Let's Encrypt AutoSSL, MariaDB, Redis, and the Discord bot daemon (`deadletter-discord.service`).

- **Full server bootstrap, systemd, Nginx & backup runbook:** [`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md)
- **Production dependencies:** `requirements-prod.txt` (includes `requirements.txt` plus `gunicorn`, `mysqlclient`, and `redis`)
- **Automated deploy script:** `/home/enigma/app/deploy.sh` pulls `production-readiness`, installs dependencies, runs `check --deploy`, `migrate`, and `collectstatic`, and restarts `deadletter-web` and `deadletter-discord`.

## Reproducibility

- `requirements.txt` lists core Python dependencies; `requirements-prod.txt` adds production server drivers.
- Local development defaults to SQLite (`db.sqlite3`), created by `python manage.py migrate`. Production uses MariaDB (`django.db.backends.mysql`) configured via `/home/enigma/app/.env`.
- `ALLOWED_HOSTS` defaults to `localhost` / `127.0.0.1` / `.localhost` locally; production sets `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` for `deadletter.info` and `spacemarches.space`.

## Troubleshooting

- **"Couldn't import Django"** — the env isn't activated or `requirements.txt` wasn't installed. Activate the env and `pip install -r requirements.txt`.
- **`DJANGO_SECRET_KEY` error** — set the environment variable (see above).
- **Missing tables / `OperationalError: no such table`** — run `python manage.py migrate`.
- **Static CSS not loading** — `STATICFILES_DIRS` includes `static/`; restart the dev server. In production, `deploy.sh` runs `collectstatic --noinput` into `/home/enigma/staticfiles/`.
- **Port 8000 busy** — `python manage.py runserver 8001` (or another port).
- **Python version** — 3.13 is required; check with `python --version`.

## Viability checks

Run these to confirm the project is healthy:

```bash
python manage.py check          # validates settings, models, URLs
python manage.py migrate        # applies any pending migrations
python manage.py test           # runs the full test suite (accounts, letters, spacemarches)
python manage.py runserver      # start the server
```

Then visit the entry points below and confirm each renders.

## Key entry points

### Deadletter Mail (`http://127.0.0.1:8000/` | `https://deadletter.info/`)
- **Request a letter** (public intake): `/write/request/`
- **Writing desk** (public, iPad-friendly): `/letters/desk/`
- **Scan a letter** (public, general QR landing): `/scan/`
- **Carry / courier list**: `/letters/carry/`
- **Courier leaderboard**: `/leaderboard/`
- **Print queue** (staff): `/letters/print/queue/`
- **Django admin**: `/admin/`

### Spacemarches & MeshNet (`http://spacemarches.localhost:8000/` | `https://spacemarches.space/`)
- **Spacemarches portal**: `/` (or `/spacemarches/` on the Deadletter host)
- **MeshNet Point-Buy v2**: `/meshnet/` (or `/spacemarches/meshnet/`)
- **Saved Characters Roster**: `/characters/` (or `/spacemarches/characters/`)
- **Character Dossiers**: `/dossier/` (or `/spacemarches/dossier/`)
- **MeshNet generator**: `/generator/` (or `/spacemarches/generator/`)

## Eclipse Phase 2e reference data (Ep2Entry)

1,882 total seeded entries (`1,042` from Bubz43/ep2e Foundry packs + `840` MeshNet-native entries:
`738` `ep-crb`, `11` `ep-crb-storyteller` and `91` `ep-copt` trait designs — Eclipse Phase content
under CC BY-NC-SA 4.0, © Posthuman Studios LLC; see `spacemarches/fixtures/ATTRIBUTION.md`, and
`docs/sheet-and-roll-flow.md` §9 for the `ep-copt` import and its licensing decision). Read it via:
- `GET /spacemarches/api/ep2/` (filters: `pack`, `category`, `q`, `limit`, `offset`)
- `GET /spacemarches/api/ep2/<entry_id>/`
- `GET /spacemarches/api/meshnet/packs/` (MeshNet `DesignPackPartial` hydration payload)
- `spacemarches/fixtures/ep2_entries.json` & `spacemarches/fixtures/meshnet-pack-designs.json`
- `python manage.py seed_ep2_data` and `python manage.py seed_meshnet_data` (both idempotent; support `--dry-run`)

## Where to read for AI/muse work

**In the repo (GitHub):**
- [`PRODUCTION_DEPLOYMENT.md`](PRODUCTION_DEPLOYMENT.md) — AlmaLinux VPS architecture, bootstrap, systemd, Nginx/SSL, and backup operations.
- `docs/` — engineering handoff (validation/deployment notes). Read `docs/` first on a fresh session.

**Local-only (not tracked):** `.obsidian/` — the Obsidian AI-context regime. Not visible on GitHub. Contains `SPACEMARCHES.md` (spacemarches handoff), `CONTEXT.md` (pirate-mail app context), `DECISIONS.md`, `TODO.md`.

## Core concepts

- **Pirate mail address** — a social place where someone can be found (bar, cafe, camp, venue, group...). NOT a street address. Modeled as `people.Place`; mail is handed to someone who knows the recipient there.
- **Stamp** — a physical stamp with a unique number affixed to each letter. Its QR points at `/scan/<number>/` where anyone can log what happened to the letter (spotted / picked up / left / delivered), add a photo, or tag their Instagram. Movement updates drive the courier chain (`LetterHop`) and the letter's status.
- **Print pipeline** — letters written digitally (desk/iPad or online) enter the print queue (`needs_printing`); printing a batch issues stamps and releases the letters into the physical world.
- **Game layer** — logged-in couriers earn points for keeping letters moving; leaderboard at `/leaderboard/`.

## Spacemarches & MeshNet

Active development on the `production-readiness` branch includes the **Spacemarches** portal, **MeshNet** Eclipse Phase 2e Point-Buy v2 character builder, narrative **Character Dossiers**, **Discord bot** (`run_discord_bot` / `deadletter-discord.service`), and **OAuth2 Identity Provider** (`/o/`, `/accounts/oauth/userinfo/`).

- **Cross-agent status & handoff:** [`docs/spacemarches-meshnet-handoff.md`](docs/spacemarches-meshnet-handoff.md)
- **MeshNet static bundle drop-in notes:** [`spacemarches/static/spacemarches/README_DROPIN.md`](spacemarches/static/spacemarches/README_DROPIN.md)
- **Misago OAuth2 SSO setup:** [`docs/misago-oauth-setup.md`](docs/misago-oauth-setup.md)