# Archived: AI Studio web-app scaffolding

**Provenance:** salvaged from commit `bfb2baa` ("AI STUDIO MERGE") on `origin/main`, reviewed 2026-12-01.
`production-readiness` is the trunk; `origin/main` was a stale-base snapshot (98 commits behind) that
contained none of the SCP dossier-bucket work its own commit message described.

This folder is a **quarantine, not a build system.** Nothing in `deadletter_mailproject` imports or runs it.

## What was salvaged

| File | Why kept |
| --- | --- |
| `package.json` | React 19 + Vite + Tailwind SPA scaffold (`dev`/`build`/`preview` scripts, port 3000). Kept for reference because `bun.lock` is useless without it. |
| `bun.lock` | Lockfile pinning the scaffold's dependency graph (49 KB). |

## What was reviewed and deliberately NOT salvaged

| Path on `origin/main` | Reason |
| --- | --- |
| `public/assets/aistudio/Eclipse_Phase_Character_Options_ef0be5ed.pdf` (29 MB) | Duplicate of a PDF already held outside git; 32 MB of licensed binaries do not belong in this repo. |
| `public/assets/aistudio/EP2_Lifepath_af648666.pdf` (3 MB) | Same as above. |
| `public/assets/aistudio/deadletter_mail_engineering_handoff_8b0bd47f.md` | Byte-identical (sha1 `a1e08f25…`) to the tracked `deadletter_mail_engineering_handoff.md` at repo root. |
| `public/assets/aistudio/Paste_November_25__2026_-_11_01AM_7224db9f` (952 KB) | A pasted working transcript about compendium/design-pack wiring (Nov 25), not source. No `DossierSection` / `0014` / clearance design in it. |
| `main`'s `.gitignore` | Its variant un-ignores `spacemarches/static/drafts/*`; the trunk's version is stricter. |
| 50 MeshNet bundle assets | An older build with **no** Django adapter wiring (`lifepath_url`, `compendium_url`, `__SPACEMARCHES_BOOT__`, `SpacemarchesBridge` all absent). Dropping it in would break the Django↔MeshNet contract. Never swap bundles without rebuilding from the `mesh-net` source. |

## Before using this scaffold

If the React SPA is ever revived, move it to its own workspace outside this Django repo and rebuild it
against Django's APIs rather than trusting these pinned versions (`react ^19`, `vite ^6`, `tailwindcss ^3.4`).
