"""The repeatable node reaches the player (D67), and the rules that keep that honest.

D66 made the flag settable and left it inert: `_tile_payload` carried it and nothing read it. This
file pins the half that closes that, and it pins two kinds of thing, which is the point.

The **behavioural** pins are the answers. `my_open_kinds` is the client's half of
`_refuse_rival_kind` — the one rule that still refuses on a repeatable node, because repeatability
repeats *the same act* and a chart and a suggestion are still one voice's one say (§49). It is derived
on the server for the reason `documented_nodes` beside it is: a client that approximated it would
offer a form whose only outcome is a refusal, which is D63's defect class, and §50.4 records why the
rail is the wrong source for it.

The **static** pins are shapes, and they are the weaker kind — nothing on this box executes the
pane's JavaScript, so the only automated check available is against the template's text. They are
written as rules where a rule exists (*every read of the flag is `tile.is_repeatable`*, *the flag is
read in exactly these functions*) rather than as expected expressions, because a test asserting a
particular expression would pass on one sitting in a dead branch.

The helpers are imported from `test_hex_pane_fog` rather than copied: it already had to solve "read
one function's body out of the template's script" for D63, and two copies of that would drift.
"""
from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase, TestCase

from spacemarches.hex_views import _board_payload
from spacemarches.models import HexTile, HexTileSubmission
from spacemarches.services import hex_submission_service
from spacemarches.test_hex_bingo import make_participant, make_session
from spacemarches.test_hex_pane_fog import (
    TEMPLATE,
    _function_spans,
    _script_regions,
    _without_comments,
    tile_at,
)

User = get_user_model()


class MyOpenKindsTests(TestCase):
    """The viewer's own standing rows — the fact the pane asks for instead of guessing."""

    def setUp(self):
        self.session = make_session(mode="goals_map", grid_radius=3)
        self.user = User.objects.create_user(username="repeat-player", password="pw")
        self.participant = make_participant(self.session, self.user, display_name="Repeat Player")
        self.tile = HexTile.objects.get(session=self.session, q=0, r=0)

    def _row(self, kind, state, participant=None):
        return HexTileSubmission.objects.create(
            session=self.session,
            tile=self.tile,
            participant=participant or self.participant,
            kind=kind,
            state=state,
        )

    def test_a_live_row_stands(self):
        self._row(HexTileSubmission.KIND_CHART, HexTileSubmission.STATE_PROPOSED)
        self.assertEqual(
            hex_submission_service.my_open_kinds(self.session, self.participant),
            {(0, 0): {"chart"}},
        )

    def test_an_accepted_row_still_stands_because_it_is_still_mine(self):
        """`_refuse_rival_kind` excludes only `rejected`, so an *accepted* row of the rival kind is
        the very case that would otherwise be offered a form the server refuses."""
        self._row(HexTileSubmission.KIND_SUGGESTION, HexTileSubmission.STATE_ACCEPTED)
        self.assertEqual(
            hex_submission_service.my_open_kinds(self.session, self.participant),
            {(0, 0): {"suggestion"}},
        )

    def test_a_rejected_row_does_not_stand(self):
        """The exclusion `_refuse_rival_kind` makes and this has to keep: a rejected row is not a live
        one, so a retry reads as free. A rule that forgot it would hide the retry the refusal
        deliberately allows — the same sentence D62's move had to preserve."""
        self._row(HexTileSubmission.KIND_CHART, HexTileSubmission.STATE_REJECTED)
        self.assertEqual(hex_submission_service.my_open_kinds(self.session, self.participant), {})

    def test_a_second_kind_on_the_same_node_is_named_beside_the_first(self):
        self._row(HexTileSubmission.KIND_CHART, HexTileSubmission.STATE_ACCEPTED)
        self._row(HexTileSubmission.KIND_EVIDENCE, HexTileSubmission.STATE_PROPOSED)
        self.assertEqual(
            hex_submission_service.my_open_kinds(self.session, self.participant),
            {(0, 0): {"chart", "evidence"}},
        )

    def test_another_participants_rows_are_not_mine(self):
        """The question is *what is mine*, not *what is here*: the rule it mirrors refuses one voice
        stacking two proposals, and somebody else's row is not this voice's."""
        other_user = User.objects.create_user(username="someone-else", password="pw")
        other = make_participant(self.session, other_user, display_name="Someone Else")
        self._row(HexTileSubmission.KIND_CHART, HexTileSubmission.STATE_PROPOSED, participant=other)
        self.assertEqual(hex_submission_service.my_open_kinds(self.session, self.participant), {})

    def test_the_audience_holds_nothing(self):
        """No participant is the honest empty answer rather than a special case: the seat cannot
        submit, so it holds nothing."""
        self._row(HexTileSubmission.KIND_CHART, HexTileSubmission.STATE_PROPOSED)
        self.assertEqual(hex_submission_service.my_open_kinds(self.session, None), {})


class ThePayloadCarriesItTests(TestCase):
    """The pane reads the payload and not the rail, because the rail is a fetch that may not land."""

    def setUp(self):
        self.session = make_session(mode="goals_map", grid_radius=3)
        self.user = User.objects.create_user(username="repeat-viewer", password="pw")
        self.participant = make_participant(self.session, self.user, display_name="Repeat Viewer")
        self.tile = HexTile.objects.get(session=self.session, q=0, r=0)

    def _payload(self):
        request = RequestFactory().get("/spacemarches/hex/")
        request.session = {}  # a factory request has no session; the payload reads it for access
        request.user = self.user
        return _board_payload(request, self.session)

    def test_the_fixture_premise_is_a_board_with_nothing_standing(self):
        # Asserted first and loudly, so a drift in what a fresh board looks like fails here saying so
        # rather than one assertion later saying something confusing (the lesson in §39.4).
        self.assertEqual(self._payload()["my_open_kinds"], [])

    def test_a_standing_row_reaches_the_payload_as_a_triple(self):
        HexTileSubmission.objects.create(
            session=self.session,
            tile=self.tile,
            participant=self.participant,
            kind=HexTileSubmission.KIND_CHART,
            state=HexTileSubmission.STATE_PROPOSED,
        )
        self.assertIn([0, 0, "chart"], self._payload()["my_open_kinds"])

    def test_a_fresh_nodes_flag_reads_false_and_that_is_what_the_gates_will_ask(self):
        """The premise the four gates are keyed on, read from the same payload they read."""
        self.assertFalse(tile_at(self._payload(), 0, 0)["is_repeatable"])


class TheGatesReadTheTilesOwnRuleTests(SimpleTestCase):
    """**The static half.** The pane's JavaScript is executed by nothing here, so these are shapes.

    What makes them worth having is that each is a *rule*: the first fails on the next gate-writer who
    forgets the flag, and the second fails on the next person who reads it off a row — a mistake that
    would answer *who has done this* when the rule is about *what may be done here*.
    """

    #: Every player-facing function whose answer depends on the flag.
    #:
    #: `markTakebackHtml` is here because the enumerating pin below caught it missing on the first run,
    #: which is the argument for writing the rule as a set rather than as a list of gates: the
    #: take-back is offered *only* where the node repeats, so it decides something about the second
    #: attempt too, and no reading of the four gates would have said so.
    GATES = (
        "claimVerb",
        "claimButtonHtml",
        "canChartHere",
        "canSuggestHere",
        "documentFormHtml",
        "markTakebackHtml",
    )

    #: The Storyteller's two ends of the same field (D66): the editor that sets it and the writer that
    #: saves it. They are expected readers and they are not player-facing.
    STORYTELLER = ("tileEditorHtml", "saveTile")

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")
        self.spans = _function_spans(_script_regions(self.source))

    def test_the_fixture_moved_if_the_pane_has_no_script(self):
        self.assertTrue(self.spans, "no top-level functions were found in the template's script")

    def test_every_gate_that_can_hide_a_second_attempt_reads_the_flag(self):
        for name in self.GATES:
            self.assertIn(name, self.spans, "%s is gone — the fixture moved" % name)
            self.assertIn(
                "is_repeatable",
                _without_comments(self.spans[name]),
                "%s decides whether a second attempt is offered and does not ask the flag, so a "
                "Storyteller can set a rule that never reaches a player (D66 left it inert)" % name,
            )

    def test_the_flag_is_read_in_the_gates_and_nowhere_a_player_is_told(self):
        """Two rules in one assertion: where the flag is read, and where it is **not**.

        The user's answer to the disclosure question was *"the offer is the telling"*, so the second
        half of this is the decision itself — a chip or a badge naming the flag is the thing that is
        deliberately absent, and adding one has to fail here rather than pass quietly. Extend the
        expected set only when the new reader is one of the two kinds above.
        """
        readers = sorted(
            name for name, body in self.spans.items() if "is_repeatable" in _without_comments(body)
        )
        self.assertEqual(readers, sorted(set(self.GATES) | set(self.STORYTELLER)))

    def test_every_read_of_the_flag_is_off_the_tile(self):
        """**The one-receiver rule, on the client.** D63's `.locked` and D65's `.standing()` take the
        same shape on the server: the fact is read from the object that *is* the rule. A read off a
        claim or a submission row would be a read of history wearing the rule's clothes.
        """
        script = _without_comments(_script_regions(self.source))
        reads = list(re.finditer(r"([\w.$]+)\.is_repeatable", script))
        self.assertTrue(reads, "no read of the flag was found — the fixture moved")
        offenders = sorted({match.group(1) for match in reads if match.group(1) != "tile"})
        self.assertEqual(
            offenders,
            [],
            "the flag was read off something other than the tile; it is a rule of the node and not "
            "a fact about who has done what",
        )

    def test_the_button_says_mark_again_and_the_one_shot_label_survives(self):
        body = _without_comments(self.spans["claimButtonHtml"])
        self.assertIn('"Mark again"', body, "a repeatable node's button no longer says what it does")
        self.assertIn(
            '"Mark complete"',
            body,
            "the one-shot label was replaced rather than joined: a plain node must read exactly as "
            "it did before this pass",
        )

    def test_the_take_back_is_its_own_control_and_reaches_the_drawer(self):
        """The user's shape was *one button*, so the take-back is a note with a link in it rather than
        a second button beside the first — and it has to actually be drawn, or the shape is a fiction.
        """
        self.assertIn("markTakebackHtml", self.spans, "the take-back is gone — the fixture moved")
        body = _without_comments(self.spans["markTakebackHtml"])
        self.assertIn(
            'data-action="unclaim"',
            body,
            "the take-back must send the verb the dispatcher handles (`unclaim`), not a near miss",
        )
        self.assertIn("tile.is_repeatable", body, "the take-back must appear only where the node repeats")
        self.assertRegex(
            _without_comments(self.source),
            r"claimButtonHtml\(tile\)\s*\+\s*markTakebackHtml\(tile\)",
            "the take-back is built but never drawn beside the button it belongs to",
        )

    def test_the_evidence_gates_stale_reason_is_gone(self):
        """The gate justified itself with a constraint D62 removed (§49.4). Its *outcome* was merely
        conservative; its *stated reason* was false, and a stale reason is read as a justification.
        """
        self.assertNotIn(
            "the one-live-row constraint refuses a second evidence row",
            self.source,
            "the evidence gate is citing a constraint that no longer exists — D62 moved that rule "
            "into `_live_submission`, which answers `None` for a repeatable node",
        )
