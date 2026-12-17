"""CSV ingestion for Ep2Entry: parse a file, validate every row, then write once.

Two doors call this module — ``manage.py import_ep2_csv`` and the Storyteller
upload on a design pack.  The apply path is :func:`import_csv` and the
command's report path (``--dry-run``) asks
``design_pack_service.ensure_can_edit_design_pack`` first, so the two cannot
disagree about the file *or* about who may write it.  The contract, from the
brief in ``docs/ep2-content-import.md``:

* the whole file is validated before anything is written (C2);
* any error refuses the whole file with a per-row report and zero writes (C2);
* the apply loop runs inside one transaction, so a failure cannot leave a
  partial file behind;
* rows land through the pack write path's own normalisation
  (``design_pack_service.validated_entry_data``), so a CSV row, a form row and
  a JSON pack row are the same kind of row (C4).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils.text import slugify

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import (
    ensure_can_edit_design_pack,
    persist_custom_entry,
    validated_entry_data,
)
from spacemarches.services.ep2_service import format_pack_label

# The template's columns, in order: the EP2e "Ware Type | Comp/GP | Description"
# table plus the three the entry itself needs (C4).
CSV_COLUMNS: tuple[str, ...] = (
    "key",
    "name",
    "category",
    "pack",
    "entry_type",
    "ware_type",
    "complexity",
    "gear_points",
    "description",
    "reference",
    "storyteller_only",
)
REQUIRED_COLUMNS: tuple[str, ...] = ("key", "name", "category")

MAX_ROWS = 500  # same ceiling as the JSON pack lane
MAX_BYTES = 2 * 1024 * 1024  # same ceiling as the JSON pack lane's upload
FORMULA_PREFIXES = ("=", "+", "@")  # a cell a spreadsheet would evaluate (C8)

# The book's ware-type letters (EP2e, "Gear Rules"): the word the pack payloads
# store for the same fact, so single-domain CSV rows read exactly like pack rows.
WARE_CODES: dict[str, str] = {
    "B": "bioware",
    "C": "cyberware",
    "H": "hardware",
    "M": "meshware",
    "N": "nanoware",
}
# Every top-level ``complexity`` value present in the shipped fixture (C4).
COMPLEXITY_VALUES = ("minor", "moderate", "major", "rare")
TRUTHY = {"1", "true", "yes", "y", "on"}
FALSY = {"0", "false", "no", "n", "off", ""}


@dataclass(frozen=True)
class CsvError:
    """One reason the file was refused.  ``row`` is the line in the file
    (``0`` for a problem with the whole file, e.g. a bad header)."""

    row: int
    column: str
    value: str
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "row": self.row,
            "column": self.column,
            "value": self.value,
            "message": self.message,
        }


@dataclass(frozen=True)
class CsvImportResult:
    created: int
    updated: int
    rows: int


class CsvImportRefused(ValueError):
    """The file was refused as a whole; nothing was written (C2)."""

    def __init__(self, errors: list[CsvError], rows: list[dict[str, str]]):
        self.errors = errors
        self.rows = rows
        first = errors[0] if errors else None
        where = f" (row {first.row})" if first and first.row > 0 else ""
        super().__init__(
            f"{len(errors)} problem{'' if len(errors) == 1 else 's'} found{where}; "
            f"nothing was imported."
        )


def parse_csv(text: str) -> list[dict[str, str]]:
    """Parse a CSV file into stripped row dicts, refusing bad files as a whole.

    Raises :class:`CsvImportRefused` for an empty file, a missing/unknown/
    duplicated header, a row with more cells than the header, or too many rows.
    """
    body = (text or "").lstrip("\ufeff")
    if not body.strip():
        raise CsvImportRefused([CsvError(0, "", "", "The file is empty.")], [])

    reader = csv.DictReader(io.StringIO(body))
    if not reader.fieldnames:
        raise CsvImportRefused([CsvError(0, "", "", "The file has no header row.")], [])

    header = [(name or "").strip() for name in reader.fieldnames]
    errors: list[CsvError] = []
    seen: set[str] = set()
    for name in header:
        if not name:
            errors.append(CsvError(0, "", "", "The header has an empty column name."))
        elif name in seen:
            errors.append(CsvError(0, name, name, "The header repeats this column."))
        seen.add(name)
    unknown = [name for name in header if name and name not in CSV_COLUMNS]
    if unknown:
        errors.append(
            CsvError(
                0,
                "",
                ", ".join(unknown),
                "Unknown column(s). Expected: " + ", ".join(CSV_COLUMNS) + ".",
            )
        )
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        errors.append(
            CsvError(0, "", "", "Missing required column(s): " + ", ".join(missing) + ".")
        )
    if errors:
        raise CsvImportRefused(errors, [])

    rows: list[dict[str, str]] = []
    for raw in reader:
        named = [value for key, value in raw.items() if key is not None]
        if not any(str(value or "").strip() for value in named):
            continue  # a blank line between rows
        if None in raw:
            raise CsvImportRefused(
                [
                    CsvError(
                        reader.line_num,
                        "",
                        "",
                        "Row has more cells than the header — check for a stray comma "
                        "or an unquoted comma in a description.",
                    )
                ],
                [],
            )
        row = {name: str(raw.get(name) or "").strip() for name in CSV_COLUMNS}
        row["_row"] = str(reader.line_num)  # physical line, so a report points into the file
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise CsvImportRefused(
                [CsvError(0, "", "", f"A file may carry at most {MAX_ROWS} rows.")],
                [],
            )
    if not rows:
        raise CsvImportRefused(
            [CsvError(0, "", "", "The file has a header but no rows.")], []
        )
    return rows


def _checked(value: str, column: str, why: str) -> None:
    """Refuse a short field that a spreadsheet would evaluate as a formula (C8)."""
    if value[:1] in FORMULA_PREFIXES:
        raise ValueError(f"{column} may not start with '{value[0]}': {why}")


def _prepare_row(
    design_pack, row: dict[str, str], row_no: int, errors: list[CsvError]
) -> dict[str, Any]:
    """Column-level checks for one row; appends errors, returns the payload."""
    add = errors.append
    row_no = int(row.get("_row") or row_no)  # the line in the file, not the row's index

    key = slugify(row.get("key", ""))
    # A merge row (D88) already has an entry in this pack under an id derived from something else --
    # MeshNet's Foundry ids (``ep-crb:skillPack:1j8A45u7QK8t3WKv``) -- so the identity is resolved
    # before validation and wins over the key. Nothing else about the row changes.
    merge_id = str(row.get("_merge_entry_id") or "").strip()
    if not key:
        add(CsvError(row_no, "key", row.get("key", ""), "key is required (letters, digits, dashes)."))
    elif merge_id:
        row["_entry_id"] = merge_id
    else:
        derived = f"{design_pack.slug}:{key}"
        if len(derived) > 64:
            limit = 64 - len(design_pack.slug) - 1
            add(
                CsvError(
                    row_no,
                    "key",
                    key,
                    f"key is too long with this pack's prefix — {limit} characters or fewer.",
                )
            )
        else:
            row["_entry_id"] = derived

    for column in ("name", "category", "pack", "entry_type", "reference", "complexity", "gear_points"):
        try:
            _checked(row.get(column, ""), column, "it would be read as a formula.")
        except ValueError as exc:
            add(CsvError(row_no, column, row.get(column, ""), str(exc)))

    codes: list[str] = []
    raw_codes = row.get("ware_type", "").strip()
    if raw_codes:
        illegal = [
            ch for ch in raw_codes.upper() if ch not in WARE_CODES and not ch.isspace()
        ]
        if illegal:
            add(
                CsvError(
                    row_no,
                    "ware_type",
                    raw_codes,
                    "use the book's letter codes only (e.g. BCH) — unexpected "
                    + ", ".join(sorted(set(illegal)))
                    + "; valid codes: "
                    + ", ".join(sorted(WARE_CODES))
                    + ".",
                )
            )
        else:
            # typed order, de-duplicated: the first letter is the primary domain
            codes = list(dict.fromkeys(ch for ch in raw_codes.upper() if ch in WARE_CODES))

    complexity = row.get("complexity", "").strip().lower()
    if complexity and complexity not in COMPLEXITY_VALUES:
        add(
            CsvError(
                row_no,
                "complexity",
                complexity,
                "must be one of: " + ", ".join(COMPLEXITY_VALUES) + ".",
            )
        )

    gear_points: int | None = None
    raw_points = row.get("gear_points", "").strip()
    if raw_points:
        if raw_points.isdecimal():
            gear_points = int(raw_points)
        else:
            add(
                CsvError(
                    row_no,
                    "gear_points",
                    raw_points,
                    "whole number of gear points; put wording such as '+ Drug' in "
                    "the description instead.",
                )
            )

    flag = row.get("storyteller_only", "").strip().lower()
    if flag not in TRUTHY | FALSY:
        add(
            CsvError(
                row_no,
                "storyteller_only",
                flag,
                "use yes/no (or 1/0).",
            )
        )

    # D92 (2026-12-16): a row that adopted an existing identity starts from that row's `system`.
    # Writing only the corpus's keys would drop the export's uid-keyed options -- two id spaces in
    # one row (docs/ep2-content-import.md §20.2). What the corpus says is overlaid below.
    system: dict[str, Any] = {}
    kept = row.get("_merge_system")
    if isinstance(kept, dict):
        system = {str(k): v for k, v in kept.items()}
    if codes:
        system["wareCodes"] = codes
        system["wareType"] = WARE_CODES[codes[0]]
    if complexity:
        system["complexity"] = complexity
    if gear_points is not None:
        # the pack payloads store morph points under morphPoints (41 rows) and gear
        # points under gearPoints (46 rows); the column follows the row's category.
        resource = "morphPoints" if row.get("category", "").strip().lower() == "morph" else "gearPoints"
        system["acquisition"] = {"cost": gear_points, "resource": resource}

    # Keys that travel beside the row rather than in a column: the skill-pack slot marker the sheet
    # groups on (the corpus lane), and the corpus's own columns, kept whole under one key (D88).
    extra = row.get("_system_extra")
    if isinstance(extra, dict):
        system.update({str(k): v for k, v in extra.items() if str(v or "").strip()})
    carried = row.get("_corpus_bin")
    if isinstance(carried, dict) and carried:
        system["corpus"] = {str(k): v for k, v in carried.items()}

    return {
        "_row_no": int(row.get("_row") or row_no),
        "_ware": bool(codes),
        "name": row.get("name", ""),
        "category": row.get("category", ""),
        "pack": row.get("pack", ""),
        "entry_type": row.get("entry_type", ""),
        "reference": row.get("reference", ""),
        "description": row.get("description", ""),
        "entry_id": row.get("_entry_id", ""),
        "is_storyteller_only": flag in TRUTHY,
        "system": system,
    }


def validate_rows(design_pack, rows: list[dict[str, str]]) -> tuple[list[dict[str, Any]], list[CsvError]]:
    """Validate every row (C6: all of them, not just the first).  Writes nothing."""
    errors: list[CsvError] = []
    prepared: list[dict[str, Any]] = []
    key_rows: dict[str, int] = {}
    for row_no, row in enumerate(rows, start=1):
        payload = _prepare_row(design_pack, row, row_no, errors)
        entry_id = payload.get("entry_id")
        if entry_id:
            if entry_id in key_rows:
                errors.append(
                    CsvError(
                        payload["_row_no"],
                        "key",
                        row.get("key", ""),
                        f"duplicate key — row {key_rows[entry_id]} uses it already.",
                    )
                )
            else:
                key_rows[entry_id] = payload["_row_no"]
        try:
            validated_entry_data(design_pack, payload)
        except ValueError as exc:
            errors.append(
                CsvError(payload["_row_no"], "", payload.get("name", ""), str(exc))
            )
        prepared.append(payload)
    return prepared, errors


def import_csv(user, design_pack, text: str) -> CsvImportResult:
    """Validate the whole file, then write it in one transaction.

    The file door of the one writer: this is `import_rows` with the file's text parsed first.
    """
    return import_rows(user, design_pack, parse_csv(text))


#: Categories whose rows are identified by *name* rather than by the corpus's key, because the entry
#: they belong to already exists under an id nobody can derive from that key (D88). The value is the
#: `system` key that keeps two rows of the same name apart; "" means there is no such key.
MERGE_BY_NAME: dict[str, str] = {
    "skill_pack": "skillPackType",  # a Background and a Career may carry the same name
    "exovirus_substrain": "",
    # D104 (2026-12-17): the Rep pass. The corpus's seven rep networks are the seven codes the
    # sheets already carry (`ep-crb:rep:<hash>`, cited 52 times by the sixteen premades), so the
    # import adopts that row by name rather than creating the duplicate `ep-crb:<slug>` beside it.
    # `merge_rep_networks` performs the same adoption once, for the rows already written.
    "rep": "",
}

#: What a merge row keeps from the row it merges onto, when the corpus says nothing. The corpus's
#: `description` column is empty in all fifteen files -- its text is `long_description` -- so writing
#: it through would blank what the existing row already says. Silence is not a claim.
MERGE_KEEPS_BLANK = ("description", "reference", "storyteller_only")


def adopt_existing_identity(design_pack, rows: list[dict[str, str]]) -> int:
    """Point each mergeable row at the entry it already has, so an import updates rather than adds.

    Returns how many rows adopted an identity. Reads only. A row with no match keeps the id its key
    derives, which is how a corpus row that has no entry yet gets created. The adopted row's whole
    `system` travels with its identity (D92), so a merge cannot drop keys the corpus never mentions.
    """
    adopted = 0
    for row in rows:
        category = str(row.get("category") or "").strip()
        if category not in MERGE_BY_NAME:
            continue
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        slot_key = MERGE_BY_NAME[category]
        extra = row.get("_system_extra")
        slot = str(extra.get(slot_key) or "") if (slot_key and isinstance(extra, dict)) else ""
        for candidate in Ep2Entry.objects.filter(
            design_pack=design_pack, category=category, name__iexact=name
        ):
            if slot and str((candidate.system or {}).get(slot_key) or "") != slot:
                continue
            row["_merge_entry_id"] = candidate.entry_id
            # D92 (2026-12-16): keep the row's `system`, not only its blank columns. The five
            # sub-strains seeded from the export carry uid-keyed options there; the corpus's grants
            # join them under `system["corpus"]` instead of replacing them (§20.2).
            row["_merge_system"] = dict(candidate.system or {})
            for column in MERGE_KEEPS_BLANK:
                if str(row.get(column) or "").strip():
                    continue
                current = getattr(candidate, column, "")
                if isinstance(current, bool):
                    row[column] = "yes" if current else "no"
                elif current:
                    row[column] = str(current)
            adopted += 1
            break
    return adopted


def import_rows(user, design_pack, rows: list[dict[str, str]]) -> CsvImportResult:
    """Validate these rows, then write them in one transaction.

    Both doors come through here: the file door parses a CSV into rows first, and the corpus door
    projects a foreign corpus onto the lane's columns first (docs/ep2-content-import.md section 11).
    One writer, so a row cannot be checked one way and written another.

    Permission is checked at the door and re-checked inside the transaction, so a refusal of any
    kind means nothing was written.
    """
    ensure_can_edit_design_pack(user, design_pack)

    # Rows that belong to an entry the tree already has adopt its id first, so the same import run
    # twice updates in place instead of adding a second row with the same name (D88).
    adopt_existing_identity(design_pack, rows)

    prepared, errors = validate_rows(design_pack, rows)
    if errors:
        raise CsvImportRefused(errors, rows)

    created = 0
    updated = 0
    with transaction.atomic():
        # re-check the access rule under the transaction, then write (C2)
        ensure_can_edit_design_pack(user, design_pack)
        for payload in prepared:
            fields = validated_entry_data(design_pack, payload)
            if payload["_ware"]:
                # one home for the group label the "Ware" highlight reads (C4)
                fields["system"] = {
                    **fields["system"],
                    "category": format_pack_label(fields["pack"]),
                }
            _, was_created = persist_custom_entry(
                user, design_pack, fields, is_update=fields["is_update"]
            )
            if was_created:
                created += 1
            else:
                updated += 1
    return CsvImportResult(created=created, updated=updated, rows=len(prepared))