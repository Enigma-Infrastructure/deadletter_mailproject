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
- Label: ≤ 3 lines for any title, every line inside the hex's chord width at its own height, escaping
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

- **D14 (proposal) — a selector id: `<Tier>-<Letter>`, e.g. `White-C`.** One function in
  `hex_layout.py`, derived at read time (never stored), read by the SVG, the PNG and the template's
  JS exactly as the label-fitting contract is. Letters begin at the **north-east corner of the
  band's innermost ring** — for a band that is one ring, that ring; the centre is its own single
  tile — and run **clockwise on screen**, continuing **outward ring by ring** when a band spans
  several rings. Past `Z` the sequence continues spreadsheet-style (`AA`, `AB`, …), which is what the
  request's `A → Z → ZZ` reaches for. *Consequence to accept:* a grid resize re-tiers the surviving
  rings (already true) and therefore **re-letters them**, so a selector id is a position label, not
  an identity — a claim, a TestRecord or a `HexBingo` never references it.
- **D15 (proposal) — the scarcest tier is placed, not sprayed.** Within a band, the tiles that get
  the band's own tier are chosen **corners first — the positions farthest from the centre — then the
  largest remaining gaps, recursively**, so a scarce tier is spread evenly and sits on the
  hardest-to-reach hexes rather than wherever the shuffle landed. When the tier's supply is spent the
  rest of the band **becomes the next tier down** (Red for a White band, Orange for a Red one), not
  an unlabelled hole. Generalised: every band boundary is placed by the same rule, which is what the
  request means by "the same strategy for the border between other colours".
- **D16 — a tile with no content says so, and can be filled.** If no catalogue item is left, the
  tile is named `Unassigned` beside its selector id — never a coordinate — and it is *fillable*:
  the content can be written into it by hand ("chart it", §14). Nothing emits `(q, r)` to a reader
  after this.
- **D17 (proposal) — the cap rises, and the letters are sized for it.** `MAX_GRID_RADIUS` goes from
  3 to **16** (the user's scope for Simulspace, hacking maps and TQZ rolltables), which is what makes
  multi-ring bands real: R4 = Green over rings 0–1, R16 = the four bands in §13.1. The letter
  sequence is **bijective base-26** — `A`…`Z`, `AA`…`ZZ`, `AAA`… — so a 330-tile band ends at
  `Red-LR` and the request's "A → Z → ZZ" is exactly this sequence (its 702nd letter is `ZZ`). A
  band that large also forces the rendering question below (Q11).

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
- **Q9 — CLOSED 2026-12-09e: raise it to 16** (D17), because the cap is what makes multi-ring bands
  real and the user's content scope is Simulspace, hacking maps and TQZ rolltables. Bound by Q11
  below: a cap the canvas cannot draw is not a cap, it is a hang.
- **Q11 — a 817-tile board must be renderable.** One SVG per tile puts ~8,000 elements in the page
  and the Pillow PNG (which Discord posts as an attachment) would be roughly 6,000 × 5,000 px. (a)
  draw the whole board and accept it (simplest, and wrong at R16); (b) draw by **band or viewport** —
  the canvas renders the bands the viewer is looking at and the PNG is capped to a smaller radius
  with a link; (c) keep the *editing and play* radius at 16 but generate the attachment PNG only for
  R≤4, saying so on the board. *Decided by the user with the engineer; it is the gate on D17.*
- **Q12 — the letter sequence: decided (engineer).** Bijective base-26 (`A`…`Z`, `AA`…`ZZ`, `AAA`…),
  starting at the band's innermost-ring north-east corner and running clockwise on screen, outward
  ring by ring. This is the request's own `A → Z → ZZ`; the alternative (restart per ring) would give
  two tiles the same name on a multi-ring band and cannot be what was asked for.
- **Q10 — where the function lives.** (a) `hex_layout.py`, pure and derived, mirrored by the JS like
  the label contract; (b) `HexTile.selector` property on the model, calling the layout function (the
  model already owns `label`); (c) stored per tile (rejected: a rule change would need a migration
  and a resize would have to rewrite rows). *Decided by the engineer, recorded here.*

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