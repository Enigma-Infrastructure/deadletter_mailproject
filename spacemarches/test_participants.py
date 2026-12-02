"""The cast list: a character or an extra, and the words the situation keeps.

A scene is a record of what happened, so the name on a participant row belongs to the scene
rather than to the sheet -- renaming a character, or letting a sheet go entirely, leaves the
scene readable in its own terms. And an extra is a first-class participant: making the table
invent a record before an NPC can be in a room would make the common case the expensive one.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import GeneratedCharacter, Situation, TestRecord
from spacemarches.services.roll_service import roll_and_record
from spacemarches.services.situation_service import (
    ParticipantNeedsAName,
    add_participant,
    characters_in,
    participant_details,
    participants_in,
    remove_participant,
)

User = get_user_model()


class CastListTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="cast-owner", password="pw-cast-12345")
        self.situation = Situation.objects.create(
            kind=Situation.KIND_ENCOUNTER, title="Docking ring"
        )

    def character(self, name="i_Curi"):
        return GeneratedCharacter.objects.create(
            user=self.owner,
            character_name=name,
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": name}},
            summary={"character_name": name},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )


class CharacterParticipantTests(CastListTestCase):
    def test_a_character_joins_and_the_situation_borrows_their_name(self):
        character = self.character()
        participant = add_participant(self.situation, character=character, role="infiltrator")
        self.assertEqual(participant.character_id, character.pk)
        self.assertEqual(participant.label, "i_Curi")
        self.assertEqual(participant.role, "infiltrator")

    def test_the_same_character_is_not_added_twice(self):
        # A caller adding a whole party should not have to ask who is already in it.
        character = self.character()
        first = add_participant(self.situation, character=character)
        second = add_participant(self.situation, character=character)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(self.situation.participants.count(), 1)

    def test_a_character_can_be_given_the_name_the_scene_uses(self):
        character = self.character()
        participant = add_participant(self.situation, character=character, label="The Doll")
        self.assertEqual(participant.label, "The Doll")
        self.assertEqual(participant.character_id, character.pk)


class ExtraParticipantTests(CastListTestCase):
    def test_an_extra_needs_only_a_name(self):
        participant = add_participant(self.situation, label="Dockmaster Vey", role="NPC")
        self.assertIsNone(participant.character_id)
        self.assertEqual(participant.label, "Dockmaster Vey")
        self.assertFalse(participant_details(participant)["has_sheet"])

    def test_an_unnamed_extra_is_refused(self):
        with self.assertRaises(ParticipantNeedsAName):
            add_participant(self.situation, label="   ")
        self.assertEqual(self.situation.participants.count(), 0)

    def test_two_extras_may_share_a_name(self):
        # Only characters collide, because only a character has an identity to collide over.
        add_participant(self.situation, label="Guard")
        add_participant(self.situation, label="Guard")
        self.assertEqual(self.situation.participants.count(), 2)


class TheSituationKeepsItsOwnWordsTests(CastListTestCase):
    def test_renaming_the_character_does_not_rewrite_the_scene(self):
        character = self.character()
        add_participant(self.situation, character=character)
        character.character_name = "i_Curi (Prime)"
        character.save(update_fields=["character_name"])
        participant = participants_in(self.situation)[0]
        self.assertEqual(participant.label, "i_Curi")
        # Still the same sheet, and a surface that wants the live name can still reach it.
        self.assertEqual(participant.character_id, character.pk)
        self.assertEqual(participant_details(participant)["character_name"], "i_Curi (Prime)")

    def test_the_cast_list_survives_the_sheet_being_let_go(self):
        character = self.character()
        add_participant(self.situation, character=character)
        character.delete()
        participant = participants_in(self.situation)[0]
        self.assertIsNone(participant.character_id)
        self.assertEqual(participant.label, "i_Curi")


class CastListOrderTests(CastListTestCase):
    def test_the_cast_list_keeps_the_order_they_joined(self):
        add_participant(self.situation, character=self.character(name="First"))
        add_participant(self.situation, label="Dockmaster Vey")
        add_participant(self.situation, character=self.character(name="Third"))
        self.assertEqual(
            [p.label for p in participants_in(self.situation)],
            ["First", "Dockmaster Vey", "Third"],
        )

    def test_the_sheets_are_what_the_numbers_are_read_from(self):
        character = self.character()
        add_participant(self.situation, character=character)
        add_participant(self.situation, label="Dockmaster Vey")
        self.assertEqual(characters_in(self.situation), [character])

    def test_a_cast_list_is_not_a_history(self):
        # Someone leaving does not unwrite what they did: the test stays with the situation.
        character = self.character()
        participant = add_participant(self.situation, character=character)
        roll_and_record(
            situation=self.situation,
            character=character,
            actor_label=participant.label,
            base_points=60,
            label="Docking",
            roller=lambda: 42,
        )
        remove_participant(participant)
        self.assertEqual(participants_in(self.situation), [])
        self.assertEqual(TestRecord.objects.filter(situation=self.situation).count(), 1)
