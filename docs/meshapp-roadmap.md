# The Mesh App roadmap — what A-Wiz plans next

**Recorded:** 2026-12-10, from a conversation in the user's own Discord (§1).
**Status:** a forward plan. **S1** (§4, difficulty map layers) is **built** — landed 2026-12-10 as
D21, recorded in `docs/mesh-app.md` §16 and `docs/hex-bingo-handoff.md` §14, with the two places
where the build corrected this brief (§4.4) written down there; everything else here is a recorded
intention with the questions it opens numbered **Q20+** — the
same register as `docs/mesh-app.md` (which runs to Q19), because the numbers are what commits cite
and they have to survive in one sequence. Nothing here is a promise of a date.

Where to read what: briefs and decisions are `docs/mesh-app.md` (§14 already briefs *charting a hex*
— player-written tile content and the rep for getting its difficulty wrong — and §§8, 11 and 14.5
hold Q1–Q19); the dated build record is `docs/hex-bingo-handoff.md`; this document is the plan and
the conversation it came from.

---

## 1. Provenance — the conversation, quoted

Quoted as received, 2026-12-10 (times as posted; the discussing parties are the user's community).
It is the **input**, not a specification: §2 checks each claim against the code rather than
assuming it, and the ideas that need a schema are recorded as questions, not built from the prose.

> **Armok: God of Blood** — 00:32 · *Do we check it off for this server too?*
> **uwtartarus** — 00:34 · *hell ye, my b.s. is still on the list 😆*
> **Armok: God of Blood** — 00:34 · *Everyone talks about drinkable cheeseburger and no one talks
> about shrink-wrapped bonsai tree*
>
> **A-Wiz | Architect of Narratives** — 00:45 · *Hmm... I think my goal will be to robustly improve
> the bingo engine, and curate our items. And then generate a Server 2027 Bingo shared card on New
> Years? Gives us some time to tweak the 'Random Bullshit Go'!*
> **NightWatch** — 01:02 · *and then A-Wiz improves the Bingo engine into hard takeoff and that's
> how we get the Fall*
> **A-Wiz** — 01:04 · *Who are you? I AM THE ONCOMING DARKNESS, I AM THE DECENT INTO THE NIGHT, I AM
> THE FLEETING LIGHT ACROSS YOUR SKY.... I. AM. MESHAPP:BINGO*
> **Rambling Hominid** — 01:08 · *What is Adamjury - SlightSmile?*
> **A-Wiz** — 01:11 · *Adam uses the 🙂 emoji semi-frequently, although - potentially much less now
> that he's not at Posthuman!*
> **Rambling Hominid** — 01:12 · *AH, roger dodger! Only one I didn't quite get that didn't seem
> like an in-joke!*
> **A-Wiz** — 01:18 · *(It's why I put it at whitezone difficulty now :mew_ayyyy:)*
>
> **A-Wiz** — 02:46 · *Soooo.... peels back curtain and reveals.... a roadmap*
>
> *I want to implement rep networks on Spacemarches. And try to create a couple games that
> represent/graph distributed network algorithms.*
>
> *For Bingo - my long term goal is make it so 'user submission' is an active part of the game.
> Where, if you get to the 'frontier' of the board, you start to be able to 'submit' bingo tiles.
> And then they get a {duration} amount of time where people can discuss, comment, +/- rep,
> determine difficulty. If you charted something original, and at difficulty of the frontier you're
> tracking (once the {duration} closes) - you chart forward, and get 'Frontier' Rep.*
>
> *And since I'm developing a bingo for our discord - I'm going to allow user-submission of discord
> hyperlinks. Where you could scroll back on a specific bingo 'scoring catalogue' - and use it as a
> way to review the conversations of the community.*
>
> *Potentially even implement a 'Scavenger' mode, where you search the discord - and submit direct
> links/message ID's to 'confirm' a bingo entry. Where to score, you've got to document it as well
> against deletion.*
>
> *My pitch is:*
>
> *If a tile is 'empty', 'unassigned', blank, undeveloped, etc etc - the tile is 'normal'. You can
> interact with it {depending on activity, may require a 'resource' a 'favor' a 'suggestion'(bingo),
> etc.} This puts it on a timer. The more recent the interaction to when the timer was started, the
> more it alters the outcome. Then, those tiles have different state timers. For example, a frontier
> tile (when charted) gets a 48 hour timer to lock in difficulty place. If enough people interact
> with it, (should be custom per tier) - it can start new timers (triggered on number of
> interactions). Things such as "Timer until locks in place", or "Timer till difficulty locks." or
> "Timer until reputation changes lock", or "Increased in difficulty due to timer-since-last-solve"*
>
> *I've be really bored recently - and spinning for an art to do. And Spacemarches is my new
> Fixation - this means the roleplay, system, and website is getting all of my thoughts.... and also
> all of my flitting development ideas. And since I basically render all of my art on a Hexagon grid
> - I've already been thinking about the Simulspace Canvases, and how I wanted to do a TQZ/EQZ
> hexcrawl. So all the work going into Bingo is creating the core 'exploration' engine for Simulspace
> enviroments.*
>
> **A-Wiz** — 03:15 · *Eclipse Phase MeshApp: Bingo — Variant: Hex — Title: Eclipse Phase Discord
> Bingo: 2026 Testing — Link: https://spacemarches.space/spacemarches/hex/CEN2B5/*
>
> **A-Wiz** — 03:53 · *Some current mesh apps on my mind: Reputation · Exploit (node based hacking
> visualization) · SmartTarget (visualizing smart ballistics & trajectories, in the style of
> fallout-adjacent style probabilities.*
>
> **A-Wiz** — 03:58 · *Also, notes for tomorrow: Bingo difficulties need to scale from outer edge,
> but also allow inner territory to be more open in scope. Im going to create a couple different
> difficult map layers. I already want an option that picks 'hotspots' (with a set difficulty - like
> 'elites'), and then propogates the difficulty-boundry edge from that. if Im tracking user-scoring.
> Some bingo challenges should be rescorable, but with different entry/occurance submissions. System
> Precept: If I have duplicates where one is single occurance, and one is rescorable. The rescorable
> one should be a higher difficulty. potential bug, testfor: avoiding the single scorable until you
> get the repeatable one. Solution: allow, at 1/2 rep (technically accurate, but not unique).*

---

## 2. What the notes add, checked against the code

### 2.1 What already exists (verified 2026-12-10)

- **A tile can be written into by hand, in every mode** — `hex_edit_service.update_tile` takes
  `custom_title`, `custom_body_md`, `target_difficulty` and `state`, gated by
  `hex_access.is_storyteller` (D11). Authored tile content is built; *players* supplying it is not
  (`docs/mesh-app.md` §14.1).
- **The catalogue is a fixed shape.** `HexChallengeItem` (category, `difficulty` = its tier and so
  its REZ, `is_active`) is the only kind of challenge a board can place; `_pick_challenge`/
  `allocate_challenges` only ever place those.
- **A currency exists and only goes up.** REZ accrues per claimed tile through
  `PlayerCategoryProgress` and `HexBingo`; nothing anywhere decrements it. Rep must be a second book
  (§14.4 P2) — one counter cannot be both "you keep the experience" and "you lose the reputation".
- **Boards are shared or contested, and both are append-only where it matters** (`HexTileClaim`,
  `HexBingo`, migration `0027`; retract-then-re-mark cannot farm REZ).
- **The difficulty law is a ring.** `hex_engine.map_ring_to_difficulty(ring, radius, profile)` maps a
  ring index to a tier 1–4 with two profiles, `outward` and `inward`
  (`HexSession.RING_PROFILE_CHOICES`), and every board is built by it
  (`create_hex_session`, `resize_grid`). There is no per-cell law, no hotspots, and no storage for a
  layer that is not a ring.
- **The bot reads Discord; the board does not.** `run_discord_bot.py` renders and `/bingo start|
  join|mark`s a session, and `services/discord_bingo.py` posts the board as a message — so the
  Discord link between a board and a conversation is *outbound* (the board posts there). Nothing
  stores a Discord message id as *evidence of an entry*; `discord_message_id` on `HexSession` is the
  board's own announcement.

### 2.2 Questions already on the register, and how the notes lean

`docs/mesh-app.md` §14 asked these before the notes; the notes point at an answer without deciding
it. The user decides.

| Question | §14's options | What the notes say |
| --- | --- | --- |
| **Q13 — who may chart?** | (a) any participant, (b) any signed-in user, (c) players on tiles they have *reached* | **"if you get to the 'frontier' of the board, you start to be able to 'submit'"** — reads as **(c)**, with "reached" to be defined (adjacent to something claimed, or the outer ring?). |
| **Q14 — who judges, how many voices?** | (a) Storyteller decides, rating is advisory, (b) threshold of raters, Storyteller breaks ties, (c) community decides | **"a {duration} amount of time where people can discuss, comment, +/- rep, determine difficulty"** — a window of voices, so nearer (b) than (a); nothing yet on who breaks a tie. |
| **Q15 — when is rep charged?** | (a) at judgement, (b) in a rating window and never again, (c) both | **(b) then locked**: the window "determines difficulty", the difficulty "locks", and *then* you "chart forward and get Frontier Rep". |
| **Q16 — what a charted tile is worth** | (a) the charted tier decides, (b) flat award + author bonus, (c) author earns rep, tile pays normal REZ | Unchanged by the notes; "Frontier Rep" suggests the author earns **rep** (c) and that the rep has a *kind* — Frontier, not generic. |
| **Q17 — the first version's surface** | (a) Storyteller-only by hand, (b) a propose form judged by the Storyteller, (c) the full loop | Unchanged: still the engineer's call with the user, and still not this slice. |

### 2.3 What is genuinely new in the notes

1. **Frontier as a *place*.** Submission is not open to everyone (Q13): it opens at the board's
   frontier, and progress that way earns a named kind of rep ("Frontier Rep"). The engine has no
   notion of a frontier — the outer ring is where the hardest tiers are, but "reached" is a
   property of a *player*, and player progress today is claims and bingos, never a position.
2. **The submission window.** A charted tile is provisional for a {duration} — during which people
   discuss, comment, rate and argue — and then its difficulty **locks**.
3. **The tile's own clock.** A tile has states and *timers*: an interaction puts it on a timer; the
   recency of an interaction "alters the outcome"; a charted frontier tile gets a 48-hour timer to
   lock its difficulty; enough interactions start *more* timers ("timer until locks in place",
   "timer till difficulty locks", "timer until reputation changes lock", "increased in difficulty
   due to timer-since-last-solve"). This is a state machine over a tile, driven by a clock — the
   biggest single item in the notes and the one with no data behind it at all.
4. **Scavenger mode, and evidence against deletion.** A bingo entry may be *confirmed* by a
   submitted Discord link or message id, and to score you must "document it as well against
   deletion" — i.e. the archive of a conversation is part of the record, not a convenience.
5. **Difficulty map layers, with hotspots.** Difficulties scale from the outer edge (the ring law),
   but the *inner* territory should be able to be more open in scope, and a layer should be able to
   plant **hotspots** — cells with a set difficulty, "like elites" — and **propagate the difficulty
   boundary outward from them**. This is the slice in §4.
6. **A curation precept about duplicates.** Where the catalogue holds two items for one thing — one
   that happens once, one that is rescorable on a different occurrence — **the rescorable one must
   be the harder**. The stated hole: a player could dodge the single-occurrence item until they
   meet the repeatable one. The proposed closure is a rep nuance ("allow, at 1/2 rep (technically
   accurate, but not unique)") — see Q24.
7. **Rep networks** on Spacemarches, more mesh apps (Reputation, Exploit, SmartTarget) and "a couple
   games that represent/graph distributed network algorithms" — intentions, one line each, no design
   (Q25/Q26).
8. **The engine is the point.** "All the work going into Bingo is creating the core 'exploration'
   engine for Simulspace enviroments" — the hex engine is not only a bingo board; a TQZ/EQZ
   hexcrawl for the Simulspace canvases is the target. That is the reason to do this work in
   `hex_engine` as *laws over cells* rather than in the bingo view.

### 2.4 What the data does not support (recorded, not faked)

- **No occurrences.** `HexChallengeItem` has no field saying whether a challenge can be scored once
  or repeatedly, so the duplicate precept cannot be enforced or even checked today (Q24).
- **No rep.** No row anywhere holds a rep delta, so "Frontier Rep", "±rep" in a window and "rep
  changes lock" have nothing to write to (§14.4 P2 is the unbuilt shape).
- **No clock.** Nothing schedules or bounds a tile's state over time (a `Cell`/`Timer` row, a
  management command, and what "expired" means to a reader are all unbuilt). Q21.
- **No frontier.** Player progress is claims and bingos; there is no "position" for a player, so
  "you reached the frontier" cannot be asked yet.
- **No evidence link.** Nothing joins a bingo entry to a Discord message; the bot posts to Discord
  and forgets the id (`HexSession.discord_message_id` is the board's own announcement).
- **No hotspot storage.** A layer is stored as its *name* (`ring_profile`); there is no field for
  hotspots, so S1 derives them (see §4.3).

### 2.5 The questions this opens (Q20–Q26)

One entry per number, options and who decides, never two numbers for one question — `mesh-app.md`
holds Q1–Q19 and these continue that register, because the numbers are what commits cite and they
have to survive in one sequence. A closed entry keeps its number and records the decision and the
date.

- **Q20 — what a submission window *is*.** The notes: a charted tile gets "a {duration} amount of
  time where people can discuss, comment, +/- rep, determine difficulty", and the difficulty locks
  when it closes. (a) a fixed duration per tier, held by the board or by the tier table;
  (b) a duration the Storyteller sets on the board when the chart is proposed; (c) no clock at all —
  the window closes when the Storyteller judges, and "48 hours" is a default rather than a rule;
  (d) a duration *and* a minimum number of voices, whichever comes last (which is what "not enough
  voices yet" needs, §14.3). *Decided by the user.*
- **Q21 — the tile's clock.** Which timers exist, who starts one, what expiry does, and what "the
  more recent the interaction to when the timer was started, the more it alters the outcome"
  actually computes. The notes name four: *until it locks in place*, *until difficulty locks*,
  *until reputation changes lock*, and *increased difficulty since the last solve*. (a) one generic
  timer whose duration comes from the tier, with the four readings derived at read time;
  (b) four timer kinds, each with its own row; (c) interactions scored by recency into one number
  per tile, with thresholds rather than clocks. *Decided by the user;* the engineer proposes shapes
  once Q17's first surface is chosen, because a clock needs something to count.
- **Q22 — what confirms an entry, and what survives deletion.** The notes: user-submitted Discord
  links and message ids confirm a bingo entry, the board becomes a "scoring catalogue" you can
  scroll back through, and "to score, you've got to document it as well against deletion".
  (a) evidence is a stored row — the link, who submitted it, who confirmed it, and the message's
  own text captured at capture time (nh3-sanitised, like every other markdown path) so a deleted
  message cannot unscore it; (b) the link alone, resolved live by the bot, accepting that a delete
  or a channel tidy-up takes the point back — which contradicts "against deletion"; (c) the link
  plus the bot's own snapshot of the message, verified against the message id at confirmation and
  then independent of it. Also open: whether the *board* reads Discord at all, or only the bot does
  on its behalf (today the bot reads and the board does not, §2.1). *Decided by the user.*
- **Q23 — are hotspots derived or placed?** (a) derived from the board's own code, which is what S1
  built: no field, no editor, and a resize re-derives the layer; (b) hand-placed by the builder on
  the grid (a `hotspots` field and a click-the-cells editor, and a rule for a hotspot the grid
  shrinks past); (c) both, with a placed layer overriding a derived one. *Decided by the user.*
- **Q24 — the duplicate precept.** "If I have duplicates where one is single occurance, and one is
  rescorable. The rescorable one should be a higher difficulty", with the stated hole (dodging the
  single-occurrence item until the repeatable one is met) closed by "allow, at 1/2 rep (technically
  accurate, but not unique)". This needs data `HexChallengeItem` does not have (§2.4): whether a
  challenge is scored once or repeatedly, and by what — a second occurrence is a different entry.
  (a) add the field and *enforce* the ordering when the catalogue is seeded or curated (refusing a
  pair that breaks it); (b) add the field and only **report** a pair that breaks it, leaving the
  call to the user; (c) no field — the precept stays editorial, in the user's own curation pass.
  *Decided by the user;* the field's shape is the engineer's proposal once they choose. The rep
  nuance itself belongs with Q15/Q16 (a 1/2-rep reading needs the second book to exist).
- **Q25 — rep networks on Spacemarches.** What a *network* is here — in Eclipse Phase's fiction a
  network is something a character belongs to and has standing in — as against the per-tile rep
  §14.4 P2 proposes and against Deadletter's own deferred `docs/reputation-backlog.md`, which is a
  different product's reputation and must not be conflated with this one. (a) a network model
  (membership + standing) that rep events feed; (b) one rep ledger with a `network` tag on each
  event; (c) defer until S2's `RepEvent` exists and read the networks off it. *Decided by the user.*
- **Q26 — the other mesh apps, and "a couple games that represent/graph distributed network
  algorithms".** Recorded as intentions with one line each — **Reputation**, **Exploit** (a node-based
  hacking visualisation, which is exactly a distributed-network-algorithm game), **SmartTarget**
  (smart-ballistics trajectories with fallout-adjacent probability reading) — plus the general want
  for games that graph distributed algorithms. The spatial ones are the hex engine's own substrate
  (the notes' point that bingo work is the Simulspace exploration engine, §2.3 item 8). No design,
  no data, no slice number yet. *Scope decided by the user.*

---

## 3. The plan, in slices

Order is a suggestion, not a promise; the notes' own first want (the engine's difficulty layers) is
S1 because it is the only item that needs no new user-facing concept to be useful.

| # | Slice | What it needs | State |
| --- | --- | --- | --- |
| **S1** | **Difficulty map layers: elites that propagate outward** | `hex_engine` per-cell laws + a third `ring_profile` + a migration for the choice labels; no new tables | **built 2026-12-10 (D21)** — brief §4, build `mesh-app.md` §16 |
| S2 | The charting loop: propose → window → lock → rep | `HexTileSubmission` + `RepEvent` (§14.4 P1/P2) + a frontier definition (Q13) + the window (Q20) | **propose built 2026-12-10j (D28–D31)** — the submission rail: a player charts an empty node (library selection *or* written fresh, with a reason for the tier), the Storyteller accepts or refuses it, refusal writes nothing, rating is advisory (Q31). Model + migration `0030_hex_submission_rail`, `services/hex_submission_service.py`, `GET|POST /api/hex/<code>/submissions/`, the rail on the board page. Brief/as-built `mesh-app.md` §23; record `hex-bingo-handoff.md` §21. **Still owed for the rest of S2:** the window (Q20), lock, rep (Q15/Q16) and the frontier (Q13, now also Q33) — and **S4 partly exists**: documenting a mark already stores a Discord link/message id/capture (`captured_from='pasted'`), while the bot-side capture, the scoring catalogue and the deletion story (Q22) remain S4's. A resized board's added ring is still the **undefined ground** this loop fills (D25, 2026-12-09). |
| S3 | The tile clock | a timer row, a sweeper command, and every sentence the page says about a tile that is waiting (Q21) | new; no data |
| S4 | Scavenger mode and evidence | a Discord evidence row (link/message id, who confirmed it), a scoring catalogue surface, and the deletion story (Q22) | new; no data |
| S5 | Rep networks on Spacemarches | a network membership + standing model, deliberately separate from per-tile rep and from Deadletter's `reputation-backlog.md` (Q25) | new; no design |
| — | **Curation pass** (the user's own work) | the duplicate precept as a check over the catalogue; the 2026–27 item list | Q24; the user owns the content |
| — | **Milestone: a Server 2027 Bingo shared card on New Year** | nothing new: `bingo_standard` is a shared board (`SHARED_MODES`), the seeds can load a card with `--create-only`, and the 2026 testing board is live at `/spacemarches/hex/CEN2B5/` | content |

---

## 4. S1 brief — difficulty map layers: an elite pocket that propagates outward

### 4.1 What exists (verified against the code, 2026-12-10)

> **Two of the lines below are no longer true, and D27 is why** (2026-12-10i):
> `map_ring_to_difficulty` is **not** "the only law" for a ring profile any more — creation reads the
> **difficulty grid** (`hex_engine.GridSpec` + `generate_bands`), and the ring law stays alive as the
> hotspot layer's base and as a pinned table (D27f). And `resize_grid` **does not** re-read every tier:
> since D24 a resize is additive and re-deals nothing, and since D25 it reads no layer at all. The
> section is kept as the measurement it was; **Q23** (derived or placed hotspots) is now the question
> of whether a hotspot pocket should sit on the grid's base instead of the ring law's.

- `HexSession.ring_profile` — `CharField(max_length=16, choices=RING_PROFILE_CHOICES)`, two values,
  `outward` and `inward`, with the ring law as their label text; `hex_views.PROFILE_KEYS` and the
  builder's `<select>` are both read from those choices (`hex_views.py:53,327`), so a third value
  becomes reachable with no view change.
- `hex_engine.map_ring_to_difficulty(ring, radius, profile)` — the only law: normalise the ring by
  the radius, then four thresholds. Called by `create_hex_session` (line 375) and three times by
  `resize_grid` (470, 478, 495); pinned by `test_hex_bingo.MapRingTests`,
  `test_hex_edit.py:248` and `test_hex_layout.py:361`.
- `hex_layout.generate_axial_coords(radius)`, `hex_ring(q, r)` and `hex_engine._hex_distance(a, b)`
  are the geometry the law has to work with; `MAX_GRID_RADIUS = 5` (91 cells) bounds it.
- `resize_grid` re-reads **every** tier when the radius changes (documented: the ring law normalises
  by the current radius) and counts the ones that moved in `retiered`; a marked tile or a hand-titled
  one is frozen and keeps its challenge's tier (Q8).
- The canvas meta strip renders the profile as a **binary** `{% if session.ring_profile == 'inward'
  %}Inward{% else %}Outward{% endif %}` (`simulspace_hex.html:116`) — a third value would print as
  "Outward" on the page, which is a lie rather than a gap.

### 4.2 What is missing precisely

1. **A law that is not a ring.** The mapping takes a *ring index*; a hotspot layer's difficulty is a
   property of a *cell* (its distance to the nearest elite), so the engine needs one entry point
   that answers "what tier is this cell" for every profile, and the ring law becomes one branch of
   it.
2. **A third profile a reader can choose**, with a label the canvas and the builder can print.
3. **A label that is short enough to be a label.** The existing choices carry prose ("Outward
   Frontier (Ring 0 = Tier 1 -> Outer = Tier 3/4)") and the canvas papered over that with the binary
   above. One source of truth for the name is wanted: the choices' labels become short, the prose
   moves to `help_text`.
4. **The canvas chip, fixed to read the display name** instead of guessing between two.
5. **The Discord `/bingo start` choices** (hardcoded, two profiles) — the third profile should be
   offerable there too, or the surfaces disagree about what a board can be.

### 4.3 What the data does not support

**Hand-placed hotspots.** No field stores a cell's hotspot flag or its tier, and adding one means a
migration, an editor for the builder, and a rule for what happens to a hotspot when the grid shrinks
past it. So S1 **derives** the elites from the session's own code (`HexSession.code` — unique,
already stored, no new field): a layer is a pure function of `(cells, radius, profile, seed)`, which
also means a resize re-derives it and the report's `retiered` tells the truth about what moved. A
deliberate, curated hotspot (and the "a couple different map layers" the notes want beyond this one)
is **Q23**.

### 4.4 The rule

- **The layer is one function over cells.** `layer_tiers(cells, *, radius, profile, seed)` returns
  `{cell: tier}` for the whole board in one pass, and `layer_tier(cell, ...)` answers for one cell.
  For `outward`/`inward` it returns exactly what `map_ring_to_difficulty` returns today (a table
  test pins that, so adding a profile cannot move an existing board's bands). `map_ring_to_difficulty`
  stays as the ring law it is, and is documented as the branch, not the whole.
- **Elites are cells; the boundary propagates outward from them.** With `profile="hotspot"`:
  `hotspot_count(radius) = max(1, radius // 2)` cells are drawn (seeded by
  `f"{code}:hotspots:{radius}"`, chosen from `hotspot_ground(radius)` — the board's **inner half** —
  and kept at least two steps apart, so two elites are two pockets rather than one blob) and each is
  set to `HOTSPOT_TIER = 4` (White — "a set difficulty, like 'elites'"). Every other cell's tier is
  `max(ring_tier, HOTSPOT_TIER − steps_to_nearest_elite)`: concentric difficulty rings around each
  pocket, so the interior gains hard ground without the outer edge losing its scaling.
  **The brief said "inside the outer ring" and the build changed it to the inner half** — measured,
  elites on ring 4 of an R5 board sit where the ring law already says White and the layer moved only
  10 of 91 cells; the inner half is where the ring law says the ground is easy, which is what makes a
  pocket a pocket (13 of 91 cells harder at R5 with seed `SEED`, and the ring law's seven Green cells
  absorbed on *that* board — the law is "never easier than the ring law", not "no Green", which the
  browser check corrected). Reason and measurement: `docs/mesh-app.md` §16.1.
- **One walk, bounded.** The distance is `_hex_distance` over a board of at most 91 cells against at
  most 2 hotspots at R5 — no cycle risk, no unbounded read; the generator shuffles the sorted
  candidate list under the seed and keeps its pockets at least two steps apart, so the same code
  always yields the same board.

### 4.5 Decisions (D21, 2026-12-10, engineer's call within the notes' intent — the user may overturn)

- **D21 — a difficulty *layer* is a per-cell law, and the ring is one layer.** `layer_tiers` is the
  single entry point for "what tier is this cell"; `map_ring_to_difficulty` is the ring branch of it.
  The third profile, `hotspot` (label **Hotspot Elites**), derives its elites from the session code
  and propagates a difficulty boundary outward from each, taking the **maximum** of the ring law and
  the hotspot law so the edge keeps scaling and the interior gains pockets (the pockets are planted
  on inner ground, at least two steps apart — §4.4). A layer that cannot be derived from the board
  would need storage and an editor, and is not this slice (Q23).
- **D21a — the choice labels are the short names.** `RING_PROFILE_CHOICES` becomes
  `Outward Frontier` / `Inward Core Breach` / `Hotspot Elites`, with the old prose moved to the
  field's `help_text`. The canvas chip prints `get_ring_profile_display()` (one source), and the
  builder's `<select>` prints the same names.
- **D21b — the Discord `/bingo start` command offers all three**, with its own one-line descriptions
  (Discord is its own surface; the *values* are the model's).

### 4.6 Non-goals for this pass

No hand-placed hotspots or layer editor (Q23), no "more open in scope" rule beyond the hotspot
pockets, no change to the four tiers, the thresholds, the placement rule for items (D15/D18), the
selector ids (D14) or the `Unassigned` contract (D16), and nothing at all from §2.3's items 1–4
(the frontier, the window, the clock, evidence).

### 4.7 What will pin it

- `layer_tiers` for `outward`/`inward` equals `map_ring_to_difficulty` at R1–R5, cell for cell (the
  table test that makes the refactor safe).
- A hotspot board has exactly `max(1, radius // 2)` White cells; each is inside the outer ring and on
  the inner half; no two are adjacent; the tier falls by one per step away from the nearest elite
  until the ring law is higher; and the same session code built twice yields the same board — while a
  different code yields different pockets (so the seed is doing the work, not a constant).
- A resize re-derives the layer from the same code (the ground moves with the radius, so a pocket
  can move) rather than keeping a stale one.
- A cell's tier is never below the ring law's answer (the edge keeps scaling).
- Building a board with `ring_profile="hotspot"` through the builder stores the profile, gives every
  tile a tier, and the canvas prints **Hotspot Elites** in its meta strip.
- An unknown profile is refused by the builder with the reader's own message (`_parse_builder`'s
  existing whitelist), asserted, because the choices are not enforced by the database.

---

## 5. What this document is not

- **Not a commitment to dates.** Only S1 is scoped; the New Year card is a milestone the user set,
  not a schedule.
- **Not a schema.** S2–S5 name their rows only where `mesh-app.md` §14 already proposed them; where a
  shape is missing (the clock, the evidence link, rep networks) the doc says so and stops.
- **Not the record of a build.** When S1 lands, the as-built goes in `docs/mesh-app.md` and the dated
  checkpoint in `docs/hex-bingo-handoff.md`, as every slice before it has.
