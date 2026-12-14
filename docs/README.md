# Where things live

Start here when anchoring on system design. Two rules make this navigable:

1. **What landed** goes in `spacemarches-meshnet-handoff.md` — Section 1 for the live status
   matrix, and a dated checkpoint entry for each batch (with exact commands and counts).
2. **Open design questions** go in the topical document for their area, as a numbered entry with
   its options and who decides; when decided, the entry keeps its number and records the decision
   and date. Numbers are citable from commits. `play-layer.md` is the current example.

> **For an agent that will work on this repository:** `/AGENTS.md` → *Working method — process &
> architecture rules* is canonical; `agent-prompt.md` here is the standalone, pasteable copy for a
> new instance. Edit both in the same commit.

## Spacemarches (the tabletop layer)

| Document | What it holds |
|---|---|
| `spacemarches-meshnet-handoff.md` | **The authority.** Status matrix, then a dated log of every batch (newest last). Read Section 1 first, then the last few checkpoints. |
| `discord-bot.md` | The Discord bot as a surface: how a command is added, the general `/dice` (its engine, its limits, its crit modes, its two divergences from Avrae), and where its open questions live. |
| `mesh-app.md` | The Hex-Bingo Mesh App's site surface: the brief for wiring it to the portal, the tier rename to EP's sector-surveillance colours (Green → Orange → Red → White), XP → single-digit REZ, and every build decision **D1–D23** — public build, the shared board, the seed/deploys D6 correction, editing a board after it exists (D11 stewards, D12 archive) with labels that fit their hex (D13), the cell's own **name** `<Tier>-<Letter>` (D14), tiers **placed** corners-first rather than sprayed (D15/D18), `Unassigned` for a cell with no content (D16) and a cap of **5** (D17); §15 then reopens the label contract — every line used before a cut (D19) and a **2px measured buffer** computed from the selector's own descent (D20); §16 makes difficulty a **layer over cells** rather than only a ring law, with **Hotspot Elites** planting White pockets on inner ground that propagate outward (D21); §17 writes the rule for what an **empty tile shows** (a checkered border, a band inherited from the highest filled neighbour, grey where nothing filled touches — F1–F4 answered, **D22**, built in §17.9) and §18 lifts the label cap to the **cell's own line ceiling** (D23). §12 and §13.8 record what the builds settled against §10's and §13's plans, §15.7, §16, §17.9 and §18.6 are the as-builts, and §13 opens Q18/Q19 while the roadmap opens Q20–Q26. §19 reverses the resize re-deal (D24), §20 makes an added cell **undefined** and its shown difficulty a **gradient** (D25), §21.6 is the **curation surface** (D26) and §22.12 the **difficulty grid** as one parameterised pipeline (D27) — the last two are 2026-12-10i, with §22.5/§22.6 annotated where the shipped spec turned out not to be the briefed one. §23 is the **submission rail** brief (2026-12-10j, **D28–D32** and **Q31–Q34**): a player charts an empty node — a library selection *or* written fresh, with a reason for the tier — and a player documents their own mark with a Discord message, rendered as an archive card; §23.8 is the as-built, including the three calls the brief left open (evidence accepted as written, the capture text required, ratings advisory). §24 is the brief written from the user's report of 2026-12-10k (**D33–D36**): the display gradient's step-down moves one ring out (a cell touching a White is White ground), the ring profiles are to be born as a **gradient from placed seeds** rather than the D27 lattice — with **adjacency measured as the promise** (26% of adjacent pairs share a band today, 44 three-band jumps; the elite profile's 57% / 0 shows what is reachable) — the elites' randomness becoming *placement* rather than per-cell rolls, and the rail reused as the **content door** for user-submitted compendium/dossier entries through the CSV lane's own writers. §52 generalises that rail past a single entry into the **foreign-corpus submission flow** — one flow for a bingo suggestion, a homebrew entry and a third-party corpus, with three states and checks as records against an open proposal (D36a–c, 2026-12-14). §53 then closes a defect the user reported against the *existing* MeshNet app: its type tag (`i_`, `m_`, `h_`) reached a character's name and its hub address, because the API trusted `character_name` from the request body and the decoder's dict branch never stripped the tag — the document keeps its tags, a name never does (**D71**, 2026-12-14). §54 then puts the authority on Django rather than on MeshNet’s schema — a sheet is compendium references plus custom fields, populated from four sources (lifepath, pointbuy, import, hand-submitted), with the blocks demoted to a wire format, and the three questions it opens (**D72**, 2026-12-14), and §55 is its first slice as built: the rows link by `SET_NULL` to the compendium and add to what the document said rather than replacing it, resolution is exact-or-nothing, and the round-trip pin found two bugs that reading had not; §56 is slice 2a — the rows hang off a `Sheet`, one per *character* rather than per dossier, which holds what a row cannot (the document's `remainder`, the sheet's source and its revision marker), and whose round-trip-through-the-database pin found that a written sheet leaves a stale reverse cache on the character (`_state.fields_cache`), so a reader trusting `character.sheet` reads a sheet that is no longer the character's. |
| `agent-handoff-2026-12-09.md` | **A working handoff for a cold start** (written at `68b4a19`): repo state and refs, the test baselines, the two things to build next (**D26** the curation surface and **D27** the difficulty grid — *both landed 2026-12-10i; the file is a snapshot and says so at §4*), the other open work, ten house rules that bit during that session, and the user's own words on the reports. A map, not an authority — check it against the code. |
| `meshapp-roadmap.md` | **The plan.** The conversation of 2026-12-10 that set it (quoted), what it adds to what exists, the slices **S1–S5** in order (a difficulty layer with elite hotspots, then the charting loop, the tile clock, Scavenger evidence, rep networks), the questions it opens as **Q20–Q26** in `mesh-app.md`'s register, and the brief for S1 — which is **built** (D21, `mesh-app.md` §16), and S2's **propose step** is now built too (D28–D31, the submission rail — `mesh-app.md` §23). Not a schedule: the rest of S2–S5 are intentions. |
| `hex-bingo-handoff.md` | The Hex-Bingo / Simulspace Mesh App handoff: models, engine, renderers, Discord `/bingo`, the web canvas — then the dated build record **§8–§21** (§19 the difficulty grid, D27; §20 the curation surface, D26 — both 2026-12-10i; §21 the submission rail, D28–D31 — 2026-12-10j) (public wiring, the shared board, `--create-only` on all five seeds, editing a board after it exists + labels that fit, the cell selector / tier placement / radius-5 cap, the label that fills its cell with the sign-in door it was missing, the difficulty layer with its Hotspot Elites, the label cap lifted to the cell's own line ceiling, and what a cell shows when it holds nothing) with file paths, test counts and commits. Brief and decisions live in `mesh-app.md`. |
| `ep2-content-model.md` | **Content structure, planned.** Composed things (a morph that has ware and traits), shared baselines (all robots carry the same payload), a bot's statbook and its shell (two packs, no stored link), and the pass-on-pass record (forks). What exists and resolves today (9 of 9 uids), what the corpus cannot support, decisions **CM1–CM8**, and the smallest first slice. |
| `ep2-content-import.md` | **Content ingestion.** The two lanes (the lossless fixture/JSON pack lane and the new **CSV a human can edit**), the template's columns and how each maps onto a key the pack payloads already use, decisions **C1–C9** (whole-file validation, one transaction, key namespacing instead of a second `source` vocabulary), open **Q1–Q5**, the refusal report's promises, the as-built record for both doors (`manage.py import_ep2_csv` and the Storyteller upload on a pack page), and the six mistakes made while building it. |
| `sheet-lifecycle-model.md` | The core model: **source → sheet → narration**; store a whole document with a revision marker; timeline, forks and throughline hang off versioned documents; scenarios are their own records; anchors are rows. **Corrected 2026-12-14:** the bucket is the *dossier*, not the character — a character is one kind of tracked entity. **D72 the same day:** the document stops being the record — a sheet is compendium references plus custom fields, from four sources; the brief is `mesh-app.md` §54. |
| `play-layer.md` | Situations, the cast, who reads a roll, and the access ladder. **Numbered open design questions live at the end.** |
| `timeline-read-path.md` | Reading a character's retained sheet states and its anchors back out as lines — what existed, what was missing, and what the pass built (states + notes on one rail). |
| `scenario-instrument.md` | **The next phase, prepared:** Q6 — the scenario as an instrument. What a scenario is in the settled model, what exists (a situation, its cast, its rolls, the roller), what is missing (a wrap nothing ever performs, no order, no narrative content, no driver), and the decisions to settle first. |
| [scenario-engine-model.md](scenario-engine-model.md) | The scenario engine brief: vault → rows → controls → ledger → Muse, and the handoff contract (decisions N1–N10) |
| [sheet-and-roll-flow.md](sheet-and-roll-flow.md) | The brief for the server-side sheet and the rolling flow: what the sheet holds, the reader written for rolls that nothing calls, the MeshNet feedback triaged (A–G), decisions S1–S9, and the first slice — a roll names its source. |
| `roll-model.md` | The rules, and the source study of `Bubz43/ep2e`: the percentile die, criticals, pools, the modifier vocabulary, the flow we agreed on, and what is ported. |
| `hub-page-plan.md` | One authoritative surface per character: the hub's flow, the instruments, and the doors between pages. |
| `spacemarches-dossier-bucket-spec.md` | The bucket console: dossiers, entitlements, the clearance ladder. Section 7 (2026-12-14) is the brief that makes the dossier the **tracked entity** and a character one *kind* of it (BD1–BD4). |
| `ep2e-lifepath-character-creation.md` | Life-path sheets and the intake that produces them. |
| `meshnet-source-survey.md` | What the vendored MeshNet bundle contains, and which parts we embed. |
| `meshnet-embed-contract.md` | The seam: the two mounts, the document's shape, the drifts that broke it, and the tests that hold it. |
| `sheet-engine-survey.md` | The sheet engine, read off three sources: **Foundry VTT** fundamentals (compendium packs, actor sheets, items, actor data), the **EP2e** system for Foundry, and **Bubz MeshNet** as the rewrite. Answers `play-layer.md` Q10–Q19; includes a licence discrepancy to settle before embedding more. |

## Deadletter Mail (the letters app)

⚠️ Its **"participant"** is a mail participant (a recipient, an approved writer). Spacemarches'
**participant** is a tabletop cast member. The two docs below are about letters only.

| Document | What it holds |
|---|---|
| `participant-roadmap.md` | The letters app's sequence (B2, A2, C…) and its invariants. |
| `participant-privacy.md` | The audience contract for requests, bodies and media; the policy module. |

## Validation and operations

| Document | What it holds |
|---|---|
| `production-readiness.md` | The production-readiness track as a whole. |
| `account-layout-validation.md`, `account-schema-validation.md` | Accounts: layout, schema. |
| `auth-surface.md`, `registration-validation.md`, `password-reset-validation.md` | The sign-in surface (one registration door, the Discord door, the canvas link), the retired letters registration batch, password reset. |
| `email-contact-validation.md`, `email-metadata-correction.md` | Email contact flow and metadata. |
| `domain-foundation-validation.md`, `domain-access-transition.md` | Custom domain: foundation, then access. |
| `source-audit-validation.md`, `source-backfill-validation.md` | Source audit, and the backfill. |
| `traffic-hardening-validation.md` | Traffic hardening. |
| `misago-oauth-setup.md` | Misago SSO through `django-oauth-toolkit`. |
| `reputation-backlog.md` | The **Deadletter letters** reputation backlog (deferred). Not Spacemarches rep — that is `meshapp-roadmap.md` §3 S5. |
| `ec2-deployment-guide.md` | Deploying. **`deploy.sh` lives outside the checkout** — new lines are copied by hand. |
