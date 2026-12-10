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

* **The corpus itself shows both failure modes at once.** `Njál` is three rows in two packs (ego,
  character, premade) with no link between them, and the pack called `robots` is **one ALI payload
  copied 21 times** — every key identical, only the name differs. Duplication and loss of identity are
  not hypothetical here; they are the current state.
* **But one link *is* written down.** `Muse` (an `ego`-category row) carries
  `defaultDigitalFormUid` → `ep-crb/ALI`, a `morph` row of `entry_type="digitalForm"`. So the pattern
  the principle asks for already exists in the corpus — once. Everywhere else the pairing is a
  *name*: 20 of 21 shells match their pilot row by name, and the 21st is a hand-annotated near-miss.

So the first slice is not cosmetic: a thing cannot be referenced before it can be *named*, and today
it can be named three ways or not at all — while the layers themselves (an ego, a body, and the row
that combines them) are already there, declared by the rows and waiting for the links.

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

**Three layers, declared by the rows themselves — an ego, a body, and the row that combines them.**
*(Corrected 2026-12-09, twice, and both mistakes are kept here because they are the ones the next
reader will make. This brief first called a shell and a robot row "the two halves of a bot"; then "a
type and its instance", with a table claiming 99 types against 69 instances. The user's challenge —
"the fact that things can be represented in multiple ways doesn't mean everything is represented as a
morph, or as shell. Did you find actual stat details for aerostats?" — broke both. The 99 was an
arithmetic slip (those packs sum to 80), and the marker-field split was the wrong tool altogether:
**432 rows carry some body-ish key and 391 of them are `gear`** — 46 gear rows carry
`physicalHealth` — so "has a stat block" cannot tell a body from a grenade.)*

The rows **declare** what they are, and the declaration is the discriminator:

| layer | how it declares itself | rows | the evidence |
|---|---|---|---|
| **an ego** (aptitudes, skills, memories — no body at all) | `category="ego"`, `system.type="ego"` | **5** | `ep-crb/ego/`: Dante, Hex, Muse, Njál, Qi — long-form aptitudes (cognition/intuition/reflexes/savvy/somatics/willpower), `flexPoints`, `motivations`, `languages`, and skills/traits/reps/substrains as **`{design: {uid}}` references** |
| **a body** (durability, pools, traits, ware — no ego) | `category="morph"`, or `shellType` on a `gear` row | **47 + 57** | the 47 `morph` rows (biomorphs, synthmorphs, pod, uplift, infomorphs — **five of them `entry_type="digitalForm"`**) and the 57 `entry_type="synthetic"` rows |
| **the row that combines them** (an ego *with* a body and a sheet) | `category="character"` | **70** | `robots` 21, `vehicles` 17, `premade-characters` 16, `creatures` 15, `ep-crb` 1 |

**The reference mechanism is real, uniform across layers, and it resolves.** An ego's `skills`,
`traits`, `reps`, `sleights` and `substrains` are `{design: {uid: "<type>:<pack>:<key>"}}` maps — the
same shape a body uses for its `traits` and `ware` — and the map onto our `entry_id` is fixed and
total (9 of 9, next section). **And one of them points at a body:** `Muse`
(`ep-crb:ego:puSJMqJfpC9NFmvm`) carries `defaultDigitalFormUid =
"digitalForm:ep-crb:wBQIwk2Tyq4C0Wlc"`, which resolves to **`ep-crb/ALI`, `category="morph"`,
`entry_type="digitalForm"`** — a morph row with `durability`, `pools`, `traits` and `ware`. So an
ego→body link *does* exist in the corpus, and the ALI digital form is the very row whose
`traits`/`ware` the probe above found resolving 9 of 9. Every piece of the model is present; what
varies is which row carries it and whether the link was written down.

**And the duplication is in the CRB itself.** `Njál` exists **three times** — the ego row
(`ep-crb:ego:vzZeYOtuFZWDOSlk`), the character built from it (`ep-crb:character:cwte80OcP1yBvMFN`)
and a premade (`19BofwooFcAeDgtP`). Dante, Hex and Qi each have an ego row **and** a character row;
**Muse has only an ego row** — the uninstanced ego, which is precisely the case the store must be
able to name. At the other extreme the pack called `robots` is **one payload hashed 21 times** (every
key identical, only the name differs) while the 38 shells are **38 distinct things** (DUR 20, 30, 30,
150, 250, 15 … size large → verySmall).

**What a `robots` row actually is.** It has **no body at all** — 0 of 21 carry any body key — and its
own text says so: *"These AIs can pilot and control the bot/vehicle they are designed for without
transhuman assistance"*, with one hardware field skill, **"Specific Bot"**. So it is an ego
*capability* named after the body it usually arrives in, not an instance of that body. The body
carries the real numbers: `Aerostat Shell` cites *EP2 p. 349* and holds DUR 20, armour energy 6 /
kinetic 4 ("Light Frame"), `meshHealth` 20, firewall 30, movement 8/32, size large, passengers 1 —
while the `robots` row cites *EP2 p. 327*. Two publication items, two rows, no link written between
them.

The rules say more than the rows do: every robot shares a baseline payload (360-Degree Vision,
Access Jacks, Bot AI, Lidar, Mesh Inserts, Puppet Sock) *in addition to* the ware in its own
description, and that baseline appears nowhere in the data.

**One row shape serves every combined row.** `character` rows in `premade-characters` (16),
`creatures` (15), `robots` (21) and `vehicles` (17) carry the **same 29 keys** with `egoType` as the
only discriminator — and it is a real taxonomy, not a label: `ALI` 38 (= the robots + vehicles
exactly), `Transhuman` 12, `Smart Animal` 8, `GMO` 5, `AGI` 2, `Uplift` 2, `Xenofauna` 2, one blank.
Which rows in it are real builds is measurable: `premade-characters` are **16 distinct** payloads
(Amaru Timoti: cog 20, sav 25, deceive 55, infiltrate 60 …) and `creatures` **15 distinct** — while
`robots` is **1** and `vehicles` **2** (12 + 5). So the duplication is concentrated exactly where the
user looked.

**And the pass-on-pass slots are present but empty.** `forkType` exists on all 69 character rows and
is `""` in every one (68 empty, 1 null). `favoriteItems`, `purchaseLog`, `tasks`, `temporary` and
`assets` are empty lists on the rows sampled. Nothing in our code models a fork as a record: a fork
is a **timeline node** today (`DossierTimelineEvent.KIND_FORK = "fork"`, with `diverges_from` naming
the event it branched from) and, per `sheet-lifecycle-model.md` §231, that is deliberate while forks
are anchors.

**The premades are the oracle — and ours carry no equipment yet.** The user pointed at
<https://eclipsephase.github.io/en/05/00-sample-characters.html>, and it settles what the 16
`premade-characters` rows are: the book's own sample characters, all **16 names matching ours exactly**
(Amaru Timoti, Astika, Berk, Chi, Dante, Elis, Hex, Jinx, Killjoy, Njál, Pivo, Qi, Sava, Shrike,
Whisper, Zahiri), each published as a **character-sheet PDF** (`/en/05/dante.pdf`, `hex.pdf`,
`qi.pdf`, …) and cited by our rows as *EP2 p. 94* and following. A premade is the whole model in one
row — an ego,
its morph, its gear, and that gear's sub-ware — which is exactly why it is the right thing to test
against. **But our imported copies have nothing on them, and that is measurable:** all 16 are 29 keys
and 5.4–6.8 KB of JSON with **0 uid-shaped strings**, and `assets`, `favoriteItems`, `purchaseLog`,
`tasks`, `temporary` are **empty lists** — a sheet with aptitudes and skills and no possessions. The
reason is in the fixture, not the rows: `spacemarches/fixtures/ep2_entries.json` is 1,042 Django
records and contains **no `"items"` at all** (nor `wearables`, `inventory` or `equippedItem`).
`seed_ep2_data`'s docstring says the fixture "preserves the full pack `system` payload per entry" —
which is true, and is also the whole explanation: a Foundry actor's embedded Items live **outside**
`system`, so a fixture built from `system` alone cannot carry them. The Bubz module has them; our
vendored copy never did.

**The source *is* pullable — checked, not assumed (2026-12-09).** `git ls-remote
https://github.com/Bubz43/ep2e` answers (HEAD `88474c55`), the repo is public, and a tree-only clone
is 1,641 paths whose packs are **one JSON per document at `src/packs/<group>/<Name>_<key>.json`** —
56 groups, and the ones our fixture came from are all there with the same counts: `premade-characters`
**16**, `robots` 21, `robot-vehicle-shells` 38, `firearms` 11 … Pulling one actor (Amaru Timoti,
86,016 bytes where our fixture kept 5,358) gives **22 embedded items** — `physicalTech` 15,
`software` 3, `physicalService` 1, `firearm` 1, `trait` 2 (Cortical Stack, Mesh Inserts, Anonymizer,
Fake Ego ID, Medium Pistol, Smart Clothing, TacNet, VPN, Chameleon Cloak, Microbug, Skinflex,
Edited Memories …) — **with sub-parts**: `Medium Pistol` carries
`accessories: ["smartlink", "safetySystem"]`, the exact bare-key strings the paragraph above flags
as not-a-uid. Even the module's own TODO survives as an item: **`Note: Add Spy, Cleaner Swarms
(missing in VTT)`** — the source data admits its own gap. And the actor's `system.morph` is **null**
in this pack file, so the samples arrive as egos with gear, not sleeved.

**And the duplication your principle is about is in the module itself, in three places at once:**

* **At the design layer** — `Cortical Stack` has **three** pack files
  (`standard-augmentations/Cortical_Stack_7HxuoCN9yZIMJNet.json`, `…_7biRkgw8K1FiAjqI.json`,
  `…_JYepC80MRgCtK8CB.json`), `Mesh Inserts` has two, `Medium Pistol` exists as `firearms/…` **and**
  `railguns/…` — different Foundry `_id`s, same name.
* **At the instance layer** — every actor embeds **its own copy** with a fresh `_id` (Amaru's
  Cortical Stack is `qpDa1i7Z6CT7WZI1`, the pack's is `7HxuoCN9yZIMJNet`), so **0 of 22 of Amaru's
  items match a pack design by id**; only the name joins them.
* **And the copies drift** — pack `Mesh Inserts` says `wareType: "hardware"`, the copy inside Amaru
  says `"cyberware"`; pack `Cortical Stack`'s `description` differs from the copy's. Two records of
  one thing, disagreeing, in the upstream data.

The one difference that *is* legitimate is also the tell: both copies have the same 26 keys and
the same key set, differing only in **`state`** — `equipped: false, fabStartTime: 0` on the design
versus `equipped: true, fabStartTime: 4083750000` on the copy. That is the design-versus-instance
split carried in a single field, which is the whole argument for CM10/CM11: **one design record, an
instance that references it and owns the state.**

## 2. What is missing, precisely

1. **No reference layer.** The 9 uids are dangling strings inside a JSON blob. Nothing resolves
   them, so no reader can show what an infomorph is made of.
2. **No shared baseline.** The rules' baseline payloads ("all robots have …") are rules; the store
   has no way to say one, so a baseline could only ever be copied into each row and then drift.
3. **The links that exist are the exception, not the rule.** One ego→body link is written down
   (`Muse.defaultDigitalFormUid` → the ALI digital form) and the trait/ware references resolve — but
   every `character` row, the layer that *combines* an ego with a body, references neither: `Njál`'s
   character row holds 8 keys and no target, the `robots` rows hold **0 uid-shaped strings**, and
   `homeDevice` is `{"actorId": "", "itemId": ""}`. The corpus can pair a name to a name and
   nothing more — nothing can ask "which egos can run in this shell", and `Njál`'s three rows cannot
   be told apart from three different people.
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
(2026-12-09):** CM3 (an instance names the type it is built on — reframed: an ego names the body,
see §1), CM6 (a fork extends the rail node), and CM9 (the thing and the instance are different
records, because a thing exists in many forms). **Awaiting the user:** CM10 (one identity per thing
across the lanes — the 262 duplicates and the three id dialects), CM11 (the combined row references
an ego and a body instead of copying them) and CM12 (how the premades get their equipment). What
earlier drafts treated as settled — CM1's reference form — is still the recommendation (store
verbatim, project at read time), and slice 1 no longer waits on it because the guard below needs no
decision at all. **What still gates the first slice:** only CM1, and its recommendation needs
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
  the **durable** form is a record we own, written when we author instances ourselves. **Reframed
  2026-12-09 (see §1):** what the link connects is an **ego** to the **body** it is paired with — and
  the pilot rows are a generic capability (one template ×21), not instances of one body — so the
  durable record is the combined row, **CM11**.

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

* **CM11 — the combined row: reference, or duplicate?** `character` rows are where an ego meets a
  body, and today they copy: `Njál` is an ego row *and* a character row *and* a premade, and `robots`
  is one ALI payload 21 times. (a) a character row **references** an ego row and a body row and owns
  only the sheet — which is what the corpus already does once, in `Muse`'s `defaultDigitalFormUid`;
  (b) keep copying and link the copies with `same_as` (CM10's edge); (c) leave it. **(a) is the
  recommendation** — it is the only option that makes "which egos can run in this shell" askable, it
  keeps one copy of each layer's arithmetic, and `sheet-lifecycle-model.md` already says a sheet is a
  whole document with its own revisions, which is what the character row would then *be*.
  *Decided by: the user — it decides what a character row means, and it is the other half of the
  principle stated in §0.*

* **CM12 — how the premades get their equipment.** The possession relation (this character carries
  these items, and these items carry these sub-parts) is not in our data, and a premade without it is
  a sheet with no possessions. (a) re-import the Bubz43/ep2e actors **with their embedded items**,
  through a lane that keeps the relation rather than flattening it into `system`; (b) transcribe it
  from the sixteen published PDFs; (c) author it in our own lane. **(a) as the source and (b) as the
  independent check** is the recommendation — the PDF is the human-readable oracle, so a
  transcription that disagrees with a re-import is detectable rather than silent, and (c) alone would
  mean inventing canon. *Decided by: the user — what's decided is the **shape** of the lane (how a
  possession relation is stored), not whether the input exists: the source is public and pullable,
  proven below, so the question is how the actor, its items and their sub-parts become rows without
  losing the relation.*

* **CM13 — what to do with the source's `Note: Add …` items.** Eight of the 400 embedded items are
  not items: they are the module's own TODO notes stored as item documents (`Note: Add Spy, Cleaner
  Swarms (missing in VTT)`, …), and each names a gap the source could not fill. (a) exclude them from
  the possession relation and surface them as a *stated* note on the character, so the gap is visible
  rather than silently dropped; (b) store them as flagged rows; (c) ignore them. **(a) is the
  recommendation** — the house rule is that a placeholder must announce that it is a placeholder, and
  something that says *"missing in VTT"* is the source telling us what we do not have. **(c) is
  rejected for the same reason twice: it loses information and it hides a known hole.** *Decided by:
  the engineer, following the invariant; the user if the notes should be visible to a reader.*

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

**Built 2026-12-09 — `spacemarches/test_ep2_content_references.py` (11 tests, `OK`).** It walks every
`{"design": {"uid": …}}` and every `*Uid` in the corpus, resolves each through the fixed map, and
pins the shape facts above: the ego layer exists and comes from the meshnet lane, no row carries both
a body and an ego, the 16 premades are the published sample characters, and the premades carry **no
possession relation** (a test written to fail the day that changes). Two things came out of writing
it, both worth more than the test:

* **It found a defect on its first run.** Two trait rows write an unset rep as **`rep::`** — one on
  each side of the pack (`ep-crb:trait:536MloIt3WGIY6xj` and `ep-copt:trait:VSsY0z935mJers68`, both at
  `system.levels[0].effects.…selectors[0].repUid`). A type with two empty parts is not a reference:
  *absent is not empty*, and a placeholder that looks like a uid is worse than a missing key because
  a reader cannot tell it is one. The guard excludes them from the resolution walk and **pins them by
  name in their own test**, so a third cannot appear unnoticed.
* **The lanes are not interchangeable.** Seeding only the bubz `ep2_entries.json` fixture made the
  guard pass *vacuously* — 0 uids found — because every `design.uid` in the corpus, and all five ego
  rows, come from the **meshnet** lane. Both lanes are now seeded, and "where the layer lives" is
  itself a test.

**The lane's feasibility, measured — the premades' items mostly resolve already.** Pulling all 16
Bubz actors gives **400 embedded items**; **370 of them (92.5%) match a design row we already hold by
name**. The 30 that do not are self-explaining, and that is the whole argument for doing this import
carefully rather than bulk-loading it:

* **8 are not items at all** — they are the module's own TODOs carried as item documents:
  `Note: Add Spy, Cleaner Swarms (missing in VTT)`, `Note: Add Dwarf Bot, Servitor`,
  `Note: Add Dino Pet`, `Note: Add Pusher Swarm & Drug (missing in VTT)`,
  `Note: Add Fixer Swarms (missing in VTT)`, `Note: Add Automech`,
  `Note: Add Guardian Angel Bot, Smart Hawk`, and `Add: Saucer, Gnat Bot`.
* **Some are name variants** of things we hold — `Psychosurgery App`, `Enhanced Behavior
  (Aggression)`, `Enhanced Behavior (Fork Cooperation)`, `Enhanced Behavior: Curiosity`.
* **Some are not gear at all** — `Allies (Scum Tribe)`, `Enemy (Cognite)`: relationships modelled as
  items in the source.

So the lane is a mapping exercise with a known shape, not a discovery: references for the 370, an
explicit non-item class for the notes (CM13), a stated variant map for the few renames, and a
decision for whatever is genuinely absent.

## 7. The smallest first slice, and why it is cheap

**"An infomorph's ware is a link."** Resolve the 9 uids through the fixed map (CM1c), show a
composition panel on the compendium detail for the 5 rows that have one, bound the walk (depth 2,
cycle check, "stopped" notice), and refuse an unknown uid with a stated stub. No migration, no new
table, no corpus change, no new vocabulary — the data is already there and already resolves, and the
cost is one resolver, one panel and the tests above. It is unblocked by every decision except CM1,
where the recommendation is (c).

**And before any panel, the guard: a corpus-wide reference test.** Walk every row's `system` for
`{"design": {"uid": …}}` and for `*Uid` keys, map each through the fixed map, and assert they all
resolve — the five digital forms' 9 uids, the five ego rows' skills/traits/reps/substrains, and
`Muse`'s `defaultDigitalFormUid`. It pins the two invariants measured in §1 as well: **no row carries
both a body and an ego**, and the 16 premades carry **no possession relation** — a test written to
fail loudly the day the equipment import lands, which is the point (CM12). Cheap, and it is the exact
shape the premade reconciliation widens into once the items are there.

**Slice 2 — the same panel for an ego.** An ego row's `skills`, `traits`, `reps` and `substrains` use
the identical `design.uid` mechanism, so `Muse`'s sheet can be shown from references rather than
copies — including its `defaultDigitalFormUid`, **the one ego→body link the corpus already contains**.
Two panels over one resolver, no new table.

**Slice 3 — the thing's identity (CM9/CM10).** Give a thing one canonical key across the lanes, map
the three existing dialects onto it on import, and add the `same_as` edge for the 262 pairs that are
already duplicated rather than merging them. The first two targets are the concrete cases: the
`robots` pack's **21 copies of one row**, and the `Njál` trio.

**Slice 4 — the combined row references its layers (CM11).** An ego and a body are each named once
and the character row keeps only the sheet.

**Slice 5 — the fork record** (CM6 decided: extend the rail node with the document and revision the
fork came from; CM7). A fork is a combined row derived from a combined row, so it hangs off that
document, never off the body.

**Slice 6** is authoring what the corpus lacks (CM8's second file, or a baseline row), which is where
a shared baseline stops being rules prose and becomes a record.
