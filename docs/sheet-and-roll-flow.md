# The sheet and the roll: what the server knows, and how a roll reads it

**Status: brief.** Written 2026-12-06 before any of it, because the owner's direction is that
**consequences come after the sheet**: "before we can assign consequences, we need to finalize the
(non js embedded) character sheet - and rolling flow (IE: Bubz ep2e sheet functionality, stored on
the character sheet)". That defers slice 2 of `scenario-engine-model.md` (a control with a
consequence) until a roll can honestly come *from* a sheet. This document measures what the
server-side sheet holds today, what a roll can already be given, and what is missing between them.

Companions: `sheet-lifecycle-model.md` (the model: source -> sheet -> narration),
`sheet-engine-survey.md` (Q13-Q19, the source study), `roll-model.md` (the rules, the pools, the
flow we agreed on), `play-layer.md` (Q3-Q4, the roller's place and who may roll),
`scenario-engine-model.md` (what waits behind this).

---

## 1. What exists (verified, file:line)

**The sheet is one untyped document plus a lossy digest.**

- `GeneratedCharacter.raw_data` (JSON, `spacemarches/models.py:76`) is the whole sheet, stored as an
  envelope `{type, createdAt, packs, pointBuy, lifePath}` (`services/sheet_embed_service.py:240`
  `sheet_document`, `:277` `stored_document`).
- `GeneratedCharacter.summary` (`:77`) is **derived at every save** by `extract_point_buy_summary`
  (`services/character_sync_service.py:319`) and is lossy: it counts skills rather than listing
  them.
- **Two incompatible shapes share `raw_data`**: `pointBuy.*` (the MeshNet client's shape: skills
  keyed by design identity) and `lifePath.sheet.*` (skills keyed by name, with totals). Any reader
  has to accept both, and the file that does so is `services/sheet_stat_service.py`.
- `SheetRevision` (`models.py:197`) stores a past *state*: the whole document plus a change report,
  `UNIQUE(character, revision)`. Dev DB: **0 rows** (nothing has been saved since the marker landed).

**A reader for exactly this already exists -- and nothing calls it.**

- `services/sheet_stat_service.py` exposes `aptitudes` (:107), `stated_aptitude_checks` (:128),
  `aptitude_checks` (:142), `named_skills` (:157), `keyed_skill_count` (:172), `base_options` (:186),
  `base_for(source, label)` (:209), `no_options_reason` (:224) and `derived_stats` (:279), with
  `KIND_APTITUDE`/`KIND_SKILL` (:56-57) naming what a base can be.
- It is imported only by `services/sheet_render_service.py:52`, and its **roll-facing functions have
  no production caller at all** -- `base_options`, `base_for`, `named_skills`, `keyed_skill_count`
  and `no_options_reason` appear in `test_sheet_stats.py` and nowhere else.
- `sheet_render_service.py:465` counts unnamed skills from its own rows (`unnamed_skills`)
  rather than asking `sheet_stat_service.keyed_skill_count`: **a second implementation of a
  decision that already has one.**

**The roll path is ready and takes sources, never a target.**

- `services/roll_service.py:128` `roll_and_record(*, character=None, situation=None, actor_label="",
  test_type=..., label="", base_points=0, modifiers=(), defaulting=False, pools=(),
  in_fiction_time="", sheet_revision=None, visibility=..., actor=None, roller=None)` computes
  `target = base_points + sum(parts) (+20 per bonus pool spend)`, clamped 0-99, rolls, resolves via
  `success_test.get_success_test_result`, and stores the row. It **already accepts** `character`,
  `sheet_revision` (defaulting to `current_revision(character)`), `pools` and `modifiers`.
- `services/success_test.py` owns the arithmetic: `target_from`, `get_success_test_result`,
  `pool_maximum`, `pool_available`, `spend_pool`, `pool_for_aptitude`, `POOL_TEST_BONUS=20`.
- `TestRecord` (`models.py:1588`) stores roll, base_points, target, result, succeeded, superior
  effects, `modifier_parts` JSON, `pools` JSON, `sheet_revision`, visibility, `rolled_by`.
- The one production caller is `views._roll_from_form` (`views.py:3635`) behind the
  **storyteller-only** roller on `/spacemarches/situation/<pk>/` (`urls.py:163`). It is a plain
  server-rendered form with **zero script tags**, and it does **not** pass `pools`.

## 2. What is missing, precisely

a. **No wire from sheet to roll.** The roller takes `base_points` typed by hand; the template says
   so in as many words ("Base numbers come from the sheet by hand for now; nothing here reads a
   sheet's fields yet", `situation_detail.html:104`). The reader that would furnish it is unwired
   (SS1).
b. **No sheet-sourced roll anywhere.** No sheet page, hub page or roster form offers a check; the
   vendored bundle has its own client-side percentile roller with **no server endpoint**, so a
   browser roll is never recorded.
c. **Pools are unreachable from the UI**: modelled end to end in the rules and in `normalize_pools`,
   never passed by the form, and a sheet does not state its own pool maxima (only morph *designs*
   do, `Ep2Entry.system.pools`).
d. **Skill totals are not the server's.** Point-buy cost, skill totals, DUR/WT/DR/MOX/speed and pool
   maxima are computed in the bundle. The server computes exactly six numbers: aptitude checks x3
   and Initiative/LUC/TT/IR (`sheet_stat_service.derived_stats`).
e. **Skills keyed by identity cannot be offered by name.** `named_skills` returns `{}` for a
   document whose skills are keyed by design id; `keyed_skill_count` counts them and
   `no_options_reason` explains. **In the dev DB 7 of 9 characters are keyed this way** and only one
   (`Lightbringer`) has named skills, so a skill picker would be empty for most characters today --
   honestly, not silently.
f. **Four writers touch the sheet document** -- `save_generated_character`
   (`character_sync_service.py:459`; reached by `sheet_embed_service.py:493`, the roster import and
   the character API), `update_sheet_profile_fields` (`:1393`, the no-JS profile panel), and
   `finalize_and_export_session` (`lifepath_service.py:1457`; reached by the wizard, the Discord
   life-path flow and the markdown import), plus the `state` block owned by
   `condition_service.set_condition`. **One write path per concern is the house rule; the sheet
   document does not have one.**
g. **A roll is not on the rail.** No service turns a `TestRecord` into a line: the anchor writers are
   `census_service._record_chapter_anchor`, `condition_service._record_anchor` and
   `wrap_service._record_scenario_anchors`, and none of them reads `TestRecord`.

## 3. What the data does not support (stated, not faked)

- **A skill picker for most characters.** With skills keyed by identity, the honest answer is
  `no_options_reason`'s own words ("by identity"), not a guessed name or a hidden prompt.
- **No portrait or image exists for a character anywhere** on the model, so no sheet surface can show
  one.
- **Pool maxima are not on a character**, so a pool spend can only be accepted for pools the sheet's
  own morph design names -- see S3.
- 8 of 9 development characters are `completed` and 2 are `public`, but the sheet's *play* state (the
  `state` block, `NarrativeCondition`, 14 rows) has never been written by play, so any scenario-state
  reader is untested against real data.

## 4. The MeshNet feedback, triaged (2026-12-06)

A player's report, checked against the rows and the code. Verdicts are mine, each with evidence;
"bundle" means the vendored JS, whose source lives outside this repository.

| Report | Verdict | Evidence |
|---|---|---|
| A. "Most traits appear twice, formatted differently" | **pack data + adapter** | 247 trait rows but only 121 unique names; 100 names repeat. Two mechanisms: 20 duplicate groups *inside* the bubz fixture (e.g. ids 905/906, both "Acumen", one `system.source="ego"`, one `"morph"`), and 98 names present in both imports (`bubz-ep2e` and `meshnet`). The adapter reads `system.subtype` where it should read `system.source` (`meshnet_adapter_service.py:782`), so two different rows are served byte-identical; and it has no name dedup (`:880-899`). |
| B. Mental Disorders listed as positive traits | **pack data** | The 29 individual disorders (ids 118-146) carry `system.traitType="positive"` in the fixture itself; the umbrella "Mental Disorder" row exists once per source (ids 958, 1546), so "appears once" was not reproduced. The adapter discards the `pack` grouping entirely, so nothing marks them as part of it. |
| C. "Add: Trait" lands on the tab to its right | **bundle** | The point-buy tabs keep a stale numeric index when a tab disappears: `assets/Tabs-CTXjKbwT.js:1` falls back to the previous index (`c===-1&&t!==void 0` ... `r<l.length?c=r`), so index 2 ("Add: Trait") becomes "Browse Sleights", and the sleight equivalent becomes "Browse Sub-Strains" -- exactly the report. Fix belongs upstream in `mesh-net`; the repo ships minified bundles with no source map. |
| D. Every sub-strain twice, "X" and "The X", the bare copies empty | **two sources, merged by the adapter** | 5 pairs (ids 654-658 bubz vs 1461-1465 meshnet). The bare copies carry only name/description/reference; the "The" copies carry `potentialTraits`, `freeSleightOptions`, `influences` -- one is the character-side summary, the other the definition. `meshnet_adapter_service.py:856-861` forces them into the same design type, and the names differ in the sources, so a name dedup cannot match them. |
| E. Cannot configure a morph or add gear | **data present, bundle UI unbuilt** | Morph *selection* exists ("Purchase Morph"); there is no ware/trait configuration tab, no gear tab at all, and the currency panel prints a literal `"TODO"` for Gear Points (`assets/point-buy-CYdX2gsA.js:2`). 46 morph and 739 gear entries are served, so this is client work, upstream. |
| F. Can Character Options be enabled? | **a deliberate skip, plus a licensing decision** | `ep-copt` is a real pack (`is_public=True`, source `TheGam1ngWizard/ep2e-virtual`) with **0 entries**: `seed_meshnet_data.py:86-87` skips it and `test_meshnet_native.py:88-89` pins that it stays empty. The 91 real rows exist unimported in `fixtures/meshnet-pack-designs.json`. Enabling it is a licensing decision first (S6). |
| **G. (found while verifying A-F) the storyteller pack is served to anyone** | **a leak, server-side** | `views.py:2703`: `include_storyteller = True if "storyteller" not in request.GET else ...` -- so an anonymous client receives `ep-crb-storyteller` unless it passes `?storyteller=0` (confirmed in the served payload: `ep-crb-storyteller`, 22 designs). The bundle only hides GM packs client-side. Access decided by a caller's query param, with the client as the guard, is what the house rule forbids. |

The bundle's own duplicated arithmetic (a client percentile roller with no server endpoint) is **not**
in the table above because it is not a bug report -- it is (b), and it is why the sheet's numbers
should be the server's.

## 5. Decisions

**S1 -- where a roll's base comes from.** (a) The roller offers the sheet's own bases and the **server
resolves** the chosen one through `sheet_stat_service.base_for` (a source, never a target); (b) the
form posts a number it computed (refused: the server owns the arithmetic); (c) keep typing
`base_points` by hand. *Recommended: (a).* Decides: architecture, but the owner's intent settles it.
**Decided (owner, 2026-12-06): (a). Built — see §7a.**

**S2 -- what a sheet that cannot be read says.** (a) Refuse to offer anything and print
`no_options_reason` verbatim ("by identity", "no numbers"), so the reader sees why; (b) fall back to
a typed number. *Recommended: (a), with (b) still available as a free-form modifier.*

**S3 -- pools.** (a) Accept pool spends now, only for pools the sheet's own morph design names, and
refuse the rest with a reason; (b) defer pools until a slice stores morph state on the character.
*Recommended: (a) if the morph design is on the sheet, else (b).*

**S4 -- skills keyed by identity.** (a) **Translate at read time** (resolve the design id to a name
through `Ep2Entry` when rendering options), per "translate at a boundary; do not migrate"; (b) migrate
stored documents to names; (c) report only. *Recommended: (a).*

**S5 -- the storyteller pack (G).** (a) The **service decides by the viewer's role** (the project's own
permission predicate) and the query param stops being the switch; (b) keep the param but default it
off; (c) leave it. *Recommended: (a)* -- (b) still lets any caller ask for what it should not have.
**Decided (owner, 2026-12-06): (a) — fix it now, by role. Built: see §8.**

**S6 -- `ep-copt` (F).** **A licensing decision is required before any row is imported.** The content
is Eclipse Phase 2e Character Options, CC BY-NC-SA 4.0, (c) Posthuman Studios, sourced from
`TheGam1ngWizard/ep2e-virtual`; the repository already redistributes community EP2e content under the
same terms (the census) and the CRB pack, so the precedent exists -- but the decision is the
owner's. (a) Import the 91 rows, remove the skip, update the pinning test and the counts in
`README.md`/the handoff; (b) keep it templated. *Decides: the owner.* **Decided (owner,
2026-12-06): (a) — import and serve it. Built: see §9.** The licensing decision, stated as the repository requires
before adding licensed source: the same terms as the content already redistributed here (the census,
the CRB pack) — CC BY-NC-SA 4.0 following the content rather than the host — so the pack is imported
under exactly the notice its source carries.

**S7 -- duplicated compendium content (A, D).** (a) Dedup at the **adapter**, preferring the source
that carries the definition, and fix the `subtype`/`source` mis-read; (b) fix the fixtures
(two seeders writing the same content); (c) leave to upstream. *Recommended: (a) now, (b) as the
durable fix.*

**S8 -- the disorders' `traitType` (B).** (a) Correct it in the fixture/import; (b) special-case it
in the adapter. *Recommended: (a)* -- the data is wrong, and an adapter patch would hide that from
every future reader.

**S9 -- the bundle's tab off-by-one and the missing morph/gear UI (C, E).** Upstream in `mesh-net`:
this repository cannot honestly patch a minified vendor bundle. (a) Report upstream with the snippet
and the reproduction, and record it; (b) also build a server-rendered fallback so a sheet can be
edited without the bundle. *Recommended: (a) now; (b) is S1's own argument.*

## 6. Non-goals of this pass

- **Consequences**: a control with an outcome (scenario-engine slice 2) waits for this.
- The ledger (N5/N6), the Muse (N7/N8), the canvas (N10).
- Rewriting or re-vendoring the MeshNet bundle; anything that requires its source workspace.
- Migrating any stored document (S4(a) is read-time by choice).
- Wizards, portraits, or a new sheet page: the existing sheet page gains a *reader*, not a redesign.

## 7. The first slice: a roll names its source

**What it is.** The situation roller stops asking for a number and starts offering the sheet's own
bases. A participant with a sheet gets a select of what `base_options` returns; the chosen source
is posted as an opaque key; the **server** resolves it with `base_for` and records the roll
through `roll_and_record` as it does today. A roll that names a source records that source in
its own name (the label) and the sheet's `sheet_revision`, so the number on the rail can be
reconstructed later. *(An earlier draft of this section said the source would be recorded in
`modifier_parts`. It cannot be, and §7a says why: a part is added to the base, so a source stored
there would double it.)*

**Why this one first.** It is the seam the owner's sentence is about ("rolling flow ... stored on the
character sheet"), it needs **no schema change** (the service already takes sources), and it opens a
reader written for this and never used. It also *exposes* the missing sheet data instead of hiding
it: a keyed-only sheet offers aptitude checks and says "by identity" rather than offering a
plausible-looking wrong number.

**What pins it** (the shape `test_census.py::CensusWalkTests` took for the Census):

- a chosen source resolves to the same number `sheet_stat_service` states, and the recorded
  `TestRecord` carries the source and the sheet revision;
- an unreadable sheet offers nothing, says why, and a forced source key is refused -- **writes
  nothing**;
- a document whose skills are keyed by identity offers aptitude checks only (the honest half);
- the roller still cannot post a target, and a posted number is still only a *modifier* part;
- the roller's own form block carries **no script tag** — the claim is about the form, since the
  page around it renders the site chrome (and a browser check, per the house rules).

**Deliberately after it:** the single write path for the sheet document (f), the server-computed
totals (d), pools as data on the character (S3), and a roll's line on the rail (g) -- each is its own
slice, and each is easier once a roll can name a source.

### 7a. As built (2026-12-06c)

**What landed.** `views.situation_detail` builds the form's `roll_sources` from each participant's own
character through `sheet_stat_service.base_options`, and `situation_detail.html` renders one
`<select name="base_source">` with an `<optgroup>` per participant, each option's value being the
**name**, `"<participant_pk>:<label>"` — never a number. `views._roll_from_form` reads it: the
participant is taken from the key, the label is resolved by
`sheet_stat_service.option_for(character, label)` — a new function that `base_for` is now written in
terms of, so "the thing a caller named" has one implementation — and the resolved base is what is
recorded. A posted `base_points` is **ignored** whenever a source was named, and a posted
`test_type="other"` (the form's own way of not saying) is replaced by the source's kind. The stored
`TestRecord` keeps `base_points` = the sheet's number, `label` = the sheet's word for the thing
unless the storyteller typed one, `actor_label` = the cast list's words for that participant, and
`sheet_revision` as before. No schema change: `roll_and_record` already took sources.

**The wrong claim this brief made, corrected.** §7 first said a named source would be recorded "in
`modifier_parts`". It cannot be: `modifier_parts` is *added to* `base_points` to make the target, so
a source stored there would have **doubled the base** — a silent arithmetic error of exactly the kind
"the server owns the arithmetic" exists to prevent. A source *is* a base and is recorded as one; the
sheet revision and the label are what make the number reconstructable. The error is kept on the record
because the classification ("is this a base or a modifier?") is the whole design question, and getting
it wrong is easy and quiet.

**Refusals** (each writes nothing, and the page hands back what was typed):

- a key whose participant is not in this situation, or has no character — "That is not anyone in this
  situation.";
- a key naming a different participant than the cast select did: two people in one roll is not
  something to answer by guessing;
- a label the sheet does not offer, with `no_options_reason` appended in the same words the page
  uses for that sheet.

**A sheet that offers nothing is listed, not omitted.** The reader's reason ("This sheet has no numbers
on it yet. Type a base instead.") is printed for it, and a document whose skills are keyed by identity
is listed with "N skills stored by identity are not offered here" beside the aptitude checks it *can*
read. Omitting it would read as "no such character".

**Pins** — `test_roll_ui.py::TheRollerReadsTheSheetTests`, **11 tests** (module 30, was 19): the page
offers the sheet's own bases and the form block contains no `<script`; a named source overrides a
posted base (the sheet's 62 beats the posted 99) and takes skill/aptitude from its kind; a test type
the storyteller chose survives; a modifier still adds on top of the sheet's number; the source key
alone names the roller; a source the sheet does not offer, one belonging to another situation, and two
different people in one roll are each refused with nothing written; a base typed by hand still rolls
for a sheet that offers nothing.

## 8. The Storyteller-only leak, fixed (S5, 2026-12-06h)

**What was wrong.** Four views asked the service for Storyteller-only material on behalf of anyone
who reached them -- `api_meshnet_packs` defaulted the query parameter to *on*, and
`api_design_pack_detail`, the compendium detail and the pack list passed BTinclude_storyteller=TrueBT
with no user in the question at all. So `ep-crb-storyteller` (22 designs) was served to an anonymous
client, and the vendored bundle hid GM packs only client-side. Three tests pinned it as a feature,
including one that fetched with an anonymous client and BT?storyteller=1BT and asserted the pack came
back.

**The shape of the fix.** The decision moved into the service, where the rest of this file's rules
already live: BTdesign_pack_service.may_read_storyteller_content(user)BT is the one answer
(BTroles.runs_the_play_layerBT), and both queryset builders now read
BTinclude_storytellerBT as a **request** that can only *narrow* what the role allows
(BT_serves_storyteller_contentBT). Every caller is therefore covered at once, including the four
hard BTTrueBTs that are now harmless rather than wrong, and the parameter's meaning is the one it
always should have had: "I would like it too" rather than "give it to me".

**Three consequences that needed deciding rather than discovering later:**

1. **The disclosure stays a disclosure.** The compendium tells the reader how many entries it is
   holding back ("+N Storyteller Packs"), and a bound the reader is not told about reads as "this is
   all of it". That count is now asked for explicitly -- BTcount_withheld=TrueBT, documented as a
   *number and never the rows*, with the role check deliberately out of the way for it alone.
2. **No promise the view will not keep.** The compendium's "Show Storyteller content" checkbox and
   its "+N" link are now offered only to an account that may use them, and a reader who may not is
   told, in words, that N entries are not shown to them. The view narrows the flag once, so every
   BTstoryteller=1BT link the template builds from it stays truthful by construction.
3. **A hidden pack answers 404.** BTpacks/ep-crb-storyteller/BT and its JSON are 404 to a reader with
   no part in it, not 403: a refusal that admits the pack exists is itself a disclosure.

**Verification, quoted.** BTspacemarches.test_ep2_data spacemarches.test_api_caching
spacemarches.test_meshnet_nativeBT -- **Ran 43 tests, OK**. Live, against the running dev server:
anonymous BTapi/meshnet/packs/BT serves 3 packs (BTep-crb, ep-copt, spacemarchesBT) and
BTapi/meshnet/packs/?storyteller=1BT is identical; BTpacks/ep-crb/ BT is 200 while
BTpacks/ep-crb-storyteller/BT and BTapi/packs/ep-crb-storyteller/BT are both 404; and the same
`api/meshnet/packs/` fetched from the signed-in Storyteller's browser session returns **4** packs,
including BTep-crb-storytellerBT -- which is the check that mattered, because the vendored bundle
never sends the parameter (the word does not occur in it), so a role that had to ask could not.

**Kept on the record.** The finding is §4(G), the decision is S5, and the three rewritten tests say
in their own comments what they used to assert: a leak pinned as a feature, which is what a test
written from the code rather than from the rule looks like.

## 9. `ep-copt`, imported (S6, 2026-12-06i)

**The licensing decision, on the record before the rows.** Eclipse Phase 2e Character Options,
**CC BY-NC-SA 4.0**, (c) Posthuman Studios LLC, sourced from `TheGam1ngWizard/ep2e-virtual` (via the
mesh-net rewrite's export already in `spacemarches/fixtures/meshnet-pack-designs.json`). The
repository already redistributes Eclipse Phase content under this term (the census, the CRB pack),
and the licence follows the *content* rather than the repository that quotes it, so the pack is
imported under exactly the notice its source carries. Written into
`spacemarches/fixtures/ATTRIBUTION.md` (new section), the seeder's module docstring, the pack's own
`metadata` (`license`, `copyright`, `status: imported`) and the README's entry count.

**What changed.** `seed_meshnet_data` no longer skips `ep-copt`:
`CANONICAL_DESIGN_PACK_SLUG` gained `ep-copt` → the `ep-copt` DesignPack, the fixture's pack slug now
selects the pack it is filed under (it used to fall through to `ep-crb` for anything but `ep-crb-gm`),
and a row from a pack this build does not know is **counted and left out** rather than filed under
another pack's name -- a row under the wrong heading is worse than a missing row, because nothing
about it looks wrong. `test_meshnet_native.py`'s pinning test asserted the opposite ("ep-copt must
never be filled"); it now asserts 91 rows, all `trait`, all under the `ep-copt` pack, none
Storyteller-only.

**Numbers, measured rather than inferred.** The fixture holds **840** rows: `738` `ep-crb`, `11`
`ep-crb-gm`, `91` `ep-copt` (all `design_type: "trait"`), and nothing else is unmapped -- the old
summary line's "91 skipped (ep-copt + unknown types)" was 91 ep-copt rows and no unknown types at
all. Before: `749` MeshNet rows and the served `ep-copt` pack carried **0** design groups. After
seeding the development database: **840** rows (`ep-copt` 91), trait rows `114` → `205` with `204`
unique names, and the served payload's `ep-copt` pack carries **91** trait designs while `ep-crb`'s
247 are untouched. The one colliding name is `Memory Artifact`, so this import does not materially
worsen the duplicate-traits finding (§4 A) -- measured, since that was the reason to hesitate.

**Verification, quoted.** `spacemarches.test_meshnet_native spacemarches.test_ep2_data` --
**Ran 36 tests, OK**; `manage.py seed_meshnet_data --dry-run` -- "would 91 created, 749 updated";
`manage.py check` -- no issues. Live: anonymous `api/meshnet/packs/` reports the `ep-copt` pack with
1 design group and 91 trait entries, and
`/spacemarches/compendium/?design_pack=ep-copt` lists its designs by name.

**Kept on the record.** `ensure_canonical_design_packs` deliberately does *not* clobber an existing
pack (`get_or_create(defaults=spec)`), so an install that already had the templated `ep-copt` row
keeps the old description; the development row was refreshed by hand, and the code is right for a
fresh install. A pack whose metadata carries a `status` is a pack whose state a reader can check
rather than infer -- which is why the status changed in the same commit as the rows.

## 10. The selector reaches the bot (S1's second surface, 2026-12-07)

Slice 1 was built on the situation page, but the same question gets asked in a Discord channel, so
the selector went back the other way as ``/dice 1d100 crit:ep source:Infosec``.

**One resolution path, two surfaces.** `sheet_stat_service.option_for(character, label)` is called
by `views._roll_from_form` (web) and by `run_discord_bot._resolve_dice_source_async` (Discord). A
second implementation of that lookup is exactly where the two surfaces would start to disagree
about what `Infosec` means, so the bot resolves it the same way: the caller's own dossier
(`resolve_discord_dossier`, the lookup that already exists), then their generated sheet
(`get_primary_linked_character_for_dossier`), then `option_for` -- and hands the engine a
`dice_roller.RollSource(label, value)`.

**What a `RollSource` is.** A `target` that arrives with a name. The label rides into the verdict
(`vs Infosec (62)` instead of `vs 62`), because a number nobody can place is not a result a table
can argue with; the *value* is resolved before `roll_notation`, so the engine still owns nothing
but the dice. `_checked_plan` words its refusals in the word the reader used: the same rule reads
```source` only means something with `crit:ep``` for a source and ```target` only means...```
for a number -- one rule, two nouns.

**The refusals, all ephemeral, all writing nothing, all handing back what was typed:** `source`
together with `target` (refused before the lookup, in the service's words); a number typed into
`source`, pointing at `target` instead; `source` without `crit:ep`; no linked dossier, pointing at
`/link`; a dossier with no generated sheet; a name the sheet does not offer -- answered with up to
twelve names it does, plus `no_options_reason` verbatim when it offers none, so an empty sheet is
quoted to the reader in their own words.

**What it deliberately does not do: write.** A source is a *reading*, not an action -- the same
seed rolls the same dice with and without one (`SourceTests` compares `RollResult.detail` for a
typed `target` against a named `source`) -- and a channel roll is still not a `TestRecord`:
`DiceSourceTests` asserts the count stays 0 in every refusal path. That leaves **Q3 of
`discord-bot.md`** open and sharpened: by the time the sentence is posted, the command has already
known the dossier, the sheet and the entry the number came from, and discarded all three.

**Verification, quoted (2026-12-07).** `manage.py check` -- "no issues (0 silenced)";
`makemigrations --check --dry-run` -- "No changes detected";
`spacemarches.test_dice_roller spacemarches.test_discord_bot spacemarches.test_roll_ui` --
**Ran 131 tests, OK**; full suite `--parallel 4` -- **Ran 1264 tests in 258.380s, OK
(skipped=1)** (1248 before this slice: `SourceTests` 7, `DiceSourceTests` 9). The command's own
surface is pinned by reading the real tree (`build_bot().tree.get_commands()` reports `source`,
optional, max length 120) rather than by asserting a dict literal.
