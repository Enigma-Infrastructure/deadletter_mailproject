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

## 10. Slice 3 — editing a board, and a label that fits (2026-12-09)

Reported by the user after using a board: (1) a board cannot be changed once created — not even
deleted; (2) the text inside a hex spills outside it instead of wrapping; (2.1) the coordinate line
is sitting in the middle of the hex where the label needs the room.

### What exists (verified against the code, 2026-12-09)

- **One Storyteller predicate**, `hex_access.is_storyteller` (`services/hex_access.py`): the board's
  creator, **or** a code standing in the caller's own Django session (`hex_storyteller_codes`,
  granted at build time, capped at 50). No other way to hold authority.
- **A tile-state override already exists**: `api_hex_tile_update`
  (`POST /spacemarches/api/hex/<code>/tile/`, `hex_views.py`) sets `HexTile.state` for a Storyteller
  — but the drawer only offers it on `goals_map` boards (`storytellerTogglesHtml` requires
  `IS_GOALS_MAP && IS_STORYTELLER`, and so does the "Storyteller" badge).
- **`HexTile.custom_title` / `custom_body_md` exist and are already served** (`models.py`, and
  `_tile_payload` sends them to the drawer), but **nothing writes them** — no view, no form, no
  endpoint. A tile's content is whatever the builder placed.
- **Nothing board-level**: no rename, no status change, no delete, no grid change, nothing on the hub
  card either (it prints "yours" and offers no action). `HexSession.title`/`status` are only settable
  through `hex_engine.create_hex_session`.
- **The hex label is truncated by character count, not by width** — `trunc_text(label, 18)` at
  `font-size = max(10, size * 0.26)`, centred at `cy + size * 0.42`, in **both** `services/hex_svg.py`
  and the template's JS (`buildSvg`). No measurement, no wrap, no shrink: at `size ≈ 40` the label can
  be ~95px wide where the hex is ~60px.
- **The Discord PNG already measures and truncates to the hex's width** (`hex_renderer.py`,
  `_truncate(draw, label, title_font, hsize * 1.72)`) — so the web is worse than Discord for the same
  board, and the two disagree.
- `hex_svg.py` **escapes the title and then truncates it** (`html.escape(...)` → `trunc_text(..., 18)`),
  so a long title can be cut inside `&amp;`/`&#39;` and print mojibake.
- `HexTile.clearance_required` is stored and serialized (`models.py:1976`, `hex_views.py:74`) and is
  read by **no rule and drawn by no surface** — a display field with nothing behind it.

### What the data does not support

- There is **no staff escape hatch**: `HexSession`, `HexTile` and `HexParticipant` are not registered
  in `spacemarches/admin.py` (only `HexCategory`/`HexChallengeItem` are). A board whose authority is
  lost — built anonymously, session since cleared — is currently unreachable by anyone (Q5).
- A board with claims cannot be *un*-claimed in bulk; every mark is its own append-only row, and D9
  says an achieved bingo is never retracted. So "delete" cannot honestly mean "unsay this".

### Decisions (the user chose these, 2026-12-09)

- **D11 — A board has a Storyteller and named co-Storytellers ("stewards").** `HexSteward(session,
  user)` with `unique(session, user)`. `hex_access.is_storyteller` is still the one predicate and now
  answers for stewards too (a steward may edit the board and its hexes). **Managing the steward list
  is the owner's alone** — the creator, or the holder of the session grant — so a steward cannot
  promote others or remove the owner.
- **D12 — Deleting a board is archiving it.** `HexSession.status` gains `archived`: the hub stops
  listing it, the URL and the whole board stay readable, and nothing is dropped — every claim, bingo
  and REZ record survives, which is what D10 already promised ("a standing tracker"). The Storyteller
  restores it by setting the status back. An archived board refuses *moves* (the engine's existing
  `status == "complete"` refusal grows to include it): it is a record, not a game.
  *(As built: an `archived_at` timestamp rather than a status value — see "As built" below. The
  intent is unchanged; the field is what was wrong.)*
- **D13 — A label is wrapped and shrunk to fit inside the hex.** Up to **3** lines, font stepped down
  from `0.26 × size` to a floor of 7px, each line budgeted from the hex's real chord width at that
  line's height; only when the floor still cannot fit does the last line take an ellipsis. The
  coordinate line moves **up under the tier name** (the user's 2.1) so the middle band belongs to the
  label. One contract in `hex_layout.py`, mirrored by the template JS, measured exactly by the PNG.

### Non-goals for this slice

- **`clearance_required` stays uneditable** — nothing reads or draws it, and an editor for it would
  promise a rule that does not exist. It is recorded here rather than wired into a form.
- Adopting a board with no creator (Q5), real-time collaboration, undo, a board-level REZ ledger,
  permissions beyond "Storyteller / steward / everyone else".
- Anonymous editing: an anonymous creator keeps the session grant they already have (the browser that
  built the board), and nothing more.
- A user directory or search for the steward picker: usernames are typed in by the owner, resolved
  exactly, and an unknown name is refused by name. Leaking a user list to a board panel is not a
  price worth paying for a convenience.

### What will pin it

- Access: a steward may edit, a stranger may not (403 JSON, not a redirect), and a steward may not
  touch the steward list.
- Board: rename and archive → the hub hides it, the URL still renders it, a claim is refused; restore
  puts it back in the hub.
- Tile: a swapped challenge reaches the drawer payload **and** the SVG; a custom title/body reaches
  both; a tier change moves the border colour; fog works on a shared board.
- Grid: `add_ring` grows the board and places real challenges; `remove_ring` refuses while the outer
  ring carries a mark, and is allowed once it is clean; `reshuffle` leaves claimed/contested/burned
  tiles exactly as they are. *(The reshuffle pin lapsed with the feature — it was not built; see
  "As built" below.)*
- Label: as many lines as the cell has room for (D19/D23 — the ceiling is `label_line_ceiling`,
  not a constant), every line inside the hex's chord width at its own height, escaping
  applied *after* wrapping (no `&am`), and the coordinate line above the label block. The JS mirror is
  pinned by a test that reads the constants out of the template next to a comment naming
  `hex_layout.py`, because the browser is where that half is verified.

## 11. Open questions (slice 3)

- **Q5 — A board nobody owns.** A board built anonymously, whose browser session is gone, has no
  Storyteller and no steward and cannot be edited by anyone (not even staff: the hex models are not in
  admin). Options: register the hex models in admin; let any signed-in user *adopt* a creatorless
  board; a management command that names its first steward. Decided by the user; not built.
- **Q6 — What a steward may not do.** D11 gives the owner the steward list. Everything else a
  Storyteller may do, a steward may do — including archiving the board and re-dealing the grid.
  If that turns out to be too much, the split to make is per-action, not per-role.

## 12. As built — 2026-12-09 (slice 3)

Three things the build settled that §10 had left open:

- **D12 landed as `HexSession.archived_at`, not a `status` value.** The plan said *"`status` gains
  `archived`"*; building it showed that was the wrong shape. Archiving must not say what the board
  *was*: a `complete` board archived for tidiness has to come back `complete`, and one status field
  cannot hold two answers. `archived_at` (nullable) freezes the board without moving the status
  machine; `HexSession.is_archived` reads it, and **`hex_engine.move_refusal()` is the single
  answer** to "may anything move on this board" (archived *or* complete), asked by every claim path.
  Board **edits** are gated separately by `hex_edit_service`, because an archived board allows
  exactly one edit: restore.
- **The grid gained a real implementation: `hex_engine.resize_grid()`.** `add_ring` / `remove_ring`
  did not exist in any form — tiles were placed once, at creation, and nothing had ever moved them.
  `resize_grid` adds or drops whole rings and **re-reads every ring's tier** as it goes:
  `map_ring_to_difficulty` normalises the ring by the *current* radius (ring 1 is tier 2 on a
  radius-2 board and tier 1 on a radius-3 one), so leaving the old rings alone would leave a board
  that reads as two different builds. It fills new tiles with `_pick_challenge`, the same helper
  `create_hex_session` uses — a second placement rule is how two boards in one campaign end up
  weighted differently. A ring carrying anybody's mark is **refused, not dropped**: a player's claim
  lives on its tile. The radius cap moved into the engine as `MAX_GRID_RADIUS` and the builder
  borrows it, so there is one number rather than two.
- **`reshuffle` was not built.** §10 listed it beside add/remove; the answer to Q2 was *"Grid (add /
  remove tiles)"*, and re-dealing challenges over a board that already carries marks is a different
  question from shaping the grid. Recorded here rather than quietly shipped.

Endpoints — every one gated **in the service**: `hex_edit_service` asks `hex_access.is_storyteller`
before it writes, so an endpoint that forgets to ask cannot be walked through.

| endpoint | body | notes |
|---|---|---|
| `POST /spacemarches/api/hex/<code>/update/` | `{action: rename\|status\|archive\|restore, …}` | one action per request, so a body carrying several intentions can never half-apply |
| `POST /spacemarches/api/hex/<code>/tile/` | `{q, r, …fields}` | extended: `custom_title`, `custom_body_md`, `target_difficulty`, `state` — for **every mode**, not only `goals_map`. Fields the body does not send do not move; `clearance_required` is refused by name (no rule reads it). |
| `POST /spacemarches/api/hex/<code>/grid/` | `{action: add_ring\|remove_ring}` | returns a fresh board payload so the canvas redraws |
| `POST /spacemarches/api/hex/<code>/stewards/` | `{action: add\|remove, username\|user_id}` | owner only — stewardship cannot promote itself |

**What pins it:** `spacemarches/test_hex_edit.py` (**37**) and `spacemarches/test_hex_layout.py`
(**20**) — access and refusal codes, the archive/restore round trip with the hub hiding it, a frozen
board where the engine and the edit service give the same answer, the grid's add/refuse/shrink, the
steward list's owner-only rule (including that removing a steward actually removes their authority),
the label's line ceiling and chord fit checked against the **rendered SVG**, escaping applied after
wrapping, and a parity test that reads the JS constants back out of `simulspace_hex.html` next to the
comment naming `hex_layout.py`. Browser check 2026-12-09 on the local dev server: a reader built a
board through the public builder, renamed it, grew R1 → R2 (7 → 19 nodes, zero console errors), gave
a node its own title and watched the cell redraw as `Ghost / in the / ducting`, then archived it
(confirm dialog → banner, manage panel gone) and restored it.

## 13. Brief — a selector id that reads, and tiers that respect supply (2026-12-09d)

Asked for in conversation, written down before any code (the house rule: a plan that lives only in a
chat is not a plan). Two requests, and a third thing the data turned out to say.

### 13.1 What exists (verified)

- **Geometry.** `services/hex_layout.py` owns `hex_ring(q, r)` and `generate_axial_coords(radius)` —
  the latter is a **row-major walk of the axial rectangle, not ring order** — and
  `axial_to_pixel(q, r, size)` lays hexes out pointy-top with **y increasing downward**, so `r`
  grows southward and the six neighbours of the centre sit at east `(1,0)`, north-east `(1,-1)`,
  north-west `(0,-1)`, west `(-1,0)`, south-west `(-1,1)`, south-east `(0,1)`.
  `AXIAL_DIRECTIONS` in `hex_engine.py` starts at east and runs **counter-clockwise** on screen.
  There is no clockwise order anywhere, and no reader-facing identity for a tile.
- **Tier bands are pure geometry.** `hex_engine.map_ring_to_difficulty(ring, radius, profile)`
  normalises the ring by the board's radius and cuts at 0.25 / 0.55 / 0.85 (`outward` = hard
  outside). Per-ring demand, and what a board of each radius needs:

  | radius | tiles | needs |
  |---|---|---|
  | R1 | 7 | 1 Green, 6 White |
  | R2 | 19 | 1 Green, 6 Orange, 12 White (no Red band at all) |
  | R3 | 37 | 1 Green, 6 Orange, 12 Red, 18 White |

- **Supply is what the seed happens to hold — corrected 2026-12-09e.** Measured on the seeded dev
  DB: `HexChallengeItem` has **4 active rows per difficulty** (one per category × 4 categories) — 16
  in total. **This brief first treated that as the production supply, and it is not**: the user's
  correction is that content scales — bands must scope to **radius 16 and beyond**, for Simulspace,
  hacking maps and TQZ rolltables. The measurement stays on the record as *why the holes appear
  today* (R1 needs 6 White and the seed holds 4; R3 needs 18 White **and** 12 Red from 8), not as a
  claim about what a board may need.
- **What the geometry asks of a board, once the cap is real.** At the cap the brief now designs for:
  R16 = **817 tiles** in four bands — Green rings 0–4 (61 tiles, `Green-A`…`Green-BI`), Orange rings
  5–8 (156, …`Orange-EZ`), Red rings 9–13 (330, …`Red-LR`), White rings 14–16 (270, …`White-JJ`).
  R4 already spans a band across two rings (Green rings 0–1, 7 tiles); R8 is 217 tiles. So the
  lettering is the *band size* problem, not the ring-size one.
- **What happens today when the pool runs out.** `_pick_challenge` is a *soft* weighted pick over
  every not-yet-used item (exact tier 12.0, ±1 3.5, anything else 0.5), so a short band silently
  drifts to neighbouring tiers while its `target_difficulty` — the label — stays where the geometry
  put it. When all 16 items are used the tile is created with **no item**, and `HexTile.label`
  (`models.py`) renders the placeholder `"Node (q,r)"`. Measured: the one R2 board in the dev DB has
  **3 empty tiles**; an R3 board would have **21 of 37**.
- **The reader is shown a machine value.** The raw axial pair is drawn by all three renderers —
  `services/hex_svg.py` (`({tile.q},{tile.r})` beside `COORD_OFFSET`), `services/hex_renderer.py`
  (same string through Pillow), `templates/.../simulspace_hex.html` (the JS mirror) — and the
  placeholder title spells it out again. House rule *never emit a raw uid or server value to a
  reader*; this is that rule being broken in the one place it was inherited rather than written.
- **`target_difficulty` is a rule, not a skin.** `check_bingos` (`hex_engine.py`) defines "the full
  **<tier>** bingo" as *every tile whose `target_difficulty == tier`*, and writes
  `HexBingo(kind="tier", detail=str(tier))` — append-only. So moving a tile's tier changes what a
  *future* tier bingo means, and every already-earned one stays as it was earned.

### 13.2 What is missing precisely

1. A tile has no human identity: nothing names a hex in a way a player can say out loud, and the two
   values that do appear (`(q,r)`) are the server's own coordinates.
2. Tier assignment cannot see supply. Bands are geometry; scarcity is invisible; the leftover tiles
   are not even labelled as leftovers.

### 13.3 What the data does not support

**No placement rule can fill a board whose content does not exist yet.** 37 tiles against 16 items at
R3; 817 against 16 at R16. Even a perfect degrade (White → Red → Orange → Green) runs out — the outer
bands at R3 alone ask for 30 tiles out of 8 items. **Decided (Q7): no repeats, ever.** So the
decreasing supply is answered by *content*, not by arithmetic: a tile with nothing to carry becomes
**fillable** — a Storyteller or a player writes what is there ("chart it"), and the band label
follows whatever actually lands (Q8). That is a second feature with its own brief (§14), and it is
the reason this one must not solve the shortfall with repeats.

### 13.4 The proposed rule (to settle, not built)

- **D14 (decided 2026-12-09f, built in §13.8) — a selector id: `<Tier>-<Letter>`, e.g. `White-C`.** One function in
  `hex_layout.py`, derived at read time (never stored), read by the SVG, the PNG and the template's
  JS exactly as the label-fitting contract is. Letters begin at the **north-east corner of the
  band's innermost ring** — for a band that is one ring, that ring; the centre is its own single
  tile — and run **clockwise on screen**, continuing **outward ring by ring** when a band spans
  several rings. Past `Z` the sequence continues spreadsheet-style (`AA`, `AB`, …), which is what the
  request's `A → Z → ZZ` reaches for. *Consequence to accept:* a grid resize re-tiers the surviving
  rings (already true) and therefore **re-letters them**, so a selector id is a position label, not
  an identity — a claim, a TestRecord or a `HexBingo` never references it.
- **D15 (decided, built in §13.8) — the scarcest tier is placed, not sprayed.** Within a band, the tiles that get
  the band's own tier are chosen **corners first — the positions farthest from the centre — then the
  largest remaining gaps, recursively**, so a scarce tier is spread evenly and sits on the
  hardest-to-reach hexes rather than wherever the shuffle landed. When the tier's supply is spent the
  rest of the band **becomes the next tier down** (Red for a White band, Orange for a Red one), not
  an unlabelled hole. Generalised: every band boundary is placed by the same rule, which is what the
  request means by "the same strategy for the border between other colours".
- **D18 (decided, built in §13.8) — the degrade is one step, per border, not a fall to the bottom.** The first
  draft of D15 cascaded a band's leftovers through every lower tier, and the arithmetic shows why
  that is wrong: at R1 the outer ring would drop 4 → 3 → 2 → 1 and come out **Green at the farthest
  corner of the board**, which is the opposite of what "fill with Reds once the Whites run out"
  means. So a leftover of band *t* joins **band *t−1* only** — White → Red, Red → Orange, Orange →
  Green — and if that band has nothing either, the tile keeps its own band and says
  `Unassigned` (D16): an uncharted White position, not a Green one. *This also keeps
  `test_create_session_reports_unplaced_selection` true on its own terms: a radius-1 board's
  outer ring falls to Red, not into the single Green tile, so two Green selections still cannot
  land.*
- **D16 (built in §13.8) — a tile with no content says so, and can be filled.** If no catalogue item is left, the
  tile is named `Unassigned` beside its selector id — never a coordinate — and it is *fillable*:
  the content can be written into it by hand ("chart it", §14). Nothing emits `(q, r)` to a reader
  after this.
- **D17 (decided 2026-12-09f, built in §13.8) — the cap rises to 5, and the letters are sized beyond it.**
  `MAX_GRID_RADIUS` goes from 3 to **5**: R4 gives the first multi-ring band (Green over rings 0–1,
  7 tiles) and R5 the first band needing two letters (Red rings 3–4 = 42 tiles → `Red-A`…
  `Red-AP`; White is ring 5 = 30 → `White-A`…`White-AD`). The sequence itself is **bijective
  base-26** — `A`…`Z`, `AA`…`ZZ`, `AAA`… — so the request's "A → Z → ZZ" is exactly this (its 702nd
  letter is `ZZ`), and a 330-tile band would end at `Red-LR`. Nothing in the rule is tied to the
  cap; raising it to 16 later is a constant plus its renderer (Q11).

### 13.5 Decisions to settle (options, and who decides)

- **Q7 — CLOSED 2026-12-09e: no repeats.** A catalogue item is placed on **one tile of one board,
  once**. The shortfall is answered by content, not duplication: hexes will be able to **ingest
  submitted data** (answering a question, documenting a story, suggesting a new Hex), and the
  charting path of §14 is how a `Unassigned` tile is filled. This keeps a bingo line walkable only by
  doing the objectives, and keeps REZ earned once per deed.
- **Q8 — CLOSED 2026-12-09e: the label follows the challenge.** A band that runs out **becomes the
  next tier down** — those tiles are Red, they are drawn Red, they are named `Red-G` — so the colour,
  the name and what a tier bingo counts all agree. Consequence, on the record: `check_bingos` then
  counts a smaller White band and a Red band that the geometry alone would not have made, and a tier
  bingo already earned keeps the meaning it was earned with (`HexBingo` is append-only).
- **Q9 — CLOSED 2026-12-09f: the cap goes to 5 this slice, not 16.** (D17 amended below.) R4 is
  the first multi-ring band and R5 the first board the current whole-board renderer still draws
  honestly (91 tiles); the climb to 16 rides with the slice that builds band rendering. The naming
  and placement rules are written radius-independent, so that raise changes a constant and nothing
  else.
- **Q11 — CLOSED 2026-12-09f: draw as-is, at R4–R5 only.** The ~8,000-element page and the ~6000×
  5,000 px attachment stay a later problem because the cap keeps them out of reach. The trigger to
  reopen it is the cap moving past 5: a cap the canvas cannot draw is not a cap, it is a hang, so
  `MAX_GRID_RADIUS` above 5 must arrive with a band/viewport renderer or not at all.
- **Q11 — REOPENED AND CLOSED AGAIN 2026-12-10n (D37), on its own terms.** The cap moved to 7, which
  is exactly the trigger written above, so the canvas was measured at 6 and 7 first: there is **no
  hang** (R7: 126 KB of SVG, 511 `<text>`, 169 groups, 0.03 s to build; the PNG 122 KB, 0.67 s), and
  the failure was legibility instead — the fixed 800×820 box squeezed an R7 board to 27.17-unit
  cells and 7 px labels. The renderer that arrived is not a viewport *band* renderer but the cheaper
  thing that does the same job here: **the box became a floor** (`hex_svg.MIN_CELL_SIZE`, the cell a
  radius-5 board gets) and the canvas grows instead of the cells shrinking, with the page scrolling
  and a zoom control. That is a change of *answer* against the same question, so the ~8,000-element
  page is still a later problem: at R7 the page carries 169 tiles and 1056×936 px of SVG, and the
  measured cost is recorded in §24.10. `docs/mesh-app.md` Q37 keeps the one renderer that was left
  behind (the Discord bot's square PNG).
- **Q12 — the letter sequence: decided (engineer).** Bijective base-26 (`A`…`Z`, `AA`…`ZZ`, `AAA`…),
  starting at the band's innermost-ring north-east corner and running clockwise on screen, outward
  ring by ring. This is the request's own `A → Z → ZZ`; the alternative (restart per ring) would give
  two tiles the same name on a multi-ring band and cannot be what was asked for.
- **Q10 — CLOSED 2026-12-09f (engineer): `hex_layout.py`, derived.** A pure function next to the
  geometry it sorts by, mirrored by the template's JS the way the label contract already is, so the
  three renderers cannot drift without a test failing. The model-property route would put the
  sorting rule in `models.py`, where no renderer can see it, and the stored route would need a
  migration to change the rule and would make a resize rewrite rows.

### 13.6 Non-goals for this pass

Coordinates stay in the API payloads and in `HexTile.__str__` — those are machine surfaces, and the
JS needs `q`/`r` to talk to the endpoints. No change to knockout rules, no re-lettering or rewriting
of stored `HexBingo` history, no second address for a tile (one name, one place). **The charting /
submission system is not in this slice** — §14 is its brief, and this slice only has to leave
`Unassigned` tiles honestly named and fillable by hand (which `api_hex_tile_update` already does).
Raising the cap to 16 (D17) is in this slice only if Q11 is answered; the naming and placement rules
are designed to be correct at any radius either way.

### 13.7 What will pin it

- The clockwise order from the north-east corner, ring by ring, at R1–R3, as a table test — and at
  R4 and R16, where a band spans rings and the walk must continue outward rather than restart.
- Band letters: `Green-A` for the centre; `Orange-A…F` at R2; `White-A…L` at R2 and `White-A…R` at R3;
  at R16, `Green-A…Green-BI`, `Orange-A…Orange-EZ`, `Red-A…Red-LR`, `White-A…White-JJ`, and a test
  that the bijective sequence passes `Z → AA` and `ZZ → AAA`.
- A resize test: after growing, the letters follow the new geometry (and the test says so).
- The placement rule with a fixed seed: corners first, then the largest gap, then the degrade — and
  that no tile is left carrying no tier at all.
- An empty tile reading `Unassigned`, and no renderer emitting `(q, r)` to a reader any more.
- The existing JS-mirror test extended to the selector function, so the three renderers cannot drift.

### 13.8 As built — 2026-12-10 (slice 4, `8bbd60d`: a name, a placement rule, and a taller cap)

All four decisions landed (D14–D18), with no migration: every part of the naming is derived at read
time, and the one stored value the placement rule uses (`HexTile.target_difficulty`) already
changed meaning in slice 2.

**The name (`hex_layout.py`, D14/Q10/Q12).** `letter_for` (bijective base-26), `clock_offset` (angle
from the north-east corner, ascending clockwise *on screen* — the renderers' own y flip is what makes
an increasing mathematical angle read clockwise), `selector_key` (ring, then that angle, then `q`,`r`
as a total tiebreak) and `selector_map(entries)` → `{(q, r): "White-C"}`. Letters are grouped by the
tier a tile **carries**, so the prefix and the letter always come from the same set and two tiles on a
board cannot share a name. `fit_selector` shrinks the font first, then shortens `White-AP` → `W-AP`
(the tier's initial is its name's first letter, so there is no second table), and only ellipsises if
even that will not fit. Probed at every radius: at R5 (hex size 36.9) the longest name on the board is
drawn at font 7 with nothing ellipsised.

**Every place a reader could meet a coordinate.** The server SVG (`class="hex-selector"`, plus
`data-selector`, the tooltip and the `aria-label`), the Pillow PNG, the template's JS (a mirror of the
fit rule only — the letters arrive in the payload, because they take the whole board), the payload
(`selector` beside `label`; `q`/`r` stay as the address the endpoints take), `HexTile.label`'s
fallback (`Unassigned`, D16), the tile editor's log lines, and three the brief had not listed:
`hex_engine`'s mark/unmark/knockout event lines, the bot's move message (`discord_bingo`), and the
drawer's eyebrow, which now shows the cell's name where it used to say "Node". A bot call for a cell
that is not on the board gets no name at all — the caller says "a cell that is not on this
board" rather than printing a pair that reads like an address.

**The placement rule (`hex_engine.placement_order` + `allocate_challenges`, D15/D18).** One function
returns the order a scarce tier hands its items out in: the six corner cells of the set's outermost
ring, clockwise from north-east, then repeatedly the cell farthest from its nearest already-chosen
cell, ties inner-then-clockwise. `allocate_challenges` runs the bands from White down, gives each
tier's candidates to its **own** positions first and only then to the positions that stepped down from
the band above, and stops a tile from stepping twice (D18). Selection items are offered before the
weighted pool and on the best positions; `_score_candidate` lost its tier delta with `_pick_challenge`
(an item is only ever offered to its own tier now), keeping the focus-track and unearned-achievement
weights.

**The bug the browser found.** The first implementation ordered the whole demand — a band's own
positions *and* the annex that stepped down into it — in one call. `placement_order` corner-picks the
outermost ring of whatever set it is given, so on a five-ring board the four Green items landed on
ring 2 and the Green band's own seven cells (rings 0–1) were left blank. Every unit test passed: the
cases that pin the corners all had fewer items than positions, so the annex never won. The browser
check read the built board's JSON and showed `Green MISSING: 7` with four Green items on Green-H…K,
tiles that are not in the Green band. Fixed by filling `own` first and the annex only with the
remainder, pinned by `test_a_bands_own_positions_are_filled_before_the_ones_that_stepped_down`, and
re-verified in the browser (the Green items are on `Green-B`…`Green-E`, the band's first four corners).
*This is the slice's most instructive mistake: a rule about "which positions" was tested only where
the two sets could not compete.*

**A resize re-deals, and says so.** `resize_grid` now re-reads each ring's band, releases every
challenge that no longer belongs to the band it sits on, and fills the bands again by the same rule
the board was built with (`allocate_challenges` is the one placement path). A challenge that *still*
matches stays where it is — verified in the browser: growing R4 → R5 moved 4 challenges and left the
inner band's four items on the same four cells. A tile that is a record keeps its challenge **and** its
tier whatever the bands now say: marked, claimed, contested or burned, or carrying the Storyteller's
own title. The report gained `reallocated` (challenges that moved — counted on the challenge, not on
the band, so the number the log prints is not a lie), `unassigned`, and the log line reads
"Grid is now R5 — 30 node(s) added, 0 removed. 4 challenge(s) re-dealt. 75 position(s) Unassigned."

**The cap is 5, from one source.** `MAX_GRID_RADIUS = 5`; the builder's radius options are the view's
`radius_choices` (the template used to spell them out as `"123"`, so the cap could move and the
builder would keep offering the old one); `MAX_RADIUS` in `hex_views` still borrows the engine's
constant. A board can be built and drawn at 91 tiles; the whole-board renderer is honest there and
`Q11` keeps 6+ out of reach until a band/viewport renderer exists.

**What the reader is told.** A board with holes says how many (`session.unassigned_tile_count`, ad-hoc
like the selection counts): "Board XJ0ELF is live. … 75 position(s) are Unassigned — add challenges to
fill them." A selection that no band can take is still reported rather than dropped — on a radius-1
board an Orange pick now has no band to land in at all, because a band may only be filled by its own
tier or by the one above stepping down (D18), and that is the honest answer.

**Not built (deliberately).** The §10 reshuffle button stays un-built: the user's scope was naming,
placement and the cap, and resize's re-deal is forced by Q8 rather than wanted for its own sake.
Charting is §14. And a Storyteller can still re-tier a tile by hand while its challenge stays put —
the tier badge, the name and the tier bingo all move together (they all read `target_difficulty`), but
the drawer will show a challenge whose own tier differs. Recorded as **Q18** below rather than fixed.

**Open questions added this slice.**

- **Q18 — should re-tiering a tile bring a challenge with it?** (a) leave it: the Storyteller's tier is
  the board's statement, and the drawer is the only place the two disagree; (b) let
  `api_hex_tile_update` accept a `challenge_item` slug so a re-tier can swap the content in one write;
  (c) warn in the drawer when the challenge's tier differs from the tile's. *Decided by the user.*
- **Q19 — a board whose pool cannot fill it.** Today a 16-item catalogue over a 91-tile board reports
  75 `Unassigned` positions after building. (a) leave it (content is §14's job); (b) cap the builder's
  radius by available supply, or refuse a build the catalogue cannot fill; (c) offer "fill with
  repeats" at build time, which Q7 closed. *Decided by the user.*

**Verification (this change set).** `manage.py check` clean; `makemigrations --check --dry-run` →
No changes; the three hex modules 167 tests OK (`test_hex_layout` 32, `test_hex_bingo` 93,
`test_hex_edit` 42); full suite `manage.py test --parallel 4` — **Ran 1454 tests in 352s, OK
(skipped=1)** (1419 at slice 3). Browser check (local SQLite, real login, dev server stopped and the
probe boards deleted afterwards): an R4 board built from the Mesh App — the Green band's own seven
cells all Green with its four items on `Green-B`…`Green-E`, and the drawer on a blank cell reading
`Green-A` / "Unassigned"; grown to R5 — 91 tiles, 91 unique selectors, no cell drawing a coordinate,
every selector inside its chord (font 7, none ellipsised), no console errors, and the band that did
not have to move did not (the inner four items stayed on the same four cells, every challenge's tier
still matching its tile); removed back to R4 — "Grid is now R4 — 0 node(s) added, 30 removed. 28
challenge(s) re-dealt. 45 position(s) Unassigned.", where the 28 counted band changes and was fixed
to count challenges (the grow-back then read "… 30 node(s) added, 0 removed. 4 challenge(s)
re-dealt. 75 position(s) Unassigned."); the bot's message and the three event lines name the cell.
*Two more finds came out of the same read-through after the suite was green: the bot's off-board
fallback printed the raw axial pair at a reader (D16 forbids it — the helper now returns no name and
the caller supplies its phrase), and `resize_grid`'s no-op branch returned four of the report's six
keys (a caller reading `report["unassigned"]` would have raised `KeyError` on a request that changed
nothing — and pressing "Add outer ring" at the cap answered "choose a radius between 1 and 5", so
`edit_grid` now refuses at each end in the reader's own terms). Both are pinned.*


## 14. Brief — charting a hex: content a player can write, and rep for getting it wrong (2026-12-09e)

Q7's answer created this feature: a hex with no catalogue content is not a hole to be filled by
repeats, it is **territory to be charted**. The user's sketch, sharpened:

> A tile found with nothing can be **charted** — the player (or Storyteller) writes what is there:
> an answer, a scene, a story, a suggested new Hex. The community rates the charting. Chart a
> "White zone" and the community decides it was really Orange, and you **lose `X` rep, where `X` is
> the REZ that tile paid you** — you keep the experience, you lose the reputation for having
> claimed it was harder than it is.

### 14.1 What exists (verified)

- A tile can already be written into by hand: `hex_edit_service.update_tile` accepts
  `custom_title`, `custom_body_md`, `target_difficulty` and `state` for **every mode**, gated by
  `hex_access.is_storyteller` (D11) — so *authored content on a tile* is built; *players supplying
  it, and other players judging it* is not.
- Content that is not a tile: `HexChallengeItem` (a catalogue item: category, difficulty, REZ via
  the tier, `is_active`) is the only shape of challenge the board understands; `_pick_challenge`
  only ever places those.
- Progression: REZ accrues per claimed tile through `PlayerCategoryProgress` and the `HexBingo`
  rows; `hex_service.attach_discord_identity` unions a Discord identity's claims and bingos. There
  is **no reputation counter anywhere** — REZ is the only currency, and it never decreases.
- Nothing in the app accepts a *submission* from a reader: every write path is Storyteller-gated
  (`hex_edit_service`), a claim (`claim_or_knockout_tile`), or an identity link. A reader cannot
  propose content today.

### 14.2 What is missing precisely

1. **A submission write path.** Someone who is not the Storyteller must be able to propose the
   content of an `Unassigned` tile, and that proposal must be a *record* (who, when, what) rather
   than an edit to the tile — a proposal that has not been judged is not yet the board's truth.
2. **A judgement path.** "The community rates your charting" needs: who may rate, what a rating
   changes, when a charted tile *becomes* content, and what happens when it is rejected.
3. **A reputation ledger.** `X = the REZ that tile paid`. REZ is monotone and experience-like
   ("you still got the experience"); rep must be able to go **down**. One counter cannot be both, so
   rep is a second book (§14.4).
4. **A difficulty claim that can be revisited.** A charted White tile that the community calls
   Orange is a *re-tier of an authored tile* — which is `check_bingos`' definition of a tier bingo,
   so the re-tier has to be a deliberate, recorded act, and the bingos already earned stay earned
   (append-only; the house rule that history is narrower than the present).

### 14.3 What the data does not support (yet)

- **No anonymity story.** Rep is per account by nature (it is a judgement of *your* claim), so
  charting cannot be open to anonymous browsers the way reading and claims-with-a-Discord-identity
  are (Q1). A signed-in writer is a precondition, not a detail.
- **No rating population.** Rating needs raters who are not the author; a two-player board cannot
  rate itself. So the first version has to work when the community is *one* other person — which
  means the rule must be able to say "not enough voices yet" rather than silently doing nothing.
- **No moderation surface.** A player-authored tile is user content on a public board (nh3
  sanitisation exists for the markdown path, but there is no report/hide/undo story).

### 14.4 The shape to settle (proposals, not built)

- **P1 — a submission is a row, not an edit.** `HexTileSubmission(tile, author, kind, title,
  body_md, claimed_difficulty, state=proposed|accepted|rejected, resolved_by, resolved_at)`,
  append-only, `unique(tile, author, kind)` so one person cannot stack proposals. The tile is not
  touched until a submission is accepted; acceptance writes the tile through
  `hex_edit_service` (one write path per concern) and records the re-tier in the same transaction.
- **P2 — rep is a second book.** `RepEvent(user, kind, delta, tile, submission, reason,
  created_at)`, append-only, with the player's rep the **sum of the deltas** (no stored total to
  drift). `X` is *the REZ the tile paid*, read from the tile's own award rather than recomputed, so
  the penalty and the gain can never disagree. Rep has no floor at zero unless the user says so —
  "you lost rep for that" should be able to go negative.
- **P3 — difficulty is the only thing that can be wrong.** A chart is judged on: does it fit the
  fiction, is it playable, and **is the claimed difficulty honest**. Only the last one has a
  mechanical penalty (the REZ), because only the last one is a *claim about the board*; the first
  two are curation and belong to the Storyteller's accept/reject.
- **P4 — the band label follows the accepted tier** (Q8's rule, applied to charting): accepting an
  Orange chart on a tile the geometry called White re-tiers it, and the selector id moves with it.

### 14.5 Open questions (options, and who decides)

- **Q13 — who may chart?** (a) any signed-in participant of that board; (b) any signed-in user, for
  any board, including one they do not play on; (c) the board's players for the tiles they have
  reached (i.e. adjacent to something they already claimed), which is the "charting the fog of war"
  reading. *Decided by the user.*
- **Q14 — who judges, and how many voices?** (a) the Storyteller alone accepts/rejects, and the
  community's rating is advisory rep only; (b) community rating decides at a threshold (e.g. three
  raters, majority), the Storyteller breaking ties; (c) community decides outright and the
  Storyteller only moderates abuse. *Decided by the user.*
- **Q15 — when is rep charged?** The user's rule is that the loss is discovered *after the fact*
  ("the community determines it was a lower difficulty"). (a) charge at judgement time — rep moves
  the moment a chart is accepted at a lower tier than claimed; (b) charge at rating time, in a
  window, and never again; (c) both: the rating window sets the rep, and a later Storyteller
  correction is recorded as a decision rather than a penalty. *Decided by the user.*
- **Q16 — what a charted tile is worth.** A charted tile has no catalogue item and therefore no
  tier REZ of its own. (a) the charted tier decides (White = 4, as an item would); (b) a flat award
  with a bonus for the author when the chart is accepted; (c) the author earns rep (not REZ) and
  the tile pays the normal tier REZ to whoever claims it. *Decided by the user.*
- **Q17 — the first version's surface.** (a) Storyteller-only, by hand, on the existing tile editor
  (`custom_title` + `target_difficulty`) — which is *already built*, so charting's first slice is
  only the naming and the ledger; (b) a player-facing propose form behind a flag, judged by the
  Storyteller; (c) the full loop with ratings. *Decided by the engineer with the user.*

### 14.6 Non-goals for this pass

No community rating UI, no reputation display, no fog-of-war adjacency rule, no moderation
dashboard. This brief exists so that §13's `Unassigned` tile is not designed as a dead end.

### 14.7 What will pin it

- A submission is refused once resolved, and acceptance writes the tile through the one write path
  (a test naming the key, per the house rule).
- Rep is the sum of its events: a re-tier from White to Orange moves rep by exactly `-` the REZ the
  tile paid, and no REZ is taken back.
- A judged chart cannot be re-judged; a rejected chart leaves the tile exactly as it was.
- Anonymous callers cannot chart (403 JSON, not a redirect), and a refusal writes nothing and hands
  back what was typed.

## 15. Brief — a line of text that fills its cell (2026-12-10, reported from the browser)

Two things reported against a board with real challenge titles on it ("Trace & Counter-Hack an
Intruder"), which the label contract of D13 gets wrong in ways that only show up at R4–R5.

### 15.1 What exists (verified)

`hex_layout.fit_label_lines(text, size)` steps the font down from `LABEL_FONT_FRACTION * size`
(0.26) to `LABEL_FONT_FLOOR` (7px) and, at each size, tries three lines, then two, then one. When
none of those fit it has a **last-resort path that sets `max_lines = 1`** and ellipsises a single
line, i.e. a long title becomes one line of whatever the narrowest chord holds. `label_char_budget`
takes the block's **narrowest** band, measures it at its widest end **plus `0.15 * font`** "for
glyph overshoot", and then spends only `LABEL_INSET = 0.90` of what is left. The three text blocks
sit at fixed fractions of the cell: tier at `TIER_OFFSET = -0.60`, the selector at
`COORD_OFFSET = -0.34`, the label block's first line at `LABEL_TOP_OFFSET = -0.10`, with
`LABEL_LINE_RATIO = 1.06` between lines. The server SVG, the Pillow PNG and the template's JS all
read these numbers, and `test_hex_layout.ConstantsTests` fails if the template's copy drifts.

Measured at R5 (hex size 36.9px): the label may use 11 characters per line, so a 45-character title
is ellipsised on **one** line ("Trace & Co…") although three lines of 11 would have shown 33 of the
45 characters and one ellipsis.

### 15.2 What is missing precisely

- **The truncation path gives up two lines it could have used.** At the floor, a line count of 1 is
  chosen by fiat rather than by arithmetic.
- **The horizontal buffer is a percentage of the chord plus a font-proportional margin**, so it
  grows with the font it is meant to be guarding and eats ~13% of the room at R5.
- **~0.24 x size of dead space** sits between the selector line and the first label line — on a
  small cell, a whole line's worth of vertical room that the label cannot reach.

### 15.3 What the data does not support

Nothing is missing from the data: a label is a string and the cell is a hexagon. The risk is the
other way — a long word ("Counter-Hack") is never split, so making the budget larger cannot rescue a
title that is one long word; that stays ellipsised on the last line, which is the honest answer.

### 15.4 Decisions (2026-12-10, user)

- **D19 — every line is used before anything is cut off.** When the text cannot fit even at
  `LABEL_FONT_FLOOR`, it is wrapped across as many budgets as the cell has room for and only the
  **last** line takes the ellipsis. The floor font is the floor; the number of lines is not.
  *(As decided in this pass the count was still `LABEL_MAX_LINES` (3); **D23** replaced that
  constant with the cell's own answer — §18 below.)*
- **D20 — the buffer is 2px, measured, not a fraction.** Three changes, one intent (the text
  reaches the cell before it is cut):
  - `LABEL_SIDE_PAD = 2.0` px replaces `LABEL_INSET = 0.90` **and** the `0.15 * font` overshoot: a
    line may use the narrowest band's chord less 2px on each side, at every size.
  - the label block's first line starts `LABEL_TOP_GAP = 2.0` px under the **selector line's own
    descent** (`label_top_offset(size)`, computed rather than fixed at `-0.10 * size`), so the dead
    space under the cell's name belongs to the label.
  - `LABEL_LINE_RATIO` drops from 1.06 to **1.00** — one font-size between baselines, the tightest
    that does not overlap ascenders and descenders.
  All three are mirrored by the template's JS and the Pillow PNG, which is what makes them one
  contract rather than three opinions.

### 15.5 Non-goals for this pass

No change to the 3-line ceiling (lifted later by **D23**, §18), to word-splitting (a hyphen-less long word stays a long word), to
the tier/selector sizes, or to the label's own colour and weight. Nothing about *what* the text says
(that is D16's `Unassigned` and §14's charting).

### 15.6 What will pin it

- A long title inside a small hex is drawn on every line the cell has room for, with the ellipsis on the last
  one (a test that would fail under the old one-line fallback), and the lines it shows are the
  text's own words in order.
- A line's budget is the band's chord less 2px per side: the same title yields strictly more
  characters per line at R3–R5 than the old rule did (a table test, so a future change says why).
- The label block's first line sits `LABEL_TOP_GAP` under the selector line's descent, at R1, R3 and
  R5 alike — computed, not a fixed fraction, so it holds at every size.
- The template's JS mirror carries the same three numbers and the same function (the existing
  constants test extended, so the three renderers cannot drift).

### 15.7 As built (2026-12-10)

Landed with the sign-in surface in the same change set (`docs/auth-surface.md` §7).

**Where the three numbers went.** `spacemarches/services/hex_layout.py` now defines
`LABEL_SIDE_PAD = 2.0`, `LABEL_TOP_GAP = 2.0`, `SELECTOR_DESCENT_RATIO = 0.25` and
`LABEL_LINE_RATIO = 1.00`, plus `label_top_offset(size) = size·COORD_OFFSET + selFont·0.25 + 2.0`
(where `selFont = max(COORD_FONT_FLOOR, size·COORD_FONT_FRACTION)`, i.e. the selector's *own*
font). `LABEL_INSET` and `LABEL_TOP_OFFSET` are gone from the module. The two renderers follow:

- `services/hex_svg.py` — first line at `cy + label_top_offset(size)`; the inset and the overshoot
  are no longer read anywhere.
- `services/hex_renderer.py` — `_fit_label`'s `block_width` measures the band and subtracts
  `2·LABEL_SIDE_PAD` (the `0.15·px` overshoot is gone), and its floor path wraps the way the
  Python one does: every band with room, ellipsis on the last line only.
- `templates/spacemarches/simulspace_hex.html` — the JS mirror declares the same constants, grows
  `labelTopOffset(size)`, and `labelCharBudget` returns **0** when a band is outside the cell.
  `ConstantsTests` reads `LABEL_SIDE_PAD`, `LABEL_TOP_GAP` and `SELECTOR_DESCENT_RATIO` back out of
  the template, and a new test pins that `function labelTopOffset(size)` exists (a computed value
  cannot be checked by a constant lookup).

**One contract change worth writing down:** `label_char_budget` now returns **0** when a band falls
outside the hexagon instead of clamping to 1. A cell smaller than one line of the floor font has
*no room*, which is a different answer from "room for one character"; `fit_label_lines` uses 0 to
decide how many bands are usable before it takes the D19 last resort. So "every line" means *every
line the hexagon has room for* — wrapping into a band drawn over the cell's neighbours would not be
D19, it would be a leak. At R1–R5 that is always `LABEL_MAX_LINES` *(superseded by D23's
`label_line_ceiling(size, font)`, which is the same test expressed as a function rather than a
constant — §18)*.

**Pins (all in `spacemarches/test_hex_layout.py`; module was 36 after D19/D20, is 40 after D23):**

| Test | Promise |
|---|---|
| `test_a_title_that_used_to_be_cut_now_uses_the_room_the_cell_has` (D23) | At every real size the 69-character title comes back whole — no `…` anywhere, more than three lines, and the reassembled text equals the title. Replaces D19's `…uses_every_line_before_it_cuts_the_last`, whose three-line expectation no longer holds. |
| `test_where_the_cell_really_cannot_hold_it_the_cut_lands_on_the_last_line` (D19+D23c) | Size 26: font at the floor, `…` on the last line only, the lines before it exact prefixes of the title, the block chosen is the one whose `n × budget(n)` is largest (the argmax, recomputed in the test), and no band past the cell's tip. |
| `test_the_line_ceiling_is_the_cell_s_answer_not_a_constant` (D23a) | Ceilings differ by cell (14px → 1, 57 < 91) and by font (a bigger font is fewer bands), and no cell ever claims zero. |
| `test_a_cell_too_small_for_a_word_cuts_only_its_last_line` | Sizes 14 and 20: font at the floor, last line the only one cut, no line's band outside the cell. |
| `test_the_buffer_is_two_pixels_of_cell_not_a_percentage` | Computes the old rule inline (`int(2·narrowest·0.90 / (font·0.60))`) and asserts the new budget beats it at every real size — the test *says why* the change was made. |
| `test_the_label_starts_two_pixels_under_the_selector_line` | `label_top_offset(size) − (selector baseline + descent) == LABEL_TOP_GAP` exactly, at R1/R3/R5 and at 14px. |
| `test_every_line_fits_the_chord_at_its_own_height` (SVG) | Each drawn line ≤ `2·half_width(edge) − 2·LABEL_SIDE_PAD`; the first line's band top equals `label_top_offset(size)` within the SVG's 0.1px rounding. |
| `test_an_impossible_cell_uses_every_line_before_it_cuts_the_last` (PNG) | The Pillow reading wraps a quadruple-length title across the same widest block Python chooses (6 at R3) and cuts only the last. D23 added `…_the_png_draws_the_whole_title_when_the_cell_has_room`: the Discord attachment shows the whole title at R2 as well. |
| `JavaScriptMirrorTests::test_the_computed_offsets_are_mirrored_as_functions` | The template has `labelTopOffset` and the three new names. |
| `JavaScriptMirrorTests::test_the_line_ceiling_is_mirrored_as_a_function_not_a_constant` (D23) | The template computes the ceiling (`function labelLineCeiling(size, font)`) and carries no line count of its own — `var LABEL_MAX_LINES` is absent. |

**Measured in the browser** (R5, size 36.9px, scratch board `XY8KOG`, see `docs/auth-surface.md` §7
for the method): the JS-drawn board renders "Trace & Counter-Hack an Intruder" as
**Trace & / Counter-Hack / an Intruder** (three lines, font 7) where the report showed `Trace & Co…`
on one; a 68-character title takes three lines with `…` only on the third; the gap from the selector
baseline to the first label line measures **3.74px** against the formula's `1.75 + 2.0`.

**Not fixed here:** a single unbreakable word longer than a line budget still gets one ellipsised
line (§15.3 — never split, by design). *(The 3-line ceiling that this pass also left standing is
**closed by D23** — §18.)*


## 16. Slice 5 — a difficulty layer with elites in it (2026-12-10, D21)

The plan and the conversation behind it are `docs/meshapp-roadmap.md` (§4 is this slice's brief);
this is what the build settled. The notes' own words: *"Bingo difficulties need to scale from outer
edge, but also allow inner territory to be more open in scope… I already want an option that picks
'hotspots' (with a set difficulty - like 'elites'), and then propag[a]tes the difficulty-boundry edge
from that."*

### 16.1 What changed

**The law became a layer.** `hex_engine.layer_tiers(cells, *, radius, profile, seed)` is now the one
answer to "what tier is this cell" and the only place a tier is decided: `create_hex_session` reads
the whole board's tiers from it before it builds a tile, and `resize_grid` reads the new shape's
tiers from it once instead of asking three times mid-loop. `map_ring_to_difficulty` stays exactly
what it was — the **ring law**, documented as one branch of a layer rather than the whole of it, so
the two ring profiles keep the answer they always gave (a table test over R1–R5 pins it cell for
cell). A third profile, `hotspot` (**Hotspot Elites**), takes the ring law's answer and then raises
it: an elite pocket is White, and every other cell is `max(ring_tier, 4 − steps_to_nearest_elite)`, so
the boundary falls away from each pocket by one tier per step and no cell is ever *easier* than the
ring law would have made it.

**Where the elites go.** `hotspot_count(radius) = max(1, radius // 2)` pockets, drawn from
`hotspot_ground(radius)` — the cells in the board's **inner half** — seeded by
`f"{code}:hotspots:{radius}"`, so the same session code always builds the same board and a resize can
**re-derive** the layer rather than store it (no new field, no editor: hand-placed hotspots are Q23).
Pockets are kept at least two steps apart, so two elites are two pockets rather than one blob.

**The brief was amended by the build, and the reason is worth keeping.** §4.4 said the elites would
be drawn from the cells *inside the outer ring*. Measured, that put both R5 elites on ring 4 — where
the ring law already says White — and the layer changed 10 of 91 cells: a hotspot board barely
differed from an outward one. Drawing them from the inner half instead puts them where the ring law
says the ground is *easy*, which is what makes a pocket a pocket. Measured at R5 (seed `SEED`, elites
at `(-1,0)` and `(2,0)`): **13 of 91 cells** read harder than the ring law, the outer edge is
untouched, and its seven Green cells are absorbed.

**The first draft of this paragraph said "a hotspot board has no Green at all", and the browser check
disproved it** — which is why the sentence is now a law plus a measurement instead of a general
claim. What is true of *every* hotspot board is that no cell is ever **easier** than the ring law
(Green may shrink and can vanish, never grow); how much it moves is decided by where the pockets
land. The board built in the browser at R5 (`K4FR7A`) reads **Green 4, Orange 4, Red 51, White 32**
against the ring law's **7 / 12 / 42 / 30** — harder in every band, easier in none. A pocket is a
fact about the board a Storyteller should hear before choosing the layer, and now it is a fact they
can check on the board in front of them.

### 16.2 The three surfaces

- **The builder** (`mesh_app.html`) reads `HexSession.RING_PROFILE_CHOICES`, so the third layer
  appeared in its `<select>` with no view change; `hex_views._parse_builder`'s whitelist
  (`PROFILE_KEYS`, also derived from the choices) refuses an unknown profile — pinned, because the
  choices are not enforced by the database and a crafted POST could otherwise store a layer nothing
  can render. Its label is now **Difficulty layer** and its refusal reads "Choose a difficulty layer."
- **The canvas** (`simulspace_hex.html`) drops the binary `{% if session.ring_profile == 'inward' %}
  Inward{% else %}Outward{% endif %}` for `{{ session.get_ring_profile_display }}`. A third layer
  used to print as "Outward" — a lie, not a gap — and the chip's word is now **Layer**. One
  consequence worth knowing: the two layers that already existed now print their choice labels, so a
  board's chip reads `Outward Frontier` / `Inward Core Breach` where it used to read `Outward` /
  `Inward`. That is D21a doing its job (one source for every name), not a regression.
- **Discord** (`run_discord_bot.py`) offers all three in `/bingo start` with its own short names
  (D21b); its description stayed under Discord's 100-character cap (78).

The choices' **labels are the short names** (D21a): `Outward Frontier`, `Inward Core Breach`,
`Hotspot Elites` — because a label that is a paragraph cannot be printed as a name, which is exactly
why the canvas was guessing. The prose moved to the field's `help_text` (migration
`0029_hex_ring_profile_layers.py`, an `AlterField` — the values are unchanged in the database).

### 16.3 Pins

`spacemarches/test_hex_bingo.py` **93 → 107** (`DifficultyLayerTests`, 12 tests):

| Test | Promise |
|---|---|
| `test_a_ring_layer_is_the_ring_law_cell_for_cell` | R1–R5 × outward/inward: `layer_tiers` equals `map_ring_to_difficulty` for every cell — the refactor cannot re-band a board that already exists. |
| `test_an_unknown_profile_reads_as_outward` | The one convention for a profile the engine does not know (as `map_ring_to_difficulty` already had). |
| `test_a_hotspot_layer_plants_its_elites_on_inner_ground` | Exactly `hotspot_count` elites, distinct, every one inside the outer ring and on `hotspot_ground`. |
| `test_two_elites_are_two_pockets_not_one_blob` | Elites are ≥ 2 steps apart. |
| `test_the_layer_is_the_same_board_for_the_same_code` | Same seed → same board; different code → different pockets (so the seed is doing the work). |
| `test_an_elite_is_white_and_the_boundary_falls_away_from_it` | Each elite is tier 4 and every cell is at least `4 − steps` away from one. |
| `test_a_hotspot_cell_is_never_easier_than_the_ring_law` | The layer may add difficulty, never remove it. |
| `test_a_pocket_takes_easy_ground_away_and_never_gives_it` | At R5 something *is* harder than the ring law, and the board's hardest tier does not fall. |
| `test_a_built_hotspot_board_carries_the_layer` | A built board's elites are White and its outer ring still scales. |
| `test_a_resize_re_derives_the_layer_from_the_same_code` | After `resize_grid`, every tile's tier equals `layer_tiers` for the new shape and the same code. |
| `test_a_resize_can_move_a_pocket` | Growth re-draws the pockets (the ground changed) rather than keeping a stale one. |
| `test_the_builder_offers_and_builds_a_hotspot_layer` | The `<select>` offers it and a POST builds a board carrying it (reachability, not just an engine function). |
| `test_the_builder_refuses_a_profile_it_does_not_know` | 200 + no board + the reader's own message. |

Also pinned in the same module: `HexCanvasTests.test_the_canvas_names_the_layer_it_was_built_on`
(the chip prints **Hotspot Elites**, which the old binary could not).

**Verification (SQLite, conda env `DeadletterMail`, 2026-12-10):** `manage.py check` clean;
`makemigrations --check --dry-run` — No changes detected; `spacemarches.test_hex_bingo` **107 OK**,
`test_hex_edit` + `test_hex_layout` **80 OK** (44 + 36, unchanged), `test_hex_edit`,
`test_hex_layout`, `test_discord_bot`, `test_templates` together **120 OK**; the full suite is quoted
in `docs/hex-bingo-handoff.md` §14.

**Browser check** (in the pane, against a second dev server on `127.0.0.1:8012` carrying this code,
so the user's own `8011` session was untouched — that server predates the pass and still serves the
old builder): the select is labelled **Difficulty layer** and offers *Hotspot Elites*; choosing it at
R5 and pressing Build board landed on `/spacemarches/hex/K4FR7A/`, whose meta strip reads **Layer
Hotspot Elites**; the JS drew 91 tiles, and their own names histogram the board as **Green 4 /
Orange 4 / Red 51 / White 32** — the ring law's 7 / 12 / 42 / 30, moved up and never down. Scratch
board `K4FR7A` was left standing as the demo.

### 16.4 Not built here

Hand-placed hotspots and a layer editor (**Q23**), a fourth tier, any change to the placement rule
(D15/D18), the selector ids (D14) or `Unassigned` (D16), and everything in the roadmap's §2.3 items
1–4 — the frontier, the submission window, the tile clock and Discord evidence.


## 17. Brief — an empty tile shows the zone it is *next to* (2026-12-10f, user's design call)

The user's rule, as given:

> Unassigned tiles (the ones that will support submission) should have a **checkered border** (to
> visually indicate them differently). And should **alter colour**. For instance, on the outer edge
> — currently all the tiles are White. I think it is visually more clear if unassigned tiles are
> *the colour of a neighboring filled tile*, picking the highest difficulty. (IE: A currently outer
> white unassigned could be *red* — if the only whites next to it are unassigned.) To also robustly
> build for Fog of War/discovery modes, make it so if *no* claimed tiles are next to an unassigned
> (IE: an entire section/block) then it is *grey*/undiscovered.

This is the reader's half of §14's charting loop, and it does not depend on Q13–Q17: it says what an
empty cell *looks like* now, whatever eventually fills it.

### 17.1 What exists (verified 2026-12-10)

- **Rendering is two layers, already separated.** In `hex_svg.py`, the Pillow `hex_renderer.py` and
  the template's JS (`simulspace_hex.html`), the **stroke** of a cell is the tier's colour
  (`TIER_COLORS[target_difficulty]`) and the **fill** is the *state* (`STATE_FILL[state]`, an owner's
  `faction_color`, or the viewer's colour plus a claim count on a shared board). So "the tile is
  White" is the border, and the state/claim layer sits inside it.
- **The tier badge text is the same band.** `tier_name(tier)` is drawn inside the cell ("White"), and
  the cell's **name** is the selector `<Tier>-<Letter>` derived from `target_difficulty` (D14). One
  band feeds the border, the badge and the name.
- **"Unassigned" is a string, not a property.** `HexTile.label` returns `"Unassigned"` when a tile
  has neither a `custom_title` nor a `challenge_item`; the renderers never ask the question, and the
  engine derives it in two more places with the same meaning (the `unassigned` count in
  `allocate_challenges`, and the `held` check in `resize_grid`). One notion, three spellings.
- **The existing fog of war is board-level, not viewer-level.** `goals_map` opens ring 0 and sets
  every other tile `locked` at *build* time (`_initial_tile_state`); the cell renders dim and dashed
  with `BORDER_DIM`. Nothing about discovery is per-reader today.
- **Claims are per-reader; the server's own renders are not.** On a shared board a claim belongs to a
  `HexParticipant` (`HexTileClaim`), and the canvas payload carries `claims {count, mine}` per viewer
  — but `render_hex_svg`/`render_session_png` take no viewer at all (they are the server's and
  Discord's views of one board).
- **A claim on an empty tile is allowed today** (`claim_or_knockout_tile` refuses burned, locked and
  eliminated callers and nothing else), so *claimed but empty* is a reachable state.
- **The bands are load-bearing.** `target_difficulty` is what a tier bingo is counted on
  (`check_bingos`) and what a sizeable grid edit re-reads (D18); the selector letters are derived
  from it every read and are never stored (D14: a claim never references a letter).

### 17.2 What is missing precisely

1. **A display band for a cell with no content.** Today a cell's tier is always its own; the rule
   wants an empty cell to *read* the highest band next to it instead, and to fall back to grey when
   nothing filled is next to it. That is a read-time derivation over the board (like the selectors),
   never a stored value.
2. **One answer to "is this cell empty".** It has to be named once and used by the engine, the
   payload and all three renderers, or the border and the drawer will disagree at the edges.
3. **A checkered border style** in all three renderers (a `stroke-dasharray`/dash pattern; the
   contested state already uses one, so the mechanism exists, but the two must not be confusable).
4. **A grey "undiscovered" reading** that is stable across surfaces.

### 17.3 The forks (the user decides; these change the shape)

- **F1 — does the cell's *name* follow the displayed band?** (a) **colour only**: the border paints
  the inherited band while the badge and the selector keep the geometry's (`White-C` with a red
  border — the cell contradicts itself); (b) **the name follows** the displayed band, so a cell
  painted red is named `Red-…` and the band re-letters, while `target_difficulty`, placement and
  tier bingos stay untouched — the consequence is that a cell's name can change when a chart lands
  on a tile near it (names are derived every read and never stored, so nothing breaks, but a reader
  would see letters move); (c) **an empty cell has no band at all**: no tier badge, a name that says
  it is uncharted (e.g. `Uncharted-…`), and the inherited band shown **only** as colour — the most
  honest reading of "this cell has no difficulty yet", and the biggest change to D14's naming.
- **F2 — what makes a cell "known" for the grey reading?** (a) **filled** — no *content* next to it
  means undiscovered (one answer for the whole board, identical for every viewer and for the server's
  own SVG/PNG renders, and consistent with today's board-level `locked` fog); (b) **claimed** — as
  written, no *mark* next to it means undiscovered, which is per-viewer on a shared board and has no
  single answer for a server render (it would need "any claim" as a second rule); (c) both — the
  *colour* comes from filled neighbours and the *grey* from claimed ones, which is the literal
  reading of the note, at the cost of two notions of "known" in one picture.
- **F3 — one hop or a whole region?** (a) **region**: a connected run of empty cells takes the
  highest band touching *any* of it, and is grey only when nothing filled touches it anywhere — which
  is what "an entire section/block" looks like (a bounded walk over at most 91 cells); (b) **one
  hop**: each empty cell reads only its own six neighbours, so a big block gets a coloured rim and a
  grey interior.

### 17.4 What I would settle without asking (veto freely)

- **The display band never changes data.** `target_difficulty` stays the geometry's (placement,
  tiers, bingos, the resize re-deal); only what is *drawn* and (per F1) *named* reads the display
  band. Anything else would make an empty cell's paint change what a bingo means.
- **The rule applies in every mode**, not only `goals_map`: an empty cell is a thin catalogue (D16),
  and a board should not have to be in a discovery mode to say "nothing here yet".
- **A claimed-but-empty cell is still empty** for this rule — the mark keeps its own layer (fill/tint
  and the count badge) while the border stays checkered and the band stays inherited.
- **A `locked` tile is not an empty tile**: fog of war keeps its own dim dashed reading, unchanged.
- **Nothing about the checkered border is content**: it is a stroke pattern, so it must survive a
  plain server render with no viewer.

### 17.5 Non-goals for this pass

No submission or charting surface (§14/Q13–Q17), no per-viewer *fog* (that is Q3's Incremental
mode), no change to `target_difficulty`, the placement rule (D15/D18), the selector letters' band
derivation, the claim path, REZ, or the `locked` state.

### 17.6 What will pin it

- An empty cell next to filled cells of bands 3 and 1 renders band 3 (the highest), and an empty cell
  with no filled neighbour renders grey — the same reading in the SVG, the PNG and the JS (a test per
  renderer, per the house rule about mirrors drifting).
- A cell with content is never affected: its border, badge and name are its own band's, at R1–R5.
- The display band is derived at read time: re-reading the board after a tile gains content changes
  what is drawn and **writes nothing** (`assertNumQueries(0)` on the derivation itself).
- One named predicate answers "is this cell empty", and the engine's two older spellings of it go
  through it (the seam test that stops a fourth spelling appearing).

### 17.7 F1–F4 answered (2026-12-10f)

- **F1 (does the name follow the paint?) — answered by deferral: "what is the least problematic for
  allowing consistent user checking off (via command)?"** The consistency anchor is *the command*:
  a reader must be able to check a tile off by name and get the same answer whether the tile is
  assigned or empty, and whether they read it on the canvas, the SVG, the PNG or in a drawer. That
  leaves (a) name-follows vs (b) colour-only as the live options — see **D22a**, settled in §17.8.
- **F2 (what makes a cell undiscovered?) — both, with different names/types; the two notions are
  separated explicitly.** The user's words: *unassigned* is a state of the **tile** (does it have a
  challenge/bingo/encounter), *fog of war* is a state of the **user** ("can I see it"); tile colour
  from neighbours reads as "exploring into dangerous territory", but sometimes it should also be
  hidden by fog of war. And the open question they named themselves: *can a tile that is fully
  separated from everything else be claimed — does it need an active neighbour?* Their instinct is
  **yes, if it is seen by fog of war**, but they do not yet know how to resolve that where **no fog
  of war is active** — recorded as an open decision, not answered here.
- **F3 (block or cell) — one hop per cell.** Each empty cell reads its own six neighbours, so a big
  block gets a coloured rim and a grey interior rather than one uniform wash.
- **F4 (may it paint harder?) — "for now, use neighbours": no cap, the highest filled neighbour
  wins even above the cell's own band.** The user flagged what this is for: they may later develop
  **spread** and **incursion/excursion** models that let difficulty move out of its ring, so this
  rule should stay the simple one until that exists.

### 17.8 Settled: D22a — what an empty tile shows

One rule, one place: a tile with **no content** (no `challenge_item`, no `custom_title`) draws its
border, its tier badge and its **selector name** from a **display band**, read at draw time:

1. **display band = the highest `target_difficulty` among the six neighbours that have content**
   (one hop, F3; no cap against its own band, F4); **grey/undiscovered when there is none** (F2's
   tile half).
2. A **grey/undiscovered empty tile shows no band**: no tier badge, and a name that says so — a
   cell that has no zone to inherit cannot be named `Green-…`, and naming it after the band it was
   born with would be the colour-only contradiction the user chose to avoid (F1). The band a cell is
   *born* with (`target_difficulty`) stays in the data untouched: placement, tier bingos, the
   selector band for **assigned** cells, the resize re-deal and `REZ` are all unchanged.
3. The **checkered border** marks an empty tile in every rendering (SVG, PNG, JS), including grey.
4. `target_difficulty` is never written by any of this — the display band is a derivation, which is
   what keeps command-driven checking off stable (F1's question): a reader who names a tile gets
   the same answer on every surface, and the answer changes only when the board changes.


### 17.9 As built (2026-12-10h, D22a)

- **One derivation.** `hex_engine.display_bands(tiles, *, include_locked=False)` is the only place a
  *drawn* band is decided: a tile with content draws the band it was born with, one without draws
  the highest band among its six content-bearing neighbours, `UNCHARTED_BAND` (0) when none is.
  `selector_names` letters by it (`selector_map` is unchanged — one pass, no query, sorted within
  each group, so every surface letters the same cell the same way). The **fog switch lives inside
  it**, which is the point: a name, a border and a badge cannot apply fog differently. A fogged cell
  keeps its own band — exactly what it drew before D22 (§17.4) — and is still *named* in that band,
  so its name matches the dim badge on the cell; neighbours may inherit from it, which leaks nothing
  since that badge was already drawn.
- **One predicate.** `HexTile.is_empty` (`challenge_item_id is None and not custom_title.strip()`) —
  `label`, the derivation, the payload and all three renderers ask it and nothing else.
- **Band 0** is `UNCHARTED_BAND`, named `Uncharted`, drawn grey `#9AA5B1`, and it draws **no badge**:
  a cell with no zone to inherit has nothing to name itself after. Its name says so instead
  (`Uncharted-C`). The checkered edge is `CHECKER_DASH = (4, 4)` — one pair in `hex_layout.py`, drawn
  by the SVG (`stroke-dasharray`), the Pillow renderer (its own dash run) and the template. A state
  that already speaks wins over it (burned keeps its ring, contested keeps `7 5`), and a
  claimed-but-empty cell stays checkered: the mark is a layer, not a state (§17.4).
- **`CONTENT_BANDS = (1, 2, 3, 4)`** is the bands a challenge may *be*: `hex_engine.TIERS`, the edit
  door's refusal, the builder's catalogue buckets and its item-difficulty options all read it now, so
  band 0 can be neither stored nor offered. **This is where the pass made its mistake:** the first
  draft left `_add_challenge` checking `difficulty not in TIER_NAMES`, which — once 0 joined that
  table — accepted a blank tier and created a grey challenge. `test_add_challenge_needs_a_tier`
  caught it before the commit; the two older spellings of the four bands (`hex_engine.TIERS`,
  `hex_edit_service.TIERS`) were folded into `CONTENT_BANDS` in the same change.
- **The payload** carries `display_tier` and `empty` beside the untouched `target_difficulty` /
  `tier_name`, fog-applied exactly where `label` is; the canvas draws from them and never re-derives
  a band. The reader's drawer chip reads the **display** band while the Storyteller's editor still
  writes `target_difficulty` — data and paint, said out loud in the code so the next reader knows
  which is which.
- **Files:** `services/hex_engine.py` (`display_bands`, `selector_names`, `TIERS`),
  `services/hex_layout.py` (`UNCHARTED_BAND`, `CHECKER_DASH`, band 0, `CONTENT_BANDS`),
  `models.py` (`HexTile.is_empty`), `services/hex_svg.py`, `services/hex_renderer.py`,
  `hex_views.py` (`_tile_payload`, both call sites, `_challenge_groups`, the tier refusal),
  `services/hex_edit_service.py`, `templates/spacemarches/simulspace_hex.html` (constants, the tile
  loop, the legend, the drawer chip), `spacemarches/test_hex_bingo.py` (+13),
  `test_hex_layout.py` (+1 mirror), `test_hex_edit.py` (+1).
- **One pre-existing divergence fixed on the way:** with `include_locked=True` the Pillow renderer
  kept the dim border where the SVG drew the cell's own band. Both now draw the band.
- **Measured** (probe board `3WFYUI`, R2, standard, stripped to one filled cell): 19 cells — one
  filled (born 4, draws 4, `White-A`, badge) · six neighbours drawing **4** though born 1–2 (F4, no
  cap) and named `White-*` (F1) · one locked drawing its own **2** (`Orange-A`, dim, no checker) ·
  one contested keeping `7 5` · twelve grey `Uncharted-A…L` with **no badge**. The server SVG and the
  client's own JS render agreed cell for cell: tiers 4×6 / 2×1 / 0×12, 16 checkered, 1 contested
  dash, 7 badges and **0 badges on grey**. The drawer on a grey cell reads `Uncharted-C` /
  `Unassigned` / `Tier Uncharted` / “No objective recorded for this node.”, and the hub page contains
  no “Uncharted” at all — band 0 is not a value any form offers.
- **Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — No changes;
  neighbourhood (`test_hex_layout` + `test_hex_bingo` + `test_hex_edit` + `test_templates`) —
  **210 tests OK** (195 → 210); full suite `manage.py test --parallel 4` — **1499 tests, OK
  (skipped=1)** (1484 → 1499). Per module: `test_hex_bingo` **120** (was 107), `test_hex_layout`
  **41** (40), `test_hex_edit` **45** (44).
- **Found, deliberately not fixed:** `tier_name(None)` prints `TNone`, which reaches two payloads
  (a tile with no `target_difficulty`, and `hex_engine`'s progress row). No surface renders either
  today, so it is recorded rather than papered over with a guess about what an absent band should
  read as.
- **A name can now change when the board's content changes.** An empty cell's band — hence its
  letter group — follows the paint, so placing or clearing a neighbour's objective can re-letter a
  band. This is the price of F1 (the name follows what the reader sees) and the user chose it
  knowingly; the coordinates in the data never move, and no renderer invents a name — they read one.


## 18. Brief — more lines when the cell still has room (2026-12-10g, D23)

The report: *"we should allow line-wrap of more than 3 lines, if there is bottom buffer. Some lines
are still cut off when they don't have to be."* This is the rest of D19 ("every line before a cut"),
which §13 of `hex-bingo-handoff.md` explicitly left open: *"the three-line ceiling is unchanged."*

### 18.1 What exists (verified 2026-12-10)

- **Three mirrors, one hard constant.** `LABEL_MAX_LINES = 3` in `services/hex_layout.py:56` is read
  by `fit_label_lines` (line 163), by the Pillow renderer's `_fit_label`
  (`services/hex_renderer.py:134`), and by the template's JS (`simulspace_hex.html:301`,
  `fitLabelLines`). All three descend `font` from `LABEL_FONT_FRACTION·size` to
  `LABEL_FONT_FLOOR`, and for each font descend `allowed` from 3 → 1, taking a **levelled** budget:
  one character width for every line of the block, taken from the block's *narrowest* band
  (`label_char_budget`).
- **The geometry already knows how many lines fit.** `label_char_budget(size, font, n)` returns
  **0** when the n-th band falls outside the hexagon or its chord there cannot hold a character
  (D19). That is the bottom buffer, measured rather than named: a band passes only when the chord is
  wider than `2·LABEL_SIDE_PAD` *plus a glyph*, which puts its far edge ~4–5px clear of the tip at
  the floor font, more at larger fonts. The floor path already used "every n with budget > 0" — but
  only up to `n ≤ 3`.
- **Where the cut happens.** At the floor font, when the text still cannot fit in `allowed ≤ 3`
  lines, the last line is ellipsised. Long titles lose their tail **even though bands 4, 5, 6 … have
  room in the cell** — which is the report.
- **The placement is already inside the cell:** all three draw line *i* at
  `cy + label_top_offset(size) + i·font·LABEL_LINE_RATIO`, so every band that passes the budget test
  is drawn on this cell, not on its neighbours.
- **Tests pin the constant, not the property:** `test_hex_layout.py` asserts `≤ LABEL_MAX_LINES`
  at lines 86, 242, 319 and `== LABEL_MAX_LINES` at 129, 335, and reads `LABEL_MAX_LINES` back out
  of the template at line 437 (`JavaScriptMirrorTests.CONSTANTS`).

### 18.2 What is missing precisely

1. The ceiling is a **constant**, not the cell's answer: `label_line_ceiling(size, font)` does not
   exist, so a roomy R5 cell and a cramped R1 cell are both cut at three.
2. The **preference order** is descending (`allowed` 3 → 1), so a label is laid out against the
   narrowest 3-line budget first even when it would sit on one or two wider lines — the mirror of
   the report: text broken smaller than it needs to be.
3. The floor path's `allowed` is the largest `n ≤ 3` with room, when it should be the `n` that
   **carries the most characters** (a levelled budget shrinks as the block descends, so line count
   and line width trade against each other — more lines is not automatically more text).

### 18.3 Decisions

- **D23a — the ceiling is the cell's.** `label_line_ceiling(size, font)` = the largest `n` whose
  bands all sit inside the hexagon with room to hold text (the budget test above), bounded by
  `top + n·line_h ≤ inner` so the walk is arithmetic, not open-ended. No new magic number: the
  buffer is where the band stops passing, and that already scales with the font.
- **D23b — fewest lines first.** For a font, try `allowed` **ascending**: the first count that holds
  the text is the smallest block at the widest budget the cell allows. This never shows *fewer*
  characters than the old order for the same font (the old order was a strict preference for the
  3-line levelled budget, and the greedy pack is unchanged) — it changes where lines break, so the
  browser check matters.
- **D23c — the cut takes the widest floor.** The ellipsis path picks `n ≤ ceiling` maximising
  `n × budget(n)` (character capacity), so it cuts when it must and never because it chose a block
  that carries less text than a shorter one would.
- **`LABEL_MAX_LINES` stops being a contract.** It becomes `label_line_ceiling()` everywhere —
  Python, PNG, JS — and the template-constants test reads the function instead. The default argument
  of `label_char_budget`/`fit_label_lines` stops naming a constant.

### 18.4 Non-goals

No per-line budgets (D19's rectangle decision stands), no change to `LABEL_SIDE_PAD`,
`LABEL_TOP_GAP`, the font floors, the selector/tier blocks, the drawer, or anything about tiles.

### 18.5 What will pin it

- A title that today cuts at three shows **all** of its text at a size where the cell has room for
  bands 4+ — in all three renderers (a test per mirror).
- A label that fits in one or two lines still takes one or two — ascending never inflates a block.
- Every drawn band's far edge is inside the polygon: no line is drawn on a neighbouring cell, at
  R1–R5, in Python and JS alike.
- The JS mirrors the Python ceiling **functionally**, not by name: a test computes both and compares
  the numbers across sizes and fonts (the `test_templates` shape).

### 18.6 As built (2026-12-10g)

- **`label_line_ceiling(size, font)`** is the only line-count authority now: bands run down from
  `label_top_offset(size)` by `font·LABEL_LINE_RATIO`, and a band counts while `label_char_budget`
  says the hexagon is wide enough there for text — so the bottom buffer is *measured* (a band whose
  chord cannot hold a character has no buffer left) rather than named with a new constant. The walk
  is bounded arithmetically (`n_max = (inner − top) / line_h`) and stops at the first failure,
  because the budgets are monotone in depth. `LABEL_MAX_LINES` is gone from `hex_layout.py`,
  `hex_renderer.py` and the template.
- **`fit_label_lines` tries `allowed` ascending** (D23b): the first count that holds the text is the
  smallest block at the widest budget the cell allows for it. Measured: `"Mesh Node"` at size 26 now
  takes **one** line where the old descending order laid it out against a three-line budget's
  narrower one and split it; and `LONG` at 91/79/57 comes back as **five lines with no ellipsis at
  all** (font 14/12/8 — above the floor), where the old order gave three lines plus a cut.
- **The floor path picks the widest block** (D23c): `argmax n × max(1, label_char_budget(size, floor, n))`
  over the cell's bands. Measured at size 57 / floor font the capacities are
  `{1: 21, 2: 42, 3: 63, 4: 84, 5: 105, 6: 120, 7: 98, 8: 72, 9: 27}` → **6**, and both the Pillow
  renderer and the Python fitting choose six for a title that cannot fit — the deeper blocks carry
  less text, which is why "use every line" alone would have been the wrong rule.
- Ceilings at the floor font: **91 → 15, 79 → 13, 57 → 9, 26 → 4, 14 → 1** — the number is the
  cell's, and a cell that cannot hold a character of the floor font still says 1, never 0.
- Files: `services/hex_layout.py` (ceiling + fit + floor path), `services/hex_renderer.py`
  (`_fit_label`, same three changes), `templates/spacemarches/simulspace_hex.html`
  (`labelLineCeiling` + the same loops), `services/hex_svg.py` (comment only — it calls
  `fit_label_lines` and took the change for free), `spacemarches/test_hex_layout.py`.
- **Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — No changes
  detected; `test_hex_layout` + `test_hex_edit` + `test_hex_bingo` + `test_templates` — **195 tests
  OK**; full suite `manage.py test --parallel 4` — **1484 tests, OK (skipped=1)** (1480 → 1484, the
  four new pins above).
- **Browser check** (second server `127.0.0.1:8012`, scratch board `XY8KOG`, R5): 91 tiles, **126
  label lines**, longest block **4 lines** (was hard-capped at 3) — `White-F` reads
  `Execute an / Omega / Containment / Protocol` whole, `Red-W` reads `Purge a / Basilisk / / Memetic
  / Vector`; the two remaining ellipsises are where the cell genuinely cannot hold the text
  (`Orange-K`, a 69-character title, cut on line 4 of 4; `Orange-G`, a cell whose widest block
  carries two lines). Re-measured in-page with the JS's own geometry: **126 of 126 lines fit their
  band's chord, worst overhang 0.000px** — the report's complaint, and the leak the brief was
  written to avoid (a line drawn over a neighbour), both checked against the live board.

## 19. A resize adds a ring and moves nothing (2026-12-09, D24)

### 19.1 The report

> *"Adding an additional row changed the placement of all the existing locations — and then removing
> it led to the same board as previously - but things were changed in location. I think in reality,
> what we want is for the new row to add onto the board outside, not altering the existing set (as
> people are making bingo's off that!!!) and create new 'unassigned' tiles that use the
> difficulty-type."*

### 19.2 The bug, as measured — before the fix

Reproduced on a scratch radius-2 board (19 tiles, 15 of them carrying a challenge) through the exact
call the **Add outer ring** button makes:

* **grow 2 → 3:** `added 18, removed 0, retiered 10, reallocated 6, unassigned 22` — and of the 19
  cells that stay, **8 changed band** and **6 had their challenge moved to another cell**.
* **shrink 3 → 2:** the shape comes back (19 tiles) and so do the bands (19/19) — but **7 of 19
  challenges never come back**. The board handed back is not the board that was taken.

### 19.3 Why it did that (verified 2026-12-09)

* `resize_grid` (`services/hex_engine.py`) re-read the whole layer for the new shape —
  `layer_tiers(coords, radius=new_radius, …)` — wrote `target_difficulty` on every surviving tile,
  and then re-dealt through `allocate_challenges(..., frozen_coords=…, keep_item_coords=…)`.
* The law it re-read normalises the ring by the radius: `normalized = ring / radius` in
  `map_ring_to_difficulty`. Measured bands — R2 `1,2,4`; R3 `1,2,3,4`; R4 `1,1,2,3,4`;
  R5 `1,1,2,3,3,4` — so ring 2 is tier 4 at R2 and tier 3 at R3. **The old docstring's example
  ("ring 1 of a radius-2 board is tier 2 and of a radius-3 board tier 1") was wrong**: ring 1 is
  tier 2 at both. It is corrected in place rather than deleted.
* The re-deal existed for a real reason: a cell's **name** follows the challenge on it (D14/Q8, the
  selector is `<Tier>-<Letter>`), so a cell reading `Green-A` while carrying a White challenge is a
  lie. Only "records" — marked, claimed or hand-titled cells — were frozen, which is why the damage
  looked partial.
* **Nothing pinned the invariant.** The three tests that described resizing asserted the *re-deal*
  (`test_growing_a_board_re_deals_the_bands_and_holds_what_still_fits`,
  `test_a_resize_re_derives_the_layer_from_the_same_code`,
  `test_a_resize_can_move_a_pocket`) — the behaviour was in the suite as a promise. That is the
  general lesson: a test that describes what the code does will keep describing it faithfully long
  after the description stops being what anyone wants.

### 19.4 D24 — a board is a record, and a resize only ever adds or removes a ring

* **D24. A resize is additive.** Every surviving tile keeps its `target_difficulty`, its
  `challenge_item`, its `owner`, its `state` and its text, exactly. Band and challenge can no longer
  drift apart, which is what the re-deal was for: both are now written once, when the tile is created.
* **D24a. The added ring is unassigned**, and takes its band from the one home for bands
  (`layer_tiers`, read for the new shape from the board's own seed, D21). It is reported as
  `Unassigned` positions — the reader-visible state D16 already defines, and the state S2's charting
  pass writes into (Q17).
  *(— **superseded the next day by D25**, §20: the added ring stores **no band at all** and its
  difficulty is extrapolated from the challenges placed around it. This bullet stays because it
  was the decision on the day, and because what changed should be readable rather than
  quietly rewritten.)*
* **D24b. No pocket is planted on old ground.** A hotspot layer is consulted only for the coordinates
  being created, so an elite can never be re-drawn under a tile somebody has already walked across.
* **D24c. `retiered`/`reallocated` stay in the report and are always 0.** The six keys stay so no
  caller has to ask which branch it is in, and so the report can say so again the day a resize does
  move something. The canvas message changed with it — *"…removed. Existing nodes were not touched."* —
  because a board whose contents moved without a word is a board the Storyteller cannot trust, and a
  board that *did not* move should say that too.
* **Non-goals:** no "re-deal this board" action (rebuild is the way today; a re-deal is its own brief
  because it must warn that it moves play); **no migration** — no stored value changed meaning, only
  the write path stopped rewriting them.

### 19.5 What pins it

**Pins (`spacemarches/test_hex_edit.py` +3, one replaced; `spacemarches/test_hex_bingo.py`, two
replaced):**

| test | what it would catch |
| --- | --- |
| `test_growing_a_board_leaves_every_existing_tile_exactly_as_it_was` | band, challenge **and** state of every surviving cell, cell by cell; and that the report says `retiered`/`reallocated` are 0 instead of going quiet |
| `test_the_added_ring_is_unassigned_and_carries_the_layers_band` | every added tile: no challenge, and a band equal to `layer_tiers` for the new shape; `unassigned` in the report equals the board's empty positions |
| `test_growing_then_shrinking_gives_the_board_back_unchanged` | the whole round trip, cell for cell — the reported symptom, in one assertion |
| `test_a_resize_leaves_the_existing_layer_where_it_is` (bingo) | the hotspot layer is read for the added ring only, never for cells already on the board |
| `test_a_resize_plants_no_pocket_on_ground_already_on_the_board` (bingo) | the elites on ring ≤ 2 survive a growth to R5 unchanged |

### 19.6 As built (2026-12-09i)

* `services/hex_engine.resize_grid` rewritten; `allocate_challenges` lost `frozen_coords`,
  `keep_item_coords` and the `used_ids` / kept-tile machinery that only the old resize used — the
  first implementation deleted rather than left beside a second one.
* Files: `services/hex_engine.py`, `templates/spacemarches/simulspace_hex.html` (the message and its
  comment), `spacemarches/test_hex_edit.py`, `spacemarches/test_hex_bingo.py`.
* **Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — No changes
  detected; `test_hex_edit` + `test_hex_bingo` — **167 tests OK**; those two with `test_hex_layout`
  and `test_meshnet_native` — **218 tests OK**; full suite `manage.py test --parallel 4` —
  **Ran 1550 tests in 347.529s, OK (skipped=1)**.
* **Browser check** (second server `127.0.0.1:8012`, scratch board `95LT28`, R2, owned by `csvdemo`,
  deleted afterwards): pressing **Add outer ring** gave the log *"Grid is now R3 — 18 node(s) added, 0
  removed. Existing nodes were not touched. 22 position(s) Unassigned."*, the note `R3 · 37 nodes` and
  37 nodes in the DOM; against a database snapshot taken before the click, **0 of 19** surviving cells
  had a changed band, challenge or state, and all 18 added tiles were unassigned at band 4 *(— band 4 was D24a's rule on the day; D25
  removed the band from an added cell entirely — §20.5 has the same check re-run)*. Pressing
  **Remove outer ring** gave *"Grid is now R2 — 0 node(s) added, 18 removed…"*, 19 nodes, and a board
  **identical to the pre-grow snapshot, cell for cell (0 cells differ)**.
* **What the fix does not do: it cannot undo a resize that already happened.** A board grown or
  trimmed before 2026-12-09 was re-dealt at the time, and nothing recorded the previous
  arrangement — a tile holds its item, not a history of the items it has held. The shape returns if
  the ring is removed, but the contents must be put back by hand, from whatever was published (a
  bingo announcement, a screenshot, the book the board was built from). Every bingo already earned
  survives either way, because `HexBingo` records participants, kinds and titles rather than tiles.
* Servers: `8012` was restarted onto this code; the long-running `8011` was not touched (it still
  serves pre-CSV code and needs a manual restart).
* **Mistake kept on the record:** driving the removal first hit the page's `confirm()` and, on retry, a
  **synchronous busy-wait inside the page** — which starves the very event loop the fetch callback
  needs, so the log never updated and the evaluate timed out. A page-side wait must yield
  (`setInterval` + a promise). The honest reading of "the log did not change" was *my loop*, not the
  app — the second look, minutes later, showed the removal had completed both times.

## 20. The difficulty follows the challenge, not the ring (2026-12-09, D25)

### 20.1 The report

> *"The outer ring is defaulting fully to white, instead of using our adaptive difficulty first."*

### 20.2 Why it was White — and why that was two mistakes at once

The band of a cell came from the ring index: `map_ring_to_difficulty` normalises the ring by the
radius, so **the outermost ring is band 4 at every radius** (R1 `1,4` · R2 `1,2,4` · R3 `1,2,3,4` ·
R4 `1,1,2,3,4` · R5 `1,1,2,3,3,4`). A ring added by a resize therefore stored White, and the
display rule of the day (`display_bands`, D22a's "highest content-bearing neighbour, one hop") then
**inherited White across the new ring** from the board's old edge, which is full of White
challenges. So the added ring was White stored *and* White drawn, and the ladder never stepped up:
a board grown R2 → R3 read `1,2,4,4` — two White rings, no Red ring at all.

Note what this replaced: D24 (the day before) had *deliberately* frozen every existing band so a
board people are playing against cannot move, and D24a gave the added ring the layer's own band.
D24 was right and D24a was the mistake — it kept the radius as the source of a cell's difficulty
after the contents had stopped coming from the radius.

### 20.3 D25 — an added cell is **undefined**, and its difficulty is extrapolated

* **D25. A cell the layer never banded stores `UNCHARTED_BAND` (0) — "undefined".** Every cell a
  resize adds is undefined: it has no band of its own, because a cell's difficulty now follows the
  **challenges placed around it**, not the ring index. `layer_tiers` is consequently read only when
  a board is *created*; a resize no longer reads the layer at all, so it cannot plant a hotspot
  pocket on ground that is already on the board either (D24b, now by construction rather than by
  care).
* **D25a. What a reader sees on undefined ground is a gradient.** A challenge of band *b* reaches
  exactly *b* steps; each step out is one band lower, and the fall-off never goes below Green.
  *(**Corrected 2026-12-10, D33:** the sentence described the rule as built on 2026-12-09, which
  deducted the hop the cell itself had not taken. The deduction now counts hops only, so the first
  step out costs nothing: a White lights `4, 3, 2, 1` outward, not `3, 2, 1, 1`. The reach — how
  far a band carries — is unchanged; only where each ring falls shifts one ring outward.)*
  A lone Green still lights exactly the six cells touching it —
  which is where D22a's one-hop rule already put a Green, so the floor is not a new idea.
  `UNCHARTED_BAND` (grey, "nothing filled is near") is now reserved for ground no band reaches.
  The reach comes from the band table, never the board: **the walk is bounded by
  `GRADIENT_MAX_REACH = max(CONTENT_BANDS)`**.
* **D25b. This supersedes D22a's F3/F4** (one hop, no decrement — the user's own earlier decision,
  refereed in §17.7). It also supersedes **D24a**. Both are annotated where they stand rather than
  deleted.
* **D25c. The floor is deliberate, and it was found by a test.** A plain decrement with no floor
  makes the ground beside a *Green* challenge read grey — "nothing here", said about a cell with an
  easy challenge touching it. `max(1, b − d)` says "easy ground beside me" instead. The failure that
  proved it was `test_hex_layout.test_the_selector_sits_under_the_tier_name_above_the_label`, whose
  probe board holds one Green at its centre: with the floor, the probe renders as it always did.
* **D25d. Nothing may *write* 0 from a form.** `hex_edit_service.update_tile` still refuses any tier
  outside `CONTENT_BANDS`, so a band, once given, is never taken away through a surface. The node
  editor's Tier `<select>` reports the undefined state in words ("Uncharted (no band yet)") and
  sends **no tier at all** when it is left alone — otherwise the select's first option (Green) would
  have been stamped on a node simply because somebody edited its title.
* **Non-goals:** no migration (nothing stored changed *meaning*: 0 was already "no band", it simply
  had never been stored); no change to creation (a new board's cells are still banded by the layer);
  no change to which band a challenge sits on (a placed challenge still *is* its tier — D14/Q8).

### 20.4 What it pins

**Pins (`spacemarches/test_hex_edit.py` +2, `spacemarches/test_hex_bingo.py` +1 and four re-stated):**

| test | what it would catch |
| --- | --- |
| `test_the_added_ring_arrives_undefined_not_white` (edit) | every added cell stores 0 and carries no challenge — the reported bug, in one line |
| `test_new_ground_reads_the_difficulty_of_what_is_placed_near_it` (edit) | a White at the centre of a grown R3 board draws `4` on its own cell, then `3`, `2`, `1` by step |
| `test_a_board_with_nothing_placed_has_no_gradient` (edit) | grown ground with nothing placed stays Uncharted: a band is never a guess |
| `test_the_band_fades_one_step_at_a_time` (bingo) | on an R5 board: `3, 2, 1, 1` and then grey — the decrement, the floor and the reach |
| `test_a_lone_green_lights_only_the_cells_touching_it` (bingo) | a band reaches exactly its own number of steps; a Green's reach is one ring, not a flood |
| `test_an_empty_cell_shows_the_strongest_band_beside_it` (bingo) | the stronger neighbour still wins, one band down |
| `test_fog_keeps_its_own_badge_and_never_checkers` (bingo) | the storyteller's lifted-fog view reads the gradient too (`3`, not a copy of the neighbour's `4`) |
| `test_a_resize_leaves_the_existing_layer_where_it_is` (bingo) | the added ring stores 0 on a hotspot board as well — no elite is planted by a growth |

### 20.5 As built (2026-12-09j)

* `services/hex_engine.display_bands` — the one derivation, now a bounded multi-source walk that
  carries each challenge's own reach; names, colours, badges and the checkered edges follow it in the
  SVG, the PNG and the canvas, because all three read the same payload field (`display_tier`).
* `services/hex_engine.resize_grid` — the added ring stores `UNCHARTED_BAND`; the layer read is gone.
* `services/hex_layout.py` — the comment on band 0 now says it is a *stored* value since D25.
* `templates/spacemarches/simulspace_hex.html` — the Tier select reports "Uncharted (no band yet)"
  for an undefined node and sends no tier when it is not chosen; the stale comment claiming
  `target_difficulty` could never be 0 is corrected in place.
* **Verification:** `manage.py check` no issues; `makemigrations --check --dry-run` No changes
  detected; `test_hex_edit` **49** + `test_hex_bingo` **121** + `test_hex_layout` **41** = **211
  tests OK**; full suite `manage.py test --parallel 4` — **Ran 1553 tests in 371.179s, OK
  (skipped=1)**. *(The count in the first draft of this line was right and the time was
  invented — written before the suite ran, which is the thing this repository's rules forbid.
  Corrected against the run above.)*
* **Browser check** (`127.0.0.1:8012`, scratch board `J02FIQ`, R2, 15 of 19 cells filled, deleted
  afterwards). Pressing **Add outer ring**: the log read *"Grid is now R3 — 18 node(s) added, 0
  removed. Existing nodes were not touched. 22 position(s) Unassigned."* and the bands the canvas
  drew went from `{Green 3, Orange 5, Red 7, White 4}` to `{Green 3, Orange 11, Red 19, White 4}` —
  White **unchanged at 4**, the whole of the change landing on Orange and Red. In the database: all
  18 added cells stored band 0 with no challenge; the 19 survivors' stored histogram was byte for
  byte the pre-grow one (`{1: 3, 2: 4, 3: 4, 4: 8}`) with the same 15 challenges; and the added ring
  drew only bands 2 and 3, never 4.
* **Mistake kept:** my first cut of the gradient had no floor, so the ground beside a Green challenge
  read grey — caught by a *layout* test whose probe board holds one Green at the centre, not by any
  test written for the gradient. A rule that reads "nothing is near" beside a challenge is a lie, and
  the test that caught it was not looking for it.

## 21. Brief — curating a board's content after it exists (2026-12-09, D26)

### 21.1 The report

> *"It seems like after a board is created, there is no way to adjust the tiles using the database ones
> and/or add more to the database, the current submission seems to do it from scratch."*

Asked what to build first, the user chose **both**, in one pass: put an existing library challenge on a
node, and add or edit challenges in the library from there.

### 21.2 What exists (verified 2026-12-09)

* **A node can be edited, but not filled.** The node editor (`templates/spacemarches/simulspace_hex.html`
  → `tileEditorHtml`, POSTed to the tile API → `services/hex_edit_service.update_tile`) offers **Title,
  Body, Tier, State** only. `TILE_FIELDS = ("custom_title", "custom_body_md", "state",
  "target_difficulty")` — **no field carries content**, so a tile's `challenge_item` cannot be set,
  changed or cleared through any surface once the board exists.
* **The library can only grow.** `/spacemarches/meshapp/` accepts exactly two POST actions:
  `add_challenge` (title, description, category or a new category name, tier — and nothing else;
  `rez_value` is written as the tier, with the comment *"REZ is one per tier unless edited later"*, and
  "later" never came) and `build_board`. There is no edit, no retire, no delete — and the library is not
  reachable from a board's page at all.
* **Placement happens exactly once, by allocation.** `hex_engine.allocate_challenges` is the only thing
  that ever puts an item on a tile, and only `create_hex_session` calls it. A placed challenge's band
  *is* the cell's band (D14/Q8), which is why the node editor's Tier select exists at all.
* **New ground is ready for it.** Since D25 every cell a resize added is *undefined* (stored band 0) and
  draws the gradient from what is placed near it — the natural target for a curation pass, and what S2's
  player-facing charting loop (Q13–Q17, Q20) will write into as well.
* **The store**: `HexChallengeItem` (title, `description_md`, `difficulty`, `rez_value`, `category` FK,
  `is_active`, `created_by`) and `HexCategory`.

### 21.3 Decisions to settle

**All four are answered and all four are built — the answers, and what was made of them, are §21.6.**
The recommendations below are kept exactly as they were written, because they are what was put to the
user and one of them (D26c) was decided against a *different* one of its own options.

* **D26a — the surface.** (i) a **Curate** section in the existing node drawer: search the library by tier
  and category, set or clear this node's challenge; (ii) a board-level *fill every empty node* action (the
  builder's allocation run again over the empty ground); (iii) both. **Recommendation: (i) now**, and (ii)
  as its own small brief if wanted — a bulk fill is a placement people will notice, and it deserves the
  same "say what moved" treatment a re-deal would get. *Decided by: the engineer, or the user.*
* **D26b — what placing does to the node.** The node's band becomes the challenge's tier (D14/Q8, so the
  name matches), its state and text are untouched, and an undefined node stops being undefined.
  **Clearing** a challenge leaves the node empty — and its band returns to **undefined (0)**, so it reads
  the gradient again rather than keeping a band its content is no longer there to justify. *Recommendation
  as stated; decided by the engineer.*
* **D26c — who may edit the library.** `add_challenge` is open to any signed-in member (public challenge
  creation shipped with the Mesh App). Editing or retiring an item is a different power: (i) **its author,
  or staff**; (ii) any Storyteller of any board; (iii) staff only. **Recommendation: (i)**, and **retire
  (`is_active=False`) rather than delete** — a tile may still hold the item, and a board that has it must
  not lose what it says (drop nothing; history is narrower than the present). *Decided by: the user* —
  "whose content is it" is a policy call, not a coding one.
* **D26d — REZ, and an item's tier after it is placed.** Two questions in one: REZ must become editable
  (it is points, not a band, and that is the corner that never got built); and if an item's **tier** is
  edited, the tiles holding it must re-band, because a placed challenge's tier *is* its tile's band
  (D14/Q8). **Recommendation:** REZ editable as a non-negative integer; a tier change re-reads every tile
  holding that item inside the same transaction and reports how many it moved, the way a resize reports
  what it did. *Decided by: the engineer; the user if re-banding on an edit should never happen.*
* **D26e — the open question this leaves, Q27:** *may a Storyteller place a library item on a node of a
  board they do not own?* Today the drawer is Storyteller-only, which answers it by construction for a
  co-Storyteller; a shared-board curator role is a bigger question (Q6 already asks what a steward may not
  do) and is **left open**.

### 21.4 Non-goals for this pass

* The player-facing charting loop (propose → window → lock → rep) — that is **S2**, gated on Q13/Q14/Q15/
  Q16/Q20, and this brief deliberately does not pre-empt it: a curator places content, a player charts
  against it, and only the second one earns rep.
* Bulk re-deal of a populated board (it moves play — its own brief, with a warning, if ever).
* New models: a placement is `HexTile.challenge_item`, which already exists, so no migration should be
  needed — REZ and the retire flag are already columns.
* Deleting an item, or editing one another author owns (see D26c).

### 21.5 What will pin it

Tests that name the key: a non-Storyteller's placement is refused **and writes nothing**; a placed item's
tier becomes the node's band and its name follows; clearing leaves the node **undefined**, not banded; an
item edited by its author re-bands exactly the tiles holding it and says how many; an edit by a stranger is
refused; REZ refuses a negative or a non-integer; retiring an item leaves every board holding it reading
exactly as before. One browser check on the drawer of a live board, because a picker that never rendered
has passed every test ever written about it.

### 21.6 As built (2026-12-10i) — the curation surface, and the two powers it separated

**Every promise in §21.5 is a test now, and the one browser check was done.** `test_hex_edit.py` carries
**32** curation tests in their own class (`HexContentCurationTests`); the module is **81** tests.

**Two doors, and they are not the same door.** This is the whole shape of D26, and getting it wrong is
the way a Storyteller ends up rewriting somebody else's challenge:

| power | who holds it | function | endpoint |
| --- | --- | --- | --- |
| **place / change / clear** a node's challenge | the board's Storyteller (owner or co-Storyteller) | `place_tile_challenge` | `POST /spacemarches/api/hex/<code>/curate/` `{action: place\|clear, q, r, item_id}` |
| **edit or retire** a library challenge | **its author, or staff** (D26c) | `edit_challenge`, `set_challenge_active` | same endpoint, `{action: item_edit\|item_retire\|item_restore, item_id, fields?}` |
| read the catalogue to place from | anyone — it is D4's public catalogue | — | `GET /spacemarches/api/hex/<code>/library/?tier=&category=&q=` |

`hex_access.can_curate_board(session, request)` answers the first and
`hex_access.can_edit_challenge(item, request)` the second (author, or staff — `is_challenge_author` is
the one spelling of "who wrote it", and `can_edit_challenge` reads it). **The board is never consulted
for the second**: an item's author holds it on every board, and a board's Storyteller does not own the
item they placed on it. That is pinned by `test_a_storyteller_of_the_board_does_not_own_the_item_on_it`.

* **D26a — (i), the drawer, as recommended.** A **Curate this node** section is appended to the existing
  node editor in `simulspace_hex.html`: what the node holds (or "this node holds nothing"), a `Clear
  node` button, the edit form when the payload says `can_edit`, and a bounded, filtered, searchable
  library list with one `Place` button a row. The picker opens **on the node's own band** — the common
  case is "something of this tier belongs here" — and a node with no band opens it unfiltered. The
  listing is capped (`LIBRARY_PAGE = 40`) and **says when it stopped**, one row past the page read so
  "truncated" is a fact about the data rather than a guess from a full page. (ii) the *bulk fill* stays
  a non-goal, as §21.4 said.
* **D26b — as stated.** Placing sets `challenge_item` **and** `target_difficulty = item.difficulty` in
  one transaction; the node's text and state are untouched. Clearing sets `challenge_item = None` and
  the band to `UNCHARTED_BAND` (0), so the cell reads the gradient around it again instead of claiming a
  difficulty nothing on it supports.
* **D26c — the user chose (i): its author, or staff.** Retiring is `is_active = False` and **writes
  nothing to any tile**: a board that already carries the item keeps reading exactly as it did, which is
  the whole reason this is a flag and not a delete. The library listing is `is_active=True` **always**
  and never widens for a caller — a retired challenge is met again *on the board that still carries it*,
  where its author or staff is offered **Restore** beside it. That is also how the inverse verb stays
  reachable without the picker ever showing something nobody may place.
* **D26d — REZ is editable, bounded to the product's ladder, 1–4** (not the product's "single digit"
  read as ≤9: the seeder writes `rez_value = difficulty`, the model's help text says 1–4, and
  `hex_engine` floors anything under 1 at 1, so the bound is `min/max(CONTENT_BANDS)` in
  `hex_edit_service` rather than a number invented for the form), and **a tier change re-bands every tile holding the item on
  every board**, in one statement inside the caller's transaction, reporting `moved`. **Recorded as a
  stopgap, not a law** (the user's answer): where a tile's band is *meant* to be decided is the
  reputation/activation and tile-discovery model (S2/S5, Q15/Q16), and this coupling is what that
  replaces. `retier_tiles_holding` is a **second writer** of `HexTile.target_difficulty` beside
  `update_tile`, and its docstring says why it is not a loop of `update_tile` calls: those are per-node
  edits of one board, gated on being *that* board's Storyteller, while an item's tier belongs to its
  author and lands on every board at once.
* **One write path, in the service.** The view parses the body and decides no access; the four functions
  in `hex_edit_service.py` refuse before they write and apply inside `transaction.atomic()`. `TILE_FIELDS`
  is deliberately **untouched** — a tile's *content* is not a field of `update_tile`, so the node editor
  cannot overwrite a curated challenge by saving text over it.
* **The build-time counterpart is not a duplicate.** `hex_engine.assign_items_to_tiles` fills *every*
  position in one pass while a board is created and writes nothing itself; `place_tile_challenge` is the
  one write a **finished** board accepts, for a single node.
* **No migration.** `challenge_item`, `rez_value`, `is_active` and `created_by` were already columns.

#### 21.6.1 Three things the bug pass found

1. **A refusal that said the wrong kind of no.** `place_tile_challenge` distinguishes a retired challenge
   ("That challenge has been retired from the library.") from one that does not exist ("No such
   challenge in the library.") — different problems, different fixes — and the two *retire* refusals were
   made parallel ("already retired" / "already active") after a test caught the second one saying only
   "is active". The endpoint also answers "No such tile on this board." for a coordinate the board has no
   node at, *before* the service asks who is calling: a board the caller cannot see should not be
   distinguished from a coordinate that is not on it.
2. **The list said "yours" about somebody else's work.** The picker marked a row `· yours` from
   `can_edit`, and `can_edit` is true for **staff** — so a staff member reading the catalogue was told
   that sixteen challenges they had never written were theirs. Reading it in the browser is what caught
   it; a test could not, because every test's fixture author *is* the caller. Split into two questions,
   the way it should have been: `hex_access.can_edit_challenge` (**may I change it** — author or staff)
   and `hex_access.is_challenge_author` (**did I write it**), both shipped in the payload, and the
   template now says `yours` only about a challenge the reader actually wrote. Verified live: the same
   rows lost their marker and kept their `Place` buttons and the edit form.
3. **The endpoints answered from a stale board.** `_session_queryset` **prefetches `tiles`**, and a
   prefetched manager hands `session.tiles.all()` back the board *as it was when the session row was
   read* — i.e. before the write the caller just made. So `api_hex_tile_update`'s response carried the
   cell's **previous** `display_tier` and `selector`, and the curation endpoint inherited the same shape
   by being written on that pattern. Fixed for both by reading the node out of the board payload
   (`_tile_from_board`) — one read, one naming pass, so the answer cannot disagree with itself. Pinned by
   `test_the_answers_node_carries_the_band_the_cell_is_drawn_in`.

#### 21.6.2 The browser check (2026-12-10i, dev board `3RP2M6`, R2 inward, integrity 4)

Signed in as a staff scratch user, on a live board: the drawer showed **Curate this node** with the held
challenge and the edit form (`can_edit` true, staff); filtering the picker to **Green** listed four Green
items and **Place** put one on the centre White node — the cell went `White-A` -> **`Green-A`**, band,
paint and name moving together (D14/Q8) — the log reading *"Challenge placed."*; **Save challenge** with
the tier moved to Red answered *"Challenge saved. **5** node(s) re-banded."* and the centre cell became
`Red-A`; **Retire** asked its question in a confirm dialog, then *"Challenge retired."*, with the cell
reading **exactly as before** and the drawer marking the challenge `· retired` and offering **Restore**
(*"Challenge restored to the library."*); and **Clear node** left the cell **unassigned** —
`data-empty="1"`, a `polygon` with `stroke-dasharray: 4px, 4px` (the checker, all three renderings), the
band inherited from the neighbouring White, and the drawer reading "No objective recorded for this node."
The seeded item's tier was put back to 1 at the end, so the shared dev library is as it was found.

## 22. Brief — the difficulty grid: a balanced board instead of a ring ladder (2026-12-09, D27)

### 22.1 The report

> *"I generated a 4 ring version - and the outer ring (green) attempts to fill in the entire outer
> section with green/unassigned. And there is only 1 white tile in the center, and a *ton* of green
> unassigned. I think it should try to push -> center with all the colors, giving more space for white
> & white unassigned? Am I wrong in thinking that's a better user experience? Perhaps this could be
> somehow tied to the 'mesh integrity' numerical intensity? Where this determines if it leans more
> green vs more white across an initial generation?"*

Asked whether the inward law should simply be inverted, the user rejected the frame: *"I think we need
to tweak the algorithm more than simply inverting or rotating it. In reality, on smaller boards we
still want a *distribution* of all 4 colors. Basically creating a difficulty grid - balanced where
corners and center are basically on a grid, that then populates the tiles from. After the grid is
populated the first time, expanding the grid does not *seed* new hard locations (in fact, players
submitting and 'locking in' tiles is what does that.) Instead, it (as mentioned) uses unassigned tiles
as 'user prompt -> reputation games' exploration of concepts."* And on the dial: **low integrity =
harder**.

### 22.2 What the law does today (measured, 2026-12-09)

`map_ring_to_difficulty` normalises the ring by the radius. Inward inverts that normalised value, so
the law is the outward ladder **reversed ring for ring** — and the rings are not the same size:

| R4 inward | band 4 White | 3 Red | 2 Orange | 1 Green |
| --- | --- | --- | --- | --- |
| rings | `[4, 3, 2, 1, 1]` | | | |
| **cells** | **1** | **6** | **12** | **42** |

Outward R4 is `[1,1,2,3,4]` → **7 / 12 / 18 / 24**: the *hardest* band is the biggest. So the two
modes are mirrors in name only — in cell share they are opposites. A mode called *Inward Core Breach*
whose core is exactly one hex is not a core.

Generated for real (rolled-back transaction, nothing written): `24B24H`, 61 cells, **13 filled, 48
unassigned**. Two causes, and only one of them is banding:

1. **the bands**: 42 of 61 cells carry the easiest band on the board;
2. **the supply**: the library holds **four active items per band — 16 in total**. At most 13–16 of 61
   cells can ever be filled, so "a ton of green unassigned" is mostly *no content to put there*, which
   re-banding cannot fix and the curation surface (D26, §21) can.

**It is also a win-condition defect.** `check_bingos` earns a tier bingo by claiming **every** cell of
that band. On that board: a **Green** bingo asks for **42** claims, a **White** bingo for **1**. The
same imbalance that makes the picture look wrong makes the game unfair.

### 22.3 Why "just invert it" is not enough (the user's own point)

| board | today | inverted |
| --- | --- | --- |
| R1 (7 cells) | `[4, 1]` — **two** bands | `[4, 1]` — **two** bands |
| R2 | `[4, 2, 1]` — no Red | `[4, 3, 1]` |
| R3 | `[4, 3, 2, 1]` | `[4, 3, 2, 1]` |
| R4 | `[4, 3, 2, 1, 1]` → 1/6/12/42 | `[4, 4, 3, 2, 1]` → 7/12/18/24 |
| R5 | `[4, 3, 3, 2, 1, 1]` → 1/18/18/54 | `[4, 4, 3, 2, 2, 1]` → 7/42/12/30 |

Inverting fixes R2/R4/R5 and leaves R1 and R3 exactly as they are — and R1, the smallest board, still
has **no Orange and no Red at all**. A ladder cannot do better: it is a function of the ring, so a
board with few rings cannot carry four bands. The shape is wrong, not the direction.

### 22.4 Two constructions measured and rejected

**(a) Seven anchors and a nearest-anchor mosaic.** Anchor = the centre plus the six corners; every
other cell takes the nearest anchor's band; the profile decides where the hard anchors sit, the dial
how many there are (all four bands always ≥ 1 anchor). Every board size then carries all four bands —
R1 (7 cells) is exactly the seven anchors — but the Voronoi cells **merge**:

```
   R R R W W            R4 inward, integrity 3, seven anchors
     R R W W            White = one 20-cell blob across the middle and the left;
     R R W W W          the map is not a pattern, it is four stains.
       W W W W
       O W W W O
         W W W W
         B B W R R
           B B R R
           B B R R R
```

Rejected: the user asked for a grid, and this is the opposite of one.

**(b) A lattice with a lean and a mod-4 period.** `v = frac((q + 2r)/4 + lean·ring/radius)`. Regular,
and it exposed two real faults by measuring rather than assuming:

* the **lean's sign** was inverted — under `inward` the *rim* was collecting the hard cells;
* a mod-4 period has only **four distinct values per ring**, so the integrity dial had **dead zones**:
  integrity 5 and integrity 7 produced the *same* board. A dial that does not move is not a dial.
* a lean measured in **radius fractions** collapses a small board: R1 is a single ring, so a half-cycle
  shift turned its seven cells into a two-colour stripe, losing Orange entirely.

### 22.5 The construction chosen: the difficulty grid

**The law** (`layer_tiers`, the one place a cell's band is decided — D21 unchanged):

```
v = frac((1·q + 2·r)/8 + 0.5/8 + lean · ring / LEAN_RINGS)      # lean 0.5, LEAN_RINGS 4
band = the integrity mix's threshold band for v   (inward:  the hard end is low v)
                                                  (outward: the hard end is high v)
```

> **Corrected 2026-12-10i — what shipped is period 9, basis `(1, 3)`, lean 0.25** (`docs/mesh-app.md`
> §22.12). Period 8 was measured on its **mix table** and never on its own lattice values, and eight
> values cannot resolve the dial: integrity **4, 5 and 6 produced the same R4 board**. The sentence
> below — "period 8 — fine enough that the dial has resolution" — is therefore wrong, and it is kept
> because it is what was believed when the maps under it were made. Everything else in this section
> shipped as written: the lattice, the lean measured in *rings*, the phase putting the centre on the
> lattice's own value, and the guarantee pass.

* **The pattern** is a lattice value, period 8 — fine enough that the dial has resolution, coarse
  enough to read as a grid. **(Corrected: nine, not eight — see the note above.)**
* **The profile decides one thing only**: which end of the ladder is hard. `inward` puts the hard end
  at the core, `outward` at the rim. That is the modes' identity in one line, and it is the whole
  difference between them.
* **The lean** is measured in *rings*, not in radius fractions, so a small board is not collapsed by
  it, and the centre lands on the lattice's own phase: at every integrity the centre reads **White** on
  an inward board (the breach is at the core) and the centre is soft ground on an outward one.
* **A guarantee pass** gives every board all four bands: if the pattern missed one, the cell whose
  lattice value sits closest to that band's own boundary is moved into it — the smallest possible move,
  and the only one that is not a re-roll. Measured: R2–R5 need no move at all; R1 needs **one**.

**Measured (inward, integrity 3, lean 0.5):** every ring carries all four colours where it has room
(a 6-cell ring may not, which is fine — the *board* always does):

| board | Green | Orange | Red | White | all four |
| --- | --- | --- | --- | --- | --- |
| R1 (7) | 1 | 1 | 2 | 3 | yes (1 moved) |
| R2 (19) | 3 | 4 | 7 | 5 | yes |
| R3 (37) | 7 | 9 | 11 | 10 | yes |
| R4 (61) | 9 | 15 | 21 | 16 | yes |
| R5 (91) | 12 | 25 | 34 | 20 | yes |

```
   R4 inward, integrity 3                    R4 outward, integrity 3
     W W R R R                                 B O O R R
     O O B W W R                               W W W B O R
     R R R O O W R                             R R R R W B O
     R R R R R O B W                           O O O O R R W O
     W W W W W R R O W                         B B B B B O R W B
       B B B B W R R O                           W W W W B O R W
         O O O B W R R                             W W W W B O R
           O O O B W R                               R R W W B O
             R O O B W                                 R R W W B
```

Known and accepted: a band with a wide share occupies several lattice steps, so the pattern has
**runs of two to five** equal cells rather than a strict checkerboard. A strict four-colouring (every
neighbour different) is possible — `1 + ((q + 2r) mod 4)` — but it locks the shares at exactly 25 %
each, which kills the integrity dial. Regularity and a variable mix are in tension; this construction
buys the mix and keeps the pattern legible. **If the runs read badly on a real board, the fix is the
lattice period or the basis (a parameter), not the design.**

### 22.6 The integrity dial

`starting_integrity` (1–9, default 3, already on the builder and on `HexSession`) becomes the board's
**difficulty intensity** — the shares the pattern is cut into. Low integrity = a degraded mesh = a
harder board:

| integrity | White | Red | Orange | Green | what landed at R4 (inward) |
| --- | --- | --- | --- | --- | --- |
| 1 | 40 % | 30 % | 20 % | 10 % | W42 R26 O16 G14 |
| 3 (default) | 30 % | 28 % | 24 % | 18 % | W26 R34 O24 G14 |
| 5 | 25 % | 25 % | 25 % | 25 % | W26 R21 O21 G31 |
| 7 | 18 % | 24 % | 28 % | 30 % | W21 R21 O26 G31 |
| 9 | 10 % | 20 % | 32 % | 38 % | W21 R4 O34 G39 |

All nine levels produce a **distinct** board (the mod-4 fault is gone) and the landed shares track the
targets within the lattice's own resolution. **(Corrected 2026-12-10i: this was measured on the mix
table, not on the lattice's own values, and it was false for the period-8 lattice — 4, 5 and 6 agreed.
It is true of what shipped; §22.12 has the measurement.)**

**Two rules about the dial.** It is read **once, at creation**, and never again: a board is a record
(D24), so a player spending integrity in play must never re-shape it — and nothing re-derives the layer
except the creation itself (D25 already removed the resize's read). And it now means two things at once
— *how hard the board is* and *each participant's starting score* in knockout — which is a name doing
double duty, the same sharing that §20.3 had to unpick for a band. **The user chose this**; it is
recorded here so the choice is visible, and Q28 below offers the alternative.

### 22.7 The interaction I found while measuring: tier bingos

`check_bingos` earns a tier bingo by claiming **every** tile of that band, so the grid's balanced
counts are exactly what a tier bingo wants (R4 inward goes from "42 Green claims" to "9 Green, 16
White"). But the user's answer on unfilled cells — **undefined, reading the gradient** — has a second
effect that was not on the table when they chose it: if an unfilled cell stores no band, a tier bingo
shrinks to the band's **content** cells, which on the current library is at most **four**. A win
condition that needs four claims is not a win condition.

So the two changes interact, and the choice is the user's:

* **(i) An unfilled cell keeps its grid band stored and its label** — the tier bingo stays spatial
  ("clear every Green cell"), the board is honest about the shape it was built with, and the *display*
  still reads the gradient for an empty cell (D22a/D25 already do this: an empty cell shows its
  neighbour's band, not its own). The 42-Green problem is solved by the grid, not by hiding the band.
* **(ii) An unfilled cell stores undefined** — the board claims nothing it has not populated, and the
  tier bingo must then be re-defined (content cells only, which is too easy; or the tier bingo goes
  away, or becomes "clear a whole *content* band" with the counts owned by something else).

**Recommendation: (i).** It delivers what the user asked for ("more space for white & white
unassigned" — a real White *region*, not one cell) without disarming a win condition, and (ii) can
follow once there is enough content for a tier to mean something.

**Answered 2026-12-10i — the user chose (i)**, in their own terms: do not solve this by shrinking
bingos to the dev library's thin supply, because production carries far more user-submitted content
than this checkout does. An unfilled cell keeps its grid band **and its label**, the tier bingo stays
**spatial**, and the gradient stays a *display* fact (which D22a/D25 already are — an empty cell draws
its neighbours' band, never its own). **No code changed for this answer**, which is exactly why it is
recorded: the behaviour it decides is the behaviour that was already there, and the alternative would
have been a change nobody had asked for.

### 22.8 Decisions to settle

| | decision | who |
| --- | --- | --- |
| D27a | the grid replaces the ring ladder as **creation's** law for both `outward` and `inward`; the profile only decides which end is hard; `hotspot` keeps its own law over the grid's base (Q23) | engineer (this brief), user may veto |
| D27b | the lattice: period 8, basis `(1,2)`, lean 0.5 over 4 rings — **superseded: shipped period 9, basis `(1,3)`, lean 0.25 (§22.12), because the period-8 lattice dead-zones the dial at integrity 4/5/6** | engineer; **tunable by ear** — §22.5's maps are the evidence |
| D27c | `starting_integrity` 1–9 *is* the intensity: low = harder, read once at creation, never re-derived; 3 is the default and reproduces a hard-leaning board | **user** (already given: "low integrity = harder") |
| D27d | every board carries all four bands, guaranteed by the closest-cell move | engineer |
| D27e | unfilled cells: **(i) keep the band and the label** (recommended) or (ii) undefined | **user** — §22.7 |
| D27f | `map_ring_to_difficulty` **stays** as the hotspot layer's base and keeps its R1–R5 table pin; it simply stops being creation's law | engineer |

### 22.9 Non-goals

* **No expansion seeding** — already true (D25) and re-stated by the user: a growth adds undefined
  ground and players lock tiles into it; that is S2 (Q13–Q17, Q20).
* **No migration** for existing boards: a board stores its bands, so every board built before this
  keeps exactly the shape it was played on.
* **Not the content supply** — 16 items for 61 cells stays true whatever the bands are; that is D26
  (§21) and a curation pass.
* **Not the hotspot layer's own shape** (Q23) beyond inheriting the grid as its base.

### 22.10 What will pin it

`every board size carries all four bands` (R1–R5, and R1 is the hard case); `the integrity dial moves
the mix and no two levels produce the same board`; `the centre is the hard end inward and the soft end
outward`; `the profile changes the lean and nothing else` (two boards, same integrity, one intentional
difference); `creation reads the layer once and a resize reads it never`; `a board built before D27
keeps its stored bands` (the no-migration promise, as a test); and the tier-bingo count per band
(§22.7's decision, in numbers). Plus a browser check on a fresh R4 inward board, because the picture is
the point of this change.

### 22.11 Open questions

* **Q28 — should the intensity be its own field?** `starting_integrity` currently means both "how hard
  is this board" and "what score does each player start with". Splitting them costs a migration and one
  more builder field, and buys two ideas that cannot be confused. *Decided by: the user.*
* **Q29 — does a resize re-derive the grid?** Today: no (D25). With a grid, "grow a board" could
  plausibly mean "the pattern continues outward" — but that would move nothing while *re-labelling*
  ground, and a tier bingo counts labels. Recommendation: **no**, and added ground stays undefined; the
  outer rim of a grown board is charted, not banded. *Decided by: the user.*
* **Q30 — the runs.** If a two-to-five-cell run reads as a blob on a real board, the knobs are the
  lattice period (8 → 12), the basis, the lean, and the mix curve. None of them is structural.
  *Decided by: the user, by looking.*

### 22.12 As built (2026-12-10i) — one parameterised pipeline, and the measurement that changed the spec

**The law is a value, and the value is the whole algorithm.** `spacemarches/services/hex_engine.py`:

```python
@dataclass(frozen=True)
class GridSpec:
    period: int          # the lattice's period, in lattice steps
    basis: tuple         # the step across the hex grid that advances the lattice by 1
    phase: float         # where the lattice sits relative to the centre
    lean: float          # how far the pattern shifts across the board
    lean_rings: int      # ...measured in RINGS, never in radius fractions
    mix: Mapping         # integrity 1-9 -> the share of each band
    guarantee: bool      # move the closest cell so every board carries all four bands
    salt: str            # non-empty = a randomised mode; empty = a *design* (D27's choice)

GRID_SPEC  = GridSpec(period=9, basis=(1, 3), phase=0.5 / 9, lean=0.25, lean_rings=4, ...)
BRIEF_SPEC = GridSpec(period=8, basis=(1, 2), phase=0.5 / 8, lean=0.5,  lean_rings=4, ...)
GENERATION_MODES = {"grid": GRID_SPEC, "brief": BRIEF_SPEC}
```

`generate_bands(cells, *, profile, integrity, spec=None, seed="")` is **the one pipeline**; `grid_bands`
is the pattern before the guarantee pass, and `_guarantee_all_bands` is the last step. `layer_tiers(...)`
gained `integrity=` and `mode=` and routes a ring profile straight to `generate_bands`; `layer_tier(...)`
follows it; `create_hex_session` reads the layer **once**, with `integrity=starting_integrity`, and a
resize still reads it never (D25). A new generation mode is a new `GridSpec` — or a `GENERATION_MODES`
entry naming one; a **randomised** mode is a spec with a non-empty `salt`, which mixes the lattice phase
by `seed`. `resolve_mode(name)` maps a name to a spec and **falls back to the shipped one**: an unknown
mode name is not an error, so a board's stored mode can never fail to build.

**Why the shipped spec is not the brief's.** A period-8 lattice takes only **eight** distinct values, and
the dial works by moving a band boundary across those values — so a boundary that falls *between* two
values cannot be moved at all. Measured on the real pipeline: at R4 inward, integrity **4, 5 and 6
produced the same board**. Period 9 with basis `(1, 3)` gives **33** distinct values at R4 and **9 of 9
distinct boards** across R2–R5. The brief's lattice is kept as the `brief` mode so §22.5's maps stay
reproducible; **it is not what a board is built with.**

**Also as built.** `INTEGRITY_MIX` for 1–9 and `DEFAULT_INTEGRITY = 3` (low = harder, the user's own
answer, D27c); the centre on the lattice's own phase, so an inward board's core is White at every
integrity; the profile deciding **one thing only** — which end of the ladder is hard — which is why the
two profiles are one law read from opposite ends; and the unknown-profile convention settled in the code
(`hard_at_low = profile == "inward"`, matching `map_ring_to_difficulty`, so any other value reads
outward instead of raising).

**Hotspot is unchanged** (D27f): it is still `max(map_ring_to_difficulty, the hotspot law)`, which keeps
`map_ring_to_difficulty` a live caller and its R1–R5 table pin meaningful. Whether a hotspot should sit
on the **grid's** base rather than the ring law's is **Q23**, and it is left open.

**Tests: `test_hex_bingo.py` = 129** (was 121: the difficulty class rewritten around the grid, plus the
guarantee, the dial, the centre, the two profiles, the mode value, the once-at-creation read read and the
pre-D27 board keeping its stored bands) and **`test_hex_edit.py` = 81** (the grid case renamed: growing
the board adds a whole ring, moves nothing, and the added ring stores `UNCHARTED_BAND`).
`test_hex_layout.py` stays **41**. Full suite **1593 OK, 1 skipped** (2026-12-10i).

**Browser check (2026-12-10i)** — a fresh **R4 inward** board (`C3RU7P`) and its outward twin
(`L101DD`) in the shared dev DB. Inward, R4, integrity 3: **19 White / 19 Red / 13 Orange / 10 Green**
of 61 cells, the centre reading **White-A** — against the ring law's `1 / 6 / 12 / 42` on the same
board, which was the report. Outward, same size and dial: 17 / 15 / 21 / 8 with the centre **Green** —
the same law read from the other end, which is all the two profiles are. The page's own payload agreed
with the server (61 cells; centre `White-A`, band 4, `empty: false`), and the four bands all reach the
painted canvas. `docs/hex-bingo-handoff.md` §19 has the record.

## 23. Brief — the submission rail: a player's chart, and the evidence for a mark (2026-12-10j, D28–D32)

**The request.** Two options on one rail, in the user's words: *"1 + 2 seem like the implementation,
with 1 being a selection and 2 being another option"* — a player **charts** an unassigned node
(either selecting a library challenge or writing one), and a player who has **marked** a node
**documents** it, with the evidence rendered *"like an archive of discord messages"*. Either way the
submission carries a **reason**: why this, and why this tier.

**Linked from:** `docs/meshapp-roadmap.md` §2.5 (S2's propose step) and `mesh-app.md` §14 (the
charting brief whose P1/P4 this builds). §14 stays the record of *why* charting exists; this section
is the narrower thing that gets built.

### 23.1 What exists (verified 2026-12-10)

- **A node has exactly two content shapes, and each already has a writer.** Free text
  (`HexTile.custom_title`, `custom_body_md`, `target_difficulty`) through
  `hex_edit_service.update_tile` — Storyteller-gated (D11), and `HexTile.challenge_item` through
  `hex_edit_service.place_tile_challenge` (D26). `HexTile.is_empty` / `label`
  (`spacemarches/models.py:2058`) already name a node with neither **Unassigned**, which is the
  position a chart is written into.
- **A mark is a row, per person, per node:** `HexTileClaim(tile, participant, claimed_at)`
  (`models.py:2105`), created by `hex_engine._mark_shared_tile` (hex_engine.py:1100) on a shared
  board and retracted by `unclaim_tile` (hex_engine.py:1144). `HexBingo` is append-only and records
  the lines/tiers/board a person finished.
- **Joining a board already has one spelling:** `hex_views._get_or_join_participant`
  (`spacemarches/hex_views.py:242`) — one `HexParticipant` per (session, user), unique-backed.
- **REZ is awarded off the node's item, inside the claim** — `record_category_progression(
  participant, tile.challenge_item, first_only=True)` (hex_engine.py:1017). **A node with no item
  pays nothing at all**, in REZ or in progress.
- **A tier bingo counts `target_difficulty`, not content** — `check_bingos` compares the band per
  claimed node (hex_engine.py:1169), so a charted node counts as soon as it is claimed, whatever it
  pays. That is why the grid (D27) and this rail are the same feature seen twice.
- **The library is already readable and bounded:** `GET /api/hex/<code>/library/` (D26),
  `LIBRARY_PAGE = 40`, payload carrying `tier_name`, `rez_value`, `category` and `categories` — the
  exact rows a *selection* chart needs, and `_challenge_payload` already exists to shape them.
- **The bot can read Discord.** `discord.py>=2.3` (`requirements.txt:13`); `run_discord_bot.py`
  (2,935 lines) with the async handlers in `services/discord_bingo.py` (466); `HexSession` already
  stores `discord_guild_id` / `discord_channel_id` (the board's own announcement). **Nothing stores a
  message as evidence** (roadmap §2.4).
- **The project's sanitiser** for authored markup is nh3, already wired for the pack-HTML path
  (`ep2_service.sanitize_ep2_html`).

### 23.2 What is missing precisely

1. **A submission** — a row (who, when, what, and *why*) that is not an edit to the node.
2. **A judgement** — accept or reject, where acceptance means writing the node through the writer
   that already exists for that kind.
3. **A rating** — advisory today, and the shape the community's *"it was really Orange"* will be.
4. **Evidence** — a row recording a link, its message id, and the message's own text captured at
   submit time, plus a renderer that shows it as an archived message.
5. **The rail itself** — one bounded, board-level list, and the per-node form that creates rows in it.

### 23.3 What the data does not support (recorded, not faked)

- **No rep.** Q15/Q16 are untouched: nothing in this pass writes a rep delta (§14.4 P2 stays unbuilt).
- **No clock.** The window (Q20) is not built, so nothing expires — the rail says a proposal is open
  until it is judged rather than pretending it is provisional for 48 hours.
- **No frontier.** Q13's option (c) is not the gate, and "reached" has no definition to implement.
- **No message capture from the web process.** The web app holds no Discord credentials, so a link
  submitted there is captured only if the submitter pastes the text, or the **bot** fetches it (23.7).
- **No attachment storage.** An image inside an evidence message stays a link; the media pipeline that
  exists for letters/dossiers is not wired to Spacemarches boards (Q34).
- **A charted node pays no REZ when claimed**, because REZ is read off `challenge_item` (23.1). That
  is Q16's question, and it is *visible*: the rail says so on the node rather than the reader
  discovering it after the fact.

### 23.4 Decisions — the four put to the user, and the answers (2026-12-10j)

* **D28 — the gate is "signed in", and submitting is what joins you to a board.** Q13 = **(b) any
  signed-in user**, the user's reasoning being that *"them charting something they have never played
  on is them joining as a participant of that board"*. So the submission write path calls the same
  get-or-join the claim path calls, and a charter appears in the board's Players count. *Answered by
  the user; the alternative (c) becomes a mode instead (D32).*
* **D29 — a chart is a selection or written fresh, and acceptance reuses a writer rather than adding
  one.** A *selection* fills `challenge_item` on acceptance through `place_tile_challenge`; a *written*
  chart fills `custom_title` / `custom_body_md` / `target_difficulty` through `update_tile`. Both are
  Storyteller-gated writes that already exist, and the reviewer is the Storyteller either way, so no
  new way to write a node is created. *Answered by the user ("both").*
* **D30 — the Storyteller decides; a rating is advisory and decides nothing yet.** One rating per
  participant per submission, and the rating is *about the tier* — the one thing Q15/Q16 can ever
  charge for — shown as a tally beside the proposal. *Answered by the user ("Storyteller, plus an
  advisory rating"), who accepted that an advisory rating has no mechanical consequence in this pass.*
* **D31 — evidence is recorded, and it documents its own submitter's mark.** The row stores the link,
  the parsed ids, and the text captured at submit time (nh3-sanitised) so **a deleted message cannot
  unscore it**; a mark is *documented* by **derivation** (a claim plus an accepted evidence row for it),
  never by writing to the claim — so retracting a mark cannot leave a lie behind. The card renders the
  archived message: author, timestamp, body, attachments as links. *Answered by the user ("#1 + #2",
  and "if we can… render the submitted text… treat it like an archive of discord messages").*
* **D32 — the frontier is a mode, not the gate.** The user's steer: Q13's (c) — "you may only submit
  on ground you have reached" — becomes a **fifth board mode** (Fog of War / Exploration Frontier),
  where the frontier rule is what the mode *means*. Recorded here, **not built**: Q33.

### 23.5 Non-goals for this pass

Rep and the ledger (Q15/Q16); the submission window, expiry and lock-in (Q20); any consequence of a
rating; moderation and reporting; an image/media pipeline; the frontier mode itself; notifying a
submitter when their chart is judged; and **any second writer onto a node** — acceptance goes through
`hex_edit_service` or it does not happen.

### 23.6 What will pin it

- A submission is **append-only**: a judged submission cannot be judged again, and a refusal writes
  nothing and hands back what was typed.
- **Acceptance writes the node through the existing writer for its kind**, and a *selection* chart's
  acceptance sets `challenge_item` **and** `target_difficulty` together (D14/Q8), in one transaction.
- **A rejected chart leaves the node exactly as it was** — same `is_empty`, same `target_difficulty`.
- **One submission per kind per person per node** (the unique key), refused as itself rather than a 500.
- **Evidence documents by derivation**: with an accepted evidence row the node reads *documented*;
  retract the mark (or reject the evidence) and it stops, with no claim row edited either way.
- **A capture is sanitised** and a link that is not a Discord message link is refused, naming what a
  link must look like.
- **The rail is bounded** (`SUBMISSION_PAGE`) and reads one row past the page, so *truncated* is a fact
  about the data rather than a guess from a full page.
- **A non-participant cannot be refused for not being one** (D28): submitting joins them, and the test
  asserts the participant row exists afterwards.

### 23.7 Open questions (Q31–Q34)

- **Q31 — what does an advisory rating *do*, and when?** (a) nothing, until Q15/Q16 are answered — it
  is a tally and a record of what people thought (this pass); (b) the Storyteller sees it as a
  recommendation when resolving; (c) at a threshold it *becomes* the resolution. *Decided by the user;
  (a) ships now and the others need Q14/Q15.*
- **Q32 — what bounds submissions?** (a) the unique key alone: one open proposal per person per node
  per kind, and a board may hold as many as it has nodes × people (this pass); (b) a per-board cap of
  open proposals, with a queue; (c) a cap per person per board. *Decided by the user.*
- **Q33 — the frontier mode (D32).** Which mode value, and what *reached* means: (a) adjacent to a node
  you have marked, (b) the outer ring, (c) your own marked nodes *plus* anything one step beyond them.
  It also decides whether the mode forbids *submitting* only, or also *claiming*. *Decided by the user.*
- **Q34 — an image in the evidence.** (a) the captured text only, with the link kept so a reader can
  follow it while it lives (this pass); (b) store the attachment through the project's media pipeline;
  (c) refuse evidence whose message has attachments. *Decided by the user; (b) needs a storage
  decision before it can be built.*

### 23.8 As built (2026-12-10j, landed as `eed4b1f`)

**Everything in §23.6 is pinned by `spacemarches/test_hex_submission.py`.** The surface:

- **Model — migration `0030_hex_submission_rail`:** `HexTileSubmission` (`kind` chart|evidence,
  `state` proposed|accepted|rejected, FKs to session/tile/participant, `reason`, the chart fields,
  the evidence fields, `resolved_by`/`resolved_at`/`resolution_reason`) and `HexSubmissionRating`
  (`tier`, `note`, one row per participant per submission). Uniqueness is a **partial** constraint,
  `hex_one_live_submission_per_kind` on (tile, participant, kind) with
  `condition=~Q(state="rejected")` — the row the first draft called `unique_together` was replaced
  rather than left beside it, because **a refusal must not take the node from the person**: a
  rejected row sits outside the key and their retry is not blocked by the row that refused them.
- **Service — `services/hex_submission_service.py`** is the only writer. Acceptance **delegates**:
  a selection chart goes through `hex_edit_service.place_tile_challenge` and a written chart through
  `hex_edit_service.update_tile` (D29: no third write path to a tile), so the node keeps every rule
  it already had. Evidence never writes a tile at all.
- **Door — `GET|POST /spacemarches/api/hex/<code>/submissions/`** (`hex_views.api_hex_submissions`),
  reading public like the library and the board it sits on, `SUBMISSION_PAGE = 40` reading one row
  past the page so `truncated` is a fact. The body shape every hex write here uses:
  `action` = `submit` | `rate` | `resolve` | `withdraw`.
- **Permissions — `hex_access.can_submit`** (any signed-in reader, D28) and
  **`can_resolve_submission`** (the board's Storyteller, D30). Submitting **joins the board**
  (`hex_service.get_or_join_participant`, the one spelling of "join", which the old
  `hex_views._get_or_join_participant` now calls) — so a charter appears in the Players count and
  cannot be a face outside the roster.
- **The rail** sits in the board page (`simulspace_hex.html`): a header with the open count and
  filters, cards newest-first, the node drawer's own submissions beside the node they are about,
  and the two forms — **Chart this node** (library selection *or* written fresh, plus the reason) and
  **Document the mark** (link, the words, who wrote them, why). Evidence renders as an archive card:
  the captured author, the message text, `PASTED BY THE PLAYER`, *Open in Discord*, and
  *Confirmed by the player* with its timestamp.

**Decisions taken while building, all recorded here because the brief left them open:**

- **Evidence is accepted as it is written** (`resolved_by` empty reads *"Confirmed by the player"*),
  and a Storyteller may **only reject** it — the server refuses `accept` on evidence with "Evidence
  is confirmed as it is submitted — a Storyteller may only reject it." A mark and its own words are
  not a proposal for someone else to sign off; the rail's judgement is reserved for charts (D30).
- **The capture text is required; a link alone is refused** ("Paste what the message said — a link
  alone dies with the message."), because the web process holds no Discord credentials (Q22's
  answer for this pass). `captured_from` is `pasted` now and `bot` is reserved for a future capture
  command — not wired into `run_discord_bot.py` in this pass.
- **`documented` is a derivation, never a write:** `documented_nodes` = the viewer's marks ∩ accepted
  evidence rows on them, so retracting a mark (or rejecting the evidence) stops the node reading as
  documented with no claim row edited either way. The drawer's *Evidence · documented* chip and the
  board payload both read it; nothing stores it on the tile.
- **Ratings are advisory and do not join the board** — "Mark or chart a node on this board before
  rating" — and the log line says what it means: *"Rating recorded — it advises the Storyteller, it
  does not decide."* Q31 stays open.

**Mistakes made in this pass, kept on the record:** the attachment probe used
`bool.startswith` (a `KeyError`-free `getattr` returning a bool) and raised `AttributeError` on the
first real attachment; the "already submitted" check did not exclude rejected rows, so a retry hit
the constraint as a 500 instead of being refused as itself; `resolve_submission` tested `is_open`
before `is_evidence`, leaving the evidence branch unreachable; `_int_or_none(True)` turned `true`
into tier 1; a multi-line `{# ... #}` printed to the reader (`test_templates` caught it, `{% comment %}`
fixed it); the drawer's fixed-height foot hid both forms behind the curator's list until the order
changed; and `tile.is_empty` was read where the payload spells it `empty`. One finding that is not
a bug but changes how the rail is written: **`hex_engine.selector_names` is viewer-relative** —
`include_locked` fog names 56 cells differently on a 45-empty board (`L101DD (-1,0)` is *Orange-B* to
a Storyteller and *Orange-C* to a player), so the rail computes selectors **once per page** with
`include_locked=can_resolve_submission` and never per card.

**Not built in this pass:** D32 the frontier mode (Q33 — recorded, not faked), a bot-side capture
(`captured_from="bot"`), and image attachments (Q34).

## 24. Brief — the difficulty a player *sees*, the shape a board is born with, and the rail as a content door (2026-12-10k, D33–D36)

**The report, in the user's words.** *"The difficulty changes made it so the unassigned tiles next to a
high difficulty, graded down a step. Rather than having the tiles next to a white, asking for a white
submission — it now seems to prompt for a red (the lower step). Step down should be one further away.
**ALL** map generation types now use a random algorithm, instead of a gradient from high -> low (which
is what the 'random elites' should be. And even that is not correct, as it's **chosen** every spot
randomly, instead of choosing and placing the 'white' (hardest) spots, and generating the gradient from
there.)"* — and then a direction: *"I think we can use the same submissions rail/flow for the 'user
submitted dossier entries'. (Including the pack data we previously made a .csv import for.) Allow users
to help curate/update the compendiums first with official content, then with homebrew/custom."*

### 24.1 What exists (verified 2026-12-10k, against the code)

- **The step-down is one hop too eager.** `hex_engine.display_bands` (hex_engine.py:510) walks a
  frontier out from every content-bearing cell and reads `reading = max(1, source - (taken + 1))`
  (hex_engine.py:566) — so the ring **touching** a White reads band 3 (**Red**), and a White lights
  `3, 2, 1, 1` over four rings. This is D25's own sentence (*"one band lower per step"*), and it is why
  a player standing next to White ground is asked for a Red submission.
- **The two ring profiles no longer have a shape.** `layer_tiers` (hex_engine.py:413) routes `outward`
  and `inward` through `generate_bands(..., spec=resolve_mode(mode))` → `GRID_SPEC` — a period-9
  lattice (D27). Measured on the boards left in the dev DB: `C3RU7P` (inward R4, 10/13/19/19) has
  **26%** of adjacent pairs sharing a band and **44** pairs jumping three bands; `L101DD` (outward R4,
  7/22/15/17) **26%** and **28**. The area mix is good; adjacency is noise.
- **The hotspot profile is the only one that is a gradient** — `max(map_ring_to_difficulty, HOTSPOT_TIER
  − distance to nearest elite)`, `hotspot_coords` seeding the pockets. `K4FR7A` (R5): 4/4/51/32, **57%**
  of adjacent pairs sharing a band, **zero** three-band jumps. So the *elites* mode reads as the
  gradient the user wants and the two plain profiles read as the random one — exactly backwards.
- **The elites' hard spots are spaced, not "every cell rolled":** `hotspot_coords` picks
  `max(1, radius // 2)` pockets on the inner half, at least two steps apart, seeded by the session
  code (D21). Its base, however, is still the **ring law** (`map_ring_to_difficulty`), which is why R5
  comes out 4/4/51/32 — top-heavy at Red/White — and why Q23 (grid base vs ring base) is open.
- **The content door the rail could become already has one write path.**
  `spacemarches/services/ep2_csv_service.py` validates a whole file and writes per row through
  `validated_entry_data` + `persist_custom_entry` (the CSV brief's own split, `docs/ep2-content-import.md`
  §8); `design_pack_service.ensure_can_edit_design_pack` is the door, and it **refuses `is_official`
  packs outright** (`design_pack_service.py:182`, staff included). The D26 curation surface already
  lets a user author a library challenge and edit *their own* item (`can_edit_challenge` = author or
  staff), on exactly the rail-as-proposal idea, one table over.

### 24.2 What is missing precisely

1. **The display gradient's step-down starts one ring too close** (D33). The floor (`max(1, …)`) and the
   reach (`taken >= source`) are right; the decrement is not.
   *(**Built 2026-12-10, §24.7:** the deduction counts hops, not hops + 1, so a cell touching a
   White now reads White.)*
2. **A construction that is a gradient *and* balanced** (D34). The ring law has the shape and the wrong
   areas (inward R4 = 1/6/12/42 — the complaint D27 answered); the lattice has the areas and no shape.
   Neither is what the user is asking for: **place the hard spots, then grade outward from them.**
3. **The elites mode should be the same construction with random *placement*** (D35) — the randomness
   belongs in *where the White spots are chosen*, spaced on purpose, not in each cell's value (Q23's
   "derived vs placed hotspots" is the same question, one level down).
4. **The rail is node-shaped only.** `HexTileSubmission` points at `(session, tile, participant)`; an
   entry proposal points at `(pack, entry)` — a different subject with the same flow.

### 24.3 Decisions to settle

- **D33 — the step-down moves one ring out.** *Recommended:* `reading = max(1, source - taken)` — a
  cell touching a White **is** White ground, Red begins one hop further, and the reach stays four rings
  (`4, 3, 2, 1`). *Alternative (a):* keep the shift **and** stretch the reach to five rings
  (`4, 4, 3, 2, 1`), which puts one more ring of hard ground under every White.
  *Decided by the user 2026-12-10 — "Shift one ring"; built in this pass (§24.7).*
- **D34 — the ring profiles are born as a gradient from placed seeds.** *Recommended:* one function
  `bands_from_seeds(cells, seeds, *, reach, floor)` becomes creation's law for **all three** profiles,
  which differ only in where the seeds come from and how strong they are: `outward` seeds the rim,
  `inward` the core, `hotspot` a spaced subset of the inner half; each seed carries a band, and a cell
  takes `max(seed band − steps, floor)` (the same `max` construction `display_bands` and the hotspot
  law already use, so empty ground and born ground read alike). The **integrity dial** then decides the
  seed count/strength, which is what keeps all four bands on the board (D27e/D27f stay answered).
  *Options:* the seed *pattern* — (a) ring/corner anchors graded inward (smooth and predictable),
  (b) a coarse anchor lattice with the gradient between anchors (between the two), (c) the ring law's
  own anchors with per-seed jitter. *Decided by the user; (b) is the recommendation, because it keeps
  a measurable share of every band without pretending to be random.* *Built 2026-12-10m (§24.8) — and
  all three options are shipped as selectable patterns, `coarse` being the default.*
- **D35 — the elites' randomness is the placement, not the values.** *Recommended:* `hotspot_coords`
  keeps choosing the pockets (seeded, spaced, inner half) and the gradient is generated from them —
  rather than each cell rolling its own value, which is what a reader sees today as speckle. *Decided
  by the user.* *Built 2026-12-10m (§24.8): `hotspot_coords` supplies the seeds and the one gradient
  does the rest — `max(map_ring_to_difficulty, hotspot law)` is gone.*
- **D36 — the rail is also the content door.** *Recommended:* the same flow (propose with a reason →
  a curator accepts or refuses → refusal writes nothing), with the subject changed: a **single**
  entry proposal for a pack, accepted through `validated_entry_data` + `persist_custom_entry` (the
  CSV lane's own writers — no second content path), against a **new table** rather than overloading
  `HexTileSubmission`, whose FKs are a board and a node. *Options for the gate:* (a) any signed-in user
  may propose, the pack's editor accepts — which needs a rule for **official** packs, since
  `can_edit_design_pack` refuses them (staff-only acceptance is the D26c precedent); (b) proposals
  into official packs are allowed but land as a *correction* queued for staff only, while a pack you
  own is accepted by you; (c) proposals only into packs you own (which answers nothing the user asked
  for). *Decided by the user 2026-12-10: **(b)** — "Official = correction for staff": any
  signed-in user may propose an entry, a pack's own editor accepts into the pack they may write,
  and a proposal into an official pack queues for staff — read as curating official content first,
  then opening homebrew.* *Amended 2026-12-14 (§52): generalised past a single entry — a whole foreign corpus is the same shape, and the three states are the whole of the state.*

### 24.4 What the data does not support

- **A per-cell random *seed* is not a design.** The stated spec — one integer band per cell — cannot
  express "this region is hard"; that is what the seed list is for. So D34/D35 need no migration and
  add no column: the bands stay `target_difficulty`, and a board built before the change keeps the
  bands it stored (the no-migration promise of §22.9).
- **A proposal cannot be reviewed by reading it alone.** An entry proposal that *edits* an official
  row needs the before/after the CSV report already prints (`Row|Column|Value|Problem`) — the data
  holds the proposed payload, so a diff is derivable at read time and must not be stored.
- **An entry has no "mark", so the evidence lane does not transfer.** Nothing on a pack row is owned
  per person the way a `HexTileClaim` is; the rail's evidence half has no subject here, and is out of
  scope.

### 24.5 Non-goals for this pass

- No second content write path: entry acceptance calls the CSV lane's writers.
- No change to what the CSV *file* lane does (bulk import stays a Storyteller/owner door), and no
  attempt to open `is_official` packs to direct writes.
- No new rendering of a proposed entry in the MeshNet bundle (the compendium page shows it server-side,
  like the rest of the pack surface).
- Q23 (grid base for hotspot), Q28 (is intensity its own field) and Q29 (does a resize re-derive) are
  untouched here — D34's seeds are read once at creation, exactly like D25/D27.

### 24.6 What will pin it

- A cell touching a White reads band 4 and a cell two hops away reads 3 (D33), pinned cell for cell
  against a hand-built board, plus the reach staying four rings.
- **Adjacency is the measurable promise of D34:** the share of adjacent pairs sharing a band and the
  number of three-band jumps are both computed from stored bands, so the test asserts a floor on
  smoothness *and* a spread over all four bands — the two numbers this brief was written from
  (26% / 28–44 jumps today; the hotspot profile's 57% / 0 shows what is reachable).
- The elite mode's pockets are **spaced and placed**, pinned by name as the existing `hotspot_coords`
  tests do, and every generated board still carries all four bands (the D27e guarantee).
- A proposal is refused as itself (not a 500) when the entry key is taken, when the caller may not
  write the pack, and when the payload is invalid; acceptance writes **one** row through
  `persist_custom_entry` and a refusal writes **nothing**.

### 24.7 As built — D33 (2026-12-10l)

- **The fix is one line and it keeps everything else standing:** `display_bands` reads
  `reading = max(1, source - taken)` — the deduction counts *hops* rather than *hops + 1*, so a
  cell touching a band-4 challenge reads **4**, the cell two hops out reads **3**, and the reach
  (four rings), the floor (`max(1, …)`) and the bound (`GRADIENT_MAX_REACH`) are untouched. The
  docstring states the rule as it now reads, with the old reading named as the mistake it was.
- **Measured live** (`L101DD`, R4 outward, after a deliberate server restart): the empty-cell tier
  histogram moved `1:7, 2:25, 3:12` → **`2:7, 3:25, 4:12`** — every empty cell that read one band
  low now reads the band beside it, twelve cells moving Red → White and none landing on grey
  (this board's empties all touch content, before and after). The node drawer on `(-1,1)`, touching
  `White-D`, reads **Tier | White** where it read Red, and the chart form's claimed-tier select
  opens on **`4:White`** — the prompt the user asked for: the cell now asks for a White submission.
  One stale-server reading preceded this (the first check still returned Red): `--noreload` was
  running a process started before the edit, and `manage.py check` cannot catch that either.
- **Six expectations re-tuned to the correct rule** — they had pinned the off-by-one, so they would
  have failed the moment the reading was fixed: `DisplayBandTests`' strongest-beside-it case, its
  fog badge (`data-tier="4"`), its fade walk (`4, 3, 2, 1, UNCHARTED_BAND`), its payload
  `display_tier`, and its SVG band draw; plus `test_hex_edit`'s
  `test_new_ground_reads_the_difficulty_of_what_is_placed_near_it`. No test was added or removed.
- **Verification:** `manage.py check` — no issues; `makemigrations --check --dry-run` — No changes;
  neighbourhood (`test_hex_edit` + `test_hex_bingo` + `test_hex_layout`) — **251 tests OK**; full
  suite `manage.py test --parallel 4` — **1654 tests, OK (skipped=1)** in 421.453s (the D28–D32
  baseline count, unchanged because D33 changed expectations rather than test counts).
- **Not in this commit:** D34/D35 (generation as a gradient from placed seeds, with the three
  selectable algorithms and a shareable seed) and D36 (the entry rail) are still to be built;
  §24.3 already records their answers.

### 24.8 As built — D34/D35 (2026-12-10m) — the law is a gradient, and the seeds are placed

**The change.** Creation no longer cuts bands out of a lattice (§22/D27). It **places anchors**
and grades every cell outward from them. `hex_engine.bands_from_seeds(cells, seeds)` is the whole
law: a cell reads

```
max(floor, band - max(0, steps - 1))     # floor = 1, steps = hex distance to the nearest anchor
```

which is **1-Lipschitz by construction** — a neighbour can never differ by two bands, so the
defect §24.1 was written about (44 pairs jumping three bands on `C3RU7P`) is not *reduced*, it
cannot happen. A cell *beside* a White anchor **is** White ground; the fall-off starts one ring
out, which is the same sentence D33 taught `display_bands` to read.

**Three selectable patterns** (`GENERATION_ALGORITHMS`, `DEFAULT_ALGORITHM = "coarse"`), all of
them *ring-first from the profile's hard end* — that is what makes the profile mean something
guaranteed rather than likely — and each differing in how a ring is walked and how the dial thins
it:

| key | label | anchors |
| --- | --- | --- |
| `rimcore` | Rim & Core Anchors | rings from the hard end; each ring from a seeded start angle |
| `coarse` | Coarse Anchor Grid | rings from the hard end; each ring ordered by `spec.value` + a seeded phase |
| `jitter` | Ring Anchors with Jitter | rings ordered by `map_ring_to_difficulty`; each ring shuffled by the seed |

`ANCHOR_SPACING = 4` thins the ranking (a White anchor lights seven cells; at spacing 1 a
radius-4 inward board came out 53 of 61 White against a mix asking for 18). **D35 is honoured
literally:** the randomness is *placement*, never a per-cell value, and the hotspot profile is no
longer a second law — `hotspot_coords` supplies the seeds and the one gradient does the rest, so
`max(map_ring_to_difficulty, hotspot law)` is gone. Both keep a caller (`jitter` reads the ring
law's ranking; `coarse` reads `spec.value`), which is why `map_ring_to_difficulty`'s R1–R5 table
pin and the `GridSpec`/`brief`-vs-`grid` seam stay honest rather than orphaned.

**Measured, over every algorithm × profile(3) × radius(1–5) × integrity(1–9) = 405 boards:**

- three-band neighbour pairs: **0** (the lattice era: 28–44 per board).
- all four bands present: **405/405**.
- minimum same-band adjacency: **0.417 at R1** (its ceiling, see below) and **0.38 at R2**, rising
to 0.47–0.52 at R4/R5. The lattice era measured 0.26.
- the centre: band **4** for `inward` and **1** for `outward` at R4 under **all three** patterns.
- the dial: the nine integrity levels make **2 / 2 / 2 / 4 / 7** distinct boards at R1…R5.

**The honest costs, recorded rather than swept up.**

1. *The dial is coarser on a small board.* D27's test said “no two levels agree”; under a gradient
the dial moves *how many anchors survive and which bands they take*, and a five-anchor board has
fewer pictures in it than a lattice had. It is now pinned as “the dial really moves” (≥ 4 distinct
at R4/R5) with the counts recorded, not as nine distinct boards. Filed as **Q35** (§24.9).
2. *R1 cannot be smooth.* Seven cells over two rings is twelve edges and four values; measured
0.17–0.42 depending on the seed, so the adjacency floor is asserted **at R2 and above** with the
reason written beside it, and R1 is still held to all four bands and no jumps.
3. *The smoothing pass exists and was removed.* A local hill-climb that relabels a cell when it
agrees with more neighbours afterwards (without ever buying a colour with a jump) was written and
measured: adjacency rose to 0.60–0.70, and the **mix collapsed** — 59% Orange and Green down to 2%
at R4/integrity 3, because the pass eats the smallest band one cell at a time. That is D27's own
complaint arriving in a new form, so the pass was deleted rather than tuned. It is kept on the
record here because “make it look smoother” is the obvious next idea and this is what it costs.
4. *A set too small to carry four bands is not a board.* With one to three cells the pipeline
answers with the ring law rather than a percentile over one anchor — a radius-0 board is **Green**,
which is what it was before D34 (`test_full_tier_and_full_board_are_bingos` caught the regression
when the percentile made it Red at band 3).

**The wiring (`e4b9980` + this commit).** `HexSession.generation_algorithm` and
`generation_seed` (migration `0031`), the builder offering the pattern and keeping a seed the
player may hand to someone else, and two chips on the board header — **Generation** and **Seed** —
because a seed that is not shown is not shareable. Tests read a board's bands from **the board's own
recipe** (`test_hex_bingo.board_bands`) rather than from a recipe the test invents: since D34 the
seed is part of what a board *is*, and reading it from anywhere else is how a test starts
asserting a board nobody built.

**Verification (2026-12-10m):**

```
manage.py check                          System check identified no issues (0 silenced).
makemigrations --check --dry-run         No changes detected
manage.py test spacemarches.test_hex_bingo            137 tests OK
manage.py test spacemarches.test_hex_layout            41 tests OK
manage.py test spacemarches.test_hex_submission        61 tests OK
manage.py test --parallel 4              Ran 1662 tests in 427.487s — OK (skipped=1)
```

`test_hex_submission` (D28–D32, a *different* pass's file) failed 16 of 61 under the new law — all
of them the same cause: its fixture charted the node at `(0,0)` claiming tier 3, which the lattice
put at the centre and a gradient puts wherever the seed says. It is fixed by **pinning the seed**
(`generation_seed="SUBMISSIONS"`, which does put the centre at tier 3) plus an assertion in
`setUp` that says so once, rather than as a `KeyError: 'submission'` in whichever test charts first.
`test_hex_layout`'s label probe got the same pin for the same reason (how much ground carries a band
decides how many badges are drawn, and that test reads the topmost one).

**Browser check (`/spacemarches/hex/XST4FQ/`, a radius-4 inward board built under the new law):**
61 badges drawn, **no console errors**, chips reading `Layer Inward Core Breach · Generation Coarse
Anchor Grid · Seed XST4FQ`. Stored bands on that board: 6 Green / 22 Orange / 21 Red / 12 White of
61. The first check was made against a **stale server**: two `runserver` processes were bound to
127.0.0.1:8012 (one from an earlier session, without this template), so the page rendered the old
header — the same trap §24.7 records, and the second reason to check the *port* and not just the
code. Re-run on a fresh port (8013).

**Not in this commit:** D36 (the entry rail). §24.3 records its answers.

### 24.9 Open questions this pass opens (Q35–Q36)

* **Q35 — how fine should the integrity dial be on a small board?** The dial moves *how many anchors
  survive the thinning and which bands they take*, so the number of pictures it can make is bounded
  by the anchor count: the nine levels make 2/2/2/4/7 distinct boards at R1…R5. The options are to
  let the dial move the anchor **spacing** as well as the bands (more pictures, fewer anchors of hard
  ground), to accept the coarse dial and say so in the builder (the honest cheap one), or to mix into
  the *cut* line as well as the count. *Decided by: the user* — currently the middle one, asserted as
  a move rather than a count.
* **Q36 — is a smoothing pass worth having at a price the mix can survive?** The pass that was
  written and deleted (§24.8, cost 3) bought adjacency 0.38 → 0.60 and paid 59% Orange with 2% Green.
  A version that reserves a floor per band, or that only smooths cells *inside* a band's own region,
  might keep both. Worth doing only if a real board still reads as speckle — which is Q30's question,
  asked of the eye. *Decided by: the user, by looking.*

## 25. Brief — the range is 3–7, and the canvas grows with the board (2026-12-10n, D37–D38)

Asked for in one line ("can we change the ring radius range from 1–5 to 3–7"), and answered with
three more decisions: the canvas grows rather than the cells shrinking, the range binds at the
builder and the resize control **plus a soft rail** on programmatic creation, and two defects on the
tile panel that the same pass was asked to fix.

### 25.1 What exists (verified 2026-12-10n, against the code)

* **The cap is a single constant with one home**: `hex_engine.MAX_GRID_RADIUS = 5` (and the comment
  above it naming Q11 as the reason it could not pass 5). Two views read it (`hex_views.MAX_RADIUS`,
  `radius_choices = range(1, MAX_RADIUS + 1)`), the resize guard compares against the same constant,
  and the Discord command carries its own, narrower range — `Range[int, 2, 3] = 2` — spelled out in
  `run_discord_bot.py`.
* **Three creation doors**: the Mesh App builder (`_parse_builder` → `create_hex_session`), the board's
  resize control (`hex_edit_service.edit_grid` → `hex_engine.resize_grid`), and `/bingo start`
  (`discord_bingo.start_bingo_session`). `create_hex_session` itself validated nothing: `grid_radius`
  was whatever the caller passed, and its default was **2**.
* **The board's radius is stored** (`HexSession.grid_radius`, default 2, help_text "2 = 19 hexes,
  3 = 37 hexes"), so a board keeps the shape it was built with and old boards exist below any new
  floor.
* **The drawing box is fixed**: `hex_svg.SVG_WIDTH/HEIGHT = 800/820` with `BOARD_PADDING = 42`, and
  `hex_layout.fit_hex_size` squeezing whatever the board is into it. The template mirrors the same
  numbers in JS (`SVG_W/SVG_H/PAD/MARGIN` + `fitHexSize`) because it re-renders after every write.
* **Measured before the change** (fixed box): R1 128.68-unit cells → R5 36.87 → **R6 31.29, R7 27.17**,
  which at 800 px wide is a 7 px label — the legibility cliff, not a hang (§24.2's numbers were
  confirmed at R6/R7 with 0 jumps and 0 missing bands).
* **Two defects in the tile panel**: `.hex-drawer` scrolls `#hex-drawer-body` only, and the *foot* —
  claim button, Storyteller toggles, node editor, chart form, document form, submission rail, curator
  picker — has no overflow at all under `overflow: hidden`; and the curator's library list is a
  15 rem box with a second scrollbar of its own.

### 25.2 Decisions to settle

* **The range itself** — 3–7 (the request's own numbers), with 3 = 37 hexes and 7 = 169. *Decided by:
  the user.*
* **Where it binds** — builder + resize + a soft rail for programmatic creation. *Decided by the
  user:* **builder and resize refuse; `create_hex_session` warns and builds anyway.** The alternative
  (clamp everywhere) would have moved 57 fixtures at R0–R2 and taken the smallest board out of the
  product's vocabulary; the rail's job is to make the out-of-range board *say so*, not to stop a
  probe or the Discord bot from existing.
* **The Discord range follows** — `Range[int, 3, 7] = 3`, imported from the engine. *Decided by the
  user.*
* **Legibility at R7** — the user's answer: build a canvas that grows for big boards (not accept
  small cells, not ship 3–6), as groundwork for the fog-of-war engine that will want zoom.

### 25.3 Non-goals for this pass

* The Discord bot's **PNG** stays a fixed 800×800 square (Q37) — a bot board is a preview; the URL is
  the canvas.
* No viewport *band* renderer: at R7 the whole board is still drawn (169 tiles), because the
  measurement says it costs 0.03 s.
* No change to *what* a radius means (bands, anchors, seeds) — D34's law is untouched by the range.
* No fog-of-war/zoom-to-reveal work: this pass makes a big board readable, not explorable.

### 25.4 As built — D37 (2026-12-10n)

| Where | What changed |
| --- | --- |
| `hex_engine` | `MIN_GRID_RADIUS = 3`, `MAX_GRID_RADIUS = 7` (was `MAX_GRID_RADIUS = 5`); `resize_grid` refuses outside the range ("Choose a radius between 3 and 7."); `create_hex_session` default `3` and a **soft rail** — a `RuntimeWarning` naming the radius and the range, never a refusal |
| `hex_views` | `MIN_RADIUS`/`MAX_RADIUS` from the engine, `radius_choices = range(3, 8)`, the builder's message, and `svg_min_cell` in the canvas context (formatted `%.4f`, so no locale can hand JS a decimal comma) |
| `hex_edit_service` | the shrink floor is `MIN_GRID_RADIUS`, with the message naming it; a board built before the range moved can still be grown into range |
| `models` + migration `0032` | `grid_radius` default 2 → 3, help_text "3 = 37 hexes, 7 = 169 hexes (the supported range is 3-7)" |
| `run_discord_bot` | `Range[int, hex_engine.MIN_GRID_RADIUS, hex_engine.MAX_GRID_RADIUS] = MIN`, description built from the same constants |
| `hex_layout` | `unit_extents(coords, margin)` — the one measurement of a board's footprint; `fit_hex_size` now reads it instead of measuring twice |
| `hex_svg` | `MIN_CELL_SIZE = fit_hex_size(R5)` = **36.868**: the 800×820 box is a floor now, so R6/R7 grow the canvas and the SVG carries `width`/`height` attributes |
| template | `.hex-board-wrap` scrolls (`overflow: auto`), `svg.hex-svg { width: auto; min-width: 100% }`, a zoom bar (− / 1:1 / + / Fit) + hint line, and the client mirrors the floor (`MIN_CELL`, injected) so a re-render agrees with the first paint |

**Measured (server-side probe):** R3 → 800×820 / 57.32; R4 → 800×820 / 44.87; R5 → 800×820 / 36.87
(unchanged, pixel for pixel); **R6 → 928×826 / 36.88; R7 → 1056×936 / 36.88**. The floor holds exactly.

**Measured (browser, fresh port 8021 — 8012/8013 held stale servers):** a radius-7 board built through
the builder as an anonymous Storyteller (`YGF3WU`, 169 tiles) draws 1056×936 in a 614 px column and
pans; the zoom bar is shown and the hint reads "This board is wider than the column…"; Fit → 614,
1:1 → 1056, + → 1320, − → 1056; no console errors. The builder's radius select offers exactly
`3,4,5,6,7`. An R4 board in the same 614 px column draws at its natural 800 and pans too (Q38).

### 25.5 As built — D38 (2026-12-10n) — the tile panel scrolls as one column, and the picker is a selector

`#hex-drawer-scroll` now wraps the body and the foot, and is the panel's only scroll region: the
header stays put (the close button must never be the thing that scrolled away) and everything under
it moves together. Measured: the panel's content is 1424 px in an 865 px region, and after the fix
the foot's bottom lands exactly on the drawer's bottom — reachable, where before the tail of it was
painted past the bottom of an `overflow: hidden` panel with no way to scroll to it.

The curator's picker is a **selector** now: the search field and the tier filter stay, the 15 rem
`overflow-y: auto` list of rows is a native `<select id="hex-curate-item">` ("Clean Ego-Cast
Transfer — Green · 1 REZ · Ego-Casting & Fork Dynamics") plus one **Place on this node** button, and
Enter in the search box searches. Nothing about the write changed: it is still one POST to
`.../curate/`, and the node comes from the drawer's own selection, not from the control.

### 25.6 What pins it

* `test_hex_bingo.HexPlacementTests.test_the_grid_range_is_three_to_seven_rings` — the range *is* a
  product decision, so it is pinned as a number and checked against `generate_axial_coords`.
* `test_hex_bingo.HexMeshAppTests.test_the_builder_offers_exactly_the_radius_range_the_engine_allows`
  — read out of the radius select itself, and
  `test_the_builder_refuses_a_radius_outside_the_range` — both ends, both refused, nothing written.
* `test_hex_edit.HexGridEditTests.test_a_board_built_before_the_range_moved_can_only_grow` — the
  legacy R2 promise, and `test_the_engine_refuses_a_radius_the_grid_does_not_allow` — the engine's
  own guard at both ends.
* `test_hex_edit.DrawerLayoutTests` — the panel's body and foot are inside the one scroll region;
  the picker's markup is a select and no longer names the list box it replaced.

### 25.7 Mistakes this pass made (kept deliberately)

1. **A test that scraped the whole page for a value it owned.** The old
   `test_the_builder_offers_every_radius_the_engine_allows` collected every `<option value="N">` on
   the Mesh App page and asserted `1…MAX` were among them — so when the range moved to 3–7 it kept
   passing on the *integrity* and *tier* selects' numbers. It only failed when the radius select
   itself was read, which is the pin it should always have been. **Rule 28** in AGENTS.md.
2. **A count I assumed was on the object.** `test_builder_reports_selections_that_did_not_fit` was
   rewritten to assert `session.unplaced_selection_count`, which is an attribute *creation returns*
   and not a column — a fresh `HexSession.objects.get(...)` has neither counter, deliberately (they
   are what this build did, not what the board is). The test reads the numbers off the message the
   page shows, which is where a reader meets them.
3. **"Warn, never block" is not free.** 16 tests failed on the first run: seven builder POSTs at
   R1/R2, the resize floor (a radius-2 fixture could no longer be shrunk, and three tests that
   marked a ring to refuse a removal were suddenly below the floor), and the two counters above.
   Every one was a *real* consequence of the decision rather than a stale number, which is the best
   evidence that the soft rail was the right shape of guard: the door that changed behaviour for
   tests is not the one tests go through.

### 25.8 Open questions this pass opens (Q37–Q38)

* **Q37 — should the Discord bot's PNG grow like the page?** It is still a fixed 800×800 square
  (`hex_renderer.CANVAS`), so an R6/R7 bot board draws *smaller cells* than the page it links to.
  A bot board is a preview and a Discord upload has a size cost, but the two renderers disagreeing
  about a cell is the kind of drift §24.6 already has a rule about. Options: grow the square by the
  same floor, crop/zoom the picture around the centre, or send the URL only past a radius.
  *Decided by: the user.*
* **Q38 — a board narrower than its natural width now pans instead of fitting.** The change gives
  every board its drawn size (`width: auto; min-width: 100%`), so a phone (or a narrow window, as in
  the check above: 614 px column) pans a *small* board that used to be squeezed to fit. Fit is one
  click and the hint says so, but a tablet reading an R3 board is a case the old behaviour served
  better. Options: keep pan + Fit; auto-Fit below a width threshold; or responsive cell sizes below
  a breakpoint. *Decided by: the user, by looking.*

## 26. Brief — the status trigger, the chart door, and the board's approval mode (2026-12-11, D39–D41)

Asked for as one message: *"a slight menu trigger"* — while a board is in **Lobby / Staging** its
Storyteller can edit the ring size and adjust the board from saved library nodes; **everyone,
including anonymous readers**, can see "Chart this tile"; an anonymous charter picks from the
compendium's categories, a signed-in one may *also* suggest their own; and the board's
Storyteller/creator/admin chooses how charts are approved — **Storyteller Approve All**,
**Storyteller Approve Custom**, or a **Rep System Approval** that is TBD.

### 26.1 What exists (verified 2026-12-11, against the code)

* **The status is a label and nothing else.** `HexSession.status` is `lobby | active | complete`
  (default `active`), set by `hex_edit_service.set_status` (Storyteller + not archived), and a grep
  over the whole app finds **no permission, service or view that reads `HexSession.status`** — only
  the header chip and the manage panel's button. The trigger this slice wants does not exist yet;
  the column is waiting for its first meaning.
* **The rail already carries everything a chart needs** (D28–D32): `HexTileSubmission` — kind
  `chart|evidence`, state `proposed|accepted|rejected`, **either** a `challenge_item` **or**
  `title` + `body_md` + `claimed_difficulty`, plus `reason`, a nullable `resolved_by` and a
  `resolution_reason`. `submit_chart(session, participant, tile, *, item_id=…, title=…, body_md=…,
  claimed_difficulty=…, reason=…)` is the one entry, and the *view* resolves the participant.
* **The chart form is already both shapes**: `<select id="hex-chart-item">` whose first option is
  **"— write my own —"**, then proposed title / detail / claimed tier / why. It renders when
  `canChartHere(tile)` = `CAN_SUBMIT && tile.empty && !tile.locked`.
* **Who may chart today**: `hex_access.can_submit` = **any signed-in user** (D28's own answer).
  `can_resolve_submission` = the board's Storyteller. `hex_service.get_or_join_participant(session,
  user)` returns **`None` for an anonymous caller**, and it is the one spelling of "join this board"
  (a claim joins you, so does a submission).
* **A user-less participant is already legal**: `HexParticipant.user` is nullable and its unique
  constraint is gated on `user IS NOT NULL` — a Discord-only member is exactly that row — but
  nothing on the web creates one. The precedent for an anonymous *standing* on a board is
  `hex_access.grant_storyteller`, which remembers an anonymous creator's board code in their own
  Django session (bounded to the last 50).
* **`is_storyteller` has three ways and no others**: creator (signed in), a named co-Storyteller, or
  that session grant. **Staff is not one of them.**
* **The library's axes are tier and category.** `HexChallengeItem` (`difficulty` 1–4 *is* its REZ
  tier, `category` FK, `is_active`), `HexCategory` (slug/name/icon/colour/description/sort order);
  the hub groups by tier (`_challenge_groups`). **There is no "genre"** — the string does not occur
  anywhere in `spacemarches`.
* **The library search does not know what is already on the board**: the drawer's query takes `tier`
  and `q` only, so the same challenge can be proposed for two nodes, or placed on one and proposed
  for the next.
* **Nothing adjusts a board from the library after creation.** A resize is additive and re-deals
  nothing (D24/D25) — deliberately, because people are playing against the board it would move.

### 26.2 What is missing precisely

1. The status gates nothing, so there is no "menu trigger" to point at.
2. No **unplaced** filter exists on the library query, so "chart this node with something not
   already here" is not a thing the picker can offer.
3. Anonymous readers **see no chart form and cannot submit** — and there is **no identity to attach a
   submission to**, because `HexTileSubmission.participant` is a non-null FK.
4. "Write your own" and "pick from the library" are not separated by *who is asking*: both are on
   one form behind the signed-in gate.
5. There is no approval mode, and **the one that means "no waiting" cannot run where the
   submission is made**: `resolve_submission` requires a Storyteller's request, and the write it
   performs (`place_tile_challenge` / `update_tile`) each call `_require_storyteller` again. An
   auto-accept has to be given an actor deliberately rather than faked with one.
6. A lobby resize that re-lays a board from the library does not exist — and it is the one place it
   would be safe, because nothing is at stake yet.

### 26.3 Decisions to settle

* **D39 — who is an anonymous charter?** Whether they become a real (user-less) participant of the
  board, remembered in their own session like the anonymous Storyteller grant — or a submission is
  allowed to carry no participant at all. *Decided by: the user.*
  **ANSWERED 2026-12-11:** *"Hmm - Anonymous, named a single seat 'Audience'"* — the board gets **one
  user-less participant called "Audience"**, created on the first anonymous chart and shared by
  every anonymous reader of that board; a chart of one's own stays the thing an account adds. Built
  as §27.2 below.
* **D40 — what does the lobby resize do?** Whether a resize in Lobby / Staging re-lays the board from
  the library (and whether the control is *only* there), while a live board keeps D24/D25's rule
  that a resize moves nothing. *Decided by: the user.*
  **ANSWERED 2026-12-11: never re-lay, always additive** — *"a slider? 0-99 (regular EP roll -
  perhaps style it the same?) to determine how much of the ring (or perhaps a button for 'one ring' to
  'all board') is populated vs 'unassigned' (defaulting to unassigned if there are no more unique
  tiles to put on board"*. So the lobby trigger is not a re-lay: the ring control keeps D24/D25's
  additive rule everywhere, and what Lobby / Staging adds is a **deploy** — fill *unassigned* nodes
  from the saved library up to a chosen share (0–99, the EP roll's own presentation), never touching a
  node that says anything, and leaving the rest Unassigned when the library runs out of unique
  items. **Recorded and not built** (§27.3).
* **D41 — which approval modes ship, and who may set them?** 'Storyteller Approve Custom' is today's
  behaviour and the only one with no new machinery. 'Approve All' needs an actor for the write;
  'Rep System Approval' is explicitly TBD and there is no tally that decides anything
  (`HexSubmissionRating` records opinions only, Q31). *Decided by: the user.*
  **ANSWERED 2026-12-11:** *"Custom + Approve All"* — both ship, `HexSession.chart_approval` defaults
  to Custom, and **the reputation mode is not offered at all** rather than offered and inert: there
  is no tally to read, so the field's two choices are the two behaviours the code has (§27.2).
* **Does "admins" add a fourth way to hold board authority?** `is_storyteller` has exactly three. If
  staff may set the approval mode (or resize a board they do not own), that is a new rule and gets
  its own test rather than being folded into the existing one silently. *Decided by: the user.*
  **ANSWERED 2026-12-11:** *"Staff joins is_storyteller as a fourth way"* — **D42**: an admin holds
  Storyteller authority on every board (its content, its grid, its rulings, this setting). `is_owner`
  is deliberately untouched, so naming co-Storytellers stays the creator's alone (§27.2, with both
  halves pinned).

### 26.4 What the data does not support

* **A genre.** The library has tiers and categories; "compendium/categories/genre" names one axis
  that exists (category) and one that does not. The picker can filter by tier and category; anything
  called a genre would first have to be modelled.
* **A reputation that decides.** `HexSubmissionRating` stores what people thought; nothing reads a
  tally to make a ruling, and Q31 keeps it that way until someone decides otherwise.

### 26.5 Non-goals for this pass

* The reputation system itself (D41 records the mode's name and ships it *disabled*, or not at all).
* Anonymous users writing their own content — the ask is that they pick from the library.
* Gating *claims* or play behind the status: the ask names the ring-size control and the chart door.
* Re-litigating D24/D25 for live boards: whatever the lobby rule becomes, a board with marks on it
  still never moves.

### 26.6 What will pin it

* The status trigger: a test per rule (what is offered in `lobby` that is not offered in `active`).
* The anonymous door: a chart from an anonymous client lands, is attached to a participant, and the
  *same* browser session gets the same participant back; the service still refuses what it always
  refused (nothing but an empty node, one live chart per node per participant).
* The unplaced filter: a query that never returns an item the board already carries.
* The approval modes: one test per mode, and for 'Approve All' a test that the write happened
  **once**, through the existing writer, with the ruling recorded as the system's rather than a
  person's.

## 27. As built — the chart door is open to the audience, and the board decides how it approves (2026-12-11, D39/D41/D42)

The first half of the same message that produced §26's brief: *"Users of all kinds (public, logged in)
can see the 'Chart this tile' nodes... Public users (anon) can 'chart the tile' with any unplaced
tiles from the compendium/categories/genre. Logged in users additionally get an option to suggest
their own... Storytellers/board creator/admins can choose between '{Rep System Approval - TBD}'
'Storyteller Approve All' 'Storyteller Approve Custom'."*

### 27.1 The rule, in one paragraph

An anonymous reader charts an empty node as the board's single **Audience** seat, choosing from the
catalogue of challenges the board **does not already carry**; a signed-in reader may additionally
*describe* one of their own. Both arrive as the same rail row a signed-in charter has always written
(`HexTileSubmission`, D28–D31), and the board's Storyteller — staff included, since D42 — decides what
happens to it: **Custom** leaves it awaiting a ruling, **All** writes it to the node as it is
submitted and records that no person ruled. The lobby *trigger* in that same message (D40) is decided
and not built; §27.3 carries the design.

### 27.2 What exists now (each pinned by a test that names what it pins)

* **The Audience seat** — `HexParticipant.is_audience` plus a **partial unique constraint on
  `(session)` where `is_audience`** (migration `0033_audience_seat_and_chart_approval`), and
  `hex_service.get_or_join_audience(session)` beside `get_or_join_participant` (the two questions stay
  two functions; the anonymous caller is answered `None` by the account one, on purpose).
  `AUDIENCE_DISPLAY_NAME = "Audience"` is the one spelling of the name. It is a real roster row
  because it owns real content, and its costs are written down at the function: what one anonymous
  reader submits, the next may withdraw. No seat existed before the first anonymous chart and none is
  made for a board nobody charts on.
* **The door** — `hex_access.can_submit` returns **True for everyone** now (it was "any signed-in
  user"); `can_claim` is untouched, so the Audience holds no marks, appears in no bingo and can
  document nothing, and `submit_evidence` refuses it with its own words ("Mark the field first").
* **Staff as the fourth way** (D42) — `hex_access.is_storyteller` gains `user.is_staff` before any
  other standing, so every board write that already asks *this* function opens at once and needs no
  second spelling. `is_owner` does not move: `test_staff_may_not_name_co_storytellers` and
  `test_staff_gets_the_panel_but_not_the_creators_powers` hold that edge.
* **What may be charted** — `submit_chart` refuses a challenge the board already carries (*"That
  challenge is already on this board"*), and `api_hex_library` **omits those items for a caller who
  cannot curate** (a Storyteller's own list is the whole catalogue: placing one challenge on two nodes
  is theirs to do). A written chart from the Audience seat is refused in the service as well as
  unoffered in the form.
* **The approval mode** — `HexSession.chart_approval` (`CHART_APPROVAL_CUSTOM` default /
  `CHART_APPROVAL_ALL`) with `CHART_APPROVAL_CHOICES` as the one list, `hex_edit_service.CHART_APPROVAL_MODES`
  read off it, `set_chart_approval` (Storyteller + editable board + a value the field offers — the
  same shape as `set_status`), the `CHARTS` select and *Set approval* button on the manage panel, and
  the `approval` action on the board endpoint.
* **One write, two doors** — `place_tile_challenge` / `update_tile` each split into the door (which
  asks for a Storyteller's request) and the **write** (`_place_tile_challenge` / `_update_tile`, no
  authority asked). `hex_submission_service._accept_submission` is the one ruling — reached by a
  Storyteller's `resolve_submission` and by a pre-approving board's `submit_chart` — and it is why an
  accepted node is still written by exactly one function per kind of content (D29 holds).
* **A rule's decision is not a person's** — a pre-approved row is `resolved_by = NULL` with a
  `resolution_reason` that says so, the auto-accept runs inside the submitting transaction (a chart
  the writer refuses takes the row with it), and the rail's wording is decided **by the server** as
  `resolution.by_label`: "Ruled by <name>", "Confirmed by the player" (evidence, D31), or "Approved by
  this board's rule". The template used to choose between the first two itself, which told the reader
  a person had confirmed what a rule did.
* **The page** — the rail note reads what *this* board does with a chart (and the payload carries
  `chart_approved_on_submit`, decided in the view from the field's own constant, so neither the
  template nor its JavaScript spells `st_all`); an anonymous reader is told which seat they chart as;
  the chart form's authoring fields (title / detail / claimed tier) exist only for a signed-in reader,
  whose select keeps "— write my own —" as its first option.

### 27.3 D40 — the lobby trigger and the deploy dial: decided, not built

The user's answer is quoted in §26.3. What it means for the code, so the next pass does not have to
re-derive it: `HexSession.status` finally gets a **reader** — a `deploy_staging_content(session, …)`
offered in Lobby / Staging that fills **unassigned** nodes from the library, never moving a node that
says anything (D24/D25 stand at every status) — with the share it fills to as a 0–99 value presented
the way the system's roll is presented, a scope of the new ring or the whole board, and the remainder
left **Unassigned** when the library has no unique items left. It writes through
`hex_edit_service.place_tile_challenge` (the one writer for one node) over a set of nodes the engine's
allocator chose, which is the same division creation already uses: the engine decides *which*, the
service writes *once per node*. The ring control itself is **not** gated on the status.

### 27.4 Open questions

* **Q39 — an exhausted library leaves nothing to chart.** Since D39 a charter may only pick a
  challenge the board does not carry, and creation **deals the library it is built with** onto the
  tiles. On the dev board `1RK1DT` (169 tiles, a 16-item library) every item was placed at creation,
  so the picker was empty until two probe items were added. On production's library (hundreds of
  items) there is a surplus and the rule works; on a small library the charter's door is *"sign in to
  describe your own"*. Options: accept it (the Storyteller grows the catalogue, or the charter signs
  in); let a chart reuse a challenge that stands on a node the reader **cannot see**; or seed boards
  with fewer items than the library holds. *Decided by: the user.*
* **Q40 — what a refusal tells a reader.** A hand-written POST naming a challenge the board carries is
  refused with *"That challenge is already on this board"*, which tells the caller something about a
  node they may not see (a locked cell's content is left out of the board payload). The picker itself
  now discloses nothing (the endpoint filters), so this is the residual: keep the sentence, or answer
  without saying why. *Decided by: the user.* Note that the disclosure is already made by the rule
  itself — an *item that is on the board* is a fact about this board — so the honest fix, if one is
  wanted, is to re-word the refusal rather than to hide the filter.

### 27.5 What the data still does not support

A **genre**: the library's axes are tier and category, and nothing in `spacemarches` says "genre"
(§26.4). A **reputation**: `HexSubmissionRating` records opinions and decides nothing (Q31), so the
third approval mode is not offered rather than offered and inert.

### 27.6 The browser check (2026-12-11, fresh port 8022)

The dev server on 8021 (D37) was left alone and a **new** one started on 8022 with `--noreload`, and
the anonymous half was driven on `http://localhost:8022/...` — a different **host** for cookies, so a
genuinely logged-out session while the 127.0.0.1 session stayed signed in as the board's Storyteller.
Board `1RK1DT` (R7, 169 tiles, all 16 library items placed, plus two items added for this check).
What was seen, on the page and in the DB:

* Anonymous, Custom: `can_submit true`, `audience_display_name "Audience"`,
  `chart_approved_on_submit false`; rail note *"…the Storyteller accepts or refuses it, and nothing
  is written to the node until they do… You are charting as **Audience** — sign in to describe a
  challenge of your own, keep your charts as yours, and document a mark."*; the chart form has **no**
  title / detail / tier field, its select offers exactly the one unplaced tier-1 challenge, and it
  carries the choose-from-the-compendium note. Chart submitted → rail card *"by Audience (you)"* with
  *Withdraw*, log *"Chart submitted — the Storyteller decides."*, and the node still *"No objective
  recorded for this node."* — nothing written.
* Storyteller session, 127.0.0.1: the manage panel's **CHARTS** select offers exactly
  `st_custom` / `st_all` and *Set approval* sets it (*"Chart approval updated."*); after a reload the
  anonymous reader's note reads *"this board approves charts as they are submitted, so it is written
  to the node at once"* and the payload flips `chart_approved_on_submit true`.
* Anonymous, Approve All: chart submitted → log *"Chart submitted — this board writes it to the node."*,
  the node immediately reads *"Category Infosec & Mesh Intrusion · 1 REZ"* with the challenge's
  description, and the rail card reads **Accepted … "Approved by this board's rule"** with the
  auto-accept's own reason. In the database: submission 6 `state=accepted` `resolved_by NULL`,
  `resolution_reason "Approved by this board's rule: it writes a chart as it is submitted."`, one
  `Audience` participant (`user NULL`) holding both charts, and node `(-1, 1)` carrying item 18.
* Storyteller session, same node: the chart form *does* offer "— write my own —" and the title /
  detail / tier fields, and the picker is the **whole** catalogue (the tier filter's 5 items, not the
  charter's 1) — the curator's list, as designed.
* No console errors on any of the three loads.

The board's approval mode was returned to `st_custom` afterwards; the two Audience charts, the seat
and the two probe items (*"Audience Probe — Green"* / *"— Red"*, one still unplaced) are left in the
shared dev DB. The server for this check is on **127.0.0.1:8022**.

### 27.7 The mistakes this pass made, and what each one is worth

1. **A filter in the template read a JavaScript global that does not exist.** The first version of
   "do not offer what the board carries" filtered `curateItems` by `board.tiles` — and `board` is not
   a variable in that page: the parsed payload is `boardData`, and `board` resolved through the
   browser's *named element* globals to the `<script id="board">` element, so `board.tiles` was
   `undefined` and the filter kept everything. A Django test *did* pin the function, and it pinned its
   **source text** — which was exactly as written. The browser check found it in one look: the picker
   offered five challenges, four of them standing on the board. **Rule 28, second lesson: a pin must
   own the *value*, not the text.** The rule moved to the endpoint (`api_hex_library`), where a test
   asserts the list, and the drawer's comment now says why a filter *there* would be a weaker second
   spelling anyway (it cannot see a node's content the reader was never shown).
2. **"Confirmed by the player" for a decision a rule made.** The rail card chose its wording in the
   template from `resolution.by` alone, so an auto-accepted chart fell through to the evidence
   wording. Split into three answers **on the server** (`resolution.by_label`), because the page
   cannot tell an auto-accepted chart from an evidence row by looking: both have no ruler.
3. **A fixture whose challenge was already on the board.** `SubmissionTestCase` created its one
   library item *before* the board — and creation **deals the library onto the tiles**, so every test
   that charted it was charting something the board carried. Under the new rule that is a refusal, and
   eleven tests said so at once. The fix is the fixture's ordering (item after board, with the
   assertion that says why), and the reason it is instructive: the rail's fixtures had been quietly
   exercising "chart with something the board already has" for a year, which is a case the product now
   refuses.
4. **`resolved_by = request.user` for an anonymous Storyteller.** Found by reading `resolve_submission`
   against its own promise while splitting the accept path, not by a test: an anonymous board creator
   *may* rule (their session grant is one of the four ways), and `request.user` is then `AnonymousUser`,
   which the FK rejects with a `ValueError` — a **500 where a ruling should be**. Now
   `_ruling_account(request)`, pinned by `test_an_anonymous_storyteller_may_rule_and_the_ruling_records_no_account`.
5. **A probe script that asserted on the substring `"import re"`** and failed because the file also
   contains `from django.urls import reverse`. Not shipped — but it is the same species as mistake 1:
   a check that matches text will pass or fail on text, and the fix is to assert the thing, not its
   spelling.

---

## 28. Brief — the clock, the frontier, and the seam the hexcrawl needs (2026-12-13, D43–D45)

Asked for as a direction rather than a feature: *"Lets finalize the core django engine, before
getting the discord bot to parity."* Three answers shaped it, and each one moved the work:

* **"Answer the open laws first"** — so this is not a freeze. The six laws the register still holds
  (the frontier, the window, rep, the tile clock, the deletion story, rep networks) get decided and
  built before any Discord work starts.
* **The engine must also serve the Simulspace hexcrawl** — the notes' own line, *"all the work going
  into Bingo is creating the core 'exploration' engine for Simulspace enviroments"*, is now the bar
  the public surface is measured against. That makes the split below (D45) in scope rather than an
  unsolicited refactor.
* **Parity is player actions only** — unmark, chart, document, rule. Curation and board management
  stay web-only, for a Storyteller at a keyboard.

### 28.1 The order the register does not already state

Q21 gates three others, so it is answered first. The window (Q20) is *a duration*; "until difficulty
locks" and "until reputation changes lock" are two more of Q21's four named readings; and
"increased difficulty due to timer-since-last-solve" is the fourth. Rep (Q15/Q16) is a timer too.
Only then does the frontier (Q13/Q33) stand on its own, because it needs a different missing
primitive — a player's *position* — and nothing else here does.

Two of the six are not engine laws, and this pass says so rather than building them:
**Q22 (what survives deletion)** is a *surface* — the evidence row already stores the capture and its
`captured_from`, so what is missing is the catalogue page, not behaviour. **Q25 (rep networks)** is
S5, a different mesh app, whose own row in `docs/meshapp-roadmap.md` still reads *"no design"*.
**Q14 (who judges)** is effectively closed already: D30 made it the Storyteller, D41 added the
board's approval mode.

### 28.2 What exists (verified 2026-12-13, against the code)

* **Nothing in production can fire a timer.** `requirements-prod.txt` is `gunicorn`, `mysqlclient`
  and `redis` — and Redis is a **cache client**, not a broker. There is no Celery, no beat, no cron
  entry, no systemd timer, no worker; `docs/ec2-deployment-guide.md` §4 stands up exactly one
  gunicorn service. All ten commands under `spacemarches/management/commands/` are one-shot seeds,
  imports or `run_discord_bot`.
* **No deadline exists anywhere.** A grep for `deadline|expires_at|expires|scheduled_for|due_at|
  countdown` across `spacemarches/*.py` returns nothing at all. Every time field in `models.py` is a
  fact about the past — `created_at`, `updated_at`, `joined_at`, `claimed_at`, `linked_at`.
* **Deriving rather than storing is already the house pattern.** `selector_names` is derived whenever
  it is needed and never stored (D14/Q10); `display_bands` is derived (D22a/D25/D33);
  `documented_nodes` is a derivation — your marks ∩ accepted evidence rows (D31). A derived clock is
  the same move, not a new one.
* **Three of the primitive the frontier needs do not exist.** No `vision`, `seen` or `visibility`
  occurs anywhere in `spacemarches/services/` or `hex_views.py` (the only `seen` hits in the app are
  local variables in `census_service` and `character_sync_service`). No player *position*: progress
  is `HexTileClaim`, `HexBingo` and `PlayerCategoryProgress`, none of which is a place. No rep row:
  nothing in the database holds a rep delta, which is what §14.4 P2 said would have to be built.
* **Fog of war today is board-level and mark-driven.** `hex_engine._initial_tile_state` opens ring 0
  and locks every other ring in `goals_map`; a mark by **anyone** then unlocks the adjacent locked
  tiles (`claim_or_knockout_tile`'s `unlocked` counter). `display_bands(include_locked=…)` is the fog
  switch, and it is a *caller's* argument — a Storyteller lifts it, or a payload does for a viewer
  entitled to see.
* **The difficulty law is already pure** — cells in, values out: `generate_bands(cells, *, profile,
  integrity, spec, seed)`, `layer_tiers(cells, *, radius, profile, seed, integrity)`,
  `layer_tier(q, r, …)`, `bands_from_seeds(cells, seeds)`, `placement_order(coords, …)`,
  `hotspot_coords(radius, seed)`, `grid_value(q, r, *, spec, seed)`.
* **Exactly one function is where a *card* enters the terrain**: `allocate_challenges(tiles:
  list[HexTile], pool: list[HexChallengeItem], *, …)`. A catalogue item is the only bingo concept
  the geometry takes in.
* **The bingo rules live in the geometry module**: `claim_or_knockout_tile`, `unclaim_tile`,
  `check_axial_win`, `check_bingos`, `_bingo_label`, `RANK_TITLES`, `SHARED_MODES` and
  `record_category_progression` all sit in `hex_engine.py` beside `generate_hex_session`'s geometry.

### 28.3 What is missing precisely

1. **A clock.** No stored deadline, nothing that reads one, and no scheduler to sweep one.
2. **A `seen` that is not `locked`.** The model has one flag doing two jobs, so "this ground is
   revealed but uncontrolled" — the frontier's own definition — cannot currently be expressed.
3. **A player position.** The frontier is a fact about what *you* hold, and nothing records where a
   player stands or what they have reached.
4. **A rep book.** A second currency, deliberately separate from REZ: REZ only goes up, and rep must
   be able to go down.

### 28.4 Decisions settled (2026-12-13)

* **D43 — a deadline is a stored fact and its state is derived at read time.** *The user's answer.*
  No scheduler, no sweeper, no new deploy surface; it ships on the EC2 box as it stands.
  **Consequences, stated rather than discovered later:**
  * The four readings Q21 names stop being four mechanisms and become four *durations* answering one
    question — "has this instant passed?" — computed from a stored instant and `now`. *Until it
    locks in place*, *until difficulty locks* and *until reputation changes lock* differ only in
    which field they read and how long the duration was.
  * **Store an absolute instant, never a remaining duration.** A column holding "4 hours left" is
    unrecoverable once nobody is sweeping it; an `expires_at` can be read by anything later.
  * **Cost, named: nothing can push.** A state that changes at a deadline changes when somebody
    looks, not when the deadline arrives — so "your tile locked" as a Discord message cannot exist
    under D43 alone. That is **D43b, a sweep**, and it is deliberately not built here. D43 is what
    makes it additive: the sweeper would read the same `expires_at` and write the same transition a
    reader would have derived.
* **D44 — the frontier is the edge of controlled ground.** *The user's own words:* *"The frontier is
  the edge of 'controlled' (claimed) territory, and the unclaimed (fog of war seen - if enabled)
  territory. You can go one hop (unless we eventually make 'buildings' such as radio towers that
  extend vision into the Fog of War)"* (their word for the fog, spelled as written).
  * It is a **cell law**, not a player rule — and that is the right answer for the hexcrawl target,
    because "the edge of what is held" is terrain in both games. One derivation, two games.
  * **The answer forced a finding: vision and control are two different things, and the model has
    one.** `locked` today means both "nobody has revealed this ground" and "this is not open yet",
    and it flips on *another player's* mark. D44 needs a `seen` distinct from `locked`, and the
    radio-tower extension needs `seen` to be providable by something that is *not a mark* — a
    building. **D44b (buildings) is designed for and explicitly not built**: what D44 must not do is
    make `seen` a synonym for "claimed by a neighbour", because a tower that reveals ground without
    holding it would then have nothing to write to.
  * Fog of war is optional (*"if enabled"*), so `bingo_standard` and the contested modes are
    unaffected: with no fog, the frontier is simply the edge of claimed ground.
* **D45 — the seam the hexcrawl needs, scoped.** Measured against §28.2 rather than assumed:
  * `display_bands` takes `(q, r, band, state)` triples instead of model rows. Its *answer* is
    already a pure function of those; only its input shape is coupled.
  * `allocate_challenges` splits in two: the engine answers **which cells want content**, the bingo
    layer answers **which challenge**. That is the single place a card enters the terrain.
  * The bingo rules (`claim_or_knockout_tile`, `unclaim_tile`, `check_axial_win`, `check_bingos`,
    `_bingo_label`, `RANK_TITLES`, `SHARED_MODES`, `record_category_progression`) move to a bingo
    module that imports the engine, so the engine module states laws over cells and nothing else.
  * **What is deliberately not included:** the geometry (`hex_layout`) and the difficulty law stay
    exactly where they are. They are already the pure core, and moving them would be churn.

### 28.5 Open questions this pass opens (Q41–Q42)

* **Q41 — is vision per-reader or per-board?** Board-level fog is what exists: one `locked` flag, and
  any player's mark lifts it for everyone. A radio tower implies ground revealed to *someone* rather
  than to all, which decides whether `seen` is a column on `HexTile` or a row per
  `(tile, participant)`. This is the D44b dependency and it can be deferred — but it decides the
  *shape* of D44's field, so deferring it defers D44 too. *Decided by: the user.*
  **ANSWERED 2026-12-13:** *"per reader - with per faction/reputation expansion planned later down
  the line"* — so `seen` is a **row per `(tile, participant)`**, not a column, and D44b's tower and a
  future faction reveal must be able to write the same row. Three consequences, named now because
  two of them are expensive:
  * **Every board read becomes viewer-relative.** `display_bands(include_locked=…)` is a *bool* today
    — a caller either sees the fog or does not. It and `selector_names` and the payload take a
    **viewer** instead, and the template's JS mirror has to draw a fog that differs per reader.
  * **The bot's PNG has no viewer.** A board posted to a channel is one image for everyone, so the
    Discord renderer can only ever show **collective** fog. Per-reader vision is a web-only
    affordance unless the bot renders per participant, which it must not. This is the first place
    the user's "parity is player actions only" answer pays off — it is a limit, not a gap.
  * **The `seen` row needs a `source`.** A mark reveals ground today; a tower and a faction reveal
    will reveal it later. A row that records only *that* a cell was seen, and not *by what*, cannot
    answer "did my tower do this" when the tower is unbuilt.
* **Q42 — whose control defines the frontier on a shared board?** `bingo_standard` and `goals_map`
  tiles are deliberately ownerless: a shared tile carries `HexTileClaim` rows and no `owner`, so
  "claimed territory" is unambiguous on a contested board and ambiguous on exactly the mode the
  community board uses. (a) any player's claim counts, so the frontier is collective; (b) only your
  own claims count, so every player has their own frontier; (c) the frontier is collective but you
  may only chart the ground you personally touch. *Decided by: the user.*
  **ANSWERED 2026-12-13:** *"Collective, but you may only chart ground you touch"* — option (c), and
  it is **two derivations, not one**: the frontier *displayed* is the edge of **anyone's** claims (so
  the community board advances together), while the frontier you may **act** at is one hop from your
  **own** marks. Both are cell laws over the claim rows, so both belong in the engine rather than in
  the view.
  **This collides with D39, and the collision is recorded rather than resolved here.** D39 opened the
  chart door to everyone by giving each board one user-less **Audience** seat — and that seat holds
  **no marks** (`can_claim` still wants an account; `get_or_join_audience`'s own docstring says the
  seat "holds no marks, appears in no bingo, and can document nothing"). A reach rule measured from
  your own marks therefore gives the Audience a reach of **nothing**, which reverses D39 for every
  board. The code already took a side: `hex_access.can_submit` returns `True` unconditionally and its
  docstring says *"a board's frontier is not consulted here because it is a **mode** (D32, Q33) and
  not the gate"*. So the question is **Q43**. The two surviving readings: the frontier gates only
  inside a frontier mode, or the Audience gets a seat-reach at the entry ring so an anonymous reader
  can still chart where they stand.

### 28.6 Now unblocked, and not yet answered

D43 fixes the clock, so these are durations rather than open questions about mechanism:

* **Q20 — what a submission window is.** (a) a fixed duration per tier; (b) a duration the
  Storyteller sets when the chart is proposed; (c) no clock at all — the window closes when the
  Storyteller judges, and "48 hours" is a default rather than a rule; (d) a duration *and* a minimum
  number of voices, whichever comes last. Note that under D43 (c) costs nothing to build and (a)/(b)
  cost one stored instant each.
  **ANSWERED 2026-12-13:** *"The Storyteller sets it per chart"* — option (b). One follow-up, because
  the Storyteller is **not present when a player charts** and does not have to be present at all:
  under D41 a board may pre-approve every chart (`st_all`), so there is no review moment to set a
  duration in. That is **Q44**. The reading that works for both approval modes is a **window the
  Storyteller sets on the board, stamped onto each submission at chart time** — one stored
  `window_ends_at` per submission, one setting driving them, and no dependency on a ruling
  happening.
* **Q15/Q16 — rep.** When it is charged, and what a charted tile is worth. Both need the second book
  (§14.4 P2) that still does not exist, and Q15 is specifically *"the loss is discovered after the
  fact"* — which is a deadline reading, now expressible.

### 28.7 Non-goals, recorded

* **S5 rep networks** — a different mesh app with no design (Q25).
* **D43b the sweep** and **D44b buildings** — designed for above, built later.
* **Curation and board management on Discord** — the user's answer put parity at player actions only.
* **Q22's deletion story** — a surface, not an engine law; the evidence row already carries the
  capture.

### 28.8 Opened by these three answers (2026-12-13, Q43–Q44)

* **Q43 — does the frontier gate every board, or only a frontier mode?** The reach rule and D39
  cannot both be unconditional: a rule measured from your own marks gives the Audience seat a reach
  of nothing, and D39 exists to let anonymous readers chart. (a) the frontier is a **mode** (which is
  what `hex_access.can_submit`'s docstring already assumes, and what D32 proposed) and its gate
  applies only there, so every board built since D39 keeps its open door; (b) the frontier gates
  **every board**, and D39 is reversed or amended; (c) the frontier gates every board *and* the
  Audience seat is given a reach at the entry ring, so an anonymous reader may chart only where the
  board already opened. *Decided by: the user.* Note that (a) is the only option that requires no
  change to code that already ships, and (c) is the only one that keeps both rules true at once.
  **ANSWERED 2026-12-13:** *"A mode — gate applies only there"* — option (a). The frontier is a
  **mode**, its reach rule applies nowhere else, and **D39 survives untouched**: an anonymous reader
  still charts as the Audience seat on every board that ships today. The docstring in
  `hex_access.can_submit` ("a board's frontier is not consulted here because it is a *mode* … and not
  the gate") is therefore **confirmed rather than contradicted**, and needs no change — which is the
  strongest reason this was the right answer: a decision that leaves shipped code alone and an
  assumption that had already been written down in the right place.
  **The cost, recorded:** the frontier mode is now the only mode that behaves differently for a
  signed-in player than for the Audience, so it is the first place a test has to pin *two* readers on
  one board and show them different answers.
* **Q44 — where does a chart's window live?** (a) a **per-board** duration the Storyteller sets once,
  stamped onto each submission as it is charted — works under both D41 approval modes, one setting to
  document; (b) a duration the Storyteller types **when ruling** on that chart — maximum control,
  but a board set to `st_all` never gives them the moment, and an unruliied chart then has no window
  at all; (c) both, with the board's value as the default and the ruling able to override it. *Decided
  by: the user.*
  **ANSWERED 2026-12-13:** *"Both — board default, ruling can override"* — option (c). The board
  carries the duration; every submission is stamped from it at chart time; a Storyteller ruling may
  override that one chart. Two consequences to build against: under D41's pre-approve (`st_all`) there
  is **no ruling**, so the board's default is the only window that board will ever have — the
  override is a privilege of the `st_custom` mode, not a general one; and an override **must record
  itself**, in the resolution's reason, because a window that silently differs from the board's
  setting is indistinguishable from a bug.

### 28.9 What these answers cost, in one line each

* **Per-reader vision (Q41)** is the expensive one: a new table, a viewer-relative payload, and a
  renderer that cannot follow (the bot's PNG stays collective).
* **A two-part frontier (Q42)** is cheap *as cell laws* and expensive *as a permission*, because it
  is the first rule to ask whose progress a gate reads.
* **A windowed chart (Q20)** is one nullable instant on `HexTileSubmission` plus one board setting —
  the smallest of the three, and the only one that touches nothing already shipped.

---

## 29. Brief — the second book: rep, and what a chart is worth (2026-12-13, D46–D50)

The last open law on §28's list. The notes want two things that REZ cannot carry: *"if you charted
something original, and at difficulty of the frontier you're tracking (once the {duration} closes) -
you chart forward, and get 'Frontier' Rep"*, and *"the community determines it was a lower
difficulty"* — a loss, discovered after the fact, which a currency that only accumulates cannot
represent.

### 29.1 What exists (verified 2026-12-13, against the code)

* **REZ is one currency and it only goes up.** `PlayerCategoryProgress.rez_points` is a
  `PositiveIntegerField` — a **stored total**, and one the field itself cannot hold a loss in.
  `record_category_progression` adds `base_rez` (the item's `rez_value`, 1–4) plus a `+1` escalation
  bonus when the tier cleared is the next consecutive one, and returns the breakdown it awarded.
* **REZ is a matrix, not a scalar.** `PlayerCategoryProgress` is keyed
  `(user, discord_user_id, category)`, so progression is **per category**. There is no single number
  that is "your score".
* **REZ is stored where the rest of this engine derives.** `selector_names` (D14/Q10), `display_bands`
  (D22a/D25/D33) and `documented_nodes` (D31) are all derived rather than stored. REZ is the
  exception — and it is the one shape that cannot be recomputed if a write is ever missed.
* **No rep exists anywhere.** Nothing in the database holds a rep delta. §14.4 P2 proposed
  `RepEvent(user, kind, delta, tile, submission, reason, created_at)` and none of it was built.
* **Rep must stay clear of Deadletter's.** `docs/reputation-backlog.md` is Deadletter Mail's own
  deferred backlog (2026-11-02, *"deferred … capture these ideas only"*), and the roadmap's S5 row
  says rep networks are *"deliberately separate from … Deadletter's `reputation-backlog.md`"*. Nothing
  in that document is imported here.
* **`HexSubmissionRating` decides nothing** (Q31). Ratings are recorded and advisory — which is
  precisely why D41 declined to ship a "Rep System Approval" mode: it would have offered a behaviour
  no code implements.
* **The frontier is now a mode with a two-part derivation** (Q42/Q43): a **collective** edge of
  anyone's claims for display, and a **personal** reach of one hop from your own marks for action.

### 29.2 What is missing precisely

1. **A rep book.** No row, no reader, no writer.
2. **A signed accumulator.** REZ's field type cannot express a loss, so rep cannot reuse it.
3. **A worth for a charted tile.** A charted tile carries no `HexChallengeItem`, so it has no
   `rez_value` to read — the one thing P2 assumed it could read.
4. **A scope.** REZ is per category; nothing yet says rep is per category, per board, or one number
   per account.

### 29.3 The shape this pass proposes (D46), and one thing it settles

* **D46 — rep is an append-only ledger whose total is the sum of its deltas.** `RepEvent(user,
  kind, delta, tile, submission, reason, created_at)`, per §14.4 P2, with four properties worth
  stating because each is a deliberate departure from REZ:
  * **It sums rather than stores.** REZ stores a total; rep would not. The asymmetry is on purpose —
    a stored total is fine for a currency that only accumulates and is exactly what you cannot use
    for one that must be reducible, because a sum can always be recomputed from its own history and a
    drifted total cannot.
  * **It is signed and unfloored.** `delta` may be negative, as P2 asked: *"you lost rep for that"*
    has to be able to read negative.
  * **The penalty is read, never recomputed.** When a chart is judged at a lower tier than it
    claimed, the rep lost is *the REZ that tile actually paid*, read from the award rather than
    recomputed from the tier — so the two books cannot disagree about what the mistake was worth.
  * **`kind` is what makes "Frontier Rep" expressible** without a second table. The notes want rep
    *for charting forward at the frontier you are tracking*, which is a kind of event, not a second
    currency.
* **D47 — Q15 and Q31 are one question wearing two numbers.** "When is rep charged" and "what does an
  advisory rating *do*" cannot be answered independently: if rep moves at rating time then the rating
  decides something and **Q31 closes**; if rep moves only at judgement then the rating stays advisory
  forever and Q31 stays open *by design*. Worth settling as one, so the register does not later read
  as though two decisions were taken where one was.

### 29.4 Decisions to settle

* **D48 — when is rep charged? (Q15)** (a) at judgement: rep moves the moment a chart is accepted at
  a lower tier than claimed; (b) at rating time, inside a window, and never again; (c) both — the
  window sets the rep and a later Storyteller correction is **recorded as a decision rather than a
  penalty**. Note that (b) and (c) both need the window, which is now D44/Q44 and exists under either
  approval mode. *Decided by: the user.*
* **D49 — what is a charted tile worth? (Q16)** (a) the charted tier decides, as a catalogue item
  would (White = 4); (b) a flat award plus a bonus to the author when the chart is accepted; (c) the
  author earns **rep** and the tile pays the ordinary tier REZ to whoever claims it. *Decided by: the
  user.*
* **D50 — whose rep is it?** (a) one standing per account, which is what P2's `RepEvent(user, …)`
  proposes; (b) one per board, so each community adjudicates its own members; (c) one per category,
  mirroring REZ. This one decides the ledger's *key*, so it decides the table. *Decided by: the user.*
* **Q24 rides on D49.** The duplicate precept's proposed closure — *"allow, at 1/2 rep (technically
  accurate, but not unique)"* — is a rep rule, so Q24 cannot close until a chart has a worth.

### 29.5 What the answers assumed that is not true — the ledger already exists

**D46 proposed to invent `RepEvent`. The site already has it, under a better name, with a reader that
will not need changing.** Verified 2026-12-13:

* **`ReputationGrant` is already D46's shape.** `models.py:1393` — `(user, network: CharField(64),
  points: IntegerField, reason, granted_by, created_at)`, indexed on `(user, network)`, and its own
  docstring says it *"never stores a running total"*. Append-only, signed (its field help reads
  *"Signed points; negative values are corrections"*), one row per event. That is D46, shipped, for a
  different purpose.
* **And it already has the reader this work would want.** `clearance_service.reputation_score(viewer,
  network)` **sums the ledger and adds the viewer's best sheet score** — the *maximum* across their
  characters, not a sum, because *"owning three Firewall-20 sheets is not Firewall-60"*. Computed
  live; nothing stored.
* **So an app-wide rep has two books already, not zero.** A **sheet** reputation (printed on a
  `GeneratedCharacter`, derived from the lifepath, versioned by `SheetRevision`, synced by
  `character_sync_service`) and the site-side **ledger**. `reputation_score` is the one place they are
  added together, and it is the number every clearance gate reads.
* **A sheet is a derived artifact with a lifecycle.** `GeneratedCharacter.summary["reputations"]` is
  built by the lifepath, revised through `SheetRevision`, and reconciled by `character_sync_service`.
  **A hex claim writing into it would fight all three.** This is the crux of D50: *"adds that to the
  user sheets who claim on it"* has a safe reading and an unsafe one, and the safe one already works.
* **Networks are free text, not rows.** `network` is a `CharField(64)` compared casefolded, so "all
  standard EP categories" is a **seed list rather than a table** — the seven that occur in
  `ep2e_lifepath_tables.json` are `@-rep`, `c-rep`, `f-rep`, `g-rep`, `i-rep`, `r-rep`, `x-rep`.
  "Plus additional" therefore costs nothing to allow, and the standard list has no single owner.
* **The three subjects are three different models.** A rep change *"for any given character/dossier/
  user"* names `GeneratedCharacter` (the sheet), `CharacterDossier` (the narrative bucket, per user,
  with `character_name`) and `User`. `ReputationGrant` knows only the last one.

**What `ReputationGrant` does not have, for what was asked:** no **board** to attribute the rep to, no
**provisional** state for the "temporary/ethereal" rep a submission registers, and no subject other
than the account. Those three are the whole of the design work; the ledger itself is not.

**D51 (proposed) — extend the ledger, do not fork it.** A board's rep is written as a
`ReputationGrant` carrying the board it came from, so `reputation_score` adds it to the sheet's
contribution automatically and every clearance gate sees board-earned reputation with no new reader.
The alternative — a second, hex-owned ledger — would put two append-only sums of the same currency
side by side and make `reputation_score` the only place they ever meet.

### 29.6 D50 resolved — provenance, not a location (2026-12-13)

**The answer:** *"I would prefer to keep it in the character sheet/dossier environment, as all of the
rep system needs to build & tie together - rather than get stranded on individual locations.
However, is it better if it carries it's board - and then is linked/described (separate from
lifepath?)"*

**The two halves are not in tension, and the reason is already in the code.** A ledger grant carrying
its board is *not* a stranded location, because `clearance_service.reputation_score` is the one reader
that adds the ledger and the sheet together — a board-earned grant reaches every dossier gate through
the same call the sheet's own reputation does. "Tied together" is what that function already is.

So the answer to the question back is **yes: carry the board, and treat it as a *source* rather than a
*place*.** Reputation keeps one home (the sheet/dossier number) and gains several **provenances**: the
lifepath is one, a board is another, and D46's `kind` is how a reader tells them apart. "Separate from
lifepath" is exactly right — separate in *attribution*, identical in *place*.

Concretely, on `ReputationGrant` (D51, amended):

* `source_board` — nullable FK to `HexSession`, so board-earned rep says which board.
* `source_submission` — nullable FK to `HexTileSubmission`, so it says which chart, which closes the
  link D31 left open (evidence is already tied to its mark; rep was tied to nothing).
* `reason` already exists and carries the sentence a reader sees; `granted_by` already distinguishes a
  ruling from a rule (D41's pre-approval writes `resolved_by NULL`, and this should follow it).
* **The guard that must not be broken:** `reputation_score` keeps summing these. A board grant that
  nothing sums is a stranded location after all.

### 29.7 What "character/dossier/user" cost — two findings

**1. The three subjects are not a hierarchy in the schema.** `CharacterDossier` has **no foreign key
to `GeneratedCharacter`** — it carries a `user` and a `character_name`, and the two are joined by a
*derived* mapping: `character_cross_sync.get_primary_linked_character_for_dossier(dossier)` is the
only reader, and that module exists precisely because the link is semantic (census id ↔ dossier id)
rather than relational. So two nullable FKs on a grant would be two **unrelated** subjects, not one
nested pair — which is an argument for carrying the subject that is *actually known at the moment of
the deed* and deriving the rest.

**2. The hex engine has no character at all, and this is the finding that changes the play path.**
`HexParticipant` knows a `user` (or a `discord_user_id`) and never a `GeneratedCharacter`. A claim is
made by a *player*, and nothing in the claim path asks which of their characters is acting. Your
answer wants rep *"for any given character/dossier/user"*, so the charter has to **name one** — a new
input on the play path, not just a new column on the ledger.

The shape that follows: **`HexParticipant.character`** (nullable FK to `GeneratedCharacter`), set once
per board and defaulted from the user's primary linked character where one exists — a property of
*who is playing this board*, not of each grant. Every rep event on that board then attributes to it,
and the dossier is reached through the existing derivation rather than a second FK. The Audience seat
has no account and therefore no character, which is consistent with it holding no marks.

**D48 (provisional rep) and the subject answer are settled and recorded:** provisional rep is
**derived from open submissions and stored nowhere**, the settled delta becomes a row, and provisional
rep does **not** count toward a clearance gate — so an open chart cannot be farmed into access before
anyone has ruled on it.

### 29.8 The subject, settled — unassigned first, assigned later (2026-12-13)

**The answer:** *"Lets have it be per user account for now - and later when we develop rep, the 'user'
rep will be (basically) unassigned - and can be 'assigned' to a character/dossier at a later
action."*

This dissolves the problem §29.7 found rather than working around it. The hex engine has no character,
so it cannot attribute to one — but it does not have to. It awards **unassigned** rep to an account,
and *assigning* it is a separate, deliberate act the player takes later. The engine never needs to know
which character charted a node.

**The consequence, because it decides the shape: assignment cannot be an edit.** `ReputationGrant` is
append-only, and its own field help already reserves the signed column for this — *"Signed points;
negative values are corrections"*. So assigning a grant to a character has two honest forms, and
mutating a `character` column on an existing row is neither:

* an **assignment event** — a later row that names the subject and offsets the unassigned pool, or
* a **separate assignment record** that points at the grants it covers.

Either way the ledger needs **nothing today** for the subject: no `character` FK, no nullable dossier,
and the unassigned pool is simply grants with no subject named. What must be true now is only that
nothing in the design *prevents* the later event — which is why the subject is left out rather than
stubbed with a column that would then have to be un-mutated.

**The build order is confirmed (2026-12-13): refactor, clock, frontier, window, rep.** D45 first
because it is behaviour-preserving and pinned by 348 tests, so the laws land in a pure surface
afterwards; then D43, D44, the window, and rep last, when it is the only thing left moving.

### 29.9 Non-goals, recorded

* **S5 rep networks** — a separate mesh app; the roadmap's own row still reads *"no design"*.
* **Deadletter's `reputation-backlog.md`** — a different product, and S5 already says the two are
  deliberately separate.
* **Any leaderboard or public standing display** — every such idea sits in Deadletter's backlog as
  *capture, do not implement*, and none of it is imported here.

---

## 30. Brief — the catalogue has one game in it, and it is Eclipse Phase (2026-12-13, D52–D54)

Asked for while the engine pass is open: *"while we do a pass here. Lets make sure that we can
support various 'challenge categories' (IE: all of the existing challenges can go under 'eclipse
phase' but other games/genre/risks boards/hexcrawl will have their own generations)"*.

This is a **re-raise of a gap already recorded, now with a requirement attached**. §27.5 put it in one
line — *"A **genre**: the library's axes are tier and category, and nothing in `spacemarches` says
'genre'"* — and it was filed rather than fixed, because D39's request could not say what a genre
would do. This one can: it decides **which catalogue a board may draw from**.

### 30.1 What exists (verified 2026-12-13, against the code)

* **Half the axis is already built — on the wrong table.** `DesignPack` (`models.py:811`) is a real
  content-source model: `slug` unique, `tier` (`crb` / `crb_storyteller` / `copt` / `spacemarches` /
  `custom`), `is_official`, `is_storyteller_only`, `is_public`, `is_active`, `owner`, and a
  `metadata` JSON escape hatch — and `Ep2Entry` is already partitioned by it. So the **compendium**
  knows about packs and the **hex catalogue** knows about nothing.
* **`HexCategory` has no partition at all.** `slug` (**unique**), `name`, `icon`, `color_hex`,
  `description`, `sort_order`. Nothing says which game a category belongs to.
* **`HexChallengeItem` has no partition either**, and `slug` is **unique** as well. So both tables
  are one global namespace for every game that will ever exist.
* **One defect, three ways it misfires — and two of them are reachable today.** `hex_views` lets any
  visitor name a new category and creates it with
  `get_or_create(slug=slugify(new_category)[:64] or "new-category", defaults={"name": …})`. The
  shared fault is that it treats *"a row with this slug exists"* as *"this is the same thing"* and
  never checks that the **name** agrees. That produces three outcomes, which are worth separating
  because only some need a second game to exist:
  * **Latent — a second game's collision.** A second catalogue's "Combat" silently joins Eclipse
    Phase's Combat *and its items*, because `get_or_create` returns the existing row instead of
    reporting a clash. Correct behaviour today (one namespace, one game, so adoption is the wanted
    result), and wrong the moment a second catalogue exists.
  * **Live — the 64-character truncation.** Two different long names that truncate to the same slug
    make the second **file the visitor's challenge under the first category**, whose name is not the
    one they typed — silently, and with nothing on the page to tell them. (Note what this is *not*:
    `get_or_create(defaults=…)` ignores `defaults` on the exists path, so the first category's name
    is **not** overwritten. The row is fine; the visitor is misled.)
  * **Live — the empty-slug fallback.** A name that slugifies to nothing (punctuation, emoji, a
    non-Latin script) lands in one shared **`"new-category"`** bucket, every time, for everyone.
    Reachable by typing `!!!` or `⬡⬡⬡` and naming a new category.
  So the fix is a bug fix with a live trigger, not a feature the second game would have justified.
* **The tier vocabulary is Eclipse Phase's, in three places.** `hex_layout.TIER_NAMES` =
  Uncharted / Green / Orange / Red / White (the EP Zone Stalkers sector-surveillance colours, and the
  docs call it "the single source"); `hex_layout.TIER_COLORS` the matching paints;
  `hex_engine.RANK_TITLES` = Uninitiated / Mesh Novice / Field Operative / **Firewall** Specialist /
  **Prime Vector** (`Firewall` is an EP faction). And the model's own `DIFFICULTY_CHOICES` labels are
  EP prose — *"Green — Routine / Entry"* … *"White — TQZ / Prime"*.
* **The four bands themselves are generic.** 1–4, `CONTENT_BANDS`, no EP in the arithmetic — which is
  what makes the vocabulary separable from the ladder.

### 30.2 What is missing precisely

1. **The axis** — a game/system/whatever-it-is-called, on `HexCategory`, `HexChallengeItem`,
   `HexSession`, and (to unite the two halves) `DesignPack`.
2. **Per-game uniqueness.** Both slugs are globally unique, so two games cannot both own a "combat".
3. **A per-game tier vocabulary.** The ladder is generic; every name on it is EP's.
4. **A scoped pool.** `allocate_challenges(tiles, pool, …)` takes a pool that is not scoped to
   anything, so a board's library is currently "every challenge in the database".

### 30.3 Why this lands inside D45 rather than after it

`allocate_challenges` is the **one** place a card enters the terrain, and D45 splits it: the engine
answers *which cells want content*, the bingo layer answers *which challenge*. Scoping a pool by game
belongs entirely on the bingo side of that split — so **the refactor should take the game as a
parameter rather than be handed a pool it must later re-scope**. Doing this first means D45 moves a
surface that already knows what a game is.

### 30.4 Decisions to settle

* **D52 — what is the axis, and what is it called?** The candidates, with what each costs:
  * **`DesignPack` as the axis** — free, and the compendium is already there. But a pack is a *book*,
    not a *game*: its tiers are `crb` / `copt` / `custom`, and "Spacemarches Official" is a house
    **pack** under the **Eclipse Phase system**, not a system of its own. Reusing it means a second
    game inherits an EP-shaped vocabulary for its provenance.
  * **A new axis** (working name `GameSystem`), with `DesignPack.system` joining the compendium to it.
    One home for the concept, referenced from both halves — the D50 lesson applied to content rather
    than to reputation. Costs a model, a migration, and a nullable FK on five tables.
  * **A free-text/JSON `system` on the existing rows** — cheapest, no new table. Costs any
    referential integrity, any admin list of "the games", and any validation that a board and a
    category mean the same thing by "EP".
  * *Decided by: the user, including the name.* You named **Audience**, **REZ**, **Layer** and
    **Frontier** — this one is the same kind of call, and it is hard to rename later.
* **D53 — where does it attach?** (a) the **category only**, with items inheriting through their FK —
  one column, and the existing shape holds because every item already has a category; (b) **both**,
  denormalised exactly as `HexTileSubmission.session` is from `tile.session` ("the service sets both
  together and never lets them disagree"), which is what makes a per-game `slug` uniqueness possible
  on `HexChallengeItem` and what lets a pool be scoped without a join through categories.
  *Recommended: (b)* — the same reasoning the rail already used, and it is the difference between a
  bounded query and a join on the hottest read in the app.
* **D54 — where does the tier vocabulary live?** (a) `GameSystem.tier_names` + `tier_colors` as JSON,
  with the EP set left in `hex_layout` as the **default** every test already pins, and one resolver
  `tier_names(session_or_game)` in `hex_layout` — one read, since the session already loads its
  system, and no join inside three renderers; (b) a **`HexTier` table** of `(system, band, name,
  colour)` — four rows per game, admin-editable row by row, queryable, at the cost of a join in the
  SVG, the PNG and the payload; (c) keep EP's names for every game. *Recommended: (a)*, with (b)
  named as the honest alternative the moment a game wants more than names — art per tier, say.

### 30.5 What this opens

* **Q45 — may one board draw from more than one game?** *"their own generations"* reads as one game
  per board. If a board may mix, the pool is a set of systems and `HexSession.system` becomes a
  many-to-many — which is a different schema, so it is worth answering before the migration, not
  after. *Decided by: the user.*
* **Q46 — what are "risks boards"?** Read as **Risk**-style board games (a second *game*, like
  Eclipse Phase). Recorded rather than assumed, because if it means risk-assessment boards — TQZ/EQZ
  zone boards with graded hazard — that is a *mode within* Eclipse Phase and belongs to the hexcrawl,
  not to a second system. *Corrected by: the user.*
* **A note on the existing data:** every category and challenge that ships today becomes the
  **Eclipse Phase** system's, so the migration is a backfill of one value rather than a split — cheap,
  and the reason to do it before there is a second game's content to disentangle.

### 30.6 Answers, and why D52 got harder rather than easier (2026-12-13)

* **D53 ANSWERED** — both models, denormalised as `HexTileSubmission.session` is from `tile.session`.
* **D54 ANSWERED** — `tier_names` + `tier_colors` as JSON on the axis, with the EP set left in
  `hex_layout` as the default every existing pin already holds, and one resolver.
* **Q46 ANSWERED** — risk-graded zone boards are a **mode within Eclipse Phase**, not a second
  system. So nothing in this request forces a second *game* to exist.
* **D52 left open, deliberately** — *"Hmm - this is a hard question. I think this *might* be an axis?
  However, to note - some fields might end up being tied to real dossiers."* The hesitation is
  evidence about the question, not just the answer, and the note that follows it is the reason.

**Recon on the note.** *"an 'X-risks Hexcrawl/bingo' will have some real statted x-risks that should
have links to their dossiers"*:

* **X-Risks is content today, not a concept.** The string occurs only as lifepath data in
  `ep2e_lifepath_tables.json` — `mot-99-x-risks` (a motivation), `Know: X-Risks` (a skill at 10), and
  `+X-Risks` / `-X-Risks` motivation lines. There is **no model, no category, and no seeded entity**
  called an X-risk anywhere in `spacemarches`. So "real statted X-risks" is content that does not
  exist yet, and the board that would carry them does not either.
* **A dossier link is a reference, not a partition.** The app's machinery for "a page describing an
  entity, with clearance" is `CharacterDossier` + `DossierSection` + `DossierTimelineEvent` +
  `CharacterSecretOverlay`, gated by `clearance_service`. A statted X-risk would be **one of those**,
  and a challenge pointing at it is a **nullable FK** — it says what the item is *about*, not whose
  catalogue it belongs to.
* **So there are two orthogonal things, and D52 conflated them.** A **partition** answers *which
  catalogue a board may draw from* (its job: scope the pool, name the tiers). A **reference** answers
  *what one item is about* (a written prompt, or a real entity with a page). Either can exist without
  the other, and building them as one axis would make every item carry a game even when the thing
  that actually varies is the reference.
* **And the original sentence lists its examples at different levels.** *"other games/genre/risks
  boards/hexcrawl"* names a **game**, a **genre**, a **board type** and a **play mode** in one breath.
  If that is the real shape, the grouping is a **hierarchy or a tag set**, not one flat FK — which is
  a different schema from everything D52 proposed, and a good reason not to build it on a guess.

**The reading this pass will act on, and the reason it is the least speculative one.** Every defect
this request exposes is real **today**, and none of them needs the axis to be decided:

1. **The silent slug collision is a bug, not a feature gap, and it fires today.** A visitor naming a
   new category must be told the name is taken rather than silently handed a row whose **name
differs** from the one they typed (the 64-char truncation, and the shared `"new-category"` bucket).
   That is a one-place fix in `hex_views` and it needs no schema.
2. **The tier vocabulary can be opened without choosing an axis.** A resolver —
   `hex_layout.tier_names(source=None)` — with the EP set as the single default reproduces today's
   behaviour exactly (so all 348 pins hold) and is the **seam** the axis plugs into later. Costs a
   function, not a table.
3. **The axis itself is the only speculative piece**, and it is speculative in a way the others are
   not: it is a guess about content that does not exist yet, on a question its own author called hard.
   Deciding it now risks a schema shaped by the wrong level of the sentence.

**D55 (proposed) — a challenge may reference one entity.** A nullable FK on `HexChallengeItem`
(`CharacterDossier`, the app's existing entity-page root), recorded here and **built with the X-risks
content rather than before it** — the same reason D43b and D44b are recorded and not built: a
reference with nothing to point at cannot be tested, and an untested FK is a guess with a migration
attached.

### 30.7 Re-posed: the D52 decision, now that the shape is clearer

* **(a) Defer the axis; ship the collision fix and the resolver seam now.** Least speculative, fixes
  a live bug, and leaves the axis to be decided against real content (an actual second catalogue)
  rather than a sentence about one. *Recommended.*
* **(b) Build the partition now** as a new axis with `DesignPack` joining it — one game assumed, EP
  backfilled. Correct if a second catalogue lands soon; a guess if it does not.
* **(c) Reuse `DesignPack` as the partition** — cheapest, and its tiers are EP-shaped.
* **(d) Build a hierarchy or tag set** — game → genre → mode — because the sentence names four levels.
  The most faithful reading of the request and the most speculative schema of the four.

**Q47 — what does a board's catalogue subset actually need to be keyed on?** If *"their own
generations"* means each mode (a risk board, a hexcrawl) wants its own layer, algorithm and catalogue
subset, then what varies between them is a **board kind** — a named bundle — and not a game at all.
That reading would make (d) unnecessary and (b) wrong, and it is the one worth checking before any
schema moves. *Decided by: the user.*

### 30.8 The decisions (2026-12-13)

* **D52 ANSWERED — the axis is deferred, and two real defects ship instead.** *"Defer the axis; fix
  the collision and open the seam."* So no new model, no migration, no FK on five tables. What is
  built is (i) the slug-clash fix and (ii) the tier-name resolver, and **Q47 stays open** to be
  decided against an actual second catalogue rather than a sentence naming four levels at once. This
  is the interesting part of the answer: the request's *real* defects were one bug and one hardcoded
  vocabulary, and the speculative partition was the only piece that could have been got wrong.
* **D55 ANSWERED — a challenge may carry a `linked_dossier`, submitted normally.** *"We want the
  hex-challenge item to be submitted normally. And support a 'linked dossier' that can *later* be
  populated with x-risks content."* So the existing rail (title, tier, category, description) is
  untouched, the link is **optional and empty by default**, and the X-risks content arrives later.
  The item is a normal submission that happens to point somewhere; it is not a dossier-shaped thing.

**The precedent that makes D55 cheap — the model already draws exactly this line.**
`HexChallengeItem` already carries three FKs, and they are not the same kind of thing:

| Field | Kind | Shape |
|---|---|---|
| `category` | **partition** — which catalogue the item belongs to | `CASCADE`; every item has one |
| `ep2_entry` | **reference** — what the item is *about* (a compendium entry) | `SET_NULL`, nullable |
| `prerequisite_item` | **reference** — a dependency on another item | `SET_NULL`, nullable |

So **the partition/reference distinction §30.6 arrived at by reasoning is already the model's own
shape**, and `ep2_entry` is the pattern to copy: a nullable FK to a real content object, `SET_NULL` so
removing the target never removes the item, `related_name` on the target. `linked_dossier` is one more
row in that second group — which is why it can be built before any X-risk content exists, and why it
does **not** depend on D52: it references, it does not partition.

* **`CharacterDossier` is the target**, and it costs no schema change at all: its `user` is already
  `null=True, blank=True` and `discord_owner_id` already exists, so **ownerless, site-owned dossiers
  are already a supported shape** and an X-risk dossier is a user-null dossier with a threat's name.
  It also brings the clearance-gated `DossierSection` / `DossierTimelineEvent` /
  `CharacterSecretOverlay` machinery with it, which is what "real statted" will need.
* **Its recorded cost:** the model is named for characters, so the first non-character subject reads
  oddly and every dossier query must mean both for now. A rename is a later, deliberate act —
  recorded here so it is a decision rather than a drift.
* **Not built:** any X-risk content, any X-risk category, and any X-risk seeding. D55 is the socket,
  not the plug.

### 30.9 What this pass now owes the build order

Three pieces, none of which changes the confirmed order (refactor → clock → frontier → window → rep):

1. **The slug-clash fix — DONE (2026-12-13, `spacemarches/hex_views.py`).** A visitor naming a new
   category is told the name is taken rather than silently handed a row whose **name** differs from
   the one they typed (the 64-char truncation, and the shared `"new-category"` bucket). One place,
   no schema, no engine. **The name is now the identity and the slug only a derived fallback key**
   — and writing the tests found a **second defect underneath the first**: matching on the derived
   slug alone creates a *duplicate-name twin*, because a category's stored slug is not necessarily
   what its name slugifies to. The seeded category **"Infosec & Mesh Intrusion" is stored as
   `infosec-intrusion`**, whose own name slugifies to `infosec-mesh-intrusion`, so *retyping that
   category's name made a second one*. Not found by reading the code; found by the adoption test.
   Four new tests in `HexMeshAppTests` — the class had **no test for `new_category` at all**, which
   is exactly where the bug lived: adoption by name, creation from a new name, the empty-slug
   refusal, and the truncation clash. *Verified:* `manage.py check` clean,
   `makemigrations --check` no changes, **348 → 352 tests OK** (`--parallel auto`, 69.1s).
2. **The tier-name resolver — DONE (D45b, `e016b4d`).** `tier_name` / `tier_color` take an injected
   mapping, `content_tier_names` projects the four bands a challenge can be (dropping band 0, which
   is a display value and never a data value — D22a). With no argument they are EP's set exactly as
   before, so **no caller changed and no existing pin moved**. **The seam was not real before this:**
   three Python doors read the tables directly — `hex_renderer.py` twice, `hex_svg.py` once, and
   `hex_views.py` shipped `CONTENT_TIER_NAMES` into the template context — so a per-game vocabulary
   could not have reached the SVG, the PNG or the hub's tier select even once the axis existed. The
   pin is now the invariant the seam exists for: *no module outside `hex_layout` names the tables*,
   read from the AST so a mention in a comment (models.py has one) is not a bypass.

   **A second home exists, and it is JavaScript — recorded, not closed.** `simulspace_hex.html`
   carries `var TIER_COLORS` / `var TIER_NAMES` as literals with a comment to keep in step with
   `hex_layout.py`, and `test_hex_layout.py:564` pins the mirror against the source. The canvas
   template does **not** read the `tier_names` context (`mesh_app.html` does, for the hub's tier
   select), so the canvas draws its own literal. **Consequence for the deferred axis: opening
   `hex_layout` alone leaves the canvas drawing EP's names on every board** — so the axis, when it
   is decided, must also decide how the canvas is handed a per-game mapping. Worth noting what that
   pin does today: it asserts the *text* of the mirror. Rendered from the source instead, it could
   assert the *answer*. Left alone, because it is that same home and would otherwise diverge from
   the JS beneath it: the hardcoded legend at `simulspace_hex.html:278–282`, and the `hex_layout`
   module docstring's "the JS re-render … reads from here" — true of the mirror, not of the door.

   *Verified:* `check` clean, no migration changes, **352 → 357** hex tests OK
   (`test_hex_layout` 46, incl. 5 new), and **the whole `spacemarches` app at 1385 tests OK**.
3. **D55 — one nullable FK, its form field, its render and its tests.** Independent of D45 and of the
   axis; it can land before or after the refactor without touching either.
### 30.10 D45 is done, in three commits (2026-12-13)

| | | |
|---|---|---|
| **D45a** | `8f3d66b` | `display_bands` takes `CellView`s; `cell_views` is the one adapter. A NamedTuple, not the `(q, r, band, state)` tuple the brief described — `band` and `has_content` are independent, and one field cannot spell "empty ground that was born White". |
| **D45b** | `e016b4d` | `tier_name` / `tier_color` take injected mappings; `content_tier_names` projects the four bands a challenge can be. **The seam was not real before:** three Python doors read the tables directly. |
| **D45c** | `fd58aa9` | `allocate_positions` (engine) / `hex_catalogue.fill_slots` (catalogue) / `allocate_challenges` as coordinator. `score_candidate` moved. |

**The coupling that made D45c more than a cut.** The sweep reads `if (own or down) and candidates`,
and `pending_above` is rebuilt **unconditionally** — so a band with no supply places nothing and
*every one* of its own cells steps down (D18). "Which cells want content" is therefore a function of
"how many items this band can supply", so the boundary carries `supply_by_tier`, computed once in
the coordinator from the one reading of the pool both halves share. A seam that passed a pool would
have had to re-derive it on the far side.

**Found and not fixed — the seed covers the bands, not the items.** The test that reads like a
reproducibility pin (`test_the_same_seed_builds_the_same_board_and_another_seed_builds_another`)
exercises `layer_tiers` only, and allocation draws from the global `random` rather than a
`random.Random(f"{seed}:…")` the way every geometry pass does. So D34's *"handing someone your seed
hands them your board"* is **true of the bands and not of what lands in the cells**. Corrected in
`allocate_positions`' docstring rather than left overclaimed. Deliberately unfixed: seeding
allocation changes what every board build produces, which is a decision, not a refactor.

**Seven new pins** (`AllocationSeamTests`) sit on both sides of the seam and on the order between
them: no supply places nothing; supply sizes the placement and only touches the band it names; the
step-down reaches exactly one band down and is counted as degraded; an assigned cell carries its
band; slots arrive band by band from the top; picks are consumed in order; and supply counts picks
plus pool **without double-counting**, because a pick is drawn out of the pool it also sits in.

*Verified:* `check` clean, no migration changes, **1385 → 1392** tests OK (whole `spacemarches` app).

**What D45 now owes the order:** nothing. The refactor is closed and the confirmed order
(clock → frontier → window → rep) is clear, with **D55** (`linked_dossier`) still outstanding from
this brief and independent of it.
---

## 31. What a window IS, said plainly (2026-12-13)

Asked while starting D43 — *"what does an expired window actually do?"* — because the brief names the
loop as *propose → window → lock → rep* and never says what lock is, and a chart holds its node
(`submit_chart` refuses a node that already says something), so an expiry that does nothing would
block that node forever.

**The user's answer, verbatim:**

> A window is the *"time it takes someone tracking the frontier, to get updated by people behind the
> frontier before moving forward"*. IE: Submissions for the frontier get closed at end of window (as
> to not overly bind the people on the frontier). And even though later updates may come to the
> hex/items, that user can move on after the first window closes.

### 31.1 What that changes

Four things, and the first is that **Q44 asked the wrong question**.

* **The window is the frontier's, not a chart's.** Q44 reads *"where does a chart's window live?"* and
  was answered (c) — board default, ruling may override. The purpose stated here puts something else
  first: the window is the **grace period a frontier player gives to the people behind them**, so
  that moving forward does not wait on stragglers. The chart is where the period is *felt*, not what
  it is *about*.
* **It is not a lock-in, and nothing auto-accepts.** Expiry does not change any submission's fate; it
  ends the **opportunity** and frees the player to advance. D43's own cost line — *"nothing can
  push"* — is therefore not a gap here: there is no transition for a sweeper to write.
* **It validates the confirmed build order rather than the deviation proposed above.** *clock →
  frontier → window.* *"Submissions for the frontier get closed"* is a sentence about **the frontier**,
  so the window cannot mean anything before D44 exists, and building it as the clock's first consumer
  **jumped the order the user had already confirmed**. §30.9's scope addition was therefore wrong for
  a reason that only the purpose could reveal.
* **It is not a board-wide submission gate.** *"Later updates may still come to the hex/items"* — so
  expiry closes the frontier's submissions and not everyone's. Whatever reads the clock is scoped by
  **where** a cell is, which is D44's primitive and does not exist yet.

### 31.2 Opened, and not answered

* **Q48 — does `window_ends_at` belong on the submission or on the tile?** Q44 assumed the chart
  (*"one nullable instant on `HexTileSubmission`"*, §28.9). But *"submissions for the frontier get
  closed"* is a fact about a **set** of submissions for a **place**, which reads more like a timer the
  frontier carries and submissions are measured against. This matters before the migration, not
  after: a field on the wrong model is a migration to undo, and §28.9's *"the smallest of the three,
  and the only one that touches nothing already shipped"* is only true under Q44's reading.
  *Decided by: the user, with D44 in hand.*
* **Q49 — what is the frontier's clock started by?** A player arriving at the edge, or the edge
  becoming a frontier? Both are D44's to answer, which is the second reason the window comes after it.

**What this leaves D43 as.** The clock primitive — *has this stored instant passed?* — which is fully
decided and needs no consumer to be correct, because its correctness is a property of the derivation
(naive versus aware instants, `now` injection, a null instant meaning "no deadline"), not of what
reads it. Its first **consumer** is the frontier's window, and that arrives with D44.
---

## 32. Brief — the frontier needs two things the model deliberately does not have (2026-12-13, D56–D57)

D44 is decided (§28.4) and its two consequences are named (§28.5, Q41 and Q42). What §28.5 designed
is the **field**. What it did not do is measure the rest against the code, which is this brief's job —
and the measurement matters, because two of the three primitives D44 needs are missing *by design*
rather than by omission, and one of them the model went out of its way not to have.

### 32.1 What exists (verified 2026-12-13, against the code)

* **One flag does two jobs, and it flips on somebody else's mark.** `HexTile.state` is
  `locked | open | contested | claimed | burned`; `_initial_tile_state(mode, ring)` locks every ring
  above 0 for `goals_map` and opens everything everywhere else — so fog is board-level, mode-scoped,
  and **absent from `bingo_standard`**, which is what *"if enabled"* in D44's own words asked for.
  Then, inside `claim_or_knockout_tile`:

  ```python
  for nb in get_neighbors(session, tile.q, tile.r):
      if nb.state == "locked":
          nb.state = "open"     # written, and for everyone
  ```

  So **any player's mark opens ground for every reader**, and it *writes* `state` to do it. `locked`
  therefore cannot be re-read as "unrevealed": it also means "not open yet", and the two are opened
  by the same write. That is D44's own finding, and it is why a second field is needed.
* **`seen` has no home of any kind.** No `seen`, `vision` or `visibility` occurs anywhere in
  `spacemarches/services/` or `hex_views.py` — the only hits in the app are local variables in
  `census_service` and `character_sync_service`, which are unrelated.
* **There is no player position, and the model declines to have one on purpose.** `HexParticipant`
  carries progression — `HexTileClaim`, `HexBingo`, `PlayerCategoryProgress` — and no *place*.
  `HexTile.owner` exists, but it is `null=True, SET_NULL` and is deliberately unused on shared
  boards: `SHARED_MODES = {"bingo_standard", "goals_map"}` is exactly the community board D44 is
  for. So on a shared board "claimed territory" is a **`HexTileClaim` row**, and on a private one it
  is **`owner`** — and the frontier has to read both, because both are real boards.
* **`can_submit` already took the side Q43 landed on.** It returns `True` unconditionally, and its
  docstring says so in as many words: *"a board's frontier is not consulted here because it is a
  **mode** (D32, Q33) and not the gate"*. D44 must therefore *not* become the gate, and this brief
  treats that as settled rather than as something to re-open.
* **The adjacency primitive exists, and one hop is already expressible.** `AXIAL_DIRECTIONS` and
  `_hex_distance(a, b)` live in the engine alongside `get_neighbors(session, q, r)`, which is the
  one-hop reading the fog unlock already uses. What does not exist is *"one hop from **my** ground"*,
  which is a one-hop reading over a filtered set rather than a new geometry.

### 32.2 What is missing precisely

1. **`seen`, distinct from `locked`** — a row per `(tile, participant)` (Q41), carrying a `source`,
   and **writable by something that is not a mark**. D44 is explicit about the trap: `seen` must not
   become a synonym for "claimed by a neighbour", or D44b's tower has nothing to write to, because a
   tower reveals ground without holding it.
2. **A viewer-relative read where a boolean is today.** `display_bands(include_locked=…)` and
   `selector_names(…, include_locked=…)` take a *bool* — a caller either sees the fog or does not.
   Q41 makes that a **viewer**.
3. **A position** — the set of cells a participant holds, derived from claims on a shared board and
   from `owner` on a private one. Nothing records it, and D44 is a fact about it.
4. **Two derivations, not one** (Q42(c)) — the frontier **displayed** is the edge of *anyone's*
   ground, and the frontier **acted at** is one hop from *your own*.

### 32.3 The cost §28.5 named, measured against the call sites

* **Three viewer-relative call sites, and they are the surface D45 already moved:**
  `hex_views.py` (the payload), `hex_svg.py:91` and `hex_renderer.py:251` — plus `selector_names`'s
  own internal use of `display_bands`. So the seam D45 opened is the same seam this needs; D45 did
  not create the work, it moved it to where a viewer can be passed.
* **The bot's PNG has no viewer, and cannot have one.** A board posted to a channel is one image for
  everyone, so the Discord renderer can only ever draw **collective** fog. This is the first place
  *"parity is player actions only"* pays off: it is a limit rather than a gap, and the honest
  handling is for the PNG to render the collective frontier and **say so**, not to approximate a
  per-reader one.
* **The template's JS mirror draws fog from `tile.state`.** A per-reader fog means the payload must
  differ per reader, and the canvas must stop reading `state` as the whole answer — the same
  distinction the model has to make server-side, made twice.

### 32.4 Decisions to settle

* **D56 — what a `seen` row is, and what `source` means.** The shape is settled (per
  `(tile, participant)`, Q41); the `source` vocabulary is not. It has to name at least a *mark* and
  reserve room for a *building* and a *faction*, and it must be readable as "did my tower do this"
  before any tower exists. Getting it wrong makes D44b a migration.
* **D57 — is a position derived or stored?** Derived is the house habit (`selector_names`,
  `display_bands`, `documented_nodes` are all derivations) and it cannot drift. Stored is faster and
  can go stale. Note what makes this one genuinely hard: a *shared* board's ground is a claim table
  that grows, so a derivation is a join over every claim on the board, read once per viewer per
  render.
* **Q48 — does `window_ends_at` belong on the submission or on the tile?** (§31.2.) It is a D44
  question because the answer depends on what a frontier *position* is, which is D57.
* **Q49 — what starts the frontier's clock?** A player arriving at the edge, or the edge *becoming*
  a frontier. Both are answerable only once a position exists.

### 32.5 What is deliberately not built

* **D44b's buildings**, as §28.5 already recorded. What this brief adds is the *reason* it must not be
  built first: a tower reveals ground without holding it, so if `seen` is implemented as "a neighbour
  marked it", the tower has no field left to write to.
* **Any faction or reputation reveal.** Q41 reserves the room and names the cost; nothing more.
* **Per-participant rendering on Discord.** Named above as a limit, not deferred work.
---

## 33. Two answers reversed, and what that buys (2026-12-13, D58)

The D44 brief (§32) surfaced two decisions, and answering them **reversed two answers already on the
record** and deleted a third. Reversals are recorded here rather than edited into the older sections,
because the older sections are what the code was built against and the difference between "we knew
this and chose it" and "we thought this and were wrong" is the thing worth keeping.

### 33.1 Q41 falls — fog is a tile property, not a per-reader one

**Q41 was answered (2026-12-13):** *"per reader - with per faction/reputation expansion planned later
down the line"*, and §28.5 spent a paragraph pricing the consequences. That answer was **right about
the general problem and wrong about this game.** The user's question in reply to the brief was:

> *"I don't think this is per row? Isn't fog of war a tile-by-tile issue?"*

And the code agrees with him, which the brief had already recorded without connecting: `locked` is a
**column on `HexTile`**; `_initial_tile_state(mode, ring)` sets it from the mode and the ring
**alone, with no viewer in scope**; and the unlock inside `claim_or_knockout_tile` opens a
neighbour **for every reader**. Fog has never been per-reader here. The per-reader answer was a
correctness instinct applied to a feature that does not exist.

**What this removes:**

* **The `seen` table (D56) — withdrawn.** No rows, so no `source`, so nothing to attribute. D44b's
  tower will write `state`, and *"did my tower do this?"* was a question about **this** answer's
  price, not a question the game had to answer.
* **The viewer-relative payload (§32.2 item 2) — withdrawn.** `include_locked: bool` stays a bool,
  and the three call sites D45 moved are untouched by D44.
* **The bot's limitation (§32.3) — withdrawn.** A board PNG has one viewer, and now there is nothing
  viewer-relative for it to miss.
* **The template's JS mirror (§32.3) — withdrawn.** The canvas keeps reading `tile.state`, so it
  draws the same fog for everyone — now **correct** rather than approximate.

**What it does not remove:** per-faction or per-reputation reveal is still a possible future change.
It is simply no longer *reserved a field*. If it arrives it is its own decision, and it may well be
per-reader again — on a game that has one.

### 33.2 Q42's personal half falls, and with it the position primitive

**Q42 was answered (2026-12-13):** option (c) — *"Collective, but you may only chart ground you
touch"*, which §28.5 called **two derivations, not one**. The user now says:

> *"At the moment, we're going to ignore 'player/meeple' placement. The frontier is between
> 'charted/discovered' and 'undiscovered/uncharted/unclaimed'."*

So there is **one** frontier, it is **collective**, and it is **not anchored to a player**. The
personal half of Q42 falls with the placement question.

**What this removes:** the **position primitive** (§32.2 item 3) is not a missing field — it is a
missing *concept*. The game has no player position to derive, so there is nothing for D57 to be
about, and §32.2 item 4's "two derivations" collapses to one.

### 33.3 D57 — derived, and robust to a board that changes size

**Answered: derived, and robust for board size changes.** Both halves of that are true of a
derivation and false of a stored copy: it cannot drift from the board it describes, and it is
correct the moment `resize_grid` adds a ring, because there is no second copy to update. It is also
the house habit — `selector_names`, `display_bands` and `documented_nodes` are all derivations.

**What this buys:** the frontier needs **no new field at all**. It is a fact about `HexTile.state`,
read at render time. D44, as it now stands, is a **pure derivation plus a rendering** — no model, no
migration, no field.

### 33.4 What survives, and it is the whole point of D44

One question, and it is the one D44 was always for: **what is the frontier, precisely?** The user's
answer was, in full:

> *"There can be charted tiles in the frontier. I think this is a fog property for the most part."*

That is a true property of the concept and **not yet a law** — it does not say which tiles are in
the frontier, only that the frontier can contain charted tiles and that fog is the main thing
determining it. So it becomes **D58** below rather than an implementation, and §32's three surviving
items are re-stated against it.
---

## 34. D58 — the frontier is the unclaimed ground at the fog line (2026-12-13)

Built. §33 established that D44 needs no field, no migration and no viewer; this is the law it does
need, and the measurements that chose it.

### 34.1 The law

`hex_engine.frontier_tiles(session)`. A tile is **on the line** when it is an endpoint of a fog/clear
adjacency — one neighbour fogged, another not. It is **in the frontier** when it is on the line
**and nobody has claimed it**.

* **Both sides count, and they are not interchangeable.** The disclosed side is where play happens —
  `submit_chart` refuses a locked tile, so a chart can only land where a player can already see — and
  the fogged side is where play is going. A frontier player stands on the disclosed side with the
  unknown on the other half.
* **"An endpoint of a transition", not "touches both".** A strict reading (a tile with a fogged *and*
  a clear neighbour) **excludes the entry tile on a fresh board**, whose neighbours are all fogged.
  The line is the union of the two halves, so the endpoint reading is the correct one — and it is the
  kind of off-by-one that a test asserting the code's shape would have missed.
* **No fog means no frontier**, the user's answer: `bingo_standard` and the contested modes have no
  fogged tiles, so there is no line. D44's own *"if enabled"* is the switch.

### 34.2 Two facts the code forced, neither visible from one function alone

1. **A fogged tile carries content.** `create_hex_session` builds every tile with
   `state=_initial_tile_state(mode, ring)` and then calls `allocate_challenges(tiles_to_create, pool,
   …)` on **the same objects**, and `allocate_challenges` never reads `state`. So the board is born
   **charted everywhere and the fog hides it**. This is what makes *"there can be charted tiles in the
   frontier"* true rather than a figure of speech, and it is why the frontier is ground nobody has
   **reached** rather than ground nobody has written on.
2. **Fogged implies unclaimed, always.** `claim_or_knockout_tile` refuses a locked tile before any
   mode dispatch, and `unclaim_tile` deletes the claim row while leaving `state` alone — so
   un-claiming does not re-fog. The claim clause can therefore only ever remove **disclosed** tiles,
   which is precisely where it does its work.

### 34.3 The readings measured and rejected

Counts on a radius-5 board (91 tiles), as *fresh / after 1 mark / after 5 marks*:

| candidate set | fresh | 1 mark | 5 marks | why not |
| --- | --- | --- | --- | --- |
| fogged, adjacent to disclosed — *"the next ring out"* | 6 | 12 | 18 | a clean advancing edge, but **a charted tile can never be in it**: charting requires a disclosed tile, so it contradicts the user's own statement |
| every non-claimed tile — *"the board minus marks"* | ~85 | ~85 | ~84 | *"(IE: the overlap)"* would then do no work at all, and §31's *"submissions for the frontier get closed"* would mean **every** submission closes, which is not a window |
| **the band straddling the line, unclaimed** | **7** | **18** | **30** | **chosen** — both sides, and the clause removes exactly the held tiles |

The first measurement was also wrong in a different way and is recorded because it looked plausible:
a predicate of *"touches fog"* matches **every fogged tile whose neighbours are fogged**, which is
almost the whole board — 86 of 91. A set that large is not an edge, and the bug was invisible until
the numbers were printed.

### 34.4 A resize does not widen the frontier

Counter-intuitive, and I asserted the opposite first. Adding a fogged ring behind fog adds **no
line**: the frontier is the edge of what is *disclosed*, and `resize_grid` discloses nothing. The line
moves only when a mark opens fog — the single write in `_mark_shared_tile`. That is what D57's
*"robust for board size changes"* actually means here, and it is now a pin rather than a claim.

### 34.5 Still open

* **Q48 — does `window_ends_at` belong on the submission or on the tile?** D44 is now in hand, which
  is what Q48 was waiting for. §31's reading — *"submissions for the frontier get closed"* — is a
  timer a **place** carries, and the frontier now gives *"for the frontier"* a referent for the first
  time: a submission made **on a frontier tile**.
* **Q49 — what starts the frontier's clock?** The law narrows this rather than answering it: the edge
  becomes a frontier when the fog opens, the fog opens when somebody marks, so *"a player arriving"*
  and *"the edge becoming a frontier"* share a trigger and differ only in whose timer it is.
* **The frontier is not rendered and not read.** Nothing draws it and no caller asks for it yet.
  D44's first consumer is §31's window, which is why the law could be built and pinned without one.
---

## 35. Brief — the window, and the one thing its two answers disagree about (2026-12-13, D59)

D43 (the clock) and D44/D58 (the frontier) are built. The window is next in the confirmed order and
is the frontier's first consumer, so this brief is short — but it is not empty, because the two
answers that closed Q48 and Q49 **do not agree with each other**, and the disagreement is a
migration if it is discovered in code.

### 35.1 What is settled

* **§31 — what a window *is*.** The frontier's grace period: the interval a player who moves forward
  gives to those behind them so that their advance does not wait on stragglers. **Not a lock-in**,
  **nothing auto-accepts**, and **no submission's fate changes when it expires** — expiry ends an
  opportunity and frees the player. It is not a board-wide gate; later updates may still come.
* **D43 — the clock**, built. A deadline is a stored instant and its state is derived at read time;
  `hex_clock.has_passed/remaining/deadline` is the one place a policy duration becomes an instant. The
  recorded cost stands: nothing can push (D43b, a sweep, not built).
* **D44/D58 — the frontier**, built. `frontier_tiles(session)` names the set, so *"submissions for
  the frontier"* has a referent for the first time in this project — it is a query, not a metaphor.
* **Q48 ANSWERED:** `window_ends_at` goes on the **submission** (`HexTileSubmission`) — Q44's
  original assumption, which §31 had briefly cast doubt on.
* **Q49 ANSWERED:** a player **arriving** starts the clock — the mark, not the fog opening.

### 35.2 The thing the two answers disagree about

Q48 puts the field on `HexTileSubmission`. Q49 says the **mark** starts the clock. Those are
different acts on different models, and neither writer touches the other's table:

* `claim_or_knockout_tile` → `_mark_shared_tile` creates a **`HexTileClaim`** and does not read or
  write `HexTileSubmission` at all.
* `submit_chart` creates a **`HexTileSubmission`** and creates no claim.

So *"a mark stamps a submission's deadline"* is not yet an implementable sentence. Three ways to make
it one, and the choice is the user's:

* **(a) The arrival *is* the chart.** "Mark" was loose for *the player's move at the frontier*, and the
  act that opens a window is `submit_chart`. Consistent with Q48 by construction: the writer that
  owns the field is the writer that stamps it, and there is no second writer to keep in step.
* **(b) The mark stamps the participant's submission on that tile** — the latest one, or a new one if
  none exists. Cost: two writers on one column, and a mark on a tile the player has never charted
  would have to *invent* a submission to have somewhere to put the instant.
* **(c) The window lives on the claim after all** — i.e. Q48's other option, which the user declined.
  Recorded only so that (b) is recognisably the same shape with a worse home.

### 35.3 Also unsettled, and unasked until now

* **What does expiry *do*, concretely?** §31 settled what a window *is* and stopped there. "Expiry
  ends the opportunity" needs an object: the opportunity to submit on **that tile**, or to match the
  frontier player **at all**, or for the frontier player to **wait**? Until this is answered the
  window has a field but no reader — which is exactly the shape D45b warned about, a parameter
  nothing walks through.
* **Where does the duration come from?** A board's window length is a *policy*, and nothing in the
  app holds one. It is either a `HexSession` field (per-board, a migration, and it must be frozen at
  creation like `starting_integrity`, which D27 reads once), or a settings constant (one answer for
  every board, no migration). D43's `deadline(start, duration)` takes it as an argument precisely so
  this decision stays open.

### 35.4 What the code already gives the window

* `submit_chart` already refuses an empty-only node, already resolves the participant (including the
  anonymous Audience seat), and returns the row — stamping a deadline is one line inside it, and the
  transaction is already there.
* `frontier_tiles(session)` is a pure read, so "was this submission made on a frontier tile?" is
  answerable at stamp time without a new field on the tile.
* `hex_clock.deadline()` is the single conversion, and `has_passed()` derives the state at read time,
  so no column holds "3 hours left".
---

## 36. D59 — the window, as built (2026-12-13)

Built. Migration `0034_hexsession_window_hours_and_more`, 16 new tests, 1433 in the app.

### 36.1 What it is made of

| surface | what it holds |
| --- | --- |
| `HexSession.window_hours` | the board's policy. **0 means no window** — how every board behaved before this — so the window is opt-in per board, like the fog it belongs to. Read once at creation, `starting_integrity`'s shape (D27). |
| `HexTileSubmission.window_ends_at` | a **stored instant**, never a remaining duration (D43). Null means *this chart opened no window*, which is a different fact from an expired one. |
| `submit_chart` → `_open_window` | stamps it, inside the transaction that already exists, only when the node is on the **front line** and the board has a window. |
| `window_is_open` / `open_windows` | the readers. `open_windows` = who is still holding the edge on this board. |

### 36.2 The bug the tests caught, which is the part worth reading

`hex_clock.has_passed(None)` is **`False`** — *"no deadline, so nothing has passed"* — and that is
correct for a clock. It is **backwards for a window**: a submission that opened no window has nothing
to wait on, so it is not holding the edge, and `window_is_open = not has_passed(...)` reports every
windowless submission as **a player mid-wait**. One null, two questions, and the clock can only
answer its own.

The test that caught it was the one written to say exactly that ("a submission that opened no window
is not waiting") — it failed against the delegation, and the reader now tests for `None` explicitly.
This is the first time in this project a *pin* has failed against an implementation that looked
right, and it is the argument for pinning the **answer** rather than the shape: a test asserting
`window_is_open` calls `has_passed` would have passed.

### 36.3 How §35.2 resolved

**Option (a): the arrival is the chart.** "Mark" was loose for *the player's move at the frontier*.
The writer that owns the field is the writer that stamps it, so `submit_chart` stamps and
`_mark_shared_tile` does not — and the second reading is one function call away, so marking is pinned
as opening no window.

Two consequences that follow and are recorded rather than fixed:

* **The frontier moves on marks; windows open on charts.** They are different verbs on different
  writers. `_mark_shared_tile` is the only thing that opens fog, and `submit_chart` is the only thing
  that opens a window, so a board can have a moving frontier with no windows or a window with a
  frontier that never moves. The hexcrawl's *"advance"* will have to pick one, or be both.
* **The stamp is a fact, not a derivation**, and it has to be: marking the centre opens the ring
  around it, so the centre stops being front line, and a reader that re-derived *"was this tile on
  the front line"* would be answering a question about a different board.

### 36.4 Deliberately not built

* **Nothing renders the window.** The field has readers but no consumer: no view, no template, no bot
  command. `frontier_waiters` is reachable and tested and nothing calls it in production.
* **"Advance" is still not a verb.** §31's answer was *"expiry frees the frontier player to advance"*,
  and there is nothing to advance *into* yet — D44b's buildings are not built and the hexcrawl is not
  built. The window is correct and unused, which is the same position D44 was in before it, and the
  same position the axis (D53/D54) is in.
* **No sweep.** D43b is unchanged and unneeded here: expiry is derived, so nothing has to push.
---

## 37. Brief — the claiming evidence, and the frontier's suggestion (2026-12-13, D60–D61)

Two features on the tile sidepanel, asked for together. The brief is first because the request
assumes three things the code does not do, and one of them is load-bearing.

### 37.1 The request, in the user's words

> *"**Hex sidepanel window.** Needs to have submission for the claiming evidence (IE: Empty=unsupported,
> link/text/etc is tacitly saying 'Look, I claimed it because it happened here!' [Later - for rep, we
> will provide max rep for the first submitter of a unique piece of evidence. And reduction in
> redemption for duplicates.])"*
>
> *"**Frontier variant submission (sidepanel).** Instead of submitting *an* evidence, you submit a
> suggestion for the frontier tile - *with* a piece of evidence that supports the suggestion/claim."*

### 37.2 What exists (verified 2026-12-13, against the code)

1. **The drawer offers a fogged tile NOTHING.** `chartFormHtml` is gated by `canChartHere` — empty,
   not locked, and `state` not in locked/burned/contested — and `documentFormHtml` by `markedByMe`.
   On a fogged tile the drawer renders its eyebrow, its chips, and no form at all. **Item 2 is
   greenfield in the pane**, which is the good news.
2. **Evidence already exists and requires your own mark.** `submit_evidence` refuses evidence on a
   node you have not marked, in as many words: *"a confirmation of nothing is a lie the rail would
   then repeat"*. Evidence is **accepted as written** (confirming your own work needs no ruling), and
   a Storyteller may reject it once.
3. **The text is required and a link alone is refused** (Q22): *"a link alone dies with the message —
   the web process cannot fetch it, so the text has to arrive with the submission."* The service
   enforces it and the pane **mirrors the refusal in words**, because a round trip to be told is a
   worse answer than saying it.
4. **"Documented" is already a derivation, not a field.** `hex_submission_service.documented_nodes`
   → the payload's `documented_nodes` → the pane's `isDocumented(tile)` → the **"Evidence ·
   documented" chip**. So *supported* is already spelled, and there is nowhere for a flag to drift.
   *Unsupported* is simply not in the vocabulary yet — the word appears nowhere in the app.
5. **The frontier is already decided to be a mode, not a gate** (D32/Q33), and `can_submit`'s
   docstring states it: *"a board's frontier is not consulted here because it is a **mode** (D32, Q33)
   and not the gate."* **The frontier mode was designed in the rail brief and never built** — §23
   records it under *"Not built in this pass: D32 the frontier mode (Q33 — recorded, not faked)"*.
   So item 2 is not a new idea; it is the unbuilt half of an old one arriving with a concrete shape.
6. **`HexTileSubmission` is already the right home for both.** One live row per
   `(tile, participant, kind)` — and a *rejected* row sits deliberately outside the constraint, which
   is what lets a refusal be retried without erasing the attempt.
7. **The rep phase's key already exists.** `message_id` is parsed out of the link
   (`parse_message_link`) and stored indexed. So *"the first submitter of a unique piece of
   evidence"* has an identity today, and duplicates are detectable without a schema change.

### 37.3 The three things the request assumes that are not true

1. **"Claiming evidence" is two acts today, not one.** Marking a field (`HexTileClaim`) and
   documenting it (a `HexTileSubmission`) are separate writes on separate paths, and the pane offers
   them in that order — you mark, and only then does the document form appear. *"Submission for the
   claiming evidence"* reads as **one** act; the code has two, and the claim path writes no
   submission at all.
2. **A frontier suggestion breaks the rule evidence is built on.** Evidence requires a mark *you*
   made, and nobody can mark fogged ground — `claim_or_knockout_tile` refuses a locked tile before any
   mode dispatch. So *"a suggestion with evidence, on a frontier tile"* is refused by the condition
   that makes evidence meaningful, not by a permission. **This is the load-bearing finding**: item 2
   cannot be built as a variation of `submit_evidence`, because the invariant it rests on is exactly
   what a frontier tile does not have.
3. **"Empty = unsupported" moves Q22's rule, or it means something narrower.** Today no text is a
   refusal; the request makes no evidence a *state*, and *"link/text/etc"* reads as either one being
   enough. If only the first half is meant, the change is a naming and a pane; if both are meant, Q22
   is reversed and *"a link alone dies with the message"* stops being true.

### 37.4 The decisions

**D60 — what the claiming evidence is.**

* **(a) A state, not a field.** *Unsupported* is the absence of a `documented_nodes` entry, named in
  the pane; the mark itself is unchanged. Cheapest, no migration, cannot drift, and the derivation it
  rests on already ships.
* **(b) An optional evidence block in the claim act**, so marking and documenting are one round trip.
  This is the reading the request most likely intends, and it costs two writers in one request — the
  claim path currently writes no submission.
* **(c) A column on `HexTileClaim`.** A migration and a stored copy of a derivation that already
  exists, so the only thing it buys is a query.

**D61 — what a frontier suggestion is, and how far it reaches.**

* **A new `kind`** (`suggestion`) on `HexTileSubmission`, carrying a proposed title/tier *and* the
  evidence fields. The one-live-row constraint already handles "one suggestion per person per node"
  with no new machinery.
* **Or a variant of `chart`** under the frontier mode, which keeps one kind and makes the mode decide
  the shape.
* **And the gate:** does a suggestion reach **fogged** ground — a change to `_submittable`'s refusal,
  and therefore the first thing to make the fog a wall for one verb and not another — or only the
  disclosed half of the frontier, which D58 already defines as being on the front line?

### 37.5 What this does not settle, on purpose

The rep hook — *max rep for the first submitter of a unique piece of evidence, reduced redemption for
duplicates* — is deferred with the rest of rep. It is recorded here for one reason: the identity a
"unique piece of evidence" needs is `message_id`, which exists, **and pasted evidence has none**. A
pasted capture carries no link, so the rep phase must decide what makes two pasted evidences the same
before it can reward the first and discount the rest.
---

## 38. D60 built, and D61 designed — the frontier's suggestion (2026-12-13)

### 38.1 D60 shipped: the mark carries its evidence, and a link is evidence

Commit `9522e46`. Both halves of the user's answer, plus the reversal it forced.

* **The claim act takes the evidence with it.** `api_hex_claim` reads an optional link and an
  optional archive; marking and documenting are one round trip. The whole thing is one
  `transaction.atomic`, so **a refused link leaves nothing** — not a mark whose evidence was thrown
  away. The refusal is raised inside the block and caught outside it, because catching it inside
  would commit the claim, which is the one way to get the half-act this prevents.
* **An empty evidence block is the same request as no block.** Presence is decided by the link or
  the words, never by the key (`_claim_evidence_from_body`), so *unsupported* is a state and a pane
  cannot produce a refusal by rendering two empty inputs. The word appears in the app for the first
  time, derived from `documented_nodes` like its opposite.
* **Q22 is reversed.** A bare link was refused because the web process cannot fetch it and a deleted
  message would leave a row that scored nothing. It is now accepted: a link points at where the
  thing happened, which is what *"I claimed it because it happened here"* actually is. Archiving the
  words becomes an **offer the row records having taken or not** — `captured_from` gained `"link"`,
  and that is the only place a pointer differs from an archive. What survives is the floor, one step
  weaker: evidence has to be something. Neither a link nor the words is still refused.
* **Two pins asserted the reversed rule** and were rewritten rather than deleted, because a pin that
  asserts the new law beats a pin that asserts the text of the thing computing it.
* **Also fixed:** claiming *with* evidence left the drawer's "Document this mark" form on screen,
  whose only possible answer was *"You have already documented this node."* Hidden once documented.
* **A probe, deliberately not fixed.** Evidence's guard and `documented_nodes` both read
  `HexTileClaim`, and only the shared modes write one — `_contested_move` sets `owner` and `state`
  and creates nothing. So on `bingo_knockout`, the **default mode**, controlling a node does not let
  you document it, and the drawer's own form produces the same refusal. Pre-existing and independent
  of D60; written as `expectedFailure` so it pins the wanted behaviour and announces the fix.

### 38.2 D61 designed: what a suggestion is, and what acceptance may destroy

> **Withdrawn before any code was written — see §39.** The user's answer to F1 below took the
> *fogged ground* half back: the fog is lifted by **adjacency**, and a suggestion lands only on a node
> that is already disclosed. Read this section as what was thought at the time, not as the design.

The user's answer was that a suggestion **reaches fogged ground**, which is the only reading that
makes it a *variant* — the disclosed half of D58's frontier is exactly where a chart already goes.
Four things follow from the code, and two of them are forks the code cannot settle.

**What follows, and is not a choice:**

1. **The `is_empty` guard evaporates under fog, and could not have stayed.** `submit_chart` refuses a
   node that "already has content" — asking the Storyteller to *change* content is the curator's
   power (D26), not a player's proposal. Under fog the premise fails: the proposer cannot see whether
   the node carries anything. Worse, **applying the guard would leak the board's authored
   structure** — the payload already masks emptiness for exactly this reason (`"empty": tile.is_empty
   and not locked`), so a refusal, or a form that appeared only on fogged *empty* nodes, would tell
   the reader which cells the allocation filled. A suggestion is therefore allowed on any qualifying
   fogged node.
2. **D26 is intact, not reversed.** A suggestion does not take the curator's power; it *asks* for it,
   which is what a chart does. The change is still made by the Storyteller, through
   `resolve_submission` → `_accept_submission` → `hex_edit_service`.
3. **Acceptance does not unlock the tile.** `_write_accepted_chart` writes `custom_title` /
   `custom_body_md` / `target_difficulty` and never touches `state`. That is the right outcome and
   not an accident: the frontier moves on **marks** (`_mark_shared_tile` opens the ring on
   `goals_map`), so one verb per change holds. A suggestion fills ground you cannot see yet; you see
   it when you advance. And since Q41 fell — fog is a tile property, not per-reader — there is no
   per-reader view that could show the proposer their own result early.
4. **One row carries both halves.** `HexTileSubmission` already has the chart fields *and* the
   evidence fields, so a suggestion needs no new table and no new columns: the same row carries what
   is out there and what supports saying so.

**The two forks the code cannot settle** — both are about *replacing content that is already there
and hidden*:

* **F1 — what acceptance does to hidden content.** A fogged node may already carry an authored
  challenge from `allocate_challenges` (the board is born charted everywhere and the fog hides it).
  `_write_accepted_chart` would write `custom_title`/`custom_body_md` and **leave `challenge_item`
  in place**, giving a tile that carries two contents — the half-replacement that `submit_chart`'s own
  docstring exists to prevent. So either a suggestion's acceptance is a **total replacement** (clear
  `challenge_item`, then write), or a suggestion may not land where an item stands, which brings the
  leak in (1) straight back.
* **F2 — how far a suggestion reaches.** D58's front line is the obvious boundary ("a suggestion for
  the frontier tile"), and the payload can ship front-line-ness without leaking anything, because the
  fog boundary is visible on the board. But the far fog — two or more rings out — is a different
  feature: a rumour about ground nobody has reached, rather than a claim about the next ring.

**Deliberately out of scope, recorded as its own question:** *repeatable* nodes — the user's second
thought on D60, *"some hex tiles to be 'repeatable', where it can be rescored with new unique
evidence."* It collides with the one-live-row constraint on `(tile, participant, kind)`, which is
what makes a second evidence row for one node impossible today, and it needs a rule for what makes
two evidences the same — which is `message_id` for a link and **nothing** for a paste. It is D62, and
it is not built.
---

## 39. D61 built — and §38.2 withdrawn before a line of it was written (2026-12-13)

Commit `74dd37b`. The user's answer to F1 took the design back, and it is worth being exact about
which part: **§38.2 had a suggestion reaching fogged ground**, with `_submittable`'s `locked` refusal
becoming verb-dependent and the `is_empty` guard having to go. None of that survived.

> *"Should not allow submission in the first place. Removing fog of war should be an **adjacency**
> discovery. Thus - a seen frontier node, with a challenge is 'do the challenge'. An **empty** node
> should have the submission box."*

So the fog is lifted by adjacency and never by a submission, and the feature lands where D58's front
line is already **disclosed**. Three simplifications fall out, and they are the reason this is a
smaller slice than §38.2 described:

* **`_submittable` is untouched.** No verb-dependent fog, no new refusal path, no second meaning for
  `locked`.
* **The `is_empty` guard stays, and stops being a leak.** It was a leak in §38.2 only because a
  *fogged* node's emptiness is deliberately masked in the payload (`"empty": tile.is_empty and not
  locked`). A **disclosed** node's emptiness is already there, so gating on it tells the reader
  nothing they could not see.
* **What acceptance does to hidden authored content never arises.** A suggestion cannot be made where
  content stands, so the whole of §38.2's F1 — total replacement, or a second refusal path — is not a
  question the code ever asks.

### 39.1 What a suggestion is

A chart **that must carry evidence** and **that may only be made on the front line**. The evidence is
not decoration: take it away and this is a chart, which the chart form already offers. Three gates,
and the first two are `submit_chart`'s unchanged (empty, and `_submittable`); the third is the one a
chart does not have.

**The two gates are independent, and both are pinned.** `submit_suggestion` checks `_submittable`
(fog) and `frontier_tiles` (D58) separately, and the tests pin each half: a node can be **on the front
line and un-suggestible because it is fogged** — D58 counts both sides of a fog/clear edge, so the
locked neighbours are in the frontier and `_submittable` refuses them — or **disclosed and
un-suggestible because it is not on the line**, which is what happens to the centre once the ring
around it is opened. Collapsing the two into one check would lose exactly the distinction the user
drew, and each has a test that would catch it.

**No window is opened**, and that is deliberate rather than an omission. `_open_window` stamps the
grace period a player who moves ahead owes those behind them (§31), and the frontier moves on
**marks** (Q48/Q49). A suggestion proposes content; whoever plays the node opens the window, because
playing it is the move. Pinned by `test_a_suggestion_opens_no_window`, which is the one place D59 and
D61 touch.

### 39.2 Three things the code forced

* **A suggestion is rateable.** The payload's own `can_rate` is `is_open and not is_evidence` (D30),
  so a suggestion arrives at the rail already carrying a rate control — and a service that refused it
  would be the D39 mistake in reverse, offering a control whose only possible answer is a refusal. The
  rule is also right on its merits: a suggestion *is* a claim about a tier, which is all rating is
  about.
* **A chart and a suggestion cannot both stand on one node.** `hex_one_live_submission_per_kind` keys
  on `kind`, which is precisely what makes them independent rows — so the constraint cannot see the
  stacking its own docstring warns about ("one voice could fill a rail"). Refused from both sides.
* **Evidence stays outside that rule.** Deliberately: an evidence row documents a *mark*, a layer of
  its own, so a node may carry a chart and an evidence row without that being two proposals.

### 39.3 Two consumers found the reversal's loose ends

Both are D60's, found only because D61 read the same readers:

* **`archiveHtml` was a two-way test** — `captured_from === "bot" ? "fetched by the bot" : "pasted by
  the player"` — so the `"link"` a bare link now produces would have read *"pasted by the player"*:
  saying something happened that did not, on the one row whose whole point is which of the three it
  was. Now three ways.
* **The rail's submit handler was `if chart-submit … else submitEvidence`**, so a third button would
  have silently filed *evidence*. Found by adding the third button, which is the only way that shape
  ever gets found. Dispatched by name now.

### 39.4 What this pass got wrong, recorded

* **`frontier_tiles` returns `HexTile` objects, not `(q, r)` pairs**, and `_hex_distance` takes two
  tuples rather than four integers. Both were assumed and both were wrong; the tests said so
  immediately, and the fix is a conversion at the boundary rather than an assumption anywhere.
* **A test can pass for the wrong reason.** The first `self.ring` was "any locked tile", which picked
  `(-3, 0)` — the far corner of the fog, off the line as well as fogged — so the test asserted a
  refusal that arrived for a different reason than the one it named. The fixture now names the
  neighbour at distance 1 and asserts its state, so a drift announces itself.
* **The pane's JavaScript is still executed by nothing.** No node on this box to lint it, and the
  suite does not run a browser: the drawer's changes rest on reading, as in the original pass of
  2026-12-10j. The server half is covered; the client half is not.

### 39.5 Still open

* **D62, repeatable nodes** — the user's second thought on D60: *"some hex tiles to be 'repeatable',
  where it can be rescored with new unique evidence."* It collides with the one-live-row constraint on
  `(tile, participant, kind)`, which is what makes a second evidence row for one node impossible
  today, and it needs a rule for what makes two evidences the same — `message_id` for a link,
  **nothing** for a paste. Recorded, not built.
* **The project-wide suite was not re-run** in this pass's last state; `spacemarches` alone is green
  at 1460.

## 40. The pane, run in a browser — and the half of D61's rule the pane does not implement (2026-12-13, D61)

Commit `dcbb3b6` carries the wiring; this section carries what running the pane said. §39.4 left the
hazard standing: *"the pane's JavaScript is still executed by nothing."* It is executed now, on a real
board, in a real session, and the check paid for itself twice — once by confirming the three paths
that were only argued for, and once by finding a rule the pane states and does not enforce.

### 40.1 What was run

Dev server on `127.0.0.1:8811`, board **`ZXEYHV`** (`goals_map`, radius 3, 37 nodes, empty challenge
library), signed in as **`ari_check`**, who is the Storyteller. The board is built by `manage.py
migrate` plus one `create_hex_session` call, so the whole run is reproducible from a clean dev DB.
Driven through the browser pane, reading the accessibility tree and the DOM rather than screenshots.

### 40.2 What the browser proves

Only the paths a click reached, which is the honest boundary:

* **One box per situation.** The drawer on the centre node — the only open hex on a fresh board —
offered the claim block and the suggestion box, and the chart form stood down. Marked, the same node
offered the chart form and the documented-marks list, and the suggestion box stood down.
* **A suggestion submitted through the real form** → `POST 200` → the rail card read `Suggest a
frontier node · Open`, tier `Orange`, the author, the title, **`linked, not archived`**, `Open in
Discord`, `Accept`/`Reject`/`Withdraw`, `Ratings none yet`; log *"Suggestion submitted — the
Storyteller decides."* That card is D61's kind label and D60's third `captured_from` value rendering in
the pane for the first time.
* **A mark with evidence** → `POST 200` → the drawer read **`Evidence: documented`**, and there was no
*"Document this mark"* form under it, which is D60's fix. The log said `Unlocked 6 adjacent mission
node(s).` and the board went from one open hex to **seven** — the centre and its six neighbours. That
is D58's law and §39.2's withdrawal confirmed by observation rather than by argument.
* **The rail lists the evidence row too**, under its own kind label: `Document a mark · Accepted`, with
`linked, not archived` on it as well. So the third `captured_from` value is not a suggestion-only
wording — it is the row's, whichever kind the row is, which is what the three-way `archiveHtml` fix was
for. (A first read of this during the run said one card rather than two: `postRail` ends by calling
`loadRail()`, and the read happened before that returned. The count was the check's timing, not the
pane's behaviour — worth writing down because "the rail has not caught up yet" is indistinguishable
from "the write did not land" for as long as the request is in flight.)
* **The dispatch table.** Renaming a `data-rail-action` to a typo in the live DOM made the button say
*"That button is not wired up. Tell the Storyteller."* The no-fallthrough branch, proven by experiment
the way `archiveHtml`'s two-way test was found — by feeding it the case it had never seen.
* **The live state is not the embedded payload.** `postJson`'s success branch does `boardState =
data.board`, so every successful write replaces the state the page loaded with. The JSON in the page
is the *load snapshot*; the pane works from the newer thing. This is not a defect and it is not
subtle once seen, but it cost a wrong reading in this pass (see 40.3), and a reader who compares the
embedded payload against the pane's behaviour will find them disagreeing and believe the pane.

### 40.3 What it found

* **The pane asks the viewer's question where the rule asks the tile's.** `canSuggestHere` and
`claimButtonHtml` both test `tile.locked`, and `locked` in this payload is **viewer-relative**:
`tile.state == "locked" and not viewer_is_storyteller` (`hex_views.py:87`). A **player** is therefore
gated correctly — the box does not render, and the button reads the disabled *"Locked - Fog of War"* —
while a **Storyteller**, who sees through the fog, gets `locked: false` on fogged ground and is offered
both forms. The POST is refused, because `_submittable` refuses on the **tile's** state and does not
care who is asking: **`400`** on `/api/hex/ZXEYHV/submissions/` for a suggestion on `Uncharted-P`
(`q = -2, r = 0`, ring 2, `state: "locked"`, on the front line because marking the centre disclosed
its neighbours). The rule holds; the offer is a lie to the one viewer who can see the ground the rule
is about. Both of D61's gates are *present* in the pane — this is a wrong question, not a missing gate.
* **That first reading is recorded, because it is the same mistake in miniature.** This section first
said `locked` was the Storyteller's *override*, with the fog a second concept behind the same word, and
that every gate written against `tile.locked` was fog-blind. All of it is wrong. The override **is**
`state == "locked"`; there is **one** concept, and `locked` is that concept seen from one viewer's
chair. The payload's key list was read — it carries the raw `state`, unconditionally — without reading
the line that computes `locked`. A viewer's flag taken for the tile's state: the pane's bug in one
sentence, made here by a reader who had the file open.
* **The pane throws the server's refusal away.** `lastError = (res.ok && data.error) || "That
submission was refused."` — while `postJson` has already parsed `data.error` out of the `400`, and
every refusal on that endpoint answers `{"ok": false, "error": "<the reason>"}`. So the log showed
the generic line for a refusal whose reason was *fog*, which is the one word the reader needed.
* **Not fixed here, and the user has since ruled.** Each of the three is a behaviour change and this
pass was a check. The fork was real — make the pane ask the tile's question, or keep the offer and let
the server's refusal be the door with the pane reduced to *explaining* it — and §41 records the answer,
taken on the first of those.

### 40.4 What is still not covered

* **The suite still runs no browser.** `test_hex_pane_wiring.py` is static — it reads the template —
so it pins the *wiring*, not the *behaviour*. It would not have caught any of 40.3's findings, because
all three are correct by reading and wrong at runtime. That is the gap, stated plainly: a test that
asserts the text of the thing computing it is not the same test as one that asserts the answer.
* **The grid's hit-testing is still hand-only.** The hexes are SVG groups carrying `role="button"`;
the harness resolved neither a click point nor a selector for them, so this run dispatched
`MouseEvent`s at the elements it had located. Every path above is a real delegated event through the
real handler, but arrow-key focus order, pointer targets and the canvas's own geometry are exactly
what a browser could check and this pass did not.
* **One mode, one board.** Everything here is `goals_map`. `bingo_knockout` is the default mode and
its drawer differs (the `_contested_move` probe of D60 is still an `expectedFailure`), so nothing in
this section is evidence about it.
* **Nothing about Discord.** The rail card's *"Open in Discord"* was read, not followed.

## 41. D63 built — the pane asks the tile's question, and the rule becomes a pin (2026-12-13)

Commit `5bde2b2`. §40.3 left a fork standing and the user took the first branch: **gate the pane, and
say why.** Nothing in the engine changes — no migration, no law closed. The pane stops offering a
control the server will refuse, and when it refuses anyway the reason reaches the log instead of a
generic line.

### 41.1 The four gates, and the three reads that are right to stay viewer-relative

Every function that decides what the pane offers now asks the **tile's** question:

| function | before | after |
|---|---|---|
| `claimVerb` | `tile.locked` | `tile.state === "locked"` |
| `claimButtonHtml` | `tile.locked` | `tile.state === "locked"` |
| `canChartHere` | `!tile.locked` *and* `state !== "locked"` | `state !== "locked"` |
| `canSuggestHere` | `!tile.locked`, and **no** fog test at all | `state !== "locked"` |

The last two rows are a **simplification**, not a fourth rule: `locked` is `state == "locked" and not
viewer_is_storyteller`, so `locked or state == "locked"` is just `state == "locked"`. `canChartHere`
was carrying one viewer-relative reason and one tile reason; only the tile reason survives.

Three `.locked` reads remain — `buildSvg`, and `renderDrawer`'s eyebrow — and they should. They decide
what colour a hex is painted and what the drawer calls it, which *is* a question about this viewer and
is answered correctly by a viewer-relative flag. **Policy asks the tile; drawing asks the viewer.**
That distinction is the whole rule, and it is what makes 41.3 expressible as a whitelist.

### 41.2 The thrown-away reason was three sites, not one

`(res.ok && data.error) || "<generic>"` was written at **three** call sites — the submission rail, the
tile-action handler (*"That change was refused."*), and the node save (*"Save failed."*) — while
**three other sites in the same file already read `data.error` first**. So it was never a missing idea;
it was three lines that had not caught up with the three beside them. That is the same shape as the fog
bug itself, and it is the reason §40.4's *"a test that asserts the text of the thing computing it"* is
the cheap half of the job: **the correct pattern was in the file, in a sibling.**

What it cost, concretely: the log said *"That submission was refused."* for a `400` whose `error` was
*fog*. `postJson` had already parsed that out of the body — it parses whatever the status — and the
line checked `res.ok` before reading it, so the one word that explained the refusal was discarded.

### 41.3 The rule as a pin — and why the static pair is two-sided

`test_hex_pane_fog.py`, eight tests. Four are **behavioural**, against the payload: the divergence
itself (the same fogged tile, `locked` to a player and not to a Storyteller, with the tile's own `state`
identical for both), the fresh-board premise asserted so a fixture drift says so out loud rather than
three assertions later saying something confusing, and the frontier.

Three are **static**, and the pair is deliberately two-sided — a whitelist of the two functions that
may read the viewer-relative flag, *plus* a positive requirement that every policy function tests the
tile's `state`. Either half alone passes when the bug returns: the whitelist is satisfied by *deleting*
the fog test (which is `canSuggestHere`'s D61 state exactly), and the positive half is satisfied by a
new function reaching for the flag beside it. Each of the three was controlled by breaking it on
purpose — reintroducing the flag into `canChartHere`, deleting the fog test from `canSuggestHere`,
restoring the `res.ok &&` gate — and produced **exactly three failures, one per pin**, each naming its
own drift.

They are written as **rules, not expected strings**: no assertion here would pass on a condition sitting
in a dead branch, which is the failure a text-shaped pin invites.

Three things this section wants on the record, because each cost a pass:

* **A fresh board's front line stops at ring 1.** The first draft of the frontier test asserted that
  `(-2, 0)` was on it, and was wrong: `frontier_tiles` on a fresh board is the centre and its six
  neighbours. `(-2, 0)` joins the line only once a mark discloses the ring — which is exactly how the
  browser reached it, and is why the test now builds that state before asserting. The engine was right;
  the note was not.
* **The tests read the template.** They pin the shape and not the behaviour, so §39.4's hazard stands
  untouched: *"the pane's JavaScript is executed by nothing."* These three would not have caught §40.3's
  findings either — they would catch the **return** of them, which is a different and cheaper job.
* **`auth.User` is swapped for `accounts.User` in this project**, so a test that builds a Storyteller
  takes `get_user_model()` and not `django.contrib.auth.models.User`. It cost one run.

### 41.4 Still open

Unchanged by this pass, and listed so that nothing above reads as progress on them: **D62 repeatable
nodes** (the user's chosen next slice — recorded, not built), the renderer for frontier/window/rep,
`discord_bingo.py` not passing `window_hours`, *advance* still not a verb, the challenge-category
partitioning (D52), Q47 — and **rep held**.

### 41.5 Verified in the browser, and the trap that made it look unverified

Run again after the change: same board, same Storyteller (`ari_check`), the **same tile** as §40.3 —
`Uncharted-P`, `q = -2, r = 0`, `state: "locked"`, and `locked: false` in that viewer's payload, read
out of the embedded `#board` JSON on the live page. Then the drawer, `#hex-drawer`:

* **Before the reload:** still the claim block — `MARK IT, AND SAY WHAT SUPPORTS IT`, `Message link`,
  `Archive the text`, `Mark complete` — and the suggestion box, `SUGGEST WHAT IS BEYOND THE FOG`.
* **After the reload:** neither. The drawer reads `State | locked`, the disabled *"Locked - Fog of
  War"* button, `STORYTELLER OVERRIDE`, `EDIT NODE` and `CURATE THIS NODE` — no claim form, no
  `Mark complete`, no suggestion box.

Same tile, same viewer, same session, one reload apart. The offer that produced §40.3's `400` is gone,
and the pane now says why in the **tile's** word rather than in this viewer's.

**The trap, which is worth its own line.** The first attempt looked like the fix had simply not worked,
because the tab was still running the script it had loaded *before* the edits. Django's dev server
reloads **Python**; it does not reload **the page**, and the pane is one inline `<script>` served with
the template. The stale page is a perfectly good *before* capture — it is the pre-D63 code, running —
but a check that reads it and stops concludes the opposite of the truth. **Reload before believing a
pane result.** It is the same family as §40.2's *"the live state is not the embedded payload"*: in
both, what is on screen is older than what was just changed.

**What remains on fogged ground, and should.** The **Storyteller override** (`Lock`, `Open`, `Claim`)
and the **node editor** are not fog-gated, and must not be — that override is the Storyteller's own
instrument for opening fogged ground, which is the discovery the user's answer named. **`CURATE THIS
NODE` is on the same footing and is not covered here**: it places a challenge from the library onto a
node, fogged or not, and whether *that* should also ask the tile's question first belongs to the
challenge-category partitioning (D52), not this slice. Recorded rather than changed.

## 42. Brief — D62 repeatable nodes, and the three rulings the ask assumed (2026-12-13)

Asked whether D62 was next, the answer was yes, so this is the brief. It exists because the ask —
*repeatable nodes may be duplicated and all submit into one ledger; unlocking one does not unlock
another; a second attempt needs a different submission* — assumed three things the code does not
currently do. Each is a real constraint below rather than a caveat, and two of them live in the
database rather than in Python.

### 42.1 The rulings, as given

| | ruling |
|---|---|
| **Same evidence** | Three phases, not one identity rule: **(1)** match the URL / `message_id`; **(2)** a *matching algorithm* that reports a **"% matching existing evidence"**; **(3)** a **Storyteller duplicate evaluator**, a surface that lets a person review submissions and rule. |
| **Repeatability** | **A flag on the node** — set at creation or curation, so one board holds repeatable and one-shot nodes side by side. |
| **Disclosure** | **D58 unchanged** — a repeatable node unlocks its six neighbours like any other. The repeated act has no *further* effect on the fog, and the user's own note is the reason: *"reunlocking"* has nothing left to do. **Disclosure is monotone**, and that is a law rather than an accident of the current code. |

Phase 2 is **advisory**, and that reading is load-bearing: the algorithm *reports a percentage*, it does
not refuse. Phase 1 can refuse on an exact identity, phase 3 decides. A percentage that gated a
submission would be a machine ruling on a match it cannot be sure of, and the third phase would have
nothing left to do.

### 42.2 What the ask assumed, that is not true

1. **`hex_one_live_submission_per_kind` cannot be narrowed to repeatable nodes.** It is a
   `UniqueConstraint(fields=["tile","participant","kind"], condition=~Q(state="rejected"))`
   (`models.py:2366`) — a **partial unique index**, and an index condition cannot read another table's
   column, so "unless the tile is repeatable" is not expressible in it. D62 means **dropping that
   constraint and moving its rule into the service** (`hex_submission_service.py`). The rule survives;
   the *database* stops enforcing it, and the test written in its place becomes the only thing holding
   it. That is the price of a per-node flag and it should be paid deliberately.
2. **`HexTileClaim` is `unique_together = [["tile","participant"]]`, and the collision is one layer
   below the one the ask named — where it is *silently swallowed*, which is worse than refused.**
   `claim_tile` is already idempotent: `if HexTileClaim.objects.filter(tile=..., participant=...).exists():
   return` (`hex_engine.py:1583`). So a repeatable node's second completion would create no second claim
   and raise nothing — the ledger would read as one act. Claims are what the shared board's **holder**
   (`hex_engine.py:1441`), the evidence derivation (`hex_submission_service.py:400`) and the bingo
   readers count, so repeatability reaches **bingos and scoring**, not just submissions. If D62 is meant
   to be about the *evidence* and not about the *completion count*, this is the constraint that decides
   it.
3. **"Duplicate" is a verdict the model does not have.** States are `proposed` / `accepted` /
   `rejected`. A duplicate ruling is either **a fourth state** — which must then be excluded from the
   (new, service-level) live check exactly as `rejected` is today, or a ruled-duplicate row would block
   the very retry it exists to free — or **an annotation** (`duplicate_of`, a ForeignKey), in which case
   the row keeps its state and the retry rule needs a different lever entirely.
4. **Phase 3's surface largely exists already.** `_act_on_submission` (`hex_views.py:1210`) routes
   `rate` / `accept` / `reject` / `withdraw` to the service, and D61's rail already lists the board's
   open submissions with their authors and titles. A duplicate verdict is a fifth action on a surface
   that is already there — but "review of user submissions" across *time* is more than the open rail,
   so how far the queue reaches is a scope decision rather than an implementation one.
5. **Nothing similar exists to reuse.** No `difflib` / `SequenceMatcher` use, no normalisation helper,
   no duplicate detection anywhere in `spacemarches`. Phase 2 is new code from the comparison up, and
   `captured_text` is the field it would compare — `link` is often the whole row, and a bare link has
   no text to score.

### 42.3 What has to be ruled before code

* **Is `duplicate` a state or an annotation** (42.2.3)? Everything about the retry rule follows from it.
* **Does a repeatable node create a second claim** (42.2.2) — and if it does, what does a second claim
  do to bingos and to the scoring readers? This is the scoring question wearing a repeatable-node hat,
  and it is the one worth answering first.
* **What does the similarity compare** — captured text, the link, the author, or all three — and is its
  percentage **stored or computed at review time**? Storing makes it a fact about the past, like D59's
  `window_ends_at`; computing makes it a fact about now. That is the same trap §39.3 named, and the
  answer is not obvious.
* **Does the flag reach curation** — may a Storyteller make a placed node repeatable after the fact, and
  what happens to the live submission already sitting on it?

### 42.4 The pins this slice would owe

* A repeatable tile **accepts** a second live submission by the same participant, and a one-shot tile
  still refuses it. Both directions, or the flag is not wired.
* The service-level replacement for the dropped constraint **refuses the case the index used to**, in the
  same words — a test that fails if someone drops the constraint and forgets the check.
* A repeatable node's second completion is visible to whatever 42.3's scoring answer turns out to be, and
  a `duplicate` verdict **frees the retry** rather than blocking it.
* `message_id` matching reports 100% and a paraphrase reports less — asserted against the algorithm and
  not against a number chosen by hand, or the test pins a coincidence.

### 42.5 Not in this brief

D62's code — nothing above is built. The renderer for frontier / window / rep. And rep itself stays held,
though the user's note lands here as a hook rather than a design: repeated completion of the same node is
*"an interesting interaction to note for later in rep/metagame systems"*.

## 43. D62 built, first half — the flag, and the rule that had to leave the index (2026-12-13)

Commit `07b35a1`, migration `0036_repeatable_nodes`, seven pins in `test_hex_repeatable_nodes.py`.
§42 asked for four rulings before code; the two the *flag itself* needs were already given —
repeatability is a flag on the node, and D58 stands — so this is those two and nothing that depends on
the other two.

### 43.1 What shipped

`HexTile.is_repeatable`, a boolean, false by default. It is set when a node is made, and **nothing in
`hex_edit_service` sets it**: whether curation may flip it after the fact, and what that does to the
attempts already standing on the node, is §42.3's fourth ruling — so the writer that could reach it
deliberately cannot, yet.

The rule it changes is **one live submission per person per kind**, and that rule was the database's.
`hex_one_live_submission_per_kind` is dropped and replaced by `hex_submission_service._live_submission`,
which the three doors — chart, evidence, suggestion — all ask. `HexTileSubmission.Meta` now carries the
comment where the constraint was, listing what the move costs.

### 43.2 Why the rule had to move, and what it costs

An index condition can only see **its own row**, so *"unless the node is repeatable"* — a column on
`HexTile` — is not expressible in one. Three costs are recorded rather than glossed:

1. **The rule is now something every door must ask.** It used to be the database's, so a new door could
   not get it wrong; now a door that forgets is a hole. That is why the three ask *one* function rather
   than three filters — and those filters had already drifted apart once: the chart door's carried a
   comment about the rejected-row exclusion and the evidence door's did not, in the same file, for the
   same rule.
2. **The rejected-row exclusion is the part most easily lost in a move**, and it is the part a refusal
   depends on: a refusal must leave the node open to the person who tried.
3. **The index was also the only guard against two submissions racing past the `atomic()` pre-check**,
   since that check does not lock the rows it reads. Noted, not answered — dev is a one-writer SQLite,
   and the two doors that matter are per-participant.

### 43.3 What is pinned, and what is deliberately not

| pin | the fact it holds |
|---|---|
| a repeatable node takes a second evidence row | the flag, and that repeats land in the same ledger |
| a repeatable node takes a second chart too | the rule was per **kind**, never evidence's alone |
| a one-shot node still refuses, in the same words | the case the dropped index used to refuse |
| the flag is the node's and not the board's | a repeatable centre allows while the ring node beside it refuses — on one board |
| a rejected row is still not a live one | the case the index used to **allow**, which a move like this loses first |
| the one-say rule is not widened | D61 stands: one node, one say, repeatable or not |
| disclosure is monotone | D58 stands: seven open hexes, then seven again after a second mark that re-opens nothing |

The last two are **limits recorded as deliberate**, not accidents: if repeats are meant to let one node
carry two *different* proposals, that changes D61 and needs its own ruling. The monotone pin is the third
ruling written down — the second mark was *refused* rather than re-applied, which is what made the user's
*"reunlocking"* a no-op instead of a hazard, and what made the metagame interaction they flagged a
question about **scoring** rather than about the fog. **(Corrected the same day: §44 let claims repeat,
so the mark is now accepted and the no-op is the *effect* rather than the act — the same law, stated
better. Left standing above so the correction is visible rather than tidied away.)**

The two halves of the replacement were controlled by breaking them — ignoring the flag, and dropping the
rejected-row exclusion — producing **exactly four failures**, with the three pins that must not move
staying green. That last part is the useful half: it is what shows the one-shot refusal is not passing by
accident.

### 43.4 What is not built, and it is the half that matters

**The three phases.** A repeatable node currently takes a second attempt *unpoliced* — no identity
match, no percentage, no verdict. That is deliberate and it follows from §42.1's reading, where phase 2
*reports* and phase 3 *decides*: building a gate before the reviewer exists would build it twice. Until
the reviewer exists, *"a second attempt needs a different submission"* is a **social rule and not a
checked one**, which is worth saying out loud rather than leaving to be discovered.

Also open from §42.3: **is `duplicate` a state or an annotation**, and **does a repeatable node create a
second claim** — the flag lives on submissions, and `HexTileClaim`'s `unique_together` still makes a
second completion a silent no-op. That second one is the scoring question, and it is the one to answer
first. **(Both answered the same day; see §44.)**

## 44. D62 built, second half — the claim repeats, and a repeat is worth nothing (2026-12-13)

Commit `380ad4e`, migration `0037_repeatable_claims`, five more pins in the same file. §42.3 asked four
questions and three answers came back, the first of which changed the *shape* of phase 3 rather than
filling it in.

### 44.1 The rulings, and where the first one landed

| | ruling |
|---|---|
| **The duplicate verdict** | **Neither a state nor an annotation — a *reason on the existing verdict***, moderation style: approve or deny, with a reason. *"I think duplicate is a type of response for a approval/rejection response? Like how Reddit mod behaviour approve/deny (with reason)."* |
| **Repeat counts** | **Yes, claims repeat — but a repeat is worth nothing by default.** *"we should default behaviour to **not** count repeat claims for points … explicit behaviour for duplicate scoring/rep, can rescore, but not for any 'value' other than the documentation/archiving/'look I made 10x!' cred."* |
| **Curation** | **Yes, the flag is read live**, so a Storyteller may make an existing node repeatable and nothing already recorded changes. |

The first ruling is **smaller than either option §42.2.3 offered, and it collapses work rather than
adding it.** `HexTileSubmission` already carries `resolved_by` / `resolved_at` / `resolution_reason`;
`_act_on_submission` already routes `accept` and `reject`; and a rejected row is already not a live one.
So a denial whose reason is *duplicate* frees the retry with **no new state, no new field, and no new
branch in the live check**. What phase 3 needs is a **vocabulary of reasons**, a rail that shows them,
and the Discord side — not a data model.

### 44.2 What shipped, and what needed no rule at all

`HexTileClaim.unique_together` is gone (`0037_repeatable_claims`), for the same structural reason the
submission rule moved in §43: the flag is a column on `HexTile`, and a unique index cannot read it. The
rule is asked in `hex_engine._mark_shared_tile`, the one writer of that table, and the refusal keeps its
exact words — *"You have already marked this field complete."* — so a player marking twice on a one-shot
node cannot tell that the enforcement moved.

**"A repeat is worth nothing" needed no new scoring rule, because the code already was that.**
`check_bingos` reads `{(c.tile.q, c.tile.r) for c in ...}` — a *set of coordinates*, so any number of
claims on one cell is one cell — and `_mark_shared_tile` has always passed
`record_category_progression(..., first_only=True)`, whose own comment already says retracting and
re-marking must not farm REZ. The ruling therefore **confirmed an existing law rather than adding one**,
and the only thing that had to change was the reader that counted **rows**: the cell payload in
`hex_views` counted mark rows as members, so a repeat would have read *"2 members"* on a cell one member
cleared twice. It is now keyed by `participant_id`, so two members who share a display name are still two
members.

`unclaim_tile` is left as it was and **flagged**: it deletes *all* the caller's claims on a tile, which on
a repeatable node is every attempt. Narrowing it to the latest would be a decision about scoring rather
than about the flag, and it did not belong in this pass.

**Corrected in place when D65 landed (§48).** The paragraph above is wrong in both halves and is left
standing because it is what was believed here. `unclaim_tile` **does not delete** — it retracts the latest
standing row and dates it (`retracted_at`), and *"narrowing it to the latest"* is exactly the decision D65
took, at the user's instruction. The prediction that it did not belong in this pass was right only about
*which* pass.

### 44.3 What this pass got wrong, recorded

* **§43's monotone pin was falsified by this half, and the test said so.** It asserted that a second mark
  was *refused*, which was true only while a claim was unique. With claims repeating, the second mark is
  accepted and the pin failed. **Monotonicity survives as the stronger statement** — the fog is not
  re-opened, it was never closed, because `_mark_shared_tile` opens locked neighbours and touches
  nothing else. Corrected in the pin, in the model comment that made the same claim, and in §43 above.
* **The first control run proved too much.** Two mutations went in at once — ignoring the claim flag and
  reverting the member count — and the first stopped the second mark from happening *at all*, so the REZ
  pin and the member-count pin **passed vacuously**, observing nothing. That is the same defect as a pin
  that cannot fail, one layer up: **a pin whose premise is another pin's subject is not a pin.** The REZ
  pin now asserts that the repeat landed, and the member-count pin was then controlled on its own.
  One mutation at a time is the rule, and this is the cost of learning it twice.

### 44.4 What is not built

**The three phases.** Their shape is now settled — identity match, a reported percentage, and a reason
vocabulary on approve/deny — and none of it is written, so a repeatable node still takes a second attempt
unpoliced and *"a second attempt needs a different submission"* remains a social rule. Nothing renders
repeated attempts differently yet either, and **nothing in `hex_edit_service` can set the flag**: the
ruling allows curation, and the writer is still one line away.

**Corrected in place (2026-12-13).** Nothing above is true any more and the last sentence was wrong about
the size of the job. The three phases are written (`§45`, `§46`); the flag has a writer — D66 put
`is_repeatable` in `hex_edit_service.TILE_FIELDS` — and the *"still one line away"* estimate cost a
curate action and a drawer toggle beside it, which is why §48.4 called it a slice rather than a one-liner.
`§49` is the record.

### 45. Duplication, phases 1 and 2 (D64a) — 2026-12-13

The ruling was three phases, and the first two are now code. They are **opposite kinds of answer**, and
that is the whole shape: identity **refuses**, similarity **only reports**, and the third phase is a
person. Building the first two together is what makes the difference visible, so they are one slice and
phase 3 is not.

**Phase 1 — identity, refused.** `spacemarches/services/hex_duplicate_service.py` holds
`identity_of()`, and `same_act()` asks it of the participant's own rows on the node. Both
evidence-bearing doors call it — `submit_evidence` and `submit_suggestion`, in the *same sentence*,
because a suggestion is a chart that must carry evidence (D61) and so can be a duplicated act in exactly
the same way. A third door, `submit_chart`, deliberately does not: two people charting one node the same
way is not a repeated act, it is the same judgement, which is what a rating is for.

**A bare paste has no identity, and that is the user's own rule** — recorded when D62 was first described
as a slice: what makes two evidences the same is *"`message_id` for a link, **nothing** for a paste"*.
The code says exactly that (`identity_of` returns `None` with no id and no link), one pin holds it, and
the consequence is deliberate: two identical pastes are two submissions as far as identity goes, and it is
the percentage and the Storyteller that notice them.

**Phase 2 — similarity, reported.** `similarity_percent()` is `difflib`'s ratio over normalised text
(case folded, punctuation dropped, whitespace collapsed) — standard library, deterministic, and with no
parameters to tune, because a tuned number is a policy nobody wrote down. `nearest()` scopes the
comparison to **the node**, which is the unit a Storyteller reviews. The rail's payload carries it as
`similarity` and the card draws it as a sentence; **nothing refuses on it.**

**It is computed, never stored, and the test is D59's.** `window_ends_at` is a column because it is a fact
about a *moving frontier* the second reading would give differently. The percentage reads captured text,
which is immutable by design (D31: a deleted message cannot unscore a row), so a second reading cannot
disagree with the first — and a number that can only come out the same is not worth a column. Apply that
test to the next one rather than copying this answer.

**The sibling fetch is bounded by the page's tiles, not by the board.** The rail's view reads this page's
nodes' evidence-bearing rows in one query and hands the map to every row's payload, so a row's percentage
is measured against every row a reader can see beside it — no false *"nothing like it"* for a match that
fell off the page — and a board of a thousand submissions costs nothing extra. A row answered on its own
(the single-row response after a write) reads its own siblings instead.

### 45.1 Two assumptions were falsified, both by running it

* **A refused row does not count, and I built the opposite first.** My reading was that the message is the
  message however the ruling went, so a refused row should still block a re-file. Against the suite,
  `test_a_rejected_evidence_row_may_be_submitted_again` and
  `test_a_rejected_suggestion_may_be_made_again` both failed — and they were right, for a reason my
  argument missed: **a rejection asks for the evidence again, done properly.** A Storyteller who refuses a
  bare link because the words were never archived is not saying *"never file this message"*, he is saying
  *"file it with the words"* — and that retry is the *same* message. Counting refused rows would have made
  the commonest recovery in the rail impossible. `same_act` now carries `_live_submission`'s exclusion,
  deliberately the same one: the two rules differ in **scope** (live rows of one kind, versus any unrefused
  evidence row) and agree about what a refusal means. What notices a re-filed duplicate is the percentage,
  which is what a refusal *should* leave behind — a fact a person reads rather than a wall. The pin was
  inverted in place and says so.
* **I expected a containing quote to score above a paraphrase. It does not: 52 against 55.** `difflib`
  divides by the length of the longer string, so a quote that *holds* another is charged for the extra
  words. Recorded in the pin rather than tuned away, because it is the sharpest available statement of why
  no rule may read this number — the score does not even order two cases the way a reader would.

### 45.2 A finding about where duplication can even arise

**Two members cannot both document one node.** Evidence documents your own mark, and a node carries one
mark — so cross-member duplication on a node is unreachable through `submit_evidence`. The door both
members *can* come through is the **suggestion** (D61's frontier node), and that is where phase 1's
per-participant scope does its work: the same message filed by two members is two acts, each answered with
its own row, and it is phase 2 that shows a Storyteller the pair. The pin for this was first written
through the evidence door and failed on *"Mark the field first"*, which is what turned the assumption into
a finding.

### 45.3 What is not built

* **Phase 3**, whose shape is settled and small: `HexTileSubmission` already has `resolved_by`,
  `resolved_at` and `resolution_reason`, `_act_on_submission` already routes `reason=body.get("reason")`
  into `resolve_submission`, and the card already renders `resolution.reason`. What is missing is a **reason
  vocabulary** beside the free text (Reddit-mod style: a code plus a note), the rail's picker for it, and
  the Discord side.
* **Curation cannot set `is_repeatable`** — the writer is still one line in `hex_edit_service`, and the
  ruling allows it.
* **`unclaim_tile`** still deletes *every* attempt on a repeatable node, flagged in §44.2 and still not
  narrowed, because narrowing it is a scoring decision rather than a flag decision.

### 46. Duplication, phase 3: a ruling is a type of response (D64b) — 2026-12-13

The ruling asked for a **reason vocabulary** and the user's answer was the mod-shaped list: a `select`
of preset reasons beside the existing free-text note. `HexTileSubmission.resolution_code` holds it, drawn
from a fixed five — **duplicate, not-evidence, wrong-node, insufficient, other** — and the label shown on
the card is the server's (`get_resolution_code_display()`), so a sixth reason reaches the rail without the
template knowing it exists.

**It needed no new state**, which is why it is a small slice: `resolved_by`, `resolved_at` and
`resolution_reason` were already there, `_act_on_submission` already routed `reason` into
`resolve_submission`, and the card already drew `resolution.reason`. The vocabulary validates in the
service (`_clean_code`), not at the door, so the rail today and Discord later get the same refusal for the
same typo.

**It is not a rating.** `CONTENT_BANDS` rates how good a submission is — a scale, applied by anyone, which
advises. A resolution code says what was *wrong with it*, is applied by the one person with the authority
to rule, and is final. The two must not be merged into one field however similar they look in a form.

**Blank is a real answer, and the only honest one for a pre-approval.** A board whose rule approves charts
as they arrive (D41) writes `resolved_by = None` because no person decided anything, and it writes no code
for exactly that reason — written out in `_accept_submission` rather than left to the default, so the two
read as one statement instead of two settings that happen to agree. A pin asserts both at once.

**The vocabulary travels with the answer.** The rail's response carries `resolution_codes`, and the card
builds its picker from that list. The page holds no copy — the same rule that keeps `can_resolve` on the
payload rather than re-derived in the JS, one step further out. A pin asserts the absence as well as the
presence (`test_no_code_is_spelled_out_in_the_page`), because "the page must not own this" is the kind of
rule that erodes silently.

**What remains of D62** is now one item: curation setting `is_repeatable` (one line in `hex_edit_service`)
— and `unclaim_tile`, which the user has now ruled on and which is briefed as §47.

### 47. Unclaim becomes an update, not a delete (D65) — brief, 2026-12-13

The user's ruling: *"narrow to latest claim - and to expand. I think we might need to make sure this
command does not 'delete' only 'update'. I think this kind of interaction (approval -> deny) should reverse
it. But keep the record in the history (important to rep tracking later)"*.

**What the request assumes that is not true: that this is a small change.** `unclaim_tile` is one function,
but claims are currently a *live-rows* table — every reader assumes a row that exists is a row that stands.
Making a claim retractable therefore turns `HexTileClaim` into a small state machine, and **every reader has
to be taught the difference**. There are **eleven** non-test sites, and the two that matter are not the
obvious ones:

* **`hex_engine.check_bingos` (~1665) reads claims directly.** A retracted mark would still complete an
  axial line — a bingo scored off a mark the player took back. This is the failure the change is most
  likely to ship with, because nothing about `unclaim_tile` points at it.
* **`record_category_progression` pays per claim on knockout.** Its own comment says repeat claims still
  pay there (unlike the shared mode's `first_only=True`). Retract-then-re-claim is therefore a **REZ farm**
  on knockout boards, and closing it is a scoring decision rather than a flag decision — which is exactly
  why `unclaim_tile` was flagged rather than fixed in D62's pass.

The other nine: the holder map (~1441), the drop guard (~1331), `_mark_shared_tile`'s repeat guard (~1588,
where a retracted claim must not block a re-mark or the "expand" direction is dead), `unclaim_tile` itself
(~1647), the ~1666 frontier filter, the cell payload's members (`hex_views` ~122), evidence's mark check
(`hex_submission_service` ~428), `documented_nodes` (~869), and the Discord identity merge
(`hex_service` 152–153).

**Shape proposed.** `HexTileClaim.retracted_at` — a nullable timestamp, not `is_active`, matching
`archived_at`/`resolved_at`: the record should say *when*, and "not retracted" should be expressible as
NULL. `unclaim_tile` retracts the participant's **latest** standing claim on that tile (newest `claimed_at`,
`id` as the tiebreak the rail's own page already uses) and refuses when there is none — refusing is the
honest answer, because a verb that silently does nothing is worse than one that says no. Nothing is ever
deleted, so the history a player built stays available for the rep work the user has in mind.

**Three questions the ruling did not settle**, each with the default I would take:

1. **May you document a mark you have retracted?** Default **no** — a retracted claim is not yours to
   document, and the evidence for it should go with the mark, since a document for a mark nobody holds is a
   confirmation of nothing (`submit_evidence`'s refusal, D31).
2. **On knockout, does retract-and-re-claim pay REZ again?** Default **no** — *a repeat is worth nothing*
   is already the recorded ruling (§44), and a retraction is not a way around it. That means the knockout
   pay path learns the same distinction the shared path got from `first_only=True`.
3. **Does claiming again after a retraction add a row, or revive the old one?** Default **both, by the
   flag**: revive on a one-shot node (one mark, taken back and put back — the same attempt continued) and
   add a row on a **repeatable** node (each attempt is its own record, which is the archiving cred D62's
   ruling was for). Reviving on a repeatable node would erase the history that makes repeats worth anything.

**Not in scope.** Rep itself stays held; nothing here renders attempts differently; who may unclaim is
unchanged.

### 48. Taking a mark back dates it (D65) — 2026-12-13

*"Narrow to latest claim - and to expand. I think we might need to make sure this command does not
'delete' only 'update'. I think this kind of interaction (approval -> deny) should reverse it. But keep
the record in the history (important to rep tracking later)"* — and, for the row shape: *"as I understand,
this allows us to modify the flag later for rez/ludonarrative tools? Things like 'user lost a tile due to
virus and had to recapture it.'"*

**The shape.** `HexTileClaim.retracted_at` — a nullable timestamp, not `is_active`, matching `archived_at`
and `resolved_at`: the record says *when*, and NULL already means "still standing". `unclaim_tile` retracts
the participant's **latest standing** row and refuses when there is none. Claiming again **revives** the
row on a one-shot node (the same attempt continued, so `claimed_at` is preserved and the node does not
come to read as two attempts) and **writes a new one** on a repeatable node, where each attempt is its own
record — the row shape chosen so a later flag can read how many times a node had to be taken.

**The cost of never deleting is a question every reader now has to ask**, and
`HexTileClaimQuerySet.standing()` is the single place it is answered. Eleven non-test readers were found;
the pin is a rule rather than a habit: every `HexTileClaim.objects.filter(` in non-test code must reach
`.standing()` inside its own window, **unless it carries a marker comment saying it is a history reader** —
and there are exactly two, both because of the first open question's answer.

### 48.1 What §47 got wrong about the readers

* **Knockout REZ cannot be farmed this way at all.** §47 called it one of the two readers that matter,
  because `record_category_progression` pays per claim on knockout. But **retraction does not exist on a
  contested board**: `unclaim_tile` refuses with *"Only a shared board lets you take a mark back"*, and
  `HexTileClaim` is written only by `_mark_shared_tile`. The hazard was imaginary, and the pin that proves
  it is the refusal, not a scoring change.
* **The shared path already refuses to pay twice.** `_mark_shared_tile` has passed `first_only=True` since
  it was written, and that argument's own comment says retracting and re-marking must not farm REZ — and
  there is a pin for it (`test_retract_and_remark_does_not_farm_rez`). So the second answer confirmed an
  existing law for the second time in this slice pair, and needed no code.
* **What did matter is the reader §47 listed first and got right.** `check_bingos` reads claims directly,
  and a retracted mark would have completed an axial line — a bingo scored off a mark the player took back.
  It is now filtered, and pinned as a **rule** rather than a behaviour, for a reason worth writing down:
  **a bingo, once earned, is never un-earned**, so the retraction can only ever be tested against the input
  to a *future* bingo. The behavioural half of the pair asserts what can be observed — an earned line is not
  revoked.

### 48.2 The readers that ask the other question, on purpose

The first open question's answer — *yes, a retracted mark may be documented, flagged for the Storyteller* —
created two readers that must **not** filter: evidence's mark check (`submit_evidence`, D31's *evidence
documents your own mark*) and `documented_nodes`. Both now carry a `D65 history reader` marker comment, the
static pin skips marked windows, and a second assertion fixes the count at **two** so a third cannot appear
without someone deciding it should. This is the model comment's own prediction coming true: wanting history
has to be said out loud.

And the flag exists because of that answer: the rail's row carries `mark_retracted`, true when every claim
the author has on the node has been retracted, and the card says *"The mark this documents has been taken
back."* A reviewer must not be reading evidence for a mark that quietly is not there.

### 48.3 One pre-existing pin was corrected, not the code

`test_hex_bingo.test_unmark_removes_only_your_own` asserted that after unclaiming, no claim row exists —
which is exactly what the ruling replaced. It is now `test_unmark_retracts_only_your_own`: the mark no
longer **stands** for that member, the row is still there, and nobody else's mark is touched. What the pin
was really about survived; only its premise moved.

### 48.4 What is left of D62

**One item: curation setting `is_repeatable`.** It is not the one-liner it was noted as — the writer is one
line, but the flag needs a curate action and a toggle in the drawer to be reachable, so it is a small slice
of its own. Everything else D62 briefed is built: the flag, the three duplication phases, and the
interaction that was flagged around them.

### 49. Curation sets the flag, and a flip changes nothing already recorded (D66) — 2026-12-13

The last item of D62, and the answer to the open question §42.3 left. §44.1 had already ruled the shape:
*"Curation — yes, the flag is read live, so a Storyteller may make an existing node repeatable and nothing
already recorded changes."* What was missing was a way to **do** it.

**The door was already there; the field was not.** `is_repeatable` is a property of the node in the same
way its tier and its state are — a rule about what may happen here — so it joined `TILE_FIELDS` in
`hex_edit_service` and rides the node editor's own endpoint (`api_hex_tile_update`). §48.4 had called the
missing piece *"a curate action"*, and the temptation was to read that as a new endpoint. It is not: a
second write path for a node property means a node whose repeatability has two answers depending on which
endpoint asked, and this app already has exactly one door for its node properties.

**The value must be a real boolean.** `isinstance(True, int)` is true in Python, so the obvious check —
"it is an integer" — accepts `1`, and a flag that can be written as `"yes"`, `1` or `true` will eventually
be read as a string somewhere and mean something else. The door refuses anything that is not `True` or
`False` (`"Repeatable must be true or false."`), and the pin names the int case first because that is the
one the plausible implementation gets wrong. A mutation to `isinstance(value, int)` fails exactly two
subtests — `1` and `0` — and passes the strings, which is the signature of the right rule.

**Read live, pinned in both directions.** *"Nothing already recorded changes"* is easy to satisfy by
accident and hard to *prove*, so the pins take both halves:

* a live submission standing on the node keeps its row, its state and its pk across a flip, and a standing
  mark is not retracted by one;
* the door **opens the moment the flag flips** — a node that refused a second document while it was
  one-shot takes one immediately after, with no rebuild and no re-fetch — and **closes again** when the flag
  goes back, keeping the two attempts it already has.

The second half is the one that matters: a pin that only checked "the old attempt survives" would also pass
on an implementation that had cached the flag on the submission row. So two rules are pinned as rules, the
way D63 pinned `.locked` and D65 pinned `.standing()`: the flag has **one writer** (and it is the door, and
the door's field list admits it), and it is **only ever read from a tile** — never off a submission or a
claim, which is how *"read live"* would quietly stop being true.

#### 49.1 The writer had a second reader standing next to it, and it was the payload

`_tile_payload` carries `is_repeatable` in its **base** dict, beside `clearance_required` and the band,
not behind the `if not locked:` gate. The flag is a rule about *taking* a node, not a description of what
is on it, and the fog hides the second kind of thing. The pin asserts it on a locked node read by a
non-Storyteller, so a later tidy-up that moves it inside the gate fails rather than quietly changing what
a player may know.

#### 49.2 Deliberately not built, and one thing that is merely not built yet

These are two different facts and the difference matters here, so they are kept apart.

**Deliberately not built — a player-facing chip naming the flag.** The payload carries it and the node
editor's toggle sets it, but the drawer's chip row does not name it. That is the rendering half of D62's
third ruling (*"disclosure is unchanged"*) and it was not asked for here: the node editor is a Storyteller
surface, and a chip is a product decision about telling players the board carries a rule.

**Not yet built — and D66 is what makes it matter: the second attempt is unreachable from the page.** §49.4
has the detail, and it is *not* the same item as the chip above. The flag can now be set on a live node
while every gate that would let a player take the second attempt still ignores it, so a repeatable node is
settable and inert.

**The one-say rule is not widened**, and that is a decision with a pin rather than an omission. Repeatability
is about repeating *the same act*; D61's stacking rule is per node and per person, so a chart and a
suggestion still cannot stand on a repeatable node together (`test_the_one_say_rule_is_not_widened_by_the_flag`,
written with D62). A node that carries two *different* proposals is a change to D61 and needs its own ruling.

#### 49.3 What the slice cost, and one thing read off the wrong object

`hex_views._tile_payload`, `hex_edit_service.TILE_FIELDS` + `_update_tile`, the node editor's checkbox and
`saveTile`'s body, and a corrected comment — the model's note said *"nothing in `hex_edit_service` sets it
yet"* and *"it is set when a node is made"*, and neither was true (nothing has ever written the flag at
creation; a built node is one-shot by `default=False`). Both are left standing with the correction beside
them, and §44.2 and §44.4's stale claims are corrected the same way.

**One fixture error worth recording, because it is a real trap and not a test bug.** The first run of the
live-read pin failed: a flip over HTTP writes the row, but the tile *instance* the test held was stale, and
the service reads the flag off the instance it is **handed** rather than off a fresh query. The fixture now
refreshes after the flip — which is what a real caller gets for free — but the underlying shape is worth
knowing: **the flag's readers do not re-fetch the tile.** A future caller that holds a tile across a flip
will read the old value. It is not a defect today (every caller fetches the node for its own request), and
it is recorded here rather than fixed, because changing it is a decision about the readers and not about
the writer.

**Counts, measured.** `spacemarches` **1527 → 1542 OK (expected failures=1)**; +15 pins in
`spacemarches/test_hex_curate_repeatable.py`. `makemigrations --check` clean at **0039** — the column already
existed from D62, so this slice has no migration.

**Four mutations, one at a time.** `isinstance(value, int)` → 2 subtests (`1` and `0`, the strings passing);
the field dropped from `TILE_FIELDS` → 12 pins; the payload field moved behind the fog gate → 2 (the fog pin,
and the *static writer pin*, which read a payload write as a second writer); `_live_submission` no longer
asking the flag → 2.

The second of those exposed a gap in my own pin, and that is the part worth keeping. Dropping the field from
the door left the **static** writer pin green: it asserted that a write site *existed*, not that the endpoint's
field list *admitted* the field — so a write site the door refuses is dead code the pin could not see. The pin
grew an `assertIn("is_repeatable", hex_edit_service.TILE_FIELDS)` and was re-run against the same mutation,
which then failed 13.

#### 49.4 What the browser pass found: the flag is settable and inert

The QA pass was run in the browser after the pins were green, on the dev board (`ZXEYHV`, `goals_map`,
R3). What it confirmed first is the build: the node editor renders a **Repeatable** checkbox with its
note, an unticked box saves and the server answers `Uncharted-A saved.`, the box re-reads `true` from the
payload after a reload, and flipping it back off saves again — with **nothing already recorded changed**
at either flip (one standing claim still standing, one evidence row still `accepted`, one suggestion still
`proposed`). No console errors. That is the slice working.

What it also found is that **nothing a player can click consults the flag.** Measured, not inferred: the
template reads `is_repeatable` in **exactly two places**, both on the Storyteller's side (the editor's
checkbox at 1034 and `saveTile`'s body at 1925), while **four** gates decide whether a player is offered an
attempt and not one of them asks:

| Gate (all in `simulspace_hex.html`) | What it asks today | What it should ask on a repeatable node |
|---|---|---|
| `claimVerb` (943) | `tile.claims.mine` → `"unclaim"`, else `"claim"` | already marked **and one-shot** |
| `documentFormHtml` (1577) | `isDocumented(tile)` | already documented **and one-shot** |
| `chartFormHtml` (1516, via `canChartHere`) | my own open chart is drawn as a card instead of the form | the same, unless the node repeats |
| `suggestionFormHtml` (1463, via `canSuggestHere`) | ditto, for a suggestion | ditto |

and the flag itself is drawn nowhere, so a player is not told the node carries the rule either.

So a Storyteller can set the flag, the *service* honours it (the pins above prove the second row is
accepted), and the page offers the player no way to take it. **The flag is settable and inert.**

**One of those gates carries a comment whose reason was falsified by D62.** `documentFormHtml` says:

> *"Already documented? Then there is nothing to add. **The one-live-row constraint refuses a second
> evidence row for this node**, so a form whose only possible answer is "You have already documented this
> node" is worse than no form."*

The sentence in bold was true when it was written — the rule was a partial unique index. D62 moved it to
`_live_submission` and made it conditional on the flag, so the premise is now false on a repeatable node.
The gate's *outcome* is merely conservative; its *stated reason* is stale, which is the more dangerous of
the two because it will be read as a justification.

**Flagged, not fixed.** This is the rendering half and it is a slice of its own — it is the same
frontier/rep renderer work that is still open, and it is not a defect D66 introduced. It is recorded here
because a flag that can be set with no visible effect is the kind of thing a reader should be told rather
than left to discover, and because **the comment names a constraint that no longer exists** — the sort of
stale note this project treats as a live hazard.

#### 49.5 The dev database was four migrations behind, and the note said otherwise

Not a code finding, recorded because it cost time and because the carried note was the thing that was
wrong. The canvas answered **500 `no such column: spacemarches_hextile.is_repeatable`** on the first load:
the dev database was at `0035`, not the `0039` the handoff carried. `db.sqlite3` is a runtime artifact
(gitignored, rebuilt by `manage.py migrate`), so this is a *note* being stale rather than a worktree
problem — but the 500 read like a broken build and was nothing of the sort. `migrate` applied
`0036`–`0039` and the canvas returned 200 with the board intact (37 tiles).

## 50. Brief — the web board's last reach, and the piece of it that is not a rendering job (2026-12-14, D67–D69)

Asked for as a direction: *"Lets complete the web board, and then we will push to production-readiness.
Leaving discord for later."* So this pass finishes the web surface and stops there. The promotion is a
separate, explicit step and nothing here touches `production-readiness`; Discord is deferred by the same
sentence and is not quietly pulled in.

Three answers came back before any code, and the third one changed the scope of the pass.

### 50.1 What the request assumed that was not true

* **"Four gates never ask the flag" is right, and the fact is already on the page.** D66 put
  `"is_repeatable": bool(tile.is_repeatable)` in `_tile_payload`'s **base** dict (`hex_views.py:117`), so
  the client holds it and never reads it. The server already frees the second attempt too:
  `_live_submission` returns `None` for a repeatable node (`hex_submission_service.py:367`) and all three
  doors ask it. So the visible half is four predicates in one file — not plumbing, and not a service
  change.
* **`claimVerb` is not a gate that can be opened.** It answers *"what does pressing the button do"* with
  one value, and on a shared board that value is `"unclaim"` **because** you hold a mark (`:945`). On a
  repeatable node "mark again" and "take the mark back" are the same button. That is a decision, not a
  predicate edit — and it is why this pass does not start with `saveTile`.
* **§34's "the frontier is not rendered and not read" is half stale.** *Not read* stopped being true at
  D61: `isFrontier` (`:1439`) gates the suggestion box. The frontier is **undrawn**, not unread — and
  drawing it is a real slice, because the front line is exactly where the one verb a frontier node offers
  lives.

One correction to §49's own account, for the reader who takes it at face value: the four gates were right,
the reasoning that all of it is "the same frontier/rep renderer work" was too quick. Two of the four are
rendering. The other two are a rule the client does not yet agree with the server about (§50.4).

### 50.2 The window is not a rendering job, and that was already decided

§36.4 recorded it: *"Nothing renders the window. The field has readers but no consumer: no view, no
template, no bot command."* The stronger form, measured rather than quoted: **`open_window_submissions`
has no callers anywhere outside its own tests.** §36.4 also says why — *"'Advance' is still not a verb…
there is nothing to advance into yet — D44b's buildings are not built"* — and §31.2 rules out a
consequence that could be rendered: *"Expiry does not change any submission's fate; it ends the
opportunity."*

So windowing the board is one of three things and never a paint job: leave it where §36.4 left it, ship an
advisory that says out loud nothing happens at expiry, or build `advance` and pull `D44b` in. **The user's
answer is the advisory.** Recorded as a status change, because it moves a line this project had already
drawn: the window goes from *deliberately unbuilt* to *rendered advisory only*. What stays unbuilt is the
consequence, and that is now the only part of it that is.

### 50.3 The three answers this pass is built on

| | ruling |
| --- | --- |
| **Repeat + unmark** | **One button.** The drawer's slot reads *Mark again*; taking the mark back moves to its own control rather than standing as a second button beside it. |
| **Disclosure** | **The offer is the telling.** Nothing new is shown to a player about the flag; the Storyteller's checkbox stays the only place the rule is named. |
| **The window** | **An advisory countdown**, with the line that nothing happens at expiry shipped beside it — the countdown and the disclaimer are one change or neither. |

### 50.4 What is in scope, and the gate that is not a one-liner

**D67 — the flag reaches the player.** Four predicates. The last two rows are where the scope actually is.

| gate | line | today | after |
| --- | --- | --- | --- |
| `claimVerb` | 945 | a held claim ⇒ `"unclaim"` | a repeatable node ⇒ `"claim"`, and the take-back becomes its own control |
| `documentFormHtml` | 1570 | hides once documented | `isDocumented(tile) && !tile.is_repeatable` |
| `canChartHere` | 1432 | `tile.empty` | `(tile.empty ‖ tile.is_repeatable)`, minus a live rival kind |
| `canSuggestHere` | 1452 | `tile.empty && isFrontier` | the same terms, on the same node |

**The gate that is not a one-liner.** Widening the two `tile.empty`-keyed gates is not
`‖ tile.is_repeatable`. On a repeatable node a second attempt of *the same kind* is free, but
`_refuse_rival_kind` (`:376`) deliberately does not read the flag (§49) — so a player holding an accepted
**suggestion** on a repeatable node would be offered a chart form the server refuses (`:288`), and the
mirror holds at `:585`. That is D63's bug class exactly: a form whose only outcome is a refusal, offered
by a client that could have known better. It is a defect whether or not this pass introduces it.

**Where the client's half of that comes from was got wrong on the first writing of this section, and the
correction is kept:** the first draft said the fix needs no payload field, because the rail already
carries `kind`, `state` and `by_me` per row. It does — but `loadRail()` (`:1371`, first called at
`:2162`) is a fetch, so `railItems` is `null` until it lands, and a guard read off it is best-effort
exactly while the page is slow. A guard that fails when the page is slow is the same defect one layer
down: it offers the form, and the player meets a refusal they could have been spared.

So the viewer's live kinds ride the **payload**, on `documented_nodes`'s precedent (`:283`: *"the
viewer's own marks, derived from the evidence rows rather than stored"*). One more derivation for the
viewer, computed in the same read, and the client stops approximating a server rule.

**Consequence, flagged rather than fixed quietly.** The same predicate closes one *existing* reachable
refusal: a chart proposed on an empty frontier node leaves the node empty (`is_empty` is about content, and
a proposal writes none), so the suggestion box is offered today and refused at `:585`. Once the client
knows its own live rival, that box stops appearing. It is the same defect, found by reading instead of by a
browser this time — the browser found the D63 instance, and this one has been reachable since D61.

Also corrected in passing, because a stale reason is read as a justification: `documentFormHtml`'s comment
justifies the gate with *"the one-live-row constraint refuses a second evidence row"*, a constraint D62
removed (§49.4). The gate's outcome was merely conservative; its stated reason is false.

**D68 — the window's advisory countdown.** `window_ends_at` into `_submission_payload` (`hex_views.py:932`)
and one line on the proposal's rail card (`railCardHtml`, `:1240`), which already has the slot
`formatWhen` fills (`:1253`). Three choices, each with a reason:

* **The instant only, and no second classification.** A derived `window_open` boolean would be a second
  answer to the question the line is already answering, and nothing decides on either — §31.2 again.
* **Static, not ticking.** Nothing in this app pushes (D43); a countdown that ticked would be the only
  live thing on a page whose whole model is *derived when someone looks*. The absolute local time rides in
  the parentheses `formatWhen` already produces, so a tab left open cannot make the line lie.
* **The disclaimer is part of the change.** An advisory number that reads as a lockout would be worse than
  no number, so the "nothing happens at expiry" sentence ships with it or the slice does not ship.

**D69 — the front line is drawn.** Both renderers, because the page has two and their agreement is the
invariant: the server SVG on load (`render_hex_svg`, `hex_svg.py:62`, called at `hex_views.py:1498`) and
the client's redraw (`renderBoard`, `:757`). The client already has the data — `isFrontier` reads
`boardState.frontier_nodes` (`hex_views.py:291`) — so the server needs the frontier passed in, on the
`claims` pattern, and the client needs to paint it. Nothing is leaked by either: `frontier_nodes` is
viewer-independent (Q41), and the fog boundary is drawn on the canvas already, which is the argument
`_session_payload`'s own comment makes for shipping the list in the first place.

The law's shape decides the treatment, and it is the one thing to get right: a tile is *on the line* when
one neighbour is fogged and another is not, and *in the frontier* when it is also unclaimed — so **a
claimed tile at the fog line is on the line and not in the frontier**, and the drawn line has gaps by
design. **Wrong, and measured so in D69 (§51.3):** marking a node unlocks its fogged neighbours, so a
marked node leaves the *line* and not merely the frontier, and the line is **solid in normal play**. The gap
needs a held tile put back beside the fog — a Storyteller re-locking a node next to ground somebody holds — which
is the one path that produces it and the case the clause exists for. A continuous stroke would still draw
something the law does not say; that is now the reason for a ring per cell rather than for visible gaps.

### 50.5 Out of scope, and each is a decision rather than a gap

* **rep** — held. D44.1 ruled a repeat worth nothing by default, so nothing here waits on it.
* **"Advance"** — §36.4's position stands unchanged. The advisory ships the information without the
  consequence; the consequence is still `D44b`'s.
* **The chip** — decided against at §50.3. The flag stays unnamed to players, and that is now a recorded
  choice rather than an omission.
* **Discord** — deferred by the same instruction. `window_hours` is still not passed by the bot, and the
  four gates have no bot-side shape.

### 50.6 What will pin it

* **The four gates, by the offered form and not the predicate.** A repeatable node carrying an accepted row
  of my own offers the second attempt, and the same node without the flag does not. A pin asserting
  `canChartHere` returns true would pass against a client that never drew the form.
* **The rival-kind half by the refusal it prevents**, which is the only thing that separates it from a
  cosmetic change — the class D63 opened.
* **The window line by the instant reaching the payload, and by the null case.** §36.2's bug was one null
  answering two questions, and the same null is on this path.
* **The frontier marker in both renderers**, because their agreement is the invariant and neither drawing
  is.
* **The standing static rule**, in the D63/D65/D66 pattern: one writer, one receiver. Extended to the
  client — every read of the flag is `tile.is_repeatable`, never read off a claim or a submission row.

## 51. As-built — the repeatable node, the window and the drawn line (2026-12-14, D67–D69)

§50 was the brief; this is what the three slices actually did. Two of the brief's own statements came back
false under measurement, and both are corrected in the code in place and recorded here — the second one
changes what the drawing *is*, not merely how it is described.

### 51.1 D67 — the repeatable node reaches the player (`e965477`)

§49.4's finding was that the flag was settable and inert: four gates decided whether a player was offered an
attempt and none of them asked. D67 makes them ask, and the honest part is that they were never four
renderings — two of them are a rule the client has to *agree with the server about*.

`my_open_kinds` (new, `hex_submission_service`, beside `documented_nodes`) derives what this viewer already
has standing at a node, as `[q, r, kind]` triples on the payload. Derived and not stored, for
`documented_nodes`' reason: a rejected row stops counting with nothing to clean up. It rides the **payload**,
not the rail — a correction to §50.4 made in `de38d16`. `loadRail()` is a fetch, so a guard read off
`railItems` is best-effort while the page is slow: the same defect class one layer down, where D63 lives.

The two gates that are not renderings are `_refuse_rival_kind`'s halves — a chart while a live suggestion
stands, and a suggestion while a live chart stands. Offering a form the server refuses is D63's defect class
exactly. The widening is **not** `|| tile.is_repeatable`, because the service refuses the rival kind
deliberately and does not read the flag; the client gates on its own standing kinds instead. The same
predicate also closed a refusal that was already reachable: a chart proposed on an empty frontier node leaves
the node empty, so the suggestion box had been offered-and-refused since D61.

The visible half is one label — `claimButtonHtml` says **"Mark again"** on a repeatable node, "Mark complete"
elsewhere — with the take-back as its own control rather than beside it as an equal. That is the user's "one
button" answer carried into a shape, and it is a UI decision rather than a predicate edit: on a shared board
`claimVerb` answers `"unclaim"` *because* a mark is held, and on a repeatable node "mark again" and "take it
back" are not the same act.

The disclosure decision is recorded, not left implicit: **nothing names the flag to players**, so the
enumerating pin is a live guard — a chip or badge that names it must fail the test.

### 51.2 D68 — the window's grace period is drawn (`32a33f9`)

The window was §36.4's inert mechanism: `open_window_submissions` still has no callers outside its own tests.
D68 gives it a reader without giving it a consequence. `window_ends_at` rides `_submission_payload` as an
instant and **only** an instant — no derived `is_open`, because a boolean is how a reader gets invited to
think expiry resolves something, and §31.2 rules that it does not. The pane computes a remaining *time* for
display and decides nothing on it. The notice is static rather than ticking (D43 — nothing pushes), with the
absolute local time in `formatWhen`'s parentheses so an open tab cannot make the sentence lie.

The disclaimer ships inside the same string as the number. An advisory countdown that reads as a lockout
would be worse than no countdown, so "the two are one change or neither" is enforced by a pin rather than
left as intention. `null` keeps its one meaning — *this chart opened no window* — never *expired*: §36.2's
bug was one null answering two questions, and the same null is on this path.

### 51.3 D69 — the front line is drawn (`98b55a6`), and two things were wrong

Both renderers, because the page has two and their agreement is the invariant. Neither of them owns the law:
the view hands `render_hex_svg` the same `frontier_nodes` the payload carries (`frontier_map`, on
`claim_map`'s pattern) and the client's `buildSvg` reads those same rows, so the two agree **by
construction** rather than by discipline. The three numbers the drawing depends on — colour, dash pair,
width — live in `hex_layout.py` and are mirror-pinned the way `CHECKER_DASH` already was.

**Finding 1: the law's statement of itself was wrong.** `frontier_tiles`' docstring said a tile is on the
line when "one of its neighbours is fogged and another is not" — a *mixed neighbourhood*. The code tests each
**edge** and adds both endpoints, so the centre of a fresh `goals_map` board, all six of whose neighbours are
fogged, is on the line. Nothing noticed while the frontier was only read by a gate; drawing it put a ring on
a cell the paraphrase excluded. When the prose and the code disagreed the code was right: the frontier is
*the ground nobody has reached*, and both sides of the line are that ground — on a radius-3 board the held
centre is the one tile every other tile on the line is measured from. Corrected in place in `hex_engine.py`
and marked as corrected.

**Finding 2, which changes the drawing: the claim clause does not bite on the ordinary path.** §50.4 — and
my own first cut of the D69 comments — said the drawn line "has gaps by design". Measured instead: marking a
node unlocks its fogged neighbours (the engine's own words, *"Unlocked 6 adjacent mission node(s)"*), so a
marked node stops being beside fog and leaves the **line**, not merely the frontier. On a fresh goals_map r3
board the line is the centre plus ring 1 (7 cells); marking the centre moves it out to ring 1 + ring 2 (18
cells) with the centre on neither list. **The drawn line is solid in normal play.**

The gap is reachable, and there is one path that produces it: a Storyteller re-locking a node next to ground
somebody holds (measured: 18 → 17, the held centre back on the line and now unmarked). That is what the
second clause is for, and it is pinned rather than asserted.

This is why the mark is a **ring per cell** rather than a joined stroke. The frontier is a *set*, not an
ordered walk, so a stroke would have to invent a boundary the law never computed — and every gap in it would
be a hole to explain. An unmarked cell is simply unmarked, which is what makes "solid in normal play" and
"gapped when a held tile is beside fog" cost nothing to draw differently.

The ring surrounds the **cell**, not its fog-facing edge, and that is not a style choice: which edge faces
the fog is per-viewer (a Storyteller sees through it, D42) while the frontier is not (D58 — no viewer
parameter). An edge-following line would have to be re-derived per viewer and would come out different for a
Storyteller. `test_the_view_does_not_move_the_line` is the pin that catches that, and it is controlled.

### 51.4 Counts, controls, and what is actually verified

* Suite **1856 → 1893 OK** (skipped=1, expected failures=1), `--parallel auto`, 72.2s, exit 0 — D67 +16,
  D68 +7, D69 +14.
* `makemigrations --check` clean at **0039**: none of the three slices added a column.
* Controls, one mutation at a time, each failing the intended pin and reverted: **3** for D67, **3** for D68,
  **5** for D69. Every D69 control target was confirmed to resolve and pass *before* mutating, after one of
  them was found to be named wrongly and had "failed" on an import error rather than on the pin — a
  green-looking control that measured nothing.
* Live on the ZXEYHV dev board: 18 rings == 18 `frontier_nodes` in the server's own markup, and the DOM
  after the client's boot `renderBoard(boardData)` also reads 18 == 18 — both renderers, observed agreeing.
* The D68 notice renders as *"Grace period closes in 2 days (Dec 16, 2026, 2:05 AM). Nothing happens at
  expiry — it ends the opportunity to add to this node, not what the node holds. You are free to move on."*
  on the one rail row that opened a window, with the other two rows in the same list drawing none.

### 51.5 What is left of "the last web page tasks"

Nothing from §50.4 is open: the four gates are met, the window is drawn, the line is drawn. What remains is
the list §50.5 named, and each is still a recorded decision rather than a gap — **rep** (D44.1),
**advance** (D44b), the **player-facing chip** (§50.3), **D52's partitioning**, **Q47**, and **Discord**,
where `window_hours` is still not passed by the bot and none of these four surfaces has a bot-side shape.


---

## 52. Brief — the foreign-corpus submission flow, and what "checked" is not (2026-12-14, D36 amended)

Written from the user's decisions of 2026-12-14, answering D36 (decided by the same user on
2026-12-10, and recorded as **not built** by both 24.7 and 24.8) and generalising its subject. The
trigger is a third party: `ep2e-compendium`, 15 CSVs, 1,100 rows, converted from the four books by
"Armok" with an AI assistant, offered as a **candidate** rather than trusted as a corpus.

The user's framing, which is the whole design: *"individual submits %unknown% content, and then it
gets checked, balanced, and rep-viewed. (And admins/storytellers can manually sort things around to
help curate the database.)"* The same sentence describes a bingo item suggestion, a homebrew entry, a
corpus from another genre, and this set. **One flow, several use cases** — not one flow per case.

### 52.1 What exists (verified 2026-12-14, against the code)

- **The rail's shape is already built, for one subject.** `HexTileSubmission` is `kind` x `state`,
  with `STATE_PROPOSED/ACCEPTED/REJECTED` (`models.py:2300-2336`), a `reason` TextField, a
  `window_ends_at`, and the captured-evidence fields. `HexSubmissionRating` (`models.py:2494-2520`) is
  the *inquiry* row: one per `(submission, participant)`, a `tier`, a `note`, and a docstring that
  says the thing this brief turns on — *"A rating decides nothing yet."*
- **D36 is briefed and unbuilt.** 24.3 specifies a **new table** rather than overloading
  `HexTileSubmission` ("whose FKs are a board and a node"), accepted through `validated_entry_data` +
  `persist_custom_entry` — *the CSV lane's own writers, no second content path* — with gate option
  **(b)**: any signed-in user may propose; a pack's own editor accepts into a pack they may write; a
  proposal into an official pack queues for staff.
- **The corpus has the containers and none of the lifecycle.** `DesignPack` carries `tier`
  (`crb | crb_storyteller | copt | spacemarches | custom`), `is_official`, `is_public`, `is_active`,
  `is_storyteller_only`, `owner`, `source_url`, `metadata` (`models.py:811-845`). `Ep2Entry` carries
  `entry_id` (unique, 64), `source`, `is_custom`, `is_storyteller_only` and the `system` JSONField
  (`models.py:903-927`). **There is no status, review, verified or approved field on either** -
  grep'd for, not assumed.
- **Intake already exists by construction.** `import_ep2_csv` can only write a pack that is not
  official (`can_edit_design_pack`, `design_pack_service.py:182-190`), with `--dry-run` and
  `--create-only`, and `ep2_csv_service.py:356` wraps the write in one transaction. So the permission
  wall that `ep2-content-import.md` section 1 lists as a gap is in fact the intake door.
- **Two conversion lanes already sit beside each other**: `fixtures/ep2_entries.json` (1,042 rows,
  `source="bubz-ep2e"`, generated from the Bubz43 Foundry packs) and `meshnet-pack-designs.json`
  (which holds the ego rows and every `design.uid`).

### 52.2 Decisions recorded (the user, 2026-12-14)

- **D36a — mirror the three.** `proposed | accepted | rejected` is the **whole** of the state. A
  submission is a case: open, accepted, rejected. The user's words: *"let checked and balanced be
  things that happen to the proposal — think git pull submission requirements/process. States of
  inquiry on an open case is different than the high level open/closed/pending of the case."* So
  "checked" and "balanced" are **rows against an open proposal, not states of it** — the shape
  `HexSubmissionRating` already has, and the reason its docstring reads the way it does. A proposal
  may be checked many times, by different processes, and each check may pass or fail without the case
  moving. Five states would have made every check a transition, and "checked, then re-checked"
  unrepresentable.
- **D36b — arbitration is a Storyteller's, defaulting to the books.** Where two conversions disagree,
  no rule decides it: an ST does, and the authority of record is the books. The ruling is the
  `reason` on the decision, not a new state and not a new field. This is the same `is_st` standing
  that gates ST-only content (`clearance_service.py:156`), and the same hand that rules on a chart.
- **D36c — reputation stays out of this lane, and the lane stays wired for it.** No rep is earned for
  a corpus contribution now. The requirement is that the *same* system can attach later without
  re-modelling: `meshapp-roadmap.md` section 3 S5 is rep networks, and nothing here may foreclose it.
  The concrete reading: the decision row must carry an author and a subject, so a future rep rule has
  something to score — which D36a's shape already provides.

### 52.3 What is missing precisely

1. **A submission row for a subject that is not a tile.** D36's new table, with a shape wide enough
   for a pack (this corpus) and for one entry (D36's original subject).
2. **The inquiry rows.** A check is a record: *what* checked (the reconciliation pass), *against
   what*, *what it found*, and *when*. Nothing records this today.
3. **A promotion verb.** `custom → official` has no road: `is_official` is written only by
   migrations and the canonical pack definitions (`design_pack_service.py:35,50,65,87`), and
   `can_edit_design_pack` refuses an official pack to everyone including staff (`:188`). Intake
   without promotion means content can be let in and never blessed — which is the half of the user's
   sentence ("manually sort things around to help curate the database") that has no implementation.
4. **Per-row provenance kept.** The CSV writer discards the file's own `source` column
   (`design_pack_service.py:287`), so after an import the four books are indistinguishable. For a
   CC BY-NC-SA 4.0 corpus that is a licensing defect, not untidiness.

### 52.4 What the data does not support

- **Neither lane is ground truth.** The Foundry fixture is itself a conversion (`source="bubz-ep2e"`),
  so a disagreement means *one of two conversions is wrong*. There are no PDFs on disk to arbitrate
  against, which is why D36b names a Storyteller rather than a rule.
- **Text diffing is not the check.** Normalisation noise in prose would drown the signal. The useful
  comparison is typed and per column — numbers exact (`mp_cost`, `trait_cost`, `wt/dur/dr`,
  `gear_points`, the six aptitude values), identifiers exact, names normalised, and `long_description`
  deliberately **not** compared.
- **The join key is weak.** `name + category` is the only field pair both lanes carry; `reference`
  (`<book title> p. <page>` on Armok's side) breaks ties. Every pair below that confidence is a row
  for a Storyteller, not a guess.

### 52.5 Non-goals for this pass

Reputation scoring (D36c); the Django sheet builder, which is the next slice and the point at which
the vendored embed pair is deleted; and acquiring the books for arbitration. Nothing in this pass
writes corpus rows into a **canonical** pack: nothing here promotes anything.

### 52.6 What will pin it

- A submission's state is exactly one of three, and a check row moves it **not at all** — the pin that
  makes D36a a decision rather than a habit.
- A refused proposal writes no corpus row, asserted on `Ep2Entry.objects.count()`.
- The reconciliation pass writes nothing, ever: the same pin shape `--dry-run` carries today.
- An imported row keeps its own `source`, asserted per row rather than per file.
- The ST ruling is the only thing that resolves a disagreement, asserted by a non-ST being unable to.

### 52.7 The two lanes, and where a community vote belongs (2026-12-14, the user)

The user's separation, in their own words: community review and "(rep)vote" is *"unrelated to the
'importing entire books worth' - that's more homebrew/'I'm suggesting something into the dossiers'
than 'initializing all the gear and items in the core game'."* So these are not two stages of one
flow, and the difference is not size:

- **Homebrew is a taste judgement.** One participant offers content, the community browses it,
  reviews it and votes, and rep accrues. A pack enters a game because a player chooses it; it becomes
  canonical because staff say so. This is the d20-site shape.
- **The corpus is a factual matter.** 1,100 rows transcribed from four books. There is one right
  answer per cell and no community position to take on it, so it is **arbitrated** (D36b), not voted.
  Its candidate pack is `is_public=False` and stays there until it is promoted.

The line is **taste vs fact**, not bulk vs single. A single homebrew entry is the first lane; a book's
gear list is the second. The same submission table holds both subjects, which is why D36a's three
states serve them both unchanged.

**What the first lane already has** (verified 2026-12-14): the browse surface is built.
`compendium_list` (`views.py:2390`), `design_pack_list` (`:2548`), `design_pack_detail` (`:2605`),
`design_pack_export`, and the API pair `/api/packs/` and `/api/packs/<slug>/` (`urls.py:16-49`).
`design_pack_list.html:64-65` already renders the author ("by {{ dp.owner }}"). Visibility is already
the lever: `available_design_packs` (`design_pack_service.py:140-147`) is what makes `is_public` mean
"players see it" and `owner` mean "and so does its author".

**What is missing, precisely:**

1. **Any vote or review row.** `HexSubmissionRating` (`models.py:2494`) is the only such model in the
   codebase and it is hex-scoped - its FK is a `HexTileSubmission`. Nothing votes on a pack or entry.
2. **Any user-to-pack relation.** `DesignPack.owner` is the only link between a user and a pack
   (grep'd: no M2M, no join table). So a player cannot say *this homebrew is in my game*, which is
   the act a d20-style lane is mostly *for*, and which is separable from promotion.
3. **The promotion verb** (52.3). Community pressure needs something to push on.

**The two accepts are different acts.** Conflating them makes a homebrew lane either useless (nothing
is available until staff curate) or unusable (everything is canon). *Include* is per-user and
self-service; *promote* is staff. Only the second needs D36b's arbitration - the first needs
permission and nothing else.

The rep shape already fits: D36c requires the decision row to carry an author and a subject so a
future rep rule has something to score, and a vote needs the same pair (voter, subject).

#### Q50 - ANSWERED (2026-12-14): it decides (option b)

Nothing in the codebase answers this, and it is the difference between a signal and a gate. The
precedent leans one way: `HexSubmissionRating`'s docstring is explicit that *"A rating decides
nothing yet"* (D30, Q31 open), and D36b keeps the ruling with a Storyteller. But a d20-style lane
usually means a threshold does the work, with staff handling what is left.

- **(a) It informs.** Votes are signal; a Storyteller, or the pack's own editor (D36's gate), still
  accepts. Matches the existing rating shape and D36b exactly. *Recommended.*
- **(b) It decides.** A pack or entry crossing a threshold is accepted mechanically and staff handle
  only refusals.
- **(c) It decides above a floor.** Advisory until some participation minimum, then mechanical. The
  honest middle, at the cost of two rules where (a) has one.

**Chosen: (b)**, with a standing caveat in the user's words - *"with the note to come back to this as
rep will touch it."* Rep arriving is expected to change the arithmetic (rep-weighted votes are the
d20-site and Stack Exchange shape), so the threshold is recorded as revisitable rather than settled.

**Two consequences the choice carries, and both must be settled before the code:**

1. **A floor is now a required parameter, not a declined option.** A bare ratio with no quorum
   accepts on one upvote and no downvote - so (b) cannot be built without the thing (c) offered.
   *The pin that catches it: a pack with a single upvote and no quorum does not auto-accept.*
2. **What crossing the threshold flips is unresolved.** Three candidates: `is_public` (the pack
   becomes listable), a new accepted state, or `is_official` (canonical). The third would let a
   community threshold decide what the core books are, and `is_official` is the flag
   `can_edit_design_pack` refuses on (`design_pack_service.py:188`) - so homebrew staying
   `tier=custom` and `is_official=False` while becoming *listed* is the only reading consistent with
   D36b.

**Superseded the same day (2026-12-14), on the user's own reading of the flags.** Two objections,
both about *whose* act a flag records:

- **`is_public` is a poster's condition.** It says the author chose to post. That is an authorial act,
  so a community verdict cannot own the field - and option (b)'s third candidate put a community act
  and an authorial act on one flag. The user caught it: *"is_public feels like a poster's
  condition."*
- **`is_official` is never touched by homebrew content at all** - stronger than "only by staff". The
  core books are not a community artefact, and `can_edit_design_pack` refuses on this exact flag
  (`design_pack_service.py:188`), so a homebrew pack that somehow acquired it would stop being
  editable by its own author.

**The answer is therefore: no gate, no threshold, no floor. Votes are decorative - they sort and they
display.** That *dissolves* the floor problem recorded above rather than solving it: with nothing to
cross, there is nothing to quorum. (b)'s second consequence, what crossing the threshold flips, is
withdrawn rather than answered.

**Four flags, three hands** - which is what the objection actually settled:

| Flag | Whose act | Effect |
| --- | --- | --- |
| `is_official` | nobody's, for homebrew | marks the four books; never set by homebrew |
| `is_public` | the poster's | posts the pack; `available_design_packs` lists it |
| `is_storyteller_only` | the poster's | hides it from non-ST readers |
| `is_active` | staff's | the off switch - hidden from every read path (`design_pack_service.py:140,167-175`) |

So "no restrictions yet" is not "no rules": an author still chooses to post, and staff still retain
an off switch that already exists and is already in the admin (`admin.py:230`).

**What decorative still needs, and it is not a restriction.** Removing the gate does not remove the
quorum problem; it moves it into the **ordering**. Sorted by count, a fresh good pack never surfaces
under an old popular one. Sorted by ratio, a single upvote tops the list. The standard escape is not
a rule but a choice offered to the reader - *new / top / best*, where `best` is a confidence-weighted
score, which is the same arithmetic the floor would have been, applied to display instead of
admission. That is decorative in the user's sense and still useful, and it leaves the vote table
carrying no threshold.

**Consequences for the plan.** With no gate there is no *case* for homebrew, so D36's entry rail is
deferred rather than next, and D36a's three states presently serve the corpus lane alone. That is a
recorded *not built yet*, not an oversight.

**One recommendation, and it is D36c's own rule applied to votes:** the vote row should carry (voter,
subject, value, when) and be wired to nothing. Then a gate added later is additive and needs no
backfill.

### 52.8 The include verb is in scope (2026-12-14, D70)

*Decided by the user:* the user-to-pack relation is built now, not waited for.

**What exists:** nothing joins a user to a pack. `DesignPack.owner` (`models.py:839-840`,
`related_name="design_packs"`) is the only edge between the two tables, and it means authorship, not
membership. There is no M2M and no join table (grep'd).

**What it feeds - which is why it is not a bookmark.** The sheet document already carries
`dependencyPacks` (`sheet_embed_service.py:261-264`), and name resolution for a saved sheet runs
through it: `_pack_map(document.get("packs")) or _pack_map(document.get("dependencyPacks"))`
(`:304`), which `sheet_stat_service.py:8-27` records as the reason a named skill resolves at all.
**Nothing chooses that set from a user's preferences today** - no caller supplies a dependency list
(grep'd). So a player's included packs are the missing source of the default a sheet is built with.
*Include* is what makes a homebrew skill resolve by name in your own dossier, which is the difference
between "I can read this pack" and "this pack is in my game".

**What is missing:** the join itself (a model and a migration); the permission rule (may a player
include a pack that is `is_storyteller_only`, or `is_active=False`? nothing records an answer, and in
both cases the existing read path says no for browsing); and the read that turns a player's included
packs into a sheet's default `dependencyPacks`.

**Not in this pass:** promotion (52.3's verb, and for homebrew it is what crossing Q50's threshold
flips) and rep (Q51).

#### Q51 - the participation pass: ranking rules, release phases, and who counts (opened 2026-12-14)

*Deferred, in the user's words:* rep needs "an entire chart flow pass (rules for rankings, rules for
pre/post release, rules for Testers/commenters vs lurkers)". Recorded so the three questions keep
their shape, because they are three *different* axes and two of them have been mistaken for states
of the case already:

- **Rankings** - how rep is earned, weighted and spent, and whether a vote's weight follows it. This
  is the thing D36c's author-and-subject row exists to make possible.
- **Pre/post release** - a pack's *lifecycle* (draft, in test, released). A different axis from
  D36a's case states (`proposed / accepted / rejected`): a pack can be released and still have a case
  open against it. Collapsing the two reproduces the five-state problem 52.2 records rejecting.
- **Testers, commenters, lurkers** - a participation *tier*: who may see a pre-release pack, who may
  vote, and which of those acts score. A third axis, and the one that decides whether a threshold can
  be gamed by the people it is meant to protect against.

*Decided by: the user.*

## 53. Brief - the MeshNet tag prefix reaches the name, and the API is where it gets in (2026-12-14, D71)

**D71 - a name is decoded at the boundary, and never trusted from the body.** DECIDED; the fix is
in this slice.

The user raised it as possibly related to 7.3 of `spacemarches-dossier-bucket-spec.md`, and that is
the right instinct: both are an identifier that left the system and came back without its meaning.
Their words: *"characters being generated from the meshnet existing app (pre-djangoredesign) are
being prefixed with 'i_'."*

**What the prefix is.** The MeshNet schema tags its free-text fields, and this codebase does the
encoding on the way out: `_encode_tagged_input` writes `i_` for an instance string
(`character_sync_service.py:833`), `meshnet_adapter_service._tagged_text` writes the same, and `h_`
tags html. `_unwrap_tagged_text` (`:228-246`) is the decoder, and the *reading* side applies it:
`pointBuy.name` at `:329`, and the life-path and point-buy normalizers at `:1044` and `:1294`. So
the document that goes out keeps its tags - **that is correct and stays correct**, because the
export has to be importable into MeshNet again. A name is the thing that must not keep them.

**Two places the tag survives.** Measured, not reasoned: each row is a real call to
`save_generated_character` on a scratch database, showing `character_name` and `dossier.slug`.

| what arrives | name | slug |
|---|---|---|
| `pointBuy.name = "i_Curi"` | `Curi` | `curi` |
| `pointBuy.name = {"custom": "i_Curi"}` | `i_Curi` | `i_curi` |
| API body `character_name = "i_rain-kannon"` | `i_rain-kannon` | `i_rain-kannon` |

* **The decoder's dict branch never strips the tag.** Only the string branch did (`:233-236`), so a
  TaggedString wrapping a tagged value came back verbatim. The dict branch is the shape the
  *schema* arrives in, so the omission was the wrong way round.
* **The API trusts `character_name` from the body.** `views.py:987` and `:1021` - the single and the
  batch import - hand `str(payload.get("character_name"))` to the service, and
  `save_generated_character` resolves `(character_name or "").strip() or summary.get(...)` (`:489`)
  with no decoder on the path. Row three **is** the reported symptom: `/dossier/i_rain-kannon/` is
  exactly what that row produces.

**Row three is the one the user hit.** The vendored bundle is not the source - `character_name` does
not appear in `meshnet-embed.js` at all, and its three `i_` matches are minified identifiers (`i_` as
a function name, a regex escape), not the tag. The standalone app is not in this checkout, so the
claim is bounded by what is here: something posts that body, and the body is where the prefix
survives.

**The fix, and its shape.** Two seams, not the four callers: the decoder strips the tag in every
branch it has, and the service decodes the name it is handed before it becomes a `character_name` -
which is what makes the API safe without the API having to know about the tagging. A name is a name
once it is one. Three sites carry the second change (`:489`, `:1294`, `:1762`), and the normalizer's
is the one that also stops a tagged input being re-encoded into `i_i_...` when the document has no
name of its own.

**Not in this slice, and worth saying so.** Other tagged fields can leak the same way - the defect
is "a tagged value read somewhere that does not decode" - and the name is only the one that was
seen. A sweep of the remaining tags is not this slice's job.

**The consequence for rows that already exist.** A legacy row keeps its tag in the stored column:
the live database holds sheets named `i_<something>`, which is why `test_sheet_identity.py` exists
at all - its own docstring names the tag as what made the duplicate. A row saved *since* D71 does
not. So the two are no longer equal as *strings*, and anything that compares stored names for
identity has to decode first, or it reads one character as two. There is one such caller today:
`dedupe_character_sheets`'s `_content`, whose whole job is deciding whether two rows are the same
character; it compared `character_name` raw and was fixed with this slice, which is what its
`DedupeCommandTests` turned red about. The command's *display* still prints the stored value, on
purpose - a report about stored rows should show what is stored, and the tag is part of why the row
is in the report.

**The rows themselves are not rewritten - by this slice.** Decoding at the seam fixes what the
system *says* a character is called; it does not rewrite `character_name` in rows that already
exist. *Corrected 2026-12-14: that holds for D71 as committed, but the user then asked for the
backfill and 0041 does rewrite them. The paragraph stays because its reasoning is what a backfill
has to respect - the stored column is what the dedupe command compares - and 0041 is written with
that in mind.*

**The backfill, decided 2026-12-14.** Asked whether to rewrite the rows already saved, and how far,
the user chose **names and slugs**: *"2 - names and slugs, there is not enough older user base to be
concerned with breakage."* So migration 0041 decodes `character_name` on the sheet and on the
dossier, and re-derives a renamed dossier's address from its decoded name - which is the half that
matters, because the reported symptom was an address as much as a label (`/dossier/i_rain-kannon/`).

Two rules, and the second is not the one 0040 used. **A row whose name carries no tag keeps its
address** - the backfill repairs the defect, it does not re-slug the site, so `vesper-nine` is not
disturbed. And **where two rows meet at one address, the row this migration is not decoding keeps
it and the renaming row yields**: `-2`, `-3`… in pk order among the rows that are moving. That is
the reachable case once the seam is fixed - a legacy `i_curi` and a `curi` saved since D71 both end
up named `Curi`, and the row already holding the clean address is the one that keeps it. 0040's
"lowest pk keeps the plain address" applied where *both* rows were moving, which this cannot assume.

`raw_data` is untouched, because the stored document has to stay importable into MeshNet, and a name
that decodes to nothing - the encoder's `"i_"` sentinel - is left as it is rather than blanked, and
reported. Verified against a scratch database at 0040 holding both kinds of row at once: the two
legacy `i_rain-kannon` dossiers came out `rain-kannon` and `rain-kannon-2`, the legacy `i_curi` came
out `curi-2` behind the untouched `curi`, and every address in the result is distinct. The reverse
*Decided by: the user.*

—-

## 54. Brief — Django is authoritative: a sheet is compendium plus custom fields (2026-12-14, D72)

The brief for the slice that makes Django the authority on a sheet, written before code. It arrives
with the two most useful things a brief can carry: what the request assumed that is not true, and the
three questions that change the shape of the answer.

**The premise, in the user's words:**

> I think at the core, we need to scope out: Dossiers can render eclipse phase sheets. Eclipse phase
> sheets are made up of compendium + custom fields. Those sheets also need to be populated via a
> couple methods (lifepath, pointbuy, import, hand submitted)

and why it is being written down now:

> I think we need to step away from Meshnet-focus — as I took that over from bubz when he abandoned
> the project. And it had different core assumptions (ie; I'm focusing on django authoritative)

That second quote is the load-bearing one. MeshNet is not being deleted; it is being **demoted to one
of four feeders**, and the schema it writes is being demoted from *what a sheet is* to *one of the
formats a sheet can arrive in and be handed back out in*.

### 54.1 What exists today (verified)

| what the premise needs | what is there | where |
|—-|—-|—-|
| a sheet Django owns | `GeneratedCharacter.raw_data`, a MeshNet-shaped document; the row is overwritten in place | `models.py:27` |
| the sheet's past states | `SheetRevision.document`, the whole document per accepted save, plus `changes` as JSON paths with both sides | `models.py:197` |
| the population method | `GeneratedCharacter.source_system`, values `point_buy_v2` and `life_path` | `models.py:30`-`38` |
| the compendium | `Ep2Entry`, 18 categories, `system` JSON preserved whole, `design_pack` FK | `models.py:852` |
| the render | `sheet_view` reads the document and resolves uids against `packs` carried *in that document* | `services/sheet_render_service.py:375` |
| lifepath | `LifepathTable`, `LifepathEntry`, `LifepathSession`, a service, and a wizard at `lifepath/<session_id>/` | `models.py:943,1010,1074`; `urls.py:145` |
| hand submitted | nothing | — |
| import | nothing — and see Q1, the word already means two things here | — |

So two of the four population methods are built, their results already carry a method name, and the
other two have no view, no URL and no enum value.

### 54.2 What is missing, precisely

1. **Nothing stores "these are the rows on this sheet".** A character's sheet is a document. The rows a
   reader sees are computed at render time and thrown away; the only durable thing is the blob.
2. **No link from a sheet entry to `Ep2Entry`.** `ep2-content-model.md` 2.1 already states this for the
   store — *"No reference layer. The 9 uids are dangling strings inside a JSON blob"* — and a
   character's document is the same with more uids. Nothing can answer *which entry this is*, only
   *what string it was called*.
3. **Custom fields have no home.** The build blocks are `additionalProperties: false` schemas, which is
   the tension `sheet-lifecycle-model.md` names: a schema that refuses extra keys cannot carry the
   fields a player adds.
4. **The renderer takes a blob, not rows.** `sheet_view` derives everything from the document, which is
   why a compendium entry cannot be renamed without the sheet keeping the old name.
5. **Two of the four methods have no surface.** Import and hand-submitted are the two, and they are
   also the two `source_system` does not name.

### 54.3 What the request assumes that is not true

- *"Dossiers can render EP sheets"* — they already do. `test_sheet_render.py` is 49 tests over a
  renderer that reads a document and prints a sheet, and the QA dispositions in `play-layer.md` were
  settled against it this week. **The gap is ownership, not rendering.** This slice should re-point the
  renderer's input, not write a renderer.
- *"compendium + custom fields"* — the compendium half is present as *shape*, not as *link*. A skill on
  a sheet is currently a uid string that happens to look like a compendium key.
- *"populated via a couple methods"* — the method is already a stored field carrying two of the four
  values. This is an extension of an existing idea, not a new one, and the two missing values are
  exactly the two missing surfaces.
- **"import" already means two different things here.** `ep2-content-import.md` is the *corpus* import
  (1,100 CSV rows into `Ep2Entry`); `api_characters` is a *character file* import. Q1 has to
  disambiguate before anything is scoped, because they are different lanes with different owners.
- **MeshNet still holds an authority this premise does not take away.** The block-ownership rule
  (`sheet_embed_service.stored_document`) lets whichever component *sent* a block be authoritative
  inside it. Django becoming authoritative about storage does not by itself stop the embedded builder
  overwriting `pointBuy`. Q3.

### 54.4 The shape this proposes

A sheet entry is a row: **(dossier, kind, compendium entry or custom payload, value, source method,
provenance)**. A row either *references* an `Ep2Entry` or *carries* its own payload; it never copies an
entry's name into itself. The compendium side of this is **CM1's reference form** — *"what a part
reference is, in our store"* — and that question must not be answered twice with two shapes. If CM1
lands as a typed edge table, a sheet entry points at it rather than beside it.

### 54.5 The questions that change the design

**D72-Q1 — which "import"?** (a) a character file: a Foundry or MeshNet JSON document, or a
hand-authored one; (b) the corpus: the CSV lane into `Ep2Entry`; (c) both, named apart as two methods.
The word is doing two jobs today, and only (a) is a population method for a sheet.

**D72-Q2 — is Django the storage of record, or an index over it?** (a) Rows are the record; the
document becomes a serialization the site produces on demand, to import and to export. (b) The document
stays the record and the rows are an index rebuilt from it. (a) is what "Django authoritative" means and
is the recommendation; (b) leaves MeshNet's schema in the critical path permanently, which is the thing
the premise is trying to end. **This is the load-bearing question** — Q1 and Q3 are shaped by it.

**D72-Q3 — what happens to the embedded builder's authority?** (a) The embed becomes read-only and
editing moves to a Django form; (b) the embed keeps editing but posts to a Django endpoint that writes
rows, so Django validates what arrives and the block it *"owns"* is Django's to accept or refuse;
(c) unchanged, which means two writers and no authority in practice.

### 54.6 Already decidable without an answer

- `source_system` gains `import` and `hand_submitted`, whatever Q1 says about *what* import is.
- `sheet_view`'s **output** contract is pinned by its tests, so re-pointing its input is a substitution
  behind a stable shape rather than a rewrite.
- `SheetRevision` keeps its meaning — a state, not a judgement about one — under either answer to Q2.

### 54.7 Non-goals

- Rebuilding the renderer, or the sheets-in-Discord path.
- The corpus lane's own CM questions (`ep2-content-model.md` owns those).
- The reputation lane (D44.1, still deliberately not built).

### 54.8 What will pin it

- A hand-submitted sheet that has **no document at all** renders.
- A row that references an `Ep2Entry` **follows the entry it points at**: rename the entry, and the
  sheet shows the new name. This is the pin that separates *linked* from *copied*, and the one that
  would catch a silent regression back to the blob.
- An unmatched reference is **reported, not silently blank** — the same rule Q9 already applies to
  skill names.

*Decided by: the user. Q1-Q3 answered the same day (54.9).*

### 54.9 The decisions (2026-12-14)

All three, by the user:

- **Q1 — a character file.** Import is a Foundry or MeshNet JSON document, or a hand-authored one,
  loaded onto a dossier. The corpus lane keeps its own name and its own document.
- **Q2 — rows are the record.** The reasoning, in the user's words: *"What is best long-term? I feel
  like rows are better, especially when we implement the 'timeline tracking' features."* That is the
  right frame, and it is worth saying why: a timeline, a fork and a throughline are all relationships
  *between states*, and a relationship between states is a row. A blob can hold a state but cannot be
  joined to the state before it, which is exactly why `SheetRevision.changes` has to store JSON paths
  with both sides of each change today. Rows make the diff a query instead of a stored artefact.
  The cost, stated rather than hidden: every stored document is converted once, and the read path
  gains joins where it currently reads a dict.
- **Q3 — the embed posts to Django.** The embedded builder keeps editing; it posts to a Django
  endpoint that validates what arrived and writes rows. Django rules on the block rather than the
  block ruling itself.

### 54.10 The consequence all three answers share: one converter, four callers

Q1, Q2 and Q3 all need the same thing in the same direction — **a MeshNet document turned into
rows**:

    document -> rows      the embed's post endpoint (Q3), the import method (Q1), and the
                          one-time conversion of every stored document (Q2)
    rows -> document      export, which has to stay importable (the D71 rule)

The two hand-written generators — `lifepath` and `pointbuy` — skip it and write rows directly, and
hand-submitted does too. That is the whole seam: **one converter, four callers**, with the export
direction being the only thing MeshNet must still be able to read.

### 54.11 Correction to 54.4, made the same day

54.4 said the sheet's compendium reference *is* CM1's reference form and that the question must not be
answered twice. That is over-constrained, and it made CM1 look like a blocker for the first slice when
it is not one. Two relations were being conflated:

- **A sheet row references a design.** One row, one target, one value. A nullable FK to `Ep2Entry`
  beside a custom payload, and it needs no decision at all.
- **A thing is composed of parts.** An entry referencing entries, with bounds and cycles. That is
  CM1's typed edge table, and it belongs to the store.

They meet only where a sheet **expands**: a row naming a morph that arrives with its own ware pulls in
parts, and the traversal is CM1's. Expansion is a later slice, so the first slice depends on no CM
decision.

### 54.12 The first slice

**The row model, the converter, and the equivalence pin.** No CM dependency, no embed change, no enum
change, nothing re-pointed yet.

1. `SheetEntry` — (dossier, kind, `Ep2Entry` FK nullable, custom payload, value, source method,
   provenance). A row *references* or *carries*; it never copies an entry's name into itself.
2. `document -> rows` and `rows -> document`, the two directions 54.10 needs.
3. The pins:
   - **the equivalence pin** — convert a stored document to rows and `sheet_view` produces the *same*
     output from the rows as it does from the document. This is what makes re-pointing the renderer a
     substitution rather than a rewrite, and it is the pin to write first.
   - **the link pin** — rename an `Ep2Entry`, and the sheet shows the new name. Separates *linked*
     from *copied*.
   - **the unmatched pin** — a reference that resolves to nothing is reported, not silently blank.
4. **Not in this slice:** re-pointing the renderer's input, the embed's post endpoint, the two new
   `source_system` values, the hand-submitted form. Each is its own slice; the renderer follows
   immediately because the equivalence pin is written to make it safe.

—-

## 55. As-built — the sheet becomes rows, and what the converter could not keep (2026-12-14, D72 slice 1)

Written after the code, against what it actually does. Two commits: `6fa8f50` (the model) and
`ba45198` (the converter).

**What the model settled.** `SheetEntry` is (dossier, kind, entry, reference, payload, points,
source, provenance). Three of those are the point of it: `entry` is the compendium link; `reference`
is the identity as the document stated it, kept whether or not anything resolves it, because an
unmatched reference has to stay *reportable*; and `source` is per row rather than per sheet, since a
hand-edited sheet holds lines from more than one method. The link is `SET_NULL` — `PROTECT` would
put a player's sheet in the way of reseeding the corpus, and `CASCADE` would take the line off the
sheet without a word.

**What the converter had to be told twice.** The reading is lossless and the link additive, and the
round trip is asserted as *equality with the document* rather than as render-equivalence. That pin
earned its place immediately by finding two bugs that reading did not:

1. Stripping the remainder removed *every* line collection from all three places a line can sit. A
   `morphs` in the life-path half — which the converter never reads, because the point-buy half
   answers first — would have vanished from the document on the way back. Harmless on this week's
   sheets, and not harmless on a sheet that has one.
2. `_chain` called the first half `pointBuy`. The renderer reads a *bare* document as a point-buy
   half made of the document itself, so a bare document keeps its collections at the root, and
   nothing was stripped at all.

Both are one mistake in two places: assuming the document's shape instead of taking it from the one
reader that already knows it.

**Q19, answered.** The compendium names a design, and the designs the server ships are the fallback.
The user's reason: *"as we know the bubz system is out of date/missing data entries. And as
discussed, we need to add more data to the system."* That makes the link the thing a sheet displays,
which is what slice 2 spends. Resolution is exact or nothing in the meantime: a uid reads
`type:pack:key` while `Ep2Entry.entry_id` is usually the bare key and sometimes `pack:key`, so both
are tried and both have to be unambiguous — two answers leave the row unlinked and reported, which
is the rule `sheet_render_service` removed a fallback over.

**What the pin does not cover.** The exact round trip leans on the `remainder`, so it proves the
*rows* carry every line and does not prove the rows carry the whole document. `packs`, `type` and the
`lifePath` audit trail are held aside rather than modelled. That is honest while the document is
still in `raw_data`, and it becomes a gap the moment anything deletes it: **nothing may delete
`raw_data` before the remainder is modelled.**

**Deliberately not built:** the renderer's input change, the embed's post endpoint, the two missing
`source_system` values, the hand-submitted form, and inline admin for the rows.

**Next, and what it needs:** re-point `sheet_view` from the document to the rows. Its output contract
is already pinned by 49 tests, so this is a substitution behind a stable shape — and the round-trip
pin is what makes it safe, because a re-point that renders differently is then a failing test rather
than a report from a player.

*Decided by: the user.*

## 56. D72 slice 2a as built — the sheet-level record (`fb34fc5`, 2026-12-14)

**What the slice is.** One record per sheet, holding the three things a row has no place for: the
source document's `remainder` (`packs`, `type`, the `lifePath` audit trail), which of D72's four
methods produced the sheet, and the revision marker. Slice 1 built the rows; this is the record they
hang off, and `sheet_entry_service.write_sheet` / `document_of` are the way in and the way out.

**The correction the slice began with.** Slice 1 put the rows on the dossier. That was wrong, and
nothing was deployed to be wrong about: a sheet has always belonged to a **character**. `raw_data`
is the document these rows replace, and `SheetRevision` versions that same document. A dossier is the
bucket above it, and it may hold more than one character — the embed resolves
`dossier/<slug>/sheet/<sheet_pk>/` as a **character** pk ("Embedded sheet for a sheet that belongs to
this dossier"), and the review publishes a dossier's *sheets*, plural. Rows on the dossier would pool
two characters' lines into one bucket. `test_protection.py` had been calling a `GeneratedCharacter`
`self.sheet` all along.

Migration 0043 is **hand-written**, for the two reasons the autodetector made plain: it reads
`dossier` -> `sheet` as a rename (it is not one), and it cannot add a non-nullable column without a
default — and no default would mean anything, because `SheetEntry` has never held a row on either
machine. The old column is removed rather than carried over. `makemigrations --check` is clean
against the hand-written file, which is the proof that it matches the model.

**The pin is the round trip through the database.** `document -> write_sheet -> document_of` equals
the document, for the rich fixture and for a bare one. In memory the converter round-trips by
construction; what had to be true as well is that a *stored* sheet holds enough to rebuild the
document it came from, or re-pointing the renderer at rows would be a rewrite with no way to tell it
apart from a loss.

**What that pin found is a trap, and it is not in the converter.** Writing a sheet primes Django's
reverse-relation cache on the character (`_state.fields_cache["sheet"]`), and `update_or_create`'s
*update* path sets only the defaults — never `character` itself — so the cache is never refreshed.
Measured after a second write had replaced the row: the cached object still held the **first**
write's `remainder`, so `character.sheet` presented a sheet that was no longer the character's.
`sheet_of()` queries rather than trusting the accessor, and the writer pops the cache it primed. The
embed's post endpoint (2d) writes and then renders, which is exactly the sequence that would have hit
this.

**Still standing from §55:** nothing may delete `raw_data` before the remainder is modelled. The
remainder is *kept* here rather than modelled, which is what makes the round trip exact — and is why
`packs`, `type` and the `lifePath` trail survive.

**The open question this slice settles by choosing, and it should be confirmed.** The tracked entity
is the **dossier** (`spacemarches-dossier-bucket-spec.md` §7, BD1: *"A dossier is the tracked entity
and a character is one kind of it"*), and §7.1 records that the "over time" half — anchors, forks,
throughlines — is already dossier-keyed. So a sheet could hang off the dossier rather than off the
character. Against that, the user's own model of snapshots is actor-keyed: *"each sheet is an 'actor'
of the larger bucket"* (`sheet-lifecycle-model.md:250`), which is also what the code says. This slice
takes the actor, because the actor is what holds the document. The cost of reading it the other way
is now **one FK**: the rows hang off `Sheet`, so re-pointing `Sheet` is a migration on one table and
no row moves. That is the reason `Sheet` is a record of its own rather than fields on the character.
**Open:** can a dossier whose `kind` is not a character — a location, a polity — have a sheet?
`GeneratedCharacter` is the only thing a `Sheet` can hang off today, so today the answer is no.
***Wrong in place, answered the same day (§58): the user chose the other reading. `Sheet` belongs to
the dossier, and the character is the actor wearing it. Everything above about the rows hanging off
`Sheet` stands, and so does the sentence about the cost — it was one FK, and 0044 is that FK.***

**Deliberately not built:** the renderer's input change (2b), the embed's post endpoint (2d), export
(2c), the two missing `source_system` values, the hand-submitted form, import, inline admin for the
rows, and modelling the remainder.

**Next: 2c, export — `rows -> document` out of the database**, which is what lets the embed keep
serving MeshNet a document while the rows are the record. It has to stay importable (D71).

*Decided by the user:* D72, its four sources, rows-as-the-record, the compendium answering. *Decided
here:* the rows hang off `Sheet` — re-keyed to the dossier the same day, §58.

*Decided by: the user.*

## 58. D72 slice 2a re-keyed — the dossier owns the sheet (`f1112b5`, 2026-12-14)

**The four answers this slice was given.** *The anchor:* re-key to the dossier now, built here.
*`raw_data` on save:* freeze it as the insurance copy — slice 2d writes rows and leaves `raw_data`
exactly as it was when the sheet was converted, which is what §55 keeps it for. *Revisions:* keep
storing the document on every accepted save, so nothing about history changes under the cutover. *The
lane after 2d:* the corpus measurement first, plus reviewing the pending EP import files to see whether
that import covers the designs a sheet can name.

**The decision.** Asked the question §56 flagged, the user answered the other reading. So `Sheet`
belongs to the **dossier** — the tracked entity (BD1) — and the character becomes the actor *wearing*
it: `Sheet.character` is nullable (`SET_NULL`), because a location's or a polity's sheet has no actor
to name and removing the actor should not remove the sheet; `Sheet.dossier` is the owner (`CASCADE`),
because deleting the tracked entity is what should take its sheets and their rows.

**Why this was cheap, and why it was worth doing before 2d.** The rows hang off `Sheet`, so nothing
moved — 0044 is one added FK, one altered nullability and one ordering, on a table created two
migrations earlier in the same unpushed batch. Doing it *before* the embed's POST writes rows (2d)
means the write path is built once against the anchor that will still be there later. It also settles
what a non-character sheet *is*: `Sheet.character` null on a dossier that is a location — the case the
actor-keyed model could not express at all.

**A dossier may hold several sheets**, which is the snapshot model in the user's own words: *"the
'hub' of a character needs to hold many different timeline 'snapshots' … each sheet is an 'actor' of
the larger bucket"*. One per actor still holds — `character` is a one-to-one when it is set — so a
second sheet for the same actor is a mistake rather than a snapshot.

**The migration is three steps, and it earned that on its first run.** `dossier` cannot be added
`NOT NULL` in one go: the autodetector cannot infer it (no default would mean anything), and on a
database that already holds sheets the column arrives null and the constraint refuses the rebuild —
which is what happened here, on the dev database's two probe sheets from this session's own
measurements. So the column is added nullable, `adopt_the_owners` gives each standing sheet the owner
it always had (read through its character), and the constraint lands once every row has one. A sheet
whose character has no hub has no owner and no way to be given one, and is removed. On the server
there is nothing to adopt, because `spacemarches_sheet` is created by 0043 in the same unpushed batch
— but a developer's database is not the server's, and under MariaDB a failed migration does not roll
back.

**What the write path refuses.** `write_sheet` derives the owner from the character's hub and raises
rather than writing an unowned, unreachable sheet. A sheet with *no* actor — a location's — has no
writer yet: that is a new argument on the function rather than a new table, and it is flagged here
rather than guessed at.

**Pins** (`test_sheet_entries.py`, 25 tests in the file): the dossier's removal takes the sheets and
their rows; the character's removal leaves the sheet standing, unnamed; a sheet can have no actor at
all; a dossier may hold several; a second sheet for the same actor is an integrity error; a hubless
character is refused.

**Deliberately not built:** a writer for a sheet that has no actor; everything named in §57 and §56.

**Next: 2d — the embed's POST becomes a row write**, with the anchor now settled. The merge base
becomes the sheet's live document rather than `raw_data`, `raw_data` is left frozen, and
`SheetRevision` keeps storing the document per accepted save. `save_sheet_document`'s authorization,
size cap, validation, `summary` and name derivation all stay exactly as they are.

*Decided by the user:* the dossier owns the sheet; `raw_data` is frozen as the insurance copy;
revisions keep their documents. *Decided here:* the three-step migration, and that a hubless character
is refused rather than given an owner.

*Decided by: the user.*

## 57. D72 slice 2c as built — the export (`2047875`, 2026-12-14)

**What the slice is.** The read half of the cutover: the document the embedded component is handed is
now produced from the rows. `sheet_entry_service.stored_document_of(character)` rebuilds the stored
document from a sheet's rows, and answers `None` when the character has no sheet at all — deliberately
not the same as an empty document, because the embed tells the two apart. The payload resolves the
record *once* (`sheet_embed_service.sheet_source_document`) and takes both spellings it hands the
component from that one read: `raw_data` as the stored shape, `document` as the envelope around it.
One read, so a write cannot land between the two spellings and leave the component hydrating from one
while saving into the other.

**What the cutover means in practice.** A sheet written since slice 2a reads from its rows; a sheet
nobody has touched still reads from `raw_data`. Nothing is backfilled and nothing is deleted, so every
unconverted sheet keeps being served exactly as before — §54.12's policy, now with both halves built.

**The pins are about sameness rather than shape** (`test_sheet_export.py`, 7 tests). The load-bearing
one: a document's `sheet_document` output *before* conversion equals its output *after* conversion,
for a document holding every collection the contract names. A conversion that lost the dependency
packs, dropped a block the component never renders, or forgot a collection it found empty would still
export a document that mounts — it would just be a different sheet. Three consequences worth naming:

* **A collection the record held empty survives the round trip.** The fixture holds eight empty
  collections (`gear`, `morphs`, `egoTraits`, … — a part-built sheet's shape) and the export still
  names every one. That is not a formality: the declaration requires all nine collection keys as maps
  and the component wraps each in a `MappedCollection` at construction, so an absent one throws and
  the whole mount is lost (`contract_support.hydratable_violations`).
* **The export stays importable (D71).** Reading the exported document back into rows gives the same
  rows and the same document again: the export is not a lossy rendering of the record, it *is* the
  record.
* **`createdAt` stays invented rather than stored.** The read makes it from the character and the
  fixture omits it, so a conversion that copied one into the remainder would surface as a difference
  instead of passing quietly.

**A stand-in had to be answered, not edited.** `test_sheet_document_schema.py` reads the document
helpers through a `SimpleNamespace` "character-shaped object" with no primary key. `sheet_of()` now
returns `None` for an object with no pk rather than reaching for a key it does not have — which is the
honest answer for an unsaved character too: it has no stored sheet, so the caller falls back to
`raw_data`. The stand-in's own docstring says what the helpers read, and was corrected in step.

**Deliberately not built:** 2d (the embed's POST becomes a row write), 2b (the renderer prefers rows),
the two missing `source_system` values, the hand-submitted form, import, inline admin for the rows,
and modelling the remainder.

**Next: 2d — the embed's POST becomes a row write.** `save_sheet_document` keeps its authorization and
its revision, and `stored_document` keeps its merges; what changes is what the merged document is
*stored as*. This is where read and write have to agree about `null`, because `stored_document` treats
an explicit `null` as "this block changed" and silence as "leave it" — and a row write has to keep
that meaning, or a save that never meant to touch the life path will delete it.

*Decided by the user:* D72 and its cutover policy. *Decided here:* one read of the record feeds both
spellings, and an object with no primary key has no sheet.

*Decided by: the user.*

## 59. D72 slice 2d as built — the record is the record, on both sides (`c026c0d`, `d4574a9`, 2026-12-14)

Slice 2d is the cutover at the seam: every reader and every writer of a sheet document now goes through
the live record, which is the rows once a sheet has been written and `raw_data` while one has not. It
landed in two commits, and the order is the argument.

**Readers first (`c026c0d`).** Routing a reader changes nothing for a sheet nobody has written —
`live_document_of` hands back `raw_data` when there are no rows — so the readers could land while the
writers still wrote where they always had. The other order would have opened a window in which a save
had gone to the rows and a reader was still answering from the frozen copy: a sheet that looks healthy
and is stale, which is the failure mode this project keeps having to catch by hand.
`sheet_entry_service.live_document_of` is that one resolver. `sheet_stat_service.raw_document` asks it
for a character and stays a pass-through for a document in hand, which is what the renderer, the stat
readers and the console already read, so one edit covered three surfaces; `roll_service.current_revision`
and `character_export`'s JSON download read it too; and `sheet_embed_service.sheet_source_document`
collapsed into it rather than becoming a second resolver.

**Then the writers (`d4574a9`).** The audit named two writers and was wrong in both directions.
`api_sync` is not one — it syncs MeshNet's *agent* save through `sync_agent_save`, a different record
entirely. `condition_service` is: `set_condition` wrote the durable state block straight into the
document, so a condition set on a converted sheet would have gone into the frozen copy, where every
reader that resolves the record would have missed it — a condition the sheet cannot read back. The
writers are three: `sheet_embed_service.save_sheet_document`, `condition_service.set_condition`, and
`views.api_characters`, which can name a record by pk and so can land on a converted sheet. One writer
was left alone on purpose: the roster's JSON upload creates a *draft* (no `character_pk`), and a draft
the cutover never touches is absorbed by the first write that has a hub — that is the import lane's
business, not this slice's.

Three things had to move with the writers.

*Validation without storing.* `save_generated_character` both validated and persisted. It gains
`store_document: bool = True`; with it false, an update saves every field the pipeline owns and *not*
`raw_data`, leaving the normalized document on the instance in memory, where the caller reads it for
the rows. A record that does not exist yet is still created with its document: a sheet nobody has
written lives in `raw_data`, and the first row-write converts it. The caller must not save that
instance as a whole afterwards — the docstring says so, because the instance holds a document the row
deliberately does not.

*The merge base stopped being the copy.* `stored_document` merged the incoming blocks over
`stored_raw`. Once rows exist that resurrects every block the rows had dropped — the frozen copy is
precisely where a dropped block still sits — so it merges over the live record. The diff
`record_sheet_revision` records is the live document before against the merged document after, which
is the shape the user chose to keep.

*The restored blocks moved into the rows.* The shared point-buy normalizer drops an envelope-level
`lifePath`, because MeshNet's own schema refuses it and an exported file has to be importable there.
The old path put it back with a second `raw_data` write; the same guarantee now lives in the rows, so
what a reader rebuilds carries the life path the normalizer would not store.

**A character with no hub.** `write_sheet` refuses one rather than conjuring an owner (BD7), because
the row would be unowned and unreachable. So `sheet_entry_service.store_document` puts a document where
the sheet's own rules allow: the rows when the character has a hub to own them, `raw_data` when it does
not. That is what keeps the cutover lossless, and it is why a condition can still be set on a
dossier-less character — which two existing tests do on purpose. Two small helpers came out of needing
one value in several places: `source_for(character)` maps a character's `source_system` onto one of
D72's four methods (two of the four, since `source_system` has only ever carried two values; import and
a hand-submitted sheet will have to say which they are), and `marker_of(document)` reads the revision
marker — spelled twice while the cutover lasts, inside the document where a roll reads it and on
`Sheet.revision` where the timeline will. Both are written from one read; the slice that makes the
timeline read rows collapses them.

**The frozen copy, exactly.** A save through any of the three writers leaves `raw_data` as it was when
the sheet was first written, which is the insurance §55 asks for. A character saved for the *first*
time gets both spellings, and that is not a contradiction: at that moment the rows and the copy are the
same document, so the copy has nothing to insure yet.

**Pins.** Six are new. `test_sheet_save.SheetRowWriteTests` holds five: a save writes rows and leaves
the copy it froze; a block the normalizer drops survives in the rows; a block the sheet has *dropped*
is not restored from the frozen copy (the hazard the merge-base change exists to avoid); the revision
keeps the document the sheet was given, both spellings of the marker agreeing; and a document waits in
`raw_data` until there is a hub to own it, and is then absorbed. `test_sheet_condition.ConditionRowWriteTests` holds the sixth: the state is written as rows, in the block every reader
rebuilds the document from, and the copy stays frozen. `test_generated_characters` gains an upsert
through the characters API doing the same. Twenty-two existing assertions across five files read the
record through `raw_data` after a save and now read it through `live_document_of`; the three worth
naming are the builder's save keeping a lifepath character's history, the pack map surviving a save
that omits packs, and the state a save left behind being the state the sheet holds.

**Verified:** full suite 1958 tests OK (skipped=1, expected failures=1); `makemigrations --check`
clean; `test_sheet_save` 31 → 36, `test_generated_characters` 10 → 11.

**Deliberately not built:** the per-line `source` merge — a re-save marks every line with the sheet's
own source, so a lifepath line edited in the builder reads as point-buy until a writer that holds only
part of a sheet exists; 2b, which on this reading is the renderer's *input* rather than its output
(the renderer already renders the live record, so what remains is building its model from rows); the
two missing `source_system` values; the hand-submitted form; import; inline admin for the rows; and
modelling the remainder.

*Decided by the user:* rows are the record, `raw_data` freezes as insurance, and the revision keeps the
merged document. *Decided here:* readers before writers, one resolver rather than one per module, the
merge base is the live record, and a hubless character's document waits where it was.

## 60. Brief — the rows pass: a check that answers a question, and the rows in the admin (2026-12-14, D73)

Two small things were left standing after D72 slice 2d, and both are about being able to *look* at a
sheet's rows without a shell: a command that reports what they are, and admin inlines so a person can
read a sheet's lines.

**What the request assumes that is not true.** "Check the rows" sounds like "compare the rows to the
document", and that check is wrong on *every converted sheet by design*: D72 froze `raw_data` when the
sheet was first written, so from the second save onwards the two are supposed to differ — the
difference **is** the insurance copy doing its job. A comparison would report drift everywhere and
teach whoever ran it to ignore it, which is worse than no check. What can be checked are questions
D72 gives a true-or-false answer to:

1. **The round trip holds.** `rows → document → rows` is stable, comparing the row fields the document
   carries (`kind`, `reference`, `payload`, `points`, `source`, `provenance` — not `entry`, which is a
   link the writer derives). **Corrected when built (§61):** `source` does *not* belong in that list.
   `document_to_rows` stamps one `source` on every row it makes, so comparing it reports a fault for a
   sheet whose lines arrived by two routes; the check compares the other five. This is the converter's
   canary: when a later slice writes something the rebuild cannot read back, this is what says so first.
2. **The marker agrees with itself.** `Sheet.revision` and the document's own `revision` are written
   from one value (slice 2d) and read by different things — a roll reads the document's, the timeline
   will read the column's. A disagreement means a writer wrote one of them.
3. **The owner holds.** A sheet with an actor has `sheet.dossier_id == character.dossier_id` (BD7).
   A character that moved to another hub leaves a sheet behind that no reader of that hub can reach.

And three counts that are not faults, because they are how a sheet is meant to be able to look:
references that resolve to no entry (Q9's notes — the number the corpus lane exists to move), rows per
`source` (how much of a sheet came from a life path and how much from the builder), and rows with no
reference at all (D72's custom fields).

**It reports and does not repair.** A fault here is a decision — repairing means choosing which side is
right — and a command that quietly rewrote rows would be the wrong first move on live data. The exit
code is non-zero for the three faults only, so it can gate a promotion; the counts print either way.

**The admin.** Neither `Sheet` nor `SheetEntry` is registered today. The inline's point is inspection,
and inspection has a consequence worth stating on the page rather than leaving to be discovered:
**rows are the record**, so editing one in admin edits the sheet, and `raw_data` — the insurance copy —
does not follow. That is D72 working as decided, and the inline says so in its own help text.

**Pins.**

* A converted sheet reports **no faults**. This is the pin that would catch the wrong check coming
  back: comparing rows to the frozen document fails it, on a sheet that is perfectly healthy.
* A sheet whose rows and marker disagree **is** a fault, and the exit code says so.
* A sheet whose character has moved to another hub **is** a fault.
* The unmatched-reference count is what the resolver says, pinned with one reference that matches and
  one that does not — the check asks the same question the converter does rather than counting blanks.
* The command writes nothing: every table's row count is where it started.
* Admin: `Sheet` is registered with its entries inline, and the inline's queryset is the rows of the
  sheet on the page.

*Decided by the user:* the two things to build. *Decided here:* three faults and three counts, no
repair, an exit code that gates rather than shouts, and the inline stating that the rows are the record.

## 61. D73 as built — a check that reports what has an answer, and the rows in the admin (`f80b4c2`, `70987a2`, 2026-12-14)

§60 wrote the brief; this is what the two pieces are. Both are about being able to look at a sheet's
rows: `manage.py check_sheet_rows` for what they are, and admin inlines for reading one without a shell.

**The check: three faults, three counts, one exit code.** The faults are the three questions D72 gives a
true-or-false answer to.

| | fault | what it means |
|---|---|---|
| 1 | `rows → document → rows` is not stable | the converter stopped being lossless — the canary for a later slice writing something the rebuild cannot read back |
| 2 | `Sheet.revision` is not the document's `revision` | the marker is written from one value and read as two (a roll reads the document's; the timeline will read the column's), so a disagreement means a writer wrote one of them |
| 3 | `sheet.dossier_id` is not `character.dossier_id` | a character moved hub and left behind a sheet no reader of its new hub can reach (BD7) |

The counts are the three ways a sheet is *meant* to be able to look: references that resolve to nothing
(Q9's notes — the number the corpus lane exists to move, which §10 measured against the designs), rows per
`source`, and rows with no reference at all (D72's custom fields). Two more are counted because they would
otherwise be invisible: a converted sheet whose character has no `raw_data` left, and a sheet with no actor
at all. Nothing is written; only a fault exits non-zero, so it gates a promotion rather than shouting at
one.

**Two corrections to §60**, recorded there in place rather than edited away. `source` came off the
comparison list: `document_to_rows` stamps one value on every row it makes, so a sheet whose lines arrived
by two routes would report a fault that is not one, and the check compares `kind`, `reference`, `payload`,
`points` and `provenance` instead. **Superseded by §64, and wrong in place here:** the comparison became a
comparison of *documents* (`rows_to_document(document_to_rows(rebuilt))` against `rebuilt`), because
comparing row lists reported a fault for a change that appended one line -- a document returns a line
inside its own collection whatever order the rows were written in. That retires the `source` exclusion
this paragraph is about, since a document has no `source` in it. And the insurance copy is not the sheet's — it is the *character's*
`raw_data`, the document the rows replace, which the first run found the hard way: `sheet.raw_data` raised
`AttributeError`. A sheet with no actor has no copy by construction rather than by loss, so the two are
counted apart.

**The admin.** Neither table was registered. `Sheet` is now, with its lines inline (`LifepathTable` and
`LifepathEntry` are the same shape) and a `lines` count in the list; `SheetEntry` is registered on its own
for searching by reference. The inline's docstring states the consequence, which is the one a person would
otherwise discover: rows are the record, so an edit here edits the sheet, and `remainder` (the blocks the
rows do not carry) and `raw_data` (the insurance copy) do not follow.

**Pins: seven**, in `test_sheet_rows_check.py`. The one worth naming asserts that a **healthy sheet reports
no faults**, *and* that its rows and its frozen copy differ. It is the pin that catches the wrong check
coming back, because the wrong check — comparing rows to `raw_data` — fails on a sheet doing exactly what
D72 decided. The others hold the marker fault, the owner fault, the unresolved reference being counted and
named, the no-such-sheet refusal, that nothing is written, and that the admin carries the inline.

**Verified:** full suite 1971 tests OK (skipped=1, expected failures=1); `test_sheet_rows_check` 7 tests OK;
`manage.py check` 0 issues; a live run against the dev database reports `SHEETS CHECKED: 0 sheet(s)` and
exits 0.

**Deliberately not built:** repair — a fault is a decision, and choosing which side is right is a later
one; and **the promotion verb**, which §52.3 names for a *pack* (`custom → official`, where `is_official`
is written only by migrations and the canonical pack definitions, and `can_edit_design_pack` refuses an
official pack to everyone including staff) and which on D72's reading could also mean a sheet's custom line
gaining an entry, since the check now counts exactly those lines. The two are different subjects and want
different verbs, so this waits for the user rather than picking.

*Decided by the user:* the two things to build. *Decided here:* three faults, three counts, no repair, an
exit code that gates, and the inline stating that the rows are the record.

## 62. D72 slice 2b re-scoped — the renderer keeps its document, and the pin at last (`26c49a9`, 2026-12-14)

§54.12 item 4 named slice 2b as "re-pointing the renderer's input", §56 and §57 called it "the renderer
prefers rows", and §59 left it as "the renderer's *input* rather than its output". Opening it in order to
build it showed that the slice's premise is wrong, and that what is actually missing is the pin §54.12
item 3 told us to write *first* and which nothing had written.

**Why the renderer keeps its document.** `sheet_render_service`'s own docstring says it takes a document,
not a character, and gives the reason: "a revision's stored state renders from itself". The two call sites
are the proof of it.

| path | what it renders | where |
|---|---|---|
| the live sheet page | `component_document(live_document_of(character))` — **the rows** | `views.py:1913` |
| a past revision's page | `recorded.document` — the snapshot taken when that revision was written | `views.py:2014` |

The user's own decision is that a revision keeps the merged document, so a row set is not a format a past
revision can be rendered from. A renderer that built its model from rows would therefore have to give up
the revision page or keep a document path anyway — and what it would remove is one `rows_to_document` per
live read, which is the adapter rather than an indirection worth paying a page for.

**So D72's read side is closed.** The rows are the record; the live page renders what the rows say, because
the document it is handed *is* the rebuilt rows; and a revision renders its own snapshot because the user
decided it keeps one. Slice 2b's code is **deliberately not built** — not "not yet", decided against, on
the reasoning above.

**What was missing is the pin**, and it exists now (`spacemarches/test_sheet_render_equivalence.py`, 3
tests). Over eight document shapes — a rich point-buy export, a document that is nothing but lines, a
lifepath document with its point-buy half, nothing at all, a bare point-buy half, one carrying a `revision`
marker, a line nothing can read, and a half that is not a mapping — `sheet_view` cannot tell
`rows_to_document(document_to_rows(document))` from the document. That is a stronger claim than the
converter's own losslessness pins, because it also holds the *renderer's* reading of the rebuilt shape: the
wrapper keys, the fallback chains, which key family names a design, and the order the rows come back in.
Two companions hold the adjacent principles: what a reader sees does not depend on which of the four methods
handed the document over (`source` is a box fact, D72), and a rebuild keeps the `revision` key, because the
revision page reads the marker off the snapshot.

**The pin was checked as a canary rather than trusted when it passed.** It passed on the first run, which is
what a pin written after the fact always does; so the converter was broken on purpose — the last line of
every document dropped in `document_to_rows` — and five sub-tests failed, naming the documents they are. The
mutation was reverted and `git diff` on the converter is empty. Worth noting which of the three did *not*
fail: the source-independence pin, correctly, since both sides of it lose the same line.

**Verified:** full suite 1974 tests OK (skipped=1, expected failures=1); `test_sheet_render_equivalence` 3
tests OK in 9 ms on its own.

**Next:** the hand-submitted feeder — the sheet builder, and the first writer that holds only *part* of a
sheet, which is what the recorded per-line `source` merge has been waiting for. It wants its own brief
(D74). The promotion verb's subject (§61) is still the user's to settle, and it is the import lane's
question rather than the hand-submitted lane's, which is why D74 can be written without it.

*Decided by the user:* nothing here. *Decided here:* 2b's code is decided against, and the pin is written.

## 63. Brief — the hand-submitted feeder: a line a person adds is a row (2026-12-14, D74)

The roadmap's phrase for this is "the sheet builder". That phrase is not usable in this codebase (§63.3),
so this brief names it what it is: **the hand-submitted feeder**, the fourth of D72's four population
methods and the only one where a person, rather than a generator or an import, decides what is on the sheet.

### 63.1 What exists today (verified)

* **The source exists and nothing writes it.** `SheetEntry.SOURCE_HAND_SUBMITTED` is declared
  (`models.py:317`, the choice at `:322`) and appears nowhere outside `models.py`, migrations and tests. Two
  of the four methods have writers (`pointbuy`, `lifepath`); `hand_submitted` and `import` have none, and
  `import` belongs to the corpus lane (`docs/ep2-content-import.md` §10).
* **The sheet's page is server-rendered and already shows the live record.** `dossier_sheet_embed`
  (`urls.py:95`) → `_render_sheet_embed` (`views.py:1886`) → `dossier_sheet_embed.html`, which carries the
  component's payload *and* a fallback drawn by `render_sheet(document)` over the fragments in
  `templates/spacemarches/sheet/` (`views.py:1913`). Slice 2d re-pointed that document at the rows, so the
  page already draws what the rows say.
* **The only editor is the vendored bundle.** `api_character_sheet` (`urls.py:60`) GETs the payload and
  POSTs a whole *document* (`views.py:3652`), and the component is `meshnet-embed`: `-text` in
  `.gitattributes`, byte-fingerprinted by `test_the_vendored_bundles_match_their_recorded_fingerprints`, and
  rebuildable only by updating `fixtures/meshnet_document_contract.json` and `README_DROPIN.md` together. A
  Django-side form is therefore **new** surface rather than a re-point, and it cannot live in the bundle from
  this machine.
* **Authorization lives in the service, not at the endpoint.** Owner only —
  `SheetNotEditable("Only the sheet's owner can save it.")` (`sheet_embed_service.py:510`) — raised inside
  the save so the rule is not spread across surfaces.
* **The compendium can be read but not searched.** `Ep2Entry` is queried by services (`resolve_entry` by exact
  uid, `sheet_entry_service.py:471`; skills, reps and morphs for the point-buy pipeline; `design_pack_service`
  for one pack) and a pack has a page (`design_pack_detail.html`), but there is no lookup surface for "find me
  a design by name". A hand-submitted line that names a design needs a uid from somewhere else today.
* **The write path is wholesale, and its own docstring asks for this slice.** `write_sheet`
  (`sheet_entry_service.py:604`) replaces a sheet's rows rather than merging: "Merging belongs to a writer
  that holds only part of a sheet, and none of the feeders does -- the embedded builder, an imported file and
  a hand-submitted form all arrive with a document. A partial write is a later slice, and it will need to say
  so explicitly." This is that slice, and it does not arrive with a document.
* **The marker is the server's, and read twice.** `stamp_sheet_revision` (`sheet_embed_service.py:419`; called
  at `:331` for a save and by `condition_service.py:203` for a condition) advances `revision` by one and
  stamps `revisedAt`, never `createdAt`; `Sheet.revision` mirrors it, and `SheetRevision.revision` is
  `after.get("revision") or 0` (`sheet_embed_service.py:465`). Slice 2d writes both spellings from one read.
* **D73's admin is not this.** It edits rows, but it is staff-only, unscoped by ownership, and stamps no
  `source` and no provenance. It is an operator's tool; this is the owner's.

### 63.2 What is missing, precisely

1. A **rows-native write path an owner may use**: add a line that names a compendium design or carries a
   custom name, change a line's points, remove a line — each landing on `SheetEntry` with
   `source=hand_submitted` and provenance saying how it arrived.
2. **The partial-write rule, made explicit.** Today any whole-document writer restamps every row (`write_sheet`
   deletes and rebuilds), so a writer holding part of a sheet would rewrite lines nobody touched: the per-line
   `source` gap §59 recorded as deliberately not built.
3. **A way to find a design.** Without a lookup, a hand-submitted line can only name a design whose uid the
   person already has in front of them.
4. **The form** — small, server-rendered, on the sheet's own page, owner only, and working without the bundle.

### 63.3 What the request assumes that is not true

* **"hand-submitted does too [writes rows directly]"** (§54.10) — there is no hand-submitted writer at all. The
  only editing surface's POST was re-pointed by slice 2d and is document-shaped by construction, so "does too"
  was aspirational when it was written.
* **"the sheet builder"** — in this codebase "the builder" already means the hex board's builder
  (`hex_views._parse_builder`, D37's palette and radius). The roadmap's phrase and the app's name are two
  different things, and the briefs have been quoting the roadmap's.
* **The bundle cannot host this**, which also means the sheet gains a *second* editor: the component holds a
  copy and adopts whatever the server last answered, so a hand edit and a component save can race. That is
  last-write-wins over a whole document, and it is named in §63.7 rather than solved here.
* **A hand-submitted sheet need not be a new sheet.** A line added to a point-buy sheet makes the sheet's rows
  mixed, which a single `Sheet.source` cannot describe. §63.6 decides it.

### 63.4 The shape this proposes

**Rows in, rows out — no document anywhere in the path.** A writer in `sheet_entry_service`, beside
`write_sheet`, that holds *part* of a sheet:

    add_line(character, *, kind, reference="", payload=None, points=0, provenance=None, actor=None)
    update_line(character, line_id, **fields)
    remove_line(character, line_id, *, actor=None)

Each one: check the same owner rule the save uses; inside one transaction write the one row; read
`existing = live_document_of(character)`, `stamped = stamp_sheet_revision(existing, character)`, merge the
stamp into the document, write `Sheet.revision` from it (`marker_of`, one read for both spellings), and
`record_sheet_revision(character, before, after, actor=actor)` so the state and its account of how it was
reached are one write.

**Why the merge rule falls out rather than being written.** `store_document` is never called, so no row is
rewritten: untouched lines keep their own `source` and their own `entry` link because nothing touched them.
The rule is "say what you are doing" — the API's verbs *are* the partial write — rather than a matching pass
over rows deciding what changed.

**How a custom line differs from a named one.** A line whose `reference` resolves gets an `entry` link. A line
with a name and no reference is a custom line: the name lives in `payload`, `reference` stays empty, and **no
`Ep2Entry` is created** — inventing compendium entries from a sheet is the promotion verb's business (§61),
not the feeder's.

### 63.5 The questions that change the design

* **Q1 — where the form lives.** On the sheet's own page (`dossier_sheet_embed`), or on an editor page of its
  own, or behind the vendored bundle (which this machine cannot rebuild).
* **Q2 — what one interaction writes.** A per-line operation (add, change, remove), which is what makes a
  partial write real; or the sheet's whole list of lines at once, which is a simpler form and restamps the
  `source` of every line the person did not touch.
* **Q3 — how a design is found.** A lookup across the compendium by name; the pack's own page, picking from
  its list; or typing the uid, which is all `resolve_entry` accepts today.

The answers are recorded in §63.10.

### 63.6 Already decidable without an answer

* **Owner only**, the rule that exists (`sheet_embed_service.py:510`) reused rather than restated: a viewer who
  may not see the sheet gets 404, one who may read but not write gets 403, exactly as the endpoint answers
  today.
* **`Sheet.source` names how the sheet came to be; a row's `source` names how that line arrived.** A hand-added
  line on a point-buy sheet leaves the sheet's own source alone and shows up in D73's `by source` count, which
  is what that count is for.
* **No budget enforcement.** Points are recorded as stated; totalling is the renderer's business, and a sheet
  that overspends is a sheet rather than an error.
* **A line's half follows its kind**, not the form: a morph row belongs where morphs are read. `provenance`
  keeps saying which half a line was read from.
* **The revision is kept** (the user's decision): a hand write is a state a timeline can point at, with a diff,
  like every other change to the record.
* **D73's check stays green after a hand write**, which is a pin below rather than an intention — and the first
  cross-slice pin this lane has.

### 63.7 Non-goals

Rebuilding or calling into the vendored bundle; two people editing one sheet at once (last-write-wins over a
whole document, as today); creating or promoting compendium entries; enforcing a point budget; a submission
queue; the corpus import, which is `import`'s writer and the other empty source; a sheet with no actor (a
location's); per-participant rendering.

### 63.8 What will pin it

1. **The merge pin** — add one line to a saved sheet, then assert every other row is unchanged, including its
   `source` and its `entry`. This is the pin for the recorded gap, and it fails against `store_document`.
2. **The marker pin** — one hand write advances `Sheet.revision` by one, the document's marker agrees, and
   `SheetRevision` holds the new state with a non-empty `changes`.
3. **The check pin** — `manage.py check_sheet_rows` reports no faults after a hand write. D73's three faults are
   exactly the ways a hand write could be wrong.
4. **The authorization pins** — a stranger gets 404 and a reader who is not the owner gets 403, on whatever
   endpoint the form posts to.
5. **The custom-line pin** — a line with a name and no reference stores `payload`, leaves `reference` empty, and
   creates no `Ep2Entry`.
6. **The unresolved-line pin** — a typed reference nothing answers to still gets a row with its reference
   intact (Q9), and the check counts it.

### 63.9 The first slice

**The writer and the merge rule, with no UI**: `add_line`, `update_line`, `remove_line`, the marker handling,
the notes `write_sheet` returns, and pins 1-3 and 5-6. **Slice two** is the form on the sheet's page plus the
design lookup, which is where Q1 and Q3 are spent.

### 63.10 The decisions (2026-12-14, D74)

The user's answers, verbatim, and what they settle.

* **Q1, where the form lives** — *"Err - I bet on the sheet's own page as an editor button is the best
  option. As that allows each fork/parallel sheet on the timeline be directly adjusted/tweaked"*. So an
  **editor button on the sheet's own page** rather than an editor URL of its own, and the reason is the
  timeline: the same affordance should be reachable for each state the timeline shows, not only for the sheet
  as it now stands.
* **Q2, what one interaction writes** — one line at a time.
* **Q3, how a design is found** — a lookup by name, widened by the user's note: *"A lookup field - that can do
  name/pack/search"*. One field with three ways in: the design's name, its pack, and free search.

**The one thing Q1 implies that slice two has to settle.** An editor button on a *revision's* page can mean
two different writes, and the model does not allow them equally.

* **Branch from the state.** The form opens holding that revision's document, the person tweaks it, and the
  save is a *new* revision. The history stays readable, the old state keeps its own terms, and what the person
  sees is what they are editing. This is what `SheetRevision`'s docstring asks for: "a state has to be
  readable on its own terms years later".
* **Rewrite the state.** The stored revision's document is edited in place. Rejected, and not on taste:
  `changes` is the diff that makes the *previous* state recoverable (`sheet_embed_service.py:454`), so
  rewriting one state makes the next state's account of what happened a lie.

Recorded rather than settled here because it belongs to slice two, where the button is drawn. **Slice one is
the same writer under either reading** — it writes rows and advances the revision — and which state the form
happened to open holding is not a fact the writer needs.

## 64. D74 slice 1 as built — one line, one row, and the check D73 got slightly wrong (`16b1e2e`, 2026-12-14)

§63 is the brief; this is what landed. Three writers in `sheet_embed_service`, beside the save rather than
beside `write_sheet` as the brief proposed, because the owner rule, `stamp_sheet_revision` and
`record_sheet_revision` all live there and `sheet_entry_service` importing them would be a cycle.

**The shape.** `add_hand_line`, `change_hand_line` and `remove_hand_line`, each taking `(character,
request, viewer)` so the owner rule is the save's own — 404 for a sheet the viewer may not see, 403 for one
they may read and may not change. Each writes **one row**, advances the revision once for both of its
spellings (`stamp_sheet_revision`), and records the state with its diff. `store_document` is never called,
so untouched lines keep their own `source` and their own compendium link because nothing reached them:
that is the merge rule §59 recorded as deliberately not built, and the pin for it fails against
`store_document`.

**Correction one: the row is made by the converter, not assembled.** The first attempt built a row's
provenance field by field and put a dict-container line into a collection this sheet kept as a list. On the
rebuild, the dict row claimed the collection first and the list rows were then never attached — so the
sheet's own gear lines disappeared from the rebuilt document, and **D73's check reported a fault before any
of this was committed**. The row is now whatever `document_to_rows` gives back for a one-line document
holding the line, so being a row the converter reads back unchanged is true by construction rather than by
care. Placement comes from the sheet's own lines of that kind — the converter accepts either container for
any collection and either half, so which is right is a fact about *this* sheet — with a default only for a
kind it has never held.

**Correction two: D73's check compared row lists, and the stable pair is between documents.** Adding one
line puts its row at the end of the row list, while the document it belongs in comes back with that line
inside its own collection. Comparing row lists therefore reported a fault for a sound change.
`check_sheet_rows` now compares `rows_to_document(document_to_rows(rebuilt))` with `rebuilt` — order-correct
within each collection, and it retires the `source` exclusion the row comparison needed, because a document
has no `source` in it. Corrected in §61 in place.

Three smaller things the pins taught, all now in the code's own comments: a line read out of an array keeps
its name in `payload["text"]` rather than `payload["name"]`; a link needs a design value rather than an
empty mapping, which otherwise reads back as a line nothing can read; and the reference a hand line ends up
holding is the compendium's own spelling rather than the one typed, so the link pin asserts that a link
resolves rather than how it is spelled.

**Pins: eleven**, in `test_sheet_hand_submitted.py`. The one that carries the slice is
`test_adding_a_line_leaves_every_other_row_alone`: every other row must come back identical, including its
`source` and its `entry`. With it: the marker advancing once with both spellings agreeing, `check_sheet_rows`
green afterwards, a custom line creating no `Ep2Entry`, an unresolved reference kept and counted, a
resolving one linked, a change touching only its line, `source` refused as a field to change, a removal
leaving the rest alone, a line that is not on the sheet recording nothing, and the two refusals.

**Verified:** full suite 1985 tests OK (skipped=1, expected failures=1); `test_sheet_hand_submitted` 11 tests
OK; a mutation was not needed here because the check pin and the merge pin both failed on the way in, which
is the same evidence.

**Deliberately not built:** the form and the design lookup (slice two, where Q1 and Q3 are spent); the
editor button on a revision's page (the branch-or-rewrite question §63.10 records); budget enforcement; the
corpus import, which is `import`'s writer; a sheet with no actor.

**Next:** slice two — the editor button on the sheet's own page, per the user's answer, and the lookup field
that can do name, pack and search. Then the corpus lane's brief, whose `import` source is the last empty one.

*Decided by the user:* the form on the sheet's own page because a revision is tweaked where it is shown; one
line at a time; a lookup that does name, pack and search. *Decided here:* the writers' placement in
`sheet_embed_service` rather than beside `write_sheet`; converter-made rows; placement read off the sheet's
own lines; and D73's check compared as documents.

## 65. Brief — D74 slice 2: the editor on the sheet's page, and the lookup (2026-12-14, D74)

§63.9 named slice two: the form on the sheet's page plus the design lookup, which is where Q1 and Q3 are
spent. This is what that means, and what it deliberately does not include.

### 65.1 The surfaces

The sheet's own page is `dossier_sheet_embed` (`urls.py:95` → `views.py:1886`), which already carries the
component's mount, the server-rendered sheet, and -- for the owner -- `clearance.editable`. The editor goes
**after** the mount, in its own section, so it is present whether or not the bundle hydrates: the component
replaces the sheet inside its mount, and nothing here may be inside it.

Three POST endpoints, beside it in `urls.py`, all of them reaching the writers of slice one and nothing
else:

| endpoint | does | lands |
|---|---|---|
| `sheet_line_add` | `add_hand_line` | one new row, `source=hand_submitted` |
| `sheet_line_points` | `change_hand_line` | that line's points, and only that line |
| `sheet_line_remove` | `remove_hand_line` | that line, gone |

And the **lookup**, which is not an endpoint: it is a `?q=` query on the sheet's own page, so the page
renders the matches itself. One field, doing name, pack and free search at once, as the user put it: *"A
lookup field - that can do name/pack/search"*. It matches `Ep2Entry` by name, by pack, and by description,
and each match offers an **add** button that posts the design's own id as the reference, with the kind
already chosen.

### 65.2 The decisions

* **No JavaScript.** The page's forms post and redirect; the lookup is a GET on the same page. The one
  script on this page is the vendored bundle's, and it is MeshNet's, not ours.
* **The editor lists the rows, not the document.** D72 made the rows the record, so the editor shows what
  the sheet *holds* -- each line's kind, its name or its reference, its points, and the source it arrived
  by -- rather than a rendering of a document. A line whose source is `lifepath` says so; that is the first
  place a person sees the per-line source D72 put there.
* **Two fields where one would have been ambiguous.** The add form takes a *name* and, separately, an
  optional *design id*. One field would have had to guess, and a guess between "a name I am giving this
  line" and "the id of a design it is" is exactly the kind of ambiguity that becomes a wrong row later.

  > **Correction 2026-12-14 (§66):** as built, the disambiguation is a *division of labour* rather than two
  > fields in one form. The add form has a `name` field and a points field; a design's id is filled in by
  > the lookup's **Add** button, which posts `reference` directly. What was rejected -- one field guessing
  > between a name and an id -- is still rejected, and no form field asks a person to type a uid.
* **Owner only, by the rule that exists.** The writers already raise 404 for a sheet the viewer may not see
  and 403 for one they may read and not change; the views map those to responses and do not restate the
  rule. The page hides the editor from anyone who is not the owner.
* **CSRF as everywhere else**: a token in every form, Django's default.
* **The add form's kind is a choice, not a guess.** The lookup offers the kind a design's category implies
  where that is obvious, and the person can change it.

### 65.3 What slice 2b has to settle, and why it is not here

The user's reason for the sheet's own page was the timeline: *"each fork/parallel sheet on the timeline be
directly adjusted/tweaked"*. The timeline's page is `character_sheet_revision` (`urls.py:165`), and what a
tweak there means was recorded in §63.10: **branch from the state, not rewrite it** -- the form opens
holding that revision's document, and the save is a new revision, because a revision's `changes` is what
makes the previous state recoverable and rewriting one makes the next state's account a lie.

That is slice 2b, and it is separate because it is a *different save*: a fork writes a whole sheet from a
state (a wholesale write, so every line's source is restamped -- correct, since every line is being
replaced) where a hand write touches one line. Two different writes, two different shapes of pin.

What is **not** in slice 2, and will not be invented: parallel branches as a model. The timeline is a
sequence of states; a fork is a new state reached from an earlier one, not a second live sheet.

### 65.4 What will pin it

1. **The page shows the editor to the owner and hides it from everyone else.**
2. **Adding a line through the endpoint adds one row** and the page then lists it, with `hand_submitted` as
   its source.
3. **Changing points through the endpoint changes that line only** -- slice one's merge pin, reached through
   a URL this time.
4. **Removing a line through the endpoint removes that line only.**
5. **A design picked from the lookup arrives as a link**, with the compendium's entry attached, and the
   lookup's own query does not create anything.
6. **The lookup finds by name, by pack and by free text** -- three queries, one field.
7. **A stranger is refused**: 404 for a sheet they may not see, 403 for one they may read, and no editor
   in the page for either.
8. **The rows check stays green** after each of the three actions.

### 65.5 Non-goals

The vendored bundle's editor (it is MeshNet's, and the bundle cannot be rebuilt from this machine); a
JavaScript editor; budget enforcement; creating or promoting compendium entries; parallel branches; the
corpus import; and a line's half being a choice (it follows the sheet's, as §63.6 decided).


## 66. D74 slice 2 as built — the editor on the sheet's page, and the lookup (2026-12-14, D74)

§65 is the brief. This is what landed, and the two faults that building it found. Commit `6f493a6`.

### 66.1 The surfaces

The sheet's own page (`dossier_sheet_embed`) now carries an editor for the owner, **outside the component's
mount** so it is there whether or not the bundle hydrates:

* three POST endpoints, each reaching one writer of §64 and nothing else -- `sheet_line_add` →
  `add_hand_line`, `sheet_line_points` → `change_hand_line`, `sheet_line_remove` → `remove_hand_line` --
  under the page's own path (`.../sheet/<pk>/line/...`), with the refusals the writers already raise mapped
  straight through: a line that is not on this sheet is a 404, a viewer who may read and not change is a
  403, and a value the writer will not take is a message and the page again;
* the **lookup**, which is not an endpoint: a query on the sheet's own page, matched by
  `design_pack_service.find_designs` against a design's name, its pack and its description in one query, and
  each match offers an **Add** button posting the design's own `entry_id` as the reference with the kind its
  category implies (`KIND_BY_CATEGORY` -- partial by design: a substance, a modifier or a movement has no
  obvious kind, and the person chooses from the form's own select);
* the editor lists **the rows** (`sheet_embed_service.sheet_lines`) -- each line's kind, its label, its
  points and its `source`, which is the first surface where a person can see where a line came from -- and
  resolves a reference for its label through `resolve_entry`, the way the sheet's own readout resolves it,
  because a hand line writes the reference and does not attach the entry itself.
  *(2026-12-14, §67: as first written, that was a query per line. It resolves through `resolve_entries`
  now -- one query for the sheet -- and the sentence above is kept because it was true when it was
  written.)*

No JavaScript of ours: the forms post and redirect, and the one script on that page is the vendored
bundle's. Everything the editor needs is in the owner's context (`editor_lines`, `design_matches`,
`sheet_kinds`, the three URLs), and `_sheet_page_url` returns nothing for a character that has no sheet --
which is what keeps the no-document embed of §57 working.

### 66.2 The fault in slice one's writer

**`add_hand_line(kind, reference, points)` wrote the points and dropped the reference.** The design's uid
went into the document only for an otherwise-empty body (`if reference and not body:`), so any linked line
that also carried a number came back with `reference=''` -- no link, and a line the compendium cannot answer
for. That is exactly the pair the lookup's own Add button posts, so slice two would have shipped it broken.

Found by the page's own add form on `test_sheet_editor`'s first run, **not** by slice one's tests: §64
pinned a reference alone and points alone, and never the two together. The fix makes the design ride with
whatever else the line says (`body = {**body, "design": {"uid": reference}}`), and the pin is
`test_a_reference_and_points_together_keep_both` in `test_sheet_hand_submitted.py`.

### 66.3 The gates are not the same gate

§65.4 expected "no editor in the page" for a stranger. What is true is stronger: a stranger gets **no page
at all** (404), because the page's own gate is visibility (`sheet_embed_allowed`), which is narrower than
ownership. Ownership gates the editor; a reader who may see the sheet and not change it is refused by the
writers with a `SheetNotEditable` → 403, as §64 pinned. The pin asserts the page's 404 for a stranger, and
the POST's alongside it.

### 66.4 One process note

A line-numbered edit to the template hit the wrong block: the editor's opener and the bundle's own csrf
block both begin `{% if clearance.editable %}`, and rewriting the line number removed the csrf token the
component needs. Only the bundle's own test caught it (`test_the_owner_is_told_where_to_save_and_what_to_
send`). **Anchors with surrounding text, not line numbers** -- the discipline the doc patches have used all
along, and the reason they assert a match count of one.

### 66.5 What is still not built

Slice 2b: the editor on a **revision's** page, which §63.10 settled as **branch, not rewrite** -- the form
opens holding that revision's document and the save is a new revision, because `changes` is what makes the
previous state recoverable and rewriting one makes the next state's account a lie. It is a different *save*
(a wholesale write of a whole sheet from a state, so every line's source is restamped correctly) rather than
a different page, which is why it is its own slice.

Also not built, and not invented: parallel branches as a model (the timeline is a sequence of states, and a
fork is a new state reached from an earlier one); budget enforcement; creating or promoting compendium
entries; and the corpus import.

Verified: 1997 tests OK (skipped=1, expected failures=1); `makemigrations --check` clean;
`test_sheet_editor` 10; `test_sheet_hand_submitted` 13.


## 67. The editor's line list was an N+1, and resolving references is now one query (2026-12-14)

§66.1's editor resolved each line's reference for its label, which is one compendium query per line -- and
that is `AGENTS.md` §5 rule 29. It was not alone: `write_sheet` resolved every row as it wrote a sheet,
and `check_sheet_rows` resolved every row as it counted. Three callers, one defect, and the fix is one
function they all use.

### 67.1 One rule, one implementation

`sheet_entry_service.resolve_entries(references)` answers many at once: one query for the union of the
spellings the references may have, keyed by the reference as given, stripped. **Every** reference given is
a key of the answer, including one with no text, which resolves to nothing -- so a caller reads its own
reference straight back out without guarding, and asking about an empty reference asks the compendium
nothing at all.

`resolve_entry` is now three lines of it. The rule -- exactly one entry answering any of a reference's
spellings, ambiguity is nothing -- stays in one place, because a batched copy of a decision is the second
implementation rule 26 forbids. The spellings are `_candidate_keys`: the bare key, and `pack:key` when the
reference has one.

### 67.2 What pins it

Three, and every one was checked by breaking the resolver on purpose -- made to query per key -- and
watching all three fail by name:

* `test_the_batched_form_answers_exactly_as_the_single_one` (nine spellings, both ways, the same answer,
  including two spellings that answer to one entry, the key two entries answer to, and the empty ones).
  This is the pin that matters: it asserts the *answer*, not the queries.
* `test_many_references_are_one_query` -- twenty references, one query (`40 != 1` when broken).
* `test_the_write_does_not_ask_the_compendium_once_per_row` and
  `test_the_editor_does_not_ask_the_compendium_once_per_line` -- the two callers, each measured at two
  sizes after a warm-up so both runs take the same write path, and compared against *themselves* rather
  than against a number a future refactor would have to keep matching (`20 != 10`, `21 != 11` when broken).

### 67.3 A finding: the parallel suite is intermittently dishonest

`manage.py test --parallel auto` reported **two failures in `accounts.test_preferences`** on one of the
three full runs today and was clean on the others, on an unchanged tree; that module alone is OK, and the
whole `accounts` app under `--parallel auto` is OK. Nothing in this slice reaches `accounts`.

Recorded rather than chased: a suite that fails one run in three, on an app unrelated to your change, is
how an agent concludes their own change broke something -- or, worse, concludes the suite is noise and
stops reading it. It is outside this slice and outside that app, so it is a finding, not a fix.

## 68. Brief — D74 slice 2b: continuing from a past state (2026-12-14, D74)

§63.10 settled the reading; §66.5 said what was missing; this is what it means. The user's reason for
putting the editor on the sheet's own page was the timeline -- *"each fork/parallel sheet on the timeline
be directly adjusted/tweaked"* -- and a timeline's states are revisions.

### 68.1 What exists

`character_sheet_revision` (`views.py:1965`) serves one revision: owner **or** play-layer
(`roles.runs_the_play_layer`), 404 for anyone else, rendering `recorded.document` through the same renderer
the live sheet uses, with the previous and next revision numbers, the document's own marker next to the
number the row is filed under, and the recorded `changes`. It is read-only, and deliberately narrower than
the embed (§19's rule: history is not a publication surface).

A revision *is* a document, and `SheetRevision` holds `(character, revision, document, changes, saved_by,
created_at)`. What it does **not** hold is where a state came from: `changes` is a diff against the
immediately previous state, which is a different fact from *which* state was taken as the starting point.

### 68.2 What the slice does

**One action on a revision's page, for the owner: "Continue from this state".** It writes a new revision
whose document is *that revision's* document -- taken as it stands, not re-derived from the live sheet --
on top of the current one, and then lands the person on the sheet's own page, where the editor is.

| | |
|---|---|
| the write | `save_sheet_document(character, request, viewer, document, from_revision=N)` -- the one save path the bundle already posts to, extended by one optional argument |
| the document | `recorded.document` verbatim: the state chosen, not a rebuild of it |
| what it records | a new revision with `from_revision = N`; an ordinary save records null |
| who may | the owner. A play-layer reader keeps the read-only page they have now, and the writer refuses them a second time |
| where it lands | the sheet's own page -- the editor is there, and a wholesale write is what the rows now say |

### 68.3 The decisions

* **Branch, not rewrite** (§63.10, kept). The previous state stays. This is the whole reason `changes`
  exists: rewriting a state makes the next revision's account of itself a lie.
* **A whole document, not one line.** A fork replaces every line, so every line's `source` is restamped --
  correct, because every line really is being replaced. That is why it is the *whole-document* save path
  and not §64's per-line writers, and why the two slices do not share a writer.
* **Per-line editing stays on the live sheet.** A revision is a snapshot; per-line ops act on the sheet
  that is live now. A page that offered per-line edits of a past state would either rewrite history or
  silently edit a different state than the one on screen, and both are the same mistake.
* **`from_revision` is an integer on the revision, not a foreign key.** A revision is already identified by
  `(character, revision)`; a FK would be a second identity for the same thing, and would have to answer
  what happens when the state it points at is the live sheet, which is not a revision at all. Null means
  "not a fork" -- zero is already taken by the marker's "before the first write".
* **No new read rule.** The page's clearance is unchanged; the action is a write, and writes are the
  owner's everywhere in this family.

### 68.4 What will pin it

1. **Continuing from revision N writes a revision whose document is revision N's** -- compared to the
   stored document, so a rebuild that happens to agree is not what passes.
2. **The rows agree with it**: after a fork, `live_document_of` is the state that was continued from, and
   `check_sheet_rows` reports no faults (D73's three).
3. **`from_revision` records N**, and an ordinary save records null.
4. **A fork of an older revision lands on top of the latest one**: the revisions in between survive, the
   new one is numbered `latest + 1`, and it points back at the older state.
5. **The marker advances by one**, in both spellings, as every other write does.
6. **Only the owner**: a play-layer reader gets the page without the button, and their POST is refused.
7. **A stranger still gets 404**, and the revision's own page is unchanged for them.

### 68.5 Non-goals

Parallel branches as a model (a fork is a state reached from an earlier one, not a second live sheet);
per-line edits of a past state; any change to how a revision renders; and a merge of two states.


## 69. D74 slice 2b as built — continuing from a past state (2026-12-14, D74)

§68 is the brief. What landed, and the one thing the first run of the pins got wrong.

### 69.1 The surfaces

A revision's page offers its owner one action: **Continue from this state**. It writes a new revision
holding *that revision's* document -- taken as it stands, not re-derived from the live sheet -- on top of
the latest one, records where it came from, and lands the person on the sheet's own page, where the editor
is.

* `character_sheet_continue` (POST, `.../revision/<n>/continue/`) calls `save_sheet_document(...,
  from_revision=N)` -- the one save path the embedded component already posts to, extended by one optional
  argument. A per-line writer would be a second write path for a whole-document change.
* `SheetRevision.from_revision`, nullable, added by `0045_sheetrevision_from_revision`. Null is not a
  fork; zero was already taken by the marker's "before the first write". The revision page shows it beside
  the other facts about that state, as a link back to the state it came from.
* The button is the owner's (`can_fork`); the action's refusals are the **writer's** own, not a second
  copy of the rule in the view: 404 for a viewer with no part in the record, 403 for one who may read it
  and not change it. A refusal writes nothing.

### 69.2 What the pins proved

Eight, all passing: the chosen state becomes the sheet (the pin this slice exists for, asserted by a
difference that proves the state was *taken* rather than rebuilt); the rows agree with it and D73's three
faults stay closed; the new revision records `from_revision` while an ordinary save records nothing; a fork
of an *older* state lands on top of the latest and leaves what came after untouched; the marker advances by
one in both spellings; a reader who may see history cannot continue from it, and one who may see neither
gets 404 from the page and the action alike; and a revision with no document is refused rather than
continued from into an empty sheet.

### 69.3 What the first run found

The play-layer pin failed as written: a **superuser is not the play layer**, and the revision page's
*visibility* gate is asked before its standing gate -- so a superuser who owns nothing gets a 404 rather
than a read-only page. The reader the pin needed is a **Storyteller** (`user.is_st`) with the sheet
`st_only`, which is the one account that may read a record's history without being able to continue from
it.

Worth recording because "admin" and "the table" are two different standings in this codebase, and the
difference decides which refusal a reader gets. §68's promise of a play-layer pin is kept by the
Storyteller, not by the staff flag.

### 69.4 What is still not built, and was not invented

Parallel branches as a model; per-line editing of a past state (a revision is a snapshot, and the action
lands you on the live sheet, where §66's editor is); merging two states; and any change to how a revision
renders.

## 70. Brief — D77: the editor addresses the character, not the sheet (2026-12-15, D77)

A walkthrough of the player's path on the dev database — signing in, listing dossiers, opening a
sheet, editing it — found two things. One is in front of the player; the other has been behind the
tests since D74 slice 2 was written.

### 70.1 The empty record has no editor

A character with a dossier and no sheet gets a page with nothing on it to write into. Measured in a
browser on the dev database (2026-12-15), on a character with a dossier and no document: the page
renders the navigation and the server's read-out, and then stops. The kind select, the name field and
the Add button are all absent — three lookups for them by accessible role and name returned nothing —
and the only text where the editor should be is "No aptitudes or skills are recorded on this document
yet."

The cause is the addressing. Every URL in the editor is built from the **sheet's** primary key:

- `sheet_line_add_url` — the add form's action;
- each line's `points_url` and `remove_url`;
- `sheet_page_url` — which is also the gate, because the template wraps the whole block in
  `{% if clearance.editable and sheet_page_url %}`, and `_sheet_page_url(None)` returns `""` on
  purpose ("the page's own URL is the one thing that cannot be spelled then").

Without a sheet there is no URL to post to, so there is no editor to render. The writer refuses for
the same reason: `_hand_write` raises `ValueError("this character has no sheet yet: there is nothing
to add a line to")`. And the `?q=` lookup is gated the same way in the view, on `sheet is not None`,
so looking a design up is dark on an empty record too.

This is the case the product advertises. The dossier list's own disclosure reads *"Open an empty
record (Discord intake, or a character with no sheet yet)"* — and a Discord recruit arrives exactly
that way, because the intake creates the dossier before anyone claims the character.

### 70.2 The post-write redirect is correct only by coincidence

`_sheet_page_url(sheet)` builds the `dossier_sheet_embed` page with `sheet_pk=sheet.pk`, and that
view resolves `get_object_or_404(GeneratedCharacter, pk=sheet_pk, dossier_id=pk)`. The pk is
**written** as a sheet's and **read** as a character's.

Measured on the dev database (2026-12-15): one sheet, pk 5, whose character is also pk 5, and the
target view resolves character 5 in that dossier — true. `[(5, 5)]`.

A sheet row comes into being when a document is stored, which is after its character row exists, so
the two sequences are offset by whatever was created in between and land on the same number only by
luck. When they differ, `_hand_change`'s `redirect(_sheet_page_url(sheet))` — the answer to *every*
successful add, points change and remove — points at a page that is not there.

Why the suite did not catch it: `test_sheet_editor.py` builds that page with
`reverse(..., {"sheet_pk": self.sheet.pk})` and creates the character and its sheet first in the test
database, so the two pks coincide there as well. The pin that catches it is one where they differ
(70.4).

The collision is older than this slice: the page family has read a character's pk out of a parameter
called `sheet_pk` since it was written. D77 extends that convention instead of adding a third one.

### 70.3 The decision

**One addressing convention for the whole family: the character.** A sheet is derivable from its
character — `Sheet.character` is a `OneToOneField` and `sheet_of(character)` is the one resolver —
which is already how the page family addresses it. So:

- the three line routes take the character's pk, as the page route already does;
- `_sheet_page_url` takes a character and builds the page from it;
- the first hand-written line **starts the sheet**, with the hand-submitted source, an empty remainder
  and revision 0. The ownership rule is unchanged, and stays one implementation shared by `write_sheet`
  and the hand writer both (`owning_dossier`): a sheet belongs to a dossier (BD1), and a character
  with no dossier is refused rather than given a sheet with no owner, because the row would be
  unowned and unreachable;
- the editor renders for the owner whenever the sheet is editable — sheet or no sheet — and the
  lookup stops asking for a sheet, because looking a design up is about the compendium and never was
  about the sheet.

**The wart is recorded, not renamed here.** The path segment stays `sheet/<int:sheet_pk>/` and now
carries a character's pk in the editor family too, which is what the page family has always done with
it. One sweep can rename both families together; the middle of a bug fix is the wrong place to do it.

### 70.4 Pins (five)

1. A character with a dossier and no sheet: the page renders the editor, and the add form's action
   addresses the character.
2. A POST to add on a sheetless character starts the sheet — source `hand_submitted`, empty
   remainder, revision 0 — and lands one row.
3. **The answer to a write resolves when the sheet's pk differs from the character's.** Built by
   creating two characters and giving the second one a sheet, so the sheet's pk is the first
   character's: the pin asserts the page it redirects to is there. This is the pin that fails today.
4. The `?q=` lookup answers with no sheet.
5. A character with no dossier is still refused by the writer, and `store_document` still keeps its
   document in `raw_data` until it has one.

### 70.5 Not in this slice

Renaming the `sheet_pk` parameter. Giving a sheet with no character — a location's or a polity's
(BD1 allows one) — an embed page of its own: this family is character-keyed and stays so until there
is a page to key it to. The vendored bundle failing to mount on a document it cannot read
(`[meshnet-embed] could not mount … reading 'data'`) is the bundle's own payload contract and needs a
real production document to judge, which this database does not have. And linking a hand-written line
to a compendium design of the same name remains the promotion verb's business (D74).

### 70.6 A third bug, found by the pins

Putting the first two pins to work found a third, of the same shape. `hand_half` picks the half of the
document a new line belongs in by reading it off the sheet's own lines **of that kind**, and falls back
to `HAND_HALF_BY_SOURCE.get(sheet.source, HALF_POINT_BUY)` when the sheet has none — a name that is
**defined nowhere in the repository**. The `or` short-circuits, so the fallback was reached only when a
sheet held no line of the kind being added. Every sheet the suite had ever built already held a line of
every kind it was asked for, so that never happened — and a person adding the first line of a kind to a
sheet got a `NameError`, which is a 500.

It is not fixed by defining the table. The fallback's own neighbouring docstring already argues the point
in the other direction — *which half is right is a fact about this sheet, not about the kind* — and the
same holds for the source: an imported life path's document is nested under `lifePath` whatever the
method that handed it over was called. So the fallback now reads the half off **any** of the sheet's
lines, and only a sheet with no lines at all falls through to the top-level block. A sixth pin adds the
first line of a kind a sheet has not got.

All three bugs hide the same way: each needs a sheet that is *not* already a full one — no sheet at all,
or no line of the kind — and the second also needs rows whose ids do not match. Section 70.4's five pins
became six.

The pins were then checked against the old build rather than assumed to catch anything. Reverting only
`_sheet_page_url` to its sheet-keyed form and re-running the module fails three of the six — *Couldn't
find 'Edit this sheet'*, and `404 != 200` twice — and restoring it turns all six green.

## 71. Brief — D77b: after a login with no `next`, the surface decides (2026-12-15)

### 71.1 What the walkthrough found, and what it did not

The gated path already works, and it was checked rather than assumed. Signed out, `/spacemarches/dossier/`
goes to `/accounts/login/?next=/spacemarches/dossier/`; the page wears the Spacemarches palette and says so;
the Discord door carries the same `next` itself; the foot link reads "Back to Spacemarches"; and signing in
returns the visitor to `/spacemarches/dossier/`.

The gap is the fallback. `LOGIN_REDIRECT_URL = "/letters/desk/"` (settings.py:234) is one global Deadletter
path, so a login that arrives with **no** `next` lands on the Deadletter desk whatever product the visitor
was reading. Real triggers: a typed or bookmarked `/accounts/login/`, and `templates/429.html`'s "Return to
sign in", which carries none — so a rate-limited Spacemarches reader is sent to Deadletter.

My own first walkthrough hit exactly this and I reported it as "a Spacemarches player lands on the Deadletter
desk". That was right about the fallback and wrong about the normal path; this section is the correction.

### 71.2 Not by splitting the login page

The shared shell already *is* the per-side split. One template (`templates/account/_auth_shell.html`) over one
registry (`accounts/theme.py`), a surface per product, resolved in this order: `?src=`/`?surface=`, then
session memory, then the referer, then `next`. The palette, the page's head (pre-paint, stylesheet, palette
engine) and the back-link all come from the surface, and `SurfaceMemoryMiddleware` remembers which product a
visitor was browsing so the shared door keeps matching it.

Separate pages per product would duplicate that shell and multiply the auth surface — login, signup, password
reset, the Discord door, rate limits, CSRF — for a site whose stated identity is "one login for Deadletter
Mail, Spacemarches, and the forums". What is missing is not a page. It is one destination.

### 71.3 The decision

**The destination is the surface's.** Allauth 65's `DefaultAccountAdapter.get_login_redirect_url(request)`
returns the *default* only, and its own docstring says an explicit `next` takes precedence — so the hook
decides precisely the case that is broken and nothing else.

`accounts/adapter.py` (new) returns the resolved surface's `home_url_name`, the key the registry already
carries for the back-link, and keeps `LOGIN_REDIRECT_URL` for the default surface: Deadletter's destination
is deliberately the desk rather than the site's front page, and the setting says so.

Logout is the same question and is **not** in this slice. `LOGOUT_REDIRECT_URL = "/"` sends a Spacemarches
visitor to whatever `/` is, and with two hosts that is worth deciding deliberately rather than inheriting.

### 71.4 Pins (three)

1. No `next`, with the session remembering Spacemarches: the visitor lands on the portal, not the desk.
2. No `next` and no memory: unchanged — `/letters/desk/`.
3. `next=/spacemarches/dossier/`: the explicit destination still wins, so nothing about the gated path moved.

## 72. The player's path, walked — a gap list with severities (2026-12-15)

### 72.0 How this was walked

A fresh account with no dossiers (`newbie`), on the dev box at :8811 against a production-shaped
database (2,906 `Ep2Entry`, 6 `DesignPack`, 3 characters, 2 dossiers), driven through the browser. Every
claim below names the observation or the line of code that produced it, and the severities are about the
stated goal — *so a player can start* — not about tidy code. Nothing here is inferred from reading alone;
where something could not be verified on this box it is in §72.6 rather than in the list.

### 72.1 A new player is created without a character, and the sheet lane is addressed by character

**Severity: critical. This is the one gap between "the engine works" and "a player can start".**

The only creation affordance on `/spacemarches/dossier/` is a **collapsed** disclosure labelled *"Open an
empty record (Discord intake, or a character with no sheet yet)"*, and its own copy
(`spacemarches/templates/spacemarches/dossier_list.html:47-50`) says:

> This creates a dossier with no character behind it, which is what the Discord intake flow needs for a
> recruit who has not generated a sheet yet. If you have a character — or want one — start there instead
> and its hub will already exist.

Measured: creating "Test Recruit" produced a hub at `/spacemarches/dossier/test-recruit/` whose counts read
"0 sheets · 0 censuses · 0 BIO files · 0 hidden sub-sheets · 0 rail entries".

The sheet lane is addressed by **character** — `Sheet.character` is a OneToOneField, `sheet_of` is the one
resolver, `_sheet_for_edit` resolves a `GeneratedCharacter`, and D77's URLs name `character.pk`. A record
with no character therefore has **no address on the sheet page at all**.

And the hub's sheets card, for the owner with no sheet, sends the reader *out*:
`spacemarches/services/dossier_hub_service.py:395-427` gives `primary_url = sheet_meshnet_url` with the label
"Open in MeshNet", and the empty note is "No point-buy sheet is linked to this dossier yet." The card's own
summary describes the sheet as *"held in MeshNet and embedded here as a read-only sheet the server clears for
each viewer."*

So D77's hand-start lane — a sheet that begins with its first written line — is real, verified, and **has no
door that a new player can reach**. The 32 links on that hub include no sheet; "Point-Buy Sheets" appears as a
heading under RECORDS and offers only MeshNet.

Two candidate fixes, both small, and the choice is a design decision rather than a code decision:

**(a) "Initialize Dossier" also creates the character behind it.** One POST path, and it makes the existing
copy true — "its hub will already exist" would then describe the record being created rather than a promise
about a flow that is unverified here (§72.6). It also makes every later step (sheet page, hand lines, the
editor, publication view) reachable from the affordance a player is told to use.

**(b) The sheets card gains an owner-with-no-sheet action**, "Start a sheet by hand", pointing at the sheet
page. That is the visible half; the invisible half is that a dossier with no character still has nobody to
address, so (b) alone does not open the door — it needs (a) to have a character to name.

### 72.2 The copy on the only create affordance

**Severity: high. It is the front door's label, and it is behind a collapsed disclosure.**

- The label names two internal cases — "an empty record", "Discord intake" — and neither of them is "start a
  character".
- The body's *"start there instead"* names no destination **and is not a link**.
- The empty state says *"You do not have any character dossiers yet. Create one above to begin."* — pointing a
  player at an affordance they must first open, without saying which one it is.

All three are text, not behaviour: the cheapest and highest-leverage change on this list.

### 72.3 Nothing tells a stranger that characters exist

**Severity: medium.**

Logged out, `/spacemarches/` is a good pitch: the product line, MeshNet point-buy, compendium counts,
Declassified Archives, and Register / Log in carrying `?next=/spacemarches/`. Its navigation is Portal,
Archives, Forums, MeshNet, Compendium, Mesh App, About — **no Characters**. That entry appears in the nav only
after signing in.

The portal's own sentence for this lane is *"Build complete Eclipse Phase 2e characters directly in MeshNet and
export HTML sheets, Markdown, or JSON packs without signing in."* So the site teaches the MeshNet-first story
and never says that the server keeps a character record that a dossier hangs from. A stranger cannot learn the
lane exists.

### 72.4 One wrong number on the front page

**Severity: medium — it is on the homepage, where a wrong figure is a claim.**

The portal prints `ENTRIES 2869` and `PACKS 109` (observed). The first is right: on the same database,
`Ep2Entry.objects.filter(is_storyteller_only=False).count()` is exactly **2,869**.

The second is not. It comes from `spacemarches/services/ep2_service.py:299`:
`base_qs.values("pack").distinct().count()` — the `pack` **field**, which D76 deliberately left as a book
*section* and did not touch. The same database holds **6** `DesignPack` rows and **112** distinct `pack`
values, and D76 has just consolidated the corpus into four official book packs.

So the front page advertises 109 "packs" where the model has 6. This is precisely the vocabulary collision
D76 recorded — `pack` is a section, `DesignPack` is a pack — surfacing on the front page. The fix is a
**definition**, not an edit: either relabel the figure (a section/source count) or count `DesignPack`. It
needs a brief because either answer changes what the number means to a reader.

### 72.5 A hand-written line reads as "(unnamed)" until it is linked

**Severity: low, and it is recorded scope rather than an oversight.**

Adding a line by hand on the empty record and typing `Fray` produced a row
(`kind=skill`, `payload={'name': 'Fray'}`, `provenance={'half': 'pointBuy', 'container': 'dict', 'shape':
'entry', 'key': 'Fray'}`) and a document holding `pointBuy.skills.Fray = {'name': 'Fray'}`. The server's
read-out labels it *"Fray (unnamed)"*, because a skill's key is read as a design identity and `Fray` typed by
hand is not one — linking by name is D74's recorded non-goal and the promotion verb's job.

It is coherent, and a player who typed a real game term and is told it is "unnamed" will read it as a fault.
Worth a line of copy now, and it closes itself when the promotion verb lands.

### 72.6 What this walk could **not** verify, and why it matters

- **The MeshNet-first flow.** The portal promises "build … without signing in" and the hub's door for an owner
  with no sheet is "Open in MeshNet", but the seven production `dossier_export` files are unfetched, so the
  embed's mount is unproven on this box. The `[meshnet-embed] could not mount … reading 'data'` error seen
  earlier came from a `raw_data` stub I wrote, **not** from a real export, and is recorded as such.
- **Discord sign-in and the `/link` code.** No Discord application on the dev box.

Consequence for §72.1: option (a) does not depend on either unverified flow, which is the argument for doing
it first.

### 72.7 Deliberately not on this list

The sheet editor's own behaviour (D77's three bugs, fixed and verified end to end), the login fallback (D77b,
fixed and pinned), and the standing **deliberately not built** list — budget enforcement, parallel branches,
per-line editing of a past state, merging two states, the promotion verb, the corpus fixture and seeding
command — each already has its own record. None of them is a gap in the path a player walks today, which is
what this list is for.

## 73. Brief — D79: the door a player is told to use, and the door a storyteller needs (2026-12-15)

### 73.1 What §72 found, and what Ari decided

§72.1: the only creation affordance on `/spacemarches/dossier/` makes a dossier with no character
behind it, and the sheet lane is addressed by character — so D77's hand-start lane, real and verified,
had no door a new player could reach.

Asked which way to close it, Ari chose both halves in one slice, and gave the reason. Recorded verbatim:

> 3 - both in one slice, as storytellers will be making dossiers directly (like obsidian.md relations)
> for locations - threats - etc.

That sentence changes the design. **A dossier with no character is not the edge case the code calls it: it
is the object a storyteller makes for a location or a threat** — the narrative-tracking layer this lane
exists to carry. D79 therefore keeps the empty record and puts the character door beside it, rather than
converting the empty record into a character.

### 73.2 What the request assumed that was not true

**The character-first door is not new. It was removed, and this section records where.** At
`spacemarches/services/dossier_service.py:415-425`, `ensure_dossier_for_character` says why it exists:

> A character is provisioned a hub when it comes into being — from a point-buy sheet, a life path, or an
> anonymous draft that will be claimed later — rather than when someone goes looking for a page that does
> not exist yet. The alternative is a flow where an empty dossier has to be created first and the
> character attached to it afterwards, which is where the old "Create New Character Dossier" form came
> from.

D79 restores that form **alongside** the empty record. It is not a reversal of that decision: the
reasoning that removed it assumed every dossier is a character, which is precisely what Ari's storyteller
case denies.

**The empty record's copy is written from the code's point of view.** The template calls it "Discord
intake, or a character with no sheet yet" — two internal cases, and neither of them is "a location".

**Two different objects are called a sheet in one card.** In the hub service, `sheets` means
`GeneratedCharacter` rows (`console["linked_characters"]` is `dossier.generated_characters`); "No
point-buy sheet is linked to this dossier yet" fires when there is no **character**; and `_sheet_entries`
labels any character "Sheet on file" whether or not a `Sheet` row exists. D77's `Sheet` is the server's
row of lines, and a character is the actor a sheet belongs to. Making every player-created character start
without a `Sheet` row turns that conflation into the normal state, so D79 makes the card say which object
it means.

**The owner's door leads away from the server.** `dossier_hub_service.py:395-427` gives an owner whose
character has no sheet `primary_url = sheet_meshnet_url`, "Open in MeshNet" — out to the JS point-buy
builder — while the server's own sheet page (D77: the read-out plus the hand-line editor) is not the
primary anywhere. Both surfaces are real: MeshNet is where a point-buy sheet is **built**, the sheet page
is where a sheet **is** and where a line can be written without MeshNet at all.

### 73.3 The decision

**(a) A character door.** A second form on `/spacemarches/dossier/`, "Start a character", posts to the
same view with an explicit intent. It creates the `GeneratedCharacter` (owner, name, source Point-Buy (v2),
status Draft, empty document) and gives it its hub through `ensure_dossier_for_character` — the helper
written for exactly this — then lands on the new hub.

**No `Sheet` row is created.** D77's invariant stands: a sheet starts from its first written line. A fresh
character's sheet page therefore shows the editor and nothing else, and the card's primary leads there.

**(b) The card's landing target.** For an owner whose character has no `Sheet` row, the sheets card's
primary is that character's sheet page, labelled for what it does, with MeshNet kept as a secondary action;
and the entry's state stops claiming "Sheet on file" when there is none. Whether a character has a sheet is
asked through `sheet_of` — the one resolver, which queries on purpose because `character.sheet` can be a
stale cache (`sheet_entry_service.py:593-602`).

**(c) The empty record keeps its door**, relabelled just enough that the two doors can be told apart. The
full copy pass is the next slice, by Ari's own ordering.

### 73.4 Not in this slice

**A record kind.** Ari's storyteller case implies a location/threat/faction distinction on the dossier,
which is a model change and a migration, and it needs its own brief. The PACKS figure (§72.4), the portal's
silence about characters (§72.3) and the fuller copy pass are the following slice, as chosen.

### 73.5 Pins (six)

1. The character door creates the character **and** its hub, owned by the visitor, and lands on that hub.
2. It creates no `Sheet` row — the state D77's editor is designed for.
3. The empty-record door still creates a dossier with no character behind it.
4. On the hub of an owner whose character has no sheet, the sheets card's primary link is the character's
   sheet page, not MeshNet.
5. That card does not say "Sheet on file" when there is no sheet.
6. Signed out, neither door writes anything.

### 73.6 As built (2026-12-15)

**The code.**

- `spacemarches/views.py` — `dossier_list`'s POST takes an explicit `intent`. `intent=character` creates the
  `GeneratedCharacter` (owner, name, source Point-Buy (v2), status Draft, empty document), gives it its hub
  through `ensure_dossier_for_character`, and redirects to that hub; anything else is the record path,
  unchanged. `_dossier_console_context` now records, per character, `has_sheet` (`sheet_of(ch) is not None`),
  and for the primary character `primary_has_sheet` and `primary_visible`, both read off the same
  `sheet_states` entry.
- `spacemarches/services/dossier_hub_service.py` — `_sheet_instrument` gained `primary_has_sheet` and
  `primary_visible`. Its owner branch is now nested, so every case that existed before behaves exactly as it
  did and **one** case changes: an owner whose primary character has no `Sheet` row but may read it gets that
  character's sheet page as the card's primary ("Start the sheet"), with MeshNet left as an action beside it.
  `_sheet_entries` no longer calls a character with no `Sheet` row "Sheet on file" — its state is the
  summary's concept if there is one, otherwise "No sheet yet".
- `spacemarches/templates/spacemarches/dossier_list.html` — the character door is a panel above the record
  disclosure, with its own field ids so both forms' labels still point at one control each. The disclosure is
  relabelled ("a location, a threat, an intake recruit") and its help no longer points at a "there" that does
  not exist.

**Two corrections made while building it, and one of them was the suite's.**

1. **The first version of the card's new branch ignored the embed service's opinion.** It offered the sheet
   page to a viewer who owns the *dossier* but may not read the *sheet* — exactly the case
   `test_hub_surface.UnclaimedSheetDoorTests.test_a_viewer_who_may_not_read_it_is_offered_no_link` exists for,
   which failed with `'/spacemarches/dossier/i_curi/sheet/1/' unexpectedly found in the following response`.
   The pin was right: the hub links only what the embed service would open. The new branch now requires
   `primary_visible` — that service's answer, read off the same entry the hub already builds.
2. **A copy pin failed for the right reason.** `DossierListFramingTests.test_the_empty_record_path_survives_for_discord_intake`
   looked for "Open an empty record", the label this slice replaced. It was updated in place with the new
   reason recorded where the old claim was, rather than edited away.

**Non-vacuity, measured.** Two one-token mutations, each run and reverted. Making the character branch
unreachable (`== "character"` → `== "no-such-intent"`) fails **4 of the 6** new pins — the two that survive are
the ones about the other door, which is the point of having them. Flipping the card's new condition fails
**exactly pin 4**, the pin written for it. Restored, all six green.

**Numbers, and a hazard found while taking them.** 2050 tests, `--parallel auto`, OK (skipped=1, expected
failures=1), twice. **Serial collects the same 2050 and reports 12 errors the parallel run does not.** This
project's documented invocation is `--parallel auto` (`AGENTS.md`), so the hazard is in running it serially;
I have **not** bisected it, and it is recorded here rather than explained away. The two D79 mutations and the
pin update were all measured under `--parallel auto`.

Reconciling the counts turned up a trap, and then a second one underneath it.

This paragraph first read: *"Reconciling the counts turned up a trap worth keeping: the run that reported
2047 was the run with two failing tests, and the fixed tree reports 2050 — while committed test methods at
HEAD are 2044 plus this slice's 6, which is exactly 2050. So a failing parallel run reports fewer tests than
it collected, and comparing 'Ran N' across a failing run and a passing one means nothing."* **That conclusion
is over-claimed and is withdrawn.**

What is measured: `7e00d93` — *"The portal names the community tile for what it is"*, a **peer session's**
portal change and its new test module — landed on this shared checkout **between my brief (`fae8b7b`) and my
code commit (`c234958`)**, which is the condition `docs/agent-prompt.md` warns about for a reason. So the
2041 and 2047 recorded earlier were taken on trees that peers were also committing to. They are not a clean
series: the gap between 2047 and 2050 may be a failing run under-counting, or peers' tests arriving and going,
and I cannot tell which from here. The under-count is a hypothesis, not a finding.

What holds is the number that is checkable against the tree in front of it: committed test methods at HEAD are
**2044**, this slice adds **6**, and the tree measures **2050**. All of these runs — the two parallel passes,
the serial run, and the error count in it — were taken on a moving tree with a peer committing to it, so none
of them is attributable from here either. **Take the count from the tree, not from the series**: the habits
already say it, and this is the first time in this lane that a peer commit made the series itself the thing
that lied. `makemigrations --check` clean.

### 73.7 What the confirmation walk showed (2026-12-15)

Walked on the dev box against the **dev database**, with the dev server restarted so it carried this slice
(it runs `--noreload`, so the first server kept serving the old code).

- **The door is on the page, and the page reads right.** `/spacemarches/dossier/` renders "Start a character"
  with its copy, the button "Start this character", and the record disclosure relabelled to "Open a record with
  no character behind it (a location, a threat, an intake recruit)".
- **A player with no dossiers posting it** (`newbie`) produced character pk 7 owned by them together with
  dossier pk 7 (302 → `/spacemarches/dossier/nadia-vance/`), **no `Sheet` row**, and a hub answering 200 whose
  counts read "1 sheets".
- **The card leads where it should.** Its primary is "Start the sheet" → `/spacemarches/dossier/nadia-vance/sheet/7/`,
  and that page answers 200 with the editor in it ("Edit this sheet", and the add form's
  `.../sheet/7/line/add/` action). For a character with no sheet that page is the editor and nothing else,
  which is the state D77 designed: the first line written starts the sheet.
- **The entry reads honestly**: "Nadia Vance | No sheet yet | <the sheet page>".

**How the door was exercised, and why it was not driven by the browser.** The automation's `type` answered
`not_found` on that page's field across four attempts, including with refs taken from an observation in the
same cell — so the form was posted through the view with Django's test client **against the same dev
database**, and the rendering was confirmed in the browser. Recorded because "I could not drive it" and "it
does not work" are different facts, and this is the first rather than the second.

**Two warts the walk turned up. Both belong to the copy pass, not to this slice.**

1. **Three labels for one destination.** A character with no sheet now reaches its sheet page from the sheets
   card ("Start the sheet") *and* from two links that were already in the stats section — "Embedded sheet" and
   "the sheet page is where it is edited", because `views.py:1543` already computed `primary_sheet_embed_url`
   for the primary character. The card's primary is the one that was missing; the other two are the ones to
   fold into it.
2. **`State: unscathed (not in the vocabulary)`** — verbatim, on the front page of a brand-new character
   (`spacemarches/templates/spacemarches/dossier_hub.html:68`). Not this slice's code, and **not a code bug**:
   `DEFAULT_CONDITION_SLUG = "unscathed"` (`condition_service.py:51`), the vocabulary lives in
   `NarrativeCondition` rows, and **the dev database has zero of them** — `seed_narrative_conditions` has never
   been run on this box, so `resolve_condition` answers `None` for the code's own default and the template
   prints the parenthetical it prints for any unknown slug. **A deployment that skips that command shows the
   same line on every character**, which is worth knowing before players see it rather than after.

## 74. Brief — D80: the copy pass, and what "Packs" counts (2026-12-15)

### 74.1 What this slice is

Ari's choice after D79: the copy pass, plus the decision the front page's PACKS figure needs. Four copy
defects were named in §72 and §73; reading the files that carry them re-scoped three of the four, and that
re-scoping is the reason this brief exists before the edits rather than instead of them.

### 74.2 What the request assumed that was not true

**§72.5 needs nothing, and its item is withdrawn.** The "(unnamed)" suffix is deliberate and documented:
`sheet_render_service.py:178-182` builds it (`f"{kind} (unnamed …{short})"`) with the reason in the comment
above it, and the sheet page **already prints the explanation** — *"N design(s) on this sheet are stored by
identity and this server cannot name them, so they are shown under a placeholder that says so"*
(`sheet_embed_service.py:810`). "Worth a line of copy now" is already done; what remains is the promotion
verb's, exactly as D74 recorded.

**§72.3 is not a missing link.** The portal already offers the lane: `portal.html:13-14` renders
"Characters ({{ summary.dossier_count }})" and "Saved sheets ({{ summary.generated_character_count }})" — but
behind `{% if user.is_authenticated %}`. So the defect is not navigation. It is that the **public** copy (the
MeshNet tile at `portal.html:22`) pitches building a character and never says what signing in keeps.

**The PACKS number is not wrong. The word is.** `get_ep2_catalog_summary()` already returns **both**
quantities — `pack_count` (`base_qs.values("pack").distinct().count()`, `ep2_service.py:299`) and
`design_packs` (the real `DesignPack` rows with their entry counts) — and the tile picks the first and labels
it "Packs". And `pack` is not a book on the shipped corpus: its values are subject sections —
`active-skills`, `aircraft`, `alis-and-muses`, `apps`, `armor` … (`format_pack_label`'s own docstring example
is "combat-augmentations"). The compendium page **already distinguishes the two**: the select for this field is
labelled "Section / Pack" (`compendium_list.html:54`) while the other says "Design Pack" (line 45).

**The biggest copy defect is one D79 created.** `dossier_list.html:8-13` opens:

> A character and its dossier are the same record: the hub page. Every character brings one with it — from a
> point-buy sheet, a life path, or an anonymous draft you claim on login — **so there is nothing to create
> here first.**

That was true when `ensure_dossier_for_character`'s docstring explained why a character is provisioned its hub
on creation. D79 then put two creation forms on that page. The page's own first sentence now contradicts
the page, and this slice is what fixes it.

### 74.3 The decision

**"Packs" becomes "Sections" wherever it counts `Ep2Entry.pack`.** The number stays — 109 visible on the dev
database — and the word becomes the one the compendium's own control already uses, in the portal tile and in
the compendium's own summary line (`compendium_list.html:10`). Deliberately **not** switching the tile to
`design_packs|length` (6 on the dev database): that is a different fact, and the tile's job is scale — while
"Custom Packs" beside it already points at the design-pack list. The tile then names both things correctly
instead of one thing twice.

**The dossier list's opening paragraph describes the two doors it now has** and stops claiming there is
nothing to create there.

**Its empty state names a door** — "Start a character above" rather than "Create one above", which now has two
candidates.

**The hub's header button drops when the character has no sheet.** For a character with no sheet the hub offers
the sheet page three times: "Embedded sheet" in the header (`dossier_hub.html:82`), "the sheet page is where it
is edited" in the stats prose (line 101), and D79's card primary "Start the sheet". Only the last describes the
state the reader is in, and "embedded" claims a sheet that does not exist. The rule the hub gets is **one door
per state, labelled for that state**; with a sheet, nothing changes.

**One sentence on the public MeshNet tile**: signing in keeps a character here — its own record, a hub, the
sheet, the questionnaires. It says what signing in gives and deliberately does **not** promise that a MeshNet
export lands, because that flow is unverified on this box (§72.6).

### 74.4 Not in this slice

- **A record kind** (location / threat) on the dossier: still its own brief — a model change and a migration.
- The `(unnamed)` placeholder, for the reason in 74.2 — deliberate, and already explained on the page.
- A public **nav** entry to characters: the entry exists for signed-in readers, and whether a stranger should
  be given a link that lands on a login is a product decision rather than a copy fix.

### 74.5 A peer session is editing one of these files

`portal.html` was changed by a peer session in `7e00d93` ("The portal names the community tile for what it
is" — the forums tile renamed to Community). This slice's two portal edits are a word in the compendium tile
and a sentence in the MeshNet tile, both anchored and in different sections. Recorded because, on this shared
checkout, a commit landing between a brief and its code has already happened once (§73.6).

### 74.6 Pins (five)

1. The dossier list does not claim there is nothing to create there, and names both doors.
2. Its empty state names the door it means.
3. The portal's compendium tile labels this quantity "Sections", **and the number it renders is the one
   `get_ep2_catalog_summary()["pack_count"]` returns** — a pin on the answer, not on the text computing it.
4. The hub's header sheet button is absent for a character with no sheet, and present with the same label for
   a character that has one.
5. Signed out, the portal's MeshNet tile carries the sentence — and the tile still does not promise an import.

### 74.7 As built (2026-12-15)

**Four templates, six pins.** `dossier_list.html` now opens with "the hub page, created with the character"
and two doors ("Start a character here", "a record with no character behind it"), and its empty state says
"Start a character above". `portal.html` labels the tile "Sections" while keeping
`ep2_summary.pack_count` — the number is the answer, only the word changed — and its public MeshNet tile adds
one sentence about what signing in keeps. `compendium_list.html` calls the same count "sections" in its
summary line (its two controls were already labelled "Section / Pack" and "Design Pack"). `dossier_hub.html`
gates the header button on `primary_has_sheet and primary_sheet_embed_url`, so a character with no sheet
gets one labelled door, the card's "Start the sheet".

**Non-vacuity was measured, not assumed.** Reversing all four template edits while leaving the new tests in
place fails **5 of the 6** pins. The sixth is `test_a_character_with_a_sheet_keeps_the_header_button` — the
deliberate guard that the state with a sheet did not move.

**One existing pin failed, and it was right.** `test_hub_surface.DossierListFramingTests.
test_the_page_says_a_character_brings_its_hub` asserted "Every character brings one", the exact sentence the
brief retired because it ended "so there is nothing to create here first" (which D79 made false). Updated in
place, with the reason in a comment; the retired clause now has its own pin in `test_copy_pass.py` so it
cannot come back unnoticed. That is the second time in two slices an existing pin has caught copy changing
on purpose — D79's `test_the_empty_record_path_survives_for_discord_intake` was the first. The brief listed
five pins; the hub pin was split into two tests so each state has its own failure message.

**Suite: 2056** under `--parallel auto` (skipped=1, expected failures=1). 2050 at D79 plus these 6. The count
was taken from the tree that ran, not from a series.

**Unbuilt, deliberately (74.4):** a record kind for locations/threats (model change and migration), any
change to the documented `(unnamed)` placeholder, and a public nav entry to characters. The portal file also
carries a peer session's edit from `7e00d93`; this slice's two anchors are in different tiles, and no
conflict occurred.

## 75. Brief — D81: records that can be related (2026-12-15)

### 75.1 What was chosen

Ari chose **relationships first** for the population slice, and named the content source:

> 1 + the pack data being ready to pull from the armok datafiles

The reason relationships come first was recorded in D79:

> storytellers will be making dossiers directly (like obsidian.md relations) for locations - threats - etc.

So this slice adds a **record kind** (a dossier can be a location or a threat, not only a character) and a
**dossier-to-dossier link**. It does **not** import content yet.

### 75.2 What the request assumed that was not true

**There is no existing relation model to extend.** `DossierSection` (models.py:1406),
`DossierTimelineEvent` (1488), `Situation` (1628) and `SituationParticipant` (1717) all hang off a dossier,
but none links two dossiers to each other. The only class with "link" in its name is `DiscordLink`, which is a
login link. This is a new model and a migration, not a field on an existing one.

**`CharacterDossier` has no kind today** (models.py:635-700): the closest thing is `narrative_voice`, which
describes how a writeup is told, not what the record is. Every dossier created so far is a character —
including the "record with no character behind it" door D79 kept for locations and threats. That door
currently creates a `CharacterDossier` with `character_name` used as its title, which is why the record kind
is the first thing this slice needs.

**A relation can leak a secret, so it cannot be a bare join table.** `ClearanceGated` already carries the
protection/secret machinery, and `DossierSection` uses it with `PROTECTION_TARGET_KIND = "dossier_section"`.
A link from a public record to an unclaimed one would publish the second record's name just by existing.

**The Armok datafiles here are not Spacemarches content.** *(Corrected 2026-12-16, marked wrong in place:
the first sentence of the correction is that they are not absent.)* The 15 EP book CSVs in
`C:/Users/ariwi/Projects/ep2e-compendium` (1,100 rows) **are** the first set of datafiles from Armok — Ari,
2026-12-16: *"The CSV's in C:\Users\ariwi\Projects\ep2e-compendium *is* the first set of datafiles from
armok."* This paragraph was written from a premise that did not hold: the set had been found and imported
(D76) before the paragraph claimed the datafiles were not on the box, and §76.4 then repeated that as
"still blocked" for two slices. What survives is the distinction the content lane actually turns on — they
are EP *system* content, not Spacemarches setting content — together with a measurement of what they do and
do not reach (`docs/ep2-content-import.md` §16).

### 75.3 The decision

**`CharacterDossier.record_kind`**, choices `character` (default), `location`, `threat`, with a migration that
backfills every existing row to `character`. The choice list is deliberately short and easy to extend in a
later migration; `character_name` stays the display name for all kinds and is **not** renamed here (that
would touch every form and card in the app for no gain).

**`DossierRelation`**, a `ClearanceGated` model with `source` and `target` FKs to `CharacterDossier`, a
`kind` choice (`related_to` default, plus `located_in`, `threatens`, `ally_of`, `member_of`), `created_by`
(nullable) and `created_at`, unique on `(source, target, kind)`. Typed, with **`related_to` as the one-click
default**: Ari's "like obsidian.md relations" works without picking a type, and a storyteller can say what
the link means when it matters. A duplicate of the same triple is rejected, not silently merged.

**Clearance is judged against the source** — the record whose hub is being read. If the reader may not read
the target, the link renders as an unnamed placeholder ("a record you cannot read"), never as its title.
Adding a relation requires the dossier owner or `roles.runs_the_play_layer(viewer)`, the same gate the play
layer already uses (`views.py:1615`). Removing one requires the same gate.

**The doors.** The character-less record form gets a "Record kind" select (character / location / threat);
the character door keeps creating `character` unchanged, so D79 does not move. The hub gets a "Relations"
section listing links with an add form and a remove button for editors. Targets are picked from a plain
select of dossiers the editor may read — no autocomplete, no graph view.

### 75.4 Deliberately not in this slice

- Any Armok import or Spacemarches content rows: this slice makes the shape and the doors, not the data.
- Tracking / situation state: `Situation` and `DossierTimelineEvent` are untouched.
- A link from a dossier to an `Ep2Entry`: that is the promotion verb's job (D74), a different edge.
- Renaming `character_name`, a graph visualisation, autocomplete, typed links beyond the five above.
- Relations between a dossier and a sheet, or between sheets: D77's addressing rules are unchanged.

### 75.5 Pins (six)

1. After the migration, every pre-existing dossier is `character`.
2. The character door still creates a `character` record (D79's pin, restated here because the model moved).
3. Posting the record door with `record_kind=location` creates a location dossier with that title.
4. An owner and a storyteller can add a relation; an unrelated signed-in player cannot.
5. A reader who may not read the target sees a placeholder instead of its name.
6. A duplicate `(source, target, kind)` is rejected, and a different `kind` between the same pair is allowed.

### 75.6 Check before code

Two decisions in 75.3 are worth a direct "go" or correction before a migration lands: **typed links with a
plain `related_to` default**, and **clearance judged against the source with an unnamed placeholder for an
unreadable target**. Everything else follows from D79 and the existing gates.

### 75.7 As built (2026-12-15)

Ari confirmed both decisions from 75.6: **typed links with a plain `related_to` default**, and **clearance
judged against the source with an unnamed placeholder for an unreadable target**.

**Model and migration.** `CharacterDossier.record_kind` (`character` default, `location`, `threat`) and the new
`DossierRelation(ClearanceGated)` — typed, one-way, unique on `(source, target, kind)` — land together in
`0048_characterdossier_record_kind_dossierrelation`. The AddField default is what backfills existing rows;
no hand-written data migration was needed, and pin 1 pins the default rather than replaying the migration.

**Service and surfaces.** `spacemarches/services/dossier_relation_service.py` holds the one opinion about
who may edit a link (`may_edit_relations`), what a hub may list (`relations_for`), what the add form may name
(`relation_targets_for`), and the two mutations. The storyteller door in `dossier_list` gained a "Record
kind" select and its POST reads it; the character door still creates `character` with no `Sheet` row. The hub
gained a Relations section with an add form and a remove button for the owner or the play layer.

**Seven pins**, one more than the brief listed: the plain default got its own test rather than being folded
into the add-form pin. They are non-vacuous in the ordinary way — during implementation two of them failed
on real mistakes: `from spacemarches import roles` (the module is `spacemarches.services.roles`) and an
`add_relation` that required `kind` instead of defaulting it. Both were fixed; no pin was weakened.

**Suite: 2063** under `--parallel auto` (skipped=1, expected failures=1): 2056 at D80 plus these seven.
`makemigrations --check` is clean.

**Deliberately unbuilt (75.4), restated so it is not read as pending work in this slice:** no Armok import
or Spacemarches content rows; no change to `Situation` or `DossierTimelineEvent`; no dossier-to-`Ep2Entry`
edge (the promotion verb's); no renaming of `character_name`; no graph view, autocomplete, or extra link
kinds. The add form always creates a `none`-clearance relation — the model can carry the other clearance
kinds and `relations_for` honours them, but there is no UI to set them yet.

### 75.8 Confirmation on the dev database (2026-12-15)

Migration `0048` was applied to the dev database (a runtime artifact, untracked). Walked with the test client
against that same database, not against the test one:

- Posting the storyteller door with `record_kind=location` returned 302 to `/spacemarches/dossier/the-sunken-ward/`;
  the record reads back `location` with **no `GeneratedCharacter`** behind it.
- Posting its add form with `kind=located_in` returned 302 back to the same hub.
- The hub answered 200 (23,453 bytes) with a **Relations** section, the rendered label "Located in", the target
  named, and the add form present. One relation in the database: *The Sunken Ward → Nadia Vance | located_in*.

**The browser server on :8811 was not restarted** — it runs `--noreload` and still carries the D79 build, so
the page will not show this slice until it is restarted. Left alone deliberately: another session may be
using it. The sealed-target placeholder was checked by pin 5 in the test database, not walked in a browser.

## 76. Brief — D82: the kind is shown where the record is (2026-12-15)

### 76.1 What this slice is

D81 gave a dossier a `record_kind` and a way to relate records. **Nothing reads it**: grepping the templates
for `record_kind` returns only the `<select>` D81 added, and grepping for `get_record_kind_display` returns
nothing at all. So a location is created correctly and then described as a character on every surface that
tells the reader what they are looking at. This slice is the missing half of D81, not a correction to it.

### 76.2 What rendering the surfaces showed (dev database, 2026-12-15)

*The Sunken Ward* was made a `location` in §75.8. Rendering its list entry and its hub and stripping the tags
gave, verbatim:

- the list card: **"No sheet yet — this character has a hub and nothing built in it."**
  (`dossier_list.html:128`) — a line keyed on `card.sheets`, and no location will ever have a sheet;
- the page: title "Character Dossiers | Spacemarches", H1 "Character Dossiers & Discord Link", the header nav
  link "Characters" (`_spacemarches_header.html:34`), the portal button "Characters (N)" (`portal.html:14`);
- three back-links reading "← All Character Dossiers";
- the hub: **no kind anywhere** in its first 40 non-empty lines;
- the record door's field, at `dossier_list.html:80`, is labelled "Character Name / Callsign" — the same
  label the character door uses at line 55, while the copy immediately above the record door calls the thing
  a record.

### 76.3 The decision

**The kind goes on the shared identity strip** (`_dossier_identity_strip.html`), which the hub *and* the
questionnaire console both include. One edit, both surfaces, and it sits beside Control and provenance, which
are the same kind of fact about a record.

**The character assumption comes out of the copy a location actually hits.** The record door's field is
labelled **"Title"**; the character door keeps "Character Name / Callsign", because there the name really is
a character's. The no-sheet card line stops saying "this character" for non-character kinds and keeps it for
characters. The page title and H1, the nav link, the portal button and the three back-links say **"Dossiers"**
rather than "Character Dossiers" — a page that holds three kinds of record should not be named for one of
them.

**`character_name` is still not renamed** (D81's recorded non-goal, 75.4). It remains the display field for
every kind; only the labels around it stop assuming one.

### 76.4 Not in this slice

- Filtering or grouping the list by kind. A filter is a product decision about how many records a reader
  should have to scan, and this slice is labels.
- Anything to do with the questionnaire, the census, or the sheets: those stay character-only instruments,
  which is what their own copy already says.
- The Armok content import. **Not blocked** (corrected 2026-12-16): the datafiles are the compendium CSVs
  already imported in D76 (§75.2); the categories the model lacks are mapped on the way in, not refused
  (`ep2_corpus_service.CATEGORY_MAP`), so nothing needs widening. The lifepath material — the seven words
  `REFUSED_CATEGORIES` refuses on purpose — is Ari's own later pass, sourced from Character options rather
  than the core book.

### 76.5 Pins (five)

1. The list page's title and H1 say "Dossiers", not "Character Dossiers", and the Discord door is still on it.
2. The record door labels its field "Title" while the character door still labels its own "Character Name /
   Callsign" — both asserted, so neither can quietly become the other.
3. A location's card shows its kind and does **not** say "this character"; a character's card still does.
4. The identity strip shows the kind, asserted on the hub **and** on the questionnaire console, because that
   strip is shared by both and a one-surface pin would not notice it leaving one of them.
5. The back-links read "All Dossiers".

### 76.6 A peer session's file

`portal.html` carries a peer's edit from `7e00d93` and a D80 edit of mine. This slice changes one label in it
("Characters (N)" → "Dossiers (N)"), anchored on the line itself and in a different tile from either.

### 76.7 As built (2026-12-15)

**Seven templates, six pins, no model or migration change.** The kind now appears on the shared identity
strip (`_dossier_identity_strip.html`), which is the one place the hub and the questionnaire console both
include. `dossier_list.html` shows it as a per-card badge, labels the record door's field **"Title"** (the
character door keeps "Character Name / Callsign"), and its no-sheet line says "this record" for non-character
kinds while keeping "this character" for characters. The page's title and H1, the header nav link, the census
button, the portal button and the two back-links say "Dossiers" instead of "Character Dossiers".

**Non-vacuity measured.** Reversing the seven template edits while leaving the new tests in place fails
**5 of the 6** pins; the sixth is the deliberate guard that a character's card still says "this character".

**Suite: 2069** under `--parallel auto` (skipped=1, expected failures=1): 2063 at D81 plus these six.

**One file here is a peer's neighbourhood.** `portal.html` carries a peer's edit from `7e00d93` and a D80
edit of mine; this slice changes exactly one label in it, anchored on its own line and in a different tile
from either. Recorded because a third session's edit landing between a brief and its code has already
happened once on this checkout (§73.6).

**Not built (76.4):** filtering or grouping the list by kind — a product decision about how many records a
reader should scan, not a label — and anything to the questionnaire, the census or the sheets, which stay
character-only instruments.

## 77. Brief and as-built — D83: the hub's copy stops assuming a character (2026-12-15)

### 77.1 What this slice is

D82 put the kind on the page. The hub's copy still called every record a character. Rendering a location's
hub — the record §75.8 created — and grepping it found **thirteen** strings: eight in
`spacemarches/services/dossier_hub_service.py` (the questionnaire summary, the census action label and its
empty note, the lifepath summary, its action label and its empty note, the rail summary, and the sheets
summary) and five in `dossier_hub.html` (the "Explorations of this character" eyebrow, the holding-cell
paragraph, the hardcoded "Start a census for this character" button, the planned-interview paragraph, and
"Where this character has been").

### 77.2 The decision, and the signal it turns on

One statement decides all thirteen: whether the record **is a character**, read from `record_kind` — not
from whether a `GeneratedCharacter` row exists yet.

**The first version of this slice asked after the character row, and an existing pin caught it.**
`test_dossier_lifepath.test_a_character_with_no_walkthrough_says_so` builds a bare
`CharacterDossier.objects.create(...)`: default kind, no character row, and a name that says what it is
about. Under the row-based rule its copy changed to "this record" and the pin failed. The pin was right and
the rule was wrong: the kind is the declared identity D81 and D82 established, and the row is one fact about
it. So a record made by the model reads as a character from the moment it exists, and a location or a threat
never does. The pin was left exactly as it was, and a new one records the distinction.

### 77.3 What changed

`_questionnaire_instrument`, `_census_instrument`, `_lifepath_instrument`, `_rail_instrument` and
`_sheet_instrument` each take `is_character_record: bool = True` — defaulted, so no caller outside the hub
moves — and `build_dossier_hub` passes it. The hub template reads one context noun, `record_noun`
("character" / "record"), for its five strings. The instruments stay **on offer** for a location: they are
per-record, and hiding them would be a product decision rather than a copy fix.

### 77.4 Acceptance, measured on the dev database

A location's hub now carries **0** occurrences of "this character", 0 of "the character stays", 0 of "same
character" and 0 of "character's path", with "this record" rendering 9 times. A character's hub keeps 8
occurrences of "this character". The tests agree with the render: 5 new pins, every existing pin untouched.

### 77.5 As built

Five pins in `spacemarches/test_hub_copy_for_a_record.py`, including the one that documents the signal.
Suite **2074** under `--parallel auto` (skipped=1, expected failures=1): 2069 at D82 plus five.

### 77.6 Not in this slice

The strings that are about a *sheet* rather than about a record stay as they are — `dossier_hub.html:17`'s
JSON placeholder copy ("MeshNet renders the character's numbers here…"), which only appears when a sheet
exists, and a sheet belongs to a character. Hiding the character instruments from a non-character record,
and filtering the list by kind, remain unbuilt.

## 78. Brief and as-built — the serial suite's fourteen errors, run to ground (2026-12-15)

### 78.1 What was standing

A note carried for several sessions: *"Serial run reports 12 errors not seen in parallel — still
unbisected."* It was carried as a test-quality question, which is what it turned out to be, but not the
way the note assumed.

### 78.2 The measurement

A full serial run of the D81 tree: `Ran 2063 tests in 564.199s`, **FAILED (errors=14, skipped=1, expected
failures=1)**. Fourteen, not twelve — the count in the note was itself stale, which is the hazard §73.6
records from the other direction: the count series is not a source, the tree that ran is.

### 78.3 What the errors were

All fourteen sat in **one module**, `spacemarches/test_hex_submission.py`, in six of its classes, and all
fourteen had the same shape:

```
ValueError: Content-Type header is "text/html; charset=utf-8", not "application/json"
```

raised from the module's own helper, `post_json` (line 36), on `response.json()`. The API had answered
HTML where the tests expect JSON.

### 78.4 The cause

The serial run's log carries **15 `Throttled` warnings**, 13 of them
`POST /spacemarches/api/hex/<code>/submissions/` — one per failing test — and one
`GET /spacemarches/api/meshnet/packs/`.

`ApiThrottleMiddleware` (`deadletter_mailproject/middleware.py:75`) counts requests through
`letters.ratelimit.check_rate_limit`, keyed per authenticated user or per IP, and pairs a burst ceiling
(120 requests / 60s) with a sustained one (1200 / 3600s). Those counters live in Django's **cache**, and
`CACHES` is `LocMemCache` — per process, and outliving every test. A test database rolls back; a process
cache does not.

So the endpoint answered its 429 page, whose body is the rendered `429.html` with
`Content-Type: text/html`, exactly where an authenticated POST expected JSON. The helper then raised
instead of reporting the API's answer, which is why fourteen tests that are about rulings, ratings,
withdrawal and evidence all failed as one error type and none of them was about what its name says.

**Why `--parallel auto` never saw it.** Each worker process holds its own cache and runs a fraction of the
run's traffic, so no worker ever spends the budget. One process running 2063 tests does. This is the
inverse of the §73.6 lesson: there, a parallel count lied about the tree; here, a parallel *green* hid a
serial red, and for the same underlying reason — the run environment is part of the measurement.

**What it was not.** Not one polluting module. Measured in isolation and in pairs, all green:

| run | result |
|---|---|
| `spacemarches.test_hex_submission` alone | 75 tests, OK |
| + `letters.test_screening_and_ratelimit` | 84 tests, OK |
| + `accounts.test_hardening` | 84 tests, OK |
| + `accounts.test_registration` | 82 tests, OK |
| + `spacemarches.test_api_caching` | 82 tests, OK |

The budget is spent by the *volume* of a whole run, not by any one predecessor, which is why five
sessions of bisecting by module found nothing.

### 78.5 The fix

The repository's own idiom, given a name. `SubmissionTestCase._clear_throttle_budget()` calls
`cache.clear()` at the top of `setUp` — the same thing `spacemarches/test_api_caching.py` already did,
for the same reason — and the four sibling modules that POST to the same endpoint
(`test_hex_claim_evidence`, `test_hex_duplicate_evidence`, `test_hex_ruling_reason`, `test_hex_unclaim`)
clear it in their fixtures with one line pointing back at the reason.

### 78.6 The pins, and their non-vacuity

`ThrottleBudgetTests` in `spacemarches/test_hex_submission.py`, two pins:

- `test_the_fixture_clears_counters_a_previous_test_left_spent` — spends both of a user's counters, runs
  the guard, asserts the keys are gone. This is the pin that fails if the guard is removed.
- `test_a_spent_budget_is_what_the_helpers_json_call_dies_on` — with the burst counter spent, the POST
  answers **429** and `Content-Type: text/html`. This pins the *mechanism*, not the guard, so it is
  expected to survive the guard's removal.

Non-vacuity, measured: with the guard's body replaced by `pass`, pin 1 fails
(`AssertionError: 1000000 is not None`) and pin 2 passes. Both halves of that are correct.

### 78.7 The measurement after

| run | before | after |
|---|---|---|
| serial, whole suite | `Ran 2063 tests`, **FAILED (errors=14)** | `Ran 2076 tests in 478.498s`, **OK** (skipped=1, expected failures=1) |
| `--parallel auto` | 2069 tests, OK | 2076 tests in 56.902s, OK |
| `Throttled` lines in the log | 15 | 2 |

The two surviving throttle warnings are tests that test the throttle, which is what should happen. Suite
**2076** = 2074 at D83 plus the two pins.

### 78.8 Not fixed

- **The accumulation itself.** Any test that speaks to a throttled API path can still meet a budget spent
  by the tests before it. Today's guard is per fixture, in the five modules known to POST to the hex
  endpoints — the module that failed, and its four siblings.
- **The MeshNet evidence.** The same log shows `GET /spacemarches/api/meshnet/packs/` throttled, so
  MeshNet's tests can meet this too. That module was not touched, because it did not fail and fixing it
  would be a guess about which test needed the budget.
- **A green `--parallel` is still not evidence of a green serial run** for anything that touches
  process-wide state — the cache today, and whatever else is found next.

## 79. Walked again — the record kinds on the dev database, after D79–D83 (2026-12-15)

### 79.1 What this is

§72 walked the player's path and produced the gap list that D79 and D80 worked through. This is the same
walk, run again over the surfaces D79–D83 changed, with all three record kinds live, to see what a player
and a storyteller now see and what still cannot be done. Rendered through Django's test client against the
dev database (no dev server restart), not read off the templates.

The records walked: **Curi**, **Blank**, **Test Recruit**, **Nadia Vance** (all `character`), **The Sunken
Ward** (`location`, `located_in` Nadia Vance), and — created for this walk — **The Hollow Choir**
(`threat`, dossier pk 9).

### 79.2 What now reads correctly, per kind

D83's rule holds in the live render, on both non-character kinds and not just on the fixtures:

| the page says | a character | a location | a threat |
|---|---|---|---|
| "Explorations of this record" / "…of this character" | character | record | record |
| "the questions that narrativize what this record is" | character | record | record |
| "No census has been started for this record yet." | character | record | record |
| "Start a census for this record" | character | record | record |
| "The record's path through its scenarios" | character | record | record |
| the no-sheet card line | "this character has a hub…" | "this record has a hub…" | "this record has a hub…" |
| the kind, on the card and the hub strip | "Kind: Character" | "Kind: Location" | "Kind: Threat" |

And the one door that *could* have been wrong is not: a sheetless location's sheets card says **"Sheets
belong to characters, and no character stands behind this record yet"**, with no "Start the sheet" link
(`grep` count 0 for it on that page). D83 kept every instrument on offer and that card is the reason it can:
the instrument that cannot apply explains itself instead of being hidden.

The relations section is live too: **The Sunken Ward → Located in → Nadia Vance**, with the add form
offering the other five records and the five link kinds, and "Protection & Review" (None / Secret / ST-Only)
sitting on the record.

### 79.3 Two errors the walk made, recorded

- The list URL is `/spacemarches/dossier/` — singular, under a page renamed "Dossiers" (D82). The plural
  `/spacemarches/dossiers/` is a 404, which the first walk hit and reported as a missing page. The rename
  was copy; the URL was deliberately left alone.
- The threat was created with `narrative_voice="first_person"`, and its hub then showed the raw
  `first_person` where the location showed "First-person agent log". That is not a defect:
  `VOICE_FIRST_PERSON` is `"FIRST_PERSON"`, and `get_narrative_voice_display()` returns the raw value for a
  value outside the choices. `objects.create()` does not validate choices — the wrong literal was written
  silently. The row was corrected in place; the lesson is a fixture lesson, not a code one.

### 79.4 The gap list, worst first

**79.4.1 — The list cannot be read by kind.** With five records the list is already a flat newest-first
column: Threat, Location, Character, Character. Kind is visible per card (D82) but there is no grouping,
no filter, and no sort by it, so "show me the locations" is a read of every card. This is the one that
bites the moment a pack is populated, and it is the gap D82 deliberately deferred: a product decision, not
a label. It needs a decision before code — grouping by kind on the page, a filter control, or both.

**79.4.2 — Relations are rendered as if they ran one way only.** ~~The hub renders what a record points *at*
(outgoing).~~ **Corrected 2026-12-15 by §81.2, which is what the code says it is:** `relations_for` already queries
both directions and flags `outgoing`. The walk read a hub whose only link was its own, so every row it saw was
outgoing. What is actually missing is the *rendering*: on the target's page the same row reads "Located in Nadia
Vance / The Sunken Ward" — the verb in front of the host's own name, the other record dangling after it, and the
fact reversed. D85 (§81) states the direction, groups the two ends, and decides who may remove a link.

**79.4.3 — The add form cannot seal a link, and does not say what it is linking to.** The target select
lists display names only, so two records sharing a name would be indistinguishable, and the link can only
be made public: the model carries the full clearance vocabulary, `relations_for` honours it, and the form
offers none of it. Deliberately left out of D81 (a relation is not a bare join table, and the gate is
judged against the source), but it is the difference between populating relationships and populating
*public* relationships.

**79.4.4 — "0 BIO files" is jargon in a count row.** The chip row reads `0 sheets · 0 censuses · 0 BIO
files · 0 hidden sub-sheets · 0 rail entries`. Low severity, pure copy, same family as §74's "PACKS".

**79.4.5 — A location and a threat are asked for a Narrative Voice.** Both doors, and the hub strip, carry
"First-person agent log / Omniscient institutional dossier". For a location this may be exactly right (the
ward's own log) or it may be character language leaking into a record that has no voice. A question for the
user, not a defect.

### 79.5 Still unverified

§72.6 — the MeshNet editor's mount on a real point-buy or lifepath export — remains unproven on this box,
for the reason recorded there: the seven production `dossier_export` files are unfetched and there is no
Discord app. Nothing in this walk touched it.

### 79.6 The dev database after the walk

Dossier pk 9, **The Hollow Choir**, `threat`, owner `newbie`, no character and no sheet — the third kind,
for the next walk or the next slice to use. Its voice was corrected to `FIRST_PERSON` in place.

## 80. Brief — D84: the dossier list, read by kind (2026-12-15)

### 80.1 The ask, and what prompted it

§79.4.1. With five records across three kinds the list is already a flat newest-first column — Threat,
Location, Character, Character — and the kind is on every card (D82), so the information is there; what is
missing is a way to read *by* it. §76.7 recorded grouping and filtering as **deliberately not built**: "a
product decision, not a label". This section is where that decision gets made.

### 80.2 What is true today, measured

- `dossier_list` (`spacemarches/views.py:1186`) — the GET is
  `CharacterDossier.objects.filter(user=request.user).order_by("-updated_at")` (lines 1236–1240): every
  record the owner has, ordered by **`updated_at`**, with no pagination, no filter, no grouping, and no
  mention of `record_kind` in the query at all.
- An admin additionally gets `gm_dossier_cards` (line 1253): every *other* dossier — unowned, or another
  user's — in the same order, rendered as "GM / Admin Roster (N)" (`dossier_list.html:148`).
- The template is 175 lines: the Discord link panel and two create forms, then "Your Active Dossiers
  ({{ dossier_cards|length }})" (line 103), the card loop, then the roster.
- Kind reaches the page only per card: `{{ card.dossier.get_record_kind_display }}` (line 112), plus the
  no-sheet line that branches on it (line 129). `record_kind_choices` is in the context and drives the
  record door's select; the POST reads it at `views.py:1222`.
- Three kinds, a fixed enum. `record_kind` is not indexed, and the query is already narrowed to one owner,
  so either shape below is cheap at these sizes.

### 80.3 What the ask assumes that is not true

1. **It is not a browsing list.** It is the owner's workspace: the create forms, the Discord link panel and
   the GM roster all live on it. Whatever is built must not make it read like a public directory.
2. **There is no public dossier list to browse.** This page is the list, it is `@login_required`, and it is
   scoped to the owner. The closest thing to a directory is the admin roster, and it is admin-only.
3. **"Newest first" is `updated_at`, not creation.** A lens has to keep that ordering inside itself, or the
   storyteller loses the record they just touched.
4. **Kind may not be the axis a storyteller wants** for locations and threats — clearance, or what points
   at them, may matter more. Kind is the axis that is *already labelled and already populated*, which is
   why it is the cheap one and the right first cut.
5. **The heading's number is `|length` of what is shown.** The moment a lens exists, a heading that still
   says "Your Active Dossiers (5)" over three cards is the §78 defect again — copy disagreeing with the
   page it sits on.

### 80.4 Three ways to build it

**A — a kind lens.** One mechanism: `?kind=character|location|threat`; absent or unknown means all. A tab
strip above the list, `.filter(record_kind=...)` on the queryset, the heading naming the lens and its count
("Your Active Dossiers — 3 locations of 5"), and an empty lens offering the door that creates one of that
kind. *Pros:* survives a populated pack; linkable and bookmarkable; one mechanism covers both lists; the
empty state becomes somewhere to work. *Cons:* one click to see everything at once; a vague tab can make
records look missing, so the active lens has to be unmistakable.

**B — grouping on the page.** "Your Active Dossiers" becomes up to three sections with their own counts.
*Pros:* the census at a glance, no clicks, no URL state. *Cons:* past a dozen records the last group is
twenty-five cards down; empty kinds have to be shown or hidden, which is another decision; and the GM
roster doubles it.

**C — both.** Tabs that select a kind and sections inside it: two mechanisms saying the same thing, and two
things to keep honest. Only if A proves insufficient.

**Recommended: A.** It is the one that survives the volume the population work is about to create, and its
real cost is copy — the heading, the tabs, the empty state — which is where this project keeps finding its
defects. B is the right answer only if the census matters more than the reading.

### 80.5 Acceptance criteria, whichever is chosen

1. The set shown is exactly the owner's records of the chosen kind, ordered `-updated_at`; an absent or
   unknown lens shows all of them. *Pin:* the query result per kind, with ordering asserted through
   `updated_at` rather than insertion order.
2. The heading states the lens and the number shown, and that number equals the cards rendered. *Pin:* the
   heading against `len(resp.context["dossier_cards"])` — asserting the answer, not the template's text.
3. An empty lens says so **and** carries the door that creates a record of that kind — the D79 rule that an
   empty state owns its own action.
4. The GM roster's behaviour is decided rather than implicit: the lens applies to it too, or it is exempt
   and says so.
5. Non-vacuity measured: make the mechanism ignore `kind` and pins 1–3 must fail.
6. No model change is expected (a view and a template), so `makemigrations --check` stays clean.

### 80.6 Out of scope

A public or browsable dossier directory. Sorting or clearing by anything else — clearance, relations, last
touched: §79.4.2 and §79.4.3 own the relation side. Pagination: at the sizes an owner has, a lens is the
cheaper first cut, and a list that outgrows one page is its own slice. Renaming the URL, the enum, or the
page title.

### 80.7 What this needs from you

Two decisions. **A, B or C** — and for A or B, whether the lens also applies to the GM / Admin roster.
(Recommended yes, one mechanism: a storyteller with two hundred records has the larger problem, and an
exempt list would have to say why it is exempt.)

### 80.8 The decision

Ari, 2026-12-15, verbatim: **"C - Both, so that we can have the larger categories/sections - and then
the subcategorizations (like filtering letters on a census)"** — and, on the roster, **"Decide when we
see it"**.

Read as an order: the sections are the outer division and the sub-categorization sits *inside* them, with
the letter strip of an index named as the example. So C is built as **one mechanism rather than two** —
sections by record kind, and one letter lens for the page — not as tabs plus sections, which would have
been two ways of saying the same thing and two things to keep honest. The GM / Admin roster is untouched
and its behaviour stays an open decision.

### 80.9 As built

- **`spacemarches/services/dossier_index_service.py`** — `index_letter(title)`, `index_letters(cards)`
  and `dossier_sections(cards, letter=None)`. Pure functions over cards the view has already fetched, so
  the reading can be pinned without a request and the view stays a query and a template.
- **`dossier_list`** (`spacemarches/views.py:1187`) — takes a one-character `?letter=`, upper-cases it, and
  hands the template the sections, the strip's letters and the number shown. A longer value is ignored
  rather than treated as a prefix: a reader typing more is asking for something the index cannot answer,
  so the page shows everything rather than nothing.
- **`dossier_list.html`** — a heading per section carrying "shown of held", the "Filed under" strip (the
  letter being read is marked instead of linking to itself; `#` is URL-encoded, since a raw `#` would end
  the URL rather than be its query value), and three empty states: a section the lens emptied names what
  it held and offers the whole list back, and a section the owner holds nothing in carries that kind's
  door — "No characters yet. Start a character above — its hub comes with it." keeps D80's sentence, and
  the record door is named with the Record kind to set.
- **`_dossier_list_card.html`** — the owner's card extracted so the section loop stays a loop. The GM
  roster keeps its own card: it shows who controls the record and links by pk, so it is not this card.

Measured on the dev database, owner `newbie`, four records. **All:** Character 2, Location 1, Threat 1,
strip `H N S T`. **`?letter=s`:** Location 1 — The Sunken Ward — while Characters reports "0 of 2" and
Threat "0 of 1", each offering the list back. **`?letter=y`:** nothing shown, every section still
reporting what it held. The article peel is visible in the strip itself: *The Sunken Ward* is an S and
*The Hollow Choir* an H.

Suite **2091** (2076 at §79 plus 15 pins): `--parallel auto` 71.0s and serial 765.3s, both OK (skipped=1,
expected failures=1), `Throttled` warnings still 2. Non-vacuity measured: make the view ignore the lens and
5 pins fail; make `dossier_sections` stop grouping and 2 fail with 9 errors. `makemigrations --check`
clean — no model change, as the brief predicted.

Three errors of mine, recorded. Two of the new pins asserted my own wrong expectations before the code was
right: *The Hollow Choir* is an H once the article is peeled, and the active letter is **not** a link to
itself. The third is a process error worth keeping: the non-vacuity measurement restored `views.py` from a
backup taken *before* the slice, which silently wiped the view half of it — **a restore point has to be the
thing you want back, not the thing you started from.** The suite caught it as 7 failures and 9 errors in
the full run, which is exactly what a full run is for.

The roster could not be seen from `newbie`, who is not an admin: `gm_dossier_cards` renders only for a
staff or ST viewer. It was left exactly as it was.

## 81. Brief — D85: a link states which way it runs, and who may take it away (2026-12-15)

### 81.1 What prompted it, and a correction to it

§79.4.2 recorded: *"Relations are written but only read one way … The model carries
`incoming_relations` and the clearance gate applies to both directions, but no page shows 'who is here'."*
**That is wrong, and it is wrong in the direction that matters.** D81's `relations_for`
(`spacemarches/services/dossier_relation_service.py:32`) already queries both ways —
`Q(source=dossier) | Q(target=dossier)` — and sets `outgoing` on every row. The walk that produced
§79.4.2 read the *location's* hub, where the only relation in the dev database is one the location
owns, so every row it saw happened to be outgoing. The gap is not the query. It is the rendering.

### 81.2 The defect, measured

The dev database holds one link: **The Sunken Ward — Located in → Nadia Vance**. Rendered on the
*source's* hub it reads:

```
The Sunken Ward Located in  Nadia Vance
```

Rendered on the *target's* hub — Nadia's page — the same row reads:

```
Located in Nadia Vance
The Sunken Ward
```

which is not a sentence about the relation at all: the verb has been put in front of the **host page's
own name**, and the other record dangles after it. The template's branch
(`dossier_hub.html:305`) is:

```django
{% if item.outgoing %}{{ dossier.character_name }} {{ item.kind_label }}{% else %}{{ item.kind_label }} {{ dossier.character_name }}{% endif %}
```

It interpolates the host's name for the outgoing case and then swaps the order for the incoming one,
without ever saying which end is which. A reader on the target's page is told the opposite of the fact.

### 81.3 What is unpinned, and therefore undecided

D81's seven pins cover the kinds, the two doors, adding (owner and ST yes, stranger no), the unnamed
placeholder for an unreadable target, duplicates, and the default kind. **Nothing pins the direction,
and nothing pins who may remove a link.** The second of those has been decided two different ways:
D81's brief says *"adding and removing require the owner or `runs_the_play_layer`"* of the source, while
`remove_relation` checks `may_edit_relations(dossier)` — the **page's** record. So today either end's
owner can delete a link, and the target's owner can delete a claim the source's owner authored. That is
a defensible rule and an undocumented one; this brief decides it rather than leaving it to whichever end
happens to be rendered.

### 81.4 The shape

**Rendering: one rule, both directions, and the host end is never named.** Every row reads
`source → kind → target`, with this page's own end elided to "this record":

- on the source's hub: `this record → Located in → Nadia Vance`
- on the target's hub: `The Sunken Ward → Located in → this record`

The panel keeps its heading and its add form, and inside it the rows are grouped the way D84 grouped
the list — a labelled division is cheap and cannot be misread:

- **"This record points at"** — the links this record owns.
- **"Points at this record"** — the links someone else owns that name this one.

Each group appears only when it has rows; a record with neither keeps today's "No links on this record
yet."

*The road not taken:* one mixed list with a per-row arrow and no group headings. Smaller diff, but a
mixed list makes the reader notice which way each row runs, which is exactly what failed here.

**Removal: the linking record's owner, or the play layer.** `remove_relation` checks
`may_edit_relations(relation.source, viewer)` instead of the page's record, and each row carries its own
`may_remove` so the control is offered only where it will work. **This is a deliberate tightening**, and
the argument for the other rule is real: a target's owner might want to stop being pointed at. It is not
taken because a link is a claim the *linking* record's owner authored — a player must not be able to
delete the world's statement that their character is missing from the Sunken Ward — and because D81
already recorded the source-side rule. A target's remedy is the link's own clearance, the record's
protection, or the play layer, all of which exist.

Clearance is untouched: the source gates who sees the link and each end gates its own name, so an
unreadable source is still "a record you cannot read" with no link and no title.

### 81.5 Acceptance criteria

1. On the target's hub, an incoming row names the other record **before** the verb and says the far end
   is this record; on the source's hub the row says the same thing the other way round. *Pin:* the
   visible sentence, tags stripped, in order — `The Sunken Ward → Located in → this record` and
   `this record → Located in → Nadia Vance`.
2. Neither page renders the retired fragment `Located in Nadia Vance` followed by the other name — the
   order that told the target's reader the opposite.
3. Each group's heading appears only when that group has rows, and a record with no links at all keeps
   its "No links on this record yet."
4. The Remove control is offered to the **source's** owner (and to the play layer) and not to the
   target's owner; a POST by the target's owner is a 404 rather than a silent deletion. *Pin:* both
   ends, with the row still present after the refused attempt.
5. An unreadable source reads "a record you cannot read" on the target's hub, with no link and no title.
6. Non-vacuity measured: reverse the row rendering and 1–2 fail; reverse the removal check and 4 fails.

### 81.6 Out of scope

The link's clearance *form* (§79.4.3 — the model carries the vocabulary, the add form still makes
`none`), the target select showing each candidate's kind, and any reciprocal or mirrored relation: a
link stays one-way in the model, and both ends reading it is a view of one arrow, not two arrows.

### 81.7 As built

**The service** (`spacemarches/services/dossier_relation_service.py`) — every row now carries
`may_remove`, computed as `may_edit_relations(rel.source, viewer)`, and `remove_relation` checks the
**linking** record's owner or the play layer rather than the page's record. The docstring says why: a link
is a claim the source authored, so the end it points at may not delete it, and that end's remedy is the
link's clearance, the record's protection, or the play layer.

**The view** (`_dossier_console_context`) — `relations_for` is called once into `relation_rows`, and the
panel is handed `outgoing_relations` and `incoming_relations` split from it, so the template never has to
work out which end of a sentence it is looking at. `relations` is unchanged for the existing pins.

**The panel** (`dossier_hub.html`) — rows read `source → kind → target` with this page's end elided to
"this record", grouped under "This record points at" and "Points at this record", each group rendered only
when it has rows. The remove control moved to `_dossier_relation_remove.html`, gated on `item.may_remove`,
so the two groups share one gate and cannot drift apart.

**Measured on the dev database**, whose one link is The Sunken Ward → Located in → Nadia Vance:

| page | reads | control | retired fragment |
|---|---|---|---|
| The Sunken Ward (source) | "This record points at — this record → Located in → Nadia Vance" | offered | absent |
| Nadia Vance (target) | "Points at this record — The Sunken Ward → Located in → this record" | not offered | absent |

**Suite 2098** (2091 at D84 plus 7 pins — the seventh added after the first measurement, because the walk found a gap the first six did not cover). Non-vacuity measured four ways: revert the panel's rendering and
3 pins fail; revert the removal check to the page's record and 1 fails; force `may_remove` true for every
viewer and the target's absence pin fails; force it false and the two presence pins fail.

**Two mistakes of mine, and the one that matters.** The first is mechanical: a patch written with index
arithmetic against the wrong anchor moved the assignment into `dossier_list`, where `dossier` is not even a
name — repaired by restoring the pre-patch `views.py` and using two exact anchors instead. The second is
the instructive one. **The first version of the absence pin was vacuous twice over**: it searched the
rendered page for `relation_pk=`, which is a URL *parameter name* and appears in no Django path, and it
searched the *tag-stripped* text, where no URL survives at all. It passed on both ends of a link, and would
have passed with the gate removed. **The walk found it, not the suite** — the page rendered the control for
the source's owner and the assertion had never asked. The pins now assert on the path the form actually
posts to, from both ends, and the helper hands back the markup *and* the visible text so a check for a
sentence cannot be run against a URL and vice versa.

### 82 The link's own seal: D86 brief

§79.4.3 said the relation add form "can't seal a link / lists targets by name only". Both halves are
true, and the first one is not the shape the note implies.

#### 82.1 What the request assumed that is not true

**Assumed: the model has no clearance on a link, so the form has nowhere to put it.**
Not so. `DossierRelation` inherits `ClearanceGated` (models.py:1423) and carries the whole vocabulary —
`clearance_kind`, `required_rep_network`/`required_rep_value`, `secret_puzzle_prompt`/
`secret_answer_hash`. D81 built the model and the *reading* rule: `relations_for` drops any link whose
clearance is not `none` unless the viewer may edit the source. The gap is one function wide —
`add_relation` (service, line ~78) writes `source`, `target`, `kind`, `created_by` and never
`clearance_kind`, so **every link made through the interface is open**, and there is no update path
anywhere: a link's clearance can be written once, at birth, and never changed. The slice is therefore
not "add a field to a form"; it is **"give a link a seal at birth"** — and, because a link can never be
re-sealed afterwards, the moment of creation is the only moment the storyteller has.

**Assumed: sealing a link hides it from the play layer.**
Not so, and it matters. The reading rule judges the link against the **source**: a sealed link stays
visible to the source's owner and to the play layer (`may_edit_relations(rel.source, viewer)`), and is
dropped for everyone else — **including the record it points at.** So a sealed link is invisible on the
target's own hub, to the target's own owner. Combined with D85, that means a sealed link cannot be
removed by the person it points at, and cannot be seen by them either: it becomes the source's private
claim. That is coherent with D85's rule (the target never owns the link) but it is a policy statement,
not an accident, and §79.4.3 did not say it out loud.

**Assumed: the target list has nothing to show but names.**
It has a kind. `CharacterDossier.record_kind` is `character` / `location` / `threat` (D83, D84), and the
rest of the interface already shows it as a badge. The select shows `character_name` alone, so "The
Sunken Ward" and "Nadia Vance" are indistinguishable in the one place where the difference decides
whether the link means anything.

**Assumed: the whole clearance vocabulary is available on a link.**
Two of the five tiers can be chosen without collecting anything else: `none` and `st_only`. The other
three need input the add form cannot take — `rep` needs a reputation network and a score, `secret`
needs a plaintext answer to hash. **D86 offers the two, and the other three are deliberately not built
here**: a `rep` link with no score is a link nobody but the owner can clear, and a `secret` link needs
an answer, a hash and a public prompt — three fields and a hashing rule, which is a slice of its own.

#### 82.2 What D86 does

1. **The add form offers a seal**: a third select with "Open (anyone who can read this record)" and
   "Storyteller only (the record it points at will not see it)". `add_relation` takes `clearance_kind`,
   validates it against `CLEARANCE_CHOICES` exactly as it validates `kind` — an unknown value falls
   back to `CLEARANCE_NONE` — and writes it.
2. **Each candidate target is labelled with its kind**, so the select reads "The Sunken Ward —
   Location", "Nadia Vance — Character".
3. **The empty line stops telling a lie.** With a sealed link in the data, the target's hub would read
   "No links on this record yet." — which is false: there is a link, and the reader is not allowed to see
   it. The line becomes "No links you can see on this record yet." when the record has links that are
   hidden from the reader, and stays as it is when there are none at all. The service therefore has to
   report the hidden count, not just the visible rows.
4. **The duplicate refusal becomes visible.** Today `dossier_relation_add` catches `ValueError` and
   redirects with nothing said — the user presses "Add link" and the page looks the same. A link that
   already exists (the same triple) now says so, on the page the redirect lands on.

#### 82.3 What D86 does not do

- **No editing of an existing link.** A sealed link cannot be unsealed from the interface; the only
  change available is deleting it and making it again. Deliberate: editing a link's kind, its target or
  its seal after the fact is a different surface, and the D85 rule (the source's owner owns the link)
  has to be read into it first.
- **No `rep` / `secret` / `rep_or_secret` tiers**, for the reason in §82.1.
- **No reciprocating.** A link stays one-way in the model; a "mirror" would be a second row, and D85
  already decided what a link says and who owns it.
- **No change to how a link is read.** D81's rule (the source gates the link, each target gates its own
  name) is D86's premise, not its subject.

#### 82.4 Acceptance criteria

1. The add form offers a seal whose choices are exactly `none` and `st_only`, and the chosen value
   reaches the stored row.
2. A link sealed `st_only` is listed on the source's hub for the source's owner and for the play
   layer, and is **not** listed on the target's hub for the target's owner.
3. The target's hub, holding that hidden link, does not claim "No links on this record yet." — it says
   the links are there but not visible.
4. The target select labels every candidate with its kind.
5. Adding a link that already exists says so, and adds nothing.
6. An unknown clearance value falls back to `none`; the row is open.
7. Non-vacuity: revert the clearance write and 2 pins fail; revert the kind label and 1 fails; revert
   the empty-state line and 1 fails; revert the duplicate message and 1 fails.

#### 82.5 The question this slice cannot answer for itself

Should a sealed link stay **invisible** to the record it points at, as D81's reading rule has it, or
should the target be told that *something* points at them without being told what? The second is
friendlier to the player and leaks one fact; the first keeps the link the source's private claim. D86
builds the first, because it is what the code already does and the slice is about the *writing* path.
Changing it is a reading-rule change and belongs with §79.4.5's question about asking a location for a
Narrative Voice, in one slice about what a record is told.

#### 82.6 As built — D86 (2026-12-15)

**The writing seam** (`spacemarches/services/dossier_relation_service.py`) — `add_relation` takes
`clearance_kind` and writes it. Validation is against the whole `DossierRelation.CLEARANCE_CHOICES`
vocabulary, exactly as `kind` is validated, with an unknown value falling back to `CLEARANCE_NONE`;
the fallback was measured through the view with `clearance_kind="not_a_tier"`. The *form* offers only
`none` and `st_only` via a new `SEAL_CHOICES`, because `rep` needs a network and a score and `secret`
needs a plaintext answer to hash. `rep_or_secret` is a real choice and the service will store it if
handed one directly — my first draft of the fallback pin used it and failed correctly, since the
brief promises fallback for an *unknown* value, not for an unoffered one. The pin now uses a value
outside the vocabulary.

**The reading seam, stated once** — the clearance test that `relations_for` applied inline is now
`_link_visible_to(rel, viewer)`, shared with a new `hidden_relation_count(dossier, viewer)`. The
empty line needs the count, and a second copy of the gate would have let the count and the rows
disagree. No reading rule changed: a sealed link stays visible to the source's owner and the play
layer and is dropped for everyone else, including the target's owner.

**The view** (`views.py`) — the hub context gains `relation_seal_choices` and
`hidden_relation_count`. `dossier_relation_add` reads `clearance_kind` from the POST and now calls
`messages.error(request, str(err))` on a `ValueError` instead of a silent `pass`, so a duplicate is
named on the page the redirect lands on. The base template already renders messages, so no template
work was needed for that half.

**The panel** (`dossier_hub.html`) — a third select offers the two seals; each target option carries
` &mdash; {{ choice.get_record_kind_display }}`; and the empty branch of `{% if relations %}` reads
"No links you can see on this record yet." when `hidden_relation_count` is nonzero, keeping the old
line for a record with no links at all.

**Suite 2108** (2098 at D85 plus 10 pins in the new `spacemarches/test_dossier_relation_seal.py`).
`--parallel auto` Ran 2108 in 61.7s OK; serial Ran 2108 in 474.8s OK, both skipped=1 expected
failures=1; `Throttled` lines 2, unchanged. `makemigrations --check` clean — the clearance columns
have existed since D81, so D86 added no migration.

**Non-vacuity measured** by reverting one path at a time and re-running the module, restoring the
post-patch bytes after each and checking the hash:

| reverted path | pins that fail |
|---|---|
| the `clearance_kind` write in `add_relation` | 3 |
| the kind label in the target select | 1 |
| the conditional empty-state line | 1 |
| the duplicate `messages.error` | 1 |

The brief §82.4.7 predicted 2 pins for the clearance write; the tree that ran gives 3 (the stored-row
pin and both target-hub pins). Recorded as measured, not as predicted — same rule as the count.

**Two harness mistakes, both caught before they could become findings.** The first fallback pin used
`rep_or_secret`, a valid tier, and failed against correct code — the brief's promise is confined to
unknown values. The first non-vacuity script decoded the test runner's output as cp1252 on this
Windows console and lost the failing pin names; Django writes them to stderr, so parsing stdout
alone reported "exit=1, failing=0". The harness now reads both streams as UTF-8 and the "duplicate
message" mutation uses a three-line anchor, since `messages.error(request, str(err))` appears eight
times in `views.py`.

**Walked on the dev database**, read-only inside a transaction that was rolled back. The source side
(The Sunken Ward) lists both the seeded open `located_in` link and a temporary sealed `related_to`
link, and the target select reads "Blank — Character", "Curi — Character", "The Hollow Choir —
Threat". The seeded DB has both ends owned by `newbie` and an existing open link into Nadia Vance,
so the hidden-line branch cannot fire there without new records; that half is measured by the pins
on fresh rows with distinct owners. Nothing was written: the temporary user, the target reassignment
and the temporary relation were all rolled back, and the relation table still holds only pk 1 at
`none`.

**§82.5's question left open, deliberately.** A sealed link is still invisible to the record it
points at. D86 is a writing slice and did not touch the reading rule; whether the target should be
told *something* points at it belongs with the §79.4.5 "what a record is told" slice. Also still open
from §79: the roster decision (needs Ari's account), and the other three clearance tiers, which are
a form-and-hashing slice of their own.

> **Answered 2026-12-16.** A sealed link is *not* left invisible to the record it points at: that end
> is shown an anonymous tag. The answer and what it changes are §83.

### 83 The anonymous tag: D87 brief

§82.5 asked whether a sealed link should stay invisible to the record it points at. Answered
2026-12-16, verbatim:

> RE: 82.5 - a link should show up on a record (IE: Reverse linking) so a individual can 'see where
> they showed up on the mesh'. If said link is behind a privacy wall they can't see. It should be
> marked as an 'anonymous tag'

#### 83.1 What the answer changes

D86 shipped the honest-blind line: the target's hub said "No links you can see on this record yet."
and named nothing. The answer replaces the line with a **tag**: the record it points at is told that
something is there, and is not told what. So the reading rule gains a third outcome, and the row list
— not the copy — becomes the place the fact lives.

#### 83.2 The three outcomes

D86 stated the reading rule once, in `_link_visible_to`, so the row list and the hidden count could not
disagree. D87 extends that one statement rather than adding a second gate beside it:

| outcome | when | what the page shows |
|---|---|---|
| `visible` | D81's rule: open, or the viewer may edit the source record | the full row, name and link and control |
| `anonymous` | the link is sealed, and the viewer may edit **this** record — the end it points at | an anonymous tag: presence, no name, no kind, no link, no control |
| `hidden` | everything else | nothing; the record still counts as having links the reader cannot see |

**Why the tag is scoped to the record's own owner and the play layer**, and not to every reader who can
open the target's page: the individual who should "see where they showed up" is the one whose record it
is. A stranger reading the same page learns nothing new, which keeps a sealed link from becoming public
knowledge the moment two records are readable. This is the tighter of the two readings of the answer and
it is written down here so it can be changed in one place if the other was meant.

**Why the source's page shows no tag.** A sealed link is the source's private claim; announcing it as a
tag on the source's own hub would publish the very thing the seal hides to everyone who can read the
source. The tag exists only at the end that is being pointed at.

#### 83.3 The copy that has to move with it

- The seal select's second choice reads "Storyteller only **the record it points at will not see it**"
  (D86). D87 makes that false. It becomes "Storyteller only (the record it points at sees an anonymous
  tag)".
- The empty line keeps its D86 job for every other case — a reader who sees neither a row nor a tag, and
  a record whose only incoming links are hidden, still reads "No links you can see on this record yet."
  It stops being the *only* thing a sealed link produces.

#### 83.4 What D87 does not do

- **No kind on the tag.** The tag says a record points here, not "a threat threatens you". The kind is
  the source's claim, and hiding it is the point of the privacy wall. If the tag should carry the kind,
  that is one line in one template and a decision to record, not a rebuild.
- **No tag on the source's end**, and none for a stranger at the target's end (§83.2).
- **No reaching back through the tag.** It carries no URL, no title and no control, so a sealed link
  cannot be used to discover the record behind it.
- **No change to who may remove a link (D85)** or to how a link is sealed (D86).

#### 83.5 Acceptance criteria

1. The target's owner sees one tag per sealed incoming link, reading "Anonymous tag", with no record
   name, no kind label and no `href`.
2. The source's title appears nowhere on the target's page — in the markup or in its text.
3. The source's owner and the play layer still see the full row on the source's hub, and the source's
   own page shows no tag for its own sealed link when a stranger reads it.
4. A stranger who can read the target's page sees neither row nor tag, and the empty line still says
   the links are not visible to them.
5. An open link is unchanged: named rows both ways, no tag.
6. The seal select's second label no longer promises the target will not see the link.
7. The tag carries no removal control, and the target's owner's POST is still refused (D85's rule,
   re-asserted at the tag).
8. Non-vacuity: revert the tag rendering and criteria 1–2 fail; scope the tag to every reader of the
   page and 4 fails; restore the D86 label and 6 fails.


### 83.6 As built

**The service** — `_link_visible_to` (D86's single statement of the reading rule) is now called by
`_link_render_kind`, which answers `visible` / `anonymous` / `hidden`, and both the row list and the count
go through it. `relations_for` returns tag rows carrying a relation and nothing else — no name, no kind, no
URL, no control — and `hidden_relation_count` now means strictly "this reader gets nothing", so a tag is not
counted as invisible. The seal choice's second label loses "will not see it", which D87 makes false.

**The view** — `anonymous_relations` is split out of `relation_rows` and `incoming_relations` excludes tags,
so the panel can give them their own list and a tag can never be read as a link the reader may follow.

**The panel** — "Points at this record" now renders for a tag alone, with one row per sealed incoming link
reading *Anonymous tag — a record you cannot see points at this record.*

**Measured on the dev database**, in a transaction that was rolled back (1 relation and 6 dossiers before and
after): with a sealed `threatens` link from a record owned by `walker` to Nadia Vance, Nadia's owner reading
her own hub sees "Points at this record · The Sunken Ward → Located in → this record · Remove · **Anonymous
tag** a record you cannot see points at this record." — the tag contains no source name, no kind and no
`href` — while the source's owner reading the sealed record sees the full row "this record → Threatens →
Nadia Vance" with its control.

**Suite 2116** (2108 at D86 plus 8). Non-vacuity measured three ways: remove the tag rendering and 5 pins
fail (3 new, 2 revised); scope the tag to any reader of the target end and the count pin fails; restore D86's
label and 2 fail.

#### 83.6.1 What this slice assumed that the tree refused

**A stranger who can read the target's page does not exist.** §83.2's table scoped the tag to the record's
own owner and gave a privacy argument for it; criterion 4 then asked what a stranger sees, and the answer is
a **404** — `_get_accessible_dossier` (views.py:1157) admits only the record's owner, staff, or a Storyteller,
and for staff and Storytellers the link is already `visible` because they may edit the source. So `hidden` is
unreachable through the hub today, D86's "No links you can see on this record yet." is a **floor** rather than
a state anyone reads, and the tag's audience is decided twice — by `_link_render_kind` and by the door. Both
are pinned (the count directly, the door by its 404), because either one could be the one that changes.

**A whole-page absence check lies, again.** The first version of the new pins asked whether the source's name
appeared anywhere on the target's page. It does: the add form offers every record the reader can unlock, by
name and now by kind. The tag continues to name nothing, but the check had to be asked of the tag's own
`<li>` — which is what the D86 module already says about the same page, one slice earlier.

**A process note.** The first attempt at the service edit handed the editor a malformed payload that glued
one edit's text into the next; `py_compile` caught it immediately, the file was restored from `HEAD`, and the
three edits were redone one at a time. Compile after every structural edit, not at the end of them.

### 84 The seven words the corpus lane refused: D88 brief

`ep2_corpus_service.REFUSED_CATEGORIES` refused seven words with the reason "lifepath material, never
a sheet line". Ari, 2026-12-16: **all seven are core 2e content** — "Character options has Lifepath
(events, random tables, etc) but the infrastructure is build in core 2e". The reasons are wrong, and
for four of the seven the refusal cost nothing at all, while for two it cost whole kinds of content.

#### 84.1 What the request assumed that is not true

- **That refusing those four words kept lifepath material out.** They are already in: 56 `skill_pack`
  rows carrying `system.skillPackType` = background/career/interest/faction, which is exactly what the
  sheet's `get_sheet_skill_pack_choices()` reads, with the corpus's names and `ep2e-core` page numbers.
  The corpus's four copies duplicate rows the sheet already offers.
- **That one remedy fits the seven.** Measured: `aptitude-template` has nothing in the table (7 rows),
  `psi-substrain` has five rows twice and "The Swarm" nowhere, `rep-network` has seven `rep` rows keyed
  by code and no names, and the four pack words are complete already.
- **That a category per word would add content.** For the four it would duplicate 56 rows and fork the
  reader that finds them.

The measurements, the wrong claims in §16.1 corrected in place, and the lane-level mechanism are
`docs/ep2-content-import.md` §16.2 and §17.

#### 84.2 The three decisions

1. **Merge onto the existing rows** — the four pack words (Ari).
2. **Their own categories** — `aptitude_template` and `psi_substrain` join `Ep2Entry.CATEGORY_CHOICES`
   with a migration (Ari).
3. **Import as seven separate rows** — the rep networks: "with an ote that we will re:review during the
   Rep pass (integrating into the site, more than onto the character sheet)" (Ari).

#### 84.3 What D88 does not do

The sub-strain's grant on the sheet — Ari's *"Like a recursive bundle (re: our design motif)"* is D89,
and D88's whole job is to get the row in with its keys. The Rep pass. The lifepath tables. Nothing on
`production-readiness`, and nothing pushed.

#### 84.4 Acceptance criteria

- The seven words map or are categories; `REFUSED_CATEGORIES` is empty; an unknown word is still refused
  at the door.
- Importing the four corpus files twice leaves the `skill_pack` count and reports nothing created.
- A merged background row carries the corpus's `skills`; a sub-strain its `free_sleight_keys` and
  `negative_trait_keys`; an aptitude template its six aptitudes; a rep row its `rep_code`.
- Fourteen `rep` rows, the corpus's seven carrying their names.
- Non-vacuity: revert the map and a pin fails; revert the merge and the duplicate pin fails; drop the
  slot marker and the pack-choice pin fails.

#### 84.5 Left to Ari

Which of the two sub-strain sets is the sub-strain (`docs/ep2-content-import.md` §17.5.1); the two
labels (§17.5.2); whether the five rows move by command or by migration (§17.5.3).
#### 84.6 As built -- D88 (2026-12-16)

Built: the two categories and migration 0049; the lane's map over all seven words with
`REFUSED_CATEGORIES` empty, the skill-pack slot marker, and the corpus's own columns carried into
`system["corpus"]` instead of being dropped; the merge onto an existing row by *(category, name, slot)*,
which is the pin this slice exists for; and `reclassify_ep2_entries`, which moved five `special` rows to
`exovirus_substrain` in the dev database (`special` 10 -> 5, `exovirus_substrain` 0 -> 5, 2,906 rows and
6 packs unchanged).

Measured, and left open: the corpus import cannot reach an official book pack at all --
`can_edit_design_pack` refuses every account for `is_official`, and the corpus is in the tree because of
`0047`'s data migration -- so the seven aptitude templates, the seven rep names and the sub-strain
grants are **not** in the tree, and how they arrive is Ari's call (`docs/ep2-content-import.md` §17.6).

Suite **2137** (2116 + 21), parallel 80.0s / serial 802.9s, `Throttled` 2, migrations clean.
## 85. Brief -- D89: the usability layer, read by the person using it (2026-12-16)

### 85.1 The ask

Three items from the walk, in one slice, because all three are the same question asked of the
product: **what does this page say, and who is it saying it to?**

- **section 79.4.4** -- "0 BIO files" is jargon in a count row. Pure copy.
- **section 79.4.5** -- a location and a threat are asked for a Narrative Voice. "A question for the
  user, not a defect."
- **the roster** -- Ari, 2026-12-15, at section 80.8, verbatim: **"Decide when we see it."** The
  decision was deferred from D84 and nothing has moved since.

### 85.2 What is true today, measured

**The chip.** `dossier_hub.html:73` renders `{{ hub.counts.sections }} BIO files`. The same word
appears twice more: `dossier_bucket.html:89` reads "BIO & dossier writeups", `dossier_bucket.html:133`
reads "No sections yet -- add a BIO block below", and `_bucket_publication.html:4` reads "Core >
Dossier > BIO & Writeups". So "BIO" is the house term and it is not the problem. **"files" is**: the
count is of `DossierSection` rows -- sections, blocks, writeups -- and nothing on this side of the
product is a file. `_bucket_publication.html:42` says "No BIO files have been published here yet.",
which is the same false noun in an empty state.

**The voice.** Five surfaces show or ask for it:

| where | what it says |
|---|---|
| `dossier_list.html:59-61` | the character door asks "Narrative Voice" |
| `dossier_list.html:84-86` | the record door asks it too -- for a location and a threat as well |
| `dossier_hub.html:58` | every hub says "Voice: {{ dossier.get_narrative_voice_display }}" |
| `_dossier_list_card.html:10` | every owner card says "Voice" |
| `dossier_list.html:155` | every roster card says "Voice" |

The vocabulary is two sets for two values: `CharacterDossier.NARRATIVE_VOICE_CHOICES` reads "First-person
agent log" / "Omniscient institutional dossier", while `EclipsePhaseCensus.NARRATIVE_VOICE_CHOICES`
reads "First-person (as character)" / "Omniscient narrative". And on the dev database **all six records
are `FIRST_PERSON`**, including The Sunken Ward (a location) and The Hollow Choir (a threat): the
field's default is the character's default, so nothing ever chose a location's voice.

**The roster.** The gate is `roles.is_admin` -- `is_staff` or `is_superuser`. The set is every dossier
the viewer does not own, unowned included, ordered by `updated_at`. Three measured facts:

1. **The GM does not see it.** The card is titled "GM / Admin Roster", and the table's staff is
   `is_st` (`roles.is_storyteller`), which is **not** admin. `roles.runs_the_play_layer(user)` -- ST or
   admin -- is the predicate the play layer already uses, and the roster is not using it.
2. **It cannot be scoped to a pack**, because there is no pack to scope it by: `CharacterDossier` has
   no pack field, `Sheet` has `dossier` and `character`, and the only pack foreign key in the mesh is
   `Ep2Entry.design_pack` (a sheet's rows). A pack-scoped roster is a new relation, not a filter --
   and The Sunken Ward has no character and no sheet, so it would be excluded by the join.
3. **It cannot be verified on this box.** No account here is staff or ST (`ari_check`, `newbie`,
   `walker`: all `is_staff=False`, `is_superuser=False`, `is_st=False`), which is why D84's as-built
   said the roster "could not be seen".

### 85.3 What the ask assumes that is not true

1. That "BIO" is the jargon. It is the house term; the noun that misleads is "files".
2. That a location's voice was chosen and is wrong. It was never chosen -- it is a default, and the
   hub presents it as a decision the record made.
3. That the roster is the GM's list. It is the site admin's list, and the GM is not an admin.
4. That "who sees it" is one boolean. It is two: *which accounts* (staff, ST, or both) and *whose
   records* (everyone else's site-wide, or one pack's). The second needs a relation that does not exist.
5. That the voice's two vocabularies are one. They are two, in two models, and a copy change that
   touched only the dossier would widen the gap.

### 85.4 What this needs from you

Three decisions, in the order the work lands:

- **The chip's noun**: "sections", "writeups", "blocks", or "BIO files" left alone.
- **The voice on a record with no character**: ask it for every kind, ask it only for characters, or
  ask it with kind-appropriate words.
- **The roster**: who sees it, and whose records.

### 85.5 What I would build, pending those three

The copy and the roster's *gate* are small and reversible. The roster's *scope* (one pack) is not
small: it needs a link from a record to the pack it was built for, which is a model change and a
migration, and it is a **separate slice** from deciding who sees the roster -- so this slice decides
the gate and leaves the scope to its own decision unless you say otherwise.
### 85.6 The decision (2026-12-16)

Ari's three answers, verbatim where they are answers and not choices:

**1. The count row's noun: "writeups."** (Among "sections", "writeups", "blocks", and leaving it
alone.) "BIO" stays the house term where it names the thing -- the bucket's "BIO & dossier writeups",
"add a BIO block below" -- but the count row stops saying "files": the count is of `DossierSection`
rows, and nothing on this side of the product is a file.

**2. The voice:** *"The voice term is a thing from the origional census document (representing how
people talk about their character when answering questions). It's purely a log-detail."*

So the voice is not a property of a record; it is a property of the **log** -- the questionnaire
answers about a character. Two consequences, and the dev database settles the second one by
accident:

- **Asked where a character is born.** The character door keeps the question. The record door --
  "Open a record with no character behind it (a location, a threat, an intake recruit)" -- stops
  asking, because that door's own copy says what it is for.
- **Shown where a character is behind the record.** The hub, the owner card, the roster card, the
  detail page, the public review page and the export show the voice when the record has a
  character behind it. **"Test Recruit"** (pk 6 on the dev database) is a `record_kind="character"`
  record with **no character behind it** -- the intake recruit -- and a rule of "kind == character"
  would have shown it a voice that nothing ever chose, which is the defect the walk found. A
  recruit has no log yet, so it carries no voice until it has one.
- The census keeps its own voice, which is the concept's home: the hub's census entry reads
  `census.get_narrative_voice_display()` under "Default Narrative Voice", and a census is exactly
  "how people talk about their character when answering questions".

**3. The roster: staff and ST, site-wide.** The gate becomes `roles.runs_the_play_layer(user)` --
  the predicate the play layer already uses. **Nothing new is exposed**: `_get_accessible_dossier`
  already admits an ST to any record's hub (`can_reach_others = _is_admin(user) or _is_st(user)`),
  so the roster only lists what the ST could already open by slug. The scope stays site-wide by
  Ari's choice; a pack-scoped roster is still a separate slice, and it would need a record -> pack
  relation that does not exist -- `CharacterDossier` has no pack field, `Sheet` has `dossier` and
  `character`, and the only pack foreign key in the mesh is `Ep2Entry.design_pack` -- so it would
  exclude the records that have no sheet, The Sunken Ward among them.

**And one thing the answers made necessary.** The count row is one sentence, so it has to agree
with itself: it said "1 sheets", "1 censuses", "1 BIO files" and "1 rail entries" before this slice,
and a row that reads "1 writeup · 1 sheets" is a worse sentence than the one it replaced. The
count row's labels are now built by the service (`_count_label`), which agrees with the singular,
and the raw counts stay in the context for anything that counts rather than shows.
### 85.7 As built (2026-12-16)

| file | what changed |
|---|---|
| `models.py` | `CharacterDossier.carries_voice` -- a record carries a voice only when a character is behind it |
| `views.py` | the record door does not read or ask for a voice; the roster's gate is `roles.runs_the_play_layer`, and the context key is `can_see_roster` |
| `services/dossier_hub_service.py` | `_count_label` and the five labels the count row reads; the state line says "N writeups · N hidden sub-sheets" |
| `services/dossier_service.py` | the export carries a "Narrative Voice" line only for a record that has one |
| `templates/spacemarches/dossier_list.html` | the record door's voice select is gone; the roster block and the roster card follow the new gate and the new rule |
| `templates/spacemarches/_dossier_list_card.html` | the card's "Voice" only for a record that carries one |
| `templates/spacemarches/dossier_hub.html` | the header's "Voice" only for a record that carries one; the count row reads the service's labels |
| `templates/spacemarches/dossier_detail.html`, `dossier_review.html` | the same, on the detail and public review pages |
| `templates/spacemarches/_bucket_publication.html`, `dossier_bucket.html` | "No writeups have been published here yet." and "No writeups yet -- add a BIO block below." |
| `test_dossier_usability_layer.py` | **new** -- 16 pins in three classes |
| `test_dossier_hub.py` | two pins revised in place: the count row's copy ("1 sheet", "1 census", "1 writeup", "1 rail entry") |

**Measured on the dev database.** Six records, of which four have a character behind them: Curi,
Blank, Nadia Vance and **Test Recruit** -- a character-kind record with none, which is why the
rule is the character and not the kind. Two have none by kind: The Sunken Ward (a location) and
The Hollow Choir (a threat). All six rows still carry a `narrative_voice` value, because the column
is not the question; what changed is that three of the six no longer show one.

**Pins.** 16 new, two revised. Suite **2153** (2137 + 16): `--parallel auto` 84.9s and serial
948.7s, both OK (skipped=1, expected failures=1), `Throttled` 2. No migration: the voice column is
unchanged and the count row is copy.

**Non-vacuity, three ways.** `carries_voice` always true -> **5** pins fail; the roster's gate back
to `_is_admin` -> **2**; the count row's noun back to "BIO files" -> **3**. The third measurement was
wrong the first time, and the error is worth keeping: it reverted the count strip but not the hub's
state line, and two pins still passed on the state line's "1 writeup". **A pin can pass on the wrong
occurrence of the string it names** -- the D85 lesson again, and the reason the revert has to be
complete before the count means anything.

**Deliberately not built.** The roster's *scope*: it is site-wide, and making it one pack's
players is a relation that does not exist yet. The voice's two vocabularies -- the dossier's
"First-person agent log" / "Omniscient institutional dossier" and the census's "First-person (as
character)" / "Omniscient narrative" -- are still two vocabularies for two values; the census's is
the concept's home, and harmonising them is copy Ari did not ask for. The Discord bot's own voice
lines (the intake embeds and the dossier list) are untouched: they are character surfaces by
construction, and the bot cannot be run on this box.

### 85.8 D89.1: the count row's plurals (2026-12-16)

**What the walk found.** The count row on a record with nothing on it read **"0 censuss"** and
**"0 rail entrys"**. D89 moved the agreement between the number and its noun out of the template and
into the service, and the service appended a blind "s". The row's three states:

| the row's version | a record with one of each | a fresh record |
|---|---|---|
| before D89 -- the template hard-coded the plural | "1 sheets", "1 censuses", "1 BIO files", "1 rail entries" | "0 sheets", "0 censuses", "0 BIO files", "0 rail entries" |
| D89 -- `_count_label` appends a blind "s" | "1 sheet", "1 census", "1 writeup", "1 rail entry" | **"0 censuss", "0 rail entrys"** |
| D89.1 -- `_plural`, the rule on the last word | "1 sheet", "1 census", "1 writeup", "1 rail entry" | "0 sheets", "0 censuses", "0 writeups", "0 rail entries" |

So the slice traded one wrong form for two others: the template's plural was right and its singular
was wrong ("1 sheets"); the service's singular was right and two of its plurals were wrong. Both are
the same mistake seen from two sides -- one form of a noun written in one place and the other form
written in another, or derived by a rule that does not hold for every noun.

**Why no pin caught it.** Every count pin in D89 used a fixture with *one* of something, so only the
singular was ever asserted; the five zeros appear on no page the suite looked at, and a green 2153
was not evidence about them. **The walk found it, not the suite** -- the fifth time in this project
that an instrument's verdict stood in for the system's behaviour, and the first time the instrument
was the test suite itself. No pin read a plural at all.

**The fix.** `_plural(noun)` in `services/dossier_hub_service.py` applies the rule to the noun's
**last word** -- a final "s", "x", "z", "ch" or "sh" takes "es"; a consonant before a final "y"
makes "ies"; everything else takes "s" -- rather than a table of whole nouns, because a table only
covers the nouns someone remembered to add ("rail entry" is right here without being listed, and
"hidden sub-sheet" is judged on "sheet"). `_count_label` still returns the bare noun at one.

**Pins.** Two new in `TheCountRowTests`, so the file goes 16 -> 18.
`test_every_noun_the_row_shows_has_a_plural` names each of the row's five nouns in both forms, so a
sixth noun has to be added here on purpose.
`test_a_fresh_record_counts_zero_without_inventing_a_word` reads the row the walk was looking at,
with each zero paired to a positive assertion that the needle is on the page at all.

**Non-vacuity.** `_count_label` back to D89's blind "s" -> **3** failures (two pins; `census` and
`rail entry` each fail again under `subTest`). The revert ran against a copy in `%TEMP%` and was
restored by byte comparison -- not by `git checkout`, because the work was uncommitted.

**Suite.** **2155** (2153 + 2): `--parallel auto` 88.5s, serial 797.0s, both OK (skipped=1,
expected failures=1), `Throttled` 2. No migration: a helper and copy.

### 85.9 The walk: what is ready, and the second thing it found (2026-12-16)

Ari, after D89: *"Is the system ready for use? Character creation? Etc?"* The server on :8811 had
died with the D79 build (`--noreload`), so a fresh one was started on :8812; a non-staff, non-ST
account was created (`walkthrough`); and the player's path was walked in a real browser.

**Ready, walked end to end.** Sign in -> the dossier list -> **create a character**
("Dr. Elena Vance // 'Specter'", dossier pk 10, character pk 8, sheet pk 8) -> the hub -> the sheet
page -> the point-buy (v2) editor -> the catalogue lookup ("Goo", "Autocook", "Electrogravitics" all
answer) -> adding a line, which lands on the sheet with its identity, its kind and
"hand_submitted". The `?q=` lookup is a query on the sheet page rather than an endpoint of its own,
and it answers **before anything has been written to a sheet** -- which is where a person begins.

**Not walkable on this box.** The roster needs an account that runs the play layer and no account
here is staff or ST. The Discord sign-in and the intake embeds cannot be reached from this machine.
A real point-buy or lifepath export needs the player's own document.

**Production is 82 commits behind `main`.** `origin/production-readiness` is `1a6dc91`
(2026-12-14): the deployed server runs the tree before D67, and every slice in this trail is on
`main` here and unpushed. "Ready for use" therefore splits -- the player path is ready in this tree,
and none of it is on the server.

**The second finding: the lookup offers designs the sheet cannot name.** A line added from the lookup
showed on the sheet as `V w9 om za wgo vj jyzo (unnamed)` and `Ep crb (unnamed &hellip;cook)`.
Measured on the dev database: **2,906** `Ep2Entry` rows, of which **840** (29%) can be named --
`ep-crb` 738, `ep-copt` 91, `ep-crb-gm` 11 -- and **2,066** (71%) cannot: every one of the other 105
packs, `firearm-ammo` (144), `traits` (104), `physical-augmentations` (91), `negative-traits` (91)
and the rest.

The two halves read different sources. The **lookup** queries `Ep2Entry`
(`design_pack_service.find_designs`), whose docstring says *"this only finds designs a sheet could
name"*. The **namer** reads the bundled `fixtures/meshnet-pack-designs.json` -- 839 keys, bare
Foundry ids -- through `_lookup_design_name_by_key`, and its own docstring explains why it has no
`Ep2Entry` fallback: a name silently sourced from a partly-matching `entry_id` lookup is worse than
an honest "cannot name this". A row whose trailing key is not one of those 839 is shown as a
placeholder and carries no points.

That is the data-source question rather than a line to fix, and `docs/play-layer.md` **Q19** already
holds the decision. What has moved is the *size* of the seam: the lookup now offers 2,066 rows the
namer must refuse, so the honest placeholder is a common answer rather than an edge case -- and the
corpus's own rows are among them, because the corpus writes an `ep-crb:<slug>` id while its pack is
the corpus's own family (`ep-crb:autocook` is `specialized-fabbers`, `ep-crb:freeq` is `nanodrugs`).
The namer's docstring is stale on both figures it quotes: rows whose `entry_id` begins `ep-crb:` are
**1,481**, not 738, and the table is 2,906 rows, not 1,791. The next content slice meets this seam.

**Closed, in part, the same day: D90 (2026-12-16, commit `2b149ae`).** The sheet's read path now
reads the table by exact `entry_id`, so the two rows the walk found -- `V w9 om za wgo vj jyzo
(unnamed)` and `Ep crb (unnamed ...cook)` -- read "Freeq" and "Autocook" on the page. What D90 did
*not* do is the subject of section 86: it wired one of **three** naming paths, and the one it left
is the one that fails silently. See `docs/ep2-content-import.md` sections 18.6-18.8.

## 86. Brief -- D91: the first pass closes, so content lands on surfaces that can name it (2026-12-16)

### 86.1 The ask

Ari, 2026-12-16: *"Lets wrap up the first pass on the user facing site, and that way we can
properly test/pin when we start populating content. Once content is in, we can create some
characters (starting with the EP pregenerated characters) and then customs."*

Asked what the pass closes on, he chose the three naming paths and their pins, and not the
structural items (the roster's scope, the census models) or the small user-facing gaps (a
character-less sheet's embed page, `LOGOUT_REDIRECT_URL`) -- those stay decisions, recorded in 86.5.

The criterion is in the first clause: **a surface that will render content must be able to name it,
and must be pinned, before the content lands** -- so the corpus's rows arrive on surfaces that were
tested against them, rather than on surfaces that have never seen one.

*A numbering note:* the errata brief that was D91 is renumbered **D92** in
`docs/ep2-content-import.md` section 19, because this slice took the number first.

### 86.2 What is true today, measured

Three naming paths, and D90 wired exactly one:

| path | reaches | reads the table? |
|---|---|---|
| `sheet_render_service._design_name` (`:151`) | the sheet read view, the embed, the revision page | **yes** -- D90; `views.py:2023` and `:2328` pass `table_design_names()` |
| `sheet_event_service._design_name` (`:131`) | the rail's summaries (`views.py:110` -> `sheet_history_service` -> `events_for` -> seven `_rule_*` -> `_subject`) | ~~no -- the bundle's key only~~ **yes, as of D91** (section 86.6): the index is threaded down the six rules and the fact reader |
| `character_sync_service.extract_point_buy_summary` (`:338`) -> `_extract_design_label` (`:280`) | the **export** (`:797` HTML and the markdown one), the hub's stats strip, `serialize_generated_character` (`:727`), the cross-domain sync (`character_cross_sync.py:184`), the Discord embeds | ~~no -- the document's packs and `customName` only~~ **yes, as of D91** (section 86.6): the summary asks the table, and an entry it cannot name is kept rather than dropped |

The third is the one that fails **silently**. Its five collections are built as
`if label: morphs.append(label)` (`:374`, `:382`, `:390`, `:398`, `:407`), so an entry nothing can
name is *dropped* from the summary rather than shown as a placeholder: a corpus morph would be on
the sheet and absent from the export, with nothing saying anything is missing. Whatever the corpus's
rows do when they land, this is the one that would look like success.

Two facts the fix has to live with:

- **The summary is computed at save time and stored** (`:518`, `:572`), and the display paths prefer
the stored copy (`summary = character.summary if isinstance(character.summary, dict) else
extract_point_buy_summary(...)`, `:727`, `:797`). So a character written before the fix keeps its
old labels until it is re-saved: the fix is not retroactive on its own.
- **The placeholder cannot be reached from the summary.** `_placeholder_name` (`sheet_render_service`
`:176`), `_humanize` (`:129`) and `DESIGN_TYPE_LABELS` (`:77`) live in the renderer, and
`sheet_render_service` imports `character_sync_service` -- so the summary cannot call them without a
cycle. If the summary is to say *unnamed* the way the sheet does, those three pure helpers have to
move down.

### 86.3 What I would build

1. **The rail.** Thread the index from `sheet_history` (which has a database) through `events_for` ->
   `describe_change` -> the seven `_rule_*` functions -> `_subject` -> `_design_name`, defaulting to
   `None` so every existing pin renders exactly as it does now.
2. **The summary's display labels.** A `names=` index on `extract_point_buy_summary`, and one display
   resolver for its five collections: the document's label first, the table second -- the order the
   sheet already uses. The sync path's own `_extract_design_label` calls (`:1646`, `:1747`) are about
   *matching* what a page asked for, not about display, and are left alone.
3. **One pin per surface, each asserting the answer at that surface** rather than at the resolver:
   the sheet (D90 has it), the rail's summary string, the stored summary, the export HTML, and the
   hub's strip. The D90 lesson is the reason for the shape of these -- the resolver pins were green
   while the chain was broken.
4. **Dev honesty.** Seed `NarrativeCondition` on dev (`seed_narrative_conditions --create-only`) so
   every hub stops reading "State: unscathed (not in the vocabulary)". A dev-DB action, not code.
5. **The ST walk.** An account that runs the play layer, and the GM surfaces walked: the roster, an
   ST's view of a record, the review page. Nothing has walked those yet -- no account on this box is
   staff or a Storyteller.

### 86.4 The two small decisions, and the defaults I propose

- **An entry nothing can name: drop it (what happens today) or keep it with the sheet's
  placeholder?** Proposed: **keep the placeholder**, so the sheet, the export and the hub speak one
  vocabulary -- which means moving `_placeholder_name`, `_humanize` and `DESIGN_TYPE_LABELS` into
  `character_sync_service` and re-exporting them from `sheet_render_service`, leaving the sheet's own
  imports and pins untouched.
- **The stored summaries.** Proposed: fix the writer, then a report-only management command
  (`resummarise_characters`, `--apply` to write) that re-summarises existing characters, in the
  `reclassify_ep2_entries` pattern. On dev that is one or two rows.

### 86.5 What this does not do

The items not taken in this pass, recorded so they stay decisions rather than oversights: the roster
scoped to one pack (needs a record -> pack relation; D70 first); which `EclipsePhaseCensus` model
lives; the embed page for a character-less sheet; `LOGOUT_REDIRECT_URL`; the promotion verb (blocked
on the seven read-only items); `CURATE THIS NODE`'s fog gate (D52, the hex-bingo lane).

### 86.6 As built -- D91 (2026-12-16)

Ari, 2026-12-16: *"Lets move forward with d91"*. All three naming paths read our table now, and the
third one no longer fails silently.

**What was built**

- **One display resolver, three surfaces.** `character_sync_service.design_display_name(entry,
  packs, uid, *, names=None)` is the order the sheet already used: the document's own name first
  (`customName`), then our table, then nothing. `sheet_render_service._design_name` calls it, and so
  do the summary's five collections. A uid is never returned as a name -- when nothing can name the
  design the resolver says so by saying nothing.
- **The rail carries the index.** `sheet_history(..., names=...)` hands it to `_state_line`, which
  hands it to `events_for(changes, *, document, names)`, which hands it to the six rules and to the
  fact reader. The rail module still asks no question of the database.
- **The summary keeps what it cannot name.** Its five collections were built `if label:` -- an entry
  nothing could name was *absent* from the summary, not unnamed. They are built now through
  `_display_or_placeholder`, which falls back to the sheet's own placeholder words.
- **The placeholder moved down, so both surfaces can say it.** `DESIGN_TYPE_LABELS`, `_humanize`
  and `_placeholder_name` now live in `character_sync_service` and are re-exported by
  `sheet_render_service`, which imports that module -- the reverse import would have been a cycle.
- **The writer names at save time.** `save_generated_character`, `save_unclaimed_character` and the
  cross-domain sync pass `table_design_names()` when they build the summary, so a character saved
  from now on carries names the sheet also shows.
- **`resummarise_characters`** rebuilds the summaries of characters saved before this slice: report
  by default, `--apply` to write, `--character <pk>` for one -- the `reclassify_ep2_entries`
  pattern. On dev it found **2** characters to rewrite (both were stubs) and wrote them.

**The pins** -- `spacemarches/test_naming_paths.py`, **18** of them, each asking a *surface* rather
than the resolver behind it: the resolver's order (4), the summary's keeping and naming (3), the
rail's summary string (2), the stored summary and the two exports (3), the review page (2), the
backfill (4).

**Non-vacuity, five reverts** (each reverted, the pins counted, the tree restored): the resolver
stops asking the table -> **7** failures; the writer stops naming at save time -> **4**; the rail
stops carrying the index -> **1** (the rail's own pin, and only it); the summary drops what it
cannot name -> **2**; the backfill's write path -> **2**.

**The walk** (dev, :8812 -- as `walkthrough`, then as a Storyteller)

- the sheet names the table's rows: "Freeq", "Autocook", and a new "Research" line added through
  the catalogue lookup;
- **the rail names what it describes.** The new save's line reads "Gained Research (skill)." where
  before this slice it would have read "Gained a skill.";
- the review page reads "Morphs: Alpiner" for a character written through the site's own writer;
- the hub reads "State: Unscathed" -- the dev database had **no** `NarrativeCondition` rows, so every
  record read "unscathed (not in the vocabulary)"; `seed_narrative_conditions --create-only` put
  **14** rows in;
- as a Storyteller: the **GM / Admin Roster** opens and lists **8** records site-wide (each with
  "Open hub / Edit" and "Export MD"), and another player's *published* record shows its rail.

**What the walk found that the pins did not say**

- **The rail only names what the change's path carries.** A save that changes a *list* (gear) is
  recorded as one change to the whole collection (`pointBuy.gear`), so the rail reports a fact and
  names nothing. A save that changes a *keyed* collection (skills, morphs, traits) is recorded per
  entry (`pointBuy.skills.<uid>`), and that is where the naming appears. The rail's naming is real
  but narrower than the sheet's.
- **A private sheet stays private from the table.** The Storyteller's view of a record carried no
  rail until the sheet was published (`public_view`), while the hub said "Admin View" throughout.
  That is `sheet_visibility`'s rule, not a gap in this slice.

**Not built, deliberately**

- The export paths still prefer the stored summary over a recomputed one, so a character saved
  before this slice keeps its old labels until it is re-saved or the backfill runs. The backfill is
  the answer; a display path that recomputed every time would be a second writer.
- The corpus's rows still carry no **cost** -- `Ep2Entry` has no cost field -- so a sheet cannot
  total a gear line from our table yet.
- The Point-Buy cloud roster (the site's own `/spacemarches/characters/`) still lists *your* sheets.
  The **GM / Admin Roster** on the dossier list is the site-wide one, and that is what the Storyteller
  walk saw.

## 87. Brief -- D93: the premade characters, and the join they do not carry (2026-12-16)

### 87.1 The source, measured

Ari, 2026-12-16: *"Foundry system ep2e packs is likely the best candidate for formatted files"*,
and *"https://eclipsephase.github.io/en/05/00-sample-characters.html <- has the pdf files for the
characters"*.

The page lists **16** sample characters -- Dante, Hex, Qi, Sava, Chi, Killjoy, Njál, Zahiri, Astika,
Jinx, Shrike, Whisper, Amaru Timoti, Berk, Elis, Pivo -- each with its own PDF. The Foundry system
the project's own `ep2_entries.json` already came from (`github.com/Bubz43/ep2e`, referenced eight
times in this repo's docs) ships **the same 16** as plain-JSON actor documents in
`src/packs/premade-characters/`, one file each. Checked out at commit `88474c5` (2026-04-15) for this
measurement. So the formatted files are the source and the PDFs are the check: one roster, one
machine-readable, one printed.

### 87.2 What one actor holds (Dante, measured)

Directly usable, and it lines up with the document shape the sheet already reads:

- `system.aptitudes` -- `{cog: 25, int: 15, ref: 15, sav: 10, som: 10, wil: 15}`, the same six keys
  and the same 0-30 scale the point-buy half uses.
- `system.skills` -- keyed by skill key (`athletics`, `fray`, `guns`, ...), each `{points,
  specialization}`. Across all 16 premades only **17** distinct skill keys are used, all active.
- `system.motivations` -- `[{cause, stance, goals}]`.
- `system.reps` -- keyed by exactly the seven code keys our `rep` rows already use (`@Rep`, `cRep`,
  `fRep`, `gRep`, `iRep`, `rRep`, `xRep`), each `{score, track}`.
- `system.characterDetails` -- `background`, `career`, `interest`, `faction` as **names**
  ("Freelancer", "Genehacker", "Venusian", "Forensics Specialist"), plus age, gender, aliases,
  languages.
- `system.flex`, and the morph itself under `flags.ep2e.biological|synthetic|infomorph` with its
  name.
- `items[]` -- 27 for Dante, 400 across the 16: traits, wares, software, armor, firearms, services,
  each with `name`, `type` and its own `system.reference`/`source`.

### 87.3 The join they do not carry -- the finding that matters

**The embedded items carry no pointer back to the pack.** Measured across all 16 actors: of **400**
embedded items, **3** carry a `compendiumSource` or `sourceId`; the rest have `_stats` with nulls and
empty `flags`. Their `_id`s are Foundry-local, so **0 of Dante's 27 items match any design id** --
neither the 839 bundled keys nor the table's 2,906 ids. A naive import would therefore land every
item *unnamed*, which is the failure the wrap-up pass exists to prevent.

The join available is the **name**, and it is not unique:

| | distinct | found by name | ambiguous | not found |
|---|---|---|---|---|
| items | 165 | 137 | **135** | 28 |
| morphs | 16 | 16 | **16** | 0 |
| lifepath names | 48 | 46 | 5 | 2 |

(`Jammer` alone hits **11** rows; `Anonymizer`, `Access Jacks`, `Adaptability` and others hit 3; every
morph name hits 2, because the same morph prints in two book packs.) The two misses in the lifepath
names are `Indeture` -- a typo in the source for *Indenture* -- and `Lunar`.

Two of the 28 unresolved item names are not designs at all but the book's **parameterised traits**
written out: `Addiction: Grin`, `Enemy (Cognite)`, `Allies (Scum Tribe)`, `Enhanced Behavior:
Aggressiveness`. A trait with a parameter is a trait plus a value, and the value has to be split off
before the name means anything.

### 87.4 What I would build

1. **The fixture.** The 16 actors converted once into our document shape, committed as
   `spacemarches/fixtures/ep2e_premade_characters.json`, with an `ATTRIBUTION.md` entry naming the
   source repo and commit -- the pattern `ep2_entries.json` and `meshnet-pack-designs.json` already
   set. The converter stays out of the tree, as theirs did; how it was made is recorded instead.
2. **The seed.** `manage.py seed_premade_characters`, idempotent, `--create-only` aware: one
   `GeneratedCharacter` + one `Sheet` per premade, written through the same path a player's
   character takes, so what the seed proves is the path and not a second one.
3. **A report, not a guess.** The conversion reports every name it could not resolve, and resolves
   by *name + type + the item's own reference*, never by name alone -- with the ambiguous set printed
   so the tie-breaks are reviewable. Precedent: `measure_corpus_coverage`, `reclassify_ep2_entries`.
4. **The pins**: one per surface that renders them (section 86), plus a pin that the seed is
   idempotent, and a pin that the report's counts are what the fixture holds.

### 87.5 What this needs from Ari

- **An item we cannot resolve**: skip it and report it, or import it as a custom line carrying its
  own name? My default: **import it as a custom line**, because a premade is meant to be usable and a
  missing line is worse than an unrecognised one -- and the sheet already has a custom-line shape.
- **Are the premades seed data or curated records?** My default: **seed data**, re-runnable on any
  database with `--create-only`, so a fresh dev box gets the same 16.

### 87.6 The pipeline, measured the same day -- and why the PDF is the authority

Ari, 2026-12-16: *"so the foundry characters will be pointing at *foundry data* and we need to
convert (finding the correct ep2e gear - re: pdf)"*. Measured, and he is right about the shape --
with one more turn of the screw than the sentence implies:

- **The system's own packs are in the same repo, and a name can be found in them.** 54 pack
  directories, 1,026 items, 759 distinct `(name, type)` pairs under `src/packs/`. Of the premades'
  400 embedded items, **371** resolve there by `(name, type)` -- 257 uniquely, **114 ambiguously**
  (`Medium Pistol` is in `firearms` *and* `railguns`; `Cortical Stack` is in
  `standard-augmentations` three times), and **29** do not resolve at all.
- **But resolving there buys nothing, because the two id spaces are disjoint.** Not one of those 371
  Foundry ids appears among the bundled 839 -- `0`. And it is worse than an id mismatch: only **279
  of the 823** names in `meshnet-pack-designs.json` are in the system's packs at all. `Boat` is in
  the bundled fixture and nowhere in `src/packs`; the system's `src/packs` and the MeshNet export
  that produced the fixture are different extractions of the same game, not two views of one.
- **The actors carry the VTT's own "what is missing" list.** 15 items are notes rather than gear --
  *"Note: Add Spy, Cleaner Swarms (missing in VTT)"* (Amaru Timoti), *"Note: Add Dino Pet"* (Dante),
  *"Note: Add Guardian Angel Bot, Smart Hawk"* (Hex), *"Note: Add Automech"* (Elis). The VTT knows
  what it does not have, and says so in the character.
- **The PDFs are text-extractable.** `pdftotext -layout` on `dante.pdf` (437 KB) yields 15 KB of text
  in which the gear section is legible and, more importantly, **structured the way the book prints
  it**: the gear *packs* the character spent (`Firewall Pack`, `Comp/GP Genehacker Pack`), then each
  item with its cost (`Anonymizer Min/1`, `Armor Vest (Light) Min/R/1`, `Medichines Maj/3`). Those
  pack names are rows we already have (`gear_packs`), and the costs are what tells two same-named
  items apart.

So the conversion is: **structure from the actor** (aptitudes, skills, motivations, the seven rep
keys, flex, the morph, the four lifepath names -- all of which map directly), **items from the PDF**
(the printed list, the gear pack, the cost), and the resolve-then-report step in between. The
ambiguity the name join leaves -- 135 of 165 item names -- is broken by the PDF's pack and cost,
never by a guess, and whatever is left over is reported.

## 88. Pass close-out -- the first user-facing pass (2026-12-16)

Ari, 2026-12-16: *"Lets wrap up the first pass on the user facing site, and that way we can properly
test/pin when we start populating content. Once content is in, we can create some characters
(starting with the EP pregenerated characters) and then customs."*

This is the close-out of that pass: where the tree stands, what the pass delivered, what was left
out on purpose, and what the next slice is. It is a checkpoint, not a history -- the history is in
sections 81 to 87 and in `docs/ep2-content-import.md` sections 16 to 20.

### 88.1 What the pass delivered

Four lanes, ten slices, twenty-four commits since D84 (`22a40ac`):

| lane | slices | what it closed |
|---|---|---|
| the link lane | D85, D86, D87 | a relation states which way it runs; it takes its seal at birth; a sealed link shows as an **anonymous tag** at the end it points at |
| the content lane | D88, D92, D92.1 | the seven refused words are imported; three corpus families land in the book pack; a dry run answers the question the import answers |
| the usability lane | D89, D89.1 | the count row says "writeups" and pluralises correctly; a voice is a log detail, not a field; the GM / Admin Roster is site-wide |
| the naming lane | D90, D91 | all three naming paths read our table; the summary keeps what it cannot name |

The through-line: **a surface that will render content must be able to name it, and must be pinned,
before the content lands.** D91 finished that; D92 and D92.1 then proved it on real corpus rows,
and the walk proved it on the page.

### 88.2 The tree, as measured at the close

- `main` at **`68cc901`** (the tree this record describes), tree clean, **93 commits ahead of
  `origin/main`** before this record -- **94 with it** -- and **nothing pushed**.
- `origin/main` and `origin/production-readiness` are both **`1a6dc91`** (2026-12-14) -- the tree
  before D67. **None of this pass is on the server.**
- The suite at this commit: `manage.py test --parallel auto` -- **2197 tests, OK** (skipped=1,
  expected failures=1), 93.954s, exit 0.
- The serial run, from the same frozen tree: **2197 tests, OK** (skipped=1, expected failures=1),
  850.489s.
- The count series is not a source; the number above is from that run's own output. 2091 (D84) ->
  2153 (D89) -> 2155 (D89.1) -> 2191 (D91) -> 2195 (D92) -> 2197 (D92.1).

### 88.3 Ready, by surface

"Ready for use" splits by surface, and the split is the point of this section.

- **The player path (web): ready in this tree, and walked.** Sign in -> the roster -> create a
  character -> the hub -> the sheet page -> the point-buy editor -> the catalogue lookup answers ->
  adding a line lands on the sheet with its identity. The lookup answers the corpus's three families
  now (section 20.7's walk): `Actioneer aptitude-templates . aptitude_template`,
  `CivicNet rep-networks . rep`, `The Swarm psi-substrains . exovirus_substrain`.
- **Discord: not walkable on this box.** Sign-in and the intake embeds cannot be exercised here.
  The naming path they use changed in D91 and is pinned; it is not walked.
- **Production: 93 commits behind, and untouched.** `production-readiness` was never branched for
  working. The seven read-only verification items before any promotion are still open: the
  `enigma_deadletter` queries; `[ -x /home/enigma/app/backup.sh ]`; creating a local
  `production-readiness` from the remote; reading 0041's rename report in `journalctl`; running
  `dedupe_character_sheets` report-only; and taking the seven `dossier_export` files.

### 88.4 The seams a person reads

What the walks found that the pins could not, and what a later reader will hit:

- **Two id spaces, one row.** A corpus row that adopts an existing identity carries *that row's*
  `system` -- the export's uid-keyed options and the corpus's key-keyed grants now share a row.
  (`ep2_csv_service.adopt_existing_identity` -> `_merge_system`.)
- **A corpus row is labelled with its corpus family pack** in the lookup -- `aptitude-templates`,
  `rep-networks`, `psi-substrains` -- while an export-seeded row shows `ep-crb`. The row's `pack`
  column keeps the corpus's word; its Django pack is `ep-crb`.
- **The catalogue lookup is owner-only.** A non-owner sees the publication view and no lookup at
  all. (Curi's owner is `walker`, not `walkthrough` -- check `GeneratedCharacter.user` before
  walking an owner-only surface.)
- **The rail names only what the change's path carries.** A *list* change (`pointBuy.gear`) is one
  fact and names nothing; a *keyed* collection (`pointBuy.skills.<uid>`) is per entry.
- **A private sheet stays private from the table.** Publish it (`public_view=True`) and the
  Storyteller's rail appears; that is `sheet_visibility`'s rule, not a gap.

### 88.5 Deliberately not built -- decisions, not gaps

Parallel branches; per-line editing of a past state; merging two states; budget enforcement; a
sheet with no actor; renaming `sheet_pk`/`character_name`; a clearance form for the `rep`/`secret`
tiers; editing or re-sealing an existing link; a dossier-to-`Ep2Entry` edge; situation and timeline
tracking; cross-pack merging; the roster's *scope*; a second vocabulary for the voice; the Discord
bot's voice lines.

### 88.6 Not yet built -- the queue, in order

- **D93, the premade characters** (section 87): the converter, the fixture, the seed command, the
  resolve-and-report step. **This is the next slice.**
- **The characters themselves** -- EP pregenerated first, then customs (Ari's order, 2026-12-16).
- **D94, errata as a timeline step** (section 19): the brief is written and waits on Ari's three
  answers -- whose errata; rewrite-in-row or read-time; text only or every field.
- **The sub-strain as a recursive bundle**: its free sleight and negative traits are in
  `system["corpus"]` and nothing reads them yet.
- **The Rep pass**: reconcile the seven code-keyed `rep` rows with the seven corpus-named ones. Its
  input is concrete -- `find_designs("CivicNet")` returns both.
- **The lifepath pass**, sourced from Character options (the lifepath *tables*).
- **The corpus's points land nowhere**: `Ep2Entry` has no cost field and the CSV carries
  `gear_points`. This needs a decision before the corpus can be costed.
- Adjacent, and not touched: D70 (user-to-pack join); the EP backbone N1-N4; the duplicate
  `EclipsePhaseCensus` models; `discord_bingo.py` not passing `window_hours`; `CURATE THIS NODE` not
  fog-gated (D52); `LOGOUT_REDIRECT_URL = "/"`; the promotion verb; and `AGENTS.md:388`'s stale
  fixture figures (it says 1,042 seeded entries and 55 packs; measured: 2,906 before D92, 2,921
  after, in 6 packs).

### 88.7 What the pass taught the way of working

Four rules that outlive it, each paid for by a wrong number or a green suite:

1. **An instrument's verdict is not the system's behaviour** -- six times now. `measure_corpus_coverage`
   refused 148 rows the lane imported; the count row said "0 censuss"; the pack count was a stale
   note; and D92's `--dry-run` answered a different question than the apply.
2. **A dry run must answer the question the import answers.** The rule was already the lane's
   (`953c56d`, 2026-12-09); D92 broke it and D92.1 restored it with one line.
3. **A pin that asserts the resolver is not a pin that asserts the surface** -- and a pin that
   asserts the wrong *occurrence* of a string is worse than no pin. Both the plural bug (D89.1) and
   the row-count bug (D92) were found by looking, not by running.
4. **Another session shares this checkout.** File mtimes, not `git status`, say whether it is
   mid-slice; two sessions on one slice collide on the file, the dev database and the pin module.

### 88.8 The next slice

D93, in the shape section 87 already fixes: the 16 Foundry actors become a committed fixture with
per-line provenance, the **PDF is the authority for items and costs**, the resolve-then-report step
never guesses (ambiguity is broken by the PDF's pack and cost, and what is left is reported), and
the seed is `--create-only` aware and re-runnable on any database. Then the characters: EP
pregenerated first, then customs.

Two things this changes about 87.4: the converter needs a **PDF reader in the pipeline** (only for
the 16 premades, once), and the fixture it produces should carry, per line, **which source it came
from** -- the actor or the PDF -- so a later reader can tell what the VTT knew from what the book
said.
## 89. As-built -- D93: the premade characters, converted and seeded (2026-12-16)

### 89.1 What landed

Three files, and the converter is not one of them:

- `spacemarches/fixtures/ep2e_premade_characters.json` (529 KB) -- the sixteen characters. Each
  carries its key, its name, the Foundry actor it came from, the PDF it was read against, the
  point-buy document in our own shape, and a line-by-line record: collection, name, uid, points,
  `source` (`actor` or `pdf`) and `via` (why it resolved).
- `spacemarches/management/commands/seed_premade_characters.py` -- the only way the sixteen come
  into being.
- `spacemarches/test_premade_characters.py` -- ten pins.

The converter stays out of the tree on purpose (87.4): what ships is the data, and the method is
this section. The fixture's own `_comment` and `source` name the repository, the commit
(`88474c5`), the actor path and the PDF base, so a later reader can go and check.

### 89.2 The measured shape

**602 lines** across the sixteen -- **550 design lines**, **7 named-only lines**, **45 narrative
lines** (the three motivations of fifteen of them; Elis's three motives are all rep designs, so he
has none). **0 unresolved, 0 ambiguous.** Per character: Dante 39, Hex 48, Qi 35, Sava 35,
Chi 38, Killjoy 39, Njal 38, Zahiri 34, Astika 33, Jinx 36, Shrike 37, Whisper 43,
Amaru Timoti 38, Berk 37, Elis 34, Pivo 38.

Seeded on the dev database: 16 characters owned by `st_probe` (a storyteller, so they land on the
GM / Admin Roster and not on a player's), each with a hub, a sheet of 42 to 55 rows, and exactly
one revision.

### 89.3 The three sources, and which one wins

- **Structure from the actor** -- aptitudes, skills, sleights, motivations, the seven reps, flex,
  the morph, the four lifepath names. It is the only source for them.
- **Items and their costs from the PDF** (87.6). The PDF's gear table is the character's own gear
  and not the morph's: the morph's kit comes with the morph design, and the printed table agrees
  (for every one of the sixteen, no item in the table belongs to the morph).
- **Identity from our table.** A printed name is resolved against our rows, never against the
  Foundry pack's -- the two id spaces are disjoint (87.6), so a name that matches a Foundry item
  is not yet a row of ours.
- **Ownership of a trait from the morph's own design.** Not from the actor: see 89.4.

### 89.4 The decisions, and what they cost

1. **A trait belongs to the morph if the morph's design carries it.** The actor copies the morph's
   traits into its own item list -- "Exotic Morphology" is on eight of the sixteen actors -- so the
   actor alone cannot say whose trait it is, and the PDF's two-column layout does not survive text
   extraction. The Foundry pack's morph design can ("Bouncer" carries Limberness; "Neo-Octopus"
   carries Exotic Morphology, Non-Human Biochemistry and Limberness), and so can the PDF's own
   "Morph Traits:" line. The union of the two is the morph's set; the rest are the character's.
   Without this, eight characters carried their morph's traits as their own, twice over.
2. **The actor's traits are the character's; the PDF's EGO TRAITS list is the check on them.** Where
   the actor leaves the character with no traits of their own -- Zahiri's actor carries one trait
   and it is the morph's -- the PDF's list is what the character has ("Pain Tolerance",
   "Stalwart"). Where the actor does carry traits, they stand.
3. **A name difference is recorded, not resolved.** Nine differences between the book and the
   Foundry, nearly all of them the same trait under two names: the book prints "Mental Disorder
   (Paramnesia)" where the pack says "Paramnesia"; "Mental Disorder (PTSD)" against "Post
   Traumatic Stress Disorder (PTSD)"; "Mental Disorder: Alien Behavioral Disorder" against "Alien
   Behavior Disorder"; "Drone Afinity" (the book's spelling) against "Drone Affinity". The one
   that is not a name difference: Chi's actor carries "Enhanced Behavior" and the PDF's EGO TRAITS
   *summary line* does not print it -- the PDF's TRAITS block does, as "Fork Cooperation (Level
   2)", so the actor is right and the summary line is short. Chi's morph traits are read the same
   way: the pack's Sylph design lists no traits at all, and the PDF's line says "Striking Looks".
4. **Seven wares our table does not hold stay named.** Spy Nanoswarm (Sava, Killjoy, Amaru
   Timoti), Scout Nanoswarm (Killjoy), Dwarf Bot (Astika), Gnat Bot (Jinx), Guardian Angel Bot
   (Shrike). Each is a custom line carrying its own name, and each is reported -- a name that
   pretends to be a design is worse than a line that admits what it is.
5. **The document's shape is ours, not the client's.** The reputations carry `points` (not
   `score`), the skill packs carry `skills: {}`, the motivations are keyed `mot_N` with an `i_`
   cause and an `h_` description, and the morph's embed key is the uid's third segment -- the
   option's key, which is a slugified entry id and not the entry id's tail. Getting that last one
   wrong left all sixteen morphs unnamed, which is how the first pin in this slice came to be
   written.

### 89.5 The pins -- and the two of the first ten that were not pins

Six pins hold the fixture and four hold the seed. The two that had to be replaced were not pins at
all, and both failed the same way: they could not fail.

- **The round trip.** `rows + remainder` reproduce *any* document. Eight deliberate malformations
  -- a motivation without a cause, languages as a string, an aptitude as a raw dict, a collection
  as a list, a string in `points`, an empty morphs collection, a `lifePath` block, a trait with a
  `points` key -- all round-tripped cleanly. Replaced by a pin that asks the service the way the
  sheet does: every collection the fixture holds must come back as rows of the kind that kind of
  line is read into (`LINE_FIELDS`), one row for every entry, and the document must come back
  exactly as it went in.
- **"A name the table can answer is not kept as a custom line."** The test database holds no
  `Ep2Entry` rows at all: the migrations do not load the fixtures, only the seed commands do. The
  pin was therefore asking an empty table and passing whatever the fixture said. It now loads the
  table from the shipped data first (`seed_ep2_data` and `seed_meshnet_data`) and holds the
  fixture to it.

### 89.6 Non-vacuity

Nine reverts, each run against the module, each restored afterwards by copy (never `git checkout`,
which would throw away work in the tree): **A** a morph whose uid designs nothing; **B2** a
named-only line renamed to a row we hold; **C** a document entry dropped while the record keeps
it; **D** a builder collection missing; **E** a line the document carries missing from the record;
**F** the seed stores no rows; **G** the seed ignores `--create-only`; **H** the naming path
returns nothing; **I** a collection the service has no kind for. **All nine fail as they should**,
and the tree was green again after each.

### 89.7 The seams this does not close

- **592 of the 738 rows the sixteen seeded sheets hold do not link to a table row.** This is the
  old seam, not a new one: the live sheets have 22 rows and 2 links. The cause is the id form --
  the export writes `pack:type:key` and the resolver tries `key` and `pack:key` -- and it is
  recorded in 88.4, not fixed here.
- **The psi sub-strain has no row kind.** It rides in the remainder: preserved, not editable. Two
  of the sixteen carry one.
- **The points land nowhere.** `Ep2Entry` has no cost field. The PDF's costs are read to tell two
  same-named items apart and are not carried on the line.
- **The converter is not in the tree.** Re-running the conversion means re-doing the work. That is
  the decision in 87.4, and it is a decision, not an oversight.

### 89.8 Not yet built

- **The customs.** Ari's order: the EP pregenerated first, then the customs -- so the sixteen
  above are the first half of that.
- The converter in the tree.
- The sub-strain as a recursive bundle on the sheet (its grants are in `system["corpus"]` and
  nothing reads them).
- The corpus's points, which need a decision about where a cost lives.
## 90. The D93 surface walk

Walked on :8812, signed in as `st_probe` (pk 10, storyteller, not staff), against the sixteen
seeded premades.

### 90.1 The record renders its content correctly

Dante's sheet page (`/spacemarches/dossier/dante/sheet/40/`) -- the server's own reading, headed
"SHEET AS THE SERVER READS IT" -- names every line:

- Morphs: `Neo-Gorilla`
- Traits: `Adaptability`, `Psi Defense`, `Resources` -- the character's own three. The morph's own
  traits are not among them, so the rule in 89.4 holds on a surface and not only in the fixture.
- Gear, all fifteen: `Anonymizer`, `Archive`, `Armor Vest (Light)`, `Dino Pet`, `Fake Ego ID`,
  `Fokus`, `Medichines`, `Medium Pistol`, `Pusher Swarm`, `Smart Clothing`, `Specimen Container`,
  `TacNet`, `Tools (Kit)`, `Twitch`, `VPN`
- Languages: `English`, `Mandarin`, `Spanish`
- Motivations: `Support -- Enjoy Life`, `Support -- Science`, `Support -- Venusian Interests`
- Skill packs: `Background: Freelancer`, `Career: Genehacker`, `Interest: Forensics Specialist`,
  `Faction: Venusian`

Dante's description reads "We're going to need some extra sets of arms to help us with this
project." -- the actor's entities are decoded on the way in.

### 90.2 The hub's stats block renders `???` for every skill and every ego trait

`/spacemarches/dossier/dante/` mounts the **client bundle**, not the server's fallback:

```
<span class="rich-tooltip-anchor">???</span>
```

`rich-tooltip-anchor` occurs in `meshnet-embed.js`, `meshnet-stats.js` and their CSS, and in no
server template. The server's fallback is the other block shape -- the key/value list Curi's hub
shows (`CHARACTER_NAME`, `APTITUDES`, ...), which is what a reader sees when they are not the owner
and the sheet is not published.

It is one block on one page. `#meshnet-stats` is mounted on the hub and nowhere else, so Dante's
sheet page loads the same bundle and still shows the server's own list.

Per skill row the client renders three things: the name, a linked-aptitude badge and a number --
`???`, `COG`, `75`. The ego-traits row is three anchors, all `???`.

**Four name forms, all `???`.** Each was written into Dante's stored document in turn, the hub
reloaded after each:

| the design's `name` | where it comes from |
|---|---|
| `m_myzggQ` | the export's raw payload, as the fixture was committed |
| `myzggQ` | the bare i18n key -- which the client's own table *does* hold |
| `Athletics` | the plain English |
| `i_Adaptability` | the server's `_tagged_text` form |

The plain form was tried on both kinds -- `Athletics` on the skills, and `Adaptability`,
`Psi Defense`, `Resources` on the traits -- and both render `???`. Five name forms, two design
types, and not one of them renders.

So the client's naming does not consult the embedded design's `name` in any form we can produce.
It *did* find the design: the aptitude badge and the cost are rendered from it, and the document's
own skill entry (`{"design": {"uid": ...}, "points": 75, "type": "activeSkill"}`) carries neither.

**Why the bare key does not rescue it.** The client's table is keyed by the export's i18n hash and
holds the English for it -- `"myzggQ":["Athletics"]`, `"BOFI1o":["Adaptability"]`. That table holds
none of our ids and none of our names: `a0JqaPCfT0B5KYDp` 0, `36N5dXi28w5OUelK` 0,
`ep-crb-neo-gorilla` 0, `Neo-Gorilla` 0. The keys in our table and the keys in the client's
catalogue are two id spaces, and they are disjoint -- the seam 87.6 named, now visible on a
surface.

### 90.3 Not D93's mechanism, but D93 is the first slice to show it

| revision | packs | design names |
|---|---|---|
| Curi rev 1 | 0 | -- |
| Blank rev 1 | 0 | -- |
| Specter rev 1-3 | 0 | -- |
| Dante rev 1 | 1 | `i_Neo-Gorilla`, `i_Dino Pet`, ... |

Every character before D93 stored no embedded pack at all; the sixteen premades are the first
documents that embed one. The mechanism is older than the slice: the client resolves a design
against its own bundled catalogue, which is keyed by the fork's i18n hash, while our rows are
keyed `ep-crb:<type>:<key>`.

### 90.4 The fixture gap that is ours

The client's own field list -- `fullName`, `concept`, `gender`, `background`, `career`, `interest`,
`faction` -- has no counterpart in the fixture's `pointBuy` half, and the hub's `Background:` value
is an empty span. The server reads the skill packs instead and prints `Background: Freelancer`
correctly; the client reads the four fields and prints nothing. The fixture carries the names in
one place and the client looks in the other.

Two more observed and not yet diagnosed: the motivations render as `+`, `+`, `+`, and the
languages render empty. The fixture holds languages as our server's shape -- a plain list -- while
the client's model wraps them as refs.

### 90.5 The decision this needs

Not taken here. The choices:

1. Carry the four lifepath fields in the fixture's point-buy half as well -- a D93.1: re-run the
   converter, re-seed, re-pin. Small, ours, and it closes the first half of 90.4.
2. Treat the client's naming of our designs as its own slice. The bundles are vendored and
   byte-fingerprinted against `spacemarches/fixtures/meshnet_document_contract.json`, so the
   question is real: change what we embed, or accept `???` on the client-rendered surfaces and
   read the record on the server's.
3. Neither, and go on to content -- the customs.

**Correction, 2026-12-16 (91.2).** Option 1 calls the missing thing a field in the fixture's point-buy half. The vendored component's `PointBuy` schema has no `background`, `career`, `interest` or `faction` key, so adding four scalars there would be ignored. It builds those four `details` values from `skillPacks.<slot>.design.name` instead. The gap is a missing embedded skill-pack design, not a missing scalar; the shape of D93.1 changes with it.

### 90.6 What the walk cost

The four name forms were probes against Dante's stored document. The seed rewrote it back from the
fixture (`1 rewritten`) and the re-seed's extra revision was deleted, so the sixteen premades hold
one revision each again. Suite from `2782805`: `2207 tests`, `OK (skipped=1, expected failures=1)`,
parallel 91.126s and serial 834.318s.
## 91. Brief -- D93.1 is a missing embedded design, not a missing point-buy field (2026-12-16)

This is the heartbeat continuation of the D93 thread. It is a brief and a work record: no code,
fixture, seed, database row or branch changed. Nothing was pushed, and `production-readiness` was
not touched. The tree stayed at `9ff5f2a` (main, 98 ahead of `origin/main`, clean).

### 91.1 What section 90 concluded

The walk (90.4) found the hub's client-rendered `Background:` value empty, with the server's own
`Background: Freelancer` line correct beside it. Section 90.5 offered three next moves, the first
of which was to carry the four lifepath fields in the fixture's point-buy half. That option names
the wrong half, and taking it would write four keys the component never reads.

### 91.2 What the component actually reads

Three places in `spacemarches/static/spacemarches/meshnet-embed/meshnet-stats.js` settle it:

- The `PointBuy` model lists `aptitudes`, `aptitudeTemplate`, `concept`, `config`, `currentStep`,
  `description`, `egoTraits`, `egoType`, `expertTraining`, `flexPoints`, `fullName`, `gear`,
  `gender`, `languages`, `morphs`, `motivations`, `museKnowSkillDesign`, `museName`, `name`,
  `packDepIds`, `reputations`, `skillPacks`, `skills`, `sleights` and `subStrains`. No lifepath
  scalar is among them.
- `extractEgoDesignData()` builds `details` as `{fullName, concept, gender}` from the point-buy
  scalars plus `{background, career, interest, faction}` from
  `this.skillPacks.<slot>?.design.name`. The skill-pack record is the source of all four names.
- The detail renderer walks the `egoDetail` enum (`Fr(Xi)`) and draws a row only when
  `resolve.plain(details[key])` is non-empty. An absent design means an absent value, not the
  `???` that the design-name renderer falls back to; the two symptoms in 90.2 and 90.4 are
  different failures with one cause.

`resolve.plain` reads a text object's `.value`; a bare JavaScript string has none and returns the
fallback. That is why the four raw-string name probes in 90.2 could not rescue a name even when
the bare hash was in the bundle's own catalog. A name in this document has to be a text object
(`plain`, or `msgPlain` with a catalog id), not a bare string.

### 91.3 What is already in our tree, measured

- All sixteen premades fill all four slots: 64 slot references and **48 distinct**
  `skillPack:ep-crb:<hash>` uids (background 10, career 12, interest 12, faction 14).
- All **48** resolve to `Ep2Entry` rows, each with `system.skillPackType` set to the matching
  slot and a human `name` (Freelancer, Genehacker, Forensics Specialist, Venusian, ...).
- The bundle's English catalog carries the id in every one of the 48 rows' `system.name` (`m_`
  prefix). No hash is missing; the knowledge is in our table and in the vendored catalog.
- Not one of the sixteen `document.packs.ep-crb.designs` maps has a `skillPack` key. The maps
  hold tech, activeSkill, trait, service, armorMod, chemical, software and, on two characters
  each, gammaSleight / chiSleight / exovirusSubstrain, and one digitalForm. The four
  lifepath designs are referenced but never embedded, which is exactly what the component asks
  for before it can name them.

### 91.4 The slice this suggests -- not built

A D93.1 would embed the 48 distinct designs, keyed by the third segment of the point-buy uid (the
same rule 89.4 established for the morph's embed key), under
`document.packs.ep-crb.designs.skillPack`, with `type: "skillPack"`, the row's `skillPackType`,
and a text-object `name`. Which text object renders (`plain` with the row's `name`, or `msgPlain`
with the catalog hash from `system.name`) is an open question: a live walk is needed, because a
pin can pass on the payload while the component still draws nothing. The decision in 90.5 between
fixing our fixture, changing the vendored bundle, and going on to the customs is **not taken
here**; this brief only corrects what the first option would actually have to change.

Pins for that slice should ask the payload the hub hands the component, not the fixture alone:
each of the four slots resolves to a design in the same embedded pack, the design carries the
matching `skillPackType`, and its name is a text object whose resolved value is the table's
name. Non-vacuity: drop one embedded design and one pin must fail. The re-seed rewrites all
sixteen and adds a revision each, so a walk has to restore one revision per premade afterwards
as 90.6 did.

### 91.5 Deliberately not built here

No fixture rewrite, no re-seed, no client-bundle change, no new test, no suite run, no live walk.
The browser pane exposed no tab in this session, so there was no way to distinguish the two text
forms on a surface; choosing one from source-reading alone would have repeated the instrument
trap. The customs remain blocked on Ari's content, not on this finding.

### 91.6 Work record for this heartbeat

- Read the tree: clean at `9ff5f2a`, `main` 98 ahead, nothing pushed, no production branch.
  No other session was mid-slice (no dirty paths, last commit 01:22 against a 02:03 clock).
- Read sections 88-90, the D93 commits (`2782805`, `809c891`, `a25b59c`, `9ff5f2a`) and the
  vendored `meshnet-stats.js` read path for the detail rows.
- Measured the fixture (16/16 slots, 48 uids, no embedded skillPack design) and the dev DB
  (48/48 rows with the right `skillPackType`) read-only, through the project venv.
- Appended this section and the dated correction to 90.5. Nothing else in the checkout moved.
## 92. D95 -- the lifepath pass: brief

> Renumbered from 91 on 2026-12-16: 91 above is the D93.1 brief. This brief was committed as "91 D95" in `d8c1f75` before the collision was noticed. The as-built is 93.

Ari: *"Lifepath would be ideal - since we have all the pieces for that for a refresh/pass."*

### 92.1 What the request assumed, and what is true

The request assumes the pieces are in place. They are. The assumption that does not hold is the
other one -- that the material has to be *made*. It does not.

| the piece | measured |
|---|---|
| the fixture | `spacemarches/fixtures/ep2e_lifepath_tables.json`, 899,624 bytes, **74 tables / 1,617 entries** |
| the seeder | `seed_lifepath_data` -- `--fixture`, `--dry-run`, `--create-only`, `--overwrite-custom`; preserves `is_custom` |
| the services | `lifepath_service.py` 1,693 lines, `lifepath_parser.py` 1,539, `lifepath_import.py` 270, `discord_lifepath.py` |
| the surface | `lifepath_views.py` 523 lines, **10 routes** under `/spacemarches/lifepath/` -- index, start, wizard, roll, choice, skip, reroll, gear-packs, overflow, finalize, export |
| the pins | **84** across six modules -- `test_lifepath.py` 19, `test_lifepath_bypass.py` 17, `test_dossier_lifepath.py` 16, `test_lifepath_overflow.py` 13, `test_lifepath_web.py` 11, `test_lifepath_fixes.py` 8 |
| the deploy | `docs/ec2-deployment-guide.md:80` runs `seed_lifepath_data --create-only` |
| **this dev box** | `LifepathTable` / `LifepathEntry` / `LifepathSession` = **0 / 0 / 0** |

So the pass is not a conversion. It is a load, a walk and a reconciliation. And the dev box is the
empty one: the guide seeds production, and nothing has ever seeded this checkout.

### 92.2 The shape of the fixture

```
package     7   starting-flex, aptitude-template, native-tongue, background-path,
                career-path, interest, faction
subtable   26   background-colonist .. background-uplift (10), advanced-age,
                career-academic, career-covert-op, career-enforcer, ..
event       9   youth-event, age, pre-fall-event, fall-event, post-fall-event,
                firewall-event, gatecrashing-event, crime-event, story-event
gear_pack   2   gear-pack-campaign, gear-pack-profession
reference  30   random-motivations, morph-type, morph-{biomorphs,pod-biomorphs,
                uplift-biomorphs,synthmorphs,infomorphs,flexbot-modules,axles},
                sleight-type, watts-macleod-strains, psi-{chi,gamma}-sleights, disorders
```

`sort_order` runs 10 to 740, and every table's `step_number` is `null` -- the fixture carries the
order, not the step, so which step a table belongs to is the wizard's business.

### 92.3 What the pass is

1. **Load it.** `seed_lifepath_data` on the dev box, then once more with `--create-only`: on a
   loaded database it must report nothing to do, which is the idempotency the deploy depends on.
2. **Measure what landed** -- 74 / 1,617, by category, and that the two tables the wizard names by
   slug (`gear-pack-campaign`, `gear-pack-profession`) are present and `is_active`.
3. **Walk the surface** as a player, signed in as a non-staff account: `/spacemarches/lifepath/`,
   start, Steps 1-15, finalize, export. This checkout has never done it, so the walk is the first
   evidence the wizard runs on the shipped fixture and not only on tables the suite builds.
4. **Reconcile the two representations.** The lifepath material is in the tree twice: these 74
   tables, and the corpus's `ep2e_{backgrounds,careers,interests,factions,gear_packs}.csv`, which
   D88 already brought in as **56 `skill_pack` rows** carrying `system.skillPackType`. The pass
   measures whether they agree -- a `background-freelancer` subtable against the corpus's
   `Freelancer` -- and records which one a character is built from.
5. **Record** the as-built in 93, with counts taken from the commands that ran.

### 92.4 What the pass is not

- Not a converter. Nothing new is parsed.
- Not a rename of the corpus rows.
- Not a change to the wizard, the services or the pins. If the walk finds something broken it is
  recorded, and taken as its own slice.
- Not production. Nothing is pushed, and `production-readiness` is not touched.

### 92.5 The question this pass answers

The premade characters carry their lifepath as *names on `skill_pack` rows* -- `Background:
Freelancer`, read from the sheet's own document. A lifepath-built character will carry it as *a
session and its rolls*. Whether those are one fact in two tables or two facts is what step 4
measures, and it is the same question D93.1 would have answered from the other side.

## 93. D95 -- the lifepath pass: as-built (2026-12-16)

The pass ran as 92 said it would: a load, a walk, and a reconciliation. No code changed, and
every number below comes from the command that produced it.

### 93.1 The load

`manage.py seed_lifepath_data` on this dev box, which held 0 tables -- production already runs it
(`docs/ec2-deployment-guide.md` step 4), so this box was the empty one, and
`ensure_lifepath_seeded()` (`lifepath_service.py:183`) self-seeds from the fixture the moment a
wizard is opened. The 0 was a lazily-healed state, not a gap.

- dry run first: 74 tables / 1,617 entries.
- the load: tables (74 created, 0 updated, 0 custom-skipped), entries (1,617 created, 0 updated,
  0 custom-skipped).
- the idempotency re-run with `--create-only`: tables (0 created, 74 kept, 0 custom-skipped),
  entries (0 created, 1,617 kept, 0 custom-skipped).

What landed: `LifepathTable` 74, `LifepathEntry` 1,617. By category -- reference 30, subtable 26,
event 9, package 7, gear_pack 2. 74 of 74 tables `is_active`, 0 `is_custom`; 1,497 of the 1,617
entries carry `effects`, 52 carry `next_table_slug`. Every `step_number` is null; the order the
wizard walks is `sort_order` (10-740).

Nothing in D95 is a behaviour, so the suite is a check that the load disturbed no surface, not a
check of new work. The six lifepath modules only, per Ari's standing instruction: **84 tests, OK,
37.105s** (parallel).

### 93.2 The walk

Signed in as `walkthrough`; `/spacemarches/lifepath/` on the shipped fixture; session "Lifepath
Probe" (pk 1) walked from step 2 to step 15, 25 entries left in its roll log. What the walk
showed working, on a surface:

- **Chained tables.** Step 6 rolled `advanced-age` and its 1d100=92 brought "In your 80s"; the
  age became **83 (80s)** and stayed, in the sheet and in the finished document.
- **A choice** at step 13 (Campaign Event: Firewall / Gatecrashing / Crime / Skip) and an
  **optional** step 14 (Story Event, skippable).
- **The 80 cap.** Step 15 opened with `Research -- 85 pts, capped at 80 - 5 pts over` and "Over
  80: 1 skill(s), 0 rep network(s) above the cap", with the roll-over dropdown (`Target field for
  Research overflow`) and two gear-pack selects, the profession one labelled **"Scientist
  recommended"** off the career. `Save Gear & Motivations` then `Finalize & Save to Roster` wrote
  the character: "Life Path saved as 'Lifepath Probe'. It's in your Character Roster." The roster
  at `/spacemarches/characters/` shows it **Completed**, source **Life-Path**, `Freelancer --
  Self-Reliant - Scientist -- Field Scientist`, FACTION Hypercorp, INTEREST Async, MORPH
  Hypergibbon, aptitudes COG 15 / INT 15 / REF 20 / SAV 10 / SOM 20 / WIL 10.

### 93.3 The document the walk produced

`GeneratedCharacter` pk 58, `source_system="life_path"`, `status="completed"`, owner
`walkthrough`. Top keys `type, createdAt, packs, pointBuy, lifePath`.

- **`packs` is empty** -- the same state as every character before D93. The hub's `???` is
  unchanged by this pass, and 92.2 stands: the component names the four slots from
  `this.skillPacks.<slot>?.design.name`, and this document offers it no embedded design to name
  from. A lifepath character hub would show the same empty rows.
- `lifePath` holds `session_id, sheet, history, unmatched_packs, morphs, traits, sleights`. The
  lifepath's facts are in `lifePath.sheet`: `background "Freelancer -- Self-Reliant"`, `career
  "Scientist -- Field Scientist"`, `interest "Async"`, `faction "Hypercorp"`, `languages
  ["Cantonese/Yue"]`, `gear` (every line carrying its `pack_source`), `motivations ["+Education",
  "-Hypercorps", "+Self-Reliance"]`, `morph`, `age_label "83 (80s)"`, beside the overflow
  machinery (`skill_overflows`, `rep_overflows`, `skill_debt`, `know_debt`, `rep_debt`). The
  wizard's own sheet is this block; the point-buy half is derived from it.
- **`pointBuy` carries no `background`, `career`, `interest` or `faction` key at all**, and its
  `languages` is `[]` while `lifePath.sheet` holds both languages. What it does carry is skills
  20, reputations 4, motivations 3, and `skillPacks` **2 of 4**. So 90.4's reading was right and
  its first option was wrong for a second reason: the four names are not in *either* document
  at point-buy level. They are `lifePath.sheet` fields, and the component reads neither.

### 93.4 The reconciliation -- one fact, four slots, two depths

92.5 asked whether the lifepath tables and the corpus's 56 `skill_pack` rows are one fact in two
tables or two facts. Measured: one fact, at two depths.

| slot | lifepath material | corpus `skill_pack` rows | names that agree |
|---|---|---|---|
| background | `background-path` (d10, 10 rows), each chaining one of 10 `background-*` sub-tables | 10 | **0 of 10** by the table's `name` (`Table 4.3: Freelancer Sub-Background`); **10 of 10** by the slug tail |
| career | `career-path` (d10_pair, 16 rows), each chaining one of 14 `career-*` sub-tables | 14 | **0 of 14** by name; **13 of 14** by slug tail (`career-covert-op` vs "Covert Operative") |
| interest | the `interest` table, d10_pair, 18 rows (16 + a re-roll control) | 16 | **16 of 16**, exact row titles |
| faction | the `faction` table, d100, 22 rows | 16 | **15 of 16** -- `Regional` has no row; 7 rows are not packs |

**The two-level slots are exactly the ones that fail.** The bridge is
`_find_skill_pack_option(slot, selection)` (`character_sync_service.py:916`), an exact three-way
equality against that slot's own options, and the lifepath hands it **the rolled row's title**
for all four slots. On `interest` and `faction` the row title *is* the pack name, so 16/16 and
15/16 resolve. On `background` and `career` the roll lands on an entry *inside* the sub-table, so
the title -- "Self-Reliant", "Field Scientist" -- is not a pack name, and **no sub-table's own
name matches either**. The walk measured both halves of that: `lifePath.unmatched_packs
{"background": "Self-Reliant", "career": "Field Scientist"}`, and `pointBuy.skillPacks` carrying
only `interest` and `faction`.

So: **one fact, four slots, and the lifepath path resolves the two shallow ones.** This is not a
walk accident. A background or career pack cannot resolve for *any* character drawn from these
tables, because no name the bridge is given, at either level, equals a corpus pack name.

### 93.5 What this costs, and what it does not

- **Not points.** The roll's grants arrive -- the walk's 20 active skills, the 4 reputations, the
  3 motivations, the gear lines all landed. The resolved pack is written as `{"design": {"uid":
  ...}, "skills": {}}` (`character_sync_service.py:1324`), so a pack's part in the point-buy half
  is an identity, not a grant. What the two unmatched slots lose is that identity: a name and a
  reference. Whether the corpus pack would carry anything else is not measured here.
- **Not visible to the player.** `unmatched_packs` records it in the document, and the wizard's
  sheet prints `BACKGROUND Freelancer -- Self-Reliant` as if whole. Nothing on the surface says a
  pack was dropped.
- **Not the same seam as 90/92, and not fixed by the slice 91.4 describes.** 90 is the component
  failing to name a design it was never given; this is the lifepath failing to choose a design at
  all. D93.1 would embed the 48 premade designs and would leave this untouched.
- **Not the one-line fix it looks like.** "Let the bridge try the sub-table's name too" would
  change nothing as measured: the sub-table's `name` field is a book label (`Table 4.3: Freelancer
  Sub-Background`), not a pack name. The slug tail is what agrees (23 of 24, the 24th being
  `covert-op` against "Covert Operative"). A fix has to choose a level and a name form on purpose,
  and that is its own brief.

### 93.6 Recorded, and left alone

- Not fixed: the two-level bridge, the missing `Regional` faction pack, and the empty `packs`
  half. Each is recorded here and needs its own brief before it is a slice.
- Not touched: the wizard, `lifepath_service`, the pins, the fixture, the vendored bundle.
- On the dev box: `LifepathSession` pk 1 and the character it finalized (pk 58, "Lifepath Probe",
  one revision) stay as the walk's evidence. 74 tables / 1,617 entries stay loaded.
- The pass is closed. Nothing was pushed, and `production-readiness` was not touched.

## 94. Brief -- D96: the lifepath bridge chooses the wrong level (2026-12-16)

This is the heartbeat continuation of the D95 thread. Section 93.6 left the two-level bridge
recorded and explicitly not fixed: "a fix has to choose a level and a name form on purpose, and
that is its own brief." This is that brief. No code, fixture, seed, database row or branch changed.
The tree stayed at `e35a2e7` (main), clean, nothing pushed.

### 94.1 What section 93 assumed, and what the measurement says

93.4 measured *what the bridge is handed* and 93.5 concluded that the fix is not a one-liner.
Both are right, and both looked one level too low. The lifepath session already carries the level
the corpus names, in `state["background_group"]` and `state["career_group"]`; the finalize path
simply does not hand it to the bridge.

Measured on this dev DB, through the choices the bridge actually calls
(`get_sheet_skill_pack_choices()`, `spacemarches/services/character_sync_service.py:49`):

| name handed to `_find_skill_pack_option` | background | career |
|---|---|---|
| subtable `.name` (`Table 4.3: Freelancer Sub-Background`) | **0 of 10** | **0 of 14** |
| subtable slug tail (`freelancer`, `covert op`) | 10 of 10 | 13 of 14 |
| **parent row title / state group** (`Freelancer`, `Scientist`) | **10 of 10** | **14 of 14** |

The parent rows of `background-path` / `career-path` carry the group twice -- in their `title`
and in `effects.flags.background_group` / `career_group` -- and both spellings resolve. The two
`*Re-roll #2*` rows in `career-path` have neither and are not distinct careers. Every resolved
uid is the export's hash-keyed `skillPack:ep-crb:<hash>`; the 56 seeded `skill_pack` rows are
those export rows, so no corpus id-space conversion is involved.

The walk's character (pk 58) shows the seam directly. Its state has `background_group =
"Freelancer"`, `background_sub = "Self-Reliant"`, `career_group = "Scientist"`, `career_sub =
"Field Scientist"`. `lifePath.sheet` prints both levels (`Freelancer -- Self-Reliant`); the
point-buy half is handed only the sub, so `unmatched_packs` read `{"background": "Self-Reliant",
"career": "Field Scientist"}` and two slots were dropped. `get_sheet_skill_pack_choices()`
resolves Freelancer and Scientist to `skillPack:ep-crb:Svfo2Tm1kwBhQuRN` and
`skillPack:ep-crb:fqd83y1tGIajMFf1`.

### 94.2 The slice this suggests -- not built

At `finalize_and_export_session` (`lifepath_service.py:1470`), hand the bridge the group for
`background` and `career` (falling back to the sub for old or hand-edited sessions with no group);
leave `interest` and `faction` as they are, since their rolled title *is* the pack name. The
sub stays in `lifePath.sheet` and in `summary.concept`, so the player does not lose the detail the
wizard rolled. `normalize_life_path_raw_data` then writes the design uid exactly as it does today
for the two shallow slots.

Pins belong on the payload handed to the client -- `serialize_generated_character(...,
include_raw=True)["raw_data"]["pointBuy"]["skillPacks"]` -- not on `_find_skill_pack_option`:
four slots with the expected uids, no `unmatched_packs` in the stored document, and the two-level
sheet text still present in `lifePath.sheet`. Non-vacuity: revert the two group lookups and the
two missing-slot pins must fail.

Two things this brief does **not** decide:

- The D93.1 embedded-design gap (91.4) is a different seam. A lifepath character resolves its
  pack identity with this change; `document.packs` is still empty, so the hub's `???` stays.
- Existing character 58 and its revision are evidence, not a target. There is no backfill in
  scope; re-finalizing a session is a separate call with its own consequences.

### 94.3 Deliberately not built here

No code, pins, suite run, re-seed, re-finalize, client-bundle change or live walk. The browser
pane exposed no tab in this session (`getTab` timed out), so a surface walk is not available and a
pin alone must not be mistaken for one. Nothing pushed; `production-readiness` untouched.

## 95. D96 -- the lifepath bridge resolves the pack, not the rolled detail: as-built (2026-12-16)

94 chose the level; this is the slice. One behavior changed in one file, plus a new pin module.

### 95.1 The change

`finalize_and_export_session` (`lifepath_service.py:1470`) now builds one `skill_pack_labels`
tuple for the point-buy half: `background` and `career` take `state["background_group"]` /
`career_group` first, falling back to the old `*_sub` value for a session that never carried a
group; `interest` and `faction` are unchanged, because their rolled title is already the pack
name. The bridge (`_find_skill_pack_option`, `character_sync_service.py:916`) and
`normalize_life_path_raw_data` were not touched.

The rolled detail is not lost. `lifePath.sheet` still holds `Freelancer — Self-Reliant` and
`Scientist — Field Scientist`, and the stored `summary.skill_packs` still reads `Self-Reliant`
and `Field Scientist` -- that is the player-facing record of what was rolled. What changed is the
*pack identity* handed to the client: for the walk's character state it would now be
`skillPack:ep-crb:Svfo2Tm1kwBhQuRN` (Freelancer) and
`skillPack:ep-crb:fqd83y1tGIajMFf1` (Scientist), beside the existing Async and Hypercorp uids.

### 95.2 The pins

`spacemarches/test_lifepath_pack_bridge.py`, **3**, each on the payload a client is handed
(`serialize_generated_character(..., include_raw=True)["raw_data"]`) or on the stored document:

- all four slots reach the client as design uids, compared against the choices the bridge calls;
- the stored `lifePath` carries no `unmatched_packs` -- success is the key's **absence**, because
  `normalize_life_path_raw_data` drops empty audit keys -- and the two-level sheet text survives;
- a hand-edited session with `background_group=""` and `career_group=""` keeps its old labels and
  is still reported unmatched, so no character silently gains a pack it never rolled.

**Non-vacuity: two failures.** Reverting the two group lookups to the subs in a Temp copy made
the four-slot pin fail with two missing uids and the audit pin fail with
`{'unmatched_packs': {'background': 'Self-Reliant', 'career': 'Field Scientist'}}`. Restored from
the copy; `py_compile` clean.

### 95.3 Verified

Full suite on this tree, both shapes, counts taken from each run's own output:

- `manage.py test --parallel auto` -- **2210 tests, OK** (skipped=1, expected failures=1), 115.701s.
- `manage.py test` (serial, frozen tree) -- **2210 tests, OK** (skipped=1, expected failures=1),
  813.524s.

### 95.4 Not done, and why

- **No live walk.** The browser pane exposed no tab this session (`getTab` timed out), so the
  client-rendered names were not re-checked on a surface. The pins ask the payload, which is as
  far as evidence goes here; 91.4's warning about a pin passing while the component draws nothing
  still applies to the separate D93.1 gap.
- **Character 58 and revision 1 were not re-finalized.** They keep `unmatched_packs` as the D95
  walk's evidence. No backfill command was added; an existing lifepath character reaches the new
  behavior only when its session is finalized again.
- **D93.1 untouched.** `packs` remains empty for lifepath characters, so the hub's `???` for the
  four lifepath names is unchanged. This slice resolves a design identity; it does not embed one.
- **Regional / the seven non-pack faction rows, the sub-strain bundle, the Rep pass and the
  errata** are not in scope. No fixture, DB seed, bundle or production branch was touched;
  nothing was pushed.

## 96. Brief -- D93.1: the render-form question, settled from source (2026-12-16)

This is the heartbeat continuation of the D93 / D95 / D96 thread. It is a brief and a work
record: no code, fixture, seed, database row, bundle or branch changed. Nothing was pushed,
and `production-readiness` was not touched. The tree stayed at `bc26155` (main, 103 ahead of
`origin/main`, clean). No peer session was mid-slice: only the dev server started at 20:34
the previous evening was running, and `git status` was empty.

### 96.1 What D96 left open

95.4 named D93.1 as untouched: lifepath characters resolve their pack identity (D96) but
still embed no design, so the hub's `???` for the four lifepath names is unchanged. 91.4
wrote the D93.1 brief and held two questions open: which text object to put in an embedded
design's `name` (`plain` with the row's name, or `msgPlain` with the catalog hash from
`system.name`), and a live walk to confirm the component draws the four detail rows.
91.5 declined to choose the form from source alone. This section closes the first of those
from the vendored resolver; the second is still open, because the browser pane exposed no
tab again (`getTab` timed out).

### 96.2 The text-object form, settled from source

`spacemarches/static/spacemarches/meshnet-embed/meshnet-stats.js` carries the resolver verbatim.
The enum is `UW = {Plain:"plain", Rich:"rich", MsgPlain:"msgPlain", MsgRich:"msgRich"}`.
The `resolve` object is `{plain:a, plainValues:o, rich:s}`, and `a` is:

    function a(t,n){
      let r = t?.type===UW.MsgPlain ? e.translate(t.value) : t?.value;
      return r?.length ? r : (Gn(n)?n():n??``)
    }

`extractEgoDesignData()` builds the four values the walk read from
`this.skillPacks.<slot>?.design.name` (`[Xi.Background]` = `t?.design.name`, and likewise
Career / Interest / Faction); the detail renderer draws a row when `resolve.plain(value)` is
non-empty (91.2). Two consequences:

- `{"type":"plain","value":"Freelancer"}` makes `t.type !== MsgPlain`, so the resolver returns
  the literal `t.value`. No catalog lookup, no dependency on a hash being present in the
  bundle. This is the form D93.1 should embed.
- `{"type":"msgPlain","value":<hash>}` routes to `e.translate(t.value)`. The client's catalog
  is keyed by the fork's i18n hash (`myzggQ`, `BOFI1o`, ... in 90.2), a space disjoint from our
  `ep-crb:skillPack:<hash>` ids. Feeding it our hash translates to nothing. `msgPlain` is not
  merely unnecessary here; it is the wrong id space.

This reverses nothing observed on a surface: 90.4's five name forms that rendered `???` were
probes against the *skills / traits* design-name renderer, not against these four ego-detail
values, and 91.2 already separated the two paths. The finding is about which form can resolve
once a design is embedded; whether the embedded design then populates `t.design.name` at all
is the walk question below.

### 96.3 The fixture and table, re-measured read-only

- The fixture has 16 premade characters; **0** embed a `skillPack` design under
  `document.packs.ep-crb.designs`. The other design types carry a **bare string** name
  (e.g. `"i_Neo-Gorilla"` for a `tech` design), which `resolve.plain` would read as `undefined`
  and fall back -- so D93.1 must not copy the surrounding fixture's name form.
- The four slots hold 48 distinct uids: background 10, career 12, interest 12, faction 14.
  Each slot record is `{"design":{"uid":"skillPack:ep-crb:<hash>"},"skills":{}}` -- a uid and
  no name, so the component has to hydrate a design before it can draw a row.
- All 48 hashes resolve to `Ep2Entry` rows through the id-space transform
  `skillPack:ep-crb:<hash>` (fixture) <-> `ep-crb:skillPack:<hash>` (table `entry_id`). Every
  one carries `system.skillPackType` and a human `name` (Freelancer, Academic, ...). The table
  holds 56 `skill_pack` rows. No corpus-id conversion is involved.

### 96.4 The slice this suggests -- not built

A D93.1 would embed those 48 designs under `document.packs.ep-crb.designs.skillPack`, keyed by
the third segment of the point-buy uid (the 89.4 rule), each with `type:"skillPack"`, the row's
`skillPackType`, and `name:{"type":"plain","value":<row name>}`. Pins belong on the payload the
hub hands the component, not on the fixture alone: each of the four slots resolves to a design
in the same embedded pack, the design carries the matching `skillPackType`, and its `name` is
a `plain` text object whose resolved value equals the table's name. Non-vacuity: drop one
embedded design and one pin must fail. The re-seed rewrites all sixteen and adds a revision
each, so a walk has to restore one revision per premade afterwards as 90.6 did.

### 96.5 Still not decidable here

- **The walk.** 96.2 settles the form, not the surface. Whether hydrating the embedded design
  actually populates `skillPacks.<slot>.design.name` -- and the renderer then draws the row --
  is exactly what a pin on the payload cannot prove (the instrument trap, six recorded cases).
  91.4's warning stands: a pin can pass while the component draws nothing. The browser pane
  exposed no tab again, so no walk was possible.
- **The fix choice.** 90.5's decision between fixing our fixture, changing the vendored bundle,
  and going on to the customs is Ari's and is still not taken. This brief only fixes the form
  the first option would have to use.
- **Backfill.** Character 58 and its revision keep `unmatched_packs` as the D95 walk's evidence;
  no re-finalize is in scope. Regional, the seven non-pack faction rows, the sub-strain bundle,
  the Rep pass and the errata remain out of scope.

### 96.6 Work record for this heartbeat

- Read the tree: clean at `bc26155`, main 103 ahead, nothing pushed, no production branch.
  No other session was mid-slice (only the 20:34 dev server process; no fresh `manage.py`).
- Read sections 90-95 and the D93 commits (`2782805`, `809c891`, `a25b59c`, `9ff5f2a`).
- Tried to bind the browser in a fresh cell; `getTab` timed out (code 23), as in prior heartbeats.
- Read the resolver source in the vendored `meshnet-stats.js`: enum `UW`, `resolve.plain` (fn
  `a`), and `extractEgoDesignData()`'s four `skillPacks.<slot>.design.name` reads.
- Measured the fixture (16 premades, 0 embedded skillPack designs, 48 distinct uids across the
  four slots, bare-string names on the other types) and the dev DB (48/48 uids resolve to
  `skill_pack` rows with `skillPackType` and `name`; 56 such rows) read-only, through the
  project venv.
- Appended this section. Nothing else in the checkout moved.

## 97. D93.1 -- the four lifepath names get embedded designs: as-built (2026-12-16)

Section 96 settled the text-object form; this heartbeat applied it to the fixture. It is the
"fix our fixture" option of 90.5, taken under the autonomous-mode instruction and left for
Ari's review -- it was not an approved product decision. No code, seeder, dev-DB row or bundle
changed; only the two files named below. Nothing was pushed; `production-readiness` untouched.

### 97.1 The change

`spacemarches/fixtures/ep2e_premade_characters.json` gains 544 lines and loses none: for each
of the 16 premades, four `skillPack` designs are embedded under
`document.packs.ep-crb.designs.skillPack`, keyed by the third segment of the slot's
`skillPack:ep-crb:<hash>` uid (48 distinct keys, 64 designs total). Each design carries
`type:"skillPack"`, the slot's `skillPackType`, and
`name:{"type":"plain","value":<Ep2Entry.name>}` from our table row
`ep-crb:skillPack:<key>`. No other fixture content moved, and the surrounding designs' bare
string names were left alone (96.3).

`spacemarches/test_premade_skillpack_embed.py` adds three pins on the payload the hub hands
the component (`response.context["stats_embed"]["document"]`), not on the fixture file: every
slot's uid has a design in the same embedded pack; the design's `skillPackType` matches the
slot; its `name` equals the table name as a `plain` object. This is the shape 96.4 specified.

### 97.2 Verified

- Read-only cross-check against the dev table: 16 premades, 64/64 slots with an embedded
  design, 48 distinct uids, 0 missing table rows, 0 type/slot mismatches, 0 name-form
  mismatches; 56 `skill_pack` rows in the table.
- The three pins: OK in 3.612s.
- Non-vacuity: dropping one embedded design from the first premade makes all three pins fail
  (`KeyError` on the absent key plus two `assertIn`/lookup failures). The fixture was then
  restored byte-for-byte from a Temp backup; no `git checkout` was used.
- Full suite from the frozen tree at `f5bf6c5`: **2213 tests** OK -- parallel 95.926s and
  serial 819.837s, both with skipped=1, expected failures=1. The count is the new run's own
  output (2210 at D96 plus these three pins), not a note.
- CRLF preserved: fixture 21,882 CRLF / 0 lone LF; the new test was written LF and normalised
  on this box to 108 CRLF / 0 lone LF before the suite. `py_compile` clean, `git diff --check`
  clean.

### 97.3 Still open, deliberately not done

- **The walk.** `browser.getTab` timed out again (code 23), so the surface question survives:
  a pin proves the payload carries the text object, not that the component hydrates
  `skillPacks.<slot>.design.name` and draws the four rows (96.5, instrument trap). No live
  browser claim is made here.
- **The dev database was not re-seeded.** The fixture change reaches future
  `seed_premade_characters` runs only; a re-seed here would rewrite all 16 premades and add a
  revision each (96.4). No dev-DB row, revision or walk evidence was churned.
- **The fix choice remains Ari's.** This slice implements option one so the form can be
  reviewed; the other two options (vendored bundle, moving on to the customs) are not decided
  by a green pin. Character 58's `unmatched_packs`, Regional, the sub-strain bundle, the Rep
  pass and the errata remain untouched.

### 97.4 Work record for this heartbeat

- Found the fixture and the new test already dirty, mtimes 06:35:52 and 06:34:31 -0500
  against a 10:03 clock -- hours stale, not a live peer slice (only the two dev-server PIDs
  from the previous evening were running). Took ownership of that work rather than discarding
  or duplicating it.
- Verified its scope and byte shape, ran the pins and the non-vacuity revert, attempted the
  browser walk once, then ran both full-suite passes without editing the tree.
- Appended this section, then committed only the fixture, its pin module and this record to
  `main`. No other path was staged; nothing was pushed.

## 98. D93.1's surface question, closed from source (2026-12-16)

> **Corrected in section 99.** The resolver chain traced below is real, but the
> design scope it resolves against is built from the bundle's own three packs,
> not our payload's `document.packs`. The conclusion in 98.2-98.3 does not
> follow. Read 99 instead.

This heartbeat continues the D93 / D93.1 / D95 / D96 thread. The browser pane exposed no
tab again (`getTab` and `newTab` timed out with code 23; `listTabs` returned `[]`), so no
live walk was possible. This section closes the *hydration* half of 96.5 from the vendored
resolver: the chain from a slot's uid to a detail row's text is fully determined by source,
and the text D93.1 embeds satisfies every gate on it. Nothing changed in the checkout except
this record -- no code, fixture, seed, dev-DB row or bundle was touched. Nothing was pushed;
`production-readiness` untouched.

### 98.1 The chain, symbol by symbol

Read from `spacemarches/static/spacemarches/meshnet-embed/meshnet-stats.js` (offsets from this
tree; the bundle is 2,314,373 bytes on 27 lines, so it is minified):

- `EK.fromString` (~305,741): `fromString(e){let t=e.indexOf(`:`),n=e.lastIndexOf(`:`)+1;
  return EK.build({designKey:e.slice(n),packId:e.slice(t+1,n-1),type:e.slice(0,t)})}`.
  The fixture's `skillPack:ep-crb:Svfo2Tm1kwBhQuRN` therefore parses to
  `{type:"skillPack", packId:"ep-crb", designKey:"Svfo2Tm1kwBhQuRN"}`.
- `R9.getResolvedDesign` (~1,985,646): `byPack.get(e.packId)?.get(e.designKey)`, accepted only
  when `?.type === e.type`; `byPack` is built (~1,985,450) keyed by pack id then design key.
- `l0`, the skill-pack instance (~450,291): `get skillPackType(){return this.design.skillPackType}`.
  The four `skillPacks` getters (~454,416) wrap `t.skillPacks.nodes[slot]` in `l0.create` and
  return it only when `skillPackType === slot` (Background / Career / Interest / Faction).
- `extractEgoDesignData` (~460,254) builds `details` with `[Xi.Background]: t?.design.name`
  and likewise for the other three slots.
- `resolve.plain` (fn `a`, 96.2) returns `t?.value` literally for a `plain` object and
  translates only `msgPlain`; the detail renderer draws a row when that value is non-empty
  (91.2).

### 98.2 The payload satisfies every gate

On `dante`, `pointBuy.skillPacks.background.design.uid` is
`skillPack:ep-crb:Svfo2Tm1kwBhQuRN`, and
`document.packs.ep-crb.designs.skillPack.Svfo2Tm1kwBhQuRN` is
`{"name":{"type":"plain","value":"Freelancer"},"skillPackType":"background","type":"skillPack"}`
(97.2 measured this on all sixteen). So:

| gate | source | D93.1's payload |
|---|---|---|
| uid parses to a design identifier | `EK.fromString` | `type:skillPack`, `pack:ep-crb`, `designKey:<hash>` |
| design found by pack + key, type matches | `getResolvedDesign` | embedded at `designs.skillPack[<hash>]`, `type:"skillPack"` |
| instance answers the slot | `l0` / `skillPacks` getter | `skillPackType === slot` |
| name resolves to literal text | `resolve.plain` | `{"type":"plain","value":<table name>}`, non-empty |

The four detail rows' input is therefore non-empty plain text from our table, by construction.
This is the hydration question 96.5 left open, answered from source: the resolver's keys and
D93.1's embed keys are the same three segments of the same uid, and the name form is the one
the resolver reads literally.

### 98.3 What this proves, and what it does not

- It proves the *resolution chain*, not a *draw*. 90.2 observed the client bundle resolve
  designs from the same type-nested payload (the aptitude badge and cost on the skill rows),
  so the nested-by-type `designs` object is flattened into the flat `M.Collection` the pack
  model expects (`DesignPack.designs`, ~443,441); D93.1's `skillPack` entry sits in that same
  object and is treated the same way. No new design shape is introduced.
- It does not replace a walk. A screenshot of the four detail rows on a premade's hub is
  still the only surface evidence, and it remains unavailable here (the instrument trap,
  six recorded cases: a pin answers the payload, not the component). No surface claim is
  made from this section alone.
- Ari's fix choice (90.5: fix our fixture / change the vendored bundle / go on to the
  customs) is still not taken. D93.1 implemented option one for review; this section says
  what that option's chain looks like in the bundle, not that the option is accepted.
  Character 58's `unmatched_packs`, Regional, the sub-strain bundle, the Rep pass and the
  errata are untouched.

### 98.4 Work record for this heartbeat

- Tree clean at `cfb06a5` (main, 105 ahead of `origin/main` at `1a6dc91`, nothing pushed).
  Only the dev server started 20:34 the previous evening (PIDs 19652/25524, one MSYS nohup
  launch); no fresh `manage.py`, so no peer session was mid-slice.
- Confirmed the browser is unavailable: `getTab` timed out (code 23), `listTabs` returned
  `[]`, `newTab` timed out (code 23). The walk first attempted in 91.4 is still open.
- Read-only dev-DB check: 16 premades, 16/16 with embedded skillPack designs, 64/64 lifepath
  slots with an embedded design, one revision each -- the fixture change is already live on
  the dev database, so no backfill or re-seed was needed.
- Read the vendored resolver chain (98.1) and the fixture's payload shape (98.2). Appended
  this section; nothing else in the checkout moved.

## 99. Correction -- the client does not read our embedded designs (2026-12-16)

Section 98 traced `EK.fromString` -> `getResolvedDesign` -> `l0` -> `extractEgoDesignData`
-> `resolve.plain` and concluded that D93.1's embedded plain-object name satisfies every
gate. That conclusion is retracted. The chain is real, but I did not check where the
`byPack` map it resolves against is populated. It is populated from three packs **bundled
into the client**, never from the `document.packs` our fixture and pins edit.

### 99.1 The evidence, in the vendored `meshnet-stats.js`

- The mount (offset ~2,095,060) is `BPe(e)`: `let t=MPe(zPe)?.document;` then it creates
  the character from `NPe(t.pointBuy,!1)` only. It reads `t.pointBuy` and
  `t.pointBuy.packDepIds`; the fixture's `pointBuy` has **no** `packDepIds`, so
  `createSubScopeAndInject` injects no pack from our document.
- The string `.packs` occurs **0** times in the whole 2,314,373-byte bundle. The stats
  component never reads the `packs` key our payload carries, so the 64 designs D93.1
  embedded under `document.packs.ep-crb.designs.skillPack` are dead data on this surface.
- The design scope comes from `FPe()` -> `PPe(e)`, which maps over three constants
  `[_9,sNe,KMe]` (~2,093,805). Those are built by the bundle's own `finalizePackDetails`
  with ids `ep-crb` (~1,774,691), `ep-crb-gm` (~1,968,894) and a third -- the fork's
  extracted data, with design keys in the i18n-hash space 90.2 measured. Our hash
  `Svfo2Tm1kwBhQuRN` occurs **0** times in the bundle; our `ep-crb` pack is the bundle's
  own, not the one we embed.
- The server side adds no bridge: `component_document` -> `_point_buy_to_meshnet`
  (`sheet_embed_service.py:124`) remaps keys and aptitudes and sets empty collections;
  it neither injects `packDepIds` nor hydrates `design.uid` refs into the component's
  `custom` design shape.

So `t?.design.name` in `extractEgoDesignData` resolves against a bundled design (or the
fallback), not against any row of ours. D93.1's payload pins are pins on a field the
component ignores.

### 99.2 What this means for the open questions

- **The surface question is still open, and darker than 96.5 thought.** It is not that
  we have not walked to see whether the embedded design hydrates; the embedded design is
  not on the path the component reads at all. A walk would show the same `???` whether or
  not D93.1 embedded anything, so a green walk could not distinguish the two -- this is
  the instrument trap one level deeper than the six recorded cases.
- **Ari's 90.5 fix choice is genuinely still open, with one option now falsified in
  source.** Option 1 (fix our fixture) as D93.1 implemented it cannot change the
  client-rendered four names: the client uses its own bundled `ep-crb` pack. Options 2
  (change the vendored bundle) and 3 (go on to the customs) were never decided by a pin,
  and the byte-fingerprint contract on the bundles makes option 2 a real change. D93.1
  and its pins remain in the tree as the record of what was tried; they are not a closed
  gap.
- **Character 58's `unmatched_packs`, 592 of 738 unlinked rows, Regional, the sub-strain
  bundle, the Rep pass and the errata** remain untouched, as recorded in 89.7 and 97.3.

### 99.3 Work record for this heartbeat

- Followed the mount path after committing section 98, because 98.3's "the nested designs
  object is flattened into the flat `M.Collection`" was an inference I had not checked.
  It was wrong; the flattening is of the bundle's own packs, not ours.
- This section and the pointer at the top of 98 are the only changes. No code, fixture,
  seeder, dev-DB row or bundle was touched; nothing was pushed; `production-readiness`
  untouched. The browser pane remained unavailable (getTab/newTab code 23, listTabs
  empty), so no walk was attempted again.

### 99.4 Addendum -- the editor bundle does not read our packs either

The finding is not limited to the hub's stats component. `meshnet-embed.js` (the sheet
editor, loaded on `dossier_sheet_embed.html:12`) also has **0** `.packs` accesses in its
2,696,247 bytes. It reads `pointBuy.packDepIds` and resolves each id through
`ctx.getDesignPack` (~1,457,893) against the same bundled scope; the `dependencyPacks`
key it knows is an **export** shape, built by `y8e` (~2,693,341) from the scope's own
packs when saving. Our `packs` / `dependencyPacks` is an artifact the client writes,
not an input it reads back. So D93.1's 64 embedded designs are dead on both client
surfaces, and no bundle in this tree consults them.

This makes 99.2's conclusion about the fix choice firmer: neither surface a player
uses will show a name from our embedded design. It does not change what the *server*
renders (90.1's "Background: Freelancer" on the sheet page is server-side and
unaffected). No code or DB change; appended after the section was committed.

## 100. Heartbeat checkpoint -- the suite baseline at 370f0d6 (2026-12-16)

### 100.1 What this heartbeat was, and what it was not

The heartbeat asked to continue thread `02000498-e48b-45d2-9522-4c00359a5a25`. That thread
is not present in this conversation and no goal is set, so there was no in-flight slice to
resume. The checkout was clean at `370f0d6` (99.4) with no dirty files and no fresh mtimes,
so no peer session was mid-slice. This section records verification only.

The browser is still unavailable: `browser.getTab` timed out (code 23) and `listTabs` was
empty, as in 97.4 and 99.3. No walk was attempted. The fix choice in 90.5 / 99.2 remains
Ari's, and every open seam (character 58's `unmatched_packs`, the 592 unlinked rows,
Regional, the sub-strain bundle, the Rep pass, the errata) still needs a decision, so no
code, fixture, seeder, dev-DB row or bundle was touched here.

### 100.2 The suite, measured from the frozen tree

Both passes were run at `370f0d6` with no edits to the tree during or between them:

- `manage.py test --parallel auto` -- **2213 tests, OK** (skipped=1, expected failures=1),
  98.258s.
- `manage.py test` (serial) -- **2213 tests, OK** (skipped=1, expected failures=1),
  820.456s.

This is the count series as it actually stands, not the number carried in agent notes:
90.6 measured 2207 at `2782805`, before D95, D96 and D93.1 landed. The serial pass is the one
the API-throttle middleware can break (§78); it is green here. No test module was edited, so
discovery ran once per pass against the same tree.

### 100.3 Work record

Ran `manage.py check` (0 issues), then the two suite passes above. Appended this section and
committed only `docs/mesh-app.md` to `main`. Nothing was pushed; `production-readiness` was
not touched; no data moved.

## 101. Heartbeat checkpoint -- the suite baseline at 8db23dc (2026-12-16)

### 101.1 What this heartbeat was, and what it was not

The heartbeat again asked to continue thread `02000498-e48b-45d2-9522-4c00359a5a25`. The session
tools return `SESSION_TOOL_FORBIDDEN` for cross-session discovery and messages without an
interactive user turn, so the work continued in this checkout rather than in another session. The
tree was clean at `8db23dc` (§21 committed 15:05:40, clock 16:03); no file had a fresh mtime and
the only Python processes were the two `runserver 8812 --noreload` PIDs from 2026-12-15 20:34, not a
test run. `manage.py check` reported 0 issues. No production branch, push, dev-DB row, fixture or
bundle was touched here.

The browser was not retried: `getTab` had timed out in 97.4, 99.3 and 100.1, and no walk is claimed.

### 101.2 The suite, measured from the frozen tree

Both passes ran at `8db23dc` with no edits to the tree during or between them:

- `manage.py test --parallel auto` -- **2213 tests, OK** (skipped=1, expected failures=1), 98.033s.
- `manage.py test` (serial) -- **2213 tests, OK** (skipped=1, expected failures=1), 900.990s.

The count is the same as §100's at `370f0d6`: §21 was a brief-only commit, and D93.1's test was
already present (uncommitted) when §100 ran. This is the baseline against which D97's seven pins
are measured in `docs/ep2-content-import.md` §22.4 -- 2220, both passes green.

### 101.3 Work record

Ran `check`, the two suite passes above, and read-only grant measurements on the dev DB. The
D97 resolver and its pins landed after those passes; their own suite run is recorded in §22.4.
Nothing here changed a player surface, and nothing was pushed.

## 102. D93.1's surface question, closed on a surface (2026-12-16)

§98 closed it from source and §99 went further: the client does not read our embedded designs. What
was missing was a live negative. Every heartbeat run of 2026-12-16 records the browser as
unavailable -- `getTab` timed out in §97.4, §99.3 and §100.1, and §101.1 did not retry it. This
session had a browser, and ran five probe rounds against the live hub.

### 102.1 The mount is owner-only, and that sets the probe identity

`_stats_embed_payload` (`views.py:1941`) hydrates only when `clearance["is_owner"]`
(`views.py:1957`). A non-owner gets the hub with no `#meshnet-stats` mount at all and the server's own
rendered fields instead, so the seam cannot be read as `walkthrough` -- that account owns the record
but not the sheet. Everything below was read as `st_probe` (Dante's owner) on
`/spacemarches/dossier/dante/`.

Baseline readout, and the readout after every probe: **13 `???`** (10 skills, 3 ego traits),
`Background:` empty, `Motivations +,+,+`, `Languages` empty.

### 102.2 Five probes, five nulls

1. **A name on the reference.** `pointBuy.skillPacks.<slot>.design.name`, set on the row's own
   reference.
2. **An embedded `skillPack` design.** `{"name": {"type": "plain", "value": "Freelancer"}}`, then the
   `msgPlain` form `{"type": "msgPlain", "value": "<catalog id>"}`, under `packs.ep-crb.designs`.
3. **The bundle's own string form.** `"plain-Freelancer"` and `"msgPlain-m_CxpoDo"`, in the same
   place.
4. **A synthetic control.** One embedded `activeSkill` design's `name` set to a plain `CONTROL`, in
   the object form and then the string form. The skills row still read `???`.
5. **The key space.** `pointBuy.packDepIds = ["ep-crb"]`, plus two references retargeted into the
   bundle's own i18n keys as measured in §90.2 -- `activeSkill:ep-crb:myzggQ` (Athletics) and
   `trait:ep-crb:BOFI1o` (Adaptability).

The payload provably carried every one of them. Read back out of the DOM's
`#meshnet-stats-payload`: `document.packs.ep-crb.designs.skillPack.Svfo2Tm1kwBhQuRN.name` was
`{"type": "plain", "value": "Freelancer"}`; `document.dependencyPacks[0].designs` held both; and
`pointBuy.skillPacks.background` was `{"design": {"uid": "skillPack:ep-crb:Svfo2Tm1kwBhQuRN"},
"skills": {}}`. **The writes arrived and the render did not move.**

Probe 4 is what makes the other four mean something. A payload change that *should* have moved the
readout did not, so the nulls speak about the component rather than about the writes.

### 102.3 The store a probe must write

The first probe returned null for the wrong reason. It wrote `SheetRevision.document`, which **no
reader reads**; the hub's payload comes from `sheet_embed_payload` (`sheet_embed_service.py:826`) ->
`live_document_of` (`sheet_entry_service.py:578`), which re-derives the point-buy half from the
`SheetEntry` rows and falls back to `raw_data`. A `pointBuy` key written into `Sheet.remainder` is
overwritten by that rebuild. This is the seventh form of the standing trap (**an instrument's verdict
is not the system's behaviour**): a probe that writes a store no reader reads returns a null that says
nothing. The control in probe 4 is the fix, and it is the reason the fourth round is quoted here and
the first is not.

### 102.4 The decision, taken

Ari, 2026-12-16, on §90.5/§99.2: **go on.** The hub's stats block stays a known seam -- it is
read-only decoration on the owner's own view, and every name the *server* renders is correct (§90.1;
the rail, the review page and the hub have read our table since D90/D91). The other two paths are not
foreclosed: change the vendored bundle (byte-fingerprinted against
`spacemarches/fixtures/meshnet_document_contract.json`, so a real change with a real re-fingerprint),
or ship our pack under an id the bundle does not already own. Neither is started. Revisit before
promotion.

### 102.5 §91.3 is wrong, and this is the measurement

§91.3 said "not one of the sixteen ... has a `skillPack` key". Measured on the committed fixture
`spacemarches/fixtures/ep2e_premade_characters.json`: **64 `skillPack` designs** -- one per filled
slot, on all 16 characters, each

    {"name": {"type": "plain", "value": "<row name>"}, "skillPackType": "<slot>", "type": "skillPack"}

keyed by the uid's third segment (`Svfo2Tm1kwBhQuRN` = Freelancer/background) and carrying
`skillPackType`. 16 characters, 64 slot references, 48 distinct uids, every one resolving to an
`Ep2Entry` row. The bucket is keyed by the design's own type, which is how the first read of the
fixture's maps missed it.

So "embed them" was never the missing piece: the fixture already embeds them, the component ignores
them, and §99 reaches the same conclusion from the bundle's source (`.packs` occurs 0 times in
2,314,373 bytes). §91.4's suggested slice is superseded in part.

### 102.6 Work record

Five probe rounds against the live hub; every probe's write was folded back and Dante re-seeded, so
the dev DB is as D93 left it -- one revision (revision 4), 48 rows, no `packDepIds`, the original
uids. Appended this section and committed only `docs/mesh-app.md` to `main`. No bundle, fixture, test
module, service or production branch was touched; nothing was pushed.

## 103. The in-app editor, walked with content in it (2026-12-16)

Ari's call on the customs lane: walk the point-buy editor with real content before any brief, because
that is what "test when we start populating content" means. Nothing here was changed; every line
below was written by hand on the dev box, as `st_probe`.

### 103.1 The door

`/spacemarches/dossier/` -- "Start a character" takes a **name and a voice, nothing else**. Editor
Probe: character pk 59, dossier pk 60, slug `editor-probe`, `point_buy_v2` / `draft`, instantiated in
one POST. The hub is created with it ("1 sheet, 0 censuses, 0 writeups, 0 hidden sub-sheets, 0 rail
entries"), and the sheet page is linked from it.

### 103.2 The editor is five fields

`/spacemarches/dossier/editor-probe/sheet/59/` -- the finder (`?q=`), a kind dropdown (Aptitude,
Skill, Morph, Trait, Sleight, Gear, Language, Motivation, Reputation, Skill pack), a name box, a
points spinbutton, and **Add a line**. A lookup result's **Add** writes the line immediately: it does
not fill the form and it ignores the dropdown, because the design's own type decides the kind.

The number in that URL is the **character's pk, not the sheet's** -- the sheet row is pk 56. The edit
route's parameter is named `sheet_pk` but `_sheet_for_edit` (`views.py:2128-2138`) resolves
`get_object_or_404(GeneratedCharacter, pk=sheet_pk, dossier=dossier)`, and every builder passes
`sheet_pk=character.pk` (`views.py:2051, 2094, 2102, 2122, 2154`). The neighbouring route
`dossier/id/<int:pk>/sheet/<int:sheet_pk>/` (`urls.py:75`) carries a **real** sheet pk
(`views.py:1445`), so one name means two things on adjacent routes. Measured: editor-probe character
59 / sheet 56, dante character 42 / sheet 40.

### 103.3 A name is written at add time, and the namer can miss

Four lines, and what each one stored:

| pk | kind | `entry` | `reference` | the line list shows |
|---|---|---|---|---|
| 4033 | skill | `Actioneer (aptitude-templates)` | `ep-crb:actioneer` | Actioneer |
| 4034 | skill | **None** | `ep-crb:activeSkill:a0JqaPCfT0B5KYDp` | **the uid** |
| 4035 | morph | `Neo-Gorilla (uplift-biomorphs)` | `2r6dJSUOXIIBKiIv` | Neo-Gorilla |
| 4036 | trait | `Adaptability (traits)` | `1R0ZnnbHUgCbRABy` | Adaptability |

**The editor's own line list is a fourth naming surface, and D91 did not cover it.** It prints the
stored `entry` and falls back to the *reference* when it is empty, so an `ep-crb:<type>:<key>` design
draws as its uid -- while the summary pane on the same page names the same row **"Athletics"** at
read time. One page, two answers, one row. The fix is D91's order applied to this surface, and the pin
has to assert the *line list*, not the resolver.

### 103.4 Three reference forms for one idea

`ep-crb:actioneer` (a corpus row's entry_id), `ep-crb:activeSkill:a0JqaPCfT0B5KYDp` (the export's own
id shape) and a bare `2r6dJSUOXIIBKiIv` (a fixture key). Whatever names these rows has to know all
three; #4034 is the one it does not resolve.

### 103.5 What a lookup returns

`q=Athletics` returns **two** Athletics -- `ep-crb · skill` and `active-skills · skill` -- the same
two-id-space seam the Rep pass exists for, now visible for skills. It also matches by description:
**Grip Pads four times** under `physical-augmentations · gear`, `Impaired Balance` twice, `Morph
Attunement` twice. Nothing tells the duplicates apart -- no id, no description, no pack difference --
so a person cannot choose between the rows the list offers them.

### 103.6 Points are a hand-set field, and that is the whole cost story

Every line carries an inline form --
`POST /spacemarches/dossier/editor-probe/sheet/59/line/<pk>/points/` with a number input -- and a
`Remove`. A lookup never prefills it: `Ep2Entry` has no cost, so a corpus row arrives at zero and a
person types the number. 12 into #4034 and the summary reads `Athletics 12`; with no aptitude
recorded it says so plainly ("No aptitudes are recorded yet, so nothing can be derived from them")
and states the rule it would apply ("a keyed skill's total is its points plus its linked aptitude,
doubled for Fray and Perceive"). **So "built in app" today means hand-priced lines** -- that is the
decision this lane still owes, and it is now concrete rather than abstract.

### 103.7 Two shapes the walk found, and two it did not

- A trait line writes `pointBuy.egoTraits` (rev 6), a morph `pointBuy.morphs` (rev 5), and a corpus
  aptitude template writes `pointBuy.skills` (rev 1) -- so **an aptitude template arrives as a skill
  line**, listed under Skills with no points. Flagged as a question, not called a defect: the sheet's
  kinds have no line for a template.
  **Corrected 2026-12-16, the same day:** Ari answered "keep it" and then withdrew it -- *"Fix the aptitude templates. If they're landing in the wrong spot, they can't provide their matching Attributes. Although, in character creation this matters ('IE: assigned attributes') afterwards, it's simply a 'Approach trope' on the character sheet."* §105 is the brief, and the map entry plus the apply path are D99.
- An **empty** points POST wrote revision 3 with `changes = {}`, while every other revision in the
  same sheet carries a *list*. A no-op that still revises, in a shape nothing else uses.
- **Not findings.** The hub's `0 writeups` and `0 rail entries` are correct: `writeups` counts the
  dossier's linked sections and `rail entries` counts `dossier.timeline_events`
  (`dossier_hub_service.py:530, 612`), not the sheet's lines. Both were read before either claim was
  made -- the standing trap, avoided by reading the instrument's source first.

### 103.8 Work record

Dev DB left holding the walk's evidence: Editor Probe, dossier pk 60, sheet pk 56, 4 lines, 6
revisions, owned by `st_probe`. No code, fixture, bundle, service or production branch was touched,
and nothing was pushed. The suite was not run: no source file changed.

## 104. Brief -- D98: the editor's line list names the design the table already has (2026-12-16)

### 104.1 What the walk found

§103.3: the editor's own line list is a fourth naming surface, and for a line added from our own
lookup it draws the **uid**. Row 4034 -- `entry_id` NULL, reference `ep-crb:activeSkill:a0JqaPCfT0B5KYDp`,
label the reference -- while the summary pane on the same page names the same row **"Athletics"** at
read time.

### 104.2 Why, read from the code rather than guessed

`dossier_sheet_line_add` posts the picked design as `reference` and no name (`views.py:2180`,
`payload={}`). `_store_hand_row` then sets `line.entry = resolve_entry(row["reference"])`
(`sheet_embed_service.py:692`), and `sheet_lines` (`sheet_embed_service.py:784`) shows the stored name,
else re-resolves the reference, else **falls back to the reference itself**. So a line whose reference
does not resolve cannot be named by any surface that reads the row -- while the summary's "Athletics"
comes from a *different* resolver, D90/D91's uid namer, which asks our table by uid.

`resolve_entry` -> `_candidate_keys` (`sheet_entry_service.py:467`) tries exactly two spellings of a
reference: its **last** segment, and its **last two** joined. Our table's own id for such a row is
`pack:type:key` (`ep-crb:activeSkill:a0JqaPCfT0B5KYDp`); a document's uid is `type:pack:key`
(`activeSkill:ep-crb:a0JqaPCfT0B5KYDp`). A three-part reference, two candidates, and neither is
either. The verbatim reference is never tried either, so even a reference that **is** the entry_id
fails -- measured: `ep-crb:activeSkill:khr3C0kH7SAhmmco` names the row "Research" and resolves to
nothing.

### 104.3 The measurement

Every distinct reference on the dev DB's sheets -- **222** of them, **211** of them three-part:

| rule | resolves | gained | lost to ambiguity |
|---|---|---|---|
| today (`_candidate_keys`) | **77** | -- | -- |
| + the reference verbatim, + `parts[1]:parts[0]:parts[2]` for a three-part one | **196** | **119** | **0** |

Zero lost is the point: the added spellings are exact spellings of the *same* uid rather than
near-matches, so "exactly one answer or nothing" is untouched. The **26** that still do not resolve are
honest absences: the six aptitude codes (`cog`, `int`, `ref`, `sav`, `som`, `wil`), four rows whose key
names no design we hold (`tech:ep-crb:ep-crb-futura` and three siblings), and three probe values
earlier walks wrote (`skillPack:ep-crb:bg`, `sleight:ep-crb:y`,
`knowSkill:ep-crb:notARealDesignKey`).

### 104.4 The change

`_candidate_keys` gains two spellings and keeps its rule. Nothing else moves: `resolve_entries` stays
the one place the rule lives, the docstring's "exact or nothing" stands, and no fallback that matches
*almost* a key comes back.

### 104.5 The pins -- they ask the surfaces, not the resolver

`spacemarches/test_line_resolution.py`:

1. A hand line added with the exact reference our own lookup posts (`ep-crb:activeSkill:<key>`) -- the
   **row** links (`entry_id` set) *and* `sheet_lines` labels it with the design's name rather than the
   reference. Assert the line list, because that is the surface D91 never asked.
2. A document's uid shape (`activeSkill:ep-crb:<key>`) links the same row.
3. Ambiguity still refuses: a reference whose spellings answer to two different rows resolves to
   nothing -- the rule the docstring defends, pinned so the widening cannot erode it.
4. Non-vacuity: remove the two spellings and re-run; the count of failures is recorded, and the file is
   restored by copy (never `git checkout`).

Only the modules that touch resolution are run, per Ari's standing instruction.

### 104.6 Deliberately not in this slice

- **The backfill.** The 119 newly-resolvable references name rows already written without a link.
  `sheet_lines` resolves on read, so no page changes; the FK stays NULL until a line is rewritten. A
  `relink` verb in `resummarise_characters`' shape is the follow-on, and it is a decision rather than a
  consequence of this rule.
- **The fallback itself.** When a reference names nothing, the line list still shows the reference.
  §103.3 records it; a placeholder instead is a display policy this slice does not take.
- **§103's other findings** -- the duplicate labels, an aptitude template arriving as a skill line, and
  the empty-points revision -- each stand on their own.

## 105. Brief -- D99: an aptitude template assigns the six, and stays a trope (2026-12-16)

Ari's correction to §103.7: *"Fix the aptitude templates. If they're landing in the wrong spot, they
can't provide their matching Attributes. Although, in character creation this matters ('IE: assigned
attributes') afterwards, it's simply a 'Approach trope' on the character sheet (and has no more
automation/mechanical need)."* The walk's provisional answer -- keep it as a skill line -- is
withdrawn in place at §103.7.

### 105.1 What is wrong

`find_designs` labels every result `KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL)`
(`design_pack_service.py:566`). The map (`:523`) lists eleven categories and **not** the two D88
added, so a template -- and a sub-strain, the same bug one category over -- falls through the default
and arrives as a **skill** line. Measured on the walk: Actioneer became
`pointBuy.skills["ep-crb:actioneer"]`, listed under Skills, with no points and no attributes.
A template's whole purpose is the six numbers it assigns; as a skill line it carries none of them.

### 105.2 What a template is, read from the path that already works

The sync door applies one already (`character_sync_service.py:1709-1730`), from the roster's "MeshNet
Tools" panel, the dossier and census question cards: it resolves the key, writes
`pb["aptitudeTemplate"] = tpl["key"]` and `pb["aptitudes"] = _write_aptitudes(tpl["aptitudes"], …)`.
Two facts, and Ari named both: **the six assigned attributes** (the mechanical part, which matters at
creation) and **the trope** (the `aptitudeTemplate` key, which is all that is left afterwards).
The sheet's own document shape is six named keys with numbers -- Dante's reads
`{"cog": 25, "int": 15, "ref": 15, "sav": 10, "som": 10, "wil": 15}` -- and an aptitude row is one of
those six, with the ability code as its reference. So a template cannot be *one line* in that
collection without becoming a seventh, design-shaped key.

**The two sources.** The table's rows carry the templates with their values in `system["corpus"]`
(`cog: "10"`…`wil: "15"` for Actioneer, `ep2e-core` p. 45); `APTITUDE_TEMPLATES` in
`character_sync_service.py:104` carries the same seven with the same numbers. That is one fact in two
places, which is the standing trap. The authority is the table's row, with the constant as the
fallback -- the order Ari already answered for names in Q19 ("the compendium wins and the designs the
server ships are the fallback").

### 105.3 The change

1. `KIND_BY_CATEGORY` gains `CATEGORY_APTITUDE_TEMPLATE -> KIND_APTITUDE`, so a template can never
   land among skills again.
2. A template picked in the sheet's lookup **applies** rather than lines: the six aptitudes are written
   into the document and the trope's key into `aptitudeTemplate`, through the same shape the sync door
   writes -- one place the fact lives, not a second one that can drift.
3. The sheet names the trope where it already reads the document, so the person sees *which* approach
   the six came from.

### 105.4 The pins

1. `find_designs("Actioneer")` returns a kind of `aptitude`, never `skill` -- the map asked directly,
   because that default is what the walk found.
2. Applying Actioneer from the editor's page leaves **no** `pointBuy.skills` entry, writes the six
   numbers Actioneer carries, and records the trope -- read back off the page, and off the document.
3. The table's row is the authority: with a row whose `system["corpus"]` disagrees with the constant,
   the row's numbers win (and the pin fails if the constant is consulted first).
4. A template the table does not hold still applies from the constant, so the roster's door cannot
   break.
5. Non-vacuity: remove the map entry, re-run, record the failures, restore by copy.

Only the modules that touch this path are run, per Ari's standing instruction.

### 105.5 Deliberately not in this slice, and flagged

- **`exovirus_substrain` has the same default.** A sub-strain also arrives as a skill line today. Its
  own shape is D97's subject (a recursive bundle of grants), so this slice does not touch it -- but the
  one-line map entry it needs is the same one, and §21's brief is where it belongs.
- **The trope's readout on the hub and the export.** This slice names it on the sheet; whether the hub's
  card, the review page and the export also show "Approach: Actioneer" is a naming-surface question, and
  §104's D98 work is the surface that already failed once.
- **D98 itself.** Its brief is §104 and it is committed; no code is written for it yet. The two slices
  touch different seams -- D98 is reference resolution, this is the category map and the apply path --
  and D98 resumes after this one, in the order Ari set.

## 106. D99 as built -- an aptitude template assigns the six, and stays a trope (2026-12-16)

Implementing §105, on Ari's interrupt: *"Fix the aptitude templates. If they're landing in the wrong
spot, they can't provide their matching Attributes. Although, in character creation this matters ('IE:
assigned attributes') afterwards, it's simply a 'Approach trope' on the character sheet (and has no
more automation/mechanical need)."*

### 106.1 The seam, named

`find_designs` labels every result
`KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL)` (`design_pack_service.py:566`), and the
map (`:523`) lists **eleven** categories. D88 added two more and neither is in it -- so an aptitude
template, and a sub-strain, fell through the default and arrived as a **skill** line. That is the
whole of "the wrong spot": no code sent a template to the skills on purpose; a default did, silently.

### 106.2 What a template is, measured rather than assumed

- `pointBuy.aptitudes` is **six named keys with numbers** -- Dante's reads
  `{"cog": 25, "int": 15, "ref": 15, "sav": 10, "som": 10, "wil": 15}` -- and an aptitude *row* is one
  of those six, with the ability code as its reference (`kind="aptitude"`, `points` the number,
  `payload={"name": "cog"}`, no design). So a template written as one line in that collection is a
  **seventh, design-shaped key**: wrong shape as well as wrong spot, which is why the map entry alone
  is not the fix.
- The path that already works is the **sync door** (`character_sync_service.py:1709-1730`): it writes
  `pb["aptitudeTemplate"] = tpl["key"]` **and** `pb["aptitudes"] = _write_aptitudes(tpl["aptitudes"])`.
  The trope and the six -- exactly the two things Ari named.
- **One fact in two places.** `APTITUDE_TEMPLATES` (`character_sync_service.py:104`) holds all seven
  with their numbers; the corpus's rows hold the same seven in `system["corpus"]` (strings, as the CSV
  had them). The row is the **authority** and the constant the **fallback** -- the order Ari already
  answered for names in Q19 -- and the **key** stays the constant's spelling, because that is the
  vocabulary the sync door and the roster's select both post.

### 106.3 The change

| file | what it now does |
|---|---|
| `design_pack_service.py` | the map gains `CATEGORY_APTITUDE_TEMPLATE -> KIND_APTITUDE`; a result also carries `applies_template` |
| `sheet_embed_service.py` | `aptitude_template(key_or_reference)` (row first, constant second, hyphen/name-folded) and `apply_aptitude_template(...)`: one write states all six as rows, **updating** the six that are there, and records the trope in `pointBuy.aptitudeTemplate` |
| `views.py` / `urls.py` | `dossier_sheet_apply_template` at `.../sheet/<character_pk>/template/apply/`, through the same `_hand_change` refusals as every other hand write |
| `dossier_sheet_embed.html` | a template's button reads **Apply** and posts its own route; everything else still reads Add |
| `sheet_render_service.py` / `sheet/_numbers.html` | the sheet names the trope where it already reads the six: *Approach &mdash; Actioneer*, in the same idiom as a stated Ego Flex |

The trope lives in the **field the sync door writes**, so there is one place that fact lives rather
than a second one that can drift. The revision is the hand-write machinery's, so the rail sees this
change like any other.

### 106.4 The walk, on :8812, as the sheet's owner

The lookup for `Actioneer` now offers one form, posting
`/spacemarches/dossier/editor-probe/sheet/59/template/apply/` with `reference=ep-crb:actioneer` and the
button reading **Apply**. Posting it answered 302 to the sheet page, which reads **Approach --
Actioneer**, with the six values (10 / 15 / 20 / 10 / 20 / 15). Off the record, sheet 56 holds:

```
aptitude cog pts=10   aptitude int pts=15   aptitude ref pts=20
aptitude sav pts=10   aptitude som pts=20   aptitude wil pts=15
remainder.pointBuy: {'aptitudeTemplate': 'actioneer'}
```

-- six `aptitude` rows and **no new skill row**. The §103 skill line for `ep-crb:actioneer` (line
4033) is still on the probe: it is the before, and the fix does not rewrite a row a person put there.

### 106.5 The pins

`spacemarches/test_aptitude_template_apply.py`, **11**, each asking a surface -- the lookup's own
result, the document the sheet is read from, the page, and the page's rendered "Approach" line --
plus the two-source order (a row whose corpus says `cog 21` against the constant's 15) and the
refusal (an unknown template raises; a stranger gets the writers' own 404).

**Non-vacuity, by copy:** remove the map entry -> **1 failure**; make the apply write one of the six
instead of six -> **4 failures**; both files restored byte-identical (md5 `60831186bb` /
`bd90148e06`).

**Suites run** (Ari's standing rule, only what the change touches): 11 new + `test_sheet_hand_submitted`,
`test_sheet_editor`, `test_sheet_starts_by_hand`, `test_naming_paths`, `test_corpus_three_families`,
`test_official_pack_door` = 79; then `test_sheet_embed`, `test_sheet_export`,
`test_sheet_document_schema`, `test_sheet_render`, `test_sheet_render_equivalence`,
`test_dossier_review`, `test_character_review`, `test_sheet_rows_check`, `test_sheet_events` = 180.
Both green, 259 in total. No suite was run for this slice beyond those; the full pass is not claimed.

### 106.6 Deliberately not in this slice, and flagged

- **`exovirus_substrain` has the same default** -- a sub-strain also arrives as a skill line today. Its
  own shape is D97's subject (a recursive bundle of grants), so it is not touched here; the map entry
  it needs is the same one and §21's brief is where it belongs. **It is still wrong in the tree.**
- **The trope's other surfaces.** The sheet names it. Whether the hub's card, the review page and the
  export do is a naming-surface question and not asked here -- §102's lesson is that a surface has to
  be walked, not assumed.
- **A person's own line is never rewritten.** Applying a template updates the six `aptitude` rows and
  nothing else; the stale skill line on the probe is the proof.
- **D98** (brief §104) resumes next, in the order Ari set: reference resolution, a different seam.

## 107. Brief -- D100: a sub-strain maps into the async box, not among the skills (2026-12-16)

Ari, on the sibling of D99's bug: *"Substrain needs to map into a Async power box (RE: EP2e foundry)."*

### 107.1 The box is already in our documents

`pointBuy.substrains`, and it is the Foundry shape: keyed by the document's own uid spelling, valued by
a design reference. Measured on Whisper, an async, 2026-12-16:

```json
"substrains": {"exovirusSubstrain:ep-crb:mzNLyQNo0TsHPt11": {"design": {"uid": "exovirusSubstrain:ep-crb:mzNLyQNo0TsHPt11"}}}
```

**18 of the 22** sheets on this box carry one, beside `pointBuy.sleights` (19) -- the two halves of the
async area. The corpus's six sub-strains are `exovirus_substrain` rows (D88, `The Swarm` included, D92)
and every one carries its grants in `system["corpus"]`: `free_sleight_keys`, `free_sleight_options`,
`negative_trait_keys`, `negative_trait_options`, `positive_trait_*`/`disorder` variants, `page`,
`source`.

### 107.2 What is wrong today, and it is worse than the templates were

`document_to_rows` produces **zero rows** for `substrains` (measured: it is left in the remainder).
So a sub-strain is not a line at all: the editor cannot add one, the line list cannot name one, and
D99's fix does not touch it -- `KIND_BY_CATEGORY` has no entry for `CATEGORY_EXOVIRUS_SUBSTRAIN` either,
so a sub-strain picked from the lookup still arrives as a **skill** line today. The same default, one
category over. It is **still wrong in the tree**, as §106.6 flags.

Nothing is *lost* -- a key the converter does not claim survives in the remainder and round-trips --
but a sheet can only show what it has a line for, and the async box is the one place Ari named.

### 107.3 The change

1. A line kind `substrain`, and `LINE_FIELDS["substrain"] = "substrains"` -- the collection the box
   already uses (migration `0050` widens `SheetEntry.KIND_CHOICES`; `LINE_FIELDS` is in
   `sheet_entry_service.py:42`).
2. The converter **claims** `substrains` as a collection, so it becomes rows and reads back -- the
   round trip D71's check watches, asserted in both directions.
3. `KIND_BY_CATEGORY[CATEGORY_EXOVIRUS_SUBSTRAIN] = KIND_SUBSTRAIN`, so the lookup never sends one to
   the skills again -- D99's map, one entry further.
4. The sheet's read names the box, and the line list shows it as its own line.

### 107.4 It depends on D98, and that is why D98 goes first

The box's key is the document's spelling -- `exovirusSubstrain:ep-crb:mzNLyQNo0TsHPt11` (**type, pack,
key**) -- while our table's id for the same design is `ep-crb:exovirusSubstrain:mzNLyQNo0TsHPt11`
(**pack, type, key**). That is exactly the two-id-space seam §104 measured: 211 of the 222 distinct
references on this box's sheets are three-part and today only 77 resolve. So D98 (the two spellings in
`_candidate_keys`) is a prerequisite for this slice's naming pin, not a neighbour of it.

### 107.5 The pins, and what this slice deliberately does not do

Pins: a sub-strain row set rebuilds the box byte-identically (both directions); the lookup sends a
sub-strain to `substrain` and never to `skill`; the box is named on the sheet with the table's name;
and the grants are **not** applied (they are not this slice).

**Not in this slice:** the recursive bundle. A sub-strain grants a free sleight and requires negative
traits (Ari: *"Like a recursive bundle (re: our design motif)"*), and those grants are D97's subject and
§21's brief. This slice lands the box and the line; applying the bundle is the content slice after it.
Also not in this slice: the async's *psi* half (`pointBuy.sleights` already has a kind and a line).

## 108. Brief -- D101: no culling -- every surface shows the whole sheet (2026-12-16)

Ari, as a rule rather than a bug: *"All sheets of a character need to show all information (culling is
not good -- unless explicitly in 'secrets')."*

### 108.1 What is culled today, measured per surface

Not one cull but several, and **each surface culls a different set** -- which is why the walk kept
finding "the page does not show X" one collection at a time. The two lists below are the code's own
(the read model's keys and `READOUT_FIELDS`), not an impression of a screenshot.

| surface | reads the document | does not show |
|---|---|---|
| the **sheet's own read** (`sheet_view` -> identify + numbers + `READOUT_FIELDS` + reputations + skills) | aptitudes, skills, reputations, morphs, egoTraits, sleights, gear, languages, motivations, flex, approach | **`skillPacks`** (the view model has no key for it), **`substrains`**, and the process keys `currentStep` / `config` / `expertTraining` |

**Corrected 2026-12-16, same day, by D100's own work.** That row was measured off the view model's *top-level keys* rather than off the sections it renders, and it is wrong about `skillPacks`: `_readouts` builds a "Skill packs" section of its own for the four named slots, so packs are shown and always were. `substrains` was the one genuine absence -- the list both the renderer and the converter read did not have it, which is exactly what D100 added (§110). The *summary* row below was measured on the export itself and stands. The lesson is the standing one: an instrument's verdict is not the system's behaviour, and the instrument here was the view model's keys.
| the **summary** (`extract_point_buy_summary` -> the hub's card, the review page and the export) | morphs, traits, sleights, skill packs, languages, motivations, reputations, aptitudes, identity, and skills **as a count** | **`gear`** (measured: Dante carries 15 gear rows and a 1,315-character export names **none** of them), **`substrains`**, and the skill list itself -- `skill_count` where the sheet holds 10 skills |

Two honest qualifications. `currentStep`, `config` and `expertTraining` are *process* state rather than
sheet information, so their absence may be correct -- but the rule Ari stated is about information, and
a decision to drop them should be written down rather than inherited. And the hub's stats **component**
is a surface this rule cannot check from here: §102 measured that the vendored bundle draws 13 `???`
while the payload provably carries our names. That is a third failure mode (the bundle ignores us), not
this one.

### 108.2 The rule, and where its boundary already exists

The app already has a vocabulary for "this is not yours to see": `secret_overlays` and the clearance
tier, `is_storyteller_only` on an `Ep2Entry`, a sealed link (`hidden_relation_count`, D86/D87), a
hidden sub-sheet, and a protected record (`PROTECTION_ST_ONLY`). **That is the only reason a surface may
withhold anything.** Everything else appears -- and where nothing can name a design it appears *named as
unnameable* rather than absent, which is D91's own rule (`_display_or_placeholder`) extended from five
collections to every key the document carries.

### 108.3 The change

One source for what a document contains: the converter already knows every collection it can place, and
what it cannot place it leaves in the remainder -- so **the set is derivable rather than listable**. The
work is to make each surface render from that set:

1. `sheet_view` gains a section per collection the document carries, in a stable order, with a heading
   from one table (`READOUT_FIELDS` and the summary's label map become one list instead of two).
2. `extract_point_buy_summary` keeps the collections it has and gains the ones it drops -- gear first,
   then the skill list beside its count, then substrains -- with the same "present but unnamed"
   behaviour.
3. A key nobody has a heading for is shown under its own name, not dropped: the failing case has been
   `aptitudeTemplate` (invisible until D99), `substrains` (invisible now) and `gear` (invisible in the
   export now), so the default must be *show*, and dropping becomes the explicit act.
4. The record: a dated line in `docs/play-layer.md` naming the surfaces and the secret boundary, so the
   next slice does not re-derive it.

### 108.4 The pins

1. A document carrying **every** collection (including one no surface knows) round-trips into the
   export, the review page, the hub card and the sheet's read, with each collection's own first value
   present in the HTML -- asked of each surface, not of the summary dict.
2. Removing a collection's heading from the table does **not** remove it from the output; it changes
   only the heading. (This is the pin that fails against a fixed list, which is today's shape.)
3. A secret is still withheld: the same document, with one collection marked ST-only or behind a
   clearance tier, is absent from a non-cleared viewer's read and present for the owner.
4. A character with gear (Dante: 15 rows) has gear named in the export.

### 108.5 Order

D98 (the two id spellings) -> D100 (the async box) -> D101 (no culling), because D101's pins are about
surfaces and the walk keeps finding broken surfaces for want of a name: a collection shown but unnamable
would make the "everything appears" pin lie. If Ari wants the rule landed first, D101 stands alone -- it
touches the summary and the read, not the resolver -- and the order reverses with no rework.

## 109. D98 as built -- the editor's line list names the design the table already has (2026-12-16)

Implementing §104. Two spellings added to `_candidate_keys` (`sheet_entry_service.py`): the reference
**verbatim**, and the three parts **swapped** (`parts[1]:parts[0]:parts[2]`) -- the document writes
`type:pack:key` and our table writes `pack:type:key` for the same design.

### 109.1 Measured with the shipped rule, not with a model of it

`resolve_entries` over every distinct reference on this box's sheets, **after** the change:

```
distinct references: 222 | three-part: 211
resolve with the shipped rule: 196 | still unresolved: 26
```

-- the 77 -> 196 the brief predicted, on the code rather than on the instrument. The 26 survivors are
the honest absences §104 named: the six aptitude codes (`cog`, `int`, `ref`, `sav`, `som`, `wil`),
`skillPack:ep-crb:bg`, `knowSkill:ep-crb:notARealDesignKey`, `sleight:ep-crb:y`, and a handful of keys
that name no design at all (`tech:ep-crb:ep-crb-agent`, `morph:ep-crb:7O13YYJMcejRbw1T`,
`digitalForm:ep-crb:ep-crb-agent`).

### 109.2 On the surface, and it is the walk's own row

Editor Probe's sheet, read back as its owner on :8812:

```
Athletics   skill · ep-crb:activeSkill:a0JqaPCfT0B5KYDp · hand_submitted
```

-- the walk's row 4034, which showed a bare uid in §103. The reference is still printed *as* the
reference on the line; what changed is that the **name** is now the table's name, on the line and in
the removal form's label (`aria-label="Points for Athletics"`).

### 109.3 The pins

`spacemarches/test_line_resolution.py`, **7**, asking the line list and the stored row rather than the
resolver: the document's spelling, our spelling, the bare key (a table row whose id *is* the key), the
link recorded when a line is written now, two entries answering two spellings resolving to **nothing**,
a reference naming nothing still showing itself, and a stranger still refused.

**Non-vacuity, by copy:** with the two spellings removed again, **3 pins fail** -- the two line-list
pins and the write-path pin -- and the file is restored byte-identical (md5 `6e61768007`).

**Suites:** the 7 new + `test_sheet_hand_submitted`, `test_sheet_editor`, `test_naming_paths`,
`test_sheet_identity`, `test_sheet_document_schema` = **79 green**.

### 109.4 What this does not change, written down so nobody reads it as a fault

- **`linked` is the stored FK, not a resolution.** A hand-written row carries no `entry_id`, so its
  line reads `linked: false` while its label resolves. That is the shape the walk found; the label is
  what was broken, and the pins assert the label.
- **A fourth spelling can add a link, never a guess.** `resolve_entries` still requires exactly one
  entry across the whole candidate set, and the ambiguity pin holds it: two rows answering two
  spellings resolve to nothing.
- **The 26 unresolved references are not a backlog item by themselves.** Six are aptitude codes (not
  designs), three are this box's own probe values, and the rest name designs that were never imported.
  A backfill verb would relink the 592 rows that *do* have a design — a separate, later verb.

## 110. D100 as built -- a sub-strain maps into the async box (2026-12-16)

Implementing §107, on Ari's instruction: *"Substrain needs to map into a Async power box (RE: EP2e
foundry)."*

### 110.1 The box, and the two names it has

`pointBuy.substrains` in the record, `pointBuy.subStrains` on the wire -- the pair is already in the
code (`sheet_embed_service._POINT_BUY_KEYS_TO_MESHNET = {"substrains": "subStrains"}`, and `subStrains`
is one of the collection keys the component requires present). **The walk is what found it**: the page
is rendered from the *remapped* document, so a read that asked for the record's spelling looked into a
document that no longer had that key, and an async's box showed on **no page at all**. So a second
constant now names the same pair (`sheet_render_service.FIELD_ALIASES`), both the converter's `_chain`
and the renderer's read try the field and its alias, and a pin asserts the two maps agree so they
cannot drift.

### 110.2 What was wrong, and it was three things

1. **Not a line.** `document_to_rows` produced zero rows for the box: it was left in the remainder, so
   the editor could not add one and the line list could not name one.
2. **The wrong kind.** `KIND_BY_CATEGORY` had no entry for `CATEGORY_EXOVIRUS_SUBSTRAIN`, so a
   sub-strain picked from the lookup arrived as a **skill** line -- D99's bug, one category over. It
   was still wrong in the tree until this slice (§106.6 said so).
3. **A second list.** `sheet_entry_service._readouts` carried its own literal field->kind map beside
   `READOUT_FIELDS`, so adding the collection to the renderer's list raised `KeyError: 'substrains'`
   on any document that held one. That map is now **derived** from `LINE_FIELDS`, so the two
   directions come from one table and cannot drift.

### 110.3 The change

| file | what it now does |
|---|---|
| `models.py` + migration `0050` | `SheetEntry.KIND_SUBSTRAIN = "substrain"` ("Sub-strain") |
| `sheet_entry_service.py` | `LINE_FIELDS[KIND_SUBSTRAIN] = "substrains"`; the field->kind map derived from it; `_chain` answers to either spelling |
| `sheet_render_service.py` | `READOUT_FIELDS` gains `("substrains", "Async Powers")` -- **one list, two readers**: the renderer renders a section per entry and the converter reads the same list into rows |
| `design_pack_service.py` | `CATEGORY_EXOVIRUS_SUBSTRAIN -> KIND_SUBSTRAIN`, so the lookup never sends one to the skills |
| `character_sync_service.py` | `table_design_names()` also keys the document's own spelling of a three-part id (the D98 seam, on the renderer's index): exact still, and an alias that would name two designs is dropped |

### 110.4 The walk, on :8812, as the sheet's owner

Whisper (character 53, dossier `whisper`), whose document carries
`exovirusSubstrain:ep-crb:mzNLyQNo0TsHPt11`:

```
<h4>Async Powers</h4><ul><li>The Xenomorph</li></ul><h4>Gear</h4>...
```

-- the box, under its own heading, **named from our table** (`ep-crb:exovirusSubstrain:mzNLyQNo0TsHPt11`
-> "The Xenomorph"). Before this slice the box appeared nowhere, and the name the walk first saw came
from the bundled export rather than from our rows.

### 110.5 The pins

`spacemarches/test_substrain_box.py`, **9**: the box becomes a line; the box comes back byte-identical;
a collection nothing knows still survives in the remainder; the lookup calls a sub-strain a sub-strain;
the two names for the box agree with the serving map; the read answers for the **wire** document as
well as the record; the sheet reads the box under its own heading; a line written from the lookup lands
in the box and is named on it; and a box stored the old way (in the remainder, pre-D100) keeps its
entry while taking a new one.

**Non-vacuity, by copy:** the box off `READOUT_FIELDS` -> **4 pins fail**; the map entry removed ->
**1 fails**; both files restored byte-identical (md5 `9ce6c74ffd` / `3128da4afd`).

**Suites:** 221 across the fifteen modules this touches (`test_substrain_box`, `test_naming_paths`,
`test_sheet_render`, `test_sheet_embed`, `test_premade_skillpack_embed`, `test_sheet_stats`,
`test_sheet_export`, `test_meshnet_native`, `test_sheet_document_schema`, `test_sheet_rows_check`,
`test_corpus_three_families`, `test_official_pack_door`, `test_premade_characters`,
`test_line_resolution`, `test_sheet_editor`) -- green.

### 110.6 Deliberately not in this slice

- **The grants.** A sub-strain's free sleight and required negative traits are D97's subject and §21's
  brief; the box carries the design and nothing applies it.
- **`POINT_BUY_ONLY`.** Left alone deliberately: the box only ever appears in the point-buy half, and
  the renderer reads either half, so adding the kind to that set would constrain the lifepath half for
  no gain.
- **A backfill.** Whisper's box is still in the *record* as a design with no row; the first write to
  that sheet turns it into a line, which is the same lazy shape D95's lifepath pass used.

## 111. D101 as built -- no culling (2026-12-16)

Implementing §108, on Ari's rule:

> *"All sheets of a character need to show all information (culling is not good - unless explicitly in
> 'secrets')."*

### 111.1 What was being culled, measured

`extract_point_buy_summary` is the one document -> display summary every non-sheet-page surface reads
(the Markdown and HTML exports, the hub card, the review page, the roster rows). It was dropping:

- **`gear` entirely.** Dante carries **15** gear rows and the export named **none** of them -- a
  1,315-character export of a character with an armour vest, a pistol, tools and a dino pet.
- **the async box entirely** (`substrains`), and **the skill list**, replaced by `skill_count`.
- **five collections, mid-list**: `morphs[:10]`, `traits[:20]`, `sleights[:20]`, `languages[:15]`,
  `motivations[:10]`, plus a `concept[:240]` and a `description[:600]`.

And the sheet's own read (`_readouts`) showed only the collections its one list named -- which is how
`substrains` came to be invisible (D100), and how `expertTraining`, real character data the premades
hold, stayed invisible.

### 111.2 The change

| surface | before | now |
|---|---|---|
| `extract_point_buy_summary` | no gear, no async box, a skill count | gear, substrains, the skill list beside the count, and **no caps** |
| `export_generated_character_markdown` | no Gear, no Skills, no Async Powers | all three (§111.3) |
| `export_generated_character_html` | same | same |
| `character_review.html` | morphs, traits, sleights, languages, motivations | plus Async Powers, Skills, Gear, Packs; the count only when there is no list |
| `sheet_view`'s readout | the collections one list named | **anything else the document carries, under its own name** |

The one exclusion list is now explicit and commented: `PROCESS_FIELDS` (`currentStep`, `config`,
`packs`, `dependencyPacks`, `type`, `revision`, the stamps) is the builder's state rather than the
character's, and `ALREADY_SHOWN` (aptitudes, skills, reputations, flex, identity) is what another
panel of the **same view** already prints. Everything else shows. A page that wants a short view
clamps it in the template, where a reader can see there is more -- the record keeps all of it.

### 111.3 The exports fill, they do not replace

Both exports preferred the **stored** summary -- *"it is what the character was saved with"* -- so
fixing the summary alone changes nothing for a character saved before today: filling only what is
**missing** does. `summary_for_export(character)` starts from the stored summary, asks the record
(`live_document_of`, which D72 made the record; then `raw_data`) for what the summary does not hold,
and takes nothing else. Every saved value stays exactly as it was saved. `resummarise_characters
--apply` -- the verb from D91 -- writes a fresh one; it was run on this box and re-summarised **20**
characters.

### 111.4 The walk, on :8812

Dante (character 42), as `st_probe`:

- `/spacemarches/characters/42/export/`: `Gear Anonymizer Archive Armor Vest (Light) Dino Pet Fokus
  Fake Ego ID Medichines ...` and `Skills Athletics Fray Guns Interface Kinesics ...` -- both were
  absent this morning.
- `/spacemarches/character/42/review/`: `Gear: Anonymizer, Archive, Armor Vest (Light), ...` and
  `Skills: 10`, `Packs: Background: Freelancer · Career: Genehacker · ...`. (The review page and the
  hub cards read the **stored** summary, so they needed the re-summarise as well -- 111.3.)
- Whisper's sheet page: `Async Powers` / `The Xenomorph` (D100).

### 111.5 The pins

`spacemarches/test_no_culling.py`, **8**, each asking a surface:

1. the export names gear; 2. the export keeps the skill list and not only its count; 3. nothing is
truncated (25 morphs, 20 languages, 15 motivations, a 900-character concept, all of them);
4. the async box is in the export; 5. a stored summary written before this slice is **filled and not
replaced**; 6. a character with no record still exports; 7. a collection no list names is shown under
its own name; 8. the process keys are the whole of what is left out.

**Non-vacuity, by copy:** the three collections removed from the summary's return, the morph cap
restored and the catch-all disabled -> **5 failures and 1 error**; both files restored byte-identical
(md5 `7a376e04ea` / `68b9f98459`), module green again.

**Suites:** **309 green** across the twenty-one modules this touches -- the three sheet-surface
modules, the export (both formats), the render and render-equivalence modules, the review pages (both
kinds), the hub rail and hub surface, the usability layer, the naming paths, the rows check, the
editor, the premades, the line resolution, the hand-submitted editor, the generated characters, the
sheet stats, the document schema and the lifepath bridge.

### 111.6 Deliberately not changed, and the one thing to decide

- **The roster and dossier *cards*** still print `Morph` and nothing else (`character_roster.html`,
  `dossier_detail.html`, `dossier_review.html`). The five **sheet surfaces** -- the sheet page, the
  review page, both exports, and the readout -- show everything. A card is a list of characters rather
  than a sheet, so it was left alone and is flagged here for a decision rather than quietly changed.
- **`PROCESS_FIELDS`** is one judgement call: `config` and `currentStep` are the builder's, and
  `expertTraining` was left **in** (it is a character option, so it shows under its own name). If any
  of those should be visible, the list is in one place and §111.2 names it.
- **The summaries of the 592 unlinked rows** are unrelated and still unlinked (D98's backfill verb).

## 112. D102 -- the card as a format, and three answers (2026-12-16)

Ari's answers to §111's open questions, taken verbatim:

> **Cards** -- *"Where are the cards? I feel like 'card' as a format should populate with everything
> sent to it. And some locations should be 'morph' card, or 'gear' card, or etc."*
>
> **D94** -- who may write an erratum: *"Anyone who may edit the sheet"*; what it does: *"A new
> revision of the row."*
>
> **Customs** -- *"Built in the app, with a cost."*

### 112.1 Where the cards were

Measured, not remembered -- four locations showed a character's collections, and every one of them
showed **the morphs and nothing else**:

| # | location | file | before | card kind now |
|---|---|---|---|---|
| 1 | **Character roster** -- your own sheets, `/spacemarches/characters/` | `character_roster.html:107` | Morph, and a skill *count* | **morph** |
| 2 | **Record questionnaire** -- a record's character list, `/spacemarches/dossier/<slug>/questionnaire/` | `dossier_detail.html:76` | Morph, and a skill count | **morph-gear** |
| 3 | **Record review** -- the record's sheets, `/spacemarches/dossier/<slug>/review/` | `dossier_review.html:85` | Morph, and a skill count | **full** |
| 4 | **Character review** -- one character's public review, `/spacemarches/character/<pk>/review/` | `character_review.html:65-75` | everything, but written out by hand (D101) | **full** |

A fifth card already existed and is *not* a character card: `_dossier_list_card.html` is the **record**
card on the dossier list (kind, voice, core answered, sheets), and `_census_question_card.html` and
`_dossier_question_card.html` are census cards. They are untouched.

### 112.2 The format

`spacemarches/services/character_card_service.py` + `templates/spacemarches/_character_card.html`:

- a card renders **every collection it is handed**, each under that collection's own label, and a
  collection it is not handed does not appear;
- a location chooses by naming a **card kind** -- `CARD_KINDS`: `morph`, `gear`, `skills`,
  `morph-gear`, `full`. A kind that is not a name **raises**, so a typo cannot quietly produce an
  empty card;
- **no kind named means every collection** -- D101's rule still holds: show is the default, dropping
  is the explicit act, and a location that names a kind is making that choice explicitly;
- a collection nobody has a label for shows **under its own name** rather than being dropped (the
  format carries D101's rule with it);
- the summary's identity fields, the aptitude numbers and the flex points are not collections and
  are not card rows (`NOT_A_COLLECTION`).

### 112.3 The door, not the card

A card never widens what a viewer may read. The record's sheets carry their protection state, and the
card is rendered only where the sheet is visible; on the character review page the summary is filled
from the record **only when `protection_state` says the viewer is unlocked**, so a locked sheet keeps
the publication -- the stored summary -- exactly as before. The fill lives in the **view**, not in the
template, so a template cannot reach past the door.

### 112.4 The walk, on :8812

| page | what it shows now |
|---|---|
| `/spacemarches/characters/` | 16 cards, **morph cards**: "Morphs" 16 times, "Gear" **0** -- the roster's choice |
| `/spacemarches/dossier/dante/questionnaire/` | the **morph-gear** card: "Morphs" 1, "Gear" 1, "Anonymizer" 1 |
| `/spacemarches/dossier/curi/review/` | the **full** card: "Morphs" 1, "Skills" 1, "Gear" 0 (Curi carries no gear) |
| `/spacemarches/character/42/review/` | the **full** card: "Gear" 1, "Anonymizer" 1, "Skills" 2 |

(Dante's *record review* shows no sheet card because his character is not `public_view` -- the
record's review lists completed, public, claimed sheets on purpose.)

### 112.5 The pins

`spacemarches/test_character_card.py`, **9**: the format renders every collection it is handed, each
with its own values; a morph card carries only the morphs; a gear card only the gear; the default card
is everything; an unnamed collection shows under its own name; an unknown kind raises; and the two
**surfaces** -- the roster's rows (morph, and *no* gear) and the review page (gear, sleights) -- are
asked what they show.

**Suites:** 9 new, then 143 across the seven modules the change touches (`test_no_culling`,
`test_character_review`, `test_dossier_review`, `test_dossier_hub`, `test_hub_surface`,
`test_sheet_render`, `test_substrain_box`) -- green.

### 112.6 D94 -- errata as a timeline step (Ari's answers, now a slice)

Ari answered both questions:

- **Who may write one:** *anyone who may edit the sheet* -- the same door the sheet's own edit
  rules use (owner, staff, Storyteller), **not** a separate errata role.
- **What it does:** *a new revision of the row* -- the erratum appends a **new version of that
  sheet entry**, the sheet reads the newest, and the old version stays inspectable. So the slice is:

  1. a revision model for a sheet entry (the entry, its version, the changed fields, the author, the
     note, when) -- the same shape as `SheetRevision`, one level down;
  2. the read path applies the newest revision when it builds the document
     (`sheet_entry_service.stored_document_of`), so every reader -- the sheet page, the exports, the
     card -- sees the erratum and none of them has to know it happened;
  3. a write door that asks the sheet's edit rules and appends a revision rather than editing the
     row in place;
  4. pins: the sheet shows the erratum; the **old** value is still readable; a viewer who may not
     edit the sheet may not write one; an erratum on a line the sheet does not carry is refused.

  The brief is §19; this section is the answer to it. **Built: §113.**

### 112.7 The customs lane (Ari's answer, now a slice)

*"Built in the app, with a cost."* So:

- a **form** in the app writes `Ep2Entry` rows -- the same rows a CSV import writes, so a custom
  design and an imported design are the same kind of thing;
- a **cost column** on `Ep2Entry` (a migration) holds the point cost. Today `Ep2Entry` has **no**
  cost field, so the corpus's `gear_points` column lands nowhere and a custom design could not be
  priced at all;
- the cost is what a later budget rule reads -- budget enforcement itself stays out of this slice
  (it is already on the "deliberately not built" list).

**Not built yet, and the brief corrected it (2026-12-17).** Three of this section's claims were
written before the ground was measured; §116 has the measurements. In short: the **form and the
door already exist** (`/spacemarches/packs/` + `add_entry` -> `create_or_update_custom_entry`, and
`can_edit_design_pack` already opens a pack to its owner), so nothing has to be built to let any
signed-in user write a custom design; the corpus's `gear_points` cannot be "carried" by the table
today because none of the imported corpus families is gear; and a cost column is now **points per
resource** (Ari, 2026-12-17: *"Points per resource type"*), with two storage options in §116.3.
Ari then answered *"Hold for design consideration"*, so §116 is a brief and not a slice.

**Not built.** The order Ari set stands: the EP pregenerated characters first, then the customs.

## 113. D94 as built -- an erratum is a new revision of the row (2026-12-17)

Implementing §112.6, on Ari's answers:

> **Who may write one:** *"Anyone who may edit the sheet."*
> **What it does:** *"A new revision of the row."*

### 113.1 What it is

An erratum does **not** edit a line. It appends a **version** of it: `SheetEntryRevision` (migration
`0051`) carries the entry, the version number, the **revised fields**, the note (why) and the author.
The sheet reads the newest version; the version before it stays readable; the line itself is never
touched, so it still says what it was imported as. That is the shape a sheet already has one level
up (`SheetRevision`), applied to a line -- which is why an erratum can be a **step on the rail**,
the thing §19.2 asked for when Ari called errata a timeline step.

### 113.2 The read path, in one place

`sheet_entry_service.conversion_of` builds the document from the rows, and it now asks for each
line's newest revision (`newest_revisions`, one query for the sheet) and applies it to the row
(`row_of(entry, revision)`). **Every reader sees the erratum** -- the sheet page, both exports, the
card, the readouts -- and none of them has to know it happened. `sheet_lines` (the editor's list)
does the same, and says which lines are revised.

### 113.3 The number moves in two places, and that was a measurement

A line's number lives in the document **inside its payload** (`_value_for` returns the payload for
a mapping-shaped line), so a correction that set the row's `points` alone would have left the sheet
reading the old number while the editor showed the new one -- the same invisibility the hand writer
avoids by rebuilding its row through the converter. So an erratum that corrects a number corrects
**both**: the row's `points` and the payload's.

### 113.4 The door

`may_erratum` is **the sheet's own edit rule plus the play layer**: the owner (the rule
`may_edit_sheet` now holds in one place, so the two writers cannot drift) and staff or Storytellers
(`roles.runs_the_play_layer` -- the same group the official-pack door admits, D90). The widening is
deliberate and one line to remove: an erratum corrects **published** content, and the play layer is
what edits published content in this app. Ari's phrase was *"anyone who may edit the sheet"*; if he
meant the owner alone, delete the second clause of `may_erratum`.

The refusals are the writers' own: a sheet the viewer may not see is a 404, one they may read and
not correct is a 403, and a line that is not on this sheet is a 404.

### 113.5 The surface

The sheet page grows a **Corrections -- errata** section (the door's answer and the lines it may
correct), each line with a number, a "why" and a Correct button; a line that has been revised is
marked **"revised v2"** in the editor's list, with the note in its title. The door is
`.../sheet/<character_pk>/line/<line_id>/erratum/` (POST only).

### 113.6 The walk, on :8812, as the sheet's owner

The Editor Probe's sheet (character 59), line 4033 -- the skill `ep-crb:actioneer`:

```
skill · ep-crb:actioneer · hand_submitted   revised v1
```

The revision row: `v1`, snapshot `{"points": 25, "payload": {"design": {"uid": "ep-crb:actioneer"}, "points": 25}}`,
note *"the book says 25"*, by `st_probe`. The **line itself** is untouched -- `points=None`,
`payload={"design": {...}}` -- and the rail's newest state records the step:

```json
{"path": "pointBuy.skills.ep-crb:actioneer.points", "op": "added", "before": null, "after": 25}
```

### 113.7 The pins

`spacemarches/test_sheet_errata.py`, **13**: the owner may correct; the play layer may correct; a
stranger may not; a stranger is refused with the writers' own refusal and nothing is written; a
private sheet is not even reached (404 before 403); a line that is not on this sheet is refused; the
sheet reads the newest version; the version before it stays readable (the line still says what it
was imported as); a second correction is a second version; the editor says the line was revised; the
correction is a step on the rail; a correction that changes nothing is refused; and a correction of
a field a line has no such field for is refused.

**Non-vacuity, by copy:** the read path stops applying the newest revision and the door opens to
everyone -> **4 pins fail**; both files restored byte-identical (md5 `bc9b232ea5` / `f95d4e3df1`),
module green again.

**Suites:** **453 green** across the twenty-six modules this touches (the new one plus every sheet
module, the card, the no-culling pins, the substrain box, the line resolution, the premades, the
hub, the rail, the review pages and the naming paths), then 54 more across the three remaining
sheet modules -- green.

### 113.8 What is still not built, and what is still open

- **The book item's errata** -- §19's original subject: the compendium's Hypermesh Link, a **named,
  versioned** errata ("EP2e errata 1.6") carrying steps, and a sheet saying *which point* applies at
  its table. That is a different shape from this one: it is an identity with steps rather than a
  revision of a line, and it still needs Ari's answers to §19.4's first question (whose errata is
  it -- the book's, or ours) and its fourth (which point a sheet applies).
- **The erratum's own surface for the play layer**: an ST may correct a line, but a *list* of the
  sheet's errata (who wrote what, and when, across the sheet) is not built -- the versions are
  readable in the database and in the line's marker, and nowhere else.
- **A line's own history**: the versions of one line are queryable and the marker shows the newest;
  no page lists them.

## 114. D103 as built -- the relink backfill (2026-12-17)

The verb §104 deferred: *"A backfill verb to relink the 592 is a separate later verb."* This is it,
and it is the first step of the order Ari set -- the EP pregenerated characters first.

### 114.1 What a link is, and is not

A sheet's line carries the **reference** the source document stated, and ``entry`` is the
convenience: the row it points at in our table of designs. D72 made the reference the identity --
*"a row that holds a name instead of a link keeps a stale name the day the design is renamed"* --
so the reference is what the document holds and what the export writes back. The link is what lets
the app **ask** about a line: the editor's label, the catalogue lookup, the design's own name, the
erratum's door.

D98 widened the resolver -- four spellings of a reference, exact or nothing -- and the rows written
before it still carried no link. This backfills them.

### 114.2 The command

```
manage.py relink_sheet_entries
manage.py relink_sheet_entries --apply
manage.py relink_sheet_entries --character 42 --apply
```

Reports by default and writes nothing without ``--apply``, in the pattern of
``resummarise_characters`` and ``reclassify_ep2_entries``: a backfill that touches every row in the
table is worth reading before it is a change. It names what it would link, and it names what it
cannot.

### 114.3 The measurement, on this box

Before the run: **770** stored rows, **514** of them carrying a reference and no link, over **145**
distinct references -- of which **119 resolve exactly** (D98's four spellings) and 26 resolve to
nothing. **389** rows could be linked, **386** of them on the sixteen premades.

After `--apply`: **540 of 770** rows linked, and on the premades **532 of 738**.

### 114.4 The invariant, checked on real data

A relink changes the *link*, not the content. Dante's document, read before and after:

```
before  4ac025f867694894
after   4ac025f867694894
```

-- byte-identical. So the backfill records **no state on the rail**: the sheet's revision marker and
its history are untouched, because the sheet did not change, only the table's answer to a question
about it. That is the difference between a reference and a link, and the command says so in its own
docstring.

### 114.5 The 26 that resolve to nothing

Honest absences, and the command names them rather than guessing:

- the **six aptitude codes** (`cog`, `int`, `ref`, `sav`, `som`, `wil`) -- a code, not a design;
- **`skillPack:ep-crb:bg`**, **`sleight:ep-crb:y`**, **`digitalForm:ep-crb:ep-crb-agent`** and
  **`knowSkill:ep-crb:notARealDesignKey`** (a probe value) -- keys our table does not carry;
- **eighteen morph and tech-form references** (`tech:ep-crb:ep-crb-*`, `morph:ep-crb:7O13YYJMcejRbw1T`)
  -- the shipped export's morph tech forms, which live in an id space our table does not have.
  Note that the *same key* under another type does resolve (`activeSkill:ep-crb:7O13YYJMcejRbw1T`
  is Kinesics), so these are the morph's own ids and not a resolver that failed.

### 114.6 The walk, on :8812

Whisper's sheet (character 53) now names its lines from our table: **"The Xenomorph"** (the async
power), "Psi" ten times, "English" six times -- the lines that used to show a bare uid.

### 114.7 The pins

`spacemarches/test_relink_command.py`, **9**: the report names what it would link and writes
nothing; `--apply` links the row and leaves an already-linked row alone; a reference that resolves to
nothing is left alone; an **ambiguous** reference is left alone -- two designs named by two
spellings of one reference, which is the only way ambiguity can arise now that `entry_id` is
globally unique; a hand row with no reference is skipped; **the document is identical before and
after**; and the command can be aimed at one character.

**Suites:** 9 new, green. (The command touches no reader, so no other module is affected -- it
writes a foreign key the readers already read.)

### 114.8 What is still open

- **The morph tech forms**: eighteen references our table cannot answer, because the shipped
  export's morph ids are an id space we do not have. Importing them is the corpus lane's business,
  not this one's.
- **The 230 rows still unlinked** (770 - 540) are the ones with no reference at all -- a hand line
  that carries its own content -- or one of the 26 honest absences. Nothing to do.
- **A relink on production**: the dev box has been backfilled; the server has not, and it should
  not until the promotion, where the report is worth reading first.

## 115. D104 as built -- the Rep pass (2026-12-17)

D92 named it and left it: *"the seven rep networks arrive **beside** the seven code-keyed rows, not
in place of them. That reconciliation is the Rep pass, not this slice."* This is that slice.

### 115.1 One network, two rows, two id spaces

D92's own walk measured the defect on a surface. As the sheet's owner, `q=CivicNet` returned two
designs:

```
CivicNet  rep-networks  rep    (ep-crb:civicnet)
c-rep     ep-crb        rep    (ep-crb:rep:hAGEplF9qrTYDJuF)
```

They are the same seven designs, and the measurement says so:

- the seven **export** rows (`entry_type="rep"`, ids `ep-crb:rep:<hash>`) carry the shipped export's
  structure in `system` and the network's **text** in `description` (411-685 chars);
- the seven **corpus** rows (`entry_type="rep-network"`, ids `ep-crb:<slug>`) carry the network's
  **name**, the page reference (`Eclipse Phase Second Edition p. 307`), and the corpus's own columns
  under `system["corpus"]` -- and no text at all.

### 115.2 Which row survives is not a preference

**The sixteen premades' documents cite the export's ids.** Measured: 52 citations over the sixteen
(`rep:ep-crb:vh4iaIPGFV4Sn10l` 15 times, `aY61cLs80Q1OWY4n` 12, `hAGEplF9qrTYDJuF` 7,
`yBctLyw6J3ZX06zN` 7, `OBj9I0RaPpZFYtPU` 5, `vp9FAkXSuA23p5xD` 3, `YnrG15Al0HPW7wv2` 3), and D72
made the reference the identity -- *"a row that holds a name instead of a link keeps a stale name
the day the design is renamed"*. So the export's row is the design the sheets carry; the corpus's
row is the duplicate, and it gives up its name and its columns and goes away.

### 115.3 The pairing is mechanical, so it is a command and not a table of guesses

**Each export row's own text names exactly one of the seven networks.** Verified for all seven --
including `x-rep`, whose "Originally created by a now-retired group" names ExploreNet in its body.

```
manage.py merge_rep_networks
manage.py merge_rep_networks --apply
```

Report-only by default, and its report carries the number that matters:

```
7 corpus row(s) named, 7 export row(s) code-keyed.
  CivicNet  <-  c-rep (ep-crb:rep:hAGEplF9qrTYDJuF) [ep-crb]  cited by 7 sheet row(s)
  ExploreNet  <-  x-rep (ep-crb:rep:OBj9I0RaPpZFYtPU) [ep-crb]  cited by 5 sheet row(s)
  ...
  The Eye  <-  i-rep (ep-crb:rep:vh4iaIPGFV4Sn10l) [ep-crb]  cited by 15 sheet row(s)
Report only. 7 pair(s) would merge; nothing was written.
```

A pair that is not 1:1 -- a name two export rows carry, or an export row two corpus rows name -- is
**reported and skipped**, never guessed.

What the merge moves: the corpus row's **name**, its **reference**, and its columns
(`system["corpus"]`) onto the export row, which keeps its id, its text, its `entry_type`, its
`source` and its `is_custom`. No sheet row moves: the reference a line carries is unchanged.

### 115.4 The measurement, on this box

Before: **14** rows in the `rep` category. After `--apply`: **7**.

```
rep rows now: 7
  lookup CivicNet                     -> 1
  lookup ExploreNet                   -> 1
  lookup Fame                         -> 4
  lookup Guanxi                       -> 1
  lookup Research Network Affiliates  -> 1
  lookup The Circle-A List            -> 1
  lookup The Eye                      -> 2
  rep:ep-crb:vh4iaIPGFV4Sn10l -> The Eye
  rep:ep-crb:hAGEplF9qrTYDJuF -> CivicNet
  rep:ep-crb:OBj9I0RaPpZFYtPU -> ExploreNet
```

The two lookups that still return more than one row are **not** duplicates of the network, and each
is a different thing:

- `Fame` -> the network, two traits named "Meme Fame", and one trait whose *description* mentions
  Fame. The two "Meme Fame" rows **are** duplicates of each other (`ep-copt:meme-fame` and
  `ep-copt:trait:11rA58MyaOmJNJe1`) -- a separate instance of the duplicate-label class, not a rep.
- `The Eye` -> the network and "Pivo", a character row whose description mentions it. A lookup
  reads descriptions, which is why D92's walk saw the code-keyed row at all.

### 115.5 The display order keeps the document's own label

Qi's sheet page (character 44), after the merge:

```
/spacemarches/dossier/qi/sheet/44/  ->  200   {'The Eye': 4, 'i-rep': 1}
```

"The Eye" four times is the design named from our table. The one "i-rep" is the **document's own
label**, and D91's order is settled: the document's label -> our table -> nothing. A rename does not
overwrite what a document said; the design's current name is shown beside it. `resummarise_characters`
reports 0 characters because D101's `summary_for_export` fills rather than replaces -- a stored value
is kept, deliberately.

### 115.6 The import rule

`ep2_csv_service.MERGE_BY_NAME` gains `"rep": ""`, so a re-import of the corpus **adopts the merged
row by name** instead of recreating `ep-crb:civicnet` beside it -- D88's machinery, one category
further. That is the rule that keeps a re-run idempotent; the command does the same adoption once,
for the rows already written.

### 115.7 The pins

`spacemarches/test_merge_rep_networks.py`, **10**: the report names the pair and writes nothing;
`--apply` renames the export row and retires the corpus row; **the surviving row keeps the id the
sheets cite**; it keeps its own text and takes the corpus's columns; **the catalogue lookup answers
once** (the surface -- `find_designs`, the function the sheet page's `q` calls, asked before and
after); a name two export rows carry is reported not guessed at; a corpus row no export row names is
left alone; the sheet row citing it does not move; the import will adopt the merged row by name; and
running it twice merges nothing the second time.

**Non-vacuity:** the pairing rule reverted to match the export's *slug* name instead of its text ->
**6 failures**; `MERGE_BY_NAME` without `"rep"` -> **1 failure**.

**Suites:** 10 new, plus `test_corpus_import` and `test_corpus_three_families` re-run because
`MERGE_BY_NAME` changed -- **28 green** across the three modules.

### 115.8 What is still open

- **The duplicate-label class** has a live instance: two rows named "Meme Fame" in `ep-copt`. That is
  the reconciliation §88.6 flagged; it is not a rep and this slice does not touch it.
- **Production has not been merged.** The server's rows are unmerged; run the report there first, as
  with every other backfill.

## 116. D105 brief -- the customs lane, and what the request assumed (2026-12-17)

**Not built. This is the brief, written while Ari holds the slice for design consideration.**

### 116.1 The answers, verbatim

Ari's earlier answer for this lane: *"Built in the app, with a cost."* Asked the two design questions
and what to take next, on 2026-12-17:

- **The cost's shape** -- *"Points per resource type"* (the option read: *"Separate columns (gear
  points, morph points, ...), so one row states a cost in whichever currency its category uses"*);
- **Who may build a custom design** -- *"Any signed-in user"*;
- **What next** -- *"Hold for design consideration"*.

The order is unchanged and stands: the EP pregenerated characters' content first (D98, D103 and D104
landed), then customs.

### 116.2 What the request assumed that is not true

Four measurements. The first two shrink the slice; the last two are why it still needs a decision.

**(a) There is no cost field, and the numbers that exist are scattered across five keys in two
vocabularies.** `Ep2Entry` has no cost column. Measured over the table's 2,914 rows: `system`
carries `complexity` on **1,209**, `cost` on **115**, `points` on **69**, `flexPoints` on **5** --
plus the export's economics, `roundsPerComplexity` 144, `quantityPerCost` 57, `unitsPerComplexity`
50, `noPointBlank` 12. The corpus CSV carries `gear_points`, `morphPoints` and `complexity`, and
**no corpus row in the table carries any of them**, because the families D92 imported (aptitude
templates, rep networks, sub-strains) contain no gear. So "with a cost" means **designing a
vocabulary**, not reading one that is already agreed.

**(b) The form already exists, and so does the door Ari chose.** `/spacemarches/packs/` creates a
custom `DesignPack` owned by the requesting user (`create_custom_design_pack`, `owner=user`), and
`/spacemarches/packs/<slug>/` handles `action == "add_entry"` -> `create_or_update_custom_entry` with
name, category, pack, `entry_type`, reference, description, `is_storyteller_only` and `system`. The
edit rule for a non-official pack is `pack.owner_id == user.id or is_staff`
(`can_edit_design_pack`), so **any signed-in user can already build a custom design** -- in their own
pack -- and no gate has to move for Ary's answer. The slice is the **cost**, not the door.

**(c) The sheet's catalogue lookup is the one read that asks no visibility question.** `find_designs`
— the function the sheet page's `q` field calls (`views.py:2047`) — queries `Ep2Entry.objects` with
no pack filter, no `is_public` and no owner: name, `pack` or description only. Every other design
read asks a rule: the compendium uses `visible_ep2_entries_qs` (`views.py:2809`), the entry pages use
it (`:2889`, `:2938`), the pack pages use `visible_design_packs_qs`. And `DesignPack.is_public` is
read by **nothing** outside `admin.py`. So today every user's custom rows are already in every other
user's lookup — a defect before customs matter, and a larger one after.

**(d) A design's structure is a raw JSON textarea.** The `add_entry` form takes `system_json`, so the
points and the complexity a design should carry are hand-written JSON today. Worth flagging; out of
scope unless asked for.

### 116.3 The shape the decision fixes, and two ways to store it

A design states **points per resource**, in whichever currency its category uses. That is the shape;
the storage is still open, and both options satisfy it:

- **(A) Columns** -- `gear_points`, `morph_points` on `Ep2Entry`, literal and matching the corpus's
  own column names. One migration per new currency.
- **(B) A related row** -- `Ep2EntryCost(entry, resource, points)`, `resource` a word (`gear`,
  `morph`, `flex`), with `UniqueConstraint(entry, resource)`. Adding a currency then costs no
  migration; a reader says "8 gear points" by looking at the resources the row has; and the corpus's
  `gear_points` / `morphPoints` columns land under the same rule as the export's `flexPoints`.

**Recommendation: (B)**, because the currencies are not settled (the export's rows alone carry
`points` and `cost` and `flexPoints` beside `complexity`) and because a table makes the fill from
`system` a data pass rather than a schema change. It is a strict superset of what Ari's answer asked
for, and it can be presented on the form as two fields.

### 116.4 The decisions still open

1. **Storage**: (A) or (B) above.
2. **Who sees a custom.** With the door already open, the rule that matters is visibility. Proposed:
   a custom pack is **private by default** (`is_public=False` — the model's default is True, and
   `create_custom_design_pack`'s is True), and **the lookup asks `visible_ep2_entries_qs`**, so a
   custom reaches another user's catalogue when its author publishes the pack or when the viewer runs
   the play layer -- the same vocabulary as `sheet_visibility` and the roster. This is the one part of
   the slice with a blast radius, because it changes what every sheet's lookup returns.
3. **Where the cost is shown**: the line on the sheet, the card, the two exports, and the pack page.
4. **The fill**: whether the existing `system` keys are migrated into costs (a verb in the house
   style, report-only by default) or left where they are.
5. **Whether `complexity` is part of the cost** (the corpus pairs `gear_points` with `complexity`;
   the export's 1,209 `complexity` values are the largest single population in the table).

### 116.5 Not in scope, deliberately

- **Budget enforcement** -- no slice, no character, nothing charges anyone. A cost is a statement on
  a design, not a rule on a sheet.
- **The `system` textarea** (finding (d)).
- **Renaming or re-laying-out the pack pages.**

### 116.6 What a pin would assert

On the **surface**, not the field: the form posts a cost and the pack page names it back; the line on
the sheet prints the points for its resource; the exports carry the cost; a lookup from another user
does not return a private pack's row (if 116.4.2 lands); the fill is idempotent and report-only; and
the migration is reversible. The test that would catch this going wrong is the one that asserts the
*number a reader sees* rather than the column's value -- D89.1's lesson, one field along.

## 117. Review -- django-wiki against this site engine (2026-12-17)

Ari, considering a branch: *"I have recently come to learn about the project
https://github.com/django-wiki/django-wiki. I am slightly concerned that lots of my work is fully
duplicating a 'wiki format' when this prebuilt project provides many of the tools I would like to
have (including additionals - like full markdown submission format!!)"* -- and asks whether migrating
most of the site engine to it is worth it, with our generators/exports as an addon.

**Recommendation: no. Do not migrate the site engine.** Three measured reasons, one of them a hard
block today, plus four things worth *taking* from the idea. **No decision has been taken** -- this
section records the measurements so the question does not have to be re-measured.

### 117.1 The hard block: Django 6.1

`wiki` 0.13.0 (released 2026-07-31) declares `django <6.1,>=4.2`. Its own support table lists 0.13.x
as Django 4.2 / 5.0 / 5.1 / 6.0. **This project runs Django 6.1.4** (measured: `django.get_version()`),
and `requirements.txt` asks for `Django>=6.1`. So django-wiki cannot be installed on this project at
all today: adopting it means downgrading Django to 6.0 (or tracking an unreleased branch), which is a
decision about the *whole* project, not about the wiki layer.

It also brings `django.contrib.sites`, `django-nyt`, `django-mptt`, `django-sekizai`,
`sorl-thumbnail`, `markdown`, `pymdown-extensions` and `bleach` -- and it is **GPL-3.0**, which
matters only if this codebase is ever distributed, but it is the kind of thing to decide on purpose.

### 117.2 The duplication is real, and small

Measured model inventory: `spacemarches` is **40 models, 122 views, 113 urls, 46 templates, 107 test
modules**; `letters` 8 models / 20 views; `accounts` 3; plus `archive`, `topics`, `people`,
`media_app`.

The wiki-shaped surface is a handful of them:

| model | what makes it wiki-shaped |
| --- | --- |
| `CharacterDossier` | a page with a body, an owner, a slug, a visibility |
| `ArchiveEntry` | an authored entry with a title and a body |
| `ForumThread` / `ForumPost` | a page with revisions and replies |
| `ClearanceGated` | per-object permission |
| `SheetRevision` / `SheetEntryRevision` | revision chains (already ours) |

The other ~35 models are not a wiki and have no wiki concept behind them: `GeneratedCharacter`,
`Sheet`/`SheetEntry` (the point-buy engine), `LifepathTable`/`LifepathEntry`, `Ep2Entry`/`DesignPack`
(the catalogue), the six `Hex*` models and `HexBingo`, `EclipsePhaseCensus` + `CensusWalk` +
`CensusAnswerState`, `ReputationGrant`, `Situation`/`SituationParticipant`, `OperationSession`,
`DiscordLink`/`DiscordIntakeInvite`, `NarrativeCondition`.

And the wiki-shaped ones carry **domain behaviour a wiki has no equivalent for**: `narrative_voice`,
`protection` (locked / Storyteller-only), `secret_puzzle_prompt` + `secret_answer_hash` (a record
opens on an answer, not a password), `private_keys`, `show_sensitive_appendix`, `record_kind`,
`invited_by`/`discord_owner_id` (the Discord intake), and the whole link lane behind it (D85-D87:
sealed links, anonymous tags, hidden counts). django-wiki's per-article permissions are
owner/group/others r/w with recursive inheritance -- a different model that would sit *beside* ours,
not replace it.

### 117.3 The benefit that motivated the review is already in the tree

Markdown is not missing. Measured:

- `spacemarches/markdown_utils.py` -- `render_markdown_safe` (Markdown + `nh3` with an explicit tag
  and attribute **allow-list**, plus a `javascript:`/`data:` href filter), and
  `render_markdown_document_safe` (which drops a leading heading the page prints itself, because the
  heading is part of the **export** format `parse_lifepath_markdown` reads back). That refinement is
  ours, not a wiki's.
- `letters/markdown_utils.py` -- a **second copy** of the same pipeline (the adjacent finding).
- In use: the dossier buckets (`bucket_views.py:147`), the hex challenge and tile bodies
  (`hex_views.py:163`, `:171`), the letter template filter.
- An editor is installed (`django-easymde`, `settings.py:83`) and wired in exactly one place,
  `templates/letter_write_claim.html`, loaded from a **CDN** rather than from the installed package.
- Revisions exist: `SheetRevision`, `SheetEntryRevision` (0051), `record_sheet_revision`, and the
  rail that reads state changes as facts.

### 117.4 What django-wiki does better, taken as pieces

Being fair to it -- it is well maintained (0.13.0, July 2026) and these are real:

- **A revision diff view.** `/history/` + a human-readable HTML diff between revisions. Its
  `wiki.core.diff` is essentially model-independent and is the one module worth reading as prior art
  (GPL: read, do not copy). We store revisions and show a "revised v1" badge and a note; we show no
  diff at all.
- **A pluggable editor class** (`WIKI_EDITOR`), so a project's own editor can be the one it uses.
- **`CAN_READ` / `CAN_WRITE` settings hooks** -- functions, so its permissions *can* be wired to a
  project's own rules. This is why "its permission model does not fit" is an argument about cost and
  duplication, not about impossibility.
- **Plugins**: attachments, images, links, macros (structured data in the content field), notifications.

### 117.5 Options, with what each costs

- **A. Take the pieces (recommended).** One markdown pipeline instead of two; one editor include, from
  the installed package, no CDN; and a **revision diff view over our own models** (`SheetRevision` /
  `SheetEntryRevision` -- the thing the wiki actually does better). Days, in the house pattern
  (brief, D-number, pins), no new dependency, no new permission model, engine untouched.
- **B. Bolt-on, in parallel (hold).** django-wiki as its own namespace for *authored lore* only, with
  `CAN_READ`/`CAN_WRITE` wired to `roles`/clearance and our templates -- the engine and the record
  layer stay ours. Blocked on 117.1 (Django 6.0 pin or 6.1 support), and it means two content systems
  and two permission models in one site.
- **C. Migrate the site engine (not recommended).** Would rewrite the record, revision and permission
  layers -- behaviour pinned by 107 `spacemarches` test modules and by the walks -- to gain a diff
  view and a page tree, and it cannot carry the sheet engine, the catalogue, the lifepath, the census
  or the hex game, which is most of the code.

### 117.6 What would change the recommendation

- The **authored-content surface becoming the product** (a player-facing lore wiki with many pages,
  search and diffs) rather than the game engine being the product.
- **Django 6.1 support landing upstream**, which removes the hard block and makes option B cheap to try.
- A **time-boxed spike that measures rather than migrates**: in a scratch venv pinned to Django 6.0,
  serve one real dossier as a wiki `Article` and count what had to change -- permission wiring, the
  templating, the two-domain routing, the intake. If that count is small, this review is wrong and
  should be corrected in place.

### 117.7 Sequencing note

**Not before the live-server test.** The promotion is pushed and the server has not pulled yet; a
content-layer migration now would put the first live test on top of a rewrite.

### 117.8 Correction (2026-12-17): the axis was wrong

Ari, reading §117: *"To review however -- isn't the 'wiki behaviour' of recursive pages,
notes/revisions, and more exactly what we intend to build out?"*

**It is, and §117 answered the wrong question.** The review measured how much *code* is wiki-shaped
today -- "a handful of the 40 models" -- and treated that as the reason not to adopt django-wiki.
But the decision is about **intent**, not about the code that happens to exist, and on that axis the
project's own documents are unambiguous:

- **242** uses of "revision", **93** of "history", **28** of "diff", **21** of "nested", **20** of
  "recursive" across `docs/` and `AGENTS.md`;
- notes already exist as `SheetEntry.KIND_NOTE` ("Note on a save", `models.py:1662`);
- `docs/scenario-engine-model.md:96` records the pattern in the project's own words: *"Obsidian |
  a format, not a dependency | **A pattern, not a request**: one note per artefact, a link is an
  edge, a vault is just a folder. Markdown (`frontmatter` + `[[wikilinks]]`) remains one possible
  interchange and is still an open decision (**N9**) — no editor is required."*

So the direction **is** wiki behaviour: documents with history, notes attached to artefacts, links
between artefacts, nesting. §117.2's table stands as a description of the tree, and is withdrawn as
an argument.

### 117.9 The argument that survives, re-stated on the right axis

Two reasons, and neither is a model count.

**A wiki page owns its content; our records own their identity and *compute* theirs.** django-wiki's
core is a tree of `URLPath` nodes mapping to `Article` rows, each with a chain of `ArticleRevision`
records carrying title and Markdown content. Our sheet's rows *are* the document, the export is
*generated* from them, the census *traverses* answers, the hex tiles *resolve* against a claim. An
article can sit **beside** a sheet; a sheet cannot **be** an article. That is structural, not a
matter of effort, and it is the reason option C stays refused.

**The project already has a rule for exactly this question, with a precedent.** §5 of
`docs/scenario-engine-model.md` is a prior-art table -- Inform 7, Ludoscope, Atlas VTT, Obsidian,
Ink, Twine, Ren'Py -- each with licence, verdict and what we take, under a stated decision: *"nothing
licensed is vendored"*; and for AGPL specifically: *"AGPL would reach our repository, so nothing in
this repo may depend on it."* The verdicts read *"take the idiom, refuse the VM"*, *"take the shape --
refuse the runtime"*, *"a pattern, not a product"*. **django-wiki is GPL-3.0**, so it enters that same
table and needs that same explicit decision rather than a default.

### 117.10 The behaviour-by-behaviour ledger

The useful artefact is not "how much is duplicated" but which intended behaviour is missing:

| intended behaviour | where it lives in the intent | today | django-wiki |
| --- | --- | --- | --- |
| revisions / history of a document | 242 + 93 mentions | `SheetRevision`, `SheetEntryRevision`, the rail, retention pins | core |
| **a diff of two revisions** | 28 mentions | **none** | `/history/` + `wiki.core.diff` |
| notes on an artefact | `KIND_NOTE` | partial (the play layer's notes on a save) | not a wiki concept |
| links between artefacts, backlinks | D85-D87 | sealed links, anonymous tags, hidden counts | `[[wikilinks]]` -- no seals, no anonymity |
| recursive / nested structure | 21 + 20 mentions | dossiers, hubs, relations; **no page tree** | `URLPath` (mptt) |
| per-object visibility | clearance, protection | ST-only, protection levels, the **answer-gated** record | owner/group/others r/w |
| **site search** | implicit | **none** | a search view |
| authored prose with Markdown | archive, forum, dossiers, hex challenges | the allow-listed pipeline (`spacemarches/markdown_utils.py`) | Markdown, `WIKI_EDITOR` pluggable |
| computed documents (sheets, exports, census, hex) | the core of the product | ours | **no concept** |

Two rows favour django-wiki (**diff**, **search/page tree**), one is a wash (Markdown), and the rest
are either already ours or have no wiki equivalent. **Take two features; do not adopt an engine.**

### 117.11 The revised recommendation, and the next slice

- **A. Build the missing behaviours on our record layer** (recommended, unchanged in shape, wider in
  scope). Order by the ledger: **a revision diff view** first -- it is the one gap where the wiki
  genuinely wins, our revisions already exist, and it is days of work with pins. Then **site search**
  over the catalogue, dossiers and hex content. Then decide **N9** (Markdown + `[[wikilinks]]` as
  the interchange) on purpose, since the intent already assumes links-are-edges.
- **B. django-wiki beside the engine** for authored lore only -- now the live strategic candidate
  rather than a hold, if the lore surface becomes the product. Gated on: Django 6.1 support upstream
  (0.13.0 pins `django <6.1`), an explicit licence decision under the "nothing licensed is vendored"
  rule, and keeping two visibility models in step.
- **C. Migrate the engine.** Still refused, for the structural reason in 117.9.

## 118. D106 -- the sheet page's scale, and what the component actually wants (2026-12-17)

Ari, testing a live character: *"I tried adjusting cog ->15 it did not autosave, and gave me this
error"* ("Could not save. Your changes are still here."), and *"the entire embedded meshnet sheet was
far too large in font - many things were moving off screen, and/or could not be read."*

Both are real and neither is what it looked like. This section records the measurements, the one fix
that is verified, and the defect underneath the other one.

### 118.1 Fixed: the component no longer takes the site's text scale (D106)

The site offers a text-size preference that sets ``html[data-sm-scale="112"] { font-size: 112.5% }``
(``spacemarches-theme.css:165``). The vendored component is sized **entirely in rem** -- 26
``font-size: ...rem`` rules in ``meshnet-embed.css``, 22 in ``meshnet-stats.css`` -- and its own
``:root`` sets no font-size, so the preference inflates the component while its box stays put.

Controlled measurement in a browser, same page, same pane, toggling only the attribute (Dante's
sheet, 2026-12-17):

| | scale 100 | scale 112 | after D106 |
| --- | --- | --- | --- |
| root font-size | 16px | **18px** | 16px |
| component's first text node | 12.16px | **13.68px** | 12.16px |
| component content width | 280px | **316px** | 280px |
| component box width | 253px | **246px** | 252px |

At scale 112 the content grew 13% inside a box that shrank: about 70px of horizontal overflow, which
is the "moving off screen" that was reported. The bundle is byte-fingerprinted against
``spacemarches/fixtures/meshnet_document_contract.json`` and cannot be patched, so the page that
mounts it now declines the root scale (one rule, ``html[data-sm-scale] { font-size: 100%; }`` in the
sheet template's head block, which loads after the theme stylesheet). The trade is deliberate and
visible: the sheet page's own chrome no longer scales to the reader's preference. An iframe would
lift the trade, because it gets its own root.

The same class of defect applies to the hub's ``meshnet-stats`` readout, which is rem-sized too. It
is **not** changed here: un-scaling a content page (the hub is mostly our own text) costs more than
it does on a page that is mostly the component. It waits for the iframe.

### 118.2 Not reproduced: the save

Every save shape this tree can be given returns **200** and stores what it is handed:

- the component's own payload shape (``{"document": {createdAt, dependencyPacks, pointBuy}}``) with
  ``cognition: 10 -> 15`` on a premade (42), a generated sheet (59) and Qi (44);
- a document with ``pointBuy`` deleted, and one with 6,000 skills -- **there is no size cap and no
  shape validation in practice**, which is its own finding;
- a document carrying a populated ``pointBuy.config`` -- it round-trips intact, both in the response
  and in the stored document (so we do *not* empty it on the way through);
- a POST from a non-owner: a designed **404** (``SheetNotVisible``), not a refusal that admits the
  record exists.

``clearance["editable"]`` is ``is_owner`` and ``may_edit_sheet`` is the same rule, so the mount
cannot offer an edit the door refuses. Nothing any of these probes wrote persisted: the stored
document still reads COG 10 and the tree stayed clean.

So the refusal in the report is **not** this tree's save path. What is left is the surface: the
component's save is a ``fetch`` with ``credentials: same-origin`` and ``X-CSRFToken`` from
``#meshnet-sheet-csrf``, and on a non-ok response it renders the generic string that was quoted. The
one datum that separates the remaining causes is the **status of that POST**: 200 means the client
threw while adopting the response, 403 means session/CSRF, 500 means the server.

### 118.3 The defect underneath: the component does not mount here at all

Walked 2026-12-17 on two characters (Dante 42, Editor Probe 59), the mount ends at
``data-meshnet="failed"`` with:

```
[meshnet-embed] could not mount TypeError: Cannot read properties of undefined (reading 'nodes')
    at meshnet-embed.js:28:1177657  ...
```

The wiring is correct: ``data-sheet-mode="edit"``, ``data-sheet-api`` =
``data-sheet-save-api`` = ``/spacemarches/api/characters/42/sheet/``, the 64-character
``#meshnet-sheet-csrf`` input present, the ``csrftoken`` cookie set, ``#meshnet-sheet-payload``
present. The failing frame is the model itself:

```js
aptitudes = mP.create(this.nodes.aptitudes);   // this.node was undefined
```

-- i.e. the node graph the component builds from our document has a **hole**. Our served document is
correct in shape (``type: "point-buy-exported"``, inlined ``dependencyPacks``/``packs``), and the
bundle does know that type. There is no ``nodes`` key in the served document at all.

### 118.4 The leading hypothesis, and how to close it

The bundle's own schema, read out of the vendored code:

```js
PointBuyExported = Model({ createdAt, dependencyPacks: Array, pointBuy: PointBuy, type: Literal("point-buy-exported") })
PointBuy         = Model({ ..., config: Config.ref, ... })      // config is REQUIRED
```

and **our ``pointBuy.config`` is ``{}`` -- empty** -- in the dev records *and* in the bundled fixture
(``spacemarches/fixtures/ep2e_premade_characters.json``, both sampled characters). A required ref
with nothing in it is a missing node, which is the shape of the error. That is the hypothesis, not
yet proven: proving it needs the component's mapping code, which is *not* on this box (the workspace
is ``C:/Users/Prism/Documents/Code Bases/mesh-net``, branch ``rework``).

The written contract is incomplete and that is why nothing caught this.
``docs/meshnet-embed-contract.md`` claims to record "every payload key and ``data-*`` attribute the
components read"; it never mentions ``config``. So
``test_sheet_embed.SheetEmbedPageTests.test_the_document_handed_to_the_component_satisfies_the_declared_contract``
is **green while the surface is dead** -- a pin checking our own declaration rather than the
component's schema. That is the same trap this project has hit eleven times: a pin that asserts the
resolver is not a pin that asserts the surface.

Two ways to close it, both cheap:

1. read ``packages/point-buy/src/point-buy-model.ts`` and ``src/mappings/point-buy.ts`` at ``rework``
   ``1bb7e936`` (they define the Config model and the document -> model mapping), or
2. take one Point-Buy export from the Mesh app itself, which carries a real ``config``.

Then serving a mountable document is a payload change here, and the mount and the save become
testable in a walk -- which is what makes the reported autosave failure decidable at all.

### 118.5 What else this turned up

- **``--noreload`` caches the compiled template.** A template edit needs a server restart; the fix
  above appeared to fail twice before a restart proved it. The pins added here are markup pins -- the
  rendering evidence is the browser measurement in 118.1.
- **No size cap, no shape validation** on the sheet save (118.2).
- **A failed mount was silent.** The server-rendered sheet sits inside the mount as the fallback, so
  a dead component reads as a working one. The page now says so
  (``.sheet-embed-mount[data-meshnet="failed"]::before``), and a pin holds that.

### 118.6 Recorded, not built

- The **iframe** mount: its own root (which lifts 118.1's trade), its own CSS scope (the bundle's
  stylesheet cannot reach our page), and the bundle's own failure boundary. The save already uses
  ``credentials: same-origin``, so a same-origin iframe keeps the CSRF flow.
- A **mountable ``config``** (118.4).
- The **hub's** stats component scale (118.1).

### 119. The sheet is Django's, and the component waits for a config we derive (D107)

Ari's answers, on being shown §118, verbatim:

> PointBuy.Config seems to be a meshapp derived field - is that not something we're working to
> rebuild in Django?

> If we alter/modify the site to be django-based/plugin driven. Can we fix this to be the eclipse
> phase sheets?

Both answers say the same thing, and it is a bigger decision than the defect. Two consequences are
recorded here as the direction of travel, not as open questions:

1. **`pointBuy.config` is a Mesh-app-derived block, and deriving it is part of the rebuild.** So the
   answer to "the component needs a config we do not have" is *not* to import one from the
   component's own workspace (`mesh-net`, branch `rework` @ `1bb7e936`) and not to keep carrying an
   empty one — it is to **derive it in Django from the corpus we already hold** (D108, below). The
   block is ours to compute; that is what "rebuild the meshapp derived fields" means here.
2. **The surface is our Eclipse Phase sheet.** A vendored component whose contract we cannot patch —
   byte-fingerprinted, and pinned by a contract document *we wrote* that never mentioned the field it
   requires — is not the thing a player should depend on to read their sheet. The server-rendered
   sheet is already complete (`sheet_render_service.SHEET_FRAGMENTS`: sheet, identity, numbers,
   skills, reputations, readouts; D101's no-culling rule), and the line editor + erratum door already
   sit on the same page. That is the surface.

#### 119.1 D107 — the page serves the component only when the document can mount it

Measured 2026-12-17 before the change: every sheet page here shipped 2.9 MB of JavaScript and 300 KB
of CSS that could not start, behind a fallback that made a dead component look like one that had not
hydrated yet. §118.3 is the failure; §118.4 is the hypothesis (an empty `pointBuy.config`, which the
bundle's own model declares as `config: Config.ref`).

`views.py` gains one guard, `_document_can_mount_the_sheet_component(document)`: a document mounts
the component only if it carries a non-empty `pointBuy.config`. The page's `sheet_embed_assets` is now
`_sheet_embed_assets_available() and <guard>` — the deployment's bundle *and* a document it can start
on. Nothing was deleted: the bundle, its static path and the deployment flag are untouched, so the
moment Django serves a config (D108) the component ships again with no further change here.

**Measured on the surface, after a restart** (`dante/42`, owner, `?after=d107b`):

| before | after |
|---|---|
| `meshnet-embed.js` + `.css` served (3 scripts) | **not served** (1 script — the palette) |
| mount `data-meshnet="failed"`, console `TypeError: Cannot read properties of undefined (reading 'nodes')` | mount `data-meshnet="pending"`, **no console error** |
| fallback note indistinguishable from an unhydrated working component | *"MeshNet's editor is not attached to this sheet, so the panel below is the server's read of exactly the document it would have been given."* |
| the server's read present | present, plus the lookup form, the add-a-line form and the per-line editors |

The mount error was also seen failing at a **second** frame in the same bundle —
`TypeError: Cannot destructure property 'base' of 't' as it is undefined` — on the same page before the
restart. Two failure points, one cause: the model is handed a document it cannot build. That
strengthens 118.4's hypothesis without proving it; the proof is D108 producing a config and the mount
succeeding.

**Pins** (`spacemarches/test_sheet_embed.py`, now **42**): two new behavioural pins —
`test_a_document_the_component_cannot_mount_does_not_ship_it` (no bundle, mount present, `pending`) and
`test_a_document_the_component_can_mount_ships_it` (save a document carrying a config, the bundle is
served again — the second pin exists so this cannot harden into "the embed was retired", which is a
decision and not a side effect). `test_the_page_loads_the_vendored_component` **asserted the
superseded rule** (vendored ⇒ served) and was revised in place with a dated note, per the house rule.

#### 119.2 What D107 taught that §118 did not

- **`--noreload` caches Python, not only templates.** §118.5 recorded the template half; the guard
  above appeared to have no effect at all on a live page until `runserver 8812 --noreload` was
  restarted. With `--noreload`, *any* server-side change — view, service, template — needs a restart to
  be observed. It cost a false "the guard did not work" observation, the second time this class of
  mistake has been made in this lane.
- **The page has its own horizontal overflow, separate from the component's.** At a 312 px viewport the
  sheet page measures `scrollWidth` 476; the component's own content stays at 280. That is our chrome,
  adjacent to this slice, **flagged and not touched**.
- The 2.9 MB is a real saving for every reader who is not the owner: they have no document and no
  editor, so they were being served a bundle that could neither mount nor save.

#### 119.3 D108 — deriving `pointBuy.config`, and the same question for the hub

The next slice, in Ari's two answers' direction. What it has to settle, in order:

1. **What the component's model actually requires of `config`** — the bundle is byte-fingerprinted and
   its mapped model is not readable from this box, so either the mapping source
   (`packages/point-buy/src/point-buy-model.ts`, `src/mappings/point-buy.ts`) is read where it lives, or
   we derive a config from our own corpus and let the mount answer for us (a 200 from a mount with a
   config is the experiment D107's second pin already stages).
2. **What Django derives it *from*.** The candidates are the corpus we already hold: the aptitude
   templates (D99 — `aptitude_template` 7 rows), the design packs and their tiers, and the sheet's own
   stored numbers. The block is a *derived* one, so by D90/D91's rule the answer is our table, not a
   fixture.
3. **The same question for the hub's stats readout.** Ari's second answer asks whether the surfaces can
   be "the eclipse phase sheets" — for the hub that means rendering the stats in Django rather than
   mounting `meshnet-stats`, which is the same order as §118.1's scale defect: the component is
   `rem`-sized and the page cannot un-scale it without charging the reader for our own chrome. The
   hub's version is **left alone until this decision**, not forgotten (it renders today, inflated at
   a raised text scale, which is a cosmetic defect and not a dead surface).

Until D108 lands, the honest state of the embed is: **present in the deployment, not served, not
mountable, not relied on.**

### 120. The display layer becomes the system it already has (D109, brief)

Ari, 2026-12-17, verbatim:

> I'm getting concerned that in the 'pursuit of product' - we have created a bunch of bespoke (non
> reusable) code. Rather than having our display/UX code be consistant (and allowing 'slotting in' the
> relevant section - IE: character sheets, scenario explainer, whatever content we need to show,
> compedium items, etc)

**Measured the same day, and the concern is the right one — but the diagnosis is cheaper than the
worry.** The reusable layer is not missing. It is bypassed.

| | measured |
|---|---|
| The design system | `spacemarches/static/spacemarches/spacemarches-theme.css` — **1,247 lines, 74 `.sm-*` classes, 42 `--sm-*` tokens**, with real uptake: `sm-eyebrow` 100 uses, `sm-meta-key` 93, `sm-panel` 92, `sm-code-tag` 71, `sm-status-flag` 47, `sm-card` 45 |
| The bypass | **1,432 inline `style="` attributes** in 53 templates, **70 of them using a token** → 1,362 hand-written values outside the system. `character_roster.html` 126, `census_detail.html` 93, `_sheet_sync_panel.html` 93, `lifepath_wizard.html` 85, `dossier_bucket.html` 60 |
| The abstraction layer that exists and is unused | `spacemarches/templatetags/sm_display.py` — **49 lines, exactly one filter (`cleared_value`), loaded by 0 of 53 templates.** There are 7 `{% load %}` tags in the entire template tree |
| The partials that exist | 21 named includes — `_bucket_lock_fields` ×6, `_character_card` ×4, then `_rail_line`, `_sheet_sync_panel`, the `_dossier_*` panels at 1–2 uses each. The habit is there; the depth is not |
| The duplication it produced | `_census_question_card.html` (245 lines) and `_dossier_question_card.html` (288) — **533 lines for one card**, ~90% identical once the nouns are normalised (same shell, same field loop, a different `data-*` set) |

**What the inline CSS is actually for** — the property frequency decides whether the primitives need
designing or only naming:

| property | uses | | whole declaration | uses |
|---|---|---|---|---|
| `font-size` | 529 | | `display: flex` | 237 |
| `margin` / `margin-top` / `margin-bottom` | 462 / 159 / 135 | | `margin: 0` | 202 |
| `display` / `flex-wrap` / `flex-direction` / `align-items` / `justify-content` | 329 / 144 / 61 / 144 / 57 | | `flex-wrap: wrap` | 143 |
| `gap` | 288 | | `font-size: 0.8rem` / `0.78rem` / `0.82rem` / `0.85rem` | 87 / 73 / 68 / 48 |
| `padding` / `padding-left` | 188 / 27 | | `align-items: center` | 84 |
| `width` / `min-width` | 66 / 35 | | `gap: 0.5rem` / `0.45rem` | 72 / 48 |

So the debt is **flexbox layout, spacing and text size** — a **layout vocabulary**, not a styling one.
Four text sizes (`0.78`, `0.8`, `0.82`, `0.85rem` — 276 uses) and two gaps (`0.45`, `0.5rem`) account
for most of it, and several of the primitives already exist under other names (`sm-meta-key`,
`sm-meta-val`, `sm-stat-chip`, `sm-btn`, `sm-card-grid`).

#### 120.1 D109 — the primitives, the tag library, and the invariant

Scope, in the order it will be done:

1. **Name the missing verbs** in `spacemarches-theme.css`: a row, a stack, a wrap-row; the four text
   sizes as classes; the spacing steps as classes; and the panel/field internals the pages hand-write
   today (key/value line, chip, eyebrow, meta strip). No new visual design — the values are the ones
   already in the templates, averaged to the nearest existing token where they disagree.
2. **`sm_display.py` becomes the home of the ones a template needs to build with logic** (a
   field list, a readout section, a card body), for the reason it is the right home: it is the file
   that already exists for this and is loaded by nobody. It stops being dead code.
3. **The invariant, as a pin**: a template outside the display partials may not carry a `style="`
   whose declarations do not use a token. This is the *ratchet* — it does not require migrating
   anything today, it only stops the number going up, which is how a 1,432-figure debt stops growing.
4. **One surface migrated as the proof**: `character_roster.html`, the largest single offender (126
   inline styles) with the smallest conceptual surface.

**Deliberately not in this slice**: migrating the other 52 templates (surface by surface, as each is
touched); the six-vocabulary problem (§121); the `_census_question_card`/`_dossier_question_card`
duplication (it is a *content-kind* instance, not a styling one — it belongs to D110); and the
`<script>`-inside-`{% block title %}` in `character_roster.html:2-19` (**flagged**, adjacent).

**Acceptance**: the four text sizes and the two gaps have names; the invariant pin fails on a
deliberate non-token inline style (non-vacuity: patch a template, watch it fail, restore); the roster
renders identically with its inline styles gone; `spacemarches.test_*` for the touched surfaces green,
taken from each run's own output.

### 121. One content-kind vocabulary, and a `ContentKind` table (D110, brief)

Ari, 2026-12-17, verbatim:

> I think we need a content-kind registry? For the long term submission of content to the database,
> organization into custom 'types'? Am I incorect?

**Not incorrect, and the evidence is a shipped bug rather than a preference.** `design_pack_service.py:575`:

```python
"kind": KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL),
```

An unknown content kind **silently becomes a skill**. That is D100's second bug exactly — the map had
no `exovirus_substrain` entry, so a sub-strain arrived as a skill and the async box produced no rows.
A missing registry cost a shipped defect.

**But a registry already exists six times, as hand-maintained lists.** Four ideas, six lists:

| list | where | size | answers |
|---|---|---|---|
| `Ep2Entry.CATEGORY_CHOICES` | `models.py:1177` | **20** | what a design **is** |
| `SheetEntry.KIND_CHOICES` | `models.py:299–312` | **11** (+`KIND_NOTE`) | what a sheet **holds** |
| `KIND_BY_CATEGORY` | `design_pack_service.py:523` | **13 entries** | is → holds |
| `READOUT_FIELDS` | `sheet_render_service.py:120` | **5** | what the **renderer** shows |
| `CARD_COLLECTIONS` / `CARD_KINDS` | `character_card_service.py:28,73` | **6 / 4** | what a **card** shows |
| `CharacterDossier.RECORD_KIND_CHOICES` | `models.py:707` | **3** | what a dossier **is** |

**The measured gap in the bridge**: 20 categories, 13 mappings — so **seven categories have no kind at
all** and their content takes the silent default: `substance`, `character`, `special`, `misc`,
`movement`, `environment`, `modifier`. Two of those are not small: the dev DB holds **74 `substance`
rows and 70 `character` rows**, and a design from either, added to a sheet today, becomes a **skill**.

**Ari's two decisions (2026-12-17), recorded:**

1. **Closed set, extension point.** The kinds are fixed and users submit content *of a known kind*
   (the customs lane already allows any signed-in user to write a row). Inventing kinds stays closed
   until it is opened on purpose. The extension point is that kinds are **rows**, not a hardcoded list,
   so opening it later is a data change plus a visibility decision — not a rewrite.
2. **A `ContentKind` table, seeded from the lists above**, with the four lists becoming derived views
   of it rather than independent authorities.

#### 121.1 The seed, and what a kind has to carry

A `ContentKind` row is (column names are the shape, not a promise): `slug`, `label`, `order`,
`sheet_kind` (blank when the kind is not a sheet line), `is_sheet_collection`, `collection` (the
renderer's / card's collection name), `may_submit_roles`, `visibility`, `notes`. Seeded from
**11 kinds + 20 category aliases + 5 readout collections + 6 card collections + 4 card kinds + 3 record
kinds**, with the aliases kept so nothing stored has to change.

It is load-bearing, not decorative, for three measured reasons:

1. **`READOUT_FIELDS`' own rule** (`sheet_render_service.py:109`): *"a collection missing from here is
   not shown **and** not stored as lines"*. A kind whose collection no reader knows **loses its
   content silently**.
2. **The silent default above** — an unmapped kind becomes a skill. The fix is one line plus a pin:
   refuse loudly instead.
3. **§116.4** — the catalogue lookup asks **no visibility question**, so a user-created row is in every
   other user's lookup today. Closed set means this does not bite yet; it is the first thing user-defined
   kinds would need.

#### 121.2 Open decisions this brief hands to Ari (not guessed here)

- **What the seven unmapped categories should become.** `substance` → `gear`? `character`/creature →
  `trait`? `movement`/`environment`/`modifier` → a line at all, or compendium-only? Each is a data
  decision with a row count behind it, and the answer is recorded per category rather than inferred.
- **Whether every kind is a sheet collection.** Some kinds are compendium-only by nature; a kind that
  is *not* a collection needs to say so, or the sheet will keep offering it as one.
- **The order the 11 kinds present in** — the sheet's own order, not the alphabet.

**Acceptance**: the seed reproduces today's 11 kinds, 20 aliases and 5+6 collections exactly (a data
pin, compared against the lists before they are deleted); an unknown category **raises** rather than
becoming a skill (non-vacuity: the pin fails against today's code); nothing stored changes value; and
`makemigrations --check --dry-run` is clean after the migration lands.

**Order of the three slices, decided**: §120/D109 (primitives + invariant — no vocabulary needed) →
§121/D110 (the vocabulary and the table, with Ari's per-category answer) → the renderer/card lookup
becomes a **view** of that vocabulary, and the two implementations that already work
(`SHEET_FRAGMENTS`, `CARD_KINDS`) fold onto it. Building the display registry before the vocabulary
would add a seventh list to the six.

### 122. The seven unmapped categories, ruled and measured (D110's input)

Ari, 2026-12-17, verbatim:

> Substance is a subtype/trait ('is substance') - mostly of gear. A creature is a 'Actor Type' (see
> foundry ep2e for some inspiration on framing there)

Measured the same day, and the ruling changes the shape of D110: **four of the seven are not
categories to be mapped, they are duplicate lanes to be merged, and one is a different axis
altogether.**

| category | rows | its own `entry_type` values | what it is | ruling |
|---|---|---|---|---|
| `substance` | 74 | `substance` 57, `toxin` 10, `chemical` 7 | a **marker on a gear item** ("is substance"), flavours to toxin/chemical | → **gear** + a subtype marker, and a **merge** with the gear row of the same name |
| `character` | 70 | `character` 70 | an **Actor Type** (Aerostat, Automech, Barracuda, Guard Dog, Police Baboon, Dino Pet) | → **no sheet line**; a different axis (below) |
| `special` | 5 | `psi` 5 | async sub-strains: Architect, Beast, Haunter, Stranger, Xenomorph | → **substrain**, and a **merge** with `exovirus_substrain` |
| `misc` | 11 | *(empty)* | weapon accessories (Arm Slide, Extended Magazine, Gyromount, Smartlink…) | → **weapon_accessory → gear**, and a **merge** |
| `movement` | 21 | `movement` 21 | morph movement systems (Boat, Hopper, Hover, Ionic) | → a sheet line (**gear** proposed, `trait` is the alternative — open, §122.4) |
| `environment` | 9 | `environment` 9 | places (Earth-like, Europa, Martian, Plutonian) | → **no sheet line**; compendium |
| `modifier` | 16 | `successTestModifier` 16 | success-test modifiers (Called Shot, Distracted, Easy Difficulty) | → **no sheet line**; the play layer's business |

**Nothing depends on the five non-lines being lines.** Measured: `SheetEntry` rows whose linked design
is one of `movement`/`environment`/`modifier`/`character`/`substance` → **one** (a substance). Their
absence from a sheet is already today's behaviour, so ruling them compendium-only changes no stored row.

#### 122.1 The three merge lanes, measured

> **Corrected 2026-12-19 (§127).** "A gear row of the same name" in this section and below means
> only *a row whose name matches*, and a name is **not** an identity: of the 783 same-named clusters in
> the table, **0** are identical in body, and 307 of the 394 gear-family clusters hold members whose
> `entry_type` differs. So the merges recommended in this section are **withdrawn** except where §127
> measures a mechanical, 1:1 pair: `misc` (§127.3, eleven empty stubs) and `special` (§127.3, five
> article pairs). `substance`'s rows are three **id spaces** of one design with different `entry_type`s
> — a merge there has to answer which kind the design is, which is a content decision (§127.4).
**`substance` ↔ `gear`: one item, two rows, three id spaces — and the texts are complementary, not
copies.** 72 of the 74 substance rows have a gear row of the same name, and **none** of the 72 has an
identical description. The pairs split the item's two halves:

| name | substance row | gear row |
|---|---|---|
| Aggro | *"This drug stimulates a massive burst of aggression pheromones…"* | *"+20 Provoke to intimidate/taunt, -20 other social tests."* |
| Atropine | *"Though poisonous in large doses, atropine is an effective antidote…"* | *"Antidote against nerve agents."* |
| BTX2 | *"Also called 'frog bite', BTX2 is a genetically enhanced variant…"* | *"DV 2d10 + 10 [21] for 3 turns, SOM Check or immobilized…"* |

Their ids are three spellings of one item: `LXaW2EnoDzp7w565` (bare Foundry key), `ep-crb:toxin:K3kTd6zG7s2k1yMZ`
(corpus, prefixed with its entry type) and `ep-crb:btx2` (the gear row, slug-keyed). So this is a
**merge that keeps both texts** — D92's `adopt_existing_identity` / `_merge_system` shape (two id
spaces, one row) — not a delete.

**`special` ↔ `exovirus_substrain` (psi): the same six items, differing by an article.** Measured:
`special` holds Architect, Beast, Haunter, Stranger, Xenomorph; `exovirus_substrain` holds **The**
Architect, **The** Beast, **The** Haunter, **The** Stranger, **The** Swarm, **The** Xenomorph →
**shared names: 0**, because one side carries the definite article. Eight rows, six items, one class.
That is the duplicate-label class again in a new costume, and the pairing rule is mechanical (match on
the name minus a leading article).

**`misc` ↔ `weapon_accessory`: 10 of 11 names already exist as weapon accessories.** Arm Slide,
Extended Magazine, Flash Suppressor, Gyromount, Imaging Scope, Laser Sight, Safety System,
Silencer/Sound Suppressor, Smart Magazine, Smartlink. `weapon_accessory` has 11 rows; `misc` is a
second copy whose `entry_type` is empty.

**This is the third time the same class of duplication has surfaced** — D104's seven rep networks, the
"Meme Fame" pair in `ep-copt`, and now three categories at once. So the tool is already the right one:
a **report-first command per class**, pairing mechanically on the evidence (same name; name minus a
leading article; same name where one field's description is empty), never a table of guesses. The
generalization worth taking: one command with a per-class pairing rule rather than one command per
class, because the shape is identical each time (two id spaces, one item).

#### 122.2 "Actor Type" is a new axis, not a mapping

Measured: `actorType` in our tree → **0 hits**; in the vendored bundle → **0** (it knows `egoType`, 13
hits, and `creature`, 11 — which is the *sheet's* notion of what an ego is, not the same axis); in the
15 corpus CSVs → **no such column** (their headers are uniform: `key,name,category,pack,entry_type,
ware_type,complexity,gear_points,description,reference,storyteller_only,long_description,source,page,
editor_note,…`). The Foundry EP2e framing Ari points at is not on this box.

Our nearest existing notion is `CharacterDossier.RECORD_KIND_CHOICES` (character / location / threat,
`models.py:707`) — coarser than an actor type, and it lives on the **record**, not on a design. So an
Actor Type belongs on the same axis as the record kind: **it says what a document's actor *is*
(character, creature, drone, AI), and it never maps a design to a sheet line.** Its consequence for
D110 is that `character`'s 70 rows are not a content kind at all and need no `sheet_kind`.

#### 122.3 What this does to D110's seed

The `ContentKind` table is still seeded from the same six lists, with two changes the ruling forces:
a kind needs to say **whether it is a sheet collection at all** (compendium-only kinds exist and are
the majority of the seven), and a kind needs a place for a **subtype marker** ("is substance", "is
toxin", "is chemical") which is not a kind. The merged categories stay as **aliases** pointing at their
target (`substance` → gear, `special` → substrain, `misc` → weapon_accessory), so the seed reproduces
today's 20 categories whether or not the merges have landed.

#### 122.4 Still open (Ari's, not guessed)

- `movement` (21 rows): **gear** (it is morph ware, bought with points) or **trait**? Proposed gear.
- Where the **Actor Type** lives: a field on `CharacterDossier`/the record, or a second small
  vocabulary beside `ContentKind`. It is a record axis, so the first is closer, but it is the same
  *shape* of decision as the content kinds and may want the same table.
- **The order the 11 kinds present in** on a sheet, and **whether every kind is a sheet collection**
  (§121.2's questions 2 and 3, still unanswered).

**Revised order of work**: D109 (primitives + invariant, unaffected by any of this) → **D110** (the
vocabulary and the table, seeded with the rulings above) → **the merge lanes**, report-first and one
class at a time, because each merge needs the kind it merges *into* to exist first. D110's own
acceptance criteria are unchanged: the seed reproduces the six lists exactly, and an unknown category
**raises** instead of becoming a skill.

#### 122.5 The two calls Ari made (2026-12-17), and §122.4 closed

- **`movement` (21 rows) → gear.** It is morph ware bought with points, and it merges toward the gear
  family like the rest of a morph's equipment. Symmetrical with the substance ruling, it wants the same
  treatment as a **subtype marker** ("is a movement system") rather than a kind of its own — which means
  the marker is a general facility, not a substance special case.
- **Actor Type → a field on the record/dossier**, beside `RECORD_KIND_CHOICES`. It answers what a
  document's actor is (character, creature, drone, AI), which is the record's question and not a
  design's, so `character`'s 70 rows need no `sheet_kind` and no `ContentKind` row of their own. The
  finer vocabulary comes from the Foundry EP2e framing Ari points at, which is not on this box — so the
  field lands with the framing read where it lives, not guessed here.

Still open, and the only §121.2 items left: **the order the 11 kinds present in** on a sheet, and
**whether every kind is a sheet collection** (the seven rulings settle it for those categories — most
are compendium-only — but not for the 11 existing kinds).

### 123. D109 landed: the primitives and the ratchet (roster migration moves to D109.1)

**What landed.** `spacemarches-theme.css` gains a display-primitives section: the layout verbs
(`sm-row`, `sm-row--between`/`--wrap`/`--top`, `sm-stack`, `sm-flush`, `sm-flush-top`), a **gap scale**
of eight measured steps (`--sm-gap-1` 0.35rem … `--sm-gap-8` 0.85rem, composed as
`sm-row--wrap sm-gap-2` rather than a class per combination), the **five text sizes the tree actually
writes** (`--sm-text-2xs` 0.72rem … `--sm-text-lg` 0.85rem), and the two small-control paddings plus
`sm-dim` and `sm-clickable`.

**The values are the measured ones, deliberately not consolidated.** Five text sizes and eight gaps
exist in the templates; naming them keeps every migrated surface rendering *identically*. Collapsing
two of them is a visible change, and a visible change gets its own decision rather than riding in on a
refactor.

**The ratchet** — `spacemarches/test_display_consistency.py`, 2 tests:

1. `test_the_inline_style_debt_does_not_grow` — the tree may not carry more inline `style` attributes
   than the **1,432** measured at D109. Non-vacuity run: one `style="color: red"` added to
   `_rail_line.html` → *"1433 not less than or equal to 1432"*, and the failure names the worst
   offenders (`character_roster.html` 126, `_sheet_sync_panel.html` 93, `census_detail.html` 93,
   `lifepath_wizard.html` 89, `_dossier_question_card.html` 73). The file was restored byte-identically
   (`git diff` empty).
2. `test_a_migrated_template_carries_no_hand_written_style` — one entry per migrated template, and it
   may carry no inline `style` that does not use a token. **`MIGRATED` is empty at D109 on purpose**;
   D109.1 adds `character_roster.html`. The loop is left visible in the file rather than replaced by an
   assertion on a literal, so the next slice is one line and no thought.

The check reads the template **files**, not a rendered page: an inline attribute is a property of the
source, and a render-based count would lie whenever a branch did not happen to render.

#### 123.1 Why the roster migration is D109.1 and not this commit

§120 assumed the roster's 126 inline styles were mostly repetitive. Measured properly — by whole
attribute value, not by declaration — they are **126 attributes spanning 54 distinct values**, and the
distinct ones are one-off flex and grid compositions (`display: flex; flex-wrap: wrap; justify-content:
space-between; align-items: flex-end; gap: 0.75rem; margin-bottom: 1.15rem`, five
`grid-template-columns` variants, eight gap values). Migrating that is a **design act** — deciding which
of 54 compositions are the same intent — and doing it by string substitution would mean 54 new classes,
which is the same debt with different names. So D109.1 lands the intent-grouped map (compose the verbs
with the gap scale, one class per intent) and adds its name to `MIGRATED` in the same commit.

**Correction to §120's table**: the per-file figures there came from `grep -rc`, which counts *lines*;
the pin counts *occurrences*. All of them agree except `lifepath_wizard.html`, which is **89** and not
85. The total (1,432) was an occurrence count and is unchanged.

**State after D109**: the primitives exist and nothing uses them yet — inert CSS, on purpose, because the
consumer is the next commit rather than a later someday. D109.1 (the roster) → D110 (the vocabulary).

### 124. D110's data half: one vocabulary, and the silent default gone

**The point of the slice** is one sentence: a category reaches its kind through a table, and a category
with no kind is not quietly turned into a skill. The line it replaces was
`design_pack_service.py:575`, `KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL)` — an unknown
category became a *skill*, which is D100's second bug verbatim (a sub-strain arrived as a skill, so an
async's box produced no rows).

**Landed.** `ContentKind(slug, label, order, sheet_kind)` and `ContentKindAlias(category → kind)`;
migration **0052** (schema) and **0053** (the seed); `spacemarches/services/content_kind_service.py`
(`alias_map()`, `sheet_kind_for_category()`, `sheet_kind_choices()`); `find_designs` reads the table and
returns `kind` **and `kind_label`**; the sheet page's kind select is built from the table in the sheet's
own order; and a design whose kind is not a sheet line says so on the page instead of offering a line
that would be wrong.

**The seed** is 14 kinds — **11 a sheet holds a line for** (aptitude, skill, morph, trait, sleight, gear,
language, motivation, rep, skill_pack, substrain, in the order the select has always presented) and
**three that are not lines at all** (`actor`, `environment`, `modifier`) — plus **20 aliases**, one per
`Ep2Entry.category`, so nothing stored changes value. §122's rulings are the aliases:
`substance`/`misc`/`movement` → gear, `special` → substrain, and `character`/`environment`/`modifier` →
kinds with no `sheet_kind`.

**Every field has a reader, and three proposed ones were dropped.** Ari's §121 sketch suggested
`collection`, `visibility`, `may_submit_roles` and a note. None of the four has a reader today, and a
field nothing reads is the "a probe that writes a store no reader reads returns a null that says
nothing" trap this FACT already carries — so:
- **`collection`** waits for D110.1, where `READOUT_FIELDS` and `CARD_COLLECTIONS` become readers of the
  table. (That slice also has the seam the card and the renderer disagree on: the card calls it `traits`
  where the document — and the renderer — call it `egoTraits`. The column will hold the **document's**
  spelling, and each reader keeps its own label.)
- **`visibility`** waits for a reader. §116.4 measured that the catalogue lookup asks **no visibility
  question at all**, so a visibility column would be written and never consulted. Closed set means it
  does not bite yet.
- **`may_submit_roles`**: the extension point is that kinds are rows, not a permissions column. The
  customs lane's answer is "any signed-in user" (§116).
- The note: D110.1, if an editor appears.

**`KIND_BY_CATEGORY` is superseded and unread**, marked in place with a dated pointer to the table. It is
kept only until the D99/D100 pins' docstrings name the table instead; D110.1 deletes it.

#### 124.1 What the tests caught, and the non-vacuity

**A real failure, not a synthetic one.** The first run failed because the edit that replaced
`find_designs`' caller left the **comprehension's brackets** around `sheet_kind_choices()` in `views.py`,
so `sheet_kinds` was a list containing a list: the select rendered **one empty option** instead of
eleven. The page test (`options.count("<option") == 11`) found it before the commit. That is the
second time in this lane that a page-level assertion caught an edit a `py_compile` could not.

**Non-vacuity, deliberately shown:**
- The completeness pin: a temporary `CATEGORY_CHOICES` with one extra value and no alias beside it →
  `test_every_category_has_an_alias` fails. (§122 makes this the enforcement of the closed set: a new
  category cannot land without a decision.)
- `test_an_unknown_category_is_not_a_skill`: the previous behaviour is quoted in the pin — the default
  **was** the bug, and the assertion is the absence of a substitute.
- The page test: the bracket bug **was** the failure, above.

**Counts**: `spacemarches/test_content_kind.py` **9**; with the modules that touch the lookup and the page
(`test_aptitude_template_apply`, `test_corpus_three_families`, `test_merge_rep_networks`,
`test_substrain_box`, `test_sheet_embed`, `test_display_consistency`) → **87 tests, OK**. Migration head
**0053**. The dev DB was migrated so the table is populated for a walk; the page itself was asserted
through the real view and template rather than by browser, because nothing in this slice is client-side.

**Next**: D110.1 (`READOUT_FIELDS` and `CARD_COLLECTIONS` read the table, `collection` lands, the
`traits`/`egoTraits` spelling settled, `KIND_BY_CATEGORY` deleted) → then the merge lanes, one class at a
time, report-first.


## §125 — D110.1 as built: the collection vocabulary (2026-12-19)

`ContentKind` gained two fields and every surface reads them: `collection` is the **document's**
spelling (`pointBuy.gear` → `"gear"`), because that is what a reader looks up and where a merged row
has to land; `heading` is the one heading a collection shows under. Migration **0054** adds the columns
and **0055** seeds the eleven line kinds — `aptitudes`, `skills`, `morphs`, `egoTraits`, `sleights`,
`gear`, `languages`, `motivations`, `reputations`, `skillPacks`, `substrains` — which are exactly the
eleven pairs `sheet_entry_service.LINE_FIELDS` already held. The three kinds that are not sheet lines
(`actor`, `environment`, `modifier`) carry neither.

**§125.1 — the seam that decided the shape.** A card does not read a document: it reads a
**summary**, whose keys D101 fixed and which are stored on the character. Two of those keys spell a
collection differently from the document — `traits` for `egoTraits`, `skill_packs` for `skillPacks`.
So the table could be neither vocabulary alone: `character_card_service.SUMMARY_ALIASES` names the two
pairs in one place and `collection_label()` asks the table for the rest. Renaming the summary's keys
would have been a data migration over a stored field, for a synonym.

**§125.2 — the disagreement, and which word won.** Measured on the two surfaces the same day, the
sheet page's readout said **"Traits"** and **"Sleights"** where a card said **"Ego Traits"** and
**"Psi Sleights"**. The table adopted the card's pair: the page gained a word each and **no card's
labels changed**. Recorded because it is a visible change to a page, made on the grounds that the longer
word is the more informative one and "Psi" is what the sleights are. Reversing it is a two-line migration.

**§125.3 — two pins in the neighbourhood were wrong, and the rename is what exposed them.**
`test_no_culling.test_every_collection_the_document_carries_reaches_a_section` held literal headings
*and* its first two entries were `"morphs"`/`"traits"` — the second a **summary** key no document
carries, so `pointBuy.get("traits")` was always falsy and that assertion had **never run** (an instrument,
again). The keys are the document's spelling now (`egoTraits`) and the headings stay literal on purpose:
asking the table for them would make the pin agree with whatever the renderer did.
`test_character_card` asserted the card's own `"Packs"` for `skill_packs`; it shows "Skill Packs" now,
with the reason recorded.

**§125.4 — `KIND_BY_CATEGORY` is deleted.** Nothing read it once the kind came from the
vocabulary, and it was the place an unknown category silently became a skill — D100's second bug. The
heading names the sections, the select's options come from `sheet_kind_choices()`, and `find_designs`
returns `kind` and `kind_label`. A reader that wants a kind for a category asks
`content_kind_service.sheet_kind_for_category()`.

**§125.5 — what was deliberately left for the next slice.** `sheet_entry_service.LINE_FIELDS` is
still a literal map, and it is the same eleven pairs. Deriving it from the table is **D110.2** because it
is the **write path** — the function a stored line's document field comes from — and the house
rule is one mutation at a time. Until then a pin (`test_content_kind.ContentKindCollectionTests`) asserts
the literal and the table cannot drift apart, which is a stronger statement than deleting the map alone
would have been.

**§125.6 — the drill.** Blanking `trait`'s heading in 0055 makes **3** pins fail, naming it
(`'' is not true : a collection with no heading would fall back to a guess`; `'Traits' != ''`; `'' != 'Ego
Traits'`) — and the middle one is worth reading: with the vocabulary broken, the card **falls back to a
titlecased guess** and quietly reverts to the page's old word. Blanking `gear`'s collection fails **3**
more. The migration was restored byte-identical (`cmp`) between runs; the test database is built from
migrations, which is why patching a migration is a real drill and patching a saved row is not.

**§125.7 — the state.** 113 tests green across the nine affected modules; `manage.py check`
clean; `makemigrations --check` "No changes detected"; dev DB migrated to head **0055** with 11 named
collections. Next: **D110.2** (`LINE_FIELDS` derived), then the merge lanes (report-first, `--apply` per
class on Ari's word), then **D109.1** (the roster onto the primitives).


## §126 — D110.2 as built: the write path reads the vocabulary (2026-12-19)

`sheet_entry_service.LINE_FIELDS` -- kind → the document field a line of that kind lives in -- was a
literal of eleven pairs and the last list beside `ContentKind` that could disagree with it. It is
`content_kind_service.line_fields()` now, and `kind_by_collection()` is the same rows read the other way.
A kind carrying **both** a line kind and a collection *is* one of these pairs, which is the invariant the
whole vocabulary was for: a kind cannot be readable on one surface and invisible on another.

**§126.1 — why it came second.** It is the map a *stored* line's document field comes from, so it
is the write path, and D110.1's rule was one mutation at a time. The order also had a side effect worth
having: for one slice the literal and the table were both live and a pin asserted they agreed
(`content_kind_reproduces_the_eleven_pairs` began as that drift check), so the derivation landed with the
old behaviour already pinned rather than after it.

**§126.2 — the shape of the derivation.** One queryset answers both questions:
`ContentKind.objects.exclude(sheet_kind="").exclude(collection="")` is the set of sheet lines. Five call
sites: `_readouts` and `rebuild_document` hold the result once for their loops; `_hand_row` asks inline,
because it already rebuilds a whole document; and the two remaining uses are the inverse map. The
`LINE_FIELDS` import in `sheet_embed_service` and the literal inverse in `test_premade_characters` are both
gone, so no module holds a copy of the map at all. It is a **query, not a constant** -- every function that
reads it per row asks once and holds it.

**§126.3 — the pin, and why its expectation stays literal.** `test_the_vocabulary_reproduces_the_eleven_pairs`
asserts against the eleven spellings written out, not against a value derived the way the code derives it.
The distinction is the whole assertion: an expectation read from the same rows would agree with the code
whatever the rows said. Written down, the eleven spellings are checkable against the **documents**, which is
where they came from (`egoTraits`, `skillPacks`, `substrains`).

**§126.4 — the drill, and the first time the surface failed with the pin.** Misspelling `morphs` as
`morph` in migration 0055 fails **3** pins and **5** tests in `test_premade_characters` with **errors** --
the premade fixture's round-trip and the seed both break, because the writer then names a field no document
has. That is the shape of evidence this lane wanted: not "the pin noticed" but "the sheet stopped working".
Dropping the `gear` pair fails **3** pins, one naming the collection that reached no section
(`'gear' not found in {...}`) and one printing the diff, and the card's label silently reverts to a
titlecased guess (`'Gear' != ''`). The migration was restored byte-identical between runs (`cmp`); the test
database is built from migrations, so patching a migration is a real drill and patching a saved row is not.

**§126.5 — the state.** 141 tests green across the eleven modules that touch the write path;
`manage.py check` clean; `makemigrations --check` "No changes detected". The vocabulary now has one writer
and one reader table: `ContentKind` rows carry the kind, the collection, the heading and the order, and
`design_pack_service` no longer holds a category map at all. Next: the **merge lanes** -- `substance` and
`movement` and `misc` → gear, `special` → sub-strain -- report-first, one command with a per-class
pairing rule, `--apply` per class on Ari's word (§122/§122.5).


## §127 — D111 brief: the merge lanes, measured before they are written (2026-12-19)

§122 ruled that three of the seven unmapped categories are **duplicate lanes** and recommended a merge
for each: `substance` → gear (74 rows, "72 have a gear twin"), `misc` → `weapon_accessory` (11,
"10 name-shared"), `special` → sub-strain (pairing on a name minus a leading "The"). The writer of that
brief never ran the pairing rule. This is that run, and it withdraws most of the recommendation.

**§127.1 — a name is not an identity, measured table-wide.** Grouping every `Ep2Entry` by
normalized name (case, spacing, and a leading article, which a corpus row drops) gives **1,580 names for
2,914 rows**; 2,117 rows sit in a cluster and **1,334 rows are redundant by name**. Then the part that
decides the slice: of the **783** same-named clusters, **0** have members identical in
`(description, entry_type, reference, system)`. 394 gear-family clusters, and **307 of them hold members of
different `entry_type`**. The largest single name, **'Splash', is 15 rows** — one `ep-crb:kineticAmmo:`
row and fourteen `bubz-ep2e` rows across `explosives` and `firearm-ammo`. A rule that merged by name would
have destroyed designs, and the brief that recommended one was reading "same name" as "same thing", which
is the ninth instrument trap in a new dress.

**§127.2 — the four classes, as measured (dev DB, head 0055, 2026-12-19).**

| class | rows | names | what is on the other side | verdict |
|---|---|---|---|---|
| `movement` | 21 | 21 | 20 match themselves; 1 ('Microlight') matches a *different* design in `aircraft` | **no merge** — the alias alone is the whole fix |
| `misc` | 11 | 11 | one twin per row, **same pack** (`weapon-accessories`), same name | **mechanical pair** |
| `substance` | 74 | 74 | 1–2 further rows per name, in `chemicals`/`toxins`/`nanotoxins` and `substances` | **not mergeable by name** |
| `special` | 5 | 5 | exactly one `exovirus_substrain` row each, differing only by a leading "The" | **mechanical pair** |

**§127.3 — the two rules that are mechanical.**

*The stub pair (`misc`, 11/11).* Every `misc` row is an **empty stub**: `entry_type` blank, `system` empty,
id a bare key (`ySXzofJmeyT8Crst`). Its twin is in the **same pack**, same name, id `ep-crb:<slug>`,
`entry_type = weapon-accessory`, and `system = {acquisition, complexity}`. Eleven of eleven, no exception,
nothing ambiguous — and **nothing cites either side** (0/0 on both).

*The article pair (`special` ↔ `exovirus_substrain`, 5 of 6).* 'Architect'/'The Architect',
'Beast', 'Haunter', 'Stranger', 'Xenomorph' — five clean pairs, and the corpus row is the **bare** one
(it is the export row that carries "The", which is the opposite of what §122 assumed). 'The Swarm' has
no corpus row, so it is left alone. Nothing else in the table shares those names. The shape is D92's
`adopt_existing_identity`: the surviving row keeps **both** texts, because they are complementary — the
corpus's description and the export's `system`.

**§127.4 — the class that must not be merged, and why the alias is enough for `movement`.** A
`substance` name has up to **three** rows: the corpus row (`ep-crb:chemical:<key>`, `entry_type =
chemical`/`toxin`), a second in the corpus family pack (`ep-crb:<slug>`, `entry_type = substance`) and a
third in `substances` with a bare key. They differ in **pack, id space and `entry_type`** — so a merge
must first answer *which of the three kinds the design is*, and that is a content decision, not a
mechanical one. All three already **read as gear lines** through the alias, so nothing is broken by
leaving them; the only thing lost is that a lookup for "Atropine" is ambiguous and answers nothing.
`movement` needs no data change at all: its rows are already gear-family rows under the alias, and its one
name collision is a genuinely different design.

**§127.5 — the command's shape, when it is written (D111).** One command,
`manage.py merge_design_pairs --rule <stub|article> [--apply]`, in D103/D104's shape: **report first**,
`--apply` second, one rule at a time, and a pair that is not exactly 1:1 is **reported and never guessed**.
The report states, per pair: both ids, both packs, both `entry_type`s, both `system` key sets, the citation
counts on each side, and which row would survive. Pins: a fixture with one clean pair and one three-way
cluster; non-vacuity by making the pair ambiguous.

**§127.6 — what is deliberately not in scope.** The **1,334 redundant-by-name rows** are not a
merge target: they are the meshnet and corpus catalogues overlapping, and consolidating them is an
identity decision about the whole compendium (`pack` + `entry_type` + key), not a lane. Nothing in D111
touches them.

**§127.7 — the two decisions.** (1) Does the **stub** side survive and take the twin's content, or
does the twin survive and take the stub's id as an alias? The stub's bare key is the **document** id space
and the twin's `ep-crb:<slug>` is ours, so this is the D90 two-id-spaces question again, in one pack.
(2) Is `substance` left alone (recommended: its three rows read as gear already, and consolidating them
needs an `entry_type` ruling), or is it taken up as its own brief?

#### 127.8 Ari's two decisions (2026-12-19), and the rule they imply

Asked on §127.7 with the measurement in hand, and answered:

> **On the misc survivor:** *"The Django sided row should take priority. And what is building better
> for long term infrastructure."*
>
> **On substance:** *"Take it up as its own brief."*

**The pairing rules, written down before the code.** Both rules pair on a normalized name (case, spacing,
a leading article) **and** on the pair being exactly 1:1; a pair that is not 1:1 is **reported and never
guessed**, which is D104's rule. The survivor, per the first answer, is the row **our lane owns**:

| rule | the two sides | survivor | becomes an alias |
|---|---|---|---|
| `stub` (`misc`, 11) | a bare-key row with `entry_type=""` and empty `system` — vs — `ep-crb:<slug>` in the same pack with `entry_type=weapon-accessory` | the **`ep-crb:<slug>`** row (ours: it is the id our import writes, in the pack we ship) | the bare key |
| `article` (`special`, 5) | a bare-key corpus row (`source=bubz-ep2e`, pack `psi-sub-strains`) — vs — `ep-crb:exovirusSubstrain:<key>` (`category=exovirus_substrain`, pack `psi-substrains`) | the **`exovirus_substrain`** row (it states `system`, it is the category the vocabulary maps to the Sub-strain kind, and it is in the shipped pack) | the corpus row's key, **with "The" and without** |

**127.8.1 — what "better long term infrastructure" buys, and it is a table, not a JSON key.** The
obvious cheap form — write the losing id into the survivor's `system["aliases"]` — would have made the
id addressable only to a reader that already knows the key, which is not addressable. So the losing id
gets a row: **`Ep2EntryAlias(entry FK, alias unique, note, created_at)`**, migration **0056**, consulted by
the resolver. `resolve_entries` already insists that a reference answers with **exactly one** entry across
the whole candidate set; an alias joins that candidate set, so it can add a link and never a guess — the
same property D98's fourth spelling was built on. The merge becomes **reversible** (a deleted row is not),
and the next lane that has three id spaces for one design (`substance`) has somewhere to put two of them.

**127.8.2 — what the merge keeps.** Both texts, always: the corpus's `description` and the export's
`system` are complementary, which §122.1 measured and §127.4 re-confirmed. So the survivor gains the
loser's description when its own is empty, gains the loser's `system` keys it lacks, and records the
loser's id as an alias. Nothing is deleted except the loser's row.

**127.8.3 — the command, and how it is proved.** `manage.py merge_design_pairs --rule {stub,article}
[--apply]`, report-first, one rule per run, in D103/D104's shape. The report states per pair: both ids,
both packs, both `entry_type`s, both `system` key sets, the citation counts on each side, which row would
survive, and which id would become an alias. A pair that is not 1:1, that already has an alias, or whose
survivor has no content, is listed under **refusals** with the reason. Pins: a clean pair, a three-way
cluster (refused), an ambiguous alias, a re-run being idempotent, and a resolved reference that used to
answer nothing now answering the survivor — **that last one is the pin that proves the mechanism**, since
it asserts the surface (`resolve_entries`) and not the table.

**127.8.4 — `substance` is D112, and it comes after D111 on purpose.** Its three rows per name are
three id spaces, and two of the three must survive as aliases — which is not possible without the table
127.8.1 adds. Its brief rules which kind a substance design is; it does not need to be written before the
mechanism exists, and writing it first is how a brief ends up describing a merge nobody can perform.

## §128 — D111 as built: the alias mechanism (2026-12-19)

`Ep2EntryAlias(entry FK → `aliases`, alias unique, note, created_at)`, migration **0056**, and one
change to the resolver: `sheet_entry_service.resolve_entries` asks a second query beside `by_key` and adds
those rows to the candidate set. That is the whole mechanism, and the reason it is a table rather than a
`system["aliases"]` key is §127.8.1 — an id has to be addressable to the **resolver**, not only to a
reader who already knows the key.

**§128.1 — the rule did not change, and that is the point.** The candidate set is a set of
**entries**, so: a reference hitting both a row's id and *that same row's* alias is **one** answer (not
ambiguity), while the same text naming two different rows stays **nothing**. D98's exact-or-nothing rule
is preserved exactly; an alias can add a link and never a guess. Two pins hold the two halves, and both
of them inverted when the drill made the resolver ignore aliases, which is how a two-sided pin should
behave.

**§128.2 — `entry_alias_service`, and the rule the report and the apply share.**
`refusals(loser, survivor)` returns why a pair must not be merged — differing descriptions, an id
already naming another row, a row that is itself the survivor of an earlier merge. `absorb` asks it
**before writing anything**, so a refusal changes nothing; `merge_pair` is `absorb` plus any further ids
a lane knew the design by. A dry run and an apply ask the same function, which is D92.1's lesson: a report
that answers a different question than the apply is worse than no report.

**§128.3 — three things my own code claimed and did not do.** The test helper `design()` had no
`reference` argument. The service docstring promised that re-running a merge was a silent no-op, and that
is false in a specific way worth remembering: **deleting a row clears its primary key**, so the checks
that follow raised `ValueError: 'Ep2Entry' instance needs to have a primary key value` instead of
answering. And a third pin was mine being wrong about the *behaviour* rather than the code: I asserted
that an alias plus a live id for a different row would resolve, when ambiguity is the correct answer and
the resolver already gave it. All three are recorded where they were found, and the docstring now states
what the code does: a merged pair no longer exists, so a re-run finds one row where it looked for two.

**§128.4 — the drill.** Making `resolve_entries` ignore aliases fails **5** of the 16 pins, and
two of those failures are in the opposite direction from the rest — `'<Ep2Entry: Shared Text>' is not
None` where the pin requires nothing. A pin that only ever fails one way is a pin that has not been
shown to read its own assertion; these do. The file was restored byte-identical (`cmp`) and the module
re-ran green.

**§128.5 — the state.** 97 tests green (test_entry_alias 16, plus test_line_resolution,
test_content_kind, test_premade_characters, test_sheet_embed, test_relink_command); `manage.py check`
clean; `makemigrations --check` "No changes detected"; dev DB at head **0056** with the table empty (no
merge has been applied). **Next: D111.1**, the command that uses this —
`manage.py merge_design_pairs --rule {stub,article} [--apply]`, report-first, whose pairing rules per
class are written down in §127.8, and then D112, the `substance` brief that needs this table to exist
before it can describe a merge anyone can perform.

## §129 — D111.1 as built: `merge_design_pairs` (2026-12-19)

`manage.py merge_design_pairs --rule {stub,article} [--apply] [--limit N]`. The report always prints;
`--apply` writes; a pair the rules cannot decide is listed under **refusals** and never merged —
`entry_alias_service.refusals` is asked by both paths, so a report cannot promise a merge the apply would
refuse (D92.1's lesson, which is a rule in this lane now).

**§129.1 — the rules, measured before they were coded and again by the report.**

| rule | what pairs | this box | refused |
|---|---|---|---|
| `stub` | same pack, same name, exactly two rows, one stating nothing (`entry_type` blank, `system` empty) | **11**, all in `weapon-accessories` | 0 |
| `article` | a `special` row against an `exovirus_substrain` row whose names differ only by a leading article | **5**, 5 of 5 | **5** |

**§129.2 — the survivor is mechanical, not a name list.** Ari's ruling is *"the Django sided row
should take priority"* (§127.8), and that turns out to be exactly an id shape: our lane writes
`ep-crb:<slug>` and `ep-crb:<type>:<key>`, while the other side of both lanes here is a **bare key** —
which is precisely what a document's uid carries as its third segment. So `ours()` is
`len(parts) in (2, 3) and parts[0] == "ep-crb"`, and the losing id becomes an `Ep2EntryAlias`.

**§129.3 — what the documents actually state, which is what the alias is for.** The premade
fixture's `pointBuy.substrains` box carries `exovirusSubstrain:ep-crb:CDptVOs010Jfdrpi` — `type:pack:key`
with the **corpus** row's id as its third segment. `_candidate_keys` reduces that reference to the bare
key `CDptVOs010Jfdrpi`, which after the merge is an alias of our sub-strain row, so **hex's and whisper's
own spelling keeps resolving**. Nothing in the merge would have been *observed* to break without the
alias — 0 stored sheet lines reference a sub-strain today — which is why the pins ask
`resolve_entry` on the document's spelling rather than on the row's id.

**§129.4 — the article lane refuses, and the refusal is the honest answer.** All five pairs are
refused: both rows state a description and they differ. They are not complementary halves — that was
§122.1's finding for `substance` — but **one text at two lengths**: `Beast` and `Haunter` are exact
prefixes (593/188 and 921/474 chars), `Stranger` and `Xenomorph` agree until char 319 and 365.

> **Wrong in place, 2026-12-19 (§130.2):** "one text at two lengths" does not hold for three of the
> five. Measured against the *clean* text (`corpus_text`, §130.2), the survivor's text is a prefix of the
> corpus's for `Beast` and `Haunter` only; for `Architect`, `Stranger` and `Xenomorph` the two agree until
> char **216**, **136** and **365** and then diverge — so the survivor's text is a *variant*, not a
> truncation. The refusal itself was right; the description of it was wrong, and the description is what a
> reader would have used to decide with. The "319" was measured against a flattened copy of the corpus
> text in which a `<span>` had split a word ("Y our infection").
>
> **And the question has since been answered** (§130.1): Ari ruled, verbatim, **"The corpus text wins."**
> The lane therefore no longer refuses these five on the text question, and the sentence above -- that the
> merge still refuses and which text is *the design* is a ruling to take -- is now stale for this lane. So the
report prints that shape next to the refusal, because "both state a description" is not enough for a
person to decide with, and the merge still refuses: the compendium is the content authority, so which of
two long texts is *the design* is a ruling to take, not a rule to apply. **5 of 11 pairs across the two
lanes are therefore reportable but not applicable**, and that is the state of the lane.

**§129.5 — the drill.** Making `ours()` stop recognising our spelling fails **8 of the 10 pins**,
in both lanes — the stub rule then finds one pair and refuses it, and the article rule refuses all five
— so the pins are testing the rules rather than the plumbing. Restored byte-identical (`cmp`).

**§129.6 — two harness errors of mine.** `--apply` is a flag, so `call_command` wants `apply=True`,
not the string `"apply"` (which argparse rejects). And a `SheetEntry` cannot be created without its
`sheet`, so the citation pin builds an owner, a character, a dossier and a sheet the way
`test_relink_command` does. Both are recorded because both are the same shape as the trap that has now
fired twelve times: a test harness is an instrument too.

**§129.7 — the state.** 109 tests green across the eight modules that touch the resolver and the
write path; `manage.py check` clean; `makemigrations --check` "No changes detected"; **nothing applied to
the dev DB** (2,914 `Ep2Entry`, 0 `Ep2EntryAlias`). The `stub` lane needs one word to run (Ari's `--apply`);
the `article` lane needs the text ruling in §129.4 first. After that, **D112** — the `substance`
brief, which now has the alias table it needs and the same text question to answer twice over.

## §130 — D111.2 as built: the text ruling, and the stub lane applied (2026-12-19)

**§130.1 — the ruling, and it is implemented as a ruling.** Ari's answer, verbatim: **"The corpus text
wins."** So `entry_alias_service` grew a `text_rule`, and `TEXT_RULES` in the command gives the `article`
lane `"corpus"` and the `stub` lane `"keep"`. It is deliberately *not* a rule in the service: it applies
only when the two texts are demonstrably **one text** (`one_text` — their first 40 normalised characters
agree), because a ruling about which of one text's variants wins is not a ruling about which of two designs
is real. So:

* two variants of one text → the corpus's text becomes the design's text, and the text the survivor
  stated is kept under `system["supersededDescription"]`, so the ruling is reversible and nothing is
  destroyed;
* two designs → still **refused**, exactly as before.

**§130.2 — the measurement that corrected §129.4.** The corpus's text is stored twice: flattened into
`description` and as HTML under `system["description"]`. The flattening can break a word — `<p>Y<span
class="fontstyle0">our infection` flattens to "Y our infection" — so `corpus_text()` prefers the HTML copy and
the comparison is made against the cleaner one. Measured on all five pairs that way: `Beast` and `Haunter`
are prefixes of one another (588/188 and 915/474 chars), and `Architect`, `Stranger` and `Xenomorph` agree
until char **216**, **136** and **365** and then diverge (978/577, 815/357, 1409/1000). So they are **two
variants of one text**, not one text at two lengths — which is the correction now standing in §129.4.

**§130.3 — the stub lane applied to the dev DB** (Ari's word, 2026-12-19): **11 pairs merged, 0
skipped**; 2,914 `Ep2Entry` → **2,903**, `Ep2EntryAlias` **0 → 11**, every alias resolving to its survivor,
and a re-run reporting **0 pairs** (the pair no longer exists — D111's honest statement, now measured).
The invariant D103 established holds: **all sixteen premade characters' document digests are identical
before and after** (`d111_2_digests.py`; `premade:dante` `270c4d5a5c828e7f` on both sides), because a merge
changes the *link*, not the content any sheet serves.

**§130.4 — the drills.** `one_text` forced to always be true fails the safety pin (two designs would
merge); forced to always be false fails the ruling pin (the corpus's text would not win). Restored
byte-identical (`cmp`) both times, the module green after each.

**§130.5 — what is left in this lane.** The `article` lane's five pairs are now **applicable** — they
were refused only on the text question, and that question has an answer — so `merge_design_pairs --rule
article --apply` is one word away, and it will change five designs' text and move five ids into the alias
table. It has **not** been applied to the dev DB: Ari's word covered the stub lane's apply, and a lane is
applied on its own word. After that, **D112** — the `substance` brief, which has the same text question to
answer once more, now with the alias table and the text rule already in place.

## §131 — D113 as built: two real defects on the surface (2026-12-19)

Ari's instruction, verbatim: *"lets resolve any final issues for the next surface pass"*, and then, asked
which work first: **the real defects, not the styling**. Two were on the list, and both turned out to be
worse than "a cosmetic issue" — each was a thing that did not work at all.

**§131.1 — the roster's aptitude template never applied.** The binding that copies an aptitude
template's six numbers into the sheet's six fields was pasted into `character_roster.html` **inside
`{% block title %}`**. `<title>` is RCDATA, so the markup there is *text*: the script was inert, and the
roster's select had never filled anything. Worse, the census and dossier question cards render the same
select and carried **no binding at all** — the copy was in the wrong place *and* missing where it was
needed.

So the binding moved to one file, `static/spacemarches/spacemarches-aptitude-template.js`, loaded once by
`base_spacemarches.html`, and both template copies are gone. The walk (st_probe, the roster): choosing
**"facilitator"** wrote `cog=15, int=15, ref=10, sav=20, som=10, wil=20` into the six inputs, where before
the change the select was a control that did nothing and the row read `cog=25, ref=15, sav=15, som=15,
wil=10`.

**§131.2 — the sheet page scrolled sideways.** Measured in the browser at a **312px** viewport:
`scrollWidth` **476** — the page was 164px wider than the window. Three causes, all one cause: **a flex
row that never wraps**:

* the erratum form (D94) — a nowrap row of `5.5rem + 11rem + button` = 342px;
* the sheet's line rows — the label span and the actions span, neither able to shrink (a flex item's
  default `min-width: auto`), so the row reached x=422;
* the header's `.sm-brand` — `white-space: nowrap` at 347px, wider than the viewport itself.

The fixes: `flex-wrap: wrap` on the rows, `min-width: 0` + `overflow-wrap: anywhere` on the label spans
(as the new `.sm-wrap` primitive, not as inline style — see §131.4), and in the `max-width: 720px` media
query the brand may wrap and the header's two halves stack.

**§131.3 — the sweep, after.** At a 312px viewport, `scrollWidth` now equals the viewport on every
surface walked: the sheet page 476 → **312**, the roster 360 → **312**, Dante's hub 360 → **312**, the
dossier list 360 → **312**, the compendium 406 → **312**, and the census, the life-path index and the
character review already at 312.

**§131.4 — the house ratchet caught me.** Adding the shrink to the label spans as inline styles
raised the inline-style debt from **1,432 to 1,435** — and `test_display_consistency` failed it. That is
the ratchet doing its job on the slice that was fixing something else. The three spans took a **class**
instead, and the theme grew one primitive:

```css
.sm-wrap { min-width: 0; overflow-wrap: anywhere; }
```

**§131.5 — the new ratchet.** `NOWRAP_ROW_BUDGET = 27` counts the style attributes that declare a
row flex container with neither `flex-wrap` nor `flex-direction: column`. It is a **proxy**, and the pin
says so: a nowrap row of short items is harmless, so the ratchet does not claim to measure an overflow —
it claims that the class of row which *can* overflow is not growing, and that the measurement which does
count is a browser's. `dossier_sheet_embed.html` carries **zero** of them, pinned separately. The drill:
putting one nowrap row back fails the ratchet pin by name.

**§131.6 — the pins.** Six new ones in `test_aptitude_template_binding.py`, and they are about
*where* code lives rather than what it computes: the base loads the binding from a file, before
`</body>`; the file the base asks for exists; the binding names the six aptitudes and the marker; **no
template carries a copy of it**; **no page title carries markup** (the class the roster's defect belonged
to); and the three surfaces that offer the select are still the three that offer it. The drills: a script
put back inside a title fails the title sweep, and a pasted copy of the binding fails the copy ban. Both
restored byte-identical (`cmp`).

**§131.7 — a measurement trap, recorded.** The browser cached the theme stylesheet, so the first
"after" measurement was the *before* one: `scrollWidth` 476 with the fix already on disk. The stylesheet
has to be swapped in the page before the page is measured, or the measurement is of the old sheet. This is
the fourteenth time an instrument's answer was not the system's behaviour, and the second time this month
that the *measuring setup* was the thing at fault.

Verified: 70 tests green across the five modules that render the templates this slice touched
(test_display_consistency 4, test_aptitude_template_binding 6, test_sheet_embed 42, test_premade_characters
10, test_no_culling 8); `manage.py check` clean; `makemigrations --check` "No changes detected". The
inline-style debt is **1,432**, unchanged.

**Still open, not touched:** the site's other flagged items — `LOGOUT_REDIRECT_URL = "/"`, `CURATE THIS
NODE` not fog-gated (D52), the census and dossier question cards' 533 duplicated lines, `AGENTS.md:388`'s
stale fixture figures, and `sheet_pk`'s misleading name (it holds a character pk). And the lane this
followed is not finished: the `article` merge lane's five pairs are applicable and unapplied (§130.5).

## §132 — D114 as built: what the whole-tree gate found (2026-12-19)

Ari's answer to *"how do the 26 unpushed commits get verified before a push?"* was **one full-suite run,
then push**. The run was the first whole-tree run since `224fe5f`, and it came back **red**.

**§132.1 — the run.** Parallel: **2,350 tests in 81.776s — FAILED (failures=71, skipped=1, expected
failures=1)**. Serial: **2,350 tests in 862.030s — FAILED (failures=71, skipped=1, expected failures=1)**.
The same 71 both ways, so they were the tree's behaviour and not an artefact of the parallel run. The count
is **2,350**: the 2,296 at `224fe5f` plus the 54 pins D105–D113 added.

**§132.2 — seventy of the seventy-one were D110.** `ContentKind` made the vocabulary a **table** (D110),
and the sheet's renderer and the document converter read it — `sheet_render_service._readouts` asks
`collection_sections()` for a heading, `sheet_entry_service._readouts` asks `kind_by_collection()` for a
kind. Nine test classes were written when the renderer was a function of the document alone, and they were
`SimpleTestCase`s — *database queries to 'default' are not allowed in SimpleTestCase subclasses*. The
failures were `DatabaseOperationForbidden`, not a wrong answer: the renderer produced the right thing, in a
place the test was not allowed to ask.

**§132.3 — and one was D111.** `resolve_entries` looks the ids up in one query and, since D111, the
aliases in a second. The pin that said *one query* was never revised — it lives in the module that owns
the resolver, and that module's own run never asked the question the pin was asking. A pin is only ever run
by the module that owns it; the aggregate is the only thing that sees one slice's effect on another slice's
pin, which is exactly what the gate is for.

**§132.4 — the decision, and the alternative.** The vocabulary **stays a table**. That is D110's ruling
(§121–§122) and it is what makes an admin able to fix a heading or a label without a deploy; a
constant beside the table would give that back and put the two copies back where D110 found them. The
consequence is that **the renderer is no longer a database-free function**, so the nine classes are
`TestCase`s now — `test_sheet_render` (7), `test_sheet_render_equivalence` (1), `test_sheet_entries`'s
`SheetConversionTests` (1). The alternative considered and rejected: a constant in the service that the
migration seeds the table from, which would have kept the renderer pure and made the table a mirror the
admin could edit without anything changing. That is a lie wearing a table's clothes.

The price is the suite: the serial run went from **862s to 1,033s**, because sixty-four tests now wrap
in a transaction each. That is what the database-backed classes cost, and it is the honest price — the
alternative is a renderer that reads a table nobody can change without a deploy.

**§132.5 — the pin, revised in place.** `test_many_references_are_one_query` is now
`test_many_references_are_batched`: the count is compared against itself at two sizes — the way
`WholeSheetWriteQueryTests` does it — and the number (two) is pinned beside it. The intent is the *shape*
of the answer, not a number: twenty references must not ask twenty times. A count that moves silently is how
this pin broke in the first place.

**§132.6 — what the gate did not find.** Everything else: the merge lane (D111–D111.2), the surface
defects (D113), the content lane and the naming lane are all green in the aggregate. The two findings are
both **the tree's** and both are now fixed.

**§132.7 — what this says about the way we verify.** Every slice since `224fe5f` was verified by its own
modules — 109, 110, 70 green — and every one of those numbers was true. What none of them could see was
that D110 had made the renderer need a database and D111 had made the resolver cost a second query. The
modules that *own* the affected code were green; the modules that *use* it were never run. A module-level
run answers "is this slice's own code correct"; only the aggregate answers "does the tree hold together",
and the aggregate is the thing that gates a push.

Verified: parallel **2,350 tests in 94.516s, OK (skipped=1, expected failures=1)**, exit 0; serial **2,350 tests in 1,033.139s, OK (skipped=1, expected failures=1)**, exit 0; `manage.py check` clean; `makemigrations --check` "No changes
detected". The three modules that were red: **82 tests, OK**.

**Still open, not touched:** the `article` merge lane's five pairs are applicable and unapplied (§130.5),
and D108 — the `pointBuy.config` the vendored components require — is the next slice.
## §133 — D108 as built: the config the vendored components require (2026-12-20)

**§133.1 — what the bundle actually requires.** Read out of `meshnet-embed.js`: the component's model
declares `config: gU.ref` — a **required** reference to a `PointBuyConfig`, not an optional block. That
model's own defaults are the whole of the point-buy economics: `currency {cp: 20, mp: 6, gp: 20}`,
`activeSkills {base: 400, cost: {amount: 5, currency: 1}}`, `aptitudes {base: 90, cost: {1, 1}}`,
`flex {base: 1, cost: {1, 2}}`, `knowSkills {base: 250}`, `languages {base: 2, cost: {1, 1}}`,
`reputations {base: 100, cost: {5, 1}}`, `sleights {base: 0, cost: {1, 1}}`,
`specializations {base: 0, cost: {1, 1}}`, `maxEgoTraitCurrencyBonus 6`,
`maxMorphTraitCurrencyBonus 6`; a cost's `currency` is an index into `{MorphPoints: 'mp',
GearPoints: 'gp', RezPoints: 'rp', CustomizationPoints: 'cp', Credits}` with MorphPoints at 1.
**`meshnet-stats.js` declares the same model**, so the hub's stats readout was gated on the same
absent key: one config reaches both components or neither.

**§133.2 — our documents carried the wrong thing, not nothing.** Measured before this slice: the
premades' fixture states `pointBuy.config = {}` (all sixteen, `fixtures/ep2e_premade_characters.json`),
and the export path wrote `{canDefault, trackMentalHealth, trackRezPoints, useThreatPool}` — those four
are the bundle's **`EgoDesign`** model's fields, read under a key the point-buy model never looks at.
So the key was present-and-wrong in one path and empty in the other, and both shapes fail the same
model: `{}` leaves the ref with no block to read, and the four flags leave a config object with no
`base` anywhere in it. D107 was right that the guard had to exist; the premise that the key was simply
missing was the part that was wrong.

**§133.3 — the config is the server's to state.** `spacemarches/services/point_buy_config_service.py`
(new): `POINT_BUY_CONFIG` (the model's defaults, above), `point_buy_config()` (a deep copy, so no
caller can mutate the ruleset), and `config_for(point_buy)` — **a config that does not carry the
currency block is not a point-buy config**, so the server's replaces it; one that does carry it is left
alone. That single rule is what retires the four ego flags. It is applied on **both live paths**: the
read path (`sheet_embed_service._point_buy_to_meshnet`), so a record saved before this slice mounts too
and **no data migration is needed**, and the two write sites in `character_sync_service` (the export
builder and `ensure_valid_point_buy_payload`).

**§133.4 — the guard became the declaration (D107 revised in place).** With the server stating the
config, `views._document_can_mount_the_sheet_component`'s question is no longer about one key: it is
`not hydratable_violations(document)`. The declaration names everything the component reads, and since
this slice it names the config too, so the guard now asks the contract's question — and what is left
for it to refuse is a document that is *malformed* rather than merely old. Both D107 pins are revised
with a dated note rather than deleted: the "cannot mount" fixture is now a document the declaration
refuses (an aptitude the summary cannot read, which the component would render as NaN) and it still
ships no bundle; the "can mount" pin needs no saved config any more, because the server states one for
every record.

**§133.5 — the contract gained the block, and a green contract pin is not a live mount.**
`fixtures/meshnet_document_contract.json` gains `pointBuy_config` (11 `required` fields,
`currency_keys` `[cp, mp, gp]`, 7 `cost_blocks`, `base_only_blocks` `[knowSkills]`, 2 `bonus_keys`),
and `contract_support._config_problems` checks it: presence, the eleven fields, the currency keys
**present and 1..99**, per cost block a `base >= 0`, a `cost.amount >= 1` and a `cost.currency` index
in 1..9, `knowSkills` base-only, and both bonuses a count `>= 0`. This is the **fifteenth** instance of
the standing lesson: `docs/meshnet-embed-contract.md` enumerated three known drifts and the config was
a fourth it never mentioned, so the contract pin stayed green while every sheet page shipped 2.9MB of
JavaScript that could not start. A declaration cannot catch what it does not name — which is why
§133.7 measures the surface and not the fixture.

**§133.6 — the pins.** `spacemarches/test_point_buy_config.py` (new, **17** in five classes): the
config's numbers and its copy semantics; the ego flags replaced and a real config kept; the document
handed to the component; the contract holding the block; the export path; and the sixteen premades —
every one hydratable, every one given the config. A pin caught one gap while it was being written: the
currency check first asserted the keys and not the values.

**§133.7 — walked, both mounts.** On :8812 (the working tree), as `st_probe`, on Dante's sheet:
`#meshnet-sheet` reaches **`data-meshnet="ready"`** with **1,070 elements** rendered and **no console
errors** (the `could not mount TypeError: Cannot read properties of undefined (reading 'nodes')` is
gone), and the component renders its own **36 controls** — 10 step `Select`s, the step buttons, Toggle
Steps / Toggle Summary / Configure, and its **"Saved"** indicator, which is the save wiring the failed
constructor never reached. On Dante's hub, `#meshnet-stats` also reaches **`ready`** (176 elements,
the config in its payload) — and the readout **still shows the same 13 `???`** (10 skills, 3 ego
traits) recorded in §99, because that component names nothing from our payload. **D108 fixed the
mount; it did not fix the readout**, and the two must not be read as one.

**§133.8 — what is still open.** The `article` merge lane's five pairs (§130.5). The stats readout's
13 `???` (§99.2 — the decision there is unchanged, and it can now be measured against a component that
actually mounts). Ari's autosave failure: the mount threw inside the component's constructor, so the
save wiring could not have existed on the page he tried — that is a hypothesis with a mechanism, and
the POST status from the live server is the one thing no local measurement covers.

Verified: **117 tests across five modules, OK** (`test_point_buy_config` 17, `test_sheet_embed` 42,
`test_premade_characters`, `test_sheet_document_schema`, `test_hub_surface`); `manage.py check` clean;
`makemigrations --check` "No changes detected"; the **16 premade document digests unchanged** — 0 of
16 differ from the post-D111.2 run (`d111_2_digests.py`), because the config is injected on the
component path and `live_document_of` stores what it always stored.
## §134 — D108.1 as built: the fixture that claimed to be normalized (2026-12-20)

**§134.1 — the gate found it, and only the gate could have.** The whole-tree run before the push came
back **FAILED (failures=4)**, all four in `spacemarches.test_sheet_timeline` — a module D108 never
touched, and one no slice-level run would have reached. §132.7's lesson landed on schedule: the module
that *owns* the changed code was green, and the module that *uses* it was not run.

**§134.2 — what actually broke.** `full_document()` is the fixture the "nothing changed" pins start
from: a document "already normalized", so that saving it reports no changes. D108 made the point-buy
config the **nineteenth** of the normalizer's schema defaults — `ensure_valid_point_buy_payload` now
writes `config_for(pb)` on every write — and the fixture still stated `"config": {}`, which is the shape
the export wrote *before* D108. So the first save of an untouched sheet reported `pointBuy.config`
changed, and `test_the_state_carries_its_own_account_of_the_change` found `pointBuy.config` sorted ahead
of `pointBuy.flexPoints` in the change list.

**§134.3 — the fixture states the server's config, not a copy of it.** `full_document()` now sets
`"config": point_buy_config()` — the same statement the normalizer makes, taken from the service that
owns it. Hard-coding the eleven blocks would have made a pin about *nothing changing* go stale the
moment the ruleset moved; asking the server what it states cannot. The four pins are otherwise
untouched: the rule they assert is the same, and the premise it rests on is now true.

**§134.4 — the alternative, and why not.** The other repair was to stop storing the config at all: drop
a config equal to the server's own default on the way in, so storage never holds a copy of a ruleset
constant. Rejected, because the shape `ensure_valid_point_buy_payload` produces **is the export
document** — MeshNet's own `PointBuyExported`, whose model requires the config — and the same function
feeds the export path. A stored document without a config would be an invalid export document, and the
export path would have to re-inject what the storage path had just removed. A stored sheet also keeps
the economics it was built under when the ruleset moves, which `config_for` already respects.

**§134.5 — what this costs, stated plainly.** One true report per record, once. The first save after
D108 reports `pointBuy.config` changed, exactly as the first save of a legacy record reports the other
eighteen defaults — which `full_document`'s own docstring already says is "true and worth seeing". It is
a real content change (the four `EgoDesign` flags replaced by the config) and it stops after that save.

Verified: parallel **2,367 tests in 142.052s, OK (skipped=1, expected failures=1)**, exit 0; serial
**2,367 tests in 550.888s, OK (skipped=1, expected failures=1)**, exit 0, from a frozen tree;
`spacemarches.test_sheet_timeline` **24 tests, OK** on its own before the aggregate.
## §135 — D115 brief: errata as a compendium version, and where the sheet's own history lives (2026-12-20)

### §135.1 — the ruling, in the user's words

Asked 2026-12-20, after D108 was promoted, whether one sheet carrying a point-buy builder, a line
editor and an errata form was the right shape. Ari:

1. **"Errata is specifically regarding compendium data across game version. Multiple character sheet
   revisions should be part of the timeline tracking/forks."**
2. **"We should do a foundry-like system, where adding to a sheet adds the current 'active' instance.
   Thus it will pull the most recent errata, but will not override old sheets."**
3. **"I think they are better suited to be instruments? Multiple ways to initilize/alter the same
   sheet?/Character timeline?"**
4. On the four questions this brief asks: **"Replace (using a similar timeline tracking for the
   compendium data)"**; **"A line records version id"**; **"An optional upgrade makes sense."**;
   **"Staff/ST on the compendium entry page."**

### §135.2 — what that splits, and what D94 ran together

D94 (`5d28960`, §113) built the erratum as a **version of a sheet line**: `SheetEntryRevision(entry FK,
version, snapshot, note, author)`. That is the wrong owner for the fact. There are three axes here and
D94 put the compendium's on the character's:

| Axis | Owner | What it is | State measured 2026-12-20 |
| --- | --- | --- | --- |
| **Version** | the compendium (`Ep2Entry`) | what the book says, across printings; one version active | **nothing exists** |
| **State** | the sheet (`SheetRevision`) + the timeline (`DossierTimelineEvent`) | what this character's sheet has been, and where it forked | 29 states, 28 with a diff; **0** timeline events, **0** forks |
| **Copy** | the line (`SheetEntry.payload`) | the value the line took when it was added | the copy exists; which version it came from does not |

### §135.3 — what the request assumed that is not true

1. **"Adding adds the current active instance" — the copy is already there.** `SheetEntry.payload`
   holds the line's own value (line 4033: `{"design": {"uid": "ep-crb:actioneer"}}`). What is missing
   is not the copy but **which version it copied**.
2. **`SheetEntry.provenance` is not provenance of content.** It holds `{half, container, shape, key}`
   — *where the line sits in the document*. The name is a misnomer, and it is why "a line records
   version id" needs a home rather than an existing one.
3. **The compendium has no version vocabulary at all.** Across 2,903 `Ep2Entry` rows, `system` carries
   no version, printing, edition or errata key (the only near-hits are gear properties: `blueprint`
   611, `fabPrintDuration` 250). The only anchor is the human citation: `reference` =
   `"Eclipse Phase Second Edition p. 322"`.
4. **The sheet's history already exists and is already separate.** `SheetRevision` has 29 rows with
   `character / revision / from_revision / document / changes / saved_by`, and `DossierTimelineEvent`
   already carries `KIND_FORK`, `parent` and `revision`. So "sheet revisions belong to the timeline
   and the forks" is **wiring, not a new model** — `from_revision` has never been used and no timeline
   event has ever been written.
5. **The errata surface destroys its own history.** `write_sheet` replaces a sheet's rows wholesale
   (`sheet.entries.all().delete()` then `bulk_create`) and `SheetEntryRevision.entry` is `CASCADE` —
   measured with a throwaway test: **`revisions = 1` before a document save, `0` after**. So the
   builder's own save silently destroys every erratum. `SheetEntryRevision` is the **only** FK to
   `SheetEntry`, so retiring it (below) removes the defect rather than patching around it.
6. **The panels are not instruments.** They are inline forms on the sheet page, which is the drift the
   hub plan's own line names: *"No new write paths. Instruments keep their existing endpoints; the hub
   links to them."* (`docs/hub-page-plan.md`).

### §135.4 — the material this lands on (measured 2026-12-20)

Ari pointed at `C:\Users\ariwi\Projects\SpellSage ep2e data files` — two OpenDocument spreadsheets,
**dated in their filenames**, which is the version axis as a real artefact:

- `Traits - 2E (All 2026-03-18).ods` — 4 sheets (`All` 187 rows, `Core` 96, `CO` 93, `About`).
  Columns: `Positive Traits | Trait Type | Complexity/GP | Source | Requires | Description`.
- `Wares - 2E (All 2026-10-27).ods` — 7 sheets (`All` 154, `Core` 126, `CO` 52, `Flex` 9, `M&S` 3,
  `Duplicates` 5, `About`). Columns: `AUGMENTATIONS | Ware Type | Complexity/GP | Source | Description`.

What they measure, and why they matter to this brief:

- **They are a cleaned view of content we already have, not new content.** 175 of 187 trait names and
  151 of 154 ware names are already `Ep2Entry.name`; nearly every "new" one is a section heading
  ('Negative Traits', 'STANDARD AUGMENTATIONS', 'Weapon AUGMENTATIONS'). **So the version axis has a
  concrete first instance: a later, cleaned snapshot of the same rows.**
- **They carry the cost vocabulary the customs brief measured as missing.** §116 found no cost field
  and five `system` keys doing the job (`complexity` 1,209 rows, `cost` 115, `points` 69,
  `flexPoints` 5). Here it is one column — `Complexity/GP` — with the whole vocabulary in it:
  `1/2/3`, `2/4`, `Min/1`, `Maj/3`, `Mod/R/2`. **Adjacent to this brief; §116's question, not this
  one's.**
- **They carry the citation as a column** (`Source` = `Core 072`, `CO 134`, `Flexbot 009`, `M&S 013`)
  — the same book+page anchor `Ep2Entry.reference` already holds.
- **`Requires` / `Restricted To`** names a dependency the schema has no column for ('Biomorphs',
  'Synthmorphs') — the same shape the sub-strain bundle's "requires negative traits" needs (§21).
- **A `Duplicates` sheet, written by hand.** Five rows: `Convertible Form` (CO 131 / Flexbot 009),
  `Oozeware` (CO 131 / Flexbot 009), `Hypermesh Link` (CO 129 / M&S 013), `Multi-Ego Controls`
  (CO 129 / M&S 013). That is the duplicate-label class (D104's 'Meme Fame', §127.1's 783 clusters)
  with a human answer already attached: **one design, two printings.** Adjacent; it informs the alias
  table's use, not this brief's model.

### §135.5 — the model this brief proposes

1. **A version table for the compendium, mirroring `SheetRevision`.** `Ep2EntryRevision(entry FK →
   `revisions`, version, state, changes, note, author, created_at)`, unique on `(entry, version)`:
   the **state after** the erratum, its diff against the version before, who wrote it and why. That is
   what "using a similar timeline tracking for the compendium data" asks for, and it is the same
   read model the sheet already has — so a compendium entry's history and a character's history are
   the same shape, which is what makes one timeline UI possible later.
2. **Replace, so the entry reads its active version.** The entry's own row is updated to the new
   values and the superseded ones live in the version rows (the pattern D111.2 already uses for merged
   duplicates, `system["supersededDescription"]`, but as rows rather than a key). One read gives the
   active text; the history is a query, not a join.
3. **`SheetEntry` records the version it copied.** A nullable `entry_version` (or the same fact under
   `provenance`, whose name is already wrong) written when a line is added and left alone after —
   which is what makes "it will not override old sheets" checkable rather than merely intended.
4. **An optional upgrade, opt-in.** A line whose `entry_version` is behind the entry's newest version
   can be updated to it, in the line's own surface, by whoever may edit the sheet. The ruling is that
   nothing happens by itself.
5. **The erratum writer is staff/ST on the compendium's entry page** (`views.py:2889`/`:2938` are the
   entry pages today; the pack pages `:3050`/`:3191`/`:3214`). Not the sheet page.
6. **D94's `SheetEntryRevision` retires.** Its one live row — character 59, line 4033,
   `ep-crb:actioneer`, `points 25`, note *"the book says 25"* — is a compendium fact and converts into
   an `Ep2EntryRevision` on that entry. The cascade defect goes with the model.

### §135.6 — the surfaces, after this

- **The sheet page keeps the builder** — the hub plan's "centre of gravity" — and the **errata panel
  leaves it** (the writer is staff/ST on the compendium).
- **The line editor becomes a hub instrument**: a card on the hub with its own endpoint, per the
  plan's "instruments keep their existing endpoints; the hub links to them". That is Ari's #3 read
  aloud: several ways to alter one sheet, each named as an instrument rather than stacked as panels.
- **The character's own history stays where it is** (`SheetRevision`) and gains its **timeline/forks**
  wiring — `DossierTimelineEvent.KIND_FORK`, `parent` and `revision` already exist; nothing writes
  them. That is the second half of Ari's #1, and it is its own slice rather than this one's.

### §135.7 — decisions this brief must not invent

1. **Is a version row the state after the erratum, or the state before it?** `SheetRevision` keeps the
   state the save left behind, so this brief mirrors it — but the compendium's first erratum is the
   one place the difference is visible, so it is worth saying out loud.
2. **Is "active" a flag or simply the newest?** A flag allows a reverted erratum without deleting a
   version; the newest is one fewer column and cannot disagree with itself.
3. **Does an upgrade rewrite the line's payload or only its `entry_version`?** Foundry rewrites the
   copy; relinking alone would leave a line claiming a version it does not hold.
4. **What does a line show when it is behind** — nothing, a marker, or the newer value beside its own?
5. **Does the snapshot import (`--file`/`--corpus`) write versions, or is it still an apply-once
   door?** The two `.ods` files are the case that makes this concrete; the content lane
   (`docs/ep2-content-import.md`) owns that door.
6. **Are the `.ods` files an import source at all**, or only evidence for the shape? They are `.ods`,
   not CSV, and the corpus door projects CSVs — so this is a real question, not a formality.

### §135.8 — what will pin it

- A version written and read back: the entry's text is the new one, the version rows hold both, and
  the count of versions is the count of errata.
- **A line added before an erratum keeps its own number** (the Foundry property), and a line added
  after takes the new one — the same fixture, one erratum between them.
- The upgrade is **opt-in**: nothing changes until it is asked for, and then the payload and the
  recorded version agree.
- The retired model is **gone**, and the old door 404s rather than silently writing a version of a
  line.
- A non-vacuity drill: break the "old sheets are not overridden" rule and watch the pin fail.
## §136 — D115 as built: an erratum is a version of a compendium entry (2026-12-22)

D94 put errata one level down, on a sheet line, and the sheet's own writer deleted those rows
wholesale — measured before this slice: one revision before a builder save, none after. Ari moved the
fact: *"Errata is specifically regarding compendium data across game version. Multiple character
sheet revisions should be part of the timeline tracking/forks."* D115 is the compendium half of that.

### §136.1 — the model

**`Ep2EntryRevision`** (migration **0057**): `entry` FK (`related_name="revisions"`, CASCADE), `version`
(from 1), `state` (JSON — the entry's revisable fields **after** the erratum), `changes` (JSON,
`[{path, op, before, after}]`), `note`, `author`, `created_at`; `Meta.ordering = ["entry_id",
"version"]`; one unique constraint on `(entry, version)`. It is `SheetRevision`'s shape one table
over, so the timeline can read both histories with one reader when D116 wires them.

`REVISABLE_FIELDS = ("name", "description", "reference", "system")` — what a version holds. An id, the
pack, and the visibility flags are not text a book can correct, and a version that could move an entry
between packs would break every reference that names it.

**Replace-on-write** (Ari: *"Replace (using a similar timeline tracking for the compendium data)"*):
`revise_entry` sets the fields and saves, so the entry reads its active text with no join, and appends
the version with the diff against the entry as it stood. A field the caller does not name is left
alone; **an erratum that changes nothing is still a version** — `SheetRevision`'s property, and the
converted row below is exactly that shape.

### §136.2 — the conversion, and the order `makemigrations` chose

The one live `SheetEntryRevision` row (character 59, line 4033, `ep-crb:actioneer`, note *"the book
says 25"*) became version 1 of that entry: `state` = the entry's current revisable fields, `changes` =
`[]`, the note and the author carried over. The number it corrected was a sheet *line's*, which the
compendium does not carry, so the note is what survives — and that is what the page shows: *"No field
changed — the note is the correction."*

**`makemigrations` put `RemoveField(entry)` and `RemoveField(author)` before the `RunPython` it was
generated around** — so the conversion would have read a model with no fields, converted nothing, and
lost the row without saying so. The operations were reordered by hand: create, add the fields, add the
constraint, convert, then remove the old model's fields and the model itself. **The seventeenth
instance of "an instrument's verdict is not the system's behaviour": the generator's output is a
tool's verdict too.** A migration that converts data has to be read, not accepted.

### §136.3 — the door and the trail (walked)

`compendium/<entry_id>/erratum/` → `views.compendium_entry_erratum`. The door is
`roles.runs_the_play_layer` (staff + Storyteller — Ari: *"Staff/ST on the compendium entry page"*), and
the entry is resolved through `visible_ep2_entries_qs` first, so an entry the writer cannot see is a
404 before the door is asked and the two refusals never leak each other's answer; a visible entry the
writer may not correct is a 403; a missing note is a message and no version. The form corrects
**name, description, reference**. `system` is a version field the service accepts and this surface
does not write: it is the export's own payload, and a form that offered it would invite mangling it.

Walked on :8812 as `st_probe`, on `ep-crb:actioneer`:

- the page showed **v1** — `2026-12-22 00:49 · st_probe`, *"the book says 25"*, *"No field changed — the
  note is the correction."* — which is the converted D94 row, read by the new model;
- a correction of the reference recorded **v2**, the entry's own line changed to the corrected text,
  and the trail showed the diff both ways (`reference: … p. 45 → … p. 45 (verified against the
  2026 printing)`);
- a second correction restored it, recording **v3** — the replace works in both directions, and the
  active text is the export's own again.

The dev DB therefore holds **3 versions** on `ep-crb:actioneer` (the conversion plus the walk's pair),
**2,903 `Ep2Entry`** (unchanged — an erratum moves no row), migration head **0057**.

### §136.4 — the display ratchet caught the new markup, and that is the point

The erratum panel was written in the page's inline-style idiom and `test_display_consistency` went
red: **1448 inline `style` attributes against a budget of 1432** (the compendium page 17 → 42, the
sheet page 50 → 41 as D94's panel left it). The fix is the one the pin's own message names: the
primitives. The panel now adds **one** inline attribute (the section's bottom margin, the page's own
idiom), and the total is **1424** — eight below the budget, because a surface left at the same time.

One class was missing and is now in the theme: **`.sm-field`** (`width: 100%`) — the thing four
`style="width: 100%"` attributes were being written for, and the theme is the only stylesheet this page
loads (there is no Bootstrap `form-control` to lean on).

### §136.5 — what D115 deliberately does not do

- **The line side** (D115.1): `SheetEntry.entry_version` recorded when a line is added, the opt-in
  upgrade that rewrites the payload, and the marker that says a line is behind. Nothing on a sheet is
  rewritten by an erratum — the form says so on the page.
- **The surfaces** (D115.2): the line editor as a hub instrument with its own endpoint, and the sheet
  page's centre of gravity left with the builder.
- **The timeline** (D116): `DossierTimelineEvent.KIND_FORK`, `parent` and `revision` still have no
  writer.
- **The snapshot import** (§135.7 #5 and #6): whether `--file`/`--corpus` writes versions, and whether
  the two `.ods` files are an import source at all. The content lane owns that door.
- §135.7 #1–#4 are settled by this slice as confirmed: the version holds the state **after** the
  erratum, "active" is simply **the newest** (no flag to disagree with itself), an upgrade will
  **rewrite the payload** (D115.1), and a behind line will show a marker with the newer value beside
  its own (D115.1).

### §136.6 — what pins it

`test_entry_version.py` (**16**): the service's replace, the diff both ways, a non-revisable field
refused, the no-change version, the snapshot that does not follow a later edit, the door's 403 and 404
and its missing-note refusal, and the trail on the page for the play layer and for a reader.
`test_sheet_errata.py` was rewritten as the retirement's pins (**4**): the model is gone, a line has no
`revisions` collection, the old URL does not reverse, and the sheet page carries no erratum surface
while keeping its editor.
## §137 — D116 brief: the hub renders the record itself (2026-12-22)

### §137.1 — the report

Ari, 2026-12-22, verbatim: *"Unlike the 'editor' page - 'The Record Itself' (as displayed on the
dossier page) shows all the skills as ???, motiviations as '+' and Ego traits as ???. I think the
record display menu is borked"*.

"The record itself" is the hub's stats section (`dossier_hub.html`, the `#meshnet-stats` mount). The
"editor page" that reads correctly is the sheet page, whose component hydrates from the same document
and whose *summary* is server-rendered. So this is not a new fault: it is the readout D93.1 measured
and §99 concluded on from the bundle's source, still open after D108 (which fixed the mount, not the
readout).

### §137.2 — measured: why it cannot name anything

**The `???` is the component's *translated* "unknown".** In `meshnet-stats.js` the literal is a locale
entry — `"WSS1Eg":["???"]` — and the code holds it as a key: `var iue={id:WSS1Eg}` …
`return e.translate(iue)`. The component names a design by resolving its **uid** against a catalogue
baked into the bundle. Our ids are not in it, so it renders "I don't know" — which is why the
readout is *consistent* rather than garbled: it knows it does not know. The `+` on a motivation is the
same thing one level down: the sign is in the data, the text behind it is the failed lookup.

That also retro-explains D93.1's five null attempts: the component reads **ids and a catalogue**, and
we were handing it names in the document it never asked for.

**The names were on our side the whole time.** The two halves of the data sit in two places:

| | carries | Dante |
| --- | --- | --- |
| the **document** (what the component is handed) | uids | `pointBuy.egoTraits = {"trait:ep-crb:36N5dXi28w5OUelK": {"design": {"uid": …}}, …}` |
| the **summary** (what the server renders) | names | `traits = ["Adaptability", "Psi Defense", "Resources"]`, `skills = ["Athletics", "Fray", "Guns", "Interface", "Kinesics", "Melee", "Perceive", "Persuade", "Program", "Research"]` |

That is exactly the 13 `???` of D93.1 — **10 skills + 3 ego traits** — and it holds on Whisper
(`["Psi", "Alien Behavior Disorder"]`, 9 skills) and the Lifepath Probe (14 skills) too.

**The hub has two paths and the owner gets the worse one.** Owner → the vendored component → ids →
`???`. Non-owner → `_stats_embed_payload`'s own cleared fields → real names. The section is read-only
by construction either way: no endpoint, no token, no save path.

### §137.3 — the decision (Ari, 2026-12-22)

**Render our summary on the hub, for everyone.** The component leaves this surface; the sheet page
keeps it, because there it earns its place — its 36 controls and the save wiring are the editor. The
two options not taken, recorded: patching the vendored `meshnet-stats.js` (a real change to a
byte-fingerprinted file, re-applied on every upstream drop), and investigating whether the bundle
accepts an externally supplied catalogue (an investigation with no guarantee).

### §137.4 — what follows from it

- **The hub stops shipping the stats bundle**: 2,314,373 bytes of JavaScript and 246,825 of CSS,
  which is what a record page was loading to render thirteen unknowns.
- **`_stats_embed_assets_available` and `STATS_EMBED_ENTRY` go with the mount** — the hub was their
  only caller — and with them the hub's last dependency on the vendored build.
- **The vendored file and the contract's `mounts.stats` entry stay.** They describe the bundle, not
  our pages, and deleting a vendored artifact is its own decision. What changes is that nothing mounts
  it today.
- **The two surfaces agree.** The hub renders `payload["merged"]` — the same dict the sheet page's
  summary is built from — so a number cannot differ between the page that edits it and the record
  that shows it.

### §137.5 — the pins this revises

`test_hub_surface.HubStatsEmbedTests` (8 pins) asked the mount's side of the question. Revised in
place with a dated note: the mount test **inverts** (the hub must not ship the bundle, the mount div or
the payload script); the attribute and payload-key pins **retire** (there is no mount to carry them);
the document pins become "the hub's payload carries the cleared fields and **no** document"; the
read-only pin keeps its assertion (no `data-sheet-save-api`, no `#meshnet-sheet-csrf`) because that is
the property that matters; the build-availability pin retires — the hub no longer depends on the
build, and the sheet page's own pin covers the fact where it still applies.

`test_premade_skillpack_embed.py` pins the four lifepath `skillPack` designs on the document. Its
accessor moves to the **sheet page's** `component_payload`, which is where a document still goes: the
fact under test is unchanged, only the surface that hands it out.

### §137.6 — what will pin D116

- The owner's hub renders the summary's **names** (`Adaptability`, `Athletics`) and contains **no**
  `???`.
- A non-owner of a protected sheet renders the same names, and no document.
- The page ships **no** `meshnet-stats.js`, no `id="meshnet-stats"` and no
  `id="meshnet-stats-payload"`.
- The payload has **no** `document` key, and the section is still the record: the identity, the
  cleared fields, and the link to the sheet page where it is edited.
- A sheet with no summary numbers still renders the section rather than vanishing.

### §137.7 — deliberately not built, and the numbering

- **Not built**: the bundle patch, the catalogue hook, and any change to the sheet page's component.
- **The timeline/forks wiring moves to D117.** The plan had it as D116 (§136.5); this fix was decided
  first, so it takes the number and the plan moves down one. `DossierTimelineEvent.KIND_FORK`,
  `parent` and `revision` still have no writer.
- **D115.1 and D115.2** (the line side, then the surfaces) are unchanged and still ahead.
## §138 — D116 as built: the hub renders the record itself (2026-12-22)

Ari reported the readout, and the brief (§137) measured it: the hub's stats section handed the
sheet's owner the vendored stats component, which names a design by resolving its uid against a
catalogue baked into the bundle — our ids are not in it, so it drew its own translated "unknown"
(`WSS1Eg` → `"???"`) for every skill and ego trait, while the names sat in the summary beside it. Ari's
ruling: *"Render our summary on the hub."*

### §138.1 — what changed

- **`_stats_embed_payload` returns the cleared summary and nothing else**: `fields` (`payload["merged"]`,
  the same dict the sheet page's own summary is built from) and `source_label`. The `document`,
  `editable` and the `hydratable` test are gone with the component.
- **`dossier_hub.html` renders those fields for every viewer**, owner included: one rendering, one
  source. The mount div, the payload script, the `.meshnet-stats-mount` rules and the two asset tags
  are gone.
- **`_stats_embed_assets_available` and `STATS_EMBED_ENTRY` are gone** — the hub was their only
  reader — and with them the hub's last dependency on the vendored build. The hub's `sheet_embed_app_url`
  and `stats_sheet_id` went the same way: the mount was what read them.
- **The vendored `meshnet-stats.js`/`.css` and the contract fixture's `mounts.stats` entry stay.** They
  describe the bundle, not our pages, and deleting a vendored artifact is its own decision. What is
  true now is that nothing mounts it.

### §138.2 — walked

:8812, `/spacemarches/dossier/dante/` as `st_probe` (Dante's owner), the page Ari reported on:

- `SKILLS` → *Athletics · Fray · Guns · Interface · Kinesics · Melee · Perceive · Persuade ·
  Program · Research* (the ten the component drew as `???`);
- `TRAITS` → *Adaptability · Psi Defense · Resources* (the three it drew as `???`);
- `MOTIVATIONS` → *+ Support: Enjoy Life · + Support: Science · + Support: Venusian Interests* (the
  `+` with its text back);
- `REPUTATIONS` `@-rep 25 i-rep 25 r-rep 50`, `LANGUAGES` *English · Mandarin · Spanish*, `GEAR` fifteen
  named items, `SKILL_PACKS` *background Freelancer / career Genehacker*;
- **zero `???` on the page**, and **no `meshnet-stats.js`** in it either.

The sheet page still ships the sheet component unchanged — its 36 controls and its save wiring are the
editor, and D108's mount fix is what makes them reachable.

### §138.3 — the pins

`test_hub_surface.HubStatsEmbedTests` was revised in place (dated note in the class docstring): eight
pins became six — the mount test **inverts** (no bundle, no mount div, no payload script), the
payload pin asks the new shape, a new pin asks the names and asserts no `???`, the non-owner pin asks
the same rendering plus the read-only property, and the no-numbers pin keeps the section. Two pins
**retired** because their subject is gone rather than changed: the stats host's attribute list and the
deployment-without-the-build case — nothing mounts the stats bundle now, so nothing can fail to mount
it. `test_premade_skillpack_embed.py`'s accessor moved to the sheet page's `component_payload`: the
fact (the four embedded `skillPack` designs reach the document) is unchanged, only the surface that
hands it out.

**Verified:** 156 green across ten modules (`test_hub_surface`, `test_premade_skillpack_embed`,
`test_copy_pass`, `test_display_consistency`, `test_sheet_embed`, `test_point_buy_config`,
`test_dossier_hub`, `test_dossier_review`, `test_premade_characters`, `test_sheet_document_schema`);
`manage.py check` clean; the walk above. The hub also stops loading 2,314,373 bytes of JavaScript and
246,825 of CSS.

### §138.4 — what D116 deliberately does not do

- **Not built**: patching the vendored bundle, and the catalogue-hook investigation. Both stay open
  as recorded options (§137.3) — the component is still shipped and still cannot name our ids, which
  matters only if something mounts it again.
- **The sheet page's component is untouched.**
- **The timeline/forks wiring is D117** (§137.7); **D115.1 and D115.2** are unchanged and still ahead.
## §139 — D115.1 brief: what a line records, and what it copies (2026-12-22)

### §139.1 — what this slice is

§136.5 names it: **the line side** of D115. Ari's answers already fix the shape — *"A line records
version id"*, *"An optional upgrade makes sense"*, and §135.7 #3, that an upgrade **rewrites the
line's payload** rather than relinking alone. §135.7 #4 fixes the display: a line that is behind shows a
marker with the newer value beside its own.

So the slice is: `SheetEntry.entry_version`, the rule that sets it, the opt-in upgrade, and the marker.

### §139.2 — measured first, because it changes the design

| measured on the dev DB | |
| --- | --- |
| stored lines | 770 (540 linked) |
| top-level payload keys | `design` 558, `points` 436, `type` 163, `name` 116, `skills` 64, `isTracked` 53, `spentFavors` 52, `cause`/`supportCause`/`goals` 45–46, `text` 45, `description` 45 |
| payloads that carry **text** | 206 — `aptitude`+`name` 105, `motivation`+`description` 45, `language`+`text` 44, `gear`+`name` 8, `skill`+`name` 2, `trait`+`name` 1, `gear`+`text` 1 |
| **of the 540 linked lines, how many carry text** | **0** |
| entries that have any version | 1 (`ep-crb:actioneer`, D115's) |

**A linked line carries a reference, not text.** Every text-carrying payload belongs to an *unlinked*
hand line, which has no entry and therefore nothing to be behind. Which means:

1. **A version column alone compares nothing.** `entry_version < version_of(entry)` is false for every
   line in the database today, and would stay false however many errata land.
2. **"Foundry-like" is not what we do today.** Ari: *"adding to a sheet adds the current 'active'
   instance. Thus it will pull the most recent errata, but will not override old sheets."* A line that
   holds a reference is read **through the table** (D90/D91), so an erratum reaches every sheet
   immediately — the opposite of "will not override old sheets". The behaviour he described needs the
   line to hold a **copy**, which is also what #3 already implies.
3. **The pre-D115 lines are the asymmetry, and it cannot be repaired by copying.** D115's "replace"
   overwrote the entry's text in place; the pre-erratum text survives only inside the version's
   `changes` diff, not as a state a reader can render. There is nothing to pin them *to*.

### §139.3 — the design this brief proposes

- **`SheetEntry.entry_version`** — `PositiveIntegerField(default=0)`, migration **0058**. `0` is "no
  copy taken" (the export's own text, or a hand line that names nobody). It is **not** in
  `ROW_FIELDS`, so it does not enter the document, the exports or the premade digests.
- **The copy is the entry's `name`, and the version is stamped when the copy is taken.** One rule, and
  it is checkable: an add stamps it, a relink does not (a relink attaches an entry to a line that
  already had a payload and changes no text — stamping there would report a stale line as current,
  which is the lie the marker exists to prevent), and an upgrade stamps it.
- **The marker fires when `version_of(entry) > entry_version`** — the entry has a version the line did
  not take — and shows the entry's active name beside the line's own.
- **The upgrade is opt-in, owner-only, and goes through `_hand_write`**, so it advances the sheet's
  revision and records the change like any other edit to the record. It writes the entry's active name
  into the payload and stamps the version.
- **The existing 540 linked lines are stamped with their entry's current version and nothing else.**
  No payload is touched (so the sixteen premade document digests stay identical — the checkable
  invariant), and every future erratum makes them *behind* rather than silently overridden. This is
  the closest thing to "will not override old sheets" that the data still allows, and it is a
  decision rather than a derivation: the alternative is to leave them unpinned and let errata reach
  them live.

### §139.4 — the question this brief puts to Ari

**What does a line copy?** The name only (what a sheet shows, and what a rename erratum changes) or the
name and the entry's `description` as well (the full display text, at ~770 copies of a paragraph in the
documents)? The recommendation is **the name only**: a description erratum changes nothing a sheet
displays, and copying it would put book prose into every exported document.

**And do the 540 existing lines get stamped?** The recommendation is yes — stamped, not rewritten.

### §139.5 — what will pin it

- A line added now records the entry's current version and carries its name.
- A relink leaves the recorded version alone; an upgrade moves it, and the payload's name with it.
- A line whose entry gained a version after it was added reads as **behind**, and the surface shows the
  entry's active name beside the line's own.
- **The sixteen premade document digests are unchanged** by the stamp — `entry_version` is not a row
  field — which is the pin that says the copy did not leak into the document.
- A non-owner cannot upgrade a line (403), and the upgrade advances the sheet's revision.
- Non-vacuity: break the "a relink does not stamp" rule and watch the marker pin fail.

### §139.6 — deliberately not built

- **D115.2**: the line editor as a hub instrument with its own endpoint; the marker and the upgrade
  button live in the sheet page's existing line list for now.
- **D117**: the timeline/forks wiring.
- **Copying `system`**: an erratum that changes a cost does not move a line's `points` — what a
  character spent is the character's fact, not the book's.
## §140 — D115.1 as built: a line records the version it copied (2026-12-22)

### §140.1 — what changed

- **`SheetEntry.entry_version`** — `PositiveIntegerField(default=0)`, migration **0058**. `0` is "no
  copy taken". It is not a `ROW_FIELDS` member, so it never enters a document, an export or a digest.
- **`entry_version_service` gains the line side**: `NAME_COPY_KEY`, `name_copy(entry)`,
  `stamp_for(entry)`, `name_behind(entry, payload)`.
- **`_store_hand_row` takes the copy and the stamp on a new line only.** The branch is `line.pk is
  None`; an update leaves both alone, because editing a line is not re-issuing it.
- **`upgrade_line(character, request, viewer, line_id)`** — the opt-in upgrade, owner-only, through
  `_hand_write`, so it advances the sheet's revision and records the change like any other write. A
  line that names no entry raises rather than guessing.
- **The surface**: `sheet_lines` returns `behind` (both names and the entry's version) and
  `entry_version`; the sheet page's editor shows the entry's active name beside the line's own and a
  **Take the erratum** button; `dossier_sheet_line_upgrade` and its URL carry the POST.

### §140.2 — the two decisions

Ari, 2026-12-22, on the brief's two questions (§139.4): the copy is **the entry's name and nothing
else**, and the lines that already exist are **stamped with their entry's current version with no
payload rewritten**.

### §140.3 — the marker's rule, sharpened by the copy's shape

§139.3 stated it as `version_of(entry) > entry_version`. Measured against the copy, that is one
condition too loose: a version that moves **only the description** bumps the number and leaves the line
showing exactly the right name, and reporting every such line as behind would put a marker on every
sheet in the app. The rule that shipped compares **what the sheet shows** — the line's copy against the
entry's active name — and `entry_version` is the provenance beside it. The brief's claim was a claim
to be measured; this is the measurement.

### §140.4 — the migration's effect, measured

| | |
| --- | --- |
| lines stamped | **1** of 770 (line 4033 → `ep-crb:actioneer` v3, the only entry with versions) |
| linked lines left at 0 | 539 — their entries have no versions, so there is nothing to take |
| premade document digests | **unmoved** — dante `270c4d5a5c828e7f`, hex `3c4975c7ac15a2e8`, whisper `9e0145d09ce13094` |

### §140.5 — the pins

`spacemarches/test_line_version.py` — **16** new pins, in three groups: the copy and the stamp (a new
line takes the name and the version; a line added after an erratum takes the newer one; a custom line
records no version; an edit leaves both alone; an upgrade moves both; a line naming no entry refuses),
the marker (a rename marks a line behind with both names; a description-only erratum does **not**; an
upgraded line is no longer behind), the invariant and the surface (the stamp never enters the document;
a builder save keeps the copy and resets the version; a non-owner is refused; the upgrade advances the
revision; the owner's page offers the erratum and a stranger's does not).

**Verified:** 211 green across fourteen modules, serial, exit 0; `manage.py check` clean;
`makemigrations --check` "No changes detected" against the hand-written migration. **Non-vacuity:** a
drill made an edit re-take the copy and the version, and the module reported **1 failure** — the pin
that says an edit leaves them alone. The file was restored byte-identical.

**A pin of mine was wrong and the run said so.** `test_a_non_owner_cannot_upgrade_a_line` first
asserted 403 and got **404**: the fixture's sheet is private, and a sheet the viewer may not see is
answered 404 before anyone asks whether they may edit it. The pin now asks both — 403 on a readable
sheet, 404 on a private one — which is the door's real shape.

### §140.6 — the limit a builder save has

`write_sheet` replaces a sheet's rows wholesale (D72), so `entry_version` — a row field — falls back
to 0 on a document save. The **copy survives**, because it round-trips through the document, which is
why the sheet goes on showing what it said; only the provenance is lost. Pinned in both directions
(`test_the_copy_survives_a_builder_save_and_the_version_does_not`) rather than left as a claim. Carrying
the version across a rebuild needs a row-to-row identity the rebuild does not have, and is not this
slice.

### §140.7 — what is not done

- **Not walked in a browser.** The marker is server-rendered text and the pins render the real page for
  the owner and for a stranger, but no browser has been driven through it: the dev database has no line
  that can be behind today (its only versioned entry's line carries no copy, because it was converted
  from a document rather than added by hand). Walking it means adding a line by hand and then renaming
  the entry — two writes on the dev box, next turn.
- **D115.2**: the line editor as a hub instrument with its own endpoint; the marker and the button move
  there. **D117**: the timeline/forks wiring.
## §141 — D116.1 as built: the numbers on the hub, and the marker walked (2026-12-22)

Ari, after D115.1: *"Walk the marker + makesure that traits & skills show their skill numbers.
(Additionally, there is some line cutting on the 'skill packs' line)"*.

### §141.1 — where a skill's number actually is

Measured before touching anything: the hub renders `payload["merged"]`, and its `skills` is a list of
**names**. The number is not in the summary and not in the document either — Dante's
`pointBuy.activeSkills` is `null`, and `knowSkills` is `null`. It is on the **row**: `SheetEntry.points`,
the same column the editor's own number field writes (`Athletics 50`, `Kinesics 35`, and a gear line's
complexity). So the hub joins the summary's names to the sheet's rows **on read** — nothing stored
changes, and the sheet page's summary and the hub's readout stay one fact.

Walked on :8812, Dante's hub:

| row | now |
| --- | --- |
| SKILLS | `Athletics 50 · Fray 50 · Guns 40 · Interface 50 · Kinesics 35 · Melee 40 · Perceive 70 · Persuade 50 · …` |
| GEAR | `Anonymizer 1 · Archive 1 · Armor Vest (Light) 1 · … Fake Ego ID 3 · Medichines 3 · …` |
| TRAITS | `Adaptability · Psi Defense · Resources` — unchanged |

**A trait's row carries no number.** Of Dante's three trait lines, `points` is `None` on all three — a
trait's cost is a different vocabulary (the entry's `system`, the two spellings §116.4 measured: `cost`
115 rows, `complexity` 1,209), and a line with no number of its own is left as its name rather than
given a made-up one. Whether the hub should reach into the entry for a cost is a decision, not a
derivation, and it is **put to Ari** rather than guessed.

### §141.2 — the skill-packs line: measured, not reproduced

The row was measured in the live page rather than eyeballed. `cleared_value`'s mapping branch joins
**all** the pairs, and the row has **four** — `background Freelancer career Genehacker interest
Forensics Specialist faction Venusian` — all four chips present in the DOM. Across all 21 rows of the
readout: `scrollWidth == clientWidth` on every one, `overflowX: visible`, and **no row where the label
runs past the value box**. So nothing is cut at 911px, and the report is width-dependent.

The value box did have a real weakness for a narrower page: `max-width: 62%` with no wrap guard, so a
chip wider than the box could only push past the label. It now carries `.sm-wrap` (`min-width: 0;
overflow-wrap: anywhere`), the D113 primitive, so a long pair breaks rather than overlaps. **Not
reproduced on this box** — a screenshot at Ari's width would pin it if it persists.

### §141.3 — the marker, walked end to end

The dev database had no line that could be behind (its only versioned entry's line was converted from a
document, so it carried no copy), so the walk made one:

1. `/spacemarches/dossier/dante/sheet/42/?q=Fray` → the lookup found eleven matches → the **Add** on
   `kind=skill, reference=ep-crb:fray` → the line was added by hand (row 4043, `source=hand_submitted`).
2. `/spacemarches/compendium/ep-crb:fray/` → the **Correct this entry** form (visible to `st_probe`,
   a Storyteller) → name `Fray (corrected)`, note *"the walk renames it"* → recorded as **v1**.
3. Back on the sheet, the line read **`the entry now reads “Fray (corrected)” (v1)`** beside its own name,
   with one `Take the erratum` button (`…/line/4043/upgrade/`).
4. Clicking it: the marker **gone**, `upgrades: 0`, and the row reading `Fray (corrected) · skill ·
   ep-crb:fray · hand_submitted`.

### §141.4 — the defect the walk found, which the pins could not

The editor row rendered **the comment text itself**: `{# D115.1: the entry moved and this line did not.
… #}` — Django's `{# … #}` is **single-line**, and mine spanned two, so the second line and the
closing marker were page text. Fixed with `{% comment %}…{% endcomment %}`, and the pins now say
`assertNotIn("D115.1", …)` and `assertNotIn("opt-in, owner-only", …)`.

This is **the eighteenth** "an instrument's verdict is not the system's behaviour". The pins asserted
the marker's **presence** and the button's text; not one asked whether the row was *clean*, and the
walk that read the whole row saw it immediately. The lesson is the same as D89.1's plural: a pin that
checks the thing you meant to add does not check the page you added it to.

### §141.5 — verified

**91 green** (`test_line_version` 16, `test_hub_surface` 33, `test_sheet_embed` 42), serial, exit 0;
`manage.py check` clean. Two new pins: the hub shows `Athletics 50` and `Kinesics 35` from the rows and
leaves a numberless trait as its bare name; and the sheet page never renders the template comment.

---

## 142. D115.2 as built: the line editor is an instrument of its own (2026-12-22)

Ari, in this order:

> Walk the marker + makesure that traits & skills show their skill numbers. (Additionally, there is
> some line cutting on the 'skill packs' line)

> Cost vs level/tier are two different conditions.

> D115.2 -- the surfaces

The first two sentences produced the trait ladder below; the third is this section's slice. The
"skill packs" cutting was measured and **not reproduced on this box** (section 141.6): 21 of 21 rows
at 911px had `scrollWidth == clientWidth`, so it needs a screenshot at Ari's width if it persists.

### 142.1 The trait ladder -- cost and tier are two conditions (D116.2)

The measurement, across all 2,903 `Ep2Entry` rows:

| key | rows | where |
| --- | --- | --- |
| `system["levels"]` | **338** | trait only (1 tier 223, 2 tiers 51, 3 tiers 62, 4 tiers 2) |
| `complexity` | 1,209 | gear 1,149, and the rest |
| `cost` | 115 | gear 81, substance 17, weapon_accessory 11, morph 5, ego 1 |
| `points` | 69 | character |
| `flexPoints` | 5 | -- |
| `level` | 5 | special |

**Zero rows carry both a cost-ish key and a level-ish key.** The two conditions are disjoint in the
data, which is what makes Ari's ruling the right shape: a skill's number is its value, and a trait's
numbers are a *ladder* -- what each tier costs. Reading a trait's `levels` as if it were a value was
the defect; a bare number beside a skill's value would have said "this trait is 2".

New `spacemarches/services/design_condition_service.py`:

- `trait_costs(entry)` -- the per-level costs from `system["levels"]`. **A level with no cost is
  skipped, not zeroed**: an absent cost is not a cost of nothing.
- `cost_phrase(costs)` -- `cost 2` / `costs 1, 2, 3`.

`views._trait_ladders(character)` joins a trait line to its entry **by the row's reference, never by
its name** -- the D127.1 rule, and the same one D116.1 used for skills. `_stats_embed_payload` shows
a trait as `name (costs 1, 2, 3)` instead of a bare number.

**The tier the character holds is not stated by anyone**, so it is not shown: no row, no document
and no summary says which tier of `Adaptability` Dante bought. Inventing one would be the same
defect in the other direction. Deliberately not built.

Two pins in `test_hub_surface.py`: a trait with a ladder shows the phrase and **no bare number**; a
trait with no cost is left as its name alone.

### 142.2 The line editor moves off the sheet page (D115.2)

Section 136's decision: the sheet page keeps the builder -- the component, whose controls and save
wiring are the editor of the *document* -- and the **line editor** (the lookup, the add form, and the
list of lines with their numbers, where each came from and any erratum it is behind) becomes an
instrument of the record's hub.

- New page: `/spacemarches/dossier/<slug>/sheet/<sheet_pk>/lines/` (`dossier_sheet_lines`), template
  `dossier_sheet_lines.html`.
- **Owner only, with the house's two answers**: **404** for a sheet the viewer may not see, **403**
  for one they may read but not change -- the same two the sheet page gives, because it is the same
  sheet.
- **The write endpoints did not move.** The page posts to the four routes the sheet page has always
  posted to (`line/add/`, `line/<id>/points/`, `line/<id>/remove/`, `line/<id>/upgrade/`), so this
  slice adds **no new write path**.
- The hub offers **Lines** to the owner alone. Offering it to everyone and answering 403 later would
  be a promise the page does not keep.
- The sheet page keeps the builder and gains an **Edit the lines** link.

### 142.3 Two things the relocation caught

**The inline-style budget, and a slice that never ran it.** The first version copied the editor block
and left it on the sheet page as well -- which counted its **twenty** inline styles twice. The
whole-template count measured **1,444** against the **1,432** budget; the fix was to *complete* the
move, and the tree is back to **1,424**. The number is the lesson: section 140's slice run (211 green
across fourteen modules) **did not include `test_display_consistency`**, so D115's own marker styles
were never counted against the budget by the slice that added them. The relocation surfaced it --
the twentieth time an instrument's verdict was not the system's behaviour, and this time the
instrument was *which modules a slice chose to run*.

**A green page with no editor.** The view's first draft passed `sheet_visibility`'s dict as
`clearance`. That dict has `is_owner`, `protection` and `st_granted` -- **no `editable`** -- so
`{% if clearance.editable %}` was false, the editor rendered nothing, and the page returned **200**.
A pin that asked the status code would have passed. The pins that ask the page *for a line* failed,
which is the whole reason they ask the page for a line.

**And a pin whose fixture was wrong.** The first marker pin built its line with
`SheetEntry.objects.create`, which takes no copy, so the line was correctly *not* behind -- the pin
was asserting the marker on a line that had nothing to be behind about. It now adds the line the way
a person does (`add_hand_line`), which is what takes the copy and the stamp (section 140.2).

### 142.4 A section-140 pin, revised in place

`test_line_version.test_the_owners_page_offers_the_erratum_and_a_strangers_does_not` asked the
**sheet page**, because that is where the marker was. The marker travels with the editor, so the pin
now asks the lines page, asserts the stranger's answer is the page's own **403**, and asserts the
sheet page offers **no** erratum to anyone. Revised in place with the date, per the house rule.

### 142.5 Walked

As `st_probe` on `:8812`, after restarting the server (Python and template changes both):

- The sheet page's **Edit the lines** -> `/spacemarches/dossier/dante/sheet/42/lines/`, which renders
  the editor: the lookup field, the kind select, the name field, and the lines -- the six aptitudes,
  the morph, three traits and the gear -- each naming `kind - reference - source`. 79 nodes, 41
  interactive.
- The hub offers **Embedded sheet** -> `/dossier/dante/sheet/42/` and **Lines** ->
  `/dossier/dante/sheet/42/lines/`.
- Dante's line 4043 (`Fray (corrected)`, `entry_version=1`) shows **no marker**, which is correct:
  its copy agrees with the entry's active name. Section 140.3's rule, on a real row.

### 142.6 Verified

**148 green**, serial, exit 0, across eight modules: `test_sheet_lines_page` (7, new),
`test_line_version` (16), `test_sheet_embed` (42), `test_hub_surface` (35, +2 trait ladder),
`test_display_consistency` (11), `test_sheet_timeline` (24), `test_sheet_hand_submitted`,
`test_line_resolution`. `manage.py check` clean.

The commit carries the trait ladder and the lines instrument together: they were written against the
same tree and both touch `views.py`, and splitting them would have meant rewriting the file's history
to say one thing happened before the other. Recorded here rather than dressed up.

### 142.7 Not built

- A page listing a line's own versions (section 113.8) -- still open.
- The roster onto the primitives (D109.1).
- Which tier of a trait a character holds. Nobody states it; section 142.1.

---

## 143. D117 brief: what a save puts on the rail (2026-12-22) -- PREMISE WRONG, see section 144

Ari's choice for the next slice: **D117 -- wire `SheetRevision` into the timeline/forks**. The note
that came with the choice said `KIND_FORK`, `parent` and `revision` exist and nothing writes them.
**WRONG IN PLACE, 2026-12-22 (section 144): the brief measured the writers and missed the reader.**
The premise was wrong twice -- the fields are written by two lanes, and `SheetRevision` is already
joined into the rail by `sheet_history_service.py` (since `8c35eff`). Section 144 has the walk.
This section is kept as written, with the wrong claim marked, because the mistake is the record.

### 143.1 Measured, not assumed

| fact | where | reading |
| --- | --- | --- |
| `DossierTimelineEvent.KIND_NOTE` | `models.py:1765` | "the one kind that belongs to a save rather than standing on its own ... paired with `revision`" |
| `revision` + `character` | `models.py:1808`, constraint `:1829` | a node naming a state must name whose sheet; enforced in the table |
| a note **is** written on a save that changes a condition | `condition_service.py:253` | `KIND_NOTE` with the state's `revision`; the comment records why it is one kind and not two |
| a note **is** written by the console | `bucket_views.py:302` | selecting a state **overrides** the selected kind to `KIND_NOTE` for every kind, including `KIND_FORK` |
| `KIND_FORK` + `parent` **are** written | `bucket_views.py:293` (POST `parent`), `test_timeline_graph.py` | the narrative rail already has forks; they are not orphan fields |
| `SheetRevision.from_revision` **is** written | `sheet_embed_service.py:500`, `views.py:2404` | the API save passes the state it continued from |
| a **plain** save writes no rail node | `record_sheet_revision`, `sheet_embed_service.py:461` | creates only `SheetRevision` |

**WRONG CONCLUSION, corrected in section 144.** It is true that a plain save writes no *row* on
the rail. It is not true that the rail shows no states: `views._character_rail` (`:1687`) joins
`SheetRevision` through `sheet_history`, and the walk shows Dante's three revisions rendered as
rail lines with their table timestamps. The gap was in the note I was handed, not in the system.

### 143.2 What a naive fix would break

`condition_service` already writes a note for the state a condition change produced. If
`record_sheet_revision` also wrote a note on every save, a condition save would produce **two** nodes
for one act -- the exact "two kinds for one act" defect `condition_service.py:246-252` fixed, in
reverse. And with **29+** `SheetRevision` rows on the dev DB, one node per save would also bury the
narrative rail under bookkeeping.

There is a second seam that a read-only answer cannot cross: `parent` is a **self-FK**, so a fork
node needs a real parent **row**. If earlier states exist only as virtual nodes joined from
`SheetRevision`, there is nothing for `parent` to point at. The "forks" half of the ask therefore
cannot be answered by a read-path join alone.

### 143.3 The choices, before code

**A. States on the rail, read-path only.** Join `SheetRevision` into the rail as state nodes at
their `created_at`, no new rows. Condition notes keep their own rows; the join must not render the
same save twice. `KIND_FORK`/`parent` stay as they are -- console-authored narrative forks only.
Forks from sheet lineage are **deliberately not built** in this slice.

**B. A note row on every save, de-duplicated.** `record_sheet_revision` writes `KIND_NOTE`, and the
condition lane's note becomes an update of that same row rather than a second one. One note per
save, and `parent` can point at a real earlier note. Costs: a write in the save transaction, a
unique constraint on `(character, revision)`, and the condition service has to find the row the
save just wrote.

**C. Split.** A first slice does the read-path states (A), and a later one gives states real rows so
forks can point at them (B), once the identity of a "state node" is settled. This matches the
project's D115/D115.1/D115.2 pattern.

### 143.4 Recommendation and the question

**Ari chose C, starting with A.** Section 144 records that A was already shipped, so the choice
closed D117 with no code; the lineage-fork half of B is now *deliberately not built*, not pending.

### 143.5 Acceptance criteria, whatever the answer

- No node names a revision of a sheet it does not name a character for (the table constraint).
- One save produces at most one rail node about that save, including when a condition changes.
- An event's kind agrees with the node: a node naming a state is a `KIND_NOTE`, never a plain
  `KIND_EVENT` and never a `KIND_FORK` whose parent is a note.
- The rail stays gated per entry (`ClearanceGated`); no new read path bypasses it.
- The pins ask the **rail**, not the service that wrote it -- section 142's lesson.
- A whole write path is not run for a pin: `save_sheet_document` is the seam, and a pin that calls
  `record_sheet_revision` directly would pass while the save path stays unchanged.

### 143.6 Out of scope

Per-line editing of a past state, merging two states, budget enforcement, and a page listing a
line's own versions (section 113.8) stay on the deliberately-not-built list. Nothing here changes
the stored document or the sheet's schema.

---

## 144. D117 as built: an absence that wasn't (2026-12-22)

Ari chose **C, starting with A** from section 143.3. A is already shipped, so D117 closes with **no
code change** and no new tests. This is the twenty-first time an instrument's verdict was not the
system's behaviour, and a new shape of it: the handoff note asserted an *absence* that the code had
filled long before. I wrote a brief around the assertion before reading the rail's reader.

### 144.1 The second measurement

Section 143 measured the **writers** and found the first half of the premise wrong. It did not read
the reader. What the reader already does:

- `sheet_history_service.py` opens with the rule: *"every save is retained as a state ... anchors are
  rows ... there is no single authoritative clock"*. It groups lines into **dated** (the fiction's
  order) and **undated** (saves nobody wrote a line about, newest last, capped at `UNDATED_LIMIT =
  12` with an honest count of what is not shown).
- `RailLine` carries `revision`, `saved_at`, `saved_by`, the classified change `events`, the URL of
  the state's own page, the attached `note`, and `fork_url`/`fork_of` for the authored fork edge.
- `views._character_rail` (`:1687`) gates it through `sheet_visibility` (owner or table), then
  `character_rail_nodes` clears each authored node through `clearance_service`. The service asks
  clearance **once**; passing a viewer into `sheet_history` would be a second authorization rule.
- The rail lines are pinned in `test_hub_rail.py` (28 tests): a state with the table's timestamp,
  changes behind a disclosure, a dated note moving its save into the fiction order, a sealed note
  arriving as a stub, an unpublished note the owner's alone, two notes on one save, a fork reading as
  a branch and walking up to the node it diverged from, and the cap.

Built in `8c35eff` (*"Read a character's history as a rail, and let a note name its save"*), with
follow-ups `4596851`, `438d75c`, `51c892e`. None of this session's commits touched it.

### 144.2 Walked

As `st_probe` on `:8812`, Dante's hub, after restarting the dev server:

> THE NARRATIVE RAIL
>
> 3 saved states. Dates in the fiction order this rail; every save keeps the table's own timestamp
> beside it, and neither is shown in place of the other.
>
> SAVES NOBODY HAS DATED YET
>
> revision 4 | saved 2026-12-16 11:37 by st_probe | What this save changed
> revision 7 | saved 2026-12-22 02:13 by st_probe | What this save changed
> revision 8 | saved 2026-12-22 02:14 by st_probe | What this save changed

Measured alongside it: **31 `SheetRevision` rows** in the dev DB (Dante **3**), **0
`DossierTimelineEvent` rows**. So the three state lines the walk saw are the *only* rail lines today,
and they render with no authored note at all. `render` happened through the real page, not a pin.

### 144.3 What is still not built, and why it is now deliberate

**A save whose `from_revision` continues an earlier state is not written as a `KIND_FORK` node.**
`from_revision` is recorded (`sheet_embed_service.py:500`, from `views.py:2404`), but the rail's fork
edge is `DossierTimelineEvent.parent`, a self-FK, which needs a **real parent row**. A read-path
state has no pk for `parent` to point at. Ari's **C** ruling deferred exactly this: give states real
rows in a later slice, then lineage forks become representable. It moves from *not yet built* to
**deliberately not built**, with the seam named here.

Unchanged and still deliberately not built: per-line editing of a past state, merging two states,
budget enforcement, a page listing a line's own versions (section 113.8).

### 144.4 Verified

No code, no migration, no test run required: the slice is a measurement and a correction. The walk
is the evidence; section 143 is marked wrong in place rather than rewritten. `e6191a4` (the brief)
and this section are the two commits; the checkout stays on `main`.

### 144.5 The rule this adds

**A handoff note's claim that something is missing is a claim, not a measurement.** Read the writer
*and* the reader before writing the brief. Section 143.1 read `record_sheet_revision` and concluded
the rail had no states, without opening `views._character_rail` or `sheet_history_service`. The
rail had been rendering states since `8c35eff` -- eighteen commits before this session's first slice.

---

## 145. D118 brief: a character is created once (2026-12-22)

Ari, aligning the engine's flow:

> Ingest: Lifepath / Pointbuy / Manual Entry > all create a: [Dossier]
>
> [Dossiers] - Hold all of the character information/rails - Allow forking/updating of the character
> sheets (and tracking)

The flow is the **recorded design**, not a new one: `spacemarches-dossier-bucket-spec.md` section 7
(BD1) -- *"A dossier is the tracked entity and a character is one kind of it"* -- and `Sheet` already
belongs to the dossier with a nullable `character` (`models.py:413`), one per actor, *"each sheet is
an 'actor' of the larger bucket"*.

Asked which of the three blocks needed work, Ari re-pointed it:

> At the moment, the 'problem' seems to be that the dossier page keeps allowing lifepath/pointbuy
> creation - after a character is already 'created'. This may be a container problem, or a
> display/UX problem. Either way, once a character is created - it should not be able to be
> *re-created* (as that is the domain of a fork/alteration on the timeline)

His three rulings, verbatim:

1. A second walkthrough on a dossier that already has a character is legal **"Only before the first
   finalize"**.
2. The no-re-creation rule lives at **"The writer first, then the offer"**.
3. Re-finalizing overwrites, and **"Overwrite, keep the state"**.

And on forks: *"Hold onto this for now, Forking (re: eclipse phase) and merging are part of the
'timeline' module we have yet to properly touch."* Out of scope here.

### 145.1 Measured: it is both, and the container half is the real one

**The offer** -- `_lifepath_instrument` (`dossier_hub_service.py`) is the only instrument that offers
a fresh creation, and it offers it exactly when one already exists:

```python
"actions": ([{"label": f"New walkthrough for {subject}", "url": start_url}]
            if is_owner and entries else []),
```

Empty `entries` gives "Start a walkthrough"; non-empty gives *"New walkthrough for **this
character**"*. The sheet instrument already had this defect fixed, and its comment names the class:
*"A bare builder is not the door a character's own page should offer -- and it is the door the
duplicate sheets came through, because an empty MeshNet has no identity to hand back and mints a new
one."* The lifepath card never got the same treatment.

**The container** -- the offer is wired. `lifepath_start` honours the posted dossier
(`lifepath_views.py`; the hub's URL is `lifepath?dossier=<pk>`, `views.py:1477`), and
`finalize_and_export_session` (`lifepath_service.py:1493`) branches on
`gen_char = session.generated_character`:

| session state | what finalize does |
| --- | --- |
| no character yet | **creates** a `GeneratedCharacter` with `dossier=session.dossier` |
| already has one | **overwrites** `character_name`, `raw_data`, `summary`, `status` in place |

So a second walkthrough on an existing character's dossier mints a **second character** on it, and a
re-finalize rewrites the first one's document with **no `SheetRevision` and no rail line** -- the
finalize never touches the state-keeping save path.

**The data.** 25 dossiers, 24 characters, **0 dossiers with more than one** -- the many-per-dossier
capability is unused, so a second creation would be its first instance. 20 sheets, 0 with a null
character. The single `LifepathSession` has `generated_character` set and `dossier` **null**: the two
links are populated independently and can disagree, so "does this dossier already have a character?"
cannot be answered from the session alone.

**The document.** A life-path character's `raw_data` is already the sheet document shape --
`['createdAt', 'lifePath', 'packs', 'pointBuy', 'type']`, `type: "point-buy-exported"` -- but with
**no revision marker** (`revision: None`) and no `Sheet` row (4 of 24 characters have none). A
point-buy sheet's `remainder` holds `['createdAt','packs','pointBuy','revisedAt','revision','type']`.

**The constraint.** `SheetRevision` is unique on `(character, revision)`
(`spacemarches_uniq_sheet_revision`). A re-finalize therefore **must advance the marker** or the
second state collides with the first. States are openable on their own page
(`character_sheet_revision`), which renders a revision's document through the same renderer the live
sheet uses -- so a state kept for a lifepath character is reachable from the rail without a `Sheet`
row.

### 145.2 The rule

- A dossier may hold several actors. **Unchanged** -- Ari chose "one rail per actor, listed", which
  requires it, so this must **not** become a uniqueness constraint on `(dossier, character)`.
- **A character is created once.** The first finalize that produces a character for a dossier *is*
  the creation. A session that would mint a second character for a dossier that already has one is
  refused.
- **A second walkthrough is legal only before the first finalize.** Drafts and re-rolls are fine;
  once one finalizes, the walkthrough card opens the existing walkthrough and offers nothing new.
- **Re-finalizing the session that owns the character** overwrites it and keeps the state.

### 145.3 Consequences, stated rather than asked

- **SUPERSEDED 2026-12-22, same day (section 145.7): a draft that loses the race is *not*
  refused.** It was written as a refusal because "only before the first finalize" reads that way.
  Ari's ruling replaces the refusal: the first finalize wins the character, and every further
  finalization is added to the timeline as an entry instead of being turned away. Nothing is lost
  and the timeline gains the material a fork needs.
- **The check consults the dossier, not the session.** `LifepathSession.dossier` is null on the
  existing session while `generated_character` is set, so the rule reads
  `dossier.generated_characters` (and the session's own character when it has one).
- **The other two callers inherit it.** `discord_lifepath.py:218` and `lifepath_import.py:262` pass
  no dossier today, so the rule does not fire for them -- but because it lives in the writer they
  cannot bypass it later. The importer is a batch path: if it ever targets a dossier, the refusal
  applies to it too.

### 145.4 The build

1. **The writer.** `finalize_and_export_session` refuses when the session has no character of its own
   and `session.dossier` already has one. `ValueError` is the existing refusal channel: the web view
   already catches it (`lifepath_views.py:497`) and shows the message; the Discord path needs its own
   message checked.
2. **The state.** A re-finalize writes the new document through the state-keeping path
   (`record_sheet_revision`), so a `SheetRevision` lands and the rail shows the state. The first
   finalize leaves the first state, because a state needs a *before*. The marker must advance
   (145.1's constraint). Whether the first finalize also creates the `Sheet` row is decided in the
   build: a finalized life-path character *has* a written document, so D77's "a sheet starts from its
   first written line" is not violated by creating one here -- it is aimed at an *empty* sheet.
3. **The offer.** `_lifepath_instrument` drops "New walkthrough" once the dossier has a character and
   offers "Open walkthrough" instead -- the treatment the sheet instrument already got.

### 145.5 Acceptance criteria

- A dossier with a character cannot gain a second one through the finalize, on any caller.
- A second walkthrough is still startable on a dossier with no character, and finalizes normally.
- A re-finalize of the owning session overwrites the character **and** leaves a new `SheetRevision`
  whose revision marker is greater than the last, visible on the rail.
- The refusal is a message a person can read, not a 500, on both the web and Discord paths.
- The hub offers no creation action on a dossier that has a character.
- Pins ask the **writer** (a second finalize is refused) and the **surface** (the hub's actions), not
  the template alone: section 142's lesson is that a pin asserting our own declaration is not a pin
  asserting the mount.
- Non-vacuity: break the refusal, break the state write, and break the offer; each must fail its own
  pin and nothing else.

### 145.6 Out of scope

Forks and merges (the timeline module, Ari's ruling). The multi-actor hub -- listing one rail per
actor -- is its own slice; today `_character_rail` is deliberately the primary sheet's. Nothing here
changes `Sheet`, `SheetEntry`, or the document schema.

---

### 145.7 Ari's ruling: the first finalize wins, and the rest become entries (2026-12-22)

Verbatim:

> The first finalize wins, and further finalizations must be added to the timeline as a entry. (I
> think that makes sense for forks/extended relationships?)

It does, and the machinery is already there. `DossierTimelineEvent` carries `KIND_FORK`
(`models.py:1753`), a self-FK `parent` (`:1783`, *"Set for forks: the event this branch diverges
from"*) and `revision` (`:1808`). The rail already draws a fork as a branch and walks up to the node
it diverged from -- `test_hub_rail.test_a_fork_reads_as_a_branch` and
`test_the_branch_chip_walks_up_to_the_node_it_diverged_from`. So a further finalization recorded as
an entry is a fork the rail can draw **today**, with no schema change: the second walkthrough's
entry names the first finalization's entry as its `parent`.

**The rule, corrected:**

1. **The first finalize on a dossier wins.** It creates the character; that character is the
   dossier's actor.
2. **Every further finalization is added to the timeline as an entry** -- not refused. A re-finalize
   of the owning session and a finalize of a second session on the same dossier are both "further
   finalizations", and both leave an entry.
3. Section 145.3's refusal is withdrawn. The consequence it recorded -- a pre-existing draft losing
   the race -- no longer exists: that draft still finalizes, and its entry is what it leaves behind.

**ANSWERED the same day, before the build: the character stands.** Ari, asked what a second
session's finalization does to the document, answered *"The character stands."* That settles the
second row of the table below -- the character is untouched and the chronology goes onto the rail
as a fork. The block is kept because it is why the build was held.

**Open, and the reason this section stops short of the build.** "Wins" fixes *which* character the
dossier has. It does not by itself say what happens to the **document** of a further finalization,
and the two cases are not the same act:

| further finalization | the content is | consequence of overwriting |
| --- | --- | --- |
| re-finalize of the session that owns the character | the same character, re-rolled or corrected | an alteration; the state is kept (145.4 item 2), so it is recoverable |
| a second session on the same dossier | a *different* rolled chronology | it would replace the first character's document with another one's |

Ari's earlier answer ("Overwrite, keep the state") was given about the first row. The second row is
what "the first finalize wins" most needs to protect, and 145.4 item 2 is written for the first row
only. Until that is settled, the build is: the entry (both rows), and the state write (first row).
## §146 — D118 as built: a character is created once (2026-12-22)

Four edits and one new module, on `main`, unpushed.

| file | what |
| --- | --- |
| `spacemarches/services/lifepath_service.py` | the rule in the writer: the marker, the fork, the state write |
| `spacemarches/lifepath_views.py` | the web message for a finalization that minted nothing |
| `spacemarches/services/discord_lifepath.py` | `_save_note`'s fork sentence |
| `spacemarches/services/dossier_hub_service.py` | the offer, narrowed to the defect line |
| `spacemarches/test_character_created_once.py` | **11** pins, new |

### 146.1 The rule in the writer

`finalize_and_export_session` now has three paths, and they are the three rows Ari ruled on.

**The first finalize creates the character.** `gen_char = session.generated_character` (`:1493`) is
`None`, the dossier has no character, and the existing create path runs. Two things are added to it:

* the **state** -- `record_sheet_revision(gen_char, before, raw_data, actor=effective_user)`, with
  `before = {}` because a first finalize has no before. This is written inside the same
  `transaction.atomic()` as the change, the way every other state is.
* the **rail node** -- a `KIND_NOTE` `DossierTimelineEvent` naming that revision, so the rail has
  something to show for a save that has no prior state to diff against.

**A re-finalize of the owning session overwrites the document and keeps the state.** Unchanged
except for the state: the revision number advances, so a re-finalize is recoverable rather than
destructive. `before` is the character's own `raw_data` -- the state it is a change from.

**A session that owns no character, on a dossier that already has one, mints nothing.** It writes a
`KIND_FORK` node whose `parent` is the first finalization's node, sets its own status to completed,
and returns `(session, None)`. The character's document is not read and not written. This is the one
behaviour that is new rather than extended.

**The marker advances with the state, in one place.** `SheetRevision` is unique on
`(character, revision)` (`spacemarches_uniq_sheet_revision`), so the marker inside the document and
the row's own `revision` have to agree or a second finalize collides with the first. The number is
computed once, before the transaction, and `raw_data["revision"]` is set from it -- so the create
path writes the marker in its `create()`, the overwrite path in its `save()`, and neither needs a
second write.

**The first finalize deliberately does not call `ensure_sheet`.** `live_document_of`
(`sheet_entry_service.py:604`) returns the **rows** whenever a `Sheet` exists and falls back to
`raw_data` only when none does. A lifepath character has no `Sheet` row (4 of the dev DB's 24), so
`ensure_sheet` would mint an empty one and every reader would see an empty document. The state is a
`SheetRevision`, which is keyed on the character and needs no `Sheet`; `raw_data` stays the document.

### 146.2 The fork is a row the rail can draw, and it was measured

The node shapes, printed by the walk's probe:

```
node 1: kind='note' character=60 revision=1 parent=None title='Life Path: Probe One'
node 2: kind='fork' character=60 revision=None parent=1   title='Fork: Probe Two'
characters on the dossier: 1
states on the character: [(1, 1)]
```

`character=60` on the fork, not `None`: the node lands on the **standing character's** rail rather
than only the dossier's, which is where someone looking at that character will find it.
`revision=None`, so it does not claim to be a state of anybody, and the
`spacemarches_event_revision_needs_character` constraint is satisfied (it requires the converse).
`parent=1` is the creation node -- `DossierTimelineEvent.parent` is a self-FK, so a fork needs a real
row to point at, and the earliest node naming a state of this character is that creation: nothing
could have named a state of them before they existed.

### 146.3 The offer, narrowed to the defect line -- and a correction of my own first cut

`_lifepath_instrument` offered `"New walkthrough for {subject}"` **exactly when a walkthrough already
existed** (`if is_owner and entries`). That is the door the duplicate characters came through, and it
is the `actions` line. It now also requires `not has_character`, fed from
`console["linked_characters"]` at the call site.

**My first cut changed the primary too, and that was scope creep.** I blanked `primary_url` /
`primary_label` for a record that has a character and no walkthrough, on the reading that a
walkthrough can no longer produce one. It is the wrong reading: the primary is a different thing
from the door. With no walkthrough to open, `"Start a walkthrough"` is the honest entry to the
first one -- and a walkthrough on a record that already has a character is a **fork**, which Ari
wants available (*"Allow forking/updating of the character sheets"*). Blanking it would have removed
a path he asked for while fixing a defect that lives on another line. Reverted; the narrowing is
pinned by `test_a_character_record_with_no_walkthrough_still_offers_one`, so it is recorded as a
decision rather than a gap.

### 146.4 The pins and the drill

`test_character_created_once.py`, **11** pins: the creation, its state and its node; a second
walkthrough minting nothing, leaving a fork, and leaving the first character's state alone; a
re-finalize overwriting and advancing the state; a walkthrough with no dossier creating as before;
the instrument's offer with and without a character; and the hub page itself, both ways.

**Non-vacuity, three breakages, each on a copy restored byte-identical** (never `git checkout`):

| broken | red |
| --- | --- |
| the fork rule removed | **1** -- `test_a_second_walkthrough_mints_nothing_and_leaves_a_fork` |
| the state write removed | **4** -- the re-finalize, the second-walkthrough state, the no-dossier state, the creation's state |
| the offer reverted | **2** -- the instrument's offer and the hub page's |

**Green: 244 tests, serial, exit 0, across fifteen modules** (`test_character_created_once`,
`test_lifepath`, `test_lifepath_fixes`, `test_lifepath_pack_bridge`, `test_lifepath_web`,
`test_lifepath_bypass`, `test_lifepath_overflow`, `test_generated_characters`, `test_hub_rail`,
`test_hub_surface`, `test_hub_copy_for_a_record`, `test_dossier_hub`, `test_dossier_lifepath`,
`test_dossier_provision`, `test_discord_bot`), `manage.py check` clean. Whole-tree run not
re-run -- Ari's standing instruction, and the push gate is where that happens.

### 146.5 The walk

Server restarted first (`--noreload` holds the Python), then `/spacemarches/dossier/d118-fork-probe/`
as `st_probe`:

```
2 rail entries
Open walkthrough                                  ->  /spacemarches/lifepath/3/
New walkthrough                                   ->  absent
WALKTHROUGHS ON FILE
  A second Life-Path walkthrough was finalized on this record. The character already
  stood, so this chronology was kept here rather than replacing it.
  The Life-Path walkthrough was finalized; this is the state it produced.

THE NARRATIVE RAIL
What has happened to Probe One
1 saved state · 1 noted · 1 rail entry.
SAVES NOBODY HAS DATED YET
  Fork
  branch
  Fork: Probe Two
  A second Life-Path walkthrough was finalized on this record. ...
  revision 1
  saved 2026-12-22 23:39 by st_probe
  Life Path: Probe One
  The Life-Path walkthrough was finalized; this is the state it produced.
  4 changes to the sheet.
```

The fork reads as a **branch**, on **Probe One's** rail, and it links up to its parent
(`/dossier/d118-fork-probe/anchor/1/`). The defect door is closed on a live page.

### 146.6 The dev-DB artifact

The walk left a dossier: `CharacterDossier` pk **61**, slug `d118-fork-probe`, owned by `st_probe`;
`GeneratedCharacter` pk **60** ("Probe One"); two `LifepathSession` rows (pks 2 and 3, both
completed, the second with `generated_character` NULL); two `DossierTimelineEvent` rows (pk 1 the
creation note, pk 2 the fork). Kept as evidence, the way D95 kept `LifepathSession` pk 1.

### 146.7 Deliberately not built

* **No uniqueness constraint on `(dossier, character)`.** Multi-actor dossiers are intended (Ari:
  *"One rail per actor, listed"*), so "created once" is a rule in the writer, not a schema fact.
* **No fork page of its own.** The node links to its parent's anchor page; a page for the fork's own
  chronology is the timeline module's.
* **No merging**, and no way to promote a fork to the character. Ari: forking and merging are the
  timeline module.
* **The offer still starts a walkthrough on a character record** -- deliberately, per 146.3.

**Verified:** 244 green serial across fifteen modules; `check` clean; three breakages each redden
the pins that name them, copies restored byte-identical; walked as `st_probe` on :8812.
