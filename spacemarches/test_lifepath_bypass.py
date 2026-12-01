"""Tests for the Roll-vs-Bypass UX in the Life-Path wizard.

Covers:
- web: the wizard renders a disabled "Bypass: Choose Selection" next to the
  always-random "🎲 Roll" button
- web: POST roll with roll_only=1 ignores any stale chosen_entry_code
- web: POST roll with bypass_choice=1 + a chosen row applies the choice and
  flags it as "Bypass: Choose Selection" in the history
- web: POST roll with bypass_choice=1 and no row selected shows an error
  instead of rolling
- web: POST choice with bypass_choice=1 + a value applies the choice and
  flags it in history
- web: POST choice with bypass_choice=1 and no value shows an error
- service: perform_step_roll records the bypass label when bypass=True
- service: resolve_pending_choice records the bypass label when bypass=True
  and still rolls 'Rolled' on auto_roll
"""
from __future__ import annotations

from django.core.management import call_command
from django.test import TestCase
from io import StringIO

from spacemarches.models import LifepathSession
from spacemarches.services.lifepath_service import (
    perform_step_roll,
    resolve_pending_choice,
    start_lifepath_session,
)


def _bind_browser(client, session):
    bound = client.session
    bound["lifepath_ids"] = [session.pk]
    bound.save()


class BypassRollServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_perform_step_roll_bypass_flags_history(self):
        session = start_lifepath_session(character_name="Bypass Roll")
        entry = perform_step_roll(
            session, table_slug="aptitude-template", chosen_entry_code="apt-4-0-factotum", bypass=True
        )
        hist = session.state["history"][-1]
        self.assertEqual(hist["roll"], "Bypass: Choose Selection")
        self.assertEqual(hist["title"], entry["entry_title"])

    def test_perform_step_roll_without_bypass_uses_chosen_label(self):
        session = start_lifepath_session(character_name="Plain Choose")
        perform_step_roll(session, table_slug="aptitude-template", chosen_entry_code="apt-4-0-factotum")
        self.assertEqual(session.state["history"][-1]["roll"], "Chosen")

    def test_perform_step_roll_ignores_nothing_but_records_random(self):
        session = start_lifepath_session(character_name="Random Only")
        perform_step_roll(session, table_slug="aptitude-template")
        self.assertNotEqual(session.state["history"][-1]["roll"], "Bypass: Choose Selection")
        self.assertNotEqual(session.state["history"][-1]["roll"], "Chosen")


class BypassChoiceServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def _session_with_pending_choice(self, name="Pending Choice"):
        session = start_lifepath_session(character_name=name)
        state = session.state
        state["pending_choices"] = [
            {
                "kind": "language",
                "prompt": "Choose or roll 1 extra language(s)",
                "allow_roll": True,
                "step": 15,
            }
        ]
        session.state = state
        session.save()
        return session

    def test_resolve_pending_choice_bypass_flags_history(self):
        session = self._session_with_pending_choice()
        resolve_pending_choice(session, selected_value="German", bypass=True)
        self.assertEqual(session.state["history"][-1]["roll"], "Bypass: Choose Selection")
        self.assertIn("German", session.state["languages"])

    def test_resolve_pending_choice_auto_roll_is_not_bypass(self):
        session = self._session_with_pending_choice(name="Pending Auto")
        resolve_pending_choice(session, auto_roll=True)
        self.assertEqual(session.state["history"][-1]["roll"], "Rolled")

    def test_resolve_pending_choice_chosen_without_bypass_keeps_legacy_label(self):
        session = self._session_with_pending_choice(name="Pending Legacy")
        resolve_pending_choice(session, selected_value="German")
        self.assertEqual(session.state["history"][-1]["roll"], "Chosen")


class BypassRollWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def _fresh_bound_session(self, name="Web Bypass"):
        session = start_lifepath_session(character_name=name)
        _bind_browser(self.client, session)
        return session

    def test_wizard_renders_roll_and_bypass_buttons(self):
        session = self._fresh_bound_session()
        response = self.client.get(f"/spacemarches/lifepath/{session.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="lp-entry-choice"')
        self.assertContains(response, 'id="lp-bypass-roll"')
        self.assertContains(response, 'name="roll_only" value="1"')
        self.assertContains(response, "Bypass: Choose Selection")

    def test_roll_only_ignores_stale_chosen_entry(self):
        session = self._fresh_bound_session()
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/roll/",
            {
                "table_slug": "aptitude-template",
                "chosen_entry_code": "apt-4-0-factotum",
                "roll_only": "1",
            },
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        hist = session.state["history"][-1]
        self.assertNotEqual(hist["roll"], "Bypass: Choose Selection")
        self.assertNotEqual(hist["roll"], "Chosen")

    def test_bypass_roll_applies_chosen_entry_and_flags_history(self):
        session = self._fresh_bound_session()
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/roll/",
            {
                "table_slug": "aptitude-template",
                "chosen_entry_code": "apt-4-0-factotum",
                "bypass_choice": "1",
            },
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        hist = session.state["history"][-1]
        self.assertEqual(hist["roll"], "Bypass: Choose Selection")

    def test_bypass_roll_without_row_shows_error(self):
        session = self._fresh_bound_session()
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/roll/",
            {"table_slug": "aptitude-template", "bypass_choice": "1"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        # Step did not advance: the error path returned early
        self.assertEqual(session.current_step, 2)


class BypassChoiceWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def _session_with_pending_choice(self, name="Web Pending"):
        session = start_lifepath_session(character_name=name)
        state = session.state
        state["pending_choices"] = [
            {
                "kind": "language",
                "prompt": "Choose or roll 1 extra language(s)",
                "allow_roll": True,
                "step": 15,
            }
        ]
        session.state = state
        session.save()
        _bind_browser(self.client, session)
        return session

    def test_wizard_renders_pending_choice_buttons(self):
        session = self._session_with_pending_choice()
        response = self.client.get(f"/spacemarches/lifepath/{session.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="lp-choice-value"')
        self.assertContains(response, 'id="lp-bypass-choice"')
        self.assertContains(response, "Bypass: Choose Selection")

    def test_choice_bypass_applies_value_and_flags_history(self):
        session = self._session_with_pending_choice(name="Web Bypass Choice")
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/choice/",
            {"value": "German", "bypass_choice": "1"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertIn("German", session.state["languages"])
        hist = [h for h in session.state["history"] if h["table"] == "choice"]
        self.assertEqual(hist[-1]["roll"], "Bypass: Choose Selection")

    def test_choice_bypass_without_value_shows_error(self):
        session = self._session_with_pending_choice(name="Web Bypass Error")
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/choice/",
            {"bypass_choice": "1"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        # Choice stays pending: the error path returned early
        self.assertEqual(session.state["pending_choices"][0]["kind"], "language")

    def test_choice_auto_roll_ignores_selected_value(self):
        session = self._session_with_pending_choice(name="Web Auto Roll")
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/choice/",
            {"value": "German", "auto": "1"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        hist = [h for h in session.state["history"] if h["table"] == "choice"]
        self.assertEqual(hist[-1]["roll"], "Rolled")


# ---------------------------------------------------------------------------
# Discord bot: deliberate selections keep the same audit flag
# ---------------------------------------------------------------------------

import discord  # noqa: E402
from asgiref.sync import async_to_sync  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from unittest.mock import MagicMock, AsyncMock  # noqa: E402

from spacemarches.models import DiscordLink  # noqa: E402
from spacemarches.services.discord_lifepath import (  # noqa: E402
    handle_lifepath_choose_command,
    handle_lifepath_component_interaction,
    handle_lifepath_roll_command,
    handle_lifepath_start_command,
)

User = get_user_model()


def _mock_interaction(discord_user_id: str, display_name: str = "LifepathPlayer"):
    interaction = MagicMock()
    interaction.id = 990011
    interaction.user = MagicMock(spec=discord.Member)
    interaction.user.id = discord_user_id
    interaction.user.display_name = display_name
    interaction.user.mention = f"<@{discord_user_id}>"
    interaction.channel = MagicMock()
    interaction.channel.id = 888777
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    interaction.response.send_modal = AsyncMock()
    return interaction


class BypassDiscordBotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def setUp(self):
        self.user = User.objects.create_user(username="discord-bypass-user")
        DiscordLink.objects.create(user=self.user, discord_user_id="555666777")

    def _started_session(self):
        inter = _mock_interaction("555666777")
        async_to_sync(handle_lifepath_start_command)(inter, character_name="Bypass Discord")
        return LifepathSession.objects.get(discord_user_id="555666777")

    def test_choice_component_action_flags_bypass_in_history(self):
        session = self._started_session()
        # Step 2 is aptitude-template (allow_choice). A deliberate pick must
        # be flagged, not recorded as a plain "Chosen".
        inter = _mock_interaction("555666777")
        async_to_sync(handle_lifepath_component_interaction)(
            inter,
            custom_id=f"sm:lp:pick:{session.pk}:aptitude-template:555666777",
            data={"values": ["apt-4-0-factotum"]},
        )
        session.refresh_from_db()
        self.assertEqual(session.state["history"][-1]["roll"], "Bypass: Choose Selection")

    def test_choose_slash_command_flags_bypass_in_history(self):
        session = self._started_session()
        inter = _mock_interaction("555666777")
        async_to_sync(handle_lifepath_choose_command)(inter, option="apt-4-0-factotum")
        session.refresh_from_db()
        self.assertEqual(session.state["history"][-1]["roll"], "Bypass: Choose Selection")
        self.assertEqual(session.current_step, 3)

    def test_roll_slash_command_never_flags_bypass(self):
        session = self._started_session()
        inter = _mock_interaction("555666777")
        async_to_sync(handle_lifepath_roll_command)(inter)
        session.refresh_from_db()
        hist = session.state["history"][-1]
        self.assertNotEqual(hist["roll"], "Bypass: Choose Selection")
        self.assertNotEqual(hist["roll"], "Chosen")

