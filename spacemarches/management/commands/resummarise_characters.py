"""Name the summaries of characters saved before our table was read (D91).

The summary of a character is **computed once, at save time, and stored** -- that is what the export,
the hub's card and the public review page read. D91 taught the writer to ask our table for the names
of the designs a character carries, so a character saved from now on shows "Autocook" where it used
to show nothing at all. A character saved *before* that cannot be fixed by the writer: its stored
summary has already lost the entry, and no page rebuilds it.

This is that rebuild, and it is a command rather than a migration because the summary is derived from
a document, not a fact about a row:

    manage.py resummarise_characters
    manage.py resummarise_characters --apply
    manage.py resummarise_characters --character 7 --apply

Reports by default and writes nothing without `--apply`, in the pattern of `reclassify_ep2_entries`:
a backfill that rewrites every summary in the table is worth reading before it is a change.

**What it does not touch.** The character's own name, the document, and the sheet's rows. Only the
stored summary is rewritten, and only where it differs.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from spacemarches.models import GeneratedCharacter
from spacemarches.services.character_sync_service import extract_point_buy_summary, table_design_names


def _without_name(summary: dict) -> dict:
    """The summary's contents, minus the one field this command does not decide."""
    return {key: value for key, value in summary.items() if key != "character_name"}


class Command(BaseCommand):
    help = "Recompute a character's stored summary from its document and our table of designs."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--character",
            dest="character_pk",
            type=int,
            default=0,
            help="only this character, by id",
        )
        parser.add_argument(
            "--apply", action="store_true", help="write the new summaries; without it, report only"
        )

    def handle(self, *args, **options) -> None:
        names = table_design_names()
        characters = GeneratedCharacter.objects.all()
        character_pk = int(options.get("character_pk") or 0)
        if character_pk:
            characters = characters.filter(pk=character_pk)
            if not characters.exists():
                self.stdout.write(f"No character with id {character_pk}.")
                return

        changes: list[tuple[GeneratedCharacter, dict]] = []
        for character in characters.order_by("pk"):
            raw = character.raw_data if isinstance(character.raw_data, dict) else {}
            if not raw:
                continue
            stored = character.summary if isinstance(character.summary, dict) else {}
            summary = extract_point_buy_summary(raw, names=names)
            # The character's own name is not the summary's to decide: the writer took it from the
            # body, and a document's tagged name is not a name to second-guess here.
            if stored.get("character_name"):
                summary["character_name"] = stored["character_name"]
            if _without_name(stored) == _without_name(summary):
                continue

            changes.append((character, summary))
            for key in sorted(set(stored) | set(summary)):
                if key == "character_name":
                    continue
                before = stored.get(key)
                after = summary.get(key)
                if before == after:
                    continue
                self.stdout.write(
                    f"  character {character.pk} '{character.character_name}': {key} "
                    f"{before!r} -> {after!r}"
                )

        if not options["apply"]:
            self.stdout.write(
                f"Report only: {len(changes)} character(s) would be re-summarised. Nothing was written."
            )
            return

        for character, summary in changes:
            character.summary = summary
            character.save(update_fields=["summary", "updated_at"])
        self.stdout.write(f"Re-summarised {len(changes)} character(s).")
