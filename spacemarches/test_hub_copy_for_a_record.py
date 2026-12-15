"""D83: the hub's copy tells the truth about what the record is.

D82 put the kind on the page. The hub's copy still called every record a character: thirteen
strings across the service and the hub template, including a census button and a sheets card
that both described an instrument a location does not have. One flag decides all of them, so a
character's hub reads exactly as it did and a location's hub stops describing one.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier

User = get_user_model()
VOICE = CharacterDossier.VOICE_FIRST_PERSON


class HubCopyForARecordTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="copy-record-owner", password="pw-copy-record-1"
        )
        self.client.force_login(self.owner)

    def _location(self, name="The Sunken Ward"):
        return CharacterDossier.objects.create(
            character_name=name,
            slug=name.lower().replace(" ", "-"),
            narrative_voice=VOICE,
            user=self.owner,
            record_kind=CharacterDossier.RECORD_LOCATION,
        )

    def _character(self, name="Vera Okonkwo"):
        # Through the door, so the character exists behind the record the way D79 makes it.
        self.client.post(
            reverse("spacemarches:dossier_list"),
            {"character_name": name, "narrative_voice": VOICE, "intent": "character"},
        )
        return CharacterDossier.objects.get(character_name=name)

    def _hub(self, record):
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": record.slug})
        )
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_a_record_with_no_character_never_calls_itself_one(self):
        body = self._hub(self._location())
        self.assertNotIn("this character", body)

    def test_the_same_hub_says_record_instead_so_the_voice_is_renamed_not_removed(self):
        body = self._hub(self._location())
        self.assertIn("this record", body)
        self.assertIn("Explorations of this record", body)

    def test_the_sheets_card_says_no_character_stands_behind_the_record(self):
        body = self._hub(self._location())
        self.assertIn("no character stands behind this record", body)
        self.assertNotIn("The mechanical side of the same character", body)

    def test_a_character_hub_keeps_the_character_wording(self):
        body = self._hub(self._character())
        self.assertIn("Explorations of this character", body)
        self.assertIn("The mechanical side of the same character", body)

    def test_a_character_kind_record_with_no_character_row_still_reads_as_a_character(self):
        # The signal is the declared kind, not whether a GeneratedCharacter row exists yet: a
        # dossier made by the model is a character record from the moment it exists, and the
        # copy says so. (An existing lifepath pin caught the first version of this rule, which
        # asked after the character row instead -- the fixture had none and the copy changed
        # under a test whose name says it is about a character.)
        record = CharacterDossier.objects.create(
            character_name="No Character Row",
            slug="no-character-row",
            narrative_voice=VOICE,
            user=self.owner,
        )
        self.assertEqual(record.record_kind, CharacterDossier.RECORD_CHARACTER)
        self.assertIn("Explorations of this character", self._hub(record))
