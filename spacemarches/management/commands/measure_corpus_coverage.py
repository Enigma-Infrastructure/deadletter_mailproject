"""Measure what the compendium corpus would cover if it were imported. Reads only.

D72 makes a sheet compendium references plus custom fields, so the corpus lane opens with a question
of coverage: a sheet that names a design with no entry behind it keeps a line that stays a note
rather than a link (Q9), and the foreign corpus is one of four feeders rather than the authority.
This reports the answer -- per file, per named collection and per design type -- and writes nothing:
no entry is created, no pack is touched, and pointing it at a different corpus is the point.

    manage.py measure_corpus_coverage --corpus /path/to/ep2e-compendium

The line to read first is the coverage one: of the designs the vendored packs offer, how many the
corpus can back *by name*, how many the shipped fixture already backs, and how many nothing backs.
Names are the join because the corpus's own ``key`` column is a slug while a MeshNet key is a short
id -- they are different namespaces, and pretending otherwise would report a coverage that is not
there. The per-file table then says which rows ``Ep2Entry.CATEGORY_CHOICES`` would refuse outright,
and the per-collection table says which of the nine collections a document names has a source at all.

See ``docs/ep2-content-import.md`` section 10 for what this measured on 2026-12-14.
"""

from __future__ import annotations

import collections
import csv
import json
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from spacemarches.models import Ep2Entry

FIXTURES_RELATIVE = "spacemarches/fixtures"

#: The nine collections a sheet document names (the vendored contract's `pointBuy_collection_keys`),
#: each with the corpus category that could feed it. The corpus's own `category` column is read from
#: the files; this only says where to look.
COLLECTIONS = (
    ("egoTraits", "trait"),
    ("skills", "skill"),
    ("subStrains", "psi-substrain"),
    ("reputations", "rep-network"),
    ("sleights", "sleight"),
    ("morphs", "morph"),
    ("gear", "gear"),
    ("motivations", "interest"),
    ("expertTraining", "skill"),
)


def fold(text) -> str:
    """Casefolded, stripped -- how a name is compared. Not a slug: names are what both sides carry."""
    return str(text or "").strip().casefold()


def snake(text) -> str:
    """`knowSkill` -> `know_skill`, which is the spelling `CATEGORY_CHOICES` uses."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", str(text)).lower()


class Command(BaseCommand):
    help = (
        "Report how much of what a sheet can name the compendium corpus would back. "
        "Reads only: nothing is written, and no row is created."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--corpus",
            required=True,
            help="Directory holding the corpus CSVs (for example the ep2e-compendium checkout).",
        )
        parser.add_argument(
            "--fixtures",
            default=None,
            help=f"Override the fixtures directory (default: {FIXTURES_RELATIVE}).",
        )
        parser.add_argument(
            "--examples",
            type=int,
            default=6,
            help="How many design types to name per coverage line (default: 6).",
        )

    def handle(self, *args, **options):
        fixtures = Path(settings.BASE_DIR) / (options["fixtures"] or FIXTURES_RELATIVE)
        corpus = self._read_corpus(Path(options["corpus"]))
        designs = self._load(fixtures / "meshnet-pack-designs.json")
        shipped = [entry["fields"] for entry in self._load(fixtures / "ep2_entries.json")]

        accepted = {category for category, _ in Ep2Entry.CATEGORY_CHOICES}
        corpus_names = {fold(row["name"]) for rows in corpus.values() for row in rows}
        shipped_names = {fold(field.get("name")) for field in shipped}

        self._report_files(corpus, accepted)
        self._report_coverage(designs, corpus_names, shipped_names, options["examples"])
        self._report_collections(corpus, accepted, shipped)
        self._report_types(designs, accepted)

    # ------------------------------------------------------------------ the three tables

    def _report_files(self, corpus, accepted):
        total = sum(len(rows) for rows in corpus.values())
        refused = 0
        self.stdout.write(f"CORPUS FILES: {len(corpus)} files, {total} rows")
        for name, rows in sorted(corpus.items(), key=lambda item: -len(item[1])):
            # Counted per row rather than per file: the corpus declares one category per file, and a
            # file that stopped doing so should show up as mixed rather than have its first row
            # speak for the rest.
            categories = collections.Counter(str(row.get("category") or "").strip() for row in rows)
            refused += sum(count for category, count in categories.items() if category not in accepted)
            verdict = (
                "accepts"
                if set(categories) <= accepted
                else "REFUSES"
                if not set(categories) & accepted
                else "MIXED -- partly refused"
            )
            declared = (
                next(iter(categories))
                if len(categories) == 1
                else "mixed: " + ", ".join(sorted(categories))
            )
            self.stdout.write(
                f"  {name:<32} {len(rows):>5} rows  category={declared:<18} {verdict}"
            )
        self.stdout.write(
            f"ROWS REFUSED BY CATEGORY_CHOICES: {refused} of {total} "
            f"({100 * refused // max(total, 1)}%)"
        )

    def _report_coverage(self, designs, corpus_names, shipped_names, examples):
        in_corpus = [d for d in designs if fold(d["name"]) in corpus_names]
        in_shipped = [d for d in designs if fold(d["name"]) in shipped_names]
        in_neither = [d for d in designs if fold(d["name"]) not in corpus_names and fold(d["name"]) not in shipped_names]
        total = max(len(designs), 1)
        self.stdout.write(
            f"DESIGN COVERAGE, by name, of {len(designs)} designs: corpus {len(in_corpus)} "
            f"({100 * len(in_corpus) // total}%), shipped {len(in_shipped)} "
            f"({100 * len(in_shipped) // total}%), neither {len(in_neither)}"
        )
        unbacked = collections.Counter(d["design_type"] for d in in_neither)
        self.stdout.write(
            "  nothing backs, by design type: "
            + ", ".join(f"{name} {count}" for name, count in unbacked.most_common(examples))
        )
        # Which side is the only source: the corpus is a second feeder, not a replacement.
        only_corpus = collections.Counter(
            d["design_type"] for d in in_corpus if fold(d["name"]) not in shipped_names
        )
        only_shipped = collections.Counter(
            d["design_type"] for d in in_shipped if fold(d["name"]) not in corpus_names
        )
        self.stdout.write(
            "  only the corpus backs: "
            + ", ".join(f"{name} {count}" for name, count in only_corpus.most_common(examples))
        )
        self.stdout.write(
            "  only the shipped fixture backs: "
            + ", ".join(f"{name} {count}" for name, count in only_shipped.most_common(examples))
        )

    def _report_collections(self, corpus, accepted, shipped):
        by_corpus_category = collections.defaultdict(list)
        for name, rows in corpus.items():
            by_corpus_category[str(rows[0].get("category") or "").strip()].append((name, len(rows)))
        shipped_by_category = collections.Counter(str(f.get("category") or "") for f in shipped)
        self.stdout.write("THE NINE COLLECTIONS A DOCUMENT NAMES: what could back each one")
        for collection, category in COLLECTIONS:
            candidates = by_corpus_category.get(category, [])
            sources = (
                ", ".join(
                    f"{name} ({rows} rows, {'accepted' if category in accepted else 'REFUSED'})"
                    for name, rows in candidates
                )
                or "nothing"
            )
            self.stdout.write(
                f"  {collection:<16} shipped {shipped_by_category.get(category, 0):>4} rows   "
                f"corpus {sources}"
            )

    def _report_types(self, designs, accepted):
        counts = collections.Counter(d["design_type"] for d in designs)
        mapped = sum(count for kind, count in counts.items() if snake(kind) in accepted)
        self.stdout.write(
            f"DESIGN TYPES: {mapped} of {sum(counts.values())} designs "
            f"({100 * mapped // max(sum(counts.values()), 1)}%) land in CATEGORY_CHOICES by case alone"
        )
        for kind, count in counts.most_common():
            verdict = "yes" if snake(kind) in accepted else "no -- needs a hand decision"
            self.stdout.write(f"  {kind:<22} {count:>4} designs  -> {snake(kind):<22} {verdict}")

    # ------------------------------------------------------------------------ reading

    def _read_corpus(self, directory: Path) -> dict[str, list[dict]]:
        if not directory.is_dir():
            raise CommandError(f"no such corpus directory: {directory}")
        corpus: dict[str, list[dict]] = {}
        for path in sorted(directory.glob("*.csv")):
            with path.open("r", encoding="utf-8", newline="") as handle:
                rows = [row for row in csv.DictReader(handle) if fold(row.get("name"))]
            if rows:
                corpus[path.name] = rows
        if not corpus:
            raise CommandError(f"no CSVs with a name column in {directory}")
        return corpus

    def _load(self, path: Path):
        if not path.is_file():
            raise CommandError(f"missing fixture: {path}")
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
