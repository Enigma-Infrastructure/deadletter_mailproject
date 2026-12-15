"""Phase 3: a ruling is a **type** of response plus a note (D64b).

The user's shape for this was Reddit-mod behaviour — *"duplicate is a type of response for a
approval/rejection response? Like how Reddit mod behaviour approve/deny (with reason)"* — and it needs
no new state, which is why it is a small slice: `HexTileSubmission` already had `resolved_by`,
`resolved_at` and `resolution_reason`, `_act_on_submission` already routed `reason` into
`resolve_submission`, and the card already drew `resolution.reason`. What was missing is the **code**
beside the note, the vocabulary it is drawn from, and a vocabulary that reaches the page from the server
rather than being copied into it.

Two pins here are about what the code is **not**:

* it is not a rating (`CONTENT_BANDS` rates how good a submission is; a code says what was wrong with it)
* it is not required — blank is a real answer, and it is the *only* honest answer for a board's own
  pre-approval, where no person decided anything at all (D41).
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import RequestFactory, TestCase

from spacemarches.hex_views import api_hex_submissions
from spacemarches.models import HexParticipant, HexSession, HexTile, HexTileSubmission
from spacemarches.services import hex_engine, hex_submission_service

User = get_user_model()

CHART_TITLE = "The ridge marker"


class RulingReasonFixture(TestCase):
    """One `goals_map` board, radius 3, one member who has marked and charted the centre."""

    def setUp(self):
        # The API throttle counts requests in the process cache, which outlives a test: a
        # full serial run spends the budget and this POST meets the 429 page instead of
        # JSON (see test_hex_submission.ThrottleBudgetTests).
        cache.clear()
        self.owner = User.objects.create_user(username="owner", password="pw", is_staff=True)
        self.player = User.objects.create_user(username="player", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Rulings"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertEqual(self.centre.state, "open", "the fixture's premise moved")
        hex_engine.claim_or_knockout_tile(self.session, self.participant, 0, 0)

    # -------- helpers --------

    def chart(self):
        return hex_submission_service.submit_chart(
            self.session,
            self.participant,
            self.centre,
            title=CHART_TITLE,
            claimed_difficulty=1,
        )

    def evidence(self):
        return hex_submission_service.submit_evidence(
            self.session,
            self.participant,
            self.centre,
            link="https://discord.com/channels/111/222/333",
        )

    def storyteller(self):
        request = RequestFactory().post("/")
        request.user = self.owner
        return request

    def rule(self, submission, *, accept, code="", reason=""):
        return hex_submission_service.resolve_submission(
            self.storyteller(), submission, accept=accept, reason=reason, code=code
        )

    def rail_json(self):
        """The rail as a reader gets it: read through the view rather than the queryset, because what
        is being pinned is what the *answer* carries."""
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = {}
        return json.loads(api_hex_submissions(request, self.session.code).content)


class RulingReasonTests(RulingReasonFixture):

    def test_a_refusal_carries_a_code_and_a_note(self):
        submission = self.chart()
        self.rule(
            submission,
            accept=False,
            code=HexTileSubmission.RESOLUTION_DUPLICATE,
            reason="the same shot is already on the marker",
        )
        submission.refresh_from_db()
        self.assertEqual(submission.state, HexTileSubmission.STATE_REJECTED)
        self.assertEqual(
            submission.resolution_code, HexTileSubmission.RESOLUTION_DUPLICATE
        )
        self.assertEqual(submission.resolution_reason, "the same shot is already on the marker")
        payload = next(
            item for item in self.rail_json()["items"] if item["id"] == submission.id
        )
        # The **label** comes from the server's own choices, so the page never spells a code out.
        self.assertEqual(
            payload["resolution"]["code_label"],
            dict(HexTileSubmission.RESOLUTION_CODE_CHOICES)[
                HexTileSubmission.RESOLUTION_DUPLICATE
            ],
        )

    def test_an_unknown_code_is_refused_and_no_rule_is_written(self):
        """A typo must not reach the database: a ruling stored under a code nothing recognises is a
        ruling nobody can count, and counting is what codes are for. Nothing half-happens either —
        the row is still open, because the ruling did not happen."""
        submission = self.chart()
        with self.assertRaises(hex_submission_service.HexEditRefused):
            self.rule(submission, accept=False, code="not-a-reason")
        submission.refresh_from_db()
        self.assertEqual(submission.state, HexTileSubmission.STATE_PROPOSED)
        self.assertIsNone(submission.resolved_at)
        self.assertEqual(submission.resolution_code, "")

    def test_a_ruling_may_carry_no_code_at_all(self):
        """Blank is a real answer, and the note still lands — a Storyteller who does not want to file
        a ruling under a category is not made to."""
        submission = self.chart()
        self.rule(submission, accept=False, reason="not this time")
        submission.refresh_from_db()
        self.assertEqual(submission.resolution_code, "")
        self.assertEqual(submission.resolution_reason, "not this time")

    def test_an_acceptance_carries_a_code_too(self):
        """The type is a property of the **response**, not of a refusal: *"duplicate is a type of
        response for a approval/rejection response"*. An approval that bundles a near-duplicate is a
        real mod action, and it is recorded the same way."""
        submission = self.chart()
        self.rule(
            submission,
            accept=True,
            code=HexTileSubmission.RESOLUTION_DUPLICATE,
            reason="same as the marker, kept anyway",
        )
        submission.refresh_from_db()
        self.assertEqual(submission.state, HexTileSubmission.STATE_ACCEPTED)
        self.assertEqual(submission.resolution_code, HexTileSubmission.RESOLUTION_DUPLICATE)

    def test_evidence_can_be_refused_with_a_code(self):
        """Evidence is accepted as it is written (D31), so a refusal is the only ruling it takes — and
        a code is as useful there as anywhere."""
        submission = self.evidence()
        self.rule(submission, accept=False, code=HexTileSubmission.RESOLUTION_WRONG_NODE)
        submission.refresh_from_db()
        self.assertEqual(submission.resolution_code, HexTileSubmission.RESOLUTION_WRONG_NODE)

    def test_a_boards_own_approval_carries_no_code(self):
        """**No person, no type of response.** A board whose rule pre-approves (D41) writes a chart
        with `resolved_by` NULL, and the code is blank for exactly the same reason — written out in the
        service so the two read as one statement rather than two defaults that happen to agree."""
        self.session.chart_approval = HexSession.CHART_APPROVAL_ALL
        self.session.save(update_fields=["chart_approval"])
        submission = self.chart()
        submission.refresh_from_db()
        self.assertEqual(submission.state, HexTileSubmission.STATE_ACCEPTED)
        self.assertIsNone(submission.resolved_by)
        self.assertEqual(submission.resolution_code, "")

    def test_the_rail_offers_the_vocabulary(self):
        codes = self.rail_json()["resolution_codes"]
        self.assertEqual(
            [(c["value"], c["label"]) for c in codes],
            list(HexTileSubmission.RESOLUTION_CODE_CHOICES),
        )


class ThePaneDoesNotOwnTheVocabularyTests(TestCase):
    """The rule, pinned as a rule (the same shape as D63's two-sided pins)."""

    TEMPLATE = (
        "C:/Users/ariwi/Projects/deadletter_mailproject/spacemarches/templates/spacemarches/"
        "simulspace_hex.html"
    )

    def template(self):
        with open(self.TEMPLATE, encoding="utf-8") as handle:
            return handle.read()

    def test_the_pane_reads_the_vocabulary_from_the_answer(self):
        source = self.template()
        self.assertIn("data.resolution_codes", source)
        self.assertIn("data-rail-code", source)
        self.assertIn("reason_code", source)

    def test_no_code_is_spelled_out_in_the_page(self):
        """Same rule as `can_resolve`: what a ruling may say is the server's decision. A vocabulary
        copied into the JS is a vocabulary that drifts, and the drift is invisible until someone
        rules with a code the page invented."""
        source = self.template()
        for value in ("not-evidence", "wrong-node", "insufficient"):
            self.assertNotIn(value, source, f"{value} is the server's word, not the page's")

    def test_the_card_shows_the_servers_label(self):
        self.assertIn("item.resolution.code_label", self.template())
