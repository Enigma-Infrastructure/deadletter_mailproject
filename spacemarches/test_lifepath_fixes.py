"""Regression tests for the 2026-11-30 life-path bug pass.

Covers:
- Lifepath history saved to the generated sheet's notes at finalize
- Morph-type chaining: the fixture and the fallback resolver both target the
  right sub-table (previously 4 of 6 entries had no next_table_slug)
- Roster back-link: a character with a linked walkthrough gets an
  "Open Walkthrough" button
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from io import StringIO

from spacemarches.models import (
    GeneratedCharacter,
    LifepathSession,
    LifepathTable,
)
from spacemarches.services.lifepath_service import (
    _morph_type_target_table,
    finalize_and_export_session,
    perform_step_roll,
    start_lifepath_session,
)

User = get_user_model()


class LifepathHistoryNotesTests(TestCase):
    """Bug 1: history must not be lost when the walkthrough is finalized."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_finalize_writes_history_to_notes(self):
        user = User.objects.create_user(username="lp-hist")
        session = start_lifepath_session(character_name="History Writer", user=user)
        state = session.state
        state["history"] = [
            {"step": 2, "table": "aptitude-template", "roll": "3", "title": "Factotum", "detail": ""},
            {"step": 6, "table": "age", "roll": "5", "title": "Age 20s", "detail": "grew up"},
        ]
        session.state = state
        session.current_step = 15
        session.save()
        session, gen = finalize_and_export_session(session, user=user)
        self.assertEqual(gen.status, GeneratedCharacter.STATUS_COMPLETED)
        self.assertIn("## History & Events", gen.notes)
        self.assertIn("Factotum", gen.notes)
        self.assertIn("Age 20s", gen.notes)
        self.assertIn("Step 2", gen.notes)

    def test_finalize_does_not_overwrite_existing_notes(self):
        user = User.objects.create_user(username="lp-hist-2")
        session = start_lifepath_session(character_name="Notes Kept", user=user)
        state = session.state
        state["history"] = [{"step": 2, "table": "aptitude-template", "roll": "1", "title": "KeepMe", "detail": ""}]
        session.state = state
        session.current_step = 15
        session.save()
        session, gen = finalize_and_export_session(session, user=user)
        gen.notes = "user-written notes"
        gen.save()
        session2, gen2 = finalize_and_export_session(session, user=user)
        self.assertEqual(gen2.notes, "user-written notes")


class MorphTypeChainingTests(TestCase):
    """Bug 2: morph-type rolls must chain to a mapped sub-table."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_every_active_morph_type_entry_targets_a_real_table(self):
        table = LifepathTable.objects.filter(slug="morph-type", is_active=True).first()
        self.assertIsNotNone(table)
        entries = list(table.entries.filter(is_active=True))
        self.assertEqual(len(entries), 6)
        for entry in entries:
            target = _morph_type_target_table(entry)
            self.assertTrue(target, entry.code)
            self.assertTrue(
                LifepathTable.objects.filter(slug=target, is_active=True).exists(),
                f"{entry.code} -> {target} not seeded",
            )

    def test_fallback_resolver_maps_expected_entries(self):
        from spacemarches.models import LifepathEntry

        # pre-fix database entries (no next_table_slug) must still resolve
        for code, expected in (
            ("mtype-uplift-biomorph", "morph-uplift-biomorphs"),
            ("mtype-pod-or-exomorph-biomorph", "morph-pod-biomorphs"),
            ("mtype-infomorph-or-core-morph", "morph-infomorphs"),
            ("mtype-synthmorph", "morph-synthmorphs"),
            ("mtype-biomorph-printed-0-39-in-source", "morph-biomorphs"),
            ("mtype-axle", "morph-axles"),
        ):
            entry = LifepathEntry(code=code, title="", next_table_slug="")
            self.assertEqual(_morph_type_target_table(entry), expected, code)

    def test_uplift_biomorph_does_not_route_to_plain_biomorphs(self):
        from spacemarches.models import LifepathEntry

        # even with only the title (no code/next_table_slug), "Uplift Biomorph"
        # must not be sent to the plain morph-biomorphs table
        entry = LifepathEntry(code="", title="Uplift Biomorph", next_table_slug="", effects={})
        self.assertEqual(_morph_type_target_table(entry), "morph-uplift-biomorphs")

    def test_morph_type_roll_chains_to_target_table(self):
        session = start_lifepath_session(character_name="Chain Probe")
        # simulate an in-flight event that queued a morph-type sub-roll
        session.state["pending_sub_rolls"] = [
            {"table_slug": "morph-type", "reason": "Random Morph"},
        ]
        session.save()
        perform_step_roll(session, seed=7)
        sub_rolls = session.state.get("pending_sub_rolls") or []
        self.assertTrue(
            sub_rolls,
            "a morph-type roll must chain to the target morph table",
        )
        target = sub_rolls[0].get("table_slug")
        self.assertTrue(target.startswith("morph-"), f"unexpected target: {target}")
        self.assertTrue(
            LifepathTable.objects.filter(slug=target, is_active=True).exists(),
            f"{target} must be a seeded table",
        )

    def test_morph_type_roll_chains_with_chosen_entry(self):
        # Deterministic: picked entry "mtype-uplift-biomorph" must route to the
        # uplift-biomorphs table (and NOT to plain morph-biomorphs).
        session = start_lifepath_session(character_name="Chain Probe 2")
        session.state["pending_sub_rolls"] = [
            {"table_slug": "morph-type", "reason": "Random Morph", "allow_choice": True},
        ]
        session.save()
        perform_step_roll(session, chosen_entry_code="mtype-uplift-biomorph", seed=7)
        sub_rolls = session.state.get("pending_sub_rolls") or []
        self.assertTrue(sub_rolls)
        target = sub_rolls[0].get("table_slug")
        self.assertEqual(target, "morph-uplift-biomorphs")


class RosterWalkthroughLinkTests(TestCase):
    """Bug 3: roster links characters back to their walkthrough."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_roster_links_walkthrough_for_lifepath_characters(self):
        user = User.objects.create_user(username="lp-roster")
        session = start_lifepath_session(character_name="Linked Rivet", user=user)
        state = session.state
        state["history"] = [{"step": 2, "table": "aptitude-template", "roll": "1", "title": "Factotum", "detail": ""}]
        session.state = state
        session.current_step = 15
        session.save()
        session, gen = finalize_and_export_session(session, user=user)
        self.client.force_login(user)
        response = self.client.get("/spacemarches/characters/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Open Walkthrough")
        self.assertContains(response, f"/spacemarches/lifepath/{session.pk}/")
