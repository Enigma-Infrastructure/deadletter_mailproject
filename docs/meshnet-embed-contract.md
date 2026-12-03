# What the MeshNet bundle is handed

Status: **written down, and enforced by tests** (2026-12-03). This is the seam between the
Django pages and the components vendored under `spacemarches/static/spacemarches/meshnet-embed/`.
The declaration it describes is `spacemarches/fixtures/meshnet_document_contract.json`; the check
that a document satisfies it is `spacemarches/contract_support.py`; the tests are named at the end.

It exists because the seam was being discovered by archaeology. Two faults, each a single missing
key, each costing a session: the sheet builder threw on **every** stored document and the page
silently showed its server-rendered copy, and the stats mount rendered `NaN` for every number. Both
were found with a browser and a hand-edited fixture. Neither had a test that could have found it,
because nothing had written down what the component reads.

## The two mounts

Both are mounted by Django into its own page, and both are *optional*: `_sheet_embed_assets_available()`
and `_stats_embed_assets_available()` gate the `<script>`/`<link>` on the file actually existing, so a
deployment that never built the component is still a working deployment -- it just has no client-side
editing, and a reader sees the server-rendered sheet instead.

| | the sheet | the stats readout |
|---|---|---|
| element | `<div id="meshnet-sheet">` | `<div id="meshnet-stats">` |
| entry | `meshnet-embed.js` / `.css` | `meshnet-stats.js` / `.css` |
| payload | `<script id="meshnet-sheet-payload" type="application/json">` | `<script id="meshnet-stats-payload" ...>` |
| payload shape | `{document, editable}` | `{document, editable, fields, source_label}` |
| attributes read | `data-sheet-save-api`, `data-sheet-id`, `data-app-url` | `data-sheet-id`, `data-app-url` |
| CSRF | `<input id="meshnet-sheet-csrf">`, owner only | none -- no way to write |
| writes back | `POST` the document to `data-sheet-save-api` | nothing |
| on mount | sets `data-meshnet="ready"` | sets `data-meshnet="ready"` |
| on failure | sets `data-meshnet="failed"` and `console.error("[meshnet-embed] could not mount", error)` | the same |

`<div data-meshnet="pending">` is the initial state, and it is the state a mount is *left* in when
nothing ever runs -- which is why a failure sets `failed` explicitly rather than doing nothing: a
quietly `pending` mount looks exactly like one that is still starting. A page with no document to
hand over (a viewer who is not the sheet's owner) renders no payload and no mount at all, and says
in words whose numbers it is showing instead.

`data-sheet-api` is emitted on the sheet mount but **no current bundle reads it** -- the component
hydrates from the payload. It is kept as the URL a page script would use to re-fetch the authorized
document; if nothing grows that need, it is dead weight and can go.

## The document

The payload's `document` is the sheet, and it is the whole contract. `services/sheet_embed_service`
is the only place it is produced (`sheet_document` on the way out, `stored_document` on the way in).

**Envelope keys** -- `type`, `createdAt`, `packs`, `pointBuy`. `revision` and `revisedAt` are added
by a save. `packs` is stored as a map (what `extract_point_buy_summary` and the export path read)
and re-served as an array in `dependencyPacks`, because the current MeshNet model renamed it and
moved it into an array.

**`pointBuy` collections** -- `egoTraits`, `expertTraining`, `gear`, `morphs`, `motivations`,
`reputations`, `skills`, `sleights`, `subStrains`.

> **Absent is not empty.** The builder wraps each of these in a `MappedCollection` **at
> construction** (`packages/point-buy/src/mappings/point-buy.ts`), so a missing collection does not
> read as "none of them" -- it throws, the step list is never built, and the whole mount is lost. A
> record that legitimately holds no sub-strains still has to say so. `_point_buy_to_meshnet` fills
> any of these that a record does not name, with `{}`.

**Aptitudes** are keyed by **full name** -- `cognition`, `intuition`, `reflexes`, `savvy`,
`somatics`, `willpower`. The server stores the short keys (`cog`, `int`, ...) everywhere else, so
serving rekeys them and storing rekeys them back. A name the summary cannot read renders `NaN`.

## The two drifts, recorded

Both are read off `mesh-net` branch `rework` (`packages/point-buy/src/point-buy-model.ts`,
`.../mappings/point-buy.ts`). Both are a key, not a value, which is why the fix is a translation at
one boundary rather than a migration.

1. **`substrains` -> `subStrains`.** Records written by a pre-`rework` export spell it lowercase;
   the current schema is camelCase. The missing key left `MappedCollection` with an undefined node
   and the builder threw (`point-buy.ts`), so the page fell back to its server-rendered copy with no
   error a reader could see.
2. **short -> full aptitude keys.** The documents key aptitudes `cog` / `wil`; `AptitudeType` names
   them `cognition` / `willpower` and the summary reads those, so every aptitude and every derived
   stat printed as `NaN`.
3. **a collection the record never had.** The same class as (1), found while writing the check: a
   record with no `morphs` key at all crashed the builder rather than reading as an empty roster.

## The vendored bundles

Built from `mesh-net` `rework` @ `1bb7e936`, and fingerprinted (bytes and sha256) in
`fixtures/meshnet_document_contract.json`; the same table, with the build and copy commands, is in
`static/spacemarches/README_DROPIN.md`. `test_sheet_embed.py` asserts the shipped files match, so a
rebuild that forgets to update the record fails loudly instead of shipping quietly.

## What enforces this

| Test | What it holds |
|---|---|
| `test_sheet_document_schema.SheetDocumentContractTests` | the served document satisfies the declaration; aptitudes are in the read family; the fixture and the service name the same keys |
| `test_sheet_embed.SheetEmbedPageTests.test_the_document_handed_to_the_component_satisfies_the_declared_contract` | the page's own payload, read back, is hydratable |
| `test_sheet_embed.SheetEmbedBundleWiringTests` | the mount's attributes are emitted; the vendored files match their fingerprints |
| `test_hub_surface.HubStatsEmbedTests` | the stats mount's attributes and payload keys, and that its document is hydratable too |

Breaking any one of the three drifts on purpose turns these red with a message naming the key --
checked, not assumed. That is the property the seam lacked: the next drift is a failing test rather
than a blank sheet.
