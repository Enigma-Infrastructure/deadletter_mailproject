"""Repeatable nodes: the same node, attempted more than once (D62).

The ruling was threefold — duplication is **three phases** (match the identity, *report* a percentage,
then let a Storyteller rule), **repeatability is a flag on the node**, and **disclosure is unchanged**.
This file covers the flag and the disclosure law. It deliberately does **not** cover the three phases:
that is what makes a repeat *meaningful*, and until it exists a repeatable node simply takes a second
attempt. Opening the door and judging what comes through it are separate slices, and separating them
is what keeps this one reviewable.

**The rule this replaces was the database's.** `hex_one_live_submission_per_kind` — a partial unique
index on `(tile, participant, kind)` excluding rejected rows — is gone, because an index condition can
only see its own row and the flag lives on `HexTile`. `HexTileSubmission.Meta` records what that costs.
Two of the three costs are pinned here: the **case the index used to refuse** (a second live row on a
one-shot node) and the **case it used to allow** (a retry after a rejection), which is the part a move
like this loses first and notices last.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import HexParticipant, HexTile, HexTileSubmission
from spacemarches.services import hex_edit_service, hex_engine, hex_submission_service

User = get_user_model()

FIRST_LINK = "https://discord.com/channels/111/222/333"
SECOND_LINK = "https://discord.com/channels/111/222/444"


class RepeatableNodeTests(TestCase):
    """One `goals_map` board, radius 3: the centre open, its ring fogged, one participant."""

    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.player = User.objects.create_user(username="player", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Repeatable"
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

    def document(self, link, tile=None):
        return hex_submission_service.submit_evidence(
            self.session, self.participant, tile or self.centre, link=link
        )

    def evidence_rows(self, tile=None):
        return HexTileSubmission.objects.filter(
            tile=tile or self.centre, kind=HexTileSubmission.KIND_EVIDENCE
        ).count()

    # -------- the flag opens the door --------

    def test_a_repeatable_node_takes_a_second_live_evidence_row(self):
        """The whole point of the flag, and it is about *one* node: same participant, same kind, two
        live rows, both in the one ledger the ask named."""
        self.repeatable()
        self.mark()
        first = self.document(FIRST_LINK)
        second = self.document(SECOND_LINK)
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(self.evidence_rows(), 2)

    def test_a_repeatable_node_takes_a_second_chart_too(self):
        """The second door. The rule was never evidence's — it was per *kind*, which is the one thing
        the old constraint's own docstring says its keying on `kind` was for."""
        self.repeatable()
        hex_submission_service.submit_chart(
            self.session, self.participant, self.centre, title="One", claimed_difficulty=2
        )
        second = hex_submission_service.submit_chart(
            self.session, self.participant, self.centre, title="Two", claimed_difficulty=2
        )
        self.assertEqual(second.kind, HexTileSubmission.KIND_CHART)
        self.assertEqual(second.state, HexTileSubmission.STATE_PROPOSED)

    # -------- the flag is the node's, and the door still closes --------

    def test_a_one_shot_node_still_refuses_the_second_row(self):
        """**The case the dropped index used to refuse.** Same words, because a refusal that changed
        its wording while its enforcement moved would look like a behaviour change to a player."""
        self.mark()
        self.document(FIRST_LINK)
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.document(SECOND_LINK)
        self.assertIn("already documented", str(caught.exception))
        self.assertEqual(self.evidence_rows(), 1)

    def test_the_flag_is_the_nodes_and_not_the_boards(self):
        """Both directions on **one** board: a repeatable centre takes a second row while the ring
        node beside it — disclosed by that same mark — still refuses one. A board-wide flag would pass
        the first test and fail this one."""
        self.repeatable()
        self.mark()
        neighbour = HexTile.objects.get(session=self.session, q=-1, r=0)
        self.assertEqual(
            neighbour.state, "open", "the premise: marking the centre discloses the ring (D58)"
        )
        self.mark(q=-1, r=0)
        self.document(FIRST_LINK)
        self.document(SECOND_LINK)
        self.assertEqual(self.evidence_rows(), 2)

        hex_submission_service.submit_evidence(
            self.session, self.participant, neighbour, link=FIRST_LINK
        )
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            hex_submission_service.submit_evidence(
                self.session, self.participant, neighbour, link=SECOND_LINK
            )
        self.assertIn("already documented", str(caught.exception))
        self.assertEqual(self.evidence_rows(tile=neighbour), 1)

    def test_a_rejected_row_is_still_not_a_live_one(self):
        """**The case the dropped index used to allow**, and the exclusion most easily lost in a move
        like this one: a refusal must leave the node open to the person who tried. On a *one-shot*
        node, so it is the exclusion being tested and not the flag."""
        self.mark()
        first = self.document(FIRST_LINK)
        HexTileSubmission.objects.filter(pk=first.pk).update(
            state=HexTileSubmission.STATE_REJECTED
        )
        second = self.document(SECOND_LINK)
        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(self.evidence_rows(), 2)

    # -------- what the flag must not change --------

    def test_the_one_say_rule_is_not_widened_by_the_flag(self):
        """Repeatability is about repeating *the same act*, not about holding two kinds at once. The
        D61 stacking rule is per node and per person, and a repeatable node is still one node — so a
        chart and a suggestion still cannot stand on it together.

        Recorded as a deliberate limit rather than a technicality: if repeats are meant to let a node
        carry two *different* proposals, that is a change to D61 and it needs its own ruling.
        """
        self.repeatable()
        hex_submission_service.submit_chart(
            self.session, self.participant, self.centre, title="Mine", claimed_difficulty=2
        )
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            hex_submission_service.submit_suggestion(
                self.session,
                self.participant,
                self.centre,
                title="A collapsed transit hub",
                claimed_difficulty=2,
                link=FIRST_LINK,
            )
        self.assertIn("already charted", str(caught.exception))

    def test_disclosure_is_monotone_on_a_repeatable_node(self):
        """D58 unchanged, which was the third ruling: a repeatable node unlocks its six neighbours like
        any other, and repeating the act has nothing left to do to the fog.

        **Monotone, and the second half is the assertion that matters**: the second mark is refused
        rather than re-opening anything, and the board does not move. That is what makes "reunlocking"
        a no-op rather than a hazard, and it is why the metagame question the user flagged — repeated
        completion of one node — is a question about *scoring* and not about the fog.
        """
        self.repeatable()
        first = self.mark()
        self.assertTrue(first.get("ok"), first)
        self.assertEqual(
            HexTile.objects.filter(session=self.session, state="open").count(),
            7,
            "a repeatable node discloses like any other (D58 stands)",
        )

        again = self.mark()
        self.assertFalse(again.get("ok"), "a second mark is refused, not re-applied")
        self.assertIn("already marked", again.get("error", ""))
        self.assertEqual(
            HexTile.objects.filter(session=self.session, state="open").count(),
            7,
            "the disclosure did not move the second time",
        )
