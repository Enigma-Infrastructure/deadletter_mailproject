"""The success-test rules, against the thresholds the Foundry EP2e system actually uses.

These are the load-bearing part of rolling: given ``(roll, target, defaulting)`` the answer is
fixed, and every edge in the ladder below is a case someone will eventually argue about at a
table -- zero with and without defaulting, 99 against a target of 99, a critical that is also
a superior roll. Ported from ``success-test.ts:248-276``; see ``docs/roll-model.md``.
"""
from django.test import SimpleTestCase

from spacemarches.services.success_test import (
    CRITICAL_FAILURE,
    CRITICAL_SUCCESS,
    FAILURE,
    POOLS,
    RESULT_LABELS,
    SUCCESS,
    SUCCESS_TEST_RESULTS,
    SUPERIOR_FAILURE,
    SUPERIOR_FAILURE_X2,
    SUPERIOR_SUCCESS,
    SUPERIOR_SUCCESS_X2,
    clamp_target,
    digits,
    flip_flop,
    get_success_test_result,
    is_critical_roll,
    pool_available,
    pool_for_aptitude,
    pool_maximum,
    roll_digit,
    roll_percentile,
    roll_success_test,
    spend_pool,
    succeeded,
    superior_effect_count,
    target_from,
)

# (roll, target, defaulting, expected) -- the ladder, edge by edge.
#
# Careful with doubles: 33, 66, 77 and friends are criticals before they are anything else, so
# the superior rungs are exercised with rolls whose digits differ.
LADDER = (
    (0, 50, False, CRITICAL_SUCCESS),  # zero is a critical success ...
    (0, 50, True, SUCCESS),  # ... unless defaulting, which suppresses criticals entirely
    (0, 0, False, CRITICAL_SUCCESS),  # a target of zero can still be hit perfectly
    (99, 99, False, CRITICAL_FAILURE),  # 99 is decided before the target is consulted
    (99, 50, False, CRITICAL_FAILURE),
    (11, 50, False, CRITICAL_SUCCESS),  # digits agree, and it is within the target
    (22, 90, False, CRITICAL_SUCCESS),
    (88, 90, False, CRITICAL_SUCCESS),  # a critical beats the "66 or more" x2 rule
    (11, 5, False, CRITICAL_FAILURE),  # digits agree, over the target
    (11, 50, True, SUCCESS),  # defaulting: same roll, no critical
    (67, 70, False, SUPERIOR_SUCCESS_X2),  # 67 or more on a success is a double superior
    (34, 50, False, SUPERIOR_SUCCESS),
    (32, 50, False, SUCCESS),
    (65, 50, False, SUPERIOR_FAILURE),  # 65 or less on a failure is a superior failure
    (5, 4, False, SUPERIOR_FAILURE_X2),  # low is not good when it misses by more than the line
    (67, 50, False, FAILURE),  # just over the failure line: no superiority
    (66, 70, False, CRITICAL_SUCCESS),  # 66 is a double: a critical, not a superior x2
    (33, 50, False, CRITICAL_SUCCESS),  # 33 is a double too, right on the boundary
    (77, 50, False, CRITICAL_FAILURE),  # and a double over the target is not merely a failure
)


class ThresholdLadderTests(SimpleTestCase):
    """Every rung, including the ones that look like contradictions."""

    def test_the_ladder(self):
        for roll, target, defaulting, expected in LADDER:
            with self.subTest(roll=roll, target=target, defaulting=defaulting):
                self.assertEqual(
                    get_success_test_result(roll, target, defaulting=defaulting),
                    expected,
                )

    def test_the_target_has_a_floor_and_no_ceiling(self):
        # Revised in place, D120 2026-12-23 -- was `test_the_target_is_clamped_to_the_dice`, which
        # asserted `clamp_target(120) == 99`. Ari: "Target should not be capped at 99 (should
        # accept higher numbers, even though 99-crit fail is the only failure option)". The floor
        # is still a rule; the ceiling is now the input's, not the ladder's.
        self.assertEqual(clamp_target(120), 120)
        self.assertEqual(clamp_target(-5), 0)
        self.assertEqual(clamp_target(50), 50)
        # A huge target cannot buy a critical: 99 stays a critical failure.
        self.assertEqual(get_success_test_result(99, 120), CRITICAL_FAILURE)
        # And every other roll under a target above 99 succeeds. The superior reading is the
        # roll's own, so 40 against 120 is a superior success and 88 is a critical one.
        self.assertEqual(get_success_test_result(40, 120), SUPERIOR_SUCCESS)
        self.assertEqual(get_success_test_result(88, 120), CRITICAL_SUCCESS)
        # And a target below zero is still a target of zero.
        self.assertEqual(get_success_test_result(0, -5), CRITICAL_SUCCESS)

    def test_success_and_superiority_are_read_off_the_result(self):
        self.assertTrue(succeeded(CRITICAL_SUCCESS))
        self.assertTrue(succeeded(SUPERIOR_SUCCESS_X2))
        self.assertFalse(succeeded(SUPERIOR_FAILURE))
        self.assertFalse(succeeded(FAILURE))
        self.assertEqual(superior_effect_count(SUPERIOR_SUCCESS_X2), 2)
        self.assertEqual(superior_effect_count(SUPERIOR_FAILURE_X2), 2)
        self.assertEqual(superior_effect_count(SUPERIOR_SUCCESS), 1)
        self.assertEqual(superior_effect_count(CRITICAL_SUCCESS), 0)

    def test_every_result_is_labelled_and_ordered(self):
        self.assertEqual(len(SUCCESS_TEST_RESULTS), 8)
        self.assertEqual(set(SUCCESS_TEST_RESULTS), set(RESULT_LABELS))
        self.assertEqual(SUCCESS_TEST_RESULTS[0], CRITICAL_FAILURE)
        self.assertEqual(SUCCESS_TEST_RESULTS[-1], CRITICAL_SUCCESS)


class DiceStructureTests(SimpleTestCase):
    """The digits are rules, not decoration."""

    def test_criticals_are_matching_digits(self):
        for roll in (0, 11, 22, 33, 44, 55, 66, 77, 88, 99):
            with self.subTest(roll=roll):
                self.assertTrue(is_critical_roll(roll))
        for roll in (1, 5, 10, 12, 21, 67, 76, 98):
            with self.subTest(roll=roll):
                self.assertFalse(is_critical_roll(roll))

    def test_flip_flop_swaps_the_digits(self):
        self.assertEqual(flip_flop(73), 37)
        self.assertEqual(flip_flop(5), 50)  # "05" reads as 50
        self.assertEqual(flip_flop(50), 5)
        self.assertEqual(flip_flop(0), 0)  # "00" is symmetric
        self.assertEqual(flip_flop(99), 99)

    def test_digits_read_tens_then_ones(self):
        self.assertEqual(digits(73), (7, 3))
        self.assertEqual(digits(5), (0, 5))
        self.assertEqual(digits(0), (0, 0))

    def test_a_roll_is_two_digits_wide(self):
        seen = set()
        for _ in range(400):
            roll = roll_percentile()
            self.assertTrue(0 <= roll <= 99, roll)
            self.assertTrue(0 <= roll_digit() <= 9)
            seen.add(roll)
        # Not a distribution test, just that it is not stuck on one number.
        self.assertGreater(len(seen), 40)


class TargetTests(SimpleTestCase):
    """A target is parts the server adds up, never a number the client hands over."""

    def test_modifiers_are_named_parts(self):
        modifiers = [
            {"name": "Difficulty", "value": -10},
            {"name": "Full move", "value": -20},
            {"name": "Aim", "value": 10},
        ]
        self.assertEqual(target_from(60, modifiers), 40)
        self.assertEqual(target_from(60), 60)
        self.assertEqual(target_from(60, [{"name": "no value"}]), 60)


class RollingTests(SimpleTestCase):
    """One function produces a roll, and it can be handed the number instead."""

    def test_a_roll_carries_everything_a_reader_needs(self):
        outcome = roll_success_test(50, roller=lambda: 34)
        self.assertEqual(outcome["roll"], 34)
        self.assertEqual(outcome["target"], 50)
        self.assertEqual(outcome["result"], SUPERIOR_SUCCESS)
        self.assertFalse(outcome["defaulting"])
        self.assertTrue(outcome["succeeded"])
        self.assertEqual(outcome["superiorEffects"], 1)

    def test_defaulting_travels_with_the_roll(self):
        outcome = roll_success_test(50, defaulting=True, roller=lambda: 11)
        self.assertEqual(outcome["result"], SUCCESS)
        self.assertTrue(outcome["defaulting"])

    def test_the_target_has_no_ceiling_and_99_still_critically_fails(self):
        # Revised in place, D120 2026-12-23 -- was `test_the_target_is_clamped_into_the_outcome`,
        # which asserted `outcome["target"] == 99` for a submitted 500. Ari: "Target should not be
        # capped at 99". The floor is still applied, and 99 is still a critical failure.
        outcome = roll_success_test(500, roller=lambda: 99)
        self.assertEqual(outcome["target"], 500)
        self.assertEqual(outcome["result"], CRITICAL_FAILURE)
        self.assertEqual(roll_success_test(-5, roller=lambda: 40)["target"], 0)


class PoolTests(SimpleTestCase):
    """Available is derived, spends accumulate, and nothing goes below zero."""

    def test_maximum_includes_a_capped_bonus(self):
        self.assertEqual(pool_maximum(6), 6)
        self.assertEqual(pool_maximum(6, 2), 8)
        self.assertEqual(pool_maximum(6, 9), 11)  # the bonus itself is capped at 5
        self.assertEqual(pool_maximum(0), 0)

    def test_available_is_clamped_both_ways(self):
        self.assertEqual(pool_available(6, 0), 6)
        self.assertEqual(pool_available(6, 4), 2)
        self.assertEqual(pool_available(6, 6), 0)
        self.assertEqual(pool_available(6, 99), 0)  # overspending does not go negative
        self.assertEqual(pool_available(6, -3), 6)

    def test_spends_accumulate_per_pool(self):
        spent = spend_pool({}, "insight")
        self.assertEqual(spent, {"insight": 1})
        spent = spend_pool(spent, "insight", 2)  # psi costs more than a point
        self.assertEqual(spent, {"insight": 3})
        spent = spend_pool(spent, "flex")
        self.assertEqual(spent, {"insight": 3, "flex": 1})

    def test_a_spend_is_never_negative(self):
        with self.assertRaises(ValueError):
            spend_pool({}, "insight", -1)
        with self.assertRaises(ValueError):
            spend_pool({}, "not-a-pool")

    def test_pools_follow_aptitudes(self):
        self.assertEqual(pool_for_aptitude("COG"), "insight")
        self.assertEqual(pool_for_aptitude("som"), "vigor")
        self.assertEqual(pool_for_aptitude("wil"), "moxie")
        self.assertIsNone(pool_for_aptitude("luck"))
        self.assertEqual(set(POOLS), {"insight", "moxie", "vigor", "flex", "threat"})