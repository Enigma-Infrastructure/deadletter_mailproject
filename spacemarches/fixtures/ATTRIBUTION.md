# Attribution — Eclipse Phase 2e reference data

The files in this directory are derived from the **Bubz43/ep2e** Foundry VTT
system (Unofficial Eclipse Phase 2e system for Foundry VTT, Bubz43 and contributors):

- Repository: https://github.com/Bubz43/ep2e
- Source content: `src/packs/` (per-item JSON for 55 packs, 1042 entries)
- License: the **system's code** is offered by its author under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (the repository's README says so), but
  the **Eclipse Phase content** those packs reproduce is Posthuman Studios' and travels under
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) -- the same licence as
  the MeshNet rewrite's `LICENSE` and the app's own attribution card. This directory holds
  *content*, so CC BY-NC-SA 4.0 is the term that applies, with attribution to Posthuman Studios
  LLC.

  > Correction (2026-12-03): this file previously stated CC BY 4.0 here, reading the code
  > repository's badge as though it relicensed the rules content it quotes. It does not, and the
  > distinction is now written down rather than collapsed.

Derived here by a lossless-enough converter: each fixture entry stores the
pack's full `system` payload verbatim (including description, reference, and
type-specific fields) plus the pack's top-level `name`, `type`, and `_id`.

This is the 1.0 baseline — the ep2e Foundry system is the earlier Bubz system;
MeshNet (the website rewrite) carries additional niche character options.
Newer sources (gear sheets, later packs, MeshNet data) should be added with
their own `source` attribution, never overwriting bubz-ep2e rows.

## MeshNet-native design packs (`meshnet-pack-designs.json`)

`meshnet-pack-designs.json` is a plain-English export of the design packs embedded in the
**mesh-net** rewrite (TheGam1ngWizard/mesh-net), seeded by `manage.py seed_meshnet_data` into
`Ep2Entry` rows with `source="meshnet"`: `738` `ep-crb`, `11` `ep-crb-gm` (Storyteller-only; served
as the `ep-crb-storyteller` DesignPack) and, since 2026-12-06, `91` `ep-copt` trait designs.

- MeshNet rewrite: https://github.com/TheGam1ngWizard/mesh-net
- Character Options: https://github.com/TheGam1ngWizard/ep2e-virtual
- Licence: **CC BY-NC-SA 4.0**, (c) Posthuman Studios LLC -- the same term as the Bubz43 content
  above, because the licence follows the Eclipse Phase content rather than the repository that
  quotes it. NonCommercial and ShareAlike apply to anything redistributed from here.

> Decision (2026-12-06): `ep-copt` (Eclipse Phase 2e Character Options) was previously left
> unimported while its DesignPack shipped templated. It is now imported and served, on the same
> terms as the CRB pack and the census content already redistributed here. The licensing decision,
> the row count and the verification are recorded in `docs/sheet-and-roll-flow.md` S6 / §9 and in
> the commit that made the change.

## Two binaries that came with `822b5b6` — decided (2026-12-09b)

`822b5b6` ("local agentic work — needs review") brought two binary files into the repository
without a stated licensing decision. They were registered as **finding 1 of §2** of
`docs/spacemarches-meshnet-handoff.md` rather than quietly kept or quietly deleted, and the user
has now decided both. Neither was referenced by any template, view or bundle.

- **`spacemarches/static/spacemarches/assets/EP2_MultiplicityandSynthesis_Patreon.pdf`**
  (986,108 bytes) — **stays served**, by the user's decision. It is not linked from anywhere, but
  it *is* reachable: a `GET` against a running dev server answers `200` with all 986,108 bytes,
  and production serves `STATIC_ROOT` the same way. **Its licence wording is the user's to state**;
  this paragraph is the placeholder for that sentence and says so, rather than guessing a term.
  When the wording arrives it belongs here, beside the file it covers.
- **`Eclipse Phase Character Questionnaire_ [Case].docx`** (526,245 bytes) — **kept in git, no
  longer served**: moved to `spacemarches/fixtures/eclipse-phase-character-questionnaire-case.docx`,
  the directory that already holds these fixtures and this notice, because a served static file is
  one the public can simply download. The original name survives in git's rename record. The form's
  **credited source is already linked in the interface**, which is why serving a copy of it was
  never needed: `about.html`, `ep_census_schema.json` and `ep_questionnaire_schema.json` all
  attribute it as "Eclipse Phase Character Questionnaire — [Original By ShadowDragon8685]"
  (https://docs.google.com/document/d/16xufvywcntUv75oW-LBOKab536s1vkZEq_fF8jXMe4g…).
  The only code that reads the assets directory (`views._resolve_meshnet_bundle`) globs
  `index-*.js` and `index-*.css`, so nothing noticed the file leaving.

## The EP2e compendium corpus (the `ep2e-compendium` CSV set)

Imported 2026-12-14 with `manage.py import_ep2_csv --corpus <dir> --pack corpus --user <name>`
(`docs/ep2-content-import.md` sections 11 to 13). The CSV set is **not** in this repository: its
rows were read from a local checkout and written into the `corpus` design pack, so what a
deployment needs is the import run, not a fixture.

- Content adapted from *Eclipse Phase Second Edition*, *Eclipse Phase Character Options*,
  *Eclipse Phase Multiplicity and Synthesis* and *Eclipse Phase Flexbot Confidential*.
- Copyright **Posthuman Studios LLC**. Licence:
  [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) -- the same term as the
  Bubz43 content above, because the licence follows the Eclipse Phase content rather than the
  file it happens to be quoted in. NonCommercial and ShareAlike apply to anything redistributed
  from here.
- The attribution is carried by the data rather than by this file alone: every entry's `reference`
  names the book and page it came from, and the `corpus` pack's description carries the notice.
