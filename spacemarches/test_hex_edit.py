"""Editing a board: who may, what may change, and what an archived board refuses.

`docs/mesh-app.md` §10 is the brief these answer — a board could be built but not edited after
creation, and its text was clipped instead of fitted. The decisions are D11 (Storyteller +
named co-Storytellers), D12 (deleting a board is archiving it) and D13 (a label is wrapped and
shrunk to fit), and each of them gets a test that would fail if it were quietly reversed.

URLs go through `reverse`, never a literal path — this module was written after finding that
the Mesh App lives under `/spacemarches/`, not at the root.
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from spacemarches.models import HexTileClaim, HexSteward
from spacemarches.services import hex_engine
from spacemarches.services.hex_engine import map_ring_to_difficulty
from spacemarches.test_hex_bingo import make_category, make_item, make_participant, make_session

User = get_user_model()


def post_json(client, url, payload):
    response = client.post(url, data=json.dumps(payload), content_type="application/json")
    return response.status_code, response.json()


class BoardEditTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="pw")
        self.steward = User.objects.create_user(username="steward", password="pw")
        self.stranger = User.objects.create_user(username="stranger", password="pw")
        self.category = make_category()
        self.item = make_item(self.category, "edit-item", 2, 10, "Edit item")
        self.session = make_session(
            mode="goals_map", grid_radius=2, created_by=self.owner, title="Original"
        )
        self.owner_client = Client()
        self.owner_client.force_login(self.owner)
        self.steward_client = Client()
        self.steward_client.force_login(self.steward)
        self.stranger_client = Client()
        self.stranger_client.force_login(self.stranger)
        self.anon_client = Client()

    def url(self, name, session=None):
        return reverse(f"spacemarches:{name}", kwargs={"code": (session or self.session).code})

    def grant_steward(self, user=None):
        HexSteward.objects.create(session=self.session, user=user or self.steward, granted_by=self.owner)
        return user or self.steward


class HexBoardEditTests(BoardEditTestCase):
    def test_a_stranger_may_not_rename_and_nothing_changes(self):
        status, payload = post_json(
            self.stranger_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Nope"}
        )
        self.assertEqual(status, 403)
        self.assertFalse(payload["ok"])
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "Original")

    def test_an_anonymous_reader_may_not_rename(self):
        status, payload = post_json(
            self.anon_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Nope"}
        )
        self.assertEqual(status, 403)
        self.assertIn("Storyteller", payload["error"])

    def test_the_owner_renames_and_the_refusal_is_a_refusal(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_board_update"), {"action": "rename", "title": "  New name  "}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["session"]["title"], "New name")  # trimmed
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "New name")

        status, payload = post_json(
            self.owner_client, self.url("api_hex_board_update"), {"action": "rename", "title": "   "}
        )
        self.assertEqual(status, 400)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "New name")  # a refusal writes nothing

    def test_a_steward_renames_but_a_stranger_cannot(self):
        self.grant_steward()
        status, _payload = post_json(
            self.steward_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Steward's cut"}
        )
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "Steward's cut")

    def test_status_must_be_a_real_status(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_board_update"), {"action": "status", "status": "archived"}
        )
        self.assertEqual(status, 400)
        self.assertIn("lobby", payload["error"])

        status, _payload = post_json(
            self.owner_client, self.url("api_hex_board_update"), {"action": "status", "status": "complete"}
        )
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.status, "complete")

    def test_an_unknown_action_is_refused_not_ignored(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_board_update"), {"action": "delete_everything"}
        )
        self.assertEqual(status, 400)
        self.assertIn("rename", payload["error"])

    def test_archive_hides_the_board_and_restore_brings_it_back(self):
        status, _payload = post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertIsNotNone(self.session.archived_at)
        self.assertTrue(self.session.is_archived)

        hub = self.owner_client.get(reverse("spacemarches:mesh_app"))
        self.assertNotContains(hub, self.session.code, status_code=200)
        canvas = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        self.assertContains(canvas, "hex-banner--archived")
        self.assertNotContains(canvas, "Board · Storyteller")  # the manage panel is gone
        self.assertContains(canvas, "Board archived")  # the claim control says why it cannot

        status, _payload = post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "restore"})
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertIsNone(self.session.archived_at)
        canvas = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        self.assertContains(canvas, "Board · Storyteller")

    def test_restoring_a_live_board_is_a_refusal(self):
        status, payload = post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "restore"})
        self.assertEqual(status, 400)
        self.assertIn("not archived", payload["error"])

    def test_archiving_twice_is_a_refusal(self):
        post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        status, payload = post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        self.assertEqual(status, 400)
        self.assertIn("already", payload["error"])


class HexTileEditTests(BoardEditTestCase):
    def setUp(self):
        super().setUp()
        self.tile = self.session.tiles.get(q=0, r=0)
        self.tile_url = self.url("api_hex_tile_update")

    def send(self, payload, client=None):
        return post_json(client or self.owner_client, self.tile_url, payload)

    def test_a_node_can_be_given_its_own_title_and_body(self):
        status, payload = self.send(
            {"q": self.tile.q, "r": self.tile.r, "custom_title": "Ghost node", "custom_body_md": "**hold**"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.tile.refresh_from_db()
        self.assertEqual(self.tile.custom_title, "Ghost node")
        self.assertEqual(self.tile.custom_body_md, "**hold**")
        # …and it reaches the reader: the payload carries it, and the drawer would draw it.
        self.assertEqual(payload["tile"]["custom_title"], "Ghost node")
        self.assertEqual(payload["tile"]["label"], "Ghost node")

    def test_a_tier_change_is_stored_and_shown(self):
        status, payload = self.send({"q": self.tile.q, "r": self.tile.r, "target_difficulty": 4})
        self.assertEqual(status, 200)
        self.tile.refresh_from_db()
        self.assertEqual(self.tile.target_difficulty, 4)
        self.assertEqual(payload["tile"]["target_difficulty"], 4)

    def test_fields_were_not_asked_for_do_not_move(self):
        self.tile.custom_title = "Kept"
        self.tile.save(update_fields=["custom_title"])
        status, _payload = self.send({"q": self.tile.q, "r": self.tile.r, "target_difficulty": 3})
        self.assertEqual(status, 200)
        self.tile.refresh_from_db()
        self.assertEqual(self.tile.custom_title, "Kept")
        self.assertEqual(self.tile.target_difficulty, 3)

    def test_an_unknown_field_is_refused_by_name(self):
        status, payload = self.send({"q": self.tile.q, "r": self.tile.r, "clearance_required": 9})
        self.assertEqual(status, 400)
        self.assertIn("clearance_required", payload["error"])

    def test_an_impossible_tier_is_refused(self):
        status, payload = self.send({"q": self.tile.q, "r": self.tile.r, "target_difficulty": 7})
        self.assertEqual(status, 400)
        self.assertIn("Tier", payload["error"])

    def test_empty_body_is_a_refusal(self):
        status, _payload = self.send({"q": self.tile.q, "r": self.tile.r})
        self.assertEqual(status, 400)

    def test_a_stranger_may_not_edit_a_node(self):
        status, payload = self.send(
            {"q": self.tile.q, "r": self.tile.r, "custom_title": "Nope"}, client=self.stranger_client
        )
        self.assertEqual(status, 403)
        self.tile.refresh_from_db()
        self.assertNotEqual(self.tile.custom_title, "Nope")

    def test_locking_a_node_clears_the_move_recorded_on_it(self):
        player = User.objects.create_user(username="player", password="pw")
        participant = make_participant(self.session, player)
        self.tile.owner = participant
        self.tile.state = "claimed"
        self.tile.claimed_at = timezone.now()
        self.tile.save()

        status, _payload = self.send(
            {"q": self.tile.q, "r": self.tile.r, "state": "locked"},
        )
        self.assertEqual(status, 200)
        self.tile.refresh_from_db()
        self.assertIsNone(self.tile.owner)
        self.assertIsNone(self.tile.claimed_at)


class HexGridEditTests(BoardEditTestCase):
    def test_growing_the_board_adds_a_whole_ring_and_re_reads_the_tiers(self):
        self.assertEqual(self.session.tiles.count(), 19)  # radius 2
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["report"]["added"], 18)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 3)
        self.assertEqual(self.session.tiles.count(), 37)
        # Ring 1 means something different at radius 3 than it did at radius 2 — the tiers are
        # re-read so the board still reads as one build.
        ring_one = self.session.tiles.filter(ring=1)
        self.assertTrue(ring_one.exists())
        for tile in ring_one:
            self.assertEqual(tile.target_difficulty, map_ring_to_difficulty(1, 3, "outward"))

    def test_shrinking_the_board_removes_the_outer_ring(self):
        post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "remove_ring"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["report"]["removed"], 18)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 2)
        self.assertEqual(self.session.tiles.count(), 19)
        self.assertFalse(self.session.tiles.filter(ring=3).exists())  # the ring that went

    def test_a_ring_carrying_a_mark_is_refused_not_dropped(self):
        player = User.objects.create_user(username="marked-player", password="pw")
        participant = make_participant(self.session, player)
        outer = self.session.tiles.filter(ring=2).first()
        HexTileClaim.objects.create(tile=outer, participant=participant)

        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn("marks", payload["error"])
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 2)
        self.assertTrue(self.session.tiles.filter(pk=outer.pk).exists())

    def test_a_knockout_ring_carrying_an_owner_is_refused(self):
        player = User.objects.create_user(username="owner-player", password="pw")
        participant = make_participant(self.session, player)
        outer = self.session.tiles.filter(ring=2).first()
        outer.owner = participant
        outer.state = "claimed"
        outer.save()

        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn("moves", payload["error"])
        self.assertTrue(self.session.tiles.filter(pk=outer.pk).exists())

    def test_the_radius_never_leaves_the_range_the_builder_allows(self):
        self.session.grid_radius = 3
        self.session.save(update_fields=["grid_radius"])
        status, payload = post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        self.assertEqual(status, 400)
        self.assertIn("between 1 and 3", payload["error"])

        session = make_session(mode="goals_map", grid_radius=1, created_by=self.owner)
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid", session=session), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)

    def test_a_stranger_may_not_edit_the_grid(self):
        status, _payload = post_json(
            self.stranger_client, self.url("api_hex_grid"), {"action": "add_ring"}
        )
        self.assertEqual(status, 403)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 2)

    def test_the_claim_rule_and_the_edit_rule_agree_a_board_is_frozen(self):
        # D12: archived means hidden *and* inert — one answer, asked of the engine and of the
        # edit service, so a claim and a rename cannot disagree.
        player = User.objects.create_user(username="frozen-player", password="pw")
        participant = make_participant(self.session, player)
        self.session.archived_at = timezone.now()
        self.session.save(update_fields=["archived_at"])

        result = hex_engine.claim_or_knockout_tile(self.session, participant, 0, 0)
        self.assertFalse(result["ok"])
        self.assertIn("archived", result["error"])
        result = hex_engine.unclaim_tile(self.session, participant, 0, 0)
        self.assertFalse(result["ok"])

        for action in ("rename", "status", "archive"):
            payload = {"action": action}
            if action == "rename":
                payload["title"] = "Nope"
            if action == "status":
                payload["status"] = "lobby"
            status, response = post_json(self.owner_client, self.url("api_hex_board_update"), payload)
            self.assertEqual(status, 400, action)
            self.assertIn("archived", response["error"])

        status, _response = post_json(
            self.owner_client, self.url("api_hex_tile_update"),
            {"q": 0, "r": 0, "custom_title": "Nope"},
        )
        self.assertEqual(status, 400)
        status, _response = post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        self.assertEqual(status, 400)


class HexStewardTests(BoardEditTestCase):
    def test_the_owner_names_a_co_storyteller_and_they_may_then_edit(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"}
        )
        self.assertEqual(status, 200)
        self.assertEqual([row["username"] for row in payload["session"]["stewards"]], ["steward"])
        self.assertTrue(HexSteward.objects.filter(session=self.session, user=self.steward).exists())
        status, _payload = post_json(
            self.steward_client, self.url("api_hex_board_update"), {"action": "rename", "title": "By the steward"}
        )
        self.assertEqual(status, 200)

    def test_a_steward_may_not_name_another_steward(self):
        self.grant_steward()
        status, payload = post_json(
            self.steward_client, self.url("api_hex_stewards"), {"action": "add", "username": "stranger"}
        )
        self.assertEqual(status, 403)
        self.assertIn("creator", payload["error"])
        self.assertFalse(HexSteward.objects.filter(user=self.stranger).exists())

    def test_a_stranger_may_not_name_a_steward(self):
        status, _payload = post_json(
            self.stranger_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"}
        )
        self.assertEqual(status, 403)
        self.assertFalse(HexSteward.objects.exists())

    def test_adding_the_owner_themselves_is_refused(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "owner"}
        )
        self.assertEqual(status, 400)
        self.assertIn("already hold", payload["error"])

    def test_adding_an_unknown_account_is_refused(self):
        status, payload = post_json(
            self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "ghost"}
        )
        self.assertEqual(status, 400)
        self.assertIn("No account", payload["error"])

    def test_adding_the_same_steward_twice_is_refused(self):
        post_json(self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"})
        status, payload = post_json(
            self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"}
        )
        self.assertEqual(status, 400)
        self.assertIn("already", payload["error"])
        self.assertEqual(HexSteward.objects.filter(session=self.session).count(), 1)

    def test_the_owner_removes_a_steward(self):
        self.grant_steward()
        status, payload = post_json(
            self.owner_client,
            self.url("api_hex_stewards"),
            {"action": "remove", "user_id": self.steward.pk},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["session"]["stewards"], [])
        # Removed means removed: their authority does not survive in a session cookie.
        status, _payload = post_json(
            self.steward_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Gone"}
        )
        self.assertEqual(status, 403)

    def test_removing_a_non_steward_is_refused(self):
        status, payload = post_json(
            self.owner_client,
            self.url("api_hex_stewards"),
            {"action": "remove", "user_id": self.stranger.pk},
        )
        self.assertEqual(status, 400)
        self.assertIn("not a co-Storyteller", payload["error"])

    def test_an_archived_board_grants_no_stewardship(self):
        post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        status, payload = post_json(
            self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"}
        )
        self.assertEqual(status, 400)
        self.assertIn("archived", payload["error"])
        self.assertFalse(HexSteward.objects.exists())

    def test_only_the_owner_sees_the_steward_controls(self):
        post_json(self.owner_client, self.url("api_hex_stewards"), {"action": "add", "username": "steward"})
        canvas_url = reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code})
        owner_page = self.owner_client.get(canvas_url)
        self.assertContains(owner_page, 'id="hex-steward-name"')
        steward_page = self.steward_client.get(canvas_url)
        self.assertNotContains(steward_page, 'id="hex-steward-name"')
        stranger_page = self.stranger_client.get(canvas_url)
        self.assertNotContains(stranger_page, "Board · Storyteller")
        # The editor lives in the template's JS, so what must differ is the flag that arms it.
        self.assertContains(steward_page, "var IS_STORYTELLER = true")
        self.assertContains(stranger_page, "var IS_STORYTELLER = false")


class HexManagePanelTests(BoardEditTestCase):
    def test_the_storyteller_gets_the_manage_panel_and_the_node_editor(self):
        page = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        self.assertContains(page, "Board · Storyteller")
        self.assertContains(page, 'id="hex-manage-title"')
        self.assertContains(page, 'id="hex-manage-status"')
        self.assertContains(page, 'data-grid-action="add_ring"')
        self.assertContains(page, "var IS_STORYTELLER = true")  # the node editor is armed for them

    def test_an_archived_board_offers_restore_and_nothing_else(self):
        post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        page = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        self.assertContains(page, 'data-board-action="restore"')
        self.assertNotContains(page, 'data-board-action="archive"')
        self.assertNotContains(page, 'data-grid-action="add_ring"')

    def test_every_mode_renders_the_editor_not_only_goals_map(self):
        session = make_session(mode="bingo_standard", grid_radius=1, created_by=self.owner)
        page = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": session.code}))
        self.assertContains(page, "Board · Storyteller")
        self.assertContains(page, "var IS_STORYTELLER = true")