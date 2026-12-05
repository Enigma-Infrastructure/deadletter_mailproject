# The scenario as an instrument (Q6)

Status: **started 2026-12-03** -- the wrap (§4's second step, and §7's recommended first slice) is
built; see the section at the end. The brief below is kept as written, because the decisions it
puts to the user are still what the rest of the phase waits on. It is the brief for this phase,
written before it started and verified against the code rather than remembered. It exists for the reason `timeline-read-path.md`
did: the last time a plan lived only in conversation, the survey was committed truncated at Q13 and
three planned passes cited a page nobody could read.

Read these first, in this order:

1. `sheet-lifecycle-model.md` §"The simulspace question: neither a build block nor a play block" --
   the model this pass must obey. It already settles what a scenario *is*;
2. `play-layer.md` Q5, Q6, Q7, Q11 and Q18 -- the decisions this brief obeys. Each is now stated
   **once**, in its own numbered entry, with the evidence pointed at from there;
3. `timeline-read-path.md` -- what the wrap's *meaning* now lands on (built: a note names the state
   it produced);
4. `hub-page-plan.md` for where a scenario would sit in a character's record.

**Nothing below is a decision that is still open elsewhere.** Everything marked "verified" was read
out of the code on 2026-12-03.

---

## 1. What a scenario is, in the settled model

From `sheet-lifecycle-model.md`, and these are the constraints rather than suggestions:

* A scenario is a **third kind of record**: a situation, not a character, and not a block on one.
* It has **participants, not contents** -- it references characters (and NPCs, which may be
  characters with no dossier of their own) rather than owning them. "A character in a scenario
  remains its own record on its own sheet, which is what lets the same character appear in two
  scenarios, or in none for a year."
* It carries **its own in-fiction clock** -- "the one place a shared clock is right" -- along with
  its simulspace/location, its transient state per participant, and its status (active / wrapped).
* Its wrap is **"a commit, not a special write"**: each participant's durable outcome goes to that
  character's sheet through the normal accepted save (so it becomes a revision with its change
  report), and the meaning of the scenario becomes anchors (`DossierTimelineEvent` rows, which may
  name several participants). **One write path for sheets, one meaning layer for anchors.**
* Situational `NarrativeCondition`s (a chase, a fight, planning, off-screen) **end with the
  scenario**; durable ones reach the sheet. A wrap *collapses* the fine-grained state into the
  coarse one the campaign remembers (unscathed / hobbled / captured / dead), which is why
  `NarrativeCondition.severity` exists: it "decides which one a scenario collapse lands on when a
  character ends up in several."
* A spatial canvas (tokens, maps, ranges) is a **separate question**; the record and the clock come
  first.

Q5's correction adds the shape of the thing being sequenced: a situation is a kind of **Simulspace
narrative** -- "like Ren'Py on a Foundry table" -- with **content** (stories, prompts, self-guided
questions, enemies, actors, a cast, or any combination) and a **driver** (a self-guided engine, or a
logged-in storyteller prompting by hand). Q6 then follows: **a scenario is a sequence of Simulspace
narratives**, so it is built *after* a narrative can be loaded and driven.

## 2. What exists today (verified)

| Piece | State | Where |
| --- | --- | --- |
| `Situation` | built | `models.py:1296`, migration `0017`. `kind` (simulspace / scene / encounter, "more kinds are expected"), `parent` self-FK (`children`) — **containment**, `status` (active / wrapped), `clock_label` (authored in-fiction time), `created_by`, `chain()` (outermost first, guarded at 32 deep), `is_wrapped` |
| `SituationParticipant` | built + admin | `models.py:1385`. `situation`, optional `character`, `label` (stored, not read through the character), `role`, `revealed`, `order`; unique per `(situation, character)` where the character is set — extras are exempt |
| `TestRecord` | built + admin | `models.py:1457`. `situation` (nullable: a demo roll from a character's own sheet), `character` or `actor_label`, `test_type`, `sheet_revision` (the revision the roll read), the roll with its target and every modifier part, `result`/`succeeded`, `superior_effects`, three `visibility` modes |
| The play surface | built | `/spacemarches/situations/` (list, with roll counts) and `/spacemarches/situation/<pk>/` (parent chain, cast, recorded rolls, nested situations, and the **roller**). Storyteller-or-admin only; **404** for everyone else. `views.situation_list` / `situation_detail` |
| The roller | built | The roller takes **sources, never a target**: `roll_service.parse_modifier_lines` reads "name: value" or a bare number; the server sums, clamps, rolls the die itself, resolves through `success_test`, and stores the target with every modifier part. A refusal writes nothing and hands back what was typed |
| Situational conditions | built, unused | `NarrativeCondition` with `SCOPE_SITUATIONAL` ("ends with the scenario"), and `condition_service` **refuses** a situational condition on a sheet. A narrative-condition change is one of the two call sites that records a `SheetRevision` (`condition_service.py:208`) |
| The meaning layer | built (Pass 3) | `DossierTimelineEvent.revision` + `KIND_NOTE` (migration `0022`): an anchor names the state it produced, so a wrap's meaning has somewhere to land that a reader can follow |
| Revealed cast | built | Q7 / migration `0021`: a player sees only revealed cast plus their own row; only a storyteller changes the flag |

## 3. What is missing, precisely

* ~~**Nothing ever wraps.**~~ **Built 2026-12-03** -- see "Built 2026-12-03: the wrap (the commit)" at
  the end of this document. Kept as written because it is what the brief found, and the finding was
  exact: `Situation.STATUS_WRAPPED` *was* set by tests and nothing else (`grep -rn "STATUS_WRAPPED"`
  found the model, two tests, and no view or service), so there was no act behind the status and no
  commit from a closed situation to its participants' sheets. `services/wrap_service.py` is that act,
  and it writes the anchor too.
* **A scenario has no record and no order.** `parent` is *containment* (a simulspace holds scenes);
  there is no **sequence** -- no "this narrative follows that one" -- and no row that is the scenario
  itself. Q6's "a path through situations" does not exist in any form.
* **A narrative has no content.** There is no place to put a story, a prompt, a self-guided question,
  an enemy, or a set of actors. A `Situation` today is a title, a kind, a clock label and a cast; the
  material being played is not in the database at all.
* **There is no driver.** Play is driven by a person typing, which is the storyteller's driver and
  the only one. Q5's self-guided engine is not begun, and its abstraction (content, two drivers) is
  what a scenario sequences.
* **Q8's play document is not stored.** The whole situation as a `SoloSimulspaceExportedModel`-shaped
  document with a revision marker does not exist server-side; only the row, its cast and its tests do.
  Its shape *is* documented here rather than known only upstream: the survey read it off the bundle
  -- `SoloSimulspaceExportedModel { dependencyPacks, simulspace { pointBuyCharacters … } }`, a
  sub-scope per embedded character, with the packs travelling inside the document so it stands on
  its own (`sheet-engine-survey.md`, quoting
  `packages/solo-simulspace/src/models/solo-simulspace-model.ts:28-36`). That is the shape a stored
  play document would have to match, and it is already verified.
* ~~**Nothing is surfaced.**~~ **Partly built 2026-12-03 and 2026-12-03b:** the wrap panel on
  `/spacemarches/situation/<pk>/` and the anchor page (`dossier/<slug>/anchor/<pk>/`) now exist on top
  of the two play-layer routes. Still true, and still this phase's work: no scenario record, no path.

## 4. The order the documents settle (do not re-derive it)

Q6's own correction: a scenario is a sequence of narratives, so it is built **after** the simulspace
can load an actor instance and drive a narrative (Q11). Q5: the narrative's **content model** is a
simulspace concern, and the **wrap** is what a narrative does when it closes. So the order is:

1. the narrative's content, and the driver that plays it (content + driver);
2. the wrap -- the commit, which is the bridge to the timeline and needs nothing from (3);
3. the scenario, which sequences (1) and (2).

The wrap is worth separating out because it is the piece with a settled model, an existing write path
to reuse (`condition_service`, and the normal accepted save), and a reader already built for its
output (Pass 3's rail). It is also the piece that makes a *wrapped* situation mean anything at all,
which today it does not.

## 5. Access

The play layer's rule as built: storyteller-or-admin for the situation surface, **404** rather than
403 for anyone else, and a player sees the revealed cast plus their own row (Q7). A scenario surface
inherits that rule; a player-facing narrative is what Q4 (below) decides, not this brief.

## 6. Decided already -- do not re-open

Q1 (a roll the table has seen is never rewritten in place: a correction entry points at the
original), Q5 (a situation is a kind of narrative; the wrap is what it does when it closes), Q7
(revealed cast), Q11 (a snapshot is an actor instance, picked for a Simulspace), Q12 (a snapshot is
editable and editing is history), Q14 (pools are on the sheet), Q16 (clearance is per snapshot), Q17
(the rules are the authority for what a number means), Q18 (relationships are edges and the network
is historical), and the model's "wrap is a commit, not a special write".

## 7. To decide, before any of this is written

Item 3 is now answered in code -- the wrap writes the scene's summary plus per-participant durable
conditions; see the end of this document. The rest still gate the phase, and items 7 and 8 were added
by the 2026-12-03b work rather than by this brief.

1. **Is a scenario a new record, or the existing `Situation`?** Options: **(a)** a `Scenario` model
   that sequences situations (a path with an order), leaving `Situation` as "where play happens";
   **(b)** `Situation.KIND_SCENARIO` plus an ordering field on the situations themselves; **(c)** no
   record -- a scenario is `parent`-containment read as a whole. (b) is the cheapest and fits "more
   kinds are expected"; (a) is the only one where a scenario can hold a path across simulspaces.
2. **What is the first slice, given §4's order?** The candidates, smallest first: the **wrap**
   (settled model, reuses two existing write paths, feeds the rail that was just built); the
   **narrative content model** (nothing exists, and it is the larger half); or **Q8's play document**
   (define the whole-situation shape, which content and driver would then fill).
3. **What does a wrap write, exactly?** One durable condition per participant through
   `condition_service` (which already collapses situational conditions by severity), a snapshot per
   participant through the normal accepted save, and one anchor naming the scenario and its
   participants? Or an explicit outcome list the storyteller fills in per participant?
4. **Q4 -- may a player roll their own numbers?** Unanswered, and it gates the player-facing half: if
   players roll, the fourth visibility mode ("only the roller") comes back, `rolled_by` stops being
   the storyteller, and a self-guided driver becomes possible at all.
5. **Q8 -- where does the whole-situation document live?** On the `Situation` row (one document per
   situation, revision marker on it), or in its own table shaped like `SheetRevision` so it can be
   read as a sequence the way a sheet's states are?
6. **Q19 -- does a narrative reference a data source?** Adjacent rather than blocking, but if a
   narrative's content is where a skill is chosen by search (Q9's correction), the narrative is where
   a data source would be declared.
7. **Does an anchor name the situation it belongs to?** Surfaced by building anchor/fork browsing
   ("Built 2026-12-03b", below): no anchor points at a `Situation` in either direction, so "which
   scene did this branch happen in" is not a question the rows answer -- and the **wrap already has
   this hole**, since its `KIND_DEBRIEF` anchor carries the situation's title and cannot link to it.
   A nullable `situation` FK on `DossierTimelineEvent` (`SET_NULL`) closes both, and it is a model
   change: it belongs here rather than in a read-only pass. It also raises the real question -- is a
   node *about* a situation, or *in* one?
8. **What is a throughline?** `KIND_THROUGHLINE` is a label with no identity: no slug, no row to
   hang nodes off, and no link between the nodes that belong to one. Walking a thread across
   characters (the other half of the anchor/fork brief) needs that identity decided first; a
   traversal over shared titles would be inventing a name from data that does not say it.

## 8. Not in this pass

* The spatial canvas (tokens, maps, ranges) -- explicitly separate.
* Fork / throughline / ancestry visualisation of *sheets* (the graph beside the rail -- see §10).
* Retention or pruning, and any change to the sheet write path.
* Multi-user live play: no websockets, no presence. A scenario is a record, not a session.

## 9. What will pin it

Whatever is chosen from §7: a service test for the commit (the wrap writes each participant's durable
condition and records a revision **through the existing path**, not a second one, and writes nothing
for a participant who came through unscathed); a route test for the authorization matrix in the style
of `test_roll_ui.RollRouteTests` (storyteller yes, admin yes, player 404, anonymous 404); and one
test for the property that a wrap is not a special write -- the states it produces are indistinguishable
from the ones an ordinary save produces.

## 10. The smaller, decided, unblocked alternative

**Built 2026-12-03b** -- see "§10's alternative, built 2026-12-03b" at the end of this document, which
is also where its two wishes that the data does not support are recorded. The paragraph below is kept
as the reasoning for why this was the unblocked one.

If §7's first answer is "not yet", the other candidate for the next phase needs no decision at all:
**anchor/fork browsing**, which Q18 already settled ("relationships are edges, and the network is
historical") and which Pass 3 half-built -- the rail renders a fork's `branch` chip and carries
`fork_of`, `DossierTimelineEvent.parent` exists, `KIND_FORK` and `KIND_THROUGHLINE` exist, and
`timeline-read-path.md` §7 puts the graph itself out of *that* pass's scope. It would add: a fork's
ancestry read out of `parent`, the two situations a fork diverges between, and a way to walk a
throughline across characters. It is independent of everything in §7, and it is the only remaining
piece of the timeline with a settled model and no surface.

---

## Built 2026-12-03: the wrap (the commit)

The first slice of §4's order, and the one §7 recommended, because it is the piece that makes a
*wrapped* situation mean anything at all: until now the status existed and nothing ever set it.

**`services/wrap_service.py`** -- `wrap_situation(situation, *, actor, request=None, outcomes=(), summary="", occurred_on=None)`:

* **reuses the two write paths instead of inventing any.** Each stated outcome goes through
  `condition_service.set_condition`, which already owns the durable-state block, the revision and
  its own anchor; the scene's meaning becomes `DossierTimelineEvent` rows, one per participant who
  has a dossier. "One write path for sheets, one meaning layer for anchors" is the model's rule, and
  the module is small because it obeys it rather than re-implementing it.
* **validation first, then one transaction.** Every outcome is checked -- the participant really is
  in this situation, they have a sheet, the condition is active and durable -- before anything is
  applied, so a wrap with one bad row writes nothing at all. The same discipline the roller uses.
* **a participant who came through unscathed is not written to**: no condition, no revision and no
  "Condition:" anchor (which is `set_condition`'s own rule, and why it leaves no notice for a
  re-stated condition). They *do* get the scene's line, because the scene happened and being in it
  is a fact about the character.
* **the scene's line is a `KIND_DEBRIEF` anchor**, titled with the situation's title and carrying
  the summary plus the cast **as written** -- `SituationParticipant.label` is stored, so a scene
  keeps the words it was written with. Written with no revision marker: it is the scene's meaning,
  not a save; the save's own line is what carries the commit.
* **refusals, each writing nothing**: not a storyteller (`WrapNotPermitted`); already wrapped; a
  participant from another situation; an extra given a durable outcome (a name has no sheet to
  commit to); an unknown condition; a situational condition.
* the authored `since` on a committed condition defaults to **the situation's own clock label**,
  because a durable state that came out of a scene began at the scene's time.

**The join the condition anchor was missing.** `condition_service` already wrote an anchor for a
condition change but never named the state it produced, so the rail listed the save and the anchor
as unrelated rows. It now carries `revision` -- the same join a note written in the console gets,
checked against the rail in `test_wrap.py` (the state's line reads "Condition: Hobbled" as its
note). This was the one write path that produced a revision and an anchor without linking them.

**The surface**: a "Close the situation" panel on `/spacemarches/situation/<pk>/`, storyteller-only,
offering a durable condition per participant (blanks mean unscathed), the scene's summary and an
optional in-fiction date; once wrapped the panel is replaced by the fact, so the commit cannot be
posted twice by accident. `views._wrap_outcomes_from_form`, `_wrap_date_from_form` (junk is refused,
not read as blank) and `_wrap_message`.

**Two defects found by writing its tests, both in this pass's own new code**, and both worth the
record:

1. **A refused wrap fell through into rolling.** The wrap branch set its error and then the roller
   ran on the same POST: the table saw the roller's complaint instead of the wrap's, and the same
   body was read as a roll -- so a bad date in a wrap form could have written a test nobody asked
   for. The roll is now the `else` of the wrap, and a test posts a valid roll *and* an invalid wrap
   in one body to pin it.
2. **`@login_required` landed on a helper.** Adding the three helpers immediately above
   `situation_detail` put that view's decorator on `_wrap_outcomes_from_form` and left the page
   itself unguarded, which `test_roll_ui` caught as "a stranger is sent to sign in" failing with a
   404. A decorator belongs to the `def` beneath it, and inserting before a decorated function is
   how it stops belonging to it.

Tests: `test_wrap.py` (24) -- the commit, the join, the rail, the refusals, the surface and the
matrix (storyteller and admin may; a player in the scene is not offered it and posting it is 404;
nobody else sees the page at all).

**Still to decide, before the rest of the phase**: §7's questions -- eight of them, since the 2026-12-03b
work added two -- and §7.3 in particular now
has one implementation to argue with -- the wrap writes *the scene's summary* plus per-participant
durable conditions. If the table would rather state outcomes from an explicit list per participant,
that is a change to this surface and not to the model.

---

## Bug pass 2026-12-03, after the wrap

Five defects, found by reading the new code and probing it rather than by watching the suite --
which is the point of a bug pass: the suite says the code does what it was written to do, and a
bug pass asks whether that was the right thing.

1. **A refused wrap handed back the summary but not the selections.** The likeliest refusal here is
   a date that is not a date, and fixing it meant re-picking every participant's outcome and
   retyping the scene summary -- the surface punishing the table for its own refusal, when the
   roller had already been taught better (`submitted`). The template cannot look up
   `outcome-<pk>` by name, so `views._wrap_rows` reads the choice where the pk is a variable and
   tells each option whether it was the one picked. Pinned by posting a bad date and asserting
   exactly one option still carries `selected`.
2. **The durable-state block reached readers as a schema path.** `condition_service` is the one
   write path that is not the builder, so its paths were never in `_describe_path`'s vocabulary:
   a condition save read `state.condition: unscathed → hobbled`, and an unlisted key inside the
   block would have printed itself. `_STATE_PATHS` names the block's own keys in words, and a key
   this module has not been told about is named as the block -- a key it cannot describe is not a
   key it should spell out. This was the commonest non-builder save on a sheet.
3. **Two tokens reached readers raw.** A rail node's kind printed `mission_log`, underscore and
   all, on the hub rail and on the publication review; my wrap was about to add `debrief` to that
   set. The token stays on the serialized event for code, and `event_kind_label` (the model's own
   `get_kind_display`) is what a template prints now. The same class as the uid leak fixed in the
   previous bug pass: a stored value is not a name.
4. **Two outcomes for one participant wrote two states.** The second would be a revision whose only
   content is a moved `state.updatedAt` -- a save saying nothing happened, written because the
   caller said the same thing twice. Refused, with the message naming the participant, and the
   check is by re-read row so passing a pk cannot evade it.
5. **Nothing stopped two storytellers closing one scene at the same time.** Validation ran, then the
   transaction applied it, and both callers could have read `is_wrapped=False`. The situation is now
   re-read under `select_for_update` inside the transaction and the status re-checked there; the
   earlier check stays as the cheap refusal. SQLite ignores the lock; the production database does
   not, which is where it matters.

### Found, and deliberately *not* fixed -- these are decisions, not defects

* **A re-stated condition still writes a revision.** `set_condition`'s docstring promises a
  condition that is already current "is left alone"; what it leaves alone is the *anchor*, and a
  revision is still written whose only change is `state.updatedAt`. That is arguably what
  `sheet-lifecycle-model.md` asks for ("every accepted save is retained as a state"), so it is
  recorded rather than changed -- but a table that wraps a scene restating a condition it already
  had gets a line on the rail that says nothing. Refusing to write it would be a change to the
  sheet's own write path.
* **A wrapped situation still accepts rolls and reveals.** The panel says the situation is closed
  and nothing can move a sheet again -- which is true, since a roll is not a sheet write. Whether a
  closed scene should still take rolls (a forgotten roll, a table that kept playing) is a question
  for the table, not for the code.
* **The classifier has no MEANING rule for the state block**, so a condition save's rail line reads
  "1 change to the sheet." with the paths in words behind the disclosure, while the anchor above it
  says "Condition: Hobbled". A rule would have to name the condition, and the condition's name is a
  row in `NarrativeCondition` -- the classifier is deliberately a pure function over a stored report
  and the state it reached, so giving it a vocabulary is a design decision rather than a patch.

---

## §10's alternative, built 2026-12-03b: anchor/fork browsing

The unblocked alternative was built first, because the user asked the right question about it --
"only if the infrastructure is there to support it" -- and checking the markers before designing
anything is what split §10's wish list in two. **A fork's ancestry had its data and now has a
surface**: `services/timeline_graph_service.py`, one anchor's own page
(`dossier/<slug>/anchor/<pk>/`), and rail lines that open and whose `branch` chip walks to the node
it diverged from. The record is in `timeline-read-path.md` ("Built 2026-12-03b"), which is where the
graph belongs, since it is a read path.

**Two of §10's three wishes have no data behind them, and were not faked:**

* **"The two situations a fork diverges between"** -- no anchor names a situation. Nothing on
  `DossierTimelineEvent` points at a `Situation` in either direction, so "which scene did this
  branch in" is not a question the rows can answer. **The wrap has the same hole**: its `KIND_DEBRIEF`
  anchor carries the situation's title and cannot link to the situation, so a reader finds the line
  and not the scene. A nullable `situation` FK on the anchor (`SET_NULL`) closes both -- and it is a
  model change, so it belongs to this phase's decisions, not to a read-only pass.
* **Walking a throughline across characters** -- `KIND_THROUGHLINE` is a label with no identity: no
  slug, no row to hang nodes off, no link table. What a throughline *is* is a model question, and a
  traversal built on shared titles would be inventing a name out of data that does not say it.

Both are added to §7 **above** as decisions, so they arrive as questions rather than as surprises --
and they are stated there rather than here: this section records that the data does not support them,
and §7 is the register of what is still open.
