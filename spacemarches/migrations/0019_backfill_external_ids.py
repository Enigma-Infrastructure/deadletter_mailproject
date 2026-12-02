"""Give every sheet an identity the builder can quote back.

A record saved without an ``external_id`` cannot be matched by its next save: the builder mints
a fresh id, Django sees a stranger, and one character becomes two sheets. Rows written before
the sync service assigned one are backfilled here, derived from the row so the id a client may
already be holding keeps working.
"""
from django.db import migrations


def backfill(apps, schema_editor):
    GeneratedCharacter = apps.get_model("spacemarches", "GeneratedCharacter")
    for character in GeneratedCharacter.objects.filter(external_id="").only("pk").order_by("pk"):
        character.external_id = f"sm-{character.pk}"[:64]
        character.save(update_fields=["external_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0018_situationparticipant"),
    ]

    operations = [
        # Reversible in name only: an id is a name a client may already be quoting, so undoing
        # this would strand every builder that had learned it.
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
