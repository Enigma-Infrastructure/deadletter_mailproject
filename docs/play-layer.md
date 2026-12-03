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
  cast, `cast_for` for what a viewer is shown, `set_revealed` for revealing), `roles.py` (the
  single definition of Storyteller/admin).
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

**Q2 — Where does a base number come from when the sheet has none?** A point-buy sheet carries
`pointBuy.aptitudes` and its skills, so the base can be read. A **life-path** payload does not, and
neither does a sheet imported from Discord intake. Options: **(a)** hand-entered base on those
sheets, stated in the form; **(b)** port the life-path stat tables (the `Life-Path Character
Creator` track); **(c)** allow a "quick test" that takes a bare number for anyone. *Decides: user
(and depends on the Life-Path track).*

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

**Q8 — The play document.** The whole situation (a `SoloSimulspaceExportedModel`-shaped document
with a revision marker) is not stored; only the situation row, its cast and its tests are. This is
the join between this layer and `sheet-lifecycle-model.md`. *Decides: user.*

## How to add to this document

Add a numbered question with its options and who decides; when it is decided, replace the options
with the decision and a date rather than deleting the entry, and keep the number (numbers are
citable from commits and the handoff). What *landed* goes in the handoff's checkpoint log; the
rules and the porting state go in `roll-model.md`.
