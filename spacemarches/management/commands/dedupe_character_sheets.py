"""Report, and optionally remove, sheets that are the same draft saved twice.

One character became two sheets whenever a draft was written anonymously and then written again
as an owned sheet: the rows share an ``external_id``, and the second hub that came with them was
named after whatever the builder called the draft. The sync service no longer does this, so this
command exists for the rows that predate the fix.

It is a report by default. Removal is opt-in, because the twin it removes is somebody's draft:
this is careful about which rows it will touch and says so about the ones it will not.

    manage.py dedupe_character_sheets                 # report only
    manage.py dedupe_character_sheets --apply         # remove the twins it is sure about
    manage.py dedupe_character_sheets --apply --max-age-hours 0   # ignore the age guard
"""
from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from spacemarches.services.character_sync_service import _unwrap_tagged_text
from spacemarches.models import GeneratedCharacter


def _content(character: GeneratedCharacter) -> str:
    """The part of a row that can be compared: what it holds, not when it was touched."""
    import json

    return json.dumps(
        {
            # Decoded, because this is a name and a name never keeps MeshNet's type tag (D71,
            # `docs/mesh-app.md` 53). Rows written before that fix still carry it in the stored
            # column, and a row saved since does not, so comparing the raw string would read one
            # character as two - and reading one character as two is the thing this command exists
            # to undo.
            "character_name": _unwrap_tagged_text(character.character_name),
            "source_system": character.source_system,
            "raw_data": character.raw_data if isinstance(character.raw_data, dict) else None,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


class Command(BaseCommand):
    help = "Report sheets sharing an external_id (one draft saved twice), and optionally remove the twins."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Remove the unclaimed twins, and any hub they leave empty. Without this, nothing is written.",
        )
        parser.add_argument(
            "--max-age-hours",
            type=float,
            default=24.0,
            help="Leave unclaimed rows touched more recently than this alone: a live draft is not litter.",
        )

    def handle(self, *args, **options):
        apply_changes: bool = options["apply"]
        max_age = timedelta(hours=float(options["max_age_hours"]))
        cutoff = timezone.now() - max_age

        groups: dict[str, list[GeneratedCharacter]] = {}
        for character in (
            GeneratedCharacter.objects.exclude(external_id="")
            .select_related("dossier")
            .order_by("pk")
        ):
            groups.setdefault(character.external_id, []).append(character)

        twins = {key: rows for key, rows in groups.items() if len(rows) > 1}
        if not twins:
            self.stdout.write("No shared identities: every sheet stands alone.")
            return

        self.stdout.write(
            f"{len(twins)} shared identit{'y' if len(twins) == 1 else 'ies'} found."
            + ("" if apply_changes else " Report only -- pass --apply to remove the twins.")
        )

        kept = removed = orphaned_hubs = 0
        for external_id, rows in sorted(twins.items()):
            owned = [r for r in rows if r.user_id is not None]
            unclaimed = [r for r in rows if r.user_id is None]
            self.stdout.write(f"\nexternal_id {external_id}: {len(rows)} rows")
            for row in rows:
                mark = "owned" if row.user_id is not None else "unclaimed"
                self.stdout.write(
                    f"  #{row.pk} {mark:9} {row.character_name[:40]:42} "
                    f"dossier={row.dossier_id} updated={row.updated_at:%Y-%m-%d %H:%M}"
                )

            if len(owned) != 1:
                self.stdout.write(
                    self.style.WARNING(
                        "  skipped: needs a person -- this is not one owned sheet with twins."
                    )
                )
                continue

            keeper = owned[0]
            keepable = _content(keeper)
            for twin in unclaimed:
                if twin.updated_at > cutoff:
                    self.stdout.write(
                        self.style.WARNING(
                            f"  skipped #{twin.pk}: touched in the last "
                            f"{options['max_age_hours']}h, so it may be somebody's live draft."
                        )
                    )
                    continue
                if _content(twin) != keepable:
                    self.stdout.write(
                        self.style.WARNING(
                            f"  skipped #{twin.pk}: its content differs from #{keeper.pk}, so it may "
                            f"hold a newer save. Merge by hand if it does."
                        )
                    )
                    continue

                twin_dossier = twin.dossier
                if not apply_changes:
                    self.stdout.write(
                        f"  would remove #{twin.pk} (identical to #{keeper.pk}) and its hub "
                        f"#{getattr(twin_dossier, 'pk', None)} if that hub is left empty."
                    )
                    removed += 1
                    continue

                with transaction.atomic():
                    twin.delete()
                    removed += 1
                    if (
                        twin_dossier is not None
                        and twin_dossier.user_id is None
                        and not twin_dossier.generated_characters.exists()
                        and not twin_dossier.censuses.exists()
                    ):
                        # The hub came with the draft rather than with the character: an empty
                        # hub nobody owns is the duplicate the reader actually noticed.
                        twin_dossier.delete()
                        orphaned_hubs += 1

            kept += 1

        verb = "removed" if apply_changes else "would be removed"
        self.stdout.write(
            f"\n{kept} sheet(s) kept with their hub, {removed} twin(s) {verb}, "
            f"{orphaned_hubs} empty hub(s) deleted."
        )
        if not apply_changes and removed:
            self.stdout.write("Nothing was written. Re-run with --apply to carry it out.")

