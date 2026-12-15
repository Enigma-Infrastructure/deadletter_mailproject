"""Move the imported corpus entries under the official book packs.

The corpus was imported into its own `corpus` pack because an official pack is refused to
`can_edit_design_pack` (docs/ep2-content-import.md sections 12 and 14). This moves every row into
the pack for the book it came from, re-keys it (`<pack>:<key>`), clears the corpus's own
Storyteller-only flags -- that flag means a Spacemarches secret, not a secret in the Eclipse Phase
setting -- and removes the landing pack.

The two books with no shipped pack get one here: `is_official` is written only by migrations and
canonical definitions, so this is where a new official pack comes from.
"""

from django.db import migrations

CORPUS_SLUG = "corpus"

#: The book a row's `reference` names -> (pack slug, tier, pack name).
BOOKS = {
    "Eclipse Phase Second Edition": ("ep-crb", "crb", "EP2e Core Rulebook"),
    "Eclipse Phase Character Options": ("ep-copt", "copt", "EP2e Character Options"),
    "Eclipse Phase Multiplicity and Synthesis": (
        "ep-mult",
        "mult",
        "EP2e Multiplicity and Synthesis",
    ),
    "Eclipse Phase Flexbot Confidential": (
        "ep-flexbot",
        "flexbot",
        "EP2e Flexbot Confidential",
    ),
}

NOTICE = (
    "Contains entries adapted from Eclipse Phase Second Edition, Eclipse Phase Character Options, "
    "Eclipse Phase Multiplicity and Synthesis and Eclipse Phase Flexbot Confidential, (c) "
    "Posthuman Studios LLC, under CC BY-NC-SA 4.0 "
    "(https://creativecommons.org/licenses/by-nc-sa/4.0/): noncommercial, attribution required, "
    "share-alike. Each entry's `reference` names the book and page it came from."
)


def book_of(reference):
    """The book a row's reference names, or "" when it names none."""
    reference = (reference or "").strip()
    return reference.split(" p. ")[0].strip() if " p. " in reference else ""


def move(apps, schema_editor):
    DesignPack = apps.get_model("spacemarches", "DesignPack")
    Ep2Entry = apps.get_model("spacemarches", "Ep2Entry")

    corpus = DesignPack.objects.filter(slug=CORPUS_SLUG).first()
    if corpus is None:
        # Nothing to move: the state this migration produces is already the state. A deployment that
        # seeded the rows into their book packs never had a landing pack, and this is a no-op there.
        return

    packs = {}
    for book, (slug, tier, name) in BOOKS.items():
        pack = DesignPack.objects.filter(slug=slug).first()
        if pack is None:
            pack = DesignPack.objects.create(
                slug=slug,
                name=name,
                description=NOTICE,
                tier=tier,
                is_official=True,
                is_public=True,
                is_storyteller_only=False,
            )
        elif NOTICE not in (pack.description or ""):
            # The notice travels with the pack, and only once.
            pack.description = (pack.description + "\n\n" + NOTICE).strip()
            pack.save(update_fields=["description"])
        packs[book] = pack

    entries = list(Ep2Entry.objects.filter(design_pack=corpus))
    # Every id in the database except the ones being moved. Not `exclude(design_pack=corpus)`:
    # a row with no pack has a null foreign key, and SQL's NOT on a null comparison keeps it out
    # of the result -- so an id already taken by a packless row would not be seen as taken.
    moving = {entry.entry_id for entry in entries}
    taken = set(
        Ep2Entry.objects.exclude(entry_id__in=moving).values_list("entry_id", flat=True)
    )
    changed = []
    for entry in entries:
        pack = packs.get(book_of(entry.reference))
        if pack is None:
            continue
        key = entry.entry_id.split(":", 1)[1] if ":" in entry.entry_id else entry.entry_id
        new_id = f"{pack.slug}:{key}"
        if new_id in taken:
            continue
        taken.add(new_id)
        entry.design_pack = pack
        entry.entry_id = new_id
        # The corpus marked five Character Options morphs Storyteller-only. "Storyteller only" here
        # means a Spacemarches secret, not a secret in the setting: the setting's secrets are public
        # and are given with no barriers (the user, 2026-12-14).
        entry.is_storyteller_only = False
        changed.append(entry)

    if changed:
        Ep2Entry.objects.bulk_update(
            changed, ["design_pack", "entry_id", "is_storyteller_only"]
        )

    if not Ep2Entry.objects.filter(design_pack=corpus).exists():
        corpus.delete()


def noop(apps, schema_editor):
    """There is no way back: the landing pack and its rows are gone, and re-importing is the way."""
    return None


class Migration(migrations.Migration):
    dependencies = [
        ("spacemarches", "0046_designpack_corpus_book_tiers"),
    ]

    operations = [
        migrations.RunPython(move, noop),
    ]
