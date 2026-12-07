"""Tests for the per-character public review publication and the Declassified Archives
"Public Review" section.

Covers:
- unclaimed / non-completed / non-public sheets never render (404)
- completed public_view sheets render with Core — Character sections
- secret lock renders the cipher form; unlocking shows the content
- sibling sheets in the same dossier appear in Sheets
- the archive list shows completed public sheets (and only those)
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from io import StringIO
from django.utils import timezone

from spacemarches.models import (
    CharacterDossier,
    GeneratedCharacter,
    LifepathSession,
    ProtectionAccessLog,
)
from spacemarches.services.lifepath_service import start_lifepath_session
from spacemarches.services.protection_service import set_secret

User = get_user_model()


def _completed_sheet(name, user, dossier=None, public_view=True, status=GeneratedCharacter.STATUS_COMPLETED):
    return GeneratedCharacter.objects.create(
        user=user,
        dossier=dossier,
        character_name=name,
        source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
        raw_data={"concept": "Test concept"},
        summary={
            "character_name": name,
            "concept": "Test concept",
            "ego_type": "Transhuman",
            "aptitudes": {"cog": 15, "int": 15, "ref": 15, "sav": 15, "som": 15, "wil": 15},
            "flex": 1,
            "morphs": ["Test Biomorph"],
            "traits": ["Testtrait"],
            "sleights": ["Testsleight"],
            "languages": ["English"],
            "motivations": ["Surviving"],
            "reputations": {"c-rep": 42, "r-rep": 5},
            "skill_count": 12,
        },
        status=status,
        completed_at=timezone.now() if status == GeneratedCharacter.STATUS_COMPLETED else None,
        public_view=public_view,
        notes="## History & Events\n\n- Step 2: Factotum",
    )


class CharacterPublicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def _public_sheet(self, name="Publication One", **kwargs):
        user = User.objects.create_user(username=f"pub-{name.lower().replace(' ', '-')}")
        kwargs.setdefault("user", user)
        return _completed_sheet(name, **kwargs), user

    def test_public_completed_sheet_renders(self):
        sheet, user = self._public_sheet()
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Publication One")
        self.assertContains(response, "Core &mdash; Character")
        self.assertContains(response, "Test concept")
        self.assertContains(response, "c-rep")
        self.assertContains(response, "History &amp; Events")

    def test_the_walkthrough_history_renders_as_formatting_not_as_markup(self):
        # The defect this pins: `notes_html` is sanitized HTML, and the panel printed it without
        # marking it safe, so a reader saw an entire life path as visible tags and entities.
        #
        # The assertion above could never catch it: "History & Events" is *also* the panel's own
        # section heading, so the string was in the body either way -- which is exactly how the bug
        # survived until someone opened the page.
        sheet, _user = self._public_sheet()
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertContains(response, "<li>Step 2: Factotum</li>")
        self.assertNotContains(response, "&lt;h2&gt;")
        self.assertNotContains(response, "&lt;li&gt;")

    def test_the_section_heading_is_printed_once(self):
        # The document opens with its own "## History & Events" because that heading is part of the
        # export format; the panel prints the same words as its section title, so the document's
        # copy is dropped at the render boundary. The stored notes keep it (roster textarea, import
        # parser), which the second half of this test checks.
        sheet, _user = self._public_sheet()
        body = self.client.get(f"/spacemarches/character/{sheet.pk}/review/").content.decode()
        self.assertEqual(body.count("History &amp; Events"), 1)
        self.assertTrue(sheet.notes.startswith("## History & Events"))

    def test_a_storyteller_viewer_of_a_protected_sheet_still_reads_the_history(self):
        # The other side of the protection gate: the same renderer, applied for the reader who is
        # allowed, so the fix is not a hole in the lock.
        sheet, _user = self._public_sheet()
        sheet.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        sheet.save(update_fields=["protection"])
        st = User.objects.create_user(username="pub-st-viewer", is_st=True)
        self.client.force_login(st)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "<li>Step 2: Factotum</li>")

    def test_unclaimed_sheet_never_renders(self):
        sheet = _completed_sheet("Unclaimed Sheet", user=None)
        self.assertIsNone(sheet.user_id)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 404)

    def test_non_public_sheet_never_renders(self):
        sheet, _ = self._public_sheet(public_view=False)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 404)

    def test_draft_sheet_never_renders_for_anonymous(self):
        sheet, _ = self._public_sheet(status=GeneratedCharacter.STATUS_DRAFT)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 404)

    def test_owner_can_view_draft(self):
        sheet, user = self._public_sheet(status=GeneratedCharacter.STATUS_DRAFT)
        self.client.force_login(user)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 200)

    def test_secret_lock_renders_unlock_form_and_unlocks(self):
        sheet, user = self._public_sheet()
        set_secret(sheet, "The lock is set", "open-sesame")
        sheet.protection = GeneratedCharacter.PROTECTION_SECRET
        sheet.save()
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The lock is set")
        self.assertContains(response, "unlock_character")
        # wrong answer stays locked
        self.client.post(f"/spacemarches/character/{sheet.pk}/review/", {"action": "unlock_character", "answer": "wrong"})
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertContains(response, "The lock is set")
        # right answer unlocks
        self.client.post(f"/spacemarches/character/{sheet.pk}/review/", {"action": "unlock_character", "answer": "open-sesame"})
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertContains(response, "Core &mdash; Character")

    def test_sibling_sheets_listed_in_dossier_connection(self):
        user = User.objects.create_user(username="pub-dossier")
        dossier = CharacterDossier.objects.create(user=user, character_name="Test Dossier", slug="test-dossier")
        sheet = _completed_sheet("Main Sheet", user=user, dossier=dossier)
        _completed_sheet("Sibling Sheet", user=user, dossier=dossier)
        response = self.client.get(f"/spacemarches/character/{sheet.pk}/review/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sibling Sheet")
        self.assertContains(response, "Associated Dossier")


class ArchivePublicReviewSectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_archive_list_lists_completed_public_sheets(self):
        user = User.objects.create_user(username="arch-user")
        _completed_sheet("Archive Sheet", user=user)
        _completed_sheet("Draft Sheet", user=user, status=GeneratedCharacter.STATUS_DRAFT)
        _completed_sheet("Private Sheet", user=user, public_view=False)
        response = self.client.get("/spacemarches/archives/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Archive Sheet")
        self.assertContains(response, "Public Review &mdash; Completed Sheets")
        self.assertNotContains(response, "Draft Sheet")
        self.assertNotContains(response, "Private Sheet")

    def test_roster_review_link_points_to_publication_page(self):
        user = User.objects.create_user(username="roster-link-user")
        sheet = _completed_sheet("Roster Review Target", user=user)
        self.client.force_login(user)
        response = self.client.get("/spacemarches/characters/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/spacemarches/character/{sheet.pk}/review/")


class RosterReviewLinkDraftHiddenTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_roster_hides_public_review_button_for_drafts(self):
        user = User.objects.create_user(username="roster-draft-user")
        sheet = _completed_sheet("Draft Roster Target", user=user, status=GeneratedCharacter.STATUS_DRAFT)
        self.client.force_login(user)
        response = self.client.get("/spacemarches/characters/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, f"/spacemarches/character/{sheet.pk}/review/")
