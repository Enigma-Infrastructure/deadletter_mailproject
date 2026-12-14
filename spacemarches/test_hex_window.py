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
from django.test import RequestFactory, TestCase

from spacemarches import hex_views
from spacemarches.models import HexParticipant, HexTile, HexTileSubmission
from spacemarches.services import hex_engine, hex_submission_service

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
