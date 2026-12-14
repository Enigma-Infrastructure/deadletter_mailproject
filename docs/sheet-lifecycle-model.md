# The sheet lifecycle: sources, sheets, and what happens to a character afterwards

A working model for the distinction between **creating** a character and **playing** or
**narrating** one, written down before more code depends on it. It separates three
things that today share one document, says which of them the embedded sheet may edit,
and sets out how the timeline gets populated without anyone typing it in.

## The three stages

| stage | the question it answers | who computes it | what it produces |
|---|---|---|---|
| **Source** | *who could this be?* | a generator: Life Path tables, Point Buy budgets, Sandbox assignment | a draft sheet **plus an audit trail of how it was reached** |
| **Sheet** | *who is this?* | the player, on the dossier page | the record: the character that exists, mutable, clearance-gated |
| **Play / narration** | *what has happened to them?* | events, not generators: sleeving, resleeving, farcasting, backups, stashes, reputation, trauma | a **line** through those states, with anchors on it |

The source stage is already modelled and already keeps an audit trail. `LifepathSession.state["history"]`
is an append-only log whose entries read `{step, table, roll, title, detail}` — literally
*"this event changed XYZ"* — and at finalize it is written into the record as
`raw_data["lifePath"] = {session_id, sheet, history}`. A comment in `lifepath_service`
states the rule that block lives by:

> The lifePath audit trail is preserved inside raw_data (it is stripped from the
> serialized MeshNet view by serialize_generated_character).

So the pattern the timeline needs is not new here. It exists for creation, it is kept in
the stored record, and it is dropped only from the file handed to MeshNet.

## What this means for the document

A stored sheet document is an envelope of blocks, and the block-ownership rule already in
`sheet_embed_service.stored_document` is what keeps them from colliding: *a component owns
the blocks it sends; silence preserves everything else; inside its own block it is
authoritative, so deletions stick.*

That leaves one real tension, and it is the one this message names. **The block the
builder edits is a *builder* schema.** `PointBuyModel` is `additionalProperties: false`
and holds aptitudes, budgets, skill packs, sleights, ego traits, morphs, gear as *choices*.
It has nowhere to put a wound, a trauma, a resleeve date, a backup, a favour owed, or the
fact that a character has aged four years since the sheet was last opened. A sheet that is
*being played* is not that document, and forcing it to be would mean abusing a schema that
refuses extra keys.

Proposal, needing your call before anything is built on it:

- `pointBuy` stays the **build block** — the generator's output and the thing the embedded
  builder may tweak. Serializes to MeshNet unchanged.
- `lifePath` (and equivalents) stay the **source blocks** — written once by their generator,
  never written by a sheet save. The block-ownership rule already enforces this for free.
- a new `sheet` block would be the **living record**: the fields that change because things
  happened, plus the anchors that point at states (`morph_change`, `ego_loss`, `mind_wipe`,
  `backup`, `gear_stash`, `farcast`). This is what a play/narration surface edits.

Today build and play are conflated because the builder is the only editing surface that
exists. Splitting them afterwards is cheap; entangling them further is not.

**Corrected 2026-12-14 (D72).** The proposal above — that `pointBuy` and its siblings stay the
document's blocks and that the document stays the sheet — was written while MeshNet's schema was
treated as the thing a sheet *is*. The authority has since been put on Django: *"I'm focusing on django
authoritative"*, with a sheet named as *"compendium + custom fields"*, populated from four sources. The
blocks stay the **wire format** between the two; they stop being the record. The brief is **§54 of
`mesh-app.md`**. The block-ownership rule below is unaffected: it governs a save, not what is stored.

## How the timeline fills itself

Answering the earlier question — yes, and in two layers, because only the first layer is
mechanical:

1. **Mechanical, on the server, at save time.** Both documents are in hand: the one stored
   and the one posted. A field-path diff yields `{path, before, after}` for every change —
   skills raised, a morph swapped, gear removed, an aptitude moved. Django is the only place
   this can be computed honestly, because Django is the only side that sees both states.
   This is cheap, exact, and cannot be faked by a client.
2. **Classified, into narrative.** A rule layer maps deltas (and anchors) to events with a
   `title` and `detail` — the same shape the lifepath history already uses. `morphs` changed
   → *"sleeved into X"*. Ego traits emptied → *"mind-wiped"*. Gear removed while a stash
   block gained → *"cached gear"*. Reputation delta → *"called in a favour, now owed"*.

So the pipeline is `deltas → events → narration`, and the narrator only ever rewrites the
last step. Nothing has to be typed in to make a timeline exist; the entries arrive from
changes that were going to be saved anyway.

**Built 2026-12-03:** the rule layer is `services/sheet_event_service.py`. It classifies at read time
over the stored change report, so a better rule re-reads old history instead of paying a migration, and
a delta no rule claims is emitted as a fact in the schema's own words rather than dropped — the rule
this document's "nothing has to be typed in" paragraph implies but does not state.
`timeline-read-path.md` holds the read path.

One open question with real consequences: **deltas can be computed because both documents
are compared, which needs either the previous document or a retained revision.** Keeping
each accepted save as a revision gives the timeline something to point at (a state with a
marker, which is exactly what anchors need); diffing against the live record alone is
cheaper but forgets what a state looked like. **Settled in "Decisions" below** — the answer was both:
the documents are compared *and* every accepted save is kept.

**A claim here was wrong, corrected 2026-12-05, and the error is worth the lines it costs.** It said
`DossierSection`, `DossierTimelineEvent` and `ReputationGrant` were "produced only by `bucket_views.py`
and nothing else writes them". `DossierTimelineEvent` was *already* written by `condition_service.py`
when this was written (`_record_anchor`, on a narrative-condition change), so the sentence was false on
the day it was committed — and it is a false of the misleading kind, because it tells a reader where a
row cannot come from. The writers, verified 2026-12-05:

* `DossierTimelineEvent` — `bucket_views.bucket_timeline_save` (the console),
  `condition_service._record_anchor`, and `wrap_service.wrap_situation` (one `KIND_DEBRIEF` anchor per
  participant and each committed condition's own anchor, added 2026-12-03);
* `SheetRevision` — **one** function, `sheet_embed_service.record_sheet_revision`, called by
  `save_sheet_document` and by `set_condition`; a revision therefore cannot disagree with the change
  report that reached it;
* `DossierSection` and `ReputationGrant` — `bucket_views.py`, which the sentence got right.

## Reference pass: the Foundry Eclipse Phase 2e system

Done against the upstream community system (`Bubz43/ep2e`, branch `master`, commit
`88474c5`, v1.3.3, Foundry 13). Read as a reference and not a template: it settles the
vocabulary the play layer needs, and it shows where a tabletop implementation is *lossy*,
which is exactly where a web one has room to be better.

**Chargen and play are two applications, not two modes.** Generation is the
`<actor-creator>` element (`src/entities/actor/components/actor-creator/actor-creator.ts`),
opened from the Actor directory; play is `ActorEPSheet` with a drawer set (Resleeve, Time,
Network, MentalHealth, …). Nothing marks a played character as "in creation" -- the only
build-time residue is a `purchaseLog` field the current source never writes. A builder
schema serving a played character as a *different* document is how the table already
behaves.

**The mutable units have identity.** Traits, sleights, psi, substances, armour, software
and every weapon class are Foundry *items* with their own `_id` (17 types,
`template.json`); skills, aptitudes and reps are plain fields. A change to a piece of ware
is therefore an event *about that thing*, not an edit to a field -- and it can only be
narrated as one if the play layer keeps identity too. Even non-item sub-records
(motivations, tasks, assets, psi influences) carry generated ids (`StringID<T>`,
`src/features/feature-helpers.ts:13`).

**Where it is lossy, and this model should not be.** The current morph is not a record but
a whole actor snapshot stored in flags (`models.ts:59`), so ego-versus-sleeve ownership is
*derived* (`trait.source`, `wareType && equipped`, `Character.setupItems`) and resleeving
is a delete-and-re-add of items (`character-view-resleeve.ts:177`). Nothing can answer
"which morph did this tray belong to". Here a morph is a record with a current-sleeve
pointer and ownership stated rather than inferred.

**Play-layer concepts a builder has no room for** (per-ego unless stated). The damage track
`physicalHealth {baseDurability, damage, wounds, ownHealTickStartTime, damageRepair,
woundRepair, log}` with derived durability, `woundThreshold = ceil(DUR/5)`, `woundsIgnored
≤ 3` and a −10 wound modifier (`src/health/health.ts:168`), plus timed damage-over-time
dots; synthetic `firewallRating`/`meshHealth` and infomorph `meshHealth` beside a *mental*
track `mentalHealth {alienation, helplessness, violence, damage (stress), wounds (traumas),
lucidity, insanityRating, traumaThreshold}`. Reputation is `reps: Record<RepNetwork,
{score, track, refreshStartTime, minor, moderate, major}>` where the minor/moderate/major
counters *are* the favours, each network with its own refresh timer -- it confirms favours
and score are separate structures, as the grant ledger assumes. Downtime is
`accumulatedTimeStart` plus `tasks[]` (`{startTime, timeframe, timeTaken, paused, failed}`),
and healing is tick-based against `RecoveryConditions normal|poor|harsh`.

**Time is a world clock.** Every timed thing -- heal ticks, reputation refresh, recharges,
task timeframes, drug onset, psi duration -- measures against one GM-advanceable world time
(`src/features/time.ts`, `advanceWorldTime()`), rendered as an After-Fall date from
`StandardCalendar {worldStartYear: 10}` plus a configurable `yearStart`. A character's own
elapsed time is only a downtime bank. That settles the question below toward an in-fiction
clock: the scenario's time belongs to the world, and a character's elapsed time is a balance
held against it.

**Deliberately absent upstream**, and so ours to design rather than copy: backups and
cortical-stack age (the localization keys exist, nothing writes them), farcasting and
egocasting as anything but prose on a gear item, psychosurgery as a duration, and
maturation. Those are precisely the anchors named above -- which suggests they really are
the parts a build-to-play bridge has to invent.

## Decisions

Settled with the user after the reference pass.

**Every save is retained, not only the classified ones.** Each accepted save is a state
(`SheetRevision`, built): the document whole as it stood afterwards, the change report that
reached it, and who saved it. A retained state is what an anchor, a fork or a throughline
points at, and the diff carries the before side, so the state it came from needs no second
row. The cost is real -- a much-saved sheet stores its document many times -- and pruning
is a later decision, not a silent default now.

**Anchors are Django rows.** `DossierTimelineEvent` already exists and is empty. Rows are
queryable across characters, which is what farcasting, backups and a throughline need
because they touch more than one character; the document stays the character's own record.

**There is no single authoritative clock.** A world clock is right for a table sitting in
one place at one time and wrong for this one: characters are built and written across the
whole timeline, pre-Fall included. A sheet therefore carries *authored* dates rather than a
stamp from a shared clock. Wall-clock time stays for audit (`createdAt`, `revisedAt`, a
revision row's `created_at`) and is not the fiction's time. The one place a shared clock
does make sense is inside a tracked scenario, where in-fiction time is actually measured.

## The simulspace question: neither a build block nor a play block

Raised by the user against the first decision, and it is the load-bearing one, so it is
answered here rather than assumed. The framing: a *simulspace* -- a scenario with one or
more active players plus NPCs, where short-term play happens -- is not obviously a build
block or a play-state block on anyone's sheet. Play splits in two around it:

* **during** a scenario, short-term state (what is in someone's hands, who is wounded right
  now, what time it is inside) belongs to the scenario. In Foundry this lives on the
  canvas/scene, not on the actor;
* **at the end**, a wrap-up commits the durable consequences -- lasting trauma, a wound that
  will not heal on its own, a new morph, a favour spent -- back to each character. *That*
  is the save that reaches the timeline.

So a scenario is a **third kind of record**: a situation, not a character, and not a block
on one.

* It has **participants**, not contents: it references characters (and NPCs, which may be
  characters with no dossier of their own) rather than owning them. A character in a
  scenario remains its own record on its own sheet, which is what lets the same character
  appear in two scenarios, or in none for a year.
* It carries **its own in-fiction clock** -- the one place a shared clock is right -- along
  with its simulspace/location, its transient state per participant, and its status
  (active / wrapped).
* Its wrap is a **commit, not a special write**: each participant's durable outcome goes to
  that character's sheet through the normal accepted save (so it becomes a revision with its
  change report), and the meaning of the scenario becomes anchors (`DossierTimelineEvent`
  rows, which may name several participants from one scenario). One write path for sheets,
  one meaning layer for anchors.
* A Foundry-style spatial canvas (tokens, maps, ranges) is a *separate* question from the
  state model. The record and the clock are what is needed first; a spatial view can read
  them later without either changing.

**A sheet carries one durable state, and it is coarse** (settled by the user, and built).
Not a wound track carried between sessions, and not a copy of the scenario either: one
condition at a time -- unscathed, hobbled, captured, dead -- because that is the state a
campaign actually remembers. The fine-grained state of play stays in the scenario where it
happened; a wrap *collapses* it into this. Beyond scenarios, the same block is where the
narrative frame resolves: which alley or corps clinic someone heals in, whether it is paid
for with reputation or resources, time served as someone's prisoner.

The vocabulary is data rather than an enum (`NarrativeCondition`, seeded by
`seed_narrative_conditions`), split by scope: durable conditions a sheet may hold, and
situational ones -- a chase, a fight, planning, off-screen -- which end with the scenario
and which a sheet therefore refuses. A sheet stores the slug and the wording is resolved at
read time, so a vocabulary can be re-worded without rewriting history. Mechanical notes are
text and nothing is enforced: this is a record, not a rules engine.

**One durable state, or one per iteration?** The block carries the *instance* its state
belongs to as free text, because forks and backups are already anchors and a dead alpha fork
must not kill the continuation. That is enough while forks are anchors; if forks ever need
concurrent live state, the condition moves onto the instance and the sheet shows the active
one. Not built, and cheap to build when something needs it.

## Snapshots: a bucket holds many actors (2026-12-02)

Stated by the user, and it settles the shape of the hub:

> the 'hub' of a character needs to hold many different timeline 'snapshots' of that character. (In
> foundry terms, like duplicating a character sheet to get a backup.) Whatever our django
> implementation does, it needs to support nicely rendered character sheets on *each snapshot* (In
> foundry terms, each sheet is an 'actor' of the larger bucket. Eventually, we will be utilizing the
> 'timeline' feature to visualize/render the relationships between those snapshots/characters.)

Read precisely, this says four things about the Django model:

1. **The bucket is the character.** A `CharacterDossier` is not a folder of unrelated sheets; it is
   the character, and the hub is its face.
   ***Corrected 2026-12-14 (BD1 - `spacemarches-dossier-bucket-spec.md` section 7): the bucket is
   the *dossier*, and a character is one kind of dossier. A location, a threat, a polity or a thing
   is tracked the same way, and the timeline, sections and clearance in this document were already
   keyed to the dossier rather than to a character. The four points below stand; only their subject
   widens.***
2. **A snapshot is a whole document plus a revision marker** — the rule this document already holds.
   Duplicating a sheet is how Foundry takes a backup, and it is how we take one too: copy the
   document, don't diff it.
3. **Every snapshot renders.** Not "the character renders, and old snapshots are data": the sheet
   component must accept **a document** and render it, so a snapshot taken a week ago looks like a
   sheet and not like a row in a history table. This is a constraint on the renderer, and it is the
   reason a "load the character" embed contract cannot serve this.
4. **The timeline is the relationship read path.** Forks, throughlines and ancestry are visualised
   over snapshots, which is why the revision marker has to be *stored on the document* rather than
   inferred: the graph is built from markers, not from timestamps.

Consequence for the doors between pages: the roster's per-sheet actions are where a snapshot is
**taken**, and the hub is where the snapshots of one character are **seen**. Neither is folded into
the other.

## D72 — Django is authoritative: a sheet is compendium plus custom fields (2026-12-14)

The brief is **§54 of `mesh-app.md`**, registered there because it is a build brief and this document
is the model it revises. In one line, what it changes here: a sheet stops being *the document* and
becomes *compendium references plus custom fields*, populated by four methods — lifepath, pointbuy,
import, hand-submitted — of which `source_system` names two today. Three questions are left open for
the user: **Q1** which "import" means (a character file, or the corpus), **Q2** whether rows are the
record or an index over it (**the load-bearing one**), and **Q3** what becomes of the embedded
builder's authority. Read §54 before building anything further on the block model above.

### Where D72's rows hang (slice 2a, `fb34fc5`; re-keyed `f1112b5`)

Slice 2a (`mesh-app.md` §56) makes the rows the record and gives them a record of their own: `Sheet`,
holding the document's `remainder`, the sheet's source and its revision marker. The rows hang off
`Sheet` rather than off the dossier or the character, so neither anchor had to be settled twice.

**`Sheet` belongs to the dossier**, which is the model above: the tracked entity owns it, and the
timeline, the anchors and the throughlines already land there (BD1, bucket spec §7). The character is
the *actor wearing* the sheet — what `Sheet.character` names, and what every code fact pointed at
(`raw_data` is the document the rows replace, `SheetRevision` beside it) — and it is nullable, because
a location's or a polity's sheet has no actor. A dossier may hold several sheets, one per actor, which
is the snapshot sentence above read literally.

***Corrected in place 2026-12-14.*** This section first recorded the actor as the owner and left the
dossier's case **open** — the two readings were one FK apart. The user answered the other way the same
day (migration 0044, `mesh-app.md` §58), and because the rows hang off `Sheet` nothing here about the
rows changed.
