"""D94's erratum surface is retired: errata belong to the compendium (D115, section 135).

This module used to pin the erratum door -- *"A new revision of the row"* (Ari), a wider door than
the sheet's edit rule, the refusals, and the sheet reading the newest version. Ari moved the fact on
2026-12-20: *"Errata is specifically regarding compendium data across game version. Multiple
character sheet revisions should be part of the timeline tracking/forks."* So what is left to pin
here is that the old model and its surface are **gone** rather than half-removed, and the new model's
own pins live in `test_entry_version.py`.

The one live row it held (character 59, line 4033, `ep-crb:actioneer`, note *"the book says 25"*) was
converted by migration 0057 into a version of that entry. The number it corrected was a sheet line's,
which the compendium does not carry, so the note is what survives -- recorded in the migration.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import NoReverseMatch, reverse

from spacemarches import models
from spacemarches.models import CharacterDossier, GeneratedCharacter

User = get_user_model()


class TheRetiredModelTests(TestCase):
    def test_the_model_is_gone(self):
        """Not deprecated -- gone.

        It was the only FK to `SheetEntry`, and `write_sheet` replaces a sheet's rows wholesale
        (`sheet.entries.all().delete()` then `bulk_create`), so a save from the builder silently
        destroyed every erratum hanging off them. Measured before the removal: one revision before a
        document save, none after. Retiring the model removed the defect rather than patching it.
        """
        self.assertFalse(hasattr(models, "SheetEntryRevision"))

    def test_no_related_name_survives_on_a_line(self):
        """A line has no `revisions` collection, so nothing can hang a version off one again."""
        self.assertFalse(hasattr(models.SheetEntry, "revisions"))

    def test_the_url_is_gone(self):
        with self.assertRaises(NoReverseMatch):
            reverse(
                "spacemarches:dossier_sheet_line_erratum",
                kwargs={"slug": "dante", "sheet_pk": 42, "line_id": 1},
            )


class TheSheetPageHasNoErrataPanelTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="retired-owner", password="pw-retired-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Retired Probe")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Retired Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Retired"}},
            summary={"character_name": "Retired Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.url = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )

    def test_the_page_renders_and_carries_no_erratum_surface(self):
        """The panel left the sheet page; the builder is what remains, and it points at the editor.

        D122: this pin asserted the **word** was absent and went red at D115.2, because the panel that
        now names where the editor went says "any erratum they are behind are on the sheet's lines
        instrument". A word in a sentence that points at the live surface is not the surface, so the
        assertion is on the markup the panel was made of -- the label, the eyebrow, the form's own
        field -- which is what "the panel left" means. (D85's lesson one level up: keep markup and
        text apart.) D115.2 also took the line editor off this page, so the second sentence of this
        docstring used to be wrong about its own slice.
        """
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        # The panel's own parts, all four of them (measured at 44b79f5, where it lived here).
        self.assertNotIn('aria-label="Errata"', body)
        self.assertNotIn("Corrections", body)
        self.assertNotIn('aria-label="Corrected points for', body)
        self.assertNotIn("Take the erratum", body)
        # The editor's panel is still there, so this is a removal and not a hollowed page.
        self.assertIn("Edit this sheet", body)
