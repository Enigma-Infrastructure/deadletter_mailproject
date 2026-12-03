# The play layer: situations, the cast, and who reads a roll

Status: **built and in use** (situations, cast list, roller, visibility, player view, revealed
cast). The **roller's stat-driven flow** — `docs/roll-model.md` §"The flow we agreed on" — is the
slice in progress. Open design questions are numbered at the end; they are the reason this
document exists.

Related: `roll-model.md` (the rules, and the Bubz source study), `sheet-lifecycle-model.md`
(source → sheet → narration, and the revision marker), `hub-page-plan.md` (one authoritative
surface per character), `spacemarches-dossier-bucket-spec.md` (the bucket console).

## Vocabulary (read this first — one word here is overloaded)

| Term | Means |
|---|---|
| **Situation** | Where play happens: a `simulspace`, an `scene` (interactive scene) or an `encounter`, nestable through `parent`. A place tests live, not a block on a sheet. Not owned: its participants are in it. |
| **Cast / participant** | A `SituationParticipant` row: a character *or* an extra, differing only in whether the row has a sheet behind it. |
| **Extra** | A participant with no character: an NPC, a drone, a crowd. Only a name. |
| **Roll / test** | A `TestRecord`. The die is the server's; the row keeps the target and every modifier part so a disputed roll can be reproduced (`TestRecord.reproduce()`). |
| **Announcement** | A roll stored `public`: legible to everyone who can read the situation. |
| **Kept roll** | A roll stored `gm`: the storytellers see the number, and the roller is told it happened and not what it was. |
| **Revealed** | A participant row the storytellers have shown to players. Players see **their own row, always**, and other rows only once revealed. |

⚠️ **"Participant" means two different things in this repository.** `docs/participant-privacy.md`
and `docs/participant-roadmap.md` are about the **Deadletter Mail** letters app (a mail
participant: a recipient, an approved writer). This document's participant is a **tabletop cast
member**. Neither doc applies to the other's code.

## What exists

- **Models** — `Situation`, `SituationParticipant`, `TestRecord`. Migrations `0017`, `0018`,
  `0019` (external ids), `0020` (roll visibility), `0021` (revealed cast).
- **Services** — `success_test.py` (the rules only), `roll_service.py` (the one write path for a
  test, and `visible_tests` for the read path), `situation_service.py` (the one write path for the
  cast, `cast_for` for what a viewer is shown, `set_revealed` for revealing), `sheet_stat_service.py`
  (the numbers a sheet can roll against — flow step 1), `roles.py` (the single definition of
  Storyteller/admin).
- **Pages** — `/spacemarches/situations/` (list, scoped to the reader) and
  `/spacemarches/situation/<pk>/` (parent chain, cast, rolls, the roller). Both are server-rendered;
  the roller posts sources, never a target.
- **Hub** — a character's hub lists "Where this character has been", filtered to the scenes the
  viewer may actually open.
- **Admin** — the three models are registered, the play layer's admin is locked down by
  `test_play_admin.py`.
- **Tests** — `test_play_layer.py`, `test_participants.py`, `test_play_admin.py`,
  `test_roll_ui.py`, `test_play_visibility.py`, `test_success_test.py`, `test_sheet_identity.py`.

## Invariants (do not break these silently)

1. **The die is the server's.** A client submits sources; the server sums, clamps, rolls, resolves
   and stores. `roll_and_record`'s `roller` argument exists for tests and for reproducing a
   disputed roll, not for a client.
2. **A refusal writes nothing.** An unresolvable roll (bad target, unknown pool, unknown
   visibility, nobody named) is refused with the reason and stores no row; the page hands back
   what was typed.
3. **One row per character per situation**, extras exempt (two people called "Guard" are two
   people). `add_participant` is idempotent for a character.
4. **The situation keeps its own words.** `label` is stored, not read through the character: a
   rename or a deleted sheet does not rewrite a scene.
5. **A cast list is not a history.** Removing a participant does not unwrite the tests they rolled.
6. **Read access is decided in the service, not the view.** `situation_service.may_read` and
   `roll_service.visible_tests` exist so that a surface which forgets to filter does not become a
   leak; filtering is not something a caller opts into.
7. **404, not 403, for a scene a reader has no part in** — a refusal that admits there is
   something here is itself a disclosure.
8. **An announcement does not open the room.** A `public` roll is legible to those who can read the
   situation; it does not grant access to the situation it happened in.
9. **Nested situations are the storyteller's map.** A player reading their own scene does not walk
   down into the scene that holds it.
10. **A cast list is shown, not opened.** A player is shown their own part and the parts the
    storytellers have revealed (`SituationParticipant.revealed`; `situation_service.cast_for` is
    the rule, `set_revealed` the write path, and the reveal control sits on the situation page for
    storytellers only). An extra the narrators have not said out loud yet is a reveal waiting to
    happen, so an unrevealed row is not a name withheld -- it is a name not yet said.

## The access ladder (as built)

| Viewer | Situations | Rolls |
|---|---|---|
| Storyteller / admin | every situation | every roll, every number |
| Player (owns a character in the cast) | the scenes they are in | announcements; their own rolls in full; a **kept** roll of theirs as "it happened", without the number |
| Signed in, in no cast | none (404) | none |
| Anonymous | redirected to sign in | nothing written |

**And the cast itself:** a player is shown their own part plus whichever parts have been revealed;
a storyteller is shown all of them. See **Q7**.

## Open design questions

Numbered so they can be cited and closed. Each wants a decision before the slice that needs it.

**Q1 — May a recorded roll be amended after it is seen?** Bubz's post-test pool actions
(`flip_flop`, `improve`) are spent *after* the roll is visible and change it. Our model can
represent that (`pools` already stores `{from, to}`), but amending a stored row is a second write
path onto a table whose premise is "everything needed to disagree with it later". Options:
**(a)** a correction entry — a second `TestRecord` pointing at the first, leaving the original
intact; **(b)** an in-place amend with the previous value kept in `pools` and an audit trail;
**(c)** refuse post-test pools entirely until the timeline exists. *Decides: user.*

**Q2 — Where does a base number come from when the sheet has none?** ✅ **Answered in part by
reading the rows (2026-12-02)** — the documents are not one shape, and what is actually stored is
now the contract `sheet_stat_service.py` implements:

| What | Where it is | Verified |
|---|---|---|
| The six aptitudes | `pointBuy.aptitudes` (or `lifePath.sheet.aptitudes`), whole numbers | every sheet seen |
| An **aptitude check** | stated in `lifePath.sheet.aptitude_checks`, else **aptitude x3** | aptitude 15 -> 45, 20 -> 60 |
| A named skill | `pointBuy.skills` as `{name: number}` | `"Interface": 60` |
| A keyed skill | `pointBuy.skills` as `{identity: {"points": n}}` — a number with **no name** | see **Q9** |
| No numbers at all | a point-buy sheet in progress is `skills = {}` | normal, not an error |

Where the document states a check, the stated value wins over the computed one: the document is the
authority on its own numbers, and re-deriving would silently change checks the player never saw.
Still open: a **life-path payload with no numbers** and a sheet from Discord intake are answered by
a hand-entered base (option **(a)**), which stays allowed on every path; **(b)** porting the
life-path stat tables remains open, and **(c)** is what the roller already does for anyone. A test
fact worth keeping: the aptitudes and the checks agree (x3) in every life-path row inspected, so the
computation is a fallback and not the common path.

**Q3 — Automatic modifiers.** Bubz splits modifiers into **effects** (from ware, traits, drugs —
with an "automate" toggle) and **simple** toggles. Do we model effects as data on the sheet, as a
per-situation list, or not at all in this slice? Options: **(a)** not yet — simple modifiers only;
**(b)** a per-character list of standing modifiers the sheet declares; **(c)** read them from the
sheet document where it already carries them. *Decides: user.*

**Q4 — A player rolling their own numbers.** Today the roller is the storyteller's seat, and a
player rolling is a 404. If players roll, the visibility mode "only the roller" (Foundry's fourth)
becomes meaningful again and must be re-added, and `rolled_by` stops being the same person as the
storyteller. *Decides: user.*

**Q5 — What does wrapping a situation commit?** `status=wrapped` exists and is described as
committing outcomes while keeping the situation readable, but nothing yet *writes* those outcomes
anywhere (a condition change, a resource spend). *Decides: user, and it is the bridge to the
timeline.*

**Q6 — The scenario as an instrument.** A scenario is expected to be its own record (a path through
situations), currently unbuilt. Bubz's `Action`/`ActionType` vocabulary may be the model. *Decides:
user.*

**Q7 — Revealed cast.** ✅ **Decided (2026-12-02), and built** (migration `0021`): a player sees
only **revealed** cast, plus their own row, and only a storyteller may change that. The narrower
cases are covered by tests: an extra revealed before anyone plays it, an unrevealed part staying
quiet through the roller, a player posting the reveal control (404, nothing changes). The wider
shape is expected to come from the **game-at-carousel canvas framework**, which is planned material
— the intent here is to keep the flag honest and small so the canvas can adopt or replace it rather
than inherit a guess. What that framework will want and this does not invent: who revealed a part,
and when.

**Q10 — The sheet engine, and sheets as individually tracked design events.** Stated by the user
on 2026-12-02, redirecting the plan: *if the character sheet engine is not yet finished, rip
fundamentals to get sheets — embedded in pages, trackable as individual design events — working,
taking from ep2e and MeshNet*, with **Foundry VTT** as the likely source for most of what goes into
an embed.

The engineering half is clear and is a **survey next**, in the shape `roll-model.md` already uses for
the roll rules: read `/tmp/ep2e-foundry` (the EP2e system: sheet data prep, the item/actor model, the
`SuccessTest` dialog, and the templates that render a sheet) and the MeshNet bundle (what its
embedded components already do, per `meshnet-source-survey.md`), then write down what we take, what
we leave, and where the two disagree. Foundry's own sheet/model conventions are the third source.

✅ **Decided (2026-12-02), and more specific than the options:** reading **(a)**. The hub of a
character holds **many timeline snapshots** of that character — in Foundry's terms, *duplicating a
character sheet to get a backup* — and **each snapshot renders its own nicely rendered character
sheet**. In Foundry's vocabulary: **each sheet is an `actor` of the larger bucket**, and the
**timeline** is what later visualises the relationships between those snapshots. The architectural
consequence, stated now because it constrains the engine rather than the page: the renderer must take
a **document** and render *that*, not take "a character" and render the current one. MeshNet's embed
today loads a character by `pk`/`external_id` (`&load=<pk>&external_id=<ext>`), which is the wrong
shape for this — the embed needs to be able to be handed **one snapshot's document**, which is the
revision marker of `sheet-lifecycle-model.md` and **Q8**'s play document. Where a snapshot is *taken*
is the roster's action surface, as noted there.

### The three sources for the engine survey

Stated by the user for this work, each with a different job:

| Source | Its job |
|---|---|
| `https://eclipsephase.github.io/en/03/00-game-mechanics.html` | **The rules.** The canonical EP2e mechanics text — what a number means, before any implementation. |
| **Foundry VTT** | **The implementation on one virtual table top** — how a sheet is modelled, duplicated and rendered in practice. |
| **Bubz MeshNet** | **The rewrite example** — Bubz's own standalone reimplementation, which is the closest thing to our target shape. |

And `github.com/Bubz43/ep2e` (the Foundry system itself, already surveyed for the roll rules in
`roll-model.md`) remains the fourth, narrower source for a specific mechanic.

### The engine: decided (2026-12-02)

Answered by the user. **The record below is the decision, not a proposal.**

**Q11 — A snapshot is an actor instance, picked for a Simulspace.** Answered in behaviour: *"a single
instance will need to be picked to be loaded into the 'Simulspace' as an actor"*, and like Foundry,
**one instance can be loaded multiple times** -- so "which snapshot am I playing" is a property of the
scene's loading, not of the character. The storage shape follows from Q12's history semantics below.

**Q12 — A snapshot is editable, and editing is history.** Not immutable. Editing happens in an
**edit mode**, which may be entered by loading the instance into the Simulspace; an edit must leave a
trace in the **sheet history**. The user's own framing, and the one to build to: *in SQL/git terms, a
record can be rolled back and/or forked from a previous commit*. So a snapshot is a **commit**: edits
add revisions, a fork branches, a rollback re-points. This is what makes the timeline meaningful
rather than decorative.

**Q13 — Who renders the sheet.** ⏳ *Open, and handed to this session for a recommendation* -- see
"Rendering, and why the answer is neither" below.

**Q14 — Pools are on the sheet, because they are part of the character.** Decided, with the rules
cited: `github.com/luizbgomide/EclipsePhase2e-ptbr/tree/main/src/03`. There is no separate mutable
"present" layer over the snapshot; the sheet carries its pools, and loading an instance into a
Simulspace is what play happens *to*.

**Q15 — An embed pins its snapshot, and offers the way forward.** Decided: the embed renders the
snapshot it names, plus a control to go to that character's **current** page. A pinned embed is a
statement about the past, and it must not silently become a statement about the present.

**Q16 — Clearance is per snapshot, defaulting to the sheet's.** Decided: forks can differ in
presence, history and reputation, so visibility travels with the snapshot; **on fork or save it is
initialised from the main sheet's permissions**.

**Q17 — The rules are the authority for what a number means.** Answered by citing the rules text
(`.../src/03`): derived numbers are computed **from the rules**, out of the inputs the document
stores, rather than trusted because a document happens to state them. This extends **Q2**'s
stated-wins rule to the whole sheet and points the other way -- rules win, and a stored value that
disagrees is a thing to *show*, not to copy.

**Q18 — Relationships are edges, and the network is historical.** Decided: the timeline holds
**edges** (not just parent markers), they mark a specific set of relationships **at that time**, and
**forking can change them**. The user's example, which is the test case this must pass: *an enemy
captures a fork of you and converts it against you* -- the mindwipe changes the relationships, and
that **new network has to be captured**. So edges are versioned alongside the snapshot: the graph is
historical, and a fork can carry a rewritten graph.

### Rendering, and why the answer is neither

Q13 asks whether Django templates or the client bundle render a sheet. The dilemma dissolves when the
two jobs are separated, and the separation is already this project's stated architecture (*Django
authoritative; MeshNet reads server-authorized JSON*):

- **The authoritative read** -- a snapshot must render anywhere, indefinitely, without a bundle's
  cooperation: a pasted link, a crawler, a printed sheet, an export, a Discord card, the future
  timeline, and the browser check we still owe. That must be **server-rendered HTML**, because it is
  the only renderer guaranteed to exist later and the only one that cannot leak what it never emits.
- **The live instrument** -- the roller, pool spends, edit mode, and Foundry's "stays in sync" -- must
  be **client-side**, because it is interactive, stateful, and already vendored.

**Recommendation: server-rendered fragments, swapped by the bundle.** The server renders the sheet
(and every partial: a pools block, a stats block, a cast line) as HTML through ordinary templates,
tolerant of old documents and with clearance applied before anything is emitted. The bundle does not
re-implement the sheet: it posts to the server and **swaps in the returned fragment**, owning only the
state the server cannot own -- the roller's arithmetic while it is being typed, and the timeline
graph. This keeps one layout in one place, keeps a snapshot renderable with JS off, makes **pinning
free** (a pinned embed is just a URL to a snapshot, with no bundle version to keep alive), and gives
exports and the timeline the same source. What we do *not* do: let a bundle become the only way to see
a character, which is how a "Django-authoritative" system stops being one.

**And "stays in sync" is a different decision, not this one.** Electron's live sync is a *session*
concern: our equivalent is that a loaded instance is an actor in a Simulspace, the server is the single
writer, and clients read (SSE or websockets later). That belongs to the scene/Simulspace workstream and
is not the sheet renderer question.

**Q9 — A skill stored by identity has a number but no name.** `pointBuy.skills` in the keyed
shape is `{"activeSkill:ep-crb:7O13YYJMcejRbw1T": {"points": 90, "design": {"uid": ...}}}`: the
number is right there and readable, and the *name* is not in the document at all — it is in the
pack design data the identity points at. So the roller can see that this sheet has skill points and
cannot offer them as "Interface". Options: **(a)** leave them counted and unofferable, with the
roller saying so (what `sheet_stat_service.keyed_skill_count` and `no_options_reason` do today, so
the sheet never looks like it lost them); **(b)** resolve the identity against the pack design
content at read time, which needs the pack data available server-side; **(c)** resolve and cache the
name onto the sheet when the document is written, which is really a question about the **exporter**
(`docs/meshnet-source-survey.md`) rather than about the roller. **(c)** is the one that makes the
document self-describing, and it lands upstream. *Decides: user.*

**Q8 — The play document.** The whole situation (a `SoloSimulspaceExportedModel`-shaped document
with a revision marker) is not stored; only the situation row, its cast and its tests are. This is
the join between this layer and `sheet-lifecycle-model.md`. *Decides: user.*

## How to add to this document

Add a numbered question with its options and who decides; when it is decided, replace the options
with the decision and a date rather than deleting the entry, and keep the number (numbers are
citable from commits and the handoff). What *landed* goes in the handoff's checkpoint log; the
rules and the porting state go in `roll-model.md`.


## Flow step 1 is built: the numbers a sheet can roll against

`sheet_stat_service.py` (2026-12-02) reads the base out of the stored document, verified against
the rows that exist rather than the exporter's intent: `aptitude_checks` (stated, or aptitude x3),
`named_skills`, `base_options` (aptitudes first, then skills), `base_for(label)`, and
`keyed_skill_count` / `no_options_reason` for what it cannot read. It rolls nothing and stores
nothing; a hand-entered base stays legal on every path, which is what keeps a numbers-less sheet
playable. Tested by `test_sheet_stats.py` (14, pure functions over documents — no database).


## What is already settled (do not reopen these)

Listed because a question that has been answered and then asked again costs a session: the bucket is
the character; a snapshot is a whole document plus a revision marker (copy, do not diff); every
snapshot renders a real sheet; the timeline is built from stored markers, not timestamps; the base
number is read out of the document with a stated check winning over a computed one (Q2); rolls carry
three visibility modes; cast is revealed rather than listed. What the survey settles without a
decision: how Foundry models and duplicates an actor, what the MeshNet bundle can already be handed,
the embed's exact boot contract, and whether the bundle may be extended in place or only consumed.

## Decisions, second round (2026-12-02)

These **supersede** the matching entries above; the numbers are kept so commits can cite them.

**Q1 — (a), a correction entry.** ✅ A roll the table has seen is never rewritten in place: a pool
spent after the fact (a flip-flop) writes a **correction entry pointing at the original**. This is the
same act as editing a sheet under **Q12** — a commit, rollback-able and fork-able — so the play layer
owns one history semantic rather than two, and a roll stays evidence: the disagreement is kept, not
hidden, and can be attributed to whoever spent the pool.

**Q3 — (b) plus (c).** ✅ Standing modifiers are declared **as data on the sheet** (b), and effects are
**read from the document** (c). The user's note: (c) "seems accurate and in line with our software.
Although seems to come into play with developing for the simulspace" — i.e. (b) can serve the roller
now, and effect resolution lands **with the Simulspace**, not before it. It shares its root cause with
Q9's original framing, corrected below.

**Q9 — corrected, and the correction is architectural.** ✅ **The system must not be prescriptive.** A
skill with no name gets a **template name** — nothing is blocked, and nothing invents a name for the
user either. The real model, which the user asked Bubz for and which Bubz's rewrite implements: a
narrative's rules data comes from **custom configurable data sources**, so the Eclipse Phase ruleset
can drive other settings (fantasy, OSR, ...), and the rewrite's UI treats a skill as a **searchable
"select skill" field that pulls from the compendium of the active skills and any adjacent data
sources**. So the fix for a keyed skill is *not* "resolve the identity against our hardcoded list" —
it is "give it a template name, and let the search field answer from whichever data sources are
active". Carried forward as **Q19**.

**Q5 — corrected: a situation is a kind of Simulspace narrative.** ✅ Not a container of outcomes but a
**narrative form**, and the user's frame is exact: *like Ren'Py on a Foundry table*. A situation
therefore has **content** — a set of stories, prompts, self-guided questions, enemies, actors, a cast,
or any combination of those — and a **driver**, which is either a **self-guided** engine (a decision
tree, a Ren'Py-style story engine, an AI storyteller) or a **logged-in storyteller prompting and
guiding the same material by hand**. Same content, different driver; the human storyteller is one
driver rather than a special case, which is *why* the roller is the storyteller's seat today. This
reframes the ordering: the narrative's content model is a **simulspace** concern, and the wrap (writing
pool spends, conditions, a snapshot commit and edges) is what a narrative does when it closes.

**Q6 — reframed by Q5.** A scenario is **a sequence of Simulspace narratives**, so it is built *after*
the simulspace can load an actor instance and drive a narrative (Q11). Bubz's `Action`/`ActionType`
vocabulary is where to read for the driver's vocabulary; the self-guided/storyteller split above is
what the driver has to abstract over.

**Q19 — What is a "data source", in our model?** Named and asked for by the user: custom configurable
**data sources** for driving the ruleset in other settings (fantasy, OSR, and so on), surfaced as a
searchable select pulled from "the compendium of active skills and adjacent data sources". In our terms
this is *not* `GeneratedCharacter.source_system` (that says **how a sheet was made**: point-buy,
life-path). A data source says **which rules data a sheet's names resolve against**, and it is
plausibly its own record: a named bundle of skills/aptitudes/effects/pool definitions that a character
or a narrative declares as active. What has to be decided next: **(a)** whether a data source is a
Django record with real rows (so a skill's name and effect are queryable) or a declaration that points
at vendored pack content; **(b)** whether it is per character, per narrative, per site, or ambient;
**(c)** what "adjacent data sources" means for search — a declared ordering, or a tag/kind match.
*Decides: user.*

⚠️ Vocabulary: **"source"** now means three different things in this repository — a source *system*
(how a sheet was made), a data *source* (which rules data names resolve against), and the `Source`
model in `sheet-lifecycle-model.md` (the origin a sheet came from). Whatever Q19 decides, the three
need distinct names in code.
