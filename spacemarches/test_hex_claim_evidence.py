"""The mark's own evidence, offered in the same act (D60, §37).

The user's answer made two changes to one path. A claim may now **carry** its evidence, so marking
and documenting are one round trip; and **a link is evidence on its own**, which reverses Q22's
*"the text is the evidence; the link is where it came from"* — archiving the words became an offer
the row records having taken or not (`captured_from`).

Three pins are the ones that would rot silently. Every refusal inside the claim act has to leave
**nothing** (the act is one act, so a rollback is the requirement, not a nicety). An empty evidence
block has to be the *same request* as no block at all, because "unsupported" is a state and a pane
must not be able to produce a refusal by rendering an empty input. And the floor Q22 left behind —
evidence has to be *something* — still refuses neither-a-link-nor-the-words.

The last class is a **probe**, not a feature: it records a defect in the default board mode that this
pass found and deliberately did not fix.
"""
from __future__ import annotations

import json
import unittest

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from spacemarches.models import HexParticipant, HexTile, HexTileClaim, HexTileSubmission
from spacemarches.services import hex_edit_service, hex_submission_service
from spacemarches.test_hex_bingo import make_session

User = get_user_model()

MESSAGE_LINK = "https://discord.com/channels/111/222/333"


def post_json(client, url, payload):
    response = client.post(url, data=json.dumps(payload), content_type="application/json")
    return response.status_code, response.json()


class ClaimEvidenceTests(TestCase):
    """One shared board, one player, and the claim endpoint that now takes evidence with it."""

    def setUp(self):
        # The API throttle counts requests in the process cache, which outlives a test: a
        # full serial run spends the budget and this POST meets the 429 page instead of
        # JSON (see test_hex_submission.ThrottleBudgetTests).
        cache.clear()
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.player = User.objects.create_user(username="player", password="pw")
        # `bingo_standard` is a *shared* board, which is the mode the evidence path works in: a
        # shared mark writes a `HexTileClaim`, and both evidence's own guard and `documented_nodes`
        # read that table. The other mode is the probe's subject, at the bottom.
        self.session = make_session(
            mode="bingo_standard", grid_radius=2, created_by=self.owner, title="Marks"
        )
        self.tile = HexTile.objects.get(session=self.session, q=0, r=0)
        self.player_client = self.client_for(self.player)

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def url(self, name, session=None):
        return reverse(f"spacemarches:{name}", kwargs={"code": (session or self.session).code})

    def claim(self, client=None, session=None, **evidence):
        payload = {"q": 0, "r": 0, "action": "claim"}
        payload.update(evidence)
        return post_json(
            client or self.player_client, self.url("api_hex_claim", session), payload
        )

    def document(self, **payload):
        body = {"action": "submit", "q": 0, "r": 0, "kind": "evidence"}
        body.update(payload)
        return post_json(self.player_client, self.url("api_hex_submissions"), body)

    def participant(self, session=None):
        return HexParticipant.objects.get(session=session or self.session, user=self.player)

    def evidence_rows(self, session=None):
        return HexTileSubmission.objects.filter(
            session=session or self.session, kind=HexTileSubmission.KIND_EVIDENCE
        )

    # -------- Q22 reversed: a link is evidence --------

    def test_a_claim_may_carry_a_link_and_nothing_else(self):
        """The reversal in one assertion set: no words, and the row is still accepted evidence."""
        status, payload = self.claim(link=MESSAGE_LINK)
        self.assertEqual(status, 200, payload)
        row = self.evidence_rows().get()
        self.assertEqual(row.captured_text, "")
        self.assertEqual(row.message_id, "333")
        # **The row says which it was.** `link` is a pointer with no archive — the thing a deleted
        # message takes with it — and telling it apart from an archive is the whole reason the three
        # values exist.
        self.assertEqual(row.captured_from, "link")
        self.assertEqual(row.state, HexTileSubmission.STATE_ACCEPTED)

    def test_archiving_the_words_records_them_and_says_so(self):
        """The offer, taken. Same act, same link — and the row now carries the archive."""
        status, payload = self.claim(link=MESSAGE_LINK, captured_text="we did the thing")
        self.assertEqual(status, 200, payload)
        row = self.evidence_rows().get()
        self.assertEqual(row.captured_text, "we did the thing")
        self.assertEqual(row.captured_from, "pasted")

    # -------- a claim with no evidence is a claim, and reads unsupported --------

    def test_an_empty_evidence_block_is_the_same_request_as_no_block(self):
        """Presence is decided by the link or the words, never by the key — so the pane cannot
        produce a refusal by rendering two empty inputs."""
        status, payload = self.claim(link="", captured_text="")
        self.assertEqual(status, 200, payload)
        self.assertTrue(
            HexTileClaim.objects.filter(tile=self.tile, participant=self.participant()).exists()
        )
        self.assertEqual(self.evidence_rows().count(), 0)
        self.assertEqual(
            hex_submission_service.documented_nodes(self.session, self.participant()), set()
        )

    def test_naming_the_mark_later_stops_it_reading_unsupported(self):
        """The user's answer: *"you can come back later to update your claim with evidence."*"""
        status, payload = self.claim()
        self.assertEqual(status, 200, payload)
        self.assertEqual(
            hex_submission_service.documented_nodes(self.session, self.participant()), set()
        )
        status, payload = self.document(link=MESSAGE_LINK)
        self.assertEqual(status, 200, payload)
        self.assertEqual(
            hex_submission_service.documented_nodes(self.session, self.participant()),
            {(self.tile.q, self.tile.r)},
        )

    # -------- the act is one act --------

    def test_a_refused_link_leaves_no_mark(self):
        """**The rollback is the requirement.** A mark whose evidence was thrown away would be the
        half-act the single round trip exists to prevent, so the refusal must undo both."""
        status, payload = self.claim(link="https://example.com/not-a-discord-link")
        self.assertEqual(status, 400, payload)
        self.assertIn("Discord", payload["error"])
        self.assertFalse(HexTileClaim.objects.filter(tile=self.tile).exists())
        self.assertEqual(self.evidence_rows().count(), 0)
        self.tile.refresh_from_db()
        self.assertEqual(self.tile.state, "open")

    def test_a_claim_that_still_lands_carries_its_evidence_with_it(self):
        """The control for the rollback: the same request without the bad link writes both rows."""
        status, payload = self.claim(link=MESSAGE_LINK)
        self.assertEqual(status, 200, payload)
        self.assertTrue(
            HexTileClaim.objects.filter(tile=self.tile, participant=self.participant()).exists()
        )
        self.assertEqual(self.evidence_rows().count(), 1)

    # -------- what survives of Q22 --------

    def test_evidence_with_neither_a_link_nor_the_words_is_refused(self):
        """The floor, which is the old refusal one step weaker: evidence has to be *something*."""
        self.claim()
        status, payload = self.document(link="", captured_text="")
        self.assertEqual(status, 400, payload)
        self.assertIn("nothing behind it", payload["error"])
        self.assertEqual(self.evidence_rows().count(), 0)

    def test_evidence_on_a_node_you_have_not_marked_is_still_refused(self):
        """The invariant D60 did not touch, and D61 is why it had to be re-read: a confirmation of
        nothing is a lie the rail would then repeat."""
        status, payload = self.document(link=MESSAGE_LINK)
        self.assertEqual(status, 400, payload)
        self.assertIn("Mark the field first", payload["error"])
        self.assertEqual(self.evidence_rows().count(), 0)


class KnockoutBoardEvidenceTests(TestCase):
    """**A probe, not a feature.** Found while building D60 and deliberately left alone.

    Evidence's own guard and `documented_nodes` both read `HexTileClaim`, and only the **shared**
    mode writes one: `_mark_shared_tile` creates the row, while `_contested_move` sets `owner` and
    `tile.state` and creates nothing. So on a non-shared board — which is `bingo_knockout`, the
    *default* mode — a player who controls a node has no way to document it, and the same refusal
    comes from the drawer's own "Document this mark" form, which the pane offers on `owner.is_me`.

    Written as `expectedFailure` so it pins the **wanted** behaviour rather than the defect: the day
    someone fixes it, this turns into an unexpected success and says so.
    """

    def setUp(self):
        # The API throttle counts requests in the process cache, which outlives a test: a
        # full serial run spends the budget and this POST meets the 429 page instead of
        # JSON (see test_hex_submission.ThrottleBudgetTests).
        cache.clear()
        self.owner = User.objects.create_user(username="k-owner", password="pw")
        self.player = User.objects.create_user(username="k-player", password="pw")
        self.session = make_session(
            mode="bingo_knockout", grid_radius=2, created_by=self.owner, title="Knockout"
        )
        self.tile = HexTile.objects.get(session=self.session, q=0, r=0)
        self.player_client = Client()
        self.player_client.force_login(self.player)

    @unittest.expectedFailure
    def test_controlling_a_node_lets_you_document_it(self):
        url = reverse(f"spacemarches:api_hex_claim", kwargs={"code": self.session.code})
        response = self.player_client.post(
            url, data=json.dumps({"q": 0, "r": 0, "action": "claim"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.json())
        self.tile.refresh_from_db()
        # The claim *worked* — by owning the tile, which is the whole of what this mode means.
        self.assertEqual(self.tile.state, "claimed")
        self.assertEqual(self.tile.owner.user_id, self.player.pk)
        participant = HexParticipant.objects.get(session=self.session, user=self.player)
        row = hex_submission_service.submit_evidence(
            self.session, participant, self.tile, link=MESSAGE_LINK
        )
        self.assertEqual(row.state, HexTileSubmission.STATE_ACCEPTED)
