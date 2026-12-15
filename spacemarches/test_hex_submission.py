"""The submission rail: a player's chart of a node, and the evidence for their own mark (D28–D31).

`docs/mesh-app.md` §23 is the brief these answer. Every test here is written against a *promise*
the brief makes, and the promises are the interesting part: a chart is a record and not an edit; a
refusal writes nothing; acceptance goes through the writer that already owns that kind of content;
evidence documents a mark by derivation, so unmarking cannot leave a lie behind; and a rating is
advisory, which is to say it decides nothing yet.

URLs go through `reverse`, never a literal path.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from spacemarches.models import (
    HexSession,
    HexSubmissionRating,
    HexTile,
    HexTileClaim,
    HexTileSubmission,
)
from spacemarches.services import hex_access, hex_service, hex_submission_service
from spacemarches.test_hex_bingo import make_category, make_item, make_session

User = get_user_model()


def post_json(client, url, payload):
    response = client.post(url, data=json.dumps(payload), content_type="application/json")
    return response.status_code, response.json()


class SubmissionTestCase(TestCase):
    """A board with one empty node, one catalogue item, and the people the rules distinguish."""

    def _clear_throttle_budget(self):
        """Give this test the API throttle's whole budget back.

        `ApiThrottleMiddleware` counts requests in the process cache, not in the test database, so
        the counts survive a `TestCase` rollback: in a full serial run the run's own traffic spends
        them and these POSTs answer the throttle's 429 *HTML* page, on which `post_json`'s
        `response.json()` raises instead of reporting the API's answer. Cleared for the same reason
        `test_api_caching` clears it.
        """
        cache.clear()

    def setUp(self):
        self._clear_throttle_budget()
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.charter = User.objects.create_user(username="charter", password="pw")
        self.other = User.objects.create_user(username="other", password="pw")
        self.stranger = User.objects.create_user(username="stranger", password="pw")
        self.category = make_category()
        # The seed is pinned because it decides the band of the node every test here charts, and
        # a chart has to claim the node's own tier (D29). Since D34 the seed *is* part of the
        # board's recipe — the palette is a gradient grown from placed anchors, so the centre of a
        # radius-2 outward board is band 3 under this seed and something else under another. These
        # tests are about the rail, not the layer, so they pin the recipe rather than assert a
        # shape: `SUBMISSIONS` puts the centre at band 3, which is the tier every `claimed_difficulty`
        # below reads.
        self.session = make_session(
            mode="bingo_standard", grid_radius=2, created_by=self.owner, title="Submissions",
            generation_seed="SUBMISSIONS",
        )
        # The challenge is added **after** the board, and that ordering is the fixture's meaning:
        # creation deals the library it finds onto the tiles, so an item that existed first would
        # be *on* this board — and since D39 a challenge the board already carries may not be
        # charted (it is a request to move content, not a chart of a node). A board built with an
        # empty library, with a challenge added to the catalogue afterwards, is also the real
        # shape of the thing: the rail exists for content the board does not have.
        self.item = make_item(self.category, "chart-item", 3, 3, "Chart item")
        self.assertFalse(
            HexTile.objects.filter(session=self.session).exclude(challenge_item=None).exists(),
            "the board deals the library it is built with — this fixture's challenge must be new",
        )
        self.tile = HexTile.objects.get(session=self.session, q=0, r=0)
        # The tripwire for the pin above: if the law moves again, this says so once, here, rather
        # than as a `KeyError: 'submission'` in whichever test happens to chart first.
        self.assertEqual(
            self.tile.target_difficulty, 3,
            "the pinned seed no longer puts the centre of this board at tier 3",
        )
        self.owner_client = self.client_for(self.owner)
        self.charter_client = self.client_for(self.charter)
        self.other_client = self.client_for(self.other)
        self.stranger_client = self.client_for(self.stranger)
        self.anon_client = Client()

    def client_for(self, user):
        client = Client()
        client.force_login(user)
        return client

    def url(self, name, session=None):
        return reverse(f"spacemarches:{name}", kwargs={"code": (session or self.session).code})

    def submit(self, client, payload):
        return post_json(client, self.url("api_hex_submissions"), payload)

    def chart(self, client=None, **overrides):
        payload = {
            "action": "submit",
            "kind": "chart",
            "q": self.tile.q,
            "r": self.tile.r,
            "title": "A collapsed gate window",
            "body_md": "The breach is still live.",
            "claimed_difficulty": 3,
            "reason": "The gate is the only way past.",
        }
        payload.update(overrides)
        return self.submit(client or self.charter_client, payload)

    def evidence(self, client=None, **overrides):
        payload = {
            "action": "submit",
            "kind": "evidence",
            "q": self.tile.q,
            "r": self.tile.r,
            "link": "https://discord.com/channels/111/222/333",
            "captured_text": "I opened the gate at dawn.",
            "reason": "Logged in the channel.",
        }
        payload.update(overrides)
        return self.submit(client or self.charter_client, payload)

    def mark(self, user=None):
        """Put the charter on the board and give them a mark on the node.

        Done through `hex_service.get_or_join_participant` and a direct `HexTileClaim` row rather
        than through the claim endpoint, so this fixture stays about *evidence*: the claim path has
        its own tests, and evidence only needs a mark to exist.
        """
        participant = hex_service.get_or_join_participant(self.session, user or self.charter)
        HexTileClaim.objects.get_or_create(tile=self.tile, participant=participant)
        return participant

    def rail(self, client=None):
        response = (client or self.charter_client).get(self.url("api_hex_submissions"))
        return response.status_code, response.json()

    def tile_from_db(self):
        return HexTile.objects.get(pk=self.tile.pk)

    def rows(self):
        return list(HexTileSubmission.objects.order_by("id"))


class ThrottleBudgetTests(SubmissionTestCase):
    """A test must not inherit the budget an earlier one spent.

    This is what turned the serial suite red while `--parallel auto` stayed green: the throttle's
    counters live in the process cache rather than in the test database, so they outlive a test,
    and each parallel worker saw only a slice of the traffic and never ran the budget out.
    """

    def test_the_fixture_clears_counters_a_previous_test_left_spent(self):
        for action in ("api_burst", "api_sustained"):
            cache.set("rl:%s:user:%d" % (action, self.owner.pk), 10 ** 6, 3600)
        self._clear_throttle_budget()
        for action in ("api_burst", "api_sustained"):
            self.assertIsNone(cache.get("rl:%s:user:%d" % (action, self.owner.pk)))

    def test_a_spent_budget_is_what_the_helpers_json_call_dies_on(self):
        # The failure in the shape it took: the middleware answers with its HTML page, and the
        # helper's `response.json()` raises on it instead of the test reporting a status.
        cache.set("rl:api_burst:user:%d" % self.owner.pk, 10 ** 6, 3600)
        response = self.owner_client.post(
            self.url("api_hex_submissions"), data="{}", content_type="application/json"
        )
        self.assertEqual(response.status_code, 429)
        self.assertTrue(response.headers["Content-Type"].startswith("text/html"))


class ChartSubmissionTests(SubmissionTestCase):
    """Submitting a chart: the gate (D28), the shape (D29), and the record (D31's neighbour)."""

    def test_a_signed_in_reader_may_chart_an_empty_node_and_joins_the_board(self):
        """D28: *charting a board you have never played on is joining it*."""
        self.assertFalse(self.session.participants.filter(user=self.charter).exists())
        status, payload = self.chart()
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["kind"], "chart")
        self.assertEqual(payload["submission"]["state"], "proposed")
        self.assertEqual(payload["submission"]["claimed_tier_name"], "Red")
        self.assertTrue(payload["submission"]["by_me"])
        self.assertTrue(payload["submission"]["can_withdraw"])
        # Joining is the point of the answer: the submitter is on the roster now.
        self.assertTrue(self.session.participants.filter(user=self.charter).exists())
        self.assertEqual(payload["board"]["participant_count"], 1)
        # And the node itself is untouched — a submission is a record, not an edit.
        tile = self.tile_from_db()
        self.assertTrue(tile.is_empty)
        self.assertIsNone(tile.challenge_item_id)
        self.assertEqual(tile.label, "Unassigned")

    def test_an_anonymous_caller_charts_as_the_audience_and_joins_the_board(self):
        """D39: *"Anonymous, named a single seat 'Audience'"* — the door is open to anyone.

        What was here said the opposite (a 403 and "Sign in"), which was D28's answer at the time:
        anonymous readers could read the rail and not write to it.
        """
        status, payload = self.chart(
            self.anon_client, title="", body_md="", claimed_difficulty=None, item_id=self.item.id
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["submission"]["state"], "proposed")
        seat = self.session.participants.get(is_audience=True)
        self.assertIsNone(seat.user_id)
        self.assertEqual(HexTileSubmission.objects.get().participant_id, seat.id)

    def test_a_chart_is_refused_on_a_node_that_already_says_something(self):
        self.tile.custom_title = "The Storyteller wrote this"
        self.tile.save(update_fields=["custom_title"])
        status, payload = self.chart()
        self.assertEqual(status, 400)
        self.assertIn("already has content", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_a_chart_needs_a_title_or_a_selection(self):
        status, payload = self.chart(title="")
        self.assertEqual(status, 400)
        self.assertIn("needs a title", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_a_selection_chart_takes_the_challenges_own_tier_as_its_claim(self):
        """A selection cannot claim a tier the placement will contradict (D29)."""
        status, payload = self.chart(
            title="", body_md="", claimed_difficulty=None, item_id=self.item.id
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["claimed_difficulty"], 3)
        self.assertEqual(payload["submission"]["challenge"]["id"], self.item.id)
        row = self.rows()[0]
        self.assertTrue(row.is_selection)
        self.assertEqual(row.title, "")

    def test_a_claimed_tier_must_be_on_the_ladder(self):
        for value in (0, 5, True, None):
            status, payload = self.chart(claimed_difficulty=value)
            self.assertEqual(status, 400, value)
            self.assertIn("tier", payload["error"].lower(), value)
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_the_endpoint_reads_a_json_scalar_but_the_service_wants_an_int(self):
        """The boundary is the endpoint's job: a form posts `"3"`, the service still sees a tier."""
        status, payload = self.chart(claimed_difficulty="3")
        self.assertEqual(status, 200, payload)
        self.assertEqual(self.rows()[0].claimed_difficulty, 3)
        self.assertIsInstance(self.rows()[0].claimed_difficulty, int)

    def test_a_retired_challenge_cannot_be_selected(self):
        self.item.is_active = False
        self.item.save(update_fields=["is_active"])
        status, payload = self.chart(title="", claimed_difficulty=None, item_id=self.item.id)
        self.assertEqual(status, 400)
        self.assertIn("No such challenge", payload["error"])

    def test_one_live_chart_per_person_per_node(self):
        self.assertEqual(self.chart()[0], 200)
        status, payload = self.chart(title="A second, different idea")
        self.assertEqual(status, 400)
        self.assertIn("already have an open chart", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 1)

    def test_a_rejected_chart_may_be_charted_again_and_the_first_stays_on_record(self):
        """The partial unique constraint: a refusal does not take the node away from the person."""
        self.chart()
        row = self.rows()[0]
        self.submit(
            self.owner_client,
            {"action": "reject", "id": row.id, "reason": "Not on this board's fiction."},
        )
        status, payload = self.chart(title="A better idea")
        self.assertEqual(status, 200, payload)
        self.assertEqual(HexTileSubmission.objects.count(), 2)
        self.assertEqual(
            sorted(r.state for r in self.rows()),
            [HexTileSubmission.STATE_PROPOSED, HexTileSubmission.STATE_REJECTED],
        )

    def test_a_node_filled_by_an_accepted_chart_refuses_a_second_chart(self):
        row = self.chart()[1]["submission"]
        self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        status, payload = self.chart(title="Something else entirely")
        self.assertEqual(status, 400)
        self.assertIn("already has content", payload["error"])

    def test_a_node_emptied_after_acceptance_still_refuses_a_second_chart(self):
        """The other half of the same rule: cleared by the curator, but the ruling still stands."""
        row = self.chart()[1]["submission"]
        self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        post_json(
            self.owner_client,
            self.url("api_hex_curate"),
            {"action": "clear", "q": 0, "r": 0},
        )
        post_json(
            self.owner_client,
            self.url("api_hex_tile_update"),
            {"q": 0, "r": 0, "custom_title": "", "custom_body_md": ""},
        )
        self.assertTrue(self.tile_from_db().is_empty)
        status, payload = self.chart(title="Something else entirely")
        self.assertEqual(status, 400)
        self.assertIn("already accepted", payload["error"])

    def test_a_locked_or_burned_node_cannot_be_charted(self):
        for state, words in (("locked", "Fog of War"), ("burned", "permanently offline")):
            HexTile.objects.filter(pk=self.tile.pk).update(state=state)
            status, payload = self.chart()
            self.assertEqual(status, 400, state)
            self.assertIn(words, payload["error"], state)
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_an_archived_board_refuses_in_the_claim_paths_own_words(self):
        """One answer to "may anything happen on this board" — the engine's, not a second one."""
        self.session.archived_at = datetime.now(dt_timezone.utc)
        self.session.save(update_fields=["archived_at"])
        status, payload = self.chart()
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"], "This board is archived.")
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_a_node_that_is_not_on_this_board_is_refused_rather_than_a_500(self):
        status, payload = self.chart(q=99, r=99)
        self.assertEqual(status, 400)
        self.assertIn("No such tile", payload["error"])

    def test_the_board_the_caller_gets_back_is_the_board_they_changed(self):
        status, payload = self.chart()
        self.assertEqual(status, 200)
        self.assertIn("tiles", payload["board"])
        self.assertEqual(payload["board"]["open_submissions"], 1)


class EvidenceSubmissionTests(SubmissionTestCase):
    """Evidence: a mark, a capture, and a confirmation that is derived (D31)."""

    def test_evidence_needs_a_mark_first(self):
        status, payload = self.evidence()
        self.assertEqual(status, 400)
        self.assertIn("Mark the field first", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_evidence_is_accepted_as_it_is_written_and_documents_the_mark(self):
        participant = self.mark()
        status, payload = self.evidence()
        self.assertEqual(status, 200, payload)
        submission = payload["submission"]
        self.assertEqual(submission["state"], "accepted")
        self.assertIsNone(submission["resolution"]["by"])  # nobody ruled on it
        # The node reads documented **by derivation**, and the derivation agrees with itself.
        self.assertEqual(
            hex_submission_service.documented_nodes(self.session, participant), {(0, 0)}
        )
        self.assertIn([0, 0], payload["board"]["documented_nodes"])

    def test_a_discord_link_is_parsed_into_the_ids_a_capture_needs(self):
        self.mark()
        row = self.evidence()[1]["submission"]
        self.assertEqual(row["evidence"]["message_id"], "333")
        self.assertIn("222", str(self.rows()[0].channel_id))
        self.assertEqual(self.rows()[0].guild_id, "111")

    def test_a_link_that_is_not_a_discord_message_is_refused_with_the_shape_it_wants(self):
        self.mark()
        status, payload = self.evidence(link="https://example.com/not-discord")
        self.assertEqual(status, 400)
        self.assertIn("discord.com/channels", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_a_link_alone_is_evidence_and_the_row_says_it_carries_no_archive(self):
        """**Q22 reversed 2026-12-13 (D60).** This test used to be
        `test_a_link_alone_is_refused_because_it_dies_with_the_message`, on Q22's own reasoning:
        *to score, you must document it against deletion*. The user's answer is that a link points at
        where the thing happened and that is what a claim of support is — so the row is accepted,
        and what replaces Q22's guarantee is that the row **says** it has no archive.

        The pin matters in that direction: a reader (and later the rep phase, which wants unique
        evidence) has to be able to tell a pointer from an archive, and `captured_from` is the only
        place those differ.
        """
        self.mark()
        status, payload = self.evidence(captured_text="")
        self.assertEqual(status, 200, payload)
        row = HexTileSubmission.objects.get()
        self.assertEqual(row.captured_text, "")
        self.assertEqual(row.captured_from, "link")
        self.assertEqual(row.message_id, "333")

    def test_evidence_with_nothing_at_all_is_refused(self):
        """The floor Q22 leaves behind, and the *only* thing left of it: evidence has to be
        **something**. Both halves of the old refusal are now accepted and this one is not."""
        self.mark()
        status, payload = self.evidence(link="", captured_text="")
        self.assertEqual(status, 400)
        self.assertIn("nothing behind it", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 0)

    def test_pasted_text_is_sanitised_and_bounded(self):
        self.mark()
        self.evidence(captured_text="<script>alert(1)</script>The gate held.")
        self.assertNotIn("<script>", self.rows()[0].captured_text)
        self.assertIn("The gate held.", self.rows()[0].captured_text)

    def test_evidence_with_no_mark_cannot_document_anything_even_with_a_capture(self):
        status, payload = self.evidence(link="", captured_text="I did it, honestly.")
        self.assertEqual(status, 400)
        self.assertIn("Mark the field first", payload["error"])

    def test_one_evidence_row_per_node_per_person(self):
        self.mark()
        self.assertEqual(self.evidence()[0], 200)
        status, payload = self.evidence(link="", captured_text="A second message.")
        self.assertEqual(status, 400)
        self.assertIn("already documented", payload["error"])

    def test_unmarking_the_node_stops_it_reading_as_documented(self):
        """Derived, not stored: there is no flag to go stale."""
        participant = self.mark()
        self.evidence()
        self.assertEqual(
            hex_submission_service.documented_nodes(self.session, participant), {(0, 0)}
        )
        HexTileClaim.objects.filter(tile=self.tile, participant=participant).delete()
        self.assertEqual(hex_submission_service.documented_nodes(self.session, participant), set())

    def test_rejecting_evidence_stops_it_documenting_the_mark(self):
        participant = self.mark()
        row = self.evidence()[1]["submission"]
        status, payload = self.submit(
            self.owner_client,
            {"action": "reject", "id": row["id"], "reason": "That link is a different channel."},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["submission"]["state"], "rejected")
        self.assertEqual(hex_submission_service.documented_nodes(self.session, participant), set())

    def test_evidence_cannot_be_accepted_by_a_storyteller_it_is_already_confirmed(self):
        self.mark()
        row = self.evidence()[1]["submission"]
        status, payload = self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        self.assertEqual(status, 400)
        self.assertIn("may only reject it", payload["error"])

    def test_a_rejected_evidence_row_may_be_submitted_again(self):
        self.mark()
        row = self.evidence()[1]["submission"]
        self.submit(self.owner_client, {"action": "reject", "id": row["id"]})
        status, payload = self.evidence(captured_text="Here is the right message.")
        self.assertEqual(status, 200, payload)
        self.assertEqual(HexTileSubmission.objects.count(), 2)


class RatingTests(SubmissionTestCase):
    """D30: the rating is the community's voice, and it decides nothing yet."""

    def setUp(self):
        super().setUp()
        self.row = self.chart()[1]["submission"]
        # `other` joins by charting another node, so they are on the board and may rate.
        second = HexTile.objects.filter(session=self.session).exclude(pk=self.tile.pk).first()
        post_json(
            self.other_client,
            self.url("api_hex_submissions"),
            {"action": "submit", "kind": "chart", "q": second.q, "r": second.r,
             "title": "Their own idea", "claimed_difficulty": 1},
        )

    def test_a_rating_is_recorded_as_a_tally_and_changes_no_tile(self):
        before = self.tile_from_db().target_difficulty
        status, payload = self.submit(
            self.other_client, {"action": "rate", "id": self.row["id"], "tier": 2, "note": "Too easy"}
        )
        self.assertEqual(status, 200, payload)
        ratings = payload["submission"]["ratings"]
        self.assertEqual(ratings["count"], 1)
        self.assertEqual([r["count"] for r in ratings["tally"]], [0, 1, 0, 0])
        self.assertEqual(ratings["mine"], 2)
        self.assertEqual(self.tile_from_db().target_difficulty, before)
        self.assertEqual(self.rows()[0].state, HexTileSubmission.STATE_PROPOSED)

    def test_the_author_may_not_rate_their_own_chart(self):
        status, payload = self.submit(
            self.charter_client, {"action": "rate", "id": self.row["id"], "tier": 4}
        )
        self.assertEqual(status, 400)
        self.assertIn("not rated by the person who wrote it", payload["error"])
        self.assertEqual(HexSubmissionRating.objects.count(), 0)

    def test_a_rating_does_not_join_the_board(self):
        """D30a: the roster is who has an opinion worth recording; rating is not a way in."""
        status, payload = self.submit(
            self.stranger_client, {"action": "rate", "id": self.row["id"], "tier": 4}
        )
        self.assertEqual(status, 400)
        self.assertIn("before rating", payload["error"])
        self.assertFalse(self.session.participants.filter(user=self.stranger).exists())

    def test_a_rating_must_be_a_tier_on_the_ladder(self):
        for value in (0, 5, None):
            status, payload = self.submit(
                self.other_client, {"action": "rate", "id": self.row["id"], "tier": value}
            )
            self.assertEqual(status, 400, value)
        self.assertEqual(HexSubmissionRating.objects.count(), 0)

    def test_rating_twice_edits_the_one_row(self):
        self.submit(self.other_client, {"action": "rate", "id": self.row["id"], "tier": 2})
        status, payload = self.submit(
            self.other_client, {"action": "rate", "id": self.row["id"], "tier": 4, "note": "Harder"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(HexSubmissionRating.objects.count(), 1)
        self.assertEqual(payload["submission"]["ratings"]["mine"], 4)

    def test_a_resolved_chart_cannot_be_rated(self):
        self.submit(self.owner_client, {"action": "accept", "id": self.row["id"]})
        status, payload = self.submit(
            self.other_client, {"action": "rate", "id": self.row["id"], "tier": 2}
        )
        self.assertEqual(status, 400)
        self.assertIn("already been ruled on", payload["error"])

    def test_evidence_cannot_be_rated(self):
        self.mark()
        row = self.evidence()[1]["submission"]
        status, payload = self.submit(
            self.other_client, {"action": "rate", "id": row["id"], "tier": 2}
        )
        self.assertEqual(status, 400)
        self.assertIn("not a claim about a tier", payload["error"])


class ResolveTests(SubmissionTestCase):
    """The Storyteller's ruling, and the writer it hands the work to (D29/D30)."""

    def test_only_the_storyteller_may_rule(self):
        row = self.chart()[1]["submission"]
        for client in (self.other_client, self.stranger_client, self.anon_client):
            status, payload = self.submit(client, {"action": "accept", "id": row["id"]})
            self.assertEqual(status, 403, client)
            self.assertIn("Storyteller", payload["error"])
        self.assertEqual(self.rows()[0].state, HexTileSubmission.STATE_PROPOSED)
        self.assertTrue(self.tile_from_db().is_empty)

    def test_accepting_a_written_chart_writes_the_node_through_the_one_writer(self):
        row = self.chart()[1]["submission"]
        status, payload = self.submit(
            self.owner_client, {"action": "accept", "id": row["id"]}
        )
        self.assertEqual(status, 200, payload)
        tile = self.tile_from_db()
        self.assertEqual(tile.custom_title, "A collapsed gate window")
        self.assertEqual(tile.custom_body_md, "The breach is still live.")
        self.assertEqual(tile.target_difficulty, 3)
        self.assertFalse(tile.is_empty)
        self.assertEqual(payload["submission"]["state"], "accepted")
        self.assertEqual(payload["submission"]["resolution"]["by"], "owner")

    def test_accepting_a_selection_chart_places_the_item_and_its_tier_together(self):
        row = self.chart(
            title="", claimed_difficulty=None, item_id=self.item.id
        )[1]["submission"]
        status, payload = self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        self.assertEqual(status, 200, payload)
        tile = self.tile_from_db()
        self.assertEqual(tile.challenge_item_id, self.item.id)
        self.assertEqual(tile.target_difficulty, self.item.difficulty)
        # The board payload's own naming agrees with what was written (D14: a name follows a band).
        row_of_tile = next(t for t in payload["board"]["tiles"] if t["q"] == 0 and t["r"] == 0)
        self.assertEqual(row_of_tile["display_tier"], self.item.difficulty)

    def test_rejecting_a_chart_leaves_the_node_exactly_as_it_was(self):
        row = self.chart()[1]["submission"]
        before = (
            self.tile_from_db().custom_title,
            self.tile_from_db().target_difficulty,
            self.tile_from_db().is_empty,
        )
        status, payload = self.submit(
            self.owner_client, {"action": "reject", "id": row["id"], "reason": "Not this board."}
        )
        self.assertEqual(status, 200, payload)
        after = self.tile_from_db()
        self.assertEqual((after.custom_title, after.target_difficulty, after.is_empty), before)
        self.assertEqual(payload["submission"]["resolution"]["reason"], "Not this board.")

    def test_a_resolved_submission_cannot_be_ruled_again(self):
        row = self.chart()[1]["submission"]
        self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        status, payload = self.submit(
            self.owner_client, {"action": "reject", "id": row["id"], "reason": "Changed my mind"}
        )
        self.assertEqual(status, 400)
        self.assertIn("already been ruled on", payload["error"])
        self.assertEqual(self.rows()[0].state, HexTileSubmission.STATE_ACCEPTED)

    def test_a_writer_that_refuses_leaves_the_submission_open(self):
        """Validation before application, in one transaction: the ruling did not half happen."""
        row = self.chart(title="", claimed_difficulty=None, item_id=self.item.id)[1]["submission"]
        self.item.is_active = False
        self.item.save(update_fields=["is_active"])
        status, payload = self.submit(self.owner_client, {"action": "accept", "id": row["id"]})
        self.assertEqual(status, 400)
        self.assertIn("retired", payload["error"])
        self.assertEqual(self.rows()[0].state, HexTileSubmission.STATE_PROPOSED)
        self.assertTrue(self.tile_from_db().is_empty)

    def test_a_nonsense_submission_id_is_refused_rather_than_a_500(self):
        status, payload = self.submit(self.owner_client, {"action": "accept", "id": 9999})
        self.assertEqual(status, 400)
        self.assertIn("No such submission", payload["error"])

    def test_an_unknown_action_names_the_ones_that_exist(self):
        status, payload = self.submit(self.owner_client, {"action": "publish"})
        self.assertEqual(status, 400)
        self.assertIn("submit, rate, accept, reject or withdraw", payload["error"])


class WithdrawTests(SubmissionTestCase):
    def test_an_open_submission_may_be_withdrawn_by_its_author(self):
        row = self.chart()[1]["submission"]
        status, payload = self.submit(
            self.charter_client, {"action": "withdraw", "id": row["id"]}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["withdrawn"], row["id"])
        self.assertNotIn("submission", payload)
        self.assertEqual(HexTileSubmission.objects.count(), 0)
        self.assertTrue(self.tile_from_db().is_empty)

    def test_a_stranger_cannot_withdraw_someone_elses_submission(self):
        row = self.chart()[1]["submission"]
        status, payload = self.submit(
            self.other_client, {"action": "withdraw", "id": row["id"]}
        )
        self.assertEqual(status, 403)
        self.assertIn("Only the person who submitted it", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 1)

    def test_a_judged_submission_cannot_be_withdrawn(self):
        row = self.chart()[1]["submission"]
        self.submit(self.owner_client, {"action": "reject", "id": row["id"], "reason": "No"})
        status, payload = self.submit(
            self.charter_client, {"action": "withdraw", "id": row["id"]}
        )
        self.assertEqual(status, 400)
        self.assertIn("already been ruled on", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 1)


class RailTests(SubmissionTestCase):
    """Reading the rail: public, bounded, filterable, and honest about what a viewer may do."""

    def test_an_anonymous_reader_may_read_the_rail(self):
        self.chart()
        status, listing = self.rail(self.anon_client)
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["items"]), 1)
        # D39 changed the one flag here: charting is open to an anonymous reader, who charts as
        # the board's Audience seat — while `signed_in` still answers what it always did.
        self.assertTrue(listing["can_submit"])
        self.assertFalse(listing["signed_in"])
        self.assertFalse(listing["is_participant"])

    def test_the_rail_is_newest_first_and_carries_the_node_it_is_about(self):
        self.chart()
        second = HexTile.objects.filter(session=self.session).exclude(pk=self.tile.pk).first()
        self.chart(title="A different node", q=second.q, r=second.r)
        listing = self.rail()[1]
        self.assertEqual([i["title"] for i in listing["items"]], ["A different node", "A collapsed gate window"])
        self.assertTrue(all(i["selector"] for i in listing["items"]))

    def test_the_rail_is_bounded_and_says_when_it_truncated(self):
        for index in range(3):
            tile = HexTile.objects.filter(session=self.session).exclude(pk=self.tile.pk)[index]
            self.chart(title=f"Idea {index}", q=tile.q, r=tile.r)
        with patch("spacemarches.hex_views.SUBMISSION_PAGE", 2):
            status, listing = self.rail()
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["items"]), 2)
        self.assertTrue(listing["truncated"])
        with patch("spacemarches.hex_views.SUBMISSION_PAGE", 200):
            self.assertFalse(self.rail()[1]["truncated"])

    def test_the_rail_can_be_narrowed_to_one_node_or_to_the_viewers_own(self):
        second = HexTile.objects.filter(session=self.session).exclude(pk=self.tile.pk).first()
        self.chart()
        self.chart(title="Elsewhere", q=second.q, r=second.r)
        url = f"{self.url('api_hex_submissions')}?q=0&r=0"
        listing = self.charter_client.get(url).json()
        self.assertEqual(len(listing["items"]), 1)
        self.assertEqual(listing["items"][0]["q"], 0)
        mine = self.charter_client.get(f"{self.url('api_hex_submissions')}?mine=1").json()
        self.assertEqual(len(mine["items"]), 2)
        theirs = self.other_client.get(f"{self.url('api_hex_submissions')}?mine=1").json()
        self.assertEqual(theirs["items"], [])

    def test_the_rail_says_what_each_viewer_may_do_with_a_row(self):
        row = self.chart()[1]["submission"]
        owner_row = self.rail(self.owner_client)[1]["items"][0]
        self.assertTrue(owner_row["can_resolve"])
        self.assertFalse(owner_row["can_withdraw"])
        charter_row = self.rail(self.charter_client)[1]["items"][0]
        self.assertFalse(charter_row["can_resolve"])
        self.assertTrue(charter_row["can_withdraw"])
        self.assertEqual(row["id"], charter_row["id"])

    def test_a_nonsense_board_code_is_a_404_not_an_empty_rail(self):
        url = reverse("spacemarches:api_hex_submissions", kwargs={"code": "ZZZZZZ"})
        self.assertEqual(self.charter_client.get(url).status_code, 404)
        posted = self.charter_client.post(
            url, data=json.dumps({"action": "submit"}), content_type="application/json"
        )
        self.assertEqual(posted.status_code, 404)

    def test_the_canvas_carries_the_rail_and_its_count(self):
        """The page a reader actually lands on: the rail is server-rendered, then hydrated."""
        self.chart()
        response = self.anon_client.get(
            reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code})
        )
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('id="hex-rail"', html)
        self.assertIn("1 open", html)
        # An anonymous reader is told how to take part rather than shown a dead form (D28).
        self.assertIn("Sign in", html)
        self.assertIn("documented_nodes", html)

    def test_a_body_that_is_not_json_is_refused_rather_than_a_500(self):
        response = self.charter_client.post(
            self.url("api_hex_submissions"), data="not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("JSON body", response.json()["error"])


class DiscordEvidenceTests(SubmissionTestCase):
    """The pure half of the bot's capture: one parser and one reader of a message, both testable."""

    def test_parse_message_link_reads_the_ids_out_of_a_canonical_link(self):
        parsed = hex_submission_service.parse_message_link(
            "https://discord.com/channels/111/222/333"
        )
        self.assertEqual(parsed, {"guild_id": "111", "channel_id": "222", "message_id": "333"})

    def test_parse_message_link_finds_the_link_inside_a_pasted_sentence(self):
        parsed = hex_submission_service.parse_message_link(
            "here it is <https://discord.com/channels/9/8/7> — my run"
        )
        self.assertEqual(parsed["message_id"], "7")

    def test_parse_message_link_returns_none_for_text_that_is_not_a_discord_link(self):
        self.assertIsNone(hex_submission_service.parse_message_link("https://example.com/1/2/3"))
        self.assertIsNone(hex_submission_service.parse_message_link("just some words"))

    def test_parse_message_link_returns_empty_for_a_discord_link_with_no_message(self):
        self.assertEqual(
            hex_submission_service.parse_message_link("https://discord.com/channels/111/222"), {}
        )

    def test_capture_from_message_reads_the_body_author_time_and_attachments(self):
        class _Author:
            display_name = "mira"

        class _Attachment:
            filename = "gate.png"
            url = "https://cdn.discordapp.com/x/gate.png"
            content_type = "image/png"

        class _Message:
            content = "The gate held — proof attached."
            author = _Author()
            created_at = datetime(2026, 12, 9, 22, 15, tzinfo=dt_timezone.utc)
            jump_url = "https://discord.com/channels/111/222/333"
            attachments = [_Attachment()]

        capture = hex_submission_service.capture_from_message(_Message())
        self.assertEqual(capture["captured_author"], "mira")
        self.assertEqual(capture["captured_at"], _Message.created_at)
        self.assertEqual(capture["captured_from"], "bot")
        self.assertIn("gate held", capture["captured_text"])
        self.assertEqual(capture["attachments"][0]["name"], "gate.png")
        self.assertTrue(capture["attachments"][0]["is_image"])
        # The link is kept as a link: nothing is downloaded or stored (Q34).
        self.assertNotIn("file", capture["attachments"][0])

    def test_a_capture_strips_markup_rather_than_storing_it(self):
        self.assertEqual(
            hex_submission_service.sanitize_capture("<b>bold</b> claim"), "bold claim"
        )


# ---------------------------------------------------------------------------
# D39 — the Audience: an anonymous reader may chart, and as whom
# ---------------------------------------------------------------------------


class AudienceChartingTests(SubmissionTestCase):
    """D39: the board's one **Audience** seat, and the one thing it may not do.

    The user's answers are the rule these pin: *"Anonymous, named a single seat 'Audience'"*, and
    *"logged-in users additionally get an option to suggest their own"*. The seat is asked for at the
    door **and** in the service, because the second is what an anonymous POST actually meets.
    """

    def seat(self):
        return self.session.participants.get(is_audience=True)

    def anon_chart(self, client=None, **overrides):
        payload = {
            "action": "submit",
            "kind": "chart",
            "q": self.tile.q,
            "r": self.tile.r,
            "item_id": self.item.id,
            "reason": "It reads empty from orbit.",
        }
        payload.update(overrides)
        return post_json(client or self.anon_client, self.url("api_hex_submissions"), payload)

    def another_node(self):
        return (
            HexTile.objects.filter(session=self.session)
            .exclude(pk=self.tile.pk)
            .order_by("q", "r")
            .first()
        )

    def test_an_anonymous_reader_may_chart_an_empty_node_and_charts_as_the_audience(self):
        self.assertFalse(self.session.participants.filter(is_audience=True).exists())
        status, payload = self.anon_chart()
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["kind"], "chart")
        seat = self.seat()
        self.assertEqual(seat.display_name, hex_service.AUDIENCE_DISPLAY_NAME)
        self.assertIsNone(seat.user_id, "the Audience seat has no account to be")
        self.assertEqual(HexTileSubmission.objects.get().participant_id, seat.id)

    def test_the_audience_is_one_seat_per_board_however_many_readers_chart(self):
        """A *seat*, not a visitor: two browsers chart as the same row, and the DB keeps it single."""
        node = self.another_node()
        self.anon_chart()
        status, _payload = self.anon_chart(Client(), q=node.q, r=node.r)
        self.assertEqual(status, 200)
        self.assertEqual(self.session.participants.filter(is_audience=True).count(), 1)
        self.assertEqual(HexTileSubmission.objects.count(), 2)
        self.assertEqual(
            set(HexTileSubmission.objects.values_list("participant_id", flat=True)),
            {self.seat().id},
        )

    def test_an_anonymous_reader_may_not_describe_a_chart_of_their_own(self):
        """The one difference an account makes (the user's answer) — refused by the service too."""
        status, payload = self.anon_chart(item_id=None, title="A door of my own", claimed_difficulty=3)
        self.assertEqual(status, 400)
        self.assertIn("Audience", payload["error"])
        self.assertFalse(HexTileSubmission.objects.exists())
        # The join still happened, exactly as it does for an account whose chart is refused: D28
        # makes submitting the act of joining, and the refusal is about the chart.
        self.assertTrue(self.session.participants.filter(is_audience=True).exists())

    def test_the_audience_cannot_document_a_mark_and_nothing_is_written(self):
        """Evidence is captured against a mark, and only an account may claim one."""
        status, _payload = self.submit(
            self.anon_client,
            {
                "action": "submit",
                "kind": "evidence",
                "q": self.tile.q,
                "r": self.tile.r,
                "link": "https://discord.com/channels/111/222/333",
                "captured_text": "I opened the gate at dawn.",
            },
        )
        self.assertEqual(status, 400)
        self.assertFalse(HexTileSubmission.objects.exists())

    def test_a_challenge_the_board_already_carries_may_not_be_charted(self):
        """D39: an item standing on a node is this board's content — charting it is asking to *move*."""
        node = self.another_node()
        HexTile.objects.filter(pk=node.pk).update(
            challenge_item=self.item, target_difficulty=self.item.difficulty
        )
        status, payload = self.anon_chart()
        self.assertEqual(status, 400)
        self.assertIn("already on this board", payload["error"])
        self.assertFalse(
            HexTileSubmission.objects.exists(), "a refused chart is not a record of anything"
        )

# ---------------------------------------------------------------------------
# D41 — how a board approves a chart
# ---------------------------------------------------------------------------


class ChartApprovalTests(SubmissionTestCase):
    """D41: *Custom* waits for the Storyteller; *All* writes the chart as it is submitted."""

    def set_approval(self, mode, client=None):
        return post_json(
            client or self.owner_client,
            self.url("api_hex_board_update"),
            {"action": "approval", "mode": mode},
        )

    def test_custom_is_the_default_and_a_chart_waits_for_the_storyteller(self):
        self.session.refresh_from_db()
        self.assertEqual(self.session.chart_approval, HexSession.CHART_APPROVAL_CUSTOM)
        status, payload = self.chart(item_id=self.item.id)
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["state"], HexTileSubmission.STATE_PROPOSED)
        self.assertIsNone(self.tile_from_db().challenge_item_id, "nothing is written while awaiting")

    def test_approve_all_writes_a_library_chart_to_the_node_as_it_is_submitted(self):
        status, _payload = self.set_approval(HexSession.CHART_APPROVAL_ALL)
        self.assertEqual(status, 200)
        status, payload = self.chart(item_id=self.item.id)
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["state"], HexTileSubmission.STATE_ACCEPTED)
        tile = self.tile_from_db()
        self.assertEqual(tile.challenge_item_id, self.item.id)
        self.assertEqual(tile.target_difficulty, self.item.difficulty, "the item's own tier")
        row = HexTileSubmission.objects.get()
        self.assertIsNone(row.resolved_by_id, "a board's rule is not a person")
        self.assertIn("board's rule", row.resolution_reason)
        self.assertIsNotNone(row.resolved_at)

    def test_approve_all_writes_a_chart_of_your_own_too(self):
        self.set_approval(HexSession.CHART_APPROVAL_ALL)
        status, payload = self.chart()
        self.assertEqual(status, 200)
        self.assertEqual(payload["submission"]["state"], HexTileSubmission.STATE_ACCEPTED)
        tile = self.tile_from_db()
        self.assertEqual(tile.custom_title, "A collapsed gate window")
        self.assertEqual(tile.target_difficulty, 3)
        self.assertIsNone(HexTileSubmission.objects.get().resolved_by_id)

    def test_a_pre_approved_chart_is_written_once_and_the_node_then_has_content(self):
        self.set_approval(HexSession.CHART_APPROVAL_ALL)
        self.chart(item_id=self.item.id)
        status, payload = self.chart(client=self.other_client, item_id=self.item.id)
        self.assertEqual(status, 400)
        self.assertIn("already has content", payload["error"])
        self.assertEqual(HexTileSubmission.objects.count(), 1)
        self.assertEqual(HexTile.objects.filter(session=self.session, challenge_item=self.item).count(), 1)

    def test_only_the_boards_storyteller_may_set_the_approval_mode(self):
        status, _payload = self.set_approval(HexSession.CHART_APPROVAL_ALL, client=self.charter_client)
        self.assertEqual(status, 403)
        self.session.refresh_from_db()
        self.assertEqual(self.session.chart_approval, HexSession.CHART_APPROVAL_CUSTOM)

    def test_staff_may_set_the_approval_mode_as_a_fourth_way_to_hold_authority(self):
        """D42: staff holds Storyteller authority on every board, and this is one of its writes."""
        staff = User.objects.create_user(username="steward-staff", password="pw", is_staff=True)
        status, _payload = self.set_approval(HexSession.CHART_APPROVAL_ALL, client=self.client_for(staff))
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.chart_approval, HexSession.CHART_APPROVAL_ALL)

    def test_a_mode_the_field_does_not_offer_is_refused(self):
        """The reputation mode is named in the ask and deliberately not in the field (D41)."""
        status, payload = self.set_approval("rep_approval")
        self.assertEqual(status, 400)
        self.assertIn("Approval must be one of", payload["error"])
        self.session.refresh_from_db()
        self.assertEqual(self.session.chart_approval, HexSession.CHART_APPROVAL_CUSTOM)

    def test_an_anonymous_storyteller_may_rule_and_the_ruling_records_no_account(self):
        """The session grant is one of the four ways to hold authority — and it has no account.

        Found by reading `resolve_submission` against its own promise while splitting the accept
        path: `resolved_by = request.user` is `AnonymousUser` for a board built while signed out,
        which the FK rejects with a `ValueError` — a 500 where a ruling should be.
        """
        anonymous_storyteller = Client()
        granted = anonymous_storyteller.session
        granted[hex_access.SESSION_KEY] = [self.session.code]
        granted.save()

        self.chart(item_id=self.item.id)
        row = HexTileSubmission.objects.get()
        status, _payload = post_json(
            anonymous_storyteller,
            self.url("api_hex_submissions"),
            {"action": "accept", "id": row.id, "reason": "Took it on the merits."},
        )
        self.assertEqual(status, 200)
        row.refresh_from_db()
        self.assertEqual(row.state, HexTileSubmission.STATE_ACCEPTED)
        self.assertIsNone(row.resolved_by_id)
        self.assertEqual(row.resolution_reason, "Took it on the merits.")
        self.assertEqual(self.tile_from_db().challenge_item_id, self.item.id)

    def test_the_rail_wording_for_a_ruling_is_decided_by_the_server(self):
        """Three answers in one field, and the third is why the server decides it (D41).

        A chart a board's rule approved has **no ruler**, exactly as an evidence row has none — and
        the page cannot tell them apart by looking. Told wrongly, "Confirmed by the player" would
        say a person confirmed something a rule did.
        """
        # (a) the Storyteller rules on a chart.
        self.chart(item_id=self.item.id)
        row = HexTileSubmission.objects.get()
        status, _payload = post_json(
            self.owner_client, self.url("api_hex_submissions"), {"action": "accept", "id": row.id}
        )
        self.assertEqual(status, 200)
        listing = self.rail(self.charter_client)[1]
        self.assertEqual(listing["items"][0]["resolution"]["by_label"], "Ruled by owner")

        # (b) evidence is confirmed as it is written, by the player themselves (D31).
        self.mark()
        self.evidence()
        listing = self.rail(self.charter_client)[1]
        evidence = next(it for it in listing["items"] if it["kind"] == "evidence")
        self.assertEqual(evidence["resolution"]["by_label"], "Confirmed by the player")

        # (c) the board's rule approves a chart, and no person is named for it.
        fresh = make_item(self.category, "auto-item", 2, 2, "Auto item")
        self.set_approval(HexSession.CHART_APPROVAL_ALL)
        other = HexTile.objects.filter(session=self.session).exclude(pk=self.tile.pk).first()
        status, payload = self.submit(
            self.charter_client,
            {"action": "submit", "kind": "chart", "q": other.q, "r": other.r, "item_id": fresh.id},
        )
        self.assertEqual(status, 200, payload)
        listing = self.rail(self.charter_client)[1]
        auto = next(it for it in listing["items"] if it["id"] == payload["submission"]["id"])
        self.assertEqual(auto["resolution"]["by_label"], "Approved by this board's rule")
        self.assertIsNone(auto["resolution"]["by"], "a rule is not a person")

