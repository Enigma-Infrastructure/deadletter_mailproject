"""Reconcile the corpus's rep networks with the rows the sheets already cite (D104).

The Rep pass. D92 named it and left it open -- *"the seven rep networks arrive beside the seven
code-keyed rows, not in place of them. That reconciliation is the Rep pass, not this slice"* -- and
the walk that ran D92 measured the defect on a surface: as the sheet's owner, ``q=CivicNet``
returned **two** designs,

    CivicNet  rep-networks  rep        (ep-crb:civicnet)
    c-rep     ep-crb        rep        (ep-crb:rep:hAGEplF9qrTYDJuF)

-- one network, two rows, in two id spaces.

They are the same seven designs. Measured 2026-12-17:

* the seven **export** rows (``entry_type="rep"``, ids ``ep-crb:rep:<hash>``) carry the shipped
  export's structure in ``system`` and the network's **text** in ``description``;
* the seven **corpus** rows (``entry_type="rep-network"``, ids ``ep-crb:<slug>``) carry the
  network's **name** and the corpus's own columns under ``system["corpus"]``, and no text at all.

Which of the two survives is not a preference: **the sixteen premades' documents cite the export's
ids** (``rep:ep-crb:vh4iaIPGFV4Sn10l`` and its six siblings, 52 citations over the sixteen), and
D72 made the reference the identity. So the export's row is the design the sheets carry, and the
corpus's row is the duplicate: it gives up its name and its columns and goes away.

The pairing is mechanical, which is why it is a command and not a table of guesses: **each export
row's own text names exactly one of the seven networks** -- verified for all seven, ``x-rep``'s
"Originally created by a now-retired group" naming ExploreNet in its body. A pair that is not 1:1 is
reported and skipped, never guessed.

    manage.py merge_rep_networks
    manage.py merge_rep_networks --apply

Reports by default and writes nothing without ``--apply``.

**What it does not touch.** The surviving row's ``id``, ``description``, ``entry_type``, ``source``
and ``is_custom`` -- the row is the export's, its name was the only thing wrong with it. It also
leaves every sheet row alone: the reference a line carries is unchanged, so no line moves.
"""

from __future__ import annotations

import re

from django.core.management.base import BaseCommand
from django.db import transaction

from spacemarches.models import Ep2Entry, SheetEntry

#: What the corpus's rows are called, and what the shipped export's rows are called.
CORPUS_ENTRY_TYPE = "rep-network"
EXPORT_ENTRY_TYPE = "rep"
CATEGORY = "rep"

_TAGS = re.compile(r"<[^>]+>")


def _plain(text: str) -> str:
    """The row's description with its markup removed, for reading a name out of prose."""
    return _TAGS.sub(" ", text or "").replace("&nbsp;", " ").lower()


class Command(BaseCommand):
    help = "Merge the corpus's rep networks into the export rows the sheets already cite."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--apply", action="store_true", help="write the merge; without it, report only"
        )

    def handle(self, *args, **options) -> None:
        corpus_rows = list(
            Ep2Entry.objects.filter(category=CATEGORY, entry_type=CORPUS_ENTRY_TYPE)
            .select_related("design_pack")
            .order_by("name")
        )
        export_rows = list(
            Ep2Entry.objects.filter(category=CATEGORY, entry_type=EXPORT_ENTRY_TYPE).select_related(
                "design_pack"
            )
        )

        self.stdout.write(
            f"{len(corpus_rows)} corpus row(s) named, {len(export_rows)} export row(s) code-keyed."
        )

        pairs: list[tuple[Ep2Entry, Ep2Entry]] = []
        skipped: list[str] = []
        for corpus_row in corpus_rows:
            name = (corpus_row.name or "").strip()
            if not name:
                skipped.append(f"{corpus_row.entry_id}: no name")
                continue
            hits = [
                export_row
                for export_row in export_rows
                if export_row.design_pack_id == corpus_row.design_pack_id
                and name.lower() in _plain(export_row.description)
            ]
            if len(hits) != 1:
                skipped.append(
                    f"{corpus_row.entry_id}: {name!r} is named by {len(hits)} export row(s)"
                )
                continue
            pairs.append((corpus_row, hits[0]))

        claimed: dict[int, list[str]] = {}
        for corpus_row, export_row in pairs:
            claimed.setdefault(export_row.pk, []).append(corpus_row.name)
        for export_row, names in claimed.items():
            if len(names) > 1:
                skipped.append(
                    f"one export row is named by {len(names)} corpus rows: {', '.join(sorted(names))}"
                )

        for corpus_row, export_row in pairs:
            carrier = SheetEntry.objects.filter(entry_id=export_row.pk).count()
            self.stdout.write(
                f"  {corpus_row.name}  <-  {export_row.name} ({export_row.entry_id}) "
                f"[{corpus_row.design_pack.slug}]  cited by {carrier} sheet row(s)"
            )
        for line in skipped:
            self.stdout.write(f"  skipped: {line}")

        if not options.get("apply"):
            self.stdout.write(
                f"Report only. {len(pairs)} pair(s) would merge; nothing was written."
            )
            return

        moved = 0
        with transaction.atomic():
            for corpus_row, export_row in pairs:
                system = dict(export_row.system or {})
                corpus_columns = (corpus_row.system or {}).get("corpus")
                if corpus_columns is not None:
                    system["corpus"] = corpus_columns
                export_row.name = corpus_row.name
                if corpus_row.reference:
                    export_row.reference = corpus_row.reference
                export_row.system = system
                export_row.save(
                    update_fields=["name", "reference", "system", "updated_at"]
                )
                corpus_row.delete()
                moved += 1
        self.stdout.write(
            f"Merged {moved} pair(s); {Ep2Entry.objects.filter(category=CATEGORY).count()} "
            f"row(s) in the category remain."
        )
