"""Tests for the Hex-Bingo / Simulspace Mesh App (engine, renderers, API, canvas)."""

from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    HexCategory,
    HexChallengeItem,
    HexSession,
    HexParticipant,
    HexTile,
    PlayerCategoryProgress,
)
from spacemarches.services import hex_engine
from spacemarches.services.hex_layout import generate_axial_coords
from spacemarches.services.hex_engine import map_ring_to_difficulty
from spacemarches.services.hex_renderer import render_session_png
from spacemarches.services.hex_svg import render_hex_svg

User = get_user_model()


def make_category(slug="infosec-intrusion", name="Infosec & Mesh Intrusion", sort_order=0):
    return HexCategory.objects.create(
        slug=slug, name=name, icon="*", color_hex="#00E5FF", sort_order=sort_order
    )


def make_item(category, slug, difficulty=1, xp_value=10, title=None):
    return HexChallengeItem.objects.create(
        category=category,
        slug=slug,
        title=title or f"Item {slug}",
        description_md="Test objective.",
        difficulty=difficulty,
        xp_value=xp_value,
        is_active=True,
    )


def make_session(*, mode="bingo_knockout", grid_radius=1, starting_integrity=3, created_by=None, **kw):
    return hex_engine.create_hex_session(
        mode=mode,
        grid_radius=grid_radius,
        starting_integrity=starting_integrity,
        created_by=created_by,
        **kw,
    )


def make_participant(session, user, display_name="Tester", integrity=None):
    return HexParticipant.objects.create(
        session=session,
        user=user,
        display_name=display_name,
        faction_color="#00E5FF",
        mesh_integrity=integrity if integrity is not None else session.starting_integrity,
    )


class HexEngineTests(TestCase):
    def test_create_session_tile_count_and_rings(self):
        session = make_session(grid_radius=2)
        tiles = list(session.tiles.all())
        self.assertEqual(len(tiles), len(generate_axial_coords(2)))
        self.assertEqual(len({(t.q, t.r) for t in tiles}), len(tiles))
        self.assertEqual({t.ring for t in tiles}, {0, 1, 2})

    def test_map_ring_to_difficulty_boundaries(self):
        self.assertEqual(map_ring_to_difficulty(0, 2, "outward"), 1)
        self.assertEqual(map_ring_to_difficulty(1, 2, "outward"), 2)
        self.assertEqual(map_ring_to_difficulty(2, 2, "outward"), 4)
        self.assertEqual(map_ring_to_difficulty(0, 2, "inward"), 4)
        self.assertEqual(map_ring_to_difficulty(2, 2, "inward"), 1)

    def test_goals_map_starts_with_ring_zero_open(self):
        session = make_session(mode="goals_map", grid_radius=1)
        rings = {t.ring: t.state for t in session.tiles.all()}
        self.assertEqual(rings.get(0), "open")
        locked_rings = {t.ring for t in session.tiles.all() if t.state == "locked"}
        self.assertEqual(locked_rings, {1})

    def test_bingo_standard_starts_with_all_open(self):
        session = make_session(mode="bingo_standard", grid_radius=1)
        self.assertTrue(all(t.state == "open" for t in session.tiles.all()))

    def test_claim_awards_xp_and_sets_owner(self):
        category = make_category()
        item = make_item(category, "mesh-handshake", difficulty=1, xp_value=30)
        session = make_session(mode="bingo_standard", grid_radius=1)
        # Force the center tile to hold our item
        center = session.tiles.get(q=0, r=0)
        center.challenge_item = item
        center.save()
        user = User.objects.create_user(username="claim-tester")
        participant = make_participant(session, user)

        result = hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        self.assertTrue(result["ok"])
        center.refresh_from_db()
        self.assertEqual(center.state, "claimed")
        self.assertEqual(center.owner_id, participant.id)
        self.assertIsNotNone(result["progression"])
        # 30 XP item + 1 x 15 escalation bonus (first tier cleared this category)
        self.assertEqual(result["progression"]["xp_gained"], 45)
        progress = PlayerCategoryProgress.objects.get(user=user, category=category)
        self.assertEqual(progress.xp_points, 45)

    def test_knockout_claim_makes_neighbors_contested(self):
        session = make_session(mode="bingo_knockout", grid_radius=1)
        user = User.objects.create_user(username="knockout-tester")
        participant = make_participant(session, user)
        result = hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        self.assertTrue(result["ok"])
        contested = session.tiles.filter(state="contested")
        self.assertTrue(contested.exists())

    def test_goals_map_claim_unlocks_adjacent_locked(self):
        session = make_session(mode="goals_map", grid_radius=1)
        locked_before = session.tiles.filter(state="locked").count()
        self.assertGreater(locked_before, 0)
        user = User.objects.create_user(username="fog-tester")
        participant = make_participant(session, user)
        result = hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        self.assertTrue(result["ok"])
        self.assertEqual(session.tiles.filter(state="locked").count(), 0)

    def test_knockout_burn_depletes_integrity_and_eliminates(self):
        session = make_session(mode="bingo_knockout", grid_radius=1, starting_integrity=1)
        user = User.objects.create_user(username="defender-tester")
        rival = User.objects.create_user(username="attacker-tester")
        defender = make_participant(session, user, "Defender", integrity=1)
        attacker = make_participant(session, rival, "Attacker", integrity=3)
        # Defender claims the center
        hex_engine.claim_or_knockout_tile(session, defender, 0, 0)
        # Attacker burns it
        result = hex_engine.claim_or_knockout_tile(session, attacker, 0, 0)
        self.assertTrue(result["ok"])
        defender.refresh_from_db()
        self.assertEqual(defender.mesh_integrity, 0)
        self.assertTrue(defender.is_eliminated)
        tile = session.tiles.get(q=0, r=0)
        self.assertEqual(tile.state, "burned")

    def test_victory_completes_session_and_marks_winner(self):
        session = make_session(mode="bingo_standard", grid_radius=1)
        user = User.objects.create_user(username="win-tester")
        participant = make_participant(session, user)
        # Claim a full axial line (const-q line: cells (1,-1) and (1,0))
        result_1 = hex_engine.claim_or_knockout_tile(session, participant, 1, -1)
        self.assertTrue(result_1["ok"])
        result_2 = hex_engine.claim_or_knockout_tile(session, participant, 1, 0)
        self.assertTrue(result_2["ok"])
        participant.refresh_from_db()
        session.refresh_from_db()
        self.assertTrue(participant.is_winner)
        self.assertEqual(session.status, "complete")

    def test_seed_command_is_idempotent(self):
        call_command("seed_hex_bingo", verbosity=0)
        first = HexCategory.objects.count()
        items_first = HexChallengeItem.objects.count()
        call_command("seed_hex_bingo", verbosity=0)
        self.assertEqual(HexCategory.objects.count(), first)
        self.assertEqual(HexChallengeItem.objects.count(), items_first)
        self.assertEqual(first, 4)
        self.assertEqual(items_first, 16)


class HexRendererTests(TestCase):
    def test_png_render_returns_valid_bytes(self):
        session = make_session(mode="bingo_standard", grid_radius=1)
        buffer = render_session_png(session, include_locked=False)
        self.assertIsInstance(buffer, BytesIO)
        png_bytes = buffer.getvalue()
        self.assertGreater(len(png_bytes), 1000)
        self.assertEqual(png_bytes[:8], b"\x89PNG\r\n\x1a\n")


class HexSvgTests(TestCase):
    def test_svg_escapes_user_labels(self):
        session = make_session(mode="bingo_standard", grid_radius=1)
        tile = session.tiles.get(q=0, r=0)
        tile.custom_title = "<script>alert(1)</script>"
        tile.save()
        svg = render_hex_svg(session, include_locked=False)
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;", svg)

    def test_svg_marks_locked_tiles_as_locked(self):
        session = make_session(mode="goals_map", grid_radius=1)
        svg = render_hex_svg(session, include_locked=False)
        self.assertIn("hex-tile--locked", svg)
        self.assertIn("LOCKED", svg)

    def test_svg_includes_tile_coordinates(self):
        session = make_session(mode="bingo_standard", grid_radius=1)
        svg = render_hex_svg(session, include_locked=False)
        self.assertIn('data-q="0"', svg)
        self.assertIn('data-r="0"', svg)


class HexApiTests(TestCase):
    def setUp(self):
        self.storyteller = User.objects.create_user(username="st-user")
        self.player = User.objects.create_user(username="player-user")
        self.session = make_session(
            mode="goals_map", grid_radius=1, created_by=self.storyteller
        )

    def url(self, name, **kwargs):
        return reverse("spacemarches:" + name, kwargs=kwargs)

    def test_anonymous_redirects_to_login(self):
        response = self.client.get(self.url("api_hex_session", code=self.session.code))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.get("Location", ""))

    def test_locked_payload_stripped_for_non_storyteller(self):
        self.client.force_login(self.player)
        response = self.client.get(self.url("api_hex_session", code=self.session.code))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        locked = [t for t in payload["tiles"] if t.get("locked")]
        self.assertTrue(locked, "expected some fog-of-war tiles")
        for tile in locked:
            self.assertEqual(tile["label"], "LOCKED")
            self.assertNotIn("challenge_item", tile)

    def test_locked_payload_visible_for_storyteller(self):
        self.client.force_login(self.storyteller)
        response = self.client.get(self.url("api_hex_session", code=self.session.code))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        locked = [t for t in payload["tiles"] if t["state"] == "locked"]
        self.assertTrue(locked)
        for tile in locked:
            self.assertFalse(tile["locked"])
            self.assertNotEqual(tile["label"], "LOCKED")

    def test_claim_auto_joins_and_returns_board(self):
        self.client.force_login(self.player)
        response = self.client.post(
            self.url("api_hex_claim", code=self.session.code),
            data='{"q": 0, "r": 0}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertIn("board", payload)
        self.assertIsNotNone(payload["participant"])
        self.assertEqual(payload["participant"]["display_name"], "player-user")

    def test_tile_update_forbidden_for_non_storyteller(self):
        self.client.force_login(self.player)
        response = self.client.post(
            self.url("api_hex_tile_update", code=self.session.code),
            data='{"q": 1, "r": 0, "state": "open"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

    def test_tile_update_storyteller_toggles_state(self):
        self.client.force_login(self.storyteller)
        response = self.client.post(
            self.url("api_hex_tile_update", code=self.session.code),
            data='{"q": 1, "r": 0, "state": "open"}',
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["tile"]["state"], "open")
        self.session.tiles.get(q=1, r=0).refresh_from_db()
        self.assertEqual(self.session.tiles.get(q=1, r=0).state, "open")

    def test_mastery_returns_rows(self):
        category = make_category(slug="infosec-intrusion")
        item = make_item(category, "mesh-handshake", difficulty=1, xp_value=25)
        tile = self.session.tiles.get(q=0, r=0)
        tile.challenge_item = item
        tile.save()
        self.client.force_login(self.player)
        claim_response = self.client.post(
            self.url("api_hex_claim", code=self.session.code),
            data='{"q": 0, "r": 0}',
            content_type="application/json",
        )
        self.assertTrue(claim_response.json()["ok"])
        response = self.client.get(self.url("api_hex_mastery"))
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(payload["total_xp"], 25)
        self.assertTrue(any(row["category"]["slug"] == "infosec-intrusion" for row in payload["rows"]))


class HexCanvasTests(TestCase):
    def setUp(self):
        self.storyteller = User.objects.create_user(username="canvas-st")
        self.session = make_session(
            mode="bingo_standard", grid_radius=1, created_by=self.storyteller
        )

    def url(self, name, **kwargs):
        return reverse("spacemarches:" + name, kwargs=kwargs)

    def test_canvas_renders_for_logged_in_user(self):
        self.client.force_login(self.storyteller)
        response = self.client.get(self.url("hex_canvas", code=self.session.code))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("hex-tile--", content)
        self.assertIn('id="board"', content)

    def test_canvas_anonymous_redirects_to_login(self):
        response = self.client.get(self.url("hex_canvas", code=self.session.code))
        self.assertEqual(response.status_code, 302)

    def test_canvas_surfaces_escaped_labels(self):
        tile = self.session.tiles.get(q=0, r=0)
        tile.custom_title = "<script>alert(1)</script>"
        tile.save()
        self.client.force_login(self.storyteller)
        response = self.client.get(self.url("hex_canvas", code=self.session.code))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertNotIn("<script>alert(1)</script>", content)


class HexAdminTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username="admin-staff", password="pw", is_staff=True, is_superuser=True)
        self.cat = make_category(slug="admin-cat", name="Admin Cat", sort_order=0)
        make_item(self.cat, "admin-item", 2, 25, "Admin Item")

    def test_category_list_page_renders_for_staff(self):
        self.client.force_login(self.staff)
        resp = self.client.get("/admin/spacemarches/hexcategory/")
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")
        self.assertIn("Admin Cat", content)
        self.assertIn("slug", content.lower())

    def test_item_list_page_renders_for_staff(self):
        self.client.force_login(self.staff)
        resp = self.client.get("/admin/spacemarches/hexchallengeitem/")
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode("utf-8")
        self.assertIn("Admin Item", content)

    def test_item_list_page_filters_by_category(self):
        self.client.force_login(self.staff)
        resp = self.client.get("/admin/spacemarches/hexchallengeitem/", {"category__id__exact": str(self.cat.pk)})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Admin Item", resp.content.decode("utf-8"))

    def test_anonymous_redirects_to_login(self):
        for url in ("/admin/spacemarches/hexcategory/", "/admin/spacemarches/hexchallengeitem/"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, url)

    def test_admin_hub_links_to_hex_lists_for_staff(self):
        self.client.force_login(self.staff)
        resp = self.client.get(reverse("admin_hub"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "/admin/spacemarches/hexcategory/")
        self.assertContains(resp, "/admin/spacemarches/hexchallengeitem/")

    def test_anonymous_is_denied_the_hub(self):
        resp = self.client.get(reverse("admin_hub"))
        self.assertEqual(resp.status_code, 302)
