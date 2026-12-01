"""Traffic and account-safety hardening.

Covers the pieces that keep the site from being expensive to scrape and that tell an account
owner when their credentials change: robots.txt, the ``X-Robots-Tag`` header on non-public
paths, the per-caller ceiling on the JSON APIs, and the notification mail for password and
address changes.
"""
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import User


class RobotsTests(TestCase):
    def test_robots_txt_is_served_as_plain_text(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/plain"))

    def test_robots_disallows_private_surfaces_and_allows_public_ones(self):
        body = self.client.get("/robots.txt").content.decode()
        for path in ("/accounts/", "/admin/", "/spacemarches/api/", "/write/", "/letters/"):
            self.assertIn(f"Disallow: {path}", body)
        self.assertIn("Allow: /", body)
        self.assertIn("Allow: /spacemarches/", body)


class NoIndexHeaderTests(TestCase):
    def test_private_paths_carry_a_noindex_header(self):
        for path in ("/accounts/login/", "/accounts/register/", "/spacemarches/api/meshnet/packs/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow, noarchive")

    def test_public_pages_stay_indexable(self):
        response = self.client.get("/")
        self.assertNotIn("X-Robots-Tag", response.headers)


class ApiThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.packs_url = reverse("spacemarches:api_meshnet_packs")

    def test_a_caller_is_throttled_after_the_ceiling(self):
        with override_settings(API_THROTTLE_MAX_REQUESTS=3, API_THROTTLE_WINDOW_SECONDS=60):
            for _ in range(3):
                self.assertEqual(self.client.get(self.packs_url).status_code, 200)
            limited = self.client.get(self.packs_url)
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited["Retry-After"], "60")
        # The throttled caller sees the same surface as an allauth rate limit.
        self.assertContains(limited, "Slow Down", status_code=429)

    def test_staff_are_exempt_so_internal_work_is_not_throttled(self):
        staff = User.objects.create_user(
            username="throttle-staff", password="pw-throttle-12345", is_staff=True
        )
        self.client.force_login(staff)
        with override_settings(API_THROTTLE_MAX_REQUESTS=1, API_THROTTLE_WINDOW_SECONDS=60):
            for _ in range(3):
                self.assertEqual(self.client.get(self.packs_url).status_code, 200)


class NotificationMailTests(TestCase):
    """Password and address changes must tell the account owner."""

    def setUp(self):
        cache.clear()
        mail.outbox = []
        self.password = "Original-password-79!"
        self.user = User.objects.create_user(
            username="notify-player", email="notify-player@example.org", password=self.password
        )

    def test_a_password_change_notifies_the_owner(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("account_change_password"),
            {
                "oldpassword": self.password,
                "password1": "quiet-orchard-lantern-9",
                "password2": "quiet-orchard-lantern-9",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["notify-player@example.org"])
        self.assertIn("Password", message.subject)
        self.assertIn("127.0.0.1", message.body)  # where it came from

    @override_settings(ACCOUNT_EMAIL_NOTIFICATIONS=False)
    def test_notifications_can_be_turned_off(self):
        self.client.force_login(self.user)
        self.client.post(
            reverse("account_change_password"),
            {
                "oldpassword": self.password,
                "password1": "quiet-orchard-lantern-9",
                "password2": "quiet-orchard-lantern-9",
            },
        )
        self.assertEqual(len(mail.outbox), 0)


class AccountPostLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="limit-player", password="pw-limit-12345", email="limit@example.org"
        )

    def test_preferences_posts_are_bounded(self):
        self.client.force_login(self.user)
        url = reverse("account_preferences")
        payload = {"default_request_visibility": "public", "default_body_visibility": "public"}
        accepted = 0
        for _ in range(25):
            response = self.client.post(url, payload)
            if response.status_code == 429:
                break
            accepted += 1
        self.assertEqual(accepted, 20)
