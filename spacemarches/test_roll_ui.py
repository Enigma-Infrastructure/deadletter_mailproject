"""The roller on the play layer: the server rolls, the row keeps the arithmetic, outsiders see nothing.

Everything here is asserted from the outside: what the page shows, what a POST writes, and what
the rules say about the number that was written. The view is not allowed to decide an outcome or
an arithmetic -- it submits sources and asks ``success_test`` -- so the tests check the delegation
as much as the numbers, and check that a roll that cannot be resolved honestly is refused rather
than stored with a made-up target.
"""
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter, Situation, TestRecord
from spacemarches.services import roll_service, situation_service, success_test
from spacemarches.services.character_sync_service import save_generated_character

User = get_user_model()


def sheet(user, name="Lightbringer", **document):
    """A completed sheet, with the hub that a character comes into being with."""
    raw = {"lifePath": {"name": name}}
    raw.update(document)
    record, _ = save_generated_character(
        user,
        character_name=name,
        source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
        raw_data=raw,
    )
    record.refresh_from_db()
    return record


class PlayLayerTestCase(TestCase):
    def setUp(self):
        self.st = User.objects.create_user(
            username="play-st", password="pw-play-12345", is_st=True
        )
        self.player = User.objects.create_user(username="play-player", password="pw-play-12345")
        self.simulspace = Situation.objects.create(
            kind=Situation.KIND_SIMULSPACE,
            title="Vasquez Station",
            clock_label="Day 3, 06:40 station time",
            created_by=self.st,
        )
        self.scene = Situation.objects.create(
            kind=Situation.KIND_SCENE, title="The airlock", parent=self.simulspace, created_by=self.st
        )
        self.character = sheet(self.player)
        self.participant = situation_service.add_participant(
            self.scene, character=self.character, role="security contractor"
        )
        self.extra = situation_service.add_participant(self.scene, label="the station's cat")

    def url(self, situation=None):
        return reverse(
            "spacemarches:situation_detail", kwargs={"pk": (situation or self.scene).pk}
        )

    def roll(self, situation=None, die=None, **fields):
        """POST one roll, with the die under control so a result can be reasoned about."""
        data = {
            "test_type": TestRecord.TEST_TYPE_SKILL,
            "base_points": "60",
            "label": "force the airlock",
        }
        data.update(fields)
        with mock.patch.object(roll_service, "roll_percentile", return_value=die if die is not None else 42):
            return self.client.post(self.url(situation), data)


class WhoSeesThePlayLayerTests(PlayLayerTestCase):
    """The table's staff read every situation, a player reads the scene they are in, and nobody
    else is told the section exists."""
    def test_a_storyteller_sees_the_situations_and_their_cast(self):
        self.client.force_login(self.st)
        self.assertEqual(self.client.get(reverse("spacemarches:situation_list")).status_code, 200)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The airlock")
        self.assertContains(response, "Lightbringer")
        self.assertContains(response, "the station&#x27;s cat")

    def test_a_player_reads_the_scene_they_are_in(self):
        # This player owns a character in the scene, so the scene is theirs to read.
        self.client.force_login(self.player)
        self.assertEqual(self.client.get(reverse("spacemarches:situation_list")).status_code, 200)
        self.assertEqual(self.client.get(self.url()).status_code, 200)

    def test_a_player_is_refused_a_scene_they_are_not_in(self):
        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="Somewhere else")
        self.client.force_login(self.player)
        response = self.client.get(
            reverse("spacemarches:situation_detail", kwargs={"pk": elsewhere.pk})
        )
        # 404 rather than 403: a section a reader has no part in is not a door being held shut,
        # and a refusal that admits there is something here is itself a disclosure.
        self.assertEqual(response.status_code, 404)

    def test_a_stranger_is_sent_to_sign_in_and_writes_nothing(self):
        self.assertEqual(self.roll(participant=str(self.participant.pk)).status_code, 302)
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_a_player_cannot_roll_either(self):
        # The roller is the table's instrument; a player rolling their own numbers is the next
        # question, and it must not arrive by accident.
        self.client.force_login(self.player)
        self.assertEqual(self.roll(participant=str(self.participant.pk)).status_code, 404)
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_the_portal_offers_the_play_layer_to_storytellers_only(self):
        play_layer = reverse("spacemarches:situation_list")
        self.client.force_login(self.st)
        self.assertContains(self.client.get(reverse("spacemarches:portal")), play_layer)
        self.client.force_login(self.player)
        self.assertNotContains(self.client.get(reverse("spacemarches:portal")), play_layer)


class TheRollerRecordsTheArithmeticTests(PlayLayerTestCase):
    def test_the_server_rolls_and_writes_down_what_it_was_rolled_against(self):
        self.client.force_login(self.st)
        response = self.roll(
            participant=str(self.participant.pk),
            modifiers="smart vacsuit: +10\ncalled shot: -20\n-10",
        )
        self.assertEqual(response.status_code, 302)
        record = TestRecord.objects.get()
        self.assertEqual(record.roll, 42)
        self.assertEqual(record.base_points, 60)
        self.assertEqual(record.target, 40)  # 60 + 10 - 20 - 10
        self.assertEqual(
            record.modifier_parts,
            [
                {"name": "smart vacsuit", "value": 10},
                {"name": "called shot", "value": -20},
                {"name": "", "value": -10},
            ],
        )
        self.assertEqual(record.situation, self.scene)
        self.assertEqual(record.character, self.character)
        # The cast list's own words for them, not the sheet's current name.
        self.assertEqual(record.actor_label, "Lightbringer")
        self.assertEqual(record.rolled_by, self.st)
        self.assertEqual(record.test_type, TestRecord.TEST_TYPE_SKILL)
        self.assertEqual(record.label, "force the airlock")
        # The view decides nothing about the outcome: it asks the rules and writes what they say.
        self.assertEqual(record.result, success_test.get_success_test_result(42, 40))
        self.assertEqual(record.succeeded, success_test.succeeded(record.result))

    def test_the_roll_is_readable_on_the_situation_afterwards(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk))
        record = TestRecord.objects.get()
        response = self.client.get(self.url())
        self.assertContains(response, "force the airlock")
        self.assertContains(response, success_test.RESULT_LABELS[record.result])
        self.assertContains(response, "base 60")

    def test_a_roll_remembers_the_revision_of_the_sheet_it_used(self):
        self.client.force_login(self.st)
        revised = sheet(self.player, "Lightbringer Revised", revision=4)
        situation_service.add_participant(self.scene, character=revised)
        self.roll(participant=str(self.participant.pk), base_points="55")
        self.roll(participant=str(self.scene.participants.get(character=revised).pk), base_points="65")
        revisions = {
            record.actor_label: record.sheet_revision
            for record in TestRecord.objects.order_by("pk")
        }
        self.assertEqual(revisions["Lightbringer"], None)
        self.assertEqual(revisions["Lightbringer Revised"], 4)

    def test_an_extra_rolls_without_a_sheet(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.extra.pk))
        record = TestRecord.objects.get()
        self.assertIsNone(record.character)
        self.assertEqual(record.actor_label, "the station's cat")

    def test_someone_outside_the_cast_rolls_under_their_own_name(self):
        self.client.force_login(self.st)
        self.roll(participant="", actor_label="a passing drone")
        record = TestRecord.objects.get()
        self.assertIsNone(record.character)
        self.assertEqual(record.actor_label, "a passing drone")

    def test_the_rules_clamp_the_target(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk), base_points="99", modifiers="+40")
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 99)
        self.assertEqual(record.target, success_test.clamp_target(99 + 40))

    def test_a_defaulting_test_is_recorded_as_defaulting(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk), defaulting="on")
        self.assertTrue(TestRecord.objects.get().defaulting)

    def test_a_test_made_in_a_scene_is_readable_on_the_simulspace_that_holds_it(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk))
        response = self.client.get(self.url(self.simulspace))
        self.assertContains(response, "force the airlock")
        # And the simulspace names the scene it holds, so a reader can get down to the roll.
        self.assertContains(response, self.url())

    def test_the_cast_list_leads_to_the_hub_of_the_character_in_it(self):
        self.client.force_login(self.st)
        response = self.client.get(self.url())
        self.assertContains(
            response,
            reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.character.dossier.pk}),
        )


class TheRollerRefusesWhatItCannotResolveTests(PlayLayerTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.st)

    def test_a_target_that_is_not_a_number_is_refused_and_nothing_is_written(self):
        response = self.roll(participant=str(self.participant.pk), base_points="sixty")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Not recorded.")
        self.assertContains(response, "whole number")
        self.assertEqual(TestRecord.objects.count(), 0)
        # What was typed comes back rather than being thrown away with the refusal.
        self.assertContains(response, "force the airlock")

    def test_a_modifier_that_is_not_a_number_is_refused(self):
        response = self.roll(participant=str(self.participant.pk), modifiers="smart vacsuit: lots")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "whole number")
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_someone_in_another_situation_is_refused(self):
        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="Elsewhere")
        stranger = situation_service.add_participant(elsewhere, label="someone else")
        response = self.roll(participant=str(stranger.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not anyone in this situation")
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_a_roll_with_nobody_named_is_refused(self):
        response = self.roll(participant="", actor_label="")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Name who is rolling")
        self.assertEqual(TestRecord.objects.count(), 0)
