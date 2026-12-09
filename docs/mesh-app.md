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

---

## 7. Slice 2 — the shared board (2026-12-08)

Answers given by the user, kept here so the record carries them:

- **D6 — Live seeding is a step, not a gate.** The catalogue is never pushed by a migration.
  Production had zero entries because `seed_hex_bingo` was never run there: migrations
  `0025`/`0026` carry no data, and the deploy ran only `check --deploy`, `collectstatic`,
  `migrate`. Keep content in the command (a data migration would not re-apply later edits to
  the catalogue), and write the command into `docs/ec2-deployment-guide.md` so "challenges
  exist on live" is a recorded step.
  - **Amended the same day — my first attempt was wrong.** I wrote the command into the deploy
    *sequence*, and that script is run often to bring the server up to date. Every seed
    (`seed_hex_bingo`, and the four already there: `seed_ep2_data`, `seed_lifepath_data`,
    `seed_meshnet_data`, `seed_narrative_conditions`) resolves rows with `update_or_create`, so
    a routine deploy would silently overwrite anything edited in the admin — a title, a
    description, `difficulty`/`rez_value`, `sort_order`, and even `is_active`, which admin has
    in `list_editable`. All five now live in §3.1 of that guide as a **one-time content
    bootstrap, explicitly not a deploy step**, with the cost recorded: content loaded only by a
    command stays empty on a server nobody ran it on, so the load is a deliberate act.
  - **Resolved in code, same day.** Documentation alone was the wrong fix: the user authorised a
    code change, so `seed_hex_bingo` grew a **`--create-only`** flag — `get_or_create` with
    defaults, so it creates absent rows and never modifies one that exists. That makes the call
    safe in a routine deploy, and it is back there (step 4 of `docs/ec2-deployment-guide.md` §3),
    so a new challenge reaches a live server on the next deploy while an edited title, tier or
    `is_active` is never rewritten. The default mode stays destructive on purpose
    (`update_or_create`), pinned by `test_default_run_refreshes_edited_rows`, because a
    deliberate re-run *should* refresh the catalogue.
  - **All five seeds now carry `--create-only` (2026-12-08c).** The other four
    (`seed_ep2_data`, `seed_lifepath_data`, `seed_meshnet_data`, `seed_narrative_conditions`)
    gained the same flag, so all five sit in the deploy sequence and a content-only change can
    ship with a deploy instead of waiting for a deliberate load. Each is pinned twice in its own
    test module — an edited row survives the additive run, and a deleted row is still restored —
    plus a refusal for a flag pair that has no meaning (`--create-only` with
    `--overwrite-custom`, `--create-only` with `--prune`). The plain forms stay in §3.1 of the
    deploy guide, because "fill the gaps" and "republish everything" are different intentions
    and only one of them is safe unattended.
- **D7 — Non-knockout boards are shared.** `bingo_standard` and `goals_map` become
  per-participant boards: a tile is not owned, it is marked complete by each member *for
  themselves*. Knockout keeps its single `owner` — contention (contested / burned) is its whole
  mechanic and needs one.
- **D8 — A mark's identity may be an account or a Discord user**, tracked by
  `discord_user_id`, and attached to an account if that member later registers and links
  (through the existing `DiscordLink` path).
- **D9 — You may retract your own mark.** Other people's marks are untouched. An achieved
  **bingo is not retracted** — it is a record of what happened, the same rule the rail uses.
- **D10 — Bingo is plural.** A participant earns a bingo for each pattern finished: an axial
  **line**, a **full tier**, and the **full board**. The board never flips to Complete; it is a
  standing tracker a community keeps using.

### Data (migration `0027_hex_shared_board`)

- **`HexTileClaim(tile, participant, claimed_at)`**, `unique(tile, participant)` — one person's
  own completion of one field. The source of truth on a shared board.
- **`HexBingo(participant, kind, detail, achieved_at)`**, `unique(participant, kind, detail)` —
  an achieved pattern; `kind` ∈ `line | tier | board`, `detail` = the tier number for `tier`.
- `HexTile.owner` is **knockout-only** now. On a shared board it stays `NULL` and the tile keeps
  `state="open"`; counts, not ownership, are what the cell shows.

### Non-goals for slice 2

Anonymous marking (neither account nor Discord), the Incremental mode, real-time.

## 8. Open questions

- **Q1 — Anonymous marking.** *Answered for now:* signed-in **and** Discord only. A browser with
  no account and no Discord link reads the board but cannot mark it. Still open for a later pass
  (`claim.py`'s session-bound pattern is the natural fit).
- **Q2 — Merging Discord progress on link.** Linking attaches the member's **marks**
  (`HexParticipant` rows) and merges their **REZ** per category. The rule taken is *sum the REZ,
  union the completed items, keep the higher tier*; revisit if a link ever crosses two
  established accounts.
- **Q3 — The Incremental mode.** A board that grows: as fog is charted more tiles randomise in,
  and the board can expand. Not designed; needs its own brief.
- **Q4 — Tile fill at a glance.** A shared cell shows a **count of completions** and tints in the
  viewer's own colour when they have marked it. A pips-and-avatars reading was considered and not
  built.

## 9. Slice 2 as built

- **Shared modes** are `bingo_standard` + `goals_map` (`hex_engine.SHARED_MODES`). On a shared
  board `claim_or_knockout_tile` creates a `HexTileClaim` instead of setting `owner`; a second
  member's mark is a second row, not a refusal. Knockout is untouched.
- **`unclaim_tile`** removes the caller's own row; nothing else changes (the REZ already awarded
  stays — a mark is a board fact, the REZ is a progression fact).
- **`check_bingos`** reports the patterns a participant has finished (`line` / `tier:N` / `board`)
  and writes `HexBingo` rows, idempotent per `(participant, kind, detail)`.
- **REZ is awarded once per item per person on a shared board** (`first_only=True`),
  so retract-and-re-mark cannot farm it. Knockout keeps awarding per claim.
- **Sugar:** `_has_axial_line` is the line test shared by `check_axial_win` (knockout, owner-based)
  and `check_bingos` (shared, claim-based) — one rule, two readings.
- **API:** `api_hex_claim` takes `action` (`claim` | `unclaim`). Tile payloads carry
  `claims: {count, mine, names}`; the session payload carries `shared_board` and `viewer_bingos`.
- **Canvas:** the server SVG and the JS both draw a count badge and tint the cell in the
  viewer's colour when they have marked it; the drawer lists who has cleared the field and offers
  **Mark complete / Unmark**. Bingo badges show the viewer's earned patterns.
- **Discord identity:** `hex_service.attach_discord_identity(user, discord_user_id)` adopts
  Discord-backed participants (and merges REZ) onto the account, and is called from
  `dossier_service.complete_discord_link` — the one place an identity is created.
