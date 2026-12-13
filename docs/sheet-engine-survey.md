# The sheet engine: source study of Foundry VTT, the EP2e system, and Bubz MeshNet

Status: **survey complete** (2026-12-03) for every question `docs/play-layer.md` Q10-Q19 put to it.
Three narrow points are marked "not verified" in place and listed at the end; nothing is guessed.
Nothing here is ported yet — this document is the evidence, not the build.

Same shape as `docs/roll-model.md`: what we take, what we leave, where the sources disagree, and
the numbered answers. As there, "ours" means the Django side, and the standing rule is the filter:
**a bundle is never the only way to see data.**

## The sources surveyed

| Source | Exact version | Read for |
|---|---|---|
| Foundry VTT official docs + API | Articles and API pages as served 2026-12-03 (v14 API; URLs inline below) | compendium packs, actor/item documents, the actor data model, sheet rendering, tokens/instances |
| `Bubz43/ep2e` | local clone `/tmp/ep2e-foundry` at `88474c5` (v1.3.3, Foundry 13 — the commit `roll-model.md` was written against) | `template.json` + `src/entities/`, the actor sheet `src/entities/actor/actor-sheet.ts`, pack lookup `src/entities/components/compendium-search/`, skills `src/features/skills.ts`, modifier machinery `src/success-test/success-test-base.ts` |
| Bubz MeshNet | `C:/Users/Prism/Documents/Code Bases/mesh-net`, branch `rework` at `1bb7e936` (2026-12-02) — *not checked out on the current dev box (2026-12-13)* | design packs/identities `packages/shared/`, scopes `packages/reactivity/src/game/` + `.../design-scope.ts`, the embed `apps/embed/src/`, the simulspace export `packages/solo-simulspace/src/models/` |
| The vendored bundle | `spacemarches/static/spacemarches/`: `assets/index-_2AospXH.js` (app-family build of unknown commit) and `meshnet-embed/` (built from mesh-net `rework` `apps/embed`; sizes match `apps/embed/dist/sheet/` + `dist/stats/` on this machine) | boot contract, licence, build story |
| The prose rules | `https://eclipsephase.github.io/en/03/00-game-mechanics.html` (chapter page read as its TOC only), body text `src/03/02-types-of-tests.md` in `github.com/luizbgomide/EclipsePhase2e-ptbr` | what a number or a name means |
| The dev database | `db.sqlite3`, rows read 2026-12-03 | what documents actually store |

## Foundry fundamentals: what each concept mechanically is

| Concept | What it is in Foundry | Mechanical impact for us |
|---|---|---|
| **Actor document** | A primary document, server-stored per world ("each of which is saved to its own database table", https://foundryvtt.com/api/). Type data lives under `system`: a declared `TypeDataModel` (`defineSchema`, `prepareBaseData`/`prepareDerivedData`, https://foundryvtt.com/api/classes/foundry.abstract.TypeDataModel.html) or a free-form `template.json` schema — what ep2e uses (`template.json` `Actor.types` = `biological, character, synthetic, infomorph`). Derived values are computed **from source data on every update**, never trusted as stored (https://foundryvtt.com/article/system-development/ §"Preparing and Deriving Data"). | A renderer takes a document and re-derives. A stored derived number is a cache; Q17's "rules win, a stored disagreement is shown not copied" is how Foundry already behaves. |
| **Item** | A rules element as its own document; added to an Actor it becomes an embedded "Owned Item" — a **copy**: "changes to the original in the directory do not propagate to the actor, and vice versa" (https://foundryvtt.com/article/items/). | Ware/traits/drugs are items with identity (already taken by `sheet-lifecycle-model.md`). Copy-then-diverge is the primitive everywhere. |
| **Actor sheet** | An Application ("A special kind of Application that allows users to view and edit a given type of Document", https://foundryvtt.com/article/glossary/), registered per subtype (`DocumentSheetConfig.registerSheet`, https://foundryvtt.com/api/modules/foundry.applications.sheets.html). Classic variant renders "by evaluating its HTML template against the object of data provided by getData" (https://foundryvtt.com/api/v10/classes/client.ActorSheet.html) — **client-side**, against the document, re-rendered on every change. | The sheet is a view of **a document**, not of "a character". Documents do not render themselves. This is the frame Q13 must be tested against. |
| **Compendium pack** | A lazily loaded, one-document-type collection sourced from **world, system or module** (https://foundryvtt.com/article/compendium/ §Compendium Types), declared in the manifest `packs` array with `path`, `type`, `system`, per-role `ownership` (https://foundryvtt.com/article/module-development/). Locked = read-only; "changes … will be lost when the module or system updates" (compendium §Locking). | The mechanical target for **Q19**: declared content with a scope, a type, per-user visibility, and an update story. |
| **Import / backup** | "Once content has been imported into a game world it becomes a localized part of that world, and any changes … will not be reflected in the compendium … This allows you to use compendia as a means to **back up** … original, unaltered copies" (compendium §Importing). Dropping a document into a pack "will create a new copy". | Backup = **copy and freeze**. There is no edit history in Foundry at all; a duplicate is just another mutable document. |
| **Instance in a scene** | A Token document holds `actorId` ("Represented Actor", https://foundryvtt.com/article/tokens/). **Linked** token = the world actor itself (live, shared). **Unlinked** = a synthetic actor "created by merging the Base Actor with changes that are specific to the Token" (https://foundryvtt.com/article/v11-actor-delta/; `TokenDocument#actor`, https://foundryvtt.com/api/classes/foundry.documents.TokenDocument.html). A placed token is "its own independent copy" of the prototype. | The Q11 mechanic: one actor, **many presences**, each presence carrying deltas that never touch the base document. |

### What ep2e adds on top (between Foundry and us)

- **The sheet is Lit, not Handlebars.** `ActorEPSheet implements EntitySheet` and renders web
  components directly: `get content` returns `renderCharacterView(this.actor.proxy, this._token)`
  (`src/entities/actor/actor-sheet.ts:94-98`), and it **re-renders on every data change**
  (`this.actor.subscribe((act) => ... this.render(false))`, `:75-77`). The input is a *prepared
  proxy* (`this.actor.proxy`), not raw `system` data. So upstream renders client-side from
  document-derived state — option (B) in Q13's terms — on both of its generations.
- **The sheet follows the instance, not the character.** The constructor subscribes to the token
  and swaps `this.actor` when the token's actor changes (`:48-71`); `linked` handling at `:43-73`
  is the same linked/unlinked distinction as above.
- **A skill is code, not data.** Seventeen fixed keys (`SkillType`, `src/features/skills.ts:18-36`)
  live in `template.json`'s `skills` object as `{points, specialization}`; the display name is in
  the localization catalogue; field skills add a free-text `field` (`SkillData`/`FieldSkillData`,
  `:66-72`). Adding a skill to the *ruleset* is a code change. This is the prescriptive limit that
  Q9's correction refuses.
- **Packs are content.** Declared in `system.json` `packs` (Actor packs `premade-characters`,
  `biomorphs`, …; item packs under `src/packs/`), enumerated at search time as
  `for (const pack of game.packs.values())` filtered by `pack.visible` and `pack.metadata.system`
  keyed `world | ep2e | modules`, contents fetched with `pack.getDocuments()`
  (`src/entities/components/compendium-search/compendium-search.ts:63-76`).
- **Items own effects.** Traits/ware/drugs implement `currentEffects`
  (`src/entities/applied-effects.ts:35-39`); collected effects keep the **source item's name**
  (`SourcedEffect`, `Source` symbol, `src/features/effects.ts:205`) and arrive at the test as named
  parts (`modifiersAsParts`, below).

### What MeshNet adds on top (the rewrite, closest to our target shape)

- **Identity strings are the model.** `DesignIdentifier.toString` is
  `` `${type}:${packId}:${designKey}` `` (`packages/shared/src/models/common/design-identifier.ts:96-101`),
  parsed by `fromString` (`:74-86`). That is exactly the key our documents store:
  `activeSkill:ep-crb:7O13YYJMcejRbw1T`, and the stored entry is
  `{"design": {"uid": "activeSkill:ep-crb:7O13YYJMcejRbw1T"}, "points": 90, "type": "activeSkill"}`
  (dev DB, `GeneratedCharacter` id 7).
- **`designKey` is deterministic.** `digest(type + namedKey).slice(0, 16)` with `_`→`0`, `-`→`1`
  (`packages/shared/src/utils/design-pack-builder.ts:133-138`, ohash). The identity does not
  depend on the display name — a renamed skill keeps its identity, a reworded rule keeps its key.
  That is what makes "names come from data sources" possible at all.
- **Search runs over a scoped pack closure, not over one catalogue.**
  `GameScope.createSubScopeAndInject(directPackIds)` collects the declared ids, their transitive
  `pack.data.dependencyIds`, and the game config's `requiredDesignPackIds`
  (`packages/reactivity/src/game/game-scope.ts:80-118`); `DesignScope.getResolvedDesignsByTypes`
  enumerates the **visible** packs of that closure (`.../design-scope.ts:287-305`), hides
  GM-only packs and any pack whose dependency is hidden (`:75-90`), and applies cross-pack
  **substitutions** — one pack's design replaced by another's, intra-pack substitution forbidden
  (`:100-130`). The "select skill" field is a `ComboboxField` over exactly that resolution
  (`packages/point-buy/src/view/skills/PointBuySkillsStep.tsx:129-130,156`).
- **Scopes are layered per record.** Per point-buy document (`apps/embed/src/embed.tsx:109-113`,
  `apps/pwa/src/routes/characters/point-buy-page.tsx:37`), and per narrative: a solo-simulspace
  builds a sub-scope per embedded character (`packages/solo-simulspace/src/mappings/solo-simulspace.ts:83-92`).
- **A sheet travels with its packs.** `serializeSheet` writes `dependencyPacks` into every exported
  document — "packs travel with the sheet so the document stands on its own if the catalog ever
  moves" (`apps/embed/src/embed.tsx:44-61`) — and the simulspace export is the same deal at
  narrative scale (`SoloSimulspaceExportedModel { dependencyPacks, simulspace { pointBuyCharacters … } }`,
  `packages/solo-simulspace/src/models/solo-simulspace-model.ts:28-36`).
- **Designs carry their sourcebook.** Each built design gets `references.own = {pages, source: packName}`
  (`design-pack-builder.ts:48-57`) — a page citation per rule. That is the "sourcebook" seam for
  Q19: a data source is the bundle a name resolves in; a design is where "what the rule says" is cited.

## What we take

| Take | From | Into |
|---|---|---|
| The renderer takes **a document**, and re-derives from it every render | Foundry sheet contract; `play-layer.md` Q17 | the sheet renderer (Q13), the snapshot renderer |
| Identity first: `type:pack:designKey`, hash-stable, name kept out of the key | MeshNet `DesignIdentifier` + `design-pack-builder` | `pointBuy.skills` keyed shape (already stored) |
| A data source is declared content with scope, visibility and dependencies | Foundry packs (`system.json` `packs`, ownership) + MeshNet `DesignPack.dependencyIds` | Q19 |
| Sourced modifiers are named parts (`Effect[Source]` → `{name, value}`) | ep2e `modifiersAsParts` (`success-test-base.ts:156-163`) | `TestRecord.modifier_parts` (already built) |
| Scene state lives on the instance (token deltas), never written into the base document | Foundry's synthetic actor / ActorDelta | the scenario's transient state (`sheet-lifecycle-model.md`, already decided) |
| Backup = copy and freeze | Foundry compendium import/export; MeshNet packs-travel | snapshots / `SheetRevision` (stronger: we also keep history) |
| A document carries its packs | MeshNet `dependencyPacks` | already mirrored in `sheet_embed_service.stored_document` |

## What we leave

| Leave | Why |
|---|---|
| Client-rendered handlebars/Lit sheets as *the* renderer | Both sources assume a permanent client bundle trusted with all the data. Ours is neither; Q13. |
| The 17-key skill enum and catalogue names (`template.json`) | Prescriptive. Q9's correction: template names for unnamed skills, real names from data sources, so EP2e data can drive fantasy/OSR settings. |
| Mutation with no history (`updater.path(...).commit()`, Foundry's in-place updates) | A snapshot is a commit (`sheet-lifecycle-model.md`, Q12); Foundry's duplicate-and-pray backup is the thing we are improving on. |
| `game.packs` / Foundry's per-world document DB | Django rows already hold the compendium (`DesignPack`, `Ep2Entry`); see Q19(a). |
| The morph-owned-by-flags derivation and resleeve-by-delete-re-add | Already rejected in `sheet-lifecycle-model.md` §Reference pass. |
| Everything die- and ladder-shaped | Already ported under `roll-model.md`. |

## Where the sources disagree — with each other, and with the prose

1. **The licence claims do not stack cleanly.** `Bubz43/ep2e`'s README carries a CC **BY** 4.0
   badge (README.md:31); mesh-net's `LICENSE` is CC **BY-NC-SA** 4.0 (full text, first line
   "Attribution-NonCommercial-ShareAlike 4.0 International"); the app's own attribution card says
   the Eclipse Phase content is used "with attribution to Posthuman Studios" under CC BY-NC-SA 4.0
   (`apps/pwa/src/components/AttributionCards.tsx:28-46`); and our `Ep2Entry` / `seed_ep2_data`
   docstrings claim the fixture (which contains Posthuman's content) came from packs "(CC BY 4.0)"
   (`spacemarches/models.py:742`, `spacemarches/management/commands/seed_ep2_data.py:3`). The
   code-repo badge does not relicence the rules content, and the vendored bundle itself states
   BY-NC-SA in its message catalogue ("l5+Jvz" entry in `meshnet-embed/meshnet-embed.js`).
   Not legal advice, just the discrepancy: our docstrings say the *lenient* licence for what is
   likely the *restrictive* content. Worth correcting the wording before anyone distributes.
   **Settled (2026-12-03):** the wording is corrected across `models.py`, both seed commands,
   `fixtures/ATTRIBUTION.md`, `about.html`, `compendium_detail.html` and the root `README` -- all
   now say CC BY-NC-SA 4.0 with attribution to Posthuman Studios, and `ATTRIBUTION.md` keeps the
   code-vs-content distinction explicit (the author's CC BY 4.0 covers the *system's code*, not
   the Eclipse Phase content the packs quote). The CC BY-NC-SA 3.0 questionnaire/census notice is
   a separate, already-correct licence and is untouched.
2. **Q3's premise in `play-layer.md` ("effects carry an 'automate' toggle") is not where the
   toggle is.** Upstream keeps `automate` on the **test's modifier state**, default on, flipped per
   roll (`SuccessTestModifiers` in `src/success-test/success-test-base.ts:98-113`): with it off the
   effect-derived modifiers drop out (`activeModifiersFromEffects`, `:141-147`) and only
   *temporary* hand-set modifiers survive (`activeSimpleModifiers`, `:149-155`). The effects
   themselves (on ware/traits/drugs) carry no toggle.

   **Landed 2026-12-05:** the false premise is corrected in place in `play-layer.md` Q3, where the error
   is kept on the record beside the decision it had been wrongly attached to.
3. **`sheet_stat_service.py:15-17` says pack design data "is not in the document at all."** That is
   true of the row it read (dev DB character 7 stores the keyed skills with an **empty** `packs`
   map) and false as a rule: the export path writes `dependencyPacks` into every document
   (`apps/embed/src/embed.tsx:52-61`), `stored_document` accumulates them into `stored["packs"]`
   ("the evidence a reader needs to render the sheet's designs",
   `spacemarches/services/sheet_embed_service.py:180-190`), and the names are additionally rows we
   already hold — see Q9.
4. **Neither source renders what Q13's recommendation renders.** Foundry renders sheets client-side
   from document data; ep2e renders Lit elements client-side from a prepared proxy; the MeshNet
   embed renders a SolidJS view client-side from the payload. Server-rendered HTML **fragments**
   are our mechanism, not theirs. What they do all three agree on is the *contract* — render one
   document, re-render on change, never let the client's state be the truth. Tested in Q13 below.
5. **Skills: code vs data.** The prose rules name skills as content; ep2e hardcodes them
   (`SkillType` + `template.json` + catalogue strings); MeshNet makes them pack designs with hashed
   identities. Q9's correction ("not prescriptive") follows MeshNet deliberately, and ep2e is the
   counter-example — its sheet *cannot* show a skill the enum does not know.
6. **Opposed tests exist in the prose and not in the code.** `roll-model.md` used to say "Opposed rolls
   are not resolved … if scenarios need opposed tests, that is our rule to write" — and the prose
   **does** resolve them: both sides roll, the higher roll under target wins, criticals trump
   (`https://raw.githubusercontent.com/luizbgomide/EclipsePhase2e-ptbr/main/src/03/02-types-of-tests.md`,
   §Opposed Tests). What is upstream's gap is the implementation, not the rule.

   **Landed 2026-12-05:** `roll-model.md` now says the work is to port the prose's rule, and keeps the
   old wording as the error it was, in the bullet that made it.

## The numbered answers

> **Re-landed 2026-12-03.** This document was committed truncated at 167 lines, mid-Q13 (the same in
> `git show HEAD`); the tail below is restored from the decisions recorded in `docs/play-layer.md`
> and the handoff's checkpoints, argued from evidence already in this document's body. No citation is
> invented here — a claim that would need one is marked *not verified* at the end.

**Who owns what, and why the answers below are restatements on purpose.** The **decisions** Q13–Q19
belong to `docs/play-layer.md`, which keeps the numbered register; this document keeps the
**evidence** they were argued from. So each answer below names its decision again *and* says where the
register is — deliberately, so that a reader arriving here knows which of the two copies is
authoritative when they diverge. Since 2026-12-05 `play-layer.md` states each question once, in its own
entry, with the evidence pointed at here. If you want what was decided rather than why, read
`play-layer.md`.

### Q13 — who renders a sheet?

The recommendation under test: **(A)** server-rendered HTML fragments (the sheet and every partial)
that the bundle posts to and swaps in, tolerant of old documents, clearance applied before anything
is emitted; the bundle owns only the roller's typed arithmetic and the timeline graph.

| Test | Foundry / ep2e / MeshNet | Verdict |
|---|---|---|
| The renderer takes **a document**, not "a character" | Foundry renders `getData` over a Document; ep2e renders `this.actor.proxy`; MeshNet's embed reads `payload.document` | **agrees** — all three take a document, which is exactly what a snapshot is |
| Is the renderer's *mechanism* one of theirs? | Foundry: client-side Handlebars; ep2e: client-side Lit; MeshNet: client-side SolidJS — none is server-authoritative (disagreement 4) | **disagrees** — the *contract* transfers, the mechanism is ours to choose |
| Must the client be trusted with everything? | Foundry ships the whole world; ep2e the whole actor; MeshNet only the payload Django already cleared | **MeshNet's shape fits** — and it is the only one that can be cleared |
| Is clearance owned before the render? | Foundry `pack.ownership`; MeshNet's `DesignScope` hides GM-only packs and any hidden dependency (`design-scope.ts:75-90`); ours is `protection_state` | **agrees** — apply it before emitting anything |
| Does it tolerate an old document? | none of them: MeshNet's `MappedCollection` throws on a missing key (`point-buy.ts:278`), which is the drift this session hit | **fails** — tolerance is ours to add, not inherited |

**Verdict: (A) stands**, with one addition the sources force. Because none of the three tolerates a
document from a different build, tolerance is a requirement on *our* renderer rather than something a
bundle supplies. The bundle's job shrinks to match: it swaps fragments and owns only the roller's
typed arithmetic and the timeline graph.

### Q14 — pools are on the sheet

Decided. There is no separate mutable "present" layer over the snapshot: the sheet carries its pools,
because they are part of the character. Short-term state belongs to the scenario while it runs --
Foundry's synthetic actor / `ActorDelta` is the precedent, where deltas live on the instance and are
never written into the base document. Loading an instance into a Simulspace is what play happens
*to*; the durable consequence is what a wrap commits back as an ordinary revision. **Where the
sources disagree:** Foundry's linked/unlinked split is a per-token choice we do not need yet — we
have one document and explicit forks.

### Q15 — an embed pins its snapshot

Decided: an embed renders the snapshot it names, plus a control to the character's **current** page;
a pinned embed must not silently become a statement about the present. **Evidence:** our own document
already carries `revision` / `revisedAt` / a frozen `createdAt` (`SheetRevision`), and MeshNet's
embed already accepts a whole document via `#meshnet-sheet-payload`. **Consequence, named:** MeshNet's
*standalone* contract (`&load=<pk>&external_id=<ext>`, "load the character") is the wrong shape for
this and cannot serve snapshots; handing the component one document can.

### Q16 — clearance is per snapshot

Decided: visibility travels with the snapshot, because forks differ in presence, history and
reputation; on fork or save it is **initialised from the main sheet's permissions**. **Evidence:**
Foundry scopes visibility per pack-role, MeshNet hides GM-only packs inside the scope closure, and
our `protection_state` is already per-object (`GeneratedCharacter`, `CharacterDossier`) — so
per-snapshot visibility widens a rule we have rather than inventing one.

### Q17 — the rules are the authority for what a number means

Decided: derived numbers are computed **from the rules**, out of the inputs the document stores, and
a stored value that disagrees is a thing to **show**, not to copy. **Evidence:** Foundry explicitly
does not trust stored derived values — `prepareDerivedData` recomputes from source on every update
(`system-development` Sec. "Preparing and Deriving Data") — and MeshNet's builder derives the same
way. **Tension with Q2, recorded rather than smoothed over:** Q2's *stated wins* applies to a number
the document **authoritatively states** and the player has already seen (a written check); Q17 says a
number that is **derived** is computed and a disagreement is displayed. So the renderer computes,
compares and shows the disagreement rather than silently picking a side.

### Q18 — relationships are edges, and the network is historical

Decided: the timeline holds **edges** (not only parent markers), they mark a set of relationships
**at that time**, and **forking can change them** — the test case being an enemy capturing a fork
and converting it, where the rewritten network has to be captured. **Evidence:** `DossierTimelineEvent`
is already a queryable row that may name several participants from one scenario, which is what
farcasting, a backup or a throughline needs. Foundry's token is a *presence* in a scene, not a
relationship, so it contributes only the "state lives on the instance" half.

### Q19 — what a "data source" is

The user's ask, and the survey's answer to it: a data source is **declared content with a scope,
visibility and dependencies** — not a hardcoded enum. **Evidence for the shape:** Foundry declares
packs in `system.json` with `path` / `type` / `ownership` and roles `world | system | module`; MeshNet
declares `DesignPack.dependencyIds` and resolves a *closure* (`GameScope.createSubScopeAndInject`
collects the declared ids, their transitive `dependencyIds` and the config's `requiredDesignPackIds`,
`game-scope.ts:80-118`), enumerates only the **visible** packs of that closure
(`design-scope.ts:287-305`), and applies cross-pack **substitutions**. **What we already have:** Django
holds the content as rows (`DesignPack`, `Ep2Entry`), so option **(a)** — a data source is a Django
record with real rows, and therefore queryable — is the half-built one, and it is what makes a keyed
skill resolvable to a name at read time with no upstream cooperation (Q9(b)). **Still open:** (b)
whether a data source is per character, per narrative, per site or ambient, and (c) what "adjacent
data sources" means for search — a declared ordering, or a tag/kind match. *Decides: user.*

**The register is `play-layer.md` Q19**, and it now carries the user's ask, the same three
sub-questions, and the one fact established here — that (a) is the half-built option. This section is
where the shape of (a) was read off Foundry's packs and MeshNet's `DesignPack`/`DesignScope`; it is not
a second place the question is asked.

### Not verified (the three narrow points)

Listed because the header promises them and the committed tail was lost with the rest:

1. **The vendored app-family bundle's provenance is unknown.** `assets/index-_2AospXH.js` is close in
   shape to `main`'s tip build but matches neither its hash nor its size, so the *commit* it came
   from is not established — only that it is an `apps/web`-family build newer than `main`. The
   `meshnet-embed/` bundles have no such gap: they are fingerprinted in
   `static/spacemarches/README_DROPIN.md`.
2. **The canonical rules page was read as its table of contents only.** The mechanics body text cited
   above came from the pt-BR mirror `luizbgomide/EclipsePhase2e-ptbr` (`src/03/02-types-of-tests.md`),
   not from `eclipsephase.github.io` directly.
3. **The opposed-test rule is prose-only.** No implementation of it exists in Foundry, ep2e or
   MeshNet — the rule is real, the code is absent (disagreement 6).
