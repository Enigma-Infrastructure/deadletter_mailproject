"""Where rolls live: a test is a row, and a situation is the place it happened in.

The containment the user described -- rolls live inside tests, tests live inside an encounter, an
interactive scene, a simulspace, or a character's own sheet (a demo roll) -- is what these tests
pin down. Two properties matter beyond the shape: a stored roll can be recomputed from what was
stored, and the server's arithmetic (targets, pool bonuses, flip-flops) is the only arithmetic.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import GeneratedCharacter, Situation, TestRecord
from spacemarches.services.roll_service import (
    TestNotRecordable,
    current_revision,
    roll_and_record,
    situation_chain,
    tests_in,
)
from spacemarches.services.success_test import CRITICAL_SUCCESS, SUCCESS, SUPERIOR_SUCCESS

User = get_user_model()


class PlayLayerTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="play-owner", password="pw-play-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"type": "point-buy-exported", "revision": 4, "pointBuy": {"name": "Ryker Hendrix"}},
            summary={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )


class DemoRollTests(PlayLayerTestCase):
    """A test with no situation: rolling from a character's own sheet."""

    def test_a_demo_roll_is_a_test_on_the_sheet(self):
        record = roll_and_record(
            character=self.character,
            actor=self.owner,
            test_type=TestRecord.TEST_TYPE_SKILL,
            label="Perception",
            base_points=55,
            modifiers=[{"name": "Difficulty", "value": -10}, {"name": "Full move", "value": -20}],
            roller=lambda: 20,
        )
        self.assertIsNone(record.situation)
        self.assertEqual(record.character, self.character)
        self.assertEqual(record.base_points, 55)
        self.assertEqual(record.target, 25)
        self.assertEqual(record.roll, 20)
        # A low roll that hits is not automatically a superior one: superiority starts at 33.
        self.assertEqual(record.result, SUCCESS)
        self.assertTrue(record.succeeded)
        self.assertEqual(record.rolled_by, self.owner)
        self.assertEqual([part["name"] for part in record.modifier_parts], ["Difficulty", "Full move"])
        # The row is enough to recompute the ruling it produced.
        self.assertEqual(record.reproduce(), record.result)
        self.assertEqual(record, self.character.tests.get())

    def test_the_character_own_number_survives_a_target_above_99(self):
        # Revised in place, D120 2026-12-23 -- was `..._a_clamped_target` and asserted
        # `record.target == 99` for a base of 140. Ari: "Target should not be capped at 99 (should
        # accept higher numbers, even though 99-crit fail is the only failure option)". The
        # character's own number is kept whole, and the floor is still the rules'.
        record = roll_and_record(character=self.character, base_points=140, roller=lambda: 50)
        self.assertEqual(record.base_points, 140)
        self.assertEqual(record.target, 140)
        floored = roll_and_record(character=self.character, base_points=-20, roller=lambda: 50)
        self.assertEqual(floored.target, 0)

    def test_a_demo_roll_records_the_revision_it_was_read_against(self):
        record = roll_and_record(character=self.character, base_points=50, roller=lambda: 10)
        self.assertEqual(record.sheet_revision, 4)
        explicit = roll_and_record(
            character=self.character, base_points=50, sheet_revision=9, roller=lambda: 10
        )
        self.assertEqual(explicit.sheet_revision, 9)

    def test_the_newest_revision_is_used_when_the_document_has_none(self):
        self.character.raw_data = {"pointBuy": {"name": "Ryker Hendrix"}}
        self.character.save(update_fields=["raw_data"])
        self.assertIsNone(current_revision(self.character))
        record = roll_and_record(character=self.character, base_points=50, roller=lambda: 10)
        self.assertIsNone(record.sheet_revision)

    def test_defaulting_suppresses_criticals_end_to_end(self):
        plain = roll_and_record(character=self.character, base_points=50, roller=lambda: 0)
        self.assertEqual(plain.result, CRITICAL_SUCCESS)
        defaulting = roll_and_record(
            character=self.character, base_points=50, defaulting=True, roller=lambda: 0
        )
        self.assertEqual(defaulting.result, SUCCESS)
        self.assertEqual(defaulting.reproduce(), SUCCESS)

    def test_a_participant_who_is_not_a_record_can_roll(self):
        record = roll_and_record(actor_label="Drone 3", base_points=40, roller=lambda: 12)
        self.assertIsNone(record.character)
        self.assertEqual(record.actor_label, "Drone 3")
        self.assertIn("Drone 3", str(record))


class PoolSpendTests(PlayLayerTestCase):
    """Pool points change what is rolled against, and are written down where they were spent."""

    def test_a_bonus_pool_adds_twenty_to_the_target(self):
        record = roll_and_record(
            character=self.character,
            base_points=25,
            pools=[{"pool": "insight", "action": "bonus"}],
            roller=lambda: 40,
        )
        self.assertEqual(record.target, 45)
        self.assertEqual(record.pools[0]["pool"], "insight")
        self.assertEqual(record.pools[0]["points"], 1)

    def test_ignoring_modifiers_drops_the_penalties(self):
        record = roll_and_record(
            character=self.character,
            base_points=55,
            modifiers=[{"name": "Full move", "value": -20}, {"name": "Wounds", "value": -10}],
            pools=[{"pool": "flex", "action": "ignore_mods"}],
            roller=lambda: 50,
        )
        self.assertEqual(record.target, 55)
        # The parts are still recorded: they were waived, not absent.
        self.assertEqual(len(record.modifier_parts), 2)

    def test_a_flip_flop_changes_the_roll_after_it_is_seen(self):
        record = roll_and_record(
            character=self.character,
            base_points=50,
            pools=[{"pool": "flex", "action": "flip_flop"}],
            roller=lambda: 73,
        )
        self.assertEqual(record.roll, 37)
        self.assertEqual(record.pools[0]["action"], "flip_flop")
        self.assertEqual((record.pools[0]["from"], record.pools[0]["to"]), (73, 37))
        self.assertEqual(record.reproduce(), record.result)

    def test_a_rule_we_do_not_have_is_refused_rather_than_ignored(self):
        with self.assertRaises(TestNotRecordable):
            roll_and_record(
                character=self.character,
                base_points=50,
                pools=[{"pool": "moxie", "action": "improve"}],
            )

    def test_impossible_spends_are_refused(self):
        for bad in (
            [{"pool": "luck"}],
            [{"pool": "insight", "action": "wish"}],
            [{"pool": "insight", "points": -2}],
            ["insight"],
        ):
            with self.subTest(spend=bad):
                with self.assertRaises(TestNotRecordable):
                    roll_and_record(character=self.character, base_points=50, pools=bad)


class SituationTests(PlayLayerTestCase):
    """A test can live inside an encounter, inside a scene, inside a simulspace."""

    def setUp(self):
        super().setUp()
        self.simulspace = Situation.objects.create(
            kind=Situation.KIND_SIMULSPACE,
            title="Arecibo, subsurface",
            clock_label="Day 3, 06:40 station time",
            created_by=self.owner,
        )
        self.scene = Situation.objects.create(
            kind=Situation.KIND_SCENE, title="The quiet ward", parent=self.simulspace
        )
        self.encounter = Situation.objects.create(
            kind=Situation.KIND_ENCOUNTER, title="Something in the dark", parent=self.scene
        )

    def test_a_test_knows_what_it_happened_inside(self):
        record = roll_and_record(
            character=self.character,
            situation=self.encounter,
            base_points=45,
            label="Fray the edge",
            in_fiction_time="Day 3, 06:47 station time",
            roller=lambda: 40,
        )
        self.assertEqual(record.situation, self.encounter)
        self.assertEqual(record.in_fiction_time, "Day 3, 06:47 station time")
        chain = situation_chain(self.encounter)
        self.assertEqual([situation.title for situation in chain], [
            "Arecibo, subsurface",
            "The quiet ward",
            "Something in the dark",
        ])

    def test_tests_are_read_back_through_the_situations_that_contain_them(self):
        inside_encounter = roll_and_record(
            character=self.character, situation=self.encounter, base_points=45, roller=lambda: 40
        )
        roll_and_record(character=self.character, situation=self.scene, base_points=45, roller=lambda: 40)
        roll_and_record(character=self.character, base_points=45, roller=lambda: 40)  # a demo roll

        self.assertIn(inside_encounter, tests_in(self.encounter))
        self.assertIn(inside_encounter, tests_in(self.scene))  # it happened in the scene too
        self.assertIn(inside_encounter, tests_in(self.simulspace))
        self.assertNotIn(inside_encounter, tests_in(self.scene, include_children=False))
        self.assertEqual(tests_in(self.simulspace).count(), 2)
        # A demo roll belongs to no situation, so no situation claims it -- and neither the
        # simulspace nor the scene was rolled in directly here.
        self.assertEqual(tests_in(self.simulspace, include_children=False).count(), 0)
        self.assertEqual(tests_in(self.scene, include_children=False).count(), 1)

    def test_a_situation_can_be_wrapped_without_losing_what_happened_in_it(self):
        record = roll_and_record(
            character=self.character, situation=self.encounter, base_points=45, roller=lambda: 40
        )
        self.encounter.status = Situation.STATUS_WRAPPED
        self.encounter.save(update_fields=["status", "updated_at"])
        self.encounter.refresh_from_db()
        self.assertTrue(self.encounter.is_wrapped)
        self.assertIn(record, tests_in(self.encounter))

    def test_the_kinds_are_data(self):
        self.assertEqual(
            {choice[0] for choice in Situation.KIND_CHOICES},
            {"simulspace", "scene", "encounter"},
        )
        self.assertEqual(self.simulspace.get_kind_display(), "Simulspace")
        self.assertEqual(self.encounter.get_kind_display(), "Encounter")


class RefusalTests(PlayLayerTestCase):
    """Anything that cannot be recorded honestly is refused, with a reason."""

    def test_a_test_needs_somebody(self):
        with self.assertRaises(TestNotRecordable):
            roll_and_record(base_points=50)

    def test_an_unknown_test_type_is_refused(self):
        with self.assertRaises(TestNotRecordable):
            roll_and_record(character=self.character, test_type="vibes", base_points=50)

    def test_a_modifier_that_is_not_a_number_is_refused(self):
        with self.assertRaises(TestNotRecordable):
            roll_and_record(
                character=self.character,
                base_points=50,
                modifiers=[{"name": "Difficulty", "value": "very hard"}],
            )

    def test_every_stored_row_agrees_with_the_rules(self):
        for roll in range(0, 100):
            record = roll_and_record(
                character=self.character, base_points=45, roller=lambda roll=roll: roll
            )
            with self.subTest(roll=roll):
                self.assertEqual(record.reproduce(), record.result)