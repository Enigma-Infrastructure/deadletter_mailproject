"""Tests for the portal's Community tile.

The tile used to advertise one thing ("Public Forums") that is not the only way in.
Community is two doors: the forums, which are still being worked on, and the Discord,
which is where the project actually happens. The tile has to say so, and it has to carry
the Discord icon so the eye finds it before the URL does.
"""
from django.test import TestCase
from django.urls import reverse


class PortalCommunityTileTests(TestCase):
    def setUp(self):
        self.body = self.client.get(reverse("spacemarches:portal")).content.decode()

    def test_the_tile_is_named_community_not_public_forums(self):
        self.assertIn("Community", self.body)
        self.assertNotIn("Public Forums", self.body)

    def test_the_forums_are_linked_and_marked_pending(self):
        self.assertIn("Forums: Pending", self.body)
        self.assertIn(f'href="{reverse("spacemarches:forum_list")}"', self.body)

    def test_the_discord_door_is_a_link_carrying_its_icon(self):
        self.assertIn("https://discord.gg/68y7uX6EV6", self.body)
        self.assertIn('rel="external"', self.body)
        # The icon is an inline SVG next to the label, not a font glyph or a remote file.
        community = self.body.split("Community", 1)[1]
        self.assertIn("<svg", community)
        self.assertIn("discord.gg/68y7uX6EV6</span>", community)
