"""D96: the lifepath bridge must resolve the pack, not the rolled detail inside it.

The pins ask the payload the client is handed, not the resolver: a lifepath character finalized
from a two-level background/career roll carries four skill-pack designs in its point-buy half,
while the two-level text the wizard rolled stays in the sheet's own audit trail.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.services.character_sync_service import (
    get_sheet_skill_pack_choices,
    serialize_generated_character,
)
from spacemarches.services.lifepath_service import finalize_and_export_session, start_lifepath_session

User = get_user_model()

SLOTS = ("background", "career", "interest", "faction")


def _options():
    return get_sheet_skill_pack_choices()


class LifepathPackBridgeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="lp-pack-bridge", password="lp-pack-bridge-pw-2026")

    def _finalize(self, **state_changes):
        session = start_lifepath_session(character_name="Pack Bridge", user=self.user)
        state = session.state
        state.update(
            {
                "background_group": "Freelancer",
                "background_sub": "Self-Reliant",
                "career_group": "Scientist",
                "career_sub": "Field Scientist",
                "interest": "Async",
                "faction": "Hypercorp",
            }
        )
        state.update(state_changes)
        session.state = state
        session.save()
        _, character = finalize_and_export_session(session, user=self.user)
        return character

    def test_all_four_slots_reach_the_client_as_design_uids(self):
        character = self._finalize()
        payload = serialize_generated_character(character, include_raw=True)["raw_data"]
        packs = payload["pointBuy"]["skillPacks"]
        self.assertEqual(set(packs), set(SLOTS))
        for slot in SLOTS:
            expected = next(o for o in _options()[slot] if o["name"] == {
                "background": "Freelancer",
                "career": "Scientist",
                "interest": "Async",
                "faction": "Hypercorp",
            }[slot])
            self.assertEqual(packs[slot], {"design": {"uid": expected["uid"]}, "skills": {}})

    def test_the_stored_document_records_no_unmatched_pack(self):
        character = self._finalize()
        # normalize_life_path_raw_data drops empty audit keys, so success is absence.
        self.assertNotIn("unmatched_packs", character.raw_data["lifePath"])
        # The two-level roll is not collapsed away: the sheet still says which sub-table
        # was rolled under each pack.
        sheet = character.raw_data["lifePath"]["sheet"]
        self.assertIn("Freelancer", sheet["background"])
        self.assertIn("Self-Reliant", sheet["background"])
        self.assertIn("Scientist", sheet["career"])
        self.assertIn("Field Scientist", sheet["career"])

    def test_a_session_with_no_group_falls_back_to_the_rolled_label(self):
        # Old and hand-edited sessions have only the sub. They must still be recorded as
        # unmatched rather than silently gaining a design they never rolled.
        character = self._finalize(background_group="", career_group="")
        self.assertEqual(
            character.raw_data["lifePath"]["unmatched_packs"],
            {"background": "Self-Reliant", "career": "Field Scientist"},
        )
