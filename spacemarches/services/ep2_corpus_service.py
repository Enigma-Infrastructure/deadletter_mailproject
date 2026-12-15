"""The foreign corpus, read into rows the CSV lane can take.

`docs/ep2-content-import.md` §10 measured this corpus and §11 is the brief that builds the lane. The
corpus's own `SCHEMA.md` says its first fifteen columns are shared and fixed, and its first eleven are
exactly `ep2_csv_service.CSV_COLUMNS`, in the lane's order -- so what this module adds is a
**projection** and a **category map**, not a second vocabulary:

* `read_corpus` reads the CSVs and keeps the rows with a name, as the measuring command always has;
* `CATEGORY_MAP` carries the corpus's words onto the model's. The corpus's own `entry_type` rides
  through unchanged, so a mapped row still says what it is: a `disorder` becomes a `trait` whose
  `entry_type` is `disorder`;
* `SKILL_PACK_SLOTS` marks the four words the sheet reads as skill packs, because the sheet groups
  them by `system.skillPackType` and the corpus's word *is* the slot name;
* `REFUSED_CATEGORIES` names the words that are not a sheet line at all, with the reason, rather than
  dropping them quietly. It is **empty** as of D88 -- the seven words it used to hold are core 2e
  content and every one of them is mapped above -- but the arm stays: anything else is refused too, by
  default, so a corpus that grows a word finds that out at the door rather than in the sheet.

Nothing here writes. The writer is `ep2_csv_service.import_rows`, which the file door also uses.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from .design_pack_service import VALID_ENTRY_CATEGORIES
from .ep2_csv_service import CSV_COLUMNS

#: Corpus category -> the model's, for every word that differs. Each keeps its own `entry_type`, so
#: nothing about what the row *is* is lost by the mapping. The first three were the lane as it stood on
#: 2026-12-14; the rest are D88's (2026-12-16), after Ari: every one of these words is core 2e
#: content -- `docs/ep2-content-import.md` §16.2.
CATEGORY_MAP: dict[str, str] = {
    "disorder": "trait",
    "ware-package": "gear",
    "gear-pack": "gear",
    # The four the sheet already reads, as skill packs: a background is a skill package (EP2e pp.
    # 38-42), and `get_sheet_skill_pack_choices` groups `category="skill_pack"` rows by
    # `system.skillPackType`. The corpus's word is the slot name, which is why SKILL_PACK_SLOTS
    # exists rather than a second map.
    "background": "skill_pack",
    "career": "skill_pack",
    "interest": "skill_pack",
    "faction": "skill_pack",
    # The two kinds the model was missing, now categories (D88, migration 0049).
    "aptitude-template": "aptitude_template",
    "psi-substrain": "exovirus_substrain",
    # Names only so far: the seven `rep` rows in the tree are keyed by code (`@-rep` ... `x-rep`), and
    # the corpus's seven carry the name and the code. They arrive as their own rows, deliberately, with
    # the Rep pass to reconcile the pair (Ari, 2026-12-16).
    "rep-network": "rep",
}

#: The corpus words the sheet reads as skill packs, and the `system` key it reads them under. The
#: slot name and the corpus word are the same string; this dict is the seam that says so.
SKILL_PACK_SLOTS: dict[str, str] = {
    "background": "background",
    "career": "career",
    "interest": "interest",
    "faction": "faction",
}

#: Corpus categories this lane refuses, and why. Empty since D88: the seven words it held were core 2e
#: content (§16.2), so refusing them by assuption is what stripped real content out of the lane. The
#: dict stays as the door's named arm -- a corpus that grows a word the model has neither a mapping nor
#: a reason for is still refused rather than imported as something it is not.
REFUSED_CATEGORIES: dict[str, str] = {}

_NOT_A_CATEGORY = "not a category the model has, and not one this lane maps"


def fold(text) -> str:
    """Casefolded, stripped -- how a name is compared. Not a slug: names are what both sides carry."""
    return str(text or "").strip().casefold()


def read_corpus(directory) -> dict[str, list[dict[str, str]]]:
    """Every CSV in the directory that carries a name, keyed by file name.

    The one reader: `manage.py measure_corpus_coverage` measures the corpus through this, so a
    measurement and an import can never disagree about what the corpus contains.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"no such corpus directory: {directory}")
    corpus: dict[str, list[dict[str, str]]] = {}
    for path in sorted(directory.glob("*.csv")):
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = [row for row in csv.DictReader(handle) if fold(row.get("name"))]
        if rows:
            corpus[path.name] = rows
    if not corpus:
        raise ValueError(f"no CSVs with a name column in {directory}")
    return corpus


def mapped_category(category: str) -> str | None:
    """The category this row lands in, or `None` if the lane refuses it."""
    category = str(category or "").strip()
    if category in CATEGORY_MAP:
        return CATEGORY_MAP[category]
    if category in REFUSED_CATEGORIES:
        return None
    return category if category in VALID_ENTRY_CATEGORIES else None


def refusal_reason(category: str) -> str:
    """Why that category is refused. A category the model simply lacks says so."""
    category = str(category or "").strip()
    return REFUSED_CATEGORIES.get(category, _NOT_A_CATEGORY)


class Projection(NamedTuple):
    """One corpus file after the map: the rows the lane takes, and what it refused."""

    rows: list[dict[str, str]]
    refused: Counter[str]
    reasons: dict[str, str]

    @property
    def refused_total(self) -> int:
        return sum(self.refused.values())


def project_file(rows: list[dict[str, str]]) -> Projection:
    """Project one corpus file's rows onto the lane's columns, refusing what is not a sheet line.

    Counted per row rather than per file: the corpus declares one category per file, and a file that
    stopped doing so should show up as mixed rather than have its first row speak for the rest.
    """
    kept: list[dict[str, str]] = []
    refused: Counter[str] = Counter()
    reasons: dict[str, str] = {}
    for row in rows:
        category = str(row.get("category") or "").strip()
        mapped = mapped_category(category)
        if mapped is None:
            refused[category] += 1
            reasons[category] = refusal_reason(category)
            continue
        # The lane's eleven columns, in their order.
        row_out = {column: str(row.get(column) or "") for column in CSV_COLUMNS}
        row_out["category"] = mapped
        if category in SKILL_PACK_SLOTS:
            # The marker the sheet's pack reader groups on. It is a `system` key and not a column, so
            # it travels beside the row rather than in it.
            row_out["_system_extra"] = {"skillPackType": SKILL_PACK_SLOTS[category]}
        # The corpus's other columns are **kept**, under one key, rather than dropped. This corpus's
        # real text is its `long_description` (its `description` column is empty in all fifteen files)
        # and a sub-strain's grants are its key columns -- §11.1's refusal of unknown columns was
        # written for a hand-written CSV, not for a schema this lane reads. Nothing here interprets
        # them; the writer puts them in `system["corpus"]` unread.
        carried = {
            str(column): str(value)
            for column, value in row.items()
            if str(value or "").strip() and column not in CSV_COLUMNS and not str(column).startswith("_")
        }
        if carried:
            row_out["_corpus_bin"] = carried
        kept.append(row_out)
    return Projection(rows=kept, refused=refused, reasons=reasons)


def project_corpus(corpus: dict[str, list[dict[str, str]]]) -> dict[str, Projection]:
    """Project every file, keyed by file name, in the order `read_corpus` read them."""
    return {name: project_file(rows) for name, rows in corpus.items()}
