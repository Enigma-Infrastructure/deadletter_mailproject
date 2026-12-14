"""The rows hang off a Sheet, and a Sheet belongs to a character.

Slice 1 (0042) put `SheetEntry` on the dossier. That was wrong, and nothing is deployed to be wrong
about. A sheet has always belonged to a *character*: `GeneratedCharacter.raw_data` is the document
these rows replace, and `SheetRevision` versions that same document. A dossier is the bucket above
it (BD1) and may hold more than one character -- the embed addresses one by pk
(`dossier/<slug>/sheet/<sheet_pk>/`), and the review publishes a dossier's *sheets*, plural. Rows on
the dossier would pool two characters' lines into one bucket.

`SheetEntry` has never held a row anywhere, here or on the server, so the old column is removed
rather than carried over: there is no data to preserve, and no default that would mean anything.
That is also why this migration is hand-written instead of generated -- the autodetector reads
`dossier` -> `sheet` as a rename, and it cannot add a non-nullable column without a default.

`Sheet` is created here rather than in a slice of its own because the rows need somewhere to hang:
it is the record that holds what a row cannot, which is the source document's remainder, the sheet's
own source, and the revision marker the timeline is built from.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0042_add_sheet_entry"),
    ]

    operations = [
        migrations.CreateModel(
            name="Sheet",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "remainder",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        help_text="The source document's parts that are not lines, kept so a round trip is exact.",
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("lifepath", "Life Path"),
                            ("pointbuy", "Point Buy"),
                            ("import", "Imported"),
                            ("hand_submitted", "Hand submitted"),
                        ],
                        help_text="Which method produced the sheet. The same four the rows use.",
                        max_length=32,
                    ),
                ),
                (
                    "revision",
                    models.PositiveIntegerField(
                        default=0,
                        help_text="The revision marker the document carried, stored rather than inferred.",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "character",
                    models.OneToOneField(
                        help_text="The character whose sheet this is. A dossier may hold more than one.",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="sheet",
                        to="spacemarches.generatedcharacter",
                    ),
                ),
            ],
            options={
                "ordering": ["character_id"],
            },
        ),
        migrations.RemoveIndex(
            model_name="sheetentry",
            name="sm_sheet_entry_d_kind_idx",
        ),
        migrations.RemoveField(
            model_name="sheetentry",
            name="dossier",
        ),
        migrations.AddField(
            model_name="sheetentry",
            name="sheet",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="entries",
                to="spacemarches.sheet",
            ),
        ),
        migrations.AddIndex(
            model_name="sheetentry",
            index=models.Index(fields=["sheet", "kind"], name="sm_sheet_entry_s_kind_idx"),
        ),
    ]
