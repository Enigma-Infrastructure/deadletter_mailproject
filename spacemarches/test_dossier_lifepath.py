"""The Life-Path walkthrough as a dossier scenario path.

A walkthrough already knew which dossier it belonged to (``LifepathSession.dossier``) and the
roster already linked it, but the dossier hub never mentioned it and the wizard could not attach
one -- so a character's chronology was invisible from the character's own holding cell. These
tests pin both halves of that pipe: the hub lists what is attached, and starting from the hub
attaches it.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, LifepathSession

User = get_user_model()


def make_session(**kwargs):
    defaults = {
        "character_name": "Lightbringer",
        "status": LifepathSession.STATUS_COMPLETED,
        "current_step": 15,
        "state": {
            "history": [
                {"step": 3, "title": "Youth", "detail": "Greww up in a habitat ring."},
                {"step": 8, "title": "The Fall", "detail": "Lost the family morph."},
            ]
        },
    }
    defaults.update(kwargs)
    return LifepathSession.objects.create(**defaults)


class HubListsWalkthroughTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="lp-owner", password="pw-lifepath-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Chaos")
        self.session = make_session(user=self.owner, dossier=self.dossier)
        self.url = reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.dossier.pk})

    def test_the_hub_lists_the_walkthrough_as_a_scenario_path(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Life Path")
        self.assertContains(response, "Scenario path")
        self.assertContains(response, "Lightbringer")
        self.assertContains(response, reverse("spacemarches:lifepath_detail", kwargs={"session_id": self.session.pk}))
        # 2 history events, surfaced as the entry's state.
        self.assertContains(response, "2 events")

    def test_the_owner_is_offered_a_new_walkthrough_aimed_at_this_dossier(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertContains(response, f"{reverse('spacemarches:lifepath')}?dossier={self.dossier.pk}")

    def test_a_character_with_no_walkthrough_says_so(self):
        other = CharacterDossier.objects.create(user=self.owner, character_name="No Walkthrough")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": other.pk}))
        self.assertContains(response, "No Life-Path walkthrough has been run for this character yet.")
        self.assertContains(response, f"{reverse('spacemarches:lifepath')}?dossier={other.pk}")

    def test_another_players_walkthrough_is_not_listed(self):
        stranger = User.objects.create_user(username="lp-stranger", password="pw-lifepath-12345")
        theirs = CharacterDossier.objects.create(user=stranger, character_name="Not Yours")
        make_session(user=stranger, dossier=theirs, character_name="Secret Ego")
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Secret Ego")


class StartAttachesDossierTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="lp-start-owner", password="pw-lifepath-12345")
        self.stranger = User.objects.create_user(username="lp-start-other", password="pw-lifepath-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Chaos")
        self.their_dossier = CharacterDossier.objects.create(user=self.stranger, character_name="Theirs")
        self.start_url = reverse("spacemarches:lifepath_start")

    def test_starting_from_the_hub_attaches_the_walkthrough(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            self.start_url, {"character_name": "Anchored", "dossier": self.dossier.pk}
        )
        self.assertEqual(response.status_code, 302)
        session = LifepathSession.objects.get(character_name="Anchored")
        self.assertEqual(session.dossier_id, self.dossier.pk)
        # ...and the hub now lists it.
        hub = self.client.get(reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.dossier.pk}))
        self.assertContains(hub, "Anchored")

    def test_a_dossier_you_do_not_own_is_not_attached(self):
        self.client.force_login(self.owner)
        self.client.post(
            self.start_url, {"character_name": "Poacher", "dossier": self.their_dossier.pk}
        )
        session = LifepathSession.objects.get(character_name="Poacher")
        self.assertIsNone(session.dossier_id)

    def test_an_anonymous_walkthrough_never_attaches(self):
        self.client.post(self.start_url, {"character_name": "Anon Ego", "dossier": self.dossier.pk})
        session = LifepathSession.objects.get(character_name="Anon Ego")
        self.assertIsNone(session.dossier_id)
        self.assertIsNone(session.user_id)

    def test_a_malformed_dossier_parameter_is_ignored(self):
        self.client.force_login(self.owner)
        self.client.post(self.start_url, {"character_name": "Junk", "dossier": "not-a-number"})
        self.assertIsNone(LifepathSession.objects.get(character_name="Junk").dossier_id)

    def test_starting_without_a_dossier_still_works(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.start_url, {"character_name": "Loose Ego"})
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(LifepathSession.objects.get(character_name="Loose Ego").dossier_id)

    def test_the_index_aims_the_form_at_the_dossier(self):
        self.client.force_login(self.owner)
        response = self.client.get(f"{reverse('spacemarches:lifepath')}?dossier={self.dossier.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<input type="hidden" name="dossier" value="{self.dossier.pk}">')
        self.assertContains(response, "will be attached to")

    def test_the_index_ignores_a_dossier_you_do_not_own(self):
        self.client.force_login(self.owner)
        response = self.client.get(f"{reverse('spacemarches:lifepath')}?dossier={self.their_dossier.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'name="dossier"')
        self.assertNotContains(response, "will be attached to")


class WalkthroughAccessTests(TestCase):
    """A walkthrough hung off your dossier belongs to your character, whoever ran it."""

    def setUp(self):
        self.owner = User.objects.create_user(username="lp-access-owner", password="pw-lifepath-12345")
        self.stranger = User.objects.create_user(username="lp-access-other", password="pw-lifepath-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Chaos")
        # The Discord flow leaves ``user`` empty: no login ever claimed it.
        self.session = make_session(dossier=self.dossier, user=None, discord_user_id="757377439570591791")
        self.url = reverse("spacemarches:lifepath_detail", kwargs={"session_id": self.session.pk})

    def test_the_dossier_owner_can_open_it(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_a_stranger_cannot(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_an_anonymous_visitor_cannot(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_the_index_lists_it_for_the_dossier_owner(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:lifepath"))
        self.assertContains(response, "Lightbringer")

    def test_the_index_does_not_list_it_for_a_stranger(self):
        self.client.force_login(self.stranger)
        response = self.client.get(reverse("spacemarches:lifepath"))
        self.assertNotContains(response, "Lightbringer")
