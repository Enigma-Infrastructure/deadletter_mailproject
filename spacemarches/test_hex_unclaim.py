"""Taking a mark back **dates** it instead of deleting it (D65).

The user's ruling: *"narrow to latest claim - and to expand. I think we might need to make sure this
command does not 'delete' only 'update'. I think this kind of interaction (approval -> deny) should
reverse it. But keep the record in the history (important to rep tracking later)"*, and for the row shape:
*"as I understand, this allows us to modify the flag later for rez/ludonarrative tools? Things like 'user
lost a tile due to virus and had to recapture it.'"*

So `HexTileClaim.retracted_at` dates a mark taken back, `unclaim_tile` retracts the **latest standing**
row, and claiming again **revives** it on a one-shot node while a **repeatable** node gets a new row —
because there each attempt is its own record, which is the history the ruling was about.

**The cost of never deleting is a question every reader has to ask**, and `HexTileClaimQuerySet.standing()`
is the single place it is answered. Two of my brief's claims (§47) were wrong about which readers matter,
and the pins below record both:

* `check_bingos` **does** read claims, and would have scored a line off a mark the player took back. It is
  now pinned as a *rule* rather than a behaviour, for a reason worth stating: **a bingo, once earned, is
  never un-earned** (the board's law), so the retraction can only ever be tested against the *input* to a
  future bingo, not against one already written. The static pin says so where a behavioural one cannot.
* **Knockout REZ cannot be farmed this way at all**, which §47 got wrong: `unclaim_tile` refuses on a
  contested board, and `HexTileClaim` is written only by the shared path. Answer 2 needed no scoring
  change, and the pin that proves it is the refusal.
"""
from __future__ import annotations

import pathlib
import re
import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import RequestFactory, TestCase

from spacemarches.hex_views import _board_payload, api_hex_submissions
from spacemarches.models import (
    HexBingo,
    HexParticipant,
    HexSession,
    HexTile,
    HexTileClaim,
)
from spacemarches.services import hex_engine, hex_submission_service

User = get_user_model()

CHANNEL = "https://discord.com/channels/111/222/333"
# A full axial line on a radius-3 board: q held, r across the whole row.
LINE = [(0, r) for r in range(-3, 4)]


class UnclaimFixture(TestCase):
    """One `goals_map` board, radius 3, one member."""

    def setUp(self):
        # The API throttle counts requests in the process cache, which outlives a test: a
        # full serial run spends the budget and this POST meets the 429 page instead of
        # JSON (see test_hex_submission.ThrottleBudgetTests).
        cache.clear()
        self.owner = User.objects.create_user(username="owner", password="pw", is_staff=True)
        self.player = User.objects.create_user(username="player", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Unclaim"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertEqual(self.centre.state, "open", "the fixture's premise moved")

    # -------- helpers --------

    def repeatable(self, tile=None):
        tile = tile or self.centre
        tile.is_repeatable = True
        tile.save(update_fields=["is_repeatable"])
        return tile

    def mark(self, q=0, r=0):
        return hex_engine.claim_or_knockout_tile(self.session, self.participant, q, r)

    def unclaim(self, q=0, r=0):
        return hex_engine.unclaim_tile(self.session, self.participant, q, r)

    def claims(self, tile=None):
        return HexTileClaim.objects.filter(tile=tile or self.centre, participant=self.participant)

    def rail_json(self):
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = {}
        return json.loads(api_hex_submissions(request, self.session.code).content)


class RetractionTests(UnclaimFixture):
    def test_unclaim_dates_the_latest_standing_mark_and_deletes_nothing(self):
        """The narrowing, and the whole point of the slice: one attempt comes back, the earlier one
        stays standing, and both rows are still there afterwards."""
        self.repeatable()
        first = self.mark()
        self.assertTrue(first["ok"], first)
        second = self.mark()
        self.assertTrue(second["ok"], second)
        self.assertEqual(self.claims().count(), 2)

        result = self.unclaim()
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.claims().count(), 2, "the history must survive the retraction")
        standing = list(self.claims().standing().order_by("id"))
        self.assertEqual(len(standing), 1)
        self.assertEqual(standing[0].claimed_at, self.claims().order_by("id").first().claimed_at)

    def test_a_retraction_records_when_it_happened(self):
        """`retracted_at`, not a flag: rep and the narrative tools the ruling was for need to know
        *when* a mark was lost — *"user lost a tile due to virus and had to recapture it"*."""
        claim = self.claims().first() or None
        self.mark()
        claim = self.claims().get()
        self.assertIsNone(claim.retracted_at)
        self.unclaim()
        claim.refresh_from_db()
        self.assertIsNotNone(claim.retracted_at)
        self.assertIsNotNone(claim.claimed_at)

    def test_unclaim_refuses_when_nothing_stands(self):
        """A verb that silently does nothing is worse than one that says no."""
        self.mark()
        self.unclaim()
        again = self.unclaim()
        self.assertFalse(again["ok"])
        self.assertIn("not marked", again["error"])

    def test_a_one_shot_mark_is_revived_rather_than_duplicated(self):
        """One mark, taken back and put again, is the same attempt continued — so the row keeps its
        original `claimed_at` and the node does not come to read as two attempts."""
        self.mark()
        self.unclaim()
        original = self.claims().get()
        claimed_at = original.claimed_at
        result = self.mark()
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.claims().count(), 1)
        again = self.claims().get()
        self.assertEqual(again.pk, original.pk)
        self.assertIsNone(again.retracted_at)
        self.assertEqual(again.claimed_at, claimed_at)

    def test_a_repeatable_node_writes_a_new_row_when_you_claim_again(self):
        """Each attempt its own record — the row shape the ruling chose so a later flag can read how
        many times a node had to be taken."""
        self.repeatable()
        self.mark()
        self.unclaim()
        self.mark()
        self.assertEqual(self.claims().count(), 2)
        self.assertEqual(self.claims().standing().count(), 1)

    def test_a_retracted_mark_stops_holding_its_ground(self):
        """The cell reads members, and a member whose mark was taken back is not standing there."""
        self.mark()
        board = _board_payload(
            self.storyteller_request(), HexSession.objects.get(pk=self.session.pk)
        )
        centre = next(t for t in board["tiles"] if (t["q"], t["r"]) == (0, 0))
        self.assertEqual(centre["claims"]["count"], 1)
        self.unclaim()
        board = _board_payload(
            self.storyteller_request(), HexSession.objects.get(pk=self.session.pk)
        )
        centre = next(t for t in board["tiles"] if (t["q"], t["r"]) == (0, 0))
        self.assertEqual(centre["claims"]["count"], 0)

    def storyteller_request(self):
        request = RequestFactory().get("/")
        request.user = self.owner
        request.session = {}
        return request

    def test_an_earned_bingo_is_not_taken_away_by_a_retraction(self):
        """The board's law, and the reason the `check_bingos` pin below is a rule rather than a
        behaviour: once a pattern is earned it stays earned. A retraction is a fact about a mark, not a
        rewrite of what the participant has done — the same reading `unclaim_tile`'s own docstring gives
        for REZ."""
        # The fog would refuse most of this row (only the centre starts open), and this pin is about the
        # bingo reader rather than about the fog — so the whole board is opened first, which is what the
        # marking walk would have done anyway.
        HexTile.objects.filter(session=self.session).update(state="open")
        for q, r in LINE:
            result = self.mark(q, r)
            self.assertTrue(result["ok"], (q, r, result))
        self.assertTrue(
            HexBingo.objects.filter(
                participant=self.participant, kind=HexBingo.KIND_LINE
            ).exists(),
            "the line should have been earned by marking the whole row",
        )
        self.unclaim(0, 0)
        self.assertTrue(
            HexBingo.objects.filter(
                participant=self.participant, kind=HexBingo.KIND_LINE
            ).exists(),
            "a retraction must not revoke a pattern already earned",
        )

    def test_a_contested_board_refuses_to_take_a_mark_back(self):
        """**This is why answer 2 needed no scoring change, and §47 was wrong about it.** Knockout pays
        per claim, so retract-and-re-claim *would* have been a REZ farm there — except that retraction
        does not exist on a contested board at all, and `HexTileClaim` is written only by the shared
        path. The pin is the refusal, because it is the whole reason the hazard cannot arise."""
        knockout = hex_engine.create_hex_session(
            mode="bingo_knockout", grid_radius=3, created_by=self.owner, title="Knockout"
        )
        player = HexParticipant.objects.create(
            session=knockout, display_name="A-Wiz", user=self.player
        )
        result = hex_engine.unclaim_tile(knockout, player, 0, 0)
        self.assertFalse(result["ok"])
        self.assertIn("shared board", result["error"])


class EvidenceOnARetractedMarkTests(UnclaimFixture):
    def test_evidence_may_still_be_added_when_the_mark_is_gone(self):
        """The user's answer to the first open question: *yes, but flagged for the Storyteller*. So the
        door opens — D31's refusal is about documenting **your own** mark, and this is still the row for
        a mark this participant made, however it ended."""
        self.mark()
        self.unclaim()
        submission = hex_submission_service.submit_evidence(
            self.session, self.participant, self.centre, link=CHANNEL
        )
        self.assertEqual(submission.participant_id, self.participant.id)

    def test_the_rail_flags_a_row_whose_mark_was_taken_back(self):
        """And the flag is the point of the answer: a reviewer must not read evidence for a mark that
        quietly is not there."""
        self.mark()
        self.unclaim()
        submission = hex_submission_service.submit_evidence(
            self.session, self.participant, self.centre, link=CHANNEL
        )
        item = next(i for i in self.rail_json()["items"] if i["id"] == submission.id)
        self.assertTrue(item["mark_retracted"])

    def test_the_flag_is_false_while_the_mark_stands(self):
        self.mark()
        submission = hex_submission_service.submit_evidence(
            self.session, self.participant, self.centre, link=CHANNEL
        )
        item = next(i for i in self.rail_json()["items"] if i["id"] == submission.id)
        self.assertFalse(item["mark_retracted"])


class EveryReaderAsksTheSameQuestionTests(TestCase):
    """The rule, pinned as a rule — the shape D63 used for `.locked`, for the same reason: a filter that
    has to be remembered at eleven sites is a filter that will be forgotten at the twelfth."""

    ROOT = pathlib.Path("C:/Users/ariwi/Projects/deadletter_mailproject/spacemarches")

    def module_sources(self):
        for path in list(self.ROOT.glob("*.py")) + list((self.ROOT / "services").glob("*.py")):
            if path.name.startswith("test_") or "migrations" in path.parts:
                continue
            yield path, path.read_text(encoding="utf-8")

    # The readers that ask the **other** question on purpose. They are named by a marker comment in the
    # source rather than listed here by line number, because the rule the ruling implies is that wanting
    # history has to be *said out loud* — and a marker is a thing the next reader of that line sees.
    HISTORY_MARKER = "D65 history reader"
    EXPECTED_HISTORY_READERS = 2

    def test_every_claim_read_filters_to_standing_unless_it_says_otherwise(self):
        offenders = []
        history = 0
        for path, source in self.module_sources():
            for match in re.finditer(r"HexTileClaim\.objects\n?\s*\.filter\(", source):
                window = source[max(0, match.start() - 600) : match.start() + 400]
                if self.HISTORY_MARKER in window:
                    history += 1
                elif ".standing()" not in window:
                    offenders.append(f"{path.name}:{source[: match.start()].count(chr(10)) + 1}")
        self.assertEqual(
            offenders, [], f"a claim read that does not filter retracted rows: {offenders}"
        )
        # Exactly two, so a third cannot appear without someone deciding it should. Both are answer 1's:
        # evidence may be filed for a retracted mark, and a documented node stays documented.
        self.assertEqual(history, self.EXPECTED_HISTORY_READERS)

    def test_the_bingo_reader_is_one_of_them(self):
        """Named on its own because it is the one the brief called out: a retracted mark must not
        complete an axial line."""
        source = (self.ROOT / "services" / "hex_engine.py").read_text(encoding="utf-8")
        body = source[source.index("def check_bingos") : source.index("def check_bingos") + 900]
        self.assertIn("standing()", body)

    def test_the_shared_pay_path_already_refuses_to_pay_twice(self):
        """Answer 2 needed no change, and this is the other half of why: the shared path has passed
        `first_only=True` since it was written, whose own comment says retracting and re-marking must not
        farm REZ."""
        source = (self.ROOT / "services" / "hex_engine.py").read_text(encoding="utf-8")
        shared = source[
            source.index("def _mark_shared_tile") : source.index("def _mark_shared_tile") + 3000
        ]
        self.assertIn("first_only=True", shared)
