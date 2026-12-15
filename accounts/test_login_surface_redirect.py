"""D77b: a login with no `next` lands on the home of the product the visitor came in through.

Three pins. The first is the bug: before D77b every one of these landed on the Deadletter desk,
because `LOGIN_REDIRECT_URL` is a single Deadletter path. The second and third are the pins that keep
the fix from being a rewrite: the default surface is unchanged, and a caller who said where they were
going still gets there.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from accounts.theme import SESSION_KEY

User = get_user_model()


class LoginSurfaceRedirectTests(TestCase):
    def setUp(self):
        self.visitor = User.objects.create_user(
            username="surface-visitor", password="pw-surface-12345"
        )
        self.login_url = reverse("account_login")

    def _browsed(self, surface):
        """What `SurfaceMemoryMiddleware` writes once a visitor has browsed a product.

        Set directly rather than by walking a Spacemarches page, so that this pin is about the
        redirect and not about which pages happen to be public.
        """
        session = self.client.session
        session[SESSION_KEY] = surface
        session.save()

    def _sign_in(self, **extra):
        return self.client.post(
            self.login_url,
            {"login": "surface-visitor", "password": "pw-surface-12345", **extra},
        )

    def test_a_visitor_from_spacemarches_lands_on_the_portal(self):
        self._browsed("spacemarches")

        response = self._sign_in()

        self.assertRedirects(response, reverse("spacemarches:portal"))

    def test_a_visitor_with_no_surface_still_lands_on_the_deadletter_desk(self):
        response = self._sign_in()

        self.assertRedirects(response, "/letters/desk/", fetch_redirect_response=False)

    def test_a_caller_who_said_where_they_were_going_still_gets_there(self):
        self._browsed("spacemarches")

        response = self._sign_in(next="/spacemarches/dossier/")

        self.assertRedirects(
            response, "/spacemarches/dossier/", fetch_redirect_response=False
        )
