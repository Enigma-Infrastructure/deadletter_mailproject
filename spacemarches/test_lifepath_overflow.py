"""Tests for the Step-15 overflow reassignment flow and the Flex Reroll label.

Covers:
- service: active skill overflow -> another active skill / a Know skill
- service: Know skill overflow -> another Know skill (EP rule)
- service: rep overflow -> another rep network
- service: invalid targets are rejected without touching state
- web: the overflow form renders, posts and redirects back to the wizard
- web: the Flex Reroll button is labeled "Flex: Reroll Last"
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from io import StringIO

from spacemarches.models import LifepathSession
from spacemarches.services.lifepath_service import (
    compute_final_sheet,
    reallocate_step15_overflow,
    start_lifepath_session,
)

User = get_user_model()


def _over_80_state():
    """A provider dict of raw skill/know/rep points that push each total over 80."""
    return {
        "skills": {"Perceive": 62, "Guns": 40},  # Perceive 62 + 30 (2x INT) = 92 -> +12
        "know_skills": {"History": 86, "Science": 16},  # History 86 + 15 = 101 -> +21
        "rep": {"c-rep": 86, "r-rep": 10},  # c-rep 86 -> +6
    }


def _session_with_state(name="Overflow One", user=None):
    session = start_lifepath_session(character_name=name, user=user)
    state = session.state
    raw = _over_80_state()
    state["skills"] = dict(raw["skills"])
    state["know_skills"] = dict(raw["know_skills"])
    state["rep"] = dict(raw["rep"])
    state["aptitudes"] = {"cog": 15, "int": 15, "ref": 15, "sav": 15, "som": 15, "wil": 15}
    state["step_snapshot"] = {"current_step": 15}
    state["last_roll"] = {"table_slug": "age", "entry_title": "Age 20s"}
    state["flex_rerolls_remaining"] = 2
    session.state = state
    session.current_step = 15
    session.save()
    return session


class OverflowServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_active_skill_overflow_moves_to_another_active_skill(self):
        session = _session_with_state()
        sheet = reallocate_step15_overflow(session, source_name="Perceive", target_name="Guns")
        self.assertEqual(sheet["active_skills"]["Perceive"]["total"], 80)
        self.assertEqual(sheet["active_skills"]["Guns"]["total"], 52 + 15)
        self.assertNotIn("Perceive", [o["skill"] for o in sheet["skill_overflows"]])

    def test_active_skill_overflow_may_go_to_know_skill(self):
        session = _session_with_state()
        sheet = reallocate_step15_overflow(session, source_name="Perceive", target_name="Know: Science")
        # Active skill points may go to Know skills (EP rule)
        self.assertEqual(sheet["know_skills"]["Science"]["total"], 16 + 15 + 12)  # 16 raw + 15 apt + 12 moved
        self.assertEqual(sheet["active_skills"]["Perceive"]["total"], 80)

    def test_know_skill_overflow_rolls_to_other_know_skill(self):
        session = _session_with_state()
        sheet = reallocate_step15_overflow(session, source_name="Know: History", target_name="Know: Science")
        self.assertEqual(sheet["know_skills"]["History"]["total"], 80)
        self.assertEqual(sheet["know_skills"]["Science"]["total"], 16 + 15 + 21)
        self.assertNotIn("Know: History", [o["skill"] for o in sheet["skill_overflows"]])

    def test_know_skill_overflow_rejects_active_target(self):
        session = _session_with_state()
        with self.assertRaises(ValueError):
            reallocate_step15_overflow(session, source_name="Know: History", target_name="Guns")

    def test_rep_overflow_moves_between_networks(self):
        session = _session_with_state()
        sheet = reallocate_step15_overflow(session, source_name="c-rep", target_name="r-rep")
        self.assertEqual(sheet["reputations"]["c-rep"], 80)
        self.assertEqual(sheet["reputations"]["r-rep"], 10 + 6)
        self.assertNotIn("c-rep", [o["rep"] for o in sheet["rep_overflows"]])

    def test_rep_overflow_rejects_unknown_network(self):
        session = _session_with_state()
        with self.assertRaises(ValueError):
            reallocate_step15_overflow(session, source_name="c-rep", target_name="b-rep")

    def test_no_overflow_raises(self):
        session = _session_with_state()
        with self.assertRaises(ValueError):
            reallocate_step15_overflow(session, source_name="Guns", target_name="Perceive")

    def test_partial_move_capped_at_excess(self):
        session = _session_with_state()
        sheet = reallocate_step15_overflow(session, source_name="Perceive", target_name="Guns", amount=5)
        self.assertEqual(sheet["active_skills"]["Perceive"]["raw"], 57)
        self.assertEqual(sheet["active_skills"]["Guns"]["raw"], 45)


class OverflowWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def _bind_browser(self, session):
        bound = self.client.session
        bound["lifepath_ids"] = [session.pk]
        bound.save()

    def test_wizard_renders_overflow_forms(self):
        session = _session_with_state()
        self._bind_browser(session)
        response = self.client.get(f"/spacemarches/lifepath/{session.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "/lifepath/%d/overflow/" % session.pk)
        self.assertContains(response, 'name="source" value="Perceive"')
        self.assertContains(response, "Move overflow")

    def test_flex_reroll_label_is_explicit(self):
        session = _session_with_state()
        self._bind_browser(session)
        response = self.client.get(f"/spacemarches/lifepath/{session.pk}/")
        self.assertContains(response, "Flex: Reroll Last")

    def test_overflow_post_moves_points_and_redirects(self):
        session = _session_with_state()
        self._bind_browser(session)
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/overflow/",
            {"source": "Perceive", "target": "Guns", "amount": "3"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"/spacemarches/lifepath/{session.pk}/")
        session.refresh_from_db()
        self.assertEqual(session.state["skills"]["Perceive"], 59)
        self.assertEqual(session.state["skills"]["Guns"], 43)

    def test_overflow_post_know_source_requires_know_target(self):
        session = _session_with_state()
        self._bind_browser(session)
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/overflow/",
            {"source": "Know: History", "target": "Guns"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertEqual(session.state["know_skills"]["History"], 86)

    def test_overflow_post_unknown_session_returns_404(self):
        self._bind_browser(_session_with_state())
        other = _session_with_state(name="Other One")
        response = self.client.post(
            f"/spacemarches/lifepath/{other.pk}/overflow/",
            {"source": "Perceive", "target": "Guns"},
        )
        self.assertEqual(response.status_code, 404)
