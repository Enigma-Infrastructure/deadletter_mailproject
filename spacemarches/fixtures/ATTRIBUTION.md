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
