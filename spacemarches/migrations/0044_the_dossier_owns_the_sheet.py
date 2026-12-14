"""The dossier owns the sheet; the character is the actor wearing it.

BD1: a dossier is the tracked entity and a character is one kind of it. The sheet belongs to the
tracked entity, so a dossier whose kind is a location, a threat or a polity can have one, and a
dossier may hold several -- one per actor, which is the snapshot model `sheet-lifecycle-model.md`
records: *"each sheet is an 'actor' of the larger bucket"*.

`character` survives as the actor's name, and becomes nullable because not every sheet has one: a
location's has no character to name. It is `SET_NULL` rather than `CASCADE` because removing the actor
does not remove the tracked entity's sheet -- the sheet stays, unnamed. The dossier's own `CASCADE` is
what makes the ownership real: deleting the tracked entity takes its sheets and their rows.

The owner arrives in three steps rather than one, which is the difference between a migration that
works and one that only works on an empty table. It cannot be added `NOT NULL` directly: the
autodetector cannot infer it either (which is why this file is hand-written -- no default would mean
anything), and on a database that already holds sheets the column would arrive null and the constraint
would refuse the rebuild. So the column is added nullable, the owners are adopted from the characters
that always carried them, and the constraint lands once every row has one. The table is created two
migrations earlier in the same unpushed batch, so on the server there is nothing to adopt and nothing
to lose -- but a developer's database is not the server's, and a hard failure under MariaDB does not
roll back.
"""

import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


def adopt_the_owners(apps, schema_editor):
    """Give every standing sheet the owner it always had, read through its character.

    A sheet could only be reached through a character before this migration, so its owner is that
    character's dossier. A sheet whose character has none cannot be given one -- `character.dossier`
    is `SET_NULL`, so a character outlives its hub -- and is removed rather than left unowned, because
    the sheets that remain are what the later writes hang off.
    """
    Sheet = apps.get_model("spacemarches", "Sheet")
    Sheet.objects.filter(
        Q(character__isnull=True) | Q(character__dossier__isnull=True)
    ).delete()
    for sheet in Sheet.objects.select_related("character").filter(dossier__isnull=True):
        sheet.dossier_id = sheet.character.dossier_id
        sheet.save(update_fields=["dossier"])


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0043_the_sheet_is_the_characters"),
    ]

    operations = [
        migrations.AddField(
            model_name="sheet",
            name="dossier",
            field=models.ForeignKey(
                help_text="The tracked entity this sheet belongs to (BD1). One dossier may have several.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="sheets",
                to="spacemarches.characterdossier",
            ),
        ),
        migrations.RunPython(adopt_the_owners, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="sheet",
            name="dossier",
            field=models.ForeignKey(
                help_text="The tracked entity this sheet belongs to (BD1). One dossier may have several.",
                on_delete=django.db.models.deletion.CASCADE,
                related_name="sheets",
                to="spacemarches.characterdossier",
            ),
        ),
        migrations.AlterField(
            model_name="sheet",
            name="character",
            field=models.OneToOneField(
                blank=True,
                help_text="The character wearing this sheet, when it is a character's. A location has none.",
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="sheet",
                to="spacemarches.generatedcharacter",
            ),
        ),
        migrations.AlterModelOptions(
            name="sheet",
            options={"ordering": ["dossier_id", "id"]},
        ),
    ]
