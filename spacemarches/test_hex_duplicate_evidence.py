"""Duplication, phases 1 and 2: identity refuses, similarity only reports (D64).

The user's ruling was three phases — *"1. Matching URL/message id 2. Matching algorithm that provides a
'% matching existing evidence' 3. ST 'this is duplicate' evaluator/selector that allows review of user
submissions"* — and this file covers the first two. **Phase 3 is deliberately not here**: it is a reason
on the existing approve/deny, and it is a separate slice because it changes the model and the rail.

The two phases are opposite kinds of answer, and most of these pins exist to keep them from being
confused for one another:

* **Phase 1 refuses.** The same message is the same act; no amount of re-submission makes it two pieces
  of evidence. Refused in the service, on both evidence-bearing doors, in one sentence.
* **Phase 2 never refuses.** A percentage is for a person to weigh. `test_a_perfect_match_is_reported_
  and_still_allowed` is the pin that says so, and it is the pin this slice most needs — a future reader
  "tightening" the percentage into a refusal would fail it and have to argue with the ruling.

**A bare paste has no identity, and that is the user's own rule**, recorded when D62 was first
described: what makes two evidences the same is *"`message_id` for a link, **nothing** for a paste"*.
`test_a_bare_paste_can_be_filed_twice` pins it, because it is exactly the kind of rule that looks like
a bug to someone who did not write it down.
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import RequestFactory, TestCase

from spacemarches.hex_views import api_hex_submissions
from spacemarches.models import HexParticipant, HexTile, HexTileSubmission
from spacemarches.services import hex_duplicate_service, hex_engine, hex_submission_service

User = get_user_model()

FIRST_LINK = "https://discord.com/channels/111/222/333"
SECOND_LINK = "https://discord.com/channels/111/222/444"
CHANNEL_LINK = "https://discord.com/channels/111/222"  # a Discord link with no message id in it
OTHER_TILE_LINK = "https://discord.com/channels/111/222/555"

QUOTE = "We ran the survey on the north ridge and the readings held all night."
LONGER = (
    "Before we ran the survey on the north ridge the sky was clear and we were cold, and afterwards "
    "we walked back down to the hut; we ran the survey on the north ridge and the readings held all "
    "night."
)
PARAPHRASE = "The north ridge survey was run by us and every reading stayed steady overnight."
UNRELATED = "The kitchen tap is still dripping and the landlord has not answered his phone."


class DuplicationFixture(TestCase):
    """One `goals_map` board, radius 3: the centre open, one participant who has marked it."""

    def setUp(self):
        # The API throttle counts requests in the process cache, which outlives a test: a
        # full serial run spends the budget and this POST meets the 429 page instead of
        # JSON (see test_hex_submission.ThrottleBudgetTests).
        cache.clear()
        self.owner = User.objects.create_user(username="owner", password="pw", is_staff=True)
        self.player = User.objects.create_user(username="player", password="pw")
        self.other = User.objects.create_user(username="other", password="pw")
        self.session = hex_engine.create_hex_session(
            mode="goals_map", grid_radius=3, created_by=self.owner, title="Duplication"
        )
        self.participant = HexParticipant.objects.create(
            session=self.session, display_name="A-Wiz", user=self.player
        )
        self.rival = HexParticipant.objects.create(
            session=self.session, display_name="Rival", user=self.other
        )
        self.centre = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertEqual(self.centre.state, "open", "the fixture's premise moved")
        hex_engine.claim_or_knockout_tile(self.session, self.participant, 0, 0)

    # -------- helpers --------

    def repeatable(self, tile=None):
        tile = tile or self.centre
        tile.is_repeatable = True
        tile.save(update_fields=["is_repeatable"])
        return tile

    def document(self, *, link="", captured_text="", participant=None, tile=None):
        return hex_submission_service.submit_evidence(
            self.session,
            participant or self.participant,
            tile or self.centre,
            link=link,
            captured_text=captured_text,
        )

    def frontier_tile(self):
        """The first ring, opened by the centre's mark: open, on the frontier, and therefore a node
        anyone may *suggest* on — which is the only door two members can both come through."""
        tile = (
            HexTile.objects.filter(session=self.session, state="open")
            .exclude(pk=self.centre.pk)
            .first()
        )
        self.assertIsNotNone(tile, "marking the centre should have opened its ring")
        return tile

    def suggest(self, *, link="", captured_text="", participant=None, tile=None):
        """A suggestion is evidence too (D61: it is a chart that *must* carry evidence), so it takes
        the percentage — and it is the way a second member's evidence reaches one node, since evidence
        proper requires a mark and a node is one member's mark."""
        return hex_submission_service.submit_suggestion(
            self.session,
            participant or self.participant,
            tile or self.frontier_tile(),
            # A suggestion is a chart *plus* evidence, so it carries a chart's answers too: a title and
            # a claimed tier. Both are refused before the evidence is looked at.
            title="Something is here",
            claimed_difficulty=1,
            link=link,
            captured_text=captured_text,
        )

    def evidence_rows(self, tile=None):
        return HexTileSubmission.objects.filter(
            tile=tile or self.centre, kind=HexTileSubmission.KIND_EVIDENCE
        ).count()

    def storyteller(self):
        request = RequestFactory().post("/")
        request.user = self.owner
        return request

    def rail(self):
        # Reading the rail is public — the request only needs the two attributes the view touches, and
        # a request with no `session` is not "anonymous", it is a broken fixture (the view reads
        # `hex_access`'s granted verbs out of it).
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        request.session = {}
        response = api_hex_submissions(request, self.session.code)
        return {item["id"]: item for item in json.loads(response.content)["items"]}


class DuplicateIdentityTests(DuplicationFixture):
    """Phase 1: the same message is not a second submission."""

    def test_the_same_message_filed_twice_is_refused(self):
        self.repeatable()
        first = self.document(link=FIRST_LINK)
        with self.assertRaisesMessage(
            hex_submission_service.HexEditRefused, "same message"
        ):
            self.document(link=FIRST_LINK)
        self.assertEqual(self.evidence_rows(), 1)
        self.assertEqual(first.state, HexTileSubmission.STATE_ACCEPTED)

    def test_a_different_message_is_a_second_attempt(self):
        """The control for the pin above: the refusal is about the *message*, not about repeating."""
        self.repeatable()
        self.document(link=FIRST_LINK)
        self.document(link=SECOND_LINK)
        self.assertEqual(self.evidence_rows(), 2)

    def test_a_bare_paste_can_be_filed_twice(self):
        """**The user's own rule, and it looks like a bug if you have not read it.** What makes two
        evidences the same is `message_id` for a link and *nothing* for a paste — so two identical
        pastes are two submissions as far as identity goes, and the percentage is what notices them."""
        self.repeatable()
        self.document(captured_text=QUOTE)
        self.document(captured_text=QUOTE)
        self.assertEqual(self.evidence_rows(), 2)

    def test_a_refused_message_may_be_re_filed_and_the_percentage_notices_it(self):
        """**A refusal does not take the message with it — and I built this the other way first.**

        The check counted refused rows, on the argument that the message is still that message however
        the ruling went. Two pre-existing pins (`test_a_rejected_evidence_row_may_be_submitted_again`,
        `test_a_rejected_suggestion_may_be_made_again`) failed the moment it ran against the suite, and
        they were right for a reason the argument missed: **a rejection asks for the evidence again,
        done properly.** A Storyteller who refuses a bare link because the words were never archived
        is not saying "never file this message", he is saying "file it with the words" — and that
        retry is the same message. Refusing it would have made the commonest recovery in the rail
        impossible.

        So what notices a re-filed duplicate is phase 2, which is what a refusal *should* leave behind:
        a fact a person reads rather than a wall. The new row is measured against the very row that was
        refused, and it says 100%.
        """
        self.repeatable()
        first = self.document(link=FIRST_LINK)
        hex_submission_service.resolve_submission(
            self.storyteller(), first, accept=False, reason="not evidence"
        )
        first.refresh_from_db()
        self.assertEqual(first.state, HexTileSubmission.STATE_REJECTED)

        second = self.document(link=FIRST_LINK)
        self.assertEqual(self.evidence_rows(), 2)
        reported = self.rail()[second.id]["similarity"]
        self.assertEqual(reported["percent"], 100)
        self.assertEqual(reported["of"]["id"], first.id)
        self.assertTrue(reported["of"]["same_author"])

    def test_another_members_identical_link_is_not_your_duplicate(self):
        """Identity is asked of **you and your node**: two members citing one message are two acts, and
        noticing them is phase 2 — read by a person — rather than this check.

        **Only the suggestion door can show this, and that is the finding.** Evidence documents your
        own mark and a node carries one mark, so two members cannot both document one node at all; a
        suggestion is the door they *can* both come through (D61), which makes it exactly the case
        where a duplicated proof between people is possible — and the one phase 1 deliberately cannot
        see."""
        node = self.frontier_tile()
        self.suggest(link=FIRST_LINK, participant=self.participant, tile=node)
        self.suggest(link=FIRST_LINK, participant=self.rival, tile=node)
        self.assertEqual(
            HexTileSubmission.objects.filter(tile=node).count(),
            2,
            "the second member's identical link should not have been refused",
        )
        # The rule itself, asked directly: one node, one identity, two members — and each of them is
        # answered with **their own** row. That is the whole scope in one assertion: the question is
        # asked of a filer, not of the node.
        mine = hex_duplicate_service.same_act(
            node, self.participant, message_id="333", link=FIRST_LINK
        )
        theirs = hex_duplicate_service.same_act(
            node, self.rival, message_id="333", link=FIRST_LINK
        )
        self.assertIsNotNone(mine)
        self.assertIsNotNone(theirs)
        self.assertNotEqual(mine.pk, theirs.pk)
        self.assertEqual((mine.participant_id, theirs.participant_id),
                         (self.participant.id, self.rival.id))

    def test_a_link_with_no_readable_message_id_falls_back_to_the_link(self):
        """`parse_message_link` returns `{}` for a Discord link it cannot read a message id out of. That
        is weaker than an id — two links can point at one message — but a link filed twice is at least
        filed twice, so it still has an identity."""
        self.repeatable()
        self.document(link=CHANNEL_LINK)
        with self.assertRaises(hex_submission_service.HexEditRefused):
            self.document(link=CHANNEL_LINK)


class DuplicateSimilarityTests(TestCase):
    """Phase 2's algorithm, asserted against **itself** rather than against hand-picked numbers.

    Every pin here is relative (this is closer than that) or absolute only where the answer is forced
    (identical text is 100). A test that asserts `62 == 62` would pin the character counts of two
    strings and call it a rule.
    """

    def percent(self, a, b):
        return hex_duplicate_service.similarity_percent(a, b)

    def test_identical_text_scores_one_hundred(self):
        self.assertEqual(self.percent(QUOTE, QUOTE), 100)

    def test_case_and_punctuation_do_not_change_the_answer(self):
        """Reposted with different markdown is the same words, which is the whole reason `normalise`
        exists."""
        self.assertEqual(self.percent(QUOTE, "WE RAN THE SURVEY, on the north ridge! ...and the "
                                            "readings held all night"), 100)

    def test_a_quote_inside_a_longer_quote_scores_high_but_is_not_a_hundred(self):
        """The documented limit, pinned so nobody has to rediscover it: the comparison is character
        runs, so a long quote that *contains* a short one is not "the same text" to it."""
        percent = self.percent(QUOTE, LONGER)
        self.assertGreater(percent, 50)
        self.assertLess(percent, 100)

    def test_a_containing_quote_can_score_below_a_paraphrase(self):
        """**Measured, and not what I assumed.** I expected containment to be a lower bound — a quote
        that *holds* another quote must surely score above one that merely says the same thing. It does
        not: `QUOTE` against `LONGER` is 52 and against `PARAPHRASE` is 55, because `difflib` divides by
        the length of the longer string and charges the extra words as disagreement. Recorded here
        rather than tuned away, because it is the sharpest statement of why no rule may read this
        number — the score does not even order two cases the way a reader would."""
        containing = self.percent(QUOTE, LONGER)
        paraphrase = self.percent(QUOTE, PARAPHRASE)
        self.assertGreater(containing, 50)
        self.assertGreater(paraphrase, 50)
        self.assertLess(containing, 100)
        self.assertLess(paraphrase, 100)

    def test_unrelated_text_scores_below_both(self):
        unrelated = self.percent(QUOTE, UNRELATED)
        self.assertLess(unrelated, self.percent(QUOTE, PARAPHRASE))
        self.assertLess(unrelated, self.percent(QUOTE, LONGER))

    def test_an_identical_link_is_one_hundred_with_no_text_at_all(self):
        """A bare link is evidence (Q22 reversed), so two filers of one message with nothing captured
        still have something to compare — and it is the *same* identity phase 1 uses, so the two phases
        cannot disagree about what one message is."""
        self.assertEqual(
            hex_duplicate_service.similarity_percent(
                "", "", a_link=FIRST_LINK, b_link=FIRST_LINK.rstrip("/")
            ),
            100,
        )

    def test_two_different_links_with_no_text_have_nothing_to_compare(self):
        self.assertEqual(
            hex_duplicate_service.similarity_percent(
                "", "", a_link=FIRST_LINK, b_link=SECOND_LINK
            ),
            0,
        )

    def test_a_paste_has_no_identity_and_a_link_does(self):
        self.assertIsNone(hex_duplicate_service.identity_of())
        self.assertEqual(
            hex_duplicate_service.identity_of(link=FIRST_LINK), f"link:{FIRST_LINK.lower()}"
        )
        self.assertEqual(
            hex_duplicate_service.identity_of(message_id="333"), "message:333"
        )


class DuplicateReportingTests(DuplicationFixture):
    """Phase 2's other half: what the rail says, and what it refuses to do about it."""

    def test_a_perfect_match_is_reported_and_still_allowed(self):
        """**The pin this slice most needs.** Two different messages carrying the same words score
        100% — and both rows are written, because the number is for a Storyteller to read and not for
        the server to act on (phase 3 is where a person rules)."""
        self.repeatable()
        self.document(link=FIRST_LINK, captured_text=QUOTE)
        second = self.document(link=SECOND_LINK, captured_text=QUOTE)
        self.assertEqual(self.evidence_rows(), 2)
        reported = self.rail()[second.id]["similarity"]
        self.assertEqual(reported["percent"], 100)
        self.assertTrue(reported["of"]["same_author"])

    def test_the_rail_names_the_nearest_row_and_says_whose_it_is(self):
        """Two **different members** on one node — which only a suggestion can do, since evidence
        proper documents your own mark and a node carries one mark. That is not a gap in the test: it
        is where a duplicated proof actually matters, and phase 1 cannot see it (it is asked per
        participant), so the percentage is all a Storyteller gets."""
        node = self.frontier_tile()
        rival_row = self.suggest(captured_text=QUOTE, participant=self.rival, tile=node)
        hex_engine.claim_or_knockout_tile(self.session, self.participant, node.q, node.r)
        self.document(captured_text=PARAPHRASE, tile=node)
        reported = self.rail()[rival_row.id]["similarity"]
        self.assertEqual(reported["of"]["by"], "A-Wiz")
        self.assertFalse(reported["of"]["same_author"])
        self.assertGreater(reported["percent"], 0)
        self.assertLess(reported["percent"], 100)

    def test_evidence_on_another_node_is_not_compared(self):
        """Scoped to the **node**: each node's evidence stands on its own, and a Storyteller reviews a
        node. Compared against the whole board, every node's evidence would read as a near-match to
        every other node's."""
        self.repeatable()
        neighbour = self.frontier_tile()
        hex_engine.claim_or_knockout_tile(self.session, self.participant, neighbour.q, neighbour.r)
        self.document(link=FIRST_LINK, captured_text=QUOTE)
        elsewhere = self.document(
            link=OTHER_TILE_LINK, captured_text=QUOTE, tile=neighbour
        )
        self.assertIsNone(self.rail()[elsewhere.id]["similarity"])

    def test_a_chart_carries_no_percentage(self):
        """Duplication is about *evidence*. Two people charting one node the same way is not a
        repeated act — it is the same judgement, which is what a rating is for."""
        self.assertNotIn(
            HexTileSubmission.KIND_CHART, hex_duplicate_service.EVIDENCE_KINDS
        )


class BothDoorsAskTheSameQuestionTests(TestCase):
    """The rule, pinned as a rule: which doors ask, and about which kinds."""

    def test_both_evidence_doors_ask_the_duplicate_question(self):
        """A suggestion is a chart that must carry evidence (D61), so it can be a duplicated act in
        exactly the same way. Two doors, one sentence — and if a third door ever grows, this fails
        and the writer has to decide rather than forget."""
        import inspect

        source = inspect.getsource(hex_submission_service)
        for name in ("submit_evidence", "submit_suggestion"):
            body = inspect.getsource(getattr(hex_submission_service, name))
            self.assertIn("same_act(", body, f"{name} stopped asking about duplication")
        self.assertNotIn("same_act(", inspect.getsource(hex_submission_service.submit_chart))
        self.assertIn("same_act(", source)

    def test_the_evidence_kinds_are_evidence_and_suggestion(self):
        self.assertEqual(
            set(hex_duplicate_service.EVIDENCE_KINDS),
            {HexTileSubmission.KIND_EVIDENCE, HexTileSubmission.KIND_SUGGESTION},
        )
