# The hub page: one authoritative surface per character

Status: **built.** The hub and the pages it links to exist -- see the 2026-12-02 update at the end,
which supersedes this header. Of the two decisions that section still lists, the registry stays open
by design and provisioning is built. The last exception, the rail, landed 2026-12-03: the hub now
carries a rail of the character's own **sheet states** and its anchors in one ordered sequence, built
to the brief in `timeline-read-path.md` (which is where the reasoning lives; read it, not this line).

## What the user asked for

Stated directly, in their words, on 2026-12-01:

- **Archives points at the hub.** For any given set of data, the archive entry leads to a hub
  page, not to a read-only publication.
- **The hub is the new authoritative sheet**, holding *all* the data for that character.
- **Characters and dossiers become basically the same thing.** The hub is the page; a dossier
  is one of the records that hangs off it rather than a separate destination.
- **Instruments live inside each dossier** (chosen over a launchpad page): the character
  questionnaire, the census, and others are *incomplete pages you fill out from the hub*,
  not separate top-level sites.
- **The hub also carries the MeshNet-derived pieces** -- extracted stats, roller, and the
  rest of what was being built -- rather than those living in the standalone app.

## What exists today, honestly

| Surface | Route | What it is now | What the plan makes it |
| --- | --- | --- | --- |
| Archives | `/spacemarches/archives/` | Declassified lore **plus** public completed characters, each linking to a read-only publication | Lore stays; each character links to its **hub** |
| Hub (first pass) | `dossier/<slug>/`, `dossier/id/<pk>/` | Identity, governance, counts, instrument menu; dossier-keyed | **The master page**, character-keyed |
| Questionnaire | `dossier/<slug>/questionnaire/` | The old single dossier page, renamed | An instrument of the hub (unchanged page, entered from the hub) |
| Census | `/spacemarches/census/`, `census/<pk>/` | A separate top-level surface with its own list, stepper, review and exports | An instrument: started from a hub, linked by `EclipsePhaseCensus.dossier` |
| Sheet | `dossier/<slug>/sheet/<pk>/` | The embedded MeshNet builder, owner-editable | The hub's centre: rendered in place, not behind a link |
| Roster | `/spacemarches/characters/` | Saved point-buy characters, some with no dossier at all | A picker that leads into hubs |
| Publication | `character/<pk>/review/` | Read-only public review of a completed sheet | Unchanged, and the thing Archives shows to strangers |

The awkward fact underneath the table: **a character does not always have a dossier.**
`GeneratedCharacter.dossier` is nullable, and today five of nine dev records have none, so
"the hub for a character" has no key for them yet. `CharacterDossier.user` is nullable, so an
unclaimed character *can* have one -- nothing in the model blocks the unification, but a
provisioning rule has to be chosen rather than assumed.

## Proposed anatomy of the hub

One page, sections in reading order, all of it cleared server-side for the viewer:

1. **Identity strip** -- name, callsign, source (point-buy / life path / imported), status,
   and the durable state (the narrative condition, already built). Provenance is write-once
   and stays labelled as such.
2. **The sheet** -- the embedded MeshNet builder inline. Editable for the owner, the
   server-rendered copy for everyone else. This is the page's centre of gravity, not a
   sub-page.
3. **Instruments** -- a card per instrument, each showing its own completion state
   (*not started / in progress / complete*), with the action that moves it on ("Start the
   questionnaire", "Continue the census, chapter 4 of 10", "Read the debrief"). Data-driven,
   in the same spirit as the condition vocabulary: an instrument is a row, not a branch.
4. **Extracted stats** -- the MeshNet-derived readouts (derived stats, pools, the things the
   builder computes) rendered as text so they are readable without JavaScript.
5. **Tools** -- the roller and the tactical generator, once we agree what those are.
6. **Anchors and the rail** -- the timeline events, forks and throughlines. These have rows and a
   *published* rail (the review page's "Chronological Rail"). Built 2026-12-03: the hub's own rail
   carries the character's sheet **states** beside those anchors, so it reflects what was played as
   well as what was narrated. See `timeline-read-path.md` for the read model and the two-clock rule.
   `timeline-read-path.md` is the brief for that.
7. **Governance** -- protection, publication toggle, access log, reassignment. Owner and
   storyteller only, as now.

## Plumbing the plan implies

- **A character-keyed hub route**, so `character/<pk>/hub/` resolves for every character, and
  the existing dossier-keyed routes stay as canonical deep links.
- **A provisioning rule** for a character with no dossier: provision on first visit, provision
  on claim, or only by explicit action ("Start the dossier for this character"). This is a
  decision, listed below.
- **Instrument registry**: slug, label, owning route, completion resolver. The hub renders the
  cards from it, so adding an instrument is a row plus a resolver rather than another
  section in a template. The census and the questionnaire are the first two entries; the sheet
  is the fragment, not an instrument.
- **Archives and the roster link to hubs**, and the publication stays what strangers see.
- **No new write paths.** Instruments keep their existing endpoints; the hub links to them.

## Where A, B and C come from: the MeshNet packages

The assumption was that the MeshNet code had been broken into subcomponents for Django. More
precisely: **the components exist as packages in the mesh-net monorepo and are client-DB-free,
but only the point-buy builder is wired to Django.** The work is wiring, not rebuilding.

| Want | The package that already does it |
| --- | --- |
| (A) A character's stats rendered on the character page | `packages/solo-simulspace` -- `SoloSimulspaceCharacterView` (tabs: Sleeved Egos / Tasks / Inventory), `SoloSimulspaceSleevedEgoStatsTabContent`, pool details, recharges |
| (B) Rolling | The same package's success tests: `SoloSimulspaceSkillTestSubWindows`, `...AptitudeCheckSubWindows`, `...RepTestSubWindows`, plus `solo-simulspace-roll-initiative.ts` |
| (C) Scenarios and simulspaces | `packages/turn-tracker` -- initiative, turn state and resolution, participant pools and states -- and solo-simulspace's character/task views |

Each one enters Django the way the builder already does: another entry in `apps/embed`, reading
server-authorized JSON. The data they read is the *play* document (`SoloSimulspaceCharacter`, a
mapping in `@repo/reactivity`) -- which is exactly the simulspace-participant shape decided
earlier, so wiring (A) and (B) forces that record's shape to be settled first.

The twelve unwired Arecibo Station tactical generator drafts in `spacemarches/static/drafts/`
are set aside for now, per the user.

## Decisions

1. **TBR is a placeholder**, not an instrument: the registry has to stay open, because more
   instruments follow. Scenarios are named as the next one, in the shape of Ren'Py games -- a
   scripted situation with its own events and endings. The registry (slug, route, completion
   resolver) is the mechanism that lets them appear without touching the hub's template.
2. **Provisioning is decided and built**: a character gets its hub *when it comes into being*
   -- from a point-buy sheet, a life path, or an anonymous draft -- and the claim flow hands the
   hub to whoever the draft turns out to belong to. A record from before this rule gains one on
   claim. See `spacemarches/services/dossier_service.py::ensure_dossier_for_character` and
   `spacemarches/test_dossier_provision.py`.
## Update (2026-12-02): what landed, and what reading the templates would have missed

Status: **built** -- the hub exists, as do the pages it links to. Recorded here because this
document owns the hub's flow, and because two of the four defects found in this pass were invisible
from the templates:

1. **A link that looked right and went nowhere.** The hub's MeshNet door opened a bare builder.
   Reading `templates/spacemarches/dossier_hub.html` shows no URL at all: the hub builds its
   instrument URLs in **`dossier_hub_service._sheet_instrument`**, so a template-only reading of
   this page cannot tell you what it links to. Two of these links existed and neither carried the
   sheet identity; MeshNet reads `initial_external_id` from its boot payload, so both produced
   twins. Fixed with `?load=<sheet pk>&external_id=<ext>`.
2. **Create landed a step too early.** Making a character dropped the reader on the questionnaire
   rather than the hub whose first instrument *is* the questionnaire.
3. **The hub had no door to the play layer** and the play layer had no door to the hub. Both now
   exist: a "Where this character has been" panel, filtered to the scenes the viewer may actually
   open (the decision is in `play-layer.md`), and the situation page already reached the hub.
4. **The play layer was not in the navigation** for the people who run it.

Method note worth keeping: the earlier revision of this pass called the hub a dead end, which was
wrong -- and wrong because the URLs are constructed in a service. When a claim is about *what a page
links to*, grep the service that renders it, not only the template.
