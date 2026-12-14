"""Pins for a sheet's rows: what a line names, what it keeps, and what it keeps when the target goes.

Slice 1 of D72 (`docs/mesh-app.md` 54). The renderer is not re-pointed here, so nothing in this file
asserts what the sheet *displays*; these are the model's own invariants, and the ones the converter
and the renderer change will lean on.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import CharacterDossier, Ep2Entry, SheetEntry


class SheetEntryModelTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="sheet-entry-owner",
            password="not-a-real-password",
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Row Holder",
            slug="row-holder-sheet-entry",
        )

    def test_a_line_may_carry_its_own_content_with_no_entry_behind_it(self):
        """A custom line is a line: its own fields, with nothing in the compendium behind it.

        This is the "custom fields" half of the premise, and it has to stand on its own -- a sheet
        a player typed in has no compendium entry to point at and is not therefore second class.
        """
        row = SheetEntry.objects.create(
            dossier=self.dossier,
            kind=SheetEntry.KIND_MOTIVATION,
            payload={"cause": "Acceptance", "supportCause": True},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.assertIsNone(row.entry)
        self.assertEqual(row.payload["cause"], "Acceptance")
        self.assertEqual(row.source, "hand_submitted")

    def test_a_line_may_name_a_compendium_entry(self):
        """The compendium half of the premise: a line links, and does not restate the name."""
        entry = Ep2Entry.objects.create(
            entry_id="activeSkill:ep-crb:test-fray",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
        )
        row = SheetEntry.objects.create(
            dossier=self.dossier,
            kind=SheetEntry.KIND_SKILL,
            entry=entry,
            reference="activeSkill:ep-crb:test-fray",
            points=90,
            source=SheetEntry.SOURCE_IMPORT,
        )
        self.assertEqual(row.entry.name, "Fray")
        # The row carries an identity and a number, and no name of its own: the name it shows is
        # the entry's, which is the difference between a link and a copy.
        self.assertNotIn("Fray", row.reference)
        self.assertEqual(row.payload, {})

    def test_deleting_the_entry_leaves_the_reference_behind_to_report(self):
        """An unmatched reference has to stay *sayable*, so the link is SET_NULL, not a cascade.

        The alternative -- refusing the delete -- would put a player's sheet in the way of
        reseeding the corpus, and a cascade would take the line off the sheet without a word.
        """
        entry = Ep2Entry.objects.create(
            entry_id="gear:ep-crb:test-grip-pads",
            name="Grip Pads",
            category=Ep2Entry.CATEGORY_GEAR,
            pack="ep-crb",
        )
        row = SheetEntry.objects.create(
            dossier=self.dossier,
            kind=SheetEntry.KIND_GEAR,
            entry=entry,
            reference="gear:ep-crb:test-grip-pads",
            source=SheetEntry.SOURCE_IMPORT,
        )
        entry.delete()
        row.refresh_from_db()
        self.assertIsNone(row.entry)
        self.assertEqual(row.reference, "gear:ep-crb:test-grip-pads")

    def test_deleting_the_dossier_takes_its_lines_with_it(self):
        """The dossier is the entity a sheet hangs off (BD1), so its lines go with it."""
        SheetEntry.objects.create(
            dossier=self.dossier,
            kind=SheetEntry.KIND_GEAR,
            source=SheetEntry.SOURCE_POINTBUY,
        )
        self.dossier.delete()
        self.assertEqual(SheetEntry.objects.count(), 0)

    def test_lines_come_back_in_the_order_they_went_in(self):
        """A readout list is shown in the document's order, so the rows have to keep it.

        Skills are re-sorted by the renderer and skill packs have fixed slots, but a gear list or a
        language list is shown in the order the document held it, and no row has a sortable label
        to fall back on.
        """
        made = [
            SheetEntry.objects.create(
                dossier=self.dossier,
                kind=SheetEntry.KIND_GEAR,
                payload={"name": name},
                source=SheetEntry.SOURCE_POINTBUY,
            )
            for name in ("Grip Pads", "Smartlink", "Vacsuit")
        ]
        self.assertEqual(
            [row.pk for row in SheetEntry.objects.filter(dossier=self.dossier)],
            [row.pk for row in made],
        )
