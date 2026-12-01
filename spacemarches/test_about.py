"""Tests for the high-level About page and its topbar entry."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AboutPageTests(TestCase):
    def test_anonymous_about_page_renders_all_sections(self):
        resp = self.client.get(reverse("spacemarches:about"))
        self.assertEqual(resp.status_code, 200)

        text = resp.content.decode("utf-8")
        # Section shells
        self.assertIn("What is Spacemarches", text)
        self.assertIn("What is Eclipse Phase", text)
        self.assertIn("Attribution", text)
        self.assertIn("I know nothing — start here", text)
        self.assertIn("FAQ", text)
        self.assertIn("Get involved", text)

        # Attribution credit lines
        self.assertIn("MetaWizard", text)
        self.assertIn("Bubz", text)
        self.assertIn("Posthuman Studios", text)
        self.assertIn("ShadowDragon8685", text)
        self.assertIn("GearheadLydia", text)
        self.assertIn("discord.gg/68y7uX6EV6", text)

        # EP website links (clipping)
        self.assertIn("https://eclipsephase.com/game/", text)
        self.assertIn("https://eclipsephase.com/faq/", text)
        self.assertIn("https://eclipsephase.com/", text)

        # Discord-sourced sections are staged (marked as pending sync)
        self.assertIn("To sync from Discord", text)

        # Topbar About link is present and active
        self.assertIn('href="/spacemarches/about/"', text)
        self.assertIn('class="sm-nav-link is-active"', text)

    def test_authenticated_about_page_renders_with_nav_link(self):
        user = User.objects.create_user(username="about_user", password="pw12345!")
        self.client.force_login(user)
        resp = self.client.get(reverse("spacemarches:about"))
        self.assertEqual(resp.status_code, 200)
        text = resp.content.decode("utf-8")
        self.assertIn("About Spacemarches", text)
        self.assertIn('href="/spacemarches/about/"', text)

    def test_nav_includes_about_on_every_page(self):
        resp = self.client.get(reverse("spacemarches:portal"))
        text = resp.content.decode("utf-8")
        self.assertIn('href="/spacemarches/about/"', text)
