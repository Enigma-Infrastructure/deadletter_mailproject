"""Report what a sheet's rows are: the faults D72 gives an answer to, and the counts that are not faults.

D72 made the rows the record, so what is worth checking is not whether the rows match the document --
for a converted sheet they are *supposed* to differ, because `raw_data` is the copy the first save
froze as insurance. See `docs/mesh-app.md` section 60 for the brief and section 61 for the as-built.

    manage.py check_sheet_rows                     # every sheet
    manage.py check_sheet_rows --sheet 12          # one sheet
    manage.py check_sheet_rows --quiet             # the faults, nothing else

It writes nothing. The exit code is non-zero for a fault only, so this can gate a promotion rather
than shout at one: a fault is a decision, and repairing it means choosing which side is right.
"""

from __future__ import annotations

import sys
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from spacemarches.models import Sheet, SheetEntry
from spacemarches.services.sheet_entry_service import (
    ROW_FIELDS,
    conversion_of,
    document_to_rows,
    marker_of,
    resolve_entries,
    rows_to_document,
)

class Command(BaseCommand):
    help = (
        "Report a sheet's rows: the three faults (round trip, marker, owner) and three counts "
        "(unresolved references, rows per source, custom lines). Writes nothing."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--sheet",
            action="append",
            type=int,
            default=None,
            help="Check only this sheet id. Repeat for several.",
        )
        parser.add_argument(
            "--examples",
            type=int,
            default=10,
            help="How many unresolved references to name (default: 10).",
        )
        parser.add_argument(
            "--quiet",
            action="store_true",
            help="Print the faults only; the counts still decide the exit code.",
        )

    def handle(self, *args, **options):
        sheets = Sheet.objects.select_related("dossier", "character").order_by("id")
        if options["sheet"]:
            sheets = sheets.filter(pk__in=options["sheet"])
            missing = sorted(set(options["sheet"]) - {sheet.pk for sheet in sheets})
            if missing:
                raise CommandError("no such sheet: " + ", ".join(str(pk) for pk in missing))

        faults: list[str] = []
        counts: Counter = Counter()
        unresolved: Counter = Counter()
        by_source: Counter = Counter()

        for sheet in sheets:
            counts["sheets"] += 1
            conversion = conversion_of(sheet)
            rebuilt = rows_to_document(conversion)
            counts["rows"] += len(conversion.rows)

            # 1. The converter's canary: the document rebuilt from the rows has to read back into the
            #    same document. This is about the pair, not about the sheet -- the rows are the record,
            #    so a sheet that differs from the document it started as is not a fault, and this
            #    deliberately cannot see it.
            #
            #    Compared as documents rather than as row lists, which D74 had to correct: a writer that
            #    holds one line appends its row at the end of the row list, while the document it belongs
            #    in comes back with that line inside its own collection, so a row-list comparison reported
            #    a fault for a change that was perfectly sound. Documents also have no `source` in them,
            #    which retires the exclusion this check used to need for that field.
            again = document_to_rows(
                rebuilt, source=conversion.source or SheetEntry.SOURCE_POINTBUY
            )
            if rows_to_document(again) != rebuilt:
                faults.append(
                    f"sheet {sheet.pk}: the rows do not survive a round trip through the document"
                )

            # 2. The marker is written from one value and read as two (the document's, by a roll; the
            #    column's, by the timeline). A disagreement means a writer wrote one of them.
            if marker_of(rebuilt) != sheet.revision:
                faults.append(
                    f"sheet {sheet.pk}: revision column says {sheet.revision}, "
                    f"the document says {marker_of(rebuilt)}"
                )

            # 3. BD7: the hub owns the sheet, the character wears it. A character that moved leaves a
            #    sheet no reader of its new hub can reach.
            if sheet.character_id and sheet.character.dossier_id != sheet.dossier_id:
                faults.append(
                    f"sheet {sheet.pk}: the character's hub is {sheet.character.dossier_id}, "
                    f"the sheet's is {sheet.dossier_id}"
                )

            # The insurance copy lives on the *character* -- it is the document rows replace -- so a
            # sheet with no actor has none by construction rather than by loss, and the two are
            # counted apart.
            if sheet.character_id is None:
                counts["without_an_actor"] += 1
            elif not sheet.character.raw_data:
                counts["without_an_insurance_copy"] += 1
            if not sheet.source:
                counts["without_a_source"] += 1

            entries = list(sheet.entries.all())
            # Asked the way the converter asks it, so a compendium that has gained the entry since the
            # save is not reported as a gap that is already gone -- and asked once for the sheet rather
            # than once per row (`AGENTS.md` §5 rule 29).
            resolvable = resolve_entries(
                entry.reference for entry in entries if entry.reference and entry.entry_id is None
            )
            for entry in entries:
                by_source[entry.source or "(none)"] += 1
                if not entry.reference:
                    counts["custom_lines"] += 1
                elif entry.entry_id is None:
                    if resolvable[entry.reference] is None:
                        unresolved[entry.reference] += 1
                    else:
                        counts["unlinked_but_resolvable_now"] += 1

        if not options["quiet"]:
            self._report(counts, by_source, unresolved, options["examples"])
        if faults:
            self.stdout.write(f"FAULTS: {len(faults)}")
            for fault in faults:
                self.stdout.write(f"  {fault}")
            sys.exit(1)
        self.stdout.write("FAULTS: 0")
        return

    def _report(self, counts, by_source, unresolved, examples):
        self.stdout.write(
            f"SHEETS CHECKED: {counts['sheets']} sheet(s), {counts['rows']} rows"
        )
        if by_source:
            self.stdout.write(
                "  by source: "
                + ", ".join(f"{name} {count}" for name, count in by_source.most_common())
            )
        self.stdout.write(
            f"  custom lines (no reference, D72's custom fields): {counts['custom_lines']}"
        )
        self.stdout.write(
            f"  unresolved references: {sum(unresolved.values())} "
            f"({counts['unlinked_but_resolvable_now']} more are unlinked but resolve now)"
        )
        self.stdout.write(
            f"  without an insurance copy: {counts['without_an_insurance_copy']}"
            f"   without a source: {counts['without_a_source']}"
            f"   without an actor (a location's or a polity's): {counts['without_an_actor']}"
        )
        for reference, count in unresolved.most_common(examples):
            self.stdout.write(f"    {reference}: {count}")
