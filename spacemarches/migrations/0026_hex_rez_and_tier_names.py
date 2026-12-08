# Hex Bingo: XP becomes REZ (single digits, one per tier), tiers get their EP Zone Stalkers
# colour names (Green -> Orange -> Red -> White), challenges gain an author, and a participant
# is unique per (session, user). Written by hand because the two field renames would otherwise
# need an interactive `makemigrations` answer.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0025_hexcategory_hexchallengeitem_hexsession_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(
            model_name="hexchallengeitem",
            old_name="xp_value",
            new_name="rez_value",
        ),
        migrations.AlterField(
            model_name="hexchallengeitem",
            name="rez_value",
            field=models.PositiveIntegerField(
                default=1, help_text="REZ awarded when this item is claimed (1–4)."
            ),
        ),
        migrations.AlterField(
            model_name="hexchallengeitem",
            name="difficulty",
            field=models.PositiveSmallIntegerField(
                choices=[
                    (1, "Green — Routine / Entry"),
                    (2, "Orange — Escalated / Operative"),
                    (3, "Red — Hardened / Specialist"),
                    (4, "White — TQZ / Prime"),
                ],
                db_index=True,
                default=1,
            ),
        ),
        migrations.AddField(
            model_name="hexchallengeitem",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="authored_hex_challenges",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RenameField(
            model_name="playercategoryprogress",
            old_name="xp_points",
            new_name="rez_points",
        ),
        migrations.AddConstraint(
            model_name="hexparticipant",
            constraint=models.UniqueConstraint(
                condition=models.Q(("user__isnull", False)),
                fields=("session", "user"),
                name="uniq_hex_participant_session_user",
            ),
        ),
    ]
