"""The frontier's suggestion: a chart that must be evidenced (D61, §38.2).

The user's shape: *"Instead of submitting an evidence, you submit a suggestion for the frontier tile
- with a piece of evidence that supports the suggestion/claim."* So a suggestion is a chart **that
must carry evidence** and **that may only be made on the front line**, and the evidence is the whole
difference — take it away and this is a chart, which the chart form already offers.

The design's first draft had a suggestion reaching **fogged** ground, with `_submittable`'s `locked`
refusal becoming verb-dependent. The user took that back: *"Should not allow submission in the first
place. Removing fog of war should be an adjacency discovery. Thus - a seen frontier node, with a
challenge is 'do the challenge'. An empty node should have the submission box."* So the fog is lifted
by adjacency, never by a submission, and the two gates below are therefore **independent** — a node
can be on the front line and un-suggestible because it is fogged, or disclosed and un-suggestible
because it is not on the line. Both are pinned, because collapsing them into one check would lose the
distinction the user drew.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import HexParticipant, HexTile, HexTileSubmission
from spacemarches.services import hex_edit_service, hex_engine, hex_submission_service

User = get_user_model()

MESSAGE_LINK = "https://discord.com/channels/111/222/333"


class SuggestionTests(TestCase):
    """A `goals_map` board, where the fog is the point: the centre is open and its ring is not."""

    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.player = User.objects.create_user(username="player", password="pw")
        # `goals_map` radius 3 opens **only the centre** at creation, so the centre and its six
        # locked neighbours are the whole front line (D58 counts both sides of a fog/clear edge).
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Frontier"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertEqual(self.centre.state, "open", "the fixture's premise moved")
        # **The ring at distance 1, named rather than searched for.** The first version took
        # "any locked tile" and got (-3,0) — the far corner of the fog, which is off the line as
        # well as fogged, so the test passed for the wrong reason until the assertion said so. The
        # neighbour is what this class is about: fogged *and* on the front line.
        self.ring = HexTile.objects.get(session=self.session, q=-1, r=0)
        self.assertEqual(self.ring.state, "locked", "the fixture's premise moved")

    def suggest(self, tile=None, **kw):
        kw.setdefault("title", "A collapsed transit hub")
        kw.setdefault("claimed_difficulty", 2)
        kw.setdefault("link", MESSAGE_LINK)
        return hex_submission_service.submit_suggestion(
            self.session, self.participant, tile or self.centre, **kw
        )

    def unlock(self, tile):
        """The Storyteller's own write, with no request — the call `_write_accepted_chart` makes."""
        hex_edit_service._update_tile(self.session, tile, fields={"state": "open"})

    # -------- what makes it a suggestion --------

    def test_a_suggestion_must_carry_evidence(self):
        """**The whole difference from a chart.** Without this there is nothing to distinguish the
        two verbs, and the chart form already covers the unevidenced case."""
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest(link="", captured_text="")
        self.assertIn("nothing behind it", str(caught.exception))
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_a_link_alone_carries_a_suggestion(self):
        """D60's reversal reaches here by the shared `_evidence_parts`, so the two doors explain a
        capture the same way — one spelling, two callers."""
        row = self.suggest()
        self.assertEqual(row.kind, HexTileSubmission.KIND_SUGGESTION)
        self.assertEqual(row.captured_from, "link")
        self.assertEqual(row.message_id, "333")
        self.assertEqual(row.title, "A collapsed transit hub")
        self.assertEqual(row.state, HexTileSubmission.STATE_PROPOSED)

    def test_a_suggestion_needs_a_title(self):
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest(title="")
        self.assertIn("what you think is there", str(caught.exception))

    def test_the_audience_cannot_suggest(self):
        """Evidence needs an account to stand behind, and a suggestion is made *of* evidence — so the
        anonymous seat's one power, choosing from the library, does not stretch to this."""
        from spacemarches.services import hex_service

        audience = hex_service.get_or_join_audience(self.session)
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            hex_submission_service.submit_suggestion(
                self.session, audience, self.centre,
                title="Anything", claimed_difficulty=2, link=MESSAGE_LINK,
            )
        self.assertIn("needs an account", str(caught.exception))

    # -------- the two independent gates --------

    def front(self):
        """The front line as coordinates. `frontier_tiles` returns **tiles** — and it already
        excludes what somebody holds — so every assertion here converts rather than assuming."""
        return {(t.q, t.r) for t in hex_engine.frontier_tiles(self.session)}

    def test_a_suggestion_lands_on_an_empty_front_line_node(self):
        self.assertIn((0, 0), self.front(), "the fixture's premise moved: the centre is off the line")
        self.assertIsNotNone(self.suggest().pk)

    def test_a_fogged_front_line_node_refuses_a_suggestion(self):
        """**One half of the pair.** The neighbour is on the front line — `frontier_tiles` says so —
        and is still refused, because the fog is lifted by *adjacency* and never by a submission.
        This is the assertion that would have caught §38.2's first design."""
        self.assertIn((self.ring.q, self.ring.r), self.front())
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest(tile=self.ring)
        self.assertIn("Fog of War", str(caught.exception))

    def test_a_disclosed_node_off_the_front_line_refuses_a_suggestion(self):
        """**The other half.** Unlocking the whole ring puts the centre one step *inside* the fog:
        disclosed, empty, and no longer the edge — so the frontier gate refuses what `_submittable`
        happily allows. Collapsing the two gates would lose exactly this node."""
        for tile in HexTile.objects.filter(session=self.session).exclude(q=0, r=0):
            if hex_engine._hex_distance((0, 0), (tile.q, tile.r)) == 1:
                self.unlock(tile)
        self.centre.refresh_from_db()
        self.assertEqual(self.centre.state, "open")
        self.assertNotIn((0, 0), self.front(), "the centre should be inside the fog now")
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest()
        self.assertIn("edge of the fog", str(caught.exception))

    def test_a_node_that_already_has_content_refuses_a_suggestion(self):
        """The user's own words for it: *"a seen frontier node, with a challenge is 'do the
        challenge'."* So the refusal names the move rather than just refusing."""
        hex_edit_service._update_tile(
            self.session, self.centre, fields={"custom_title": "Already here"}
        )
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest()
        self.assertIn("do the challenge", str(caught.exception))

    # -------- one voice, one say --------

    def test_a_chart_and_a_suggestion_cannot_both_stand_on_one_node(self):
        """`hex_one_live_submission_per_kind` keys on `kind`, which is what makes these independent
        rows — so the per-kind constraint cannot see the stacking its own docstring warns about."""
        hex_submission_service.submit_chart(
            self.session, self.participant, self.centre, title="Mine", claimed_difficulty=2
        )
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest()
        self.assertIn("already charted", str(caught.exception))

    def test_the_pair_is_refused_from_the_other_side_too(self):
        self.suggest()
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            hex_submission_service.submit_chart(
                self.session, self.participant, self.centre, title="Mine", claimed_difficulty=2
            )
        self.assertIn("already suggested", str(caught.exception))

    def test_evidence_is_not_part_of_the_one_say_rule(self):
        """Deliberately outside it: an evidence row documents a *mark*, which is a layer of its own,
        so a node may carry a chart and an evidence row without that being two proposals — which
        `submit_chart` says in as many words when it refuses only the rival *kind*."""
        from spacemarches.models import HexTileClaim

        HexTileClaim.objects.create(tile=self.centre, participant=self.participant)
        hex_submission_service.submit_evidence(
            self.session, self.participant, self.centre, link=MESSAGE_LINK
        )
        self.assertIsNotNone(
            hex_submission_service.submit_chart(
                self.session, self.participant, self.centre, title="Mine", claimed_difficulty=2
            ).pk
        )

    def test_a_mark_takes_the_node_out_of_the_frontier(self):
        """Where the claim clause and this feature meet, and the frontier wins: `frontier_tiles`
        drops what somebody holds, so on a fog board you cannot mark a node and then suggest it.
        The refusal is the frontier's rather than evidence's — which is the only place the two can
        collide, since the one-say rule leaves evidence out on purpose."""
        from spacemarches.models import HexTileClaim

        HexTileClaim.objects.create(tile=self.centre, participant=self.participant)
        self.assertNotIn((0, 0), self.front())
        with self.assertRaises(hex_edit_service.HexEditRefused) as caught:
            self.suggest()
        self.assertIn("edge of the fog", str(caught.exception))

    # -------- what a suggestion does not do --------

    def test_a_suggestion_opens_no_window(self):
        """**The frontier moves on marks** (§31, Q48/Q49). A suggestion proposes content; it does not
        advance anybody, so the grace period a player who moves forward owes those behind them is not
        this act's to open. Whoever plays the node opens it, because playing it is the move."""
        session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, window_hours=48, created_by=self.owner
        )
        participant = HexParticipant.objects.create(
            session=session, display_name="A-Wiz", user=None
        )
        centre = HexTile.objects.get(session=session, q=0, r=0)
        row = hex_submission_service.submit_suggestion(
            session, participant, centre,
            title="A collapsed transit hub", claimed_difficulty=2, link=MESSAGE_LINK,
        )
        self.assertIsNone(row.window_ends_at)
        self.assertEqual(hex_submission_service.open_windows(session), [])

    def test_a_suggestion_can_be_rated(self):
        """Forced by the pane rather than chosen: the payload's `can_rate` is
        `is_open and not is_evidence` (D30), so a suggestion arrives at the rail carrying a rate
        control — and a service that refused it would be the D39 mistake in reverse."""
        rater = HexParticipant.objects.create(
            session=self.session, display_name="Rater", user=None
        )
        row = self.suggest()
        rating = hex_submission_service.rate_submission(
            self.session, rater, row, tier=4
        )
        self.assertEqual(rating.tier, 4)


class AcceptingASuggestionTests(TestCase):
    """What a ruling writes, and what it does not."""

    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw", is_staff=True)
        self.player = User.objects.create_user(username="player", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Frontier"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)

    def test_accepting_writes_the_node_and_leaves_it_disclosed(self):
        """Acceptance goes through `_write_accepted_chart`, the same writer a chart uses, and that
        writer does not touch `state` — so the node keeps the state the fog gave it. Right by
        construction rather than by a special case: the *mark* is what advances the frontier."""
        row = hex_submission_service.submit_suggestion(
            self.session, self.participant, self.centre,
            title="A collapsed transit hub", claimed_difficulty=2, body_md="Rails torn up.",
            link=MESSAGE_LINK,
        )
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        request.user = self.owner
        hex_submission_service.resolve_submission(request, row, accept=True, reason="Fits.")
        self.centre.refresh_from_db()
        self.assertEqual(self.centre.custom_title, "A collapsed transit hub")
        self.assertEqual(self.centre.target_difficulty, 2)
        self.assertEqual(self.centre.state, "open")
        row.refresh_from_db()
        self.assertEqual(row.state, HexTileSubmission.STATE_ACCEPTED)

    def test_a_rejected_suggestion_may_be_made_again(self):
        """A refusal must not take the node away from the person who tried — the constraint's own
        rule, and the same `exclude(state=rejected)` that makes it true for a chart."""
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        request.user = self.owner
        row = hex_submission_service.submit_suggestion(
            self.session, self.participant, self.centre,
            title="A collapsed transit hub", claimed_difficulty=2, link=MESSAGE_LINK,
        )
        hex_submission_service.resolve_submission(request, row, accept=False, reason="No.")
        self.centre.refresh_from_db()
        self.assertEqual(self.centre.custom_title or "", "", "a rejection writes nothing")
        again = hex_submission_service.submit_suggestion(
            self.session, self.participant, self.centre,
            title="A rail spur", claimed_difficulty=3, link=MESSAGE_LINK,
        )
        self.assertEqual(again.state, HexTileSubmission.STATE_PROPOSED)
