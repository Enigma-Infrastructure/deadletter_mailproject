# AGENTS.md — deadletter_mailproject

## Working method — process & architecture rules

> **Canonical copy of these rules.** A standalone, pasteable version lives at
> `docs/agent-prompt.md`; edit both in the same commit, and if they ever disagree this section
> wins. The Domain Glossary below tells you *what the code means*; this section tells you *how the
> work is done here*.
>
> Start with `docs/README.md` (the document index), then §1 of
> `docs/spacemarches-meshnet-handoff.md` (status matrix) and its last three checkpoints, then the
> topical document for your area. Then **verify anything you rely on against the code** —
> documents are evidence, not instructions.
>
> Before any local check:
> ```bash
> export DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings
> export DJANGO_SKIP_DOTENV=1        # the checked-in .env points at PRODUCTION
> ```

### 1. Branch and commit

1. **Work on `main`.** `production-readiness` is the *release* branch: it is what deploys, work never
   lands there directly, and it is reached only by an explicit promotion the user asks for. **Push
   nothing without being asked**, on either branch.
   *(Corrected 2026-12-14: this rule said "work on `production-readiness`; never merge to `main`" until
   then -- inverted against how the work has actually gone, and neither this file nor
   `docs/agent-prompt.md` said anything about pushing, so a fresh instance following it could have
   pushed the release branch.)*
2. **Stage explicit paths.** Several sessions share this checkout and the git identity, so a
   `git add -A` will sweep a peer's uncommitted work into your commit. Re-check `git status` and
   `git log` immediately before committing.
3. A commit title **names what changed and why** ("A line that is not there must say so"), never a
   placeholder such as "Local Agentic Pass".
4. Never commit secrets, `.env`, PATs, or new binary/licensed source files without a stated
   licensing decision first.

### 2. The loop: brief → build → bug pass → record

5. **Brief first, in the topical document.** It carries: what exists (verified, with file paths),
   what is missing **precisely**, what the data **does not support**, the decisions to settle
   (options + who decides), the non-goals, and what will pin it.
6. **Build only what the brief scoped.** Something excluded "for this pass" stays excluded.
7. **Run a bug pass** afterwards: read your new code against *its own promises* (docstrings,
   comments, test names) and probe it. The suite only proves the code does what it was written to
   do; a bug pass asks whether that was the right thing.
8. **Record it.** Update §1 of the handoff and append a dated checkpoint with exact commands and
   pass/fail/skip counts. Keep your mistakes in the document with the reason they are instructive.
   Findings you deliberately did not fix are written as **decisions**, not defects.
9. **Open design questions** become numbered entries in the topical document with options and who
   decides; the number survives when the question closes, so commits can cite it.

### 3. Verify, never infer

10. Before claiming done run `manage.py check`, `manage.py makemigrations --check --dry-run` and
    the **full** suite, and quote the counts you actually saw -- from the command's own output, never
    from a note. Baseline 2026-12-14: **2003 tests OK, 1 skipped, 1 expected failure**, run as
    `manage.py test --parallel auto` (~75 s). A neighbourhood run is fine while iterating — say which
    you ran. The parallel suite is occasionally dishonest: it has reported two `accounts.test_preferences`
    failures on a run whose next run was clean, on an unchanged tree (see §7), so a failure in an app your
    change cannot reach is worth re-running before you believe it.
11. A **browser check is required** for anything that mounts a component, loads an asset, or claims
    a client feature works: a component that never rendered passed every typecheck and test.

### 4. Architecture invariants — each is a rule you can break

12. **Django is authoritative**; the vendored MeshNet bundle reads server-authorized JSON.
13. **One write path per concern.** A feature decides *when* an existing write happens; it does not
    add a second one. Anchors have one meaning layer.
14. **Access is decided in the service, never the view.** A filter a caller opts into is a leak;
    two answers to one access question is how two surfaces start to disagree.
15. **404 rather than 403** for a record the reader has no part in: a refusal that admits something
    exists is itself a disclosure.
16. **A refusal writes nothing, and hands back what the user typed.**
17. **Validate everything first, then apply once inside a transaction** — re-checking the
    preconditions under a lock, because two callers can both pass the check before either applies.
18. **Never emit a raw uid, schema path, DB token or server value to a reader.** A name comes from
    data or not at all; a placeholder announces that it is one.
19. **Two clocks.** Authored dates order the fiction; the table's timestamp is audit. Show both,
    labelled, and never substitute one for the other.
20. **History is narrower than the present** — a stored past state may contain content sealed since.
21. **Classify at read time over stored data** when a better rule should re-read old history rather
    than pay a migration, and drop nothing: an unclaimed item is reported as itself.
22. **Bound every walk over authored data** (count steps, not rows), detect cycles, and say on the
    page that you stopped — a silent truncation reads as "this is all of it".
23. **Render from a document, never from "the current character"**, and let a name arriving from
    the wire resolve only through a fixed map.
24. **The server owns the arithmetic** — a client submits sources, never a result.
25. **Translate at a boundary; do not migrate.** Serve the current schema, store your own, leave old
    records round-tripping. *Absent is not empty*: a missing collection throws for its consumer, so
    state it explicitly.
26. **Anything a seam can break is a test that names the key.**
27. **A value a law decides is read from the object, never re-derived by the reader.** When the rule
    that gives a record its value changes, every reader — tests included — asks the record what it
    was given instead of applying the new law to inputs of the reader's own choosing. A test that
    re-derives it goes on passing while asserting a record nobody wrote; the failure then arrives as
    a `KeyError` in whichever other test reads that record first.
28. **A pin owns the control it reads.** A test that finds its value by scraping a whole page (or a
    whole rendered response) will go on passing when the value moves, because the same string is
    somewhere else on the page — the builder's radius test scraped *every* `<option value="N">` and
    passed on the integrity select's numbers after the radius range changed (found 2026-12-10n, D37).
    Read the element that owns the value, and assert the **exact** list rather than membership: a
    membership assertion cannot notice an extra option, and a page-wide scrape cannot notice that it
    is reading a different field.
    **The second half of the rule (2026-12-11, D39): a pin must own the *value*, not the text that
    computes it.** A JavaScript filter shipped with a Django test that asserted its **source text**;
    the filter read `board.tiles`, and `board` is not a variable on that page — it resolved through the
    browser's named-element globals to the `<script id="board">` element — so it filtered nothing while
    the pin passed. The rule now lives in the endpoint, where a test asserts the list. If the only
    thing a checkpoint can assert is a string in a template, put the decision on the server instead.

### 5. Code you add must not contain

27. **A second implementation of a decision that already has one** (see `spacemarches/templatetags/sm_display.py`
    for why: if you cannot delete the first, say in a comment why the second exists).
28. **A role predicate spelled outside `spacemarches/services/roles.py`** — templates may copy it
    only beside a comment pointing back at it, and with a test.
29. **A missing `@login_required`.** A decorator belongs to the `def` directly beneath it; inserting
    a helper above a decorated function is how a page ends up unguarded.
30. **Unused imports, an N+1** (`.count()`/`.get()` inside a loop), **or an unbounded read** not
    named as one.
31. **A multi-line `{# ... #}`** — it prints to the reader. Use `{% comment %}`.
32. **Sanitized Markdown printed without being marked safe** — and the mirror of it, a template
    that prints such a value while nothing says it is HTML. Render through one helper that
    sanitizes *and* marks the result safe (`markdown_utils.render_markdown_document_safe`), and where
    a template prints it plainly, say so in a `{% comment %}`. Django escapes a sanitized string a
    second time if nothing marks it: the character publication page showed an entire life path as
    visible tags and entities because the view sanitized and the template had no way to know.

### 6. Definition of done

Code + tests + documentation update in the **same commit**; all three checks green with their counts
quoted; the handoff checkpoint written; the browser check done if a mount or asset is involved. If a
claim in a document turned out to be false, correct it and keep the error on the record.

### 7. Habits that cost real time (learned 2026-12-14)

Unnumbered on purpose: the numbered list is mirrored in `docs/agent-prompt.md` and cited by number from
other documents, so inserting a rule into it renumbers every citation.

- **Numbers come from commands.** A count, hash or duration quoted in a commit message or a document is
  taken from the output of the command that produced it, never typed from memory or from an earlier note.
  The mechanical form is to compute it in the same invocation that commits --
  `N=$(.venv/Scripts/python.exe -c "import io;print(io.open('docs/mesh-app.md','rb').read().count(b'\r\n'))")`,
  then `sed` it into the message file. Four amendments in one session were this mistake, not typos.
- **Line endings are a build artifact here.** `core.autocrlf=true` is set system-wide, and
  `.gitattributes` is the correct lever -- never set `core.autocrlf=false` for this repo, which makes
  every CRLF working file hash differently from its LF blob and shows hundreds of files as modified. A
  file written by the `write` tool lands with LF: convert it to CRLF before committing and verify with
  `git diff --numstat`, not with MSYS `grep`, which strips CR and lies. The four bundles under
  `spacemarches/static/spacemarches/meshnet-embed/` are marked `-text` and byte-fingerprinted by
  `test_sheet_embed.py`; rebuilding them means updating `spacemarches/fixtures/meshnet_document_contract.json`
  **and** `README_DROPIN.md` together.
- **Anchors, not line numbers.** Edit by matching surrounding text and assert the match count is exactly
  one. A `sed`-by-line-number edit to a template hit an unrelated block that happened to begin with the
  same `{% if %}`, and silently removed the csrf token the component needed (`docs/mesh-app.md` §66.4).
- **Never put backticks or `$(...)` in an unquoted heredoc or a `python -c` string** -- they execute.
  Write patch scripts and commit messages to files instead, read and write them with `newline=""`, and
  restore CRLF explicitly. `/tmp` does not exist for the Windows Python: use `%TEMP%`.
- **Record what was decided, not just what changed.** A brief with a D-number before the code, an
  as-built after it; a claim that has gone stale corrected **in place, visibly and dated** rather than
  edited away; the user quoted **verbatim** in decision records; and the topical document's row in
  `docs/README.md` extended in the same commit. `docs/mesh-app.md` is the running record for the
  Hex-Bingo / Mesh App.

## Domain Glossary

| Term | Meaning |
|------|---------|
| **Pirate mail address** | A *social* location (bar, cafe, camp, venue, volunteer group, nonprofit, art group, bookstore, band, choir, bistro) where a person can be found. **Not a postal address.** Mail reaches a person by being handed to someone at this place who knows them. |
| **Place** | A `people.Place` row: `name`, `kind` (free-text, e.g. bar/cafe/bookstore/venue), `city`, `description`. Unique on `(name, city)`. |
| **Person** | A `people.Person` row: `nickname`, `pirate_place` FK→Place, `city`, `write_about`, `email`. Unique on `(nickname, pirate_place)`. The `pirate_address_display` property renders the human-readable address. |
| **LetterConcept** | The *idea* of a letter — title, description, write_prompt, destination_place, destination_city, created_for. A concept can spawn many physical instances. |
| **LetterInstance** | A *specific copy* of a concept with a unique `code` (10-char random string) and QR. Has `body_text`, `status`, `origin`, `needs_printing`, `is_public`. |
| **Letter status flow** | `created` → `waiting_print` → `waiting_stamp` → `waiting_carrier` → `traveling` → `left` → `delivered` → `archived`. |
| **Stamp** | A QR token attached to a letter instance. Has a `number` (8-char from unambiguous alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`), `is_active`, `created_at`. |
| **StampUpdate** | A reactive event on a stamp: `kind` (spotted/picked_up/left/delivered/photo/note), `place`, `instagram_handle`, `media` FK→MediaItem, `submitted_by`. |
| **LetterHop** | Drives the courier chain — records which carrier picked up the letter and where it was left. |
| **ReputationEvent** | Append-only ledger of courier engagement. `reason` (spotted/photo/picked_up/left_at_place/delivered/note/organizer), `reputation` (points), `letter`, `network`. **Never stored as a running total** — the leaderboard is computed by aggregation via `ReputationEvent.leaderboard()`. |
| **ReputationNetwork** | A scope in which reputation is earned and ranked (per-event, per-city, global). |
| **Topic / LetterTopic** | `topics.Topic` (name, description, icon) and `topics.LetterTopic` (canonical link between a LetterConcept and a Topic, unique on both). |
| **MediaItem** | `media_app.MediaItem` — photo attached to a letter: `kind` (writer/carrier/envelope_front/envelope_back/arrival/other), `file`, `captured_at`, `latitude`/`longitude`, `caption`, `hashtags`, `uploaded_by`. |
| **Origin** | How a letter was created: `desk` (Writing desk / iPad at an event), `online` (Online submission), `admin` (Admin / organizer). |

## Conventions

### View structure
- Views are **function-based** (not class-based) except for the DRF API view (`LettersInMyAreaAPIView`).
- Each view file has section comments (`# ---`) grouping related views.
- Public views (no login required): `write_read_home`, `letter_write_queue`, `letter_write_claim`, `letter_write_confirm`, `letter_read_list`, `desk_read_list`, `scan_home`, `scan_stamp`, `request_a_letter`, `leaderboard`.
- Staff-only views: `print_queue`, `print_batch`, `print_confirm`, `letter_print_view`, `admin_hub`.
- Collaborator-only views: `recipient_list` (via `@user_passes_test(is_collaborator)`).

### Template naming
- Templates live in `templates/` at the project root (not per-app).
- Subdirectories mirror the app: `templates/letters/`, `templates/people/`, `templates/desk/`, `templates/registration/`.
- Base template: `templates/base.html` — extends `{% block content %}`.
- Desk templates extend `templates/desk/desk_base.html`.
- Auth templates: `templates/account/login.html`, `templates/account/signup.html`, both extending
  the shared shell `templates/account/_auth_shell.html` (allauth owns both pages). The Discord door
  is one include, `templates/account/_discord_door.html`. The old
  `templates/registration/login.html` and `templates/registration/register.html` were retired on
  2026-12-10; their copy is kept in `docs/auth-surface.md` §5.

### URL patterns
- Root: `deadletter_mailproject/urls.py` — `""` home, `admin/hub/`, `admin/`, `accounts/` (auth urls), `leaderboard/`, `scan/` + `scan/<str:number>/`, `write/` (people.urls), `letters/` (letters.urls).
- `people/urls.py` — `""` redirects to `/write/request/`, `request/`, `recipients/`.
- `letters/urls.py` — `read/`, `write/queue/`, `write/claim/<int:pk>/`, `write/confirm/<str:code>/`, `print/queue/`, `print/batch/`, `print/confirm/`, `print/<str:code>/` (must come AFTER queue/batch), `l/<str:code>/`, `carry/`, `api/letters/`, `desk/`, `desk/read/`.

### Model conventions
- All FKs to the user model use `settings.AUTH_USER_MODEL` (never `django.contrib.auth.models.User`).
- `related_name` is always set on FKs.
- `on_delete` is `SET_NULL` for optional FKs, `CASCADE` for required FKs.
- `auto_now_add=True` for `created_at` timestamps.
- `ordering` is set in `Meta` for most models.

### Form conventions
- `LetterBodyForm` — single `body_text` textarea with Markdown support.
- `ScanUpdateForm` — validated form for the public scan/update endpoint; validates photo size (max 5 MB) and content type (JPEG/PNG/WebP/GIF).

### Serializer conventions
- `PersonPublicSerializer` — exposes `pirate_address` via `SerializerMethodField` calling `pirate_address_display`.
- `LetterConceptSerializer` — exposes `destination_place` via `SerializerMethodField` calling `destination_display`.
- `LetterInstanceSerializer` — exposes `current_location` and `stamp_numbers` via `SerializerMethodField`.

## Gotchas

### Harness operations & speedups (learned 2026-12-08)
- **Agent workspace cwd**: the agent's working directory is NOT the repo — relative `write`/`read` paths resolve against the agent data dir, and `manage.py` will fail to start. Use absolute paths; verify with `ls` after writing.
- **python3 is not on PATH** (Windows Store stub shadows it) — use the repo venv: `.venv\Scripts\python.exe`, i.e. `C:/Users/ariwi/Projects/deadletter_mailproject/.venv/Scripts/python.exe`. `py -3.13` also works; `py -0p` lists interpreters.
- **Newline translation**: `Path.read_text()` converts newlines on Windows — for CRLF files (urls.py), use `read_bytes().decode("utf-8")` and `write_bytes(...encode("utf-8"))`. See §7 for what a wrong line ending costs at commit time.
- **Large heredocs truncate** (~100+ lines) and nested backslashes get mangled by transport-level JSON escaping — write large files in small chunks (write tool, ~40-50 lines), then verify with `wc -l` + `tail`; use Python for precise edits.
- **Test speed**: full `manage.py test` exceeds 10 minutes serially — use `--parallel auto` (~75 s for the 1997-test suite, measured 2026-12-14).
- **Django 6.1 has no `{% json_script %}` tag** — use the filter form `{{ value|json_script:"id" }}` (same `<script id="..." type="application/json">` output).
- **URL ordering**: register literal/static routes (e.g. `api/hex/mastery/`) BEFORE `<str:code>`-style patterns — otherwise the generic pattern swallows them and you get 404s.
- **Discarded-instance test bug**: `obj.tiles.get(...).field = x` silently does nothing (no variable, no save) — assign to a variable, then `.save()`.
- **Templates are compiled once per server process** (found 2026-12-10): this Django installs
  `cached.Loader` in the default loader chain **even with `DEBUG=True`** — checked in a shell with
  `engines["django"].engine.template_loaders` → `[django.template.loaders.cached.Loader]`, while
  `engine.debug` was `True`. A **template-only edit therefore needs a server restart too**, exactly
  like a Python edit. A browser check run against a stale template reads as "the fix does nothing":
  the D26 curation pass watched a picker look frozen for several minutes until `127.0.0.1:8012` was
  restarted, after which the same edit worked first time.
- **`manage.py shell < script.py` runs the file as *interactive* input**: a blank line ends the
  statement block, so a normal multi-line script dies with `IndentationError: unexpected indent`
  (hit 2026-12-10n). Use `manage.py shell -c "$(cat script.py)"`, or the write tool plus `cat >>`.
- **A panel that clips is an unreachable action, not a cosmetic bug.** Before styling the content,
  check the *container*: `#hex-drawer` had `overflow: hidden` while its foot (claim button, toggles,
  node editor, forms, submission rail, curator picker — 1424 px of content in an 865 px panel) had no
  overflow at all, so the last options could not be scrolled to at all (D38, 2026-12-10n). Measure the
  container's `scrollHeight`/`clientHeight` **and** that the last child's bottom lands inside the
  visible box after scrolling; "it looks fine on my window" is how this survives.
- **An HTML probe placed outside `{% block %}` proves nothing** in a child template that
  `{% extends %}` — content outside blocks is silently discarded, so the probe is missing whether or
  not the template is cached. Put a probe inside a block (or in a JS string inside one). Hit while
  testing the bullet above.
- **Do not edit a test module while `--parallel` is running**: the run enumerates its tests up front,
  so a renamed/removed test surfaces as a worker crash `AttributeError: 'X' object has no attribute
  'test_…'` (2026-12-10) that reads like a real defect. Wait for the run, or edit only non-test files.

### Custom user model
- `AUTH_USER_MODEL = "accounts.User"` — the project uses a **custom user model** (`accounts.User(AbstractUser)` with `is_collaborator`).
- **Never import `django.contrib.auth.models.User`** — always use `settings.AUTH_USER_MODEL` or `accounts.User`.
- The `is_collaborator` flag gates access to `recipient_list` and other collaborator-only views.

### nh3 sanitization
- `nh3` is used to sanitize Markdown output. Letter `body_text` is stored as raw Markdown and rendered through `nh3` to prevent XSS.
- Do not render `body_text` directly as HTML — always sanitize through `nh3`.

### easymde editor
- `easymde` (EasyMDE) is the Markdown editor used in the writing desk and claim pages.
- The editor adds a toolbar and preview to the `LetterBodyForm` textarea.
- The form field has `id="id_body_text"` — the editor attaches to this ID.

### QR code
- `qr_code` (django-qr-code) generates QR codes for letter instances and stamps.
- The QR encodes the letter `code` (10-char) or stamp `number` (8-char).
- The public landing page (`/letters/l/<str:code>/`) shows the letter content and QR.

### Letter code vs stamp number
- `LetterInstance.code` — 10-char random string (`get_random_string(10)`), unique.
- `Stamp.number` — 8-char from unambiguous alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (`get_random_string(8, allowed_chars=alphabet)`), unique.
- These are **different** identifiers. The letter code is the primary identifier; the stamp number is the QR token.

### Reputation is append-only
- `ReputationEvent` is an **append-only ledger**. There is no running total on the user.
- `ReputationEvent.award()` classmethod creates a new event with default points: spotted 5, photo 5, picked_up 10, left_at_place 15, delivered 25, note 2, organizer 0.
- `ReputationEvent.leaderboard()` aggregates by `user__username` and returns top N by total reputation.
- Anonymous scans earn no reputation (no user to credit).

### Place is NOT a postal address
- `Place` is a **social location** — a bar, cafe, camp, venue, etc.
- The `description` field explains how a courier would actually find/hand off mail there.
- `Person.pirate_place` is the social location where the person can be found.
- `LetterConcept.destination_place` is the social location where the letter should arrive.

### Letter status transitions
- Status changes are driven by the physical production pipeline and courier chain.
- `waiting_print` → `waiting_stamp` (after printing).
- `waiting_stamp` → `waiting_carrier` (after stamping).
- `waiting_carrier` → `traveling` (after carrier picks up).
- `traveling` → `left` (after carrier leaves at destination).
- `left` → `delivered` (after recipient picks up).
- `delivered` → `archived` (after archiving).

### Media upload
- `MediaItem.file` uploads to `letters/` under `MEDIA_ROOT` (`BASE_DIR / "media"`).
- Photo validation: max 5 MB, JPEG/PNG/WebP/GIF only.
- `latitude`/`longitude` are optional GPS coordinates.

### Cache
- `CACHES` uses `LocMemCache` (in-memory) for rate limiting in dev.
- Use Redis for production.

### Login redirect
- `LOGIN_URL = "/accounts/login/"`
- `LOGIN_REDIRECT_URL = "/letters/desk/"` — after login, users are redirected to the writing desk.

## Environment

### Virtual environment (venv)
- **Path:** `C:\Users\ariwi\Projects\deadletter_mailproject\.venv`
- **Python:** 3.13.17 (64-bit, amd64)
- **Created with:** `py -3.13 -m venv .venv`
- **Deps installed from:** `requirements.txt` (not `requirements-prod.txt`)
- Replaces the old conda env `DeadletterMail` on this machine as of 2026-12-13.

### Activation
No activation is needed — every command and launcher calls the interpreter directly:
```cmd
.venv\Scripts\python.exe manage.py <command>
```

### Running the server
```powershell
python manage.py runserver
```
- Server runs at `http://127.0.0.1:8000/`.
- `DEBUG` defaults to `True` (set `DJANGO_DEBUG=false` for production).
- `SECRET_KEY` from `DJANGO_SECRET_KEY` env var (random per-process fallback).
- `ALLOWED_HOSTS` is `localhost`/`127.0.0.1` for local dev.
- **A shared port can hold a stale server.** Several sessions share this checkout and the ports:
  two `runserver` processes on `127.0.0.1:8012` (one from an earlier session) will serve an *older*
  template or module without any error, and a browser check against it reads as "the fix does
  nothing". Before trusting a check, confirm the port's owner matches the process you started — use
  a fresh port, and `netstat -ano | grep <port>` / `Get-NetTCPConnection -LocalPort <port>` when it
  is not obvious.

### Database
- SQLite: `BASE_DIR / "db.sqlite3"`.
- Run migrations: `python manage.py migrate`.

### Key entry points
| URL | Purpose |
|-----|---------|
| `/` | Landing page (project description) |
| `/write/request/` | Public intake form (request a letter) |
| `/letters/desk/` | Writing desk (pending concepts) |
| `/letters/read/` | Read letters (public) |
| `/letters/carry/` | Carry / courier list |
| `/scan/` | Scan a stamp (QR landing) |
| `/scan/<number>/` | Scan a specific stamp |
| `/leaderboard/` | Courier leaderboard |
| `/letters/print/queue/` | Print queue (staff) |
| `/letters/print/batch/` | Print batch (staff) |
| `/admin/` | Django admin |
| `/admin/hub/` | Admin hub (staff) |

### Requirements
- `Django>=6.1`
- `djangorestframework`
- `django-qr-code`
- `django-easymde`
- `markdown`
- `nh3`
- `Pillow`

## Spacemarches, MeshNet & Cross-Agent Tracking

> **Active focus & cross-agent status:** See `docs/spacemarches-meshnet-handoff.md` for the live status matrix across MeshNet/EP2E content migration, Lifepath, Discord bot, Misago SSO, Deadletter Mail, and deployment tracks.

### Current Track Status (as of 2026-11-25)
- **Active focus:** **MeshNet / Spacemarches** — migrating Eclipse Phase 2e CRB & Character Options data from `Bubz43/ep2e` (Foundry 1.0) and `TheGam1ngWizard/ep2e-virtual` into `TheGam1ngWizard/mesh-net` (SolidJS), then dropping compiled bundles into `spacemarches/static/spacemarches/`.
- **Queued after EP2E core + creator:** **Life-Path** character creator (`GeneratedCharacter.SOURCE_LIFE_PATH`).
- **Paused / Backburner:** **Misago SSO** (paused on Docker setup), **Discord bot** (paused until character creator & EP2E content stabilize), **Deadletter Mail** (backburner during Spacemarches focus), **Production deployment** (paused waiting on InMotion server migration).

### `spacemarches` App Conventions & Key Entry Points
- **Models (`spacemarches/models.py`):** `AgentSaveSlot` (cloud `localStorage` sync), `GeneratedCharacter` (Point-Buy v2 / future Life-Path sheets + `CharacterDossier` link), `CharacterDossier` (98-question progressive-disclosure questionnaire from `spacemarches/fixtures/ep_questionnaire_schema.json`), `Ep2Entry` (1,042 seeded EP2E reference entries from `spacemarches/fixtures/ep2_entries.json` via `python manage.py seed_ep2_data`), `DiscordLink`, `DiscordIntakeInvite`, `ArchiveEntry`, `ForumThread`, `ForumPost`, `OperationSession`, `FieldAgent`.
- **MeshNet static bundle (`spacemarches/static/spacemarches/`):** Holds the **compiled** SolidJS/UnoCSS/Lingui bundle only (see `spacemarches/static/spacemarches/README_DROPIN.md`). `views._resolve_meshnet_bundle()` auto-discovers `assets/index-*.js` and `assets/index-*.css`. Service workers (`sw.js`, `workbox-*.js`) must stay stripped so Django auth/CSRF is never intercepted.
- **Spacemarches URLs:**
  - `/spacemarches/` — Portal
  - `/spacemarches/meshnet/` & `/spacemarches/generator/` — Public MeshNet Point-Buy v2 creator
  - `/spacemarches/terminal/` — Authenticated terminal shell
  - `/spacemarches/characters/` & `/spacemarches/api/characters/` — Saved character roster & JSON API
  - `/spacemarches/compendium/` & `/spacemarches/compendium/<entry_id>/` — Searchable EP2E Reference Compendium (`Ep2Entry`)
  - `/spacemarches/api/ep2/`, `/spacemarches/api/ep2/meta/`, & `/spacemarches/api/ep2/<entry_id>/` — Seeded EP2E reference data & catalog metadata API (`Ep2Entry`)
  - `/spacemarches/dossier/` — Character dossiers & Discord link codes
  - `/spacemarches/census/` — Guided Eclipse Phase Census (ShadowDragon8685 / GearheadLydia companion walkthrough)
  - `/spacemarches/archives/` & `/spacemarches/forums/` — Public archives & threads
  - `/spacemarches/hex/<CODE>/` & `/spacemarches/api/hex/<CODE>/` — Simulspace Hex-Bingo / Goals-Map canvas + JSON API (`HexSession`)
- **OAuth2 / Misago IdP (`accounts/oauth.py`):** `/o/` (`django-oauth-toolkit>=3.4`, `PKCE_REQUIRED=False`) and `/accounts/oauth/userinfo/`. See `docs/misago-oauth-setup.md`.
- **Discord Bot:** `python manage.py run_discord_bot` (or Windows `start_discord.cmd`, which loads `.env` into Conda env `DeadletterMail`). Requires `discord.py>=2.3` and `DISCORD_BOT_TOKEN`.

### Hex-Bingo / Simulspace Mesh App
- **Setup:** `manage.py migrate` (0027) + `manage.py seed_hex_bingo` (4 categories × 4 tiers, 16 items; an item's tier IS its REZ). Tests: `spacemarches/test_hex_bingo.py` (`manage.py test spacemarches.test_hex_bingo`).
  - **Seeds: two modes.** The default is `update_or_create` by slug: a re-run resets the seeded `title`/`description_md`/`difficulty`/`rez_value`/`prerequisite_item`/`is_active` (and the category's `name`/`icon`/`color_hex`/`description`/`sort_order`) — a deliberate content refresh, never a deploy step. **`--create-only`** uses `get_or_create`, so it fills gaps and touches nothing that exists: that is the form the routine deploy runs (`docs/ec2-deployment-guide.md` §3 step 4), so a new item reaches a live server without rewriting an edit. Rows whose slugs are not in the seed are never touched in either mode. The other four (`seed_ep2_data`, `seed_lifepath_data`, `seed_meshnet_data`, `seed_narrative_conditions`) carry the same flag since 2026-12-08 and sit in the same step of the deploy sequence; each also **refuses** a flag pair that asks for two opposite things (`--create-only` with `--overwrite-custom`, and with `--prune`) rather than silently choosing.
- **Bot:** `/bingo start|join|claim|mastery` (registered in `run_discord_bot.py`; Pillow PNG board attached).
- **Web (public):** the Mesh App hub at `/spacemarches/meshapp/` — add a challenge, pick challenges, build a board; canvas at `/spacemarches/hex/<CODE>/`; JSON at `/spacemarches/api/hex/<CODE>/`; mastery (signed-in) at `/spacemarches/api/hex/mastery/`.
- **Naming:** tiers are **Green → Orange → Red → White** (EP Zone Stalkers sector surveillance); XP is **REZ**, single digits 1→2→3→4 plus a +1 tier-clear. `hex_layout.TIER_NAMES`/`TIER_COLORS` are the one source (the JS in `simulspace_hex.html` mirrors it).
- **Access:** decided in `services/hex_access.py` — read/build/pick are public, claiming is signed-in only, tile toggling is Storyteller-only (creator, or the anonymous creator's session grant).
- **Board kinds:** `hex_engine.SHARED_MODES` = `{bingo_standard, goals_map}`. A **shared** board marks a field per member (`HexTileClaim`, tiles stay ownerless/`open`; `unclaim_tile` takes your own back; REZ is `first_only` so retract-and-re-mark cannot farm it) and never flips to Complete — each member's own line / full tier / full board is a `HexBingo`. A **contested** board (`bingo_knockout`, `simulspace_net`) keeps one `owner` per tile with the strike-to-burn mechanic. `HexSession.is_shared_board` is the only reader of that classification.
- **Errors to avoid:** never pass user-authored markdown to `innerHTML` without `render_markdown_safe` (the web drawer inserts the API's sanitized `description_html`); keep locked Fog-of-War tiles server-side-filtered (both the API serializer and the SVG builder enforce this); descriptions and option descriptions ≤ 100 chars (Discord bulk-sync limit); never touch the ORM inside async Discord handlers (`sync_to_async` wrappers only); don't heredoc special characters (e.g. '·') or embedded newlines through bash (cp1252 corruption) — use utf-8-aware tooling.
