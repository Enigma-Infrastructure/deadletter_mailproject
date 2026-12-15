"""The corpus migration (docs/ep2-content-import.md section 14, D76).

The corpus landed in a pack of its own because an official pack is refused to
`can_edit_design_pack`; this moves every row under the official book pack it came from. The
corpus's CSVs are not in this repository, so these pins build a small corpus and assert the *rule*
-- by book, re-keyed, with the landing pack gone -- rather than the counts, which are the real
corpus's and live in the record.
"""

from __future__ import annotations

import importlib

from django.apps import apps
from django.test import TestCase

from spacemarches.models import DesignPack, Ep2Entry

MIGRATION = importlib.import_module(
    "spacemarches.migrations.0047_move_corpus_entries_under_the_book_packs"
)


def corpus_row(key, name, reference, **over):
    fields = {
        "source": "custom",
        "pack": "physical-augmentations",
        "entry_type": "ware",
        "category": "gear",
        "description": "Short text.",
        "is_storyteller_only": False,
        "system": {},
    }
    fields.update(over)
    return Ep2Entry.objects.create(
        entry_id=f"corpus:{key}",
        name=name,
        reference=reference,
        **fields,
    )


class CorpusMigrationTests(TestCase):
    def setUp(self) -> None:
        # The test database is seeded by a data migration, so the shipped packs are already here.
        self.crb, _ = DesignPack.objects.get_or_create(
            slug="ep-crb", defaults={"name": "EP2e Core Rulebook", "tier": "crb", "is_official": True}
        )
        self.copt, _ = DesignPack.objects.get_or_create(
            slug="ep-copt", defaults={"name": "EP2e Character Options", "tier": "copt", "is_official": True}
        )
        self.corpus, _ = DesignPack.objects.get_or_create(
            slug="corpus", defaults={"name": "Corpus", "tier": "custom"}
        )
        self.se = corpus_row("flying-car", "Flying Car", "Eclipse Phase Second Edition p. 350", design_pack=self.corpus)
        self.co = corpus_row("a-morph", "A Morph", "Eclipse Phase Character Options p. 144", design_pack=self.corpus)
        self.ms = corpus_row("a-thing", "A Thing", "Eclipse Phase Multiplicity and Synthesis p. 12", design_pack=self.corpus)
        self.fb = corpus_row("a-secret", "A Secret", "Eclipse Phase Flexbot Confidential p. 3", design_pack=self.corpus)
        self.storyteller_only = corpus_row(
            "limited", "Limited Edition", "Eclipse Phase Character Options p. 144",
            design_pack=self.corpus, is_storyteller_only=True,
        )
        self.unbooked = corpus_row("unbooked", "Unbooked", "", design_pack=self.corpus)

    def _move(self):
        MIGRATION.move(apps, None)

    def test_every_row_lands_in_the_pack_for_its_book(self):
        self._move()

        for row in (self.se, self.co, self.ms, self.fb):
            row.refresh_from_db()
        self.assertEqual(self.se.design_pack.slug, "ep-crb")
        self.assertEqual(self.co.design_pack.slug, "ep-copt")
        self.assertEqual(self.ms.design_pack.slug, "ep-mult")
        self.assertEqual(self.fb.design_pack.slug, "ep-flexbot")

    def test_the_new_packs_are_official_and_public(self):
        self._move()

        for slug in ("ep-mult", "ep-flexbot"):
            pack = DesignPack.objects.get(slug=slug)
            self.assertTrue(pack.is_official)
            self.assertTrue(pack.is_public)
            self.assertFalse(pack.is_storyteller_only)
        # The two small books are books of their own, not one shared pack.
        self.assertNotEqual(
            DesignPack.objects.get(slug="ep-mult").tier,
            DesignPack.objects.get(slug="ep-flexbot").tier,
        )

    def test_the_ids_follow_the_pack(self):
        self._move()

        self.se.refresh_from_db()
        self.co.refresh_from_db()
        self.assertEqual(self.se.entry_id, "ep-crb:flying-car")
        self.assertEqual(self.co.entry_id, "ep-copt:a-morph")
        # Nothing else may hold the id the row used to have.
        self.assertFalse(Ep2Entry.objects.filter(entry_id="corpus:flying-car").exists())

    def test_an_id_already_taken_is_not_stolen(self):
        Ep2Entry.objects.create(entry_id="ep-crb:flying-car", name="Someone else's row", category="gear")

        self._move()

        self.se.refresh_from_db()
        self.assertEqual(self.se.design_pack.slug, "corpus")
        self.assertEqual(self.se.entry_id, "corpus:flying-car")

    def test_the_storyteller_flags_are_cleared(self):
        """Storyteller-only means a Spacemarches secret, not a secret in the setting."""
        self._move()

        self.storyteller_only.refresh_from_db()
        self.assertFalse(self.storyteller_only.is_storyteller_only)

    def test_the_pack_field_is_left_alone(self):
        """The corpus's `pack` column is a book's section, which is what the shipped rows hold."""
        self._move()

        self.se.refresh_from_db()
        self.assertEqual(self.se.pack, "physical-augmentations")

    def test_the_landing_pack_is_gone_and_the_notice_travels(self):
        # A row the map could not place keeps the pack alive -- it is still where its rows are.
        self.unbooked.delete()
        self._move()

        self.assertFalse(DesignPack.objects.filter(slug="corpus").exists())
        for slug in ("ep-crb", "ep-copt", "ep-mult", "ep-flexbot"):
            pack = DesignPack.objects.get(slug=slug)
            self.assertIn("CC BY-NC-SA 4.0", pack.description)
            self.assertIn("Posthuman Studios", pack.description)

    def test_a_row_with_no_book_is_left_where_it_is(self):
        self._move()

        self.unbooked.refresh_from_db()
        self.assertEqual(self.unbooked.design_pack.slug, "corpus")
        # And while a row is left in it, the landing pack stays.
        self.assertTrue(DesignPack.objects.filter(slug="corpus").exists())

    def test_a_second_run_writes_nothing(self):
        self._move()
        before = list(Ep2Entry.objects.values_list("entry_id", "design_pack_id"))

        self._move()

        self.assertEqual(before, list(Ep2Entry.objects.values_list("entry_id", "design_pack_id")))
