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
from django.test import RequestFactory, TestCase

from spacemarches.hex_views import _board_payload
from spacemarches.models import (
    HexBingo,
    HexCategory,
    HexChallengeItem,
    HexParticipant,
    HexTile,
    HexTileClaim,
    HexTileSubmission,
    PlayerCategoryProgress,
)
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

        # **Corrected in place when D62's second half landed.** This asserted that the second mark was
        # *refused*, which was true only while a claim was unique. Once claims repeat it is accepted —
        # so the no-op is the **effect** rather than the act, and that is the stronger statement: the
        # fog is not re-opened, it was never closed.
        again = self.mark()
        self.assertTrue(again.get("ok"), "the completion repeats")
        self.assertNotIn(
            "Unlocked",
            " ".join(again.get("events", [])),
            "nothing was re-opened, because nothing had closed",
        )
        self.assertEqual(
            HexTile.objects.filter(session=self.session, state="open").count(),
            7,
            "and the board did not move: 'reunlocking' has nothing left to do",
        )

    # -------- the claim (D62, second half) --------

    def test_a_repeatable_node_takes_a_second_claim(self):
        """The completion repeats, which is what makes the interaction the user flagged possible at
        all: the ledger holds every completion instead of only the first."""
        self.repeatable()
        first = self.mark()
        second = self.mark()
        self.assertTrue(first.get("ok"), first)
        self.assertTrue(second.get("ok"), second)
        self.assertEqual(
            HexTileClaim.objects.filter(
                tile=self.centre, participant=self.participant
            ).count(),
            2,
        )

    def test_a_one_shot_node_still_refuses_the_second_mark(self):
        """**The case the dropped `unique_together` used to refuse**, in the same words — a player who
        marks twice on a one-shot node must not be able to tell that the enforcement moved."""
        self.assertTrue(self.mark().get("ok"))
        again = self.mark()
        self.assertFalse(again.get("ok"))
        self.assertIn("already marked this field complete", again.get("error", ""))
        self.assertEqual(
            HexTileClaim.objects.filter(
                tile=self.centre, participant=self.participant
            ).count(),
            1,
        )

    def test_one_member_is_one_member_however_often_they_mark(self):
        """The reader that *did* have to change. The cell payload counted mark rows, so a repeat
        would have read as two members on a cell one member cleared twice."""
        self.repeatable()
        self.mark()
        self.mark()
        request = RequestFactory().get("/spacemarches/hex/")
        request.session = {}
        request.user = self.player
        payload = _board_payload(request, self.session)
        cell = [row for row in payload["tiles"] if (row["q"], row["r"]) == (0, 0)][0]
        self.assertEqual(cell["claims"]["count"], 1, "one member, not two")
        self.assertEqual(cell["claims"]["names"], ["A-Wiz"], "and not named twice")
        self.assertTrue(cell["claims"]["mine"], "still the viewer's own cell")

    def test_a_second_claim_earns_no_second_bingo(self):
        """**A repeat is worth nothing by default.** A real line on the class's own board, then a cell
        of that line marked a second time: the bingo ledger does not move, because `check_bingos`
        reads a *set of coordinates* and any number of claims on one cell is still one cell.

        The line is a **full** one — `_has_axial_line` wants at least `radius + 1` cells, so radius 3
        wants four and the constant-q line here is seven — and it is claimed the player's own way,
        each cell disclosed by the mark before it. A radius-1 board would have made this cheaper and is
        outside the supported range (D37's own rail says 3-7), so the chain is the honest price of
        testing it on a real board instead.
        """
        line = [(0, 0), (0, -1), (0, -2), (0, -3), (0, 1), (0, 2), (0, 3)]
        for q, r in line:
            self.assertTrue(
                self.mark(q, r).get("ok"),
                "the chain must disclose each cell before it is marked: (%s, %s)" % (q, r),
            )
        self.assertTrue(
            HexBingo.objects.filter(
                participant=self.participant, kind=HexBingo.KIND_LINE
            ).exists(),
            "the premise: the constant-q line is seven cells on a radius-3 board",
        )
        before = HexBingo.objects.filter(participant=self.participant).count()

        self.repeatable(self.centre)
        self.assertTrue(self.mark(0, 0).get("ok"), "the premise: the centre repeats")
        self.assertEqual(
            HexBingo.objects.filter(participant=self.participant).count(),
            before,
            "a repeat claim is one cell and must not earn anything new",
        )

    def test_a_second_claim_pays_no_second_rez(self):
        """The route D62 opened, and the user's ruling made real: *"we should default behaviour to
        **not** count repeat claims for points."*

        `test_retract_and_remark_does_not_farm_rez` already pins the law on the **retract** route —
        take the mark back, mark again, no payment. This is the other one: a second completion with
        nothing taken back, which only became reachable when the claim stopped being unique. The REZ
        already awarded stays awarded, and the repeat adds none.
        """
        category = HexCategory.objects.create(slug="transit", name="Transit")
        item = HexChallengeItem.objects.create(
            category=category,
            slug="hub",
            title="Hub",
            description_md="Test objective.",
            difficulty=1,
            rez_value=2,
            created_by=self.owner,
        )
        self.centre.challenge_item = item
        self.centre.save(update_fields=["challenge_item"])
        self.repeatable()

        first_mark = self.mark()
        self.assertTrue(first_mark.get("ok"), first_mark)
        first = PlayerCategoryProgress.objects.get(
            user=self.player, category=category
        ).rez_points

        # **Assert that the repeat actually landed.** The first version did not, and a control found
        # it: with the claim flag ignored the second mark was refused, so this test read "REZ did not
        # move" and passed without a repeat ever having happened. A pin that cannot fail is a claim.
        repeat = self.mark()
        self.assertTrue(repeat.get("ok"), "the repeat landed — or this test proves nothing")
        second = PlayerCategoryProgress.objects.get(
            user=self.player, category=category
        ).rez_points
        self.assertEqual(first, second, "a repeat documents the repeat and pays nothing")
