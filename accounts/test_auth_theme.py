"""Tests for the shared Enigma Infrastructure auth theming.

The contract: /accounts/* pages wear the palette of the product the visitor came
from, resolved from ?src= -> session memory -> referer -> ?next= -> default, and
never from an unvalidated value.
"""
from __future__ import annotations

from django.test import Client, RequestFactory, TestCase

from accounts.theme import (
    DEFAULT_SURFACE,
    SESSION_KEY,
    SURFACES,
    get_surface,
    resolve_surface,
    surface_for_path,
)


class SurfaceResolutionTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def _request(self, path="/accounts/login/", *, get=None, referer="", session=None):
        request = self.factory.get(path, get or {})
        if referer:
            request.META["HTTP_REFERER"] = referer
        request.session = session if session is not None else {}
        return request

    def test_default_is_deadletter(self):
        self.assertEqual(resolve_surface(self._request()), DEFAULT_SURFACE)

    def test_explicit_query_parameter_wins(self):
        request = self._request(get={"src": "spacemarches"}, referer="https://x/letters/desk/")
        self.assertEqual(resolve_surface(request), "spacemarches")

    def test_surface_alias_parameter_also_works(self):
        self.assertEqual(resolve_surface(self._request(get={"surface": "SPACEMARCHES"})), "spacemarches")

    def test_session_memory_is_used_before_the_referer(self):
        request = self._request(referer="https://x/letters/desk/", session={SESSION_KEY: "spacemarches"})
        self.assertEqual(resolve_surface(request), "spacemarches")

    def test_referer_resolves_the_source_app(self):
        self.assertEqual(
            resolve_surface(self._request(referer="https://spacemarches.space/spacemarches/dossier/")),
            "spacemarches",
        )
        self.assertEqual(
            resolve_surface(self._request(referer="https://deadletter.info/letters/desk/")),
            "deadletter",
        )

    def test_next_target_resolves_the_source_app(self):
        request = self._request(get={"next": "/spacemarches/characters/"})
        self.assertEqual(resolve_surface(request), "spacemarches")

    def test_unknown_values_fall_back_and_never_leak(self):
        request = self._request(get={"src": "../../etc/passwd"})
        self.assertEqual(resolve_surface(request), DEFAULT_SURFACE)
        self.assertIn(resolve_surface(request), SURFACES)
        # get_surface is total: an unknown key yields the default definition, not a KeyError.
        self.assertEqual(get_surface("nope")["key"], DEFAULT_SURFACE)

    def test_path_registry(self):
        self.assertEqual(surface_for_path("/spacemarches/portal/"), "spacemarches")
        self.assertEqual(surface_for_path("/letters/desk/"), "deadletter")
        self.assertIsNone(surface_for_path("/accounts/login/"))


class SurfaceMemoryTests(TestCase):
    def test_browsing_spacemarches_remembers_the_surface(self):
        client = Client()
        client.get("/spacemarches/")
        request_session = client.session
        self.assertEqual(request_session.get(SESSION_KEY), "spacemarches")

    def test_auth_pages_do_not_write_memory(self):
        client = Client()
        client.get("/accounts/login/")
        self.assertIsNone(client.session.get(SESSION_KEY))

    def test_memory_makes_a_later_login_wear_the_spacemarches_palette(self):
        client = Client()
        client.get("/spacemarches/")
        response = client.get("/accounts/login/")
        self.assertContains(response, "Spacemarches palette")


class AuthPageRenderingTests(TestCase):
    def test_login_defaults_to_the_deadletter_palette(self):
        response = self.client.get("/accounts/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Deadletter Mail palette")
        self.assertContains(response, "--ei-primary: #4a6fa5")

    def test_login_honours_the_source_query_parameter(self):
        response = self.client.get("/accounts/login/?src=spacemarches")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Spacemarches palette")
        # Spacemarches tokens point at the live Material palette so a cached preset flows through.
        self.assertContains(response, "--ei-primary: var(--sm-primary")
        self.assertContains(response, "sm-style-cache-v1")

    def test_login_from_spacemarches_loads_the_meshnet_material_stylesheet(self):
        response = self.client.get("/accounts/login/?src=spacemarches")
        self.assertContains(response, "spacemarches/spacemarches-theme.css")

    def test_deadletter_login_does_not_load_the_material_stylesheet(self):
        response = self.client.get("/accounts/login/")
        self.assertNotContains(response, "spacemarches-theme.css")

    def test_signup_page_also_wears_the_source_palette(self):
        response = self.client.get("/accounts/signup/?src=spacemarches")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Spacemarches palette")

    def test_the_registration_page_renders_inside_the_shared_shell(self):
        # A1 (docs/auth-surface.md): the registration page *is* /accounts/signup/ now;
        # /accounts/register/ only redirects there, and that is pinned in test_navigation.
        response = self.client.get("/accounts/signup/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enigma Infrastructure")

    def test_shared_shell_keeps_the_way_back_to_the_source(self):
        response = self.client.get("/accounts/login/?src=spacemarches")
        self.assertContains(response, "Back to Spacemarches")
        response = self.client.get("/accounts/login/")
        self.assertContains(response, "Back to Deadletter Mail")
