"""Relink the sheet's rows to the designs they name (D103).

A sheet's line carries the **reference** the source document stated, and the ``entry`` is the
convenience: the row it points at in our table of designs. D72 made the reference the identity --
"a row that holds a name instead of a link keeps a stale name the day the design is renamed" -- and
so the reference is what the document holds and what the export writes back.

The link is what lets the rest of the app *ask* about a line: the editor's label, the catalogue
lookup, the design's own name, the erratum's door. A row whose reference nothing resolved when it
was written carries no link, and the line is then a reference the app cannot talk about.

D98 widened the resolver -- four spellings of a reference, exact or nothing -- and the rows written
before it are still unlinked. This is the backfill that note deferred:

    manage.py relink_sheet_entries
    manage.py relink_sheet_entries --apply
    manage.py relink_sheet_entries --character 42 --apply

Reports by default and writes nothing without ``--apply``, in the pattern of
``resummarise_characters`` and ``reclassify_ep2_entries``: a backfill that touches every row in the
table is worth reading before it is a change.

**What it does not touch.** The reference, the payload, the points, the document and the sheet's
revision marker. A relink changes the *link*, not the content -- the document a sheet serves is
byte-identical before and after -- so it records no state on the rail.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from spacemarches.models import SheetEntry
from spacemarches.services.sheet_entry_service import resolve_entries


class Command(BaseCommand):
    help = "Link the sheet rows whose reference now resolves to a design in our table."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--character",
            dest="character_pk",
            type=int,
            default=0,
            help="only this character's sheet, by id",
        )
        parser.add_argument(
            "--apply", action="store_true", help="write the links; without it, report only"
        )

    def handle(self, *args, **options) -> None:
        rows = SheetEntry.objects.select_related("sheet__character").all()
        character_pk = int(options.get("character_pk") or 0)
        if character_pk:
            rows = rows.filter(sheet__character_id=character_pk)

        candidates = [
            row for row in rows if not row.entry_id and row.reference
        ]
        references = {row.reference for row in candidates}
        resolved = resolve_entries(references) if references else {}
        linkable = [
            (row, resolved[row.reference])
            for row in candidates
            if row.reference in resolved and resolved[row.reference] is not None
        ]
        unresolved = sorted(
            reference for reference in references if resolved.get(reference) is None
        )

        self.stdout.write(
            f"{len(rows)} stored row(s); {len(candidates)} carry a reference and no link; "
            f"{len(linkable)} would link; {len(unresolved)} reference(s) resolve to nothing."
        )
        for row, entry in linkable:
            character = row.sheet.character if row.sheet_id else None
            owner = character.character_name if character else "(no character)"
            self.stdout.write(
                f"  {owner} / row {row.pk} / {row.kind}: {row.reference} -> {entry.name} "
                f"({entry.design_pack.slug}:{entry.entry_id})"
            )
        for reference in unresolved:
            self.stdout.write(f"  unresolved: {reference}")

        if not options.get("apply"):
            self.stdout.write("Report only. Nothing was written.")
            return

        written = 0
        for row, entry in linkable:
            row.entry = entry
            row.save(update_fields=["entry", "updated_at"])
            written += 1
        self.stdout.write(f"Linked {written} row(s).")
