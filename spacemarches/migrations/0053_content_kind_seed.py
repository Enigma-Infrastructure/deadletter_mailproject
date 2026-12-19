"""Seed the content-kind vocabulary (D110, ``docs/mesh-app.md`` sections 121-122).

Eleven kinds a sheet can hold a line for, in the sheet's own order -- the order the "Add a line" select
has always presented, which is not the alphabet -- plus three that are **not sheet lines at all**, and
twenty aliases, one per ``Ep2Entry.category``, so **nothing stored changes value**.

The rulings behind the aliases that had none before are Ari's (2026-12-17) and are measured in section
122:

- ``substance`` (74 rows) is a gear item carrying a marker -- *"Substance is a subtype/trait ('is
  substance') - mostly of gear"* -- whose 72 same-named gear rows hold the *other half* of the same item
  (the flavour text on one, the stat line on the other). It maps to gear; the merge that joins the two
  rows is a later slice.
- ``character`` (70 rows) is an Actor Type -- *"A creature is a 'Actor Type'"* -- so it is not a sheet
  line at all: an actor is what a document's subject is, not a thing a character carries.
- ``special`` (5 rows, ``psi``) is the async sub-strains under their other spelling: measured, it holds
  Architect/Beast/Haunter/Stranger/Xenomorph against ``exovirus_substrain``'s The Architect/The
  Beast/The Haunter/The Stranger/The Swarm/The Xenomorph -- shared names 0, because of one article.
- ``misc`` (11 rows) is weapon accessories that lost their category: 10 of the 11 names already exist as
  ``weapon_accessory`` rows.
- ``movement`` (21 rows) is morph ware, so gear (Ari).
- ``environment`` (9) and ``modifier`` (16) are a place and a rule about a Test: read in the compendium,
  not carried on a sheet.

``language`` and ``motivation`` are kinds with no alias and no need of one: they are sheet lines the
corpus has no category for (a language is a bare string and a motivation is a cause and a stance).
"""
from django.db import migrations

#: (slug, label, order, sheet_kind). Order is the sheet's; the three that are not lines sit after them.
KINDS = [
    ("aptitude", "Aptitude", 1, "aptitude"),
    ("skill", "Skill", 2, "skill"),
    ("morph", "Morph", 3, "morph"),
    ("trait", "Trait", 4, "trait"),
    ("sleight", "Sleight", 5, "sleight"),
    ("gear", "Gear", 6, "gear"),
    ("language", "Language", 7, "language"),
    ("motivation", "Motivation", 8, "motivation"),
    ("rep", "Reputation", 9, "rep"),
    ("skill_pack", "Skill pack", 10, "skill_pack"),
    ("substrain", "Sub-strain", 11, "substrain"),
    ("actor", "Actor", 20, ""),
    ("environment", "Environment", 21, ""),
    ("modifier", "Success-Test Modifier", 22, ""),
]

#: (Ep2Entry.category, kind slug) -- every one of the twenty, so a category can never be unmapped.
ALIASES = [
    ("morph", "morph"),
    ("gear", "gear"),
    ("substance", "gear"),
    ("weapon_accessory", "gear"),
    ("misc", "gear"),
    ("movement", "gear"),
    ("trait", "trait"),
    ("ego", "trait"),
    ("ability", "trait"),
    ("sleight", "sleight"),
    ("skill", "skill"),
    ("know_skill", "skill"),
    ("skill_pack", "skill_pack"),
    ("rep", "rep"),
    ("aptitude_template", "aptitude"),
    ("special", "substrain"),
    ("exovirus_substrain", "substrain"),
    ("character", "actor"),
    ("environment", "environment"),
    ("modifier", "modifier"),
]


def create_vocabulary(apps, schema_editor):
    kind_model = apps.get_model("spacemarches", "ContentKind")
    alias_model = apps.get_model("spacemarches", "ContentKindAlias")
    kinds = {}
    for slug, label, order, sheet_kind in KINDS:
        kinds[slug], _ = kind_model.objects.update_or_create(
            slug=slug,
            defaults={"label": label, "order": order, "sheet_kind": sheet_kind},
        )
    for category, slug in ALIASES:
        alias_model.objects.update_or_create(category=category, defaults={"kind": kinds[slug]})


def remove_vocabulary(apps, schema_editor):
    apps.get_model("spacemarches", "ContentKindAlias").objects.all().delete()
    apps.get_model("spacemarches", "ContentKind").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("spacemarches", "0052_contentkind_contentkindalias")]

    operations = [migrations.RunPython(create_vocabulary, remove_vocabulary)]
