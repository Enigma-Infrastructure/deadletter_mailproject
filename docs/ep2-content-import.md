# EP2 content import — a CSV a human can edit, and a door for it

Authoritative handoff: `docs/spacemarches-meshnet-handoff.md`. Index: `docs/README.md`.
Register of decisions/questions for **this document only**: C1–Cn / Q1–Qn.
(The mesh app's D/Q registers are separate — see `docs/mesh-app.md`.)

Date note: this document is written on **2026-12-09 local** (git: `Wed Dec 9 2026`).
The label series in `hex-bingo-handoff.md` / `mesh-app.md` for the same day's work reads
"2026-12-10" — the labels there are one day ahead of the machine clock. Noted here rather
than copied silently; correcting them is Q4.

Brief first, then as-built (§8) and the mistakes made on the way (§9).

---

## 1. What exists (verified 2026-12-09)

**Two ingestion lanes already exist, and they are not the same thing.**

| lane | entry point | shape | audience |
|---|---|---|---|
| fixture | `seed_ep2_data --fixture` (`spacemarches/management/commands/seed_ep2_data.py`) | `spacemarches/fixtures/ep2_entries.json` — **1042 rows, 55 packs**, keyed on `entry_id`, `--create-only` / `--dry-run` / `--fixture` | a deploy |
| pack JSON | `import_design_pack_payload(user, raw, target_pack=…)` (`spacemarches/services/design_pack_service.py:360`) | `spacemarches-design-pack/v1`, **≤ 500 entries**, re-keys an `entry_id` that belongs to another pack, then writes row by row | a staff/owner pasting an export |

- **The one row write path** is `create_or_update_custom_entry(user, design_pack, data)`
  (`design_pack_service.py:235`): permission `can_edit_design_pack` (owner or staff; official
  packs refused), `name` required, `category` checked against
  `VALID_ENTRY_CATEGORIES = {choice[0] for choice in Ep2Entry.CATEGORY_CHOICES}`
  (`design_pack_service.py:17`, 18 choices), `system` accepted as dict or JSON string,
  `entry_id` collision **across packs refused** ("Entry ID 'x' already belongs to another
  pack."), in-place update inside the same pack otherwise. `source` becomes `"spacemarches"`
  or `"custom"`, `is_custom=True`, `created_by` = the user.
- **A web upload already exists for the JSON lane**: `design_pack_detail` handles
  `action="import_into_pack"` with `request.FILES` (**2 MB** cap, `read().decode("utf-8",
  errors="replace")`) and falls through to a 200 render when it fails
  (`spacemarches/views.py:2640`). The block lives in
  `spacemarches/templates/spacemarches/design_pack_detail.html:85`.
- **The read side** (`compendium_detail`, `views.py:2442`) renders `extract_ep2_highlights(entry)`
  (`spacemarches/services/ep2_service.py:106`). Its **gear branch already reads**:
  `complexity` → "Complexity", `restricted`, `quality`, `armorValues`, `primaryAttack`, `range`,
  `softwareType`, and **`system.category` → the highlight labelled "Ware"**. So a gear row with
  `system.category` already displays its ware group with no read-side change.
- **Pack payload keys, counted over the fixture** (this is the shape a CSV row must land in):

  | pack key | values seen | book column it is |
  |---|---|---|
  | `system.wareType` | `hardware` 72, `cyberware` 56, `bioware` 43, `nanoware` 13, `""` 176 | Ware Type (single domain) |
  | `system.category` | group labels ("Physical Augments", "Meshware", …) | the table's heading |
  | `system.complexity` | `minor` 370, `moderate` 195, `major` 96, `rare` 8 | **Comp** (gear rows: 612) |
  | `system.acquisition` | `{availability, complexity, cost:int, resource, restricted}` — `resource` = `gearPoints` (46) / `morphPoints` (41) | **GP** → `cost` |
- **The current ware data is a mapping gap, not a data gap.** The 8 augmentation/meshware packs
  (197 rows) all land as `category="gear"`, `entry_type="physicalTech"`; the ware identity lives
  only in `system.wareType` / `system.category`.
- **The source table** (EP2e ch. 16): columns `Ware Type | Comp/GP | Description`; rows may carry
  several domains (`Grip Pads … BCH`), and GP is sometimes compound (`Min/R/1 + Drug`). The
  ware-type letters are **B** bioware, **C** cyberware, **H** hardware, **M** meshware,
  **N** nanoware — <https://eclipsephase.github.io/en/16/01-gear-rules.html> and
  <https://eclipsephase.github.io/en/16/05-common-tech-and-ware.html>.
- **No CSV exists anywhere in the ingest path** (verified: no `csv` reader in `seed_*`,
  `design_pack_service.py`, or `ep2_service.py`).
- Attribution for the shipped EP2e content: `spacemarches/fixtures/ATTRIBUTION.md` (CC BY-NC-SA 4.0).

## 2. What is missing precisely

1. A file a person can open in a spreadsheet, edit, save, and re-run — today only JSON or a
   deploy.
2. A **template** that names the columns and shows one worked row per kind (ware / gear / morph).
3. A refusal story for a *half*-good file: report **every** bad row, and write **none** of them.
4. The same importer behind **both** doors (shell command and the Storyteller page), so the two
   can never disagree.
5. A ware row that a reader can tell apart from a generic gear row *without* knowing which pack
   it came from (today: filter by `pack`).

## 3. What the data does not support

- **No `system` column.** `system` is structured JSON; a cell cannot hold it without escaping and
  multi-value conventions. Every mechanical fact the CSV carries must have its own column and a
  single documented home in `system`.
- **No `ware` category.** Adding one costs a model migration, updates every reader of
  `VALID_ENTRY_CATEGORIES` (the pack form's `<select>`, the JSON lane), and reclassifies 197
  fixture rows — while pack rows would still arrive as `gear`. Two answers to "what is a ware
  row" is exactly the disagreement we avoid: classify at read time instead (C5).
- **`entry_id` is global and ≤ 64 chars.** Fixture ids are plain (`app-lock`), so a CSV key must
  be namespaced per pack or it would collide with rows it has never seen; and namespacing also
  makes re-import stable (same key → same id → the row updates instead of duplicating).
- **Two vocabularies for one key are not allowed.** `system.wareType` already holds pack words
  (`cyberware`), so the book's letter codes go to a *different* key (C4), and the same key never
  holds a word in one row and a code in another.
- **`gear_points` is an integer here** (`acquisition.cost` is `int` in all 87 pack rows). The
  book's compound cells (`R/1 + Drug`) have no precedent — refusal tells the user to put the rest
  in `description` (Q2).

## 4. Decisions (C1–C9)

- **C1 — both surfaces, one pass.** *(user, 2026-12-09)* A shell command **and** a
  Storyteller-only upload form, sharing **one** service function; they are two doors onto the
  same code, not two implementations.
- **C2 — a bad file writes nothing.** *(user, 2026-12-09)* Validate the whole file first; any
  error refuses the import with a per-row report and **zero** rows written. The apply loop then
  runs inside **one transaction**, so a failure late in the file cannot leave half of it behind.
  The report's "row" is **the line in the file** (the reader keeps `DictReader.line_num`), so a
  number in it points at the file you opened; for a file whose cells contain no line break that
  is also the spreadsheet row.
- **C3 — key namespacing replaces my proposed source convention.** My earlier proposal said
  `source="user-import:<who>"`. Reading the actual write path changed this: `source` is the write
  path's decision (`spacemarches` / `custom`), and fragmenting it would give the read side two
  source vocabularies. Canonical-row protection comes from the **`entry_id` namespace**
  (`<pack-slug>:<key>`) plus the existing cross-pack refusal — a user CSV cannot touch a fixture
  row because it cannot name one.
- **C4 — the book's columns, stored under the pack payload's own keys.** The template's columns
  are the book's table plus our three: `key, name, category, pack, entry_type, ware_type,
  complexity, gear_points, description, reference, storyteller_only`. Mapping (the only mapping
  that exists):
  `key` → `entry_id = "<slug>:<key>"` (normalised, ≤ 64 chars, refused not truncated);
  `ware_type` (letters, several allowed) → `system.wareCodes = ["B","C","H"]`;
  the **primary** (first) letter also → `system.wareType` as the pack's word (`cyberware`), so
  single-domain rows are indistinguishable from pack rows;
  `complexity` → `system.complexity` (validated against the fixture's vocabulary:
  `minor | moderate | major | rare`);
  `gear_points` → `system.acquisition = {"cost": <int>, "resource": …}` — the resource
  follows the row's category (`morphPoints` on a `morph` row, `gearPoints` otherwise),
  because that is what the pack payloads store for each (41 vs 46 rows);
  `pack` → `system.category = format_pack_label(pack)` **only when `ware_type` is given**, so the
  existing "Ware" highlight shows the group exactly as pack rows do.
- **C5 — classify at read time.** Ware stays `category="gear"` (the pack lane already does
  this); a future filter reads `system.wareType` / `system.wareCodes` rather than paying a
  migration to rename a category. The helper that maps letters→words for both lanes is written
  **when a consumer needs it** — not now (unused code is a defect here).
- **C6 — refuse the file on an unknown column.** A misspelled header (`waretype`) would silently
  drop a column of data. Unknown or missing headers are refused with the expected list.
- **C7 — no multi-value cells, no `system` cell.** One row per thing; a row with several ware
  types repeats the letters in `ware_type`, never a separator convention inside other columns.
- **C8 — spreadsheet-formula guard on the short fields.** `key`, `name`, `reference`,
  `category`, `entry_type`, `complexity`, `gear_points`, `storyteller_only`, `pack` are refused
  if they start with `=`, `+` or `@`. `description` is prose and is not touched.
- **C9 — limits mirror the JSON lane.** ≤ **500 rows**, ≤ **2 MB**, UTF-8 (a BOM is accepted,
  CRLF is accepted; anything else is refused rather than `errors="replace"`-mangled).

## 5. Open questions

- **Q1 — should `system.wareType` exist at all** when `wareCodes` carries the truth, or should a
  reader derive the word from the code? (Kept for now because it is what pack rows use.)
- **Q2 — compound GP** (`Min/R/1 + Drug`): a `gear_notes` column, or prose in `description`?
- **Q3 — does anything display `wareCodes` or a gear row's GP?** Today the highlight shows the
  *group* (`system.category`) and the top-level `complexity`; neither `wareCodes` nor
  `acquisition.cost` reaches a reader yet. If a compendium filter by ware domain (or a GP line)
  is wanted, it is a read-side slice of its own.
- **Q4 — the "2026-12-10" labels** in the sibling documents run one day ahead of the clock:
  correct them, or leave the series consistent with itself?
- **Q5 — should the upload be rate-limited?** It is gated by `can_edit_design_pack` (owner or
  staff) and capped at 2 MB / 500 rows — the same limits as the JSON door, which has no rate
  limit either. Making the two doors differ is a decision, not a default.

## 6. Non-goals for this pass

No CSV **export** (the round-trip pin is import → edit → re-import, not export). No `system`
column. No new category. No change to the JSON lane's behaviour beyond what C2 forces (the
shared validator). No read-side filter by ware domain (Q3). No Discord route. No partial-file
mode: there is no `--skip-bad-rows`.

## 7. What will pin it

1. **The shipped template itself imports cleanly** — a test feeds
   `spacemarches/fixtures/ep2_import_template.csv` through the service and gets 0 errors.
2. **Nothing on refusal**: bad category, unknown column, duplicate key, cross-pack key, over-long
   key, >500 rows, non-UTF-8, >2 MB — each asserts the entry count is unchanged.
3. **Stable re-import**: import, edit a description, re-import → same count, edit applied, 0 new.
4. **One transaction**: a failure injected on row 2 leaves **0** rows.
5. **Permission**: a user who cannot edit the pack is refused by both doors, before any write.
6. **Parity**: the command and the web door produce identical counts for the same file (one
   service — asserted, not assumed).
## 8. As built (2026-12-09)

### 8.1 What changed

| file | what |
|---|---|
| `spacemarches/services/design_pack_service.py` | the row write path split into three single-job functions: `validated_entry_data` (pure validation; returns the field dict, the resolved `entry_id`, and `is_update`), `persist_custom_entry` (the one write implementation; its caller owns permission + validation), `create_or_update_custom_entry` (permission + both — unchanged signature, so the form and JSON lanes behave as before). Validation now **refuses** an `entry_id` over 64 chars instead of truncating it. The rule's own refusal words and its gate live beside the rule (`EDIT_PACK_REFUSAL`, `ensure_can_edit_design_pack`), so a report path and an apply path cannot answer the access question differently (§8.7). |
| `spacemarches/services/ep2_csv_service.py` | **new** — the one implementation of parse → validate → write, shared by both doors. |
| `spacemarches/management/commands/import_ep2_csv.py` | **new** — `--file --pack --user [--dry-run] [--create-only]`; a refusal exits non-zero via `CommandError` and prints `row N, column X: message`. It asks the access question through the shared gate **before** its report path, so `--dry-run` refuses a pack the caller may not write to (§8.7). |
| `spacemarches/views.py` | `design_pack_detail` gains `action="import_pack_csv"` (2 MB cap, **strict** UTF-8, refusal re-renders the report at 200); **new** `ep2_csv_template` serves the template file with an `attachment` disposition. |
| `spacemarches/urls.py` | `packs/ep2-import-template.csv`, declared **before** `packs/<slug:slug>/` so the slug route cannot swallow it. |
| `spacemarches/templates/spacemarches/design_pack_detail.html` | a CSV card inside the existing `can_edit` grid: template link, file input, `sm-alert is-error` refusal, and the row/column/value/problem table (row `—` for file-level problems). |
| `spacemarches/fixtures/ep2_import_template.csv` | **new** — header + three worked rows: two ware rows (`CHN`, `CH`, with a quoted comma in one description) and a `morph` row with `storyteller_only=yes`. |
| `spacemarches/test_ep2_csv_import.py` | **new** — 38 tests in four classes (parse / service / command / web). |

### 8.2 Two doors, one service

`import_csv(user, pack, text)` is the only function that writes. The command parses first only
when it must *report* (`--dry-run`, `--create-only`) and otherwise defers to `import_csv`, which
re-validates and writes inside one transaction; the view calls `import_csv` directly. Permission
is asked through one gate — `design_pack_service.ensure_can_edit_design_pack`, which owns the
rule's words as well as the rule: `import_csv` asks it at the door and again inside the
transaction, and the command asks it before its report path, because it once did not (§8.7).

### 8.3 What the refusal report promises

* every row is checked, not only the first — column-level problems (ware code, complexity, gear
  points, formula prefix, duplicate key) all appear; a row-level failure stops at that
  validator's first complaint, because `validated_entry_data` raises once;
* the page re-renders (200) with the report **and** carries the parsed rows in the context;
  nothing is written, and the file itself never left the uploader's machine;
* file-level problems (bad/missing/duplicate header, stray comma, empty file, header-only file,
  > 500 rows) carry row `—`.

### 8.4 Query shape (not optimized — see §9)

Per row: one `entry_id` collision read during pre-validation, one again inside the transaction,
then one read + write (update) or one insert. That is the same per-row shape as `seed_ep2_data`
(`get_or_create` × 1042) and the JSON lane. A batch fetch of the file's ids (one `entry_id__in`)
would remove the reads, but only by teaching `validated_entry_data` an optional cache — a change
to the validator both doors share, deferred deliberately.

### 8.5 Pins (commands and counts as run)

* `manage.py check` → **0 issues**; `manage.py makemigrations --check --dry-run` → **No changes
  detected**.
* `manage.py test spacemarches.test_ep2_data spacemarches.test_meshnet_native
  spacemarches.test_templates spacemarches.test_ep2_csv_import` → **Ran 81 tests in 84.709s … OK**.
* `manage.py test spacemarches.test_ep2_csv_import` → **Ran 37 tests … OK**.
* Full suite `manage.py test --parallel 4` → **Ran 1536 tests in 296.907s … OK (skipped=1)**.

The six brief pins map to tests as: template → `test_shipped_template_imports_cleanly`;
refusals write nothing → `test_bad_category_refuses_the_whole_file`,
`test_unknown_column_refuses_the_file`, `test_key_belonging_to_another_pack_is_refused`;
stable re-import → `test_reimport_is_stable_and_applies_edits`; one transaction →
`test_failure_on_a_later_row_leaves_nothing_written`; permission → `test_outsider_cannot_import`
+ `test_official_pack_is_refused_even_for_staff`; parity →
`test_command_and_web_door_produce_the_same_counts`.

### 8.6 Browser check (2026-12-09, `127.0.0.1:8012`, server restarted for the change)

The page mounts, so the check is mandatory — and it found a bug the tests had missed.

* **The card is there:** `input[name=csv_file]` with `accept=".csv,text/csv"`, `required`,
  `input[name=action][value=import_pack_csv]`, the heading *Import from CSV*, and the template
  link resolving to `/spacemarches/packs/ep2-import-template.csv` (a `GET` returns the file with
  the header row; a `HEAD` is 405, as on the JSON export view).
* **A good file imports through the form:** uploading the shipped template gives
  `Imported into 'CSV Demo Pack' (3 created, 0 updated)` and the page reads **3 entries**; the
  entry cards are *Cortical Stack*, *Access Jacks*, *Alder Manse*.
* **The read side shows what was written:** `/spacemarches/compendium/csv-demo%3Aaccess-jacks/`
  renders breadcrumb `GEAR / TECH / PHYSICAL AUGMENTATIONS`, `ID: csv-demo:access-jacks`, and
  Extracted Stats `COMPLEXITY Minor` + `WARE Physical Augmentations` — the group label the
  importer sets from `format_pack_label(pack)` reaching the highlight that already existed.
* **A bad file refuses with a report:** uploading a two-row file whose second row has an empty
  name and four bad columns renders (200, no redirect) `5 problems found (row 3); nothing was
  imported.` and a table `Row | Column | Value | Problem` whose five rows are `3 / ware_type /
  ZZ`, `3 / complexity / mega`, `3 / gear_points / several`, `3 / storyteller_only / maybe`,
  `3 / — / (empty) / Entry name is required.` — with the entry count still **3**.
  Those row numbers are the fix for mistake 7 in §9: they said `2` (the filtered index) before
  this check.

Scratch rows left standing in the shared dev DB for the user to try it: user **`csvdemo`**
(password set locally) and pack **`/spacemarches/packs/csv-demo/`** with the three template
entries. The user's own server on `127.0.0.1:8011` does **not** autoreload and needs a restart
to show any of this; the check ran against a second server on **8012**.

### 8.7 The dry run asked nobody (2026-12-09b, found by auditing the handoff)

`--dry-run` promised an import the real run refuses. The report path called `parse_csv` +
`validate_rows` and never asked who was asking, so against an **official** pack — which
`can_edit_design_pack` refuses outright, staff included (`design_pack_service.py:182`) — the same
command with the same arguments gave:

| run | before | after |
|---|---|---|
| `manage.py import_ep2_csv --file …/ep2_import_template.csv --pack ep-copt --user Wizard-Admin --dry-run` | `OK: 3 rows would import into 'ep-copt' (3 new, 0 updated). Nothing was written (--dry-run).` (exit 0) | `CommandError: You do not have permission to edit this design pack.` (exit 1) |

It was **not** found by the suite: no test asserted what a dry run answers about permission. It
was found by reading the handoff's Next Action back against the code — the row said the CSV lane
was the tool for `ep-copt`, and asking whether that was true found that the lane would refuse
that pack and that the dry run would not have said so. The fix is one gate
(`design_pack_service.ensure_can_edit_design_pack`, with `EDIT_PACK_REFUSAL` for its words) asked
by the report path and by the apply path, pinned by
`test_dry_run_refuses_a_pack_the_caller_may_not_write`, which asserts that the two paths refuse
in **identical** words rather than merely that both refuse.

Pins as run: `manage.py check` → 0 issues; `makemigrations --check --dry-run` → **No changes
detected**; `spacemarches.test_ep2_csv_import` → **Ran 38 tests … OK**; neighbourhood
(`test_ep2_csv_import` + `test_ep2_data` + `test_api_caching` + `test_meshnet_native` +
`test_protection`) → **Ran 114 tests in 128.507s … OK**; full suite `manage.py test --parallel 4`
→ **Ran 1537 tests in 362.484s … OK (skipped=1)**.

## 9. Mistakes made on the way

1. **`is_update` was derived from "an id was asked for" instead of "a row exists".** A CSV file's
   first import always asks for an id, so the first nine write tests died with
   `Ep2Entry.DoesNotExist`. The flag now comes from validation's own lookup
   (`existing is not None`). Instructive because the refactor *looked* behaviour-preserving.
2. **`NameError: name 'entry_id' is not defined`** — the same refactor left one reference to a
   local it had moved. `manage.py check` did not see it (a `NameError` is runtime); the test
   suite did. Checking is not a substitute for running.
3. **Row numbers counted the filtered rows**, so a blank line shifted every later number and the
   report pointed at the wrong place. Now the reader keeps `DictReader.line_num` (the physical
   line the row ends on).
4. **A separator check that could never work** — `raw_codes.strip("".join(letters))` is
   `str.strip(chars)`, not "strip these characters from inside". Replaced while re-reading the
   new code, before it ever ran: `ch not in WARE_CODES and not ch.isspace()`.
5. **`gear_points` wrote `resource: "gearPoints"` for every row** — the pack payloads store
   `morphPoints` on morph rows (41) and `gearPoints` on gear rows (46). Caught while writing the
   morph test, before it ran.
6. **Test-side:** an expectation written for data-row ordinals after the row-numbering fix, a
   parity test that forgot `force_login` (its 302 came from the login redirect, so the assertion
   that should have caught it passed for the wrong reason), and `response.wsgi_request.messages`
   (not an attribute — `django.contrib.messages.get_messages` is).

7. **Column-level errors reported the wrong row.** `_prepare_row` used the enumerate index over
   the *filtered* rows while the row-level validator used the file line, so a bad row's four
   column errors pointed at row 2 while its name error pointed at row 3. Nothing in the unit
   tests asserted the row number of a *column* error — only of row-level ones — so the suite was
   green; the browser check printed the table and it was obvious at a glance. Fixed (one line:
   `row_no = int(row.get("_row") or row_no)`) and pinned by
   `test_column_error_carries_the_file_line_not_the_row_index`, which puts a blank line between
   the rows so the two numbering schemes cannot agree by accident.
8. **That pin's own first draft put `ZZ` in the wrong column** — one comma short, so the value
   landed in `complexity` instead of `ware_type` and the assertion found no such error. The test
   was wrong, not the code; counting fields by hand is the fix.

9. **The handoff said the CSV lane was the door for `ep-copt`.** It was written into the matrix row
   and into this document's checkpoint before anyone asked whether it could be true: `ep-copt` is
   an official pack, so `can_edit_design_pack` refuses it — for staff too — and the lane was never
   the tool for it. Those 91 rows arrived by fixture (`seed_meshnet_data`; §9 of
   `docs/sheet-and-roll-flow.md`). Corrected in the matrix, annotated in the checkpoint, kept here
   because the mistake was *plausible*: the tool existed, the work existed, and nobody had put the
   two together.
10. **A report path must ask every question the apply path asks, in the same order.** The dry run
   validated the file and skipped the permission check, so it promised writes the apply refused
   (§8.7). The lesson is not "add a check" but "a report that answers a different set of questions
   is a second opinion, not a preview".

Not fixed, on purpose: the per-row collision reads (§8.4), `--create-only` being checked outside
the transaction (a shell-only race between two concurrent imports of the same file — both are the
same owner, and the web door has no such flag), and no rate limit (Q5 — the JSON door has none
either).

## 10. The corpus lane, measured (2026-12-14, reads only)

The corpus lane opens with a question of coverage rather than of code. D72 makes a sheet compendium
references plus custom fields, so the first thing worth knowing is whether the foreign corpus
(`ep2e-compendium`: 15 CSVs, 1,100 rows, four books, CC BY-NC-SA 4.0) would give a sheet somewhere to
point. A design with no entry behind it keeps a line that stays a note (Q9) — not a failure, but
exactly the part of the sheet the corpus was supposed to make good.

The measurement is a command rather than a paragraph, so it can be re-run and pointed at another
corpus:

```
manage.py measure_corpus_coverage --corpus /path/to/ep2e-compendium
```

It reads the CSVs, the vendored designs (`fixtures/meshnet-pack-designs.json`) and the shipped
compendium (`fixtures/ep2_entries.json`), and prints four tables. It writes nothing: no entry, no
pack, no row. `spacemarches/test_corpus_coverage.py` holds that, in six pins — including that the row
count of every table is where it was before the command ran.

### 10.1 What it measured

**Design coverage, by name, of the 840 designs the vendored packs offer: the corpus backs 434 (51%),
the shipped compendium 284 (33%), and nothing backs 378 (45%).** The join is by *name* because the two
sides name keys in different namespaces: a corpus `key` is a slug (`cortical-stack`) while a MeshNet
key is a short id (`WInDtEOcWKB0AOyV`), so a key join would report a coverage that is not there.

The largest single hole is `knowSkill`: **285 of the 840 designs, of which the shipped fixture backs
1% and the corpus 2%.** The rest of "nothing backs" is `activeSkill` 28, `movement` 20,
`successTestModifier` 16, `trait` 12, `environment` 8.

**The corpus is a second source, not a replacement.** 178 designs are backed only by the corpus
(`trait` 94, `skillPack` 55, `activeSkill` 17, `exovirusSubstrain` 5) and 28 only by the shipped
fixture (`kineticAmmo` 13, `epsilonSleight` 10, `ego` 4, `character` 1). Importing the corpus cannot be
a swap, and a sheet that reads well today is not one the corpus improves uniformly.

**148 of the 1,100 rows (13%) would be refused outright by `Ep2Entry.CATEGORY_CHOICES`.** Ten of the
fifteen files declare a category the model does not accept: `ware-package` 35, `disorder` 20,
`gear-pack` 17, `faction` 16, `interest` 16, `career` 14, `background` 10, `aptitude-template` 7,
`rep-network` 7, `psi-substrain` 6. Of those, 101 rows carry something a sheet can name; the other 47
are lifepath material — backgrounds, careers, factions, aptitude templates — that was never a sheet
line and should not become one.

**Three of the nine collections a document names have no importable source at all.** `egoTraits`
(trait, 176 rows, accepted), `skills` and `expertTraining` (skill, 22, accepted), `sleights` (64),
`morphs` (146) and `gear` (544) are covered. `subStrains` (psi-substrain, 6), `reputations`
(rep-network, 7) and `motivations` (interest, 16) each have exactly one candidate in the corpus, and
the model refuses its category. So the answer to "does that import cover all of a sheet's nameable
designs?" is **no** — and the gap is structural, not a matter of volume: 22 rows stand between three
named collections and any entry at all.

**The types need a map, and mostly a small one.** 600 of the 840 designs (71%) land in
`CATEGORY_CHOICES` by camelCase→snake_case alone: `knowSkill`→`know_skill`, `skillPack`→`skill_pack`,
`weaponAccessory`→`weapon_accessory`, and `trait`, `movement`, `environment`, `rep`, `ego`,
`character` unchanged. Twelve types need a hand decision, and most have an obvious counterpart already
in the choices: `activeSkill`→`skill`, `gammaSleight`/`chiSleight`/`epsilonSleight`→`sleight`,
`successTestModifier`→`modifier`, `chemical`/`toxin`→`substance`, and `software`/`service`→`gear` (the
shipped fixture keeps `software` as an `entry_type`, which is where that vocabulary belongs). Four are
genuinely undecided: `beamWeapon` (6), `kineticAmmo` (16), `exovirusSubstrain` (5), `digitalForm` (5).

### 10.2 What this decides, and what it leaves open

* **The corpus is a feeder, and a partial one (51%).** The sheet's existing fallbacks stay: the shipped
  compendium behind a reference, and a reference that resolves to nothing staying a note (Q9).
* **A mapping is needed on two axes before any import**: corpus `category` → the model's, and the
  designs' `design_type` → the model's. Neither is a widening of `CATEGORY_CHOICES` — `background`,
  `career`, `faction` and `aptitude-template` are lifepath vocabulary, and widening the choices to
  take them would make lifepath material into sheet lines.
* **`knowSkill` is the coverage hole worth naming** (285 designs, 2% backed): whatever the corpus lane
  builds, a know-skill will usually be a note. That may be right — a know-skill is a specialisation
  the player writes — but it should be chosen rather than discovered.
* **The columns are not free.** The widest corpus file carries 61 columns and the import template
  takes 11, so 50 of them would be dropped: the corpus spent those columns on the mechanical payload
  the sheet would want, which is the argument for extending the template rather than shrinking the
  corpus.
* **Left open:** whether `subStrains`, `reputations` and `motivations` get their vocabulary from the
  corpus at all, or from the packs (the shipped `Ep2Entry.CATEGORY_CHOICES` already reserves `rep`),
  and whether the corpus arrives as its own design pack or feeding the official one.

*Measured with `manage.py measure_corpus_coverage --corpus /path/to/ep2e-compendium`, 2026-12-14.*


## 11. Brief — the corpus lane's import (D75, 2026-12-14)

§10 measured the corpus. This is what building it means, and the one thing that has to be decided before
any of it runs.

### 11.1 What exists (verified 2026-12-14)

* **The door is already built, and it refuses the corpus as it stands.** `manage.py import_ep2_csv --file
  entries.csv --pack <slug> --user <name>` reads one file through `services/ep2_csv_service.py`, which
  names eleven columns (`CSV_COLUMNS`) and treats **any other column as an error**: `"Unknown column(s).
  Expected: …"`. Every corpus file carries nine columns the lane does not know
  (`long_description`, `source`, `page`, `editor_note`, …), so today every one of them is refused outright.
* **The corpus is otherwise already this template.** Its `SCHEMA.md` says the first fifteen columns are
  shared and fixed, and checked against the code, **its first eleven are `CSV_COLUMNS` exactly, in the
  lane's order** -- the lane is missing nothing and the corpus is offering nine columns more. That is what
  makes this lane small: it is a projection, not a mapping of sixty-one columns.
* **The one row write path** is `design_pack_service.create_or_update_custom_entry(user, design_pack, data)`
  behind `ensure_can_edit_design_pack`: owner or staff, official packs refused, `category` checked against
  `VALID_ENTRY_CATEGORIES` (the eighteen `CATEGORY_CHOICES`), `name` required, and an `entry_id` that
  belongs to another pack refused. The bulk door is `import_design_pack_payload(…, target_pack=…)`, capped
  at 500 entries -- the corpus is 1,100 rows, so it is a run of files, not one payload.
* **The category per file is fixed** (one value per file, fifteen values), and `entry_type` is the per-file
  kind. Those are the only two vocabularies in play; §10.1 already counted what the design side's types do
  (71% land in a choice by camelCase→snake_case alone).

### 11.2 What the slice builds

**`manage.py import_ep2_csv --corpus <dir> --pack <slug> --user <name>`**, extending the existing command
rather than adding a second one: the file door stays exactly as it is, and the corpus door reads the
directory, projects each file onto `CSV_COLUMNS`, and feeds the same service. Plus:

* **the category map**, one table with three verdicts -- accepted as-is (`gear`, `morph`, `trait`,
  `sleight`, `skill`), mapped (`disorder` → `trait`, `ware-package` → `gear`, `gear-pack` → `gear`), and
  **refused** (`background`, `career`, `faction`, `aptitude-template` -- lifepath vocabulary that is
  not a sheet line -- and `psi-substrain`, `rep-network`, `interest`, the three collections below).
  *(Corrected 2026-12-14, marked wrong here rather than edited away: this list refused `disorder`
  and never mentioned `ware-package` or `gear-pack`. The map takes those three, so §10.1's 148
  refusals are 76 refusals and 72 mapped rows. The corpus's own `entry_type` rides through
  unchanged, so a mapped row still says what it is. See §12.2.)*;
* **a dry run by default** (the lane's own convention), whose refusal report counts the rows it would
  refuse, per file, rather than swallowing them;
* nothing else. No second writer, no new table, no fixture written into the repo.

### 11.3 What has to be decided first, and it is not a code question

**The licence.** The corpus's own `ATTRIBUTION.md` is explicit: the books it is adapted from are
**CC BY-NC-SA 4.0** -- noncommercial only, attribution to Posthuman Studios required, and derivatives
shared under the same licence. Importing it puts book text into this site's database and shows it to
readers, which is exactly the act that licence governs. `AGENTS.md` rule 4 asks for a stated licensing
decision before licensed material is committed; this is the same question one step earlier -- before it is
*served*. It is the user's to answer, and it is the reason this brief builds a dry run first.

**Which pack.** Its own, recommended: the corpus is a third-party source, its provenance should be visible
in the pack it lands in, and `is_official` is written only by migrations and canonical definitions -- an
import into the official pack would produce a pack `can_edit_design_pack` then refuses to everybody.
*(Verified 2026-12-14: all four shipped packs are official, so there is no official pack this import
could go into without changing the permission rule. The corpus's pack is its own, and its slug wants
to be short -- see §12.3.)*

**Three collections stay unmapped** (`subStrains`, `reputations`, `motivations`): the corpus's categories
for them are refused by the model, and widening `CATEGORY_CHOICES` to take `rep-network`/`interest` is not
this slice -- that is the vocabulary question §10.2 left open.

### 11.4 What will pin it

1. **The projection is exact**: a corpus file projected onto `CSV_COLUMNS` yields the lane's eleven, and
   the nine extra columns are dropped rather than passed through as errors (the pin that would have caught
   today's refusal).
2. **The map is total**: every one of the fifteen corpus categories either lands in a `CATEGORY_CHOICES`
   value or is refused **by name**, and the refused set is exactly the ten files §10.1 measured.
   *(Corrected 2026-12-14, marked wrong here rather than edited away: the refused set is **seven**
   files, not ten -- four lifepath and the three collections of §11.3 -- and three more are mapped
   rather than refused. See §12.2.)*
3. **A dry run writes nothing**: row counts of `Ep2Entry` and `DesignPack` before and after, as §10's own
   command pinned.
4. **A re-run updates in place**: the same corpus twice leaves one entry per key, not two.
5. **The outcome the lane exists for**: after an import, a sheet line whose reference names an imported
   key resolves -- `resolve_entry` answers, the sheet shows the name, and `check_sheet_rows` reports no
   unresolved reference for it. That is the user-visible promise, and the reason the lane is worth the
   licence question.
   *(Corrected 2026-12-14, marked wrong here rather than edited away: a corpus key is a slug and a
   sheet's design references are MeshNet uids, and nothing reads a compendium entry by name, so an
   import does **not** make a design nameable on a sheet. What it reaches is the readers that ask
   the compendium by category -- `get_sheet_morph_choices()` among them. See §12.4.)*

### 11.5 Non-goals

Widening `CATEGORY_CHOICES`; committing any corpus file, or a fixture derived from one, into the repo; a
web door for the corpus (the JSON upload already exists for a pack, and a corpus import is an operator's
run); the 50 dropped columns as payload (that is the template-extension question §10.2 named); and
`knowSkill` coverage (285 designs at 2% -- a know-skill stays a note, chosen rather than discovered).

## 12. The corpus lane's import, as built (2026-12-14)

The door exists and the corpus has been read against it. Nothing was imported: the licence question in
§11.3 is still open, and a dry run writes nothing, which is how this was checked.

### 12.1 What was built

| file | |
|---|---|
| `services/ep2_corpus_service.py` | **new** -- `read_corpus` (the one reader), `CATEGORY_MAP`, `REFUSED_CATEGORIES`, `project_file` / `project_corpus` |
| `services/ep2_csv_service.py` | `import_rows(user, pack, rows)` is the writer; `import_csv` is it with the text parsed first |
| `management/commands/import_ep2_csv.py` | `--corpus <dir>` beside `--file` (exactly one of the two), the same `--dry-run` / `--create-only` flags, and a report of what the map refused |
| `management/commands/measure_corpus_coverage.py` | its private reader is gone; it reads through the service, so a measurement and an import cannot disagree about what the corpus contains |
| `test_corpus_import.py` | **new** -- twelve pins |

### 12.2 The map, measured against the real corpus

`manage.py import_ep2_csv --corpus <dir> --pack <slug> --user <name> --dry-run` against
`ep2e-compendium`, 2026-12-14: **15 files, 1,024 rows taken, 76 refused**, and the refusals are the
seven categories §11.3 names -- four lifepath files (47 rows) and the three collections it left open
(29 rows). Nothing was written: the dev database's pack, entry and user counts were the same before and
after.

**§11.2's verdict list was wrong, and is corrected in place above.** It refused `disorder` and never
mentioned `ware-package` or `gear-pack`. The map takes those three -- a disorder is a trait a character
carries, a pack of gear is gear -- so §10.1's 148 refusals are 76 refusals and 72 mapped rows. The
corpus's own `entry_type` rides through unchanged, so a mapped row still says what it is.

### 12.3 The key's length is the pack slug's business

The lane's entry id is `<pack slug>:<key>` (`_prepare_row`), and an id may be 64 characters. With a
15-character pack slug that leaves 48 for the key, and one corpus key does not fit:
`high-explosive-armor-piercing-heap-seeker-grenade`. With a six-character slug all 1,024 fit. The
pack's name is therefore a decision with a consequence, and it is one more reason the pack is the
user's to choose.

### 12.4 What the import reaches, and what it does not

**It does not make a design nameable on a sheet.** §10.1 said the corpus and the shipped designs join
by *name*, because a corpus key is a slug and a MeshNet key is a short id; and nothing in the code
reads a compendium entry by name -- `resolve_entries` asks by `entry_id`, and the renderer names a
design from the document's packs or from the shipped designs. So the 51% coverage §10 measured is not
reachable through a sheet's naming path, and §11.4's fifth pin said otherwise. It is corrected in
place above.

**What it does reach is the readers that already ask the compendium by category** --
`get_sheet_morph_choices()` among them, which is how the corpus's 146 morphs would reach character
creation. That is the lane's user-visible payoff as it stands, and it is a smaller claim than §11.4.5
made.

### 12.5 Pins

Twelve, in `test_corpus_import.py`: the projection keeps the lane's eleven columns and drops the rest;
a mapped row keeps its own `entry_type`; the map is total over the fifteen categories the corpus
declares; a refused category is counted with its reason rather than dropped; the reader keeps the files
that carry names; the door imports every file and names what it refused; a dry run writes nothing; a
re-run updates in place; exactly one door is required; an imported key resolves for the id the lane
gives it and for a uid built on it; an imported morph reaches the sheet's morph choices; and the two
doors agree row for row.

### 12.6 Still open

The licence (CC BY-NC-SA 4.0 -- noncommercial, attribution, share-alike) and the pack, which is the
corpus's own, in a short slug. Nothing is imported until the first is answered.

## 13. The corpus imported (2026-12-14)

The licence question in section 11.3 is answered, and the corpus is in the dev database.

> **The user, 2026-12-14**, on the licence: "Site is noncommercial - and we allready attribute the
> posthuman license in lots of places/pages". On the pack: "This should be an official pack - so
> once confirmed, we should migrate it under the book pack it's part of."

So the import ran, and what is in the database today is **not** where it is meant to end up. It is
in the `corpus` pack because the door refuses official packs (`can_edit_design_pack` can edit a
custom pack and refuses an official one), and the migration the user asked for -- entries under the
official book pack each row belongs to -- is still to come.

### 13.1 What landed

`manage.py import_ep2_csv --corpus <dir> --pack corpus --user ari_check` against the local
`ep2e-compendium` checkout: **1,024 new, 0 updated**, and the 76 refused rows refused by name (the
four lifepath files and the three collections section 11.3 left open). In the pack:

| category | rows | |
|---|---|---|
| gear | 596 | the corpus's 544 gear, plus 35 ware packages and 17 gear packs, mapped |
| trait | 196 | the corpus's 176 traits, plus 20 disorders, mapped |
| morph | 146 | |
| sleight | 64 | |
| skill | 22 | |

The arithmetic is the map's, checked: 596 + 196 + 146 + 64 + 22 = 1,024.

**The morph choices reach character creation.** `get_sheet_morph_choices()` offers 141 of them --
the corpus's 146 morphs, less the 5 that are `is_storyteller_only` (Character Options' limited
editions, p. 144-145), which that reader withholds on purpose. The corpus's `storyteller_only`
column rides through the projection, so the filter is the corpus's own statement rather than the
reader's guess.

**A mapped row still says what it is.** "Alien Behavior Disorder" is stored with
`category="trait"` and `entry_type="disorder"`, because the map changes the column the model
checks and leaves the column that says what the row is.

**Each row carries its own attribution**: `reference` names the book and page it came from
("Eclipse Phase Second Edition p. 350"), and the pack's description carries the licence notice.

### 13.2 Where it is not

* **It is in the dev database, not in production.** The production server has not been touched,
  and the corpus's CSVs are not in this repository -- a deployment needs the import run, not a
  fixture.
* **It is in its own pack, not under the official book packs.** All four shipped packs are
  official, and an official pack is refused to `can_edit_design_pack`, so the door could not write
  there. The migration the user asked for is the next slice, and it has to say which official pack
  each book's rows belong to: the corpus is 818 rows *Eclipse Phase Second Edition*, 271
  *Character Options*, 8 *Multiplicity and Synthesis* and 3 *Flexbot Confidential*, and only the
  first two have a shipped pack to land in.
* **Nothing reads a compendium entry by name** (section 12.4), so the 51% coverage section 10
  measured is still not reachable through a sheet's naming path.

### 13.3 What checks it

The twelve pins in `test_corpus_import.py` (section 12.5) and the import's own counts: 1,024 rows,
the category split above, and the dev database's entry count before and after. The attribution is
carried in `spacemarches/fixtures/ATTRIBUTION.md` and on the site's own attribution card.

## 14. Brief -- the corpus under the official book packs (D76, 2026-12-14)

> **The user, 2026-12-14:** "This should be an official pack - so once confirmed, we should
> migrate it under the book pack it's part of."

Section 13 is the confirmation: 1,024 rows are in the dev database. This brief is the migration, and
it has three decisions that are not code.

### 14.1 What the migration has to move

The corpus is four books, and a pack here is a book:

| book | rows imported | target |
|---|---|---|
| Eclipse Phase Second Edition | 743 | `ep-crb` |
| Eclipse Phase Character Options | 271 | `ep-copt` |
| Eclipse Phase Multiplicity and Synthesis | 7 | **new** official pack |
| Eclipse Phase Flexbot Confidential | 3 | **new** official pack |

743 + 271 + 7 + 3 = 1,024. The two small books have no shipped pack to land in -- `ep-crb`,
`ep-copt`, `ep-crb-storyteller` and `spacemarches` are the four -- and `is_official` is written only
by migrations and canonical definitions, so a new official pack is a migration's work.

### 14.2 What it has to fix on the way

**The entry ids.** An entry's id is `<its pack>:<key>`, so the imported rows carry `corpus:<key>`
and the moved rows must carry `<target pack>:<key>`. Nothing references them yet -- the dev
database holds no sheet -- so this is the cheap moment to do it. *Decided by inference from the
user's sentence: "migrate it under the book pack" means the id follows the pack.*

**The `pack` field is the wrong vocabulary.** The corpus's `pack` column is a book's *section*
(`active-skills`, `aircraft` -- 91 distinct values), and it landed in `Ep2Entry.pack`, which the
read side uses as a *pack label* (`format_pack_label`, and `get_sheet_morph_choices`'s fallback).
The migration sets that field to the target pack's label and moves the section into the entry's
`system` payload, where a free-form fact belongs.
*(Corrected 2026-12-14, marked wrong here rather than edited away: it is not the wrong vocabulary.
The shipped entries' `pack` field holds the same thing -- `firearm-ammo`, `traits`, `substances`,
`physical-augmentations` -- so the corpus's values are the app's own and the field is left exactly
as it is. See section 15.3.)*

**The attribution.** The `corpus` pack's description carries the licence notice, and it has to
travel: the migration appends the notice to each target pack's description, or the entries lose
their provenance with the pack. Each row's own `reference` -- book and page -- travels with the row
anyway.

**The `corpus` pack.** It is emptied and deleted. It was never meant to be a pack: it is the
landing place the door could reach, because an official pack is refused to `can_edit_design_pack`.

### 14.3 The three decisions

1. **The transport to production.** The corpus's CSVs are not in this repository, and the
   production server has not been touched. Three ways: **(a)** a committed fixture of the 1,024
   rows plus a seeding command -- the repo's own pattern for the shipped compendium, and the only
   one that needs nothing on the server but the code; **(b)** an operator's run of the import on
   the server with the corpus's CSVs placed there -- no licensed text in the repository, but every
   deployment needs the run; **(c)** the corpus stays on the development machine and the site keeps
   the shipped compendium. *Recommended: (a)* -- the licence permits redistribution
   noncommercially with attribution, the fixture carries the notice, and the repo already ships
   compendium data this way.
2. **One pack per book, or one for the two small ones.** Eleven rows in two books. A pack is a
   book here, so two packs; one shared pack is fewer moving parts and a pack that is not a book.
   *Recommended: one per book*, because every other pack in the app is a book and a reader of the
   compendium asks which book a thing came from.
3. **What happens to the three Flexbot rows.** A confidential book, three rows, none marked
   Storyteller-only in the corpus's own column. Publishing a GM supplement's content to
   non-Storyteller readers is a question the licence's noncommercial term does not answer.
   *Recommended: the new Flexbot pack is Storyteller-only* (`is_storyteller_only`), which is what
   the app already has for such material (`ep-crb-storyteller`) and what the corpus's own column
   would have said had it marked them.

### 14.4 What will pin it

1. every corpus row is in the pack for its book (743 / 271 / 7 / 3), and none is left behind;
2. every moved entry's id is `<target pack>:<key>`, and no two entries share one;
3. `resolve_entry("ep-crb:flying-car")` answers, and the answer's name is the row's name;
4. the morph choices still offer the corpus's 141 non-Storyteller morphs, now with uids carrying
   `ep-crb` or `ep-copt`;
5. the `corpus` pack is gone, and each target pack's description carries the licence notice;
6. the migration is idempotent: a second run writes nothing.

### 14.5 Non-goals

Touching production (`production-readiness` is release-only, and the transport is decision 1
above); re-keying anything the shipped compendium already has; the name-based join (section 12.4),
which would make the corpus reach a sheet's naming path and is a different slice; and the fifty
dropped columns (section 10.2's template question).

## 15. The corpus under the book packs, as built (2026-12-14)

> **The user, 2026-12-14.** On the transport: "1 + the framework for user submitted
> documents/updates/corrections/etc should be sufficient." On the packs: "One pack per book." On the
> confidential book's rows: "GM Supplements should be public - for the most part, I expect
> 'storyteller only' will be for *spacemarches* secrets - not 'secrets' for eclipse phase setting.
> (Which are public secrets in the source material - that we want to provide with no barriers)"

So: one pack per book, the Flexbot rows public, and the transport is a committed fixture and a
seeding command -- with the submission framework left as the way a user's correction reaches the
compendium.

### 15.1 What was built

| file | |
|---|---|
| `models.py` | two tiers (`mult`, `flexbot`): the tier vocabulary is the app's book vocabulary, and two books had none |
| `migrations/0046_designpack_corpus_book_tiers.py` | those tiers |
| `migrations/0047_move_corpus_entries_under_the_book_packs.py` | the move -- by book, re-keyed, the landing pack deleted |
| `test_corpus_migration.py` | **new** -- nine pins |

### 15.2 What it did to the dev database

743 rows in `ep-crb`, 271 in `ep-copt`, 7 in `ep-mult`, 3 in `ep-flexbot`; the `corpus` pack gone;
1,024 rows in all, none lost. `resolve_entry("ep-crb:flying-car")` answers "Flying Car".

**The morph choices went from 141 to 146.** The corpus had marked five Character Options
limited-edition morphs `storyteller_only`, and the migration clears those flags, because
"storyteller only" in this app means a Spacemarches secret and not a secret in the setting -- the
setting's secrets are public and are given with no barriers. The five are offered to players now,
which is the point of the rule rather than a side effect of it.

**The ids follow the pack.** `corpus:flying-car` is now `ep-crb:flying-car`. Nothing referenced
them -- the dev database holds no sheet -- so this was the cheap moment, as section 14.2 said it
would be.

### 15.3 Two corrections to section 14, marked in place

**The `pack` field was not the wrong vocabulary.** Section 14.2 said the corpus's `pack` column was
"a book's section" sitting in a field the read side treats as a pack label, and proposed moving it
to `system`. Checked against the shipped fixture, the shipped entries' `pack` field holds the same
thing: `firearm-ammo`, `traits`, `substances`, `physical-augmentations`. The corpus's vocabulary is
the app's vocabulary. The field is left exactly as it is, and the migration changes nothing about
it.

**A collision check that could not see half the table.** The migration takes every id outside the
landing pack as "already taken". `exclude(design_pack=corpus)` does not include rows whose pack is
null -- SQL's NOT on a null comparison keeps them out of the result -- so an id already held by a
packless row was not seen as taken, and the moved row would have taken it. The ids are now taken
from every row except the ones being moved.

### 15.4 Where the submission framework fits

The transport decision leaves the corpus's *corrections* to the user-submission rail (section 52's
flow, D36a-c), and that rail writes through the CSV lane's writers. **The rail cannot write into an
official pack**: `can_edit_design_pack` refuses one, which is the same rule that made the landing
pack necessary in the first place. So a correction to a corpus row, made by a user, lands in a
custom pack -- and something has to move it into the official pack it belongs to. That is the
promotion verb, and its subject is settled: **a sheet's custom line gaining an entry**. It is the
next slice, and this is the requirement it inherits: an official pack needs a door for a user's
correction, and the rail is already the door for the submission itself.

### 15.5 Pins

Nine, in `test_corpus_migration.py`: every row lands in the pack for its book; the new packs are
official and public, and the two small books are different tiers; the ids follow the pack and the
old ids are gone; an id already taken is not stolen; the Storyteller flags are cleared; the `pack`
field is left alone; the landing pack goes and the notice travels to all four target packs; a row
with no book stays where it is and keeps the pack alive; and a second run writes nothing.

## 16. The corpus lane, measured again (2026-12-16, reads only)

**What changed was the premise, not the data.** Section 10 called this compendium a corpus "found on this
box", and `docs/mesh-app.md` §75.2 went further and treated the Armok datafiles as absent. Ari, 2026-12-16:
*"The CSV's in C:\Users\ariwi\Projects\ep2e-compendium *is* the first set of datafiles from armok."* The set
has been in the checkout, and imported by D76, the whole time; what was wrong was calling the path unknown.
Corrected in place in `docs/mesh-app.md` §75.2 and §76.4.

**Measured with `manage.py measure_corpus_coverage --corpus C:/Users/ariwi/Projects/ep2e-compendium`:**

- 15 files, 1,100 rows.
- **148 rows (13%) would be refused outright** by `Ep2Entry.CATEGORY_CHOICES` — *but see §16.1: this is the
  instrument's raw vocabulary check, and the importing lane maps three of these words onto the model's*:
  ware-packages 35, disorders
  20, gear-packs 17, factions 16, interests 16, careers 14, backgrounds 10, aptitude-templates 7,
  rep-networks 7, psi-substrains 6.
- Of the 840 designs the vendored MeshNet packs name: **corpus 434 (51%), shipped fixture 284 (33%),
  neither 378**.
- **Three of the nine collections a document names have 0 shipped rows and a refused corpus file**:
  `subStrains` (psi-substrains), `reputations` (rep-networks), `motivations` (interests).
- 600 of 840 designs (71%) land in `CATEGORY_CHOICES` by case alone; the rest need a hand decision.

**The dev database, measured the same day.** 2,906 `Ep2Entry` rows across 112 packs. Of the corpus's own
packs, seven have no `Ep2Entry` row at all — aptitude-templates (7), backgrounds (10), careers (14), factions
(16), interests (16), psi-substrains (6), rep-networks (7) — **76 rows with no destination**. They are the
lifepath generator's material, and `seed_lifepath_data` reads
`spacemarches/fixtures/ep2e_lifepath_tables.json` rather than these CSVs; that fixture is unseeded in the dev
database, where `LifepathTable`, `LifepathEntry` and `LifepathSession` are all 0 rows.

**So the first Armok set is not a coverage problem, it is two decisions:** whether `CATEGORY_CHOICES` widens
by the ten categories the corpus needs (148 rows), and whether the lifepath tables are generated from these
CSVs or seeded from the fixture (76 rows, seven packs). Neither is in the link lane that D85–D87 finished.

> **Both of those decisions are withdrawn, 2026-12-16.** Ari scoped the lifepath material to its own pass, and
> checking the first decision showed the lane had already answered it — three of the words are mapped on the
> way in and are in the database. See §16.1, which states what was wrong and how.


### 16.1 Corrected the same day, twice over

> **Three of the claims below were withdrawn by their author on 2026-12-16 — §16.2 names each one. They are kept as written, because the assumption, not the arithmetic, is what went wrong.**

Ari scoped the lifepath question on 2026-12-16, verbatim:

> Lifepath material will get it's own pass (as lifepath comes from Character options, not core 2e - core 2e
> holds everything for pointbuy)

That settles §16's second decision by deferral. It also sent me back to check the first one, and both of
§16's numbers were wrong in the same way §75.2 was wrong: **an instrument's verdict is not the system's
behaviour.**

**The 148 "refused" rows are a vocabulary verdict, not an import outcome.** `measure_corpus_coverage` checks
each CSV's declared `category` against `Ep2Entry.CATEGORY_CHOICES` directly, and the lane that actually
imports does something the instrument does not: `ep2_corpus_service.CATEGORY_MAP` folds three of those words
onto the model's — `disorder` → `trait`, `ware-package` → `gear`, `gear-pack` → `gear` — and each keeps its
own `entry_type`, so a mapped row still says what it is. Verified against the dev database by name: all 35
ware-package rows are present as `gear`, all 17 gear-pack rows as `gear`, and the 20 disorder names as
`trait`. So **72 of §16's 148 are already imported, and no category needs widening for core 2e.**

*Withdrawn 2026-12-16 (§16.2): two categories do — `aptitude_template` and `psi_substrain`.*

**The seven refused words are refused on purpose.** `ep2_corpus_service.REFUSED_CATEGORIES` names each one
with its reason: the four lifepath words (`background`, `career`, `faction`, `aptitude-template`) as "lifepath
material, never a sheet line", and the three the §10.2 vocabulary question left open (`psi-substrain`,
`rep-network`, `interest`) as that question. §10.2 had already said that widening `CATEGORY_CHOICES` for them
"would make lifepath material into sheet lines" — the answer was in the lane before I asked it again.

*Withdrawn 2026-12-16 (§16.2): all seven words are core 2e content. The four are already in as `skill_pack` rows the sheet reads, and the reasons recorded in `REFUSED_CATEGORIES` are untrue of the rows.*

**The "76 rows with no destination" was not a valid join.** It came from comparing each CSV's `source_book`
column with `Ep2Entry.pack`, and several of those files carry an empty or category-shaped `source_book`, so
the comparison grouped rows under a string that is not a pack at all. Fallen out, that claim is: the lane
refuses those seven categories deliberately, and a name join cannot settle where they should go — several of
those names already exist in the database under other categories (`backgrounds`, `careers` and `interests`
land on `skill_pack` rows), which is exactly why a name is not an identity here.

**What is left of §16, then.** The measurements stand (15 files, 1,100 rows; the coverage split of the 840
designs; the three collections with no shipped rows). The two decisions do not: there is **nothing to widen
for core 2e**, and the lifepath material is deferred to its own pass, sourced from Character options rather
than the core book. The lane that will do it should start from `REFUSED_CATEGORIES`, which already says what
each word is and why it is not a sheet line.

*Withdrawn 2026-12-16 (§16.2): it should not. That dict says something untrue of all seven words; the lifepath pass starts from the lifepath tables, which are Character options material.*

### 16.2 Three claims of 16.1 withdrawn by their author (2026-12-16)

Ari, reading §16.1, verbatim:

> You have stripped out real content (psi-substrains, for asyncs) from the core book via an assuption

and, asked which of the seven words the lane refuses are core-book content:

> RE: https://eclipsephase.github.io/en/ all of those are are core 2e content. Character options has
> Lifepath (events, random tables, etc) but the infrastructure is build in core 2e

All seven are core 2e content. So the lane's reasons for refusing them describe something that is not
true of the rows, and three claims above go with them.

**Withdrawn: "no category needs widening for core 2e" (§16.1).** Two do. `aptitude_template` and
`psi_substrain` are categories as of D88 (§17). The other five words need no new category, but not for
the reason recorded above.

**Withdrawn: "The seven refused words are refused on purpose" (§16.1)**, and with it the reading that
§10.2's "would make lifepath material into sheet lines" had answered the question in advance. What each
word actually costs, measured by name against the dev database:

| corpus word | rows | in the dev database today | what the refusal cost |
|---|---|---|---|
| `background` | 10 | `skill_pack` 10, `system.skillPackType = "background"` | nothing |
| `career` | 14 | `skill_pack` 14, `skillPackType = "career"` | nothing |
| `faction` | 16 | `skill_pack` 16, `skillPackType = "faction"` | nothing |
| `interest` | 16 | `skill_pack` 16, `skillPackType = "interest"` | nothing |
| `rep-network` | 7 | `rep` 7, keyed by code (`@-rep` … `x-rep`), not by name | the human names |
| `psi-substrain` | 6 | 5 present twice — `psi` rows (`source="bubz-ep2e"`, pack `psi-sub-strains`) and `exovirusSubstrain` rows (`source="meshnet"`, pack `ep-crb`) | "The Swarm", and no sub-strain kind |
| `aptitude-template` | 7 | none at all | all seven rows |

The four `skill_pack` groups are not a name collision. `get_sheet_skill_pack_choices()`
(`spacemarches/services/character_sync_service.py:49`) filters `Ep2Entry.objects.filter(category=
"skill_pack")` and groups by `system.skillPackType` into exactly **background / career / interest /
faction**, and those 56 rows carry the corpus's names and page numbers (`ep2e-core` pp. 38–42). The
same content, through the other door: which is why refusing the corpus's four files cost no content.

**Withdrawn: "the lane that will do it should start from `REFUSED_CATEGORIES`" (§16.1).** It should
not. For all seven words that dict says something untrue of the rows, and the lifepath pass starts
from the lifepath *tables*, which are Character options material, not from this lane.

**One more instrument gap, found measuring this.** `measure_corpus_coverage` reads two files —
`meshnet-pack-designs.json` for the designs the vendored packs offer, `ep2_entries.json` for what is
"shipped" — and never the table, as its own docstring says (names are the join, and "a MeshNet key is a
short id … different namespaces"). So its line "only the corpus backs: exovirusSubstrain 5" does not
mean the database lacks them: five rows carry `entry_type="exovirusSubstrain"`, `source="meshnet"`,
`pack="ep-crb"`. A design the site's own seeding wrote is invisible to the instrument's "shipped"
column. Fourth time in this project: read the code that produced the number.

## 17. Brief -- the seven words the lane refused (D88, 2026-12-16)

§16.2 says what the refusals cost. This is the slice that pays them back, on Ari's three answers of
2026-12-16.

### 17.1 The three decisions, verbatim

Asked what the corpus's four pack-shaped files should do, Ari answered **"Merge onto the existing
rows"**. Asked where the genuinely missing kinds should live: **"Their own categories"**. Asked what
should happen to the rep networks' names: **"Import as 7 seperate rows- with an ote that we will
re:review during the Rep pass (integrating into the site, more than onto the character sheet)"**.

Against §16.2's table that is three different jobs, not one:

- **four that are already in** (`background`, `career`, `faction`, `interest`) — bring the corpus's copy
  *onto* the row that is already there, because that row is what the sheet reads;
- **two that are not** (`aptitude-template`, `psi-substrain`) — a category each;
- **one that is in under a code** (`rep-network`) — its own rows and the names, with the Rep pass to
  reconcile the pair later.

### 17.2 What the lane has to learn

**It drops every extra column the corpus carries.** `project_file` keeps the lane's eleven
`CSV_COLUMNS` and drops the rest, deliberately: §11.1 refuses unknown columns rather than passing them
on. So nothing has ever carried the corpus's `skills` string, a sub-strain's `free_sleight_keys` /
`negative_trait_keys`, an aptitude template's six aptitudes, or a rep network's `rep_code`. D88 names
the columns it will carry and puts them in `system`, the JSON field `Ep2Entry` already keeps
`wareType`, `complexity` and `skillPackType` in.

**The four pack words keep their existing home.** The category the sheet reads is `skill_pack`, with
the slot in `system.skillPackType` (`"background"`, `"career"`, `"interest"`, `"faction"`), because
that is what `get_sheet_skill_pack_choices()` filters and groups on. So `CATEGORY_MAP` gains those four
words → `skill_pack`, and the projection writes the slot marker with them.

**A merge cannot be derived; it has to be resolved.** The existing rows' `entry_id`s are MeshNet's
Foundry ids (`ep-crb:skillPack:1j8A45u7QK8t3WKv`), not the corpus's slugs (`ep-crb:colonist`), so the
two namespaces never meet on identity. The rule D88 proposes: for a merged word, resolve the existing
row by **(category, name, `system.skillPackType`)**; when one is found, adopt its `entry_id` so the
writer's existing update path applies (`is_update` is literally `existing is not None` —
`design_pack_service.py:322`); when none is found, create it — which is a real content gap and should
be readable as one rather than as a duplicate.

**`REFUSED_CATEGORIES` empties; the default refusal stays.** A corpus that grows a word the model
neither has nor maps is still refused at the door, `_NOT_A_CATEGORY`, which is the behaviour §10.1
asked for. What goes is the seven-word dict and its wrong reasons.

**A sub-strain's five rows move; the corpus's six merge onto them.** The `exovirusSubstrain` rows
(`source="meshnet"`, pack `ep-crb`) become `psi_substrain` and the corpus's file merges by name onto
them, so "The Swarm" is the one row six-against-five adds. The second set of five (`psi` rows,
`source="bubz-ep2e"`) is a provenance question, not a merge (17.5.1).

**Rep networks arrive beside their codes, not on top of them.** Seven corpus rows of category `rep`,
`entry_type="rep-network"`, carrying their names and `rep_code`; the seven code rows stay. Fourteen
`rep` rows in the dev database afterwards is the deliberate state until the Rep pass — recorded here
so the number is not discovered as a surprise later.

### 17.3 What will pin it

- **The vocabulary**: both new words are in `Ep2Entry.CATEGORY_CHOICES` and therefore in
  `VALID_ENTRY_CATEGORIES`, which both doors read (`design_pack_service.py:23`).
- **The map**: each of the seven words resolves to a category; `REFUSED_CATEGORIES` is empty; a word
  nobody has heard of (`quantum-wombat`) is still refused with `_NOT_A_CATEGORY`.
- **The merge is idempotent**: importing the four corpus files twice leaves the `skill_pack` count
  where it was and reports nothing created. This is the pin that catches the failure that matters here
  — a second Colonist rather than an updated one.
- **The slot rides**: an imported background row carries `system.skillPackType == "background"`, and
  `get_sheet_skill_pack_choices()["background"]` offers it once.
- **The carried columns**: a background row's `system` holds the corpus's `skills`; a sub-strain's its
  `free_sleight_keys` and `negative_trait_keys`; an aptitude template's its six aptitudes; a rep row's
  its `rep_code`.
- **The rep pair**: fourteen `rep` rows, the corpus's seven named, and the Rep-pass note in the trail.
- **Non-vacuity**: revert the map for the four words and a pin fails; revert resolve-by-name and the
  duplicate pin fails; drop the slot marker and the pack-choice pin fails.

### 17.4 What D88 does not do

- **The sub-strain's grant on the sheet.** Ari answered that one *"Like a recursive bundle (re: our
  design motif)"* — a sub-strain eventually fills a free sleight and requires negative traits out of its
  keys. That is D89. D88 gets the row in with its keys intact and stops.
- **The Rep pass**, the bubz `psi` set, the lifepath tables (Character options), and any production
  data move (17.5.3).
- **No loosening of the file door**: the extra columns D88 carries are named, not "whatever the file
  has".

### 17.5 What this brief leaves to Ari

1. **Which set is the sub-strain**: the five `meshnet` `exovirusSubstrain` rows (the vendored packs'
  own designs), the five `bubz-ep2e` `psi` rows, or one merged set.
2. **The two labels**: "Psi Sub-strain" and "Aptitude Template" are proposed; both are display copy.
3. **How the five rows move on production**: a management command (repeatable, runs wherever the
   seeding runs) or a data migration. The repo's content has always been written by commands, so D88
   proposes the command.
### 17.6 As built -- D88 (2026-12-16)

| file | |
|---|---|
| `models.py` | `CATEGORY_APTITUDE_TEMPLATE`, `CATEGORY_EXOVIRUS_SUBSTRAIN`, and `category` widened to 32 characters -- a choice the field cannot hold is not a choice |
| `migrations/0049_ep2_aptitude_template_and_exovirus_substrain.py` | those two choices, and nothing else |
| `services/ep2_corpus_service.py` | `CATEGORY_MAP` takes all seven words; `REFUSED_CATEGORIES` is empty; `SKILL_PACK_SLOTS` writes the slot the sheet groups on; the corpus's own columns travel as `_corpus_bin` instead of being dropped |
| `services/ep2_csv_service.py` | `_system_extra` / `_corpus_bin` land in `system`; `adopt_existing_identity`, `MERGE_BY_NAME`, `MERGE_KEEPS_BLANK` |
| `management/commands/reclassify_ep2_entries.py` | **new** -- a stated rule, report-only without `--apply` |
| `management/commands/import_ep2_csv.py` | the corpus line prints even when nothing is refused |
| `management/commands/measure_corpus_coverage.py` | the refusal verdict asks `mapped_category`, not `CATEGORY_CHOICES` |
| `test_corpus_categories.py` | **new** -- 15 pins |
| `test_reclassify_ep2_entries.py` | **new** -- 5 pins |
| `test_corpus_import.py`, `test_corpus_coverage.py` | four pins revised in place, each saying what it used to assert |

**What it did to the dev database.** Five rows moved: `special` 10 -> 5, `exovirus_substrain` 0 -> 5,
2,906 rows and 6 design packs before and after. The four pack families' 56 `skill_pack` rows are
untouched, as are the seven `rep` rows keyed by code. **Nothing carries a `system["corpus"]` bin yet**,
because nothing has been imported through the lane since it learned to carry one.

**What the door refuses, and why it matters.** The corpus import cannot write the corpus's rows into an
official book pack: `can_edit_design_pack` (`services/design_pack_service.py`) returns False for
`pack.is_official` for every account, staff included. Section 15.1 is why the corpus is in the tree at
all -- `0047_move_corpus_entries_under_the_book_packs`, a data migration. So D88 is complete as a lane
and **the three families are not in the tree**: the seven aptitude templates, the seven rep names, and
the sub-strain grants still have no route in. That route is section 15's transport (the committed
fixture and `seed_ep2_data`), a second 0047-style migration, or the official-pack door section 15.4
leaves for the promotion verb -- and it is the one decision this slice could not take for itself.

**A merge is scoped to one pack, deliberately.** `adopt_existing_identity` filters by design pack. The
reason is the permission rule, not taste: `entry_id` is globally unique and the writer's update path
does not touch `design_pack`, so an import into an editable pack could otherwise rewrite a row in an
official one -- under a permission check that was asked of the wrong pack. Cross-pack merging is
therefore a door question first and a matching question second.

**Pins.** 20 new (15 + 5) and four revised. Suite **2137** (2116 + 21), parallel 80.0s / serial 802.9s,
`Throttled` 2, skipped 1, expected failures 1, `makemigrations --check` clean.

**Non-vacuity, three ways.** Unmap the four pack words and 10 pins fail; make `adopt_existing_identity`
return early and 5 fail, including the pin that runs the move and then the import; drop the carried
`system` keys and 4 fail.

**One more thing the bin turned up.** The columns the lane was dropping were not only the seven
families': `ep2e_gear_packs.csv` and `ep2e_ware_packages.csv` carry `contents` and `contents_keys` (a
pack's members -- the bundle motif's own data), `ep2e_traits.csv` carries `triggers` and
`lifepath_d100`, and `ep2e_sleights.csv` carries `action`, `duration` and `infection_mod`. All of them
are carried now, for rows imported from here on; rows already in the tree gain them on their next
import, which nothing has run.
### 17.7 The route, decided (2026-12-16)

Ari's question was how the corpus's rows reach an official book pack, given that the CSV door
refuses one. Ari's answer, verbatim: **"Open the official-pack door."**

So the route is a **policy change**, not a new transport: `can_edit_design_pack` stops refusing
`pack.is_official` for the accounts that hold the table, and the corpus import merges into the
book packs the way it merges into an editable pack -- by `(category, name, slot)`, adopting the
row's existing id.

What that makes possible, and what it does not:

- The seven aptitude templates, the seven rep names and the sub-strain grants get a route in: the
  same import that D88 built, run against `ep-crb` under an account that may write there.
- **It does not put them in the tree by itself.** The route is open; the rows still have to travel.
  That is a slice of its own -- and it is not this one: D89 is the usability layer (section 85).
- The door is **pack-scoped by construction**: an import may not reach across packs, because
  `entry_id` is globally unique and the writer's update path never touches `design_pack`
  (section 17.6). Opening the door does not open cross-pack merging.
- The door's blast radius is the whole design-pack surface, not just the corpus: `can_edit_design_pack`
  gates every edit to an official pack, and widening it changes who may rename a book pack's rows.
  Which accounts get the key is part of the same decision, and it is not taken here.

## 18. Brief -- the official-pack door and the errata case (D90, 2026-12-16)

The route was decided in section 17.7; this is the build. Ari gave the reason with it: *"Especially
since I'm discovering moments in the compendium where we will need nuance/corrections/errata
functionality."* -- and an example, which section 18.3 measures. The naming question he raised in the
same breath is answered where it belongs, in the 2026-12-16 amendment to `docs/play-layer.md` Q19.

### 18.1 What the door is today (measured 2026-12-16)

`can_edit_design_pack` (`design_pack_service.py:182`) has three states, not two:

```
if pack.slug == DesignPack.TIER_SPACEMARCHES:   # "spacemarches"
    return bool(user.is_staff)
if pack.is_official:
    return False                                # the door section 17.7 is about
return pack.owner_id == user.id or bool(user.is_staff)
```

- The project's own pack (`spacemarches`) is **already open to staff**, so "an official pack nobody
  may edit" is not the whole story.
- Every other official pack refuses everyone, staff included.
- An unofficial pack belongs to its owner, or to staff.

The guard sits **before** the write in both write paths: `create_or_update_custom_entry` calls
`ensure_can_edit_design_pack` and only then `persist_custom_entry` (`design_pack_service.py:370`), and
`ep2_csv_service` asks the same question at `:425` and `:439`. The code's answer is consistent. A
third route is not guarded: `Ep2EntryAdmin` (`admin.py:237`) lets a **staff** account edit any row in
any official pack, because Django's admin never asks this question.

### 18.2 What the ask assumes that is not true

The ask assumes the official packs are where the corpus is going. They are already where it is. All
**2,906** rows in the dev database sit in an official pack -- six `DesignPack` rows exist and **all
six are `is_official=True`**:

| source | rows | what it is |
|---|---|---|
| `meshnet` | 840 | the vendored pack export (`seed_meshnet_data`) -- the sheet's only naming oracle |
| `bubz-ep2e` | 1,042 | the vendored book fixture (`seed_ep2_data`) |
| `custom` | 1,024 | **the corpus, and our own curation** |

The 1,024 custom rows were written inside a **0.7-second window on 2026-12-15 03:56**, carry
`created_by = ari_check` -- an account that is **neither staff nor a Storyteller** -- and their
`entry_id`s begin `ep-crb:` 743, `ep-copt:` 271, `ep-mult:` 7, `ep-flexbot:` 3. Their packs were
created at different times (`ep-crb` and `ep-copt` on 2026-12-13, `ep-mult` and `ep-flexbot` on
2026-12-15 04:10, *after* that write), so rows were re-parented by a later step and how they entered
is no longer reconstructible from the code alone.

**What follows for D90.** The door is a **policy about the interface's edit path**, not an integrity
boundary. Opening it changes who may curate; it cannot let in what is already in.

### 18.3 The errata case, measured

Ari's example: the Character Options mental ware **Hypermesh Link** ends differently in *Multiplicity
& Synthesis*:

- CO: *"Hypermesh links act as a VPN (EP2) and function over the mesh (thought lag will disconnect you
  from the group mind)."*
- M&S: *"Forks of the same ego in the same hypermesh automatically merge in real-time (no tests
  necessary) as long as they remain linked."*

In the tree today:

- **The table holds one row.** `ep-copt:hypermesh-link`, `source=custom`, `is_custom=True`,
  `entry_type=ware`, `category=gear`, `reference="Eclipse Phase Character Options p. 128"`, and
  `description` is a one-line summary -- *"Group mind-state, +1 Insight, can use Insight to borrow
  skills."* The long text is not there; `system` carries the structured halves only (`acquisition`,
  `category`, `complexity`, `wareCodes`, `wareType`).
- **The corpus holds the CO printing.** `ep2e_gear.csv` (544 rows, 59 columns) has it at page 128 with
  a **1,830-character** `long_description` that ends in the CO line above.
- **The M&S line has no home.** `ep-mult` exists as a pack with **7 rows**, all sleights (`Conjoin`,
  `Possess`, `Remote Targeting`, `Swarm Aid`, `Swarm Mind`, `Swarm Power`, `Synchroneity`, all at
  p. 14), and every one of their `description` fields is **empty**.
- **Two printings is a shape this catalog already has.** **20 names appear in more than one book
  pack** -- `courier`, `memory artifact`, `mimic` and `rover` in both `ep-copt` and `ep-crb`, and
  fourteen more pairing `ep-crb` with `ep-crb-storyteller` -- and the lookup tells them apart by
  naming each result's pack.

So the missing piece is not a place to put it: the precedent is **a row per printing**, and an errata
line is one more difference between two rows. What is missing is (a) the door to write the second row,
and (b) a way for a row to say *which printing* it is beyond a `reference` string a human typed --
for a reader, for the lookup, and for whatever decides which printing the table in play uses.

### 18.4 What this needs from you

1. **Who holds the key.** Staff only; staff and Storytellers; or a per-pack curator. The alternative
   the code already contains is `owner` -- and all six packs have `owner = None`, so a per-owner rule
   has nobody to name until packs have owners.
2. **The blast radius.** `can_edit_design_pack` gates every edit to an official pack -- renaming a
   book row, changing its category, its points, its storyteller-only flag -- not only the corpus's
   imports.
3. **The errata shape.** A row per printing (the precedent, and it needs no model change), or one row
   carrying per-source text (a new shape on `Ep2Entry`, or a child table).

### 18.5 What I would build, pending those three

With (1) answered as staff and Storytellers and (2) accepted as the blast radius, the change is small
and stays inside the existing vocabulary: widen the `is_official` branch to the same rule the
`spacemarches` branch already uses, keep `owner` as the third state, and make the *report* the point
-- the import and the create/update path should say which pack, which account and what changed,
because the door's risk is a silent rewrite of a book row. The pins are the ones section 17.6's merge
rules already put in place, plus one per account class asking the question directly.

With (3) answered as a row per printing, D90 is the door alone: the second row is data, and the corpus
holds the text for one printing while Ari holds the other. With (3) answered as per-source text, D90
grows a model change and a migration, and the sheet's own reading of "which printing applies" becomes
part of the question -- because a sheet that names `ep-copt:hypermesh-link` has no way to say "the M&S
line applies at this table".

**The naming seam points the same way.** The sheet's namer can name exactly the 840 `meshnet` rows and
none of the 1,042 seeded book rows or the 1,024 corpus rows, so the site cannot name our own curation
(`docs/play-layer.md` Q19, amended 2026-12-16). Both questions resolve the same way: the rows in our
table become the authority for what a design is called and what it says, and the vendored MeshNet
export goes back to being what it is good at -- a pack format to import from and export to.

### 18.6 The decision (2026-12-16)

Ari answered all three, and the third answer is a shape rather than a choice between the two offered:

1. **The naming seam** -- *"Read the table at name time"*. Our rows become the authority for what a
   design is called and what it says; the vendored MeshNet export goes back to being an import and
   export format. Built in D90: `_lookup_design_name_by_uid` asks the bundled packs by key first (so
   nothing that named a design yesterday names it differently today) and then the table **by exact
   `entry_id`**, never by a suffix or a substring -- refusing *that* was right, and treating the
   export as the end of the list was not.
2. **Who holds the door** -- *"Staff and Storytellers"*: `roles.runs_the_play_layer`, the same rule
   the rest of the play layer asks, so there is one definition of who runs the table rather than two.
   The project's own pack (`spacemarches`) stays staff-only -- its own state, pinned in D90 so that
   stays a decision rather than an oversight.
3. **The errata shape** -- neither of the two offered. Verbatim: *"Hmm - I expect will see user
   behaviour like "Look EP2e is at errata 1.6- here's the changed items." And we should treat that
   like a timeline step for those items (and then, for matching keys in different packs - we can show
   a single page with the different versions/alterations."* So an errata is a **named, versioned
   event that steps a set of items**, and the same design across packs is **one page** showing the
   versions. That is its own slice; section 19 briefs it (renumbered **D92** on 2026-12-16, when the
   wrap-up slice D91 took the number -- see `docs/mesh-app.md` section 86), and D90 does not
   attempt it.

**What D90 changed.** `can_edit_design_pack`'s official branch answers `roles.runs_the_play_layer`
instead of `False`; `character_sync_service` gained `_lookup_design_name_in_the_table` and the public
`design_name_by_uid`; the sheet's renderer and the rail's summaries both resolve through it; and one
pin in `test_ep2_csv_import.py` was revised in place, because it asserted the rule that has just been
replaced (`test_official_pack_is_refused_even_for_staff`). New pins: `test_official_pack_door.py`
(twelve), two of them importable-by pins in the CSV file.

### 18.7 As built -- D90 (2026-12-16)

Two halves, one commit, no migration: the door's third state, and the namer's second source.

**The door.** `design_pack_service.can_edit_design_pack` still has three states, and the third is
now `roles.runs_the_play_layer(user)` -- staff or Storyteller -- for every `is_official` pack.
Ari's words were *"Staff and Storytellers"*, and the whole of section 18.2's warning still stands:
this is a policy about the interface's edit path, not an integrity boundary. All 2,906 rows already
sit in official packs, and `Ep2EntryAdmin` is a second route that never asks the question at all.

**The namer.** `character_sync_service` gained `table_design_names()` -- one query, the table's
`entry_id` to name -- and `design_name_by_uid(uid, names=...)`, which asks the bundled export by key
first and the table second. The match is exact: the index is keyed by the real `entry_id`, and
nothing in the way it is used is a suffix or a substring scan over the table.

**The shape that took the most work: the renderer stays pure.** The first attempt called the table
from inside the name lookup, and twenty-eight pins failed -- not because they were wrong, but
because `sheet_render_service` is a pure function of the document *by decision*, and its pins run
as `SimpleTestCase` with no database at all. The fix was to read the table once in the caller
(`views._render_sheet_embed` and the revision page, both of which pass `table_design_names()`) and
hand the index down through `sheet_view` -> `_named_row` -> `_design_name`. The purity is now
pinned rather than assumed: `test_without_the_index_the_sheet_still_says_it_cannot_name_it`.

**A pin that asserted the answer and still missed the bug.** The first pins asked the *resolver*
(`_design_name(...)` with an index) and were green while the sheet still said "cannot name them":
the index stopped at `_named_row` and never reached the lookup. The walk found it -- the page still
read "V w9 om za wgo vj jyzo (unnamed)" and "Ep crb (unnamed ...cook)" -- and the fix was a second
class of pins that ask the *sheet* (`TheSheetReadsTheTableTests`): a document rendered with the
index names the row, the same document without it still says so honestly, and the gap sentence goes
away with the names. A pin that asserts the answer beats a pin that asserts the text of the thing
computing it; the first class here did the latter by accident.

**Two existing pins revised in place, both dated.**
- `test_official_pack_is_refused_even_for_staff` became
  `test_official_pack_is_refused_to_a_player`: the rule it pinned ("nobody may write an official
  pack") is now "an account that does not run the play layer may not", and the property it carried
  -- a *player* is still refused -- is still there.
- `test_dry_run_refuses_a_pack_the_caller_may_not_write` now uses a player instead of staff, for
  the same reason. What it carries -- one answer, not two -- is unchanged.

**Non-vacuity, three halves, each reverted and confirmed:**
- the door branch back to `False` -> 2 door pins fail, 2 import pins error;
- the namer back to bundle-only -> 2 naming pins fail;
- the index's forwarding through `_named_row` removed -> 2 chain pins fail.

**The suite.** 2169 -> **2173** (`--parallel auto`, 132.0s, OK: skipped 1, expected failures 1);
`makemigrations --check` clean. The new pins are in `spacemarches/test_official_pack_door.py`
(16 in the file).

**Proven live**, on :8812 as `walkthrough`, on Dr. Elena Vance's sheet: the two rows the walk had
found as placeholders now read **"Freeq"** and **"Autocook"**, and the sheet's "this server cannot
name them" sentence is gone.

### 18.8 What D90 did not build

- ~~**The rail's summaries still name from the bundled export alone.** Their naming runs through
  seven `_rule_*` functions in `sheet_event_service`, so the index would have to be threaded
  through all of them; neither the walk nor any page in play has needed it. The sheet's read path
  -- the surface the walk measured -- takes the index.~~ **Closed by D91 (2026-12-16).** The index
  is threaded down the six rules and the fact reader (`sheet_event_service.events_for(changes, *,
  document, names)`), and `sheet_history` takes `names` and hands it down. The walk then read
  "Gained Research (skill)." where it would have read "Gained a skill." See `docs/mesh-app.md`
  section 86.6. **The third path -- the summary the export and the review page read -- failed
  silently** (an entry it could not name was *absent*, not unnamed) and was closed in the same
  slice; section 86.2's table is corrected in place.
- **The door's blast radius is unchanged and unmeasured.** Every edit to a book pack is now open to
  staff and Storytellers, not only the corpus's imports, and `Ep2EntryAdmin` (admin.py:237) edits
  any official pack's row without asking this question at all.
- **No migration, no data change.** The 2,906 rows, the 106 packs and their ownership are exactly
  as they were; this slice changed who may ask to change them, and where a name comes from.
- **The index is not cached.** Every sheet page reads the table's 2,906 names once, because the
  renderer may not hold a database and the caller does not know which designs the document names
  until the renderer has read it. A page that does not draw a sheet does not pay for it. When the
  table grows, this is the first thing to cache -- and the second thing to narrow, by asking for the
  ids the document actually carries.

## 19. Brief -- errata as a timeline step on an item (D94, 2026-12-16)

*Numbered D91 until 2026-12-16, when Ari chose to close the user-facing first pass first and that
slice took D91: `docs/mesh-app.md` section 86. The brief is unchanged; only its number moved.*
*Numbered D92 until 2026-12-16, when the corpus's three families took that number (section 20) --
the errata waits on three answers from Ari (19.4) and the families do not. The brief is unchanged;
only its number moved.*

### 19.1 The ask

Ari's paragraph in 18.6, and his example: the Character Options mental ware **Hypermesh Link** ends
with the CO line in one printing and the M&S line in the other (section 18.3). *"We should treat that
like a timeline step for those items."*

### 19.2 What the tree holds today

- **One row per design, one `description`, one `reference`.** There is no place for a version: a row
  is the printing it was imported from, and nothing says which printing that was beyond a `reference`
  string a human typed.
- **No history.** `updated_at` says when a row was last written and nothing about what it said
  before, so a correction made today is indistinguishable from the original text tomorrow.
- **The corpus is a snapshot, not a source of change.** Its rows carry `system["corpus"]` (the extra
  columns the schema has no home for) and nothing about errata; the CO text for Hypermesh Link is
  1,830 characters in `ep2e_gear.csv` and ends in the line the errata would move.
- **The pattern this needs already exists one layer over.** A sheet's rail is a sequence of named
  steps over retained states, with each step saying what changed (`SheetRevision`, the `KIND_*`
  anchors, the rail's own summaries). An errata is that shape applied to a design instead of a sheet
  -- which is why Ari called it a timeline step rather than a field.

### 19.3 What the shape has to answer

1. **An errata is an identity, not an edit.** It is named and versioned ("EP2e errata 1.6"), it has a
   date and a source, and it carries **steps**: which item, which field, from what, to what.
2. **An item's text becomes the row plus the steps applied up to a point** -- and the point is a
   choice, exactly as a state on a rail is. That is what makes "the table reads the 1.6 text" a
   decision rather than a rewrite.
3. **Matching keys across packs are one page.** The page has to know what "the same design" means
   across packs; the 20 colliding *names* in 18.3 are name collisions (a `courier` in `ep-copt` is
   not the `courier` in `ep-crb`), so the key, not the name, is the candidate.
4. **A sheet has to be able to say which point applies at its table.** Otherwise a sheet naming
   `ep-copt:hypermesh-link` cannot say that the M&S line is what happens here.

### 19.4 What this needs from you

- **Whose errata is it** -- the book's (a publisher's numbered errata, curated faithfully) or ours (a
  house ruling that amends a book row)? The two have different owners and different authority.
- **Rewrite or read-time** -- does applying an errata write the new text into the row (keeping the old
  as a step), or leave the row as printed and compute the effective text when a sheet reads it?
- **What a step covers** -- text first (this slice), or every field (a category, a cost, a
  storyteller-only flag)?

### 19.5 What I would not build

A general revision system for every column: errata steps are for the text a book printed, and a
row's *identity* -- renaming it, merging two printings into one -- is the identity lane's problem,
not this one.

## 20. Brief -- the corpus's three families reach the book pack (D92, 2026-12-16)

Ari's route, one paragraph: *"Open the official-pack door."* (section 17.7). The door is open -- D90
opened it to "Staff and Storytellers" (`roles.runs_the_play_layer`). The route was decided to be
**a policy change, not a new transport**: "the same import that D88 built, run against `ep-crb`
under an account that may write there". **This slice runs it**, for the three families the route
was opened for.

### 20.1 What the tree holds today (measured 2026-12-16)

| family | corpus rows | rows in our table | where they land |
|---|---|---|---|
| aptitude templates | **7** | **0** | `ep-crb` (EP2e p. 45) |
| rep networks | **7** | **0** named rows (the seven code-keyed `rep` rows are a different thing) | `ep-crb` (EP2e p. 307) |
| psi sub-strains | **6** | **5** -- The Architect, The Beast, The Haunter, The Stranger, The Xenomorph | `ep-crb` (EP2e p. 273) |

- **The lane already maps all three words.** `CATEGORY_MAP` carries `aptitude-template` ->
  `aptitude_template`, `psi-substrain` -> `exovirus_substrain` and `rep-network` -> `rep` (D88). The
  lane knows where each of the three lands; it was never *run* against the book pack, because the
  door was closed.
- **The command's shape is already right.** `import_ep2_csv --file <csv> --pack ep-crb --user
  <username>`, with `--dry-run` to report and write nothing. `--user` is whose permissions are used
  (`ensure_can_edit_design_pack`), so D90's door is what decides whether the run succeeds -- it does
  for a staff or ST account. **Corrected 2026-12-16, by the run itself: `--file` does not fit these
  files.** A raw corpus CSV carries fifteen-plus columns and `parse_csv` refuses every column
  outside the lane's eleven (section 11's whole-file rule), so the run goes through
  `--corpus <dir>`, which projects before it validates. See 20.6.
- **The merge rules D88 left are the ones this needs.** `MERGE_BY_NAME` covers `skill_pack` and
  `exovirus_substrain`: the five existing sub-strains are **adopted** by name, keeping their ids
  (section 17.7: "adopting the row's existing id"). The seven aptitude templates and the seven rep
  networks are **new** -- nothing of those names exists.
- **The five existing sub-strains carry the export's shape, not the corpus's.** Their `system` holds
  `freeSleightOptions` and `negativeTraitOptions` as the *export* wrote them -- keyed by uid. The
  corpus's same two things are keyed by the corpus's own keys. **Two id spaces in one row** (see
  20.2, 1).
- **The seven code-keyed `rep` rows** (`@-rep` ... `x-rep`) are untouched since D88, by decision.
  The corpus's seven arrive *beside* them, not in place of them (D88: "rep networks arrive as 7
  separate rows to be reconciled in the Rep pass").

### 20.2 What the slice has to answer

1. **The corpus's grants and the export's options are two id spaces in the same row.** The
   Architect's row would carry the corpus's `free_sleight_keys` and `negative_trait_keys` (corpus
   keys) *and* the export's `freeSleightOptions` and `negativeTraitOptions` (uid-keyed). A merge
   that writes columns wholesale drops one of them -- section 17.6's `MERGE_KEEPS_BLANK` is the
   precedent, and the two shapes have to be kept apart rather than one overwriting the other.
2. **A new row in a pack whose siblings were seeded from the export: which id?** The five existing
   sub-strains read `ep-crb:exovirusSubstrain:<hash>`; the corpus lane writes `<pack>:<slug>`. The
   Swarm has no sibling id to inherit, and it should not pretend to be an export id -- the lookup
   reads the table by exact id, so the id only has to be findable and honest.
3. **One category, two `entry_type`s.** The corpus's rep rows land in the category `rep` with their
   own `entry_type` (`rep-network`), beside the seven code-keyed rows whose `entry_type` is `rep`.
   That is D88's rule -- "each keeps its own `entry_type`, so nothing about what the row *is* is lost
   by the mapping" -- and it is correct, but the reconciliation of the two kinds is the Rep pass, not
   this slice.
4. **What the sheet does with an aptitude template is not this slice's question.** The seven are a
   catalogue (EP2e p. 45). This slice puts them where the catalogue can name them; it does not wire
   a template to a character.

### 20.3 What this pins

The pins are on the **table** and on the **surfaces** -- D91's lesson, that a pin on the resolver is
not a pin on what a reader sees:

- seven rows named "Actioneer", "Extrovert", "Facilitator", "Factotum", "Inquirer", "Survivor",
  "Thrill Seeker", each carrying its reference ("Eclipse Phase Second Edition p. 45") and its text;
- the five existing sub-strains keep their ids and gain the corpus's columns without losing the
  export's;
- "The Swarm" arrives -- the sixth;
- seven rep rows with names ("CivicNet", "ExploreNet", "Fame", "Guanxi", "Research Network
  Affiliates", "The Circle-A List", "The Eye") and the seven code-keyed rows still there;
- **the sheet's catalogue lookup answers "Actioneer" and "CivicNet"** -- the surface, not the
  resolver.

### 20.4 What this does not do

- **The Rep pass.** Reconciling the code-keyed rows with the corpus's named ones is a slice of its
  own -- Ari's words: *"integrating into the site, more than onto the character sheet."* This slice
  only puts the seven named rows beside the seven coded ones.
- **The sub-strain as a recursive bundle.** The grants land as data (`system["corpus"]`); what the
  sheet *does* with them -- the free sleight it grants, the negative traits it demands -- is a
  separate slice (Ari: *"Like a recursive bundle (re: our design motif)"*).
- **The lifepath pass**, which is sourced from Character Options' tables.
- **The corpus's points.** `Ep2Entry` has no cost field; the CSV's `gear_points` still lands
  nowhere. That needs a decision of its own.
- **The errata** (section 19), untouched, still waiting on 19.4's three answers.

### 20.5 What this needs from you

Nothing that blocks it. Every decision here is already taken: the route (17.7), the door (D90), the
two kinds' categories (D88), the rep rows' arrival (D88). One thing to know rather than decide:
the run needs an account that holds the key, and on the dev box that is any staff or ST account --
`st_probe` was made for the walk that accompanied D91 and qualifies.

### 20.6 As built -- D92 (2026-12-16)

**The run.** `manage.py import_ep2_csv --corpus <three-file dir> --pack ep-crb --user st_probe`
reported `CORPUS: 3 files, 20 rows taken, 0 refused by category` and `Imported 15 new, 5 updated`.
`ep-crb` went from 2,497 to 2,512 rows. The brief's `--file <csv>` wording did not fit: a raw corpus
CSV carries fifteen-plus columns and `parse_csv` refuses every column outside the lane's eleven
(section 11's whole-file rule). The run used the corpus door, which projects before it validates --
the same door the pins use, and the only one that takes these files unchanged.

**The one code change.** `ep2_csv_service._prepare_row` now starts from the adopted row's `system`,
which `adopt_existing_identity` carries in `_merge_system`. `persist_custom_entry` has always written
`system` wholesale on an update, so without this the five adopted sub-strains would have lost the
export's uid-keyed `freeSleightOptions` / `negativeTraitOptions` to the corpus's key-keyed grants.
The two id spaces now stand in one row: the export's keys at the top, the corpus's under
`system["corpus"]`. `MERGE_KEEPS_BLANK` is unchanged -- where the corpus speaks it still wins, which
is why an adopted row's `reference` became "Eclipse Phase Second Edition p. 273" while the export's
`description` stood.

**Measured after the run (2026-12-16, dev DB).**

- `ep-crb`: **2,512** rows. `aptitude_template` **7** -- Actioneer, Extrovert, Facilitator, Factotum,
  Inquirer, Survivor, Thrill Seeker -- each with "Eclipse Phase Second Edition p. 45" and its text
  under `system["corpus"]["long_description"]`; ids `ep-crb:<slug>`.
- `exovirus_substrain` **6**: the five original ids unchanged (`ep-crb:exovirusSubstrain:lsNJB6...`,
  `qps0EV...`, `JR5xe...`, `CDptV...`, `mzNLy...`), each with both id spaces in `system`. The Swarm
  is `ep-crb:the-swarm` -- key-derived, honest, with only the corpus's shape.
- `rep` **14**: seven named (`ep-crb:civicnet` ... `ep-crb:the-eye`, `entry_type="rep-network"`) beside
  the seven code-keyed rows (`@-rep`, `c-rep`, `f-rep`, `g-rep`, `i-rep`, `r-rep`, `x-rep`), whose
  `entry_type="rep"` rows were untouched.
- **Surface.** `find_designs("Actioneer")` -> one row, `ep-crb:actioneer`. `find_designs("CivicNet")`
  -> two rows: the new `ep-crb:civicnet` and the older `c-rep`, whose export description already
  carried the name. That pair is the Rep pass's input, not a duplicate this slice was asked to remove.

**Pins.** `spacemarches/test_corpus_three_families.py`, **4**, each on the table or on the lookup the
sheet page calls (`views.py:2047`); the module docstring records why that is the surface and not a
resolver. Non-vacuity: strip the two `_merge_system` lines and the both-id-spaces pin fails with
`KeyError: 'freeSleightOptions'`; restore and it passes. One pin was corrected while writing it --
the corpus's `reference` is populated, so `MERGE_KEEPS_BLANK` does not hold it. The pin now asserts
the corpus wins there and the export's `description` stands.

**Verified:** full suite `manage.py test --parallel auto` on this tree -- **2195 tests, OK**
(skipped=1, expected failures=1), 95.334s. The run's post-state was read back with a separate
read-only script; every pin in 20.3 held on the dev DB. Nothing pushed; `main` only.

**Not built (deliberately, 20.4):** the Rep pass, the sub-strain as a recursive bundle, the lifepath
pass, corpus points (`Ep2Entry` still has no cost field), and the errata (D94). One thing flagged,
not fixed: the command's `--dry-run` path validates before `adopt_existing_identity`, so re-running
it now reports `5 new, 15 updated` where the apply reported `15 new, 5 updated` -- inverted, and
writing nothing. Its numbers are not the apply path's numbers. That is the instrument, not this
slice's data.

### 20.7 As built -- D92.1, the dry run answers the question the import answers (2026-12-16)

D92 landed the data and flagged one thing it did not fix. This is that thing, and it was worse than
a cosmetic mismatch: on the tree as D92 left it, the report and the apply gave the same corpus **two
different answers**, five rows apart.

**What was wrong.** `import_rows` adopts identity first (D88), and that adoption is the only thing
that knows a name-matched row belongs to an entry the tree already has -- `ep-crb:the-architect` is
not a row, `ep-crb:exovirusSubstrain:lsNJB6...` is. The command's report path called `validate_rows`
without adopting, so the five merged sub-strains were counted by the id their key *would* have made,
which no row carries, and reported as **new** where the apply reported them **updated**. Re-run on
this tree, `--dry-run` said `5 new, 15 updated` against the apply's `15 new, 5 updated`. The same
hold applies to `--create-only`, which would have refused the wrong five for the same reason.

**The fix.** One line at the same point the apply does it, before the report validates:
`adopt_existing_identity(pack, rows)`. The lane already held the rule -- 2026-12-09, `953c56d`, *"A
dry run must answer the question the import answers"* -- and this is the corpus door's instance of
it. A report is an instrument, and an instrument that answers a different question is the first trap
in this project's list, not the last.

**The pins, two** -- both in `spacemarches/test_corpus_import.py::CorpusDoorTests`, both seeding an
entry under an export-shaped id no key can derive and a corpus file whose row matches it by name:

- `test_a_dry_run_reports_the_split_the_import_makes` -- asserts the report wrote nothing (the
  seeded row carries no `system["corpus"]` until the apply), that the report says `3 new, 1
  updated`, and that the apply says the same.
- `test_create_only_refuses_the_rows_the_apply_would_update` -- the flag's own promise, which the
  same missing adoption also broke: it let the file through and the apply then *updated* the row
  `--create-only` had promised to refuse.

**Non-vacuity: two failures.** Remove the one adoption line and already-imported rows it points at
become invisible again: the report pin fails with `'3 new, 1 updated' not found in "...OK: 4 rows
would import ... (4 new, 0 updated)..."` -- the inversion, reproduced in miniature -- and the
`--create-only` pin fails with `CommandError not raised`. Restore the line and both pass.

**Verified on this tree:** the lane's modules green (14 and 17 tests); full suite `manage.py test
--parallel auto` -- **2197 tests, OK** (skipped=1, expected failures=1), 99.047s; the serial run the
same -- **2197 tests, OK**, 621.043s. No data moved: this slice changes what the command *reports*,
and which rows it *refuses*, not which rows it writes.

**The walk** (dev :8812, as the sheet's owner -- `walkthrough` on character 9). The lookup is a
query on the sheet's own page (`?q=`, `views.py:2045`) and it is owner-only, so the publication view
of someone else's sheet shows no lookup at all -- the first thing the walk established, on Curi,
whose owner is `walker`. As the owner, all three families answer:

- `q=Actioneer` -> `Actioneer aptitude-templates · aptitude_template`.
- `q=CivicNet` -> **two**: `CivicNet rep-networks · rep` and `c-rep ep-crb · rep` -- the pair 20.6
  recorded, and what the Rep pass inherits.
- `q=The Swarm` -> `The Swarm psi-substrains · exovirus_substrain`, beside `Nanodetector
  nanotech-gear · gear` and `Swarmanoid synthmorphs · morph`.

One thing the walk shows that the pins cannot: **a corpus row's label in the lookup is the corpus's
family pack** -- `aptitude-templates`, `rep-networks`, `psi-substrains` -- while a row seeded from
the export shows `ep-crb`. The row's `pack` column keeps the corpus's word and its Django pack is
`ep-crb`. That is the same two-space seam section 16 measured for ids, appearing in the one place a
person actually reads it.

## 21. Brief -- the sub-strain as a recursive bundle (2026-12-16)

**Corrected 2026-12-16 in §22:** 21.2's “neither grant column is an id” holds for the corpus columns only. The export option dicts on the same five rows carry `design.uid` values that resolve to 31 of 31 rows, including the two whose display names are wrong. The identity question is settled for those five; expansion, recursion and enforcement are still open.

This is a brief and a heartbeat work record. No code, fixture, seeder, dev-DB row, bundle or
branch changed; the tree stayed clean at `80621c7` and nothing was pushed. The recurring
heartbeat asked to continue thread `02000498-e48b-45d2-9522-4c00359a5a25`; as in section 100
that thread is not present here and no goal is set, so this section records scoped preparation
for the next content slice, not a resumed slice.

### 21.1 The goal, as Ari stated it

A sub-strain should behave *"Like a recursive bundle (re: our design motif)"*: when a sheet
carries one, it grants one free sleight out of the strain's options and requires one negative
trait out of its options. The grants already landed as data in `system["corpus"]` (D88, D92);
nothing reads them. This brief is the analysis the slice needs before code, because the request
assumes the grant keys are usable ids and they are not.

### 21.2 What the measurement says (dev DB, read-only, 6 rows)

All six `exovirus_substrain` rows carry the same eight `system["corpus"]` fields:
`long_description`, `source`, `page`, `free_sleight_options`, `free_sleight_keys`,
`negative_trait_options`, `negative_trait_keys`, `negative_trait_disorder_keys`.
Five (`The Architect`, `The Beast`, `The Haunter`, `The Stranger`, `The Xenomorph`) are the
`source="meshnet"` export rows, still carrying the export's own `freeSleightOptions` /
`negativeTraitOptions` beside the corpus keys -- the two-id-space merge of D92. The sixth,
`The Swarm` (`ep-crb:the-swarm`, `source="custom"`), carries corpus keys only and names a single
sleight and a leveled trait.

Resolved each grant through `design_pack_service.find_designs`, the same catalogue lookup a
person uses on the sheet page:

- **The human sleight names resolve, but not to one row.** All 18 `free_sleight_options`
  strings return hits. A typical one (`Grok`) returns **4**: the sub-strain's own row
  (`psi-sub-strains`, category `special`, matched through its `long_description`), the correct
  `psi-chi-sleights` sleight, the `ep-crb` book sleight, and a duplicate. `Nightmare` returns 9,
  including a `scorchers` gear row. A picker built on a bare `find_designs(name)` would offer
  the strain itself as a free sleight.
- **The sleight keys mostly resolve to nothing.** Of 16 `free_sleight_keys`, **12 return 0**
  (`enhanced-creativity`, `high-pain-threshold`, `burst-of-adrenaline`, `psychic-stab`,
  `implant-skill`, `superior-kinesics`, `basilisk-stare`, `heightened-awareness`,
  `infectious-mind`, `nightmare-psi-gamma-sleight`, `somatic-control`, `swarm-mind`). The four
  that resolve (`grok`, `subliminal`, `eco-empathy`, `xeno-empathy`) do so as substrings of the
  human names, not as ids. These are Foundry slugs from the export, not our `entry_id` space
  (section 16's seam, again).
- **The negative-trait side has no usable key at all.** `negative_trait_keys` is the generic
  word repeated (`mental-disorder` up to 3 times per strain, `addiction`, `enhanced-behavior`):
  `mental-disorder` hits **20** rows (the `limit`), `addiction` 11, `enhanced-behavior` 0. The
  bracketed display form (`Mental Disorder [Bipolar Disorder]`) returns 0. The specific
  `negative_trait_disorder_keys` slugs return 0 in 9 of 13 cases (`bipolar-disorder`,
  `attention-deficit-hyperactivity-disorder-adhd`, `post-traumatic-stress-disorder-ptsd`,
  `cosmic-anxiety-disorder`, `disassociative-personality-disorder`,
  `alien-behavior-disorder`, `body-dysmorphia`, `conversion-disorder`, `enhanced-behavior`);
  `insomnia`, `paramnesia`, `paranoia`, `atavism` hit, again by name.

So neither column is an id. `*_keys` are export slugs; `*_options` are display text that
resolves ambiguously through `icontains` on name, pack and description. A bundle expander must
choose a resolution rule before it can resolve anything, and "the key" is not that rule.

### 21.3 The decisions this leaves to Ari

Not taken here. Each is a real fork, not a detail:

1. **Where does expansion happen?** At seed time (materialize the chosen sleight and trait as
   sheet lines, like D93's premades), at editor time (a picker on the point-buy surface), or at
   render time (show a pending choice on the server's sheet page)? The first two change data;
   the third changes display only and stays clear of the client's `???` problem (99.2).
2. **Which key space, and how are ambiguous hits broken?** The 4-hit sleight result is the
   immediate case: exact name and category, prefer `ep-crb`, a chosen pack, or a per-line
   provenance choice as D93 did? What happens to the 9-of-13 disorder slugs that resolve to
   nothing -- a custom line under D87's resolve-and-report rule, or a reported refusal?
3. **What does "recursive" mean against the design motif?** One level (strain -> one sleight
   and one trait), or transitive (a granted design that itself grants, and so on)? One level is
   implementable from the data in hand; transitive needs a grant field on a design, which
   `Ep2Entry` does not have.
4. **What does "requires a negative trait" enforce?** A validation that blocks the sheet until
   one is chosen, a prompt that records the choice, or a flag the Storyteller reads? The sheet
   has no such constraint today.

### 21.4 Proposed increments, once those answers land

- **A. Resolver, not a guess.** A function from `(strain, chosen option)` to one `Ep2Entry`,
  with the disambiguation rule of 21.3.2 made explicit and returning a resolve-and-report result,
  never a first-hit guess. Pins assert the chosen row, not that `find_designs` returned something.
- **B. The sheet surface.** Whichever of seed-time, editor-time or render-time Ari picks. The
  pin must assert the **surface** -- the sheet shows the granted sleight by its table name beside
  the strain -- because a pin on the resolver alone is the trap recorded in 88.7.3 and 99.2.
- **C. The constraint.** The enforcement of 21.3.4, with its own pin: remove the check and the
  sheet saves without the required trait.
- **D. Recursion**, only if 21.3.3 says transitive; it needs a grant field first and is its own
  slice.

Non-vacuity for each: copy the file to Temp, patch one line, run the module, restore -- never
`git checkout` (FACT.md).

### 21.5 Deliberately not in this brief

Character 58's `unmatched_packs`, the 592 of 738 unlinked sheet rows, Regional and the seven
non-pack faction rows, the Rep pass, the errata (section 19), the corpus's cost field, the two
client bundles and the vendored `???` fix (90.5 / 99.2), and any dev-DB re-seed. All stay as
recorded in 89.7, 97.3 and 100.1. Nothing here changes a shipped row or a player surface.

### 21.6 Work record for this heartbeat

Read-only measurement of the six sub-strain rows and their grant resolution through
`find_designs`; read the resolver source to confirm what it matches on; confirmed the tree was
clean at `80621c7` with no fresh mtimes and no peer slice; appended this section and staged only
`docs/ep2-content-import.md`. The two Temp scripts are scratch, not deliverables. No suite run
was needed because no executable code changed.

## 22. D97 -- a sub-strain's grants resolve through the export uid (2026-12-16)

### 22.1 Correction to 21.2: the row does carry an id

Section 21.2 concluded that "neither grant column is an id". That is true of the two **corpus**
columns it measured: of 48 `free_sleight_keys` / `negative_trait_keys` /
`negative_trait_disorder_keys` values on the six rows, **0** are an `entry_id`, and 0 disorder slugs
are an exact `system.key` or `system.foundryKey`. It is not true of the row. The brief did not open
the export option dicts that D92's merge carried beside the corpus keys. Each is a dict keyed by
ordinal (`k000000000000000`, ...), and each value holds a `design.uid`: for The Architect's third
sleight option, `gammaSleight:ep-crb:Us1swce1yvuWAzRA`. In our id order -- pack first, Foundry type
second (§16's seam) -- that is `ep-crb:gammaSleight:Us1swce1yvuWAzRA`, a row in the table.

Measured on the dev DB, 2026-12-16, read-only:

- **31 of 31** export options on the five seeded strains resolve to a row: 15 sleights, 16 traits.
  Every strain's export option count equals its corpus option count, and the ordinals align.
- In two cases the corpus display name disagrees with the row the uid names: `Implant Skill`
  resolves to **Implant Memory** (`ep-crb:gammaSleight:Us1swce1yvuWAzRA`), and
  `Mental Disorder [Alien Behavioral Disorder]` resolves to **Alien Behavior Disorder**
  (`ep-crb:trait:uAGVn5fULU5kKWpR`). A name-first rule would pass the other 29 and still be wrong
  here.
- **The Swarm** has **no export dict**. Its `Swarm Mind` has one exact row,
  `ep-mult:swarm-mind` in `psi-chi-sleights`; its `Enhanced Behavior [Swarm Unity]=2` has no row at
  all, so it cannot be named from the table.

So §21.3.2's ambiguity is real for the corpus columns and for The Swarm, but it is not the whole
grant. The immediate 4-hit `Grok` case is a property of the **lookup**, not of the identity: exact
name plus category still returns 3 rows for 15 of the 16 sleights, and `find_designs` must not be
used as the resolver.

### 22.2 The slice: increment A, identity only

New `spacemarches/services/strain_grant_service.py`. `resolve_grant(strain, kind, option)` returns
a `GrantResolution(status, entry, reason)`: the export uid at the chosen option's ordinal wins;
only a strain with no export option dict falls back to an exact name, and only one exact hit is
accepted. A mismatched export/corpus option count is reported rather than zip-truncated; a bad
uid, wrong category, unknown option or ambiguous name is reported with no entry. Bracketed trait
names (`Mental Disorder [Bipolar Disorder]`) and level suffixes (`[Swarm Unity]=2`) are reduced to
the name on the corpus side. Nothing writes; there is no `icontains` path in this module.

**Deliberately still open, per 21.3:** where expansion happens (seed, editor or render), what
`recursive` means (one level or transitive -- transitive needs a grant field `Ep2Entry` lacks), and
what "requires a negative trait" enforces. This slice chooses none of those, creates no sheet line,
and changes no surface. An unresolved grant is a report for the next slice to decide what to do
with, not a custom row and not a refusal.

### 22.3 Pins and non-vacuity

`spacemarches/test_strain_grant_resolution.py`, **7 pins**, each on the row the resolver returns:
the name collision (`Implant Skill` -> `Implant Memory`, with the decoy present); the bracketed
trait uid; The Swarm's unique-name fallback; `Swarm Unity` with only a substring decoy; an
ambiguous exact name; disagreeing option lists; and an option the strain does not offer.

**Non-vacuity: 2 failures.** With the resolver copied to Temp and its uid branch disabled, the
collision pin fails (`False is not true`) and the bracketed trait pin fails (`None != Bipolar
Disorder`); the file was restored byte-for-byte (7,110 bytes) and the module went green again.
No `git checkout` was used.

### 22.4 Verified

- Pins: `manage.py test spacemarches.test_strain_grant_resolution` -- **7 tests, OK**.
- Full suite at this tree, from a frozen tree with no edits during either pass:
  `manage.py test --parallel auto` -- **2220 tests, OK** (skipped=1, expected failures=1),
  104.969s; `manage.py test` (serial) -- **2220 tests, OK**, 806.138s. Baseline was 2213 (§101.2).

No dev-DB row, revision, fixture, bundle or branch was changed; nothing was pushed.

### 22.5 Work record for this heartbeat

The heartbeat asked to continue thread `02000498-e48b-45d2-9522-4c00359a5a25`; cross-session
discovery/messaging is still forbidden without an interactive turn, so the work happened here.
Three read-only scripts in Temp measured §22.1 and are scratch, not deliverables. The two new files
were written LF and normalised to CRLF before the suite and the commit. Sections 101 and 22 are the
only documentation changes; staging is explicit (never `git add -A`).
