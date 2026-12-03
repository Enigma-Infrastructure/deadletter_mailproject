# The timeline read path: sheet states as lines

Status: **prepared, not built.** This is the brief for the pass that reads a character's retained
sheet states (and its anchors) back out as something a person can read. It exists because the plan
for that work lived only in conversation, and the last time a decision lived only in conversation
the survey was committed truncated at Q13 and three planned passes cited a page nobody could read.

Program status, the dated log and the rules for agents are in
`spacemarches-meshnet-handoff.md`. The model decisions this pass must *obey* are in
`sheet-lifecycle-model.md`; do not re-open them. The hub's shape, including where a rail is meant
to sit, is in `hub-page-plan.md` (built, except that rail).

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

## 6. To decide in this pass, before the read model is written

1. **How does an anchor name its state?** Options: a `revision` integer on the event (matches the
   marker the document already carries, no new join table); a nullable FK to `SheetRevision` (strict,
   but the row is a snapshot and could be pruned later); or nothing, and the rail infers the state
   by `created_at` proximity (do not -- it makes the fiction's history depend on save times).
   Whatever is chosen is a migration and the first thing this pass does.
2. **What does an unclassified change read as?** Raw paths are not narration. Answer for the
   majority case first: most states will have no anchor and a change report of a handful of paths.
3. **How are states with no anchor drawn?** The rail is meant to carry meaning; a sheet that was
   saved twenty times is twenty lines that mostly mean "still working on it".
4. **Where does the rail live?** `hub-page-plan.md` §6 puts it on the hub; `hub-page-plan.md` is
   still *proposed* with three open decisions of its own, one of which is the hub's route shape. If
   the rail needs the hub, that gate comes first.
5. **What a change *names* when it names a design.** `play-layer.md` Q4/Q8/Q19 gate the passes after
   this one and so do not block it -- but Q19 (whether a design outside the bundled set can ever be
   named) lands here first: a change report carries a raw uid, and a line that reads
   "`7O13YYJMcejRbw1T` changed" is how that question gets answered badly by default.

## 7. Not in this pass

* Fork / throughline / ancestry visualisation. Markers exist (`SheetRevision.revision`,
  `DossierTimelineEvent.parent`) and the graph is its own pass.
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
