"""The window: the frontier's grace period (D59, §31).

§31 settled what a window **is** — the interval a player who moves forward gives to those behind
them so their advance does not wait on stragglers, not a lock-in, with no submission's fate changed
by expiry — and D59 is what it *is made of*: one stored instant on the submission, stamped by the
act that opens it, read through `hex_clock`.

Three pins here are the ones that would otherwise rot silently. The window starts at the **chart**,
not the mark (Q48 and Q49 disagreed about this until §35 caught it). It opens only on a **front-line**
node, and the frontier moves on, so the reader cannot re-derive that later. And expiry changes the
**fate of nothing**, which is the requirement §31 was most insistent about and the easiest one to
break by "helpfully" resolving a submission when its timer runs out.
"""
from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase, TestCase

from spacemarches import hex_views
from spacemarches.models import HexParticipant, HexTile, HexTileSubmission
from spacemarches.services import hex_engine, hex_submission_service

from spacemarches.test_hex_pane_fog import (
    TEMPLATE,
    _function_spans,
    _script_regions,
    _without_comments,
)

User = get_user_model()


def make_participant(session, name="A-Wiz"):
    return HexParticipant.objects.create(session=session, display_name=name, user=None)


def tile_at(session, q, r):
    return HexTile.objects.get(session=session, q=q, r=r)


def chart(session, participant, tile, **kw):
    kw.setdefault("title", "A node")
    kw.setdefault("claimed_difficulty", 1)
    return hex_submission_service.submit_chart(session, participant, tile, **kw)


def steward_request():
    """A request holding Storyteller authority by the one route needing no board ownership: staff
    (D42). Ruling is the only thing reached here, so this is the whole fixture it needs."""
    request = RequestFactory().get("/")
    request.user = User.objects.create_user(username="steward", password="pw", is_staff=True)
    return request


class WindowStampingTests(TestCase):
    """When a window is opened, and what it is made of."""

    def test_a_chart_of_a_front_line_node_opens_the_window(self):
        # `goals_map` radius 3 opens only the centre, so the centre is the whole front line. The
        # deadline is exactly `created_at + window_hours`, because the start is taken from the row.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=48)
        participant = make_participant(session)
        submission = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNotNone(submission.window_ends_at)
        self.assertEqual(submission.window_ends_at - submission.created_at, timedelta(hours=48))

    def test_a_board_with_no_window_stamps_nothing(self):
        # 0 means no window, which is how every board built before D59 behaved: the feature is
        # opt-in per board, like the fog it belongs to.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=0)
        participant = make_participant(session)
        submission = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNone(submission.window_ends_at)

    def test_a_chart_with_no_front_line_opens_no_window(self):
        # `bingo_standard` has no fog, so by D58 it has no frontier and there is no front line to
        # hold. This is the two features meeting: the window is a fog property too.
        session = hex_engine.create_hex_session(
            mode="bingo_standard", grid_radius=3, window_hours=48
        )
        participant = make_participant(session)
        submission = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNone(submission.window_ends_at)

    def test_a_chart_behind_the_front_line_opens_no_window(self):
        # The frontier MOVES: marking the centre opens the ring around it, so the centre stops being
        # front line and a chart of it afterwards opens nothing. This is why the stamp is a fact and
        # not a derivation -- re-reading the frontier later would answer about a different board.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=48)
        participant = make_participant(session)
        hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        submission = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNone(submission.window_ends_at)

    def test_marking_a_front_line_node_opens_no_window(self):
        # Q48 and Q49 disagreed: the field lives on the submission, and the act that opens it is the
        # chart. A mark writes a `HexTileClaim` and no submission at all, so it cannot open one --
        # pinned because "the arrival is the chart" is the whole of §35.2(a) and it is easy to
        # re-introduce the other reading by reaching for `_mark_shared_tile` when a window is wanted.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=48)
        participant = make_participant(session)
        result = hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        self.assertTrue(result["ok"])
        self.assertFalse(HexTileSubmission.objects.filter(session=session).exists())
        self.assertEqual(hex_submission_service.open_windows(session), [])

    def test_the_board_window_is_fixed_at_creation(self):
        # D27's shape, applied to the window: a board people are playing against never re-shapes.
        # Changing the policy afterwards restamps nothing, because the deadline is stored.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=48)
        participant = make_participant(session)
        submission = chart(session, participant, tile_at(session, 0, 0))
        stamped = submission.window_ends_at
        session.window_hours = 1
        session.save(update_fields=["window_hours"])
        submission.refresh_from_db()
        self.assertEqual(submission.window_ends_at, stamped)
        self.assertEqual(submission.window_ends_at - submission.created_at, timedelta(hours=48))

    def test_the_window_is_stored_as_an_instant_and_not_a_duration(self):
        # D43: nothing in production can sweep, so a column holding "4 hours left" would be
        # unrecoverable and a column holding an instant is not. Pinned as a property of the model
        # rather than of the writer, because a second window field is how this would come back.
        field = HexTileSubmission._meta.get_field("window_ends_at")
        self.assertEqual(field.get_internal_type(), "DateTimeField")
        self.assertTrue(field.null)
        window_fields = {
            f.name for f in HexTileSubmission._meta.get_fields() if "window" in f.name
        }
        self.assertEqual(window_fields, {"window_ends_at"})


class WindowReadingTests(TestCase):
    """What the clock says, and what expiry does to nothing."""

    def setUp(self):
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, window_hours=48
        )
        self.participant = make_participant(self.session)
        self.submission = chart(self.session, self.participant, tile_at(self.session, 0, 0))
        self.ends = self.submission.window_ends_at

    def test_the_window_closes_at_its_instant(self):
        # Inclusive at the boundary, inherited from the clock rather than restated here: a deadline
        # whose own instant is still "open" is a deadline that never quite arrives.
        self.assertTrue(
            hex_submission_service.window_is_open(self.submission, at=self.ends - timedelta(seconds=1))
        )
        self.assertFalse(hex_submission_service.window_is_open(self.submission, at=self.ends))
        self.assertFalse(
            hex_submission_service.window_is_open(self.submission, at=self.ends + timedelta(seconds=1))
        )

    def test_a_submission_that_opened_no_window_is_not_waiting(self):
        # Null is "no window", never "expired". The two are the same answer to `window_is_open` and
        # different facts, and the clock is the only thing keeping them apart.
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=0)
        participant = make_participant(session)
        plain = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNone(plain.window_ends_at)
        self.assertFalse(hex_submission_service.window_is_open(plain, at=self.ends))

    def test_open_windows_lists_only_the_standing_ones(self):
        self.assertEqual(hex_submission_service.open_windows(self.session), [self.submission])
        self.assertEqual(
            hex_submission_service.open_windows(self.session, at=self.ends - timedelta(hours=1)),
            [self.submission],
        )
        self.assertEqual(hex_submission_service.open_windows(self.session, at=self.ends), [])

    def test_open_windows_ignores_submissions_that_never_opened_one(self):
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3, window_hours=0)
        participant = make_participant(session)
        chart(session, participant, tile_at(session, 0, 0))
        self.assertEqual(hex_submission_service.open_windows(session), [])

    def test_expiry_changes_no_submissions_fate(self):
        # §31's hardest requirement, and the one a well-meaning sweep would break: expiry frees the
        # player who opened the window and changes nothing else. No submission is resolved, no state
        # moves, and nothing is written at all -- because a reader derives the answer instead.
        before = HexTileSubmission.objects.get(pk=self.submission.pk)
        after_expiry = self.ends + timedelta(days=1)
        self.assertFalse(hex_submission_service.window_is_open(self.submission, at=after_expiry))
        after = HexTileSubmission.objects.get(pk=self.submission.pk)
        self.assertEqual(after.state, before.state)
        self.assertEqual(after.state, HexTileSubmission.STATE_PROPOSED)
        self.assertEqual(after.resolved_at, before.resolved_at)

    def test_a_ruled_on_chart_is_not_holding_the_edge(self):
        # Found by the 2026-12-13 bug pass with the suite already green. `open_windows` counted a
        # REJECTED chart as a player mid-wait -- and worse, a rejection is exactly what allows a
        # retry, so the same tile then answered TWICE: once for the refused row, once for the live
        # one. Two answers to "who is holding the edge" on one cell is the shape of the bug, and it
        # is invisible from the readers' side because both rows were individually correct.
        hex_submission_service.resolve_submission(
            steward_request(), self.submission, accept=False, reason="Not this node."
        )
        self.assertEqual(hex_submission_service.open_windows(self.session), [])
        retry = chart(self.session, self.participant, tile_at(self.session, 0, 0))
        self.assertEqual(hex_submission_service.open_windows(self.session), [retry])

    def test_an_accepted_chart_is_not_holding_the_edge_either(self):
        # The same reasoning in the other direction, and the half that is easy to forget: an
        # accepted chart is a move that *happened*, so the wait is over because the player moved.
        # Only a live chart is a player standing still for anybody.
        hex_submission_service.resolve_submission(
            steward_request(), self.submission, accept=True, reason=""
        )
        self.assertEqual(hex_submission_service.open_windows(self.session), [])
        self.assertEqual(self.submission.state, HexTileSubmission.STATE_ACCEPTED)


class BuilderWindowTests(TestCase):
    """The window is a board policy, so the builder has to be able to set it (D59).

    Tested against `_parse_builder` rather than through a POST: the function's whole contract is
    "read this form", and going through HTTP would add a permission, a redirect and a template to a
    question about one integer.
    """

    def builder(self, **overrides):
        data = {
            "mode": "goals_map",
            "ring_profile": "outward",
            "grid_radius": "3",
            "starting_integrity": "3",
        }
        data.update(overrides)
        return hex_views._parse_builder(RequestFactory().post("/", data))

    def test_the_builder_reads_the_window(self):
        config, _placed, error = self.builder(window_hours="48")
        self.assertIsNone(error)
        self.assertEqual(config["window_hours"], 48)

    def test_the_builder_defaults_to_no_window(self):
        # Every board built before D59 had none, so a form that says nothing about the window must
        # produce a board that behaves exactly as those did.
        config, _placed, error = self.builder()
        self.assertIsNone(error)
        self.assertEqual(config["window_hours"], 0)

    def test_the_builder_bounds_the_window(self):
        for posted, expected in (("-5", 0), ("99999", 24 * 30), ("", 0), ("soon", 0)):
            with self.subTest(posted=posted):
                config, _placed, error = self.builder(window_hours=posted)
                self.assertIsNone(error)
                self.assertEqual(config["window_hours"], expected)

    def test_the_builder_passes_the_window_to_the_board(self):
        # The last link in the chain, and the one a rename would silently break: the key the parser
        # produces is the keyword `create_hex_session` accepts.
        config, _placed, _error = self.builder(window_hours="24")
        session = hex_engine.create_hex_session(created_by=None, **config)
        self.assertEqual(session.window_hours, 24)


class WindowNoticeTests(TestCase):
    """The instant reaches the pane, and the pane says nothing it cannot support (D68, §36.4).

    D59 stored the window and nothing read it — `open_window_submissions` still has no callers
    outside its own tests. This is the first reader, so the pins are about the two ways an advisory
    reader goes wrong: it renders a countdown to a deadline that was never set, or it renders a
    deadline as though something hangs on it.
    """

    def setUp(self):
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, window_hours=48
        )
        self.participant = make_participant(self.session)
        self.submission = chart(self.session, self.participant, tile_at(self.session, 0, 0))

    def _payload(self, submission=None):
        request = RequestFactory().get("/")
        request.user = None
        request.session = {}  # a factory request has no session; the payload reads it
        return hex_views._submission_payload(submission or self.submission, request, {})

    def test_the_instant_reaches_the_payload(self):
        self.assertEqual(
            self._payload()["window_ends_at"], self.submission.window_ends_at.isoformat()
        )

    def test_a_submission_that_opened_no_window_sends_null_and_not_a_time(self):
        """**One null, two questions** (§36.2). Here the null is *this chart opened no window* —
        never *expired* — and a pane that read it as a deadline would render a countdown to nothing.
        """
        session = hex_engine.create_hex_session(mode="goals_map", grid_radius=3)
        participant = make_participant(session, name="No Window")
        submission = chart(session, participant, tile_at(session, 0, 0))
        self.assertIsNone(submission.window_ends_at, "a board with no window must stamp nothing")
        self.assertIsNone(self._payload(submission)["window_ends_at"])

    def test_the_expiry_answer_is_not_carried_beside_the_instant(self):
        """§31.2 again, now as a shape: there is deliberately **no** derived `is_open` in the payload.

        A boolean is how a reader is invited to think expiry decides something. The pane computes a
        remaining *time* for display and decides nothing on it, which is the whole of advisory.
        """
        self.assertNotIn("window_is_open", self._payload())


class ThePaneDrawsTheWindowAndDecidesNothingOnItTests(SimpleTestCase):
    """**The static half.** Nothing here executes the pane's JavaScript, so these are shapes — and
    the last one is a rule, which is the only kind that fails on the next person who reaches for it.
    """

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")
        self.spans = _function_spans(_script_regions(self.source))

    def test_the_countdown_is_computed_from_the_instant_and_the_clock(self):
        self.assertIn("formatRemaining", self.spans, "the countdown is gone — the fixture moved")
        body = _without_comments(self.spans["formatRemaining"])
        self.assertIn("Date.now()", body, "a countdown that never reads the clock is not a countdown")

    def test_the_rail_card_draws_the_notice(self):
        self.assertIn(
            "windowNoticeHtml",
            _without_comments(self.spans["railCardHtml"]),
            "the notice is built but the card never draws it, so a player still cannot see the window",
        )

    def test_the_disclaimer_ships_with_the_countdown(self):
        """The user's answer was the advisory **with** the line that nothing happens at expiry. A
        countdown that reads as a lockout is worse than no countdown, so the two are one change —
        and this pin is what makes that true rather than intended.
        """
        self.assertRegex(
            self.source,
            r"hex-window[\s\S]{0,700}?[Nn]othing happens at expiry",
            "the countdown can now ship without the sentence that says it does not bind",
        )

    def test_no_decision_anywhere_consults_the_window(self):
        """**Advisory only, as a rule.** The window is drawn by exactly one function and read by no
        gate — the same one-receiver shape the repeatable flag takes (D67). A gate that consulted it
        would turn §31's grace period into the lock-in it explicitly is not.
        """
        readers = sorted(
            name
            for name, body in self.spans.items()
            if "window_ends_at" in _without_comments(body)
        )
        self.assertEqual(
            readers,
            ["windowNoticeHtml"],
            "the window is read outside the one function that draws it; §31.2 says expiry decides "
            "nothing, so nothing but the notice may look at it",
        )
