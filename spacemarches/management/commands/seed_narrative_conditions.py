"""Seed the narrative condition vocabulary.

The vocabulary is *data*, not an enum, because it is a campaign's language rather than a
fact about the software: a table that says "Hobbled" and a table that says "Walking
Wounded" are running the same machine. Edit this file, re-run it, and every sheet that
carries a condition picks up the new wording, because a sheet stores the slug and the
wording is resolved when it is read.

Two scopes, and the difference is the whole point:

* ``durable`` -- the coarse states a campaign carries between sessions. A sheet holds
  exactly one at a time. This is what a scenario's outcome collapses into.
* ``situational`` -- states of being *inside* something (a chase, a fight, planning).
  They end with the scenario, so a sheet refuses them; scenarios will hold them.

Idempotent: re-running updates wording and ordering in place. ``--prune`` deactivates
conditions that have left the list without deleting them, since sheets may still carry
the slug and a deleted row would turn history into an error.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from spacemarches.models import NarrativeCondition

DURABLE = NarrativeCondition.SCOPE_DURABLE
SITUATIONAL = NarrativeCondition.SCOPE_SITUATIONAL

# (slug, name, order, severity, default, terminal, description, mechanical note)
CONDITIONS = [
    (
        "unscathed",
        "Unscathed",
        10,
        0,
        True,
        False,
        "The default state, on entering and on leaving a scenario. Nothing is currently "
        "wrong with this character.",
        "",
    ),
    (
        "captured",
        "Captured",
        20,
        2,
        False,
        False,
        "Tied up, chained down, handcuffed, escorted. However it happened, this character "
        "is narratively stuck in place until released or escaped.",
        "Cannot leave of their own accord.",
    ),
    (
        "hobbled",
        "Hobbled",
        30,
        3,
        False,
        False,
        "A wound that mattered has left this character less capable than they were.",
        "Reduced mobility.",
    ),
    (
        "mutilated",
        "Mutilated",
        40,
        4,
        False,
        False,
        "It shows. The damage is visible and lasting, and the character is diminished by "
        "it until something repairs them properly.",
        "Reduced resilience.",
    ),
    (
        "unconscious",
        "Unconscious",
        50,
        5,
        False,
        False,
        "Asleep, or knocked over the head and dragged somewhere. Out of play until they "
        "wake, wherever that turns out to be.",
        "Out of play.",
    ),
    (
        "incapacitated",
        "Incapacitated",
        60,
        6,
        False,
        False,
        "Broken physically or mentally: movement is pain, standing is pain, only simple "
        "actions are left.",
        "Simple actions only.",
    ),
    (
        "doomed",
        "Doomed",
        70,
        8,
        False,
        False,
        "Marked. Something is coming for this character with single-minded intent, and "
        "staying quiet about it is the only thing that has ever helped.",
        "Pursued. No statistic saves them.",
    ),
    (
        "dead",
        "Dead",
        90,
        10,
        False,
        True,
        "Dead, and not coming back through anything this character arranged in advance.",
        "Out of play.",
    ),
    (
        "written_off",
        "Written off",
        95,
        10,
        False,
        True,
        "Dead but not confirmed: carted off, left to bleed out off-screen, vanished into a "
        "hospital upstate. Out of this story, but the paperwork has not caught up.",
        "Out of play, unresolved.",
    ),
    # Situational: they belong to a scenario, which is why a sheet refuses them.
    (
        "off_screen",
        "Off-screen",
        10,
        0,
        False,
        False,
        "Somewhere the camera is not watching. Suitable for talking shop about the next "
        "move, and quieter than most places for it.",
        "",
    ),
    (
        "planning",
        "Planning",
        20,
        0,
        False,
        False,
        "Working out what to do about the situation, at length, with the clock running.",
        "",
    ),
    (
        "exploring",
        "Exploring",
        30,
        0,
        False,
        False,
        "Actively looking for something, in a place that may be looking back.",
        "",
    ),
    (
        "chase_scene",
        "Chase",
        40,
        1,
        False,
        False,
        "Running, with someone in pursuit. What matters here is who is fastest and who "
        "knows the ground.",
        "",
    ),
    (
        "fight_scene",
        "Fight",
        50,
        1,
        False,
        False,
        "The time for running is over. What matters here is who is armed, and who is "
        "standing where.",
        "",
    ),
]

SCOPES = {
    "unscathed": DURABLE,
    "captured": DURABLE,
    "hobbled": DURABLE,
    "mutilated": DURABLE,
    "unconscious": DURABLE,
    "incapacitated": DURABLE,
    "doomed": DURABLE,
    "dead": DURABLE,
    "written_off": DURABLE,
    "off_screen": SITUATIONAL,
    "planning": SITUATIONAL,
    "exploring": SITUATIONAL,
    "chase_scene": SITUATIONAL,
    "fight_scene": SITUATIONAL,
}


class Command(BaseCommand):
    help = "Create or update the narrative condition vocabulary (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--prune",
            action="store_true",
            help="Deactivate conditions that are no longer in this list (never deletes).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        created = updated = deactivated = 0
        slugs = []
        for slug, name, order, severity, is_default, terminal, description, note in CONDITIONS:
            slugs.append(slug)
            _, was_created = NarrativeCondition.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "description": description,
                    "mechanical_note": note,
                    "scope": SCOPES[slug],
                    "severity": severity,
                    "is_terminal": terminal,
                    "order": order,
                    "is_active": True,
                },
            )
            created += int(was_created)
            updated += int(not was_created)
        if options["prune"]:
            deactivated = (
                NarrativeCondition.objects.exclude(slug__in=slugs)
                .filter(is_active=True)
                .update(is_active=False)
            )
        if options["verbosity"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"narrative conditions: {created} created, {updated} updated, "
                    f"{deactivated} deactivated"
                )
            )
        if not NarrativeCondition.objects.filter(slug="unscathed").exists():
            self.stderr.write(
                "warning: no 'unscathed' condition exists; sheets that carry no condition "
                "will have nothing to resolve their default to"
            )