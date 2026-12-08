# The Mesh App (Hex Bingo) — topical doc

**Status 2026-12-08.** The Hex-Bingo / Simulspace Mesh App grew a site-side surface and
was re-skinned onto Eclipse Phase's Zone Stalkers sector-surveillance colours. This doc holds
the brief that preceded the work, the decisions taken with the user, and what was deliberately
left alone. History lives in `docs/hex-bingo-handoff.md`; the index is `docs/README.md`.

---

## 1. What exists (verified 2026-12-08, before this pass)

Confirmed against the code, not memory:
- **Models** (`spacemarches/models.py:1749+`): `HexCategory`, `HexChallengeItem`
  (`xp_value`, `difficulty` 1–4), `HexSession`, `HexParticipant`, `HexTile`,
  `PlayerCategoryProgress` (`xp_points`, `highest_tier_cleared`). Migration `0025`.
- **Rules** (`spacemarches/services/hex_engine.py`): pure engine, shared by bot and web.
  `create_hex_session` places challenges by **weighted random** (`_score_candidate`).
- **Geometry** (`spacemarches/services/hex_layout.py`) — one palette/geometry module, but
  `hex_ring` / `generate_axial_coords` are **also redefined in `hex_engine.py`** (two copies).
- **Renderers**: `hex_renderer.py` (Pillow PNG, Discord), `hex_svg.py` (server SVG, web).
- **Web** (`spacemarches/hex_views.py`, `urls.py:168-172`): `api_hex_session` (GET),
  `api_hex_claim` (POST), `api_hex_tile_update` (POST, ST), `api_hex_mastery` (GET),
  `hex_canvas` (GET). **All `@login_required`.**
- **Canvas** `spacemarches/templates/spacemarches/simulspace_hex.html`.
- **Bot** `spacemarches/services/discord_bingo.py` + `run_discord_bot.py` (`/bingo …`).
- **Seed** `seed_hex_bingo.py` (4 categories × 4 tiers, idempotent).
- **Admin** `spacemarches/admin.py` (`HexCategoryAdmin`, `HexChallengeItemAdmin`).
- **Tests** `spacemarches/test_hex_bingo.py` — 30 OK.

Verified now: `manage.py check` clean; `makemigrations --check --dry-run` no changes;
`test_hex_bingo` **Ran 30 tests, OK**.

## 2. What was missing (precisely)

1. **No site entry point.** The app is reachable only if you already know `/hex/<CODE>/`.
   The portal and nav never mention it; the only web listing is the Django admin.
2. **Sessions could only be created by Discord** — `create_hex_session` called from exactly
   one place (`discord_bingo._create_session_async`). No web form.
3. **Challenges could not be chosen** — placement was random weighted selection; a
   Storyteller could not say which challenges filled the board.
4. **No way to add a challenge from the site** — only the admin.
5. **`_is_storyteller` was `created_by_id == user.pk`**, spelled in the view (a role
   predicate outside `services/`), and unreachable for bot-created sessions (`created_by`
   is the *linked* Discord user or `NULL`).
6. **Off-board claim on the web is an unhandled 500** — the engine `get()`s the tile with no
   bounds check; only the Discord path pre-checks.
7. **First-claim race** — `_get_or_join_participant` does an unlocked `create`; no unique
   constraint on `(session, user)`.

## 3. What the data does not support (recorded, not faked)

- **Anonymous claiming.** "Fully public" covers *view / build / pick challenges*. A claim
  writes a `TestRecord`-free progression row keyed to an identity; an anonymous browser has no
  identity here yet (there is a session-bound anonymous pattern in `claim.py`, but adopting it
  for participants is its own slice). **Decision: anonymous boards are read-only for claiming**
  (the button says so). Recorded as Q1.
- **Real-time.** No channels/websockets — a board is a page you refresh. Unchanged.

## 4. Decisions taken with the user (2026-12-08)

- **D1 — Tier names = EP Zone Stalkers sector-surveillance colours**, in the sector table's
  escalating-surveillance order: **Green → Orange → Red → White** for T1→T4. White is the
  deep-TQZ no-go, so it is the prime tier. (Zone Stalkers sector surveillance tab: White +10 /
  no-go, Green 0, Orange −10, Red −20.)
- **D2 — XP is renamed REZ**, and its scale is single digits **1→2→3→4** (one per tier).
  A claim awards the item's tier as REZ **plus +1** when it clears the next consecutive tier in
  a category (so a single award can read 5 — still a single digit). Renamed in the data too:
  `HexChallengeItem.xp_value → rez_value`, `PlayerCategoryProgress.xp_points → rez_points`.
- **D3 — Site UI (public):** a **Mesh App** hub under a new nav tab — add new challenges,
  pick which challenges populate a board, and (Storytellers) swap a tile's challenge from the
  canvas drawer.
- **D4 — Access is fully public.** Anonymous may view a board, build one, and pick challenges.
  Logged-in users additionally claim. (See §3 Q1 for the claim boundary.)
- **D5 — Mesh App is its own tab/theme**, because the Simulspace canvas area lands here later.

## 5. Non-goals for this pass

- No anonymous claiming (Q1), no real-time, no per-tile challenge *authoring* from the drawer
  (only swapping to an existing catalogue item), no image upload for challenges, no moderation
  queue (public authoring is trusted, as the forums are), no change to `simulspace_net` (still
  the knockout placeholder).

## 6. What pins it

- Tier names/colours: `hex_layout.TIER_COLORS` / `TIER_NAMES` are the single source; a test
  asserts the mapping and that the seed uses it.
- REZ: engine tests assert the base award and the +1 escalation, and that no award exceeds 5.
- Public access: tests assert anonymous GET of hub + canvas + API 200s, anonymous POST of the
  builder 302→? (allowed), and that claim still refuses an anonymous caller.
- Selection: a test that a builder placing items fills matching tiers and reports unplaced ones.
- Guard: a test that an off-board claim returns 400, not 500.
