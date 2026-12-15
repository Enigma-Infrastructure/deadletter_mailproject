"""Closing a situation: the commit, and what it refuses.

The model settles that a wrap is **a commit, not a special write**: each participant's durable
outcome goes through the sheet's own path (a revision and a change report), and the scene's meaning
becomes anchors on their rails. These tests hold that -- and hold the refusals, because a wrap that
half-applied would be worse than one that did not happen: everything is checked before anything is
written, and a refusal leaves the situation exactly as it was.
"""
from __future__ import annotations

from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DossierTimelineEvent,
    GeneratedCharacter,
    NarrativeCondition,
    Situation,
    SituationParticipant,
    TestRecord,
)
from spacemarches.services.clearance_service import character_rail_nodes
from spacemarches.services.sheet_history_service import sheet_history
from spacemarches.services.sheet_entry_service import live_document_of
from spacemarches.services.wrap_service import (
    ParticipantOutcome,
    WrapNotPermitted,
    WrapRefused,
    wrap_situation,
)

User = get_user_model()


class WrapTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_narrative_conditions", verbosity=0)

    def setUp(self):
        self.storyteller = User.objects.create_user(
            username="wrap-st", password="pw-wrap-12345", is_st=True
        )
        self.admin = User.objects.create_superuser(
            username="wrap-admin", password="pw-wrap-12345", email="wrap@example.com"
        )
        self.owner = User.objects.create_user(username="wrap-owner", password="pw-wrap-12345")
        self.stranger = User.objects.create_user(username="wrap-other", password="pw-wrap-12345")

        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker Hendrix")
        self.sheet = self.make_sheet("Ryker Hendrix", self.dossier, self.owner)
        self.other_dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Vex Anselm"
        )
        self.other_sheet = self.make_sheet("Vex Anselm", self.other_dossier, self.owner)

        self.situation = Situation.objects.create(
            kind=Situation.KIND_SIMULSPACE,
            title="Arecibo",
            clock_label="Day 3, 06:40 station time",
        )
        self.ryker = SituationParticipant.objects.create(
            situation=self.situation, character=self.sheet, label="Ryker", revealed=True
        )
        self.vex = SituationParticipant.objects.create(
            situation=self.situation, character=self.other_sheet, label="Vex", revealed=True
        )
        self.cat = SituationParticipant.objects.create(
            situation=self.situation, label="the station's cat"
        )

    def make_sheet(self, name, dossier, user):
        return GeneratedCharacter.objects.create(
            user=user,
            dossier=dossier,
            character_name=name,
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": f"i_{name.split()[0]}"}},
            summary={"character_name": name},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )

    def wrap(self, **kwargs):
        kwargs.setdefault("actor", self.storyteller)
        kwargs.setdefault("summary", "The ward came apart, and the cat watched.")
        kwargs.setdefault("occurred_on", date(2190, 4, 1))
        return wrap_situation(self.situation, **kwargs)

    def condition_of(self, character):
        return (live_document_of(character).get("state") or {}).get("condition")

    def state_anchors(self, character):
        """The anchors that name a state, asked for by the invariant rather than by a kind.

        Filtering on ``kind=KIND_EVENT`` was this helper agreeing with the bug: a node that names
        a save is a note on it, so a ``KIND_EVENT`` filter found the anchor only while the write
        path was writing the wrong kind. Whether the kind is right as well is asserted below.
        """
        return DossierTimelineEvent.objects.filter(character=character, revision__isnull=False)

    def debrief_anchors(self, character):
        return DossierTimelineEvent.objects.filter(
            character=character, kind=DossierTimelineEvent.KIND_DEBRIEF
        )


class CommitTests(WrapTestCase):
    def test_the_outcome_goes_to_the_sheet_through_its_own_path(self):
        self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled", note="Took a hit")])
        self.sheet.refresh_from_db()
        self.assertEqual(self.condition_of(self.sheet), "hobbled")
        rows = list(self.sheet.sheet_revisions.order_by("revision"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].revision, live_document_of(self.sheet)["revision"])
        # The commit is a normal save: the change report says what moved, in the diff's words.
        self.assertTrue(any("state" in str(change.get("path", "")) for change in rows[0].changes))

    def test_the_situation_is_wrapped_and_nothing_the_table_had_is_lost(self):
        self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled")])
        self.situation.refresh_from_db()
        self.assertTrue(self.situation.is_wrapped)
        # Wrapping is not deletion: the record of who was there and what happened survives.
        self.assertEqual(self.situation.title, "Arecibo")
        self.assertEqual(self.situation.clock_label, "Day 3, 06:40 station time")
        self.assertEqual(self.situation.participants.count(), 3)

    def test_a_participant_with_no_outcome_gets_no_revision_and_no_notice(self):
        self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled")])
        self.assertEqual(self.other_sheet.sheet_revisions.count(), 0)
        self.assertEqual(self.condition_of(self.other_sheet), None)
        # No "Condition:" anchor for a character nothing happened to: unscathed is a state, not
        # the absence of one, and a wrap must not fill a rail with notices that nothing happened.
        self.assertEqual(self.state_anchors(self.other_sheet).count(), 0)

    def test_the_scene_leaves_a_line_on_every_rail(self):
        report = self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled")])
        self.assertEqual(len(report["anchors"]), 2)
        for character in (self.sheet, self.other_sheet):
            anchor = self.debrief_anchors(character).get()
            self.assertEqual(anchor.title, "Arecibo")
            self.assertIn("The ward came apart", anchor.body)
            # The cast is named, so a reader who was not at the table can see who was in it.
            self.assertIn("the station's cat", anchor.body)
            self.assertEqual(anchor.occurred_on, date(2190, 4, 1))
            self.assertIsNone(anchor.revision)

    def test_the_condition_anchor_names_the_state_it_produced(self):
        """The two rows are one act, and the rail is where that has to show.

        A revision marker only means anything with its sheet, so the anchor carries the revision
        the change produced and the rail reads them together -- the same join a note written in the
        console gets.
        """
        self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled", note="Took a hit")])
        self.sheet.refresh_from_db()
        anchor = self.state_anchors(self.sheet).get()
        self.assertEqual(anchor.revision, live_document_of(self.sheet)["revision"])
        self.assertTrue(anchor.is_note_on_a_state)
        self.assertEqual(anchor.kind, DossierTimelineEvent.KIND_NOTE)

        request = RequestFactory().get("/")
        request.user = self.storyteller
        history = sheet_history(
            self.sheet, nodes=character_rail_nodes(self.sheet, request, self.storyteller)
        )
        states = [line for line in history["dated"] + history["undated"] if line.is_state]
        self.assertEqual(len(states), 1)
        self.assertEqual(states[0].note["title"], "Condition: Hobbled")
        self.assertIn("Took a hit", states[0].note["body_html"])
        # And because the wrap carries an authored date, the save lands in the fiction's order
        # rather than in the pile of saves nobody has written about.
        self.assertTrue(states[0].dated)
        self.assertIn(states[0], history["dated"])

    def test_the_report_says_what_was_written(self):
        report = self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled")])
        self.assertTrue(report["committed"])
        self.assertEqual(len(report["conditions"]), 1)
        self.assertEqual(report["conditions"][0]["condition"], "hobbled")
        self.assertEqual(report["conditions"][0]["participant"], self.ryker)

    def test_a_wrap_with_no_outcomes_at_all_still_closes_the_scene(self):
        report = self.wrap()
        self.assertFalse(report["committed"])
        self.situation.refresh_from_db()
        self.assertTrue(self.situation.is_wrapped)
        # The scene still happened, so its line is still on the rails.
        self.assertEqual(self.debrief_anchors(self.sheet).count(), 1)

    def test_an_occupied_situation_being_wrapped_again_is_refused(self):
        self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="hobbled")])
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="dead")])
        self.sheet.refresh_from_db()
        self.assertEqual(self.condition_of(self.sheet), "hobbled")
        self.assertEqual(self.sheet.sheet_revisions.count(), 1)

    def test_only_a_storyteller_may_close_a_situation(self):
        for actor in (self.owner, self.stranger, None):
            with self.assertRaises(WrapNotPermitted):
                wrap_situation(self.situation, actor=actor)
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)

    def test_an_admin_may_close_a_situation(self):
        wrap_situation(self.situation, actor=self.admin)
        self.situation.refresh_from_db()
        self.assertTrue(self.situation.is_wrapped)


class RefusalTests(WrapTestCase):
    def test_an_extra_cannot_be_given_a_durable_outcome(self):
        # An extra is a name, not a record: there is no sheet for a condition to land on, and
        # saying one happened would be inventing a write.
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(self.cat, condition="dead")])
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)

    def test_a_participant_from_another_situation_cannot_be_wrapped_here(self):
        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="The quiet ward")
        outsider = SituationParticipant.objects.create(situation=elsewhere, label="Someone")
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(outsider, condition="dead")])
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)

    def test_a_situational_condition_is_refused(self):
        # A chase ends with the chase; a sheet that could hold one would hold a scene as a fact.
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="chase_scene")])
        self.assertEqual(self.condition_of(self.sheet), None)

    def test_an_unknown_condition_is_refused(self):
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="not_a_condition")])

    def test_one_bad_row_means_the_good_ones_are_not_written_either(self):
        """Validation first, one transaction: a half-applied wrap is worse than none.

        The honest refusals are the point of this service, and a partial commit would leave the
        table unable to tell which of their characters the scene actually reached.
        """
        with self.assertRaises(WrapRefused):
            self.wrap(
                outcomes=[
                    ParticipantOutcome(self.ryker, condition="hobbled"),
                    ParticipantOutcome(self.cat, condition="dead"),
                ]
            )
        self.assertEqual(self.condition_of(self.sheet), None)
        self.assertEqual(self.sheet.sheet_revisions.count(), 0)
        self.assertEqual(DossierTimelineEvent.objects.count(), 0)
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)


class VocabularyTests(WrapTestCase):
    def test_the_wrap_offers_only_durable_conditions(self):
        # The service refuses a situational one; the vocabulary is what a surface must offer.
        self.assertTrue(
            NarrativeCondition.objects.filter(
                scope=NarrativeCondition.SCOPE_SITUATIONAL, is_active=True
            ).exists()
        )
        with self.assertRaises(WrapRefused):
            self.wrap(outcomes=[ParticipantOutcome(self.ryker, condition="planning")])


class WrapSurfaceTests(WrapTestCase):
    """The seat the commit is made from: who can reach the button, and what a refusal leaves."""

    def setUp(self):
        super().setUp()
        self.url = reverse("spacemarches:situation_detail", kwargs={"pk": self.situation.pk})
        self.player = User.objects.create_user(username="wrap-player", password="pw-wrap-12345")
        self.player_dossier = CharacterDossier.objects.create(
            user=self.player, character_name="Juno"
        )
        self.player_sheet = self.make_sheet("Juno", self.player_dossier, self.player)
        SituationParticipant.objects.create(
            situation=self.situation, character=self.player_sheet, label="Juno", revealed=True
        )

    def test_the_storyteller_is_offered_the_wrap(self):
        self.client.force_login(self.storyteller)
        html = self.client.get(self.url).content.decode()
        self.assertIn("Close the situation", html)
        self.assertIn("Wrap the situation", html)
        self.assertIn("hobbled", html)

    def test_a_player_in_the_scene_is_not_offered_the_wrap(self):
        self.client.force_login(self.player)
        html = self.client.get(self.url).content.decode()
        self.assertIn("Your part in it", html)
        self.assertNotIn("Wrap the situation", html)
        self.assertNotIn("Close the situation", html)

    def test_a_player_posting_the_wrap_is_refused_and_nothing_moves(self):
        self.client.force_login(self.player)
        response = self.client.post(
            self.url,
            {"action": "wrap", f"outcome-{self.ryker.pk}": "dead", "summary": "no"},
        )
        self.assertEqual(response.status_code, 404)
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)
        self.assertEqual(self.condition_of(self.sheet), None)

    def test_a_wrap_from_the_page_commits_and_redirects(self):
        self.client.force_login(self.storyteller)
        response = self.client.post(
            self.url,
            {
                "action": "wrap",
                f"outcome-{self.ryker.pk}": "hobbled",
                "summary": "The ward came apart.",
                "occurred_on": "2190-04-01",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.situation.refresh_from_db()
        self.assertTrue(self.situation.is_wrapped)
        self.sheet.refresh_from_db()
        self.assertEqual(self.condition_of(self.sheet), "hobbled")
        self.assertContains(response, "Wrapped")
        # The panel is replaced by the fact, so the same commit cannot be posted twice by accident.
        self.assertNotIn("Wrap the situation", response.content.decode())

    def test_a_date_that_is_not_a_date_refuses_the_wrap(self):
        self.client.force_login(self.storyteller)
        response = self.client.post(
            self.url,
            {
                "action": "wrap",
                f"outcome-{self.ryker.pk}": "hobbled",
                "occurred_on": "sometime",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is not a date")
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)
        self.assertEqual(self.condition_of(self.sheet), None)
        self.assertEqual(DossierTimelineEvent.objects.count(), 0)

    def test_a_refused_wrap_hands_back_what_was_chosen(self):
        """A refusal must not make the table re-pick the whole form to fix a typo in the date."""
        self.client.force_login(self.storyteller)
        response = self.client.post(
            self.url,
            {
                "action": "wrap",
                f"outcome-{self.ryker.pk}": "hobbled",
                "summary": "The ward came apart.",
                "occurred_on": "sometime",
            },
        )
        html = response.content.decode()
        self.assertContains(response, "is not a date")
        self.assertIn('value="hobbled" selected', html)
        self.assertIn("The ward came apart.", html)
        self.assertIn('value="sometime"', html)
        # Exactly one participant is still holding that choice: the other rows offer the same
        # condition and must not be shown as picked.
        self.assertEqual(html.count('value="hobbled" selected'), 1)

    def test_a_refused_wrap_never_falls_through_into_rolling(self):
        """The two acts this page posts are exclusive, and a refusal is not a roll.

        They were not, once: a refused wrap fell through to the roller and read the same body as a
        roll, so a bad date in a wrap form could have written a test nobody asked for.
        """
        self.client.force_login(self.storyteller)
        response = self.client.post(
            self.url,
            {
                "action": "wrap",
                f"outcome-{self.ryker.pk}": "hobbled",
                "occurred_on": "sometime",
                # A perfectly good roll, sitting in the same body.
                "test_type": TestRecord.TEST_TYPE_SKILL,
                "base_points": "60",
                "label": "force the airlock",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(TestRecord.objects.count(), 0)
        self.assertEqual(self.sheet.sheet_revisions.count(), 0)
        self.assertContains(response, "is not a date")

    def test_a_blank_date_leaves_the_line_undated(self):
        self.client.force_login(self.storyteller)
        self.client.post(self.url, {"action": "wrap", f"outcome-{self.ryker.pk}": "hobbled"})
        anchor = self.debrief_anchors(self.sheet).get()
        self.assertIsNone(anchor.occurred_on)

    def test_wrapping_a_scene_whose_participant_left_takes_the_cast_as_written(self):
        # The label is stored rather than read through the character, so a scene keeps the words it
        # was written with; the wrap's body is built from those, not from today's sheet names.
        self.client.force_login(self.storyteller)
        self.client.post(self.url, {"action": "wrap", "summary": "Done."})
        self.assertIn("the station's cat", self.debrief_anchors(self.sheet).get().body)


class DuplicateOutcomeTests(WrapTestCase):
    """A wrap commits once per participant, and says so rather than writing a second state."""

    def test_two_outcomes_for_one_participant_are_refused(self):
        with self.assertRaises(WrapRefused) as caught:
            self.wrap(
                outcomes=[
                    ParticipantOutcome(self.ryker, condition="hobbled"),
                    ParticipantOutcome(self.ryker, condition="hobbled"),
                ]
            )
        # The refusal is about the duplicate, not about failing to find the participant: a test
        # that would pass either way would be pinning the wrong thing.
        self.assertIn("once per participant", str(caught.exception))
        self.assertEqual(self.sheet.sheet_revisions.count(), 0)
        self.situation.refresh_from_db()
        self.assertFalse(self.situation.is_wrapped)

    def test_the_same_participant_by_pk_is_the_same_participant(self):
        # The service re-reads the row, so a caller cannot evade the check by passing the number.
        sand = ParticipantOutcome(self.ryker, condition="hobbled", note="first")
        again = ParticipantOutcome(self.ryker.pk, condition="dead", note="second")
        with self.assertRaises(WrapRefused) as caught:
            self.wrap(outcomes=[sand, again])
        self.assertIn("once per participant", str(caught.exception))
        self.assertEqual(self.sheet.sheet_revisions.count(), 0)
