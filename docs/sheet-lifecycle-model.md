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

One open question with real consequences: **deltas can be computed because both documents
are compared, which needs either the previous document or a retained revision.** Keeping
each accepted save as a revision gives the timeline something to point at (a state with a
marker, which is exactly what anchors need); diffing against the live record alone is
cheaper but forgets what a state looked like. The tables for this already exist and are
empty — `DossierSection`, `DossierTimelineEvent` and `ReputationGrant` are produced only by
`bucket_views.py` and nothing else writes them.

## Reference pass still to do

The Foundry system is the comparison the user asked for and it has not been done yet.
`apps/fvtt-system` on the `rework` branch of mesh-net is an unbuilt skeleton, so this needs
the upstream community system (`Bubz43/ep2e`, public) and whichever mesh-net branch carries
the rewrite. What to extract from it:

- how chargen is separated from the actor sheet (build-time app vs play-time sheet);
- the actor data model's mutable units — morph, gear, trait, sleight, and whether they are
  items with their own lifecycle rather than fields;
- the EP2e concepts a play layer must hold that a builder has no room for: stress, trauma,
  wounds, ego vs morph identity, resleeving and farcasting, backups, reputation and favours,
  downtime and maturation;
- how the system represents *time passing* between sessions.

Everything above is a proposal to be confirmed against that pass, not a decision made in
its absence.

## Open questions for the user

1. Should the embedded builder edit the **build block only**, or the character's current
   state? (Tweaking a played character either rewrites its build or leaves play state alone.)
2. Does every accepted save become a **revision** the timeline can point at, or only
   classified events get recorded?
3. Do anchors live **inside the document envelope**, or as Django rows (`DossierTimelineEvent`
   and friends already exist and are empty)? Documents travel with the character; rows are
   queryable across characters.
4. Does the sheet carry **in-fiction time** (Eclipse Phase dates, maturation, scenario clock)
   or wall-clock time?
