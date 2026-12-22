"""D115.1: a line records the version of the entry it copied.

Ari, 2026-12-22: *"We should do a foundry-like system, where adding to a sheet adds the current
'active' instance. Thus it will pull the most recent errata, but will not override old sheets."*

The copy itself is written by the service that adds a line (`_store_hand_row`), so this migration adds
the column and nothing else. It stamps the lines that already exist with their entry's current version
and touches no payload -- Ari's choice of the three on offer (section 139.4): a future erratum makes
those lines *behind* rather than silently overriding them, and because `entry_version` is not a
`ROW_FIELDS` member the sixteen premade document digests stay identical.

`RunPython` is written after the `AddField` by hand rather than by `makemigrations`: D115's migration
had the removal of a field placed *before* the conversion that read it, and a generated order is not
evidence of a correct one.
"""
from django.db import migrations, models


def stamp_existing_lines(apps, schema_editor):
    """Give every line whose entry has versions the version that entry is at now."""
    SheetEntry = apps.get_model("spacemarches", "SheetEntry")
    Ep2EntryRevision = apps.get_model("spacemarches", "Ep2EntryRevision")
    newest: dict[int, int] = {}
    for entry_id, version in Ep2EntryRevision.objects.values_list("entry_id", "version"):
        newest[entry_id] = max(newest.get(entry_id, 0), version)
    for entry_id, version in newest.items():
        SheetEntry.objects.filter(entry_id=entry_id).update(entry_version=version)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0057_ep2_entry_revision"),
    ]

    operations = [
        migrations.AddField(
            model_name="sheetentry",
            name="entry_version",
            field=models.PositiveIntegerField(
                default=0,
                help_text=(
                    "Which version of the referenced entry this line's own copy came from (0 = no "
                    "copy). A line that names a design keeps the name it was added with, so an "
                    "erratum reaches new lines and leaves old sheets showing what they said."
                ),
            ),
        ),
        migrations.RunPython(stamp_existing_lines, noop),
    ]
