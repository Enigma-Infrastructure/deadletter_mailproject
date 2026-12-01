"""Tests for the browser Life-Path wizard views (anonymous + authenticated flows)."""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from io import StringIO

from django.core.management import call_command

from spacemarches.models import GeneratedCharacter, LifepathSession
from spacemarches.services.lifepath_service import (
    perform_step_roll,
    start_lifepath_session,
)

User = get_user_model()


class LifepathWebWizardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_anonymous_index_page_renders(self):
        response = self.client.get("/spacemarches/lifepath/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "New walkthrough")
        self.assertContains(response, "Begin Life-Path")

    def test_anonymous_start_creates_unclaimed_session_and_redirects(self):
        response = self.client.post(
            "/spacemarches/lifepath/start/",
            {"character_name": "QA Wrecker", "hardcore_flex": "1"},
        )
        self.assertEqual(response.status_code, 302)
        session = LifepathSession.objects.get(character_name="QA Wrecker")
        self.assertEqual(response.url, f"/spacemarches/lifepath/{session.pk}/")
        self.assertIsNone(session.user)
        self.assertTrue(session.hardcore_flex)
        self.assertEqual(session.status, LifepathSession.STATUS_IN_PROGRESS)
        self.assertEqual(session.current_step, 2)
        # Browser is now bound to this session via cookie
        self.assertEqual(self.client.session.get("lifepath_ids") or [], [session.pk])

    def test_anonymous_roll_advances_and_redirects(self):
        session = start_lifepath_session(character_name="Roll Test")
        # Bind this session to the browser
        bound = self.client.session
        bound["lifepath_ids"] = [session.pk]
        bound.save()
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/roll/",
            {"table_slug": "aptitude-template"},
        )
        self.assertEqual(response.status_code, 302)
        session.refresh_from_db()
        self.assertGreaterEqual(session.current_step, 3)

    def test_anonymous_finalize_saves_unclaimed_and_redirects_to_wizard(self):
        session = start_lifepath_session(character_name="Anon Finalize")
        session.current_step = 15
        session.save()
        bound = self.client.session
        bound["lifepath_ids"] = [session.pk]
        bound.save()
        response = self.client.post(f"/spacemarches/lifepath/{session.pk}/finalize/")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, f"/spacemarches/lifepath/{session.pk}/")
        sheet = GeneratedCharacter.objects.filter(character_name="Anon Finalize").first()
        self.assertIsNotNone(sheet)
        self.assertIsNone(sheet.user_id)
        self.assertEqual(sheet.status, GeneratedCharacter.STATUS_COMPLETED)

    def test_anonymous_export_returns_markdown(self):
        session = start_lifepath_session(character_name="Export Me")
        bound = self.client.session
        bound["lifepath_ids"] = [session.pk]
        bound.save()
        response = self.client.get(f"/spacemarches/lifepath/{session.pk}/export/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"].split(";")[0], "text/markdown")
        self.assertIn("Export Me", response.content.decode("utf-8"))

    def test_authenticated_start_creates_owned_session(self):
        user = User.objects.create_user(username="lp-web-auth")
        self.client.force_login(user)
        response = self.client.post(
            "/spacemarches/lifepath/start/",
            {"character_name": "Authed One"},
        )
        self.assertEqual(response.status_code, 302)
        session = LifepathSession.objects.get(character_name="Authed One")
        self.assertEqual(session.user, user)

    def test_authenticated_finalize_saves_to_roster(self):
        user = User.objects.create_user(username="lp-finalizer")
        self.client.force_login(user)
        session = start_lifepath_session(character_name="Authed Save", user=user)
        session.current_step = 15
        session.save()
        bound = self.client.session
        bound["lifepath_ids"] = [session.pk]
        bound.save()
        response = self.client.post(
            f"/spacemarches/lifepath/{session.pk}/finalize/",
            {"character_name": "Authed Save Final"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/spacemarches/characters/")
        gen = GeneratedCharacter.objects.get(character_name="Authed Save Final")
        self.assertEqual(gen.user, user)
        self.assertEqual(gen.source_system, GeneratedCharacter.SOURCE_LIFE_PATH)
        session.refresh_from_db()
        self.assertEqual(session.status, LifepathSession.STATUS_COMPLETED)

    def test_foreign_session_id_returns_404(self):
        owned = start_lifepath_session(character_name="Mine")
        # Bind a different browser session that points at "Mine" — that is
        # valid — then try to access via an id the browser does not own.
        other = start_lifepath_session(character_name="Not Mine")
        bound = self.client.session
        bound["lifepath_ids"] = [owned.pk]
        bound.save()
        response = self.client.post(f"/spacemarches/lifepath/{other.pk}/roll/", {"table_slug": "aptitude-template"})
        self.assertEqual(response.status_code, 404)

    def test_start_keeps_previous_session_and_indexes_both(self):
        # Multiple walkthroughs can coexist -- the first session stays bound
        # and shows on the index alongside the new one.
        first = start_lifepath_session(character_name="Old One")
        bound = self.client.session
        bound["lifepath_ids"] = [first.pk]
        bound.save()
        response = self.client.post(
            "/spacemarches/lifepath/start/",
            {"character_name": "Second One"},
        )
        self.assertEqual(response.status_code, 302)
        new = LifepathSession.objects.get(character_name="Second One")
        self.assertIn(new.pk, self.client.session.get("lifepath_ids") or [])
        response = self.client.get("/spacemarches/lifepath/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Second One")
        self.assertContains(response, "Old One")
        self.assertTrue(LifepathSession.objects.filter(character_name="Old One").exists())
        # The second walkthrough is reachable and shows up as active
        detail = self.client.get(f"/spacemarches/lifepath/{new.pk}/")
        self.assertEqual(detail.status_code, 200)
        # The first walkthrough is reachable too
        detail_first = self.client.get(f"/spacemarches/lifepath/{first.pk}/")
        self.assertEqual(detail_first.status_code, 200)

    def test_authenticated_continuation_of_bound_anonymous_walkthrough(self):
        # Anonymous walkthrough bound to the browser: logging in does NOT
        # discard it -- the user continues where they left off.
        user = User.objects.create_user(username="lp-cont")
        self.client.force_login(user)
        stale = start_lifepath_session(character_name="Continued One")
        bound = self.client.session
        bound["lifepath_ids"] = [stale.pk]
        bound.save()
        response = self.client.get("/spacemarches/lifepath/")
        self.assertEqual(response.status_code, 200)
        # Logging in claims the bound unclaimed walkthrough -- the binding is
        # consumed, but the session is now owned by the user and still listed.
        stale.refresh_from_db()
        self.assertEqual(stale.user, user)
        self.assertContains(response, "Continued One")

    def test_authenticated_foreign_session_is_not_viewable_or_listed(self):
        # A binding to a session owned by a DIFFERENT user is not usable:
        # the detail view 404s and the index does not list it.
        user = User.objects.create_user(username="lp-fallback")
        other = User.objects.create_user(username="lp-other")
        self.client.force_login(user)
        own = start_lifepath_session(character_name="My Own One", user=user)
        other_session = start_lifepath_session(character_name="Not Mine", user=other)
        bound = self.client.session
        bound["lifepath_ids"] = [other_session.pk]
        bound.save()
        response = self.client.get(f"/spacemarches/lifepath/{other_session.pk}/")
        self.assertEqual(response.status_code, 404)
        response = self.client.get("/spacemarches/lifepath/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Own One")
        self.assertNotContains(response, "Not Mine")
