"""D103: the relink backfill. Brief §114.

The sheet's rows carry the **reference** the document stated; the ``entry`` is the convenience that
lets the app ask about a line (the editor's label, the catalogue lookup, the design's own name).
D98 widened the resolver -- four spellings, exact or nothing -- and the rows written before it are
still unlinked. This is the backfill.

The pins ask the command's **report** and its **write**, and one of them asks the invariant that
matters: a relink changes the *link*, not the content, so the document a sheet serves is identical
before and after.
"""

from __future__ import annotations

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import (
    DesignPack,
    Ep2Entry,
    GeneratedCharacter,
    Sheet,
    SheetEntry,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_entry_service import live_document_of

User = get_user_model()


def design(entry_id, name, pack="ep-crb"):
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug=pack),
        source="meshnet",
        pack=pack,
        entry_id=entry_id,
        name=name,
        entry_type="ware",
        category=Ep2Entry.CATEGORY_GEAR,
    )


class TheRelinkBackfill(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="relink-owner", password="pw-relink-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Relink Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Relink"}},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)
        self.sheet = Sheet.objects.create(
            dossier=self.character.dossier, character=self.character, source="pointbuy"
        )
        self.glove = design("ware:glove", "Glove")
        # The row the document stated in the *document's* spelling: the table writes
        # `pack:type:key` and the document writes `type:pack:key` (D98's seam).
        self.row = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            reference="ware:ep-crb:ware:glove",
            payload={"name": "Glove"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.already = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            reference="ep-crb:ware:coat",
            entry=self.glove,
            payload={"name": "Coat"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )

    def run_command(self, *args):
        out = StringIO()
        call_command("relink_sheet_entries", *args, stdout=out)
        return out.getvalue()

    def test_the_report_names_what_it_would_link(self):
        text = self.run_command()
        self.assertIn("1 would link", text)
        self.assertIn("Glove", text)
        self.assertIn("Report only", text)

    def test_the_report_writes_nothing(self):
        self.run_command()
        self.row.refresh_from_db()
        self.assertIsNone(self.row.entry_id)

    def test_apply_links_the_row(self):
        self.run_command("--apply")
        self.row.refresh_from_db()
        self.assertEqual(self.row.entry_id, self.glove.pk)

    def test_apply_leaves_an_already_linked_row_alone(self):
        self.run_command("--apply")
        self.already.refresh_from_db()
        self.assertEqual(self.already.entry_id, self.glove.pk)

    def test_a_reference_that_resolves_to_nothing_is_left_alone(self):
        orphan = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            reference="ware:ep-crb:ware:nothingHere",
            payload={"name": "Nothing"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.run_command("--apply")
        orphan.refresh_from_db()
        self.assertIsNone(orphan.entry_id)

    def test_an_ambiguous_reference_is_left_alone(self):
        """The resolver is exact or nothing: two designs by that key name neither.

        The ambiguity is between two *spellings* of one reference -- the document's
        ``type:pack:key`` and our table's ``pack:type:key`` -- each of which names a different row.
        """
        design("abc", "Bare Key")
        design("ep-crb:activeSkill:abc", "Table Spelling")
        ambiguous = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_SKILL,
            reference="activeSkill:ep-crb:abc",
            payload={"name": "Ambiguous"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.run_command("--apply")
        ambiguous.refresh_from_db()
        self.assertIsNone(ambiguous.entry_id)

    def test_a_hand_row_with_no_reference_is_skipped(self):
        hand = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            reference="",
            payload={"name": "By Hand"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.run_command("--apply")
        hand.refresh_from_db()
        self.assertIsNone(hand.entry_id)

    def test_the_document_is_identical_before_and_after(self):
        """The link is a convenience; the reference is the identity (D72)."""
        before = live_document_of(self.character)
        self.run_command("--apply")
        after = live_document_of(self.character)
        self.assertEqual(before, after)

    def test_the_command_can_be_aimed_at_one_character(self):
        other_owner = User.objects.create_user(username="relink-other", password="pw-relink-12345")
        other = GeneratedCharacter.objects.create(
            user=other_owner,
            character_name="Other Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {}},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(other)
        other_sheet = Sheet.objects.create(
            dossier=other.dossier, character=other, source="pointbuy"
        )
        other_row = SheetEntry.objects.create(
            sheet=other_sheet,
            kind=SheetEntry.KIND_GEAR,
            reference="ware:ep-crb:ware:glove",
            payload={"name": "Glove"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.run_command(f"--character={self.character.pk}", "--apply")
        other_row.refresh_from_db()
        self.row.refresh_from_db()
        self.assertIsNone(other_row.entry_id)
        self.assertEqual(self.row.entry_id, self.glove.pk)
