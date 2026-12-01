"""Email password reset, for accounts that have an address on file.

Policy (decided with the project owner): every account with an address on file may reset a
password, including accounts originally created through Discord — controlling the mailbox is
proof enough, and a Discord-linked player who wants a second way in should have one.

The Django-name routes in ``django.contrib.auth`` fold into the same flow (see
``accounts/urls.py``), so this module also pins that they redirect rather than dead-end.
"""
import re
from urllib.parse import urlsplit

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import User

RESET_LINK = re.compile(r"https?://[^\s]+/accounts/password/reset/key/\S+")
SET_PASSWORD_SUFFIX = "set-password"


class PasswordResetTestCase(TestCase):
    password = "Original-password-79!"
    email = "reset-player@example.org"

    def setUp(self):
        # Abuse limits are enforced through the cache, which outlives a single test.
        cache.clear()
        mail.outbox = []
        self.user = User.objects.create_user(
            username="reset-player", email=self.email, password=self.password
        )

    # -- helpers -----------------------------------------------------------------
    def request_reset(self, email=None):
        return self.client.post(
            reverse("account_reset_password"), {"email": email or self.email}
        )

    def reset_link_path(self):
        self.assertEqual(len(mail.outbox), 1, "expected exactly one reset email")
        match = RESET_LINK.search(mail.outbox[0].body)
        self.assertIsNotNone(match, "reset email should carry a key link")
        return urlsplit(match.group(0)).path

    def set_password_via_link(self, new_password="Replacement-password-79!"):
        key_path = self.reset_link_path()
        uidb36 = key_path.rstrip("/").split("/")[-1].split("-")[0]
        set_password_path = (
            f"/accounts/password/reset/key/{uidb36}-{SET_PASSWORD_SUFFIX}/"
        )
        # allauth stores the key in the session and redirects to a key-less URL so
        # the key never leaks through the Referer header.
        response = self.client.get(key_path)
        self.assertRedirects(response, set_password_path, fetch_redirect_response=False)
        self.assertEqual(self.client.get(set_password_path).status_code, 200)
        response = self.client.post(
            set_password_path, {"password1": new_password, "password2": new_password}
        )
        self.assertRedirects(
            response,
            reverse("account_reset_password_from_key_done"),
            fetch_redirect_response=False,
        )
        return new_password

    def sign_in(self, password, username="reset-player"):
        return self.client.post(
            reverse("account_login"), {"login": username, "password": password}
        )


class ResetRequestTests(PasswordResetTestCase):
    def test_request_sends_one_email_to_the_address_on_file(self):
        response = self.request_reset()
        self.assertRedirects(
            response, reverse("account_reset_password_done"), fetch_redirect_response=False
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.email])
        self.assertIn("Password Reset Link", mail.outbox[0].subject)
        self.assertIn("reset-player", mail.outbox[0].body)  # MESH-ID on file

    def test_unknown_address_gets_the_same_answer_and_no_mail(self):
        response = self.request_reset(email="stranger@example.org")
        # Same response as a hit, so the form cannot be used to enumerate accounts.
        self.assertRedirects(
            response, reverse("account_reset_password_done"), fetch_redirect_response=False
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_requests_are_limited_per_address(self):
        for _ in range(3):
            self.assertEqual(self.request_reset().status_code, 302)
        limited = self.request_reset()
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(len(mail.outbox), 3)

    def test_login_page_links_to_the_live_reset_flow(self):
        response = self.client.get(reverse("account_login"))
        self.assertContains(response, reverse("account_reset_password"))


class ResetCompletionTests(PasswordResetTestCase):
    def test_link_sets_a_new_password_that_works(self):
        self.request_reset()
        new_password = self.set_password_via_link()

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertFalse(self.user.check_password(self.password))

        self.client.logout()
        self.assertEqual(self.sign_in(new_password).status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_the_old_password_stops_working(self):
        self.request_reset()
        self.set_password_via_link()
        self.client.logout()
        response = self.sign_in(self.password)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_a_used_link_cannot_be_replayed(self):
        self.request_reset()
        new_password = self.set_password_via_link()

        self.client.logout()
        match = RESET_LINK.search(mail.outbox[0].body)
        replay = self.client.get(urlsplit(match.group(0)).path, follow=True)
        self.assertContains(replay, "no longer valid")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))


class DiscordOnlyAccountTests(PasswordResetTestCase):
    """Accounts created through Discord have no usable password until one is set."""

    def setUp(self):
        super().setUp()
        self.discord_user = User.objects.create_user(
            username="discord-recruit", email="discord-recruit@example.org"
        )
        self.assertFalse(self.discord_user.has_usable_password())

    def test_a_passwordless_account_can_add_a_password_by_email(self):
        # Deliberately unlike the username/email: Django's similarity validator would
        # reject a password that echoes them, which is not what this test is about.
        new_password = "quiet-orchard-lantern-9"

        response = self.request_reset(email=self.discord_user.email)
        self.assertEqual(response.status_code, 302)

        key_path = self.reset_link_path()
        uidb36 = key_path.rstrip("/").split("/")[-1].split("-")[0]
        set_password_path = (
            f"/accounts/password/reset/key/{uidb36}-{SET_PASSWORD_SUFFIX}/"
        )
        self.client.get(key_path)
        response = self.client.post(
            set_password_path, {"password1": new_password, "password2": new_password}
        )
        self.assertRedirects(
            response,
            reverse("account_reset_password_from_key_done"),
            fetch_redirect_response=False,
        )

        self.discord_user.refresh_from_db()
        self.assertTrue(self.discord_user.has_usable_password())
        self.assertTrue(self.discord_user.check_password(new_password))
        self.client.logout()
        self.assertEqual(
            self.sign_in(new_password, username="discord-recruit").status_code, 302
        )


class LegacyResetRouteTests(PasswordResetTestCase):
    """django.contrib.auth's reset names fold into the allauth flow."""

    def test_legacy_names_redirect_to_the_maintained_flow(self):
        routes = [
            ("password_reset", {}, reverse("account_reset_password")),
            ("password_reset_done", {}, reverse("account_reset_password_done")),
            (
                "password_reset_complete",
                {},
                reverse("account_reset_password_from_key_done"),
            ),
            # Django's uidb64/token links have no allauth equivalent, so they go back
            # to the request page rather than dead-ending.
            (
                "password_reset_confirm",
                {"uidb64": "MQ", "token": "not-a-real-token"},
                reverse("account_reset_password"),
            ),
        ]
        for name, kwargs, target in routes:
            with self.subTest(route=name):
                response = self.client.get(reverse(name, kwargs=kwargs))
                self.assertRedirects(response, target, fetch_redirect_response=False)
        # django.contrib.auth's change-password names fold the same way.
        for name in ("password_change", "password_change_done"):
            with self.subTest(route=name):
                response = self.client.get(reverse(name))
                self.assertRedirects(
                    response,
                    reverse("account_change_password"),
                    fetch_redirect_response=False,
                )
        # None of the legacy names may touch a password or send mail.
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.password))
        self.assertEqual(len(mail.outbox), 0)
