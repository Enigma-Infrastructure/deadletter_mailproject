# Spacemarches & MeshNet — Cross-Agent Status Tracker & Engineering Handoff

**Last updated:** 2026-12-10  
**Repository:** `Enigma-Infrastructure/deadletter_mailproject`  
**Active branch:** `main` — **merged from `production-readiness` on 2026-12-05** (a real merge, not the fast-forward it was planned as: `origin/main` moved to `d3f4e40` while the batch was in flight, and its one commit met ours inside `spacemarches-palette.js`). `production-readiness` stays the working branch; both are pushed, and production tracks `main` from here.  
**Primary local environment:** Windows, Conda env `DeadletterMail` (`Python 3.13`), SQLite dev DB

This document is the single cross-agent tracking and handoff source for **Spacemarches**, **MeshNet**, **EP2E content migration**, and related paused tracks in `deadletter_mailproject`. Keep it updated with actual commit SHAs, file paths, and local test results after each batch.

---

## 1. Program Status Matrix (Current Priorities)

| Track | Status | Scope / Blocker | Next Action |
| --- | --- | --- | --- |
| **MeshNet (Point-Buy v2 + EP2E Content Migration)** | **IN PROGRESS (Chunks 1–3 landed, Chunk 4's content in)** | **Chunks 1–3 landed on `production-readiness`:** `DesignPack` CRUD/JSON import/export (`/spacemarches/packs/`), refactored Compendium directory/detail + `ep-crb-storyteller` pack, Django→MeshNet adapter (`GET /spacemarches/api/meshnet/packs/` converting 962 TypeBox-validated CRB/Storyteller/custom entries), and rebuilt MeshNet Point-Buy v2 bundle hydrating live Django packs + Cloud Roster/Dossier/Sheet exports while linking Browse Compendium to `/spacemarches/compendium/`. **CSV ingestion (2026-12-09):** content can also arrive as a spreadsheet file a human edits — `manage.py import_ep2_csv --file … --pack … --user …` (`--dry-run`, `--create-only`) and a Storyteller upload on the pack page (`action="import_pack_csv"`, 2 MB, strict UTF-8), both through the one service `spacemarches/services/ep2_csv_service.py`, validated as a whole (a refusal reports row/column and writes **nothing**) and written in one transaction through the pack write path, which was split into `validated_entry_data` + `persist_custom_entry` + the unchanged `create_or_update_custom_entry`. A template ships at `spacemarches/fixtures/ep2_import_template.csv`, served by `GET /spacemarches/packs/ep2-import-template.csv`; brief, decisions C1–C9, open Q1–Q5 and the mistakes: `docs/ep2-content-import.md`. **Chunk 4's content half landed 2026-12-06** — `seed_meshnet_data` imports `ep-copt`'s **91** Character Options trait rows under their own pack, with the licence carried in the pack's `metadata`, and `test_meshnet_native.test_seed_creates_rows_and_files_ep_copt_under_its_pack` pins exactly that (§9 of `docs/sheet-and-roll-flow.md` is the record). What was left of Chunk 4 — the **binary-asset decision** (§2 finding 1: the Patreon PDF and the questionnaire `.docx` that `822b5b6` committed) — was made by the user on **2026-12-09b** and this finding is closed. | **The CSV lane is not the door for an official pack.** `can_edit_design_pack` refuses an `is_official` pack outright (`design_pack_service.py:182`) — staff included — so `import_ep2_csv --pack ep-copt` refuses; as of 2026-12-09b it refuses under `--dry-run` too, which is what makes the refusal worth reading (`docs/ep2-content-import.md` §8.7). The lane serves a pack **you own**, or as staff a non-official one; `ep-copt`'s rows came from the fixture. Next: the bundle-side items the MeshNet feedback §4 triaged (morph configuration and gear are data with no bundle UI and a literal `"TODO"` for Gear Points; `meshnet_adapter_service.py:782` reads `system.subtype` where the entry means `system.source`). |
| **EP2 content model (composed items, types & instances, forks)** | **PLANNED (brief written 2026-12-09; CM3/CM6/CM9 decided)** | The brief is `docs/ep2-content-model.md`: what the corpus already nests (5 of 47 morph rows — the CRB infomorphs — reference traits and ware by uid, and all **9 of 9 uids resolve** through a fixed map `type:pack:key` → our `pack:type:key`); what it cannot support (a robot's ware line is rules prose; `forkType` is empty in all 69 character rows); and the corpus's **three layers**, which the rows declare themselves and no reader can see: **an ego** (`category="ego"` — 5 rows in `ep-crb`: Dante, Hex, Muse, Njál, Qi — whose skills/traits/reps are `{design: {uid}}` references), **a body** (47 `morph` rows including 5 `entry_type="digitalForm"`, plus 57 `synthetic` shells, carrying DUR/armour/mesh/movement), and **the row that combines them** (`character` 70) — with **0 rows in the entire corpus carrying both a body and an ego**, and exactly **one ego→body link written down** (`Muse.defaultDigitalFormUid` → the `ALI` digital form, which is the very morph row whose traits/ware resolve 9 of 9). Duplication is in the CRB itself: `Njál` is three rows in two packs, and the `robots` pack is **one ALI payload hashed 21 times** (every key identical) while the 38 shells are 38 distinct things. It rests on the user's principle, stated 2026-12-09: *the store holds the items and things, because they can exist multiple times in different forms — a core robot model is different from an instanced robot + character sheet/ego*. Which is already broken three ways, measured: **262** `(category, name)` pairs exist in more than one source (`gear / Psychosurgery` is **four** rows), `entry_id` speaks **three dialects** in one unique column (a bare Foundry key / `ep-crb:software:…` / `csv-demo:access-jacks`), and a `GeneratedCharacter` references no morph or design at all. The 16 `premade-characters` rows are the book's own sample characters — **16 of 16 names match** `/en/05/00-sample-characters.html`, each published as a character-sheet PDF — and they are the model's oracle *and* its missing input at once: they carry **no equipment at all** (0 uid-shaped strings; `assets`, `purchaseLog`, `favoriteItems` empty), because the fixture contains no `"items"` key anywhere — a Foundry actor's embedded Items live outside `system`, which is all the fixture kept. The source **is pullable** (checked 2026-12-09): `Bubz43/ep2e` is public (HEAD `88474c55`), packs are one JSON per document at `src/packs/<group>/<Name>_<key>.json`, and `premade-characters` holds all 16 actors — Amaru Timoti's is 86,016 bytes with **22 embedded items** including `Medium Pistol → accessories: ["smartlink", "safetySystem"]` and a literal source TODO `Note: Add Spy, Cleaner Swarms (missing in VTT)`. In that source the duplication the principle is about appears three times: `Cortical Stack` has **3 pack files**, each actor embeds **its own copy** with a fresh id (so 0 of 22 of Amaru's items match a pack design by id), and the copies already disagree (`Mesh Inserts` `wareType` `hardware` vs `cyberware`) — while the only *legitimate* difference is `state` (`equipped: false`/`fabStartTime: 0` on the design vs `equipped: true`/`4083750000` on the copy), which is the design-vs-instance split in one field. Decisions **CM1–CM12**, of which **CM3**, **CM6** and **CM9** are decided by the user, and **CM10**, **CM11** and **CM12** (how the premades get their equipment: re-import the Bubz actors *with* embedded items, checked against the published PDFs) **await the user**. | **Slice 0 is built (2026-12-09): `spacemarches/test_ep2_content_references.py`, 11 tests `OK`** — it walks every `{design: {uid}}` and `*Uid` and asserts they resolve (both lanes must be seeded: every reference and all five ego rows come from the **meshnet** lane, and seeding only the bubz fixture made it pass vacuously), pins that no row carries both a body and an ego, and pins that the premades carry no possessions. It found a defect on its first run: two trait rows write an unset rep as **`rep::`** (`ep-crb:trait:536MloIt3WGIY6xj`, `ep-copt:trait:VSsY0z935mJers68`), pinned by name rather than filtered away. The lane's feasibility is measured: the 16 Bubz actors hold **400 embedded items**, **370 (92.5%)** matching a design we already hold by name, the 30 misses being 8 source TODOs (`Note: Add …`), a few name variants and non-gear relationships (CM13 covers the notes) — a mapping exercise, not a discovery. Then **1** — "an infomorph's ware is a link" (resolve the 9 uids, a bounded composition panel on the compendium detail for the 5 rows that have one, a stated stub for an unknown uid — no migration, no table, no corpus change); **2** — "an instance says what it is built on" (CM3's name map with `Docbot` as the documented exception, and the two taxonomies — `subtype` on the type, `egoType` on the instance — shown for the first time); **3** — the thing's identity (CM9/CM10 — the slice the user's principle is about); **4** — the fork record (CM6/CM7); **5** — authoring what the corpus lacks (CM8). Slice 1 is gated only on CM1, whose recommendation needs nothing new. |
| **Sheet lifecycle & timeline (dossier play layer)** | **IN PROGRESS (hub-centred record + play layer + rail landed; the scenario engine's first act — the Census walk — is in)** | Landed: markers (`revision`/`revisedAt`/frozen `createdAt`) + `SheetRevision` (migration `0015`), `NarrativeCondition` vocabulary (migration `0016`), character provisioning (a character is born with its dossier hub; `provision_dossier_hubs` backfills), the Eclipse-Phase success-test port, the play layer (`Situation` + `TestRecord`, migration `0017`), the vendored MeshNet embed **and** the read-only stats embed on the hub, and hub-centring (archives lead into hubs; the row of links leads with the character, with sheets and censuses reached through it). Landed in this batch: the **play document** (the cast list behind a tracked situation -- `SituationParticipant`), plus admin for the whole play layer; and **one character = one sheet** -- a browser's anonymous draft is adopted by identity rather than twinned, every sheet carries a stable `external_id` (migration `0019` backfills the ones that had none), and every MeshNet door in the UI hands that identity over. The character page also carries its own sheets now, so the record says what has been built in it instead of sending the reader to a separate list. The play layer now has a surface of its own (`/spacemarches/situations/`): a situation's cast, the rolls recorded in it, and a **roller** -- the server rolls, the row keeps the target and every modifier part, and a roll that cannot be resolved honestly is refused rather than stored with a made-up target. Storyteller-only, 404 for everyone else. Also landed: **the sheet renders from its own document** (a server-side read of the stored document, in fragments an embed can swap, and one past state reachable by number and rendered *from itself*), the **cleared-value bug** that drew a string one character at a time on three viewer-facing pages, and the **timeline read path** -- a character's retained saves and its anchors read back as one ordered rail on the hub, fed by a **classifier** that reads a change report as events (`deltas -> events -> narration`, read-time only) and joined by a `revision` on `DossierTimelineEvent`, so a note like "1 rez" names the state it produced (migration `0022`, `KIND_NOTE`). Two clocks, never substituted: the fiction's authored dates order the rail, and the table's timestamp is shown beside them. **And the phase after it is started**: a situation can now be **wrapped**, which is the commit `sheet-lifecycle-model.md` settled but nothing performed -- each participant's outcome goes through the sheet's own path (a revision with its change report), the scene becomes a `KIND_DEBRIEF` anchor on every participant's rail with its cast named, truthfully refused if any row cannot be committed, and the status stops being a label nobody set. The scenario engine now has its **first act** (2026-12-06d): a Census **walk** -- a cursor row (`CensusWalk`), every answer retained as a state (`CensusAnswerState`, a clear included), and one rail line per completed chapter (migration `0024`), all still through the single `save_census_answer` write path, pinned by 11 tests. Not built yet: most of the rest of the scenario instrument (a sequel order, the narrative content model for anything but the Census, the rest of the driver), anchor/fork browsing, and the play document proper (the whole `SoloSimulspaceExportedModel`-shaped document with a revision marker -- the turn-tracker summary mounts read-only, and the solo-simulspace Stats tab still needs a `./view` export). | Next: the decisions in `scenario-instrument.md` **§7 — eight items, not the six this cell used to name**: §7 grew by two items in the 2026-12-03b work, and item 3 (what a wrap writes) is now answered in code, as the head of §7 says. They are: a scenario record or a new situation kind, which slice follows the wrap, Q4's player's seat, Q8's document, Q19's data source, whether an anchor names its situation, and what a throughline is -- or anchor/fork browsing, which needs no decision at all. **This batch is reviewed and merged** (2026-12-05): `main` fast-forwarded to it, the review's four real defects fixed, and the questions that review opened are Q20–Q23 in `play-layer.md`. The **visibility slice** followed the same day (2026-12-05b): the door is asked of every situation a roll list draws from, an announced roll no longer names a part the cast list is hiding, and the reveal control 404s instead of 500ing -- with Q24–Q26 recorded for what it refused to decide. |
| **Life-Path Character Creator** | **QUEUED (After EP2E Core + MeshNet)** | `GeneratedCharacter.SOURCE_LIFE_PATH` enum/scaffolding already exists in `spacemarches/models.py` and `character_sync_service.py`; full 15-step Life-Path UI & 14 tables live in `TheGam1ngWizard/ep2e-virtual` (`packages/life-path`, `packages/character-options`). | Port Life-Path tables and 15-step wizard after EP2E core content & Point-Buy v2 creator are complete. |
| **Spacemarches Discord Bot (`run_discord_bot.py`)** | **PAUSED** | Persistent views, `/link`, `/dossier`, `/intake`, `/debrief`, and `start_discord.cmd` are implemented. Paused until character creator & EP2E content stabilize. One thing landed while it is paused: a general **`/dice`** (2026-12-06; renamed from `/roll` the same day), public by default, reading the notation players already know (keep/drop, exploding, reroll, advantage) through the MIT `d20` engine, with our own limits and refusals around it, plus optional **crit modes** (`crit:dnd\|exploding\|ep`, with `target:` for Eclipse Phase's ladder) that only *read* the dice, and since 2026-12-07 a **`source:`** option that reads the number off the caller's own linked sheet (`/dice 1d100 crit:ep source:Infosec`) through the *same* `sheet_stat_service.option_for` the web roller calls -- one selector, two surfaces. **Its registration is one bulk request**: any single description over Discord's 100-character cap gets the whole batch a 400, which is how a server can show no commands at all while the bot stays online -- two such descriptions were found and fixed on 2026-12-07c, and the caps are now pinned by `RegistrationLimitsTests`. It is deliberately not wired to anything: it writes no row (a `source:` *reads* a character; nothing about it is stored), so `roll_service` stays the only write path for tests. The one rule it consults is `success_test`, for the EP reading -- and the readings say so when they cannot read a roll, rather than staying quiet. Advantage is refused (not ignored) where it could not change the roll (`docs/discord-bot.md`, D1-D3). | Later: more read/sheet commands (`/dossier sheet` / stats lookup) pulling linked `GeneratedCharacter` summaries -- `/dice source:` now reads one, read-only (`docs/discord-bot.md` D2, Q3). |
| **Misago Forum SSO (OAuth2 IdP)** | **PAUSED** | Phase 1 (Django `django-oauth-toolkit` IdP + `/accounts/oauth/userinfo/` + `docs/misago-oauth-setup.md`) is complete on `production-readiness`. Paused while user sets up Docker for Misago. | Later: register Misago OAuth2 app in `/admin/oauth2_provider/application/` and test end-to-end SSO login. |
| **Deadletter Mail (Core Physical Mail App)** | **BACKBURNER** | Domain privacy, screening, rate limiting, and unwired `letters/staged_http.py` / `staged_urls.py` are implemented on `production-readiness` (see `deadletter_mail_engineering_handoff.md`). | Hold live route cutover and `docs/reputation-backlog.md` until Spacemarches focus shifts back. |
| **Mesh App (Hex Bingo / Simulspace boards)** | **SHIPPED (2026-12-08); the roadmap's S1 landed 2026-12-09** | Public wiring, the shared board, and a deploy that may load content, in three commits pushed to `production-readiness` **and** `main`: `6d31ca9` (Mesh App tab + portal card, hub at `/spacemarches/meshapp/` with the catalogue by tier, public challenge creation and board building, tiers renamed to the EP Zone Stalkers colours **Green → Orange → Red → White**, XP → **REZ** — migration `0026`), `51590b8` (**shared boards**: `bingo_standard`/`goals_map` tiles are ownerless and each member marks their own with `HexTileClaim`, `HexBingo` records the lines/tiers/board each person finished — migration `0027`; knockout keeps its single owner; Discord marks adopted once at link time via `services/hex_service.attach_discord_identity`), and `4099122` (**all five seed commands take `--create-only`**, so content may be loaded on a routine deploy). Brief and decisions D1–D10: `docs/mesh-app.md`; dated record: `docs/hex-bingo-handoff.md`. Tests: `spacemarches/test_hex_bingo.py` = **76**. **Slice 3 (2026-12-09, `98bf669`)**: a board can be edited after it exists -- rename, status, **archive/restore** (a timestamp, so archiving never erases what the board was), a per-node editor in every mode, grid add/remove rings through `hex_engine.resize_grid`, and named co-Storytellers (D11-D12) -- plus labels that wrap and shrink to fit the cell with the coordinate raised under the tier (D13). **Slice 4 (2026-12-10, `8bbd60d`)**: every cell is **named** `<Tier>-<Letter>` (`White-C`) instead of showing its axial pair, derived at read time from the whole board and drawn by the SVG, the PNG and the JS alike; a scarce tier is **placed** (band corners first, then the biggest gaps, a band that runs out handing its leftover positions **one** tier down) rather than sprayed by a weighted dice roll; a resize **re-deals** the bands while keeping what still fits and holding every marked or hand-titled tile exactly as it was *(— **superseded by D24** on 2026-12-09: a resize is now additive and re-deals nothing. The sentence stays because it was true when it was written, and because the behaviour it describes is what a reader will meet on a board built before then)*; and `MAX_GRID_RADIUS` rises **3 -> 5** (91 tiles, the builder's radius options now come from the engine's constant). Brief, decisions D14-D18 and the as-built record: `docs/mesh-app.md` §13; dated record: `docs/hex-bingo-handoff.md` §12. **Labels that fill the cell (2026-12-10, D19/D20)**: the label may use every line the hexagon has room for (the ellipsis moved to the last line only), the horizontal buffer became **2px a side** instead of 90% of the chord, and the first line is computed from the selector's own descent rather than a fixed fraction — so the report's own example went from `Trace & Co…` on one line to three. As-built: `docs/mesh-app.md` §15.7; dated record: `docs/hex-bingo-handoff.md` §13. **A difficulty layer with elites (2026-12-10, D21)**: a board's difficulty is now a **layer over cells** — `hex_engine.layer_tiers` is the one place a tier is decided, `map_ring_to_difficulty` is its ring branch and answers exactly what it always answered (pinned cell for cell over R1–R5) — and the third profile **Hotspot Elites** plants `max(1, radius // 2)` White pockets on the board's **inner half**, at least two steps apart, seeded by the session code (so a resize re-derives the layer rather than storing it), with `max(ring_tier, 4 − steps_to_nearest_elite)` propagating the boundary outward: the interior gains hard ground and no cell is ever easier than the ring law. Reachable in the builder's **Difficulty layer** select, named by the canvas chip from the model's own choice labels (`Outward Frontier` / `Inward Core Breach` / `Hotspot Elites` — the old prose is `help_text` now, migration `0029`), and offered by Discord's `/bingo start` as well. The plan behind it, and the four slices after it (the charting loop, the tile clock, Scavenger evidence, rep networks) with their questions as Q20–Q26: `docs/meshapp-roadmap.md`. Brief/as-built: `docs/mesh-app.md` §16; dated record: `docs/hex-bingo-handoff.md` §14. **More lines when the cell still has room (2026-12-10, D23)**: the three-line label cap is gone — `label_line_ceiling(size, font)` is the cell's own answer (bands that sit inside the hexagon with room for text: 15 at R5's floor font, 9 at R3, 1 at a 14px cell), the fitter tries line counts **fewest first** so a label is laid out against the widest budget that holds it, and the ellipsis path takes the block that carries the **most characters** (a levelled budget shrinks as a block descends, so nine lines can carry less than six). **What an empty cell shows (2026-12-10h, D22a)**: a cell with no content draws the band it is **next to** — `hex_engine.display_bands` is the one derivation (its own band when it has content, the highest filled neighbour's when it does not, grey **Uncharted** when nothing filled touches it, one hop, no cap), a checkered edge (`CHECKER_DASH`) in all three renderings, **no badge and no invented name** on a grey cell, and `target_difficulty` untouched — placement, tier bingos, the resize re-deal and a command naming a cell all keep reading it. The names follow the paint (the user's F1), fog of war keeps its own reading, and `CONTENT_BANDS` is now the only answer to which bands a challenge may carry (band 0 is a display value that no form offers and no editor accepts). Brief/decision/as-built: `docs/mesh-app.md` §17, §17.8, §17.9; dated record: `docs/hex-bingo-handoff.md` §16. **A resize adds a ring and moves nothing (2026-12-09, D24)**: a resize is now **additive** — every surviving tile keeps its band, its challenge, its owner and its text, because a board people are already playing against is a **record** (until this change, growing a radius-2 board moved **6 of 19** challenges and re-banded **8 of 19** cells, and shrinking it back brought the bands home but never the challenges — "adding an additional row changed the placement of all the existing locations"); the added ring takes its band from `layer_tiers` read for the new shape and arrives **unassigned**, which is exactly what S2's charting pass writes into, and a hotspot pocket is never re-drawn on ground already on the board. `retiered`/`reallocated` stay in the engine's report and are now always 0. Brief/as-built: `docs/mesh-app.md` §19; dated record: `docs/hex-bingo-handoff.md` §17. **The difficulty follows the challenge, not the ring (2026-12-09, D25)**: an added cell is now **undefined** (it stores `UNCHARTED_BAND` = 0) and what a reader sees on it is a **gradient** from the challenges placed around it — a band *b* reaches exactly *b* steps, one band lower per step and never below Green, so a White lights `3, 2, 1, 1` while a lone Green lights the six cells touching it (exactly where D22a's one-hop rule already put it). `layer_tiers` is therefore read only when a board is *created*: a growth no longer reads the layer at all, so it cannot plant a hotspot pocket on old ground either. This answers "the outer ring is defaulting fully to white" — the ring law's outermost ring is band 4 at every radius, and one-hop inheritance copied the old edge's White across the new ring, so a grown R2 board read `1,2,4,4` — and supersedes D22a's F3/F4 and D24a. Browser check: White **unchanged at 4 cells**, the whole change landing on Orange 5 → 11 and Red 7 → 19. Brief/as-built: `docs/mesh-app.md` §20; dated record: `docs/hex-bingo-handoff.md` §18. **The difficulty grid (D27, briefed and measured 2026-12-09 — not yet built):** the user reported that an inward (Core Breach) board gives one White cell at the centre and "a *ton* of green unassigned", and rejected simply inverting the law: *"on smaller boards we still want a distribution of all 4 colors... creating a difficulty grid - balanced where corners and center are basically on a grid"*. Measured: at R4 inward the ring law is the outward ladder reversed ring-for-ring, so the two easiest bands land on the two biggest rings — **1 White / 6 Red / 12 Orange / 42 Green**, where outward R4 is 7/12/18/24; a real generation gave 61 cells, 13 filled, 48 unassigned (the library holds 4 items per band = 16, so re-banding cannot fix the rest); and it is a **win-condition** defect, because a tier bingo demands every cell of the band — 42 claims for Green against 1 for White. Three constructions were prototyped and measured before choosing: inverting the band (fixes R4 but R1 still has two bands), seven anchors with a nearest-anchor mosaic (blobs, not a grid), and a lattice with a lean (which exposed an inverted lean sign, a mod-4 period whose dial had dead zones, and a radius-fraction lean that collapsed R1). The chosen law is a **lattice `frac((q + 2r)/8 + lean·ring/4)` cut by the integrity mix**, the profile deciding only which end of the ladder is hard, and a guarantee pass giving every board all four bands (R1 needs one move; R2–R5 none). `starting_integrity` (1–9, low = harder, read **once at creation**) becomes the intensity dial. Tests: `test_hex_layout.py` = **41**, `test_hex_bingo.py` = **121**, `test_hex_edit.py` = **49** (49 includes the canvas sign-in door). **BUILT 2026-12-10i — the grid shipped as one parameterised pipeline, and not at the brief's spec.** `hex_engine.GridSpec` holds the whole algorithm (period, basis, phase, lean, lean_rings, mix, guarantee, salt) and `generate_bands(cells, *, profile, integrity, spec=None, seed="")` is the one generator both ring profiles route through; a generation mode *is* a spec (`GENERATION_MODES`, `resolve_mode` falls back to the shipped one so an unknown name cannot fail to build a board) and a randomised mode is a spec with a non-empty `salt`. **Shipped: period 9, basis `(1,3)`, lean 0.25** — the brief's period-8 basis-`(1,2)` lattice takes only **eight** distinct values, so a dial that moves a band boundary across them could not move it at all: integrity **4, 5 and 6 produced the same R4 board**. Period 9 gives 33 values at R4 and **9/9 distinct boards** at R2–R5; the brief's lattice is kept as the `brief` mode, and `docs/mesh-app.md` §22.5/§22.6 carry their corrections annotated in place (both said period 8; one said "all nine levels produce a distinct board", which was measured on the mix table and was false of the lattice). `starting_integrity` 1–9 is read **once at creation**; a resize still reads the layer never (D25); hotspot is unchanged and still `max(map_ring_to_difficulty, the hotspot law)`, so that function keeps a caller and its R1–R5 pin (D27f, with whether hotspot should sit on the grid's base left as **Q23**). **D27e answered by the user: an unfilled cell keeps its band and its label** — do not solve thin supply by shrinking bingos, because production carries far more content than this checkout; no code changed for it, which is why it is recorded. **And D26, the curation surface, shipped in the same pass**: placing/changing/clearing a node's challenge is the **board Storyteller's** (`hex_access.can_curate_board`) while editing or retiring a **library item** is **its author's or staff's** (D26c, the user's answer; `can_edit_challenge`), through `GET|POST /spacemarches/api/hex/<code>/library/` and `/curate/` and a **Curate this node** section in the node drawer; clearing returns a node to band 0, a placed item's tier becomes the node's band (D14/Q8), a retired item writes nothing to any tile and is offered **Restore** on the board that carries it, REZ is editable and bounded to the product's ladder (1–4, read off `CONTENT_BANDS`), and a **tier edit re-bands every tile holding the item across every board** in one statement — **recorded as a stopgap** (D26d), because where a tile's band is meant to be decided is S2/S5's reputation/activation model. The bug pass found a real defect: `_session_queryset` prefetches `tiles`, so `api_hex_tile_update` answered with the board as it was **before** the write (`display_tier`/`selector` of the cell just edited); both endpoints now read the node out of the board payload (`_tile_from_board`). Tests: `test_hex_bingo.py` = **129**, `test_hex_edit.py` = **81** (32 curation), `test_hex_layout.py` = **41**; full suite **1593 OK, 1 skipped**. Records: `docs/hex-bingo-handoff.md` §19 (D27) and §20 (D26); briefs and as-built: `docs/mesh-app.md` **The submission rail — a player charts, and a mark gets its evidence (D28–D31, built 2026-12-10j, landed as `eed4b1f`)**: a signed-in player charts an unassigned node — selecting a library challenge **or** writing one fresh, with a reason for the tier they claim — and the board’s Storyteller accepts or refuses it; a player who has *marked* a node documents it with the words of the Discord message that recorded it, rendered as an archive card (the captured author, the message, `PASTED BY THE PLAYER`, *Open in Discord*). `HexTileSubmission` + `HexSubmissionRating` under migration `0030_hex_submission_rail`, with uniqueness as a **partial** constraint (`hex_one_live_submission_per_kind`, excluding rejected rows) so a refusal never takes the node from the person; `services/hex_submission_service.py` is the only writer and acceptance **delegates** to `place_tile_challenge`/`update_tile` (D29, no third write path); `GET|POST /spacemarches/api/hex/<code>/submissions/` bounded by `SUBMISSION_PAGE = 40` (one row past the page, so *truncated* is a fact); the gates live in `hex_access.can_submit` (any signed-in reader, D28) and `can_resolve_submission` (the Storyteller, D30), and submitting **joins the board** through `hex_service.get_or_join_participant` (the one spelling of “join”). Evidence is **accepted as it is written** (a Storyteller may only reject it), a link without the words is refused, and *documented* is a **derivation** (`documented_nodes` = your marks ∩ accepted evidence rows) that the node drawer shows as an Evidence chip; rating is advisory (**Q31**). Tests: `test_hex_submission.py` = **61**; brief/as-built `docs/mesh-app.md` §23 (§23.8); dated record `docs/hex-bingo-handoff.md` §21. **Not built:** D32 the frontier mode (**Q33**), the bot-side capture, image attachments (**Q34**); **Q32** (what bounds submissions) is open — only the unique key ships. §21, §22. **The gradient now starts one ring further out (D33, 2026-12-10l):** `display_bands` deducts the hops a cell has walked (`source - taken`) rather than one more than that, so a cell touching a White is **White ground**, Red begins two hops out, and a band still reaches its own number of rings (White lights `4, 3, 2, 1`); the floor, the reach and the fog switch are untouched. Six expectations that had pinned the old reading were re-tuned (five in `DisplayBandTests`, one in `test_hex_edit`), and the live check on `L101DD` moved the empty tiers `1:7, 2:25, 3:12` → `2:7, 3:25, 4:12`, with the drawer and the chart form's claimed-tier default reading **White** beside White. Full suite **1654 OK, 1 skipped**. Records: `docs/hex-bingo-handoff.md` §22; as-built `docs/mesh-app.md` §24.7. **Still to build:** D34/D35 (generation as a gradient from placed seeds, three selectable algorithms, a shareable seed) and D36 (the entry rail) — answers in `docs/mesh-app.md` §24.3. **D34 is mid-flight in the working tree**: its wiring (model fields + migration `0031`, builder and header chips, parse/store, 3 green wiring tests) is written and the engine law is not, so `test_hex_bingo` sits at 137 tests with exactly 5 red — see the **Handover — 2026-12-10l** checkpoint below for the settled design, the measured numbers and the exact next steps. | Next is the roadmap’s own order (`docs/meshapp-roadmap.md`): **S2’s propose step is built** (D28–D31) — what is left of S2 is the window (**Q20**), lock and rep (**Q15/Q16**), gated on **Q13**’s frontier definition (now also **Q33**) and **Q14**; **S4** partly exists now (documenting a mark already stores a Discord link, message id and capture, while the scoring catalogue and the deletion story — **Q22** — remain S4’s). New and the user’s: **Q31** (what an advisory rating does), **Q32** (what bounds submissions), **Q34** (image attachments), alongside the standing **Q27** (a shared-board curator role), **Q28** (intensity as its own field), **Q29** (does a resize re-derive the grid — recommendation: no) and **Q30** (the runs). Then **S3** the tile clock (**Q21**), **S5** rep networks (**Q25**), **Q23** derived vs placed hotspots. Later: anonymous marking (**Q1**), the Incremental mode (**Q3**), admin for the new tables. Browser checks: 2026-12-08, 2026-12-09 and 2026-12-10j for the rail — `docs/hex-bingo-handoff.md` §15–§16 and §21, demo boards `K4FR7A` / `XY8KOG` / `3WFYUI` / `3RP2M6` / `L101DD`; **2026-12-10m** on `XST4FQ` (a radius-4 inward board built under D34: 61 badges, no console errors, chips `Layer Inward Core Breach · Generation Coarse Anchor Grid · Seed XST4FQ`). **D34/D35 landed 2026-12-10m:** creation is a *gradient from placed seeds* (`bands_from_seeds`, 1-Lipschitz, so a three-band neighbour cannot happen) instead of a lattice cut (§22); three selectable patterns shipped (`rimcore` / `coarse` default / `jitter`), a shareable `generation_seed` on the board header, and `hotspot` routes through the same one law — `docs/mesh-app.md` §24.8. **D37/D38 landed 2026-12-10n:** the radius range is **3–7** (was 1–5/5) — `hex_engine.MIN_GRID_RADIUS`/`MAX_GRID_RADIUS`, enforced by the builder, `resize_grid` and the Discord command (whose range is now imported from the engine), with a **soft rail** on `create_hex_session` that warns instead of refusing, and a legacy R2 board that may still be grown *into* range but never shrunk out of it — and the drawing box became a **floor**: `hex_svg.MIN_CELL_SIZE` (the cell an R5 board gets) means R6/R7 grow the canvas (928×826 / 1056×936, cell 36.88 both) while R1–R5 are unchanged, with the page panning and a zoom control (Fit / 1:1 / − / +). The tile panel was fixed in the same pass: it scrolls as **one column** under a fixed header (its foot — claim button, toggles, node editor, forms, submission rail, curator picker — is 1424 px of content in an 865 px panel and used to be painted past the bottom of an `overflow: hidden` box), and the curator's library list became a **selector** (search + tier filter + a native select). `docs/mesh-app.md` §25 (D37–D38, Q37–Q38);  **Anyone may chart a node, and the board decides how it approves (2026-12-11, D39/D41/D42):** the chart door no longer asks for an account — an anonymous reader charts as the board's single **Audience** seat (`HexParticipant.is_audience` + a partial unique constraint, migration `0033`, `hex_service.get_or_join_audience`), choosing from the catalogue of challenges the board **does not already carry**; a signed-in reader may additionally describe one of their own. `hex_access.can_submit` is `True` for everyone, and **staff became the fourth way to hold Storyteller authority** (D42, checked before the other three, with `is_owner` left alone so naming co-Storytellers stays the creator's). The board's Storyteller sets `HexSession.chart_approval` — `st_custom` (a ruling is awaited) or `st_all` (a chart is written as it is submitted, through the same writer, by `_accept_submission`, with `resolved_by NULL` and a reason that says a rule did it) — from the manage panel's **CHARTS** select. The entry rail half of the same ask (D40, the lobby trigger and its deploy dial) is **decided and not built**: §27.3 of `docs/mesh-app.md` carries the design, and §26.3 now records the user's four answers beside the questions. Footer of the pass: **Q39** (a library whose items are all placed leaves an anonymous picker empty) and **Q40** (the duplicate-chart refusal names a fact about this board). Records: `docs/mesh-app.md` §27 (D39/D41/D42 as built, Q39–Q40, and the five mistakes), `docs/hex-bingo-handoff.md` §25. Browser check on `1RK1DT` (127.0.0.1:8022). |
| **Sign-in surface (accounts / allauth)** | **SHIPPED (2026-12-10)** | One registration door and one Discord door: `/accounts/register/` redirects to `/accounts/signup/` (URL and name kept, so bookmarks and QR links resolve), a new account lands on `/accounts/status/` (`ACCOUNT_SIGNUP_REDIRECT_URL`), every Register link in the chrome was repointed, the Discord door is a blurple button **above the form** on both auth pages from a single include with the mark drawn inline as SVG (no binary asset committed), the two retired templates are deleted with their copy kept verbatim, and the hex canvas's dead `Sign in to mark` button is now a link the view builds carrying `next=<board>`. Losses recorded rather than hidden: the QR `?source=` attribution, the view-level rate limit (allauth's `signup` budget replaces it), and the sign-up visibility defaults. Brief, decisions A1-A6 and the as-built record with browser evidence: `docs/auth-surface.md`; `docs/registration-validation.md` carries a retired-page banner saying which of its claims still hold. Tests: `accounts.test_navigation` (SignInDoorTests), `accounts.test_registration` (rewritten), plus updates in `test_account_layout`, `test_auth_theme`, `test_deadletter_palette`, `letters.test_privacy_intake`. | Later: the OAuth round trip needs real `DISCORD_CLIENT_ID`/`DISCORD_CLIENT_SECRET`; a human glance at the mark on `/accounts/login/` before this goes public. |
| **Production Deployment (InMotion / EC2)** | **PAUSED** | `settings_production.py` (HSTS, secure cookies) and `docs/ec2-deployment-guide.md` are ready. Waiting for InMotion server migration to finish. | Provision server, then follow that guide's §3 as written — `check --deploy` → `collectstatic` → `migrate` → the **five seeds with `--create-only`** (a content-only change ships with a deploy; the plain forms are §3.1 and are a deliberate publish). Then move DB/media outside checkout, and switch cache from `LocMemCache` to Redis. |

---

## 2. Review of Recent Local Work (`822b5b6`) & EP2E Content Migration State

Never commit GitHub tokens or secrets into any repository file. Local agents inspecting upstream repos should use local git credentials or environment-configured auth.

### What `822b5b6` ("local agentic work - needs review") Landed
- **Model & Migration:** `Ep2Entry` (`spacemarches/models.py`, `spacemarches/migrations/0006_ep2entry.py`) storing `source`, `pack`, `entry_id` (unique), `name`, `entry_type`, `category`, `description`, `reference`, and verbatim Foundry `system` JSON.
- **Fixture & Attribution:** `spacemarches/fixtures/ep2_entries.json` (**1,042 entries across 55 packs**: `gear`: 658, `trait`: 133, `character`: 69, `sleight`: 68, `substance`: 57, `morph`: 41, `misc`: 11, `special`: 5) + `spacemarches/fixtures/ATTRIBUTION.md` (CC BY 4.0).
- **Seed Command & API:** `python manage.py seed_ep2_data` (`--dry-run`, `--fixture`), `Ep2EntryAdmin`, read-only `GET /spacemarches/api/ep2/` & `/spacemarches/api/ep2/<entry_id>/`, and `spacemarches/test_ep2_data.py`.

### Review Findings & Follow-Ups from `822b5b6`
1. **Binary source files committed:** `822b5b6` also committed `EP2_MultiplicityandSynthesis_Patreon.pdf` (986 KB) and a `.docx` questionnaire in `spacemarches/`. Confirm whether the Patreon PDF should stay in git or be moved out / `.gitignore`d for licensing hygiene. **Decided 2026-12-09b, by the user — this finding is closed.** The PDF **stays served** (its licence wording is the user's to state; the placeholder and the reason it is a placeholder are in `spacemarches/fixtures/ATTRIBUTION.md`), and the questionnaire is **kept in git but no longer served** — moved to `spacemarches/fixtures/eclipse-phase-character-questionnaire-case.docx`. Both were unreferenced; the PDF answered `200` with **986,108 bytes** from a running dev server before this pass, and the only code reading that directory (`views._resolve_meshnet_bundle`) globs `index-*.js` / `index-*.css`, so the move cost nothing.
2. **Resolved backend cleanups from `822b5b6`:**
   - Fixed `seed_ep2_data.py` to raise `CommandError` on missing fixture.
   - Updated `views._serialize_ep2_entry()` to derive `source_url` from `entry.source` (`ep2_service.get_ep2_source_url`), expose extracted `highlights`, `category_label`, `pack_label`, `excerpt`, and `compendium_url`.
3. **Compendium & MeshNet Lookup Wiring:**
   - Added `spacemarches/services/ep2_service.py` (using `nh3` HTML sanitization + per-category stat extraction), `/spacemarches/compendium/`, `/spacemarches/compendium/<entry_id>/`, `/spacemarches/api/ep2/meta/`, Portal & Admin Hub links, and the live **EP2E Lookup** drawer in `terminal.html`.

### Upstream Reference Repositories Reviewed (2026-11-25)

1. **`Bubz43/ep2e`** (Foundry VTT 1.0 system — `88474c5`)
   - Source of all 55 packs now imported into `spacemarches/fixtures/ep2_entries.json` (`source="bubz-ep2e"`).
2. **`TheGam1ngWizard/mesh-net`** (2.0 SolidJS + UnoCSS + Lingui + Dexie rewrite — `c16fbf4`)
   - Upstream source of the compiled bundle in `spacemarches/static/spacemarches/`.
   - **Already in `packages/data-crb` (35 files):** skills, skill packs, rep networks, ALIs, premade characters/egos, traits/disorders/neural damage, psi (`chi`, `gamma`, `substrain`, + `epsilon` in `data-crb-gm`), **infomorphs only** (`crb-digital-form-designs.tsx`), and **partial gear** (beam weapons, kinetic weapons, services, software, weapon accessories, substances).
   - **Already in `packages/data-copt` (4 files):** **only** COPT positive & negative traits.
   - **Still missing from MeshNet's own design-pack catalog:** CRB biomorphs/pod-biomorphs/uplift-morphs/synthmorphs/robots, CRB armor/exoskeletons/augmentations/melee/explosives/railguns/comms/meshware/fabbers/vehicles/creatures, and COPT morphs/augmentations (all now available on the Django side via `Ep2Entry` for CRB, plus `ep2e-virtual` for COPT + Life-Path).
3. **`TheGam1ngWizard/ep2e-virtual`** (Earlier monorepo — `04e1c94`)
   - Contains structured TypeScript definitions ready for porting into `mesh-net`:
     - `packages/core-repo/src/design-pack/sections/` — full CRB morphs, gear, armor, augmentations, vehicles, skills, sleights, traits
     - `packages/character-options/src/design-pack/sections/` — COPT augmentations, biomorphs, infomorphs, synthmorphs, positive/negative traits
     - `packages/character-options/src/life-path-data/` — **14 Life-Path data tables**
     - `packages/life-path/src/` — **15-step Life-Path character creator** (`LifePathStep1EgoFlex` → `LifePathStep15FinalStatsAndDetails`)

---

## 3. MeshNet ↔ Django Integration Contract (`deadletter_mailproject`)

Important architectural boundary: **`deadletter_mailproject` only stores the compiled MeshNet frontend bundle** under `spacemarches/static/spacemarches/`. The SolidJS/UnoCSS/Lingui source code lives in the separate `mesh-net` workspace.

### Files & Entry Points in `deadletter_mailproject`
- **Routes (`spacemarches/urls.py`):**
  - `/spacemarches/meshnet/` & `/spacemarches/generator/` → public Point-Buy v2 shell (`views.generator`)
  - `/spacemarches/terminal/` → authenticated legacy shell (`views.terminal`)
  - `/spacemarches/characters/` → authenticated roster (`views.character_roster`, supports `.json` upload)
  - `/spacemarches/characters/<pk>/export/?format=html|json|md` → sheet exports
  - `/spacemarches/characters/<pk>/link/` & `/delete/` → Dossier linking & deletion
  - `/spacemarches/api/ep2/` & `/spacemarches/api/ep2/<entry_id>/` → read-only EP2E reference data API (`Ep2Entry`)
  - `/spacemarches/api/characters/` (`GET`, `POST` single or batch `{"characters": [...]}`), `/spacemarches/api/characters/<pk>/` (`GET`, `DELETE`), `/spacemarches/api/characters/<pk>/link-dossier/` (`POST`)
  - `/spacemarches/api/sync/` (`GET`, `POST`) → `AgentSaveSlot` localStorage cloud sync
- **Bundle Resolution (`_resolve_meshnet_bundle` in `spacemarches/views.py`):**
  - Automatically resolves `spacemarches/static/spacemarches/assets/index-*.js` and `index-*.css` (falling back to `index.js` / `index.css`).
  - **Build rules for any MeshNet drop-in update:**
    1. Build with `base: "/static/spacemarches/"` and `HashRouter` (`#/...`).
    2. **Strip/disable PWA & Workbox service workers** (`sw.js`, `workbox-*.js`) so Django `@login_required`, CSRF cookies, and `/accounts/` auth flows are never intercepted by a cached service worker.
    3. Keep `window.__SPACEMARCHES_BOOT__`, `window.SpacemarchesBridge`, and `window.SpacemarchesTheme.syncFromMeshNet(presetKey, colorMode)` intact (see `spacemarches/templates/spacemarches/terminal.html` and `spacemarches/static/spacemarches/spacemarches-palette.js`).
    4. Keep single-scroll layout compatibility: `terminal.html` locks `html, body { overflow: hidden; }` and expects MeshNet's internal scrollable container (`overflow-y-auto`) to fill `#root`.
- **Character Persistence (`spacemarches/services/character_sync_service.py`):**
  - `extract_point_buy_summary(raw_data)` parses Point-Buy v2 JSON (`character.ego`, `pointBuy`, `designPacks` / `packs`) into normalized `summary` fields (`aptitudes`, `flex`, `skill_packs`, `morphs`, `traits`, `sleights`, `reputations`, `languages`, `motivations`, `skill_count`).
  - **When adding new EP2E content (biomorphs, synthmorphs, gear, augmentations, or future Life-Path sheets):** verify that `raw_data` design-pack/morph/trait keys resolve cleanly through `extract_point_buy_summary()`, `export_generated_character_markdown()`, and `export_generated_character_html()`, and extend `spacemarches/test_generated_characters.py`.

---

## 4. Database & Schema State

- **Committed `db.sqlite3` note:** The tracked `db.sqlite3` in git only contains 23 legacy tables (through migration batch 44). It does **not** include `spacemarches_*`, `oauth2_provider_*`, `letters_letterrequest`, or `accounts_registrationsource`.
- **On any local checkout after pulling `production-readiness`:**
  1. Install updated dependencies (`django-oauth-toolkit>=3.4`, `discord.py>=2.3`, etc.).
  2. Run `python manage.py migrate`.
  3. Run `python manage.py seed_ep2_data --dry-run` and then `python manage.py seed_ep2_data` to load the 1,042 `Ep2Entry` rows.
- **Spacemarches schema inventory:**
  - `spacemarches/fixtures/ep_questionnaire_schema.json`: 98 questions (`16` core, `76` deep, `6` sensitive_appendix `13d1–13d6`; temporal scopes: `80` present, `10` origin, `5` timeless, `3` fall).
  - `spacemarches/fixtures/ep2_entries.json`: 1,042 EP2E reference entries across 55 packs (`source="bubz-ep2e"`).
  - `OperationSession` & `FieldAgent` (`spacemarches/models.py`): defined in models, admin, and `selectors.py`, not yet exposed in campaign gameplay views.
  - No seed fixtures exist yet for `ArchiveEntry` or `ForumThread`.

---

## 5. Local Dev Commands & Validation Checklist

Run from the repository root inside Conda env `DeadletterMail`:

```powershell
conda activate DeadletterMail
git status --short
git branch --show-current
git pull --ff-only origin production-readiness
pip install -r requirements.txt
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan
python manage.py migrate
python manage.py seed_ep2_data --dry-run
python manage.py seed_ep2_data
python manage.py seed_meshnet_data --dry-run
python manage.py seed_meshnet_data
python manage.py test spacemarches
python manage.py test
python manage.py runserver
```

A local **first load** may use the plain form above. The deploy form of every seed (and the form
in `docs/ec2-deployment-guide.md` §3) is `--create-only`: it creates what is missing and never
modifies what exists, so it cannot rewrite an edit made in the admin. `--dry-run` on
`seed_ep2_data`, `seed_lifepath_data` and `seed_meshnet_data` reports the same split before it
writes anything.

Optional / targeted checks:
```powershell
python manage.py test spacemarches.test_ep2_data spacemarches.test_generated_characters spacemarches.test_views_and_selectors spacemarches.test_schema_and_services
python manage.py test accounts.test_oauth_idp
```

### Browser Smoke Checklist after MeshNet Bundle Drop-In
1. Visit `http://127.0.0.1:8000/spacemarches/`, `/spacemarches/meshnet/`, and `/spacemarches/api/ep2/?limit=5`.
2. Confirm no double vertical scrollbars inside MeshNet and that **Palette & Contrast** drawer toggles, presets, and light/dark/contrast modes stay in sync with MeshNet's internal theme.
3. Build/import a Point-Buy v2 character with newly migrated morphs/gear, verify anonymous export (HTML/MD/JSON), sign in, save to cloud (`/spacemarches/api/characters/`), verify `/spacemarches/characters/` roster rendering, and link to a `CharacterDossier`.

---

## 6. Handoff Rules for Local & Remote Agents

1. **Work on `production-readiness`** unless explicitly instructed to merge to `main`.
2. **Never commit secrets, API keys, `.env`, or GitHub PATs** into code, scripts, or markdown docs.
3. **Never infer test results** — record exact commands run, pass/fail/skip counts, and browser checks performed.
4. **Update Section 1 & add a checkpoint entry below** whenever a MeshNet bundle drop-in, EP2E content pack, or Django schema change lands.
5. **Design questions and discoveries do not live only in the checkpoint log.** A checkpoint says what landed; an **open design question** goes in the topical document for its area as a numbered entry with its options and who decides (`docs/play-layer.md` and `docs/roll-model.md` are the current examples), and a **discovery about how the system works** -- a trap, an overloaded word, a claim that turned out to be wrong -- goes in that same topical document. `docs/README.md` indexes them. Numbered questions keep their number when they close, so commits and checkpoints can cite them.

### Checkpoints

- **The play document: a situation's cast list, and the admin to read it (2026-12-02):** The
  last question the roll model left open -- how a participant is modelled -- is now built rather
  than written down. It was left unbuilt on purpose ("a half-modelled participant list would be
  worse than none"), and the shape that closes it is `SituationParticipant` (migration `0018`):
  a character brings a sheet to roll against, an extra brings a name, and the difference between
  them is only whether the row has a sheet behind it -- the play layer resolves an NPC's test by
  the same rules as a player's, so a drone rolls too. The situation keeps the words it was
  written with: `label` is stored, not read through the character, so renaming a sheet (or
  letting it go -- the FK is `SET_NULL`) leaves a scene readable in its own terms. One row per
  character per situation (`UniqueConstraint` gated on `character IS NOT NULL`); extras are
  exempt, because two people called "Guard" are two people. `services/situation_service.py` is
  the one write path: `add_participant` returns the existing row rather than duplicating a
  character (so a caller can add a whole party without first asking who is in it) and refuses a
  name-less extra; `remove_participant` takes the row without unwriting the tests that were
  rolled, because a cast list is not a history; `characters_in` is the sheets for the parts of
  play that need numbers, and `participant_details()` carries the row's own label for surfaces
  that render a scene. The play layer also gained the admin it never had -- `Situation` (with a
  participant inline), `SituationParticipant`, and `TestRecord` are registered; `TestRecord` is
  read-only for its numbers and non-addable, because the arithmetic belongs to the server and a
  correction is a new roll rather than an edit to what happened. Django stays authoritative: the
  models, the one service, and the admin are the whole surface, and no endpoint was added yet,
  so nothing is exposed before the roller UI decides its shape. Tests: `test_participants.py`
  (11).

- **The record page gets the numbers, and Storytellers get the behind-the-scenes view
  (2026-12-02):** Two pieces, one of them a decision signed off this session.

  (1) **The hub hosts the stats embed** (`c37d1d1` Django, MeshNet `906749e7` on `rework`). A
  second embed entry, `meshnet-stats`, mounts the app's own summary view read-only over the
  document the server cleared for that viewer — no endpoint, no CSRF token, no save path, and a
  readonly node (`views.py::_stats_embed_payload`). The sheet service hands the raw document to
  its **owner alone**, so the panel has two shapes: the owner's document for the component to
  hydrate, and for everyone else the cleared summary the server already renders for the sheet
  page — which is also the no-JavaScript story. The scaffolding both entries need (game scope,
  the design packs that travel with a document, theme, layout, interactions) moved into
  `apps/embed/src/shared.ts`; `apps/embed/scripts/build-embeds.mjs` builds each entry
  separately, because a self-contained bundle with no chunk graph is what Django wants and
  inlining imports only works for a single entry. Bundles: `meshnet-embed.js` 2,915,331 B +
  `meshnet-embed.css` 300,922 B, `meshnet-stats.js` 2,314,344 B + `meshnet-stats.css`
  246,825 B. The sheet bundle is **byte-identical** to the build before the extraction — that
  is the evidence the refactor changed nothing. Two stylesheets can no longer share a filename,
  so the sheet page links `meshnet-embed.css` (the old `style.css` lingers in `STATIC_ROOT`
  harmlessly; `collectstatic` does not clear).

  (2) **`st_only` now reaches a Storyteller without publication**
  (`sheet_embed_service.py::sheet_visibility`). Sign-off: Storytellers frequently need to see
  behind the scenes to help make things happen. Choosing `st_only` is the owner's consent to
  Storyteller eyes; the `public_view` flag asks a different question of a different audience,
  and holding a Storyteller out until a sheet is published would mean the record they need in
  order to make something happen is the record they cannot open. The exception is deliberately
  narrow — it consults the protection field, never the viewer's standing: a Storyteller gains no
  reach over a private sheet (`protection=none`, unpublished → 404, asserted) or a sealed one,
  and read is not rewrite (`raw_data` and the editable state still travel to the owner alone).
  Found on the way: `views.py::_get_accessible_dossier` treated only staff/superusers as able to
  open someone else's record, while the clearance model grants Storytellers `st_only` content and
  the hub decides sheet visibility with `_is_st` itself — so a Storyteller whose clearance named
  a record could not open the page holding it, and the archive link added in `d8f02d3` would
  have 404'd for them. Reachability now follows protection; writing still belongs to the owner.

  (3) **The row of links leads with the character** (this commit). "Characters" now goes to the
  character list — the hubs — and "Sheets" and "Censuses" are gone from the row: both are
  extensions of one character, and a link beside the record tells a reader they stand on their
  own, which is the reading the reframe exists to remove. Nothing was deleted — a census and a
  sheet keep their pages, the portal keeps both inventories ("Characters (N)", "Saved sheets
  (N)", "Censuses"), the hub's own instruments still offer "Start a census for this character"
  and the roster, and the roster's copy now says it is the inventory rather than the start of
  the flow (`Saved Characters` -> `Saved Sheets`). Reported as `HubCentredNavigationTests`,
  which asserts the row carries neither the sheet list nor the census, that both are still
  reachable from the portal, and that the census arrives from the hub.

  (4) **The cast list accepts extras** (`0018_situationparticipant`; decided this session). A
  participant is a character *or* a name: the link to a sheet is optional, so an NPC, a drone or
  a crowd is not made to own a record before it can be in a room. `SituationParticipant` keeps
  its own `label` rather than reading the character's name through the link, and that is the
  point of it -- a situation is a record of what happened, so renaming a character, or letting a
  sheet go, leaves the scene readable in its own words (`character` is `SET_NULL`; the label
  stays). One row per character per situation, `CASCADE` from the situation; extras are exempt
  from the uniqueness, because only a character has an identity to collide over. The write path
  is `services/situation_service.py`: `add_participant` (idempotent for a character, so a caller
  can add a whole party without asking who is in it), `participants_in`, `characters_in` (just
  the sheets, for the parts that need numbers), `participant_details`, `remove_participant` --
  and removing someone takes the row, not the tests they rolled. Reported in
  `test_participants.py` (11). Rolling it out to a surface waits on the play document: the cast
  list is what the roller, the tracker and the wrap ask for first, not a screen of its own.

  Committed together with MetaWizard's concurrent work in the same tree: the admin for the play
  layer (`admin.py`, inlines for the cast list) and the resolution of the participant question in
  `docs/roll-model.md`. Their matrix row for this batch was written against this model and is
  left as they wrote it.

  (5) **The embed was never rendering, and now it can** (MeshNet `1bb7e936`). A read-only study
  of what these packages require from a host turned up a bug sitting under every slice of this
  work: `GameScope` reads `getOwner()` in its constructor and throws without an owner, and
  Solid's `render()` does not open a root of its own — but both embed entries built the game
  scope *before* calling `render()`. The construction therefore threw at module scope, each
  entry's `try` swallowed it, and the mount stayed at `data-meshnet="pending"` for good. What a
  reader has seen on both the sheet page and the hub is the server-rendered copy and nothing
  else: neither interactive embed has ever rendered, and no browser check had been done to
  notice. Nothing was wrong with the typecheck or the bundle, which is exactly why neither
  caught it. Both entries now open the root themselves and mark the mount `"failed"` when it
  throws, so the DOM distinguishes working from starting from broken. Confirmed two ways:
  the constructor's own check, and `packages/reactivity/test/design-scope.test.ts`, which has
  been wrapping its scope in `createRoot` all along — the reason the suite never saw the embed's
  ordering. New guard: `packages/reactivity/test/game-scope-owner.test.ts` asserts the rule in
  both directions. **One browser look still owed:** load a hub (or a sheet page) and check that
  `document.getElementById("meshnet-stats").dataset.meshnet` reads `ready` with a silent
  console.

  Tests: `test_hub_surface.py` 22, `test_sheet_embed.py` 32, `test_participants.py` 11
  (suite **781 OK**, 1 skipped).
  MeshNet's own pre-commit hook runs a real typecheck and caught two mistakes worth keeping: a
  parameter type dropped along with the moved code, and a Solid `render` call passing an element
  where it wants a thunk.

- **Sheet lifecycle infrastructure, the MeshNet embed, and one durable character state
  (2026-12-01, second session):** The Timeline system's ground floor is in. Three pieces.

  (1) **The record's markers and its change report.** Every accepted save advances
  `revision`, stamps `revisedAt`, and never moves `createdAt` — the embedded component ships
  its own `createdAt` on every payload and was quietly rewriting the one field a history
  sorts by, so the record's value now wins. `diff_sheet_documents` reports what a save
  changed as JSON paths with both sides (`pointBuy.aptitudes.cog`, `changed`/`added`/
  `removed`), recursively through dicts, comparing anything else whole, skipping
  `createdAt`/`revisedAt`/`revision` at the root, bounded at 500 changes with a `truncated`
  marker. Only the server sees both documents, so this is the one place a change can be
  reported as what happened rather than as a client's claim; the POST response carries
  `changes` and `revision`. Landed `3309233`.

  (2) **Every accepted save is kept as a state.** `SheetRevision` (migration `0015`) holds
  the whole document as it stood after each save, what that save changed, and who saved it,
  written in the same transaction as the save; the diff carries the before side, so the
  previous state is recoverable without a second row. `stamp_sheet_revision` /
  `record_sheet_revision` are that rule in one place, shared by the builder's saves and by
  the condition path. Landed `83d828f`.

  (3) **A sheet carries one durable state.** `NarrativeCondition` (migration `0016`) is the
  vocabulary as data, seeded by `seed_narrative_conditions` (idempotent; `--prune`
  deactivates rather than deletes): durable conditions a sheet may hold (unscathed,
  hobbled, mutilated, unconscious, incapacitated, captured, doomed, dead, written off) and
  situational ones that end with a scenario and that a sheet refuses (off-screen, planning,
  exploring, chase, fight). `condition_service.set_condition` is the one write path — owner
  or storyteller only — and it is deliberately one write: state block, markers, revision row,
  and where the character has a dossier an anchor, all in one transaction. Downtime belongs
  here too (where someone heals, whether it is paid in reputation or resources, time served
  as a prisoner), which is why the reason and the authored in-fiction date are part of the
  change. The payload gives readers the condition and its wording; note and reason stay with
  the table. Landed `67305a1`.

  **Phase 4's bundle half is also landed**, which the spec below still describes as blocked:
  the `apps/embed` app was built on mesh-net `rework` (third monorepo app, no router/SW/
  roster/DB) and vendored to `static/spacemarches/meshnet-embed/`
  (`meshnet-embed.js` 2,915,093 B / `style.css` 300,922 B, exactly two files), with
  `views.py` gaining `SHEET_EMBED_ENTRY`, an asset-availability check via `staticfiles`
  finders, and `MESHNET_APP_URL` for design links; the page renders without the bundle
  (server-rendered cleared sheet is the no-JS path). Landed `1bd39d6` + MeshNet repo commit.
  Still unproven: **rendering in a browser** (the dev harness at `apps/embed/dev-fixture.json`
  is the way in), and `MESHNET_APP_URL` is unset so design links resolve relative.

  **Reference pass done too:** `Bubz43/ep2e` (master, `88474c5`, v1.3.3) read over — chargen
  and play are two applications with no creation flag; the mutable units are items with their
  own ids; time is a single world clock; favours are per-network counters separate from the
  reputation score. Written up in `docs/sheet-lifecycle-model.md`, which is now the authority
  for this track and records the decisions above plus the two answering questions: a
  scenario/simulspace is **neither** a build block nor a play-state block but its own record
  (participants, own in-fiction clock, transient state, a wrap that commits through
  `set_condition`), and there is **no single authoritative clock** because characters are
  written across the whole timeline, so dates are authored and wall-clock is audit only.
  Tests: full suite **698 OK (1 skipped)** at `97be8b0`.

- **Dossier hub (the holding cell) + Phase 4's Django half (2026-12-01):** The old single dossier
  page was split so one character owns **one authoritative record** and each exploration of it sits on
  its own nested page. `dossier/<slug>/` and `dossier/id/<pk>/` are now the **hub** (`dossier_hub`,
  `dossier_hub_by_id`): identity + provenance, governance (shared protection / reassign / security-log
  partials), at-a-glance counts, and an instrument menu grouped **Questionnaires · Scenario paths ·
  Records** — Profile Questionnaire, Eclipse Phase Census, Narrative Rail, Clearance-Tiered Files,
  Point-Buy Sheets. The questionnaire moved one level down to
  `dossier/<slug>/questionnaire/` (URL) under the *original* names `dossier_detail`/
  `dossier_detail_by_id`, so all ~40 existing links/tests that mean "read this dossier's answers" kept
  resolving untouched. Each census nested under its character at
  `dossier/<slug>/census/<census_pk>/` (and the pk spelling), validated by an `EclipsePhaseCensus`
  FK check; census detail and the public census review link back to the hub only when the hub would
  actually open for that viewer (`_dossier_hub_link`). `services/dossier_hub_service.py` is the
  registry — a scenario-path instrument is one builder + one card; shared state comes from
  `_dossier_console_context()` and four partials so the hub and the questionnaire page cannot drift.
  Navigation repointed at the hub: dossier list, roster, census list/detail, `bucket_views.dossier_url`,
  `serialize_generated_character(dossier_url)`, the MeshNet boot payload (`dossiers[].url`), and the
  protection/reassign POST redirects. **Phase 4 Django half:** `services/sheet_embed_service.py`
  (`sheet_embed_payload`) is the single authorization point for both the new
  `GET /spacemarches/api/characters/<pk>/sheet/` endpoint and the rendered mount — `raw_data` only ever
  travels to the sheet's owner, sealed sub-sheets arrive as stubs (id + public puzzle prompt, never the
  label/payload/answer), and unclaimed / non-public / draft / `st_only` faces get a 404 rather than a
  redacted record. ST reads are logged with note "Embedded sheet read". The mount
  (`dossier_sheet_embed.html`, routes `dossier/<slug>/sheet/<sheet_pk>/` + pk spelling) renders a
  server-side copy of that same payload inside `<div id="meshnet-sheet" data-sheet-api=…
  data-sheet-mode="edit|read">` with `#meshnet-sheet-payload`, for the bundle to take over. **Bundle
  half is blocked:** the unminified `mesh-net` source is not checked out on this machine (only
  `Code Bases/mesh-net.netlify.app`, a published build, and the compiled `static/spacemarches/assets/`
  bundle) — the embed contract to implement there is documented in
  `docs/spacemarches-dossier-bucket-spec.md` §3e. Tests: `test_dossier_hub.py` (24) + `test_sheet_embed.py`
  (22); full suite `test spacemarches accounts` **353 OK**, `check` + `makemigrations --check` clean.
- **SCP dossier bucket Phases 2–3 + shared "Enigma Infrastructure" auth theming (2026-12-01):** (1) **Phase 2 — owner console:** `spacemarches/bucket_views.py` + `templates/spacemarches/dossier_bucket.html` (linked as "Bucket console" from the dossier page). Owner-only CRUD for sections, timeline entries (with forks) and secret overlays, shared lock fields (`_bucket_lock_fields.html`: gate kind, rep network + threshold, public puzzle prompt, bypass cipher, SCP redaction stamp), live viewer reputation, the security log, and **`?preview=public`** — which replaces the console with exactly the payload an anonymous visitor receives (no session unlocks, no owner bypass). Junk clearance input is clamped, never trusted. (2) **Phase 3 — publication rendering:** `_bucket_publication.html` renders clearance-tiered BIO files, the chronological timeline rail with fork markers and sealed sub-sheets on the dossier publication; each locked block shows its redaction stamp, public prompt/hint and a **cipher terminal** posting `action=unlock_block` / `unlock_overlay` to the same page (one verification path via `clearance_service.submit_cipher`); revealed blocks label how they opened (rep / cipher / ST, logged). The character publication carries the sealed sub-sheet panel for its sheet. (3) **Phase 6 first pass — shared login palette:** the auth pages no longer wear Deadletter chrome regardless of origin. `accounts/theme.py` is the surface registry (each surface → `--ei-*` tokens) with `SurfaceMemoryMiddleware` (remembers the product from the path) and the `auth_theme` context processor; `templates/account/_auth_shell.html` is the shared door, extended by `account/login.html`, `account/signup.html`, `account/logout.html`, `socialaccount/login.html`, `registration/login.html`, `registration/register.html`. Resolution: `?src=` → session → referer → `?next=` → default; unknown values fall back (nothing unvalidated reaches a template). Spacemarches' tokens point at the live `--sm-*` Material tokens and the shell loads `spacemarches-theme.css` + the pre-paint cache reader, so the login page inherits the visitor's existing MeshNet palette preset; Deadletter's are literal until that app is wired to the MeshNet palette implementation — **when it is, only `accounts/theme.py` changes**. Tests: `spacemarches/test_bucket_console.py` (26) + `accounts/test_auth_theme.py` (18).
- **SCP dossier bucket (Phase 1) + `origin/main` merge decision (2026-12-01):** Two things landed together. (1) **Merge decision:** `origin/main`'s `bfb2baa` ("AI STUDIO MERGE") is a *stale-base snapshot*, not feature work — 1 commit off the common base `3cd4abc` versus this branch's 98; its `spacemarches` stops at migration `0005`; its MeshNet bundle carries **no** Django adapter wiring (`lifepath_url`/`compendium_url`/`__SPACEMARCHES_BOOT__`/`SpacemarchesBridge` all absent); and it contains **none** of the `DossierSection` / `CharacterSecretOverlay` / `DossierTimelineEvent` work its own message described (the referenced `46b17fa` was never pushed — the push died on an expired PAT, HTTP 401). Merging it as-is would delete 115 trunk files including migrations `0006`–`0013`, so **no content was merged from `main`**; its only unique assets (a React/Vite scaffold) were quarantined under `archive/ai-studio-webapp/` with a provenance README (licence-heavy PDFs and the byte-identical handoff `.md` deliberately excluded). (2) **Rebuilt by hand in Django:** new `ClearanceGated` abstract base + `DossierSection`, `CharacterSecretOverlay`, `DossierTimelineEvent`, `ReputationGrant` (migration `0014_scp_dossier_bucket`, `ProtectionAccessLog.TARGET_CHOICES` extended), and `services/clearance_service.py` as the single server-side choke point — sealed blocks are reduced to redacted stubs before serialization, so no secret ever reaches the browser. Clearance paths: owner → Storyteller (`st_only`) → reputation (`ReputationGrant` ledger summed, plus the viewer's *highest* own-sheet score, never a stack) → bypass cipher (reuses `protection_service` hashing/session/log) → public. New routes: `GET|POST /spacemarches/api/dossier/<pk>/bucket/` (filtered bucket + `action=cipher`) and `GET /spacemarches/api/characters/<pk>/secret-overlays/` (owner / ST / published sheet only). Admin registered for all four models. Tests: `test_dossier_bucket.py` (21). Spec + phases 2–5 (owner authoring, publication rendering, MeshNet-as-embedded-sheet, cross-dossier cipher trails) in `docs/spacemarches-dossier-bucket-spec.md`. Verified: `check` clean, `makemigrations --check` clean, `test spacemarches` **218 tests OK** (197 prior + 21 new).
- **Review-view decorator repair (2026-12-01):** `ba4367b` inserted `character_review_by_id` between `census_review`'s decorator and its `def`, leaving a doubled `@require_http_methods(["GET", "POST"])` on the new view and **`census_review` with no method guard at all**. Restored one decorator each (both now 405 on PUT/DELETE, verified against a live server and the test client); also fixed the sibling sheet list on `character_review.html` (it printed the *current* character's source label for every sibling — now `sibling.get_source_system_display`), removed a duplicated `DJANGO_SKIP_DOTENV` line in `test_settings.py`, and un-mangled the checkpoint bullet that `5a435af` merged into the wrong heading.
- **Discord bot parity (2026-11-30):** Pushed the Life-Path web changes into the Discord bot so the two surfaces don't diverge (Django stays authoritative — both surfaces go through `lifepath_service.py`). (1) Flex label: all 4 Discord button labels now read “⚡ Flex: Reroll Last (N left)” (`discord_lifepath.py`, the view + footer). (2) Roll-vs-Bypass: the “pick” select (entries), the “choice” select (pending choices), the typed-value modal (`cmodal`), the “/lifepath choose” slash command (both pending-choice and table-match paths) all pass “bypass=True” into `perform_step_roll` / `resolve_pending_choice` — the events/history they write are flagged “Bypass: Choose Selection” (was: plain “Chosen”), identical to the web wizard. “/lifepath roll” remains always-random (no bypass). (3) The “/lifepath choose” command description now names the audit flag. (4) The pick-select placeholder now reads “Bypass: Choose from {table} (deliberate pick)”. Step 15 overflow reassignment was already shared (both surfaces call `reallocate_step15_overflow`); no change. Tests: 3 new Discord bypass tests in `test_lifepath_bypass.py` (component pick + slash choose + roll-never-flags). Note: the web Roll button need NOT be re-checked in Discord (it never had the obtuse double-duty bug there), but the choice UX was already split for parity — only the flag + label needed alignment.- **Roll-vs-Bypass UX + Flex label (2026-11-30):** Tweaked the wizard buttons. (1) Flex Reroll labels now read "⚡ Flex: Reroll Last (N left)" everywhere — all 4 template button sites, the helper line under the wizard header, and the 4 Discord bot button labels (`discord_lifepath.py`). (2) Roll semantics: the “🎲 Roll” button now always random-rolls (`roll_only=1` in POST; the view ignores any stale `chosen_entry_code`), while the row/value selector next to it enables a separate “⚡ Bypass: Choose Selection” button (JS-synced `disabled` state, both in the step-roll form and in the pending-choice form; free-text choices get an enabled bypass button). Both submit paths post `bypass_choice=1`; the server flags the event “Bypass: Choose Selection” in history (service-level `bypass=True` on `perform_step_roll` / `resolve_pending_choice`; `resolve_pending_choice` still records “Rolled” for auto-rolls, “Chosen” for legacy deliberate selects). The wizard History panel renders the roll label as a tag, highlighted for bypasses, and the final Markdown export / sheet notes pick it up via `format_lifepath_events`. New tests in `test_lifepath_bypass.py` (11 tests, service + web). The existing step-roll “Or choose a row” select now defaults to “— Random roll —” (empty) and no longer affects a bare “🎲 Roll” click.

- **About page (2026-11-30):** Added `/spacemarches/about/` (public, linked from the topbar) + a ~200-line About page covering what Spacemarches is, Eclipse Phase and the EP2E setting, attribution (with links to EP2E & the EP Census schema), onboarding flows, what the project is NOT, the long-term direction (narrative tracking), and the community links (Discord, GitHub org). Tests in `test_about.py` (3). The page previously had no docs checkpoint — this entry fills the gap.
- **Life-Path pass 2 + per-character publication route (2026-11-30):** Four follow-ups on the Life Path wizard + public review. (1) Flex Reroll clarity: button labels now read "⚡ Flex: Return to Last & Reroll (N left)" across all 4 use sites, with a helper line under the wizard header (revert-the-last-roll semantics, hardcore note). (2) Step 15 overflow reassignment: `lifepath_service.reallocate_step15_overflow` now validates EP rules (active→Active/Know, Know→Know only, rep→rep networks; partial moves capped at excess) and a new POST route `lifepath/<pk>/overflow/` + `lifepath_overflow` view wires it to the wizard — one form per overflow in the Step 15 panel (target select + amount prefilled with excess; target options = sheet skills + EP active-skill list + Know: targets; Know sources offer only existing Knows; rep sources offer other rep networks). Tests in `test_lifepath_overflow.py` (13). (3) MeshNet home page: Life Path card now renders the same built-in "Work in progress" stamp the Point-Buy card shows (surgical bundle edit to `home-CGjHZuFU.js` — the second child of the card's children list; node --check verified). Same caveat as before: lost on bundle re-drop. (4) Public review service: new per-character SCP-style publication at `/spacemarches/character/<pk>/review/` — unclaimed/draft/non-public sheets 404 (owner may preview), secret lock renders the cipher form + unlock path, st_only locks + Security Log, walkthrough history rendered under Timeline (Narratives), reputations and sibling sheets (same dossier) listed. Declassified Archives now lists completed public_view sheets under a "Public Review — Completed Sheets" section (unclaimed never public). Roster Review link now points at the per-character publication; dossier Review link stays separate. Tests in `test_character_review.py` (10). Long-term direction noted (SCP-style publications with Core — Character > Sheets / Timeline (Narratives), reputation-based secrecy): the publication page is the seam; timeline tracking and rep-based secrecy are deliberately placeholder sections, not built yet.

- **Anon saves & claim-on-login, sheet notes & .md import, anon census (2026-11-30):** Reworked the anonymous flow so sheets are saved to the site immediately, unclaimed, instead of held in the browser. (1) `GeneratedCharacter.notes` (new TextField, migration `0013_unclaimed_saves_and_notes.py`) for free-form notes/history, editable per-sheet from the Roster (`/spacemarches/characters/<pk>/notes/`). (2) Anon MeshNet autosave: `terminal.html` polls IndexedDB every 5s (plus `pagehide`/`visibilitychange`) and POSTs each changed draft to `/spacemarches/api/characters/` — the API now serves anonymous browsers (no longer login-gated): GET returns only the browser's session-bound unclaimed records, POST creates/updates an *unclaimed* record (`user=None`, `status=completed`, dedup by `external_id` within the session only, fingerprint-deduped client-side via `sm_anon_saved_hashes_v1`). Claiming happens automatically at the first authenticated request via `spacemarches/claim.py` (`ClaimUnclaimedMiddleware`) — session binding consumed on claim; nothing re-claims. Unclaimed records never leak into archives/review/public surfaces (`dossier_review`, `census_review`, and the census public-review toggle are all guarded). (3) The Life-Path wizard now finalizes anonymous walks into unclaimed records (was: export-only); the Life Path card links to the Django-native wizard (`/spacemarches/lifepath/`). (4) The Census page is now anon-complete-and-save: `/spacemarches/census/` creates an unclaimed census bound to `session["census_id"]` (detail/answer/settings/export/delete all session-scoped via `_get_accessible_census`); claim-on-login via the middleware. (5) The Roster import tool now accepts `.md` files: `lifepath_import.parse_lifepath_markdown` re-parses a Life-Path markdown export (sheet-level: background/career/interest/faction/morph/flex/aptitudes/derived/skills/know skills/reputations/traits/sleights/languages/motivations/gear packs/gear + event trail) and `save_lifepath_import` rebuilds a completed `LifepathSession` + owned `GeneratedCharacter` with the verbatim event trail in the sheet's `notes` section; `.json` uploads keep the existing path. Tests: `test_unclaimed_and_imports.py` (10) + `test_census.py` anon-gating update + `test_generated_characters.py` anon-block update (146 green overall).
- **Life-Path web wizard & bundle tweaks (2026-11-30):** Built a Django-native Life-Path character creator at `/spacemarches/lifepath/` (routes + views in `lifepath_views.py`, template `lifepath_wizard.html`, 11 tests in `test_lifepath_web.py`; anon-allowed, authenticated users save via finalize; `?seed`-free random rolls through the reused `lifepath_service.py` engine). Anonymous finalize redirects to a markdown export (no Roster save). Added the Life Path card link on the MeshNet home bundle (`lifepath_url` in the boot payload + `external:!0` card) and moved the Character Creation section to the top of `/spacemarches/meshnet/#/`. Surgical in-place edits to the compiled bundle assets under `static/spacemarches/assets/` (index-_2AospXH.js Discord/GitHub links — `discord.gg/68y7uX6EV6`, `github.com/Enigma-Infrastructure`; home-CGjHZuFU.js section order + Life Path card) are intentionally NOT reverted: the bundle is still the live UI, Django is authoritative for reference data. Caveat: the surgical asset edits are lost on any future rebuild/re-drop of the bundle — re-apply or regenerate; browsers may serve stale cached `index-*.js` (hashed filename, no cache-buster) until their cache expires — a fresh profile re-fetches cleanly.
- **Eclipse Phase Census companion document (2026-11-26):**
  - Added `EclipsePhaseCensus` (`0010_eclipsephasecensus.py`) + `ProtectionAccessLog.TARGET_CENSUS`, `spacemarches/fixtures/ep_census_schema.json` (126 community headings / 124 answerable prompts across 10 guided chapters verbatim from ShadowDragon8685 / GearheadLydia with CC BY-NC-SA 3.0 legalese & Tracked Changes), `spacemarches/census.py`, and `spacemarches/services/census_service.py`.
  - Added `/spacemarches/census/`, `/spacemarches/census/<pk>/` (chapter stepper + view-all + AJAX save/clear + optional 13c/13e toggle + explicit opt-in 13d appendix + Dossier/Character linking), `/spacemarches/census/<pk>/review/` (public review honoring `none`/`secret`/`st_only` locks + Security Log), and MD/HTML/JSON exports, plus cross-links from Portal, Header, Dossier, and Roster. Tests added in `spacemarches/test_census.py` (syntax/schema/parity checked in container; full Django migrate/test pending local run).

- **MeshNet-native fixture, `01e94e7` review fixes & polish (2026-11-26):**
  - Landed `spacemarches/fixtures/meshnet-pack-designs.json` (`840` entries: `738 ep-crb` + `11 ep-crb-storyteller` seeded via `seed_meshnet_data`, `91 ep-copt` skipped → `1,791` total `Ep2Entry` rows), migration `0008_ep2entry_new_categories`, `0009_characterdossier_protection_and_more`, `_meshnet_native_partial` / hashed-key adapter, `home`/locale label scrub, and `test_meshnet_native.py`.
  - Fixed `dossier_review` duplicate-slug `MultipleObjectsReturned` risk (`dossier_review_by_id` + safe slug lookup), surfaced sheet-level `ProtectionAccessLog` entries to dossier owners on `dossier_detail`, fixed `terminal.html` auto-save (`source_system: "point_buy_v2"` + `sm_autosave_hashes_v1` fingerprint dedup so unchanged sheets do not re-POST/re-toast on reload), and scrubbed remaining Django template `"Point-Buy v2"` UI copy.

- **Completion & protection framework (2026-11-25):** Built the completed-character
  framework end-to-end. `GeneratedCharacter` is now a first-class Django entity: status
  (`draft`/`completed` + `completed_at`), `public_view`, protection (`none`/`secret`/`st_only`)
  with server-hashed secrets (`protection_service.py`), plus `accounts.User.is_st` (Storyteller
  privilege, admin-controlled, distinct from site admin) and `ProtectionAccessLog` (Eclipse Phase
  security log for non-owner ST views). Public read-only review surface at
  `/spacemarches/dossier/<slug>/review/` renders completed + public sheets only; secret sheets
  render locked cards (puzzle prompt visible, answer never shown; session unlock via cipher);
  ST-only sheets render only to Storyteller accounts. Anonymous banner + authenticated
  auto-import prompt (IndexedDB drafts → `/api/characters/` batch import) in `terminal.html`.
  Admin registration for GeneratedCharacter (status/protection filters) + ProtectionAccessLog.
  `save_generated_character` now creates sheets as completed. Tests: `test_protection.py` (25);
  89 total green. Docs updated. Not started: Stage 2 bundle rebuild, forks/setting-timeline
  flow, Bubz premade character rows, Life-Path sub-system.
- **Chunk 3 (2026-11-25):** Built Django→MeshNet Compendium adapter (`spacemarches/services/meshnet_adapter_service.py`, `GET /spacemarches/api/meshnet/packs/`), updated `character_sync_service.py` to resolve `packs.*.designs` + `i_`/`m_`/`h_` strings, and rebuilt & deployed the `mesh-net` Point-Buy v2 bundle (`spacemarches/static/spacemarches/assets/`). MeshNet now hydrates `ep-crb`, `ep-crb-storyteller`, `ep-copt`, `spacemarches`, and user custom packs live from Django, preserves Spacemarches Cloud Roster / Dossier Sync / HTML+MD+JSON export / Theme sync / HashRouter (`sw.js` disabled), and routes Browse Designs to `/spacemarches/compendium/`. Verified 962/962 fixture conversions against MeshNet TypeBox models (`vite-node`), `tsc --noEmit`, `vite build`, and `node --check` on emitted JS. Next: **Chunk 4** (`ep2e-virtual` Character Options import into `ep-copt` + binary PDF/DOCX cleanup).
- **Latest (2026-11-25):** Wired `Ep2Entry` end-to-end into Spacemarches (`/spacemarches/compendium/`, `/spacemarches/api/ep2/meta/`, Portal card, Admin Hub links, `ep2_service.py` sanitization/stat extraction, `seed_ep2_data` `CommandError` fix, and the live **EP2E Lookup** drawer inside `/spacemarches/meshnet/`).
- **`822b5b6` (2026-11-25):** Local agentic work — added `Ep2Entry` (`0006_ep2entry`), 1,042-entry `ep2_entries.json` fixture (`Bubz43/ep2e`), `seed_ep2_data`, `/spacemarches/api/ep2/`, `test_ep2_data.py`, and source PDF/DOCX attachments (needs local review & test run).
- **`338751d` (2026-11-25):** Fixed stuck palette indicator and single-scroll MeshNet layout (`spacemarches-palette.js`, `spacemarches-theme.css`, `terminal.html`). Follows `466906e` (`Powered by MeshNet` header + `run-django-site.cmd`), `aada6f4` (M3 theme normalization & unified header), and `5d41aaa` (MeshNet Point-Buy v2 + `GeneratedCharacter` persistence).

- **Overnight batch (2026-12-02, self-guided — written for the morning re-audit; see `git log` for the hash):** Three
  defects reported at the end of the previous session, all diagnosed from evidence and fixed
  Django-side (no bundle edits, no client trust). *(a) A life-path character opened via "Open in
  MeshNet" came back as a second sheet, `i_<name>`.* Two halves, both real: the record had an
  **empty `external_id`** (`Lightbringer`, char 5), so the client could never match it to the draft
  it was loading and minted a fresh identity; and the sync service had no way to **adopt** a record
  it did not already own, so a save that should have claimed the draft created a new row instead.
  Fixed in `character_sync_service.py`: `save_generated_character` now adopts an unclaimed record
  by `external_id` (newest first) before creating anything, **transfers ownership** on that save
  (adoption *is* the claim — this was the first failing test), claims or creates its hub in the same
  move, and mints a stable `sm-<pk>` identity on every path via `ensure_external_id`.
  `0019_backfill_external_ids` gives existing rows one (applied to the dev DB: `Lightbringer` is
  now `sm-5`, `Ryker` `sm-7`, `Sanity Sheet` `sm-2`). And the loop is closed at the door the user
  actually used: MeshNet reads `initial_external_id` from its boot payload — *the client has all
  along* (`index-_2AospXH.js`) — but every link passed only `?load=<pk>`, so the roster, dossier
  detail and sheet-sync panel now pass `&external_id={{ ... }}` too. *(b) The characters page did
  not show the characters' sheets, and had no route to the hub.* `dossier_list` now prefetches and
  renders each character's sheets (name, source, status, link to the playable page) or says "No
  sheet yet"; the sheet inventory and the publication page both name the hub outright ("Open hub —
  <character>"). *(c)* New **`dedupe_character_sheets`** management command for the twins that
  predate the fix: a report by default, `--apply` to remove, and it refuses (i) content that
  differs from the owned row, (ii) any unclaimed row touched in the last 24 h (a live browser's
  draft is not litter), (iii) any grouping that is not one owned sheet with twins. Dry run on the
  dev DB finds the three known identities (`1k87sh29pkmZMRuR`, `1k880am9abYhqtQX`,
  `1k8au33mkAHYI9U0`) and declines all three on the age guard — **nothing was deleted anywhere.**
  Verification (exact): `manage.py test spacemarches.test_sheet_identity` → **15 OK** (8 identity +
  5 command + 2 handoff); `test_hub_surface` → **26 OK** (4 new); `test_generated_characters`
  `test_unclaimed_and_imports` `test_dossier_provision` → **28 OK** (no regression on the paths the
  adoption touches); `manage.py check` + `makemigrations --check --dry-run` clean.
  **Open for the morning:** (1) run `dedupe_character_sheets --apply --max-age-hours 0` on the dev
  DB or not — the twins there are small and identical, but it is your data, so it was left alone;
  (2) the browser check of the embed mount is still the one unverified claim (`data-meshnet` =
  `ready` on the hub / `pending` never rendered / `failed` threw); (3) belt-and-braces if wanted:
  the API could accept `character_pk` in the save payload — the service already supports it — so a
  stale local draft updates the record by name instead of relying on identity matching alone.

- **Play layer, second half (2026-12-02, overnight, self-guided):** the roller exists. The status
  matrix had named it the next action, and the pieces were all there -- `success_test` owns the
  rules, `roll_service.roll_and_record` is the only write path, the cast list landed last session --
  so this batch is the surface that uses them and nothing else. `/spacemarches/situations/` lists
  every situation with its roll count, and `/spacemarches/situation/<pk>/` shows one: the parent
  chain, the cast (each character linking to its hub, each extra marked name-only), the rolls
  already made, the situations nested inside it, and a form. The form takes **sources, never a
  target**: who is rolling (a participant, or a name), test type, what was attempted, the base
  number, modifiers one per line ("smart vacsuit: +10", "-20", or a bare number), defaulting, and
  in-fiction time. `roll_service.parse_modifier_lines` reads them; the server adds them up, clamps,
  rolls the die itself, resolves by `success_test`, and writes the row. The view decides no outcome
  and no arithmetic -- the tests assert that it delegates to the rules rather than agreeing with
  them, and that a rolled-against target is stored with every part that built it, so a disputed
  roll can be reproduced years later. Access is `is_st` or admin, and **404** rather than 403: a
  situation is not owned, so there is nothing to scope per viewer, and a player should not learn
  from a refusal that there are numbers about them here. Whether a player may see rolls about their
  character is left to the table -- publishing it by accident would be worse than not offering it.
  **Refusals are asserted**: a target that is not a number, a modifier that is not a number, someone
  from another situation, and a roll with nobody named all leave the page with an explanation and
  **write nothing**; what was typed comes back so the table does not retype it. Verification
  (exact): `manage.py test spacemarches.test_roll_ui` -> **18 OK**; with the play layer's neighbours
  (`test_participants`, `test_play_admin`, `test_hub_surface`, `test_sheet_embed`, `test_success_test`)
  -> **109 OK**; `manage.py check` clean. Still open from the earlier batch: the browser check of
  the embed mount, and the twins in the dev database (`dedupe_character_sheets` reports, and
  declines while they are under a day old).

- **Security fix from the morning review (2026-12-02):** the adoption added overnight was too
  broad. `sm-<pk>` is literally the record's pk, so accepting a derived identity for adoption let
  any signed-in visitor claim any unclaimed record by counting to it. Adoption now accepts only an
  identity a **client** minted -- a value this server handed to one browser and never published --
  and skips the identity derived from the row (`character_sync_service.derived_identity`, now the
  single source of the `sm-<pk>` format). The anonymous path already had the stricter version
  (`save_unclaimed_character` matches only session-bound pks) and is unchanged. What the reported
  duplicate needed is untouched: an **owner** quoting `sm-<pk>` still matches their record by
  ownership, so it updates in place. Two tests pin both halves, and the first was verified to fail
  against the pre-fix code (`git stash` the service file: `FAIL: ..._is_not_a_claim_ticket`,
  `AssertionError: False is not true`, with the other 16 green). `test_sheet_identity` -> 17 OK.

- **UX / flow pass (2026-12-02, with the user):** four doors fixed, each one a place a reader was
  sent somewhere other than what they clicked. *(1)* The hub's sheet instrument built its MeshNet
  URL as a bare `reverse("spacemarches:meshnet")`, so "Open MeshNet" from a character's own page
  opened an **empty builder** -- and an empty MeshNet has no identity to hand back, so that door is
  where the duplicate sheets came from. It now opens *this* character
  (`?load=<pk>&external_id=<ext>`) and, for an owner, is the card's primary action (the roster
  stays as "Manage roster"; the roster is not being folded away -- the user's framing is that it is
  the surface for saving a *moment* of a character's history, which is timeline work). *(2)* Creating
  a character redirected to the questionnaire; it now lands on the hub, whose first instrument is
  "Begin questionnaire" -- same click, with the model visible. *(3)* A hub could not reach play.
  New "Where this character has been" panel (situations the character is a participant in, with
  roll counts), shown to **Storytellers and admins only**: the play layer is a 404 for everyone
  else, so a scene's title must not leak through a page a player can open. *(4)* The play layer is
  in the site nav for Storyteller/staff/superuser, instead of only on the portal card.
  Verification: `test_hub_surface` -> **30 OK** (4 new); with `test_dossier_hub`,
  `test_dossier_provision`, `test_bucket_console` -> **84 OK**; `manage.py check` clean.
  Correction to my own first reading, recorded because it was wrong: I initially took the hub for a
  dead end because I grepped templates for `{% url %}` tags and the hub builds its instrument URLs
  in `dossier_hub_service`; the shelf (questionnaire, census, life path, rail, clearance files,
  sheets) was already well linked.

- **Player-side play layer + roll visibility (2026-12-02, with the user; migration `0020`):** the
  user's decision -- *players can see scenes they're in plus their rolls* -- implemented as three
  modes on `TestRecord.visibility`, mirroring the vocabulary a virtual tabletop uses for the same
  decision: **`public`** (announced to the table), **`gm_and_roller`** (storytellers + whoever
  rolled; the default), **`gm`** (storytellers only). Foundry's fourth mode (*only the roller*) was
  deliberately **not** carried: while the roller is the Storyteller's seat it would be a synonym for
  `gm_and_roller` on every roll a character owns, so it is the mode to add back if players ever roll
  for themselves. The rules are enforced in `roll_service.visible_tests`, **not** in the view that
  renders them -- a surface that forgets to filter is a leak, so filtering is not something a caller
  opts into. Read from a player's side: an announced roll is legible; their own roll is legible;
  a **kept** roll tells them it *happened* and not what it was (`numbers_hidden`, rendered as
  "Kept by the storytellers"), because a roll nobody can be told about is not one anybody can act
  on. Access to a situation is `situation_service.may_read`: the staff read every one, a player
  reads the scene they are in (a character they own is in it), everyone else gets **404**. Also
  landed: `services/roles.py` as the single definition of Storyteller/admin (the views' `_is_st` /
  `_is_admin` now delegate to it), a player's `/spacemarches/situations/` lists only their scenes,
  the situation page shows a player their own part rather than the cast list, nested situations are
  the storyteller's map, the roller refuses players (404, nothing written), the roller form gained
  the visibility choice, and the hub's "Where this character has been" panel is now filtered by what
  the viewer may actually open rather than by role -- so it cannot offer a door that answers 404.
  Verification (exact): `test_play_visibility` -> **10 OK** (new); with `test_roll_ui`, `test_play_layer`,
  `test_participants`, `test_play_admin`, `test_hub_surface`, `test_dossier_hub`, `test_sheet_embed`,
  `test_success_test` -> **167 OK**; `manage.py check` clean; `makemigrations --check --dry-run` no
  changes. Two tests that asserted the previous stricter policy were rewritten with it (a player who
  is in a scene reads it; a stranger is redirected to sign in rather than 404, and writes nothing).
  **Deliberately left open:** whether a player should see the *cast list* of a scene. They see their
  own part only, because an extra added quietly is a reveal; the obvious companion is a `hidden`
  flag on `SituationParticipant` (the storyteller's private NPC), which is not built.
- **Reference: Bubz's Foundry implementation (read this session, for the roll UX):** the user
  pointed at the Eclipse Phase 2e Foundry system by the same author as MeshNet --
  `https://github.com/Bubz43/ep2e` (cloned to `/tmp/ep2e-foundry`, 19 MB). Its `SuccessTestBase`
  (`src/success-test/success-test-base.ts`) is the model our port already follows: `basePoints`
  from the sheet, `modifiers` split into **effects** (automatic, from ware/traits, with an
  "automate" toggle) and **simple** toggles (difficulty ladder Very Easy..Very Hard, rushing x20 /
  taking time x10, full move -20), **pools** as a single active pre-test action (`bonus` adds a
  test modifier, `ignore_mods` drops the modifiers), `target = basePoints + (ignoreModifiers ? 0 :
  modifierTotal)` then clamped -- which is exactly `roll_service.roll_and_record` -- and
  `modifiersAsParts` as `{name, value}` pairs, which is exactly `TestRecord.modifier_parts`.
  Visibility comes from `src/chat/create-message.ts::rollModeToVisibility` (blind -> GM only,
  private -> GM + roller, self, default public). Post-test pool actions live in the same class
  (`flip_flop` is ported; `improve` is deliberately refused pending a source ruling -- see
  `docs/roll-model.md`).
  **Next slice named by the user:** *rolls from stat + asking for active modifiers + pools usage*.
  Concretely: pick a participant -> pick a skill or aptitude **from the sheet document** (a
  point-buy sheet carries `pointBuy.aptitudes` and its skills; life-path payloads do not, so the
  base stays hand-entered there) -> the server computes the base -> the form prompts for active
  modifiers (difficulty ladder, circumstance modifiers, automatic effects) -> pool spends (bonus /
  ignore mods / flip-flop, with `improve` refused until ported) -> visibility -> roll. The service
  side already accepts all of it; what is missing is reading the stat out of the document and the
  form that asks the question.
- **Design questions and discoveries now have a home (2026-12-02):** the topical documents
  gained the two surfaces they were missing, because the checkpoint log was carrying questions that
  are not about what landed. New **`docs/play-layer.md`** -- the play layer's own design document:
  its vocabulary, its invariants, the access ladder, and **eight numbered open design questions**
  (Q1 whether a recorded roll may be amended after the table has seen it, Q2 where a base number
  comes from when a life-path sheet has none, Q3 automatic modifiers, Q4 players rolling their own
  numbers, Q5 what wrapping a situation commits, Q6 the scenario as an instrument, Q7 revealed cast,
  Q8 the play document). New **`docs/README.md`** indexes every document by area and states where
  things go: what *landed* in this handoff, *open questions* in the topical doc. **`docs/roll-model.md`**
  gained the visibility ladder as verified in upstream's own source (`MessageVisibility` /
  `rollModeToVisibility`: blind -> GM only, private -> GM and the roller, self, public; ours carries
  three and why) and **the flow the user named** -- stats/sheet -> roll trigger -> modifications ->
  roll -> pools -> result -- mapped onto what exists, with the post-test pools (`flip_flop` ported,
  `improve` refused) called out as the reason Q1 exists. **`docs/hub-page-plan.md`** gained what the
  link pass found, including the method note that two of its four defects were invisible from the
  templates because the hub builds its instrument URLs in the service. Handoff rule **5** was added
  to make all of this a rule rather than a habit. Recorded here rather than inferred: these are
  documentation changes, so no tests apply; `manage.py check` was already clean and no migration was
  touched by this batch. One overloaded word found and written down: **"participant" means a mail
  participant in `docs/participant-*.md` and a tabletop cast member in the play layer** -- the two
  documents do not apply to each other's code.- **A player reads the cast the storytellers have said out loud (2026-12-02, migration `0021`):**
  Q7 of `docs/play-layer.md` decided and built in the same pass, because a decision that lives only
  in prose is not a decision the code keeps. `SituationParticipant.revealed` (default **False**)
  is the table's line: a player is shown **their own part, always, plus whichever parts have been
  revealed**, and a storyteller is shown the whole cast. The rule sits in
  `situation_service.cast_for(viewer, situation)` and the write path in
  `set_revealed(participant, revealed=True)` -- beside the roll filter and for the same reason, so a
  surface that forgets to filter cannot happen quietly; `situation_detail` now asks the service
  instead of building the filter itself. Revealing is a **POST of its own** (`action=reveal|hide`
  with `participant=<pk>`) and is the storyteller's seat: a player posting it gets **404** and
  nothing changes. The cast list renders a Reveal/Hide button and a "Revealed" flag for
  storytellers, and "Your part" for a player's own row; the admin inline carries the field.
  Verified (exact): `manage.py check` no issues; `makemigrations --check --dry-run` no changes after
  `0021_situationparticipant_revealed` was generated and applied; `test_play_visibility` -> **16 OK**
  (10 + 6 new: own-part-only, reveal reaches a player, hide takes it back, an extra revealed before
  anyone plays it, the storyteller sees all of it, and the player-posting-the-control case);
  with `test_roll_ui`, `test_play_layer`, `test_participants`, `test_play_admin`, `test_hub_surface`
  and `test_sheet_identity` -> **117 OK**. Not built, and named as open rather than assumed: who
  revealed a part and when (the timeline will want it), and any UI outside the situation page.
- **The roller's first step: read the base out of the sheet (2026-12-02):** the flow the user
  named -- *stats/sheet -> roll trigger -> modifications -> roll -> pools -> result* -- began with
  its first step, because the number has to come from somewhere real. New
  **`spacemarches/services/sheet_stat_service.py`** answers "what could this sheet roll against"
  and nothing else: it rolls nothing, stores nothing, and a hand-entered base stays legal on every
  path. The shapes it implements were read off the rows in the dev database, not assumed from the
  exporter, and two of them are worth knowing: an **aptitude check** is the aptitude **x3** and a
  life-path sheet *states* its checks (`lifePath.sheet.aptitude_checks`, verified 15 -> 45 and
  20 -> 60) so a stated check wins over the computed one, and `pointBuy.skills` has a second shape
  where the key is an **identity** and only the number is readable
  (`{"activeSkill:ep-crb:...": {"points": 90, "design": {...}}}`) -- a skill with a number and no
  name in the document, which is now `docs/play-layer.md` **Q9** and is **counted rather than
  dropped**, so a roller can say what it is not showing instead of appearing to have lost it. A
  point-buy sheet in progress is legitimately `skills = {}`, so "no numbers yet" is a normal state
  with a message, not an error. `docs/play-layer.md` **Q2** was rewritten as the verified table of
  what is stored where. Verified (exact): `test_sheet_stats` -> **14 OK** (pure functions over
  documents, no database; 0.002s); `manage.py check` no issues; `makemigrations --check --dry-run`
  no changes (no schema touched). **Not built yet:** the form that offers these options (flow steps
  2-3) and the pool step; the service is the foundation they need, and Q1/Q3 are the questions they
  will run into.
- **Direction change: the sheet engine, and the three places to rip fundamentals from
  (2026-12-02):** the user redirected the plan -- *if the character sheet engine is not yet
  finished, rip fundamentals to get the sheets, embedded in pages and trackable as individual design
  events, working; take from ep2e and MeshNet; Foundry VTT is probably where most of what goes into
  an embed comes from.* Recorded as `docs/play-layer.md` **Q10** rather than acted on immediately,
  in two halves. The **engineering** half is a source survey in the shape `docs/roll-model.md`
  already uses for the roll rules: `/tmp/ep2e-foundry` (sheet data prep, actor/item model, the
  `SuccessTest` dialog, the sheet templates), the vendored MeshNet bundle (what its embedded
  components already do, extending `docs/meshnet-source-survey.md`), and Foundry's own sheet/model
  conventions -- what we take, what we leave, where the two disagree. The half **not guessed at**:
  what "**individual design events**" means, because it decides whether an embed is a **document** or
  a **moment** -- (a) each embed is a revision (the sheet as it stood at a point in time, tied to the
  revision marker in `docs/sheet-lifecycle-model.md`, and what the roster's ego-cache idea wants),
  (b) each embed is an **authoring event** in the page (placed or changed, so a page's design can be
  diffed), or (c) each embed tracks **design-system** events (a component's render, an audit of a
  page's parts). One line from the user settles it and the survey is written against it. Meanwhile
  flow step 1 (the base number read out of the sheet) had already landed in the same working block --
  see the checkpoint above; it is not undone by this direction, since any sheet engine needs the
  numbers read out of the document.
- **Snapshots settled: a bucket holds many actors, and every one of them renders (2026-12-02):** the
  user answered Q10 and the shape is now recorded in the document that owns it --
  `docs/sheet-lifecycle-model.md` gained a **Snapshots** section, and `docs/play-layer.md` Q10 is
  decided. The model: a **bucket** is the character (`CharacterDossier`), a **snapshot** is a whole
  document plus a revision marker (Foundry's "duplicate the sheet" is how we take a backup too: copy
  the document, do not diff it), **every snapshot renders a real sheet** rather than being a row in a
  history table, and the **timeline** is the relationship read path built from stored markers rather
  than timestamps. The architectural consequence, named now because it constrains the engine and not
  the page: the sheet component must take **a document** and render *that*, so MeshNet's current
  embed contract (`&load=<pk>&external_id=<ext>`, "load the character") cannot serve snapshots --
  handing it **one snapshot's document** is the shape this needs, which is Q8's play document and the
  revision marker. Where a snapshot is **taken** is the roster's action surface; where snapshots are
  **seen** is the hub; neither is folded into the other. Also recorded: the user named the three
  sources for the engine survey -- the canonical rules text
  (`https://eclipsephase.github.io/en/03/00-game-mechanics.html`, now cited in `docs/roll-model.md`
  as the authority on what a number *means*, with the resolution order prose -> Foundry -> our port),
  **Foundry VTT** as *the implementation on one virtual table top*, and **Bubz MeshNet** as *the
  rewrite example/implementation*; `github.com/Bubz43/ep2e` stays the narrower source for a specific
  mechanic. **Next action: the engine survey**, read off those sources in the shape `roll-model.md`
  already uses (what we take, what we leave, where they disagree), written against this decision.
  Documentation only -- no code, no schema, so no tests apply; `manage.py check` and
  `makemigrations --check --dry-run` were clean at the commit before this one.
- **The engine's questions answered, and the renderer recommended (2026-12-02):** the user
  answered Q11-Q18 of `docs/play-layer.md` and handed **Q13** back for a recommendation. Recorded as
  decisions, not proposals. **Q11/Q14:** pools are part of the character (rules cited:
  `github.com/luizbgomide/EclipsePhase2e-ptbr/tree/main/src/03`) -- there is no mutable "present"
  layer, and **a single instance is picked to be loaded into a Simulspace as an actor**, loadable more
  than once as in Foundry. **Q12:** a snapshot is **not immutable**: editing happens in an edit mode,
  leaves a trace in the sheet history, and the user's own frame is the one to build to -- *in SQL/git
  terms, a record can be rolled back and/or forked from a previous commit*, so a snapshot is a
  **commit**. **Q15:** an embed **pins its snapshot** and offers a control to the character's current
  page. **Q16:** clearance is **per snapshot**, initialised from the main sheet's permissions on fork
  or save. **Q17:** the **rules are the authority** for what a number means -- derived numbers are
  computed from the rules out of the document's stored inputs, and a disagreeing stored value is
  something to show rather than copy. **Q18:** timeline relationships are **edges**, marking a set of
  relationships at a time, and **forking can change them** -- the test case being an enemy capturing a
  fork and converting it, where the rewritten network has to be captured, so edges are versioned with
  the snapshot. **Q13 (open, recommended):** server-rendered fragments swapped by the bundle -- the
  authoritative read must be server HTML (renderable with JS off, nothing emitted that should stay
  locked, pinning becomes a URL, exports and the timeline reuse it), while the live instrument (roller,
  pool spends, edit mode, live sync) stays client-side and re-requests fragments rather than
  re-implementing the layout. Live sync is explicitly a *session/Simulspace* decision, not this one.
  Documentation only; no code or schema touched, so no tests apply.
- **Second round of engine decisions: corrections as commits, and two model corrections
  (2026-12-02):** the user answered four more of `docs/play-layer.md`'s questions, and two of them
  corrected the model rather than picking an option. **Q1 -> (a):** a roll the table has seen is never
  rewritten -- a post-test pool spend (a flip-flop) writes a **correction entry pointing at the
  original**, which is the same act as a sheet edit under Q12, so the play layer has one history
  semantic instead of two and a roll stays evidence. **Q3 -> (b)+(c):** standing modifiers as data on
  the sheet now, effects read from the document, with the user's note that (c) "seems accurate and in
  line with our software, although seems to come into play with developing for the simulspace" -- so
  effect resolution lands with the Simulspace. **Q9 -> corrected and architectural:** the system must
  **not be prescriptive**; a skill with no name gets a **template name**, and the real model is
  **custom configurable data sources** (the user's long-standing ask of Bubz, implemented in the
  rewrite) so the EP2e ruleset can drive other settings -- the rewrite's UI is a **searchable "select
  skill" field pulling from the compendium of active skills and adjacent data sources**. So resolving a
  keyed skill identity is *not* the fix; giving it a template name and letting search answer from the
  active data sources is. Carried as new **Q19 (what is a data source in our model)** -- explicitly not
  `source_system`, which says how a sheet was *made* -- with three sub-decisions and a vocabulary
  warning that "source" now means three different things here. **Q5 -> corrected:** **a situation is a
  kind of Simulspace narrative**, "like Ren'Py on a Foundry table": it has **content** (stories,
  prompts, self-guided questions, enemies, actors, cast, or any combination) and a **driver**, which is
  either self-guided (decision tree / Ren'Py-style engine / AI storyteller) or a **logged-in storyteller
  guiding the same material by hand**. Same content, different driver -- and that is why the roller is
  the storyteller's seat today. **Q6** reframed accordingly: a scenario is a sequence of Simulspace
  narratives, built after the simulspace can load an actor instance. Documentation only; no code or
  schema touched, so no tests apply.
- **The sheet engine survey is in, and it found a licence problem (2026-12-02/03):** new
  **`docs/sheet-engine-survey.md`** (167 lines, indexed in `docs/README.md`) is the source study
  `docs/play-layer.md` Q10-Q19 asked for, written in `docs/roll-model.md`'s shape: what each Foundry
  fundamental *mechanically* is (compendium packs, actor sheets, items, the actor data model, the
  synthetic actor / `ActorDelta`), what ep2e adds on top, what MeshNet's rewrite adds on top, then
  what we take, what we leave, and where the sources disagree -- with ~35 file:line or URL citations
  and three points explicitly marked *not verified* rather than guessed. Headline findings: a data
  source is **declared content with scope, visibility and dependencies** (Foundry `system.json`
  `packs` + pack ownership; MeshNet `DesignPack.dependencyIds`), which is Q19's shape; identity-first
  keys (`type:pack:designKey`, hash-stable, **name kept out of the key**) are what our stored keyed
  skills already are, which reframes Q9 from "resolve the identity" to "keep the key, render a
  template name"; **scene state lives on the instance (token deltas), never in the base document** --
  Foundry's synthetic actor is the precedent for our "load an instance into the Simulspace"; and
  backup-by-copy is Foundry's, which our commit-with-history snapshot improves on. ⚠️ **The licence
  claims do not stack:** `Bubz43/ep2e`'s README carries CC **BY** 4.0, mesh-net's `LICENSE` is
  CC **BY-NC-SA** 4.0, the app's attribution card says CC BY-NC-SA with attribution to Posthuman
  Studios, and **our own** `Ep2Entry` / `seed_ep2_data` docstrings claim the fixture is "(CC BY 4.0)"
  (`spacemarches/models.py:742`, `management/commands/seed_ep2_data.py:3`). One of those four is
  wrong, it is about third-party content we ship, and it should be settled before we embed more.
  Documentation only; no code or schema touched, so no tests apply. The survey was produced by a
  subagent reading the three trees; its citations were spot-checked here, not exhaustively verified.

- **The embedded sheet mounts, and the two contract drifts behind it are fixed (2026-12-03):**
  The MeshNet embed had never been observed working end-to-end; it now has been, and three defects
  were standing between it and a mounted builder. (1) **The sheet builder threw on every document.**
  Instrumenting `mesh-net`'s own dev harness (`apps/embed/index.html` + `dev-fixture.json`) named the
  fault as a `MappedCollection` built from an undefined node: the `rework` schema keys the sub-strain
  collection `subStrains` (`packages/point-buy/src/point-buy-model.ts:164`), while records in the DB --
  and Django's own exporter -- spell it `substrains`. Adding `subStrains` to the fixture made the
  builder mount (13-step UI, `ready`, no errors), isolating it as a document-contract mismatch, not a
  payload-transport one. (2) **The stats mount rendered `NaN`** because the summary reads aptitudes by
  full name (`cognition`), and the records key them short (`cog`). Both are now translated at one
  boundary, `services/sheet_embed_service.py`: `sheet_document` speaks MeshNet's current schema on the
  way out (full-name aptitudes, `subStrains`), `stored_document` speaks this server's on the way in,
  and serving never rewrites the stored row; `sheet_stat_service.aptitudes` reads both key families.
  **Verified in a browser** against a real legacy record: the owner's sheet page reaches
  `data-meshnet="ready"` (builder mounted, zero console errors) and the hub stats mount renders real
  numbers with no `NaN`; a non-owner still gets `"pending"` + the server-rendered copy, the intended
  degradation. This closes the handoff's long-open "browser check of the embed mount". (3) **The
  dossier review page printed the questionnaire's attribution** in its header and footer -- crediting
  the schema's authors for characters they had no part in, the same defect already fixed on the
  per-character publication; removed. Also: the stale "once the build ships" placeholder on both
  mounts now reads as what a reader actually sees. Tests: `test_sheet_document_schema.py` (new, 6),
  `test_dossier_review.py` (new, 5), `test_sheet_stats.py` (+3 full-name cases). Full suite **882
  tests OK, 1 skipped**. Two open notes: the review page's sheet list stays publication-gated
  (completed + `public_view` + claimed) and a **sealed** sheet deliberately stays listed as a stub
  with its cipher form -- so a dossier with no published sheet correctly shows "Sheets in this review
  (0)"; the hub's "Open published rail" door is rendered unconditionally, which is why a reader can
  land on that empty page. Separately, `docs/sheet-engine-survey.md` is committed **truncated at 167
  lines** (ends mid-Q13, same in `git show HEAD`) -- the tail needs re-landing.

- **Pass 0 + 1: the MeshNet seam is written down, and tested (2026-12-03):** two passes about making
  the seam legible rather than adding surface.
  **Pass 0 -- what was lost, and what was wrong.** `docs/sheet-engine-survey.md` was committed
  truncated at 167 lines, mid-Q13, while claiming to answer Q10-Q19, so three planned passes cited
  decisions nobody could read. Its tail is re-landed from the decisions recorded in
  `docs/play-layer.md` and this log, argued from evidence already in the survey's body, with a note
  saying so and no invented citation; it now carries Q13's verdict table ((A) stands, plus a
  requirement the sources force: *tolerance* is ours to add, because none of Foundry/ep2e/MeshNet
  survives a document from a different build), Q14-Q19, and the three unverified points the header
  promised. The licence wording the survey flagged is settled: every site now reads CC BY-NC-SA 4.0
  with attribution to Posthuman Studios (`models.py`, both seed commands,
  `fixtures/ATTRIBUTION.md`, `about.html`, `compendium_detail.html`, root `README`), and
  `ATTRIBUTION.md` keeps the distinction the old text collapsed -- the author's CC BY 4.0 covers the
  *system's code*, not the Eclipse Phase content its packs quote. The vendored embed bundles also
  gained a provenance record (build command, source commit `mesh-net` `rework` @ `1bb7e936`, bytes
  and sha256) in `static/spacemarches/README_DROPIN.md`.
  **Pass 1 -- the anti-drift pass.** Every fault of the last two sessions was one missing key, found
  with a browser. It is now declared and tested: `fixtures/meshnet_document_contract.json` names what
  the component reads, `spacemarches/contract_support.py` is the one check over it, and four test
  classes hold it -- the served document, the page's own payload read back, the mount attributes and
  payload keys of **both** mounts, and the vendored bundles' fingerprints. Writing the check found a
  **third** drift of the same class: the builder wraps each `pointBuy` collection in a
  `MappedCollection` **at construction**, so an absent collection is not an empty one -- it throws
  and the whole mount is lost. `_point_buy_to_meshnet` now fills any of the nine a record does not
  name with `{}`, serving only (storing and the save diff are untouched). Verified by breaking each
  drift on purpose -- the rename, the aptitude rekey, the collection fill -- and watching the suite
  go red with a message naming the key. New: `docs/meshnet-embed-contract.md` (indexed in
  `docs/README.md`) is the written seam. Also found while writing it: `data-sheet-api` is emitted on
  the sheet mount but **no current bundle reads it**, recorded there as dead weight unless a
  fetch-on-demand path appears. Full suite: **896 tests OK, 1 skipped** (from 882; the 14 new tests
  are the contract class, the two payload/attribute checks on each mount, and the fingerprint check).
  Documentation and tests only for Pass 0; Pass 1 adds one serving normalisation and its tests.

- **Pass 2: the authoritative read -- a sheet that renders from a document (2026-12-03):** Q13(A)'s
  renderer, and the door a stored state needs. `services/sheet_render_service.py` takes **a
  document** and returns HTML fragments: identity, aptitudes with their checks, the four derived
  numbers *with the arithmetic printed beside each*, skills, reputation, the lists a sheet carries,
  and a footer saying where the page was read from. It takes a document rather than a character
  because that is what a revision is -- `docs/sheet-lifecycle-model.md` rule 3 ("every snapshot
  renders ... so a snapshot taken a week ago looks like a sheet and not like a row in a history
  table") is the requirement, and it is the reason that doc gives for why a "load the character"
  embed contract cannot serve it. New route `GET /spacemarches/character/<pk>/revision/<n>/` renders
  one `SheetRevision` that way, with the document's own revision marker printed beside the number
  the row is filed under (rule 4's premise: the marker is *stored*, so it can be compared rather
  than trusted). The door is deliberately **narrower than the embed**: `sheet_visibility`, then
  owner-or-table only, 404 throughout. A revision taken before a hidden sub-sheet was sealed still
  contains that sub-sheet, so history offered to everyone who may read the *current* sheet would
  hand out the state the owner chose to hide -- history is not a publication surface, the current
  sheet is. **Clearance is not a renderer argument**: it is asked once, by the service that owns the
  door, and the module docstring says so, because passing a viewer in here would spread one
  authorization rule across every call site and invite a disagreeing second copy of it.
  **Naming (Q9).** A design is named from the document's own packs, then from the designs this
  server ships with, and neither of those may invent a name: `_design_name` refuses the resolver's
  uid fallback, so `activeSkill:ep-crb:notARealDesignKey` renders as *"Active skill (unnamed ...nKey)"*
  in italics and is counted in the gaps as something this server cannot name -- the uid never
  reaches the name column, and the number is still shown. A document that keys a collection by
  identity without repeating it on the entry (the `LEGACY` shape) is named from the key, which the
  first version missed and the tests caught. **Rules (Q17).** Checks and derived numbers are
  computed by `sheet_stat_service`; where the document states a check and disagrees, both are shown
  ("stated 99") rather than one winning silently. The arithmetic is pinned to the worked example this
  repo already carries (`docs/ep2e-lifepath-character-creation.md`, from Character Options pp. 35/49):
  15/10/15/10/20/20 gives Initiative 5, Lucidity 40, Trauma Threshold 8, Insanity Rating 80 and
  checks 45/30/45/30/60/60 -- rules and example must agree, or one of them is wrong. `derived_stats`
  is for **reading** only: Initiative is not added to `base_options`, since what a roller may be
  asked to roll is its own wiring decision. **Tolerance** is tested against ten hostile documents
  (none raises; each says what it could not read), and `sheet_stat_service` now accepts a document
  as readily as a character (`raw_document`), so the roller and the renderer read the same shapes.
  Fragments are addressed by name through `SHEET_FRAGMENTS`, so a fragment name arriving over the
  wire cannot name a template this module does not already hold. **The embed's fallback** is now the
  renderer: the owner's page carries the server's read of *the same document* inside the mount, so
  the bundle replaces it on hydration instead of doubling it, and a reader with no script gets a
  sheet instead of a field list. Writing its tests found two things. (1) The cleared-summary block
  passed a **string** through Django's `join` filter, which joins characters: `Ryker` rendered as
  `R · y · k · e · r`. Latent -- no row in the dev DB has a summary, so it was never seen -- and now
  shaped in `_merged_rows` in the view, where a template can express the type test. The same
  `join`-on-a-string idiom sits in `dossier_hub.html`, `character_review.html` and
  `_bucket_publication.html`; **not touched here** (the last is inside another session's
  uncommitted work). (2) `character_sync_service` defined `_lookup_design_name_by_key` **twice** --
  the version with an `Ep2Entry` fallback was dead behind the one that survived. Removed the dead
  copy rather than resurrecting its fallback, recorded in place: `Ep2Entry.entry_id` is mostly a bare
  key (738 of 1791 rows carry a type prefix), so the query would scan the table to match almost
  nothing, and a name sourced from a partly-matching lookup is worse than an honest "cannot name
  this". Whether non-bundled designs should be nameable at all is Q19's, not this pass's. Four
  public aliases (`design_label`, `format_uid_label`, `plain_text`, `design_name_by_key`) now name
  that one resolver, so summary and renderer cannot drift apart. Tests: `test_sheet_render.py`
  (new, **44**). Full suite **940 tests OK, 1 skipped** (from 896); `check` clean,
  `makemigrations --check --dry-run` clean. **Not built:** Pass 3's history list/timeline read path
  (this pass is one state, reachable by number), the scenario instrument, anchor/fork browsing, and
  any pool beyond the Flex the document states.

- **The cleared-value bug closed, and Pass 3 prepared (2026-12-03):** the `join`-on-a-string fault
  the last checkpoint recorded as latent now has one decision in one place.
  `spacemarches/templatetags/sm_display.py` holds `cleared_value` -- mappings flattened, lists joined,
  scalars as themselves, and a string returned **whole**, which is the behaviour `join` cannot be asked
  for -- registered as a template **builtin** (`settings.TEMPLATES[0]["OPTIONS"]["builtins"]`), because
  a forgotten `{% load %}` fails as an empty value and that failure mode is the bug this ends. The
  sweep did not stop at the three pages named last time: `grep -rn "|join"` found **eleven** more sites
  (the five summary lines on `character_review.html`; `character_roster.html`, `dossier_detail.html`,
  `dossier_review.html`; two in `lifepath_wizard.html`; and the cleared-sub-sheet list on the embed).
  Every one is behind a truthiness `{% if %}`, so for a list the conversion is behaviour-preserving and
  for a string it is the fix -- and the invariant is now small enough to state: **no template calls
  `join`**. `test_display_filters.py` (new, **17**) holds the filter, the builtin registration, three
  page checks (including the string-shaped summary only a legacy row or an admin edit produces), and a
  scan of every template that fails on `|join` or `value|length` outside a comment -- proven
  non-vacuous by injecting each fault and watching it name the file and line.
  `_bucket_publication.html` is also another session's uncommitted file: only this change's hunk was
  staged (`git apply --cached`), its 2-line comment fix left unstaged, so the peer's work is still
  theirs to commit. Then Pass 3 was **prepared rather than started**: `docs/timeline-read-path.md`
  (indexed in `docs/README.md`) is the brief -- both ingredients and what each already has, the two
  clocks that must not be conflated, the three clearance gates that compose, what is already decided
  and must not be re-opened, the five things to decide first (the first being how an anchor names the
  state it produced, which is a migration), the non-goals, and the tests that will pin it. Writing it
  corrected the plan as it was spoken: "revisions -> lines" is **half** the pass, because the anchors
  have no read surface at all and one state already renders on its own, so the first migration is the
  join rather than the lines. Two facts found while checking, both recorded there: a state is written
  at **both** sheet-write call sites (`sheet_embed_service.py:504`, `condition_service.py:208`), and
  the **local database holds 0 states and 0 anchors** against 9 characters -- retention is proven by
  `test_sheet_timeline.py` posting to the real endpoint and by no row a person has made -- so Pass 3
  makes its own data before trusting a local page in either direction. Full suite **957 tests OK, 1
  skipped** (from 940); `check` clean, `makemigrations --check --dry-run` clean.

- **Correction to the above, before Pass 3 started (2026-12-03):** the brief claimed the anchors had
  no read surface. They do -- the published review page's "Chronological Rail"
  (`_bucket_publication.html:46`, *included* by `dossier_review.html`) has listed them in
  authored-date order all along, with cipher unlocks for sealed entries. The error came from grepping
  the page and stopping there, which is the same shape as the hub plan's own recorded lesson.
  `timeline-read-path.md` and `hub-page-plan.md` §6 are corrected, and the remaining gap is narrower
  and sharper than planned: the states are never read as a **sequence**, nothing **classifies** a
  change as an event, and nothing links an anchor to the state it produced.

- **Pass 3: the timeline read path (2026-12-03):** the pass `timeline-read-path.md` briefed is now
  built, in three parts, and the brief's own §6 answers and the mistake it made are recorded at its
  end. (1) **A classifier** -- `services/sheet_event_service.py`, the middle layer
  `sheet-lifecycle-model.md` named but nobody had written: `deltas -> events -> narration`, done at
  **read time**, so a better rule re-reads old history instead of needing a migration. `describe_change`
  turns one delta into one `SheetEvent`; ordered rules claim the ones with meaning (mind wiped, sleeved
  in, left a morph, skills, aptitudes, the nine point-buy collections), names come from
  `design_name_by_key`, a rule that needs state **declines** when it has no document (no false
  "mind_wiped"), and every unclaimed delta becomes a `FACT` event -- **nothing is dropped**, and removal
  is by `id()` because two deltas of the same shape are two events. (2) **An anchor names its state** --
  `DossierTimelineEvent.revision` (migration `0022`) plus `KIND_NOTE` ("Note on a save") and a
  `CheckConstraint` that a revision implies a character, because a marker only means anything with the
  sheet it belongs to; the bucket console gained a "Note on a save" select whose value is the revision
  row's **pk, not the number** (revision 4 exists on every sheet). (3) **The rail** --
  `services/sheet_history_service.py` joins the states to their notes into `RailLine`s and
  `views._character_rail` renders them on the hub, under the fiction's authored order with undated
  saves gathered below (newest twelve, the rest **counted**), each line showing both clocks. Clearance
  is asked **once, by the door**: the service takes already-serialized nodes, so the rail cannot become
  a second authorization rule, and it is owner-and-table only with **404** rather than 403, because a
  past state may contain a sub-sheet sealed since.
  Writing the hub test found a real defect and it is worth naming: a **sealed note vanished**. The stub
  from `serialize_timeline_event` carried the revision marker but **not** `character_id`, so the read
  model could not attach the note to its save and the line simply was not there -- a lock silently
  became a missing row. Both fields are now on the stub (sealing hides the words, not the existence of
  the line or where it belongs) and pinned in `test_dossier_bucket.py`. Tests: `test_sheet_events.py`
  (34), `test_sheet_history.py` (27), `test_hub_rail.py` (17), `TimelineStateNoteTests` in
  `test_bucket_console.py` (8). Full suite **1045 tests OK, 1 skipped** (from 957); `check` clean,
  `makemigrations --check --dry-run` clean. **Not built:** the scenario instrument, anchor/fork
  browsing, and the play document proper. **Owed:** the local DB still holds 9 characters, 0 states and
  0 anchors, so nothing here has been seen on a page a person made -- the first browser check of a
  save, its note and its rail on real data is still outstanding.

- **Bug pass on Pass 3 (2026-12-03):** three defects, all found by reading the new code against its
  own promises rather than by anything failing, and all three the same shape -- **a line that was
  not there and did not say so**. (1) A **second note on one save silently overwrote the first**:
  the rail's note attach was a dict keyed by revision, so the extra note was not merely unattached,
  it appeared nowhere, because having a revision excluded it from the standalone nodes too. The
  attach is now a **slot** -- one note is the save's line (dated first, then the author's
  tie-breaker, then the row), every other note stands beside it -- which is the rule the undated cap
  already kept ("a cap on saves must not be a way to lose somebody's words") applied to the join.
  (2) A **note naming a save that is not on the rail vanished** (same cause; reachable as soon as a
  state is pruned, which is exactly why the marker is not a foreign key), and so did one whose
  `revision` cannot be read; both stand on their own now. (3) An **aptitude whose key cannot be
  named printed the raw key** -- `_describe_path`'s fallback contradicted the module's own rule that
  a name comes from data or not at all; it reads "an aptitude" now, and a gained skill gained a
  meaning ("Gained Athletics (skill)") because burying it in the change list read as an oversight.
  The pin is `NothingIsLostTests` in `test_sheet_history.py`, which includes the property all three
  broke -- **every node and every state appears on the rail exactly once** -- with two more tests on
  the hub page and two in `test_sheet_events.py`. Dead imports in the two new services removed;
  dead imports elsewhere found by the same sweep and left alone, because they predate the pass.

- **The next phase prepared, not started: the scenario as an instrument (2026-12-03).**
  `docs/scenario-instrument.md` (indexed in `docs/README.md`) is the brief for Q6, verified against
  the code rather than remembered, in the shape Pass 3's brief took. What it establishes: a scenario
  is a **third kind of record** whose shape is already settled in `sheet-lifecycle-model.md` (a
  situation, not a character; participants, not contents; its own in-fiction clock, the one place a
  shared clock is right; and a wrap that is **a commit, not a special write**). What is built: the
  `Situation` record with its nesting, clock label and status, `SituationParticipant` with its
  revealed flag, `TestRecord` with its three visibility modes and the `sheet_revision` it read, the
  two storyteller-only routes and the roller, situational `NarrativeCondition`s that a sheet refuses,
  the revealed cast (Q7/`0021`), and -- since Pass 3 -- a meaning layer where a wrap's anchor can
  land against the state it produced. What is missing, and the first of these is the one to start
  from: **nothing ever wraps** (`grep -rn "STATUS_WRAPPED"` finds the model, two tests, and no view
  or service: the status has no act behind it and therefore no commit); a scenario has **no record
  and no order** (the `parent` FK is containment, not a path); a narrative has **no content** and
  play has **no driver** but a person typing; Q8's play document is not stored, though its shape *is*
  already documented here (`sheet-lifecycle-model.md`'s sibling `sheet-engine-survey.md` read it off
  the bundle: `SoloSimulspaceExportedModel { dependencyPacks, simulspace { pointBuyCharacters … } }`).
  The brief also records the order the docs settle -- content and driver, then the wrap, then the
  scenario that sequences them -- six decisions for the user (a scenario record or a new situation
  kind; which slice is first; what a wrap writes; Q4's player's seat; Q8's document; Q19's data
  source), the non-goals, the tests that will pin it, and the one candidate that needs **no**
  decision at all: **anchor/fork browsing** (settled by Q18, half-built by Pass 3's rail, and the
  only remaining timeline piece with a settled model and no surface). Documentation only -- no code,
  no migrations, no tests changed.

- **The scenario phase started: the wrap, which is the commit (2026-12-03).** `docs/scenario-instrument.md`
  briefed the phase and this is its first slice -- the one the brief recommended, because it is the
  piece that makes a *wrapped* situation mean anything: `grep -rn "STATUS_WRAPPED"` had found the
  model, two tests and no view or service, so the status existed and nothing ever set it.
  `services/wrap_service.py` closes a situation by **reusing the two write paths instead of
  inventing any**, which is the model's own rule ("one write path for sheets, one meaning layer for
  anchors"): each stated outcome goes through `condition_service.set_condition` (a revision with its
  change report), and the scene's meaning becomes a `KIND_DEBRIEF` anchor on every participant with a
  dossier, titled with the situation's title and carrying the summary plus the **cast as written**
  (`SituationParticipant.label` is stored, so a scene keeps its own words). It is small for that
  reason. Validation happens before anything is applied -- the participant really is in this
  situation, they have a sheet, the condition is active and durable -- so a wrap with one bad row
  writes nothing at all, the same discipline the roller uses; and the refusals are explicit
  (not a storyteller; already wrapped; a participant from another situation; an **extra given a
  durable outcome**, because a name has no sheet to commit to; an unknown or situational condition).
  A participant who came through unscathed is not written to at all -- no condition, no revision, no
  notice -- but the scene's line is left for them, because being in the scene is a fact about the
  character. The authored `since` on a committed condition defaults to **the situation's own clock
  label**. The **join the condition anchor was missing** is closed too: `condition_service` wrote an
  anchor for a condition change without ever naming the state it produced, so the rail listed the
  save and its meaning as unrelated rows; the anchor now carries `revision`, which is the same join a
  console-written note gets, and `test_wrap.py` reads it back through the rail. The surface is a
  "Close the situation" panel on the situation page, storyteller-only, with a durable condition per
  participant, the summary and an optional in-fiction date; once wrapped the panel is replaced by the
  fact, so the commit cannot be posted twice by accident. **Two defects were found by writing its
  tests, both in this pass's own new code**: (1) a **refused wrap fell through into rolling** -- the
  wrap branch set its error and then the roller read the same POST body, so the table saw the
  roller's complaint instead of the wrap's and a bad date could have written a test nobody asked for
  (the roll is the `else` of the wrap now, pinned by a test that posts a valid roll and an invalid
  wrap in one body); and (2) **`@login_required` landed on a helper**, because inserting three
  helpers immediately above `situation_detail` left that view's decorator attached to
  `_wrap_outcomes_from_form` and the page itself unguarded -- caught by `test_roll_ui`'s "a stranger
  is sent to sign in" failing with a 404, which is the kind of regression a targeted test file would
  not have caught. Tests: `test_wrap.py` (24): the commit, the join, the rail, the refusals, the
  surface, and the matrix (storyteller and admin may wrap; a player in the scene is not offered it
  and posting it is 404; everyone else never sees the page).

- **Bug pass on the wrap (2026-12-03).** Five defects, found by reading the new code and probing it
  rather than by watching the suite -- the suite says the code does what it was written to do, and a
  bug pass asks whether that was the right thing. (1) **A refused wrap handed back the summary but
  not the selections**: fixing a typo in the date meant re-picking every participant's outcome and
  retyping the scene summary, which is the surface punishing the table for its own refusal -- the
  roller had already been taught better. The template cannot look up `outcome-<pk>` by name, so
  `views._wrap_rows` reads the choice where the pk is a variable and tells each option whether it
  was picked. (2) **The durable-state block reached readers as a schema path**: `condition_service`
  is the one write path that is not the builder, so its paths were never in `_describe_path`'s
  vocabulary and a condition save read `state.condition: unscathed → hobbled`, with an unlisted key
  inside the block printing itself. `_STATE_PATHS` names the block's own keys, and a key this module
  has not been told about is named as the block rather than spelled out. This was the commonest
  non-builder save on a sheet, and the wrap's own commit writes it. (3) **Two tokens reached
  readers raw**: a rail node's kind printed `mission_log`, underscore included, on the hub rail and
  on the publication review, and the wrap was about to add `debrief` to that set -- the token stays
  on the serialized event for code, and `event_kind_label` (the model's `get_kind_display`) is what
  a template prints now. Same class as the uid leak in the previous bug pass. (4) **Two outcomes for
  one participant wrote two states**, the second being a revision whose only content is a moved
  `state.updatedAt`; now refused by re-read row, so a caller cannot evade it by passing a pk.
  (5) **Nothing stopped two storytellers closing one scene at once**: the situation is re-read under
  `select_for_update` inside the transaction and the status re-checked there (SQLite ignores the
  lock, production does not). Three findings are recorded in `docs/scenario-instrument.md` as
  decisions rather than fixed as defects: a re-stated condition still writes a `state.updatedAt`
  revision (defensible under "every accepted save is retained", but a wrap can leave a rail line
  that says nothing); a wrapped situation still accepts rolls and reveals (true to the model, since
  a roll is not a sheet write -- a question for the table); and the classifier has no MEANING rule
  for the state block, because naming a condition needs the `NarrativeCondition` vocabulary passed
  into a function that is deliberately pure over a stored report. Tests: `test_wrap.py` (27),
  `test_hub_rail.py` (+2), `test_sheet_events.py` (+3); full suite **1088 OK, 1 skipped** (from
  1080). One line of `_bucket_publication.html` was staged alone (`git apply --cached`, my hunk
  only) because that file carries a peer's unstaged comment edit.

- **Anchor/fork browsing built (2026-12-03b), and the honest half of it.** The user's condition for
  taking this pass -- "only if the infrastructure is there to support it" -- was the right question,
  and checking the markers before designing anything split `scenario-instrument.md` §10's wish list
  into one piece the data supports and two it does not. **Built:** a node's own page
  (`dossier/<slug>/anchor/<pk>/`, through the hub's door, 404 not 403, narrower than the embed in the
  way `character_sheet_revision` is), the fork graph around it
  (`services/timeline_graph_service.py` -- `ancestors` nearest-first out of `parent`, `branches` one
  level down), and the rail walking into it (`sheet_history` takes a `node_url` beside its
  `state_url`, a node's title and the note attached to a save open, and the `branch` chip links to
  *what it branched from*). No model field, no migration, no write path: `parent`, `branches`,
  `KIND_FORK`, the console's parent picker and `fork_of` on the serialized event were all already
  there. Three decisions are the pass's own: **a node the viewer may not know about is absent, not a
  stub, and the walk passes through it** (a draft must not govern what an owner sees);
  **`clearance_service.timeline_event_readable` words that rule once** and `character_rail_nodes` now
  calls it, so the rail and the graph cannot drift into two authorization answers; and **the walk is
  bounded twice** -- `MAX_ANCESTRY` (32, counting *steps*, so a hostile chain costs 32 queries and no
  more) and a `cycle` stop for a ring the console cannot make and the database does not refuse -- with
  `truncated`/`cycle` reported rather than passed off. **Not built, recorded instead:** "the two
  situations a fork diverges between" has no data (nothing links an anchor to a `Situation` in either
  direction -- and the wrap has the same hole, since its `KIND_DEBRIEF` anchor names its situation
  only in prose), and a throughline traversal has no identity to walk (`KIND_THROUGHLINE` is a label;
  no slug, no link, no row). Both are now questions 7 and 8 in `scenario-instrument.md` §7 with what
  each would need, rather than surprises for whoever builds them. Tests: `test_timeline_graph.py`
  (14 -- walk direction, both bounds, absence vs stub, the owner's own sealed node, and a
  `ThroughlineTests` that pins the omission as a decision), `test_anchor_ui.py` (17 -- the matrix,
  a draft 404s even for an ST, another dossier's node 404s, the page's content, sanitised markdown,
  both clocks, and a sealed ancestor that is a lock with no title), and `test_hub_rail.py` (+3 for
  the links). Neighbourhood run: 177 tests OK (rail, history, bucket, anchor, graph, hub, sheet
  render). Full suite **1122 OK, 1 skipped** (from 1088).

- **The batch reviewed, its defects fixed, its decisions de-duplicated, and `main` fast-forwarded to
  it (2026-12-05).** All 27 commits from `fd22ff6` to `969dcd6` were read against their own claims
  before anything was changed, and that reading is where the fixes come from -- four were real.
  **(1) A node that names a save is a note on it, and two write paths disagreed** (now Q20).
  `bucket_timeline_save` coerced the kind to `note` only from `event`, so an operator who chose
  **Fork** beside a state got a fork carrying a `revision` -- and the rail reads a node with a
  revision as that save's own note, so the entry stopped being a fork on its own page. The condition
  path was the same contradiction the other way round: `condition_service` wrote the anchor a change
  leaves as a plain `event` while handing it a revision. Both agree now, and
  `spacemarches_event_revision_is_a_note` (migration `0023`) makes it a property of the table rather
  than a habit of its callers -- the rail's own fixture, `test_hub_rail`, already assumed exactly
  this. The constraint cannot refuse stored data: `revision` arrived in `0022`, which is not on
  `main`, so every row that exists has `revision IS NULL`. **(2) The nav's role predicate was a
  second copy of `services/roles.py`**, spelled `user.is_st or user.is_staff or user.is_superuser` in
  `_spacemarches_header.html`; it asks the module now, through a builtin filter
  (`templatetags/sm_roles.py`). Writing the test for it found what the copy had been hiding: the link
  is the storyteller's while the index opens for any reader with a scene. Three existing tests pin
  that asymmetry (`test_roll_ui`, `test_hub_surface`, `test_play_visibility`), so it is recorded as
  Q21 for the user rather than changed by a template edit. **(3) `character_sheet_revision` had no
  `@login_required`** -- only `@require_http_methods(["GET"])` -- and was safe only because
  `sheet_visibility` refuses an anonymous viewer by construction, not by intent. It carries the
  decorator the rest of its family carries now: a signed-in stranger still gets 404, a reader who is
  not signed in gets the sign-in redirect, which discloses nothing because the answer is the same for
  every pk. **(4) `views._merged_rows` was a second implementation of `sm_display.cleared_value`'s
  type decision** -- in the same batch whose own docstring says the decision is made once -- so it
  delegates and keeps only what the template needs: a list, so `{% empty %}` can say a sheet has no
  summarized fields, and the one key drawn below the loop. The two unused imports the batch
  introduced are gone (`wrap_service.Sequence`, `test_wrap.SheetRevision`), and
  `_character_situations` counts the whole panel's rolls in one query instead of one per scene.

  **What was refused, with the measurement.** The review's own recommendation to gate the
  server-rendered sheet fragment on `_sheet_embed_assets_available()` is wrong, and acting on it
  would delete the thing the fragment is for: it *is* the no-script fallback, and the helper's own
  docstring says a deployment that never built the bundle is still a working deployment. Measured on
  the dev DB's eight sheets: `render_sheet` is 1.2–63 ms for documents of 1.1–12 KB, ~12 ms typical,
  and `cProfile` shows no hotspot (60% Django template render, 20% markdown/nh3). It is Q23, and what
  the code grew was a comment rather than a gate.

  **The rail's read, named rather than hidden.** `sheet_history` loads every retained state *whole*,
  because `events_for`'s rules read the state to tell an emptied collection from an edited one, and
  every save is retained on purpose. A throwaway probe (12 saves, a note on each) measured the hub at
  50 queries with exactly **one** of them touching `sheetrevision` -- all states with their documents
  in a single query, 2.4 KB in that fixture against real documents of 1.1–12 KB -- so the cost is
  linear in saves × document size and *constant in queries*. Named at the read, and Q22 carries the
  options.

  **De-duplicated, recorded, and one mistake kept on the record.** The topical documents no longer
  keep two copies of a decision: `play-layer.md`'s "Decisions, second round" section is folded back
  into the numbered entries it claimed to supersede, restatements that belong to another document are
  pointers to it, and the register gained Q20–Q23. The templates that still printed a stored token
  where a name exists -- the roster and dossier cards printing `point_buy_v2`, and the sealed-sheet
  card printing `st_only`/`secret` directly above the words for them -- now render the name, and
  `test_display_filters.py` scans every shipped template for that class of fault, so the next one
  fails a test instead of reaching a page. **The record for `969dcd6`:** "Local Agentic Pass" is the
  only commit in the batch with a placeholder title and the only one that updated no document, and it
  fixed a real user-visible bug -- four partials opened a `{# ... #}` on one line and closed it on
  another, and Django's `{# #}` cannot span lines, so the comment's own text printed onto the page.
  `test_templates.py` (+107) now scans every shipped template for that and for an unterminated
  `{% comment %}`. **Not fixed, recorded instead:** the unused imports that predate the batch (the
  six in `views.py`, `settings.get_random_string`, `bucket_views.Http404` and `ReputationGrant`,
  `clearance_service.ProtectionAccessLog`). No linter here enforces it, and `views.py`'s import block
  is doing double duty as a re-export surface -- a blind tidy is how an import someone relies on
  disappears.

  **Also in this batch, and not about Spacemarches:** the working method is written down where the
  next agent will find it. `AGENTS.md` gained "Working method — process & architecture rules" (31
  rules in six groups, each drawn from something one of these 27 commits got right or wrong),
  `docs/agent-prompt.md` is the same rule set as a standalone prompt for an instance that starts
  outside this checkout, and `docs/README.md` points at both. The ruleset exists twice on purpose:
  both files say so on their face, and both say `AGENTS.md` wins if they ever disagree.

  **Merged, and not as planned.** The plan was a fast-forward: `origin/main` was at `bfb2baa`, an
  ancestor of this branch. It moved while the batch was in flight -- `d3f4e40` "Integrate Deadletter
  palette and letter journeys" landed on `main` at 03:35 that morning -- so the merge was real: one
  commit on their side, 163 on ours, two files overlapping. `letters/views.py` auto-merged;
  `spacemarches/spacemarches-palette.js` conflicted in the only way a one-line bundle can -- both
  sides had changed the same 94 KB minified line, so no line-oriented merge can see that the two
  changes are independent (ours: `gt?.(r)` and `C(newR)` refreshing from the prefs it is handed;
  theirs: the `deadletterPalette` flag, its storage keys and the Industrial Mail preset). Resolved
  with a word-level three-way merge -- `git merge-file` over one token per line, from base `bfb2baa`
  -- which came out clean and carries both sides. CRLF preserved and no history rewritten; `main` is
  the branch production tracks from here.

  **What the merge exposed, and how it was settled.** It turned the suite red on
  `accounts/test_deadletter_palette.py`, which is theirs and green on `origin/main`: it asserted the
  whole site chrome -- the palette panel, its contrast controls, the header navigation, the gold
  letters CTA -- on `login` and `register`. On `main` those pages extend `base.html`, so it held;
  here the eleven auth pages are served by `templates/account/_auth_shell.html`, one card by contract
  (`test_account_layout.py`). Neither side was wrong about its own branch, and the auth page was
  wearing a lie: `account/login.html` says *"This page is wearing the Deadletter Mail palette"*
  while `accounts/theme.py` declared `stylesheet: ""` and `prepaint_template: ""` for that surface,
  so the page described a palette it never loaded. Settled with the product owner: **the palette
  engine reaches every Deadletter page; the site chrome reaches only the pages that have chrome.**
  The Deadletter surface now declares `html_attrs: "data-deadletter-theme"`,
  `stylesheet: "css/deadletter-theme.css"`, `palette_script: "spacemarches/spacemarches-palette.js"`
  and a prepaint template, and the shell reads all four -- which is what its `stylesheet` and
  `prepaint_template` hooks were built for, and what that registry's own docstring predicted
  ("when that app is wired to the MeshNet palette implementation, only this file changes").
  `base.html`'s inline prepaint became `templates/_deadletter_palette_prepaint.html`, included by
  both, so the letters pages and the shared door apply one cached palette one way. Their test was
  split to match: palette assertions on all four doors (`home`, `login`, `register`,
  `request_a_letter`), chrome assertions on the two pages that render a header, and one assertion
  that a page whose copy names a palette loads it. **Verified three ways rather than asserted:** the
  Django suite below; the engine's own node harness, `node accounts/test_palette_engine.cjs` --
  "Palette isolation, controls, persistence, contrast and unavailable storage passed", and that
  harness stubs `getElementById()` to null, i.e. it exercises exactly the panel-less page the auth
  pages are; and a browser check of `/accounts/login/` on the dev server -- zero console messages,
  `data-deadletter-theme` on `<html>`, `window.SpacemarchesTheme` an object, the engine having
  written `deadletter-theme-prefs`, the Deadletter Material tokens live on `:root`, and the auth
  card's computed styles unchanged (white card, 10px radius, `#4a6fa5` button) rather than re-themed
  by the stylesheet it now loads.

  **A mistake of this pass, kept on the record.** The two comments written into `_auth_shell.html`
  and `base.html` were multi-line `{# #}` -- and `test_templates.SingleLineCommentTests`, added by
  `969dcd6` for exactly that bug, failed the suite and named both files and line ranges. They are
  `{% comment %}` blocks now. The guard earned its place on its second day, catching the hand that
  wrote it.

  Verification, quoted: `manage.py check` -- "System check identified no issues (0 silenced)";
  `makemigrations --check --dry-run` -- "No changes detected"; full suite `manage.py test --parallel
  4` (each worker its own test DB) -- **Ran 1142 tests in 312.1s, OK (skipped=1)**, from the 1122 this
  batch left at `969dcd6` and the 1132 before the palette test was split into three. The touched
  modules were run serially as well -- 258 tests OK in 336.5s (condition, sheet render, bucket
  console, wrap, play visibility, hub rail, anchor, dossier bucket, sheet events), 72 OK for the nav
  and roller pair with `test_hub_surface`, 22 OK for `test_display_filters`, and 85 OK for
  `accounts` on its own.

- **The visibility slice: three doors that were not being asked, and a 500 where a 404 was promised
  (2026-12-05b).** Found by reading the play layer adversarially after the batch above, each claim
  verified in the code before anything changed. All three break the same sentence -- `may_read` is the
  door and `cast_for` is the cast filter -- and each is a surface answering that question without
  asking it. **(1) A player's page listed rolls from situations nested inside the one they were in.**
  `roll_service.visible_tests` asked `may_read` **about the parent only** and then walked every
  situation inside it, appending any `public` record -- while the same view withholds the list of
  nested scenes from a player with the words "a player reading their own scene has no business walking
  down into the scene that holds it", and the sentence explaining the walk lives inside a block that is
  empty for a player: they got the disclosure and never the explanation. The filter now asks per
  situation (`situation_service.readable_situation_ids`, one query, and the expression `may_read`
  itself is now written from) and reads the rolls of the situations the viewer has a part in. **(2) An
  announced roll printed a part's name while the same page hid it two panels up.** `visibility ==
  "public"` was read as "legible to everyone" without asking about the part the roll names. Such a
  record now comes back with `name_hidden`, the way a kept roll comes back with `numbers_hidden`, and
  the template says "A part not yet revealed" -- announcing a roll is not a second way to reveal a
  participant, because `set_revealed` is the one act that does that. The question is asked as "is this
  a part the cast list is hiding", not "may this viewer look up this character": the second way took
  the name off the rolls of a character whose participant row had been *removed*, which
  `remove_participant` promises will not happen ("a cast list is not a history"). **(3) The reveal
  control answered 500 where its neighbour promises 404.** A non-numeric pk raised inside the ORM, and
  the guard is `isdecimal`, not the `isdigit` this slice's own brief had called the house standard:
  `isdigit` is also true for characters `int()` refuses ("\u2460", "\u00b2"), which is the same 500
  one step further in. Every guard of this shape now uses the same word -- the reveal branch, the six
  in `bucket_views`, and the block-answer endpoint.

  **What was refused rather than faked.** The wrap's debrief anchor names the whole cast including
  unrevealed parts and is unsealed (`wrap_service._record_scenario_anchors`) -- that is intent, pinned
  by `test_wrap.py::test_the_scene_leaves_a_line_on_every_rail`, and sealing the anchor would cost every
  player their own debrief line; it is **Q24**, with the note that a fresh participant defaults to
  `revealed=False`, so two of its options change the common case. The index's roll count includes
  rolls the storytellers keep, so the number tells exactly the people the flag hides a roll from that
  there is one: **Q25**. And a roll by a part with no sheet carries only the label the narrators typed
  (`_roll_from_form` copies `participant.label`; nothing on the row says which participant it was), so
  the reveal rule cannot reach it any way that is not inventing an identity from a string: **Q26**,
  whose honest option is a `participant` foreign key on `TestRecord`. The slice's brief is in
  `play-layer.md` §"The visibility slice".

  Verification, quoted: `manage.py check` -- "System check identified no issues (0 silenced)";
  `makemigrations --check --dry-run` -- "No changes detected" (no model change: the fix is a read
  rule and a guard); full suite `manage.py test --parallel 4` -- **Ran 1150 tests in 307.7s, OK
  (skipped=1)**, from the 1142 above. `test_play_visibility.py` gained 8 tests (a player does not read
  a nested scene through their own, a storyteller reads the whole subtree, a player in both reads
  both, an announced name hidden from a player and read by a storyteller, revealing the part is what
  puts the name on the roll, the name survives the part leaving the scene, and the bad-pk reveal that
  writes nothing), and the touched neighbourhood was run on its own: `test_play_visibility`,
  `test_roll_ui`, `test_bucket_console`, `test_dossier_bucket` -- 104 tests OK in 158.7s.

- **A general `/roll`: the engine is borrowed, the limits and the sentence are ours (2026-12-06).**
  `/roll 4d6kh3+2` posts the dice in the channel -- `**Name** rolls:` and then every die, every
  modifier and the total, which is what the engine already draws (`4d6kh3 (4, 5, 4, ~~4~~) + 2 =
  `15``). A new topical document carries it, `docs/discord-bot.md`: what the bot is as a surface, the
  brief for this slice, and its open questions.

  **What existed and was not this.** Three pieces of dice machinery are in the tree and none takes
  notation: `success_test.roll_digit()` is the Eclipse Phase percentile die (two digits kept apart
  because criticals and flip-flops read them), `lifepath_service._roll_d10` rolls a table's dice from
  an *injected* seed, and `meshnet_adapter_service._normalize_dice` is a notation *filter* that never
  rolls. So the thing that looked most like a dice engine here was a validator.

  **The decision, made by the user from a written brief, with its licence stated first** (the house
  rule): **depend on `d20`** -- MIT, `github.com/avrae/formaldice`, PyPI 1.1.2, the engine behind
  Avrae and therefore the notation players already know. The licence was read off the wheel rather
  than inferred: its PyPI metadata has an **empty** `License:` field (`UNKNOWN`) with an
  `OSI Approved :: MIT License` classifier, so the packaged `LICENSE` was read -- MIT, "Copyright (c)
  2020 Andrew Zhu". Recorded in `requirements.txt` beside the pin, in the module docstring, and as D1
  in the topical document. Two costs were verified rather than waved away: it arrives with its own
  declared pins (`lark-parser` 0.9.0, `cachetools`), which was installed and **rolled on this
  project's Python 3.13.13** before the choice was offered; and its dice come from the module-level
  `random`, so anything else in the process that seeds it can make a bot roll predictable (and a test
  can, in exchange, name the exact sentence it expects). The alternatives -- vendoring the seven files
  as the MeshNet bundle is vendored, or writing our own evaluator in the house style -- are written up
  in D1 with what each would cost, so the choice can be revisited without redoing the study.

  **What this repository owns, and the two places it diverges from the engine's defaults.** The
  limits are ours and are enforced *before* a die is rolled: 500 characters, 5 `;`-separated
  expressions, 20 repeats, 500 dice, and an answer that stops at 1800 characters at a whole roll,
  saying how many it left out. The refusals are ours too -- they hand back what the reader typed
  instead of the parser's own complaint (which names lark tokens) -- and they say "at least" where
  they must, because `2d6e6` and `1d20rr1` ask for dice the syntax does not show. The engine's own
  bound (200 dice per expression) is the net under that count, not a second answer to it. Then:
  **(1) strict parsing.** The engine can read `1d20+5 to hit`, but with that switch on it reads
  *anything it cannot parse* as a comment -- so `2d6!` quietly rolls `2d6` and says nothing about the
  `!`, which is a silent loss of what the reader typed. We parse strictly: `1d20+5 [to hit]` works
  (the bracket form is an annotation in this grammar, so it survives), and `2d6!` and a bare comment
  are refused with a message that shows the bracket form. This is the one deliberate divergence from
  Avrae, and two tests hold it. **(2) nothing is written down.** A roll typed into a channel has no
  situation, no actor, no target and no sheet revision, so it is not a `TestRecord`: the command
  posts a message, `roll_service` stays the only path that writes a test, and a test asserts the
  whole roll runs with **zero queries** and leaves no row. `dice_roller` is also deliberately **not**
  re-exported from `services/__init__.py`, so that a third-party parser is not a hard import for the
  website and every management command to serve a command only the bot has.

  Verification, quoted: `manage.py check` -- "System check identified no issues (0 silenced)";
  `makemigrations --check --dry-run` -- "No changes detected" (nothing stored, so no model change);
  full suite `manage.py test --parallel 4` -- **Ran 1191 tests in 249.3s, OK (skipped=1)**, from the
  1150 above (+41: 33 in the new `spacemarches/test_dice_roller.py` and 8 in `RollCommandTests`).
  Its own two modules were run alone first: 54 tests OK in 0.8s. And because the client here is
  Discord and a live sync needs a token, the **payload Discord would actually receive** was dumped
  from `build_bot()`'s tree and checked by hand: `dice` a string, required, 1-500 characters;
  `repeat` an integer, optional, 1-20; `advantage` a string with three choices; `private` a boolean,
  optional. No browser check is owed -- this batch touches no page, no template, no asset and no
  client component.

  Not done, and stated rather than implied: no wiring at all (no situation, no character, no page),
  no saved macros, no batching "roll for the table", and no other command. Two open questions are
  recorded in the topical document -- whether a general roll should show the engine's D&D-shaped
  notion of a critical (**Q1**), and whether a roll should ever be written down (**Q2**), which would
  be a new write-path decision rather than something the command may quietly start doing.

- **`/dice`, and crit modes that read the dice instead of changing them (2026-12-06b).** The
  command is called **`/dice`**: the user's instruction was that it *replaces* `/roll` rather than
  sitting beside it, so one act has one name -- the registration, the handler
  (`handle_dice_command`), the tests (`DiceCommandTests`) and the documents all moved with it.
  Added: **crit modes** and the Eclipse Phase target. The user's framing was *"Perhaps 'crit mode'
  is a type of additional (optional) command? D&D vs Exploding vs Eclipse Phase (d100,
  doubles/superiors + 00 crit success + 99 crit fail)"*, so `crit:` is one optional choice on the
  same command -- `none` (default, prints nothing), `dnd`, `exploding`, `ep` -- and `target:<0-99>`
  supplies the number EP's ladder needs. This closes **Q1** as option (b) generalized: the engine's
  D&D verdict is available, but *opt-in*, so no table has D&D's language imposed on it (**D3**).

  **A crit mode is a reading, never an action.** It annotates the answer; it changes no die and
  writes no row. Three modes, each judged by the rules that already own it: `dnd` by the engine's
  own `RollResult.crit` (a single kept d20, 20/1 -- the shape is asked about separately, because
  `crit` answers `NONE` both for "not a d20 roll" and for "a d20 that was neither 1 nor 20");
  `exploding` by the engine's own mark on the literal that exploded; `ep` by `success_test` --
  `get_success_test_result` and its `RESULT_LABELS`, the same function the play layer's roller
  calls, with `MIN_TARGET`/`MAX_TARGET` imported rather than restated so the slash command cannot
  offer a target the rules would refuse. **A mode that cannot read a roll says so** -- *"no d&d
  reading (needs a single kept d20)"* -- because silence would read as "the rules looked and found
  no crit"; `crit:none` prints nothing, and that quiet is honest because nobody asked. Two facts
  the readings rest on were probed rather than assumed: **`d%` is a tens die** (0, 10 ... 90, never
  99), so `crit:ep` refuses one and names `1d100` instead of inventing a critical that cannot
  happen; and a **`1d100` that lands on 100 is EP's 00**, read as `face % 100`, which is the only
  mapping under which 00 is reachable at all.

  **An option that could not apply is now refused before a die is rolled.** Advantage silently did
  nothing on any expression whose leftmost node is not a single `1d20` -- `/dice 4d6kh3
  advantage:advantage` printed dice identical to an unadvantaged roll and said nothing about it.
  That is the same lie as a quiet non-reading, so it is refused with the reason, and the check *is*
  the engine's own applicability function (`d20.utils.ast_adv_copy`, the one `Roller.roll` calls)
  consulted on a parsed tree -- which is why the refusal costs no dice. `target` without `crit:ep`
  is refused the same way. Both refusals are answered ephemerally.

  **A bug the bug pass found, kept on the record.** The exploding reading was first written as "a
  die showing its maximum face", comparing `Die.number` to the die's size, and it passed the suite
  it came with. Two things were wrong. `Die.number` is `values[-1].total` and an explosion
  **appends** a literal, so on an exploded die it reads the *explosion's* face (the 1 that stopped
  it) rather than the 6 that caused it; and a maximum face is not the rule, because `e5` is a legal
  threshold -- `2d6e5 (2, 5!, **1**) = \`8\`` explodes on a 5. Reading the engine's own
  `Literal.exploded` mark fixes both, and it is not a rule of ours at all. The same read of the
  engine's source caught a second defect the same hour: the EP check "the roll must be just the
  die" was written with `result.expr is not die`, and `result.expr` is *always* an `Expression`
  wrapper -- so every EP reading refused itself. It is now asked by identity of the wrapper's own
  `roll` node, `1d100kh1` included. Both cases are pinned by tests (`2d6e5` -> *exploded 5*;
  `4d6kh3` with a 6 and no `e` -> nothing to say; `1d20rr1` -> not an explosion; `1d100+5` -> a
  note, because EP reads the die's digits and not a total).

  Verification, quoted: `manage.py check` -- "System check identified no issues (0 silenced)";
  `makemigrations --check --dry-run` -- "No changes detected"; full suite `manage.py test --parallel
  4` -- **Ran 1222 tests in 213.7s, OK (skipped=1)**, from the 1191 above (+31: `test_dice_roller.py`
  33 -> **59** and `test_discord_bot.py`'s command tests 8 -> **13**), the two modules run alone
  reading **59 OK** and **26 OK**. The payload Discord would receive was dumped again from
  `build_bot()`'s tree: tree names `['debrief', 'dice', 'dossier', 'intake', 'lifepath', 'link']` --
  `/roll` is gone -- and `/dice` carries `dice` (required string 1-500), `repeat` (int 1-20),
  `advantage` (3 choices), `crit` (4 choices), `target` (int 0-99, the rules' own range) and
  `private`. No browser check is owed: no page, template, asset or client component is touched.

  **A claim in `docs/discord-bot.md` turned out to be false and was corrected in place, with the
  correction kept on the record.** It said the command "consults no rules", which was true of
  `/roll` and stopped being true the moment `crit:ep` landed: the readings do consult `success_test`.
  What survives is the narrower claim the tradeoff needs -- the *dice* are still the engine's
  `random`, and this repository's rules die (the percentile digit, whose two digits are kept apart
  for crits and flip-flops) is still untouched. Q2 stays open: nothing here is written down, so
  `roll_service` is still the only path that writes a `TestRecord`.

- **A brief for the scenario engine, written before any of it (2026-12-06c).** Two scoping notes — a markdown/Obsidian scenario path stored decomposed (“a blown-apart version of a Nano-op”), a “Muse” that only ever points at documents, and a database of characters who completed an op appearing as background characters in other people's games — were turned into docs/scenario-engine-model.md rather than into code, per the doc-before-code rule. It records what exists with file:line, including two things no document had mentioned: the dormant OperationSession/FieldAgent pair (0 rows, read only by selectors.py ← the portal), and views.api_sync, which stores a client-supplied clearance_summary that selectors.py reads back as unlocked_logs. It states what the data does not support — there is **no cross-campaign visibility of any kind** in the codebase, so the “other classified missions” feature has nothing to stand on until N5 is decided — and it reads the named prior art with licences: Inform 7 is Artistic 2.0 (take the idiom, refuse the Glulx VM), **Ludoscope and PhantomGrammar are not publicly available at all** (the article that recommends them says so), Atlas VTT is AGPL (so nothing vendored), Ink is MIT (shape only, runtime refused). The handoff contract to the EP engine is pinned narrow: a mechanical_call in {kind, sources, visibility}, a result out {record_id, reading}, through roll_service and no second write path. Decisions **N1–N10** are registered in it. Only docs/ changed in this pass: the brief, its index row, and **Q24's decision (option (a))** now recorded in play-layer.md — decided, not built.

- **The Census walk: a cursor, retention and a rail — the scenario engine's first act (2026-12-06d).**
  Slice 1 of `docs/scenario-engine-model.md`, and the one the brief's own measurement made
  *smaller* than the model implied: N11a (the Census gains a cursor and stays itself) plus N12a
  (every answer is retained as a state). Two rows, migration
  `0024_census_walk_and_answer_states` — **`CensusWalk`** (`chapter_id`/`question_id`, `tick`,
  `status`, `controller`, and `anchored_chapters`, the chapters this walk has already committed to
  the rail) and **`CensusAnswerState`** (one row per accepted answer; `revision` monotone per census
  and **derived under the census row's lock**; an empty answer is a *clear*, and a clear is a state).
  `save_census_answer` is still the **only** write path and the only thing that changed: one
  transaction retains the state, materialises `responses` (so every page, export and older test
  keeps working unchanged) and advances the walk. The rail is one `KIND_CENSUS` anchor per
  **completed chapter** — `occurred_on` left null, because a questionnaire has no authored fiction
  date and the table's timestamp is the audit clock; `sort_order` = the walk's tick; and
  `clearance_kind` mirroring the census's own protection, so the line never says more than the census
  does (the Q24(a) rule, asked again by the same door).

  **The bug pass found a real defect in my own first cut.** The three dossier↔census sync callers in
  `character_cross_sync.py` go through `save_census_answer` — which is the house rule working — so a
  backfill would have **advanced the reader's cursor** and could have committed a chapter to the rail
  that the reader never finished. The fix is a parameter, not a second path: `advance_walk=False` for
  the sync callers, pinned by `test_a_sync_is_not_a_walk_step`. Two honest limits were then stated
  instead of faked: a Census with **no dossier has no rail** (an anchor is a dossier line and
  `DossierTimelineEvent.dossier` is not nullable) — such a walk still advances and still retains — and
  an **anonymous** controller is not deduplicated by the one-active-walk constraint, because SQLite
  and MySQL both treat NULLs as distinct, so an anonymous walk is found by census alone (pinned by
  `test_an_anonymous_walk_is_found_again_rather_than_recreated`). A third pin keeps an old mistake
  from returning: clearing an answer after a chapter line does **not** take the line back — history is
  narrower than the present, and an anchor says what happened, not what is true now.

  Verification, quoted: `manage.py check` — "System check identified no issues (0 silenced)";
  `makemigrations --check --dry-run` — "No changes detected"; `spacemarches.test_census` —
  **Ran 21 tests, OK** (10 existing + 11 new); full suite `manage.py test --parallel 4` —
  **Ran 1233 tests in 304.2s, OK (skipped=1)** — exactly +11 on the 1222 above.

  **The browser check paid for itself on its first load**: `/spacemarches/census/<pk>/` on a live
  server returned **500 — `no such table: spacemarches_censuswalk`** — because the shared local SQLite
  dev DB was three migrations behind (0022, 0023 and 0024 all unapplied; `manage.py migrate
  spacemarches` then applied all three). Any page touching a new table would have failed the same way
  and no test in the suite would have said so. After migrating, the check passed against a scratch
  census: the page's own AJAX save returned **200** for `POST /spacemarches/census/3/answer/`, and the
  reloaded meta strip read `Voice First-person (as character) || Answered 1/117 (1%) || Walk 1–5 Fall,
  Origin, Morph, Home & Livelihood · How did you come into being? · tick 1 || Dossier Probe Subject` —
  the cursor one prompt on, the tick at 1, the line naming the chapter it is in, and no console or
  network error. The scratch user, dossier, census, walk, states and the dev server were all removed
  afterwards; the browser tab was left to the user.

  §13 of the brief said `last_anchored_chapter`; the field as built is `anchored_chapters`, a list.
  **The claim was corrected in place, with the error kept on the record.**

- **The walk affordance: one false alarm, two real weaknesses (2026-12-06e).** A reader reported
  "the walk button fails to load". The link was **not** at fault: `?chapter=<id>` is the census
  page's own existing convention (`valid_chapter_ids` in `census_detail`), and every variant of it
  answered **200** — through the test client and in the browser, where the strip's link resolved to
  `?chapter=origins` and rendered the chapter (22 nodes). What the reader hit was a **dead dev
  server**: the 8765 server was stopped (and the scratch census deleted) when the slice was
  recorded, and the browser tab was left sitting on `.../census/3/?chapter=origins` with an empty
  document. Stopping a server a reader is still using is the mistake, and it is on the record here
  because it cost a report.

  Behind the report were two genuine weaknesses, both fixed and both pinned:

  1. **The link reached the chapter, not the prompt.** `_census_question_card.html` already carries
     `id="census-q-<id>"`, so the strip's link now ends in `#census-q-<question_id>` — clicking it
     lands on the prompt the walk is on rather than at the top of a 117-prompt page. Verified in the
     browser: a fresh census -> `?chapter=origins#census-q-1` (`scrollY` 1698, `:target`
     `census-q-1`), and mid-walk -> `#census-q-2` (`scrollY` 1553).
  2. **A census with no walk showed nothing at all** about where it would begin — which is exactly
     what "fails to load" looks like. `walk_head(census)` is a **read** of the head of the same order
     the walk itself uses, so the strip can say `Walk / not started · <chapter> · starts at <prompt
     heading>` with the same deep link while a GET still creates nothing.

  Pins: `CensusWalkTests` 11 -> **13** (`test_the_page_says_where_a_walk_would_start_before_it_does`,
  which also asserts `CensusWalk.objects.count() == 0` after the GET, and
  `test_the_walk_link_reaches_the_prompt_and_not_just_the_chapter`). Verification, quoted:
  `manage.py check` — "System check identified no issues (0 silenced)"; `makemigrations --check
  --dry-run` — "No changes detected"; `spacemarches.test_census` — **Ran 23 tests, OK**; full suite
  `manage.py test --parallel 4` — **Ran 1235 tests in 197.177s, OK (skipped=1)**.

- **The sheet and the roll: a brief before the consequence (2026-12-06f).** The owner deferred a
  control-with-a-consequence until the *sheet* can be rolled from, so `docs/sheet-and-roll-flow.md`
  measures the gap rather than assuming it. Five things it found that no document had said:
  (1) **a reader for exactly this already exists and nothing calls it** —
  `sheet_stat_service.base_options/base_for/named_skills/keyed_skill_count/no_options_reason` are
  imported by `sheet_render_service.py:52` and used by **no view or service**, while
  `sheet_render_service.py:465` counts unnamed skills from its own rows instead of asking
  `keyed_skill_count` (a second implementation of a decision that already has one); (2) the sheet
  document has **four writers** (`save_generated_character`, `update_sheet_profile_fields`,
  `finalize_and_export_session`, plus the `state` block), against the one-write-path rule;
  (3) **skills are keyed by design identity in 7 of 9 development characters**, so a skill picker is
  empty for most of them today — stated, not faked, in `no_options_reason`'s own words;
  (4) `roll_and_record` **already accepts** `character`, `sheet_revision`, `pools` and `modifiers`,
  so no schema change is needed to roll from a sheet — the wire is what is missing; (5) **the
  storyteller pack is served to anyone**: `views.py:2703` defaults
  `include_storyteller=True` whenever the query param is absent, so an anonymous client
  receives `ep-crb-storyteller` (22 designs, confirmed in the served payload) and the bundle hides GM
  packs only client-side. Access decided by a caller's parameter is what the house rule forbids.

  The pass also **triaged the MeshNet feedback a player sent** (A–G in §4) with evidence rather than
  filing it: the duplicate traits are **pack data plus an adapter mis-read** (247 trait rows, 121
  unique names, and `meshnet_adapter_service.py:782` reads `system.subtype` where it
  should read `system.source`); the 29 individual Mental Disorders are marked
  `traitType="positive"` **in the fixture itself**; the duplicate sub-strains are two source
  files (a summary and a definition) merged into one design type; morph configuration and gear are
  **data present, bundle UI unbuilt** (a literal `"TODO"` for Gear Points); and the
  "Add: Trait lands on the tab to its right" bug is a **stale tab index in the vendored bundle**
  (`assets/Tabs-CTXjKbwT.js:1`), which belongs upstream in `mesh-net` — this repository cannot
  honestly patch a minified vendor bundle. Enabling `ep-copt` (91 real Character Options rows,
  currently skipped by `seed_meshnet_data.py:86-87` and pinned empty by a test) is **a licensing
  decision first**.

  Decisions **S1–S9** are registered in the brief. Only `docs/` changed in this pass: the brief and
  its index row. The first slice proposed is **"a roll names its source"** — the roller offers the
  sheet's own bases, the server resolves the chosen one through `base_for`, and the recorded roll
  carries the source and the sheet revision. Nothing is built yet.

- **A roll names its source (sheet/roll slice 1, 2026-12-06g).** The roller at
  `/spacemarches/situation/<pk>/` offers the cast's own sheets: `views.situation_detail` builds
  `roll_sources` through `sheet_stat_service.base_options`, and `situation_detail.html` renders one
  `<select name="base_source">` with an `<optgroup>` per participant and each option's value the
  **name** `"<participant_pk>:<label>"` -- never a number. `views._roll_from_form` reads it, takes the
  participant from the key, resolves the label with the new
  `sheet_stat_service.option_for(character, label)` (the function `base_for` is now written in terms
  of, so naming has one implementation), and records *that* base. A posted `base_points` is ignored
  whenever a source was named; a posted `test_type="other"` is replaced by the source's own kind; and
  the row keeps the sheet's number, the sheet's word for the thing as its `label`, and the cast list's
  words as `actor_label`. No schema change: `roll_and_record` already took sources.

  **A claim this brief made was wrong and is corrected there.** §7 first said a named source would be
  recorded in `modifier_parts`. It cannot be: that field is *added to* the base to make the target, so
  a source stored there would have **doubled it** -- the silent arithmetic error "the server owns the
  arithmetic" exists to prevent. A source *is* a base and is recorded as one. Kept on the record
  because "base or modifier?" is the whole design question.

  Three refusals, each writing nothing and handing back what was typed: a key from another situation
  (or with no character); a key naming a different participant than the cast select did (two people in
  one roll is not something to answer by guessing); and a label the sheet does not offer, with
  `no_options_reason` appended. A sheet that offers nothing is **listed with the reader's own words**
  rather than omitted -- "no numbers on it yet", or "N skills stored by identity are not offered here"
  beside the aptitude checks it *can* read.

  Pins: `test_roll_ui.py::TheRollerReadsTheSheetTests`, **11 tests** (module 30, was 19). Verification,
  quoted: `manage.py check` -- "System check identified no issues (0 silenced)";
  `spacemarches.test_roll_ui` -- **Ran 30 tests, OK**; full suite `manage.py test --parallel 4` --
  **Ran 1246 tests in 252.001s, OK (skipped=1)**. Browser check -- real page, real dev DB, and the dev
  server had to be restarted because it runs `--noreload` (a stale `views` module serves the old page
  with the `{% if roll_sources %}` block silently absent, which is exactly what "fails to load" looks
  like): the page rendered `1:Infosec — base 62` and `2:COG check — base 60` with the note
  "Keyed: 1 skill stored by identity is not offered here."; selecting Infosec and submitting wrote
  `TestRecord` pk 1 = base_points **62** (the posted 60 was ignored), target 62, `label` "Infosec",
  `test_type` "skill", and the page read "Marlowe (census_probe) rolled 59 against 62: Superior success."

- **The Storyteller-only pack was served to anyone who asked (2026-12-06h).** Four views asked the
  service for Storyteller-only material on behalf of whoever reached them: `api_meshnet_packs`
  defaulted its query parameter to *on*, and `api_design_pack_detail`, the compendium detail and the
  pack list passed `include_storyteller=True` with no user in the question. The decision is now in the
  service -- `design_pack_service.may_read_storyteller_content(user)` (`roles.runs_the_play_layer`),
  read as `_serves_storyteller_content(user, flag)` -- so the parameter can only *narrow* what the
  role allows and all four callers are fixed at once. Three tests pinned the leak (one of them
  asserted, from an anonymous client with `?storyteller=1`, that the pack came back); they now make
  the *Storyteller* the reader and say in their own comments what they used to assert.

  Three things that needed a decision rather than a discovery: the compendium's "holding back N"
  count stays a disclosure to every reader (asked for with `count_withheld=True`, documented as a
  number and never the rows, so a bound the reader is not told about cannot read as "this is all of
  it"); the toggle and the "+N" link are offered only to an account that may use them, with the flag
  narrowed once in `_filter_ep2_queryset` so every `storyteller=1` link stays truthful by
  construction; and a hidden pack answers **404**, not 403 -- a refusal that admits it exists is
  itself a disclosure.

  Verification, quoted: `spacemarches.test_ep2_data spacemarches.test_api_caching
  spacemarches.test_meshnet_native` -- **Ran 43 tests, OK**. Live against the dev server: anonymous
  `api/meshnet/packs/` serves 3 packs (`ep-crb`, `ep-copt`, `spacemarches`) and is byte-identical with
  `?storyteller=1`; `packs/ep-crb/` is 200 while `packs/ep-crb-storyteller/` and
  `api/packs/ep-crb-storyteller/` are 404; and the same API fetched from the signed-in Storyteller's
  browser session returns **4**, including `ep-crb-storyteller` -- the check that mattered, because
  the vendored bundle never sends the parameter (the word does not appear in it).

- **`ep-copt` is imported and served (S6, 2026-12-06i).** The pack shipped *templated*: its
  `DesignPack` row was served and its content deliberately unimported, so the compendium offered a
  pack that was always empty. The licensing decision is stated before the rows, as the repository
  requires: **Eclipse Phase 2e Character Options, CC BY-NC-SA 4.0, © Posthuman Studios LLC, sourced
  from `TheGam1ngWizard/ep2e-virtual`** — the same term as the census and CRB content already
  redistributed here, and the licence follows the content rather than the repository that quotes it.
  Recorded in `spacemarches/fixtures/ATTRIBUTION.md` (new section), the seeder docstring, the pack's
  `metadata` (`license`, `copyright`, `status: imported`) and the README count.

  `CANONICAL_DESIGN_PACK_SLUG` gained `ep-copt`, and the fixture's pack slug now selects the pack a
  row is filed under — before, anything but `ep-crb-gm` fell through to `ep-crb`. A row from a pack
  this build does not know is **counted and left out**, never filed under another pack's name: a row
  under the wrong heading is worse than a missing row, because nothing about it looks wrong. The
  test that pinned the old behaviour ("ep-copt must never be filled (templated only)") now asserts 91
  rows, all `trait`, all under `ep-copt`, none Storyteller-only.

  Measured, not inferred: the fixture holds **840** rows (`738` `ep-crb`, `11` `ep-crb-gm`, `91`
  `ep-copt`, all `design_type: "trait"`) and *no* row has an unmapped design type — the old summary
  line's "91 skipped (ep-copt + unknown types)" was 91 ep-copt rows and nothing else. After seeding
  the dev database: `749` → **840** MeshNet rows, trait rows `114` → `205` with `204` unique names,
  and the served `ep-copt` pack went from **0** design groups to **91** trait designs while `ep-crb`'s
  247 are untouched. The single colliding name is `Memory Artifact`, so this import does not
  materially worsen the duplicate-traits finding (§4 A) — which was the reason to measure before
  importing rather than after.

  Verification, quoted: `spacemarches.test_meshnet_native spacemarches.test_ep2_data` — **Ran 36
  tests, OK**; the full suite, `manage.py test --parallel 4` — **Ran 1248 tests in 276.566s, OK
  (skipped=1)** (it also carries the Storyteller-role fix above, whose two new pins are in
  `test_ep2_data`); `manage.py seed_meshnet_data --dry-run` — "would 91 created, 749 updated";
  `manage.py check` — no issues. Live: anonymous `api/meshnet/packs/` reports `ep-copt` with 1 design
  group and 91 trait entries, and `compendium/?design_pack=ep-copt` lists its designs by name.
  `ensure_canonical_design_packs` deliberately does not clobber an existing pack, so the development
  row's stale description was refreshed by hand; the code is right for a fresh install.
- **``/dice source:`` -- the sheet's selector reaches Discord (slice 1's second surface,
  2026-12-07a).** Slice 1 built "a roll names its source" on the situation page, but the same
  question gets asked in a channel, so the selector went the other way as
  ``/dice 1d100 crit:ep source:Infosec``. **One resolution path, two surfaces:** the bot resolves
  the caller's own dossier (`resolve_discord_dossier`, the lookup that already existed), then their
  generated sheet (`get_primary_linked_character_for_dossier`), then
  ``sheet_stat_service.option_for`` -- the same function ``views._roll_from_form`` calls -- and
  hands the engine a ``dice_roller.RollSource(label, value)``. The label rides into the verdict
  (``vs Infosec (62)`` instead of ``vs 62``), because a number nobody can place is not a result
  a table can argue with; the *value* is resolved before ``roll_notation``, so the engine still
  owns nothing but the dice, and `_checked_plan` words its refusals in the word the reader used
  (``source` vs ``target`) -- one rule, two nouns.

  Every refusal is ephemeral and writes nothing: ``source`` together with ``target`` (refused
  before the lookup, in the service's own words), a number typed into ``source`` (pointing at
  ``target``), ``source`` without ``crit:ep``, no linked dossier (pointing at ``/link``),
  a dossier with no generated sheet, a name the sheet does not offer (answered with up to twelve
  names it does), and an empty sheet quoted through ``no_options_reason`` verbatim so the reader
  hears their own words. What it deliberately does not do is **write**: a source is a reading, not
  an action -- the same seed rolls the same dice with and without one, pinned by a test -- and a
  channel roll is still not a ``TestRecord``. That opens **Q3 of ``docs/discord-bot.md``**: by
  the time the sentence is posted, the command has already known the dossier, the sheet and the
  entry the number came from, and discarded all three.

  Verification, quoted: ``manage.py check`` -- "no issues (0 silenced)";
  ``makemigrations --check --dry-run`` -- "No changes detected";
  ``spacemarches.test_dice_roller spacemarches.test_discord_bot spacemarches.test_roll_ui`` --
  **Ran 131 tests, OK**; full suite ``manage.py test --parallel 4`` -- **Ran 1264 tests in
  258.380s, OK (skipped=1)** (1248 before: ``SourceTests`` 7, so ``test_dice_roller`` is now
  66, and ``DiceSourceTests`` 9, so ``test_discord_bot`` now runs 35). The command's surface is
  pinned by reading the real tree (``build_bot().tree.get_commands()` reports ``source``,
  optional, max length 120) rather than by asserting a dict literal. Written up in
  ``docs/sheet-and-roll-flow.md`` section 10 and ``docs/discord-bot.md`` (D2, the 2026-12-07
  "What landed", Q3).
- **A publication printed a whole life path as visible tags (2026-12-07b).** The public review page
  (`/spacemarches/character/<pk>/review/`; on production, Rain Kannon) showed the sheet's *lifepath
  documented history* as one escaped HTML blob -- ``<h2>History &amp;amp; Events</h2> <ul>...`` in
  the reader's words. The cause was one missing half of a pair:
  ``views.character_review_by_id`` built ``notes_html`` with ``render_markdown_safe(...)`` --
  *sanitized HTML* -- and ``character_review.html`` printed ``{{ notes_html }}``, so Django
  escaped the sanitized HTML a second time and the reader got tags and double entities (``&`` ->
  ``&amp;`` -> ``&amp;amp;``). Nothing was wrong with the data: ``GeneratedCharacter.notes``
  holds markdown, as its field help says and as both writers produce
  (``lifepath_service.py:1607``, ``lifepath_import.py:195``).

  Why 1,264 tests missed it. The panel prints its own ``<h2>History &amp; Events</h2>``, which
  satisfied ``assertContains(response, "History &amp; Events")`` whether the notes rendered or not
  -- the assertion was true for the wrong reason. The new pins assert the *rendered* form
  (``<li>Step 2: Factotum</li>``) and the absence of escaped markup (``&lt;h2&gt;``).

  The fix is one helper, ``markdown_utils.render_markdown_document_safe(text, *, without_title="")``,
  which sanitizes **and** marks safe in a single call, so no caller can hold half of the pair. It
  also drops the document's leading heading when it equals the section's: the walkthrough always
  opens with ``## History & Events`` -- a *document* title, which the panel prints as its own
  section heading -- so the fix would otherwise have made the page say it twice. Only a heading on
  the document's first line, and only when it repeats the title the panel printed, is dropped: a
  heading further down, or one of the author's own, stays, because a title nobody printed is a
  title nobody may lose. The stored document is untouched -- the export parser reads that heading
  back and the roster textarea shows it raw. Recorded as rule 32 in ``AGENTS.md`` (and 31 in
  ``docs/agent-prompt.md``), because the same pair can be split at any of the other render sites.

  Verification, quoted. ``manage.py check`` -- no issues (0 silenced);
  ``makemigrations --check --dry-run`` -- No changes detected;
  ``spacemarches.test_markdown_utils spacemarches.test_character_review`` -- **Ran 22 tests, OK**;
  full suite ``manage.py test --parallel 4`` -- **Ran 1276 tests in 309.971s, OK (skipped=1)**
  (1264 before: 9 helper tests, 3 page pins). Live, on the running dev server at
  ``127.0.0.1:8766``, a lifepath-shaped scratch sheet (``/spacemarches/character/19/review/``):
  before the restart the served body held one ``&lt;h2&gt;``; after it, zero, exactly one
  ``History &amp; Events`` heading, and ``<li><strong>Step 1</strong> | Starting Ego Flex ...</li>``
  as list content -- confirmed in the browser pane, whose accessibility tree reports a level-2
  heading followed by the step items rather than prose containing markup.

  **Checked before changing anything, and kept on the record:** an ``st_only``/``secret`` page never
  renders this panel at all (probe against all three protections: no summary, no notes, and not the
  "no history recorded yet" fallback either). The alternative reading -- that a locked page tells
  the reader their history is absent when it is only withheld -- would have been a second defect
  needing a behaviour decision, so it was measured rather than assumed away.
- **A bot that was online registered nothing, and the reason was two over-long descriptions
  (2026-12-07c).** Reported as "the dice commands aren't registered on my discord server".

  Measured first. ``ps -W`` showed **no** ``run_discord_bot`` process at all -- only the dev server --
  so nothing had registered anything since the last successful start. ``.env`` holds non-empty
  ``DISCORD_BOT_TOKEN`` and ``DISCORD_GUILD_ID`` (counted, never printed, so the values stay out of
  the session), and ``build_bot().tree.get_commands()`` still reported all six
  (``link``, ``dice``, ``dossier``, ``intake``, ``debrief``, ``lifepath``). Registration happens in
  ``on_ready`` (``run_discord_bot.py:2736``), not in ``build_bot``, so a stopped bot registers
  nothing -- and the server keeps whatever landed last.

  Then a walk over every payload ``to_dict()`` produces found two payloads that could never register:
  ``lifepath.choose``'s description at **128** characters and ``/dice``'s ``source`` at **104**,
  which ``discord.py`` had been silently clamping to 97 characters plus a mid-word ``…``.

  The mechanism, and its one honest limit. ``on_ready`` PUTs the whole tree in one bulk request, so a
  single description over Discord's 100-character cap is answered with a 400 for the whole batch:
  *everything* stays unregistered while the bot looks perfectly healthy, and the only trace is the
  exception ``discord.py`` logs from ``on_ready``. A subcommand travels as an **option** of its group,
  which is why a ``/lifepath choose`` string is read against the option cap; ``discord.utils._shorten``
  clamps the ``@app_commands.describe()`` path to 100 + ``…``, but a decorator's ``description=`` goes
  out raw. I did **not** exercise the live endpoint -- that needs the token, which does not enter an
  agent session -- so the 400 is inference from Discord's documented cap plus the fact that
  ``discord.py`` clamps to exactly 100 itself. Evidence, not observation; and the fix holds either
  way, because a payload over the cap is wrong whether or not the rest of the batch survives it.

  Fixed: ``choose`` 128 -> 98 and ``source`` 104 -> 69, both reworded by hand rather than left to a
  text wrapper, and both now well inside the cap. Pinned by ``RegistrationLimitsTests``
  (``spacemarches/test_discord_bot.py``): one test walks the payloads and fails *naming the path*.
  Probed against the bug -- reverting ``choose`` to its old wording fails with
  ``['lifepath.choose: description is 108 characters (limit 100)']`` -- and the file was restored
  byte-for-byte afterwards. Written up in ``docs/discord-bot.md`` ("How a command actually reaches a
  server", plus the 2026-12-07b landing).
  **The two mistakes, kept.** (1) The first limits probe printed *its own source* instead of a result:
  a Python snippet quoted inside a shell string lost its inner double quotes, so it echoed mangled
  lines -- write probes to a file. (2) The first fix kept the parenthetical and was still 108
  characters; that was only known because the probe measured the payload again *after* the edit.
  Measure what goes on the wire, not what you meant to write.

  Verification, quoted. ``manage.py check`` -- no issues (0 silenced);
  ``makemigrations --check --dry-run`` -- No changes detected;
  ``spacemarches.test_discord_bot spacemarches.test_dice_roller`` -- **Ran 102 tests, OK**;
  full suite ``manage.py test --parallel 4`` -- **Ran 1277 tests in 311.660s, OK (skipped=1)**
  (1276 before). The remaining action is the user's: start ``start_discord.cmd`` (it reads ``.env``
  and, with ``DISCORD_GUILD_ID`` set, passes ``--guild-id`` for an instant guild sync) and watch the
  console -- a rejected sync prints there and nowhere else.

- **The Mesh App: a public hub, a board that is shared, and a deploy that may load content (2026-12-08).**
  Three slices, three commits, all pushed to `production-readiness` **and** `main`.

  `6d31ca9` -- **public wiring.** The Mesh App tab and portal card, the hub at
  `/spacemarches/meshapp/` (catalogue by tier, challenges anyone may add, boards built from a
  hand-picked selection, recent boards listed back so a code is no longer the only way in), and
  the tier rename to the EP Zone Stalkers sector surveillance colours **Green -> Orange -> Red ->
  White** from one source (`hex_layout.TIER_NAMES`/`TIER_COLORS`). XP became **REZ**
  (`HexChallengeItem.xp_value` -> `rez_value`, `PlayerCategoryProgress.xp_points` ->
  `rez_points`, migration `0026`) -- an item's tier *is* its REZ value. Access moved out of the
  views into `services/hex_access.py`: public read/build/pick, signed-in claim, Storyteller-only
  tile toggle.

  `51590b8` -- **the shared board.** `bingo_standard` and `goals_map` stop having an owner: a tile
  is `state="open"` and each member marks it for themselves through `HexTileClaim` (unique per
  tile + participant), while `HexBingo` records the line, tier and full board each person has
  finished (migration `0027`; both tables append-only). Knockout (`bingo_knockout`,
  `simulspace_net`) is untouched -- one owner, strike to burn -- and `HexSession.is_shared_board`
  is the only reader of that classification, so the two modes cannot drift apart. Retract-then-
  re-mark cannot farm REZ (`first_only=True`), an achieved bingo is never retracted, and a
  Discord-backed mark is adopted into an account exactly once, at
  `dossier_service.complete_discord_link` (through `services/hex_service.attach_discord_identity`).

  `4099122` -- **the deploy may load content.** All five seed commands take `--create-only`
  (`get_or_create` instead of `update_or_create`, so it fills gaps and never modifies an existing
  row), which is what put them in `docs/ec2-deployment-guide.md` §3 step 4; the destructive forms
  stayed in §3.1 as a deliberate publish. Two flag pairs that ask for opposite things are refused
  rather than silently resolved: `--create-only` with `--overwrite-custom`, and with `--prune`.
  The additive form never *resurrects* a row either -- a deactivated condition or an
  `is_active=False` item stays as it is. A deploy fills gaps; it does not correct a deliberate
  edit.

  **The correction, kept.** I first wrote all five *plain* seeds into the deploy sequence. That
  was wrong: the script is run often to bring the server up to date, and every seed
  `update_or_create`s the fields it owns, so a routine deploy would have rewritten anything
  edited in the admin. The guide was corrected the same day (D6 in `docs/mesh-app.md`) and the
  code a day later -- documenting a hazard is not the fix when a flag can remove it.

  Verification, quoted (SQLite, conda env): `manage.py check` -- no issues (0 silenced);
  `makemigrations --check --dry-run` -- **No changes detected**; the five touched modules
  (`test_hex_bingo`, `test_ep2_data`, `test_meshnet_native`, `test_sheet_condition`,
  `test_lifepath`) -- **Ran 165 tests, OK**; full suite `manage.py test --parallel 4` -- **Ran
  1363 tests in 360.770s, OK (skipped=1)** (1353 before). Browser check on 2026-12-08 (server on
  `127.0.0.1:8000`, scratch user): a Standard board marked a field -- count badge `1`, the
  `CLEARED BY` roster, `+2 REZ`, and an achieved **Full tier** bingo still there after Unmark.

  Full brief and decisions D1-D10: `docs/mesh-app.md`. The dated record with file paths, the
  decision to give all five seeds the flag, and the two open questions (anonymous marking = **Q1**,
  Incremental mode = **Q3**): `docs/hex-bingo-handoff.md` §8-§10. Tests:
  `spacemarches/test_hex_bingo.py` = **76**.

- **The Mesh App: editing a board after it exists, and labels that fit (2026-12-09):** Two things
  reported wrong with the Mesh App, both now built -- a board could not be edited once it was
  created (no rename, no status change, no delete, no per-hex edit, no way to change the grid), and
  the text overflowed its cell. Editing is D11-D12: a **Storyteller and named co-Storytellers**
  (`HexSteward`, migration `0028`) whose one predicate is `hex_access.is_storyteller`, with
  `is_owner` asked separately for the steward list so stewardship cannot promote itself; a new
  `services/hex_edit_service.py` holds every board edit behind that predicate, so an endpoint that
  forgets to ask cannot be walked through. **Deleting is archiving**, and it is an `archived_at`
  timestamp rather than a status value -- archiving must not erase what the board was, so a
  completed board archived for tidiness comes back completed; `hex_engine.move_refusal()` stays the
  single answer to "may anything move on this board" (archived or complete), and the hub stops
  listing it while the URL still renders everything on it. The grid grew `hex_engine.resize_grid()`,
  which adds or drops whole rings under a lock, **re-tiers every surviving ring** (a ring's tier is
  normalised by the board's current radius, so growth without that would leave a board reading as
  two builds), refuses a ring carrying anyone's mark, and fills new tiles with the same
  `_pick_challenge` creation uses. The label half is D13: `hex_layout.py` now holds the whole
  fitting contract (wrap to at most 3 lines, font 0.26x size down to a 7px floor, each line
  budgeted from the chord at its own height, ellipsis only at the floor), which the SVG, the PNG
  and the template's JS all read from -- `trunc_text` is gone -- and the coordinate moved up under
  the tier so the middle band belongs to the label. Verification, quoted (SQLite, conda env):
  `manage.py check` -- no issues (0 silenced); `makemigrations --check --dry-run` -- **No changes
  detected**; neighbourhood run `test_hex_layout test_hex_edit test_hex_bingo` -- **Ran 133 tests,
  OK** (20 + 37 + 76); full suite `manage.py test --parallel 4` -- **Ran 1419 tests in 407s, OK
  (skipped=1)** (1363 before). Browser check the same day on `127.0.0.1:8765` with a real login: a
  reader built a board through the public builder, renamed it, grew R1 -> R2 (7 -> 19 nodes, zero
  console errors), gave a node its own title and watched the cell redraw as three fitted lines,
  then archived it (confirm -> banner, manage panel gone) and restored it.

  Full brief, decisions D11-D13 and the as-built record -- including what was deliberately *not*
  built (`reshuffle`, `clearance_required` editing) and the two open questions: `docs/mesh-app.md`
  §10-§12. Dated record with file paths: `docs/hex-bingo-handoff.md` §11. Tests:
  `spacemarches/test_hex_edit.py` = **37**, `spacemarches/test_hex_layout.py` = **20**,
  `spacemarches/test_hex_bingo.py` = **76** (unchanged).

- **The Mesh App: a cell that is named, a tier that is placed, and a taller cap (2026-12-10, `8bbd60d`):**
  Three things reported with a board once it got big, all now built. (1) **The name.** Every cell
  showed its axial pair -- `(1,-1)` -- which is a machine value on a reader's page and the same
  answer as "which cell is that?" never is. A cell is now named `<Tier>-<Letter>` (`White-C`), the
  letter derived at read time in `services/hex_layout.py` from the whole board (bijective base-26
  from the band's innermost-ring north-east corner, clockwise on screen, outward ring by ring), so
  nothing is stored, a resize re-letters, and no claim, roll or `HexBingo` references one. The
  server SVG, the Pillow PNG and the template's JS all draw it; the coordinate survived only where
  it is an address (`data-cell`, the JSON payload the endpoints take) -- and `HexTile.label`'s
  fallback, the drawer eyebrow, the mark/unmark/knockout log lines and the bot's move message were
  emitting it too. (2) **The placement.** A scarce tier used to be sprayed by a weighted dice roll,
  which put White items on whichever cells the shuffle liked; `hex_engine.placement_order` now
  places a band's own positions **corners first -- outermost ring, clockwise from north-east -- then
  the largest remaining gap, recursively**, and a band that runs out hands its leftover positions
  **one** tier down (White -> Red -> Orange -> Green) rather than leaving an unlabelled hole or, as
  a cascade would, painting the farthest corner of a board Green. No catalogue item is ever placed
  twice (Q7 closed). (3) **The cap.** `MAX_GRID_RADIUS` 3 -> 5, so a board may be built and drawn at
  91 tiles; the builder's radius options come from the engine's constant now, not a template
  `"123"`. A resize re-deals the bands by the same one rule the board was built with, **keeping
  what still fits** (verified: growing R4 -> R5 moved 4 challenges and left the inner band's four
  items on the same four cells) and holding every marked, claimed, burned or hand-titled tile with
  its challenge *and* its tier. The tile with nothing on it is named **`Unassigned`** -- fillable by
  hand today, the subject of the charting brief (Q13-Q17) that keeps it from being a dead end.

  The instructive bug: the first implementation ordered a band's own positions and the annex that
  stepped down into it in one call, and `placement_order` corner-picks the outermost ring of
  whatever set it is given, so on a five-ring board the four Green items landed on ring 2 with the
  Green band's own seven cells blank. Every unit test passed, because each corners-first pin had
  fewer items than positions and the two sets could never compete; the browser check read the built
  board's JSON and showed it (`Green MISSING: 7`, items on `Green-H`…`Green-K`). Fixed, pinned by
  `test_a_bands_own_positions_are_filled_before_the_ones_that_stepped_down`, re-verified in the
  browser.

  Verification (SQLite, conda env, 2026-12-10): `manage.py check` clean;
  `makemigrations --check --dry-run` -- **No changes detected** (no migration -- every part of the
  naming is derived); hex modules -- **Ran 167 tests, OK**; full suite
  `manage.py test --parallel 4` -- **Ran 1454 tests in 352s, OK (skipped=1)** (1419 before). Browser check
  on a local dev server with a real login (server stopped, probe boards deleted): 91 tiles / 91
  unique selectors, no cell drawing a coordinate, every selector inside its chord at font 7, the
  drawer reading `Green-A` / "Unassigned", and add/remove rings reporting what they re-dealt.

  Brief, decisions D14-D18, the closed questions Q7-Q12 and the as-built record:
  `docs/mesh-app.md` §13 (§13.8 as built), which also opens **Q18** (should re-tiering a tile bring
  a challenge with it?) and **Q19** (what to do when the catalogue cannot fill a board). Dated
  record with file paths: `docs/hex-bingo-handoff.md` §12. Tests: `test_hex_layout.py` = **32**,
  `test_hex_bingo.py` = **93**, `test_hex_edit.py` = **42**.

- **A line of text that fills its cell, and one door for signing in (2026-12-10):** Two reports from
  the browser, built in one change set because both were small and both were about a reader being
  let in. **(1) Labels (D19/D20, `docs/mesh-app.md` §15.7):** `hex_layout.py` drops `LABEL_INSET`
  and `LABEL_TOP_OFFSET` for `LABEL_SIDE_PAD = 2.0` (a band's chord less 2px a side), a computed
  `label_top_offset(size)` that starts the first line `LABEL_TOP_GAP = 2.0`px under the selector's
  own descent, and `LABEL_LINE_RATIO = 1.00`; when the floor font still cannot hold the text, the
  **last-resort path now uses every line the hexagon has room for** and ellipsises only the last,
  instead of cutting to one line (`label_char_budget` returns **0** for a band outside the cell, so
  "how many lines fit" is arithmetic rather than a guess). Mirrored by `hex_svg.py`,
  `hex_renderer.py`'s `_fit_label`, and the template's JS. At R5 the report's own example
  ("Trace & Counter-Hack an Intruder") went from `Trace & Co…` on one line to three lines. **(2) The
  sign-in surface (`docs/auth-surface.md`, A1-A6):** `/accounts/register/` now redirects to
  allauth's `/accounts/signup/` (name and URL kept, so every `reverse('register')` resolves), a new
  account lands on `/accounts/status/` (`ACCOUNT_SIGNUP_REDIRECT_URL`), every Register link in the
  chrome points at the one signup page, the Discord door is a blurple button **above the form** on
  both auth pages drawn from one include (`templates/account/_discord_door.html`, mark inline as SVG
  — no binary asset), the two retired templates are deleted with their copy kept in §5 of that doc,
  and the hex canvas's dead `<button disabled>Sign in to mark` is now a **link** the view builds
  (`sign_in_url` in `hex_canvas`) carrying `next=<board>`. `spacemarches-theme.css` gained `a.sm-btn`
  beside `button.sm-btn`, because the shared button rule named only `button` and a link styled as a
  button was otherwise unstyled. **Decisions worth remembering:** *Register links carry no `next`* —
  `next` would override `ACCOUNT_SIGNUP_REDIRECT_URL` and quietly break A3's promise, so `next` is a
  sign-in concern only (amendment recorded in `docs/auth-surface.md` §7); and the losses that came
  with A1 (`?source=` attribution, the view-level rate limit, the two visibility defaults) are
  written down as losses, with `docs/registration-validation.md` carrying a retired-page banner that
  says which of its claims are still true. **Mistakes made here, kept because they are instructive:**
  the first D19 implementation wrapped into three lines unconditionally, which would draw a label
  *below* a small cell onto its neighbours — the budget's new "0 means no room" contract is what
  caught it; three tests (`test_auth_theme`, `test_deadletter_palette` twice) still named
  `register` as a *page* after the redirect landed, which is the same lesson as the docs sweep but
  for tests; a two-line `{# ... #}` comment was added to the Spacemarches header and would have
  printed to the reader (`test_templates` enforces this) — caught before commit; and
  `test --parallel 4` reported only `TypeError: cannot pickle 'traceback' object`, which the house
  rules already warn about, so the run was bisected serially until the three real failures were in
  hand. **Verification (SQLite, conda env, 2026-12-10):** `manage.py check` clean;
  `makemigrations --check --dry-run` — **No changes detected**; full suite
  `manage.py test --parallel 4` — **Ran 1466 tests in 296.462s, OK (skipped=1)** (neighbourhood
  runs quoted in `docs/auth-surface.md` §7: 39 + 31 + 44 + 171 tests, all OK). **Browser check:**
  run against a **second dev server on `localhost:8012`** so the check was anonymous without signing
  the user out of their own `127.0.0.1:8011` session — the door sits above the form on both pages
  (`rgb(88, 101, 242)`, `display:flex`, `svg[viewBox="0 0 127.14 96.36"]` with `fill-rule=evenodd`),
  the door and the form's hidden `next` both carry the board the reader came from, the anonymous
  drawer offers no buttons at all and one link (`/accounts/login/?next=%2Fspacemarches%2Fhex%2F…`),
  the JS-drawn R5 board shows the three-line labels with the ellipsis only on the third line, and the
  label block sits 3.74px below the selector baseline against the formula's `1.75 + 2.0`. Scratch
  board **`XY8KOG`** (R5, three hand-set labels) was left standing as the visible demo of both
  halves; `IH2KRI` was not touched. Server on `127.0.0.1:8011` left running.

- **EP2 content import — a CSV a human can edit, refused whole when one row is wrong
  (2026-12-09, `8b20b3a`):** content can now arrive as a **spreadsheet file**, through **two doors
  onto one service**: `manage.py import_ep2_csv --file … --pack … --user …` (`--dry-run`,
  `--create-only`; a refusal exits non-zero and prints `row N, column X: message`) and the
  **Storyteller upload** on a pack page (`action="import_pack_csv"`, 2 MB, strict UTF-8), both
  calling `spacemarches/services/ep2_csv_service.import_csv`. **The contract:** the whole file is
  validated before anything is written — a bad/missing/duplicated header, an **unknown column**, a
  bad `category`, an unknown **ware code**, a `complexity` outside the fixture's own vocabulary
  (`minor | moderate | major | rare`), a non-integer `gear_points`, a duplicate or over-long `key`, a
  key **another pack owns**, a formula-leading cell (`=`, `+`, `@`), a stray comma, an empty file or
  **> 500 rows** — and any one of them refuses the file with a per-row `Row | Column | Value |
  Problem` report and **zero** rows written; the apply loop then runs **inside one transaction**, so
  a failure late in the file cannot leave half of it behind. The report's **row is the line in the
  file** (`DictReader.line_num`), a fact the browser check turned into a bug fix (below). **The write
  path was split, not duplicated:** `design_pack_service` is now `validated_entry_data` (pure
  validation — the one place a legal entry is defined, now also refusing an `entry_id` over 64
  characters instead of silently truncating it) + `persist_custom_entry` (the single write, whose
  caller owns permission and validation) + the **unchanged** `create_or_update_custom_entry`, so the
  pack form and the JSON lane behave exactly as before (their tests pass untouched). **The columns
  are the book's table** (`Ware Type | Comp/GP | Description`, EP2e ch. 16) **stored under keys the
  pack payloads already use**, which is what makes a CSV row and a fixture row the same kind of row:
  `ware_type` (the book's letters, several allowed — `B`ioware, `C`yberware, `H`ardware,
  `M`eshware, `N`anoware) → `system.wareCodes` plus the primary domain as the pack's own word in
  `system.wareType`; `complexity` → `system.complexity`; `gear_points` →
  `system.acquisition = {"cost": n, "resource": …}` with the resource following the row's category
  (`morphPoints` on a morph row, `gearPoints` otherwise — 41 vs 46 in the fixture); and
  `system.category = format_pack_label(pack)` so the **existing** "Ware" highlight on the compendium
  detail shows the group. Ware stays `category="gear"` because the fixture rows already do: the
  distinction is read at **read time** from `system`, so no migration, no new category and no second
  answer to "what is a ware row" (**C5**). The template ships at
  `spacemarches/fixtures/ep2_import_template.csv` (header + two ware rows with a quoted comma + a
  morph row) and is served by `GET /spacemarches/packs/ep2-import-template.csv`, declared **before**
  `packs/<slug:slug>/` so the slug route cannot swallow it. **This is the tool Chunk 4 has been
  missing** — the `ep2e-virtual` Character Options import into `ep-copt` is now a CSV away, and the
  197 ware rows that sit in `gear` can be re-expressed as ware with their domains. *(Corrected
  2026-12-09b: that sentence was wrong twice — Chunk 4's `ep-copt` import had already landed on
  2026-12-06 through `seed_meshnet_data`, and the CSV lane would refuse `ep-copt` anyway because
  `can_edit_design_pack` refuses official packs even for staff. It is left standing with the
  correction beside it rather than deleted, because a plausible claim nobody checked is itself the
  finding — see §8.7 and mistake 9 of `docs/ep2-content-import.md`. The **197 ware rows** number
  resolves: §3 of that document.)* **Brief,
  decisions C1–C9, open Q1–Q5, the as-built record, the browser evidence and the eight mistakes:
  `docs/ep2-content-import.md`** (new, indexed in `docs/README.md`; its register is its own —
  the mesh app's D/Q numbers are separate). **Verification (SQLite, conda env):** `check` clean;
  `makemigrations --check --dry-run` — **No changes detected**; `spacemarches.test_ep2_csv_import`
  — **37 tests OK**; neighbourhood (`test_ep2_data` + `test_meshnet_native` + `test_templates` +
  the new module) — **Ran 81 tests in 84.709s, OK**; full suite `manage.py test --parallel 4` —
  **Ran 1536 tests in 296.907s, OK (skipped=1)**. **Browser check** (a page changed, so it was
  mandatory) against a restarted **`127.0.0.1:8012`** as the new owner `csvdemo`: the card is on the
  page (`accept=".csv,text/csv"`, `required`, the import action, the template link), uploading the
  shipped template through the form answers `Imported into 'CSV Demo Pack' (3 created, 0 updated)`
  and the page reads **3 entries**, the compendium detail for `csv-demo:access-jacks` renders
  `COMPLEXITY Minor` + `WARE Physical Augmentations` from the stored `system`, and a deliberately
  broken two-row file renders `5 problems found (row 3); nothing was imported.` with a five-row table
  and the entry count still **3**. **That check caught a bug the unit tests missed:** column-level
  errors were numbered by the row's *index in the filtered list* while row-level ones used the file
  line, so a bad row's four column errors pointed at row 2 while its name error pointed at row 3 —
  nothing asserted a *column* error's row number. Fixed in one line, pinned by
  `test_column_error_carries_the_file_line_not_the_row_index` (which puts a blank line between the
  rows so the two numbering schemes cannot agree by accident), and the report re-checked in the
  browser. The other mistakes are on the record in §9 of the new document: `is_update` derived from
  "an id was asked for" rather than "a row exists" (nine tests died on a first import),
  a `NameError` a `check` run cannot see, a `str.strip(chars)` misuse that could never have worked, a
  morph row writing `gearPoints`, and test-side slips (a wrong row expectation, a parity test that
  forgot `force_login`, `response.wsgi_request.messages`). **Carry-over:** scratch rows left standing
  in the shared dev DB for the user to try — user **`csvdemo`** (password set locally) and pack
  **`/spacemarches/packs/csv-demo/`** with the three template entries; the user's own server on
  `127.0.0.1:8011` runs `--noreload` and **needs a restart** to show any of this, while the check ran
  on **8012**. **One label caveat, recorded rather than propagated:** the sibling checkpoint labels
  for this same day read `2026-12-10` while git and the machine clock say **2026-12-09** — that
  discrepancy is **Q4** of `docs/ep2-content-import.md`, not an error introduced here.

- **The authority stops sending the next agent to work that is already done, and a dry run stops
  promising what the apply refuses (2026-12-09b):** this pass began as "write an updated handoff,
  the conversation is full" and turned into reading the handoff's own **Next Action** cells back
  against the code, which is the cheapest test of a handoff there is. Four claims were false, each
  checkable in a minute and each able to cost an hour of a fresh session: **(1)** the MeshNet row
  said to "execute Chunk 4 (`ep2e-virtual` `ep-copt` import + binary cleanup)" while the import had
  landed on **2026-12-06** — `CANONICAL_DESIGN_PACK_SLUG` carries `ep-copt`, the seeder's own
  docstring says "imported as of 2026-12-06", and
  `test_meshnet_native.test_seed_creates_rows_and_files_ep_copt_under_its_pack` asserts the **91**
  rows, all `trait`, under their own pack, none Storyteller-only (the record is §9 of
  `docs/sheet-and-roll-flow.md`); only the row's *binary-asset* half was still open. **(2)** That
  same row's CSV note — **added by the previous pass, `51d6c79`, and wrong when written** — offered
  `import_ep2_csv --pack ep-copt --user <staff>` as the tool for Chunk 4: `can_edit_design_pack`
  refuses an `is_official` pack outright (`design_pack_service.py:182`), staff included, so that
  command is a refusal, and the CSV lane serves a pack you own instead. **(3)** The sheet-lifecycle
  row's "the **six** decisions in `scenario-instrument.md`" — §7 holds **eight** items now (two were
  added by the 2026-12-03b work) and its item 3 is answered in code. **(4)** The Mesh App row still
  read "SHIPPED (2026-12-08)" with an action naming only Q1/Q3/admin, as though nothing had landed
  since, when in fact S1's difficulty layer (`f91f9e9`, migration `0029`), the Q20–Q26 register
  (`b947456`), the roadmap (`af6d6f7`), D23's label ceiling (`ca00832`) and D22a's empty-tile band
  (`466f2b2`) all had. Rows 18–21 and 23–24 were read and are still true; row 19's extra pipes are
  **correctly escaped** (7 pipes less 2 escaped = the table's 5), so the matrix is well-formed. All
  four corrections are in the matrix, with the wrong sentence kept visible beside its correction
  rather than deleted.
  **Then the audit paid for itself.** Asking whether claim (2) could be true turned up a real defect
  in the previous pass's own code: the CSV command's report path called `parse_csv` +
  `validate_rows` and **never asked who was asking**, so `--dry-run` reported a clean import for a
  pack the apply path refuses. Same command, same arguments, before and after the fix:
  `manage.py import_ep2_csv --file …/ep2_import_template.csv --pack ep-copt --user Wizard-Admin
  --dry-run` printed `OK: 3 rows would import into 'ep-copt' (3 new, 0 updated). Nothing was
  written (--dry-run).` **before**, and `CommandError: You do not have permission to edit this
  design pack.` (**exit 1**) after. No test asserted what a dry run answers about *permission* — the
  suite was green throughout. **The fix is one gate, not a second check:**
  `design_pack_service.ensure_can_edit_design_pack` now owns the access question and its words
  (`EDIT_PACK_REFUSAL`), asked by `import_csv` at the door and again inside the transaction, by
  `create_or_update_custom_entry` (which had the same message inlined) and by the command before
  its report path; `ep2_csv_service` imports that gate rather than keeping its own copy of either.
  The pin is `test_dry_run_refuses_a_pack_the_caller_may_not_write`, which asserts the report path
  and the apply path refuse in **identical words** — two refusals that merely both exist would pass
  a weaker test while the two surfaces drifted. The web door never had the gap: it catches
  `PermissionError` and re-renders the report (views.py:2685), which is where the precedent for one
  shared answer came from. Also checked and **not** a pattern: `import_ep2_csv` is the only command
  taking `--user`; the four seeders take none and so have no such question to ask.
  **Verification (SQLite, conda env, 2026-12-09b):** `manage.py check` — 0 issues;
  `makemigrations --check --dry-run` — **No changes detected** (no model change);
  `spacemarches.test_ep2_csv_import` — **Ran 38 tests in 42.717s, OK** (37 before the new pin);
  neighbourhood (`test_ep2_csv_import` + `test_ep2_data` + `test_api_caching` +
  `test_meshnet_native` + `test_protection`) — **Ran 114 tests in 128.507s, OK**; the four modules
  that pin what the matrix rows claim (`test_meshnet_native` + `test_hex_bingo` + `test_hex_layout`
  + `test_hex_edit`) — **Ran 216 tests in 86.771s, OK**; full suite `manage.py test --parallel 4` —
  **Ran 1537 tests in 362.484s, OK (skipped=1)** (1536 before the new pin). **No browser check was
  needed and none was run:** this pass changed a management command, a service and documents — no
  template, no asset, no client code — and the one page it touches (the pack page's CSV card) is
  unchanged, its permission question already being answered by `can_edit` before the card renders.
  **Both mistakes are on the record** as 9 and 10 of `docs/ep2-content-import.md` §9, and the
  dry-run fix as its §8.7; the false claim inside *this* document's own checkpoint is annotated in
  place. **What is actually next:** the **binary-asset decision** is the last piece of Chunk 4 and
  it is the user's to make (finding 1 of §2: two files `822b5b6` committed — a 986 KB Patreon PDF
  and a 526 KB `.docx` questionnaire — unreferenced by any template, view or bundle, sitting in the
  served static tree); behind it the mesh app's **S2** charting loop (gated on Q13/Q14/Q15/Q16/Q20)
  and the play layer's `scenario-instrument.md` §7.

- **The two committed binaries, decided (2026-12-09c):** the last piece of Chunk 4 was a question
  rather than a task, so it was asked rather than guessed. `822b5b6` had brought two binary files
  into the repository with no stated licensing decision — a **986,108-byte Patreon PDF** and a
  **526,245-byte `.docx`** questionnaire, both unreferenced by any template, view or bundle, both
  inside the **served** static tree, which was verified rather than assumed: `GET` on a running dev
  server answered `200` with the whole 986,108 bytes (and production serves `STATIC_ROOT` the same
  way, so "it is only in the repository" was never the risk — "it is a public download" was).
  **The user decided:** the PDF **stays served**, and the user is stating its licence — so
  `spacemarches/fixtures/ATTRIBUTION.md` carries a paragraph that says exactly that and announces
  itself as the placeholder for the wording, rather than inventing a term for someone else's
  content; the questionnaire is **kept in git but no longer served**, moved to
  `spacemarches/fixtures/eclipse-phase-character-questionnaire-case.docx` (git records the rename,
  so the original filename is not lost). Keeping it was right for a reason that was checked: its
  credited source is *already* linked in the interface (`about.html`, `ep_census_schema.json`,
  `ep_questionnaire_schema.json` — "Original By ShadowDragon8685"), so the tracked copy is a record,
  not a deliverable. The move was safe for a reason that was also checked:
  `views._resolve_meshnet_bundle` globs `index-*.js` / `index-*.css` in that directory and nothing
  else reads it. **Verification:** `manage.py check` — 0 issues; `makemigrations --check --dry-run`
  — **No changes detected**; `manage.py test spacemarches.test_hub_surface spacemarches.test_about
  spacemarches.test_templates` — **Ran 42 tests in 16.267s, OK** (the modules that touch the
  static-embed readers, the page that links the questionnaire's source, and the template lint).
  *That count was written as 68 first and the run said 42: an inferred number is the same defect as
  a stale matrix row, caught this time by the command it describes.* No browser check
  was required: no template, no code and no served file changed — a file *left* the served tree,
  which is the direction that cannot break a mount; §2 finding 1 is closed.

- **The content model brief: composed things, baselines, and the pass-on-pass record
  (2026-12-09c, `docs/ep2-content-model.md` — planning only):** asked to plan for "continual
  recursive storage" of Eclipse Phase content (morphs that have ware and traits, robots with several
  categories, characters with pass on pass, forks saved). Written as a brief, and the brief is mostly
  an inventory of what the corpus actually holds, because that decided the shape:
  **(1) the recursion is real but thin and it resolves.** A morph row may carry `traits`/`ware` as
  `{design: {uid}, levelIndex, isDisabled}` maps — **5 of 47 morph rows do, and they are exactly the
  CRB infomorphs** (ALI, Agent, Digimorph, Ikon, Operator, i.e. the page the request linked). The
  uids are `<type>:<pack>:<key>` where ours are `<pack>:<type>:<key>`, and probed, **9 distinct uids,
  9 resolved, 0 missing** — so the reference layer is a fixed map (translate at a boundary), not a
  new vocabulary, and the first slice needs no migration. **(2) Robots are stored twice with nothing
  joining the halves:** 21 `character/robots` statblocks (`egoType="ALI"`) and 38
  `gear/robot-vehicle-shells` named "<name> Shell", with **20 of 21** matching exactly and the 21st
  (`Docbot` / `Docbot Shell (WIP, Missing Hive)`) proving the join is a convention rather than a
  record; 18 of the 38 are vehicle shells. **(3) One row shape serves four things:** `character` rows
  in `premade-characters`, `creatures`, `robots` and `vehicles` carry the same 29 keys with
  `egoType` as the only discriminator. **(4) The pass-on-pass slots exist and are empty:** `forkType`
  is `""` in all 69 character rows, and a fork is today a **rail node**
  (`DossierTimelineEvent.KIND_FORK` + `diverges_from`), which `docs/sheet-lifecycle-model.md` §231
  already calls deliberate. So the brief records what the corpus **cannot** give us (a morph's ware
  outside those 5 rows; a robot's ware line, which is rules prose; forks, which have no data at all)
  as decisions rather than faking them, and registers **CM1–CM8** with options and who decides:
  CM1 the reference form (recommendation: store verbatim, project edges at read time — C4/C5 hold),
  CM2 where a shared baseline lives (a rule read at read time, never copied into fifty rows), CM3 a
  bot's two halves, CM4 the traversal bounds (steps not rows, cycle-detected, and the page says it
  stopped), CM5 what a sealed part shows, **CM6 what a fork *is*** (recommendation: extend
  `KIND_FORK` with a link to the document and revision it forked from rather than inventing a second
  noun — the user decides), CM7 what "saved" means for a fork (a new document; the parent is never
  rewritten; both clocks shown), CM8 whether the CSV lane learns parts (a second edges file, keeping
  C7's no-multi-value-cells). **Non-goals** are stated too (no upstream re-import, no bundle work, no
  new category, no migration in the first slice). **The recommended first slice is "an infomorph's
  ware is a link"** — one resolver, one bounded panel on the compendium detail for the 5 rows that
  have a composition, a stated stub for an unknown uid, and tests that name the key; it is unblocked
  by every decision except CM1, whose recommendation needs nothing new. **This pass changed `docs/`
  only** (the brief, its `docs/README.md` index row, and this row and checkpoint) — no code, so no
  test run and no browser check were required; the probes quoted above were run against the shared
  dev DB and are reproducible from the commands in the brief's §1.

- **The content model, corrected by the user: a type and its instance (2026-12-09d):** the brief
  above was written calling a bot's shell and its ego row "the two halves of a bot", and the user
  corrected the shape: *a robot (shell) is a different thing from an instanced character (the
  ego/ALI in it)*. The corpus agrees, measured on its own fields with no overlap: **99 rows are
  types** (uninstanced — `acquisition` + `size`, never an `egoType`) and **69 are instances** (an ego
  in a type — `egoType` + `points` + `skills` + `purchaseLog` + `characterDetails` + `homeDevice`,
  never an `acquisition`). The same bot either way: `Aerostat` (instance: `egoType="ALI"`, `points`,
  `spentPools`, `combatState`) against `Aerostat Shell` (type: `acquisition`, `shellType="bot"`,
  `size="large"`, `subtype="recon"`, `physicalHealth.baseDurability=20`, `firewallRating=30`). Three
  things fell out of the correction and are now in the brief: **(1)** the instance does not name its
  type *even as an empty slot* — probed, the `Aerostat` row holds **0 uid-shaped strings** and
  `homeDevice` is `{"actorId": "", "itemId": ""}` — so the only join is the name convention (20 of
  21 robots match exactly; `Docbot`'s shell is `Docbot Shell (WIP, Missing Hive)`). **(2)** The 38
  `ALI` instances are **exactly the 21 robots plus the 17 vehicles**, so a bot and a vehicle are the
  same shape on the instance side and differ only in the shell's `subtype` (11 values: recon,
  groundcraft, aircraft, combat, utility, medical, exploration, hybrid, …), which is what "robots
  have several categories" means in the data. **(3) Two decisions landed:** **CM3** — a typed link
  from the instance to the type (the "fold them into one row" option is dead, because it would merge
  a thing you buy with an ego that has a purchase log); and **CM6** — a fork extends the rail node
  (`KIND_FORK`) with the document and revision it forked from, rather than becoming a second noun.
  A new **CM9** asks whether an instance is a `character` or its own concept (recommendation: one
  shape, classified at read time by `egoType`, as C5 already does). **Slice 2 is now "an instance
  says what it is built on"**, and it is unblocked. The wrong framing is kept in the brief with the
  correction beside it, because it is the mistake the next reader will make too. Docs only; no test
  run and no browser check were required, the probes being against the shared dev DB.

- **The principle behind the content model: the store holds the things, because a thing exists many
  times in different forms (2026-12-09e):** the user stated the *why* in one sentence — *"this is why
  we want our database to hold the items and things, because they can exist multiple times in
  different forms (IE: The core robot model — is different than an instanced robot + character
  sheet/ego)"* — and the corpus shows the principle is broken in three measured ways, so it is now
  §0 of `docs/ep2-content-model.md` and every decision is read against it: **(1)** the same thing is
  several rows — **262** `(category, name)` pairs exist in more than one source, `gear / AR Illusion`
  is two rows, `gear / Psychosurgery` is **four**, `character / Njál` is an instance twice over;
  **(2)** `entry_id`, the field the store relies on for identity, speaks **three dialects** in one
  unique column — a bare Foundry key on `bubz-ep2e` rows, `<pack>:<type>:<key>` on `meshnet` rows,
  `<pack>:<key>` on pack-lane rows; **(3)** an instance holds nothing to point at — a
  `GeneratedCharacter` has no morph/design/shell reference at all and its `raw_data` is a dict
  holding `concept` and little else, so "which core model is this an instance of" is not a question
  the rows answer. **CM9 is decided by it** (the thing and the instance are different records — that
  is why one row per occurrence cannot work), and **CM10 is opened** for the identity call the
  principle implies: one identity per thing across the lanes, recommendation *a canonical key for
  everything written from now on plus a `same_as` edge for the 262 pairs that already exist*, because
  a name collision is evidence of sameness and not proof, and a merge that turns out wrong cannot be
  undone; rejecting the alternative of deduping at read time by `(category, name)`, which makes "how
  many of this thing exist" unanswerable and puts a name in charge of identity. The slice order
  changed accordingly: **3 is now the thing's identity** (CM9/CM10 — the slice the principle is
  about), forks move to 4 and authoring to 5. Docs only; no test run and no browser check were
  required, the probes being against the shared dev DB.

- **The corpus's three layers, found by asking where the aerostat's stats are (2026-12-09f):** the
  user's challenge — *"The fact that things can be represented in multiple ways, doesn't mean
  everything is represented as a morph, or as shell. Did you find actual stat details for aerostats?"*
  — broke two of this brief's own claims and produced the finding the whole model rests on. What the
  probes established, in order: **(1)** the shell is a real statted thing — `Aerostat Shell` carries
  DUR 20, armour energy 6 / kinetic 4 ("Light Frame"), `meshHealth` 20, firewall 30, movement 8/32,
  size large, passengers 1, *EP2 p. 349*, and the 38 shells are **38 distinct payloads** (DUR 20, 30,
  30, 150, 250, 15 …) — while the `robots` row carries **no body at all** (0 of 21 have any body key),
  cites *EP2 p. 327*, and is **one ALI payload hashed 21 times** whose own text says it is an AI that
  "can pilot and control the bot/vehicle they are designed for", with the single field skill "Specific
  Bot". **(2)** Two of my own claims were wrong and are corrected beside their originals in
  `docs/ep2-content-model.md`: "99 types / 69 instances" (an arithmetic slip — those packs sum to 80)
  and the marker-field split itself (`432` rows carry a body-ish key and `391` of them are `gear`, so
  "has a stat block" cannot tell a body from a grenade; the rows' **own declared kind** is the
  discriminator). **(3)** The layers are all present and declared: **an ego** (`category="ego"` —
  Dante, Hex, Muse, Njál, Qi — long-form aptitudes, `flexPoints`, and skills/traits/reps/substrains as
  `{design: {uid}}` references), **a body** (47 `morph` rows, five of them `entry_type="digitalForm"`,
  plus 57 `synthetic` shells) and **the row that combines them** (`character` 70) — and **no row in the
  entire corpus carries both a body and an ego**. **(4)** The reference mechanism already spans layers
  and resolves: `Muse`'s `defaultDigitalFormUid` → **`ep-crb/ALI`, a `morph`/`digitalForm` row** — the
  very row whose traits/ware resolve 9 of 9 — so the ego→body link the principle wants exists in the
  corpus *once*, everywhere else being a name. **(5)** Duplication is in the CRB itself: `Njál` is the
  ego row, the character built from it and a premade. **CM3 is reframed** (the link connects an ego to
  a body, and the pilot rows are a capability, not instances) and **CM11 is opened** (does a character
  row reference an ego and a body rather than copying them? recommendation: reference — `Muse` already
  does it once). Docs only; no test run or browser check required, the probes being against the shared
  dev DB.

- **The premades are the oracle, and ours have no equipment (2026-12-09g):** the user pointed at
  `https://eclipsephase.github.io/en/05/00-sample-characters.html` after suggesting the premade
  characters are the best test of the whole model, "because you could import [them] and they would
  have all the items on them, and the items would be checkable for the sub-ware/details". Followed
  up, and it settles three things. **(1)** The 16 `premade-characters` rows *are* the book's sample
  characters: all **16 names match**, each published as a **character-sheet PDF**
  (`/en/05/dante.pdf`, `hex.pdf`, `qi.pdf`, …), and our rows cite *EP2 p. 94* and following.
  **(2)** Our copies carry **no possessions at all** — 29 keys, 5.4–6.8 KB each, **0 uid-shaped
  strings**, with `assets`, `favoriteItems`, `purchaseLog`, `tasks` and `temporary` all empty — and
  the cause is upstream of the rows: `spacemarches/fixtures/ep2_entries.json` is 1,042 Django records
  containing **no `"items"` key anywhere** (nor `wearables`, `inventory`, `equippedItem`).
  `seed_ep2_data`'s docstring is accurate — the fixture "preserves the full pack `system` payload per
  entry" — and that is exactly the explanation: a Foundry actor's embedded Items live **outside**
  `system`, so a fixture built from `system` cannot carry them, and the possession relation was never
  ours. **(3)** So the reconciliation the user proposed is a real test with a known missing input:
  the premade needs its gear before it can validate the model, which is **CM12** (options:
  re-import the Bubz actors with embedded items through a lane that keeps the relation, checked
  against the published PDFs; or transcribe the PDFs; or author it, which would invent canon).
  **What can be pinned today is the guard** — now slice 0 of the brief: walk every `{design: {uid}}`
  and `*Uid` in the corpus, assert each resolves (the five digital forms' 9 uids, the five ego rows'
  skills/traits/reps/substrains, `Muse`'s `defaultDigitalFormUid`), and pin the two measured
  invariants — that **no row carries both a body and an ego**, and that the premades carry **no
  possession relation**, a test written to fail loudly the day the equipment import lands. Docs only
  this pass; the reference test is code and is the next pass.

- **The premades *can* be pulled from the Foundry system, and the source shows the problem it would
  fix (2026-12-09h):** asked to check, so it was checked rather than assumed. `git ls-remote
  https://github.com/Bubz43/ep2e` answers (HEAD `88474c55`), the repo is **public**, and a tree-only
  clone is 1,641 paths whose packs are **one JSON per document at `src/packs/<group>/<Name>_<key>.json`**
  — 56 groups, and every group our fixture came from is present with the **same counts**
  (`premade-characters` 16, `robots` 21, `robot-vehicle-shells` 38, `firearms` 11 …). Pulled one
  actor: **`Amaru_Timoti_rGMNp6PMjWWCZLlG.json` is 86,016 bytes where our fixture kept 5,358**, and it
  carries **22 embedded items** (`physicalTech` 15, `software` 3, `physicalService` 1, `firearm` 1,
  `trait` 2 — Cortical Stack, Mesh Inserts, Anonymizer, Fake Ego ID, Medium Pistol, Smart Clothing,
  TacNet, VPN, Chameleon Cloak, Microbug, Skinflex, Edited Memories …). **The sub-ware the user said
  would be checkable is there**: `Medium Pistol` carries `accessories: ["smartlink", "safetySystem"]`,
  the bare-key strings that are not uids; and the module's own TODO survives as an item —
  `Note: Add Spy, Cleaner Swarms (missing in VTT)` — the source data admitting its own gap. The
  actor's `system.morph` is **null**, so the samples arrive as egos with gear rather than sleeved.
  **What that proves about the model, in the upstream data itself, three ways:** (1) *design layer* —
  `Cortical Stack` has **3 pack files**, `Mesh Inserts` 2, `Medium Pistol` exists as `firearms/…` and
  `railguns/…`, each with its own Foundry `_id`; (2) *instance layer* — every actor embeds **its own
  copy** with a fresh `_id`, so **0 of 22** of Amaru's items match a pack design by id and only the
  name joins them; (3) *the copies already drift* — pack `Mesh Inserts` says `wareType: "hardware"`,
  Amaru's copy says `"cyberware"`, and the `Cortical Stack` descriptions differ. The one legitimate
  difference is the tell: same 26 keys, differing only in `state` — `equipped: false, fabStartTime: 0`
  on the design versus `equipped: true, fabStartTime: 4083750000` on the copy, i.e.
  **design-versus-instance carried in a single field**, which is the concrete argument for CM10/CM11
  (one design record, an instance that references it and owns its state). **CM12's decision narrowed**
  accordingly: the input is public, so what the user decides is no longer *whether* the equipment can
  be obtained but the **shape of the lane** — how an actor, its items and their sub-parts become rows
  without losing the possession relation. Docs only; no code, no test run, no browser check required.

- **Slice 0 built: the corpus's references must resolve, and the guard found a defect (2026-12-09i):**
  `spacemarches/test_ep2_content_references.py`, **11 tests, `OK`** (`manage.py test
  spacemarches.test_ep2_content_references`, 3.3s). It walks every `{"design": {"uid": …}}` in every
  row's `system` and every `*Uid` scalar, maps each through the one fixed map
  (`<type>:<pack>:<key>` → `<pack>:<type>:<key>`), and asserts they all resolve. Three findings, each
  now pinned: **(1) the lanes are not interchangeable** — the first run passed *vacuously* with 0 uids
  because seeding only `seed_ep2_data`'s fixture leaves out the **meshnet** lane, which is where every
  reference *and* all five `category="ego"` rows live; both lanes are seeded now and "where the layer
  lives" is a test. **(2) It found a defect on its first run:** two trait rows write an unset rep as
  **`rep::`** — `ep-crb:trait:536MloIt3WGIY6xj` and `ep-copt:trait:VSsY0z935mJers68`, both at
  `system.levels[0].effects.…selectors[0].repUid`. A type with two empty parts is not a reference
  (*absent is not empty*, and a placeholder shaped like a uid is worse than a missing key because a
  reader cannot tell it is one), so the guard keeps them out of the resolution walk and **pins them by
  name in their own test** so a third cannot appear unnoticed. **(3) The guard also pins the shape
  facts**: no row carries both a body and an ego; the ego layer declares `system.type="ego"` and comes
  from the meshnet lane; the 16 premades are the published sample characters; and the premades carry
  **no possession relation**, a test written to fail the day the Bubz equipment import lands. **The
  lane's feasibility is measured too:** the 16 Bubz actors hold **400 embedded items**, **370 (92.5%)**
  of which match a design row we already hold by name — and the 30 misses explain themselves: **8 are
  the module's own TODOs stored as items** (`Note: Add Spy, Cleaner Swarms (missing in VTT)`,
  `Note: Add Dwarf Bot, Servitor`, `Note: Add Dino Pet`, `Note: Add Pusher Swarm & Drug (missing in
  VTT)`, `Note: Add Fixer Swarms (missing in VTT)`, `Note: Add Automech`,
  `Note: Add Guardian Angel Bot, Smart Hawk`, `Add: Saucer, Gnat Bot`), a few are **name variants**
  (`Psychosurgery App`, `Enhanced Behavior (Aggression)`, `Enhanced Behavior (Fork Cooperation)`,
  `Enhanced Behavior: Curiosity`), and some are **not gear at all** (`Allies (Scum Tribe)`,
  `Enemy (Cognite)`). So the import is a mapping exercise with a known shape; **CM13** decides what the
  `Note: Add …` documents become (recommendation: excluded from the possession relation and surfaced as
  a stated note, because a placeholder must announce that it is a placeholder). `manage.py check` and
  `makemigrations --check --dry-run` both clean.

- **A resize adds a ring and moves nothing (D24, 2026-12-09i):** the user reported that *"adding an
  additional row changed the placement of all the existing locations"* and that removing it *"led to
  the same board as previously - but things were changed in location"*. Reproduced before any change:
  growing a radius-2 board re-banded **8 of 19** surviving cells and moved **6 of 19** challenges;
  shrinking back restored the shape and the bands but only **12 of 19** challenges. The cause was
  deliberate (`resize_grid` re-read `layer_tiers` for the new shape and re-dealt, because the ring law
  normalises the ring by the radius and a cell's name follows its challenge), and **three tests pinned
  it** — which is the lesson worth keeping: a test that describes what the code does keeps describing it
  faithfully long after the description stops being what anyone wants. `resize_grid` is now **additive**
  — survivors keep band, challenge, owner, state and text; the added ring takes its band from
  `layer_tiers` read for the new shape and arrives **unassigned** (D24a — the state S2's charting pass
  writes into); a hotspot pocket is never re-drawn on old ground (D24b); `retiered`/`reallocated` stay as
  always-0 keys (D24c). `allocate_challenges` lost `frozen_coords`/`keep_item_coords` and the machinery
  only the old resize used. Brief/as-built: `docs/mesh-app.md` §19; dated record:
  `docs/hex-bingo-handoff.md` §17. **Verification:** `check` no issues;
  `makemigrations --check --dry-run` No changes detected; `test_hex_edit` + `test_hex_bingo` **167 OK**
  (edit 45 → 47); with `test_hex_layout` + `test_meshnet_native` **218 OK**; full suite
  `manage.py test --parallel 4` — **Ran 1550 tests in 347.529s, OK (skipped=1)**. **Browser check**
  (`8012`, scratch board `95LT28`): "Add outer ring" → *"Grid is now R3 — 18 node(s) added, 0 removed.
  Existing nodes were not touched. 22 position(s) Unassigned."* with **0 of 19** surviving cells changed
  in the database and all 18 added unassigned; "Remove outer ring" → board **identical cell for cell**
  to the pre-grow snapshot. The scratch board was deleted; the user's boards were not touched. **What
  it cannot do:** a board resized *before* the fix was re-dealt then and has no record of its earlier
  arrangement, so it cannot be repaired automatically — its contents go back by hand, though every
  bingo already earned survives (bingos name participants, kinds and titles, never tiles).

- **The difficulty follows the challenge, not the ring (D25, 2026-12-09j):** the user reported *"The
  outer ring is defaulting fully to white, instead of using our adaptive difficulty first"* and, asked
  which way the ladder should adapt while contents stay put, answered: *"The previous tiles stay their
  difficulty, the new tiles get added as 'undefined' - and extrapolate difficulty based on the neighbor
  tiering (matching the highest populated difficulty, decreasing in band farther from a filled
  challenge)"*. An added cell now stores `UNCHARTED_BAND` (0) — undefined — and `display_bands` derives a
  **gradient** from the challenges around it: band *b* reaches exactly *b* steps, one lower per step,
  never below Green. `layer_tiers` is therefore read only when a board is *created*; a growth reads no
  layer at all and so cannot plant a hotspot pocket on old ground. This fixes what two rules had made of
  each other — the ring law's outermost ring is band 4 at every radius, and one-hop inheritance copied
  the old edge's White across the new ring, so a grown R2 board read `1,2,4,4` — and **supersedes D22a's
  F3/F4 and D24a**, both annotated where they stand. Brief/as-built: `docs/mesh-app.md` §20; dated
  record: `docs/hex-bingo-handoff.md` §18. **Verification:** `check` no issues;
  `makemigrations --check --dry-run` No changes detected; `test_hex_edit` **49** + `test_hex_bingo`
  **121** + `test_hex_layout` **41** = **211 OK**; full suite `manage.py test --parallel 4` — **Ran
  1553 tests in 371.179s, OK (skipped=1)**. **Browser check** (scratch board `J02FIQ`, R2, 15 of 19
  cells filled): "Add outer ring" → White **unchanged at 4 cells**, the whole change landing on
  Orange 5 → 11 and Red 7 → 19; in the database all 18 added cells stored band 0 with no challenge, and
  the survivors' stored histogram was byte for byte the pre-grow one. The floor at Green was found by a
  *layout* test rather than by anything written for the gradient: without it, the ground beside a Green
  challenge read grey — "nothing here" said about a cell with an easy challenge touching it. **Next:**
  the curation surface the user asked for in the same breath (D26, `docs/mesh-app.md` §21) — placing an
  existing library challenge on a node of a live board, and editing the library — briefed, ready to
  build.

- **The difficulty grid, and something to place on it (D27 + D26, 2026-12-10i):** two passes in one
  change set, both briefed in `docs/mesh-app.md` (§22 and §21) and both asked for by the user. **D27** —
  the user's report was *"only 1 white tile in the center, and a ton of green unassigned"* on an inward
  board, and the measurement agreed: at R4 inward the ring law is the outward ladder reversed ring-for-
  ring, so **1 White / 6 Red / 12 Orange / 42 Green** against outward's 7/12/18/24 — a *win-condition*
  defect too, since a tier bingo asks 42 Green claims and 1 for White. The ring ladder is replaced at
  **creation** by a balanced lattice cut by an integrity dial, implemented as **one parameterised
  pipeline**: `hex_engine.GridSpec` (period, basis, phase, lean, lean_rings, mix, guarantee, salt) plus
  `generate_bands(cells, *, profile, integrity, spec=None, seed="")`, with `layer_tiers` routing both
  ring profiles through it, `GENERATION_MODES`/`resolve_mode` naming specs, and a randomised mode being
  a spec with a non-empty `salt`. **What shipped is not what was briefed**: the brief's period-8
  basis-`(1,2)` lattice takes only eight distinct values, so a dial that moves a band boundary across
  them could not move it — **integrity 4, 5 and 6 produced the same R4 board**. Shipped is **period 9,
  basis `(1,3)`, lean 0.25** (33 values at R4, 9/9 distinct boards at R2–R5), with the brief's lattice
  kept as the `brief` mode and both wrong sentences in §22.5/§22.6 **annotated in place**, not deleted.
  `starting_integrity` 1–9 (low = harder) is read **once, at creation**; a resize never re-derives
  (D25); hotspot keeps its own law over the ring base, so `map_ring_to_difficulty` still has a caller and
  its R1–R5 pin (D27f, Q23 open). **D27e answered by the user**: an unfilled cell **keeps its band and
  its label** — do not shrink bingos to the dev library's thin supply, because production carries far
  more user-submitted content; no code changed for that answer. **D26** — curating a board's content
  after it exists, which a board could not do at all (`TILE_FIELDS` has no content field). **Two powers,
  deliberately separate**: placing, changing or clearing a node's challenge is the **board Storyteller's**
  (`hex_access.can_curate_board`); editing or retiring the **library item** is **its author's or staff's**
  (`can_edit_challenge`, the user's D26c answer), and the board is never consulted for the second.
  Doors: `GET /spacemarches/api/hex/<code>/library/` (bounded at 40, says when it stopped) and
  `POST .../curate/` (`place`/`clear`/`item_edit`/`item_retire`/`item_restore`), plus a **Curate this
  node** section in the node drawer that opens on the node's own band. Placing sets the node's band to
  the item's tier (D14/Q8); clearing returns it to band 0 so it reads the gradient again; retiring is
  `is_active=False` and **writes nothing to any tile**, offered **Restore** on the board still carrying
  it; REZ is editable and bounded to the product's ladder (1–4, read off `CONTENT_BANDS`). A **tier edit re-bands every tile holding the item across every
  board** in one statement inside the caller's transaction — **recorded as a stopgap, not a law**
  (D26d), because where a tile's band is meant to be decided is S2/S5's reputation/activation and tile-
  discovery model. **A real defect found in the bug pass:** `_session_queryset` prefetches `tiles`, so
  `api_hex_tile_update` answered with the board **as it was before the write** — the response's
  `display_tier` and `selector` belonged to the cell's previous state. Both endpoints now read the node
  out of the board payload (`_tile_from_board`), pinned by a test that asserts the single node *equals*
  its row in the board payload. **Verification:** `check` no issues; `makemigrations --check --dry-run`
  No changes detected; `test_hex_bingo` **129** + `test_hex_layout` **41** + `test_hex_edit` **81** (32
  curation); full suite `manage.py test --parallel 4` — **Ran 1593 tests in 330.453s, OK (skipped=1)**
  (was 1537), and **343.268s, OK (skipped=1)** on the tree as committed, after the REZ bound was
  changed from an invented 0–9 to the product's own ladder (`min/max(CONTENT_BANDS)`). **Browser checks:** a fresh **R4 inward** board `C3RU7P` — **19 White / 19 Red / 13 Orange
  / 10 Green** of 61 cells with the centre `White-A`, against the ring law's 1/6/12/42 — and its outward
  twin `L101DD`, 17/15/21/8 with the centre Green; then, on board `3RP2M6`, a challenge **placed**
  (`White-A` → `Green-A`, band, paint and name together), a tier edit (*"Challenge saved. 5 node(s)
  re-banded."*), a **retire** that left the cell reading exactly as before, a **restore**, and a **clear**
  that left the cell `data-empty="1"` with the checker `stroke-dasharray: 4px, 4px` and its band
  inherited. Records: `docs/hex-bingo-handoff.md` §19 (D27) and §20 (D26). **Next:** **S2 the charting
  loop**, gated on Q13/Q14/Q15/Q16 and Q20; Q27 (a shared-board curator role), Q28 (intensity as its own
  field), Q29 (does a resize re-derive the grid — recommendation: no) and Q30 (the runs) are open and
  the user's.

- **The submission rail — a player charts, and a mark gets its evidence (D28–D31, 2026-12-10j):** the
  two options the user asked for on one rail, in their words — *"1 + 2 seem like the implementation,
  with 1 being a selection and 2 being another option"* — so a signed-in player **charts** an
  unassigned node (a library challenge **or** written fresh, with a reason for the tier claimed) and a
  player who has **marked** a node **documents** it with the words of the Discord message that recorded
  it, rendered *"like an archive of discord messages"*. `HexTileSubmission` + `HexSubmissionRating`
  (migration `0030_hex_submission_rail`); **uniqueness is a partial constraint** on (tile, participant,
  kind) excluding `rejected` rows, because a refusal must not take the node from the person — the first
  draft's `unique_together` was replaced, not left beside it. `services/hex_submission_service.py` is
  the one writer and **acceptance delegates**: a selection goes through `place_tile_challenge`, a
  written chart through `update_tile`, so D29's "both" adds **no third write path** to a tile and
  evidence never writes a tile at all (it records; the reader derives `documented_nodes` = marks ∩
  accepted evidence). One endpoint with `action` = submit|rate|resolve|withdraw,
  `SUBMISSION_PAGE = 40` reading one row past the page; gates in `hex_access.can_submit` (signed in,
  D28) and `can_resolve_submission` (the Storyteller, D30); submitting joins the board through
  `hex_service.get_or_join_participant`, now the single spelling of "join a board" (the view's
  `_get_or_join_participant` delegates to it). Three calls the brief left open, now recorded in
  `docs/mesh-app.md` §23.8: **evidence is accepted as it is written** (a Storyteller may only reject
  it), **the capture text is required** — a link alone dies with the message, because this process
  holds no Discord credentials — and **rating is advisory** and does not join the board (Q31).
  **Bug pass:** `bool.startswith` on an attachment's content type (`AttributeError`), the existing-row
  check not excluding rejected rows (a retry hit the constraint as a 500), `resolve_submission` testing
  `is_open` before `is_evidence` (the evidence branch unreachable), `_int_or_none(True)` → tier 1, a
  multi-line `{# #}` printing to the reader, the drawer reading `tile.is_empty` where the payload says
  `empty`, and both new forms hidden behind the curator's list in the drawer's fixed-height foot. And
  one finding that shaped the code: `hex_engine.selector_names` is **viewer-relative** — fog names 56
  cells differently on `L101DD` (*Orange-B* to a Storyteller, *Orange-C* to a player) — so the rail
  computes selectors once per page with `include_locked=can_resolve_submission`, never per card.
  **Verification:** `check` no issues; `makemigrations --check --dry-run` No changes detected;
  `test_hex_submission` **61 tests, OK**; full suite `manage.py test --parallel 4` — ***Ran 1654
  tests in 420.463s, OK (skipped=1)*** (was 1593). **Browser checks** (dev `127.0.0.1:8012`, restart
  after each template edit): as staff, a selection chart accepted → *"Accepted — the node now says what
  it proposed."* with the cell changing from *Unassigned* on the canvas without a reload, a written
  chart on a revealed node, a refusal with a reason → *"Refused — nothing was written to the node."*
  (tile still `empty=1`, card reading `CHART A NODE · REJECTED` with the ruling), an acceptance →
  `empty=0` and *0 open*; as a fresh non-staff account, no Storyteller badge and no resolve buttons,
  the chart form on an empty node and the **document form absent until they marked the node
  themselves**, 8 rating buttons across two cards and **none on their own**, the tally reading
  *Green 1 · you: Green*, and the evidence card showing the captured author, *PASTED BY THE PLAYER*,
  *Open in Discord* and *Confirmed by the player*. Left open: Q31 (what a rating does), Q32 (what bounds
  submissions), Q33/D32 (the frontier mode — recorded, not built), Q34 (image attachments), the
  bot-side capture (`captured_from="bot"` is reserved, not wired), and S2's window/lock/rep.
  Records: `docs/hex-bingo-handoff.md` §21; brief/as-built `docs/mesh-app.md` §23 and §23.8.
- **The gradient starts one ring further out (D33, 2026-12-10l):** the first part of a three-part
  report whose other two are still to build (D34/D35 — generation as a gradient from placed hard
  spots, the three seed patterns offered as selectable algorithms, a shareable seed so one link
  reproduces the board for everyone; and D36 — the submission rail reused as a door for
  user-submitted dossier/compendium entries, official content curated first). Both answers are
  recorded in `docs/mesh-app.md` §24.3 and neither is built yet. D33 itself: the display gradient
  deducted one band too many on every reading, so the cell standing beside White asked for **Red**;
  `display_bands` now reads `max(1, source - taken)` — one line, with the floor, the reach bound and
  the fog switch untouched — and the step-down begins one ring out, as the user chose. Six test
  expectations that had pinned the off-by-one were re-tuned (five in `DisplayBandTests`, one in
  `test_hex_edit`). Browser check on `L101DD`: empty-cell tiers `1:7, 2:25, 3:12` → `2:7, 3:25,
  4:12`, the drawer beside `White-D` reading *Tier White*, the chart form opening on `4:White`.
  Verification: `check` no issues, `makemigrations --check --dry-run` no changes, neighbourhood
  **251 OK**, full suite `--parallel 4` **1654 tests, OK (skipped=1)**. Records:
  `docs/hex-bingo-handoff.md` §22; as-built `docs/mesh-app.md` §24.7.
- **Handover — 2026-12-10l (D34/D35 in the working tree, unbuilt engine half):** written for a
  session picking this up mid-feature. **Shipped and pushed:** D33 (`c27477e` on
  `production-readiness` **and** `main`; both branches were at `c27477e` when this was written) —
  the display gradient deducts the hops walked, so a cell touching White is White ground; six
  expectations re-tuned; full suite **1654 OK, 1 skipped**; browser check on `L101DD` (empty tiers
  `1:7, 2:25, 3:12` → `2:7, 3:25, 4:12`, drawer and chart default White). Records: `docs/mesh-app.md`
  §24.7, `docs/hex-bingo-handoff.md` §22, and this file's D33 row sentence.
  **In the working tree, uncommitted** (7 files + `migrations/0031_hexsession_generation_algorithm_
  and_more.py`): D34's *wiring* — `models.py` `GENERATION_ALGORITHM_CHOICES` (`rimcore` /
  `coarse` / `jitter`, default `coarse`) plus `generation_algorithm` and `generation_seed`;
  `hex_views._parse_builder` reads both (unknown algorithm → `coarse`, seed stripped to 40) and
  `create_hex_session` stores them, resolving a blank seed to `session.code` and passing
  `seed=session.generation_seed` and `algorithm=` to `layer_tiers`; the builder gained the two
  inputs (`mesh_app.html`) and the board header two chips, **Generation** and **Seed**
  (`simulspace_hex.html`, seed falls back to `session.code` through `default:`). Tests:
  `test_hex_bingo.py` +3 wiring (green) and a new `SeedGradientTests` sweep of 180 boards (3
  algorithms × 3 profiles × R1–R5 × integrity 1/3/5/9) pinning **0 three-band jumps, ≥45%
  same-band adjacency, all four bands, and same-seed → same-board / other-seed → other-board**.
  `test_hex_bingo` is **137 tests with exactly those 5 red and 132 green** — they are red because
  `generate_bands` still runs the D27 lattice: **the engine half of D34 is not written** (two
  attempts to edit it were lost when their tool results were dropped — verify with `grep -n
  "def bands_from_seeds" spacemarches/services/hex_engine.py` before redoing, and do not assume a
  large `edit` landed).
  **The design already settled, so it need not be redesigned:** `bands_from_seeds(cells, seeds)`
  = `max` over seeds of `max(1, band - max(0, distance - 1))` for cells within `band` rings, floor
  **1** for ground nothing reaches (this is 1-Lipschitz, which is *why* the jump count is zero —
  a maximum of 1-Lipschitz functions is 1-Lipschitz). Three pattern functions return candidate
  cells hardest-position first: `rimcore` (corners → half-ring → core, reversed for `inward`,
  shuffled by seed), `coarse` (sub-lattice at spacing ≥ 4 — v2/v3 flooded the board when anchors
  sat inside a White's 4-ring reach — ranked by `spec.value`, descending for `outward`), `jitter`
  (per-ring anchors ranked by `map_ring_to_difficulty`, which keeps that function a caller and its
  R1–R5 pin honest). Bands are then assigned by the mix's **cumulative shares over the candidate
  rank percentile** (no spacing skips — spacing refusals were what pushed a White onto an inward
  board's rim corner). The guarantee runs in two phases: (1) seed space, raising the nearest
  anchor for a missing band 2/3/4 and re-deriving; (2) cell space for what seeds cannot express
  (a White seed covers all of R1, so bands 1 and 2 must be *demoted* in) — demote the coldest
  cell, relax any ≥3 edge by lowering the higher side, verify four bands + zero jumps, else try
  the next cell, deterministic throughout. Pass `radius` into `generate_bands` (derive it only
  when absent); keep `GridSpec` / `resolve_mode` / `grid_value` / `GENERATION_MODES` (the `coarse`
  pattern reads them) and **delete `grid_bands`** (no caller, no test; `spec.guarantee=False` is
  its replacement). Then re-tune the two lattice-era pins: `test_the_two_profiles_are_one_law_read
 _from_opposite_ends`'s final `cuts`/`grid_value` loop (lines ~1692–1695) and
  `test_a_generation_mode_is_a_value_the_pipeline_reads` (~1704).
  **Measured, so nobody re-derives it:** the adjacency probe counts **unordered** adjacent pairs
  over stored `target_difficulty` — `C3RU7P` 25%/22 jumps, `L101DD` 26%/14, `K4FR7A` (hotspot)
  56%/0, `3RP2M6` 19%/4; the brief's "28–44 jumps" is the same probe with **ordered** pairs (×2).
  On *display* bands the old boards already read 46%/5, 44%/6 — the speckle is in the stored
  bands, which is what generation writes. Brute force settled a question worth keeping: R1 (7
  cells, centre touching all six) **can** carry all four bands with no three-band neighbour —
  1152 assignments do, minimum worst neighbour difference **2** — so no exemption is needed.
  `map_ring_to_difficulty` at small radii jumps by 3 (`R1: [1, 4]`), so any construction that keeps
  the ring law as a *field* fails the zero-jump promise — that is why hotspot's pockets become
  seeds rather than keeping `max(ring law, pocket law)`; **`test_a_hotspot_cell_is_never_easier
  _than_the_ring_law` will need re-tuning** along with the two above.
  **Also pending:** full suite + `check` + `makemigrations --check --dry-run`, a browser check on a
  freshly built board (builder chips, header chips, the look of the generated gradient),
  `docs/mesh-app.md` §24.8 as-built — including an annotation that §24.4's "no migration, no
  column" is true of *bands* but two columns were added for the **recipe** (algorithm + seed) —
  then this file's matrix row, `docs/hex-bingo-handoff.md` §23, `docs/README.md`, commit with
  explicit paths, push `production-readiness` and `git push origin production-readiness:main`.
  **D36 after that** (the user's order: difficulty first, then the rail): the seam is mapped —
  `design_pack_service.validated_entry_data` (line 251) + `persist_custom_entry` (line 326) are
  the one write path, `ensure_can_edit_design_pack` (line 193) is the gate that *refuses official
  packs even for staff*, so D36 needs its own proposal gate beside it; the surface is
  `design_pack_detail` (`views.py:2605`, `packs/<slug>/`); decision D36 = **official packs queue
  for staff**, any signed-in user may propose, pack editors accept their own pack.
  **Environment traps seen this session:** two `edit`/tool calls returned "Tool result unavailable"
  — check the file before assuming success; a background subagent (id 2579) was asked to tune the
  prototype and **hit its output limit without finishing** (`proto_d34.py` in the agent workspace
  is a scratch v3, superseded by the design above); the dev server on `127.0.0.1:8012` is
  `--noreload` and an older process survived a kill attempt once, serving stale code for one
  browser check (`netstat -ano | grep 8012` then `taskkill //PID <pid> //F`, restart, re-check).
- **Checkpoint — 2026-12-10m (D34/D35 landed: creation is a gradient, three patterns, a shareable
  seed):** the engine half the handover above left unbuilt is built, and the previous bullet's
  "**in the working tree, uncommitted** (7 files + `migrations/0031…`)" list is now **committed**
  (that line is kept as written because it was true when written; this one supersedes it).
  **The law.** `layer_tiers` no longer cuts bands out of a lattice (D27/§22). `hex_engine.bands_from_seeds`
  places *anchors* and grades every cell outward from them — a cell reads
  `max(1, band - max(0, steps - 1))`, which is 1-Lipschitz **by construction**: the defect §24.1 was
  written about (44 pairs jumping three bands on `C3RU7P`) is not reduced, it cannot occur. A cell
  beside a White anchor *is* White ground; the fall-off starts one ring out, the sentence D33 taught
  `display_bands`. **Three patterns** (`GENERATION_ALGORITHMS`, default `coarse`), all ring-first from
  the profile's hard end so `inward`/`outward` is guaranteed rather than likely, differing in how a
  ring is walked and thinned: `rimcore` (seeded start angle), `coarse` (`spec.value` + a seeded
  phase), `jitter` (rings ranked by `map_ring_to_difficulty`, each shuffled). `ANCHOR_SPACING = 4`.
  **D35 honoured literally:** randomness is *placement*, never a per-cell value, and `hotspot` is no
  longer a second law — `hotspot_coords` supplies the seeds and the one gradient does the rest, so
  `max(map_ring_to_difficulty, hotspot law)` is gone. Both keep a caller, which is why the ring-law
  R1–R5 table pin and the `GridSpec`/`brief`-vs-`grid` seam stay honest rather than orphaned.
  **Measured over 405 boards** (3 algorithms × 3 profiles × R1–R5 × integrity 1–9): **0** three-band
  neighbour pairs (lattice era: 28–44/board), all four bands present **405/405**, minimum same-band
  adjacency **0.38 at R2** rising to 0.47–0.52 at R4/R5 (lattice era 0.26), the centre band 4 inward /
  1 outward at R4 under all three patterns.
  **Honest costs, recorded not swept up (`docs/mesh-app.md` §24.8):** (1) the integrity dial is
  coarser on a small board — the nine levels make 2/2/2/4/7 distinct boards at R1…R5, pinned as "the
  dial really moves" with the counts recorded, filed as **Q35**; (2) **R1 cannot be smooth** (seven
  cells, twelve edges, four values; 0.17–0.42 by seed), so the adjacency floor is asserted at R2 and
  above with the reason written beside it; (3) a **smoothing pass was written, measured and deleted** —
  adjacency 0.38 → 0.60 for a collapse of the mix to 59% Orange with Green at 2%, which is D27's own
  complaint in a new form (filed as **Q36**); (4) a set under four cells reads the ring law, so a
  radius-0 board is Green, not the Red a percentile over one anchor made it.
  **Tests moved, honestly.** 12 expectations in `test_hex_bingo.py` (the D27 cell pins are gone
  because a cell's band is a gradient's answer, not a lattice value's) and its `SeedGradientTests`
  floor re-tuned to an honest 0.38; a new `board_bands(session)` helper reads a board's bands from
  **its own recipe** — since D34 the seed is part of what a board *is*, and reading it from a recipe
  the test invents is how a test asserts a board nobody built. `test_hex_submission.py` (D28–D32, a
  different pass's file) failed 16 of 61 under the new law, all one cause: its fixture charted `(0,0)`
  claiming tier 3, which the lattice put at the centre and a gradient puts wherever the seed says —
  fixed by pinning `generation_seed="SUBMISSIONS"` **plus** an assertion in `setUp` that says so once
  rather than as a `KeyError: 'submission'` in whichever test charts first. `test_hex_layout.py`'s
  label probe got the same pin (how much ground carries a band decides how many badges are drawn, and
  that test reads the topmost one). One template fix: the D34 header comment was a multi-line `{# #}`,
  which prints to the reader — now `{% comment %}` (caught by `test_templates`).
  **Verification (exact):** `manage.py check` — `System check identified no issues (0 silenced).`;
  `makemigrations --check --dry-run` — `No changes detected` (migration `0031` present);
  `test_hex_bingo` **137 OK**; `test_hex_layout` **41 OK**; `test_hex_submission` **61 OK**;
  `test_hex_edit` **81 OK**; `manage.py test --parallel 4` — **`Ran 1662 tests in 427.487s — OK
  (skipped=1)`**. Browser check on `/spacemarches/hex/XST4FQ/` (created for this pass; radius 4,
  inward, stored bands 6 Green / 22 Orange / 21 Red / 12 White of 61): 61 badges, no console errors,
  chips `Layer Inward Core Breach · Generation Coarse Anchor Grid · Seed XST4FQ`. The **first** check
  read a stale server: **two** `runserver` processes were bound to `127.0.0.1:8012` (an older one from
  a previous session, without the new template), so the header came back without the D34 chips — the
  same trap this file already records, and the second reason to check the *port* rather than only the
  code. Re-ran on a fresh port (8013) and it was correct.
  **Still open:** D36 (the entry rail, §24.3 answer (b) recorded), Q35/Q36 above, and Q23 (is the
  hotspot base the grid?). Records: `docs/mesh-app.md` §24.8 (as built) and §24.9 (Q35–Q36), this
  file's matrix row, and the board `XST4FQ` left in the shared dev DB for a look.

- **The range is 3–7, the canvas grows, and the tile panel can be scrolled to the end
  (2026-12-10n, D37–D38):** asked for as one line — *"can we change the ring radius range from 1–5 to
  3–7"* — carrying three more decisions: a canvas that grows for big boards (because at R7 the fixed
  800×820 box drew 27.17-unit cells and **7 px labels**), the range bound at the builder and the
  resize control **plus a soft rail** for programmatic creation, and two defects on the tile panel
  (a menu whose options ran off the panel, and a library list in "a weird scroll box" instead of a
  selector). The user settled the two forks: the rail **warns and never blocks** (`create_hex_session`
  is the door tests, the bot and probes come through, so a hard refusal there would have moved 57
  fixtures at R0–R2 and taken the smallest board out of the product's vocabulary), and the Discord
  command **follows the same range** (`Range[int, 3, 7] = 3`, imported from the engine rather than
  re-spelled). `MIN_GRID_RADIUS = 3` / `MAX_GRID_RADIUS = 7` (was 5); `hex_svg.MIN_CELL_SIZE` — the
  cell a radius-5 board gets in the fixed box — turns that box into a **floor**, so `hex_layout`
  learned `unit_extents()` (one measurement of a board's footprint) and R6/R7 grow the canvas while
  **R1–R5 draw pixel for pixel as before**. Measured: R3 800×820 / 57.32, R4 800×820 / 44.87, R5
  800×820 / 36.87, **R6 928×826 / 36.88, R7 1056×936 / 36.88**; the page scrolls and carries a zoom
  control (Fit / 1:1 / − / +) and a hint line, and the template's JS mirrors the same floor with the
  number injected from the server (`svg_min_cell`, formatted so no locale can hand JavaScript a
  decimal comma). The panel fix is structural: `#hex-drawer-scroll` is now the panel's only scroll
  region (header fixed, body *and* foot inside it), because the foot — claim button, Storyteller
  toggles, node editor, chart and document forms, submission rail, curator picker — was 1424 px of
  content in an 865 px `overflow: hidden` panel, i.e. the last options were unreachable; and the
  picker is a native `<select>` behind the same search field and tier filter, with Enter searching.
  Migration `0032` moves `grid_radius`'s default and help_text to the new floor.
  **Verification (exact):** `manage.py check` — `System check identified no issues (0 silenced).`;
  `makemigrations --check --dry-run` — `No changes detected` (migration `0032` present);
  `test_hex_bingo` **137 OK** → after this pass **138 OK**; `test_hex_edit` **81 OK** → **86 OK**;
  `test_hex_layout` **41 OK**; `test_hex_submission` **61 OK**; `test_templates` **3 OK**;
  `manage.py test --parallel 4` — **`Ran 1665 tests in 431.150s — OK (skipped=1)`** (1662 before;
  +4 new pins, −1 subsumed).
  **Browser check (fresh port 8021 — 8012/8013 still hold stale servers):** built a radius-7 board
  through the builder as an anonymous Storyteller (`YGF3WU`, 169 tiles): the builder's select offers
  exactly `3,4,5,6,7`; the SVG is **1056×936** in a 614 px column and pans; the zoom bar is shown,
  Fit → 614, 1:1 → 1056, + → 1320, − → 1056; no console errors. Opening a tile: the picker is the
  select (`"Clean Ego-Cast Transfer — Green · 1 REZ · Ego-Casting & Fork Dynamics"`, 4 options), and
  the panel's one scroll region reaches the foot's bottom exactly (936 = 936) — the measurement that
  says nothing is clipped any more. A radius-4 board (`XST4FQ`) in the same narrow column draws at
  its natural 800 and pans: recorded as **Q38**, not hidden.
  **Found and recorded, not fixed:** the Discord bot's PNG is still a fixed 800×800 square (**Q37**)
  — an R6/R7 bot board draws smaller cells than the page it links to.
  **A pin that could not fail, found by this pass:** the old
  `test_the_builder_offers_every_radius_the_engine_allows` scraped every `<option value="N">` on the
  page and passed on the integrity and tier selects' numbers once the range moved — it now reads the
  radius select's own options and asserts the exact list. That is **rule 28** in `AGENTS.md`
  ("a pin must own the control it reads"), mirrored into `docs/agent-prompt.md`.
  Records: `docs/mesh-app.md` §25 (D37–D38 as built, Q37–Q38, and the three mistakes this pass made),
  the Q11 annotation (the cap passed 5, so the question was reopened on its own terms and closed again
  with the canvas growth rather than a viewport renderer), this file's matrix row, and
  `docs/hex-bingo-handoff.md` §24 (morning-review note). Board `YGF3WU` left in the shared dev DB;
  the dev server for this check is on **127.0.0.1:8021** (kill it before trusting any reading on
  8012/8013).

- **Anyone may chart a node, and a board may approve as it is submitted (2026-12-11, D39/D41/D42):**
  asked for as one message — *"Users of all kinds (public, logged in) can see the 'Chart this tile'
  nodes... Public users (anon) can 'chart the tile' with any unplaced tiles from the
  compendium/categories/genre. Logged in users additionally get an option to suggest their own...
  Storytellers/board creator/admins can choose between '{Rep System Approval - TBD}' 'Storyteller
  Approve All' 'Storyteller Approve Custom'"*. The brief is `docs/mesh-app.md` §26 (written before any
  code, and it found that `HexSession.status` gates **nothing** today, that no "genre" exists in the
  data, and that `get_or_join_participant` answers `None` for an anonymous caller — so the anonymous
  half had to be designed rather than switched on). The user answered the four questions in the brief:
  the anonymous reader is *"named a single seat 'Audience'"*; the lobby resize *"never re-la(y)s,
  always additive"* with a deploy dial (recorded, not built); the modes are *"Custom + Approve All"*
  (rep stays TBD and is **not offered**); and *"Staff joins is_storyteller as a fourth way"*.
  **Built:** the Audience seat (`HexParticipant.is_audience` + a **partial unique constraint**, so one
  board holds exactly one — `hex_service.get_or_join_audience`, migration `0033`); `can_submit` opens
  to everyone while `can_claim` (and therefore marks, bingos and evidence) stays an account's;
  `is_storyteller` gains staff as its fourth way with `is_owner` untouched; `submit_chart` refuses a
  challenge the board carries, refuses a *written* chart from the Audience seat, and — when
  `HexSession.chart_approval` is `st_all` — accepts the row it just wrote **inside the same
  transaction**; `resolve_submission` and the auto-accept now share one `_accept_submission`, so the
  accepted node is still written by exactly one function per kind of content (D29 holds), and the
  ruling's account comes from `_ruling_account` so an anonymous Storyteller's ruling is possible
  instead of a 500; `api_hex_library` **omits the challenges a board already carries** for a caller who
  cannot curate. The rail's wording for a ruling is now decided **by the server**
  (`resolution.by_label`): a rule's decision no longer reads as a person's.
  **Verified:** `manage.py check` — no issues; `makemigrations --check --dry-run` — no changes;
  `test_hex_submission` **75 OK**, `test_hex_bingo` **142 OK**, `test_hex_edit` **90 OK**,
  `test_hex_layout` **41 OK**, `test_templates` **4 OK**, and the whole suite
  (`manage.py test --parallel 4`) — **`Ran 1690 tests in 441.315s — OK (skipped=1)`** (1665 at D37/D38).
  Browser check on a **fresh** port
  (**8022**; the 8021 server of the previous pass was left running and is not to be trusted for this
  change) driving the anonymous half on `http://localhost:8022/...` — a different *host*, hence a
  genuinely logged-out session — against board `1RK1DT`: the anonymous reader is told the seat they
  chart as, the form offers no authoring fields, the picker offered **exactly the one unplaced**
  tier-1 challenge (five before the fix, four of them standing on the board), the submitted chart
  arrived as *"by Audience (you)"* with nothing written to the node under Custom, the **CHARTS**
  select set Approve All from the Storyteller's session, and the next anonymous chart was written to
  its node at once with *"Approved by this board's rule"* on the card; no console errors; the board's
  mode was returned to `st_custom` afterwards.
  **The mistake worth keeping:** the first version of "do not offer what the board carries" was a
  filter in the template reading `board.tiles` — and `board` is **not** a variable on that page (the
  payload is `boardData`), so it resolved through the browser's named-element globals to the
  `<script id="board">` element, stayed `undefined`, and filtered nothing. The Django pin covering it
  asserted the function's **source text** and passed. The rule moved to the endpoint, where a test
  asserts the list the picker is built from — **rule 28's second lesson: a pin must own the *value*,
  not the text** (the first lesson, `AGENTS.md`, was a pin that scraped the whole page for a control's
  options). Three smaller ones are recorded in `docs/mesh-app.md` §27.7: the rail saying *"Confirmed
  by the player"* about a rule's decision; a fixture that had been charting a challenge the board
  already carried since the rail shipped (creation deals the library onto the tiles, so the item must
  be made **after** the board); and an anonymous Storyteller's `resolved_by = request.user` that would
  have been a 500 where a ruling should be.
  **Still open:** D40 (the lobby trigger and its deploy dial — decided, §27.3), **Q39** (a library whose
  items are all placed leaves an anonymous picker empty), **Q40** (the duplicate refusal's wording),
  plus the standing D36/Q23/Q27/Q30–Q38. Records: `docs/mesh-app.md` §26 (brief, its four questions now
  annotated with the answers), §27 (as built, the check, the mistakes), and
  `docs/hex-bingo-handoff.md` §25 (morning-review note). Boards left in the shared dev DB: `1RK1DT`
  (the two Audience charts, the seat, and the two probe items).
