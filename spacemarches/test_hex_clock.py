"""The clock primitive (D43).

Its contract is the derivation, so these test it directly rather than through a caller: *given a
stored instant and a `now`, has it passed?* That is complete without a consumer, which is what makes
`hex_clock` safe to land before the frontier's window arrives to use it — unlike a parameter on an
existing function that nothing passes, which can rot silently while every test still passes.

The cases that matter are the ones a comparison operator does not handle for you: a **null** instant,
the boundary instant itself, a **naive** datetime, and a caller's own `at` rather than the wall
clock.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.test import SimpleTestCase
from django.utils import timezone

from spacemarches.services import hex_clock


class HexClockTests(SimpleTestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 13, 12, 0, tzinfo=dt_timezone.utc)

    def test_a_past_instant_has_passed(self):
        self.assertTrue(hex_clock.has_passed(self.at - timedelta(seconds=1), at=self.at))

    def test_a_future_instant_has_not(self):
        self.assertFalse(hex_clock.has_passed(self.at + timedelta(seconds=1), at=self.at))

    def test_the_boundary_instant_itself_has_passed(self):
        # Inclusive, and pinned because the other choice is defensible on paper: a duration whose
        # end is not itself reachable never ends, so "has passed" has to include the instant.
        self.assertTrue(hex_clock.has_passed(self.at, at=self.at))

    def test_no_deadline_is_not_an_expired_one(self):
        # The pin that matters most. A board with no window and a board whose window closed are
        # different boards, and `None` must not read as the second one -- a falsy check gets this
        # backwards, and every `if row.expires_at` written to avoid `None` inherits the mistake.
        self.assertFalse(hex_clock.has_passed(None, at=self.at))

    def test_no_deadline_has_no_remaining_time(self):
        self.assertIsNone(hex_clock.remaining(None, at=self.at))

    def test_no_deadline_is_answered_without_the_wall_clock(self):
        # A caller reading a board of unlimited deadlines should never touch the clock at all, so
        # this passes even with `at` deliberately withheld.
        self.assertFalse(hex_clock.has_passed(None))
        self.assertIsNone(hex_clock.remaining(None))

    def test_remaining_is_the_gap_while_the_deadline_stands(self):
        self.assertEqual(
            hex_clock.remaining(self.at + timedelta(hours=4), at=self.at), timedelta(hours=4)
        )

    def test_remaining_never_goes_negative(self):
        # "Two hours ago" and "no deadline" are different facts, and both are nothing-left to a
        # caller that is rendering one. This is the clamp.
        self.assertEqual(hex_clock.remaining(self.at - timedelta(hours=2), at=self.at), timedelta())
        self.assertEqual(hex_clock.remaining(self.at, at=self.at), timedelta())

    def test_at_is_honoured_rather_than_the_wall_clock(self):
        # Injection is the whole reason `now()` is indirected: a test that cannot move the clock
        # cannot test a deadline, and patching `timezone.now` from outside would make this module's
        # behaviour depend on something it does not own. Both answers are read from `at` alone, so
        # this holds whatever day it runs -- an absolute date like 1999 would "pass" either way and
        # pin nothing.
        self.assertFalse(hex_clock.has_passed(self.at, at=self.at - timedelta(days=1)))
        self.assertTrue(hex_clock.has_passed(self.at, at=self.at + timedelta(days=1)))
        self.assertEqual(
            hex_clock.remaining(self.at, at=self.at - timedelta(hours=6)), timedelta(hours=6)
        )

    def test_a_caller_that_supplies_at_never_reads_the_wall_clock(self):
        # `now()` is the only impure line in the module, and it is the one thing a test cannot
        # control. Given `at`, it must not be reached at all -- otherwise every deadline test is
        # really a test of the day it ran.
        with mock.patch.object(hex_clock, "now", side_effect=AssertionError("wall clock read")):
            self.assertTrue(hex_clock.has_passed(self.at - timedelta(hours=1), at=self.at))
            self.assertEqual(hex_clock.remaining(self.at, at=self.at), timedelta())
            self.assertFalse(hex_clock.has_passed(self.at + timedelta(hours=1), at=self.at))

    def test_a_naive_instant_is_refused_by_name(self):
        # Without this the comparison raises TypeError: can't compare offset-naive and
        # offset-aware datetimes -- which names neither the field nor the reason. USE_TZ is True,
        # so a naive instant came from somewhere that is not the database, and that is worth saying.
        naive = datetime(2026, 12, 13, 12, 0)
        for call in (
            lambda: hex_clock.has_passed(naive, at=self.at),
            lambda: hex_clock.remaining(naive, at=self.at),
            lambda: hex_clock.has_passed(self.at, at=naive),
            lambda: hex_clock.deadline(naive, timedelta(hours=1)),
        ):
            with self.assertRaises(ValueError) as caught:
                call()
            self.assertIn("naive", str(caught.exception))

    def test_a_deadline_is_the_start_plus_its_duration(self):
        self.assertEqual(
            hex_clock.deadline(self.at, timedelta(hours=48)), self.at + timedelta(hours=48)
        )

    def test_a_deadline_is_immediately_readable_by_the_clock(self):
        # The round trip the window will make: a policy duration becomes a stored instant, and the
        # instant answers the same question. A deadline that has just been stamped has not passed.
        stamped = hex_clock.deadline(self.at, timedelta(hours=48))
        self.assertFalse(hex_clock.has_passed(stamped, at=self.at))
        self.assertTrue(hex_clock.has_passed(stamped, at=self.at + timedelta(hours=48)))

    def test_the_wall_clock_is_aware(self):
        # The invariant everything above leans on, asserted rather than assumed: `USE_TZ` is True,
        # so `now()` is aware and a stored instant compares against it directly.
        self.assertFalse(timezone.is_naive(hex_clock.now()))
