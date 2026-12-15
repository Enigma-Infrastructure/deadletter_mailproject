"""D89: the usability layer -- the count row's noun, the voice as a log detail, the roster's gate.

Three decisions in one slice (docs/mesh-app.md section 85.6):

- the count row says "writeups", not "BIO files" -- the count is of DossierSection rows, and
  nothing on this side of the product is a file;
- a voice is a log detail -- how people talk about a character when answering questions -- so it
  is asked where a character is born and shown where a character is behind the record;
- the roster is the GM's list, and the GM is the table's staff, so the gate is
  roles.runs_the_play_layer and the set stays site-wide.

The pins assert the answer, not the text of the thing computing it: a page can pass a check for
a string it never contains, so each negative pin is paired with a positive one that proves the
needle is on the page at all.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, DossierSection, GeneratedCharacter
from spacemarches.services import dossier_hub_service

User = get_user_model()

VOICE_KEY = 'class="sm-meta-key">Voice'


class TheCountRowTests(TestCase):
    """The count row counts writeups, and it agrees with itself.

    D89.1 (2026-12-16): the first version pinned the singular only -- every fixture here had one
    of something -- so the row's plurals were unpinned and a live walk found "0 censuss" and
    "0 rail entrys" on a fresh record. The plural pins below are the ones that would have
    caught it; the singular pins stay as they were.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="count-owner", password="pw-count-12345")
        self.client.force_login(self.owner)
        self.dossier = CharacterDossier.objects.create(
            user=self.owner,
            character_name="The Sunken Ward",
            slug="the-sunken-ward",
            record_kind=CharacterDossier.RECORD_LOCATION,
        )

    def _hub(self):
        return self.client.get(reverse("spacemarches:dossier_hub", kwargs={"slug": self.dossier.slug}))

    def test_the_row_counts_writeups_and_never_calls_them_files(self):
        DossierSection.objects.create(dossier=self.dossier, title="First night", body="The lamps went out.")

        response = self._hub()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1 writeup")
        self.assertNotContains(response, "BIO files")

    def test_the_row_agrees_with_itself_in_the_singular(self):
        """One sheet is "1 sheet". Before this the row said "1 sheets" and nothing corrected it."""
        character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            dossier=self.dossier,
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            status=GeneratedCharacter.STATUS_DRAFT,
        )
        self.assertIsNotNone(character.pk)

        response = self._hub()

        self.assertContains(response, "1 sheet")
        self.assertNotContains(response, "1 sheets")

    def test_every_noun_the_row_shows_has_a_plural(self):
        """Each noun this row shows, in both forms, named once here so a new one has to be added.

        D89.1: the row joins a number to a noun in the service, so the agreement is the
        service's job -- and the nouns are listed here rather than inferred from a page, so
        this pin says which nouns the row is expected to show at all.
        """
        cases = {
            "sheet": ("1 sheet", "2 sheets"),
            "census": ("1 census", "2 censuses"),
            "writeup": ("1 writeup", "2 writeups"),
            "hidden sub-sheet": ("1 hidden sub-sheet", "2 hidden sub-sheets"),
            "rail entry": ("1 rail entry", "2 rail entries"),
        }
        for noun, (one, many) in cases.items():
            with self.subTest(noun=noun):
                self.assertEqual(dossier_hub_service._count_label(1, noun), one)
                self.assertEqual(dossier_hub_service._count_label(2, noun), many)

    def test_a_fresh_record_counts_zero_without_inventing_a_word(self):
        """What a record with nothing on it reads. The walk read "0 censuss" and "0 rail entrys".

        The zeros are the case the walk was in and the case D89's pins never took: five empty
        collections, so five plurals and not one singular anywhere on the row.
        """
        response = self._hub()

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "0 sheets")
        self.assertContains(response, "0 censuses")
        self.assertContains(response, "0 writeups")
        self.assertContains(response, "0 hidden sub-sheets")
        self.assertContains(response, "0 rail entries")
        self.assertNotContains(response, "0 censuss")
        self.assertNotContains(response, "0 rail entrys")

    def test_the_publication_empty_state_says_writeups(self):
        response = self.client.get(
            reverse("spacemarches:dossier_review", kwargs={"slug": self.dossier.slug})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No writeups have been published here yet.")
        self.assertNotContains(response, "No BIO files")

    def test_the_bucket_empty_state_says_writeups(self):
        response = self.client.get(
            reverse("spacemarches:dossier_bucket_manage", kwargs={"pk": self.dossier.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No writeups yet")
        self.assertNotContains(response, "No sections yet")


class TheVoiceIsALogDetailTests(TestCase):
    """A voice belongs to a character's log, so only a character carries one."""

    def setUp(self):
        self.owner = User.objects.create_user(username="voice-owner", password="pw-voice-12345")
        self.client.force_login(self.owner)
        self.list_url = reverse("spacemarches:dossier_list")

    def _start_a_character(self, name="Nadia Vance", voice=CharacterDossier.VOICE_OMNISCIENT):
        response = self.client.post(
            self.list_url,
            {"character_name": name, "narrative_voice": voice, "intent": "character"},
        )
        return CharacterDossier.objects.get(user=self.owner, character_name=name)

    def _open_a_record(self, name, kind):
        self.client.post(self.list_url, {"character_name": name, "record_kind": kind})
        return CharacterDossier.objects.get(user=self.owner, character_name=name)

    def _hub(self, dossier):
        return self.client.get(reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug}))

    def test_the_character_door_still_asks_for_a_voice(self):
        response = self.client.get(self.list_url)

        self.assertContains(response, 'id="id_character_create_voice"')
        self.assertContains(response, "Narrative Voice")

    def test_the_record_door_does_not_ask_for_a_voice(self):
        """The record door is for a record with no character behind it, so it has no log to voice."""
        response = self.client.get(self.list_url)
        html = response.content.decode("utf-8")
        start = html.index("<details")
        end = html.index("</details>", start)
        record_door = html[start:end]

        self.assertNotIn("narrative_voice", record_door)
        # The character door above it is untouched, which is what proves the needle works.
        self.assertIn("narrative_voice", html[:start])

    def test_a_character_carries_its_voice(self):
        dossier = self._start_a_character()

        response = self._hub(dossier)

        self.assertContains(response, "Voice:")
        self.assertContains(response, "Omniscient institutional dossier")

    def test_a_location_carries_no_voice(self):
        dossier = self._open_a_record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)

        response = self._hub(dossier)

        self.assertNotContains(response, "Voice:")
        # The column is not the question: the row still carries the default, and nothing shows it.
        dossier.refresh_from_db()
        self.assertEqual(dossier.narrative_voice, CharacterDossier.VOICE_FIRST_PERSON)
        self.assertFalse(dossier.carries_voice)

    def test_a_threat_carries_no_voice(self):
        dossier = self._open_a_record("The Hollow Choir", CharacterDossier.RECORD_THREAT)

        response = self._hub(dossier)

        self.assertNotContains(response, "Voice:")

    def test_the_recruit_carries_no_voice_until_a_character_is_behind_it(self):
        """The intake recruit: a character-kind record with no character behind it yet."""
        dossier = self._open_a_record("Test Recruit", CharacterDossier.RECORD_CHARACTER)

        response = self._hub(dossier)

        self.assertNotContains(response, "Voice:")
        self.assertFalse(dossier.carries_voice)

    def test_the_owner_card_shows_a_voice_only_for_a_character(self):
        self._start_a_character()
        self._open_a_record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)

        response = self.client.get(self.list_url)

        # The character door's label is not the card's key, so the needle is the card's markup.
        self.assertContains(response, VOICE_KEY)
        cards = response.context["dossier_cards"]
        by_name = {card["dossier"].character_name: card["dossier"] for card in cards}
        self.assertTrue(by_name["Nadia Vance"].carries_voice)
        self.assertFalse(by_name["The Sunken Ward"].carries_voice)

    def test_the_export_does_not_claim_a_voice_for_a_record_without_a_character(self):
        character_dossier = self._start_a_character()
        location = self._open_a_record("The Sunken Ward", CharacterDossier.RECORD_LOCATION)

        character_export = self.client.get(
            reverse("spacemarches:dossier_export", kwargs={"slug": character_dossier.slug})
        )
        location_export = self.client.get(
            reverse("spacemarches:dossier_export", kwargs={"slug": location.slug})
        )

        self.assertContains(character_export, "Narrative Voice:")
        self.assertNotContains(location_export, "Narrative Voice:")


class TheRosterGateTests(TestCase):
    """The roster is the GM's list, and the GM is the table's staff."""

    def setUp(self):
        self.player = User.objects.create_user(username="roster-player", password="pw-roster-12345")
        self.other = User.objects.create_user(username="roster-other", password="pw-roster-12345")
        self.storyteller = User.objects.create_user(
            username="roster-st", password="pw-roster-12345", is_st=True
        )
        self.admin = User.objects.create_user(
            username="roster-admin", password="pw-roster-12345", is_staff=True
        )
        self.mine = CharacterDossier.objects.create(
            user=self.player,
            character_name="Nadia Vance",
            slug="nadia-vance",
            record_kind=CharacterDossier.RECORD_CHARACTER,
        )
        self.theirs = CharacterDossier.objects.create(
            user=self.other,
            character_name="The Sunken Ward",
            slug="the-sunken-ward",
            record_kind=CharacterDossier.RECORD_LOCATION,
        )
        self.list_url = reverse("spacemarches:dossier_list")

    def test_a_storyteller_sees_the_roster(self):
        """The table's staff is `is_st`, not site admin -- and the roster is named for the GM."""
        self.client.force_login(self.storyteller)

        response = self.client.get(self.list_url)

        self.assertContains(response, "GM / Admin Roster")
        self.assertContains(response, "The Sunken Ward")

    def test_the_roster_is_site_wide(self):
        self.client.force_login(self.storyteller)

        response = self.client.get(self.list_url)

        self.assertContains(response, "The Sunken Ward")
        # Every record the viewer does not own, whoever owns it: the card carries the owner's
        # name, not only the record's.
        self.assertContains(response, "roster-other")

    def test_a_player_does_not_see_the_roster(self):
        self.client.force_login(self.player)

        response = self.client.get(self.list_url)

        self.assertNotContains(response, "GM / Admin Roster")
        self.assertNotContains(response, "The Sunken Ward")

    def test_a_staff_admin_still_sees_the_roster(self):
        self.client.force_login(self.admin)

        response = self.client.get(self.list_url)

        self.assertContains(response, "GM / Admin Roster")
        self.assertContains(response, "The Sunken Ward")
