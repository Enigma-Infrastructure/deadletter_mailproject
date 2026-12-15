"""Move Ep2Entry rows from one category to another -- by a stated rule, not by hand.

D88 (`docs/ep2-content-import.md` §17) added the two categories the corpus's own words needed, and the
rows already in the tree have to follow: five `special` rows carry `entry_type="exovirusSubstrain"` and
belong in `exovirus_substrain`, which migration 0049 created. The move is written here, beside the
seeding commands, rather than performed by hand on one database, so the same rule runs everywhere the
content is seeded:

    manage.py reclassify_ep2_entries --from special --to exovirus_substrain --entry-type exovirusSubstrain
    manage.py reclassify_ep2_entries --from special --to exovirus_substrain --entry-type exovirusSubstrain --apply

Reports by default and writes nothing without `--apply`: a mistyped rule is read before it is a change.

**Order matters for a merged family.** The corpus import resolves a row by *(category, name, slot)*, so
run this first and the import after it: a sub-strain the corpus also carries is only recognisable once it
is in `exovirus_substrain`.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import VALID_ENTRY_CATEGORIES


class Command(BaseCommand):
    help = "Move Ep2Entry rows from one category to another, filtered by entry_type or design pack."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--from", dest="source", required=True, help="the category to move rows out of")
        parser.add_argument("--to", dest="target", required=True, help="the category to move them into")
        parser.add_argument(
            "--entry-type",
            dest="entry_type",
            default="",
            help="only rows whose entry_type matches, case-insensitively",
        )
        parser.add_argument("--pack", dest="pack", default="", help="only rows in this design pack (slug)")
        parser.add_argument("--apply", action="store_true", help="write the change; without it, report only")

    def handle(self, *args, **options) -> None:
        source = str(options["source"]).strip()
        target = str(options["target"]).strip()
        for category in (source, target):
            if category not in VALID_ENTRY_CATEGORIES:
                raise CommandError(
                    f"'{category}' is not a category the model has; see Ep2Entry.CATEGORY_CHOICES."
                )
        if source == target:
            raise CommandError("--from and --to name the same category; there is nothing to move.")

        in_source = Ep2Entry.objects.filter(category=source)
        moving = in_source
        if options["entry_type"]:
            moving = moving.filter(entry_type__iexact=str(options["entry_type"]).strip())
        if options["pack"]:
            moving = moving.filter(design_pack__slug=str(options["pack"]).strip())

        rows = list(moving.order_by("name"))
        staying = (
            in_source.exclude(pk__in=[entry.pk for entry in rows]).count() if rows else in_source.count()
        )

        self.stdout.write(f"FROM {source}: {in_source.count()} row(s) in the tree; {len(rows)} match this rule")
        for entry in rows:
            self.stdout.write(
                f"  {entry.name:<32} pack={entry.pack:<16} entry_type={entry.entry_type}"
            )

        if not options["apply"]:
            self.stdout.write(
                f"Report only: {len(rows)} row(s) would move to '{target}' and {staying} would stay in "
                f"'{source}'. Nothing was written."
            )
            return

        changed = moving.update(category=target)
        self.stdout.write(
            f"Moved {changed} row(s) from '{source}' to '{target}'; {in_source.count()} remain in "
            f"'{source}'."
        )
