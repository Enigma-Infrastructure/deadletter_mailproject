# The timeline read path: sheet states as lines

Status: **built 2026-12-03** -- the classifier, the anchor-names-its-state migration and the history
read model + hub rail all landed; the "## Built" section at the end answers §6 and lists what it
cost. The brief below is kept as written (it is the reasoning, and one of its guesses was wrong in a
way worth keeping). It exists because the plan for that work lived only in conversation, and the last
time a decision lived only in conversation the survey was committed truncated at Q13 and three
planned passes cited a page nobody could read.

Program status, the dated log and the rules for agents are in
`spacemarches-meshnet-handoff.md`. The model decisions this pass must *obey* are in
`sheet-lifecycle-model.md`; do not re-open them. The hub's shape, including where a rail is meant
to sit, is in `hub-page-plan.md` (**built**, rail included -- the one exception this line used to
carry closed on 2026-12-03).

**Read those three before starting.** Everything below is either a verified fact about the code as
it stands, or a thing to decide. Nothing below is a decision that is still open elsewhere.

---

## 1. The two ingredients, and what each one already has

| Ingredient | What it is | Already built | Missing |
| --- | --- | --- | --- |
| **States** -- `SheetRevision` | one retained sheet document per accepted save, with the change report that reached it | model + retention (`models.py:197`, migration `0015_sheet_revision.py`), unique on `(character, revision)`, `Meta.ordering = ["character", "-revision"]`; the diff layer (`sheet_embed_service.diff_sheet_documents`, `:340`); **one state renders on its own** (`sheet_render_service`, `views.character_sheet_revision`) | reading them as a **sequence**, and saying what each change *means* |

A state is written wherever a sheet is actually written, not only on the MeshNet save: `save_sheet_document` records one per accepted save (`sheet_embed_service.py:504`) and a narrative-condition change records one too (`condition_service.py:208`), in both cases unconditionally -- a save that changed nothing is still a state.
| **Anchors** -- `DossierTimelineEvent` | an authored node on the narrative rail: event, mission log, debrief, fork, throughline | model (`models.py:1172`), clearance-gated per row, owner-facing CRUD in the bucket console (`bucket_views.py:240`), a clearance-correct JSON read path (`clearance_service.serialize_timeline_event`, `:305`), and a **rendered rail** on the published review page (`_bucket_publication.html:46`, in authored-date order, with cipher unlocks for sealed entries) | the link to the state it produced; and the rail carries **anchors only**, so a character with forty saves and no anchor shows an empty one |

Both related names already hang off a character: `character.sheet_revisions`, and
`character.timeline_events` (`DossierTimelineEvent.character` is nullable, because an anchor may
name several participants from one scenario).

## 2. What is missing, precisely

* **The rail shows anchors and nothing else.** A rendered rail does exist -- the published review
  page's "Chronological Rail", which lists the anchors in authored-date order -- but no line on it
  comes from a save. A character that has been played on the sheet and never narrated by hand has an
  **empty rail**, which is most characters, because anchors are authored one at a time.
* **Nothing classifies a change.** The change reports are stored and complete, and
  `sheet-lifecycle-model.md` settles what they are for -- `deltas -> events -> narration`, with the
  narrator rewriting only the last step -- but no code reads a delta *as* an event. A morph swapped
  is `pointBuy.morphs.<uid>: {before: null, after: "7O13YYJMcejRbw1T"}`, and nothing says "sleeved
  into X".
* **Nothing links an anchor to the state it produced.** There is no `revision` field on
  `DossierTimelineEvent` and no event field on `SheetRevision`. `sheet-lifecycle-model.md` settles
  that a scenario wrap is "a commit, not a special write": the durable outcome goes through the
  normal save (becoming a state with its change report) *and* the meaning becomes an anchor. Those
  two rows are produced by the same act and nothing records that they are the same act.
* **Wall-clock retention is the only ordering the states have.** They are numbered; the fiction's
  time lives on the anchor (`occurred_on`).

## 3. The two clocks, and the rule that keeps them apart

`sheet-lifecycle-model.md` settles there is **no single authoritative clock**: a sheet carries
*authored* dates, and wall-clock (`createdAt`, `revisedAt`, a revision's `created_at`) is audit
only. Consequence for this pass, and it is a rendering constraint rather than a preference:

* a line shows **both** times, labelled, and never substitutes one for the other;
* nothing sorts the fiction by `created_at`, and nothing calls an authored date "when it happened"
  to the table;
* the one place a shared clock is right is inside a scenario, which is a `Situation` (built) and
  not this pass's problem.

## 4. Clearance: three gates that compose

A line is a *join* of two records, so it must not become a way around either one.

* **States** are read under Pass 2's rule: `sheet_visibility`, then owner-or-table, 404 rather than
  403 (`views.character_sheet_revision`). A past state can contain content since sealed, which is
  why history is narrower than the sheet.
* **Anchors** are read under the existing rule: `clearance_service.clearance_state` plus
  `is_published`, and `serialize_timeline_event` already returns a stub -- no title, no body -- for
  one the viewer has not cleared.
* **The joined line** is visible only when *both* sides are. A rail that showed a state because its
  anchor was public, or an anchor's title because its state was readable, would undo work already
  done; if that is ever wanted, it is a decision with a reason, not a side effect of a join.

## 5. Decided already -- do not re-open

* Every accepted save is retained as a state; pruning is a later decision and not a silent default.
* Anchors are Django rows, not document content, because farcasting and throughlines query across
  characters.
* The change report is mechanical and complete: JSON `path`, one of four `op` values
  (`changed` / `added` / `removed` / `truncated`), and both sides. **Meaning is deliberately not
  there** -- `test_sheet_timeline.py` says so in its own docstring, and classifying a morph swap as
  *sleeved into this body* rather than a whim is this pass's work.
* `SheetRevision.changes` skips `createdAt`/`revisedAt`/`revision` at the root, so the bookkeeping
  that moves on every save does not claim a character changed.

## 6. To decide in this pass, before the read model is written (all five answered -- see "Built")

1. **How does an anchor name its state?** Options: a `revision` integer on the event (matches the
   marker the document already carries, no new join table); a nullable FK to `SheetRevision` (strict,
   but the row is a snapshot and could be pruned later); or nothing, and the rail infers the state
   by `created_at` proximity (do not -- it makes the fiction's history depend on save times).
   Whatever is chosen is a migration and the first thing this pass does.
2. **What does an unclassified change read as?** Raw paths are not narration. Answer for the
   majority case first: most states will have no anchor and a change report of a handful of paths.
3. **How are states with no anchor drawn?** The rail is meant to carry meaning; a sheet that was
   saved twenty times is twenty lines that mostly mean "still working on it".
4. **Where does the rail live?** `hub-page-plan.md` §6 puts it on the hub; the hub is now built, so
   that gate is open and the rail goes there (it did).
5. **What a change *names* when it names a design.** `play-layer.md` Q4/Q8/Q19 gate the passes after
   this one and so do not block it -- but Q19 (whether a design outside the bundled set can ever be
   named) lands here first: a change report carries a raw uid, and a line that reads
   "`7O13YYJMcejRbw1T` changed" is how that question gets answered badly by default.

## 7. Not in this pass

* ~~Fork / throughline / ancestry visualisation. Markers exist (`SheetRevision.revision`,
  `DossierTimelineEvent.parent`) and the graph is its own pass.~~ **That pass happened** -- "Built
  2026-12-03b: the graph beside the rail", at the end of this document.
* The scenario instrument, and auto-anchoring on a wrap.
* Retention or pruning of states.
* Any write path. This pass reads.

## 8. What will pin it

The read model gets a service test in the style of `sheet_stat_service` (a pure function over rows,
no page), and the surface gets a route test for the authorization matrix in the style of
`test_sheet_render.RevisionRouteTests`. Two properties are worth a test of their own, because both
are easy to lose: a line is invisible when **either** side is invisible (§4), and the fiction's
order comes from authored dates while the audit order comes from `created_at` (§3).

---

## Prep done 2026-12-03

Verified against the code rather than remembered: the two related names, the state renderer and the
route that serves one, the four `op` values and `SAVE_BOOKKEEPING_KEYS`, the unique constraint on
`(character, revision)`, `DossierTimelineEvent`'s full field list and `Meta.ordering`
(`occurred_on`, `sort_order`, `id`), the bucket console's CRUD, `serialize_timeline_event`'s stub
path, both call sites that record a state, and where each surface currently stands. Nothing in this
document was written from the conversation alone.

**The local database has nothing to read.** It holds 9 characters, **0 states** and **0 anchors**:
no sheet has been saved through the endpoint since `0015` landed, so retention is proven by
`test_sheet_timeline.py` (which posts to the real endpoint) and not by any row a person made. So the
first step of this pass is to produce data -- save one sheet twice through the MeshNet door -- before
trusting any conclusion drawn from a local page, in either direction.

One correction to the plan as it was spoken: "revisions -> lines" is only half the pass. The states
already render **one at a time** (Pass 2) and the anchors already have a rendered rail, so what is
missing is the **sequence** and the **classification**, not another surface. The join -- how an
anchor names the state it produced -- is what would put a state in the fiction's order, and without
it a state has only its wall clock. That is why it is the second question, not the first.

**And a correction to this document's own first draft, kept because the mistake is instructive.** It
claimed the anchors had "no page", which was reached by reading `dossier_review.html` and stopping
there. The rail is rendered by `_bucket_publication.html`, which that page *includes* -- the same
file whose uncommitted peer edit this session had to stage around. What a page shows is a claim about
its includes as much as its own text, which is the lesson `hub-page-plan.md` already records in other
words: grep whatever renders the thing, not only the file you opened.

---

## Built 2026-12-03

Scope was the three things the user picked: a **classifier** that reads a change report as events,
a **`revision` on `DossierTimelineEvent` so an anchor names the state it produced**, and the
**history read model + hub rail** that renders states and anchors as ordered lines. The §6 questions,
answered:

1. **How an anchor names its state** -- a nullable `revision` integer plus the character it belongs
   to (`DossierTimelineEvent.character`, already there, made non-null when a revision is set by a
   `CheckConstraint`). No join table and no FK to the snapshot: the marker matches the one the
   document already carries, and a state that is ever pruned leaves a line that still says what it
   said. The event is `KIND_NOTE` ("Note on a save") when it names a state, because a revision marker
   with no sheet beside it means nothing -- which is what the constraint enforces
   (`spacemarches_event_revision_is_a_note`, migration `0023`: a revision implies the note kind, and
   `bucket_timeline_save` forces the kind rather than trusting the console's own control).
2. **What an unclassified change reads as** -- a **fact in the schema's own words**: "Raised
   Athletics 30 → 40". Nothing is dropped: every delta becomes an event, and the ones no rule claims
   are emitted as facts rather than silently discarded. The rules that *do* claim a delta (sleeved
   in, left a morph, skills, aptitudes, collection entries, mind wiped) write meaning; the rest are
   the record speaking plainly.
3. **How states with no anchor are drawn** -- under an "Saves nobody has dated yet" heading, newest
   first, capped at twelve with the remainder **counted** rather than hidden. A save enters the
   fiction's order only by being given a dated note, so an undated save is never quietly promoted to
   "when it happened".
4. **Where the rail lives** -- the hub, immediately before the governance panels, gated `{% if rail %}`.
5. **Naming a design** -- `design_name_by_key` resolves a uid to a name from the bundled fixture; a
   uid it cannot resolve reads as "a skill" / "a morph" / "a trait", **never as the raw uid**. Q19
   (can a design outside the bundled set ever be named) stays open where it was, but its default
   answer is no longer the bad one.

**Artifacts.** `services/sheet_event_service.py` (the classifier), `services/sheet_history_service.py`
(the rail read model), migration `0022_timeline_event_states`, `templates/.../_rail_line.html` + the
panel in `dossier_hub.html`, `bucket_views._state_options/_state_from_post`, the console's "Note on a
save" select, `admin.py`, and `views._character_rail`. Tests: `test_sheet_events.py` (34),
`test_sheet_history.py` (27), `test_hub_rail.py` (17), `TimelineStateNoteTests` in
`test_bucket_console.py` (8).

**The mistake this pass made, kept because it is the §2 lesson again.** The rail renders a sealed
note as a lock -- except it did not: a stub from `serialize_timeline_event` had no `character_id`, so
the read model could not attach the note to its state and the note *vanished* instead of showing as
sealed. It was caught by the hub test asserting a lock was visible to a reader who had not cleared
it, and fixed by putting `character_id` (and `revision`) on the stub: sealing hides the words, not the
existence of the line or where it belongs. Both are now pinned in `test_dossier_bucket.py`.

**Still open.** The local database holds 9 characters, **0 states and 0 anchors**, so every claim
here is proven by tests and not by a page a person has looked at; the first browser check of state +
note + rail on real data is still owed. Classification is read-time only by design (§5), so no
migration is needed to improve a rule.

---

## Bug pass on what was just built (2026-12-03)

Three defects, all of them found by reading the new code against its own promises rather than by
anything failing, and all three the same shape: **a line that was not there and did not say so.**
Two of them were in the rail's note attach, one in the classifier's naming.

1. **A second note on one save silently overwrote the first.** The attach was a dict keyed by
   revision, so two notes naming the same state kept the last and dropped the other -- and it was
   not merely unattached, it appeared *nowhere*: it had a revision, so it was excluded from the
   standalone nodes as well. The attach is now a **slot**: exactly one note becomes the save's own
   line (a dated note first, since being dated is what puts a save in the fiction, then the
   author's tie-breaker, then the row itself), and every other note stands beside it. This is the
   rule the rail already applied to the undated cap -- a cap on saves must not be a way to lose
   somebody's words -- applied to the attach.
2. **A note naming a save that is not on the rail vanished.** Same cause: it had a revision, so it
   was not a standalone node, and it matched no state. Reachable the moment anything prunes a state
   or an admin edits a marker, and it is why the marker is deliberately not a foreign key. Such a
   node now stands on its own, and so does one whose `revision` cannot be read at all: the read
   model never drops a row because of which save it points at.
3. **An aptitude whose key could not be named printed the raw key.** `_describe_path` fell back to
   the uid for the aptitude branch while every other branch describes an unnamed thing as "a skill"
   / "a morph". The fallback is now "an aptitude", which is what the module's own third rule says:
   a name comes from data or not at all. (An aptitude *appearing* stays a fact rather than a
   meaning -- aptitudes are laid down at creation, and a removed one reading
   `"Willpower: lost 20"` in the schema's words is pinned by a test, so the bug pass left it.)
   Not fixed but worth recording: a **gained skill** does get a meaning now
   ("Gained Athletics (skill)"), because spending rez on a new skill is the most common thing a
   save does and burying it in the change list read as an oversight rather than a rule.

The pins: `NothingIsLostTests` in `test_sheet_history.py`, including one test that asserts the
property all three broke -- **every node and every state appears on the rail exactly once** -- plus
two on the hub page, two in `test_sheet_events.py`, and the dead `field`/`Sequence` imports the two
new modules had left behind. Dead imports elsewhere (`views.py`, `bucket_views.py`,
`clearance_service.py`, and most test modules) were found by the same sweep and deliberately left:
they predate this pass and touching them is somebody else's diff.

---

## Built 2026-12-03b: the graph beside the rail

§7 of this brief put fork / throughline / ancestry visualisation out of *that* pass, with the note
that "markers exist and the graph is its own pass". This is that pass, scoped by
`scenario-instrument.md` §10, and its first act was to check the markers before designing anything --
which is also what the user asked for ("only if the infrastructure is there to support it"). The
answer split the brief's three wishes into one that the data supports and two that it does not.

### What the data supports, and what was built

**A node, the path above it, and the paths off it.** `DossierTimelineEvent.parent` is a self-FK with
`related_name="branches"`, the console already accepts a `parent` (scoped to the same dossier, and
excluding self-parenting), the clearance read path already emits `fork_of`, and the rail already
draws a `branch` chip. Nothing new was needed on the model: no field, no migration, no write path.

* `services/timeline_graph_service.py` -- `anchor_family(event, request, viewer, *, render=None)`
  returns the node, its `ancestors` (nearest first, walking `parent`), its `branches` (one level
  down), and the two facts that keep a walk honest: `truncated` and `cycle`. It is a read model in
  the style of `sheet_history_service`, not a page.
* `views.dossier_anchor` + `dossier/<slug>/anchor/<pk>/` + `templates/.../anchor_detail.html` -- the
  page a line opens onto: what was written, both clocks, the save a note is about (the
  anchor-names-its-state join, now walkable in both directions), the path it branched from and the
  branches off it. Reached through the hub's door, 404 rather than 403 throughout, and **narrower
  than the embed** in the same way `character_sheet_revision` is.
* The rail walks into it: `sheet_history` takes a `node_url` beside its `state_url`, so a node's
  title (and the note attached to a save) opens, and the `branch` chip links to *what it branched
  from*. A line that cannot be opened is a line a reader can only look at.

### The decisions this pass made, and why

1. **A node the viewer may not know about is absent, not a stub -- and the walk passes through it.**
   Two different questions live here and `timeline-read-path.md` §4 says so: whether a line is
   *there* is publication (`is_published`, owner's alone), and whether its words are readable is
   clearance (a stub). The new `clearance_service.timeline_event_readable` words the first one once,
   and **`character_rail_nodes` now calls it too** -- it was that rule written inline, and two
   answers to one authorization question is how a rail and a graph start to disagree. The walk goes
   *through* an unreadable ancestor rather than stopping at it: the nodes above it are still the
   viewer's to read, and letting somebody else's draft decide what an owner sees would be the draft
   governing, which is the fault this whole layer exists to avoid.
2. **The walk is bounded twice, and says when it stopped.** `MAX_ANCESTRY` (32, the same bound
   `Situation.chain` keeps) counts *steps*, not listed lines, so a hostile chain of unreadable nodes
   costs 32 queries and not one more. A ring stops the walk with `cycle` set: the console excludes
   self-parenting and nothing excludes a ring of three, and a page must not be able to walk a loop.
   A reader is owed the difference between "this is the whole path" and "this is as far as I went",
   which is the same promise the rail keeps when it counts the saves it is not showing.
3. **Throughlines get a page and no traversal.** `KIND_THROUGHLINE` is a kind, not a link: nothing
   on the model says which nodes share one, so nothing here invents a thread out of a shared title --
   two entries can honestly be called the same thing and be about different lives. This is pinned by
   a test (`ThroughlineTests`) so that the omission is a decision on the record rather than a thing
   nobody got to.
4. **No canvas.** One level down and one chain up: the graph is a page, and drawing a whole ancestry
   is the separate spatial work `scenario-instrument.md` §8 excludes.

### What the data does not support, recorded rather than faked

* **"The two situations a fork diverges between"** (§10). No anchor names a situation: there is no FK
  from `DossierTimelineEvent` to `Situation` in either direction. That is also a gap the **wrap**
  exposed -- a `KIND_DEBRIEF` anchor is titled with its situation but cannot point at it, so a reader
  can find the scene's line on a rail and not the scene. A `situation` FK on the anchor (nullable,
  `SET_NULL`) would close both; it is a model change plus a migration and belongs with the scenario
  phase that is still deciding its own shape, not with a read-only pass.
* **Walking a throughline across characters** (§10). Needs an identity for a thread (a slug, a row to
  hang nodes off, or a link table). `KIND_THROUGHLINE` alone is a label. Deciding what a throughline
  *is* is a model question, and inventing one here would be inventing a name from a title.

Both are recorded in `scenario-instrument.md` §7's list of open decisions rather than left as
surprises.
