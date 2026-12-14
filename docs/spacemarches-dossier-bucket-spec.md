# Spacemarches — SCP Dossier Bucket: architecture & build spec

**Written:** 2026-12-01 · **Branch:** `production-readiness` (the trunk) · **Status:** Phases 1–3 + the dossier hub (Phase 3b) landed; Phase 4's Django half landed (the bundle half is blocked on the `mesh-net` source); shared-login theming landed (Phase 6 first pass)

This is the working spec for turning a Spacemarches character into a Django-owned **dossier bucket**
whose subcomponents carry their own clearance locks, so the database itself becomes something players
can probe, hack and unlock. It also records the branch-merge decision that made a by-hand rebuild
necessary.

---

## 1. Why Django holds the secrets (non-negotiable)

If a hidden Async strain, a Firewall-only timeline entry or a bypass cipher lives in the JS bundle's
client state, `F12 → Network/Memory` reads it without any "hacking". Hiding a block with CSS hides it
only from the eye, never from the browser.

**Rule:** MeshNet (and every other client) receives only the JSON Django authorized for that viewer.
Locked blocks are reduced to a **redacted stub** — id, label, public puzzle prompt, requirement — before
serialization. No sealed body, no overlay payload, no answer hash, ever.

The single choke point is `spacemarches/services/clearance_service.py::bucket_payload()`; every bucket
consumer must go through it (or through `serialize_*`), and it is what the tests in
`spacemarches/test_dossier_bucket.py` pin down.

---

## 2. Component map (target architecture → concrete Django)

| Dossier subcomponent | Lives in | Lock mechanism |
| --- | --- | --- |
| BIO / dossier writeups | `DossierSection` (markdown, `kind`, `order`) | `clearance_kind` = none / rep / secret / rep_or_secret / st_only |
| Secret sub-sheets (hidden Async virus, concealed morph mods) | `CharacterSecretOverlay.payload` (JSON) on `GeneratedCharacter` | same clearance fields; payload is shallow-merged onto the sheet **only** when cleared |
| Rollable character sheet (dice, pools, point-buy UI) | MeshNet, embedded as a component inside the dossier page | receives only the server-cleared payload + cleared overlays |
| Timeline / narrative throughlines | `DossierTimelineEvent` (`kind`: event / fork / mission_log / debrief / throughline, `parent` for forks) | per-entry clearance, plus `cipher_hint` pointing at where a cipher is hidden |
| Reputation that gates all of it | `ReputationGrant` (append-only ledger) + the viewer's own claimed sheet reputations | `reputation_score(viewer, network)`; never a stored running total |

Clearance paths, first match wins: **owner → Storyteller (`st_only`) → reputation → cipher → public**.
Every ST-only read and every accepted cipher is written to the existing `ProtectionAccessLog` security
log (`target_kind` now also accepts `dossier_section`, `secret_overlay`, `timeline_event`).

### Reputation semantics

`reputation_score(viewer, network)` = **sum of grants** (negative points are corrections) **+ the highest
score across the viewer's own claimed sheets** for that network. Owning three Firewall-20 sheets is
Firewall-20, not 60 — a sheet is a standing, not a stack of votes.

---

## 3. What Phase 1 shipped (this commit)

- `spacemarches/models.py` — `ClearanceGated` (abstract), `DossierSection`, `CharacterSecretOverlay`,
  `DossierTimelineEvent`, `ReputationGrant`; `ProtectionAccessLog.TARGET_CHOICES` extended.
- `spacemarches/migrations/0014_scp_dossier_bucket.py`.
- `spacemarches/services/clearance_service.py` — `clearance_state`, `reputation_score`, `set_clearance`,
  `clear_clearance`, `submit_cipher`, `log_st_access`, `serialize_section` / `serialize_timeline_event` /
  `serialize_overlay`, `merge_overlay_payload`, `bucket_payload`, `character_overlays_payload`.
- `spacemarches/views.py` + `urls.py` — `GET|POST /spacemarches/api/dossier/<pk>/bucket/`
  (read the filtered bucket; `POST action=cipher` tries a bypass cipher) and
  `GET /spacemarches/api/characters/<pk>/secret-overlays/` (the projection to hand to MeshNet;
  audience = owner, Storyteller, or a published sheet — same as the publication page).
- `spacemarches/admin.py` — all four models registered, filterable by clearance and reputation network.
- `spacemarches/test_dossier_bucket.py` — 21 tests covering rep/cipher/rep_or_secret/st_only gates,
  owner preview, unpublished blocks, overlay payload merging, redacted stubs, cross-dossier isolation,
  unclaimed-dossier refusal and cipher rotation.

Ciphers reuse the existing `protection_service` primitives (Django password hashing, session unlock,
access log), so there is one hashing and unlock implementation, not two.

---

## 3b. Phase 2 — owner authoring console (landed)

`spacemarches/bucket_views.py` + `templates/spacemarches/dossier_bucket.html`, linked from the dossier
page ("Bucket console"). Owner-only (`CharacterDossier.user`, 404 for anyone else):

| Route | Purpose |
| --- | --- |
| `GET /spacemarches/dossier/id/<pk>/bucket/` | The console: sections, timeline, overlays, your live reputation, the security log |
| `GET …?preview=public` | **Stranger preview** — the console panels are replaced by exactly the payload an anonymous visitor receives (no session unlocks, no owner bypass) |
| `POST …/bucket/section/`, `…/section/<pk>/`, `…/section/<pk>/delete/` | Create / edit / delete a clearance-tiered block |
| `POST …/bucket/timeline/`, `…/timeline/<pk>/`, `…/timeline/<pk>/delete/` | The narrative rail, including forks (`parent`) |
| `POST …/bucket/overlay/`, `…/overlay/<pk>/`, `…/overlay/<pk>/delete/` | Hidden sub-sheets, payload as validated JSON |

Lock fields are shared (`_bucket_lock_fields.html`): gate kind, reputation network + threshold, public
puzzle prompt, bypass cipher (blank keeps the existing hash), and the SCP redaction stamp. Junk input is
clamped, never trusted — an unknown gate becomes `none` and an unparsable threshold becomes `0`.

## 3c. Phase 3 — publication rendering (landed)

The dossier publication renders the bucket (`_bucket_publication.html`): clearance-tiered BIO files, the
chronological timeline rail with fork markers, and sealed sub-sheets — each locked item as a redaction
stamp plus its public prompt/hint and a **cipher terminal** that posts `action=unlock_block`
(sections/timeline) or `action=unlock_overlay` to the same page. Unlock, reputation release and
Storyteller clearance are labelled on the revealed block, and ST reads are logged. The character
publication page carries the sealed sub-sheet panel for that sheet.

## 3d. The dossier hub: the holding cell (landed)

The old single dossier page (identity + questionnaire + census buttons + governance) has been split
so one character owns **one authoritative record** and every exploration of it lives on a nested page:

| Route | Page | Name |
| --- | --- | --- |
| `dossier/<slug>/` · `dossier/id/<pk>/` | **Hub**: identity, governance, instrument menu | `dossier_hub` / `dossier_hub_by_id` |
| `dossier/<slug>/questionnaire/` · `dossier/id/<pk>/questionnaire/` | Profile questionnaire (old page, unchanged) | `dossier_detail` / `dossier_detail_by_id` |
| `dossier/<slug>/census/<census_pk>/` · `dossier/id/<pk>/census/<census_pk>/` | A census nested under its character | `dossier_census` / `dossier_census_by_id` |
| `dossier/<slug>/sheet/<sheet_pk>/` · `dossier/id/<pk>/sheet/<sheet_pk>/` | Embedded sheet (Phase 4) | `dossier_sheet_embed` / `..._id` |

The names `dossier_detail`/`dossier_detail_by_id` were kept pointing at the questionnaire, so every
existing link and test that means "read this dossier's answers" still resolves correctly and did not
have to be rewritten.

`services/dossier_hub_service.py` is the registry: each instrument declares its category
(**Questionnaires** / **Scenario paths** / **Records**), its state line for *this* viewer, a primary
action and sub-entries. Today's entries are Profile Questionnaire, Eclipse Phase Census, Narrative Rail
(mission logs · debriefs · throughlines · branches), Clearance-Tiered Files, and Point-Buy Sheets —
adding a scenario-path instrument is one builder plus one card, not a new navigation story.

Shared console state lives in `_dossier_console_context()` (protection, per-sheet visibility with ST
reads logged, security log, admin reassignment, route form) and in four partials
(`_dossier_identity_strip`, `_dossier_protection_panel`, `_dossier_reassign_panel`,
`_dossier_access_log`), so the hub and the questionnaire page cannot drift apart. Route form follows
the same rule as everything else: owners stay on slug URLs, admin overrides and nested pages use pk,
resolved once by `_dossier_urls()`.

## 3e. Phase 4 — the embedded sheet, Django half (landed)

MeshNet is being narrowed from "the whole app" to one component inside a dossier, and the data half of
that is done:

- `services/sheet_embed_service.py::sheet_embed_payload(character, request, viewer)` is the single
  authorization point for both the JSON endpoint and the rendered mount. It mirrors the publication
  rules (unclaimed → 404; non-public / draft → 404 unless owner **or** the sheet is `st_only` and the
  viewer is a Storyteller) and returns
  `{sheet, overlays, cleared_overlays, locked_overlays, merged, clearance, sources}`.

  **`st_only` reaches a Storyteller without being published** (decided 2026-12-02). Choosing `st_only`
  is the owner's consent to Storyteller eyes; `public_view` asks a different question of a different
  audience, and holding a Storyteller out until a sheet is published would mean the record they need
  in order to make something happen is the record they cannot open. The exception consults the
  protection field, never the viewer's standing: a Storyteller gains no reach over a private sheet
  (`protection=none`, unpublished → 404) or a sealed one. Read, not rewrite — `raw_data` and the
  editable state still travel to the owner alone.
- `GET /spacemarches/api/characters/<pk>/sheet/` (`api_character_sheet`) — the only payload an embedded
  sheet may read. `raw_data` travels **only to the sheet's owner**; everyone else gets the public
  `summary`. Sealed overlays arrive as stubs: no label, no payload, no answer hash — the label of a
  hidden sub-sheet *is* the secret. An ST read is written to the security log with note
  "Embedded sheet read".
- The rendered mount (`templates/spacemarches/dossier_sheet_embed.html`) is a server-side copy of the
  same payload, standing in until the bundle supports embed mode.

**Bundle contract (needs the `mesh-net` source, which is not in this repo and not on this machine):**

```html
<div id="meshnet-sheet" data-sheet-api="/spacemarches/api/characters/<pk>/sheet/"
     data-sheet-id="<pk>" data-sheet-mode="edit|read"></div>
<script type="application/json" id="meshnet-sheet-payload">{…}</script>
```

The bundle must, in embed mode: mount to `#meshnet-sheet`, hydrate from
`#meshnet-sheet-payload` (falling back to `data-sheet-api`), and render **only** the sheet — no
HashRouter navigation, no roster/hero, no save-slot chrome, no writes back to `raw_data` outside
`data-sheet-mode="edit"`. Anything else the component needs must come from this payload, because the
payload is all Django will ever give it. The compiled bundle in
`spacemarches/static/spacemarches/assets/` stays a drop-in build artifact until that build exists.

## 4. Next phases

**Phase 4 — remaining bundle half: landed.** The unminified `mesh-net` source was
obtained (second working tree, branch `rework`), and the editing became a third monorepo app
(`apps/embed`) built with the same toolchain as the others: it mounts `#meshnet-sheet`,
hydrates from the payload Django serves, renders the app's own `PointBuyCharacterBuilderView`
(not a lookalike), reads through `DataNode.createReadonly` so read-only falls out of
`isEditable`, posts the document back with `X-CSRFToken`, replaces the finish dialog with a
save-to-dossier dialog, and leaves design links through `data-app-url` instead of routing.
No router, no service worker, no roster, no save slots, no client database. It emits exactly
two files (`inlineDynamicImports`, `assetsDir: ""`), vendored to
`static/spacemarches/meshnet-embed/`; the page loads them conditionally and renders without
them (the server-rendered cleared sheet is the no-JS path). Build command recorded in
`docs/meshnet-source-survey.md`. What is *not* done: verifying it renders in a browser, and
deciding `MESHNET_APP_URL` (unset today, so design links resolve relative).

**Phase 4b — the sheet as a timeline anchor: landed.** Markers a history can be sorted by
(`revision`, `revisedAt`, frozen `createdAt`), a server-side change report between the record
as it was and as it was saved, every accepted save retained as a `SheetRevision`, and one
durable character state (`NarrativeCondition` + `condition_service.set_condition`) that a
scenario wrap and a downtime resolution both move through. `docs/sheet-lifecycle-model.md` is
the authority for this track: it holds the three-stage model, the reference pass on
`Bubz43/ep2e`, the decisions taken, and what a scenario/simulspace has to be.

**Phase 5 — the "play the database" layer.** Cross-dossier cipher trails (a cipher hidden in one
character's public BIO opens a redacted event in another), reputation-earning hooks (mission logs,
debriefs), fork/throughline browsing, and a Firewall-threshold view that reveals a whole tier at once.

**Phase 6 — shared "Enigma Infrastructure" auth pages (first pass landed).** One login serves every
surface, but the pages used to wear Deadletter's chrome regardless of where the visitor came from. New:
`accounts/theme.py` is the registry of surfaces, each mapping to a set of `--ei-*` CSS custom properties,
plus `SurfaceMemoryMiddleware` (remembers the product from the path) and the `auth_theme` context
processor. `templates/account/_auth_shell.html` renders the shared door; `account/login.html`,
`account/signup.html`, `account/logout.html` and `socialaccount/login.html` extend it (the
`registration/login.html` and `registration/register.html` that also extended it were retired and
deleted on 2026-12-10 — `docs/auth-surface.md`).

Resolution order: `?src=`/`?surface=` → session memory → referer → `?next=` → default (`deadletter`).
Unknown values fall back to the default; nothing unvalidated reaches a template.

Why this is the right seam for the palette: Spacemarches' `--ei-*` tokens point at the live `--sm-*`
Material tokens and the shell includes `spacemarches-theme.css` plus the pre-paint cache reader, so the
login page inherits whatever palette preset the visitor already had inside MeshNet. Deadletter Mail has
no Material palette yet (its tokens are literal, matching `static/css/base.css`) — when that app is wired
to the MeshNet palette implementation, **only `accounts/theme.py` changes**; the templates already do the
right thing. Forums become a third registry entry when SSO lands.

Still open for Phase 6: give the shell a surface-coloured logo/banner per product, expose the palette
picker on the auth page itself, and decide whether the auth shell should show the source product's nav
stub (deliberately excluded so far — the shared door keeps its own minimal chrome).

---

## 5. Branch decision (2026-12-01)

`origin/main` (`bfb2baa` "AI STUDIO MERGE") was a **stale-base snapshot**: 1 commit off the common base
`3cd4abc` versus `production-readiness`'s 98; its `spacemarches` stopped at migration 0005; its MeshNet
bundle had no Django adapter wiring; and it contained **none** of the `DossierSection` /
`CharacterSecretOverlay` / `DossierTimelineEvent` work its own message claimed (the referenced commit
`46b17fa` was never pushed here — the push failed with HTTP 401 on an expired PAT).

Merging it as-is would have deleted 115 trunk files including migrations 0006–0013. Decision: **do not
merge content from `main`.** Its only unique assets — a React/Vite scaffold (`package.json`, `bun.lock`)
— were quarantined under `archive/ai-studio-webapp/` with a provenance README; the licence-heavy PDFs and
the duplicate handoff `.md` were deliberately left out. The SCP bucket was then rebuilt by hand in
Django, which is what this document specifies.

---

## 6. Validation

```powershell
conda activate DeadletterMail
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate --plan          # expect 0014_scp_dossier_bucket
python manage.py migrate
python manage.py test spacemarches.test_dossier_bucket   # Phase 1
python manage.py test spacemarches.test_bucket_console    # Phases 2-3
python manage.py test spacemarches.test_dossier_hub       # the holding cell
python manage.py test spacemarches.test_sheet_embed       # Phase 4, Django half
python manage.py test spacemarches accounts
```

Verified 2026-12-01 on `production-readiness`: `check` clean, `makemigrations --check` clean,
`test spacemarches accounts` **353 tests OK** (307 prior + 24 hub + 22 sheet-embed); of those 290 are
`spacemarches` and 63 `accounts`. Earlier in the same build: 218 OK after Phase 1.


---

## 7. The dossier as a tracked entity (2026-12-14) - brief

Written from the user's model, in their own words: *"A {Dossier} over time. A dossier can be a
location, a threat, a character, a polity, a *thing*. Scenario's are a *place, time, event,
occurence, etc* where many things/incidents/motivations/crisis are in play, and have an impact."*
A dossier is the tracked entity and a character is one kind of it; a scenario is where several of
them are in play and where what happens to them is committed.

This is the foundation the scenario work depends on, which is why it comes before it: it decides
what a scenario's participant *is*, and therefore what the play layer's cast, anchors and impacts
reference.

### 7.1 What exists (verified 2026-12-14, against the code)

* **The "over time" half is already keyed to a dossier, not to a character.**
  `DossierTimelineEvent` (`models.py:1287`) extends `ClearanceGated` and hangs off `dossier`
  (`:1317`), so anchors, forks, throughlines, notes, mission logs, debriefs and census chapters all
  already land on a dossier. `DossierSection` (`:1206`) is the same shape (`dossier` FK, `:1225`),
  and `ProtectionAccessLog`'s `target_kind` (`:742`) already names `character`, `dossier` and
  `dossier_section`. **A location's history therefore has somewhere to go today, with no model
  change** - which is what makes BD1 cheap.
* **The clearance ladder is kind-agnostic and already carries the reputation hook.**
  `ClearanceGated` (`:1158-1171`) offers `none / rep / secret / rep_or_secret / st_only` with
  `required_rep_network`, `required_rep_value`, `secret_puzzle_prompt` and `secret_answer_hash`
  beside it (`:1172-1185`). Nothing consumes the rep fields, because nothing earns rep - but **the
  hook the user asked to leave is already built and already read by the ladder** (`:1202`).
* **The hub's instrument menu is already a generic contract.** `dossier_hub.html:154-207` renders
  any instrument given `kind`, `label`, `summary`, `state`, `tone`, `primary_url`, `actions`,
  `chips`, `entries` and `empty_note`. A mesh app or a minigame is one more instrument; the shape
  does not change.
* **Minigames are already scoped rather than invented here.** Section 4's **Phase 5 - the "play the
  database" layer** already names *"cross-dossier cipher trails (a cipher hidden in one character's
  public BIO opens a redacted event in another), reputation-earning hooks (mission logs, debriefs),
  and a Firewall-threshold view that reveals a whole tier at once."* That is the capability meant,
  and it is a phase, not a gap.
* **The dossier-level cipher is built.** `protection`, `secret_puzzle_prompt` and
  `secret_answer_hash` sit on `CharacterDossier` itself (`:471-481`).

### 7.2 Decisions (2026-12-14)

* **BD1 - one table plus a `kind`. DECIDED (the user).** `CharacterDossier` gains a `kind`, and a
  character becomes one value of it rather than the table's whole subject. The alternative - a base
  `Dossier` with per-kind one-to-one extensions - was rejected on cost: the expensive layer is
  *already* dossier-keyed (7.1), so a split would re-key `ClearanceGated`, `DossierTimelineEvent`,
  `DossierSection`, the bucket console and 21 dossier tests to buy what a field does today. Moving to
  a split later stays possible, because the anchors already point at the dossier.
* **BD2 - capabilities belong to the dossier, not to its kind. DECIDED (the user).** Secret ciphers,
  reputation locks, minigames and mesh apps are available to **every** kind: *"all dossier should
  have the ability for secret ciphers, reputation locks, minigames, meshapps, etc"*. So no capability
  is gated on `kind`, and the ladder and the instrument menu apply unchanged to a location or a
  polity. This is deliberately narrower than a per-kind capability table, and 7.6 pins it.
* **BD3 - the reputation-gated capability ships as a hook only. DECIDED (the user).** The pass
  writes no reputation. `CLEARANCE_REP` and its two fields already exist and are already read, so
  what is left out is *earning* - which belongs to `meshapp-roadmap.md` section 3 S5.
  (`reputation-backlog.md` is the **letters** app's rep and is explicitly not this.)
* **BD4 - a scenario's participant is a dossier, not a character.** Implied by the model above:
  *"many things/incidents/motivations/crisis are in play"* cannot be expressed while
  `SituationParticipant.character` (`:1543`) is the only reference. Recorded here because it is the
  first consumer of BD1, and because it decides what the play layer's cast means.
* **BD5 - a system user is an ego, and the dossier is the sleeve it is in. DECIDED (the user);
  NOT CODED.** In the user's words: *"{System users} should have to 'sleeve' an ego. (Default
  sleeved into their first character.)"* So the user-to-dossier relation is not ownership: it is a
  *sleeve*, and the default is that a user's first character is the body they begin in. Recorded now
  because the vocabulary must not foreclose what follows: *"We'll leave this uncoded now, note for
  Easter Egg later. Where we 'reveal' they were sleeved the whole time - and suddenly they get the
  ability to 'resleeve egos' into other characters they have impacted in the universe."* Two things
  to keep open, and neither needs code today: **resleeving is a move between dossiers rather than a
  new account**, and **eligibility is a relationship** - "characters they have impacted" - which the
  scenario layer already records, because a wrap commits an impact to a dossier. The reveal adds a
  surface, not a fact.
* **BD6 - reputation belongs to the dossier, not to the user. DECIDED (the user); NOT CODED.**
  *"characters should be able to hold their own reputation/etc"*, and the reason is the EP model
  BD5 states: reputation is an ego attribute, and the sleeve carries the character. The user gave
  the case directly - *"a storyteller using this to track a bunch of world characters, all assigned
  to polity"* - and a Storyteller owns many dossiers, so each needs its own standing rather than one
  standing shared by whoever made them. This **reverses the intent** that 7.4 records about
  `ReputationGrant` being user-scoped. Nothing is built (BD3): the pass writes no rep, so what
  changes now is the recorded intent and where the hook already sits
  (`ClearanceGated.required_rep_network` / `required_rep_value`, `models.py:1172-1180`).
* **BD7 - the sheet belongs to the dossier, and the character is the actor wearing it. DECIDED (the
  user) 2026-12-14; CODED (`spacemarches/migrations/0044_the_dossier_owns_the_sheet.py`,
  `mesh-app.md` section 58).** D72's sheet - compendium references plus custom fields - is owned by
  the dossier, so a dossier of any kind can have one, a dossier may hold several (one per actor: the
  snapshot model), and the actor is optional, because a location's or a polity's sheet has none. This
  is the first decision here that is *coded* rather than recorded, and it is what makes BD2's
  capability claim true of a **sheet** and not only of the clearance ladder and the instrument menu.

### 7.3 What is missing precisely

1. **The `kind` field, and what happens to the names.** `character_name` (`:461`) is the label field
   and `CharacterDossier` is the model name. A rename is a migration plus every reference; adding
   `kind` beside the current names is a smaller change that leaves a lie in the names. **Not decided
   here** - settle it when the migration is written, and record which was chosen.
2. **A slug is not globally unique, and the code documents an invariant it does not hold.**
   `Meta.unique_together` is `(("user", "slug"))`, so **any** two dossiers may share a slug - not
   only two unowned ones, which is what this item first said. *Corrected 2026-12-14: the constraint
   is per-user, so a player and a Storyteller collide as readily as two unowned records do.* The
   page resolves by slug alone in both places - `_get_accessible_dossier` (`views.py:1131-1140`)
   falls back to `filter(slug=slug).order_by("-updated_at")`, and `dossier_review`
   (`views.py:2142-2148`) does the same - so **a slug is a public address that a second dossier can
   shadow**. And `unique_dossier_slug`'s docstring states the scope the code does not honour:
   *"Scoped to the user because that is the scope the page resolves in"*
   (`services/dossier_service.py:405-417`).

   **The defect is pinned by a passing test**, which is what makes this a fix rather than a line
   nobody wrote: `test_dossier_provision.py:85-88` creates a second user's dossier at the owner's
   slug and asserts the owner's slug is unchanged. So the fix changes an assertion, visibly.

   Four uniquifiers assume the per-user scope and all move to the global one:
   `CharacterDossier.save` (`models.py:505-521`), the create path (`views.py:1161-1167`),
   `unique_dossier_slug`, and the claim/attach path (`dossier_service.py:370-385`). **The fix:**
   `slug` globally unique, the four uniquifiers global, and a data migration that uniquifies any
   existing collision (lowest pk keeps its slug) and **reports what it renamed**, because a slug is
   a URL. The two most-recent-wins fallbacks stay - they are harmless once one row matches, and
   they are the reason the defect was survivable in the first place, which is worth knowing if the
   constraint is ever relaxed.
3. **The cast's reference** (BD4) - the model change in `SituationParticipant`.
4. **What instruments a non-character kind offers.** The menu's shape is settled; its contents for a
   location are not.
5. **`is_claimed` / `owner_display` / `invited_by`** (`:451-459`, `:494-503`) are claim machinery.
   They must either become meaningful only for characters or acquire a meaning for the rest.

### 7.4 What the data does not support

* **A location has no sheet, and two cipher mechanisms exist where only one generalizes.**
  `CharacterSecretOverlay` (`:1249`) is *"a hidden sub-sheet merged onto the base character sheet"*
  and carries both a `character` and a `dossier` FK, so it reaches only the sheet-bearing kinds. The
  dossier-level cipher (`protection` + `secret_puzzle_*`) reaches all of them. Do not read the
  overlay's existence as "ciphers are a character feature".
* **`ReputationGrant` is *user*-scoped** (`:1402`), not dossier-scoped: clearance sums a user's
  grants. So "a dossier with its own reputation" is not expressible, and a rep lock gates on the
  *reader's* standing rather than on the dossier's. *Recorded as a fact and no
  longer as the intent: **BD6 decides the opposite** - a dossier holds its own reputation - and what
  this bullet still says correctly is that the rows as they stand cannot express it.
* **A location has no content source.** The corpus (`Ep2Entry.CATEGORY_CHOICES`, 18 values) holds
  designs - gear, morphs, characters, sleights - and nothing that answers "what is this place".

### 7.5 Non-goals for this pass

No reputation earning (BD3); no sheet's living record; no Phase 5 work (minigames, cross-dossier
trails, the Firewall view); no change to the clearance ladder's arithmetic; and no per-kind
capability table, which BD2 forbids.

### 7.6 What will pin it

* **A location and a character pass the same four clearance gates.** The pin that makes BD2 a
  decision rather than a habit.
* **Two unowned dossiers cannot share a slug** (7.3 item 2), asserted directly, because the routing
  path queries by slug alone.
* A scenario's cast accepts a dossier of a non-character kind, and an anchor lands on it.
* A dossier of any `kind` is read through the instrument menu unchanged.
