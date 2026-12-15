"""The sheet's durable state: one condition, and the rules for moving it.

A character is in exactly one durable condition at a time -- unscathed, hobbled,
captured, dead -- and it is the coarse state that survives a session, as against the
fine-grained state of play that belongs to the scenario it happened in. These tests pin
the vocabulary's shape, who may move a condition, what a change leaves behind (a revision
and, where there is a rail to hang it on, an anchor), and what a reader is owed versus
what stays at the table.
"""
from __future__ import annotations

from datetime import date

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    Sheet,
    DossierTimelineEvent,
    GeneratedCharacter,
    NarrativeCondition,
    SheetRevision,
)
from spacemarches.services.sheet_entry_service import live_document_of, marker_of
from spacemarches.services.condition_service import (
    DEFAULT_CONDITION_SLUG,
    ConditionNotAvailable,
    ConditionNotEditable,
    character_state,
    condition_vocabulary,
    set_condition,
    situational_conditions,
)

User = get_user_model()


def seed():
    call_command("seed_narrative_conditions", verbosity=0)


class ConditionSeedModeTests(TestCase):
    """`--create-only` is the additive form of the seed: the one a routine deploy may run."""

    def test_create_only_leaves_an_edited_condition_alone(self):
        seed()
        condition = NarrativeCondition.objects.get(slug=DEFAULT_CONDITION_SLUG)
        condition.name = "Hand-edited name"
        condition.save()

        call_command("seed_narrative_conditions", "--create-only", verbosity=0)

        condition.refresh_from_db()
        self.assertEqual(condition.name, "Hand-edited name")

    def test_create_only_still_fills_a_gap(self):
        seed()
        NarrativeCondition.objects.get(slug=DEFAULT_CONDITION_SLUG).delete()

        call_command("seed_narrative_conditions", "--create-only", verbosity=0)

        self.assertTrue(
            NarrativeCondition.objects.filter(slug=DEFAULT_CONDITION_SLUG).exists()
        )

    def test_create_only_and_prune_are_refused_together(self):
        # "Touch nothing that exists" and "deactivate what the list dropped" are opposites.
        with self.assertRaises(CommandError):
            call_command("seed_narrative_conditions", "--create-only", "--prune", verbosity=0)


class ConditionVocabularyTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed()

    def setUp(self):
        self.owner = User.objects.create_user(username="cond-owner", password="pw-cond-12345")
        self.stranger = User.objects.create_user(username="cond-stranger", password="pw-cond-12345")
        self.storyteller = User.objects.create_user(
            username="cond-st", password="pw-cond-12345", is_st=True
        )
        self.anonymous_editor = None
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker Hendrix")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Ryker", "flexPoints": 2}},
            summary={"character_name": "Ryker Hendrix", "concept": "Async infiltrator"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.api = reverse("spacemarches:api_character_sheet", kwargs={"pk": self.sheet.pk})


class ConditionVocabularyTests(ConditionVocabularyTestCase):
    def test_the_seed_is_idempotent(self):
        before = NarrativeCondition.objects.count()
        seed()
        self.assertEqual(NarrativeCondition.objects.count(), before)

    def test_unscathed_is_a_durable_default(self):
        default = NarrativeCondition.objects.get(slug=DEFAULT_CONDITION_SLUG)
        self.assertEqual(default.scope, NarrativeCondition.SCOPE_DURABLE)
        self.assertFalse(default.is_terminal)

    def test_the_two_scopes_are_kept_apart(self):
        durable = set(
            NarrativeCondition.objects.filter(
                scope=NarrativeCondition.SCOPE_DURABLE
            ).values_list("slug", flat=True)
        )
        situational = set(situational_conditions().values_list("slug", flat=True))
        self.assertFalse(durable & situational)
        self.assertIn("hobbled", durable)
        self.assertIn("chase_scene", situational)

    def test_the_vocabulary_offers_both_scopes(self):
        vocabulary = condition_vocabulary()
        self.assertTrue(vocabulary["durable"])
        self.assertTrue(vocabulary["situational"])
        self.assertEqual(
            {row["slug"] for row in vocabulary["durable"]} & {"chase_scene"}, set()
        )

    def test_pruning_deactivates_without_deleting(self):
        ghost = NarrativeCondition.objects.create(slug="ghost", name="Ghost", is_active=True)
        call_command("seed_narrative_conditions", prune=True, verbosity=0)
        ghost.refresh_from_db()
        self.assertFalse(ghost.is_active)
        self.assertTrue(NarrativeCondition.objects.filter(slug="ghost").exists())


class CharacterConditionTests(ConditionVocabularyTestCase):
    def test_a_sheet_says_nothing_and_is_unscathed(self):
        state = character_state(self.sheet)
        self.assertEqual(state["condition"], DEFAULT_CONDITION_SLUG)
        self.assertTrue(state["is_default"])
        self.assertTrue(state["is_known"])
        self.assertEqual(state["name"], "Unscathed")
        self.assertEqual(live_document_of(self.sheet).get("state"), None)

    def test_the_owner_moves_the_condition(self):
        state, _ = set_condition(self.sheet, "hobbled", actor=self.owner, since="AF 12.4.7")
        self.sheet.refresh_from_db()
        self.assertEqual(state["condition"], "hobbled")
        self.assertEqual(live_document_of(self.sheet)["state"]["condition"], "hobbled")
        self.assertEqual(live_document_of(self.sheet)["state"]["since"], "AF 12.4.7")

    def test_a_storyteller_may_move_it_too(self):
        set_condition(self.sheet, "captured", actor=self.storyteller, reason="Taken at the TQZ")
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["state"]["condition"], "captured")

    def test_a_stranger_may_not(self):
        with self.assertRaises(ConditionNotEditable):
            set_condition(self.sheet, "dead", actor=self.stranger)
        self.sheet.refresh_from_db()
        self.assertNotIn("state", live_document_of(self.sheet))
        self.assertEqual(SheetRevision.objects.count(), 0)

    def test_an_anonymous_editor_may_not(self):
        with self.assertRaises(ConditionNotEditable):
            set_condition(self.sheet, "dead", actor=self.anonymous_editor)

    def test_an_unknown_condition_is_refused(self):
        with self.assertRaises(ConditionNotAvailable):
            set_condition(self.sheet, "slightly_miffed", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertNotIn("state", live_document_of(self.sheet))

    def test_a_situational_condition_belongs_to_a_scenario(self):
        with self.assertRaises(ConditionNotAvailable):
            set_condition(self.sheet, "chase_scene", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertNotIn("state", live_document_of(self.sheet))

    def test_a_terminal_condition_is_reported_as_terminal(self):
        state, _ = set_condition(self.sheet, "dead", actor=self.owner)
        self.assertTrue(state["is_terminal"])

    def test_the_rest_of_the_sheet_is_left_alone(self):
        """The state block is a block: other writers' blocks and the record survive."""
        lifepath_sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Lightbringer",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data={
                "pointBuy": {"name": "i_Lightbringer"},
                "lifePath": {"session_id": 7, "history": [{"step": 1, "title": "Fall"}]},
                "createdAt": "2026-01-01T00:00:00.000",
            },
            summary={"character_name": "Lightbringer"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        set_condition(lifepath_sheet, "mutilated", actor=self.owner)
        lifepath_sheet.refresh_from_db()
        self.assertEqual(live_document_of(lifepath_sheet)["lifePath"]["session_id"], 7)
        self.assertEqual(live_document_of(lifepath_sheet)["pointBuy"]["name"], "i_Lightbringer")
        self.assertEqual(lifepath_sheet.summary["character_name"], "Lightbringer")
        self.assertEqual(live_document_of(lifepath_sheet)["createdAt"], "2026-01-01T00:00:00.000")

    def test_the_name_and_summary_are_not_rewritten(self):
        before = self.sheet.summary
        set_condition(self.sheet, "hobbled", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.summary, before)
        self.assertEqual(self.sheet.character_name, "Ryker Hendrix")

    def test_restating_the_same_condition_keeps_what_it_knew(self):
        set_condition(self.sheet, "hobbled", actor=self.owner, note="Through the shoulder")
        set_condition(self.sheet, "hobbled", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["state"]["note"], "Through the shoulder")

    def test_a_new_condition_replaces_the_old_detail(self):
        set_condition(self.sheet, "hobbled", actor=self.owner, note="Through the shoulder")
        set_condition(self.sheet, "dead", actor=self.owner, note="Bled out in the corridor")
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["state"]["note"], "Bled out in the corridor")


class ConditionKeepsARevisionTests(ConditionVocabularyTestCase):
    """A condition change moves the record, so it keeps a state like any other change."""

    def test_a_change_keeps_a_revision_of_the_new_state(self):
        set_condition(self.sheet, "hobbled", actor=self.owner)
        self.sheet.refresh_from_db()
        rows = list(self.sheet.sheet_revisions.order_by("revision"))
        self.assertEqual([row.revision for row in rows], [1])
        self.assertEqual(rows[0].document, live_document_of(self.sheet))
        self.assertEqual(rows[0].saved_by, self.owner)

    def test_every_move_advances_the_markers(self):
        set_condition(self.sheet, "hobbled", actor=self.owner)
        set_condition(self.sheet, "mutilated", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["revision"], 2)
        self.assertIn("revisedAt", live_document_of(self.sheet))
        self.assertEqual(
            [row.revision for row in self.sheet.sheet_revisions.order_by("revision")], [1, 2]
        )

    def test_the_revision_reports_the_condition_as_the_change(self):
        _, changes = set_condition(self.sheet, "hobbled", actor=self.owner)
        self.assertEqual([entry["path"] for entry in changes], ["state"])
        self.assertEqual(changes[0]["after"]["condition"], "hobbled")

    def test_a_sheets_own_creation_time_is_not_moved(self):
        set_condition(self.sheet, "hobbled", actor=self.owner)
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["createdAt"], self.sheet.created_at.isoformat())


class ConditionAnchorTests(ConditionVocabularyTestCase):
    """Where a character has a rail, a change leaves a mark on it."""

    def anchors(self):
        return DossierTimelineEvent.objects.filter(character=self.sheet)

    def test_a_change_is_anchored_on_the_dossier(self):
        set_condition(
            self.sheet,
            "hobbled",
            actor=self.owner,
            reason="A week in a clinic",
            occurred_on=date(2026, 5, 4),
        )
        anchor = self.anchors().get()
        self.assertEqual(anchor.dossier, self.dossier)
        # The anchor was written with the revision this change produced, so it is what that save
        # *meant*: the vocabulary has one kind for a node that names a save, and the table itself
        # refuses a revision on any other (see the constraint tests in test_bucket_console).
        self.assertEqual(anchor.kind, DossierTimelineEvent.KIND_NOTE)
        self.assertEqual(anchor.revision, live_document_of(self.sheet)["revision"])
        self.assertTrue(anchor.is_note_on_a_state)
        self.assertEqual(anchor.title, "Condition: Hobbled")
        self.assertIn("Unscathed -> Hobbled", anchor.body)
        self.assertIn("A week in a clinic", anchor.body)
        self.assertEqual(anchor.occurred_on, date(2026, 5, 4))

    def test_a_sheet_without_a_dossier_has_no_rail_to_mark(self):
        loose = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Unfiled",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        set_condition(loose, "dead", actor=self.owner)
        loose.refresh_from_db()
        self.assertEqual(live_document_of(loose)["state"]["condition"], "dead")
        self.assertEqual(DossierTimelineEvent.objects.filter(character=loose).count(), 0)

    def test_restating_the_same_condition_leaves_no_anchor(self):
        set_condition(self.sheet, "hobbled", actor=self.owner)
        set_condition(self.sheet, "hobbled", actor=self.owner, note="Still bad")
        self.assertEqual(self.anchors().count(), 1)


class ConditionPayloadTests(ConditionVocabularyTestCase):
    """What a reader is owed, and what stays at the table."""

    def test_a_reader_sees_the_condition_and_its_wording(self):
        set_condition(
            self.sheet,
            "captured",
            actor=self.owner,
            note="Held in a basement in Phelan",
            reason="Taken at the TQZ",
        )
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["condition"]["condition"], "captured")
        self.assertEqual(payload["condition"]["name"], "Captured")
        self.assertTrue(payload["condition"]["description"])

    def test_the_notes_behind_it_stay_with_the_table(self):
        set_condition(
            self.sheet,
            "captured",
            actor=self.owner,
            note="Held in a basement in Phelan",
            reason="Taken at the TQZ",
        )
        seen = self.client.get(self.api).json()["condition"]
        self.assertNotIn("note", seen)
        self.assertNotIn("reason", seen)
        self.client.force_login(self.owner)
        owned = self.client.get(self.api).json()["condition"]
        self.assertEqual(owned["note"], "Held in a basement in Phelan")
        self.assertEqual(owned["reason"], "Taken at the TQZ")

    def test_an_untouched_sheet_reads_as_unscathed(self):
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["condition"]["condition"], DEFAULT_CONDITION_SLUG)
        self.assertEqual(payload["condition"]["name"], "Unscathed")
        self.assertFalse(payload["condition"]["is_terminal"])


class ConditionRowWriteTests(ConditionVocabularyTestCase):
    """D72: the durable state is rows too.

    A condition that only reached `raw_data` would be a condition the sheet cannot read back --
    which is what the frozen copy would have made of the state if the write had stayed there.
    """

    def test_the_state_is_written_as_rows_and_the_copy_stays_frozen(self):
        set_condition(self.sheet, "hobbled", actor=self.owner, since="AF 12.4.7")
        self.sheet.refresh_from_db()
        self.assertEqual(live_document_of(self.sheet)["state"]["condition"], "hobbled")
        self.assertNotIn("state", self.sheet.raw_data)
        # It is in the row store, in the block every reader rebuilds the document from.
        stored = Sheet.objects.get(character=self.sheet)
        self.assertEqual(stored.remainder["state"]["condition"], "hobbled")
        self.assertEqual(stored.revision, marker_of(live_document_of(self.sheet)))
