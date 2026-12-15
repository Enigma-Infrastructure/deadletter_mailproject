"""D79: a character door beside the empty record, and where the hub's sheets card leads.

Six pins for the slice Ari chose ("both in one slice"). The character path and the storyteller path
are separate doors, and the card an owner sees with no sheet yet leads to the server's own editor
rather than out to MeshNet.

The counts are scoped to the visitor on purpose: this app's test database is built by migrations, so
a bare ``.objects.count()`` would be asserting about whatever those left behind rather than about
what these doors did.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, GeneratedCharacter, Sheet
from spacemarches.services.sheet_entry_service import sheet_of

User = get_user_model()

VOICE = CharacterDossier.VOICE_FIRST_PERSON


class StartACharacterTests(TestCase):
    def setUp(self):
        self.visitor = User.objects.create_user(
            username="recruit-maker", password="pw-recruit-12345"
        )
        self.assertTrue(
            self.client.login(username="recruit-maker", password="pw-recruit-12345")
        )
        self.list_url = reverse("spacemarches:dossier_list")

    def _start_character(self, name="Vera Okonkwo"):
        return self.client.post(
            self.list_url,
            {"character_name": name, "narrative_voice": VOICE, "intent": "character"},
        )

    def _hub_url(self, dossier):
        return reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug})

    def _sheets_card(self, dossier):
        response = self.client.get(self._hub_url(dossier))
        self.assertEqual(response.status_code, 200)
        instruments = response.context["hub"]["instruments"]
        return response, [i for i in instruments if i["key"] == "sheets"][0]

    def test_the_character_door_creates_the_character_and_its_hub(self):
        """Pin 1: both records, owned by the visitor, and the answer lands on the hub."""
        response = self._start_character()

        character = GeneratedCharacter.objects.get(user=self.visitor)
        dossier = CharacterDossier.objects.get(user=self.visitor)
        self.assertEqual(character.character_name, "Vera Okonkwo")
        self.assertEqual(character.dossier_id, dossier.pk)
        self.assertEqual(dossier.character_name, "Vera Okonkwo")
        self.assertEqual(dossier.generated_characters.count(), 1)
        self.assertRedirects(response, self._hub_url(dossier))

    def test_the_character_door_leaves_the_sheet_to_the_first_written_line(self):
        """Pin 2: no Sheet row, which is the state D77's editor is designed for."""
        self._start_character()

        character = GeneratedCharacter.objects.get(user=self.visitor)
        self.assertIsNone(sheet_of(character))
        self.assertEqual(Sheet.objects.filter(character__user=self.visitor).count(), 0)

    def test_the_empty_record_door_still_makes_a_record_with_no_character(self):
        """Pin 3: the storyteller's door is unchanged. A location is not a sheetless character."""
        response = self.client.post(
            self.list_url, {"character_name": "Sector 12 Relay", "narrative_voice": VOICE}
        )

        self.assertEqual(GeneratedCharacter.objects.filter(user=self.visitor).count(), 0)
        dossier = CharacterDossier.objects.get(user=self.visitor)
        self.assertEqual(dossier.character_name, "Sector 12 Relay")
        self.assertEqual(dossier.generated_characters.count(), 0)
        self.assertRedirects(response, self._hub_url(dossier))

    def test_the_card_leads_to_the_sheet_page_when_there_is_no_sheet_yet(self):
        """Pin 4: the primary is the server's sheet page, not MeshNet, and the page carries it."""
        self._start_character()
        character = GeneratedCharacter.objects.get(user=self.visitor)
        dossier = CharacterDossier.objects.get(user=self.visitor)

        response, card = self._sheets_card(dossier)

        sheet_page = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": dossier.slug, "sheet_pk": character.pk},
        )
        self.assertEqual(card["primary_label"], "Start the sheet")
        self.assertEqual(card["primary_url"], sheet_page)
        self.assertContains(response, sheet_page)

    def test_the_card_stops_calling_a_sheetless_character_sheet_on_file(self):
        """Pin 5: the card's `sheets` are characters, and it must not claim a Sheet row that is not there."""
        self._start_character()
        dossier = CharacterDossier.objects.get(user=self.visitor)

        response, card = self._sheets_card(dossier)

        self.assertEqual(card["entries"][0]["state"], "No sheet yet")
        self.assertNotContains(response, "Sheet on file")

    def test_signed_out_neither_door_writes_anything(self):
        """Pin 6: both doors are behind the login, and refuse before they write."""
        self.client.logout()

        for payload in (
            {"character_name": "Ghost", "narrative_voice": VOICE, "intent": "character"},
            {"character_name": "Ghost", "narrative_voice": VOICE},
        ):
            response = self.client.post(self.list_url, payload)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("account_login"), response["Location"])

        self.assertEqual(GeneratedCharacter.objects.filter(user=self.visitor).count(), 0)
        self.assertEqual(CharacterDossier.objects.filter(user=self.visitor).count(), 0)
