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

    def test_a_target_above_99_is_stored_as_itself(self):
        # Revised in place, D120 2026-12-23 -- was `test_the_rules_clamp_the_target`, which
        # asserted the record equalled `clamp_target(99 + 40)`. Nothing is clamped above any
        # more, so the pin names the number rather than the function that used to produce it.
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk), base_points="99", modifiers="+40")
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 99)
        self.assertEqual(record.target, 139)
        self.assertEqual(record.target, success_test.clamp_target(139))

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


NUMBERED = {
    "lifePath": {
        "name": "Marlowe",
        "sheet": {
            "aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20},
            "skills": {"Athletics": 40, "Infosec": 62},
        },
    }
}

BY_IDENTITY = {
    "pointBuy": {
        "aptitudes": {"cog": 20},
        "skills": {"activeSkill:ep-crb:7O13": {"points": 40}},
    }
}


class TheRollerReadsTheSheetTests(PlayLayerTestCase):
    """A base can come from a character's own sheet, and the number stays the server's.

    The form posts a *name* -- ``"<participant_pk>:<label>"`` -- and never a number, so a roll
    made from a sheet records the sheet's own number even when the same form posted a base. A
    sheet that cannot state a number says so in the reader's own words rather than being handed
    a plausible one, and a source that does not belong to this situation is refused with nothing
    written.
    """

    def setUp(self):
        super().setUp()
        self.numbered_character = sheet(self.player, "Marlowe", **NUMBERED)
        self.numbered = situation_service.add_participant(
            self.scene, character=self.numbered_character, role="infosec specialist"
        )

    def key(self, label, participant=None):
        return f"{(participant or self.numbered).pk}:{label}"

    def test_the_roller_offers_the_sheets_own_bases_and_needs_no_javascript(self):
        self.client.force_login(self.st)
        response = self.client.get(self.url())
        # The value posted is the name, and the number is shown as what it is: the sheet's.
        self.assertContains(response, f'value="{self.key("Infosec")}"')
        self.assertContains(response, "Infosec &mdash; base 62")
        self.assertContains(response, f'value="{self.key("COG check")}"')
        self.assertContains(response, "COG check &mdash; base 45")
        # A sheet with nothing to offer is listed with the reader's own words, not left out.
        self.assertContains(response, "Lightbringer: This sheet has no numbers on it yet.")
        # The roller itself needs no script: the whole block between the source list and the end
        # of the form is markup a browser posts back unchanged. (The page around it carries the
        # site chrome, which is why the claim is made about the form and not the response.)
        body = response.content.decode()
        form = body[body.index('name="base_source"'): body.index("</form>")]
        self.assertNotIn("<script", form)

    def test_a_sheet_whose_skills_cannot_be_named_says_so(self):
        # Revised in place 2026-12-22 (D119). The wording changed, not the rule: the count is
        # now the rows nothing could *name* rather than the rows stored by identity, because
        # D119 made those two different numbers -- the lane names 188 of the 191 keyed rows on
        # this box. This fixture's uid ("activeSkill:ep-crb:7O13") is a design neither source
        # knows, so it is still counted, and the sentence now says why.
        by_identity = sheet(self.player, "Keyed", **BY_IDENTITY)
        situation_service.add_participant(self.scene, character=by_identity, role="corsair")
        self.client.force_login(self.st)
        response = self.client.get(self.url())
        self.assertContains(
            response, "Keyed: 1 skill whose name could not be resolved is not offered here."
        )
        # Its aptitudes are still offered: the reader states what it can read.
        self.assertContains(response, "COG check &mdash; base 60")

    def test_a_keyed_skill_the_lane_can_name_is_offered_with_its_number(self):
        # D119, on the page: the same storage shape as the pin above, and a design the bundled
        # export knows. Before this slice the roller offered this character its aptitude check
        # and nothing else, while the hub rendered the skill by name.
        nameable = sheet(
            self.player,
            "Nameable",
            pointBuy={
                "aptitudes": {"cog": 20},
                "skills": {"activeSkill:ep-crb:7O13YYJMcejRbw1T": {"points": 40}},
            },
        )
        participant = situation_service.add_participant(
            self.scene, character=nameable, role="corsair"
        )
        self.client.force_login(self.st)
        response = self.client.get(self.url())
        self.assertContains(response, "Kinesics &mdash; base 40")
        self.assertNotContains(response, "Nameable: 1 skill")

        # And the roll itself: the name is resolved by the server to the sheet's own number.
        self.client.post(
            self.url(),
            {
                "test_type": TestRecord.TEST_TYPE_SKILL,
                "base_points": "99",
                "label": "",
                "participant": "",
                "base_source": self.key("Kinesics", participant=participant),
            },
        )
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 40)  # the sheet's, not the form's 99
        self.assertEqual(record.label, "Kinesics")

    def test_a_named_source_is_resolved_by_the_server_and_the_posted_base_is_ignored(self):
        self.client.force_login(self.st)
        response = self.roll(
            participant=str(self.numbered.pk),
            base_source=self.key("Infosec"),
            base_points="99",
            # "Other" is what the form posts when the storyteller does not say, and the source
            # is what says instead. A number could not override either.
            test_type=TestRecord.TEST_TYPE_OTHER,
            label="",
        )
        self.assertEqual(response.status_code, 302)
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 62)  # the sheet's, not the form's 99
        self.assertEqual(record.target, 62)
        self.assertEqual(record.character, self.numbered_character)
        self.assertEqual(record.test_type, TestRecord.TEST_TYPE_SKILL)
        self.assertEqual(record.label, "Infosec")
        # The cast list's own words for them, which for a character is their name.
        self.assertEqual(record.actor_label, "Marlowe")

    def test_the_source_alone_names_the_roller(self):
        self.client.force_login(self.st)
        response = self.roll(base_source=self.key("Athletics"), participant="", label="")
        self.assertEqual(response.status_code, 302)
        record = TestRecord.objects.get()
        self.assertEqual(record.character, self.numbered_character)
        self.assertEqual(record.base_points, 40)
        self.assertEqual(record.actor_label, "Marlowe")

    def test_a_source_that_states_an_aptitude_is_recorded_as_an_aptitude_test(self):
        self.client.force_login(self.st)
        self.roll(
            participant=str(self.numbered.pk),
            base_source=self.key("COG check"),
            test_type="",
            label="",
        )
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 45)
        self.assertEqual(record.test_type, TestRecord.TEST_TYPE_APTITUDE)

    def test_a_source_does_not_overrule_a_test_type_the_storyteller_chose(self):
        self.client.force_login(self.st)
        self.roll(
            participant=str(self.numbered.pk),
            base_source=self.key("Infosec"),
            test_type=TestRecord.TEST_TYPE_PSI,
        )
        record = TestRecord.objects.get()
        self.assertEqual(record.test_type, TestRecord.TEST_TYPE_PSI)
        self.assertEqual(record.label, "force the airlock")  # their own words, kept

    def test_modifiers_still_apply_on_top_of_the_sheets_number(self):
        self.client.force_login(self.st)
        self.roll(
            participant=str(self.numbered.pk),
            base_source=self.key("Infosec"),
            modifiers="trained: +10",
        )
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 62)
        self.assertEqual(record.target, 72)
        self.assertEqual(record.modifier_parts, [{"name": "trained", "value": 10}])

    def test_a_source_the_sheet_does_not_offer_is_refused_and_writes_nothing(self):
        self.client.force_login(self.st)
        response = self.roll(
            participant=str(self.numbered.pk), base_source=self.key("Underwater basket weaving")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "does not offer")
        self.assertFalse(TestRecord.objects.exists())

    def test_a_source_belonging_to_someone_outside_this_situation_is_refused(self):
        elsewhere = situation_service.add_participant(self.simulspace, character=self.character)
        self.client.force_login(self.st)
        response = self.roll(
            participant=str(self.numbered.pk), base_source=f"{elsewhere.pk}:Athletics"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "not anyone in this situation")
        self.assertFalse(TestRecord.objects.exists())

    def test_two_different_people_in_one_roll_are_refused(self):
        self.client.force_login(self.st)
        response = self.roll(
            participant=str(self.participant.pk), base_source=self.key("Athletics")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "belongs to someone else in the cast")
        self.assertFalse(TestRecord.objects.exists())

    def test_a_base_typed_by_hand_still_rolls_for_a_sheet_that_offers_nothing(self):
        self.client.force_login(self.st)
        self.roll(participant=str(self.participant.pk), base_points="60")
        record = TestRecord.objects.get()
        self.assertEqual(record.base_points, 60)
        self.assertEqual(record.character, self.character)
