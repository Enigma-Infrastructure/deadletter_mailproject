# MeshNet source survey — where the embedded sheet should be built

Phase 4's Django half is live and verified (see `docs/spacemarches-dossier-bucket-spec.md` §3e): the
dossier sheet page mounts

```html
<div id="meshnet-sheet" data-sheet-api="/spacemarches/api/characters/<pk>/sheet/"
     data-sheet-id="<pk>" data-sheet-mode="edit|read"></div>
<script type="application/json" id="meshnet-sheet-payload">{…}</script>
```

and the bundle is expected to mount to `#meshnet-sheet`, hydrate from `#meshnet-sheet-payload`
(falling back to `data-sheet-api`) and render **only** the sheet — no roster, no routing, no save
slots. This document records which source that bundle should come from.

## The three candidate repositories

| Repo | What it is | Branches | Newest commit |
|---|---|---|---|
| `TheGam1ngWizard/mesh-net` | The current monorepo (pnpm + Turborepo). `apps/web` on `main`, renamed to `apps/pwa` on the rework branches, plus `apps/fvtt-system` and shared `packages/*`. **This is the source for the web sheet.** | `main`, `rework`, `rework-2`, `solo-simulspace-turn-tracker`, `foundry-turn-tracker` | `rework-2` 2026-04-21, `rework` 2026-03-04, `main` 2025-08-26 |
| `TheGam1ngWizard/ep2e-virtual` | Older, deprecated dev. Single branch (`main`). | 1 | — |
| `Bubz43/ep2e` | **Upstream community Foundry VTT system** ("Unofficial Eclipse Phase 2e System for Foundry VTT", v1.3.3, Snowpack + SCSS + Handlebars). README: "largely stable… in maintenance mode (critical bugs/foundry compat only) until the rewrite is complete." The rewrite is mesh-net's `apps/fvtt-system`. | 53 (feature branches: `accessibility`, `combat-tracker-*`, `clothing-fixes`, …) | — |

So the lineage runs Bubz (Foundry system, legacy toolchain) → ep2e-virtual (deprecated) →
mesh-net (monorepo, contains both the web sheet and the Foundry rewrite). Only `mesh-net` matters
for the embed.

## Buildability, verified on this machine

Toolchain present: Node v24.21.0, **pnpm 10.15.0** (exactly the repo's
`packageManager: pnpm@10.15.0`), bun 1.4.2, corepack 0.36.0.

- `main`: `pnpm install --frozen-lockfile` → 26s; `pnpm --filter web build` → **48s, success**.
- `rework`: `pnpm install` → 30s; `pnpm --filter pwa build` → success (7 assets).

`main`'s build emits the **same chunk names** the Django repo already ships under
`spacemarches/static/spacemarches/assets/` — `DesignSheet-*`, `point-buy-*`, `solo-simulspace-*`,
`turn-tracker-*`, `ReputationsEditor-*`, `ParticipantStatsSummaryList-*`, `DesignPackSheet-*`,
`TiptapRichTextField-*`, `en-GB`, `en-US`, `pt-BR`, plus `index-*`.

Hashes and sizes do **not** match, so the vendored assets came from an `apps/web`-family build at a
different commit:

| chunk | vendored in repo | built from `main` today |
|---|---|---|
| `index` | `_2AospXH` 1,544,045 B | `kV5oNT65` 1,189,107 B |
| `DesignSheet` | `CAGZoZlT` 79,379 B | `DFBHhuTV` 74,497 B |
| `point-buy` | `CYdX2gsA` 131,836 B | `DeJ6Ygm-` 112,795 B |
| `en-US` | `BOWUFklW` 311,749 B | `DMVt_KUB` 311,873 B |

Useful consequence: `main`'s tip build is very close to the **published Netlify build** (that build's
`en-US-DMVt_KUB.js` has the same hash as a fresh `main` build), which means Netlify was built from
`main` and the vendored Django assets were built from something newer than `main` but still
`apps/web`-shaped. Worth knowing before anyone rebuilds: a fresh rebuild will change the bundle.

## Where the embed seam actually is

The chicken-and-egg that stalled the earlier attempt: the sheet is **not a component that takes
props**. It is a builder over a reactive model backed by the app's own client database (Dexie).

- On `main`: the route `apps/web/src/routes/character-creation/point-buy.tsx` renders
  `PointBuyCharacterBuilder` from `@repo/point-buy/character-builder`, reading its record from
  IndexedDB via `useMeshNetWeb().db.pointBuy.use(...)`. To embed it you would have to stand up the
  app's DB layer and seed it — hence the stall.
- On `rework`: the same feature was refactored into a clean split, and `@repo/point-buy` now exports

  ```jsonc
  "./model":    "./src/point-buy-model.ts",
  "./instance": "./src/mappings/point-buy.ts",            // the PointBuy class, PointBuy.create(...)
  "./view":     "./src/view/PointBuyCharacterBuilderView.tsx",   // pure view over a PointBuy accessor
  "./save/*":   "./src/view/save/*"
  ```

  and `apps/pwa/src/routes/characters/point-buy-page.tsx` wires them together with the DB, while the
  view itself only needs a `PointBuy` accessor (`createPointBuyContext` / `PointBuyProvider`).

That split is exactly what the embed contract needs: a new Vite entry point that

1. finds `#meshnet-sheet`, reads `#meshnet-sheet-payload` (or fetches `data-sheet-api`),
2. builds the design-pack scope from the payload's pack ids — the payload Django already clears for
   this viewer,
3. constructs `PointBuy.create(payload)` and renders `<PointBuyCharacterBuilderView>` into the mount
   with no router, roster or persistence,

and the sheet becomes the same component the standalone app uses, reading only server-authorized
JSON. Building this on `main` instead means fighting the Dexie coupling, and `rework-2` (121 files,
no routes yet) is not buildable as an app today.

## Decisions this survey leaves open

1. **Base branch** — `rework` (the view/instance split makes the embed clean) or `main` (the tree the
   currently vendored assets came from, but DB-coupled).
2. **Scope** — read-only first (render the server-cleared payload; `data-sheet-mode="read"` is
   already what Django sends for sheets you do not own), or read+write, which also needs a Django
   POST endpoint for sheet saves plus a CSRF and clearance story on the write path. Django currently
   exposes `GET /spacemarches/api/characters/<pk>/sheet/` only.
3. **Vendoring** — the built embed bundle needs a home in the Django repo (e.g.
   `spacemarches/static/spacemarches/meshnet-embed/`) plus script/CSS tags in
   `dossier_sheet_embed.html`, and a recorded build command in this doc so it can be reproduced.

Nothing in this survey touches the dossier timeline or the narrative rail; those are being sketched
separately and are deliberately left alone.

## Scratch checkout

The survey was done in a scratch clone at `/tmp/meshnet-src` (outside this repo, `main` then
`rework` checked out, `node_modules` installed). It is disposable; move it under
`Documents/Code Bases/` if it should become the working tree for the embed.

## The sheet embed we build and ship

Branch `rework`. The component is a third app in the monorepo, `apps/embed`, beside the
pwa, built by the same toolchain (same UnoCSS config, same lingui macro plugin, same
Solid plugin) because the point of it is to render the app's own components rather than
lookalikes. It has no router, no service worker, no roster and no client database: the
sheet's view layer never reaches for one, and in a dossier both ends of a sheet are the
server.

    cd "C:/Users/Prism/Documents/Code Bases/mesh-net"
    pnpm install                 # picks up apps/embed automatically
    pnpm --filter embed build    # -> apps/embed/dist/

> **Not checked out locally (2026-12-13).** The `mesh-net` workspace above is the old
> machine's path and is not present on the current dev box, so this build cannot be run
> there as written. The vendored bundles under
> `spacemarches/static/spacemarches/meshnet-embed/` are the only local copy.

The build is configured to emit exactly two files -- `meshnet-embed.js` and `style.css`
-- with `inlineDynamicImports`, no code splitting and `assetsDir: ""`, so Django serves
them as plain static files with nothing to resolve at runtime and no chunk graph or
manifest to keep in sync. Measured 2026-12-01: 2915093 bytes of JS (917 kB gzipped) and
300922 bytes of CSS (49 kB gzipped), built in 22s. The size is the whole design catalog
and the catalogs for every locale, inlined because there is nowhere to lazily fetch a
chunk from inside someone else's page.

Vendoring, from the Django repo:

    cp mesh-net/apps/embed/dist/meshnet-embed.js \
       spacemarches/static/spacemarches/meshnet-embed/
    cp mesh-net/apps/embed/dist/style.css spacemarches/static/spacemarches/meshnet-embed/

The page only emits the `<script>`/`<link>` when the entry actually exists
(`_sheet_embed_assets_available()`), so a deployment without the bundle still serves the
cleared server-rendered sheet. `apps/embed/index.html` is a dev harness: `pnpm --filter
embed dev` renders it against `apps/embed/dev-fixture.json`, a real exported document
dumped from the Django database (gitignored, because it is a real character).

### Where the two halves meet

| the component | the Django page |
|---|---|
| `#meshnet-sheet` mount, `data-sheet-api`, `data-sheet-save-api`, `data-sheet-id`, `data-sheet-mode`, `data-app-url` | the mount element, and `MESHNET_APP_URL` for design links |
| `#meshnet-sheet-payload` JSON | `json_script` of the same payload the endpoint returns |
| `#meshnet-sheet-csrf` | rendered for an owner; the same token sets the cookie |
| reads `payload.document`, renders `PointBuyCharacterBuilderView` | `sheet_document()` serves the stored document in the component's shape |
| posts `{document}` back as JSON | `save_sheet_document()`, owner-only, blocks merged over the record |
