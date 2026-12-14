# Hex-Bingo / Simulspace Mesh App — Handoff (2026-12-07)

**Repo:** `deadletter_mailproject` (branch `production-readiness`) — Django 6.1 + SQLite (dev), discord.py 2.7.1 bot.
**New agent:** context before picking up — what exists, what's broken/missing, exactly how to run, and what to avoid.

---

## 1. What this feature is

A Simulspace "Mesh App": axial-coordinate hex grids (pointy-top, `x = size·√3·(q + r/2)`, `y = size·1.5·r`), ring-weighted difficulty tiers (T1–T4), and cross-session category meta-progression (REZ, escalating tier clears, rank titles).

A board is one of two kinds (`hex_engine.SHARED_MODES`):
- **Contested** — one owner per tile. `bingo_knockout`: claim tiles; open neighbors become contested; strike a rival's claimed tile to burn it (−1 mesh integrity); first axial line wins (or last-standing winner). `simulspace_net` is a contested placeholder (same rules).
- **Shared** — a tile is a field each member marks *for themselves* (`HexTileClaim`); tiles stay ownerless and `open`. `bingo_standard` (all tiles open) and `goals_map` (fog-of-war; only ring-0 tiles open; marking a field unlocks adjacent locked tiles; Storytellers toggle locked/open/claimed). A shared board never flips to Complete — each member's own line / full tier / full board is a **bingo** (`HexBingo`).

Ring→tier mapping: `map_ring_to_difficulty(ring, radius, profile)` — normalized ring `r/R` (or `1 − r/R` for inward profile): ≤0.25→T1, ≤0.55→T2, ≤0.85→T3, else T4.

## 2. What was DONE (all verified working)

### Phase 1 — models, engine, seed (COMPLETE)
- `spacemarches/models.py` — appended 6 models (+ `generate_session_code`): `HexCategory`, `HexChallengeItem`, `HexSession`, `HexParticipant`, `HexTile`, `PlayerCategoryProgress`. Look at the tail of the file.
- `spacemarches/services/hex_engine.py` — pure rules, no HTTP/DB-layer coupling: `hex_ring`, `generate_axial_coords`, `map_ring_to_difficulty`, `create_hex_session`, `get_neighbors`, `check_axial_win`, `record_category_progression`, `claim_or_knockout_tile`, `RANK_TITLES`, `AXIAL_DIRECTIONS`.
- `spacemarches/management/commands/seed_hex_bingo.py` — seeds 4 Eclipse Phase categories × 4 tiers = 16 items. Fully idempotent (`update_or_create`). **Run it:** `manage.py seed_hex_bingo` (second run creates 0).
- Migration `0025_hexcategory_hexchallengeitem_hexsession_and_more` — **applied** (`showmigrations` → `[X] 0025`).
- Engine smoke-tested (19 tiles, claimed center→neighbors contested, progression awarded).

### Phase 2 — Discord bot + Pillow renderer (COMPLETE and smoke-tested)
- `spacemarches/services/hex_layout.py` — shared geometry math + constants used by both renderers (`hex_ring`, `generate_axial_coords`, `axial_to_pixel`, `hex_vertices`, `hex_polygon_points`, `fit_hex_size`, `pixel_of`, `trunc_text`, `TIER_COLORS`, `STATE_FILL`, `CONTESTED_RING`, etc.).
- `spacemarches/services/hex_renderer.py` — Pillow PNG, 800×800 dark HUD board: tier-colored borders, owner faction fill (semi-transparent), contested = dashed amber ring, burned = red crosshatch, (q,r) + truncated label inside each tile, tier badge, header bar + footer legend. Returns `BytesIO` with PNG bytes. Verified: claimed hex renders tinted, corners dark.
- `spacemarches/services/discord_bingo.py` — the `/bingo` suite. Sync wrappers via `sync_to_async`; dark-HUD embeds; PNG as Discord attachment.
  - `handle_bingo_start_command(interaction, mode, grid_radius, ring_profile, title, focus_category)` — creates session + auto-joins caller + attaches PNG + stores `discord_message_id`/`discord_channel_id` on the session.
  - `handle_bingo_join_command(interaction, code=None, focus_category=None)` — auto-joins most-recent active session in the guild (or `code:`). Errors are ephemeral.
  - `handle_bingo_claim_command(interaction, q, r, code=None)` — resolves the session (explicit `code:` or caller's active session), calls the engine, posts event log + progression + refreshed board PNG.
  - `handle_bingo_mastery_command(interaction)` — cross-session `PlayerCategoryProgress` per category (xp_points, highest_tier_cleared, rank title, completed_count) — ephemeral.
- `spacemarches/management/commands/run_discord_bot.py` — registered `bingo` group via `tree.add_command(bingo_group)` after `lifepath_group`. Imports added at top. Commands: `start` (mode/radius/profile/title/focus_category choices), `join` (code/focus_category), `claim` (q/r/code), `mastery`. **All descriptions verified ≤ 100 chars** (Discord's bulk-sync limit — a long one 400s the whole batch silently; this codebase already documents this footgun).
- **Verified:** bot builds (`build_bot()` → commands `[link, dice, dossier, intake, debrief, lifepath, bingo]`); all 7 handler paths pass end-to-end via a fake-interaction harness (start/join/claim/mastery all send messages, PNG bytes > 50 KB, mastery rows returned).

### Phase 3 (partial) — API views (written, NOT wired into URLs)
- `spacemarches/hex_views.py` — `api_hex_session` (GET, login_required, server-filtered tiles; locked tiles omitted for non-Storytellers), `api_hex_claim` (POST, auto-joins user, returns board JSON + events + progression), `api_hex_tile_update` (POST, Storyteller-only goals_map toggle, states locked/open/claimed/contested/burned), `api_hex_mastery` (GET, cross-session rows), `hex_canvas` (GET, renders `simulspace_hex.html` — template **does not exist yet**).
- `spacemarches/services/hex_svg.py` — server-side SVG builder matching the PNG geometry (same `hex_layout.py` math); each tile is a clickable `<g class="hex-tile" data-q data-r data-state data-tier tabindex="0">` with `<title>` tooltip; `html.escape` on all user-authored labels; faction colors validated as `#RRGGBB`.
- **NOT done:** `spacemarches/urls.py` has NO hex routes (grep `hex` → 0 matches). The template `spacemarches/templates/spacemarches/simulspace_hex.html` **does not exist**. Tests don't exist. AGENTS.md notes not added.
- `spacemarches/services/hex_svg.py` note: `hex_polygon_points` is imported but unused (harmless).

### Seed & DB state
- Migration 0025 applied; `seed_hex_bingo` run (4 categories / 16 items created).
- All smoke-test data was cleaned (0 sessions, 0 participants, 0 progress rows in dev `db.sqlite3`).

## 3. Known risks / gotchas specific to this feature

- **Windows + cp1252:** shell heredocs with `·` or `\n` inside Python strings silently corrupt — **always use `open(..., encoding='utf-8')`** and avoid heredocs for edits with special chars. The `edit` tool is more reliable than `bash` heredocs for CRLF-sensitive edits (repo files use CRLF).
- **async context:** async Discord handlers must NEVER touch the ORM directly (`SynchronousOnlyOperation`) — the `sync_to_async` wrappers handle this; keep new Discord logic inside them. Same rule for web views — they're sync Django, fine.
- **Discord bulk-sync 100-char rule:** every command description and option description must be ≤ 100 chars or the whole command set 400s at sync time (see the comment in run_discord_bot.py).
- **locked tiles = fog of war:** never include `challenge_item` payloads for locked tiles unless the viewer is the Storyteller/creator. Both the API serializer and the SVG builder enforce this server-side.
- The `/bingo start` handler stores `discord_message_id` via `interaction.original_response()` — fails silently (fine, that's intentional) on ephemeral/DM contexts.
- `PlayerCategoryProgress.completed_items` uses a M2M through `HexChallengeItem` (unique_together on `(user, discord_user_id, category)` — note: when `user` is NULL and `discord_user_id` is `""`, the SQLite unique constraint won't catch duplicate-created rows; the engine reads-then-writes so it self-heals, but be aware).

## 4. What remains (in order)

> **Status 2026-12-08: items 1-5 are DONE.** Template written and browser-verified; URLs registered (`api/hex/mastery/` is registered BEFORE `api/hex/<code>/` so the mastery route is not swallowed by the `<str:code>` pattern); full suite green (1301 tests OK, 1 pre-existing skip); `test_hex_bingo.py` in place (24 tests); AGENTS.md notes added. Also note: Django 6.1 has no `{% json_script %}` tag — the canvas uses the filter form `{{ board|json_script:"board" }}` (same rendering, same `<script id="board" type="application/json">` output).

1. ~~**Write the template**~~ `spacemarches/templates/spacemarches/simulspace_hex.html` (see §5 for the design contract — the file was designed but never saved due to an interrupted write; the CSS/JS block was in a draft, not on disk).
2. ~~**Register URLs**~~ in `spacemarches/urls.py`:
   - `path("api/hex/<str:code>/", hex_views.api_hex_session, name="api_hex_session")`
   - `path("api/hex/<str:code>/claim/", hex_views.api_hex_claim, name="api_hex_claim")`
   - `path("api/hex/<str:code>/tile/", hex_views.api_hex_tile_update, name="api_hex_tile_update")`
   - `path("api/hex/mastery/", hex_views.api_hex_mastery, name="api_hex_mastery")`
   - `path("hex/<str:code>/", hex_views.hex_canvas, name="hex_canvas")`
   - Add `from . import hex_views` import (like `from . import lifepath_views as lp_views`).
3. ~~**Run the test suite**~~ — full `manage.py test` (existing 40+ tests must stay green; `spacemarches/test_ep2_data.py` is the closest analog).
4. ~~**Write tests**~~ `spacemarches/test_hex_bingo.py` — engine (create_session tile count/state/tiers, claim claim/knockout/winner logic, goals-map fog unlock, tier escalation progression, win detection), renderer (PNG bytes non-empty, size 800×800), SVG (escapes user labels), API endpoints (GET strips locked payload for non-Storyteller, POST claim auto-joins + returns events, POST tile update 403s non-Storyteller). Test with `manage.py test spacemarches.test_hex_bingo -v 2`.
5. ~~**Add AGENTS.md notes**~~ (see §6 — this was a standing user instruction: add commands-to-use and errors-to-avoid for this feature to `AGENTS.md` once complete).
6. **`docs/hex-bingo-simulspace-handoff.md`** — the spec's suggested location for the Phase 2/3 instructions (the design doc — could merge with this file).
7. **Optional**: Phase 4 (real-time channels + channels-redis) — deferred by design.
8. **Delete smoke sessions** if any were created — currently 0 in dev DB. If a test creates sessions, they must tear down via `setUp/tearDown` (session + participants cascade; `PlayerCategoryProgress` needs explicit cleanup since it isn't wired to participants).

## 5. The template design contract (`simulspace_hex.html`)

- `{% extends "spacemarches/base_spacemarches.html" %}`; `{% load static %}`; `{% json_script board %}` for safe board JSON (serializable: strings/lists/dicts/None/ISO timestamps).
- Shell: back-link to portal; header strip (eyebrow "Simulspace Mesh App", session title, meta chips: code/mode/profile/radius/status/players); storyteller badge for goals_map.
- Server-rendered `{{ svg_markup }}` (safe-markup via `mark_safe`) inside `#hex-board-wrap` as the no-JS fallback; JS hydrates and re-renders from the embedded `json-board` payload (same axial math constants: SVG_W=800, SVG_H=820, PAD=42, margin 1.05, `TIER_COLORS`, fills — same as hex_layout).
- Slide-over drawer (fixed right, `translateX` CSS transition, backdrop) — NOT a bottom sheet. Drawer shows: eyebrow (Node / Fog of War), title (tile label), meta chips (tier, state, category+XP, owner), sanitized markdown body (`challenge_item.description_html` from API — never raw markdown), events list (last move), Claim button (label by state: Claim/Intrude/Knockout/Burned), ST toggle buttons (Lock/Open/Claim) only for goals_map storytellers.
- JS: click delegation on `.hex-tile[data-q]`; drawer open/close; claim POST to `/spacemarches/api/hex/<code>/claim/` with `X-CSRFToken` header (same `getCookie("csrftoken")` pattern as `terminal.html`); parse response (`ok`, `events`, `progression`, `board`) and re-render the SVG from fresh board data; ST POST to `/tile/`.
- CSS: scoped to `.hex-*` classes; uses `--sm-*` tokens only (no literal hex colors beyond the dark-HUD board palette which mirrors the PNG renderer); `sm-btn` for buttons (NOT `sm-button` — the working class is `sm-btn`).

## 6. AGENTS.md notes to add (standing user instruction)

Add a short block to `AGENTS.md` (next to `## Spacemarches, MeshNet & Cross-Agent Tracking` or in Gotchas), e.g.:

> ### Hex-Bingo / Simulspace Mesh App
> - Run Phase 1: `manage.py migrate` (0025) + `manage.py seed_hex_bingo` (idempotent).
> - Bot: `/bingo start|join|claim|mastery` (registered in `run_discord_bot.py`).
> - Web: `/spacemarches/hex/<CODE>/` (SVG canvas) + `/spacemarches/api/hex/<CODE>/` (JSON).
> - Errors to avoid: never pass user-authored markdown to `innerHTML` without `render_markdown_safe`; keep locked Fog-of-War tiles server-side-filtered; descriptions ≤ 100 chars (Discord bulk-sync limit); never touch the ORM inside async Discord handlers; don't heredoc `·`/`\n` through bash on Windows (cp1252 corruption) — use utf-8-aware tooling.

## 7. Quick reference — files

| File | Purpose |
|---|---|
| `spacemarches/models.py` (tail) | 6 hex models + `generate_session_code` |
| `spacemarches/services/hex_engine.py` | Pure rules: session create, claim/knockout, win detection, progression |
| `spacemarches/services/hex_layout.py` | Shared pointy-top geometry constants |
| `spacemarches/services/hex_renderer.py` | Pillow PNG (Discord attachment) |
| `spacemarches/services/hex_svg.py` | Server-side SVG canvas |
| `spacemarches/services/discord_bingo.py` | Discord `/bingo` handlers |
| `spacemarches/hex_views.py` | Web API + canvas page views |
| `spacemarches/services/hex_layout.py` | Shared constants for both renderers |
| `spacemarches/management/commands/seed_hex_bingo.py` | Idempotent seed |
| `spacemarches/management/commands/run_discord_bot.py` | + `bingo` group (start/join/claim/mastery) |
| `spacemarches/migrations/0025_*.py` | Applied |

**Environment:** `C:\Users\ariwi\Projects\deadletter_mailproject\.venv\Scripts\python.exe` (not system python — `No module named 'django'` otherwise). *Path updated 2026-12-13: this box moved from the old conda env to a repo-local venv; the original text named `C:\Users\Prism\anaconda3\envs\DeadletterMail\python.exe`.* Tests via `manage.py test`. Dev DB is SQLite `db.sqlite3` (smoke data already cleaned).

**Branch:** `production-readiness` (this section's file list was uncommitted when it was written — it landed in `6d31ca9`, `51590b8` and `4099122`). Do NOT commit or push without asking the user first.

---

## 8. Checkpoint — 2026-12-08: the Mesh App, EP tier names, REZ

Full brief, decisions and non-goals: **`docs/mesh-app.md`** (D1–D5). What landed:

- **Wired to the site.** New public **Mesh App** tab + portal card, hub at `/spacemarches/meshapp/`.
  The hub adds challenges (public), lists the catalogue by tier, and builds a board from a
  hand-picked selection (`create_hex_session(placed_items=…)` places each item on a matching-
  tier tile and reports `placed_selection_count` / `unplaced_selection_count`). Recent boards
  are listed so a code is no longer the only way in.
- **Tier names → EP Zone Stalkers sector surveillance: Green → Orange → Red → White** (T1→T4),
  one source `hex_layout.TIER_NAMES`/`TIER_COLORS` (SVG badge, PNG badge/legend, JS, drawer).
- **XP → REZ**, single digits: `HexChallengeItem.xp_value` became `rez_value`, and
  `PlayerCategoryProgress.xp_points` became `rez_points`; a claim awards the tier (1–4) **+1**
  on a consecutive tier clear. Migration `0026_hex_rez_and_tier_names`.
- **Access moved into a service** (`services/hex_access.py`): public read/build/pick, signed-in
  claim, Storyteller-only tile toggle (creator, or an anonymous creator's session grant).
- **Fixed while in there:** off-board claim is a 400 not a 500 (bounds check in the engine);
  unique constraint stops twin participants; `is_me` de-duplicated; geometry de-duplicated out
  of `hex_engine` into `hex_layout`; the hub's board list is annotated (no per-row `.count()`).

**Verification (SQLite, conda env):** `manage.py check` clean; `makemigrations --check --dry-run`
— no changes; `test_hex_bingo` **46 tests OK** (was 30); full suite **Ran 1323 tests, OK
(skipped=1)**. Browser check (server on `127.0.0.1:8000`): hub renders anonymously, a board built
from two ticked challenges placed them on matching tiers (Green/White), the drawer read
`Tier Green … 1 REZ`, and the anonymous claim button read **"Sign in to claim"**.

**Landed in `6d31ca9`** ("Public wiring of Mesh App: Hex Bingo"), pushed to `production-readiness`
and `main`.

---

## 9. Checkpoint — 2026-12-08b: the shared board

Full brief, decisions D6–D10, non-goals and the open questions: **`docs/mesh-app.md` §7–§9**.
What landed:

- **Shared vs contested.** `hex_engine.SHARED_MODES = {bingo_standard, goals_map}`; on a shared
  board `claim_or_knockout_tile` writes a **`HexTileClaim`** instead of setting `owner`, and the
  tile keeps `state="open"`. Knockout is untouched (one owner, strike to burn). `simulspace_net`
  stays contested. `HexSession.is_shared_board` reads the classification, never a copy of it.
- **Two new tables** (migration `0027_hex_shared_board`): `HexTileClaim(tile, participant,
  claimed_at)` with `unique(tile, participant)`, and `HexBingo(participant, kind, detail,
  achieved_at)` with `unique(participant, kind, detail)`; `kind ∈ line | tier | board`, `detail` =
  the tier number. Both are **append-only**.
- **Retraction.** `unclaim_tile` removes the caller's own row only, and is refused on a contested
  board. Retract-then-re-mark **cannot farm REZ**: on a shared board the award is `first_only=True`
  (the REZ already paid stays). An achieved bingo is not retracted — it says what happened.
- **Bingos are plural and per person.** `check_bingos` reports the axial **line**, each **full
  tier**, and the **full board** the caller has finished, writing a row per new pattern
  (idempotent). One rule, two readings: `_has_axial_line` feeds both `check_axial_win` (knockout,
  owner-based) and `check_bingos` (shared, claim-based).
- **Discord identity.** `services/hex_service.attach_discord_identity(user, discord_user_id)` adopts
  Discord-backed participants (folding a twin account row into the survivor: union the claims and
  bingos, sum the REZ, keep the higher tier) and is called from
  `dossier_service.complete_discord_link` — the one place an identity is created.
- **Surfaces.** Tile payloads carry `claims {count, mine, names}`; the session payload carries
  `shared_board` and `viewer_bingos`. `api_hex_claim` takes `action` (`claim` | `unclaim`) — an
  unmark does not join you to the board just to say nothing. The server SVG and the JS both draw a
  **count badge** and tint the cell in the viewer's own colour; the drawer lists who has cleared the
  field and offers **Mark complete** / **Unmark**; a standing "Your bingos" strip sits above the
  board. The hub's board cards say `shared` / `contested`, and the canvas legend gains **Cleared**.
- **Correction (same day):** I first wrote the seed commands into the deploy *sequence* in
  `docs/ec2-deployment-guide.md`. That was wrong — the script is run often, and every seed
  resolves rows with `update_or_create`, so a routine deploy would silently overwrite content
  edited in the admin. All five moved to §3.1 of that guide as a **one-time content bootstrap,
  explicitly not a deploy step**. `docs/mesh-app.md` D6 carries the amendment.
- **Fixed in code (same day):** documenting the hazard was not enough — `seed_hex_bingo` now
  takes **`--create-only`** (`get_or_create`, so it fills gaps and never modifies an existing
  row), and that form is step 4 of the routine deploy sequence, so a new challenge reaches a live
  server on the next deploy while an edited title, tier or `is_active` is never rewritten. The
  destructive default is kept on purpose and pinned by `test_default_run_refreshes_edited_rows`;
  the other four seeds followed the same day — see §10. Tests: 5 new in
  `test_hex_bingo.HexSeedModeTests` (**76 in the module**).
- **Not built (recorded, not defects):** no admin registration for the two new tables (the board
  page itself shows counts and the roster); anonymous (no account, no Discord) marking — still **Q1**;
  the Incremental mode — **Q3**.

**Verification (SQLite, conda env):** `manage.py check` clean; `makemigrations --check --dry-run` —
no changes; `test_hex_bingo` **76 tests OK** (was 46); full suite **Ran 1353 tests, OK (skipped=1)**
(was 1323; the 71/1348 I first wrote here were the shared-board run *before* `HexSeedModeTests`
landed, so they are corrected rather than kept). Browser check (server on `127.0.0.1:8000`, signed in as a scratch user): built a
**Standard** board, opened a tile, the drawer read **Mark complete**; marking produced a **count
badge `1`** on the cell, a **Your bingos: Full tier** strip, `CLEARED BY meshcheck`, `+2 REZ ·
Infosec & Mesh Intrusion / Green · Mesh Novice`, and the button flipped to **Unmark**; Unmark
cleared the mark and the badge while the **bingo stayed**. Scratch board deleted; dev server stopped.

**Landed in `51590b8`** (the shared board) **and `4099122`** (the `--create-only` work); both refs
pushed. §10 continues the same thread.

---

## 10. Checkpoint — 2026-12-08c: `--create-only` on all five seeds

The routine deploy may load content again. `seed_ep2_data`, `seed_lifepath_data`,
`seed_meshnet_data` and `seed_narrative_conditions` gained the `--create-only` flag that
`seed_hex_bingo` got earlier the same day, so **all five** are step 4 of the deploy sequence in
`docs/ec2-deployment-guide.md` §3; the destructive forms stay in §3.1 as a deliberate publish.
The user chose the all-five option over leaving the four in §3.1.

- **One shape, four commands.** Absent rows are created and a row that exists is never modified:
  `get_or_create(..., defaults=...)` in place of `update_or_create`, selected per command by a
  local `factory`. Each command's counters now separate the three outcomes (*created* / *kept* /
  *updated*) and `--create-only` prints its own summary, so a log line says which form ran. All
  three `--dry-run` forms report the additive split too.
- **Two flag pairs that have no meaning together are refused**, not silently resolved:
  `seed_lifepath_data --create-only --overwrite-custom` and
  `seed_narrative_conditions --create-only --prune` raise `CommandError`. "Touch nothing that
  exists" and "overwrite / deactivate" are opposites; honouring one of them silently would be a
  surprise either way. (The `--prune` guard is read *before* any write, so the refusal leaves the
  table untouched.)
- **`seed_lifepath_data`'s existing preservation is layered, not replaced.** `is_custom=True`
  rows are still preserved by the plain form, exactly as before; `--create-only` goes further and
  preserves *every* existing row, custom or not. The new test edits an entry **without** setting
  `is_custom` — the case the default mode rewrites — and shows the additive run keeps it.
- **Non-destructive by construction.** `seed_ep2_data` and `seed_meshnet_data` also call
  `ensure_canonical_design_packs()`, which was already `get_or_create`; nothing on the additive
  path writes to a row that exists.
- **What the additive form deliberately does not do:** it never *resurrects* a row either. A
  condition an admin deactivated, or a challenge item switched off with `is_active`, is an
  existing row and stays as it is — the additive run will not switch it back on, and the plain
  form is the way to say "as the seed has it". Same reading for `is_storyteller_only`, tier and
  wording: a deploy fills gaps, it does not correct a deliberate edit.
- **Cost, stated honestly:** five seeds on every deploy is a `get_or_create` per fixture row
  (~3,600 rows in total) — seconds, and the first deploy on a fresh server is where the `INSERT`s
  land.
- **Pins (+10 tests; 1353 → 1363).** Two per command — an edited row survives the additive run,
  and a *deleted* row is restored by it — plus a refusal where an opposite flag exists:
  `test_ep2_data.Ep2EntrySeedTests` +2, `test_meshnet_native.MeshNetNativeSeedTests` +2,
  `test_lifepath.LifepathDatabaseAndSeedTests` +3,
  `test_sheet_condition.ConditionSeedModeTests` +3 (a new class).
- **Bug pass.** Read the new code against its own promises and found two things: the MeshNet
  summary still said "MeshNet seed complete" in additive mode (now "MeshNet seed (create-only)"),
  and its `--dry-run` line read "[dry-run] would 0 created, 840 …" — the pre-existing `would`
  with no verb after it (now "[dry-run] 0 created, 840 … (no rows written)"). Neither string was
  asserted anywhere, which is why the suite was green while they read wrong.

**Verification (SQLite, conda env, 2026-12-08):** `manage.py check` clean;
`makemigrations --check --dry-run` — **No changes detected** (no model changed); neighbourhood run
`test_hex_bingo test_ep2_data test_meshnet_native test_sheet_condition test_lifepath` —
**Ran 165 tests, OK** (hex 76, ep2 30, meshnet 10, sheet_condition 29, lifepath 19); full suite
`manage.py test --parallel 4` — **Ran 1363 tests in 360.770s, OK (skipped=1)**.

Also run live against the shared local SQLite dev DB, which is the closest thing to a deploy:
every additive form reported `0 created` with every row "left untouched"
(`seed_ep2_data` 1042, `seed_meshnet_data` 840, `seed_lifepath_data` 74 tables + 1617 entries,
`seed_narrative_conditions` 14), and both flag-pair refusals were observed as
`CommandError: --create-only and … cannot be combined.`

No browser check applies: no view, template, asset or client behaviour was touched, and nothing
was written to the dev DB (the additive runs insert nothing when nothing is missing).

**Landed in `4099122`** ("A seed that only fills gaps can run on every deploy"), pushed to
`production-readiness` and `main`.

---

## 11. Checkpoint — 2026-12-09: editing a board after it exists, labels that fit (slice 3)

Two things reported wrong with the Mesh App: **a board cannot be edited once it is built**, and
**the text overflows the cell** (with 2.1 — raise the coordinate under the title). Brief and
decisions D11–D13: `docs/mesh-app.md` §10, §11 and §12 (as built).

- **D11 — a Storyteller and named co-Storytellers.** New `HexSteward(session, user)`
  (`unique(session, user)`) and `services/hex_edit_service.py`. `hex_access.is_storyteller` is
  still the one edit predicate and now answers for stewards too; **`is_owner` (the creator) is
  asked separately** by every steward-list action, so a steward cannot promote another — one
  predicate for *may edit*, one for *may name stewards*, no third spelling anywhere. An anonymous
  creator keeps the session grant they already had and nothing more.
- **D12 — deleting is archiving, and it is a timestamp.** `HexSession.archived_at` (not a status
  value: archiving must not erase what the board *was*). The hub stops listing it, the URL still
  renders it, `hex_engine.move_refusal()` freezes moves on an archived **or** complete board —
  one answer to one question, asked by both claim paths. Edits are gated separately by the edit
  service: archived allows exactly one edit, restore; a complete board may still be renamed and
  archived. No cascade, nothing dropped, restore clears the timestamp.
- **The grid can actually be reshaped.** `hex_engine.resize_grid()` (atomic, row-locked) adds or
  drops whole rings; it **re-tiers every ring from the current radius** and refuses a ring that
  carries any owner/claim/marked state (a player's claim lives on its tile), filling new tiles via
  `_pick_challenge` — the same helper creation uses. The cap moved to `MAX_GRID_RADIUS` in the
  engine, imported by the builder and the view. `reshuffle` from the plan was **not** built (Q2
  said "add / remove tiles"); recorded in `mesh-app.md` §12.
- **D13 — a label wraps and shrinks to fit.** `hex_layout.py` gained the whole contract
  (`LABEL_MAX_LINES`, `LABEL_FONT_FRACTION`/`FLOOR`, `LABEL_INSET`, `GLYPH_WIDTH_RATIO`,
  `hex_half_width` → `label_char_budget` → `wrap_to_budgets` → `fit_label_lines`): ≤3 lines, font
  0.26×size → 7px floor, each line budgeted from the chord at that line's height, ellipsis only
  at the floor with one line left. The old `trunc_text` is gone. The template's `truncText` and
  the PNG's hand-rolled wrap became mirrors of it (the PNG one measured each glyph, so its own
  maths was replaced rather than duplicated), and the **coordinate moved up under the tier**
  (`COORD_OFFSET = -0.34`), leaving the middle band to the label. *(Two parts of this contract
  were superseded the next day by **D20** and **D19** — see §13: `LABEL_INSET` and
  `LABEL_TOP_OFFSET` are gone in favour of a 2px measured buffer and a computed first-line
  offset, and the floor rule now uses every line that fits instead of one.)*
- **Three endpoints, all gated in the service:** `api/hex/<code>/update/`
  (rename/status/archive/restore — one action per request so a body can never half-apply),
  `api/hex/<code>/grid/` (add_ring/remove_ring, returns the redraw payload), `api/hex/<code>/stewards/`
  (owner only). `api_hex_tile_update` grew from "`goals_map` + `custom_title` only" to every editable
  field in every mode; `clearance_required` is refused by name — no rule reads it, so an editor for
  it would promise a rule that does not exist.
- **Files:** `models.py` + migration `0028`; `services/{hex_edit_service,hex_engine,hex_access,hex_layout,hex_svg,hex_renderer}.py`;
  `hex_views.py`; `urls.py`; `templates/spacemarches/simulspace_hex.html`; new
  `spacemarches/test_hex_edit.py` and `spacemarches/test_hex_layout.py`.
- **Bug pass.** The interesting find was in the grid: `map_ring_to_difficulty` normalises the ring
  by the board's *current* radius, so a ring-1 tile is tier 2 on an R2 board but tier 1 on R3 —
  growing a board without re-reading the surviving rings would have left a board that reads as two
  different builds in one campaign. Second, the plan's `status = "archived"` would have destroyed
  what the board was (a completed board archived for tidiness must come back completed); that is
  why §12 records `archived_at`. The label ceiling also had to be a *ceiling*, not a quota: an
  eight-character title must stay on one line rather than be padded to three.

**Verification (SQLite, conda env, 2026-12-09):** `manage.py check` clean;
`makemigrations --check --dry-run` — **No changes detected** (migration `0028` already applied);
neighbourhood run `test_hex_layout test_hex_edit test_hex_bingo` — **Ran 133 tests, OK** (20 + 37 +
76); full suite `manage.py test --parallel 4` — **Ran 1419 tests, OK (skipped=1)**.

**Browser check (2026-12-09, local dev server, real login):** a reader built a board through the
public builder (`/spacemarches/meshapp/` → "Build board"), the canvas opened as Storyteller with the
manage panel; **renamed** the board (header updated in place), **added an outer ring** (R1 → R2,
7 → 19 nodes, "Grid is now R2 — 12 node(s) added, 0 removed.", zero console errors), opened a node
and **saved its own title** ("Ghost in the ducting" → the cell redrew as `Ghost / in the / ducting`,
three lines inside the hex), **archived** it (confirm dialog → "This board is archived." banner,
manage panel gone, board still rendered) and **restored** it (panel back, title kept, grid kept).
Every label on the rendered board wrapped to at most three lines with the coordinate above it —
e.g. `Trace & / Counter-Hack / an Intruder`, `Survive a / Pandora Gate`.

**Committed as `98bf669`** ("A board you built must be editable, and a label must fit its hex"),
pushed to `production-readiness` and `main`, together with this checkpoint and the matching
updates to `mesh-app.md`, the main handoff and `docs/README.md`.

## 12. Checkpoint — 2026-12-10: a tile's name, a placement rule, a taller cap (slice 4, `8bbd60d`)

Brief and decisions live in `docs/mesh-app.md` §13 (`D14`–`D18`, `Q7`–`Q12` closed, `Q18`/`Q19`
opened); §13.8 there is the as-built record. This is the dated account of what landed and what went
wrong.

**Files (no migration).** `services/hex_layout.py` — `letter_for`, `clock_offset`, `selector_key`,
`selector_map`, `selector_short`, `selector_char_budget`, `fit_selector`, `SELECTOR_SEP`.
`services/hex_engine.py` — `selector_names`, `placement_order`, `allocate_challenges`, the R5 cap,
`resize_grid`'s re-deal, `_score_candidate` without its tier delta, `_pick_challenge` deleted.
`services/hex_svg.py`, `services/hex_renderer.py` — draw `hex-selector`, never `(q,r)`.
`services/discord_bingo.py` — `_selector_async` for the move message. `hex_views.py` — `selector` in
the tile payload, `radius_choices`, the Unassigned note in the builder message.
`templates/spacemarches/simulspace_hex.html` — `selectorShort`/`selectorCharBudget`/`fitSelector`,
`tileName`, the drawer eyebrow, the grid log. `templates/spacemarches/mesh_app.html` — radius options
from the view. `models.py` — `HexTile.label` says `Unassigned`. Tests: `test_hex_layout` 20 → 32,
`test_hex_bingo` 76 → 93, `test_hex_edit` 37 → 42 (placement and selector pins added, and the
radius expectation rewritten for the new, clearer refusal at the cap).

**Six bugs, in the order they were found.**

1. *A shadowed function.* The new `_score_candidate` was inserted above the old one, so the old
   four-argument version won and every board build raised `TypeError`. Fifteen seconds of test
   output; worth recording because a `grep -c "def _score_candidate"` would have shown it.
2. *The north-east corner sorted last.* Computing the angle with `atan2` gives `-60.00000000000001`
   for a corner tile, so `(% 360)` produced **360** and the tile that should start the count was
   lettered last in its ring. Found by probing the ring order, not by a test — the test that pins
   the order came afterwards.
3. *A tier's items went outward.* `placement_order` corner-picks the outermost ring of whatever set
   it is handed, and the first implementation handed it a band's own positions *and* the annex that
   had stepped down into it. On a five-ring board the four Green items landed on ring 2 and the
   Green band's own seven cells were blank. **Every unit test passed**: each corners-first pin had
   fewer items than positions, so the two sets could not compete. The browser check read the built
   board's JSON (`Green MISSING: 7`, four Green items on `Green-H`…`Green-K`) and showed it; fixed
   by filling `own` first, annex second, and pinned by
   `test_a_bands_own_positions_are_filled_before_the_ones_that_stepped_down`.
4. *A machine value to a reader, in the bot.* `discord_bingo._selector_async` fell back to the raw
   axial pair (`(9,9)`) for a pair that is not a cell on the board, which reads as an address and is
   exactly what D16 forbids. Found by re-reading the slice's own code after the suite was green (the
   path is close to unreachable -- the engine refuses an off-board move first -- which is why no
   test covered it). The helper now returns no name and the caller supplies its own phrase;
   `test_the_bot_names_the_cell_it_moved_on` pins the empty string.
5. *A report that was not the same shape twice.* `resize_grid`'s no-op branch (asking for the
   radius the board already has) returned four of the report's six keys, so a caller reading
   `report["unassigned"]` would have raised `KeyError` on a request that changed nothing. It now
   returns all six, pinned by `test_a_resize_to_the_radius_it_already_has_reports_no_changes`.
6. *A refusal that told the reader to choose something they were not choosing.* With the cap at 5
   the "Add outer ring" button — which the manage panel shows at every radius — handed back the
   engine's "Choose a radius between 1 and 5." Pressing a button is not choosing a radius, so
   `hex_edit_service.edit_grid` now refuses at each end in the reader's own terms ("already at the
   largest grid (R5)" / "already at its smallest grid (R1)"), and the engine's range guard stays
   pinned on its own (`test_the_engine_refuses_a_radius_the_grid_does_not_allow`).

**Decisions worth remembering.** A selector is a *position label*: derived at read time, never
stored, and no claim, roll or bingo references one. The letters group by the tier a tile **carries**
(`target_difficulty`), which is the single value the colour, the name and the tier bingo all read —
a Storyteller's hand re-tier therefore moves all three together, and only the drawer can show a
challenge whose own tier differs (Q18). A resize re-deals: challenges that still belong to their
band stay put, marked/claimed/burned/hand-titled tiles keep their challenge *and* their tier
whatever the bands now say, and the log says how many challenges moved. A band that runs out hands
its leftover positions **one** tier down (D18) — cascading further would have painted the farthest
corner of a board Green.

**Verification (SQLite, conda env, 2026-12-10).** `manage.py check` clean;
`makemigrations --check --dry-run` — **No changes detected**; the three hex modules — **Ran 167 tests, OK**
(32 + 93 + 42); full suite `manage.py test --parallel 4` — **Ran 1454 tests in 352s, OK (skipped=1)**.

**Browser check (local dev server, real login, server stopped and probe boards deleted afterwards):**
built an R5 board from the public builder (radius options 1–5) — 91 tiles, 91 unique selectors, **no
cell drawing a coordinate**, every selector inside its chord (font 7, none ellipsised, no console
errors); the drawer on a blank cell read eyebrow `Green-A` / title `Unassigned`; removed the outer
ring (R5 → R4: "Grid is now R4 — 0 node(s) added, 30 removed. 28 challenge(s) re-dealt. 45
position(s) Unassigned." — the 28 was the counter counting band changes, fixed to count challenges);
grew it back (R4 → R5: "… 4 challenge(s) re-dealt. 75 position(s) Unassigned.") with the inner band's
four items on the same four cells as before, and every challenge's tier still matching its tile.

---

## 13. Checkpoint — 2026-12-10: a line that fills its cell, and the door it was missing (D19/D20, A6)

Two reports from the browser, one change set. The decisions live in `docs/mesh-app.md` §15.4
(D19/D20) and `docs/auth-surface.md` §4 (A1–A6); this is the hex side of what landed.

**D19 — every line before a cut.** `fit_label_lines`' last-resort path used to force
`max_lines = 1` and ellipsise one line of whatever the narrowest chord held. It now wraps across
the bands the cell actually has room for and puts the ellipsis on the **last** line only. To make
that arithmetic rather than a guess, `label_char_budget` returns **0** when a band falls outside the
hexagon (it used to clamp to 1): "no room for a line" and "room for one character" are different
answers, and only the second one should invite a wrap. At R1–R5 all three bands have room, so this
only bites in a cell smaller than one line of text — where drawing the block lower would put a label
on the neighbouring tile.

**D20 — 2px, measured, not a percentage.** `LABEL_INSET = 0.90` and the `0.15 * font` "overshoot"
are gone: a line may use its band's chord less **`LABEL_SIDE_PAD = 2.0`** on each side, at every
size. `LABEL_TOP_OFFSET = -0.10` is replaced by **`label_top_offset(size)`** = `size·COORD_OFFSET +
selectorFont·SELECTOR_DESCENT_RATIO(0.25) + LABEL_TOP_GAP(2.0)` — the first line starts 2px under
the cell's own name — and `LABEL_LINE_RATIO` drops 1.06 → **1.00**. The old rule grew *with the font*
it was meant to be guarding, which is exactly why a small cell ran out of room first.

Mirrored by all three readers: `services/hex_svg.py` (server SVG), `services/hex_renderer.py`
(`_fit_label`, the Discord PNG — measured in pixels, and its floor path now wraps the same way), and
the template's JS (`labelTopOffset`, `labelCharBudget`, the same last-resort tail). The JS mirror is
the one a reader sees: the template's IIFE re-draws the board with `renderBoard(boardData)` at load.

**Files:** `spacemarches/services/hex_layout.py`, `services/hex_svg.py`, `services/hex_renderer.py`,
`templates/spacemarches/simulspace_hex.html` (labels **and** the sign-in link below), plus
`spacemarches/static/spacemarches/spacemarches-theme.css` (`a.sm-btn` next to `button.sm-btn` — the
shared button rule named only `button`, so a link styled as a button was unstyled).

**The canvas door (A6).** `hex_canvas` now hands the template one value, `sign_in_url` =
`/accounts/login/?next=<the board this page is>`, and `claimButtonHtml` returns an `<a>` for it
instead of `<button disabled>Sign in to mark</button>`. The JS never assembles a URL; the pinned
assertion is that the rendered HTML contains exactly `href="<sign_in_url>"`.

**Pins:** `test_hex_layout.py` grew four (`…uses_every_line_before_it_cuts_the_last` ×2 for the SVG
and PNG readings, `test_a_cell_too_small_for_a_word_cuts_only_its_last_line`,
`test_the_buffer_is_two_pixels_of_cell_not_a_percentage`, `test_the_label_starts_two_pixels_under_the_selector_line`,
`test_the_computed_offsets_are_mirrored_as_functions`) and its constants list swapped
`LABEL_INSET`/`LABEL_TOP_OFFSET` for `LABEL_SIDE_PAD`/`LABEL_TOP_GAP`/`SELECTOR_DESCENT_RATIO`;
`test_hex_edit.py` grew `HexCanvasSignInDoorTests` (2). Counts after the change: `test_hex_layout`
**36**, `test_hex_bingo` **93**, `test_hex_edit` **44** — the three hex modules **173 tests OK**
(the 171-run above was before the two door tests).

**Verification:** `manage.py check` clean; `makemigrations --check --dry-run` — **No changes
detected**; full suite `manage.py test --parallel 4` — **Ran 1466 tests in 296.462s, OK
(skipped=1)**. Browser check (method and numbers in `docs/auth-surface.md` §7): on an R5 board the
JS-drawn labels read **Trace & / Counter-Hack / an Intruder** across three lines where the report
showed `Trace & Co…`, a 68-character title took three lines with the ellipsis only on the third, the
label block sat 3.74px below the selector baseline against the formula's `1.75 + 2.0`, and the
anonymous drawer offered one link and no buttons. Scratch board `XY8KOG` left standing as the demo;
`127.0.0.1:8011` left running.

**Not fixed here:** a single unbreakable word longer than a line budget still gets one ellipsised
line (never split, by design), and the three-line ceiling is unchanged.


## 14. Checkpoint — 2026-12-10b: the plan is written down, and a layer has elites in it (D21)

**Two commits, on purpose.** `af6d6f7` is **docs only** — `docs/meshapp-roadmap.md`, which records
A-Wiz's Discord conversation of 2026-12-10 as received (the roadmap: frontier submissions with a
rating window, rep that can go down, a tile that runs on timers, a Scavenger mode that confirms a
bingo entry with a Discord message, difficulty map layers with elite hotspots, and the curation
precept that of two duplicate challenges the rescorable one must be the harder), checks each claim
against the code rather than assuming it, maps the parts `docs/mesh-app.md` §14 already asked about
onto Q13–Q17 to show which way the notes lean, names the parts the data cannot support at all, and
sets the order **S1–S5** with the questions it opens numbered **Q20–Q26** in the same register
(§14.5 of that doc holds the S1 brief). Then the build below, in its own commit.

**The build (D21).** A board's difficulty is now a **layer** — a law over *cells* — instead of only a
ring law. `hex_engine.layer_tiers(cells, *, radius, profile, seed)` is the single entry point and the
only place a tier is decided; `create_hex_session` reads the whole board's tiers from it once before
it builds a tile, `resize_grid` reads the new shape's tiers from it once instead of asking three
times mid-loop, and `map_ring_to_difficulty` keeps its exact old answer for `outward`/`inward`
(pinned cell for cell over R1–R5, which is what makes the refactor safe). The third layer,
`hotspot` / **Hotspot Elites**, plants `max(1, radius // 2)` White pockets in the board's **inner
half**, at least two steps apart, seeded by the session's own code — so the same board always builds
the same way and a resize **re-derives** the layer rather than storing it (no new field, no editor:
hand-placed hotspots are **Q23**). Every other cell is `max(ring_tier, 4 − steps_to_nearest_elite)`:
the boundary falls away from each pocket by a tier per step and no cell is ever easier than the ring
law would have made it.

**Corrected against the brief, and the reason is kept.** §4.4 of the roadmap said the elites would be
drawn from the cells *inside the outer ring*; measured, that put both R5 elites on ring 4, where the
ring law already says White, and the layer moved only 10 of 91 cells — a hotspot board barely
differed from an outward one. The inner half is where the ring law says the ground is easy, which is
what makes a pocket a pocket: 13 of 91 cells at R5 now read harder and the edge is untouched. **A
first draft of this brief then generalised that into "a hotspot board has no Green at all" — the
browser check disproved it**, so the record keeps the law instead of the anecdote: no cell is ever
*easier* than the ring law (Green may shrink and can vanish, never grow), and where the pockets land
decides how much. The board built in the browser at R5 reads **Green 4 / Orange 4 / Red 51 / White
32** against the ring law's 7 / 12 / 42 / 30 — harder in every band, easier in none. Two smaller things the build settled: the choices'
**labels became the short names** (`Outward Frontier` / `Inward Core Breach` / `Hotspot Elites`, with
the old prose moved to `help_text`) because a label that is a paragraph cannot be printed as a name —
the canvas had been guessing between two with `{% if session.ring_profile == 'inward' %}` and a third
would have printed as "Outward", a lie rather than a gap — and the reader-facing word for it is now
**Layer** (builder label, canvas chip, and the refusal "Choose a difficulty layer."). Migration
`0029_hex_ring_profile_layers.py` is an `AlterField` for the choices/`help_text`; no data moves.

**Mistakes made here, kept because they are instructive:** editing `hotspot_coords` in place left the
function reading a `candidates` name that had gone with the replaced text — `manage.py check` cannot
see a `NameError`, and only running the module found it; the first draft of the canvas chip comment
was a two-line `{# … #}` in a template, which prints to the reader (`test_templates` enforces it) and
was fixed before commit; and the placement rule had to be rewritten twice (outer-ring-free ground,
then inner half, then minimum spacing) because the effect was measured rather than assumed — the
first two versions were legal and did almost nothing.

**Verification (SQLite, conda env `DeadletterMail`, 2026-12-10):** `manage.py check` clean;
`makemigrations --check --dry-run` — **No changes detected**; `spacemarches.test_hex_bingo`
**Ran 107 tests, OK** (was 93); `spacemarches.test_hex_edit` + `test_hex_layout` **Ran 80 tests, OK**
(44 + 36, unchanged); `test_hex_edit`, `test_hex_layout`, `test_discord_bot`, `test_templates`
together **Ran 120 tests, OK**; full suite `manage.py test --parallel 4` —
**Ran 1480 tests in 290.732s, OK (skipped=1)** (was 1466 in 296.462s; the module runs above are the
neighbourhood). **Browser check** (in the pane, against a second dev server on `127.0.0.1:8012`
carrying this code, so the user's own `8011` session was untouched — that server predates the pass
and still serves the old builder): the builder's select is labelled **Difficulty layer** and offers
*Hotspot Elites*; choosing it at R5 and pressing Build board landed on `/spacemarches/hex/K4FR7A/`
with **Layer Hotspot Elites** in its meta strip, 91 tiles drawn by the JS, and the cells' own names
histogramming the board as **Green 4 / Orange 4 / Red 51 / White 32** — the ring law's 7 / 12 / 42 /
30, moved up and never down. It also confirmed the two older layers are unchanged in what they *are*,
only in the name the chip prints (`Outward Frontier`, `Inward Core Breach`). Scratch board `K4FR7A`
left standing as the demo. **Note for the reader of this log:** the long-running dev server on
`127.0.0.1:8011` was started before this pass and does not autoreload, so it serves the old builder
until it is restarted (`8012` is the up-to-date one).

## 15. Checkpoint — 2026-12-10g: more lines when the cell still has room (D23)

A second browser report, and the one §13 closed with "the three-line ceiling is unchanged":
*"we should allow line-wrap of more than 3 lines, if there is bottom buffer. Some lines are still
cut off when they don't have to be."* Brief: `docs/mesh-app.md` §18 (D23a–D23c); as-built: §18.6.

**The ceiling became the cell's (D23a).** `LABEL_MAX_LINES = 3` is gone; `label_line_ceiling(size,
font)` returns the largest block whose bands all sit inside the hexagon with room for text — the
same test `label_char_budget` already applies per band, so no new constant and no new magic number.
Measured at the floor font: 91 → **15** bands, 79 → **13**, 57 → **9**, 26 → **4**, 14 → **1**. The
walk is bounded by `(inner − top) / line_h` and stops at the first failure (budgets are monotone in
depth).

**Fewest lines first (D23b).** Each font now tries `allowed` **ascending** instead of 3 → 1, so a
label is laid out against the widest budget that can hold it rather than the three-line levelled
one. `"Mesh Node"` at size 26 now takes one line where the old order split it into two; the 69-character
`LONG` at 91/79/57 comes back as **five lines with no ellipsis**, at font 14/12/8 (the old order cut
it at three and walked the font down to 7).

**The cut takes the widest block (D23c).** The floor path's `allowed` is `argmax n × budget(n)` over
the cell's bands, because a levelled budget shrinks as the block descends: at size 57 / floor font
the capacities peak at **n = 6** (`{1: 21, 2: 42, 3: 63, 4: 84, 5: 105, 6: 120, 7: 98, 8: 72, 9: 27}`)
— "use every line there is" without this would have chosen nine lines that carry less text than six.

**Mirrors:** `services/hex_layout.py`, `services/hex_renderer.py` (`_fit_label` — its own
`block_width` already agrees with `label_char_budget > 0`, so one ceiling serves both), the
template's `labelLineCeiling` (same formula, same order), and `services/hex_svg.py` (comment only:
it calls `fit_label_lines` and took the change without touching its own code).

**Pins:** `test_hex_layout.py` **36 → 40**. Two tests were rewritten because their *expectations*
were the old bug: `…uses_every_line_before_it_cuts_the_last` became
`test_a_title_that_used_to_be_cut_now_uses_the_room_the_cell_has` (no `…` at any real size, more
than three lines, text reassembles exactly) plus
`test_where_the_cell_really_cannot_hold_it_the_cut_lands_on_the_last_line` (size 26: the argmax
block recomputed in the test, ellipsis last only, every band inside the cell); the PNG's equivalent
gained `test_the_png_draws_the_whole_title_when_the_cell_has_room`. New:
`test_the_line_ceiling_is_the_cell_s_answer_not_a_constant` and
`JavaScriptMirrorTests::test_the_line_ceiling_is_mirrored_as_a_function_not_a_constant` (the
template must *compute* it and must not still carry a `var LABEL_MAX_LINES`). One tolerance was
widened 0.05 → 0.055: the SVG rounds `line_y` to 0.1px, so the drawn first line can sit exactly
half a unit from the formula plus float noise — the previous font rounded the other way.

**Verification:** `manage.py check` clean; `makemigrations --check --dry-run` — **No changes
detected**; `test_hex_layout` + `test_hex_edit` + `test_hex_bingo` + `test_templates` — **195 tests
OK**; full suite `manage.py test --parallel 4` — **1484 tests, OK (skipped=1)**.

**Browser check** (second server `127.0.0.1:8012`, anonymous, scratch board `XY8KOG`): 91 tiles,
**126 label lines**, longest block **4 lines** — `White-F` reads `Execute an / Omega / Containment /
Protocol` whole and `Red-W` reads `Purge a / Basilisk / / Memetic / Vector`, where the old cap cut
both; the two ellipsises left are honest (a 69-character title cut on line 4 of 4, and a cell whose
widest block carries two lines). Re-measured in-page with the JS's own geometry: **126/126 lines fit
their band's chord, worst overhang 0.000px**, i.e. no line is drawn on a neighbouring cell. A
screenshot was captured but the model here cannot view images; the numeric checks are the evidence.

**Not fixed here:** a single unbreakable word longer than a line budget still gets one ellipsised
line (never split, by design), and the deepest blocks are *available* rather than *recommended* —
a title that needs bands 6 and 7 at the floor font now uses them instead of being cut, which is
what was asked for, but the block is drawn down to the cell's tip where the chords are narrow. If
that reads as a thin column in practice, the next knob is a `LABEL_BOTTOM_MARGIN`, deliberately not
added here.

## 16. Checkpoint — 2026-12-10h: what a cell shows when it holds nothing (D22a)

The last of the four forks the user answered on 2026-12-10f (F1–F4, `docs/mesh-app.md` §17.7) is
built. Brief: §17; settled decision: §17.8 (**D22a**); as-built: §17.9.

**One derivation, one predicate, three renderers.** `hex_engine.display_bands(tiles, *,
include_locked=False)` is the only place a *drawn* band is decided — a cell with content draws the
band it was born with, one without draws the highest band among its six content-bearing neighbours
(F3/F4: one hop, no cap), grey (`UNCHARTED_BAND = 0`) when none is. `selector_names` letters by it,
so the name follows the paint (F1) and the prefix, letter and badge always come from one band.
`HexTile.is_empty` is the only spelling of "this cell holds nothing"; the fog switch lives *inside*
`display_bands`, so the SVG, the PNG and the canvas payload cannot apply fog to a name and a colour
differently. A fogged cell keeps the reading it had before D22 (own band, dim, LOCKED, no checker).

**The grey band rides in the same tables.** `TIER_NAMES[0] = "Uncharted"`,
`TIER_COLORS[0] = "#9AA5B1"`; a grey cell draws **no badge** (nothing to name) and is named
`Uncharted-C` instead. The checkered edge is `CHECKER_DASH = (4, 4)` — one pair, drawn as
`stroke-dasharray` by the SVG, as its own dash run by Pillow, and as `CHECKER_DASH.join(" ")` by the
template. Burned and contested keep their own edges; a claimed-but-empty cell stays checkered.

**`CONTENT_BANDS = (1, 2, 3, 4)`** is now the single answer to "which bands may a challenge be":
`hex_engine.TIERS`, `hex_edit_service`'s refusal, `_challenge_groups` and the builder's
item-difficulty options all read it. **The mistake this pass made:** the first draft left
`_add_challenge` on `difficulty not in TIER_NAMES`, so once 0 joined that table a blank tier was
accepted and a grey challenge was created — `test_add_challenge_needs_a_tier` caught it before the
commit, and `test_band_zero_is_refused_like_any_other_impossible_tier` now pins the edit door too.

**Pins.** `test_hex_bingo.py` **107 → 120** (a new `DisplayBandTests`: the highest neighbour wins,
one hop only, grey where nothing filled touches, the name is lettered by the drawn band, the
derivation writes nothing under `assertNumQueries(0)`, the SVG checkers the empty cells and badges
the neighbours, burned/contested keep their edges, a marked empty cell stays checkered, the PNG
paints the same grey the SVG strokes, the payload carries `display_tier`/`empty` beside an untouched
`target_difficulty`, fog keeps its own badge, the hub offers four bands and no "Uncharted", and a
challenge cannot be given band 0). `test_hex_layout.py` **40 → 41**
(`JavaScriptMirrorTests::test_the_grey_band_and_the_checker_dash_are_mirrored`, plus
`UNCHARTED_BAND` in the constant table). `test_hex_edit.py` **44 → 45**. Four tests were rewritten
because their expectations *were* the old rule: `White-B`/`White-A`/`White-C` are now
`Uncharted-B`/`Uncharted-C` on a board nobody has placed anything on, and the SVG badge test now
places a Green and a White objective so both names exist to be found.

**Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — **No changes
detected**; neighbourhood (`test_hex_layout` + `test_hex_bingo` + `test_hex_edit` + `test_templates`)
— **210 tests OK** (195 → 210); full suite `manage.py test --parallel 4` — **1499 tests, OK
(skipped=1)** (1484 → 1499).

**Browser check** (second server `127.0.0.1:8012`, restarted — `--noreload` had been serving the
pre-pass template *and* code, so the first probe read the old page and every attribute came back
missing; the probe board `3WFYUI` is R2/standard, stripped to one filled cell). Server SVG and the
client's own JS render agreed cell for cell: tiers **4×6 / 2×1 / 0×12**, **16** checkered cells,
**1** contested `7 5`, **7** badges, **0** badges on grey; one filled cell (`White-A`), six
neighbours drawing 4 though born 1–2 and named `White-*`, one locked `Orange-A` (own band, no
checker), twelve `Uncharted-A…L`. The drawer on a grey cell: `Uncharted-C` / `Unassigned` /
`Tier Uncharted` / "No objective recorded for this node." — and the hub page contains no
"Uncharted" at all.

**Found, not fixed:** `tier_name(None)` prints `TNone` in two payloads (a tile with no
`target_difficulty`; `hex_engine`'s progress row). No surface renders either today.

**A consequence worth knowing:** an empty cell's band — and therefore its letter group — follows the
paint, so **placing or clearing a neighbour's objective can re-letter a band**. The letters are
sorted within each group (`selector_map`), so every surface letters a board identically; the
coordinates in the data never move. That trade is the user's F1 answer ("least problematic for
consistent user checking off (via command)"), taken knowingly.

**The user's 8011 needs a restart to show this**: that server runs `--noreload` and is serving the
pre-pass code, exactly as §15 warned. `8012` is the second origin, anonymous, restarted for this
check.

## 17. Checkpoint — 2026-12-09i: a resize adds a ring and moves nothing (D24)

**Reported.** *"Adding an additional row changed the placement of all the existing locations — and then
removing it led to the same board as previously - but things were changed in location. I think in
reality, what we want is for the new row to add onto the board outside, not altering the existing set
(as people are making bingo's off that!!!) and create new 'unassigned' tiles that use the
difficulty-type."*

**Reproduced, measured, before the fix.** A scratch radius-2 board (19 tiles, 15 with a challenge),
through the same call the button makes: grow 2 → 3 → `added 18, removed 0, retiered 10, reallocated 6,
unassigned 22`, with **8 of the 19 surviving cells re-banded** and **6 challenges moved**; shrink 3 → 2
→ shape and bands back, but **7 of 19 challenges never returned**.

**Cause.** `resize_grid` re-read the whole layer for the new shape (`layer_tiers(… radius=new_radius …)`)
and re-dealt through `allocate_challenges(..., frozen_coords=…, keep_item_coords=…)`. It did that
because the ring law normalises the ring by the radius (`normalized = ring / radius`), so a cell's band
is a function of how big the board is *now* — and because a cell's name follows its challenge
(D14/Q8). The three tests describing resizing asserted the re-deal, so the suite was faithfully
pinning the wrong promise.

**Fixed (D24).** `resize_grid` is now additive: survivors keep band, challenge, owner, state and text;
the added ring takes its band from `layer_tiers` for the new shape and arrives **unassigned** (the state
S2's charting pass writes into); a hotspot pocket is never re-drawn on old ground; `retiered` and
`reallocated` remain in the report as always-0. `allocate_challenges` lost `frozen_coords` /
`keep_item_coords` and their machinery — only the old resize used them, so the first implementation was
deleted rather than left beside a second. The canvas message now ends *"Existing nodes were not touched."*

**Verification.** `manage.py check` — no issues. `makemigrations --check --dry-run` — No changes
detected. `test_hex_edit` + `test_hex_bingo` — **167 tests OK** (`test_hex_edit` 45 → 47). Those two with
`test_hex_layout` + `test_meshnet_native` — **218 tests OK**. Full suite `manage.py test --parallel 4` —
**Ran 1550 tests in 347.529s, OK (skipped=1)** (1548 → 1550).

**Browser check** (`127.0.0.1:8012`, restarted onto this code; scratch board `95LT28`, R2, `csvdemo`,
deleted afterwards). **Add outer ring** → log *"Grid is now R3 — 18 node(s) added, 0 removed. Existing
nodes were not touched. 22 position(s) Unassigned."*, note `R3 · 37 nodes`, 37 nodes in the DOM; against
a snapshot taken before the click, **0 of 19** surviving cells had a changed band, challenge or state and
all 18 added tiles were unassigned at band 4. **Remove outer ring** → *"Grid is now R2 — 0 node(s) added,
18 removed…"*, 19 nodes, board **identical to the pre-grow snapshot cell for cell (0 differ)**. The
removal asks first — *"Remove the outer ring of nodes? The server refuses if any of them carry a mark."*

**Not recoverable automatically.** A board resized before this change was re-dealt when it was
resized, and no history of the earlier arrangement exists — only which item a tile holds now. The
shape returns by removing the ring; the contents go back by hand, from whatever was published.

**Mistake kept.** The removal was driven twice badly: first through the page's `confirm()`, then with a
**synchronous busy-wait inside the page** — which starves the event loop the fetch callback needs, so the
log never updated and the evaluate timed out. Both clicks had in fact succeeded; a page-side wait must
yield (`setInterval` + promise). Reading "nothing changed" as an app failure would have been wrong.

## 18. Checkpoint — 2026-12-09j: the difficulty follows the challenge, not the ring (D25)

**Reported.** *"The outer ring is defaulting fully to white, instead of using our adaptive difficulty
first."* Asked which way the ladder should adapt when a ring is added, with contents staying put, the
user answered: *"The previous tiles stay their difficulty, the new tiles get added as 'undefined' -
and extrapolate difficulty based on the neighbor tiering (matching the highest populated difficulty,
decreasing in band farther from a filled challenge)."*

**Why it was White.** Two rules met. `map_ring_to_difficulty` normalises the ring by the radius, so
the outermost ring is band 4 at every radius; D24a (the day before) stamped that band on the ring a
resize added; and the display rule then inherited White one hop out from an old edge that is full of
White challenges. Stored White *and* drawn White — a board grown R2 → R3 read `1,2,4,4`: two White
rings and no Red ring at all.

**Fixed (D25).** An added cell stores `UNCHARTED_BAND` (0) — undefined — and `display_bands` derives a
**gradient**: a challenge of band *b* reaches exactly *b* steps, one band lower per step, never below
Green; grey is reserved for ground no band reaches. `resize_grid` no longer reads `layer_tiers` at
all, so it cannot plant a hotspot pocket on old ground either. The node editor's Tier select reports
"Uncharted (no band yet)" and sends no tier when it is left alone, instead of silently stamping its
first option on a node somebody merely retitled.

**The floor was found by a test.** A plain decrement makes the ground beside a *Green* challenge read
grey — "nothing here" about a cell with an easy challenge touching it. The failure came from
`test_hex_layout.test_the_selector_sits_under_the_tier_name_above_the_label`, a *layout* test whose
probe board holds one Green at its centre, not from anything written for the gradient.

**Verification.** `manage.py check` no issues; `makemigrations --check --dry-run` No changes detected;
`test_hex_edit` **49** + `test_hex_bingo` **121** + `test_hex_layout` **41** = **211 tests OK**; full
suite `manage.py test --parallel 4` — **Ran 1553 tests in 371.179s, OK (skipped=1)**.

**Browser check** (`127.0.0.1:8012`, scratch board `J02FIQ`, R2 with 15 of 19 cells filled, deleted
afterwards): **Add outer ring** → *"Grid is now R3 — 18 node(s) added, 0 removed. Existing nodes were
not touched. 22 position(s) Unassigned."*, and the bands the canvas drew went `{G 3, O 5, R 7, W 4}` →
`{G 3, O 11, R 19, W 4}` — **White unchanged at 4**, the whole change landing on Orange and Red. In
the database: all 18 added cells stored band 0 with no challenge; the 19 survivors' stored histogram
was the pre-grow one exactly (`{1: 3, 2: 4, 3: 4, 4: 8}`, with the same 15 challenges); and the added
ring drew only bands 2 and 3, never 4.

**Mistake kept.** The as-built section in `docs/mesh-app.md` §20.5 first carried a full-suite *time*
written before the suite ran — the count happened to come out right and the time did not. Corrected
against the run and left annotated: a figure nobody has seen yet is not a measurement.

## 19. Checkpoint — 2026-12-10i: the difficulty grid, as one pipeline (D27)

**About the date.** The clock crossed midnight while this was written: the grid was built on the
9th, the curation surface and these records on the 10th. The batch is therefore labelled
`2026-12-10i` — the next letter after §16's `2026-12-10h` in this file — rather than reusing the
evening's `2026-12-09b`, which belongs to the EP2 CSV pass and is cited as such in
`spacemarches-meshnet-handoff.md` and `spacemarches/fixtures/ATTRIBUTION.md`.

**Landed as `5714832`** (*The grid, and something to place on it*), which carries §19, §20, their tests
and their documentation in one change set — so if `HEAD` is that commit and the working tree is clean,
nothing from this pass is missing.

**What the user reported.** An inward (Core Breach) board gave *"only 1 white tile in the center, and a
ton of green unassigned"* — and the measurement agreed: at R4 inward the ring law is the outward ladder
reversed ring-for-ring, so the two easiest bands land on the two biggest rings, **1 White / 6 Red / 12
Orange / 42 Green** where outward R4 is 7/12/18/24. It is also a *win-condition* defect, because a tier
bingo demands every cell of the band: 42 claims for Green against 1 for White.

**What shipped.** `hex_engine` now has a `GridSpec` (period, basis, phase, lean, lean_rings, mix,
guarantee, salt) and **one pipeline**, `generate_bands(cells, *, profile, integrity, spec=None,
seed="")`, which `layer_tiers` routes both ring profiles through. A generation mode *is* a `GridSpec`
(`GENERATION_MODES`); a randomised mode is a spec with a non-empty `salt`; `resolve_mode` falls back to
the shipped spec so an unknown mode name can never fail to build a board. `starting_integrity` 1–9 is
the dial (low = harder), read **once at creation**; a resize still reads the layer never (D25); hotspot
is unchanged — `max(map_ring_to_difficulty, the hotspot law)` — which keeps both the old function and
its R1–R5 table pin alive (D27f, with whether hotspot should sit on the grid's base left as **Q23**).

**The spec is not the brief's spec, and the reason is a measurement.** The brief's period-8 basis-(1,2)
lattice takes only **eight** distinct values, and a dial moves a band boundary across those values — so
integrity **4, 5 and 6 produced the same R4 board**. Tried and rejected nothing else: period **9** with
basis **(1, 3)** gives 33 distinct values at R4 and **9/9 distinct boards** across R2–R5. The brief's
lattice is kept as the `brief` mode so §22.5's maps stay reproducible, and it **is not what a board is
built with**. `docs/mesh-app.md` §22.5 and §22.6 are annotated in place beside their corrections,
because both said "period 8" and one said "all nine levels produce a distinct board" — true of the mix
table, false of the lattice they were measured against.

**D27e, the user's answer:** an unfilled cell **keeps its band and its label**. Their words: do not
shrink bingos to the dev library's thin supply, because production carries far more user-submitted
content than this checkout. Nothing in the code changed for that answer — it decides the behaviour that
was already there, which is why it is written down.

**Verification.** `manage.py check` no issues; `makemigrations --check --dry-run` No changes detected;
`test_hex_bingo` **129** + `test_hex_layout` **41** + `test_hex_edit` **81**; full suite
`manage.py test --parallel 4` — **Ran 1593 tests in 330.453s, OK (skipped=1)**.

**Browser check** (`127.0.0.1:8012`): fresh **R4 inward** board `C3RU7P` and its outward twin `L101DD`
in the shared dev DB. Inward, integrity 3 → **19 White / 19 Red / 13 Orange / 10 Green** of 61 cells,
centre **`White-A`**; outward, same size and dial → 17 / 15 / 21 / 8, centre **Green**. The page's own
embedded payload agreed with the server (61 cells, centre band 4, `empty: false`), so the canvas is
drawing the bands the server decided.

**Mistake kept.** The first attempt at the as-built record claimed a browser check on a fresh R4 inward
board before one had been run — the numbers in that sentence were the *server-side* ones, and the page
had not been opened. Corrected by actually building and opening the two boards above; the screenshot is
two tiles of a 716x1674 page.

## 20. Checkpoint — 2026-12-10i: curating a board's content after it exists (D26)

*(Same batch as §19 — see its note on the date; this half was built, tested and checked in the
browser on the 10th.)*

**What the user reported.** *"It seems like after a board is created, there is no way to adjust the tiles
using the database ones and/or add more to the database."* Both halves were built in one pass, on their
instruction.

**Two powers, and they are not the same power.** Placing/changing/clearing a node's challenge is the
**board's Storyteller's** (`hex_access.can_curate_board`); editing or retiring the **library item** is
**its author's or staff's** (`hex_access.can_edit_challenge`, D26c, the user's answer). The board is
never consulted for the second: an item's author holds it on every board, and a Storyteller does not own
the item they placed. Pinned by `test_a_storyteller_of_the_board_does_not_own_the_item_on_it`.

**The surface.** `GET|POST /spacemarches/api/hex/<code>/library/` and `/curate/`; a **Curate this node**
section appended to the existing node drawer, opening its picker on the node's own band, with the edit
form shown only when the payload says `can_edit`. The listing is bounded (`LIBRARY_PAGE = 40`) and says
when it stopped.

**What placing and clearing do.** Placing sets `challenge_item` **and** `target_difficulty =
item.difficulty` in one transaction, so the cell's name, its paint and a tier bingo keep saying one
thing (D14/Q8). Clearing sets the band to `UNCHARTED_BAND` (0), so the cell reads the gradient around it
again instead of claiming a difficulty nothing on it supports.

**Retiring is a flag, not a delete** (D26c): `is_active = False` writes **nothing to any tile**, and a
board that carries the item keeps reading exactly as it did. The library listing is active-only and
never widens for a caller; a retired item is met again on the board still carrying it, where its author
or staff is offered **Restore**. REZ is editable and bounded to the product's own ladder —
`MAX_REZ`/`MIN_REZ` are read off `CONTENT_BANDS` (1–4, the model's own help text, and what the
seeder writes) rather than invented for the form.

**A tier edit re-bands every tile holding the item, on every board**, in one statement inside the
caller's transaction, reporting `moved` — **recorded as a stopgap** (the user's answer), because where a
tile's band is *meant* to be decided is the reputation/activation and tile-discovery model (S2/S5,
Q15/Q16). `retier_tiles_holding`'s docstring says why it is not a loop of `update_tile` calls.

**A real defect the bug pass found.** `_session_queryset` prefetches `tiles`, so `session.tiles.all()`
in `api_hex_tile_update` returned the board **as it was before the write** — the response's
`display_tier` and `selector` were the cell's *previous* band and name. Found while writing the
curation answer on the same pattern; both now read the node out of the board payload
(`_tile_from_board`). Pinned by `test_the_answers_node_carries_the_band_the_cell_is_drawn_in`, which
asserts the single node **equals** its row in the board payload rather than matching a number.

**Verification.** `manage.py check` no issues; `makemigrations --check --dry-run` No changes detected;
`test_hex_edit` **81** (32 of them in `HexContentCurationTests`); full suite
`manage.py test --parallel 4` — **Ran 1593 tests in 380.283s, OK (skipped=1)**, re-run after the
`yours` fix below (the same count, which is the thing that has to hold), and then a third time on the
tree as committed — after the REZ bound changed from the invented 0–9 to the ladder read off
`CONTENT_BANDS`, which moved the curation fixture's challenge from REZ 5 to 2:
**Ran 1593 tests in 343.268s, OK (skipped=1)** (`test_hex_edit` **81**, `test_hex_bingo` **129**,
`test_hex_layout` **41**; `check` no issues; `makemigrations --check --dry-run` No changes detected).

**Browser check** (`127.0.0.1:8012`, dev board `3RP2M6`, R2 inward, integrity 4, signed in as a staff
scratch user): the drawer showed **Curate this node** with the held challenge and the edit form;
filtering the picker to **Green** and pressing **Place** moved the centre cell `White-A` to `Green-A`
(*"Challenge placed."*) — band, paint and name together; **Save challenge** with the tier at Red answered
*"Challenge saved. 5 node(s) re-banded."* and the cell became `Red-A`; **Retire** confirmed in a dialog,
logged *"Challenge retired."*, left the cell reading exactly as before and offered **Restore**
(*"Challenge restored to the library."*); and **Clear node** left the cell unassigned —
`data-empty="1"`, a `polygon` with `stroke-dasharray: 4px, 4px`, the band inherited from its White
neighbour, and the drawer reading "No objective recorded for this node." The seeded item's tier was put
back to 1 afterwards, so the shared dev library is as it was found.

**Mistake kept, and it is the instructive one.** The picker marked a library row `· yours` from
`can_edit` — and `can_edit` is true for **staff**, so a staff reader was told sixteen challenges they
had never written were theirs. Every test passed, because a test's fixture author *is* the caller.
Opening the page is what showed it, which is the whole argument for the browser check. Split into
`can_edit_challenge` (may I change it) and `is_challenge_author` (did I write it), both in the payload,
and re-checked live. **Two smaller ones:** the retire and restore refusals were not parallel ("already
retired" / "is active"), and a test asserting the drawer's door looked for `var CAN_EDIT = true` when
the template *derives* `CAN_EDIT` from two flags rather than printing it — reading the template once
would have avoided the second. **A third, found by reading the code back against its own promises:**
the first bound on REZ was `MAX_REZ = 9`, justified as "the product's single digit (D2)" — a bound
invented for a form when the product already states one. `seed_hex_bingo` writes `rez_value =
difficulty`, the model's help text says 1–4 and `hex_engine` floors anything under 1 at 1, so
`MIN_REZ`/`MAX_REZ` are now read off `CONTENT_BANDS`; the test fixture's challenge (tier 3, REZ 5) was
off-ladder too and is now tier 3 / REZ 2, which also lets a test prove rewriting the score leaves the
tier alone.

**One more thing the browser check taught, and it is about the harness rather than the feature.** After
a write the picker list still showed the row as it had been a moment before (a renamed challenge kept
its old name in the list), so `postCurate` now re-reads the library on success. Chasing that cost half
an hour because the edit appeared to do nothing: this Django installs `cached.Loader` in the default
chain **even with `DEBUG=True`** (`engines["django"].engine.template_loaders` →
`[django.template.loaders.cached.Loader]`, `engine.debug` still `True`), so a **template-only edit needs
a server restart** like any Python edit. The first probe used to test that was itself wrong — an HTML
comment placed outside `{% block %}` in an `{% extends %}` template is silently discarded, so "the
probe is missing" proved nothing until it moved into a block. Both are now in `AGENTS.md` →
*Harness operations & speedups*.

## 21. Checkpoint — 2026-12-10j: the rail a player writes on (D28–D31)

*(Landed as `eed4b1f` on `production-readiness`.)*

**The ask, in the user's words.** *"1 + 2 seem like the implementation, with 1 being a selection and
2 being another option"* — a player **charts** an unassigned node (selecting from the library **or**
writing the challenge fresh), with a **reason** for the tier they claim; and a player who has
**marked** a node **documents** it, with the evidence rendered *"like an archive of discord
messages"*. Briefed first in `docs/mesh-app.md` §23 (D28–D32, Q31–Q34); this is what was built.

**One model, and a constraint that deliberately lets a refusal go free.** `HexTileSubmission`
(`kind` chart|evidence, `state` proposed|accepted|rejected, FKs to session/tile/participant, the
reason, the chart fields, the evidence fields, `resolved_by`/`resolved_at`/`resolution_reason`) and
`HexSubmissionRating` (`tier`, `note`, one row per participant per submission), created by
migration `0030_hex_submission_rail`. The first draft's `unique_together` was **replaced** by a
partial `UniqueConstraint` — `hex_one_live_submission_per_kind` on (tile, participant, kind) with
`condition=~Q(state="rejected")` — because **a refusal must not take the node from the person**: a
rejected row sits outside the key, so their retry is refused as *itself* ("You already have an open
catalogue proposal for this node.") rather than by the row that refused them.

**The service is the only writer, and acceptance delegates.** `services/hex_submission_service.py`
holds every write: `submit_chart`, `submit_evidence`, `rate_submission`, `resolve_submission`,
`withdraw_submission`, plus `parse_message_link`/`sanitize_capture`/`capture_from_message` for the
evidence lane. **It never writes a tile itself** — accepting a *selection* chart calls
`hex_edit_service.place_tile_challenge` and a *written* chart calls `hex_edit_service.update_tile`,
so D29's answer ("both") adds no third write path and every rule those writers already enforce
(tri-state, band 1–4, the archive) still applies. Evidence never touches a tile at all: it records,
and the reader derives.

**Doors and permissions.** `GET|POST /spacemarches/api/hex/<code>/submissions/`
(`hex_views.api_hex_submissions`) with `SUBMISSION_PAGE = 40` reading one row past the page, so
*truncated* is a fact about the data; reading is public like the library and the board it sits on,
and the writes are asked for in `hex_access`: `can_submit` (any signed-in reader — D28) and
`can_resolve_submission` (the board's Storyteller — D30). Submitting **joins the board** through
`hex_service.get_or_join_participant`, now the one spelling of "join a board" (the view's old
`_get_or_join_participant` delegates to it), so a charter is in the Players count and never a face
outside the roster.

**Three decisions the brief left open, taken in code and written back into `mesh-app.md` §23.8:**

- **Evidence is accepted as it is written** — a Storyteller may **only reject** it ("Evidence is
  confirmed as it is submitted — a Storyteller may only reject it."). A mark and its own words are
  not a proposal for someone else to sign off; the rail's judgement belongs to charts.
- **A link alone is refused**: the capture text is required ("Paste what the message said — a link
  alone dies with the message."), because the web process holds no Discord credentials. `captured_from`
  is `pasted` today and `bot` is reserved for a capture command that was **not** wired into
  `run_discord_bot.py` in this pass.
- **`documented` is a derivation**: `documented_nodes` = the viewer's marks ∩ accepted evidence rows
  on them, so retracting a mark or rejecting the evidence stops the node reading as documented with
  no claim row edited either way. The drawer's *Evidence · documented* chip reads it; nothing stores
  it on the tile.

**The bug pass — six mistakes, kept because they are instructive.** (1) The attachment probe did
`bool.startswith` (`getattr` returning a bool) and raised `AttributeError` on a real attachment —
now `str(...)`-wrapped. (2) The "already submitted" check did not exclude rejected rows, so a retry
hit the new constraint as a **500** instead of being refused as itself. (3) `resolve_submission`
tested `is_open` before `is_evidence`, leaving the evidence branch unreachable; the order is now
evidence-first. (4) `_int_or_none(True)` turned `true` into **tier 1** — bools are refused. (5) A
multi-line `{# ... #}` in the new rail markup **printed to the reader** (`test_templates` caught it;
`{% comment %}` fixed it), and the drawer read `tile.is_empty` where the payload spells it `empty`.
(6) The drawer's fixed-height foot hid both forms behind the curator's list until the order changed:
claim → ST toggles → tile editor → **chart form → document form → node submissions** → curate.
One finding that is not a defect but shaped the code: **`hex_engine.selector_names` is
viewer-relative** — with fog on, `L101DD (-1,0)` is *Orange-B* to a Storyteller and *Orange-C* to a
player (56 cells name differently on that board), so the rail computes selectors **once per page**
with `include_locked=can_resolve_submission` and never per card.

**Verification.** `manage.py check` — *System check identified no issues (0 silenced)*;
`makemigrations --check --dry-run` — *No changes detected*; `test_hex_submission` — **61 tests,
OK**; full suite `manage.py test --parallel 4` — ***Ran 1654 tests in 420.463s — OK (skipped=1)***
(was 1593).

**Browser check (dev `127.0.0.1:8012`, boards `3RP2M6` and `L101DD`, server restarted after every
template edit).** As `curatedemo` (staff): a **selection** chart on `3RP2M6 (0,0)` → *Accepted — the
node now says what it proposed.* and the cell changed from *Unassigned* to its title on the canvas
without a reload; a **written** chart on a revealed `L101DD` node; a refusal with a reason →
*"Refused — nothing was written to the node."*, the card reading `CHART A NODE · REJECTED` with
*Ruled by curatedemo · … — The mast down is a different node in the fiction* while the tile stayed
`empty=1`; and an acceptance → `empty=0`, rail header *0 open*. As `railplayer` (non-staff, a fresh
account): no Storyteller badge, no curator panel, no accept/reject buttons, the chart form present on
an empty node and the **document form absent until they marked the node themselves**, 8 rating
buttons across the two cards — **none on their own card** — a rating recording as *Ratings · Green 1
· you: Green* under *"Rating recorded — it advises the Storyteller, it does not decide."*, and the
evidence card rendering *DOCUMENT A MARK · ACCEPTED · by railplayer · mira · PASTED BY THE PLAYER ·
OPEN IN DISCORD · Confirmed by the player*. The board payload's `documented_nodes` came back
`[[-1, 0]]` and the drawer showed *Evidence · documented* after it.

**Left open:** Q31 (what an advisory rating does), Q32 (what bounds submissions — only the unique
key ships), Q33 (D32, the frontier mode — recorded, not built), Q34 (image attachments — the link
ships, no media pipeline), the bot-side capture, and S2's window/lock/rep.

## 22. Checkpoint — 2026-12-10l: the gradient starts one ring further out (D33)

**The report, and the order it set.** Three parts briefed together in `docs/mesh-app.md` §24
(D33–D36): the display gradient steps down one ring too close (D33); generation should be a
*gradient from placed hard spots*, with the three seed patterns offered as **selectable
algorithms** and a **shareable seed** so one link reproduces the board for everyone (D34/D35); and
the submission rail reused as a door for user-submitted dossier/compendium entries, official content
curated first and homebrew after (D36). The user set the order: **difficulty first (D33 →
D34/D35), then the rail (D36)**. This checkpoint is D33 alone; D34–D36 have their answers recorded
in §24.3 and are not built yet.

**What changed: the decrement in `hex_engine.display_bands`.** The walk carries `taken` on each
frontier cell — the counter that cell holds — and lit the cell one hop further along with
`source - (taken + 1)`, charging every reading one band more than the ring it was on: the first hop
out of a White (the ground a player is standing on) read Red, which is exactly what the user
reported (*"Rather than having the tiles next to a white, asking for a white submission - it now
seems to prompt for a red ... Step down should be one further away."*). `reading = max(1, source -
taken)` charges the ring the cell is actually on: a cell beside White is **White ground**, Red
begins two hops out, and a band still reaches its own number of rings — White lights `4, 3, 2, 1`
over four rings, Green only the six cells touching it. The floor, the reach bound
(`GRADIENT_MAX_REACH`) and the fog switch are untouched. D33 was chosen by the user over the
alternative that stretches the reach to five rings.

**Six expectations had pinned the off-by-one, and were re-tuned** — `DisplayBandTests`'
strongest-beside-it case (3/3/3 → **4/4/4**), its fog badge (`data-tier` 3 → **4**), its fade walk
(`(4, 3, 2, 1, UNCHARTED_BAND)` — reach and floor unchanged, the values one ring outward), its
payload `display_tier` (3 → 4), and its SVG band draw; plus `test_hex_edit`'s
`test_new_ground_reads_the_difficulty_of_what_is_placed_near_it` (4/4/3/2 → **4/4/4/3**). This is
the hazard of a test that pins a *reading*: the suite proves the code does what it was written to
do, and here it had been written to do the mistake.

**Browser check** (`L101DD`, R4 outward, server restarted on purpose because the change is Python
under `--noreload`): the empty-cell tier histogram moved `1:7, 2:25, 3:12` → **`2:7, 3:25, 4:12`**;
the node drawer on `(-1,1)`, touching `White-D`, reads **Tier | White** (it read Red); the chart
form's claimed-tier select opens on **`4:White`**. The first reading showed Red still — an older
process was serving the page, which `check` cannot detect and which is recorded here because it
cost a false reading before the restart.

**Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — No changes;
neighbourhood (`test_hex_edit` + `test_hex_bingo` + `test_hex_layout`) — **251 tests OK**; full
suite `manage.py test --parallel 4` — **1654 tests in 421.453s, OK (skipped=1)** (the count is
D28–D32's baseline: D33 changed expectations, not test counts).

## 23. Checkpoint — 2026-12-10m: a board is born as a gradient from placed seeds (D34/D35)

**Read this first in the morning.** These are the notes for the pass that replaced creation's law,
written so the decision can be argued with rather than only read. The full as-built record is
`docs/mesh-app.md` §24.8; the handoff matrix row and the dated checkpoint in
`docs/spacemarches-meshnet-handoff.md` are the authority.

### What to look at (five minutes)

- **`/spacemarches/hex/XST4FQ/`** — a radius-4 **inward** board created under the new law, left in the
  shared dev DB. Stored bands: **6 Green / 22 Orange / 21 Red / 12 White** of 61. Look at whether a
  player can *read* the ground: the White should be clustered in the core and softer outward, with no
  cell a two-band step from its neighbour.
- **Two older boards for the contrast** — `L101DD` (the same radius and profile, built under D27's
  lattice) and `C3RU7P`. On `C3RU7P` the lattice era measured **44 neighbour pairs jumping three
  bands** and 26% same-band adjacency; the new law measures **zero jumps** on every one of 405
  generated boards. That is the whole claim of this pass.
- **The builder** (`/spacemarches/meshapp/` → build a board, signed in as a Storyteller) now offers
  **Generation** (`Rim & Core Anchors` / `Coarse Anchor Grid` · default / `Ring Anchors with Jitter`)
  and a **Seed** field; the board header shows both chips so a seed can be handed to someone else.

### What I decided alone, and what you may want to overrule

1. **All three patterns are ring-first from the profile's hard end.** That is what makes
   "Inward Core Breach" *guaranteed* rather than likely (the centre reads 4 inward / 1 outward at R4
   under all three). It does mean `Coarse Anchor Grid` is no longer a lattice-first ordering — it
   differs from `Rim & Core` in how a *ring* is walked, not in which end is hard. **Overrule if you
   wanted the patterns to disagree about the shape as well as the texture.**
2. **The smoothing pass is deleted, not tuned.** It lifted adjacency 0.38 → 0.60 and paid for it with
   59% Orange and Green down to 2% at R4/integrity 3. Kept on the record (§24.8 cost 3, filed as
   **Q36**) because "make it smoother" is the obvious next idea and this is its price.
3. **The integrity dial is coarser than D27's test claimed** — the nine levels make 2/2/2/4/7 distinct
   boards at R1…R5 instead of nine distinct. Pinned as "the dial really moves", filed as **Q35** with
   three options.
4. **R1's adjacency floor is not asserted** (seven cells, twelve edges, four values: 0.17–0.42 by
   seed). R1 is still held to all four bands and no three-band jumps.
5. **A set under four cells reads the ring law.** A radius-0 board is Green, which is what it was
   before D34 — a percentile over one anchor made it Red.

### What moved in other people's files, and why that was right

- **12 expectations in `test_hex_bingo.py`** re-tuned. The D27 *cell* pins had to go: a cell's band is
  now a gradient's answer, not a lattice value's, so pinning a cell would pin an accident. New helper
  `board_bands(session)` reads a board's bands from **its own recipe** — since D34 the seed is part of
  what a board *is*.
- **`test_hex_submission.py` (D28–D32) failed 16 of 61** under the new law, every one of them because
  its fixture charted `(0,0)` claiming tier 3 — a tier the lattice put at the centre and a gradient
  puts wherever the seed says. Fixed by **pinning the seed** and adding an assertion in `setUp` that
  fails once, loudly, if the law moves again. `test_hex_layout.py`'s label probe got the same pin.
- **One template bug found by an existing test:** the D34 header comment was a multi-line `{# #}`,
  which prints to the reader. Now `{% comment %}`.

### Traps this session hit (both cost a wrong reading)

- **A stale server on a shared port.** Two `runserver` processes were bound to `127.0.0.1:8012`
  (one from a previous session, without the new template), so the first browser check reported a
  header **without** the D34 chips and looked like a broken template. It was not: on a fresh port
  (8013) the chips render. Check the *port*, not only the code.
- **`--parallel` hides the real failure.** It surfaced a `KeyError: 'submission'` as
  `TypeError: cannot pickle 'traceback' object`; the real traceback is in the log's head. The
  16-failure count above came from running the file on its own.

### Verification (exact commands and counts)

```
manage.py check                          System check identified no issues (0 silenced).
makemigrations --check --dry-run         No changes detected
manage.py test spacemarches.test_hex_bingo              Ran 137 tests — OK
manage.py test spacemarches.test_hex_layout              Ran  41 tests — OK
manage.py test spacemarches.test_hex_submission          Ran  61 tests — OK
manage.py test --parallel 4              Ran 1662 tests in 427.487s — OK (skipped=1)
```
`test_hex_edit` (81) and `test_templates` were covered by the runs above rather than on their own;
`test_templates` was the one that caught the multi-line `{# #}` — fixed before the green run.

Browser check: `/spacemarches/hex/XST4FQ/` — 61 badges drawn, **no console errors**, chips reading
`Layer Inward Core Breach · Generation Coarse Anchor Grid · Seed XST4FQ`.

### Still open

D36 (the entry rail; §24.3's answer **(b)** — official packs queue for staff — is recorded and not
built), **Q35** (the dial's resolution on a small board), **Q36** (is a smoothing pass worth having at
a price the mix can survive), **Q23** (is the hotspot base the grid), and D25/D27's promise that a
resize never re-derives the layer — which is what keeps boards built before this pass untouched.

## 24. Checkpoint — 2026-12-10n: the range is 3–7, and the canvas grows with the board (D37/D38)

**The line that started it:** *"can we change the ring radius range from 1–5 to 3–7"*, with three
things attached — the board should stay readable at the far end, the range should bind where a person
chooses a radius, and the tile panel had two defects (options running off the panel, and the library
list being a scroll box rather than a selector).

### 24.1 What was actually wrong (measured, not assumed)

1. **The cap was 5 because the drawing was fixed.** `hex_svg.SVG_WIDTH/HEIGHT = 800/820` with every
   board squeezed into it: R5 → 36.87-unit cells, **R6 → 31.29, R7 → 27.17**, and a 27-unit cell at
   800 px is a **7 px label** (`Ego-Ca…`). Not a hang — R7 renders in 0.03 s, 126 KB of SVG, 511
   `<text>`, 169 groups, and the PNG in 0.67 s — so the failure Q11 was written about ("a hang") was
   **legibility**, which is why Q11's old answer ("reopen when the cap passes 5") now closes with a
   *canvas* change rather than the band/viewport renderer the old text assumed.
2. **The panel clipped instead of scrolling.** `.hex-drawer` scrolls `#hex-drawer-body` and gives its
   **foot** no overflow at all under `overflow: hidden` — and the foot is where *everything you can do*
   lives: claim/unclaim, the Storyteller toggles, the node editor, the chart form, the document form,
   the submission rail and the curator picker. Measured in the browser: **1424 px of content in an
   865 px panel**. The last ~560 px were painted past the bottom with no way to reach them — exactly
   what "the text goes off-screen and the side panel doesn't scroll to all the options" describes.
3. **The library picker was a 15 rem box with its own scrollbar** (`max-height: 15rem; overflow-y:
   auto`) inside a panel that already scrolled: two scrollbars, and no way to tell which one held the
   rest of the library.

### 24.2 What was built

* **Range 3–7.** `hex_engine.MIN_GRID_RADIUS = 3`, `MAX_GRID_RADIUS = 7`; the builder (`_parse_builder`),
  the resize control (`resize_grid`, and `edit_grid`'s shrink floor) and Discord's `/bingo start`
  (`Range[int, 3, 7] = 3`, **imported** from the engine) all enforce it; migration `0032` moves the
  column's default from 2 to 3.
* **A soft rail on programmatic creation** (the user's choice between a clamp and a warning):
  `create_hex_session` builds an out-of-range board anyway and raises a `RuntimeWarning` naming the
  radius. The reason for warning rather than refusing is that this is the door *tests, the Discord bot
  and ad-hoc probes* come through — a hard clamp would have rewritten 57 fixtures at R0–R2 and taken
  the one-cell solo board out of the product's vocabulary for no reader's benefit.
* **The canvas is a floor now.** `hex_svg.MIN_CELL_SIZE = fit_hex_size(R5) = 36.868`; a board whose fit
  would fall below it grows the box instead (R6 → **928×826**, R7 → **1056×936**, both drawn at
  **36.88**). R1–R5 are pixel-for-pixel what they were. `hex_layout.unit_extents()` is the single
  measurement both `fit_hex_size` and the grown-canvas arithmetic read, and the template's JS mirrors
  the same rule with the floor injected as a server-formatted number.
* **Scrolling and zoom.** `.hex-board-wrap` scrolls, the SVG renders at its own size (`width: auto;
  min-width: 100%`), and a small bar offers **− / 1:1 / + / Fit** plus a line of text that says the
  board is wider than the column. Measured on an R7 board in a 614 px column: Fit → 614, 1:1 → 1056,
  + → 1320, − → 1056, no console errors.
* **One scroll region in the panel**, with the header fixed; **and the picker is a `<select>`** behind
  the same search field and tier filter, with Enter searching. After the change, scrolling the panel
  to the end puts the foot's bottom exactly on the drawer's bottom (936 = 936): nothing is clipped.

### 24.3 For the morning — what to look at

1. `/spacemarches/hex/YGF3WU/` (**radius 7, 169 tiles**, built through the builder by this pass) in a
   normal window: is 1056×936 with panning the right answer, or does it want the Fit default?
2. The **same** board's cells against an R5 board: the cell size is identical by construction (36.88);
   the thing to judge is whether 169 cells at that size is a board you would *play* on (Q30's question).
3. Open any node and scroll the panel to the very bottom — every option should be reachable now.
4. The picker: search, tier filter, choose, **Place on this node**. Is that better than the old list?
5. **Q37** (the Discord bot's PNG is still a fixed 800×800 square, so a bot board's cells are smaller
   than the page it links to) and **Q38** (in a narrow column a *small* board now pans rather than
   fitting — Fit is one click, but a tablet reading an R3 board used to get the whole shape).

**Kept because it is instructive:** the pass's first test run failed **16 tests**, and every failure was
a real consequence of a decision rather than a stale number — seven builder POSTs at R1/R2 now
refused, the resize floor (a radius-2 fixture could no longer be shrunk, and three tests that marked
an outer ring to test a refusal were suddenly *below* the floor), and two counters a test had assumed
were columns (`unplaced_selection_count` is an attribute `create_hex_session` *returns*). The one that
matters most is the **pin that could not fail**: the old builder-options test scraped every
`<option value="N">` on the page and kept passing after the range moved, on the *integrity* select's
numbers. It reads the radius select's own options now (AGENTS.md rule 28).

## 25. Checkpoint — 2026-12-11: anyone may chart a node, and the board decides whether a chart waits (D39/D41/D42)

**The line that started it:** *"Users of all kinds (public, logged in) can see the 'Chart this tile'
nodes... Public users (anon) can 'chart the tile' with any unplaced tiles from the compendium/
categories/genre. Logged in users additionally get an option to suggest their own... Storytellers/
board creator/admins can choose between '{Rep System Approval - TBD}' 'Storyteller Approve All'
'Storyteller Approve Custom'."* — one message carrying a door, a library filter, an approval setting
and a role question, and half of a second feature (the lobby trigger, §25.5).

### 25.1 What the recon said before any code

The brief is `docs/mesh-app.md` §26 and it was written first, so the four things it found are the
reason this pass is shaped the way it is:

1. **`HexSession.status` gated nothing.** The Lobby / Staging menu item is in the message, and the
   field existed already — but nothing in `spacemarches` read it outside the model. So the *status
   trigger* could not simply be wired up; it needed a rule of its own (D40, §25.5).
2. **No "genre" exists** anywhere in the data. The library's axes are tier and category
   (`HexChallengeItem`), so "unplaced tiles from the compendium/categories/genre" is a catalogue
   question this pass cannot answer, and it was recorded rather than invented (§27.5 of the topical
   doc).
3. **An anonymous caller had no participant.** `hex_service.get_or_join_participant` answers `None`
   for a caller with no account, and `HexTileSubmission.participant` is a non-null FK — so "anonymous
   may chart" was not a permission change, it was an object the schema did not have.
4. **`is_storyteller` had exactly three ways**, and staff was not one of them: an admin could not
   rename a board they did not own. The user's answer made that a rule change (D42) with two halves,
   only one of which moved.

### 25.2 What shipped

* **The Audience** (D39): one user-less `HexParticipant` per board, `is_audience=True`, named
  **"Audience"** from `hex_service.AUDIENCE_DISPLAY_NAME`, made on the first anonymous chart by
  `get_or_join_audience` — find-or-create, with the **partial unique constraint**
  (`uniq_hex_audience_per_session`) as the thing that makes it one even under a race. Migration
  `0033_audience_seat_and_chart_approval`.
* **The door**: `hex_access.can_submit` is `True` for everyone; `can_claim` (and therefore marks,
  bingoes and evidence) is unchanged, and `submit_evidence` tells the Audience to mark the field
  first. A written chart from the seat is refused in the service, not merely absent from the form.
* **Staff as the fourth way** (D42): `is_staff` is checked before creator/co-ST/administrator, so a
  board write that asks `is_storyteller` opens for an admin at once. `is_owner` is untouched —
  pinned both ways (`test_staff_holds_storyteller_authority_on_a_board_they_do_not_own`,
  `test_staff_may_not_name_co_storytellers`).
* **The approval mode** (D41): `HexSession.chart_approval` (`st_custom` default / `st_all`),
  `set_chart_approval` behind the Storyteller's authority, the **CHARTS** select on the manage panel,
  and an `approval` action on the board endpoint. `CHART_APPROVAL_MODES` is read off the field's own
  `CHART_APPROVAL_CHOICES`, so the panel and the door cannot drift from the field.
* **One writer, still**: `place_tile_challenge`/`update_tile` split into a door and a write, and
  `_accept_submission` is now the **one** ruling — reached by a Storyteller's accept and by a
  pre-approving board's submit. An auto-accepted row has `resolved_by NULL` and a reason that says a
  rule did it, and the rail's wording for any ruling is now the server's (`resolution.by_label`).
* **The library filter**: `api_hex_library` omits the challenges the board carries for a caller who
  cannot curate. The Storyteller's own list stays the whole catalogue, because placing one challenge
  on two nodes is theirs to do.

### 25.3 What the browser check found that the tests could not

The first version of the library filter lived in the template and read `board.tiles` — and **`board`
is not a variable on that page**: the parsed payload is `boardData`, and `board` resolved through the
browser's named-element globals to the `<script id="board">` element, so the filter compared against
`undefined` and kept everything. **A Django test pinned that function and passed**, because it pinned
the function's *source text*. The browser check saw it in one look — five options where there should
have been one, four of them standing on the board — and the rule moved to the endpoint, where a test
asserts the list.

That is **rule 28's second lesson** (`AGENTS.md`): *a pin must own the value it pins, not the text of
the thing that computes it.* The first lesson (2026-12-10n) was a pin that scraped every option on the
page; this one is a pin that read a string. Both are the same failure — the pin was about the code
rather than about the answer.

### 25.4 What was left as it was

* `HexSubmissionRating` still decides nothing (Q31), which is why **the reputation mode is not offered
  at all** — a select that offers a behaviour nothing implements is worse than two that ship.
* The Audience seat is a real roster row, and that has costs, written down at the function that makes
  it: what one anonymous reader submits, the next may withdraw. The alternative (a submission with no
  participant) would have been a schema lie about who wrote it.
* **Q39** is new and honest: on a board whose library is *entirely* dealt onto its tiles at creation —
  which is what the dev board `1RK1DT` is — an anonymous picker is empty until the Storyteller adds
  items. Production's library is hundreds of items and a board places one per node, so the surplus is
  the door's supply; the question is what a *small* library should do (§27.4).

### 25.5 D40 — the lobby trigger: decided, not built

The user's answer (*"never re-lay, always additive"*, plus a 0–99 deploy dial in the roll's own
presentation, "one ring" to "all board", defaulting to unassigned when the library has nothing left)
is recorded in `docs/mesh-app.md` §26.3 and its design in §27.3: a `deploy_staging_content` that fills
**unassigned** nodes through the one writer per node, offered at Lobby / Staging but not gated on it,
with the ring control itself ungated. Nothing of it is in this pass, deliberately.

**Verified:** `manage.py check` — no issues; `makemigrations --check --dry-run` — no changes;
`test_hex_submission` **75 OK**, `test_hex_bingo` **142 OK**, `test_hex_edit` **90 OK**,
`test_hex_layout` **41 OK**, `test_templates` **4 OK**; the whole suite (`manage.py test --parallel 4`)
— **`Ran 1690 tests in 441.315s — OK (skipped=1)`** (1665 before this pass). Browser check on `1RK1DT` over a **fresh port (8022)** with
the anonymous half on `localhost` (a different host, hence a different session) and the Storyteller's
on `127.0.0.1`; no console errors; the board's approval mode returned to `st_custom` afterwards.
---

## 26. Checkpoint — 2026-12-13: the clock, the frontier, the window, and a defect a green suite could not see (D43–D45, D58–D59)

**The line that started it:** the build order you confirmed — *refactor → clock → frontier → window →
rep* — plus a standing request that the catalogue support challenge categories beyond Eclipse Phase,
and, at the end, *"lets hold off on the Rep system - lets consolidate where we are and check for
bugs."* Rep is therefore **not started**, and this section is the consolidation.

**A note on where this lives, because it changed.** The briefs and the as-built records for this
session are all in `docs/mesh-app.md` (§30–§36), not split between the two files. This checkpoint is
the handoff doc catching up: its previous entry was §25 on 2026-12-11, so everything below happened
after it and none of it was recorded here until now.

### 26.1 What the recon said before any code

Four briefs went down first — §30 (the catalogue has one game in it), §31 (what a window **is**), §32
(the frontier needs two things the model declines to have), §35 (the window, and its two answers
disagreeing). Four findings changed the shape of the work:

1. **Half the catalogue axis already exists on the wrong table.** A `DesignPack` already carries a
   game reference; `HexCategory` and `HexChallengeItem` do not. And the tier vocabulary is Eclipse
   Phase's in three places, not one.
2. **`locked` does two jobs and flips on somebody else's mark.** `_initial_tile_state` locks every
   ring above 0 for `goals_map`, and `claim_or_knockout_tile` opens a mark's neighbours **for every
   reader** — by writing `state`. So `locked` cannot be re-read as "unrevealed", and vision and
   control are one field.
3. **There is no player position, deliberately.** `HexParticipant` carries progression and no place;
   `HexTile.owner` is `null=True` and unused on shared boards, and `SHARED_MODES` is exactly the
   community board. Claimed ground is a `HexTileClaim` row there and an `owner` elsewhere.
4. **Fog was recorded as per-reader and is a tile property in fact.** `_initial_tile_state` sets it
   from the mode and the ring alone, with no viewer in scope. The per-reader answer was a correctness
   instinct applied to a feature that does not exist.

### 26.2 What shipped

| commit | what |
| --- | --- |
| `35f5606` | **A new category is named, not guessed at by its slug.** A category's name is its identity; the slug is a derived fallback key. Three refusals, and a second defect found by the test: matching on slug alone created a *duplicate-name twin* for the seeded `Infosec & Mesh Intrusion`. `HexMeshAppTests` had no test for `new_category` at all. |
| `8f3d66b` | **D45a** — `CellView` NamedTuple + `cell_views(tiles)`; `display_bands` becomes a law over positions, not rows. 7 call sites. |
| `e016b4d` | **D45b** — `tier_name`/`tier_color`/`content_tier_names` with the EP set as the default; three Python doors that had bypassed the accessors were routed through them, and an **AST-based invariant pin** now forbids the literals outside `hex_layout`. |
| `fd58aa9` | **D45c** — the engine/catalogue split. New `services/hex_catalogue.py`; `allocate_positions` states the cell law and `allocate_challenges` coordinates it. |
| `c496c0b` | **D43** — `services/hex_clock.py`: one answer to *"has this instant passed?"*, `now` injected, null = no deadline, a naive datetime refused by name. |
| `bd06888` | **D44/D58** — `hex_engine.frontier_tiles(session)`: the unclaimed ground at the fog line. |
| `7e910e4` | **D59** — the window: `HexSession.window_hours` + `HexTileSubmission.window_ends_at` (migration `0034`), stamped by the chart, read through the clock. |
| `f7ab3f3` | The defect in 26.4, found by the bug pass. |

### 26.3 Four answers reversed, and one law that took three measurements

Recorded in full in `docs/mesh-app.md` §33, and carried here because reversals are the thing a
checkpoint exists to preserve:

* **Q41 fell.** Fog was recorded as *per reader*; it is a **tile** property. That withdrew the `seen`
  table, the viewer-relative payload, the bot's PNG limitation and the JS fog mirror — four costs
  priced in §28.5 that no longer exist.
* **Q42's personal half fell.** *"We're going to ignore player/meeple placement"* removed the
  **position primitive** as a concept rather than as a field.
* **D56 withdrawn, D57 answered** (derived, and robust to a resize). Net effect: **no field, no
  migration and no viewer** for D44 at all — it is a pure derivation.
* **The frontier law itself** was chosen by printing numbers rather than by arguing. A predicate of
  *"touches fog"* matched **86 of 91 tiles** (see the traps); a strict *"touches both fog and clear"*
  excluded the entry tile; the survivor is *"an endpoint of a fog/clear adjacency, and unclaimed"*,
  measured at **7 / 18 / 30** tiles on a radius-5 board as the board opens.

### 26.4 The defect a green suite could not see

This is the finding of the session, and the reason the bug pass was worth doing:
`hex_submission_service.open_windows` counted a **rejected** chart as a player still holding the edge.
And because a rejection is exactly what allows the retry, the same tile then answered **twice** — once
for the refused row, once for the live one. Two answers to *"who is holding the edge"* on one cell.

It was invisible because **every individual piece was correct**: the stamp was right, the clock was
right, the boundary was right, and a rejected row genuinely does carry an unexpired instant. Only the
*set* was wrong. Found by printing what the function returned after a ruling, not by reading it.

Two smaller findings from the same pass:

* **`hex_clock.has_passed(None)` is `False`** — "no deadline, so nothing has passed" — which is right
  for a clock and **backwards for a window**: `window_is_open` as a plain delegation called every
  windowless submission a player mid-wait. Caught by the test written to say the opposite.
* **The dev DB was four migrations behind** (0031–0033, from earlier sessions, not just this one), so
  the dev server could not have run anything using `chart_approval`. Now applied; it holds no hex
  data.

### 26.5 Traps this session hit

1. **A "plausible" predicate that matched almost everything.** *"Touches fog"* is true of every fogged
   tile whose neighbours are fogged. Nothing said so until the counts were printed.
2. **The two nulls.** *"No window"* and *"no deadline"* are one null answering two opposite questions.
3. **A resize does not widen the frontier.** Asserted the opposite first; the run corrected it, and
   the true answer is now the pin.
4. **Verification was too narrow for the whole session.** Every run until the bug pass was
   `manage.py test spacemarches`. The project suite is **1749** tests across ten apps; `spacemarches`
   alone is **1435**. Changes to `models.py` and the templates were being verified against 82% of the
   suite.
5. **The docs split drifted.** Briefs and as-built records both went into `docs/mesh-app.md`; this
   file stopped at §25 on 2026-12-11.

### 26.6 Still open

* **Rep** — held on your instruction (*"lets hold off"*). The three rep commits above `cbe91f0`
  (`6620330`, `9bc25eb`, `76d0822`) are briefs and decisions, not code.
* **Nothing renders the frontier or the window.** Both have readers and no consumer in any view,
  template or bot command — `frontier_tiles` and `open_windows` are reachable, tested, and called by
  nothing in production.
* **"Advance" is not a verb.** §31's answer was *"expiry frees the frontier player to advance"*, and
  there is nothing to advance into yet: D44b's buildings are unbuilt and the hexcrawl is unbuilt. The
  frontier moves on **marks** and windows open on **charts** — two verbs, two writers — and the
  hexcrawl will have to reconcile them.
* **Discord cannot set a window.** `discord_bingo.py` has its own board-builder call and does not pass
  `window_hours`. Board creation is a Storyteller action rather than a player one, so this may be
  correct by your parity rule — but it is an asymmetry and it is not recorded as a decision.
* **Q47** (is a board's catalogue keyed on a game or on a board kind), the **allocation seed finding**
  (D34's *"handing someone your seed hands them your board"* is true of the geometry and false of what
  lands in the cells), **D55** (`linked_dossier`), and the **meta-design question** (Server 2027 shared
  card vs TQZ/EQZ hexcrawl) all remain where they were.

### Verification

`manage.py check` — no issues. `makemigrations --check --dry-run` — no changes (migration `0034` is
the only schema change, and it is committed). Project-wide suite:
**`Ran 1749 tests in 89.443s — OK (skipped=1)`**, up from 1690 at §25. `spacemarches` alone:
**1435 OK**. New test files: `test_hex_clock` **14**, `test_hex_frontier` **11**, `test_hex_window`
**18**; `test_hex_layout` **46**. The dev database is migrated to `0034` and holds no hex data.
**Nothing is pushed** — `main` is 32 commits above `origin/main`.

---

## 27. A green parallel run is trustworthy; a red one says nothing at all (2026-12-13)

Found while chasing a test-runner crash that looked like it was about the test I had just written. It
was not. It is about the **dev box**, and it is the same class of trap as §26.5's "every verification
was one app": the method is wrong in the direction that hides the answer.

**The fact.** `manage.py test --parallel N` cannot report a failure on this machine. Django's
`RemoteTestResult.check_picklable` (`django/test/runner.py`) pickles each failure to send it from the
worker to the parent, and **`tblib` is not installed in `.venv`** — so the traceback cannot be
pickled, `check_picklable` re-raises, the worker dies, and the parent ends with

```
TypeError: cannot pickle 'traceback' object
```

and **no test counts, no failure names, nothing.** A *passing* parallel run is unaffected: with no
failures there is nothing to pickle, so `OK` and the test count are honest. That is the asymmetry, and
it is the whole hazard — `--parallel auto` reports the good news correctly and the bad news not at
all.

**How it was pinned, since the first reading of it was wrong.** The crash appeared in a run that also
contained a new `@unittest.expectedFailure` test, so the expected failure looked like the cause — and
Django's own source seemed to agree, because `addExpectedFailure` has a branch that *drops* the
traceback exactly when `tblib is None` ("we don't want tblib to be required for running the tests
when they pass or fail as expected"). It was wrong. Three deliberately failing tests in a module with
no expected failure crash identically; and a *single* failing test reports perfectly, because one test
never reaches the pool. The control that settled it was four lines long.

**The fix, taken the same day.** `tblib>=3.2.2` was added to `requirements.txt` with the reasoning
above and installed into `.venv`, on the user's answer — it is a test-only helper, and `requirements.txt`
is the dev set this checkout's venv is built from. **Verified, not assumed:** three deliberately
failing tests under `--parallel 2` crash the run before the install and report by name and message
after it, which is the same control that killed the wrong first reading. The alternative —
`--parallel 1` — remains available and costs about nine minutes for `spacemarches` alone.

**What this does not invalidate.** Every `OK` this session and before it stands — a parallel run with
failures cannot print one. What it invalidates is the *absence* of failures: any past run that was
read as "fine" would have been read from a green count or from nothing at all, and those two look
different on the terminal and identical in a summary.

## 28. Checkpoint — 2026-12-13: evidence, a suggestion for the frontier, and the pane run in a browser (D60–D61)

**Where the tree is.** Last code commit `dcbb3b6`. `main` is **40 commits above `origin/main`** —
measured, and `origin/main` is **`e4b9980`** (*"Hand over D34 mid-flight: wiring landed, engine law
not"*, 2026-12-10), which is a clean ancestor, so this is 40 ahead and **0 behind** rather than a
divergence. **Nothing is pushed**, and `production-readiness` has not been touched; everything below
is on `main` and local to this box.

Take the hash from a command rather than from a note. An earlier reading — in this file's own §26.6
region and in a session summary — named **`cbe91f0`** as `origin/main`; it is not. `cbe91f0` (*"A
sync, before the engine's open laws are written down"*, 2026-12-13) is a **later** local commit, the
base §26.6 names for the three rep commits, **34** above `origin/main` and 6 below this head. Two
refs, both ancestors of `main`, and the wrong one survived a handoff, which is the failure mode this
document exists to create — so the count and the ahead/behind are the facts worth carrying, and the
hash is worth ten seconds.

**§27's hazard is closed, not merely noted.** `tblib>=3.2.2` is in `requirements.txt` and installed in
`.venv`, so `--parallel auto` reports a failure by name again. The section stands as the reason that
line is there and as the reason not to remove it: without it a *red* parallel run prints nothing, while
a green one prints honestly — the asymmetry that made it worth pinning.

**What landed since §26.** Two features and their record, in this order:

* **§37 brief** (`7dee759`) — the request assumed three things the code contradicted: "claiming
evidence" was already *two* acts (mark, then document), a frontier suggestion breaks the rule the
evidence rests on (nobody can mark fogged ground), and "empty means unsupported" moves Q22's
required-text rule unless it is drawn narrower.
* **D60** (`9522e46`) — claiming evidence, and **Q22 reversed**. A bare link now *is* evidence;
archiving the words is an offer the row records, so `captured_from` gained a third value, `"link"` —
the one place a pointer differs from an archive. Marking and documenting are **one round trip**, the
whole act inside `transaction.atomic`, so a refused link leaves nothing. An empty block means *no*
block, which makes "unsupported" a state rather than a validation failure.
* **§38** (`3b7ca5a`) and **D61** (`74dd37b`) — a suggestion is a chart that **must** carry evidence and
**may only** be made on the front line; those two gates are independent and each half is pinned. It
opens no window, because the frontier moves on marks and the player who *plays* the node owns the
period. `KIND_SUGGESTION` + migration `0035`; the payload ships `frontier_nodes`.
* **§39** (`4f49b36`) — the as-built, and **§38.2 withdrawn in place** rather than rewritten, because
the house pattern is to record what was thought at the time and mark it mine to be wrong.
* **The pane's wiring** (`dcbb3b6`) — `RAIL_ACTIONS`, a dispatch table with **no fallthrough**: a
button that is not wired says so instead of filing whatever the last branch handled. Pinned by
`test_hex_pane_wiring.py`, which reads the template.
* **§40** (this commit) — the browser check, and the half of D61's rule the pane does not implement.

**The user's answers, which are the design.** *"I would like to make it so a link is valid. However,
if a link is provided - perhaps a field/line for 'Archive the text'?"* (Q22 reversed.) *"Should not
allow submission in the first place. Removing fog of war should be an adjacency discovery. Thus - a
seen frontier node, with a challenge is 'do the challenge'. An empty node should have the submission
box."* (F1 — and §38.2 died of it.) The suggestion belongs on a **specific empty tile** (F2). And
`tblib` goes in `requirements.txt`.

**The pane has now been run.** Board `ZXEYHV`, `goals_map`, radius 3, signed in as `ari_check`. A
suggestion submitted through the real form reached the rail as `Suggest a frontier node · Open` with
**`linked, not archived`** — D60's third value rendering. A mark with evidence landed and read
`Evidence: documented`, with the *"Document this mark"* form gone, which is D60's fix. Marking the
centre unlocked **six** neighbours (one open hex became seven), which is D58's law and §39.2's
withdrawal confirmed by observation. Renaming a `data-rail-action` to a typo made the button announce
it was unwired. The dev DB agrees: one claim, and exactly two rows — `evidence/accepted/link` and
`suggestion/proposed/link`.

**What the browser found, and it is not fixed** (detailed in `docs/mesh-app.md` §40.3):

* **The pane asks the viewer's question where the rule asks the tile's.** `canSuggestHere` and
`claimButtonHtml` test `tile.locked`, and that flag is **viewer-relative**: `tile.state == "locked" and
not viewer_is_storyteller` (`hex_views.py:87`). A **player** is gated correctly — no box, and a disabled
*"Locked - Fog of War"* button — while a **Storyteller**, who sees through the fog, gets `locked: false`
on fogged ground, is offered both forms, and the POST comes back **`400`** because the server refuses on
the **tile's** state and does not care who is asking. **The rule holds; the offer is a lie to the one
viewer who can see the ground the rule is about.** Both of D61's gates are present in the pane, so the
fault is a wrong question rather than a missing gate — and this bullet's first version said otherwise,
which `docs/mesh-app.md` §40.3 now records as the same mistake in miniature.
* **The pane discards the server's refusal reason** — `(res.ok && data.error) || "That submission was
refused."` — although `postJson` has already parsed that 400's `error`, and the server always sends
one.

**The fork it left, and the answer.** Each of those is a behaviour change. The fork was real: make the
pane ask the tile's question so the offer disappears where the server refuses, **or** keep the offer
and let the server's refusal be the door, in which case the pane's whole job is to *explain* that
refusal — which is why the discarded reason is not a nicety. **The user took the first: gate the pane,
and say why.** It lands as **D63** (§41), which is also where the viewer-relative flag is dealt with as
a thing the next gate-writer can trip on, rather than only as this bug.

**Test counts, measured and not.** `spacemarches` alone: **1463 OK (expected failures=1)** under
`--parallel auto`, measured at `dcbb3b6`, up from 1444 two features ago. The **project-wide** suite was
last measured at **1774 OK (skipped=1, expected failures=1)** at `4f49b36` and has **not** been re-run
since `dcbb3b6`, which added three `spacemarches` tests. `makemigrations --check` is clean (0035 is
the kind choices).

**Dev-DB residue, and it is disposable.** `db.sqlite3` is a runtime artifact — untracked and
gitignored — so board `ZXEYHV`, the `ari_check` account, the centre's mark and the proposed suggestion
are all local scratch, reproducible with `migrate` plus one `create_hex_session`. Nothing in the
record depends on them.

**Still open.** **D62, repeatable nodes** — recorded, not built: repeatable nodes may be duplicated and
all submit into one ledger; unlocking one does **not** unlock another; and a second attempt needs a
*different* evidence, which collides with `hex_one_live_submission_per_kind` and needs a rule for what
makes two evidences the same (`message_id` for a link, **nothing** for a paste). Also open: nothing
renders the frontier, the window or rep; `services/discord_bingo.py` still does not pass
`window_hours`; "advance" is not a verb; the challenge-category partitioning (D52); Q47. And **rep
stays held**.

**Two habits that still matter here.** Stage explicit paths — **never `git add -A`**, because several
sessions share this checkout. And the vendored bundles under `spacemarches/static/spacemarches/meshnet-embed/`
are byte-fingerprinted, so `.gitattributes` (`-text`) is the line-ending lever for them and
`core.autocrlf=false` is still the wrong one.

## 29. D63 — the pane's fog gate, and the reason it was throwing away (2026-12-13, same session as §28)

**Where the tree is.** Last code commit `5bde2b2` (D63), then this record. **41 commits above
`origin/main`** (`e4b9980`) at `5bde2b2`, 42 once this record lands — measured, and it reconciles with
§28's 40 if you note that §28's number **included the record commit it lives in** (`a0bdc09`, 40) while
it named `dcbb3b6` (39) as the last *code* commit. Nothing is pushed; `production-readiness` untouched.

**§28's prediction held.** The branch it recorded as taken — *"gate the pane, and say why"* — is D63,
and this is the whole cost: three policy functions in the template, three message sites, no engine
change, no migration, no new law. `docs/mesh-app.md` §41.1–§41.3 is the detail.

**What was wrong, in one line each.** The pane gated on `locked`, which is `state == "locked" and not
viewer_is_storyteller` — so it asked *"is this hidden from me?"* where the server answers *"is this
ground fogged?"*, and the two only disagree for the one viewer who can see through the fog. And three
call sites required `res.ok` before reading `data.error`, so a `400`'s reason was replaced by a generic
line — while three *other* sites in the same file already read it correctly.

**Counts, measured.** `spacemarches` alone **1471 OK (expected failures=1)** under `--parallel auto` at
`5bde2b2`, up from 1463 at `dcbb3b6` — the delta is exactly `test_hex_pane_fog.py`'s eight.
`makemigrations --check` clean. **The project-wide suite has still not been re-run** since `4f49b36`
(§28 said the same), so **1774 OK (skipped=1, expected failures=1)** remains the last measurement and not
the current one; the head is now four commits past it.

**The habit this section adds.** The three static pins were controlled by breaking them on purpose —
three mutations, exactly three failures, one per pin, each naming its own drift. A pin that has never
been seen to fail is a claim rather than a check, and the two-sided shape is only worth having if both
sides can fail.

**D63 was then run in the browser, and holds** (`docs/mesh-app.md` §41.5). Same board, same tile
`Uncharted-P` (`state: "locked"`, `locked: false` for the Storyteller). Before the reload the drawer
still offered the claim block and the suggestion box; after it, neither — the drawer reads the tile's
`State | locked`, the disabled *"Locked - Fog of War"* button, the Storyteller's override, the node
editor and the curate panel, with no submission form at all. **The first attempt looked like the fix
had failed**: the tab was running the script it had loaded *before* the edits, because the dev server
reloads Python and not the page. Reload before believing a pane result — the same family as §40's
*"the live state is not the embedded payload"*.

**Next: D62 repeatable nodes, briefed and not built** (`docs/mesh-app.md` §42). The three rulings were
given and they are in the brief: **same evidence is three phases** — match the URL / `message_id`, then
a matching algorithm reporting a *% matching existing evidence*, then a **Storyteller duplicate
evaluator** to review and rule; **repeatability is a flag on the node**; and **D58 is unchanged**, so
disclosure is monotone — the user's own note is that *"reunlocking"* has nothing left to do, with the
metagame interaction recorded as a hook.

The brief's job was to surface what the ask assumed, and **the ask assumed three things the code does
not do**: `hex_one_live_submission_per_kind` is a **partial unique index** that cannot read the tile's
flag, so the uniqueness rule has to move out of the database and into the service; `HexTileClaim`'s
`unique_together` means the collision is one layer lower, where `claim_tile` would **silently swallow**
a repeatable node's second completion — so D62 reaches bingos and scoring, not just submissions; and
**"duplicate" is a verdict the model does not have**, so it is a fourth state or an annotation and the
retry rule follows whichever is chosen. Four rulings are asked for in §42.3 before any code.

**Counts stand as §29 measured them** — 1471 `spacemarches` tests at `5bde2b2`, untouched by the two
record commits, which add no tests — and the **project-wide** suite has still not been re-run since
`4f49b36`, so 1774 remains the last measurement rather than the current one.

## 30. Checkpoint — 2026-12-13: D62's flag, and a rule moved out of the database (D62, first half)

**Where the tree is.** Last code commit `07b35a1`, then this record. **45 commits above `origin/main`**
(`e4b9980`) at `07b35a1`, 46 once this record lands — measured. Nothing is pushed;
`production-readiness` untouched.

**What landed.** `HexTile.is_repeatable` (migration `0036_repeatable_nodes`), and
`hex_one_live_submission_per_kind` **dropped**: the one-live-submission rule is now
`hex_submission_service._live_submission`, asked by all three doors, because a partial unique index
cannot read the tile's flag. `docs/mesh-app.md` §43 is the as-built, including the three costs of the
move — the rule is now something every door must ask, the rejected-row exclusion is the part a move
loses first, and the index was the only guard against a race past the `atomic()` pre-check.

**Counts, measured — and the stale line is retired.** `spacemarches` alone **1478 OK (expected
failures=1)** under `--parallel auto` at `07b35a1`, up from 1471 by exactly
`test_hex_repeatable_nodes.py`'s seven. **Project-wide 1792 OK (skipped=1, expected failures=1)** — the
first project-wide run since `4f49b36`, so §28's and §29's disclaimer is closed rather than repeated a
third time. `makemigrations --check` clean.

**What is deliberately not built.** The three duplication phases — identity match, percentage,
Storyteller verdict — so a repeatable node takes a second attempt *unpoliced*, and *"a second attempt
needs a different submission"* is social rather than checked. And `HexTileClaim` still makes a second
completion a silent no-op, which is §42.2.2's scoring question.

**Next.** §42.3's two blocking rulings — is `duplicate` a state or an annotation, and does a repeatable
node create a second claim — then the three phases, then curation setting the flag.

## 31. Checkpoint — 2026-12-13: D62 complete, and two pins that lied (D62)

**Where the tree is.** Last code commit `380ad4e`, then this record. **47 commits above `origin/main`**
(`e4b9980`) at `380ad4e`, 48 once this record lands — measured. Nothing is pushed;
`production-readiness` untouched.

**What landed.** The claim half: `HexTileClaim.unique_together` removed (`0037_repeatable_claims`), the
rule asked in `_mark_shared_tile` in the same words, and the cell payload counting *members* rather than
mark rows. The three rulings are recorded in `docs/mesh-app.md` §44. The one that matters for planning:
**the duplicate verdict is a reason on the existing approve/deny, not a state** — so a denial whose reason
is *duplicate* already frees the retry (a rejected row is not a live one), and phase 3 needs a **reason
vocabulary**, a rail that shows it and the Discord side, rather than a data model.

**And "a repeat is worth nothing" was already true in code.** `check_bingos` reads a set of coordinates,
and `record_category_progression` is called with `first_only=True` — the ruling confirmed an existing law,
and the only reader that had to change was the cell payload, which counted mark rows as members.

**Counts, measured.** `spacemarches` alone **1483 OK (expected failures=1)** under `--parallel auto` at
`380ad4e`, up from 1478 by exactly the five new claim pins. **Project-wide 1797 OK (skipped=1, expected
failures=1)** — both green after a models change, so neither is a stale number. `makemigrations --check`
clean (0037).

**Two pins lied in this pass, and both are repaired in the open rather than quietly.** §43's monotone pin
asserted that a second mark was *refused*; once claims repeat it is accepted, so the pin failed and §43 is
corrected in place — the law is now stated as the **effect**, the fog is not re-opened because it was
never closed. And the first control run applied two mutations at once, so the REZ pin and the member-count
pin **passed vacuously**, observing no repeat at all: **a pin whose premise is another pin's subject is not
a pin.** One mutation at a time.

**Next, in order.** The three phases, whose shape is now settled; curation setting the flag (one line in
`hex_edit_service`); and `unclaim_tile`, which still deletes *every* attempt on a repeatable node and is
flagged rather than narrowed.

## §32. D64a — duplication phases 1 and 2 (2026-12-13)

D63 was verified in a browser and closed at `8b0d8cc`; this pass is the next one on D62, and it is the
first half of the three phases. `production-readiness` untouched.

**What landed.** A new service, `spacemarches/services/hex_duplicate_service.py`: `identity_of()` (a
parsed message id, else the normalised link, else **nothing** — a paste has no identity, which is the
user's own rule), `same_act()` (phase 1, asked of the participant's own rows on the node), and
`similarity_percent()` / `nearest()` (phase 2, `difflib` over normalised text, scoped to the node). Both
evidence-bearing doors refuse a proved duplicate in one sentence — `submit_evidence` and
`submit_suggestion` — and `submit_chart` deliberately does not ask. `_submission_payload` carries
`similarity`, the rail draws it as a sentence, and nothing refuses on it. The rail's view reads the page's
nodes' evidence in one extra query and shares the map, so the number is complete for what a reader can see
and bounded regardless of board size.

**Two of my assumptions were falsified by the suite, and both are repaired in the open.** I built phase 1
to count **refused** rows, on the argument that the message is the message however the ruling went;
`test_a_rejected_evidence_row_may_be_submitted_again` and `test_a_rejected_suggestion_may_be_made_again`
failed immediately and were right — **a rejection asks for the evidence again, done properly**, so the
retry is usually the *same* message with the words archived, and counting refused rows would have broken
the commonest recovery in the rail. `same_act` carries `_live_submission`'s exclusion now, and the pin was
inverted with the reasoning in it. Separately, I expected a containing quote to outscore a paraphrase; it
is 52 against 55, because `difflib` charges the extra words — recorded rather than tuned away, since it is
the best evidence that no rule may read the number. §45 has both.

**A finding worth keeping.** Two members cannot both *document* one node (evidence needs your own mark, a
node carries one mark), so cross-member duplication only exists through the **suggestion** door — which is
exactly where phase 1's per-participant scope is visible. The pin was written through the evidence door
first and failed on *"Mark the field first"*.

**Counts, measured.** `spacemarches` **1503 OK (expected failures=1)** and project-wide **1817 OK
(skipped=1, expected failures=1)**, both under `--parallel auto`; +20 pins, all in
`spacemarches/test_hex_duplicate_evidence.py`. `makemigrations --check` clean, as it should be — no model
or field changed this pass. Three controls, one mutation at a time, each naming its own drift: phase 1 off
→ 3 failures, the rejected-row exclusion re-added → 1, the percentage dead → 7.

**Next, in order.** Phase 3 — a reason vocabulary beside the existing free text, the rail's picker, the
Discord side, none of which needs a new state; curation setting `is_repeatable` (one line in
`hex_edit_service`); `unclaim_tile`, still flagged.

## §33. D64b — phase 3, and the last open question answered (2026-12-13)

`production-readiness` untouched.

**What landed.** `HexTileSubmission.resolution_code` (`0038_hextilesubmission_resolution_code`), a fixed
five — duplicate / not-evidence / wrong-node / insufficient / other — validated in the service by
`_clean_code` so every door gets the same refusal for a typo. `resolve_submission(..., code=)` stores it on
both approve and deny; `_accept_submission` writes **blank** for a board's own pre-approval, for the reason
it writes `resolved_by = None`: no person decided anything. The rail's answer carries the vocabulary, the
card builds its picker from it, and the label it shows is the server's. §46 has the reasoning, including
why a code is not a rating.

**Counts, measured.** `spacemarches` **1483 → 1503** (D64a) **→ 1513 OK (expected failures=1)** under
`--parallel auto`; +10 pins in `spacemarches/test_hex_ruling_reason.py`. `makemigrations --check` clean at
**0038**. Three controls, one mutation at a time: a permissive `_clean_code` → 1 failure, the rejection
dropping the code → 2, the page spelling a code out → 1 (the absence pin, shown failable).

**The user's answers to the two open questions.** Phase 3's shape = the mod-style preset list (built).
`unclaim_tile` = *"narrow to latest claim - and to expand. I think we might need to make sure this command
does not 'delete' only 'update'. I think this kind of interaction (approval -> deny) should reverse it. But
keep the record in the history (important to rep tracking later)"* — which is a **model change with a
fan-out**, not the one-liner it was flagged as, so it is briefed in §47 rather than built here.

**Next.** §47's brief (unclaim), then curation setting `is_repeatable` — the last piece of D62.

## §34. D65 — a mark taken back is dated, not deleted (2026-12-13)

`production-readiness` untouched.

**What landed.** `HexTileClaim.retracted_at` (`0039_hextileclaim_retracted_at`) plus
`HexTileClaimQuerySet.standing()`, and every non-test reader taught to use it — `check_bingos` above all,
which would otherwise have scored an axial line off a mark the player had taken back. `unclaim_tile`
retracts the **latest standing** row and refuses when there is none; claiming again **revives** it on a
one-shot node and writes a new row on a repeatable one, at the user's instruction and for the reason they
gave (*"user lost a tile due to virus and had to recapture it"*). Evidence may still be filed for a
retracted mark — *"yes, but flagged for the Storyteller"* — so the rail's row carries `mark_retracted` and
the card says so in words. §48 has the reasoning.

**Two of §47's claims were falsified by the code, and both made the slice smaller.** Knockout REZ cannot be
farmed by retract-and-re-claim because **retraction does not exist on a contested board** (`unclaim_tile`
refuses there, and `HexTileClaim` is written only by the shared path); and the shared path already passed
`first_only=True`, with a pin (`test_retract_and_remark_does_not_farm_rez`) — so the second answer confirmed
an existing law and needed no code. The brief's *first* named hazard was the real one.

**One pre-existing pin was corrected rather than satisfied**: `test_unmark_removes_only_your_own` asserted
the row was gone, which is what the ruling replaced. It now asserts the mark no longer stands, the row
survives, and nobody else's is touched.

**Counts, measured.** `spacemarches` **1513 → 1527 OK (expected failures=1)**, project-wide **1841 OK
(skipped=1, expected failures=1)** under `--parallel auto`; +14 pins in `spacemarches/test_hex_unclaim.py`.
`makemigrations --check` clean at **0039**. Three controls, one mutation at a time: `check_bingos` unfiltered
→ 2 failures, the revive branch removed → 1, the flag dead → 1.

**Next.** Curation setting `is_repeatable` — the writer, a curate action, and a drawer toggle. That is the
last item D62 briefed. Rep stays held.

## §35. D66 — curation sets the flag, and a flip changes nothing already recorded (2026-12-13)

`production-readiness` untouched.

**What landed.** The last item D62 briefed and the answer to §42.3's open question, ruled in §44.1 and
built here. `is_repeatable` joined `hex_edit_service.TILE_FIELDS` and rides the **node editor's existing
endpoint** (`api_hex_tile_update`) — a node property beside the tier and the state, not a second write path
and not a new endpoint, which is what §48.4's phrase *"a curate action"* invited. The value is refused
unless it is a real `True`/`False` (*"Repeatable must be true or false."*), because `isinstance(True, int)`
is true and a flag that can arrive as `"yes"`, `1` or `true` will be read as a string somewhere. The drawer's
node editor gained a checkbox and `saveTile` sends it; `_tile_payload` carries it in the **base** dict, not
behind the fog gate, since it is a rule about taking a node rather than a description of what is on it.

**The ruling's two halves, pinned separately.** A flip leaves every row already written exactly as it was
(same pk, same state, no retraction) — and it changes what may be attempted *from that moment on*: a node
that refused a second document while one-shot takes one immediately after the flip, and refuses again once
the flag goes back, keeping the attempts it already has. The second half is the one that proves the flag is
read live rather than cached, so two rules are pinned statically the way D63 pinned `.locked` and D65 pinned
`.standing()`: **one writer** (the door, and the door's field list admits it) and **one receiver** (the flag
is only ever read off a tile, never off a submission or a claim).

**A correction to my own brief, and it is the useful part.** The obvious mutation control — drop the field
from `TILE_FIELDS` — left the static writer pin **green**, because that pin asserted a write site existed
rather than that the door admitted the field; a write site the endpoint refuses is dead code it could not
see. The pin grew its `TILE_FIELDS` assertion and the same mutation then failed it. Recorded here because
it is a lesson about static pins in this codebase and not about this field.

**One non-obvious shape worth knowing.** The flag's readers take it off the tile **instance they are
handed**, not off a fresh query. That cost the first run of the live-read pin (the fixture held a stale
instance after an HTTP flip) and it is noted in §49.3 rather than fixed: every caller today fetches the node
for its own request, so there is no defect — but a future caller holding a tile across a flip will read the
old value.

**Corrected in place, not rewritten:** the model's `is_repeatable` comment (which claimed it is set at
creation and that `hex_edit_service` cannot set it — neither was true), §44.2's `unclaim_tile` paragraph
(wrong since D65) and §44.4's *"none of it is written … still one line away"* (wrong since D64a/D64b/D66).

**Counts, measured.** `spacemarches` **1527 → 1542 OK (expected failures=1)**, `--parallel auto`, 54s;
+15 pins in a new `spacemarches/test_hex_curate_repeatable.py`. `makemigrations --check` clean at **0039** —
no migration, the column is D62's. Four controls, one mutation at a time: `isinstance(value, int)` → 2
subtests, the field dropped from `TILE_FIELDS` → 12 pins, the payload field fog-gated → 2, `_live_submission`
no longer asking the flag → 2.

**Next.** Curation and the writer are done; D62 is closed. But the QA pass found that the flag is
**settable and inert**, and that is the next thing rather than a footnote. The template reads
`is_repeatable` in **exactly two places**, both Storyteller-side (the editor's checkbox and `saveTile`),
while **four** gates in `simulspace_hex.html` decide whether a player is offered an attempt —
`claimVerb`, `documentFormHtml`, `chartFormHtml`/`canChartHere` and `suggestionFormHtml`/`canSuggestHere`
— and **none of them asks**. So a Storyteller can flip the flag, the service honours it, and the page gives
the player no way to take the second attempt. `§49.4` has the table.

Worth naming because one of those gates carries a comment that says the reason is *"the one-live-row
constraint refuses a second evidence row for this node"* — true when written, false since D62 moved the
rule out of the database and made it conditional. The gate's outcome is merely conservative; its stated
reason is stale, and a stale reason is read as a justification. **Flagged, not fixed** — it is the
rendering half, the same frontier/rep renderer work that is still open, and not a defect D66 introduced.

Also for the next session's sake: the dev database was at `0035`, not the `0039` this file carried, and
the canvas answered `500 no such column: is_repeatable` until `migrate` ran. `§49.5`. Rep stays held;
nothing has been pushed.

## §36. Checkpoint — 2026-12-14: the web board's last reach, and two measurement findings (D67–D69)

`main` is at `98b55a6`; `origin/main` is `e4b9980`; `origin/production-readiness` is `de38d16` — the
promotion the user asked for earlier this session. **Nothing else has been pushed.** Rep stays held.

**D67 — the repeatable node reaches the player** (`e965477`). The four gates of §49.4 now ask the flag, and
two of them were never renderings: they are the client's half of `_refuse_rival_kind`, which refuses a chart
while a live suggestion stands and refuses the rival kind *without reading the flag*. So the widening is
**not** `|| tile.is_repeatable` — the client gates on `my_open_kinds`, a new derivation of what this viewer
already has standing, shipped on the payload and **not** on the rail (`loadRail()` is a fetch, so a
rail-based guard is best-effort while the page is slow; §50.4 corrected in `de38d16`). The same predicate
closed an already-reachable offer-and-refuse: a chart on an empty frontier node leaves the node empty, so the
suggestion box had been offered since D61 and refused by the server. The visible half is one label — "Mark
again" — with the take-back as its own control. Nothing names the flag to players, and that is a recorded
choice enforced by the enumerating pin.

**D68 — the window's grace period is drawn** (`32a33f9`). `window_ends_at`, and nothing beside it: no derived
`is_open` (§31.2 — expiry decides nothing), static rather than ticking (D43), and the "nothing happens at
expiry" sentence inside the same string as the number, because an advisory that reads as a lockout is worse
than none. The consequence is still unbuilt; that is `advance`/D44b.

**D69 — the front line is drawn** (`98b55a6`). The two things worth carrying forward are measurement
findings, not code.

**The law stated itself wrongly.** `frontier_tiles` paraphrased its rule as "one of its neighbours is fogged
and another is not" — a mixed neighbourhood. The code tests each edge and adds **both** endpoints, so the
centre of a fresh `goals_map` board (all six neighbours fogged) is on the line. Nothing noticed while the
frontier was read-only; drawing it put a ring on a cell the prose excluded, which is exactly the kind of
thing a new rendering surfaces and a new reader does not. Corrected in place.

**The claim clause does not bite on the ordinary path, so the line is solid.** My own brief *and* my first
cut of the comments both said the drawn line "has gaps by design". Marking a node unlocks its fogged
neighbours — "Unlocked 6 adjacent mission node(s)" — so a marked node leaves the **line**, not merely the
frontier. Measured: fresh board, line = centre + ring 1 (7); mark the centre, line = ring 1 + ring 2 (18)
with the centre on neither. The gap needs the one path that puts a held tile beside fog again — a Storyteller
re-locking a node (measured 18 → 17) — and that is the case the clause exists for. The mark is a ring per
cell rather than a joined stroke partly because of this: the frontier is a set, not a walk, so an unmarked
cell costs nothing to draw where a hole in a stroke would need explaining.

**Counts, measured.** `spacemarches` **1856 → 1893 OK** (skipped=1, expected failures=1), `--parallel auto`,
72.2s, exit 0. +16 pins in `test_hex_repeat_render.py`, +7 in `test_hex_window.py`, +14 in
`test_hex_frontier_render.py` plus the mirror pin in `test_hex_layout.py`. `makemigrations --check` clean at
**0039** — no slice added a column. Controls one mutation at a time: 3, 3 and 5, all biting.

**A control lesson, since it nearly passed as evidence.** D69's fifth control target was named wrongly, so
the subprocess "failed" on an import error and the script reported a pin that bit. Every control target was
re-run green *before* mutating after that. Same shape as D66's `TILE_FIELDS` lesson: a control that fails
for the wrong reason is not evidence, and a control harness that reads only an exit code cannot tell the
difference.

**A dev-board note.** ZXEYHV was given `window_hours=48` and a chart on its front line so D68's notice and
D69's rings had something to draw; the board also now carries that "Window probe" chart. Dev DB, disposable —
and production's DB is separate and manual, so nothing here reaches prod.

**Next.** §50.5's list, unchanged: rep (D44.1), advance (D44b), the player-facing chip, D52's partitioning,
Q47, and Discord — where `window_hours` is still not passed and none of these four surfaces has a bot-side
shape. The user's "leaving Discord for later" still stands. Retire the dev server on `:8811` when the session
ends.
