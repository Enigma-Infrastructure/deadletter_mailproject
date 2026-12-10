# The content model: composed things, shared baselines, and the pass-on-pass record

Brief written **2026-12-09** on `production-readiness`. It answers a request to plan for the
"continual recursive" storage of Eclipse Phase content: morphs that have ware and traits, robots
that have several categories, characters with pass on pass of content, and forks that are all of
that, documented and saved.

It is a **brief, not a build**: what exists (verified, with the probe that verified it), what is
missing precisely, what the data cannot support, the decisions and who makes them, the non-goals,
and what will pin the first slice. It obeys `AGENTS.md` and does not re-derive what is already
settled elsewhere:

* **`docs/sheet-lifecycle-model.md` owns the document side** — source → sheet → narration, "a
  snapshot is a whole document plus a revision marker", and the rule that a retained state is what
  an anchor, a fork or a throughline hangs off. That document also says backups and forks are
  **deliberately absent upstream and so ours to design** (line 154), and that forks are *currently
  anchors* — which this brief treats as the starting point, not a thing to redo.
* **`docs/ep2-content-import.md` owns ingestion** — C4 (the source's `system` is stored verbatim),
  C5 (classify at read time; no new category, no migration), C7 (no multi-value cells).
* **`docs/sheet-engine-survey.md`** already read the sheet engine off Foundry, EP2e and the bundle;
  this brief does not repeat that survey.

Two rules pages were read for the **domain**, not for a schema:
<https://eclipsephase.github.io/en/16/21-robots.html> and
<https://eclipsephase.github.io/en/04/26-infomorphs.html>. The second returned only its navigation
in the extract, so the infomorph list below is taken from the CRB rows themselves instead — which
is the better evidence anyway, because the rows are what we would be modelling.

## 1. What exists today (verified)

**The row.** `Ep2Entry` (`spacemarches/models.py:854`) is a flat row whose only relation is a
`ForeignKey` to `DesignPack` (`related_name="entries"`); everything else about an item lives
verbatim in `system` (`JSONField`). Measured on the shared dev DB: `gear` 741, `trait` 338,
`know_skill` 285, `sleight` 136, `substance` 74, `character` 70, `skill_pack` 56, `skill` 48,
`morph` 47, `movement` 21, `modifier` 16, `weapon_accessory` 11, `misc` 11, `special` 10,
`environment` 9, `rep` 7, `ego` 5. The fixture itself is 1,042 rows across 55 packs; the extra rows
are the pack lane's.

**The recursion the source does carry — and it is thin.** A `morph` row's `system` may hold
`traits` and `ware` as maps of

```json
{"k000000000000000": {"design": {"uid": "trait:ep-crb:1tG3Nnx9ep2y6DDE"}, "levelIndex": 0, "isDisabled": false}}
```

**5 of the 47 morph rows carry either key** — and they are exactly the CRB infomorphs: **ALI, Agent,
Digimorph, Ikon, Operator**. The other 42 (14 biomorphs, 11 synthmorphs, 6 pod, 6 uplift, 4 in the
`infomorphs` pack, 1 Spacemarches) carry neither key at all.

**Those uids resolve, totally, by a fixed map.** The source's uid is `<type>:<pack>:<foundry key>`;
our `entry_id` is `<pack slug>:<type>:<foundry key>` — the same three parts in a different order.
Probed against the dev DB: **9 distinct uids referenced, 9 resolved, 0 missing**:

| source uid (`system.traits` / `system.ware`) | our row | its name |
|---|---|---|
| `trait:ep-crb:1tG3Nnx9ep2y6DDE` | `ep-crb:trait:1tG3Nnx9ep2y6DDE` | Digital Speed |
| `trait:ep-crb:Mxh3C00WOM6njb01` | `ep-crb:trait:Mxh3C00WOM6njb01` | Exotic Morphology |
| `software:ep-crb:z48MoZbOBdlLezZp` | `ep-crb:software:z48MoZbOBdlLezZp` | Mnemonics |
| `software:ep-crb:E9ZuQ11BWLZHiy8m` | `ep-crb:software:E9ZuQ11BWLZHiy8m` | Memory Lock |
| `software:ep-crb:heKVRlJbAYTLJGFz` | `ep-crb:software:heKVRlJbAYTLJGFz` | Copylock |
| `software:ep-crb:NZiyWZbgvwSH2TOX` | `ep-crb:software:NZiyWZbgvwSH2TOX` | Drone Rig |
| `software:ep-crb:k7urMokZi1CtLHOE` | `ep-crb:software:k7urMokZi1CtLHOE` | Enhanced Security |
| `software:ep-crb:q9sRiwG2PbYALsJw` | `ep-crb:software:q9sRiwG2PbYALsJw` | E-Veil |
| `software:ep-crb:K11p0n6V2m0986yk` | `ep-crb:software:K11p0n6V2m0986yk` | Oracles |

Note the second drift in that table: the source calls the last six `software`, our category calls
them `gear`. That is C5's read-time classification showing up one level down, and it is the reason
the map has to be *stated* rather than guessed.

**Nothing reads them.** The only code that reads a `traits` list reads a **character's sheet
document** (`character_sync_service`, `character_cross_sync`, `clearance_service`'s merge keys,
`discord_lifepath`). No code reads a morph row's `system.traits` / `system.ware`, so today an
infomorph's design list is invisible to every reader.

**Other list-shaped fields, which are not references** (they are prose or names, and treating them
as edges would invent a relationship): `gear.accessories` (key strings — `"smartlink"`,
`"safetySystem"`), `gear.attacks` / `modes` / `skills` / `reputations` / `activatedEffects` /
`passiveEffects`, `character.skills` (a dict of points), `morph.movementRates` / `conditions` /
`damagedArmor`, `trait.levels` (338 rows), `sleight.effectsToSelf` / `effectsToTarget`.

**Robots exist twice, and nothing joins the two halves.** The `robots` pack holds **21 `character`
rows** (Aerostat, Automech, Barracuda, Creepy, Docbot, Dwarf, …) with `egoType="ALI"` and a
statblock shape — aptitudes, skills, flex, pools, threat, motivations, purchaseLog. The
`robot-vehicle-shells` pack holds **38 `gear` rows** named "<name> Shell" (Aerostat Shell, Automech
Shell, …) with a *different* shape — `shellType`, `size`, `movementRates`, `physicalHealth`,
`firewallRating`, `passengers`, `acquisition`, `unarmedDV`. The names do not collide (`Aerostat` vs
`Aerostat Shell`) and **no key in either row points at the other**: the only thing joining a bot to
its shell is the naming convention — and measured, that convention is real but partial: **20 of the
21 robots have an exactly matching `<name> Shell` row, and the 21st is `Docbot`**, whose shell is
named `Docbot Shell (WIP, Missing Hive)`. Eighteen of the 38 shells are not robots at all (Buggy,
Cargo Hauler, Cycle, Flying Car, Microcar, Rover, Sled …), which is why the pack is called
robot-**vehicle**-shells. The rules say more than the rows do — every robot shares a
baseline payload (360-Degree Vision, Access Jacks, Bot AI, Lidar, Mesh Inserts, Puppet Sock) *in
addition to* the ware in its own description — and that baseline appears nowhere in the data.

**One row shape serves four different things.** `character` rows in `premade-characters` (16),
`creatures` (15), `robots` (21) and `vehicles` (17) carry the **same 29 keys** with `egoType` as the
only discriminator (`Transhuman`, `Xenofauna`, `ALI`); a premade character's row really is a saved
sheet (measured on Amaru Timoti: `aptitudes` 6, `skills` 17, `motivations` 3, `flex`, `pools`,
`threat`, `purchaseLog`, `favoriteItems`, `tasks`, `temporary`, `assets`, `characterDetails`,
`combatState`).

**And the pass-on-pass slots are present but empty.** `forkType` exists on all 69 character rows and
is `""` in every one (68 empty, 1 null). `favoriteItems`, `purchaseLog`, `tasks`, `temporary` and
`assets` are empty lists on the rows sampled. Nothing in our code models a fork as a record: a fork
is a **timeline node** today (`DossierTimelineEvent.KIND_FORK = "fork"`, with `diverges_from` naming
the event it branched from) and, per `sheet-lifecycle-model.md` §231, that is deliberate while forks
are anchors.

## 2. What is missing, precisely

1. **No reference layer.** The 9 uids are dangling strings inside a JSON blob. Nothing resolves
   them, so no reader can show what an infomorph is made of.
2. **No shared baseline.** The rules' baseline payloads ("all robots have …") are rules; the store
   has no way to say one, so a baseline could only ever be copied into each row and then drift.
3. **No join for a composed pair.** A bot's statblock and its shell are two rows in two packs with
   a naming convention between them.
4. **No traversal and no bounds.** Nothing walks a composition, so nothing detects a cycle or stops.
5. **No fork record.** A fork is an anchor, not a row; nothing states which document a fork came
   from, at which revision, or what it kept.
6. **Nowhere for a reader to see any of it.** A person cannot tell "Agent" is a shell *plus* two
   traits and three software from any page the site serves.

## 3. What the data does not support — say so rather than fake it

* **A morph's ware is not in the corpus** except for those 5 infomorph rows. "Every biomorph shows
  its ware" cannot be imported; it must be authored (here or upstream).
* **A robot's ware line is in the rules text, not in the rows.** The 21 `robots` rows carry
  aptitudes and skills; their ware is prose on a web page.
* **Forks cannot be imported at all.** `forkType` is empty everywhere; the field is a slot with no
  data behind it. Whatever a fork is, it is ours to define.
* **No quantity or priority on a part.** A morph that holds *two* of something, or that must take
  trait A before trait B, has no encoding.
* **No cross-pack key uniqueness.** `gear.accessories` names accessories by key string, and a key
  like `smartlink` is only meaningful with a pack beside it; resolving those needs a map that does
  not exist yet.
* **No statement of which ego inhabits which shell.** `robots` rows and `robot-vehicle-shells` rows
  are both anonymous: neither says "this ALI runs in that shell".
* **No derived/placed distinction.** Whether a robot's category is *placed* on it or *derived* from
  its shell is a decision (mirrors the mesh app's Q23) and is currently neither.

## 4. Decisions

Each is written as the question, the options, and who decides. **CM1–CM3 block any first slice**;
CM4–CM6 shape it; CM7–CM8 are for later slices.

* **CM1 — what a part reference *is*, in our store.** (a) a typed edge table
  (`ContentPart(parent, part, kind, order, quantity)`, FKs, validated at write time); (b) keep the
  source's uid strings inside `system` and resolve at read time through the fixed map above;
  (c) both — store the source verbatim (C4) *and* project edges at read time, adding the table only
  when something needs to be authored that the source cannot express. **(c) is the recommendation**:
  it needs no migration and no corpus change, it keeps round-tripping intact, and it puts the one
  vocabulary (`entry_id`) where the reader already looks. *Decided by: the engineer for the
  projection; the user before adding a table or a new field.*

* **CM2 — where a shared baseline lives.** (a) a row per (pack, category) that items resolve
  against at read time; (b) a constant in code; (c) a copy written into each item's `system` at
  import. **(a) or (b): a baseline is a rule, so it belongs where rules live, and reading it at read
  time means improving it re-reads old items** — (c) is how the same fact ends up in fifty rows and
  drifts. *Decided by: the engineer; the user if a baseline should be authorable from a page.*

* **CM3 — a bot's two halves.** (a) one row per bot, with the shell folded in (a corpus change);
  (b) two rows joined by a typed link, created and owned by us; (c) two rows joined by the name
  convention, derived at read time and stated in one place with a test. **(c) is the recommendation
  for the first slice and (b) for the durable answer** — the convention is real but partial (20 of
  21 robots, with `Docbot`'s shell renamed by a hand annotation), and a name that means something
  must resolve through one fixed map, not through every caller's guess. *Decided by: the user, because (b) creates records.*

* **CM4 — the bounds.** Compositions get a maximum depth and a maximum number of parts, both
  counted in **steps, not rows**, with cycle detection, and a page that says it stopped. Pick the
  numbers when the walk is written (depth 3 / 32 parts is the starting suggestion). *Decided by: the
  engineer.*

* **CM5 — a part the reader may not see.** A sealed or unpublished part must not become a name: the
  stub says it is withheld (or the page 404s if the reader has no part in the whole record), per the
  house rule that a name comes from data or not at all. *Decided by: the engineer, following
  `clearance_service`'s existing ladder.*

* **CM6 — what a fork *is*.** (a) a `Fork` row naming parent document + revision + `forkType`;
  (b) a `DossierTimelineEvent` of `KIND_FORK` carrying a link to the document it forked from
  (extending what exists rather than adding a second shape); (c) a general `derived_from` on the
  character/dossier record. **(b) is the recommendation**: a fork is *provenance*, the rail already
  has the kind, and `sheet-lifecycle-model.md` already says a retained state is what an anchor hangs
  off — the missing piece is the link to the *document and revision*, not a new noun. *Decided by:
  the user — this is the modelling call, and it is the one the request is really about.*

* **CM7 — what "saved" means for a fork.** A fork is a **new document**; the parent is never
  rewritten; both clocks are shown and labelled (the authored date on the fiction, the row's
  timestamp for audit); and "history is narrower than the present" holds — a fork of a state that has
  since been sealed shows the stub, not the content. *Decided by: the engineer, per the invariants.*

* **CM8 — does the CSV lane learn parts?** C7 refused multi-value cells. Options: a second file
  (`key,part_key,kind,order,quantity`) imported by the same service; a JSON cell (breaks C7); or no
  CSV support in this pass. **Recommendation: the second file, in a later slice** — it keeps C7 and
  gives a human a way to author the parts the corpus lacks. *Decided by: the engineer.*

## 5. Non-goals for this work

Not re-importing anything upstream; not fixing the Foundry system's missing ware; not touching the
MeshNet bundle or the vendored assets; no new category and no migration in the first slice; no
fork UI; no change to the licence position; no bulk authoring of the 42 morphs that carry no ware.

## 6. What will pin it

Tests that **name the key** rather than describe the shape: a uid from each `kind` resolves to the
row it names; an unknown uid yields a stub that *says* it is unknown (never a raw uid to a reader);
a baseline resolves for a robot and for a bot-shell alike; a composition longer than the bound stops
and says so; a cycle stops instead of recurring; and a sealed part is withheld rather than named.
One browser check on the page that first shows a composition, because a panel that never rendered
has passed every test ever written about it.

## 7. The smallest first slice, and why it is cheap

**"An infomorph's ware is a link."** Resolve the 9 uids through the fixed map (CM1c), show a
composition panel on the compendium detail for the 5 rows that have one, bound the walk (depth 2,
cycle check, "stopped" notice), and refuse an unknown uid with a stated stub. No migration, no new
table, no corpus change, no new vocabulary — the data is already there and already resolves, and the
cost is one resolver, one panel and the tests above. It is unblocked by every decision except CM1,
where the recommendation is (c).

**The second slice is the fork record** (CM6/CM7) — it needs the user's modelling call and it is the
half of the request the corpus cannot answer.

**The third** is authoring what the corpus lacks (CM8's second file, or a baseline row), which is
where "robots have several categories" stops being a naming convention and becomes a record.
