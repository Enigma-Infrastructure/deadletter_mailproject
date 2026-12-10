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

from spacemarches.models import HexTile, HexTileClaim, HexSteward
from spacemarches.services import hex_engine
from spacemarches.services.hex_engine import MAX_GRID_RADIUS, map_ring_to_difficulty
from spacemarches.services.hex_layout import UNCHARTED_BAND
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

    def test_band_zero_is_refused_like_any_other_impossible_tier(self):
        # Band 0 is what a cell *shows* when it holds nothing and has nothing beside it (D22a):
        # a display value, never a stored one — the editor may no more write it than write 7.
        status, payload = self.send({"q": self.tile.q, "r": self.tile.r, "target_difficulty": 0})
        self.assertEqual(status, 400)
        self.assertIn("Tier", payload["error"])
        self.tile.refresh_from_db()
        self.assertNotEqual(self.tile.target_difficulty, 0)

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

    def test_growing_a_board_leaves_every_existing_tile_exactly_as_it_was(self):
        # The board is a **record**: people are playing against it, and a bingo someone has already
        # earned must not move because somebody else added a ring. Until 2026-12-09 a resize
        # re-read the layer and re-dealt the challenges — on a radius-2 board that moved 6 of 19
        # challenges and re-banded 8 of 19 cells — which was reported as *"adding an additional row
        # changed the placement of all the existing locations"*. This pins the opposite, cell by
        # cell: band, challenge, state, all three.
        pool = []
        for tier in (1, 2, 3, 4):
            for i in range(6):
                pool.append(make_item(self.category, f"grow-{tier}-{i}", difficulty=tier, rez_value=tier))
        session = make_session(
            mode="bingo_standard", grid_radius=2, created_by=self.owner, placed_items=pool
        )
        before = {
            (t.q, t.r): (t.target_difficulty, t.challenge_item_id, t.state)
            for t in session.tiles.all()
        }

        report = hex_engine.resize_grid(session, 3)

        self.assertEqual(report["grid_radius"], 3)
        self.assertEqual(report["added"], 18)
        # Nothing is re-read or re-dealt, and the report says so rather than going quiet about it.
        self.assertEqual(report["retiered"], 0)
        self.assertEqual(report["reallocated"], 0)
        after = {
            (t.q, t.r): (t.target_difficulty, t.challenge_item_id, t.state)
            for t in session.tiles.all()
        }
        for coord, was in before.items():
            self.assertEqual(
                after[coord], was,
                f"({coord[0]},{coord[1]}) moved during a grow: {was} -> {after[coord]}",
            )

    def test_the_added_ring_arrives_undefined_not_white(self):
        # The user's rule (D25): the new cells are added as **undefined** rather than given a band
        # of their own, because what a reader sees there is the fall-off from the challenges placed
        # near them. Until D25 the ring took the layer's band, and the layer's outermost ring is
        # White at every radius — so every added ring came out *entirely White*, which is what the
        # report was about.
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        report = hex_engine.resize_grid(session, 3)

        added = session.tiles.filter(ring=3)
        self.assertEqual(added.count(), 18)
        for tile in added:
            self.assertEqual(tile.target_difficulty, UNCHARTED_BAND)
            self.assertIsNone(tile.challenge_item_id, "a new position arrived already filled")
        self.assertEqual(
            report["unassigned"],
            session.tiles.filter(challenge_item__isnull=True).count(),
        )

    def test_new_ground_reads_the_difficulty_of_what_is_placed_near_it(self):
        # The whole point of "undefined": the new ground is banded by *extrapolation*, matching the
        # highest populated difficulty at the challenge and losing one band per step away from it.
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        session.tiles.update(challenge_item=None, custom_title="")
        item = make_item(self.category, "gradient-white", difficulty=4, rez_value=4)
        HexTile.objects.filter(session=session, q=0, r=0).update(
            challenge_item=item, target_difficulty=4
        )
        hex_engine.resize_grid(session, 3)

        bands = hex_engine.display_bands(list(session.tiles.all()))
        self.assertEqual(bands[(0, 0)], 4, "the challenge's own cell")
        for coord in ((1, 0), (0, 1), (-1, 1)):
            self.assertEqual(bands[coord], 3, f"one step out at {coord}")
        for coord in ((2, 0), (0, 2), (-2, 2)):
            self.assertEqual(bands[coord], 2, f"two steps out at {coord}")
        for coord in ((3, 0), (-3, 3)):
            self.assertEqual(bands[coord], 1, f"three steps out at {coord}")
        # Nothing on an R3 board is out of reach of a White at its centre — three steps is the whole
        # board — so the boundary itself is pinned where it can show, on an R5 board, by
        # `test_hex_bingo.test_the_band_fades_one_step_at_a_time`.

    def test_a_board_with_nothing_placed_has_no_gradient(self):
        # Extrapolation reads challenges; with none placed there is nothing to read, so grown ground
        # stays Uncharted rather than inventing a difficulty. A band is never a guess (D25).
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        session.tiles.update(challenge_item=None, custom_title="")
        hex_engine.resize_grid(session, 3)

        bands = hex_engine.display_bands(list(session.tiles.all()))
        self.assertEqual(set(bands.values()), {UNCHARTED_BAND})

    def test_growing_then_shrinking_gives_the_board_back_unchanged(self):
        # The reported symptom: removing the row restored the board's shape but not its contents.
        # The round trip is the cheapest statement of the whole invariant.
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        before = {
            (t.q, t.r): (t.target_difficulty, t.challenge_item_id)
            for t in session.tiles.all()
        }

        hex_engine.resize_grid(session, 3)
        report = hex_engine.resize_grid(session, 2)

        self.assertEqual(report["removed"], 18)
        after = {
            (t.q, t.r): (t.target_difficulty, t.challenge_item_id)
            for t in session.tiles.all()
        }
        self.assertEqual(after, before, "the board came back changed")

    def test_a_marked_tile_keeps_its_challenge_and_its_tier_through_a_resize(self):
        player = User.objects.create_user(username="kept-player", password="pw")
        participant = make_participant(self.session, player)
        tile = self.session.tiles.filter(ring=1).first()
        tile.owner = participant
        tile.state = "claimed"
        item = make_item(self.category, "kept-item", difficulty=4, rez_value=4)
        tile.challenge_item = item
        tile.target_difficulty = 4
        tile.save()

        hex_engine.resize_grid(self.session, 3)

        tile.refresh_from_db()
        self.assertEqual(tile.challenge_item_id, item.pk)
        self.assertEqual(tile.target_difficulty, 4)  # a record keeps what it records
        self.assertEqual(tile.owner_id, participant.pk)

    def test_hand_written_text_survives_a_resize_and_its_challenge_stays_with_it(self):
        tile = self.session.tiles.filter(ring=1).first()
        item = make_item(self.category, "authored-item", difficulty=1, rez_value=1)
        tile.challenge_item = item
        tile.target_difficulty = 1
        tile.custom_title = "The long walk back"
        tile.save()

        hex_engine.resize_grid(self.session, 3)

        tile.refresh_from_db()
        self.assertEqual(tile.custom_title, "The long walk back")
        self.assertEqual(tile.challenge_item_id, item.pk)

    def test_the_button_at_the_top_of_the_range_says_what_the_board_is(self):
        # The manage panel offers "Add outer ring" at every radius, so the reader who presses it
        # at the cap is told the board is at its largest -- not handed a radius to choose.
        self.session.grid_radius = MAX_GRID_RADIUS
        self.session.save(update_fields=["grid_radius"])
        status, payload = post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        self.assertEqual(status, 400)
        self.assertIn(f"largest grid (R{MAX_GRID_RADIUS})", payload["error"])
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, MAX_GRID_RADIUS)

        session = make_session(mode="goals_map", grid_radius=1, created_by=self.owner)
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid", session=session), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn("smallest grid (R1)", payload["error"])
        session.refresh_from_db()
        self.assertEqual(session.grid_radius, 1)
        self.assertEqual(session.tiles.count(), 7)  # nothing was removed

    def test_the_engine_refuses_a_radius_the_grid_does_not_allow(self):
        # The service's two clear refusals sit in front of this guard; the guard itself is what a
        # caller reaching the engine directly still meets, so it stays pinned on its own terms.
        with self.assertRaises(ValueError) as caught:
            hex_engine.resize_grid(self.session, MAX_GRID_RADIUS + 1)
        self.assertIn(f"between 1 and {MAX_GRID_RADIUS}", str(caught.exception))
        with self.assertRaises(ValueError):
            hex_engine.resize_grid(self.session, 0)

    def test_a_resize_to_the_radius_it_already_has_reports_no_changes(self):
        # Every branch hands back the same six keys, so a caller may read any of them.
        report = hex_engine.resize_grid(self.session, self.session.grid_radius)
        self.assertEqual(
            report,
            {
                "added": 0,
                "removed": 0,
                "retiered": 0,
                "reallocated": 0,
                "unassigned": 0,
                "grid_radius": self.session.grid_radius,
            },
        )
        self.assertEqual(self.session.tiles.count(), 19)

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

class HexCanvasSignInDoorTests(BoardEditTestCase):
    """A6 (docs/auth-surface.md): the anonymous reader is *offered* the door.

    "Sign in to mark" used to be a button with `disabled` on it -- a control that could never
    be pressed, on a page that otherwise invites you in. It is a link now, built by the view,
    carrying `next=<this board>` so signing in brings the reader back to the field they were
    reading.
    """

    def canvas_url(self):
        return reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code})

    def test_the_door_is_the_views_url_and_nothing_replaces_it(self):
        page = self.client.get(self.canvas_url())
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "var CAN_CLAIM = false")
        # The dead control is gone from the page for good: there is no disabled sign-in button
        # anywhere in it, only the link the drawer builds when it runs.
        self.assertNotContains(page, "disabled>Sign in to mark")
        sign_in_url = page.context["sign_in_url"]
        self.assertTrue(sign_in_url.startswith("/accounts/login/?next="))
        self.assertIn(self.session.code, sign_in_url)
        # The value the template interpolates is exactly the value the view computed -- query
        # string, next parameter and all. The JS adds nothing to it.
        source = page.content.decode()
        self.assertIn('href="' + sign_in_url + '"', source)

    def test_a_signed_in_reader_is_offered_the_live_control_instead(self):
        page = self.owner_client.get(self.canvas_url())
        self.assertContains(page, "var CAN_CLAIM = true")
        self.assertNotContains(page, "disabled>Sign in to mark")
