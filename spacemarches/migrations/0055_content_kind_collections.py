"""Name the collection each kind lives in, and its one heading (D110.1, ``docs/mesh-app.md`` 121-122).

Eleven line kinds, so the pair ``(sheet_kind, collection)`` lives on **one row** and the readers that
used to keep their own lists -- the readout's ``READOUT_FIELDS`` headings, a card's ``COLLECTION_LABELS``,
the writer's ``LINE_FIELDS`` (kind -> document field) -- can read it instead.

The collections are the **document's** spelling, taken from the maps they replace (``egoTraits``,
``skillPacks``, ``substrains``), because that is what a reader looks up and where a merged row has to
land. The headings are the pair the two surfaces disagreed about, with the more informative word kept:
measured 2026-12-19, the sheet page said "Traits" and "Sleights" where a card said "Ego Traits" and "Psi
Sleights". Adopting the card's words means the page gained a word each and no card changed.
"""
from django.db import migrations

#: slug -> (document field, heading). The three kinds that are not sheet lines keep both blank.
COLLECTIONS = {
    "aptitude": ("aptitudes", "Aptitudes"),
    "skill": ("skills", "Skills"),
    "morph": ("morphs", "Morphs"),
    "trait": ("egoTraits", "Ego Traits"),
    "sleight": ("sleights", "Psi Sleights"),
    "gear": ("gear", "Gear"),
    "language": ("languages", "Languages"),
    "motivation": ("motivations", "Motivations"),
    "rep": ("reputations", "Reputations"),
    "skill_pack": ("skillPacks", "Skill Packs"),
    "substrain": ("substrains", "Async Powers"),
}


def name_collections(apps, schema_editor):
    kind_model = apps.get_model("spacemarches", "ContentKind")
    for slug, (collection, heading) in COLLECTIONS.items():
        kind_model.objects.filter(slug=slug).update(collection=collection, heading=heading)


def unname_collections(apps, schema_editor):
    kind_model = apps.get_model("spacemarches", "ContentKind")
    kind_model.objects.update(collection="", heading="")


class Migration(migrations.Migration):
    dependencies = [("spacemarches", "0054_contentkind_collection_contentkind_heading")]

    operations = [migrations.RunPython(name_collections, unname_collections)]
