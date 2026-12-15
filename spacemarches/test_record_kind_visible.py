"""D82: the kind the model carries is a thing the reader is told.

D81 gave a record its kind and wrote it nowhere a reader looks. These pins are the other
half: the kind on the shared strip (hub and console), the kind on the list card, and the
copy that called every record a character.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier

User = get_user_model()
VOICE = CharacterDossier.VOICE_FIRST_PERSON


class KindVisibilityTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="kind-reader", password="pw-kind-reader-1"
        )
        self.client.force_login(self.owner)

    def _record(self, name, kind):
        return CharacterDossier.objects.create(
            character_name=name,
            slug=name.lower().replace(" ", "-"),
            narrative_voice=VOICE,
            user=self.owner,
            record_kind=kind,
        )

    def _list_body(self):
        return self.client.get(reverse("spacemarches:dossier_list")).content.decode()

    def _hub_body(self, record):
        return self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": record.slug})
        ).content.decode()

    def _console_body(self, record):
        return self.client.get(
            reverse("spacemarches:dossier_detail", kwargs={"slug": record.slug})
        ).content.decode()

    def test_the_list_is_named_for_dossiers_and_keeps_the_discord_door(self):
        body = self._list_body()
        self.assertIn("Dossiers &amp; Discord Link", body)
        self.assertNotIn("Character Dossiers", body)
        self.assertIn(reverse("spacemarches:generate_discord_code"), body)

    def test_the_record_door_says_title_and_the_character_door_still_names_a_character(self):
        body = self._list_body()
        self.assertIn('<label for="id_character_name">Title</label>', body)
        self.assertIn(
            '<label for="id_character_create_name">Character Name / Callsign</label>', body
        )

    def test_a_location_card_shows_its_kind_and_does_not_call_it_a_character(self):
        self._record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)
        body = self._list_body()
        # The badge, not the <option> in the record-kind select, which says "Location" too.
        self.assertIn('sm-meta-key">Kind</span> Location', body)
        self.assertNotIn("this character has a hub", body)

    def test_a_character_card_still_says_this_character(self):
        self._record("Vera Okonkwo", CharacterDossier.RECORD_CHARACTER)
        body = self._list_body()
        self.assertIn("this character has a hub", body)

    def test_the_shared_strip_shows_the_kind_on_the_hub_and_on_the_console(self):
        record = self._record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)
        for name, body in (
            ("hub", self._hub_body(record)),
            ("console", self._console_body(record)),
        ):
            self.assertIn("Kind: <strong>Location</strong>", body, name)

    def test_the_back_links_read_all_dossiers(self):
        record = self._record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)
        for name, body in (
            ("hub", self._hub_body(record)),
            ("console", self._console_body(record)),
        ):
            self.assertIn("All Dossiers", body, name)
            self.assertNotIn("All Character Dossiers", body, name)
