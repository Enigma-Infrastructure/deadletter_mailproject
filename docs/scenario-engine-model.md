# The scenario engine: authoring, controls, and the Muse — a brief

**Status: brief, not built (2026-12-06).** No code was changed to write it. Decisions are
numbered **N1–N10**; they do not collide with `play-layer.md`'s Q-entries or with
`scenario-instrument.md` §7's items (this document is referenced from both). House rule holds:
doc before code, and the brief must name what the data does not support.

## 1. The question, as asked

Condensed from the two scoping notes (2026-12-06) and the earlier brief:

* an **obsidian/markdown-styled scenario-path system** — people write modules and scenes,
  stored **decomposed**: "a blown-apart version of a Nano-op"; handed to a game group to
  streamline module details and play (background characters, prompts, and the like);
* **not** a TTRPG LLM: a **"Muse"** whose job is to say *"these other things relate to what is
  going on right now — do you want to combine these narratives?"*;
* specifically for Eclipse Phase: a **database of characters who completed an op**, who can
  then appear as background characters in other people's games — with their other classified
  missions, the antagonists in their background, the caches they might escalate to, and where
  they are willing to cut and run;
* **everything the Muse says is sourceable**: it links the actual document, and the GM can go
  read the scenario notes personally;
* prior art named: **Inform** and **Ludoscope** as "primary rules engine & AI informational-net",
  and Obsidian / Atlas VTT as the authoring and table surface — **corrected while writing
  (2026-12-06): that came from prior infrastructure notes as a *framework* thought, not an
  implementation request.** What it conveys is the pattern — one note per artefact, links as
  edges, content kept decomposed — and no product is required to keep it;
* from the earlier brief: a storyteller **publishes controls** and links them into a
  **situation**, with a **local timeline**, and the whole thing **hands off to the EP
  mechanical engine (TBD)**.

## 2. What exists today — verified this pass (file:line)

| Piece | Where | Note |
|---|---|---|
| Situation, its chain, participant cast, recorded rolls | `spacemarches/models.py`:1308 / :1397 / :1469 | no ordering field; `chain()` bounded 32 |
| Anchors and the character rail | `spacemarches/models.py`:1172–1271 | **no situation FK either direction** — §7.7 unbuilt |
| Sheet states with a revision marker | `spacemarches/models.py`:197 | `UNIQUE(character, revision)` |
| The wrap (the commit) | `services/wrap_service.py` | locks the Situation; writes a `KIND_DEBRIEF` anchor per participant |
| The sole write path for rolls | `services/roll_service.py` | one write path per concern |
| EP rules: ladder, percentile, flip-flop, pools | `services/success_test.py` | pool arithmetic has **no non-test caller** |
| The catalogue | 1791 `Ep2Entry` rows, incl. **16 `successTestModifier`** rows carrying `value` + `selectors` | referenced in Python only by the seeder's category map (`seed_meshnet_data.py`:36) |
| Clearance, asked per row | `services/clearance_service.py` | two spellings of the access rule (`bucket_payload` vs `timeline_event_readable`) |
| A dormant campaign pair | `models.py`:251 `OperationSession` + :277 `FieldAgent` | read only by `selectors.py`:55–75 ← `views.py`:185; **0 rows**; no document mentions them |
| A narrative client in the bundle | `assets/index-_2AospXH.js`, `solo-simulspace-CqQBP-ql.js` | 53 `simulspaces` / 125 `turnTracker` / 21 `SoloSimulspace` hits; mounts `#meshnet-sheet`, `#meshnet-stats` |
| A sync endpoint | `views.api_sync` (`urls.py`:29) | see §4 — it is not a narrative store |
| Dev database | 9 characters | **0** revisions, **0** situations, **0** participants, **0** tests, **0** anchors |

## 3. What is missing, precisely

**(a) the authored content** — nothing turns a module into rows: no scene, beat, prompt, cast or
edge record, and no import path from markdown.

**(b) an op/scenario record** — §7.1 of `scenario-instrument.md` is still open, so "who completed
op X" has nowhere to attach.

**(c) a participation fact** — the wrap writes a debrief anchor per cast member, but nothing
records *character C took part in op O, with outcome Y* as a row another table could query.

**(d) a cursor** — no position in a module, no local clock, no variable bag (`clock_label` exists
on Situation but nothing ticks it).

**(e) a control model** — a published action that declares its own mechanical intent.

**(f) a derivation layer** — the Muse.

**(g) a cross-table projection with the doors intact.**

## 4. What the data does not support (do not build as if it did)

1. **There is no cross-campaign visibility of any kind.** Nothing in the codebase lets table B
   read table A's rows — not a single path. So "Alhedri's other classified missions" cannot be
   answered honestly today. It needs decision **N5** first.
2. `OperationSession.is_public_declassified` and `FieldAgent.clearance_level` *hint* at that
   intent, but the fields are unwritten and unread. They are the shape of a design that never
   happened.
3. **A rail cannot be scoped to an op** (no FK to a situation, §7.7), so "the missions Alhedri
   has been on" has no join key.
4. **`api_sync` stores a client blob, not narrative.** Its docstring: *"hydrating or saving
   mesh-net localStorage state"*; it posts `raw_state` into a slot (`sync_agent_save`) together
   with a `clearance_summary` **supplied by the client**. That is the client handing us a security
   summary and us keeping it. **Traced (2026-12-06):** it *is* read — `selectors.py`:49–68 takes
   `latest_slot.clearance_summary` and falls back to `raw_state.get("unlocked_logs")`, which feeds
   `get_user_spacemarches_summary` (`selectors.py`:55–75 ← `views.py`:185). So the log of ST-only
   openings can arrive from the client and reach the portal summary. Not an AI question — an
   access question: the audit trail is client-writable.
5. The play layer has never run against real data (0 rows in every play table).

## 5. Prior art read: licence, verdict, what we take

| Project | Licence / availability | Verdict |
|---|---|---|
| **Inform 7** — github.com/ganelson/inform | **Artistic License 2.0**; open-sourced April 2022 | **Take the idiom, refuse the VM.** Its separation of a declarative world model from its narration — rules named, with conditions and outcomes — is exactly the driver's shape. But it compiles to Glulx, its world model is rooms/containers/actors rather than EP's aptitude/pool/damage, and running it would be a second rules engine beside the EP one: AGENTS.md's "a second implementation of a decision that already has one". |
| **Ludoscope / PhantomGrammar** | **Neither is publicly available** — the article that recommends them says so | **Cannot be adopted at all.** Take the *idea*: a UI showing which rule could fire and why (Ludoscope is the inspector over PhantomGrammar's rules). That is precisely the debug surface a sourceable Muse needs. |
| **Atlas VTT** — atlas-vtt.dev | **AGPL** | Named as a pattern, not a product (see §1's correction). The licence still governs if it is ever used: **do not vendor its code** — AGPL would reach our repository, so nothing in this repo may depend on it. |
| **Obsidian** | a format, not a dependency | **A pattern, not a request**: one note per artefact, a link is an edge, a vault is just a folder. Markdown (`frontmatter` + `[[wikilinks]]`) remains *one* possible interchange and is still an open decision (**N9**) — no editor is required. |
| **Ink** — github.com/inkle/ink | **MIT** | **Take the shape** — knots, choices with conditions, visit counters, serializable state — **refuse the runtime**: its save-state format is version-locked, so our durability would ride a third party's internals, and Ink computes. |
| **Twine** | open spec (Twine 2 JSON / Twee3) | **Take as an import door only** (passages + links ≡ nodes + edges). Refuse its macro languages: every story format ships its own, and that is a second place arithmetic would happen. |
| **Ren'Py** | mostly MIT; WebAssembly web port | **Refuse.** It owns the event loop, its own Python runtime and its own save/rollback — it cannot be handed off to, because it *is* the authority. |

**Licencing decision, stated before anything is added: nothing licensed is vendored.** Ink, Twine,
Inform and Ludoscope appear here as *vocabulary and prior art only*; the importer, the driver and
the Muse are first-party code. Atlas is AGPL and is deliberately outside the repository.

## 6. The model (proposed)

Five layers, each reusing a house pattern:

1. **The corpus (source)** — a module is a set of notes: scenes, beats, prompts, cast and
   factions, each carrying ids, clearance and authored dates in its metadata, with links as edges.
   The *pattern* is the requirement; whether notes arrive as a folder of files, an in-app editor,
   or an API is **N9** — the vault is not assumed.
2. **Published definition** — an import publishes as rows plus a **revision marker**, exactly as
   a sheet does: the document is the artifact, rows are the index.
3. **Controls** — the storyteller publishes actions. A control is **intent data**:
   `{kind, sources, visibility, label}` — never arithmetic.
4. **The cursor (runtime)** — one per situation: current node, **`tick`** (the local timeline,
   which is what makes "shared clock only inside a tracked scenario" true), a variable bag that
   holds *bound outcomes only*, and a `pending_call` state.
5. **The ledger** — participation rows: character × op × outcome × date, carrying the doors that
   came with the op. This is the "database of characters who completed a scenario", and it is
   the one thing in this brief with **no precedent in the repo**.

Plus the **Muse**: a retriever over rows whose every suggestion is
`{claim, derivation: [row refs], links: [...]}`. No prose that is not a pointer.

## 7. The handoff to the EP engine

Narrow, versioned, and deliberately ignorant of EP:

* a `mechanical_call` node carries `{kind, sources, visibility}`;
* the driver calls the **existing sole write path** (`roll_service.record_test`) — a second one
  is forbidden by AGENTS.md;
* the result returns `{record_id, reading}` and is bound into the cursor's bag **by name**;
* the narrative never receives a number it could have fabricated, and a call that cannot be
  resolved honestly is refused, as the roller already does.

Bind to "a call and a result", not to EP field names — that is what lets the EP engine land later
without a migration of this layer.

## 8. Decisions (N1–N10)

| # | Question | Options | Decider |
|---|---|---|---|
| **N1** | Graph as rows; published definition as revision-stamped rows? | (a) rows + revision (recommended); (b) one JSON document per module | user |
| **N2** | Declarative-only conditions and effects (no expressions)? | (a) yes (recommended — it is what keeps the handoff honest); (b) allow expressions, accept a scripting layer | user |
| **N3** | The scenario record — carried over from §7.1 | (a) `Scenario` model; (b) `Situation.KIND_SCENARIO` + order field; (c) none | user |
| **N4** | Q8's play document — the cursor | (a) its own table shaped like `SheetRevision` (recommended); (b) on the `Situation` row | user |
| **N5** | **Cross-table disclosure — the safety-critical one.** How may table B read A's character? | (a) only rows already public / `is_public_declassified`; (b) an explicit per-op publish or claim by the owning table; (c) a "background dossier" the owner assembles and signs off per use | user |
| **N6** | The participation fact | (a) new slim rows (recommended); (b) revive `OperationSession`/`FieldAgent`; (c) delete the dormant pair, build new | user |
| **N7** | The Muse's authority | (a) retrieve + rank, **citations mandatory** (recommended); (b) generation over cited rows only; (c) free generation | user |
| **N8** | When are the doors asked? | (a) at query time, so a closed row is **absent**, not redacted (recommended); (b) filter afterwards — *unsafe: a ranking leaks by what it omits and in what order* | user |
| **N8b** | Where does any model run? | (a) server-side, over rows the doors already allowed; (b) client-side over a fetched corpus | user |
| **N9** | Authoring — how does content enter? | (a) a file/folder import first (cheapest: no editor to build); (b) in-app authoring first; (c) both behind the same row model. **Not a product commitment to any editor** — the prior notes described a pattern, not an implementation | user |
| **N10** | The canvas | (a) a fourth mount fed by a server-rendered document (recommended, after the ledger); (b) a new client app | user |
| **N11** | Is a census walk a *scenario* (a situation of a kind) or a *census with a cursor*? | (a) the Census gains a cursor and stays itself — least new surface, reuses its own door, review and exports (recommended for candidate 1); (b) a `Situation` is created *from* a census (reuses the play layer's cast and rolls, but duplicates the door); (c) both, and the census is one way to feed a situation | user |
| **N12** | Does an answer become history? | (a) retain every answer as a state, as a sheet does — it is what makes the rail possible (recommended); (b) keep overwriting in place and anchor only chapter completion; (c) keep overwriting entirely | user |

**N6 decides whether the ledger exists. N5 decides whether it is safe.**

## 9. Non-goals for this phase

No LLM anywhere in slices 1–3. No client-side interpreter. No vendored Ink, Twine, Inform,
Ren'Py or Atlas code. No player-facing surface beyond what Q7 already grants. **No EP engine** —
this brief specifies only the contract it will satisfy.

## 10. The order of slices

**The core slice is a walking skeleton, not a store.** Every permanent seam must be crossed
once — authored note → rows → published revision → cursor → control → server-side mechanical
call → bound outcome → tick and anchor → the door — so that everything the robust engine adds
later is *more of a kind* (more node kinds, more call kinds, ordering, nesting, the canvas, the
ledger, the Muse) and never new plumbing. Slice 1 alone would be a corpus nobody can play, and
it would leave the only risky seam unproven; so the minimum is 1 and 2, held thin:

1. **the corpus → rows + publish** — §7.2's "narrative content model". **Candidate 1 settles the
   transport in practice**: the first published definition is the document the repository already
   ships (`spacemarches/fixtures/ep_census_schema.json` — see §12), not an invented fixture and
   not markdown;
2. **the cursor, one control, and the `mechanical_call` handoff** — one situation, prose, one
   choice, one check resolved through `roll_service`, the reading bound by name, and the tick
   written as an anchor so the scene lands on the rail.

**Done means:** a storyteller who is not a developer authors a scene, publishes it, opens it on
a situation, takes a control, watches the server resolve the check, and reads the scene back on
the rail — in a browser, in one sitting, with no developer in the room. That is the acceptance
test, and it is a **browser check**, not a test run.

3. **the ledger** — op record + participation rows (the EP database you described; N5, N6);
4. **the Muse** — doors asked at query time, citations mandatory (N7, N8);
5. the canvas mount.

## 11. What will pin it

* `manage.py check`, `makemigrations --check --dry-run` and the full suite, counts quoted.
* A test that a suggestion from a row the doors close is **absent**, not redacted (N8a).
* A test that a control's outcome reaches the cursor only as a `TestRecord` reference — no
  second arithmetic path exists.
* A test that the wrap's cast line honours the reveal rule (**Q24 (a)**, decided 2026-12-06,
  not yet built).
* **The core slice's own seam:** the cursor holds a `TestRecord` **reference**, never a
  number — asserted, because a narrative that can name an outcome it computed is the failure
  this whole layer exists to prevent.

## 12. Candidate 1 — the Census, measured against this model

Named by the user as the first *usable* scenario: "prompting a user/narrator, controlling a
character, through the census questions for that character." Measured against §6, it is further
along than any module we would invent — `EclipsePhaseCensus` (`models.py`:528) already carries
six of the layers:

| This model | What the Census already has |
|---|---|
| A published definition, **ordered** | `fixtures/ep_census_schema.json`: `schema_version`, `title`, `license`, `attribution_notice`, `legal_notice`, **10 chapters with `number` + `question_ids`** — the authored order §7.1 says `Situation` lacks |
| Nodes, some informational | questions carry `answerable` (an informational section refuses an answer rather than storing one); `is_appendix` with the opt-in gates `show_sexuality_sections` / `show_sensitive_appendix` |
| A bag | `responses` = `{question_id: {answer, voice, updated_at}}` |
| **Who is speaking** | `narrative_voice`: `FIRST_PERSON` ("as character") / `OMNISCIENT` ("narrator") — per census, and recorded per answer |
| The door | `protection` (none / secret / st_only) + `secret_puzzle_prompt` + `secret_answer_hash` + `ProtectionAccessLog` (`TARGET_CENSUS`), with `census_review` honouring them |
| Sourceable output | `export_census_markdown` / `_html` / `_json` — a GM can already go and read the notes |

Four things it does not have, and they *are* the slice:

1. **No cursor.** Position is a URL; nothing on the server holds "where this walk is".
2. **No retention.** `save_census_answer` (`census_service.py`:109) rewrites `responses[qid]` in
   place — the sheet's "every save is retained" rule is not honoured here.
3. **No rail.** Finishing a chapter writes no anchor, so none of it reaches the character's timeline.
4. **No engine.** No prompt ever produces a `TestRecord`; the mechanical seam is absent.

Two things it already does that the slice must **reuse rather than duplicate**: answers propagate
into the dossier through `sync_census_answer_to_dossier` → `save_dossier_answer`
(`character_cross_sync.py`:67, keyed by `CENSUS_TO_DOSSIER_MAP`), and its protection is enforced in
service and view rather than in a template.

**Licensing, stated before this becomes a shared scenario.** The fixture carries its own `license`
field and attribution notice: this is community work by ShadowDragon8685 / GearheadLydia under
**CC BY-NC-SA 3.0**. It is already in the repository, so nothing new is being added — but a
scenario *published to other tables* (the ledger, the Muse) would be redistributing it, and NC/SA
follows the content. Candidate 1 therefore proves the loop on licensed material; anything shipped
beyond this table needs the author's permission or content we wrote ourselves.

**What it changes:** nothing about N1, N2 or N4 — and it makes the first slice *smaller*, because
the corpus already exists as a document with a version, a licence and an order. The mechanical
call (§7) does not belong in a background questionnaire; it belongs in a nano-op, which is the
next thing after this and the reason the contract is written first. N11 decides whether the walk
gains a cursor of its own or is a situation; N12 decides whether an answer becomes a retained
state.

## 13. Slice 1, as built (2026-12-06) — the cursor, retention and the rail over the Census

**Scope taken:** N11a (the Census gains a cursor and stays itself) and N12a (every answer is
retained as a state). Nothing else: no situation, no cast, no engine, no canvas, no authoring
surface. The Census keeps its own door (`protection`, `secret_answer_hash`, `ProtectionAccessLog`),
its review surface, its exports and its dossier propagation — all of them reused, none duplicated.

**What the data does not support, and is therefore stated rather than faked:** a Census with no
`dossier` has **no rail** (an anchor is a line on a dossier, and `DossierTimelineEvent.dossier` is
not nullable) — such a walk still advances and still retains answers, and it writes nothing to a
timeline. An **anonymous** controller is not deduplicated by the one-active-walk constraint
(SQLite and MySQL both treat NULLs as distinct), so an anonymous walk is found by census alone.

**The two rows:**

* `CensusWalk` — position (`chapter_id`, `question_id`), `tick` (the walk's own clock, never the
  table's timestamp), `status`, `controller` (the owner, or a narrator answering on the
  character's behalf), and `anchored_chapters`, the list of chapters this walk has already
  committed to the rail, so one chapter commits once however often it is revisited.
* `CensusAnswerState` — one row per accepted answer: `question_id`, `revision` (monotone per
  census, **derived under the census row's lock**), `answer` (empty is a *clear*, and a clear is a
  state), `voice`, `recorded_by`, `recorded_at`.

**One write path, unchanged:** `save_census_answer` is still the only way an answer becomes one.
It now does three things inside one transaction — retain the state, update the materialised
`responses`, advance the walk — plus the propagation it already did. `responses` stays the current
view of the answers, so every existing page, export and test keeps working unchanged.

**The rail:** one anchor per *completed chapter*, kind `census`, `occurred_on` left null (a
questionnaire has no authored fiction date; the audit clock is the table's), `sort_order` = the
walk's tick, and `clearance_kind` mirroring the census's own protection — **the line never says
more than the census does** (the Q24(a) rule, asked again). No `revision`: a census line is not a
sheet save, and migration `0023`'s constraint already says which kind may carry one.

**Non-goals of this slice:** sequencing scenarios (N3), the ledger (N5/N6), the Muse (N7/N8), the
canvas (N10), starting/completing a walk from a button, and any change to what a Census *is*.

**What pins it:** `test_census.py::CensusWalkTests`, 13 tests — answering advances the walk and
the walk stays one row; every accepted answer is retained with a revision that comes from the
locked row rather than from the instance in memory; a clear is a state; a completed chapter
leaves exactly one line and a second pass leaves none; clearing an answer does not take the line
back; an unlinked census walks with no line and no error; a protected census leaves a protected
line; two controllers walk separately; an anonymous walk is found again rather than recreated; a
**sync is not a walk step**; the view drives the same walk and the page shows where it is; a
census with no walk yet **still says where one would start** (a read — the GET writes no row);
and the strip's link carries the prompt's own anchor (`#census-q-<id>`), so it lands on the
prompt rather than at the top of the chapter.

**The affordance, and the report that exposed it.** A reader reported "the walk button fails to
load". The link was not at fault — `?chapter=<id>` is the page's own convention and every
variant answered 200, server-side and in the browser; what the reader hit was a **dev server
stopped while they were still using it** (the mistake, kept here because it cost a report).
Behind the report were two real weaknesses, both now fixed: the link reached the *chapter*, not
the prompt (`_census_question_card.html` already carries `id="census-q-<id>"`, so the link now
ends in that fragment and lands on the prompt — `scrollY` 1698 and `:target` `census-q-1` at
the head, `#census-q-2` mid-walk), and a census with **no walk showed nothing at all** about
where it would begin, which is what "fails to load" looks like. `walk_head(census)` answers
the second as a read.

**A defect the bug pass found in the first cut.** The three dossier↔census sync callers in
`character_cross_sync.py` reach `save_census_answer` (one write path, correctly), which meant a
backfill would have **advanced the reader's cursor** and could have committed a chapter the
reader never finished. The fix is a parameter rather than a second path — `advance_walk=False`
for those callers, pinned by a test. Two limits are stated instead of faked: a Census with **no
dossier has no rail**, and an **anonymous** controller is not deduplicated by the table's
one-active-walk constraint (SQLite and MySQL both treat NULLs as distinct).

**Verified (2026-12-06):** `manage.py check` — "System check identified no issues (0
silenced)"; `makemigrations --check --dry-run` — "No changes detected";
`spacemarches.test_census` — **Ran 21 tests, OK** (10 existing + 11 new); full suite
`manage.py test --parallel 4` — **Ran 1233 tests in 304.2s, OK (skipped=1)**, +11 over the 1222
baseline. Browser check against a live server and a scratch census: the page's own AJAX save
returned 200 for `POST /spacemarches/census/<pk>/answer/`, and the reloaded meta strip read
`Walk 1–5 Fall, Origin, Morph, Home & Livelihood · How did you come into being? · tick 1`. The
check's first load was a **500 — `no such table: spacemarches_censuswalk`** — because the shared
local dev DB was three migrations behind (0022, 0023 and 0024); that is the finding a browser
check exists for, and nothing in the suite could have said it.

**One correction kept on the record:** this section first said `last_anchored_chapter`; the
field as built is `anchored_chapters`, a list, so the once-only rule is visible without a scan.
