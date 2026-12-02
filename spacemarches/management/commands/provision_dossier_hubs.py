"""Give every character that predates provisioning the hub page it should have had.

Hubs are provisioned when a character comes into being, which leaves every record created
before that rule without one -- on a live site, that is all of them. This walks those records
and gives each its dossier, by the same code path new characters use, so an old character and a
new one end up with hubs of the same shape.

Idempotent: characters that already have a hub are left exactly as they are. Safe to run on
every deployment, and it reports what it did rather than silently changing records.
"""
from django.core.management.base import BaseCommand

from spacemarches.models import CharacterDossier, GeneratedCharacter
from spacemarches.services.dossier_service import ensure_dossier_for_character


class Command(BaseCommand):
    help = "Provision a hub (dossier) for every character that does not have one yet."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be provisioned and write nothing.",
        )

    def handle(self, *args, **options):
        pending = GeneratedCharacter.objects.filter(dossier__isnull=True)
        total = pending.count()
        existing = CharacterDossier.objects.count()

        if options["dry_run"]:
            self.stdout.write(
                f"{total} character(s) without a hub, {existing} hub(s) already exist. "
                "Nothing was written (--dry-run)."
            )
            return

        provisioned = 0
        for character in pending.order_by("pk").iterator():
            before = character.dossier_id
            ensure_dossier_for_character(character)
            if character.dossier_id and not before:
                provisioned += 1

        with_hubs = GeneratedCharacter.objects.filter(dossier__isnull=False).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Provisioned {provisioned} hub(s). "
                f"{with_hubs} character(s) now have one; {CharacterDossier.objects.count()} hub(s) in total."
            )
        )
