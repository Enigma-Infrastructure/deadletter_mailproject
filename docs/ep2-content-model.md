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

## What the store must hold, and why — the user's principle (2026-12-09)

> *"This is why we want our database to hold the items and things, because they can exist multiple
> times in different forms (IE: The core robot model — is different than an instanced robot +
> character sheet/ego)."* — the user, 2026-12-09

That is the model's foundation and every decision below is read against it: **a thing has its own
identity in the store, and an instance of it is a different record that points at the thing.** The
reason is not tidiness, it is duplication — and the corpus already demonstrates the problem in three
ways, measured:

* **The same thing is several rows.** **262** `(category, name)` pairs exist in more than one source.
  `gear / AR Illusion` is two rows (`c2mWuoFOEhrNVblR` from `bubz-ep2e`, `ep-crb:software:OUwhcOwBFzTJU688`
  from `meshnet`); `gear / Psychosurgery` is **four**; `character / Njál` is an instance twice over
  (`ep-crb:character:cwte80OcP1yBvMFN` and `19BofwooFcAeDgtP`). Nothing says these are one thing.
* **One column speaks three dialects.** `entry_id` is unique across all rows, but `bubz-ep2e` rows use
  a bare Foundry key (`c2mWuoFOEhrNVblR`), `meshnet` rows use `<pack>:<type>:<key>`
  (`ep-crb:software:…`), and pack-lane rows use `<pack>:<key>` (`csv-demo:access-jacks`). Three
  schemes in the field the store relies on for identity is how "the same thing" becomes unfindable.
* **An instance holds nothing to point at.** A `GeneratedCharacter` — our own instanced character —
  has no morph, design or shell reference at all; its `raw_data` is a dict containing `concept` and
  little else. The instance neither names the thing nor carries it, so "which core model is this an
  instance of" is not a question the rows answer.

So the first slice is not cosmetic: a thing cannot be referenced before it can be *named*, and today
it can be named three ways or not at all.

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

**A type and its instance — not two halves of one thing.** *(Corrected 2026-12-09: this brief first
called these "the two halves of a bot", and that was the wrong shape. The user's read is the right
one and the data agrees: a shell is a thing you can acquire, and a robot row is an ego already
sleeved into one. The wrong framing is kept here because it is the mistake the next reader is
likely to make too.)*

Split the corpus on its own fields and the line is clean, with no overlap:

| what | marker fields | rows | packs |
|---|---|---|---|
| **a type** (uninstanced — a thing to acquire/sleeve) | `acquisition` + `size` (+ `shellType` on a shell); **never** `egoType` | **99** | `robot-vehicle-shells` 38, `biomorphs` 14, `synthmorphs` 11, `pod-biomorphs` 6, `uplift-biomorphs` 6, `infomorphs` 4, `spacemarches` 1 |
| **an instance** (an ego in a type, with spend) | `egoType` + `points` + `skills` + `purchaseLog` + `characterDetails` + `homeDevice`; **never** `acquisition` | **69** | `robots` 21, `vehicles` 17, `premade-characters` 16, `creatures` 15 (and 1 stray `character` row inside `ep-crb`) |

Concretely, the same bot both ways: **`Aerostat`** (`character`/`robots`) carries `egoType="ALI"`,
`points` (5 entries), `spentPools` (5), `combatState`, `homeDevice`, `flex`, `threat` — and no
acquisition. **`Aerostat Shell`** (`gear`/`robot-vehicle-shells`) carries `acquisition`,
`shellType="bot"`, `size="large"`, `subtype="recon"`, `pools`, `physicalHealth.baseDurability=20`,
`firewallRating=30`, `movementRates` — and no ego, no skills, no spend.

**The instance does not name its type, even as an empty slot.** Probed: the `Aerostat` row contains
**0 uid-shaped strings**; `homeDevice` is `{"actorId": "", "itemId": ""}` and `combatState`,
`settings` and `network` are the same kind of blank. The only thing joining an instance to its type
is the **name convention** — and measured, that convention is real but partial: **20 of the 21
robots have an exactly matching `<name> Shell` row, and the 21st is `Docbot`**, whose shell is named
`Docbot Shell (WIP, Missing Hive)`. Eighteen of the 38 shells are vehicles (Buggy, Cargo Hauler,
Cycle, Flying Car, Microcar, Rover, Sled …), which is why the pack is called robot-**vehicle**-shells
— and that is not an accident either: **the 38 `ALI` instances are exactly the 21 robots plus the 17
vehicles**, so a bot and a vehicle are the same shape on the instance side and differ only in the
shell's `subtype` (`recon`, `groundcraft`, `aircraft`, `combat`, `utility`, `medical`,
`exploration`, `hybrid`, … — eleven values, mirroring the rules page's own headings).

The rules say more than the rows do: every robot shares a baseline payload (360-Degree Vision,
Access Jacks, Bot AI, Lidar, Mesh Inserts, Puppet Sock) *in addition to* the ware in its own
description, and that baseline appears nowhere in the data.

**One row shape serves every instance.** `character` rows in `premade-characters` (16), `creatures`
(15), `robots` (21) and `vehicles` (17) carry the **same 29 keys** with `egoType` as the only
discriminator — and it is a real taxonomy, not a label: `ALI` 38 (= the robots + vehicles exactly),
`Transhuman` 12, `Smart Animal` 8, `GMO` 5, `AGI` 2, `Uplift` 2, `Xenofauna` 2, one blank. a premade character's row really is a saved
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
3. **No link from an instance to its type.** A bot's ego row and the shell it runs in are two rows in
   two packs joined only by a naming convention (and the instance's `homeDevice` is a blank slot, so
   there is not even an unused target). Nothing can ask "which instances run in this shell", and an
   instance cannot say what it is built on.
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

Each is written as the question, the options, who decides, and its state. **Decided by the user
(2026-12-09):** CM3 (an instance names the type it is built on), CM6 (a fork extends the rail node),
and CM9 (the thing and the instance are different records, because a thing exists in many forms).
**Awaiting the user:** CM10 (one identity per thing across the lanes — the 262 duplicates and the
three id dialects). **What still gates the first slice:** only CM1, and its recommendation needs
nothing new. CM4–CM5 shape that slice; CM2 and CM7–CM8 are for later ones.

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

* **CM3 — how an instance names the type it is built on. DECIDED (2026-12-09, by the user): a typed
  link from the instance to the type.** The user's reason is the model itself: *a robot (shell) is a
  different thing from an instanced character (the ego/ALI in it)* — a type is uninstanced and
  acquirable, an instance is an ego with points already spent. That rules out the option this brief
  was written with ("two halves", or folding a bot and its shell into one row): it would merge a
  thing you buy with an ego that has a purchase log. The **interim** step, for the pairs the corpus
  already contains, is the name map stated in one place with `Docbot` as the documented exception;
  the **durable** form is a record we own, written when we author instances ourselves.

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

* **CM9 — is an instance a `character`, or its own concept? DECIDED (2026-12-09, by the user's
  principle): the thing and the instance are different records.** The store holds the item/thing
  once, with its own identity; an instance (an ego with a sheet) is a separate record that *points
  at* it. That is why one row per occurrence cannot work: the same core model appears as an item to
  acquire, as a morph to sleeve, and as the type behind a dozen characters, and each of those is a
  different form of one thing rather than a different thing. Practically: the `character` category
  keeps its one shape (all 69 rows do carry the same 29 keys, so nothing is split), and what changes
  is that the **thing gets a name an instance can reference** — CM10.
* **CM10 — one identity per thing, across the lanes.** The same thing currently lives in up to three
  lanes with three id dialects and 262 name-collisions (above). (a) **one canonical thing key**, and
  every lane projects into it — the dialects in §1 are mapped on import, so a new row is given the
  canonical form and the old ones are left round-tripping untouched; (b) keep per-lane identity and
  link lanes with a `same_as` edge; (c) leave the rows as they are and dedupe at read time by
  `(category, name)`. **(a) for everything written from now on, plus (b)'s edge for the 262 pairs
  that already exist** is the recommendation: never merge two rows that might be two things — a
  collision is evidence of sameness, not proof, and a merge that turns out wrong cannot be undone.
  (c) is rejected because it makes "how many of this thing exist" unanswerable and puts a name in
  charge of identity. *Decided by: the user — this is the identity call the principle implies, and it
  is the one that decides how the robot case ends up stored.*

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

**Slice 2 — "an instance says what it is built on" (CM3, decided).** Resolve `Aerostat` to `Aerostat
Shell` through one stated map (with `Docbot` as the documented exception), show the type on the
instance's page and the instances on the type's page, and let a reader see the two taxonomies that
exist today and are shown nowhere: the type's `subtype` (11 values — recon, groundcraft, aircraft,
combat, utility, medical, exploration, hybrid, …) and the instance's `egoType` (7). This is the piece
the request's robot examples are really about, and it needs no new table to begin.

**Slice 3 — the thing's identity (CM9/CM10).** Give a thing one canonical key across the lanes,
map the three existing dialects onto it on import, and add the `same_as` edge for the 262 pairs that
are already duplicated rather than merging them. This is what makes "the core robot model" a row a
reader and an instance can both name.

**Slice 4 — the fork record** (CM6 decided: extend the rail node with the document and revision the
fork came from; CM7). A fork is an instance derived from an instance, so it hangs off the instance's
document, never off the type.

**Slice 5** is authoring what the corpus lacks (CM8's second file, or a baseline row), which is where
a shared baseline stops being rules prose and becomes a record.
