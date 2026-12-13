# Agent handoff — Hex Bingo / Mesh App, evening of 2026-12-09

Written at commit **`68b4a19`** (the D27 brief) as a cold-start document for the next thread, and
landed as **`f6304c8`** with its index row — so if `HEAD` is the latter and the reflog says the
former, that is this file arriving rather than a missing commit. **The pass it briefed landed as
`5714832`** — D27 the difficulty grid and D26 the curation surface, both built, both green — and this
file was updated to record that rather than rewritten around it.
It is a *map*, not an authority: every claim here was true at that commit, and every one of them is
checkable against the code. Spot-check anything you intend to rely on.

---

## 1. Start here, in this order

1. `AGENTS.md` → "Working method — process & architecture rules" (glossary, rules, environment).
2. `docs/README.md` → the index; then, for this area:
   * `docs/spacemarches-meshnet-handoff.md` §1, **row 23** (Mesh App / Hex Bingo) — the status matrix
     and its `Next Action` cell, which is the cheapest test of the handoff;
   * `docs/mesh-app.md` **§16–§22** — S1 difficulty layer, what an empty cell shows, the resize
     reversal (D24), the difficulty gradient (D25), **curating a board's content (D26, §21)** and
     **the difficulty grid (D27, §22)**;
   * `docs/hex-bingo-handoff.md` **§14–§18** — the dated checkpoints for those decisions,
     and **§19–§20** for D27 and D26, which landed on 2026-12-10i (both are described below
     as "to build" — they are built; the wording is kept because this file is a snapshot);
   * `docs/meshapp-roadmap.md` — slices S1–S5 and register Q20–Q26.
3. Then read the code you are about to change. Nothing in `docs/` overrides it.

**Environment.** Windows, git-bash, SQLite. Always:

```bash
export DJANGO_SETTINGS_MODULE=deadletter_mailproject.settings DJANGO_SKIP_DOTENV=1 PYTHONIOENCODING=utf-8
PY=".venv/Scripts/python.exe"
```

*Updated 2026-12-13: the interpreter moved from
`C:/Users/Prism/anaconda3/envs/DeadletterMail/python.exe` to the repo-local venv
`.venv` (`py -3.13 -m venv .venv`). `DJANGO_SKIP_DOTENV=1` is now belt-and-braces:
`.env` is gitignored, and on this box it holds development values only. The original
warning described a `.env` that pointed at production MySQL.*

## 2. Repository state at `68b4a19`

* Branch **`production-readiness`**; all four refs equal (`HEAD`, `production-readiness`, `main`,
  `origin/production-readiness`). Working tree **clean**.
* Verify before committing: `git rev-parse --short HEAD`, `git merge-base --is-ancestor
  origin/production-readiness HEAD` (exit 0 = fast-forward safe), then
  `git fetch . production-readiness:main` and `git push origin production-readiness main`.
* **Never `git add -A`** — several agent sessions share this checkout under the git identity
  "MetaWizard". Stage explicit paths and re-check `git status`/`git log` immediately before committing.
* **Test baselines** (quote only what you actually ran):
  * full suite `manage.py test --parallel 4` — **Ran 1553 tests, OK (skipped=1)** as of `7d7413b`
    (~6 min; serial is ~22 min);
  * `spacemarches/test_hex_edit.py` **49**, `test_hex_bingo.py` **121**, `test_hex_layout.py` **41**;
  * `spacemarches/test_ep2_content_references.py` **11**;
  * client-side engine harness is outside Django: `node accounts/test_palette_engine.cjs`.
* **Servers.** `127.0.0.1:8011` is the user's long-running server and **does not autoreload** — after a
  code change it serves stale code until they restart it manually; say so. Use a second server:

  ```bash
  nohup "$PY" manage.py runserver 127.0.0.1:8012 --noreload > /tmp/dev8012.log 2>&1 &
  ```

  No `pkill` on this box: `netstat -ano | grep LISTENING | grep ":8012"` then `taskkill //F //PID <pid>`.
* Scratch in the shared dev DB: user **`csvdemo`** (password set locally), pack
  `/spacemarches/packs/csv-demo/`, and four demo boards (`3WFYUI`, `K4FR7A`, `XY8KOG`, `IH2KRI`).
  Clean up probe boards when done — a stale page on a deleted board shows "Update failed." and reads
  like a bug.

## 3. What landed today (2026-12-09, newest first)

| commit | what | verify with |
| --- | --- | --- |
| `68b4a19` | **D27 brief** — the difficulty grid, measured (§22) | docs only, no suite needed |
| `7d7413b` | **D25** — the difficulty follows the challenge, not the ring: an added cell stores `UNCHARTED_BAND` (0) and `display_bands` derives a gradient; supersedes D22a's F3/F4 and D24a; plus the **D26 brief** (§21) | `test_hex_edit` 49, `test_hex_bingo` 121, `test_hex_layout` 41; full suite 1553 OK |
| `aa6d273` | a board resized *before* D24 cannot be restored automatically — recorded, bingos survive | docs |
| `74783e6` | **D24** — a resize adds a ring and moves nothing (measured: 6 of 19 challenges had been moving) | edit+bingo 167 OK, full 1550 OK |
| `9dad078` | **slice 0** of the EP2 recursive-storage work: `test_ep2_content_references.py`, corpus-wide reference guard, 11 tests | 11 OK; 16 Bubz actors = 400 embedded items, 370 (92.5 %) match a design we hold |
| `2d18a52`, `b4f2b38`, `2e0c074`, `a82d626`, `3359f07`, `f5d3db9` | the EP2 CSV import lane, its dry-run permission fix and the `822b5b6` binaries decision | see `docs/ep2-content-import.md` |

## 4. Work in flight — the two things a new thread should do first

> **Both landed on 2026-12-10i, in one change set.** D26 and D27 were written below as briefs, and
> the text is kept as it stood at `68b4a19` because it is a *snapshot* — but read the two status
> blocks in §4.1 and §4.2 first, and take the as-built records as the truth:
> `docs/mesh-app.md` §21.6–§21.6.2 and §22.12, and `docs/hex-bingo-handoff.md` §19–§20.
> Full suite after both: **Ran 1593 tests, OK (skipped=1)**. The next slice is **S2, the charting
> loop**.

### 4.1 Build the curation surface (D26, `docs/mesh-app.md` §21) — **BUILT 2026-12-10i**

**Status.** Placing/changing/clearing a node's challenge is the **board Storyteller's**
(`hex_access.can_curate_board`); editing or retiring the **library item** is **its author's or
staff's** (`can_edit_challenge` — **D26c was answered by the user**, against option (ii));
`GET .../api/hex/<code>/library/` and `POST .../curate/`; a **Curate this node** section in the node
drawer. Clearing returns a node to band 0, a placed item's tier becomes the node's band, retiring is
`is_active=False` and writes nothing to any tile, REZ is editable and bounded to the product's own ladder (1–4, read off `CONTENT_BANDS`), and a tier edit
re-bands every tile holding the item **across every board** — **D26d's "not a permanent law"
answer is recorded as a stopgap** for S2/S5's reputation model. Tests: `test_hex_edit` **81** (32
curation); the bug pass also found that `api_hex_tile_update` answered from a **prefetched, stale**
board (§21.6.1). Everything below is the brief as it stood; §21.6 is what was built.

**The user's report:** *"after a board is created, there is no way to adjust the tiles using the
database ones and/or add more to the database, the current submission seems to do it from scratch."*
They chose **both halves in one pass**: place an existing library challenge on a node, **and** author
or edit library challenges from the board.

* Verified today: `TILE_FIELDS = ("custom_title", "custom_body_md", "state", "target_difficulty")` —
  **no field carries content**, so a tile's `challenge_item` cannot be set, changed or cleared once
  the board exists (`services/hex_edit_service.update_tile`).
* Verified today: `/spacemarches/meshapp/` accepts exactly `add_challenge` (**create only**; `rez_value`
  is written as the tier and never editable) and `build_board`. The library only grows, and it is not
  reachable from a board page.
* Decisions **still open, and they are the user's**: **D26c** who may edit a library item
  (recommendation: its author or staff, and *retire* via `is_active=False` rather than delete) and
  **D26d** whether editing an item's tier re-bands the tiles holding it (recommendation: yes, in one
  transaction, reporting how many moved). §21.3 also records the recommended surface (a **Curate**
  section in the existing node drawer) and the non-goals (no bulk re-deal; no new models; no
  migration expected).
* Pins to write: a non-Storyteller's placement is refused **and writes nothing**; a placed item's tier
  becomes the node's band; clearing leaves the node **undefined**; an author's tier edit re-bands
  exactly its tiles; a stranger's edit is refused; REZ refuses a negative/non-integer; retiring leaves
  every board holding it reading as before. Plus one browser check of the drawer.

### 4.2 Build the difficulty grid (D27, `docs/mesh-app.md` §22) — **BUILT 2026-12-10i**

**Status.** Shipped as **one parameterised pipeline**: `hex_engine.GridSpec` plus
`generate_bands(cells, *, profile, integrity, spec=None, seed="")`, with `GENERATION_MODES`/
`resolve_mode` naming specs. **Not at the brief's spec**: the period-8 basis-`(1,2)` lattice takes
only eight distinct values, so integrity **4, 5 and 6 produced the same R4 board**; shipped is
**period 9, basis `(1,3)`, lean 0.25** (9/9 distinct at R2–R5), with the brief's kept as the
`brief` mode and §22.5/§22.6 annotated in place. **D27e was answered by the user: an unfilled cell
keeps its band and its label** — no code changed for it. R4 inward now reads **19 White / 19 Red /
13 Orange / 10 Green** against the ring law's 1/6/12/42. Tests: `test_hex_bingo` **129**,
`test_hex_layout` **41**. Everything below is the brief as it stood; §22.12 is what was built.

**Why it exists.** The user generated an R4 **inward / Core Breach** board and got *"only 1 white tile
in the center, and a ton of green unassigned"*. Measured: the inward law is the outward ladder
reversed ring-for-ring, so the two *easiest* bands land on the two *biggest* rings — **1 White / 6 Red
/ 12 Orange / 42 Green**, where outward R4 is 7/12/18/24 — and a tier bingo demands **every** cell of
the band (42 claims for Green against 1 for White). Their instruction: *"we need to tweak the
algorithm more than simply inverting or rotating it... creating a difficulty grid - balanced where
corners and center are basically on a grid"*, with **low integrity = harder**.

**The chosen law** (briefed and measured, not yet built): `layer_tiers` takes
`v = frac((1·q + 2·r)/8 + 0.5/8 + lean·ring/4)` and cuts it with the **integrity mix's** thresholds;
the profile decides only **which end of the ladder is hard** (inward = the core, outward = the rim);
a guarantee pass moves the closest cell if a band is missing, so **every board carries all four
bands** (R1 needs one move; R2–R5 none). `starting_integrity` (1–9, default 3) becomes the intensity
dial, read **once at creation** and never re-derived. `map_ring_to_difficulty` **stays** as the hotspot
layer's base and keeps its R1–R5 table pin.

**Prototypes live outside the repo** (scratch, in `%TEMP%`): `grid_proto.py` (seven anchors),
`grid_proto2.py` (mod-4 lattice), `grid_proto3.py` (the chosen law, with the guarantee pass). Recreate
them from §22 if the temp files are gone — they are throwaway, the *measurements* are in the brief.

**Still to settle with the user:** **D27e** — what an unfilled cell stores. Their earlier answer
("undefined, reads the gradient") also shrinks a tier bingo to its content cells (≤4 today), which was
not on the table when they chose it. §22.7 recommends **(i) keep the band and the label**, so the tier
bingo stays spatial and the display still reads the gradient. Also **Q28** (should intensity be its own
field, rather than sharing `starting_integrity` with the knockout score), **Q29** (a resize re-derives
the grid? recommendation: no), **Q30** (the pattern's 2–5-cell runs — tunable by ear on a real board).

## 5. Other open work

* **EP2 recursive storage**, slices 1–6, gated on **CM10–CM13** (identity per thing; character
  references ego+body; the import lane's shape; note items) — all awaiting the user. Slice 0 landed
  (`9dad078`, 11 tests). Full brief and the CM register: the EP2 sections of `docs/README.md`'s index
  (`docs/ep2-content-import.md`, `docs/sheet-and-roll-flow.md` §9).
* **Mesh App open questions**: `docs/mesh-app.md` Q1 (anonymous marking), Q3 (Incremental mode), Q5 (a
  board nobody owns), Q6 (what a steward may not do), Q13–Q17 (the charting loop's rules),
  Q23 (derived vs placed hotspots); `docs/meshapp-roadmap.md` §2.5 Q20–Q26.
* **Deliberately unfixed defects** (register in the FACT/memory notes and the topical docs): Q24 (a
  wrap names unrevealed extras), Q25 (`situation_list`'s count leaks GM-only rolls), Q26 (a sheetless
  roll), the unlocked sheet save's `IntegrityError` race, and the CSV lane's per-row re-validation.

## 6. House rules that bit during this session — read before you start typing

1. **Never write a number you have not seen.** The as-built section of `docs/mesh-app.md` §20.5 first
   carried a full-suite *time* invented before the suite ran (the count happened to be right, the time
   was not). It is corrected in place and left annotated. A wrong sentence already pushed is
   **annotated beside its correction**, never deleted.
2. **Long text must not go through a shell heredoc.** Commands past a few thousand characters were
   silently truncated at the harness boundary, producing half-written documents (one run left a
   checkpoint that stopped mid-word). Write long text with the file-writing tool to a temp path, then
   `cat temp >> target`. Shorter is safer.
3. **`cmd && next` hides skips.** A `grep -c` with no match exits 1 and silently swallowed a `git add
   && git commit` chain — the file stayed uncommitted while the surrounding output looked fine. Put
   verification and mutation on separate lines, and check `git status` after committing.
4. **Verify with a rolled-back transaction.** `with transaction.atomic(): ... ; transaction.set_rollback(True)`
   lets you build a real board, read its bands and delete nothing. It is how D25 and D27 were measured.
5. **The browser has no file input and no timers.** Use `new DataTransfer()` + `f.form.submit()`;
   `setTimeout` is unavailable in REPL cells; wait by reading in a *later* cell, never with a
   synchronous busy-wait. `mcp__automation__js` state is cleared by a new runtime generation — rebind
   `var tab = await browser.getTab();` (and read the emitted docs) before acting.
6. **Screenshots cannot be seen by the model.** Prefer numeric/DOM probes: read
   `[data-q][data-tier]` attributes and `#hex-log` text rather than a screenshot.
7. **Output budget.** One long turn hit the model's output limit through a runaway repetition. Keep
   chat replies short and put detail in files; do not repeat a long message to "fix" formatting.
8. **Document as you land.** For every change: the matrix row in
   `docs/spacemarches-meshnet-handoff.md`, a dated checkpoint in `docs/hex-bingo-handoff.md` (or the
   topical doc's equivalent), the topical decision register, and any `docs/README.md` index row. The
   matrix table rows must keep **exactly five real pipes** (see §6 of the same doc).
9. **A `{ %% # %% }` comment is single-line only** — a multi-line one prints to the reader;
   `test_templates` enforces it. Use `{% comment %}…{% endcomment %}`.
10. **Guided mode.** The user asked to be consulted before big steps. When a decision is theirs
    (policy, gameplay, aesthetics), ask — with options and a recommendation — rather than guessing;
    `AskUserQuestion` answers are recorded verbatim in the topical doc.

## 7. The user's own words worth keeping (verbatim)

* On the resize bug: *"adding an additional row changed the placement of all the existing locations"*.
* On the outer ring: *"The outer ring is defaulting fully to white, instead of using our adaptive
  difficulty first."*
* On growth: *"The previous tiles stay their difficulty, the new tiles get added as 'undefined' - and
  extrapolate difficulty based on the neighbor tiering (matching the highest populated difficulty,
  decreasing in band farther from a filled challenge)."*
* On an inward board: *"there is only 1 white tile in the center, and a *ton* of green unassigned. I
  think it should try to push -> center with all the colors, giving more space for white & white
  unassigned? Am I wrong in thinking that's a better user experience?"*
* On the algorithm: *"I think we need to tweak the algorithm more than simply inverting or rotating it.
  In reality, on smaller boards we still want a *distribution* of all 4 colors. Basically creating a
  difficulty grid - balanced where corners and center are basically on a grid, that then populates the
  tiles from. After the grid is populated the first time, expanding the grid does not *seed* new hard
  locations (in fact, players submitting and 'locking in' tiles is what does that.) Instead, it (as
  mentioned) uses unassigned tiles as 'user prompt -> reputation games' exploration of concepts."*
* On curation: *"It seems like after a board is created, there is no way to adjust the tiles using the
  database ones and/or add more to the database, the current submission seems to do it from scratch."*
* Standing instruction: *"Always try to update the documentation if you can."*
