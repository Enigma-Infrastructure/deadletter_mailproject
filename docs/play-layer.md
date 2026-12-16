# The play layer: situations, the cast, and who reads a roll

Status: **built and in use** (situations, cast list, roller, visibility, player view, revealed
cast). The **roller's stat-driven flow** — `docs/roll-model.md` §"The flow we agreed on" — is the
slice in progress. The **visibility slice** landed 2026-12-05: the door is asked of every situation
a page draws rolls from, and an announced roll no longer names a part the cast list is hiding — see
"The visibility slice" below, and Q24–Q26 for what it refused to decide. The numbered questions are at the end — **one entry per number, each carrying its
own status** — and this document owns them; they are the reason it exists.

Related: `roll-model.md` (the rules, and the Bubz source study), `sheet-lifecycle-model.md`
(source → sheet → narration, and the revision marker), `scenario-instrument.md` (Q6's brief, and the
wrap it produced), `timeline-read-path.md` (the rail, and the graph beside it),
`sheet-engine-survey.md` (the evidence behind Q10–Q19), `hub-page-plan.md` (one authoritative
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

⚠️ **"Source" means three different things, and this document uses all three.** A source *system*
is **how a sheet was made** (`GeneratedCharacter.source_system`: point-buy, life-path). A data
*source* (Q19) is **which rules data a sheet's names resolve against**. And the `Source` model in
`sheet-lifecycle-model.md` is **the origin a sheet came from**. Whatever Q19 decides, the three need
distinct names in code.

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

## The visibility slice (2026-12-05)

**Why this slice.** An adversarial read of the play layer, made after the 27-commit review, found
three places where a reader is shown something the layer's own rule says they have no part in. Each
was read against the code before anything changed, and each breaks the same sentence: `may_read` is
the door and `cast_for` is the cast filter
(`services/situation_service.py`), and a defect here is a surface answering that question without
asking it.

**What exists (verified).** `situation_service.cast_for` (a viewer's cast: their own part, plus the
parts the storytellers have revealed), `may_read` (the door; `views._readable_situation_or_404`
answers 404 rather than 403), `roll_service.visible_tests` (the roll filter, whose docstring says the
filter is not something a caller opts into), `situation_service.set_revealed` (the sole write path for
`revealed`), and `views.situation_detail`'s two writes -- a roll and a wrap.

**What was wrong, precisely.** (1) `visible_tests` asked `may_read` **about the parent only** and
then walked every situation nested inside it, appending any `public` record -- so a player's page
listed rolls from rooms they are not in, while the same view withholds the list of children from them
with the words "a player reading their own scene has no business walking down into the scene that
holds it". The sentence that explains the walk lives inside `{% if children %}`, which is empty for a
player: they got the disclosure and never the explanation. (2) `visible_tests` read
`visibility == "public"` as "legible to everyone" without asking whether the **part the roll names**
is one this viewer may see, so an announced roll by an unrevealed part printed a name `cast_for`
suppresses two panels up. (3) The reveal branch of `situation_detail` filtered on
`request.POST.get("participant") or ""`, so a non-numeric pk raised `ValueError` inside the ORM: a 500
where the house standard is 404 (`bucket_views` uses `.isdigit()`, and this view's own neighbour
refuses with `Http404`).

**What the data does not support.** There is no per-reader clearance on a `TestRecord`: visibility is
one of three modes on the row, and `revealed` is a property of a *participant*, not of a roll. So the
filter cannot ask "may this viewer read this roll" -- the honest question is "may they read the
situation it happened in, and see the part it names", which is what the data does say.

**Decisions this slice did not take.** The wrap's debrief anchor names the whole cast including
unrevealed parts and is unsealed (**Q24**); the index's roll count includes rolls the storytellers
keep (**Q25**); and a roll by a part with no sheet has no reference to the participant row, so the
reveal rule cannot reach it (**Q26**). All three are recorded in the register rather than settled
here.

**One thing the review of this batch got wrong, corrected in the writing.** The brief for this slice
first said the house standard for a posted pk is `.isdigit()` (`bucket_views`). Reading it again while
fixing the reveal 500: `isdigit` is true for characters `int()` refuses ("①", "²"), so that guard has
the same 500 one step further in, and the word is now `isdecimal` in every guard of this shape —
the reveal branch, the bucket console's six, and the block-answer endpoint. Not a second
implementation: the same question, asked with the word that matches it.

**What pins it.** `test_play_visibility.py` gains the nested case (a player's page does not list a
roll made in a nested situation they are not in, and a storyteller's does) and the unrevealed-name
case (the roll is legible, the name is not; the storyteller still reads it). The bad-pk reveal is a
404 that writes nothing.

## The numbered questions

Numbered so they can be cited and closed, and **kept** when closed. One entry per number, each
carrying its own status: a decision is written into its entry, never into a later section that
supersedes it (see "How to add to this document" below for why that rule is spelled out). Each
question wants a decision before the slice that needs it.

**Q1 — May a recorded roll be amended after it is seen?** Bubz's post-test pool actions
(`flip_flop`, `improve`) are spent *after* the roll is visible and change it. Our model can
represent that (`pools` already stores `{from, to}`), but amending a stored row is a second write
path onto a table whose premise is "everything needed to disagree with it later".

✅ **Decided (2026-12-02): (a), a correction entry.** A roll the table has seen is never rewritten in
place: a pool spent after the fact (a flip-flop) writes a **correction entry pointing at the
original**. This is the same act as editing a sheet under **Q12** — a commit, rollback-able and
fork-able — so the play layer owns one history semantic rather than two, and a roll stays evidence:
the disagreement is kept, not hidden, and can be attributed to whoever spent the pool. The options
refused: **(b)** an in-place amend with the previous value kept in `pools`; **(c)** refusing
post-test pools until the timeline exists.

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

**Q3 — Automatic modifiers.** Bubz splits modifiers into **effects** (from ware, traits, drugs) and
**simple** toggles. Do we model effects as data on the sheet, as a per-situation list, or not at all
in this slice? Options: **(a)** not yet — simple modifiers only; **(b)** a per-character list of
standing modifiers the sheet declares; **(c)** read them from the sheet document where it already
carries them.

⚠️ **A claim in this question was wrong, corrected 2026-12-03 — the decision below is not affected.**
It said the effects carry an "automate" toggle. They do not: `sheet-engine-survey.md` disagreement 2
read the source, and `automate` lives on the **test's** modifier state, default on and flipped per
roll (`SuccessTestModifiers`, `success-test-base.ts:98-113`) — with it off, effect-derived modifiers
drop out (`activeModifiersFromEffects`, `:141-147`) and only temporary hand-set modifiers survive.
So the toggle is a per-roll control, not a property to store on a sheet's ware.

✅ **Decided (2026-12-02): (b) plus (c).** Standing modifiers are declared **as data on the sheet**
(b), and effects are **read from the document** (c). The user's note: (c) "seems accurate and in line
with our software. Although seems to come into play with developing for the simulspace" — i.e. (b)
can serve the roller now, and effect resolution lands **with the Simulspace**, not before it.

**Q4 — A player rolling their own numbers.** Today the roller is the storyteller's seat, and a
player rolling is a 404. If players roll, the visibility mode "only the roller" (Foundry's fourth)
becomes meaningful again and must be re-added, and `rolled_by` stops being the same person as the
storyteller. *Decides: user.*

**Q5 — What does wrapping a situation commit?** `status=wrapped` exists and is described as
committing outcomes while keeping the situation readable, but nothing yet *writes* those outcomes
anywhere (a condition change, a resource spend). It is the bridge to the timeline.

✅ **Decided (2026-12-02), and it corrected the question: a situation is a kind of Simulspace
narrative.** Not a container of outcomes but a **narrative form**, and the user's frame is exact:
*like Ren'Py on a Foundry table*. A situation therefore has **content** — a set of stories, prompts,
self-guided questions, enemies, actors, a cast, or any combination of those — and a **driver**, which
is either a **self-guided** engine (a decision tree, a Ren'Py-style story engine, an AI storyteller)
or a **logged-in storyteller prompting and guiding the same material by hand**. Same content,
different driver; the human storyteller is one driver rather than a special case, which is *why* the
roller is the storyteller's seat today. This reframes the ordering: the narrative's content model is
a **simulspace** concern, and the wrap (writing pool spends, conditions, a snapshot commit and edges)
is what a narrative does when it closes. The brief — and the wrap built from it — is
`scenario-instrument.md`.

**Q6 — The scenario as an instrument.** A scenario is expected to be its own record (a path through
situations), currently unbuilt. Bubz's `Action`/`ActionType` vocabulary may be the model.

✅ **Reframed by Q5 (2026-12-02).** A scenario is **a sequence of Simulspace narratives**, so it is
built *after* the simulspace can load an actor instance and drive a narrative (Q11). Bubz's
`Action`/`ActionType` vocabulary is where to read for the driver's vocabulary; the
self-guided/storyteller split in Q5 is what the driver has to abstract over. The brief is
`scenario-instrument.md`.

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

The engineering half is clear and was a **survey, completed 2026-12-03** — `sheet-engine-survey.md` — in
the shape `roll-model.md` already uses for the roll rules: read `/tmp/ep2e-foundry` (the EP2e system:
sheet data prep, the item/actor model, the `SuccessTest` dialog, and the templates that render a
sheet) and the MeshNet bundle (what its embedded components already do, per
`meshnet-source-survey.md`), then write down what we take, what we leave, and where the two disagree.
Foundry's own sheet/model conventions are the third source. **This document holds the decision; the
survey holds the evidence** — Q13–Q19 below are the register, and the survey's answering sections are
deliberate restatements that say so.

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

**Q13 — Who renders the sheet.** ✅ **Decided (2026-12-03): server-rendered fragments, swapped by the
bundle.** The argument is "Rendering, and why the answer is neither" below; the evidence read off the
three sources is `sheet-engine-survey.md` §Q13, whose verdict is "(A) stands" with one addition the
sources force; and it is built as `sheet_render_service.py`.

The short form: the **authoritative read** — a pasted link, a crawler, a printed sheet, an export, the
timeline — must be server-rendered HTML, because it is the only renderer guaranteed to exist later and
the only one that cannot leak what it never emits. The **live instrument** — the roller, pool spends,
edit mode — stays client-side, because it is interactive and stateful. So the bundle posts to the
server and swaps in the returned fragment, owning only what the server cannot own. What we do *not*
do: let a bundle become the only way to see a character.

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
document self-describing, and it lands upstream.

✅ **Corrected (2026-12-02), and the correction is architectural: the system must not be
prescriptive.** A keyed skill gets a **template name** — nothing is blocked, and nothing invents a
name for the user either. The real model, which the user asked Bubz for and which Bubz's rewrite
implements: a narrative's rules data comes from **custom configurable data sources**, so the Eclipse
Phase ruleset can drive other settings (fantasy, OSR, ...), and the rewrite's UI treats a skill as a
**searchable "select skill" field that pulls from the compendium of the active skills and any
adjacent data sources**. So the fix is *not* option **(b)**, "resolve the identity against our
hardcoded list" — it is "give it a template name, and let the search field answer from whichever data
sources are active", which is **Q19**. Option **(a)** — counted and unofferable, with the roller
saying so (`sheet_stat_service.keyed_skill_count` and `no_options_reason`) — is what ships until Q19
lands. Option **(c)** is the exporter's answer, `docs/meshnet-source-survey.md`.

**Q19 — What is a "data source", in our model?** Named and asked for by the user: custom configurable
**data sources** for driving the ruleset in other settings (fantasy, OSR, and so on), surfaced as a
searchable select pulled from "the compendium of active skills and adjacent data sources". In our terms
this is *not* `GeneratedCharacter.source_system` (that says **how a sheet was made**: point-buy,
life-path). A data source says **which rules data a sheet's names resolve against**, and it is
plausibly its own record: a named bundle of skills/aptitudes/effects/pool definitions that a character
or a narrative declares as active. See the vocabulary warning at the top of this document: the word
"source" already carries three meanings here, and Q19's is the third.

What is already true of option **(a)**, verified in `sheet-engine-survey.md` §Q19: Django holds the
content as rows (`DesignPack`, `Ep2Entry`), so a data source *as a Django record with real rows* is the
half-built option, and it is what would let a keyed skill resolve to a name at read time with no
upstream cooperation (Q9). What has to be decided next: **(a)** whether a data source is that Django
record with real rows, or a declaration that points at vendored pack content; **(b)** whether it is per
character, per narrative, per site, or ambient; **(c)** what "adjacent data sources" means for search —
a declared ordering, or a tag/kind match. *Decides: user.*

**Amended 2026-12-16, measured -- and the direction it argues for.** The naming half of Q19 is now a
number. The sheet's namer reads `fixtures/meshnet-pack-designs.json` (839 bare Foundry keys) through
`_lookup_design_name_by_key`; the table holds **2,906** rows; **exactly 840** of them are nameable,
and those 840 are exactly the rows whose `source` is `meshnet`. The other **2,066** are invisible to
it -- **1,042** seeded book rows (`bubz-ep2e`) and **1,024** corpus rows (`custom`, the compendium
import). The sheet can therefore name what MeshNet's export listed and **nothing else, including none
of our own curation**; a design added from the catalogue lookup whose trailing key is not one of the
839 renders as `Gear (unnamed ...cook)` with no points. The lookup's own docstring -- *"this only
finds designs a sheet could name"* -- is false, and its author wrote that by hand.

That measurement is what decides the shape of option **(a)**, which is the option this document has
been pointing at all along. Rebuilding the bundled fixture from the table would make the *export* the
master and our rows a copy of it, which is the dependency Q19 exists to remove; reading the table at
name time puts the authority in our rows and leaves MeshNet as a **format** -- the document contract
and the vendored component stay the sheet's wire and its editor, and importing a pack is a border
crossing rather than a prerequisite for a name. The errata case settles the same question from the
other side (`docs/ep2-content-import.md` section 18.3): a design printed in two books with a different
final line needs rows we can edit, and a generated fixture cannot carry a correction without being
regenerated.

**Decided 2026-12-16 by Ari: "Read the table at name time."** Built in D90: the resolver asks
the bundled packs by key first, then the table by exact `entry_id` (`design_name_by_uid` in
`character_sync_service`), and the sheet's renderer reads the table through it.
The bundled export keeps the first word for what it lists, so nothing that named a design
yesterday names it differently today; what changed is that the list is no longer the end of the
answer. See `docs/ep2-content-import.md` section 18.6.

**Corrected in place, 2026-12-16 (D90 as built).** This paragraph said "the sheet's renderer and
the rail's summaries both go through it". The rail's summaries do go through the same resolver,
but they do not yet carry the table's index: its naming runs through seven `_rule_*` functions,
and D90 wired the sheet's read path -- the surface the walk measured -- and no further. The rail
is bundle-only until that is threaded; see `docs/ep2-content-import.md` section 18.8.

**Q8 — The play document.** The whole situation (a `SoloSimulspaceExportedModel`-shaped document
with a revision marker) is not stored; only the situation row, its cast and its tests are. This is
the join between this layer and `sheet-lifecycle-model.md`. *Decides: user.*

**Q20 — A node that names a save is a note on it.** ✅ **Decided (2026-12-05), and enforced by the
table.** `KIND_NOTE` is documented as "the one kind that belongs to a save", and two write paths
disagreed. The console coerced an `event` to a note only when the operator had left the kind control
alone, so choosing **Fork** beside a state produced a fork carrying a `revision` — which the rail then
read as that save's own note, so the entry stopped being a fork anywhere on the rail. And
`condition_service` wrote the anchor a condition change leaves as a plain `event` while handing it a
revision: two kinds for one act. Both are settled: the console takes the kind from the state, the
condition path writes `KIND_NOTE` whenever it names a revision, and the constraint
`spacemarches_event_revision_is_a_note` (migration `0023`) makes it a property of the table rather
than a habit of its callers — the same argument as the constraint beside it, because the console, the
admin and every future write path all reach one table. The migration cannot refuse existing data:
`revision` arrived in `0022`, which is not on `main`, so every stored row has `revision IS NULL`.
**One-way on purpose:** a `note` with *no* revision stays representable, because the kind control
offers it and a two-way constraint would turn a half-finished admin edit into an `IntegrityError` it
cannot explain. Such a node stands on its own, which is what every other node on the rail does.

**Q21 — The nav offers the play layer's index to the storyteller; the index opens for any reader with
a scene.** Two tests pin the narrow link (`test_roll_ui`, "...to storytellers only"; `test_hub_surface`)
and one pins the wider page (`test_play_visibility`, "the list shows a player the scenes they are in"),
so the asymmetry is deliberate as far as the suite knows: the row is the storyteller's reading of the
table, and a player's route to their scenes is their character's hub ("Where this character has
been"). The link now asks `services/roles.py` through `templatetags/sm_roles.py` rather than spelling the
predicate in the header — the second copy was the defect; the narrowness may be a choice. If it is
not: **(a)** leave it as it is, since each surface gives one answer and the hub panel is the player's
door; **(b)** widen the row to "this viewer has something to read"
(`readable_situations(...).exists()` — a query on every page, and the index then needs to say out loud
that it is empty); **(c)** make the index storyteller-only, which deletes the player's list view.
*Decides: user.*

**Q22 — What does reading the rail cost, and who pays for it?** The rail reads **every retained state
whole**, and that read is named in `sheet_history_service.py` rather than left implicit. It cannot be
narrowed to the fields the lines end up showing: `_state_line` classifies each save through
`events_for(state.changes, document=state.document)`, and a change report alone cannot tell an emptied
collection from an edited one — and every save is retained on purpose (`SheetRevisionRetentionTests`,
Q12). Measured (2026-12-05, a throwaway probe on 12 saves with a note on each): the hub page issues 50
queries, exactly **one** of them touching `sheetrevision` — all states with their documents in a single
query, 2.4 KB in that fixture, against real documents of 1.1–12 KB (the dev DB's eight sheets). The cost
is therefore linear in *saves × document size* and **constant in queries**. Options: **(a)** accept it and
say so (today); **(b)** cap retention, which contradicts Q12; **(c)** store the classification beside the
save at write time — a derived record, and so another write to keep in step; **(d)** cache the rail per
character, keyed on the newest revision. *Decides: user.*

**Q23 — Is the server-rendered sheet fragment worth drawing when the bundle is about to replace it?**
✅ **Decided (2026-12-05): yes, unconditionally** — a review of this batch proposed gating it on
`_sheet_embed_assets_available()`, and that is the one change that must not be made. The fragment *is*
the no-script fallback; it sits inside the mount so hydration replaces it rather than drawing the sheet
twice; and the helper's own docstring says a deployment that never built the bundle is still a working
deployment. Measured (2026-12-05, `render_sheet` over the dev DB's eight sheets, warm): 1.2–63 ms for
documents of 1.1–12 KB, ~12 ms typical, with no hotspot under `cProfile` (60% Django template render,
20% markdown/nh3) — linear in the document, which is the reader's own sheet.

**Q24 — What does the wrap's line on the rail name?** The wrap leaves one `KIND_DEBRIEF` anchor on
every participant's dossier (`wrap_service._record_scenario_anchors`), and its body names the **whole
cast** — `situation.participants.all()`, ignoring `revealed` — while being written with no revision
marker, no `clearance_kind` (so the model's `"none"`) and the default `is_published=True`. Read back
through `clearance_service`, `kind in ("", none)` means *allowed, unlocked, via public* for any viewer
past the dossier door, so an unrevealed extra's name is printed on every participant's rail to anyone
who can open that dossier — the same name the situation page hides two panels up, and the opposite of
the test fixture's own words for it ("unrevealed it is a name nobody has"). It is pinned as intended
behaviour by `test_wrap.py::test_the_scene_leaves_a_line_on_every_rail`, which asserts the cat is in
the body; the docstring says why it was written that way ("so a reader who was not at the table can
see who was"). Options: **(a)** name the parts the *reader* may see, so the same scene is a different
line for each dossier, which the docstring already accepts as the shape of an anchor; **(b)** keep the
whole cast and seal the anchor, which costs every player their own debrief line unless the seal is
per-dossier; **(c)** name the revealed parts and count the rest ("Cast: Ryker, and 1 other"), which
announces the placeholder rather than the name; **(d)** leave it, and treat a wrap as the moment the
cast is said out loud — the ST's own act, like announcing a roll. Note the neighbouring question this
depends on: a fresh participant defaults to `revealed=False`, so (a) and (c) both change what a player
reads in the common case where nobody has revealed anybody.
**✅ Decided (2026-12-06): option (a)** — the wrap's line uses the same rule the scene page already asks: the revealed parts **plus the reader's own row**. That closes the neighbour concern in the sentence above: a fresh participant defaults to `revealed=False`, and the reader's own row is what keeps their own debrief line visible without naming anyone else's. One access rule, asked a second time, so the anchor's `clearance_kind` and `is_published` stop promising something its body does not keep. **Not built**: `wrap_service._record_scenario_anchors` still reads `situation.participants.all()`, and `test_wrap.py::test_the_scene_leaves_a_line_on_every_rail` still asserts the whole cast — the test's name survives and its assertion flips with the build. Named as a pinning test in `scenario-engine-model.md` §11.

**Q25 — What does the index's roll count count?** `views.situation_list` annotates `Count("tests")`
and prints it, so the number includes rolls the storytellers keep (`VISIBILITY_GM`), which the detail
page withholds from everyone but the roller: a player reads "Rolls 3" on the list and no rows on the
page, and the count tells exactly the people the flag hides a roll from that there is one. It is the
same shape at `_character_situations`' `"rolls"`. Options: **(a)** count what this viewer may see,
which means annotating instead of counting and paying for it on every list row; **(b)** count rows and
say so ("Rolls 3"), accepting that existence is disclosed; **(c)** drop the count from the index.
*Decides: user.*

**Q26 — Is a part without a sheet a name the reveal rule can reach?** `TestRecord` carries
`character` (a reference) or `actor_label` (free text), and its docstring says so: "``actor_label``
covers the participants that are not records -- an NPC, a drone, a crowd". So an announced roll by an
extra carries the label the storytellers typed, and nothing on the row says which participant it was:
`_roll_from_form` *copies* `participant.label` into it when a participant is picked, and the copy is
the only trace. `visible_tests` therefore hides the name of a roll whose **character** is hidden, and
leaves a sheetless roll's label alone — which is defensible (the label is the storytellers' own
announcement, and an announced roll is announced to a table) and incomplete (an extra has a
`SituationParticipant` row, `set_revealed` works on it, and the roll does not know that). Options:
**(a)** leave it: announcing is an act, and the label is what was announced; **(b)** give `TestRecord`
a `participant` foreign key so a roll names a part by reference and the reveal rule reaches it exactly
— a migration, and the honest version of the question; **(c)** match the label against unrevealed
participants by string, which is inventing an identity from data that does not say it (the same
refusal as the throughline decision in `scenario-instrument.md` §7). *Decides: user.*

## How to add to this document

Add a numbered question with its options and who decides; when it is decided, replace the options
with the decision and a date rather than deleting the entry, and keep the number (numbers are
citable from commits and the handoff). What *landed* goes in the handoff's checkpoint log; the
rules and the porting state go in `roll-model.md`.

**One entry per number, in the list above -- a decision is written *into* its entry, not into a later
section that supersedes it.** That sentence is here because the rule was broken once: on 2026-12-02,
Q1, Q3, Q5, Q6 and Q9 were decided in a "Decisions, second round" section at the end of this file
instead, so for three days the register itself said those five were open while
`scenario-instrument.md` §6 cited Q1 and Q5 among its "decided already -- do not re-open" list, two
questions the register showed as unanswered. A superseding section is a second copy, and
a second copy is how two documents come to disagree. The mistake is kept here rather than tidied away:
if an entry needs rewriting, rewrite the entry.


## Flow step 1 is built: the numbers a sheet can roll against

`sheet_stat_service.py` (2026-12-02) reads the base out of the stored document, verified against
the rows that exist rather than the exporter's intent: `aptitude_checks` (stated, or aptitude x3),
`named_skills`, `base_options` (aptitudes first, then skills), `base_for(label)`, and
`keyed_skill_count` / `no_options_reason` for what it cannot read. It rolls nothing and stores
nothing; a hand-entered base stays legal on every path, which is what keeps a numbers-less sheet
playable. Tested by `test_sheet_stats.py` (14, pure functions over documents — no database).


## What is already settled (do not reopen these)

Listed because a question that has been answered and then asked again costs a session. Each line names
the document that **owns** it, so it is read there rather than re-argued here.

| Settled | Owned by |
|---|---|
| The bucket is the character | `sheet-lifecycle-model.md` §"Snapshots: a bucket holds many actors" |
| A snapshot is a whole document plus a revision marker -- copy, do not diff | `sheet-lifecycle-model.md` |
| Every snapshot renders a real sheet, from **a document** and not from "the character" | `sheet-lifecycle-model.md`, and **Q13** here |
| The timeline is built from stored markers, not from timestamps | `sheet-lifecycle-model.md` |
| The base number is read out of the document, a stated check winning over a computed one | **Q2** here |
| Rolls carry three visibility modes | `roll-model.md` §"The visibility ladder" (the fourth is **Q4** here) |
| The cast is revealed rather than listed | **Q7** here |

What the survey settles **without** a user decision, and so is not a question at all: how Foundry
models and duplicates an actor, what the MeshNet bundle can already be handed, the embed's exact boot
contract, and whether the bundle may be extended in place or only consumed. All four are evidence in
`sheet-engine-survey.md`.

## The QA pass on a real sheet (2026-12-14)

Three complaints came out of reading one real sheet beside the embedded component's own rendering of
it: `/dossier/<slug>/sheet/<n>/` against the hub. Each is disposed here because two of them are
**not** defects, and the reading that made them look like defects was wrong - a handoff note claimed
the motivation sign was *dropped*, and the sign is added. This section exists so that does not get
re-chased.

**1. `Active skill (unnamed ...kill)` - ours, and fixed.** `_placeholder_name` took the last four
characters of the design's uid and showed them as if they were a key. When the uid is nothing *but*
the type - which is how a skill with no design chosen arrives - the type's own tail was quoted back,
so `activeSkill` printed as `Active skill (unnamed ...kill)` and `rep` as `Reputation (unnamed
...rep)`. A placeholder now quotes a tail only when the uid carries a key that is not the type:
`Active skill (unnamed)`.

The complaint named the right string and the wrong layer. What it also shows is that a skill arrived
with **no design identity at all** - and that is the same design the bundle renders as `???`, its own
marker for the same thing. Two renderers declining to name one design means the *document* carried no
name to resolve, and no amount of rendering work fixes that. Q9's rule - say you cannot name a thing
rather than invent one - is why the server says so at all, and it stands.

**2. `Support - Acceptance` on the server against `+,+,+` in the bundle - not a defect.** The document
states three motivations, each with `supportCause: true`. `_readouts` renders the stance as a word on
the row; the bundle renders it as a `+` glyph. Both say the same thing. The sign is rendered, and it
is rendered as a word - the note that said otherwise was simply wrong.

**3. "Aptitudes all 15" - unsubstantiated, and it needs the document.** The render reads whichever
half of the document states the aptitudes and reads both key families, so it cannot produce one value
for six aptitudes; a document stating six alike yields six alike, which is the correct sheet. The same
report also carries `COG 10 / check 30`, the opposite of "all 15" in one run, so the complaint has not
been pinned to a surface. Settling it needs the document that produced it or the `meshnet` frontend,
neither of which is on this box. It is not a Django-side defect until one of those says otherwise.
