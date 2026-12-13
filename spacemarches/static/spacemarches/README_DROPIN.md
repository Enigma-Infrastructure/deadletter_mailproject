# `mesh-net` Point-Buy v2 Static Bundle (`spacemarches/static/spacemarches/`)

This directory holds the compiled **Mesh-Net Point-Buy v2** frontend bundle (built from the SolidJS + UnoCSS + Lingui `TheGam1ngWizard/mesh-net` codebase), Material Design 3 dynamic palette engine (`spacemarches-palette.js`), and stylesheet (`spacemarches-theme.css`) served by Django at `/spacemarches/meshnet/`, `/spacemarches/generator/`, and `/spacemarches/terminal/`.

For cross-agent EP2E content migration status and handoff details, see `docs/spacemarches-meshnet-handoff.md`.

## Bundle Notes

- Built with `base: "/static/spacemarches/"`, `HashRouter` (`#/...`), and PWA / Workbox service workers disabled (`sw.js` and `workbox-*.js` stripped) so Django's `@login_required` and session/CSRF flows remain intact.
- Entry assets live in `spacemarches/static/spacemarches/assets/` (`index-*.js` and `index-*.css`) and are resolved automatically by `_resolve_meshnet_bundle()` in `spacemarches/views.py`.
- **Django ↔ MeshNet hooks (must remain compatible across rebuilds):**
  - `window.__SPACEMARCHES_BOOT__` — server bootstrap payload (`authenticated`, `saved_characters`, `dossiers`, `characters_api_url`, `meshnet_packs_api_url`, `packs_url`, `compendium_url`, etc.)
  - `window.SpacemarchesBridge` — `AgentSaveSlot` localStorage sync bridge (`/spacemarches/api/sync/`)
  - `window.SpacemarchesTheme.syncFromMeshNet(presetKey, colorMode)` — keeps the unified Django header palette/contrast drawer synchronized with MeshNet's internal theme state
  - Single-scroll viewport: `terminal.html` locks `html, body { overflow: hidden; }` and constrains MeshNet's internal scrollable container to `#root`.

## The embedded components (`meshnet-embed/`)

A second, smaller pair of bundles beside the app: the components Django mounts *inside* its own
pages. They are not a second app -- no router, no service worker, no roster, no client database --
and they are built separately from the app bundle, one self-contained file per component, because
each inlines its dynamic imports so there is no chunk graph for Django to keep in sync.

| File | What it mounts | Entry |
|---|---|---|
| `meshnet-embed.js` / `.css` | `#meshnet-sheet` -- the point-buy builder: hydrate from `#meshnet-sheet-payload`, post saves to `data-sheet-save-api` | `sheet` |
| `meshnet-stats.js` / `.css` | `#meshnet-stats` -- the same document's summary, read-only, from `#meshnet-stats-payload` | `stats` |

Each is emitted only when its file exists (`_sheet_embed_assets_available()` /
`_stats_embed_assets_available()` in `spacemarches/views.py`), so a deployment without the bundles
serves the cleared server-rendered sheet rather than a broken mount. Every payload key and `data-*`
attribute the components read is written down in `docs/meshnet-embed-contract.md`.

### Building and vendoring

```bash
cd "C:/Users/Prism/Documents/Code Bases/mesh-net"     # the source workspace, branch `rework`
pnpm install                                          # picks up apps/embed automatically
pnpm --filter embed build                             # scripts/build-embeds.mjs walks ["sheet", "stats"]
# -> apps/embed/dist/sheet/{meshnet-embed.js,style.css}
# -> apps/embed/dist/stats/{meshnet-stats.js,style.css}

cd "C:/Users/ariwi/Projects/deadletter_mailproject"
# NOTE (2026-12-13): the `cd` above was updated from the old
# "C:/Users/Prism/Documents/Code Bases/deadletter_mailproject" clone. The
# `mesh-net` source workspace named on the first line of this block is NOT
# checked out on the current dev box, so neither that build step nor the
# `cp ../mesh-net/...` lines below can run here as written -- the vendored
# bundles in this directory are the only local copy. Their exact bytes are
# load-bearing (see the fingerprint note below), which is why `.gitattributes`
# marks them `-text`.
cp ../mesh-net/apps/embed/dist/sheet/meshnet-embed.js spacemarches/static/spacemarches/meshnet-embed/
cp ../mesh-net/apps/embed/dist/sheet/style.css        spacemarches/static/spacemarches/meshnet-embed/meshnet-embed.css
cp ../mesh-net/apps/embed/dist/stats/meshnet-stats.js spacemarches/static/spacemarches/meshnet-embed/
cp ../mesh-net/apps/embed/dist/stats/style.css        spacemarches/static/spacemarches/meshnet-embed/meshnet-stats.css
```

### What is vendored (fingerprinted 2026-12-03)

Built from `mesh-net` branch `rework` at `1bb7e936` (2026-12-02). A rebuild changes these numbers --
that is expected, and it is exactly why they are recorded rather than remembered:

| File | Bytes | sha256 (first 16) |
|---|---|---|
| `meshnet-embed.js` | 2,915,360 | `4bad201bbbf7cdbd` |
| `meshnet-embed.css` | 300,922 | `e7be98b43515fed9` |
| `meshnet-stats.js` | 2,314,373 | `985c7c5c9710621d` |
| `meshnet-stats.css` | 246,825 | `7bcdbe0ea139b44e` |

The size is the whole design catalog and every locale inlined, because a component inside someone
else's page has nowhere to lazily fetch a chunk from. `spacemarches/test_sheet_embed.py` asserts the
vendored copies match this table; a rebuild is meant to update both, on purpose.

### The dev harness

`apps/embed/index.html` is the components' own harness -- `pnpm --filter embed dev` renders it
against `apps/embed/dev-fixture.json`, a real exported document dumped from the Django database
(gitignored, because it is a real character). It is the fastest place to see a contract drift: the
fixture *is* the document, so a schema change shows up as a throwing builder there, before any
Django page is involved.

## Production Static Collection

```bash
python manage.py collectstatic --noinput
```
