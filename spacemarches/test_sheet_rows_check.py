"""The rows check: the three faults it can see, the counts it reports, and that reporting is all.

D73 (`docs/mesh-app.md` 60 for the brief, 61 for the as-built). The pin that matters most is the
first one: this sheet's rows and its frozen `raw_data` *differ on purpose*, so the check a reader
would reach for first -- compare the two -- reports a fault on a sheet that is perfectly healthy.
"""

import io

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

from spacemarches.admin import SheetEntryInline
from spacemarches.models import Ep2Entry, GeneratedCharacter, Sheet, SheetEntry
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_entry_service import (
    conversion_of,
    rows_to_document,
    store_document,
)
from spacemarches.test_sheet_entries import RICH

User = get_user_model()


class SheetRowsCheckTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="rows-owner", password="pw-rows-check-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)
        # One reference the compendium answers to, and RICH also carries one nothing does.
        Ep2Entry.objects.create(
            entry_id="activeSkill:ep-crb:7O13YYJMcejRbw1T",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
        )
        store_document(self.character, RICH)
        self.sheet = Sheet.objects.get(character=self.character)

    def run_check(self, *args):
        """The report, and the exit code -- the command raises SystemExit so it can gate a promotion."""
        out = io.StringIO()
        code = 0
        try:
            call_command("check_sheet_rows", *args, stdout=out)
        except SystemExit as exit_code:
            code = exit_code.code
        return out.getvalue(), code

    def test_a_healthy_sheet_reports_no_faults(self):
        """This is the pin that catches the wrong check: these two are supposed to differ."""
        self.assertNotEqual(rows_to_document(conversion_of(self.sheet)), self.character.raw_data)
        report, code = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("FAULTS: 0", report)
        self.assertIn("SHEETS CHECKED: 1 sheet(s)", report)

    def test_a_marker_that_disagrees_with_the_document_is_a_fault(self):
        Sheet.objects.filter(pk=self.sheet.pk).update(revision=7)
        report, code = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("revision column says 7", report)

    def test_a_character_that_moved_to_another_hub_is_a_fault(self):
        elsewhere = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Someone Else",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
        )
        ensure_dossier_for_character(elsewhere)
        self.character.dossier = elsewhere.dossier
        self.character.save(update_fields=["dossier"])
        report, code = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("the character's hub is", report)

    def test_the_unresolved_references_are_counted_and_named(self):
        report, code = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("knowSkill:ep-crb:notARealDesignKey: 1", report)
        # A skill the document keyed by name names no design: that is a custom line, not a gap.
        self.assertIn("custom lines", report)
        self.assertIn("by source: pointbuy", report)

    def test_asking_for_a_sheet_that_does_not_exist_is_refused(self):
        with self.assertRaises(CommandError):
            call_command("check_sheet_rows", "--sheet", "999999", stdout=io.StringIO())

    def test_the_check_writes_nothing(self):
        before = (
            Sheet.objects.count(),
            SheetEntry.objects.count(),
            GeneratedCharacter.objects.count(),
        )
        self.run_check()
        self.assertEqual(
            (
                Sheet.objects.count(),
                SheetEntry.objects.count(),
                GeneratedCharacter.objects.count(),
            ),
            before,
        )

    def test_the_admin_shows_a_sheets_lines_inline(self):
        self.assertIn(Sheet, admin.site._registry)
        self.assertIn(SheetEntryInline, admin.site._registry[Sheet].inlines)
        self.assertEqual(SheetEntryInline.model, SheetEntry)
