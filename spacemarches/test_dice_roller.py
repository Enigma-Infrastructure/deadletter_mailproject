"""The general dice roller: the notation it reads, the limits it enforces, and what it prints.

The dice come from the engine's own module-level `random`, so every test seeds it and then asserts
the exact sentence. That is the point of a notation table: it pins what each operator *means* --
that `4d6kh3` drops the lowest die is a fact about the rendering, not a mood -- and it is also how
a future upgrade of the engine gets read rather than trusted.

Nothing here is written down, and two tests hold that: the roll runs with no queries at all, and no
`TestRecord` appears. A roll typed into a channel is not a test.
"""
from __future__ import annotations

import random

from django.test import TestCase

from spacemarches.models import TestRecord
from spacemarches.services import dice_roller as dr

#: The seed the notation table is pinned against.
TABLE_SEED = 11


class DiceRollerTestCase(TestCase):
    """Restores the shared RNG after each test, because the engine draws from it."""

    def setUp(self):
        super().setUp()
        self._random_state = random.getstate()

    def tearDown(self):
        random.setstate(self._random_state)
        super().tearDown()

    def roll(self, text, *, seed=TABLE_SEED, **kwargs):
        random.seed(seed)
        return dr.roll_notation(text, **kwargs)

    def one(self, text, *, seed=TABLE_SEED, **kwargs):
        return self.roll(text, seed=seed, **kwargs)[0]


class NotationTests(DiceRollerTestCase):
    def test_the_notation_table(self):
        """What the command advertises, rolled against a known seed."""
        cases = (
            ("2d6+3", "2d6 (4, 5) + 3 = `12`", 12),
            ("4d6kh3", "4d6kh3 (2, 5, 5, ~~2~~) = `12`", 12),
            ("4d6kh3+2", "4d6kh3 (4, 5, 4, ~~4~~) + 2 = `15`", 15),
            ("10d6k5", "10d6k5 (~~4~~, 5, ~~4~~, ~~4~~, 5, 5, ~~2~~, ~~2~~, 5, ~~4~~) = `20`", 20),
            ("2d20kh1", "2d20kh1 (~~15~~, 18) = `18`", 18),
            ("2d6e6", "2d6e6 (4, 5) = `9`", 9),
            ("1d20ro1", "1d20ro1 (15) = `15`", 15),
            ("4d6mi2", "4d6mi2 (4, 5, 4, 4) = `17`", 17),
            ("d%", "1d% (70) = `70`", 70),
            ("1d20+5 [to hit]", "1d20 (15) + 5 [to hit] = `20`", 20),
            ("1d4+2d6-1", "1d4 (**4**) + 2d6 (5, 4) - 1 = `12`", 12),
            ("1d20*2", "1d20 (15) * 2 = `30`", 30),
            ("8d6", "8d6 (4, 5, 4, 4, 5, 5, 2, 2) = `31`", 31),
        )
        for text, detail, total in cases:
            with self.subTest(text=text):
                roll = self.one(text, seed=3 if text == "4d6kh3" else TABLE_SEED)
                self.assertEqual(roll.detail, detail)
                self.assertEqual(roll.total, total)
                self.assertEqual(roll.expression, text)

    def test_the_total_is_a_number_as_well_as_a_sentence(self):
        # So that a caller never has to read the sentence to get the number.
        roll = self.one("4d6kh3 + 2")
        self.assertIsInstance(roll.total, int)
        self.assertTrue(roll.detail.endswith(f"= `{roll.total}`"))

    def test_keep_highest_drops_the_low_die(self):
        # seed 3: (2, 5, 5, 2) keeps both 5s and one 2, and drops the other -- 12, not 14.
        roll = self.one("4d6kh3", seed=3)
        self.assertEqual(roll.total, 12)
        self.assertIn("~~2~~", roll.detail)

    def test_an_explosion_adds_a_die(self):
        # seed 19: the six rolls again, so three dice appear where the notation asks for two.
        roll = self.one("2d6e6", seed=19)
        self.assertEqual(roll.detail, "2d6e6 (**6!**, **1**, 5) = `12`")

    def test_a_reroll_replaces_the_die(self):
        # seed 31: the one is struck out and a fresh die stands in its place.
        roll = self.one("1d20ro1", seed=31)
        self.assertEqual(roll.detail, "1d20ro1 (**~~1~~**, 16) = `16`")

    def test_a_minimum_lifts_a_low_die(self):
        # seed 1: the 1 becomes a 2 rather than being rerolled, which is what `mi` means.
        roll = self.one("4d6mi2", seed=1)
        self.assertEqual(roll.detail, "4d6mi2 (2, 5, 1 -> 2, 3) = `12`")

    def test_advantage_rolls_twice_and_keeps_the_better(self):
        roll = self.one("1d20+3", seed=7, advantage="advantage")
        self.assertEqual(roll.detail, "2d20kh1 (11, ~~5~~) + 3 = `14`")

    def test_disadvantage_rolls_twice_and_keeps_the_worse(self):
        roll = self.one("1d20+3", seed=7, advantage="disadvantage")
        self.assertEqual(roll.detail, "2d20kl1 (~~11~~, 5) + 3 = `8`")

    def test_several_expressions_in_one_command(self):
        rolls = self.roll("2d6+3; 1d20+5")
        self.assertEqual([r.expression for r in rolls], ["2d6+3", "1d20+5"])
        self.assertEqual(len(rolls), 2)

    def test_repeat_rolls_the_same_expression_again(self):
        rolls = self.roll("1d20+3", repeat=3)
        self.assertEqual(len(rolls), 3)
        self.assertEqual({r.expression for r in rolls}, {"1d20+3"})


class RefusalTests(DiceRollerTestCase):
    def refused(self, text, **kwargs):
        with self.assertRaises(dr.DiceError) as caught:
            self.roll(text, **kwargs)
        return str(caught.exception)

    def test_an_empty_command_is_refused_with_an_example(self):
        message = self.refused("   ")
        self.assertIn("Give me something to roll", message)
        self.assertIn("2d6+3", message)

    def test_unreadable_notation_hands_back_what_was_typed(self):
        message = self.refused("1d20 +")
        self.assertIn("`1d20 +`", message)
        self.assertIn("4d6kh3", message)

    def test_a_trailing_character_is_refused_rather_than_swallowed(self):
        # The engine can read anything it cannot parse as a bare comment, which would roll `2d6`
        # and say nothing about the `!` -- a silent loss of what the reader typed. Strict parse.
        message = self.refused("2d6!")
        self.assertIn("`2d6!`", message)
        self.assertIn("2d6e6", message)

    def test_a_bare_comment_is_refused_and_the_bracket_form_is_shown(self):
        # The one deliberate divergence from Avrae, recorded in the module docstring.
        message = self.refused("1d20+5 to hit")
        self.assertIn("`1d20+5 to hit`", message)
        self.assertIn("[to hit]", message)

    def test_a_bracketed_comment_is_read(self):
        self.assertEqual(self.one("1d20+5 [to hit]").total, 20)

    def test_an_empty_expression_between_separators_is_refused(self):
        self.assertIn("empty", self.refused("1d6;;1d6"))
        self.assertIn("empty", self.refused(";"))

    @staticmethod
    def _length_message(length):
        return f"That is {length} characters; the limit is {dr.MAX_INPUT_CHARS}. {dr.limits_text()}"

    def test_the_character_limit_at_and_over(self):
        at_the_limit = "1d6 [" + "x" * (dr.MAX_INPUT_CHARS - 6) + "]"
        self.assertEqual(len(at_the_limit), dr.MAX_INPUT_CHARS)
        self.assertIsInstance(self.one(at_the_limit).total, int)

        over = "1d6 [" + "x" * (dr.MAX_INPUT_CHARS - 5) + "]"
        self.assertEqual(len(over), dr.MAX_INPUT_CHARS + 1)
        self.assertEqual(self.refused(over), self._length_message(dr.MAX_INPUT_CHARS + 1))

    def test_the_expression_limit_at_and_over(self):
        self.assertEqual(len(self.roll(";".join(["1d6"] * dr.MAX_EXPRESSIONS))), dr.MAX_EXPRESSIONS)
        message = self.refused(";".join(["1d6"] * (dr.MAX_EXPRESSIONS + 1)))
        self.assertIn(f"That is {dr.MAX_EXPRESSIONS + 1} expressions", message)
        self.assertIn(str(dr.MAX_EXPRESSIONS), message)

    def test_the_repeat_limit_at_and_over(self):
        self.assertEqual(len(self.roll("1d6", repeat=dr.MAX_REPEAT)), dr.MAX_REPEAT)
        for bad in (dr.MAX_REPEAT + 1, 0, -3, True, "3"):
            with self.subTest(repeat=bad):
                self.assertIn("`repeat`", self.refused("1d6", repeat=bad))

    def test_the_dice_limit_at_and_over(self):
        self.assertEqual(len(self.roll("100d6", repeat=5)), 5)  # exactly MAX_DICE
        message = self.refused("100d6", repeat=6)
        self.assertIn(f"{dr.MAX_DICE + 100} dice", message)
        self.assertIn(str(dr.MAX_DICE), message)

    def test_a_refusal_says_it_counts_a_lower_bound(self):
        # `e` and `rr` ask for dice the syntax does not show, so the count is stated as a floor
        # rather than as a promise.
        self.assertIn("at least", self.refused("501d6"))

    def test_an_unknown_advantage_is_refused(self):
        self.assertIn("Unknown advantage", self.refused("1d6", advantage="lucky"))

    def test_a_refusal_costs_no_dice(self):
        # Nothing is rolled until the whole command has been read: a bad third expression must not
        # leave two rolls' worth of an answer behind.
        for text in ("1d6; 1d6; nope", "1d6; 1d6; 1d6; 1d6; 1d6; 1d6"):
            with self.subTest(text=text):
                with self.assertRaises(dr.DiceError):
                    self.roll(text)


class RenderingTests(DiceRollerTestCase):
    def render(self, text, *, actor="TestAgent", advantage=dr.ADVANTAGE_NONE, repeat=1, seed=TABLE_SEED):
        random.seed(seed)
        return dr.roll_message(text, actor=actor, advantage=advantage, repeat=repeat)

    def test_the_actor_is_named_and_the_roll_is_shown(self):
        message = self.render("2d6+3")
        self.assertEqual(
            message.splitlines(),
            ["**TestAgent** rolls:", "2d6 (4, 5) + 3 = `12`"],
        )

    def test_the_actor_is_a_name_and_not_a_mention(self):
        # A raw Discord id is a machine value, and the house rule is that a reader sees a name.
        self.assertNotIn("<", self.render("1d6"))

    def test_several_expressions_are_labelled_with_what_was_typed(self):
        message = self.render("2d6+3; 1d20+5")
        self.assertIn("`2d6+3` → 2d6 (4, 5) + 3 = `12`", message)
        self.assertIn("`1d20+5` → 1d20 (15) + 5 = `20`", message)

    def test_repeats_are_counted_within_each_expression(self):
        # Two expressions repeated twice is `[1/2]` twice and `[2/2]` twice -- never `[3/2]`, which
        # is what counting over all the rolls at once produces.
        message = self.render("1d6; 1d6", repeat=2)
        self.assertEqual(message.count("[1/2]"), 2)
        self.assertEqual(message.count("[2/2]"), 2)
        self.assertNotIn("[3/2]", message)
        self.assertNotIn("[4/2]", message)

    def test_advantage_is_stated_in_the_header(self):
        for advantage, word in (("advantage", "at advantage"), ("disadvantage", "at disadvantage")):
            with self.subTest(advantage=advantage):
                self.assertIn(word, self.render("1d20+3", advantage=advantage))
        self.assertNotIn("advantage", self.render("1d20+3").splitlines()[0])

    def test_a_long_answer_stops_and_says_how_much_it_left_out(self):
        message = self.render("40d6", repeat=12)
        self.assertLessEqual(len(message), dr.MAX_MESSAGE_CHARS)
        self.assertIn("more roll(s), which do not fit in one message", message)
        self.assertRegex(message, r"_\.\.\.and \d+ more roll\(s\)")

    def test_a_short_answer_says_nothing_about_leaving_rolls_out(self):
        self.assertNotIn("more roll(s)", self.render("1d6", repeat=3))

    def test_the_notice_is_counted_in_the_limit(self):
        # The notice is what makes a short answer honest, so it must not be the thing that pushes
        # the answer over the limit. Every combination here is inside `MAX_DICE`.
        for expression, repeat in (("40d6", 12), ("25d6", dr.MAX_REPEAT), ("100d6", 5)):
            with self.subTest(expression=expression, repeat=repeat):
                message = self.render(expression, repeat=repeat)
                self.assertLessEqual(len(message), dr.MAX_MESSAGE_CHARS)


class NothingIsWrittenTests(DiceRollerTestCase):
    def test_rolling_touches_no_database(self):
        # The whole point of the command being a message: `roll_service` stays the only write path
        # for tests, and this does not become a second one.
        with self.assertNumQueries(0):
            message = dr.roll_message("4d6kh3 + 2; 1d20+5 [to hit]", actor="TestAgent", repeat=3)
        self.assertIn("TestAgent", message)

    def test_rolling_records_no_test(self):
        self.roll("8d6")
        self.assertEqual(TestRecord.objects.count(), 0)
