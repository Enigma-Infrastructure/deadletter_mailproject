"""Make a dossier's slug globally unique.

The page resolved by slug alone while the constraint was per-user, so any two dossiers could share
a public address and the second one shadowed the first. The data pass keeps the lowest pk at its
slug and renames the rest, and it reports what it renamed - because a slug is a URL, and a rename
is a broken link.

The comparison is case-insensitive on purpose. Production runs MariaDB with ``utf8mb4`` and no
collation set (``settings_production.py``), so its default collation is case-*insensitive*, and the
unique index this migration adds will reject two rows differing only in case. Development runs
SQLite, which is case-*sensitive*. Comparing case-insensitively is the stricter of the two and
therefore correct under both: it cannot let through a pair the database would refuse. Without it, a
database holding ``Curi`` and ``curi`` would pass the data pass on SQLite and fail the ALTER on
MariaDB - after the data pass had already committed, since MariaDB DDL is not transactional.

The historical model has no custom ``save``, so the per-row update below writes the slug and
nothing else; the ordering is by pk so the result is deterministic and re-runnable.

The rename branch has no test, and cannot get one through the normal suite: tests build fresh
databases where there is nothing to rename, and once this migration has run the unique constraint
makes the precondition impossible to insert. It was checked once by hand instead, against a scratch
database stepped back to 0039: three dossiers at ``vesper-nine`` (owned, owned by someone else, and
unclaimed) came out as ``vesper-nine``, ``vesper-nine-2`` and ``vesper-nine-3``, lowest pk keeping
the plain address. """

from django.db import migrations, models


def uniquify_slugs(apps, schema_editor):
    Dossier = apps.get_model("spacemarches", "CharacterDossier")
    taken = set()
    renames = []
    for dossier in Dossier.objects.order_by("pk").iterator():
        base = (dossier.slug or "").strip() or ("character-%s" % dossier.pk)
        candidate, counter = base, 1
        while candidate.casefold() in taken:
            counter += 1
            candidate = "%s-%d" % (base[:140], counter)
        taken.add(candidate.casefold())
        if candidate != dossier.slug:
            renames.append((dossier.pk, dossier.character_name, dossier.slug, candidate))
            dossier.slug = candidate
            dossier.save(update_fields=["slug"])
    if renames:
        print("")
        print("=== 0040: %d dossier slug(s) renamed, because a slug is a URL ===" % len(renames))
        for pk, name, old, new in renames:
            print("  pk=%s %r: %r -> %r" % (pk, name, old, new))
        print("=== end of renames ===")


class Migration(migrations.Migration):

    dependencies = [
        ("spacemarches", "0039_hextileclaim_retracted_at"),
    ]

    operations = [
        # Data first: the constraint may not be added while two rows still share a slug.
        migrations.RunPython(uniquify_slugs, migrations.RunPython.noop),
        migrations.AlterUniqueTogether(
            name="characterdossier",
            unique_together=set(),
        ),
        migrations.AlterField(
            model_name="characterdossier",
            name="slug",
            field=models.SlugField(max_length=160, unique=True),
        ),
    ]
