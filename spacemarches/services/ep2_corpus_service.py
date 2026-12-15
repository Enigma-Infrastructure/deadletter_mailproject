"""The foreign corpus, read into rows the CSV lane can take.

`docs/ep2-content-import.md` §10 measured this corpus and §11 is the brief that builds the lane. The
corpus's own `SCHEMA.md` says its first fifteen columns are shared and fixed, and its first eleven are
exactly `ep2_csv_service.CSV_COLUMNS`, in the lane's order -- so what this module adds is a
**projection** and a **category map**, not a second vocabulary:

* `read_corpus` reads the CSVs and keeps the rows with a name, as the measuring command always has;
* `CATEGORY_MAP` carries the corpus's words that the model does not have but that are still something a
  sheet can name. The corpus's own `entry_type` rides through unchanged, so a mapped row still says
  what it is: a `disorder` becomes a `trait` whose `entry_type` is `disorder`;
* `REFUSED_CATEGORIES` names the words that are not a sheet line at all, with the reason, rather than
  dropping them quietly. Anything else is refused too, by default -- a corpus that grows a category
  finds that out at the door rather than in the sheet.

Nothing here writes. The writer is `ep2_csv_service.import_rows`, which the file door also uses.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from .design_pack_service import VALID_ENTRY_CATEGORIES
from .ep2_csv_service import CSV_COLUMNS

#: Corpus category -> the model's, for the words that differ. Three, and each keeps its own
#: `entry_type`, so nothing about what the row *is* is lost by the mapping.
CATEGORY_MAP: dict[str, str] = {
    "disorder": "trait",
    "ware-package": "gear",
    "gear-pack": "gear",
}

#: Corpus categories this lane refuses, and why. The first four are lifepath vocabulary: §10.2 says
#: widening `CATEGORY_CHOICES` to take them would make lifepath material into sheet lines. The last
#: three are the collections §10.2 left open (their categories are `psi-substrain`, `rep-network` and
#: `interest`); this lane does not answer that question by widening the choices either.
REFUSED_CATEGORIES: dict[str, str] = {
    "background": "lifepath material, never a sheet line (§10.2)",
    "career": "lifepath material, never a sheet line (§10.2)",
    "faction": "lifepath material, never a sheet line (§10.2)",
    "aptitude-template": "lifepath material, never a sheet line (§10.2)",
    "psi-substrain": "the subStrains collection -- the vocabulary question §10.2 left open",
    "rep-network": "the reputations collection -- the vocabulary question §10.2 left open",
    "interest": "the motivations collection -- the vocabulary question §10.2 left open",
}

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
        # The lane's eleven columns, in its order; the corpus's other columns are dropped rather than
        # passed on as unknown (which the lane refuses outright -- §11.1).
        row_out = {column: str(row.get(column) or "") for column in CSV_COLUMNS}
        row_out["category"] = mapped
        kept.append(row_out)
    return Projection(rows=kept, refused=refused, reasons=reasons)


def project_corpus(corpus: dict[str, list[dict[str, str]]]) -> dict[str, Projection]:
    """Project every file, keyed by file name, in the order `read_corpus` read them."""
    return {name: project_file(rows) for name, rows in corpus.items()}
