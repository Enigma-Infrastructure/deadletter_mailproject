"""Decode MeshNet's type tag out of stored names, and re-derive the addresses that carried it.

D71 (`docs/mesh-app.md` 53) stopped the tag reaching a name at the seam, which fixes what the system
says a character is called from then on. It does not rewrite the rows already saved: a legacy row
keeps `i_<something>` in its stored column, and its hub is addressed `/dossier/i_<something>/`.

The user chose to backfill both, on the reading that the older user base is small enough that a
changed address costs nothing: *"2 - names and slugs, there is not enough older user base to be
concerned with breakage."*

What this does, and what it deliberately does not:

* decodes ``character_name`` on ``GeneratedCharacter`` and ``CharacterDossier``;
* rebuilds a dossier's slug from its decoded name **only when the name actually carried a tag**, so
  a row this migration does not decode does not cost the site an address;
* where two rows meet at one address, the row this migration is **not** decoding keeps it, and the
  renaming row yields, taking ``-2``, ``-3``… among the rows that are moving, in pk order. That is
  the reachable case: a legacy ``i_curi`` and a post-D71 ``curi``, where the new row already holds
  the clean address and the old one moves off it. (0040's rule - lowest pk keeps the plain address -
  applied when *both* rows were moving, which this migration cannot assume);
* leaves ``raw_data`` alone. The stored document keeps its tags on purpose - it has to stay
  importable back into MeshNet.

Slug comparison is case-insensitive, for the reason 0040 records: production is MariaDB with a
case-insensitive ``utf8mb4`` collation and development is case-sensitive SQLite, so a comparison that
is case-insensitive is correct under both. Here it matters at the save, not at an ALTER: assigning
``curi`` beside an existing ``Curi`` would be accepted by SQLite and refused by the unique index on
production.

The decode is inlined rather than imported from ``character_sync_service`` so that a later change to
that service cannot change what this migration did. A name that decodes to nothing (the encoder's
``"i_"`` sentinel) is left as it is rather than blanked, and is reported.

The reverse is a no-op: the tags are gone from the data and there is no record of which rows had one.
"""

from django.db import migrations
from django.utils.text import slugify

TAGS = ("i_", "m_", "h_")


def _decode(value: str) -> str:
    text = (value or "").strip()
    if text.startswith(TAGS):
        text = text[2:].strip()
    return text


def backfill(apps, schema_editor):
    Dossier = apps.get_model("spacemarches", "CharacterDossier")
    Character = apps.get_model("spacemarches", "GeneratedCharacter")

    sheet_names = []
    dossier_changes = []
    untouched = []

    # ---- 1. sheets: the name, and nothing else ----
    for row in Character.objects.order_by("pk").iterator():
        decoded = _decode(row.character_name)
        if decoded == row.character_name:
            continue
        if not decoded:
            untouched.append(("sheet", row.pk, row.character_name))
            continue
        sheet_names.append((row.pk, row.character_name, decoded))
        row.character_name = decoded
        row.save(update_fields=["character_name"])

    # ---- 2. dossiers: the name, and the address when the name is what carried the tag ----
    renaming = []
    for row in Dossier.objects.order_by("pk").iterator():
        decoded = _decode(row.character_name)
        if decoded == row.character_name:
            continue
        if not decoded:
            untouched.append(("dossier", row.pk, row.character_name))
            continue
        renaming.append(row)

    # Everything not being decoded keeps its address, and those addresses are reserved first.
    taken = {
        slug.casefold()
        for slug in Dossier.objects.exclude(
            pk__in=[row.pk for row in renaming]
        ).values_list("slug", flat=True)
    }

    planned = {}
    for row in renaming:
        decoded = _decode(row.character_name)
        base = (
            slugify(decoded)[:140]
            or slugify(_decode(row.slug))[:140]
            or "character-%s" % row.pk
        )
        candidate, counter = base, 1
        while candidate.casefold() in taken:
            counter += 1
            candidate = "%s-%d" % (base[:140], counter)
        taken.add(candidate.casefold())
        planned[row.pk] = (decoded, candidate, row.slug)

    # Clear before assigning. `slug` is unique on its own, so a row cannot take an address that
    # another row still holds while that other row is waiting to move off it. This is why the
    # addresses in `taken` had to be reserved from the rows *not* moving, before anything moves.
    for row in renaming:
        row.slug = "zz-0041-tmp-%s" % row.pk
        row.save(update_fields=["slug"])

    for row in renaming:
        decoded, candidate, original = planned[row.pk]
        dossier_changes.append((row.pk, original, candidate, row.character_name, decoded))
        row.character_name = decoded
        row.slug = candidate
        row.save(update_fields=["character_name", "slug"])

    moved = [(pk, old, new, on, nn) for pk, old, new, on, nn in dossier_changes if old != new]
    if sheet_names or dossier_changes or untouched:
        print("")
        print("=== 0041: MeshNet type tags removed from stored names ===")
        for pk, old, new in sheet_names:
            print("  sheet   #%-6s name    %r -> %r" % (pk, old, new))
        for pk, old, new, old_name, new_name in dossier_changes:
            print(
                "  dossier #%-6s name    %r -> %r"
                % (pk, old_name, new_name)
                + ("  address %r -> %r" % (old, new) if old != new else "  (address unchanged)")
            )
        for label, pk, name in untouched:
            print("  %-7s #%-6s left alone: %r decodes to nothing" % (label, pk, name))
        print(
            "=== %d name(s) decoded, %d address(es) re-derived ==="
            % (len(sheet_names) + len(dossier_changes), len(moved))
        )


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0040_dossier_slug_globally_unique"),
    ]

    operations = [
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
