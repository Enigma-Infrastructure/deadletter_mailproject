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

    def test_the_die_marker_is_read_whatever_its_case(self):
        # D120, 2026-12-23. The engine reads `d` case-sensitively, so `1D6` was refused with
        # "I cannot read" -- and it is the form a reader's keyboard gives them. Case is folded
        # outside brackets only, so a note keeps the capitalisation its author typed.
        self.assertEqual(self.one("1D6").total, self.one("1d6").total)
        self.assertEqual(self.one("D20", seed=5).total, self.one("d20", seed=5).total)
        self.assertEqual(self.one("4D6KH3").expression, "4d6kh3")
        self.assertEqual(self.one("1D6 [To Hit]").expression, "1d6 [To Hit]")
        random.seed(5)
        message = dr.roll_message("1D20+5 [To Hit]", actor="TestAgent")
        self.assertIn("[To Hit]", message)
        self.assertNotIn("1D20", message)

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


    def test_a_target_reads_a_sum_and_refuses_anything_else(self):
        # D120, 2026-12-23: Ari, "Dice commands should allow syntax (ie: internal addition)".
        # Addition and subtraction, read here rather than by `eval`, so `45*10` is refused
        # rather than guessed at.
        self.assertEqual(dr.parse_target("45+10"), 55)
        self.assertEqual(dr.parse_target("45 + 10"), 55)
        self.assertEqual(dr.parse_target("100"), 100)
        self.assertEqual(dr.parse_target("45-50"), -5)  # the floor is the rules', applied later
        self.assertIsNone(dr.parse_target(""))
        self.assertIsNone(dr.parse_target("   "))
        for bad in ("45*10", "abc", "45+", "45--10", "1d6"):
            with self.subTest(target=bad):
                with self.assertRaises(dr.DiceError) as caught:
                    dr.parse_target(bad)
                self.assertIn("reads a sum of whole numbers", str(caught.exception))
        with self.assertRaises(dr.DiceError) as caught:
            dr.parse_target(str(dr.MAX_TARGET + 1))
        self.assertIn(f"no higher than {dr.MAX_TARGET}", str(caught.exception))

    def test_a_sum_reaches_the_ladder_as_one_number(self):
        # The command hands `parse_target`'s answer to the roller, so a sum is one target and
        # not a second kind of target.
        rolls = self.roll("1d100", seed=5, crit=dr.CRIT_EP, target=dr.parse_target("45+10"))
        self.assertIn("vs 55", rolls[0].reading)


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


class CritModeTests(DiceRollerTestCase):
    """A crit mode reads a roll. It never changes a die, and it says when it cannot read one."""

    def reading(self, text, *, seed=TABLE_SEED, crit, **kwargs):
        return self.one(text, seed=seed, crit=crit, **kwargs).reading

    def test_dnd_reads_a_twenty_as_a_critical(self):
        roll = self.one("1d20", seed=5, crit=dr.CRIT_DND)
        self.assertEqual(roll.detail, "1d20 (**20**) = `20`")
        self.assertEqual(roll.reading, "critical! (20)")

    def test_dnd_reads_a_one_as_a_critical_failure(self):
        self.assertEqual(
            self.reading("1d20", seed=31, crit=dr.CRIT_DND),
            "critical failure! (1)",
        )

    def test_dnd_says_nothing_when_a_d20_is_just_a_number(self):
        # The verdict is the engine's own `crit`, and NONE for a roll that was neither 1 nor 20.
        self.assertIsNone(self.reading("1d20", seed=1, crit=dr.CRIT_DND))

    def test_dnd_says_it_cannot_read_another_shape(self):
        # Quiet would read as "the rules looked and found no crit", so it speaks instead.
        for text in ("4d6kh3", "2d6", "2+3", "1d6"):
            with self.subTest(text=text):
                self.assertEqual(
                    self.reading(text, seed=1, crit=dr.CRIT_DND),
                    "no d&d reading (needs a single kept d20)",
                )

    def test_exploding_reads_the_dice_that_exploded(self):
        roll = self.one("1d6e6", seed=19, crit=dr.CRIT_EXPLODING)
        # The engine's own mark on the literal (`Literal.exploded`), which the renderer draws as
        # `!`, is what makes a die the crit here.
        self.assertEqual(roll.detail, "1d6e6 (**6!**, **1**) = `7`")
        self.assertEqual(roll.reading, "critical (exploded 6)")

    def test_exploding_follows_the_engines_threshold_rather_than_the_maximum_face(self):
        # `e5` explodes on a 5, which is no die's maximum: reading the mark rather than comparing
        # faces to die sizes is what keeps the engine's threshold the engine's business.
        roll = self.one("2d6e5", seed=1, crit=dr.CRIT_EXPLODING)
        self.assertEqual(roll.detail, "2d6e5 (2, 5!, **1**) = `8`")
        self.assertEqual(roll.reading, "critical (exploded 5)")

    def test_exploding_says_nothing_when_a_maximum_did_not_explode(self):
        # A 6 with no `e` is a 6. The mode's crit is the explosion, not the face that would
        # trigger one -- `2d6e5` above is the difference, and this is the pair that pins it.
        roll = self.one("4d6kh3", seed=4, crit=dr.CRIT_EXPLODING)
        self.assertEqual(roll.detail, "4d6kh3 (2, 3, ~~**1**~~, **6**) = `11`")
        self.assertIsNone(roll.reading)

    def test_a_reroll_is_not_an_explosion(self):
        self.assertIsNone(self.reading("1d20rr1", seed=1, crit=dr.CRIT_EXPLODING))

    def test_exploding_says_nothing_when_nothing_exploded(self):
        self.assertIsNone(self.reading("2d6e6", seed=1, crit=dr.CRIT_EXPLODING))

    def test_exploding_says_it_cannot_read_a_diceless_expression(self):
        self.assertEqual(
            self.reading("2+3", crit=dr.CRIT_EXPLODING),
            "no exploding reading (this expression rolls no dice)",
        )

    def test_ep_reads_00_as_a_critical_success(self):
        roll = self.one("1d100", seed=23, crit=dr.CRIT_EP)
        # A d100 that lands on 100 is EP's 00 -- the range is 00-99, and 00 reads as zero.
        self.assertEqual(roll.detail, "1d100 (**100**) = `100`")
        self.assertEqual(roll.reading, "eclipse phase: critical success (00)")

    def test_ep_reads_99_as_a_critical_failure(self):
        self.assertEqual(
            self.reading("1d100", seed=140, crit=dr.CRIT_EP),
            "eclipse phase: critical failure (99)",
        )

    def test_ep_reads_doubles_but_wants_a_target_for_the_way(self):
        # A double is only a critical in EP once the target says which way it went.
        self.assertEqual(
            self.reading("1d100", seed=21, crit=dr.CRIT_EP),
            "eclipse phase: doubles (22) -- a target says which way",
        )

    def test_ep_with_a_target_uses_the_play_layers_ladder(self):
        # The labels come from `success_test`, the same function the roller calls: one rules
        # implementation, and a second opinion here would be a second implementation.
        self.assertEqual(
            self.reading("1d100", seed=7, crit=dr.CRIT_EP, target=50),
            "eclipse phase: Superior success vs 50 (42)",
        )
        self.assertEqual(
            self.reading("1d100", seed=37, crit=dr.CRIT_EP, target=50),
            "eclipse phase: Critical failure vs 50 (88)",
        )

    def test_ep_with_a_target_answers_even_when_the_roll_is_ordinary(self):
        # Without a target a plain number gets no line at all; with one the ladder always answers.
        roll = self.one("1d100", seed=1, crit=dr.CRIT_EP, target=50)
        self.assertEqual(roll.total, 18)
        self.assertEqual(roll.reading, "eclipse phase: Success vs 50 (18)")
        self.assertIsNone(self.reading("1d100", seed=1, crit=dr.CRIT_EP))

    def test_ep_says_it_cannot_read_a_shape_it_cannot(self):
        self.assertEqual(
            self.reading("4d6kh3", seed=1, crit=dr.CRIT_EP),
            "no eclipse phase reading (needs a single 1d100 roll)",
        )

    def test_ep_will_not_read_a_total(self):
        # EP's rules read the die's two digits, so a modifier is not an EP reading -- and dropping
        # it quietly would answer a question the roller did not ask.
        self.assertEqual(
            self.reading("1d100+5", seed=1, crit=dr.CRIT_EP),
            "no eclipse phase reading -- eclipse phase reads the die's own digits, not a total: "
            "roll `1d100` on its own",
        )

    def test_ep_reads_a_percentile_die_that_is_kept_by_a_keep_modifier(self):
        # `1d100kh1` is still just the die, so there is nothing between EP and its two digits.
        self.assertEqual(
            self.reading("1d100kh1", seed=23, crit=dr.CRIT_EP),
            "eclipse phase: critical success (00)",
        )

    def test_ep_will_not_read_a_tens_die(self):
        # `d%` here rolls 0, 10 ... 90, so it can never show 99. The mode says so rather than
        # quietly grading a tens die against EP's rules.
        reading = self.reading("d%", seed=11, crit=dr.CRIT_EP)
        self.assertIn("tens die", reading)
        self.assertIn("`1d100`", reading)

    def test_each_repeat_is_read_for_itself(self):
        # One `crit` reads every roll the command makes, not the command once.
        rolls = self.roll("1d20", seed=5, repeat=4, crit=dr.CRIT_DND)
        self.assertEqual([roll.total for roll in rolls], [20, 9, 12, 17])
        self.assertEqual(
            [roll.reading for roll in rolls],
            ["critical! (20)", None, None, None],
        )

    def test_the_reading_rides_on_its_own_line(self):
        random.seed(5)
        message = dr.roll_message("1d20", actor="TestAgent", crit=dr.CRIT_DND)
        self.assertEqual(
            message.splitlines(),
            ["**TestAgent** rolls:", "1d20 (**20**) = `20` — critical! (20)"],
        )


class CritModeRefusalTests(DiceRollerTestCase):
    """Options that cannot apply are refused before any die is rolled, not silently dropped."""

    def refused(self, text, **kwargs):
        with self.assertRaises(dr.DiceError) as caught:
            self.roll(text, **kwargs)
        return str(caught.exception)

    def test_a_target_needs_the_mode_that_can_use_it(self):
        message = self.refused("1d20", crit=dr.CRIT_DND, target=50)
        self.assertIn("`target` only means something with `crit:ep`", message)

    def test_a_target_is_a_whole_number_in_the_rules_own_range(self):
        # Revised in place, D120 2026-12-23. The ceiling was 99 and 100 was refused; Ari ruled
        # "Target should not be capped at 99 (should accept higher numbers, even though 99-crit
        # fail is the only failure option)", so 100 is an ordinary target now and the ceiling is
        # a typo guard. The floor moved to the rules: a target below zero is read as zero by
        # `success_test.clamp_target`, so it is no longer refused here.
        self.assertEqual(dr.MIN_TARGET, 0)
        self.assertEqual(dr.MAX_TARGET, 999)
        for bad in (1000, True, "50", 50.5):
            with self.subTest(target=bad):
                message = self.refused("1d100", crit=dr.CRIT_EP, target=bad)
                self.assertIn("`target` must be a whole number no higher than 999", message)
        for good in (100, 120, 999):
            with self.subTest(target=good):
                self.roll("1d100", seed=5, crit=dr.CRIT_EP, target=good)

    def test_a_target_below_zero_is_the_rules_floor_and_not_a_refusal(self):
        # The floor belongs to `clamp_target`, and it is applied where the number is named, so
        # the sentence and the ladder agree. (D120, 2026-12-23.)
        rolls = self.roll("1d100", seed=5, crit=dr.CRIT_EP, target=-5)
        self.assertIn("vs 0 ", rolls[0].reading + " ")
        self.assertNotIn("vs -5", rolls[0].reading)

    def test_an_unknown_crit_mode_is_refused(self):
        message = self.refused("1d20", crit="lucky")
        self.assertIn("Unknown crit mode 'lucky'", message)
        self.assertIn("exploding", message)

    def test_advantage_is_refused_where_it_could_not_apply(self):
        # The applicability check is `d20.utils.ast_adv_copy`, the very function the engine uses
        # to apply advantage -- consulted on a parsed tree, so the refusal costs no dice.
        message = self.refused("4d6kh3+2", advantage=dr.ADVANTAGE_ADVANTAGE)
        self.assertIn("`advantage` would not change `4d6kh3+2`", message)
        self.assertIn("leftmost die is a single `1d20`", message)
        for text in ("2d6", "d%", "1d6", "2+3", "2d20kh1"):
            with self.subTest(text=text):
                for advantage in ("advantage", "disadvantage"):
                    self.assertIn("would not change", self.refused(text, advantage=advantage))

    def test_advantage_still_reaches_a_d20(self):
        random.seed(7)
        roll = dr.roll_notation("1d20+3", advantage=dr.ADVANTAGE_ADVANTAGE)[0]
        self.assertEqual(roll.detail, "2d20kh1 (11, ~~5~~) + 3 = `14`")


class SourceTests(DiceRollerTestCase):
    """A source is a target that arrives with a name, and the sheet owns the number.

    `RollSource` carries only a label and a value because this module still owns nothing but the
    dice: the *resolution* of the name happens in `sheet_stat_service.option_for`, on the caller's
    sheet, before it ever gets here (see `_resolve_dice_source_async` in the bot). What is pinned
    here is that a named source behaves exactly like the number it stands for -- the same seed
    rolls the same dice -- and that a refusal for it is worded in the word the reader used.
    """

    def reading(self, text, *, seed=TABLE_SEED, crit, **kwargs):
        return self.one(text, seed=seed, crit=crit, **kwargs).reading

    def refused(self, text, **kwargs):
        with self.assertRaises(dr.DiceError) as caught:
            self.roll(text, **kwargs)
        return str(caught.exception)

    def test_a_source_names_itself_in_the_verdict(self):
        # "vs Infosec (62)" is a result the table can argue with; "vs 62" is a number nobody can place.
        reading = self.reading(
            "1d100", seed=7, crit=dr.CRIT_EP, source=dr.RollSource("Infosec", 50)
        )
        self.assertIn("vs Infosec (50)", reading)

    def test_a_source_and_a_target_together_are_refused(self):
        # Two answers to one question are refused rather than resolved: the reader picks one word.
        message = self.refused(
            "1d100", crit=dr.CRIT_EP, target=50, source=dr.RollSource("Infosec", 62)
        )
        self.assertIn("Name one of them", message)

    def test_a_source_is_refused_in_its_own_word_when_the_mode_cannot_read_one(self):
        message = self.refused("1d100", source=dr.RollSource("Infosec", 62))
        self.assertIn("`source` only means something with `crit:ep`", message)

    def test_a_source_out_of_range_is_refused_in_its_own_word(self):
        # Revised in place, D120 2026-12-23: 120 was out of range while the ceiling was 99, and
        # is an ordinary source now. The ceiling is the typo guard's, and the word is still
        # `source` rather than `target`.
        message = self.refused(
            "1d100", crit=dr.CRIT_EP, source=dr.RollSource("Infosec", dr.MAX_TARGET + 1)
        )
        self.assertIn(f"`source` must be a whole number no higher than {dr.MAX_TARGET}", message)
        # And a source above 99 is read, not clamped away.
        reading = self.one(
            "1d100", seed=5, crit=dr.CRIT_EP, source=dr.RollSource("Infosec", 120)
        ).reading
        self.assertIn("vs Infosec (120)", reading)

    def test_a_source_does_not_change_what_is_rolled(self):
        # The reading is not an action: the same seed rolls the same dice with and without a name,
        # so a source can only ever change the sentence about them.
        with_source = self.one(
            "1d100", seed=7, crit=dr.CRIT_EP, source=dr.RollSource("Infosec", 50)
        )
        with_target = self.one("1d100", seed=7, crit=dr.CRIT_EP, target=50)
        self.assertEqual(with_source.detail, with_target.detail)
        self.assertNotEqual(with_source.reading, with_target.reading)

    def test_a_message_carries_the_source_name(self):
        # `roll_message` is what the command calls; the name has to survive the rendering.
        random.seed(7)
        message = dr.roll_message(
            "1d100",
            actor="TestAgent",
            crit=dr.CRIT_EP,
            source=dr.RollSource("Infosec", 50),
        )
        self.assertIn("**TestAgent** rolls:", message)
        self.assertIn("vs Infosec (50)", message)

    def test_a_source_still_writes_nothing(self):
        self.roll("1d100", crit=dr.CRIT_EP, source=dr.RollSource("Infosec", 50))
        self.assertEqual(TestRecord.objects.count(), 0)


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
