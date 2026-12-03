"""The dossier's public review surface — the hub's "Open published rail" destination.

The page publishes a dossier's *public* sheets: completed, ``public_view``, and claimed. A
sealed sheet still appears on that list — as a stub with its cipher form, never as an open
record — because dropping it would hide the very lock the reader is meant to be able to open.
And the page prints no attribution: it publishes a dossier and its characters, not the
questionnaire whose notice it used to borrow.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, GeneratedCharacter
from spacemarches.services.protection_service import set_secret

User = get_user_model()


class DossierReviewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="rev-owner", password="pw-review-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Nova Kade")
        self.public_sheet = self._sheet("Public Sheet", public_view=True)
        self.private_sheet = self._sheet("Private Sheet", public_view=False)
        self.draft_sheet = self._sheet(
            "Draft Sheet", public_view=True, status=GeneratedCharacter.STATUS_DRAFT
        )
        self.url = reverse("spacemarches:dossier_review_by_id", kwargs={"pk": self.dossier.pk})

    def _sheet(self, name, *, public_view, status=GeneratedCharacter.STATUS_COMPLETED):
        return GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name=name,
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"aptitudes": {"cog": 10}}},
            summary={"character_name": name},
            status=status,
            public_view=public_view,
        )

    def _listed_names(self, response):
        return {item["sheet"].character_name for item in response.context["sheets"]}

    def test_a_public_completed_sheet_is_listed(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._listed_names(response), {"Public Sheet"})

    def test_a_private_sheet_is_not_published(self):
        self.assertNotIn("Private Sheet", self._listed_names(self.client.get(self.url)))

    def test_a_draft_is_not_published(self):
        self.assertNotIn("Draft Sheet", self._listed_names(self.client.get(self.url)))

    def test_a_sealed_sheet_stays_listed_so_its_lock_can_be_opened(self):
        set_secret(self.public_sheet, "What does the muse recall?", "Kx9-Muse")
        self.public_sheet.protection = GeneratedCharacter.PROTECTION_SECRET
        self.public_sheet.save()
        response = self.client.get(self.url)
        # Listed as a stub: the item is present (so the cipher form is rendered) while the
        # name is withheld, which is what makes the lock openable rather than merely invisible.
        self.assertIn("Public Sheet", self._listed_names(response))
        self.assertNotContains(response, "Public Sheet")
        self.assertContains(response, "What does the muse recall?")

    def test_the_page_prints_no_attribution(self):
        content = self.client.get(self.url).content.decode("utf-8")
        self.assertNotIn("Eclipse Phase Character Questionnaire", content)
        self.assertNotIn("ShadowDragon8685", content)
