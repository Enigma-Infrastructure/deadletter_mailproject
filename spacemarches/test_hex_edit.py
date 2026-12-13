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
import re
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from spacemarches.models import (
    HexChallengeItem,
    HexSession,
    HexTile,
    HexTileClaim,
    HexSteward,
)
from spacemarches.services import hex_engine
from spacemarches.services.hex_engine import MAX_GRID_RADIUS, MIN_GRID_RADIUS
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
        # The smallest supported radius (D37). This used to be a radius-2 board because 2 was
        # under the cap and cheap to think about; the floor moved to 3, and a fixture below the
        # floor is a board the resize control it is here to exercise will no longer shrink.
        self.session = make_session(
            mode="goals_map", grid_radius=MIN_GRID_RADIUS, created_by=self.owner, title="Original"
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

    def test_staff_holds_storyteller_authority_on_a_board_they_do_not_own(self):
        """D42: the **fourth** way to hold it, and the only one that is not about this board."""
        staff = User.objects.create_user(username="board-staff", password="pw", is_staff=True)
        staff_client = Client()
        staff_client.force_login(staff)
        status, _payload = post_json(
            staff_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Staff cut"}
        )
        self.assertEqual(status, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "Staff cut")
        # And it is staff, not everybody: a signed-in stranger still cannot.
        status, _payload = post_json(
            self.stranger_client, self.url("api_hex_board_update"), {"action": "rename", "title": "Not mine"}
        )
        self.assertEqual(status, 403)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "Staff cut")

    def test_staff_may_not_name_co_storytellers(self):
        """`is_owner` is untouched by D42 — naming co-Storytellers stays the creator's alone (D11)."""
        staff = User.objects.create_user(username="naming-staff", password="pw", is_staff=True)
        staff_client = Client()
        staff_client.force_login(staff)
        status, _payload = post_json(
            staff_client, self.url("api_hex_stewards"), {"action": "add", "username": self.stranger.username}
        )
        self.assertEqual(status, 403)
        self.assertFalse(HexSteward.objects.exists())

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


class DrawerLayoutTests(BoardEditTestCase):
    """The tile panel: what a reader can *reach* (D38, `docs/mesh-app.md` §24.11).

    A CSS/JS change, pinned where it can be pinned. The panel scrolled its *body* and clipped its
    *foot* — and the foot holds the claim button, the Storyteller toggles, the node editor, the
    chart and document forms, the submission rail and the curator picker, so on a phone the last
    options sat below the bottom of a panel that could not scroll to them. These two tests hold the
    structure that makes the whole panel reachable, and the picker being a selector rather than a
    box with a scrollbar of its own.
    """

    def test_the_drawer_scrolls_as_one_column_under_its_header(self):
        html = self.client.get(self.url("hex_canvas")).content.decode()
        scroll = re.search(
            r'<div class="hex-drawer-scroll"[^>]*>(.*?)</div>\s*</aside>', html, re.S
        )
        self.assertIsNotNone(scroll, "the drawer has no single scroll region")
        inner = scroll.group(1)
        self.assertIn('id="hex-drawer-body"', inner)
        self.assertIn('id="hex-drawer-foot"', inner)
        self.assertLess(
            inner.index('id="hex-drawer-body"'),
            inner.index('id="hex-drawer-foot"'),
            "the foot must sit below the body, inside the same scrolling column",
        )

    def test_the_library_picker_is_a_selector_not_a_scrolled_list(self):
        # The picker is markup the script builds, so what is pinned is the markup it *contains*: a
        # select the browser drives (with the search field and tier filter that narrow it), and no
        # list box with a scrollbar of its own.
        html = self.client.get(self.url("hex_canvas")).content.decode()
        self.assertIn('id="hex-curate-item"', html)
        self.assertNotIn("hex-curate-list", html)


class HexGridEditTests(BoardEditTestCase):
    def test_growing_the_board_adds_a_whole_ring_and_moves_nothing(self):
        self.assertEqual(self.session.tiles.count(), 37)  # radius 3
        before = {(t.q, t.r): t.target_difficulty for t in self.session.tiles.all()}
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["report"]["added"], 24)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 4)
        self.assertEqual(self.session.tiles.count(), 61)
        # This test used to assert that the tiers were *re-read* for the new shape, which was the
        # behaviour until D24/D25 and is now exactly what must not happen: a board people are
        # playing against is a record, so every surviving tile keeps its band and the added ring is
        # undefined ground (stored band 0, reading the gradient around it). Renamed with D27, when
        # creation's own law changed under it — the promise is the same one.
        after = {(t.q, t.r): t.target_difficulty for t in self.session.tiles.all()}
        for cell, band in before.items():
            self.assertEqual(after[cell], band, f"a resize re-banded {cell}")
        added = set(after) - set(before)
        self.assertEqual(len(added), 24)
        for cell in added:
            self.assertEqual(after[cell], UNCHARTED_BAND)

    def test_shrinking_the_board_removes_the_outer_ring(self):
        post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "remove_ring"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["report"]["removed"], 24)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, 3)
        self.assertEqual(self.session.tiles.count(), 37)
        self.assertFalse(self.session.tiles.filter(ring=4).exists())  # the ring that went

    def test_a_ring_carrying_a_mark_is_refused_not_dropped(self):
        player = User.objects.create_user(username="marked-player", password="pw")
        participant = make_participant(self.session, player)
        # A ring has to exist below the floor for a removal to be attempted at all (D37), so the
        # board is grown first: what is pinned here is the *mark*, not the radius.
        post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        outer = self.session.tiles.filter(ring=4).first()
        HexTileClaim.objects.create(tile=outer, participant=participant)

        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid"), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn("marks", payload["error"])
        # A refusal writes nothing: the board is still the radius it was grown to, and the marked
        # tile is still on it (D11's rule, unchanged by the range moving).
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, MIN_GRID_RADIUS + 1)
        self.assertTrue(self.session.tiles.filter(pk=outer.pk).exists())

    def test_a_knockout_ring_carrying_an_owner_is_refused(self):
        player = User.objects.create_user(username="owner-player", password="pw")
        participant = make_participant(self.session, player)
        post_json(self.owner_client, self.url("api_hex_grid"), {"action": "add_ring"})
        outer = self.session.tiles.filter(ring=4).first()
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
        # highest populated difficulty at the challenge and losing one band on each step *beyond the
        # ring that touches it* — D33's rule, which is one ring later than D25's.
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        session.tiles.update(challenge_item=None, custom_title="")
        item = make_item(self.category, "gradient-white", difficulty=4, rez_value=4)
        HexTile.objects.filter(session=session, q=0, r=0).update(
            challenge_item=item, target_difficulty=4
        )
        hex_engine.resize_grid(session, 3)

        bands = hex_engine.display_bands(hex_engine.cell_views(session.tiles.all()))
        self.assertEqual(bands[(0, 0)], 4, "the challenge's own cell")
        for coord in ((1, 0), (0, 1), (-1, 1)):
            self.assertEqual(bands[coord], 4, f"the ring touching it, at {coord}")
        for coord in ((2, 0), (0, 2), (-2, 2)):
            self.assertEqual(bands[coord], 3, f"two steps out at {coord}")
        for coord in ((3, 0), (-3, 3)):
            self.assertEqual(bands[coord], 2, f"three steps out at {coord}")
        # Nothing on an R3 board is out of reach of a White at its centre — four steps is the whole
        # reach of White and R3 has three — so the boundary itself is pinned where it can show, on an
        # R5 board, by `test_hex_bingo.test_the_band_fades_one_step_at_a_time`.

    def test_a_board_with_nothing_placed_has_no_gradient(self):
        # Extrapolation reads challenges; with none placed there is nothing to read, so grown ground
        # stays Uncharted rather than inventing a difficulty. A band is never a guess (D25).
        session = make_session(mode="bingo_standard", grid_radius=2, created_by=self.owner)
        session.tiles.update(challenge_item=None, custom_title="")
        hex_engine.resize_grid(session, 3)

        bands = hex_engine.display_bands(hex_engine.cell_views(session.tiles.all()))
        self.assertEqual(set(bands.values()), {UNCHARTED_BAND})

    def test_growing_then_shrinking_gives_the_board_back_unchanged(self):
        # The reported symptom: removing the row restored the board's shape but not its contents.
        # The round trip is the cheapest statement of the whole invariant.
        session = make_session(
            mode="bingo_standard", grid_radius=MIN_GRID_RADIUS, created_by=self.owner
        )
        before = {
            (t.q, t.r): (t.target_difficulty, t.challenge_item_id)
            for t in session.tiles.all()
        }

        hex_engine.resize_grid(session, MIN_GRID_RADIUS + 1)
        report = hex_engine.resize_grid(session, MIN_GRID_RADIUS)

        self.assertEqual(report["removed"], 24)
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

        # The floor is the *supported* floor (D37), so the smallest board is the one that cannot
        # shrink -- and a board built before the range moved is left alone by this test either way.
        session = make_session(
            mode="goals_map", grid_radius=MIN_GRID_RADIUS, created_by=self.owner
        )
        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid", session=session), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn(f"smallest grid (R{MIN_GRID_RADIUS})", payload["error"])
        session.refresh_from_db()
        self.assertEqual(session.grid_radius, MIN_GRID_RADIUS)
        self.assertEqual(session.tiles.count(), 37)  # nothing was removed

    def test_a_board_built_before_the_range_moved_can_only_grow(self):
        # Legacy boards are not refused anything they can still be: a radius-2 board (an old one
        # from the Discord command, or any board made before D37) may be grown up into the range,
        # and may not be shrunk further out of it. Silently shrinking one would be the range
        # decision applied backwards, months after somebody was playing on it.
        legacy = make_session(mode="goals_map", grid_radius=2, created_by=self.owner)
        status, _payload = post_json(
            self.owner_client, self.url("api_hex_grid", session=legacy), {"action": "add_ring"}
        )
        self.assertEqual(status, 200)
        legacy.refresh_from_db()
        self.assertEqual(legacy.grid_radius, 3)

        status, payload = post_json(
            self.owner_client, self.url("api_hex_grid", session=legacy), {"action": "remove_ring"}
        )
        self.assertEqual(status, 400)
        self.assertIn(f"smallest grid (R{MIN_GRID_RADIUS})", payload["error"])
        legacy.refresh_from_db()
        self.assertEqual(legacy.grid_radius, 3)

    def test_the_engine_refuses_a_radius_the_grid_does_not_allow(self):
        # The service's two clear refusals sit in front of this guard; the guard itself is what a
        # caller reaching the engine directly still meets, so it stays pinned on its own terms.
        with self.assertRaises(ValueError) as caught:
            hex_engine.resize_grid(self.session, MAX_GRID_RADIUS + 1)
        self.assertIn(f"between {MIN_GRID_RADIUS} and {MAX_GRID_RADIUS}", str(caught.exception))
        with self.assertRaises(ValueError):
            hex_engine.resize_grid(self.session, MIN_GRID_RADIUS - 1)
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
        self.assertEqual(self.session.tiles.count(), 37)

    def test_a_stranger_may_not_edit_the_grid(self):
        status, _payload = post_json(
            self.stranger_client, self.url("api_hex_grid"), {"action": "add_ring"}
        )
        self.assertEqual(status, 403)
        self.session.refresh_from_db()
        self.assertEqual(self.session.grid_radius, MIN_GRID_RADIUS)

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

    def test_the_manage_panel_offers_exactly_the_modes_the_field_has(self):
        """Read out of the *approval* select, not the page (rule 28).

        The page carries several selects — the status one, the tier pickers, the library picker —
        and a scrape of every `<option value="...">` would pass on another control's values.
        """
        self.session.chart_approval = HexSession.CHART_APPROVAL_ALL
        self.session.save(update_fields=["chart_approval"])
        page = self.owner_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        html = page.content.decode()
        select = re.search(r'<select id="hex-manage-approval"[^>]*>(.*?)</select>', html, re.S)
        self.assertIsNotNone(select, "the manage panel has no approval control")
        options = re.findall(r'<option value="([^"]+)"', select.group(1))
        self.assertEqual(options, [value for value, _label in HexSession.CHART_APPROVAL_CHOICES])
        for winner in re.findall(r'<option value="([^"]+)" selected>', select.group(1)):
            self.assertEqual(winner, HexSession.CHART_APPROVAL_ALL)
        self.assertIn("Storyteller Approve All", select.group(1))

    def test_staff_gets_the_panel_but_not_the_creators_powers(self):
        """D42 widens `is_storyteller`, not `is_owner`: the panel appears, the naming does not."""
        staff = User.objects.create_user(username="panel-staff", password="pw", is_staff=True)
        staff_client = Client()
        staff_client.force_login(staff)
        page = staff_client.get(reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code}))
        self.assertContains(page, "Board · Storyteller")
        self.assertContains(page, 'id="hex-manage-approval"')
        self.assertNotContains(page, 'id="hex-steward-name"')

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


class HexContentCurationTests(BoardEditTestCase):
    """D26: curating a board's content after it exists.

    A board could be built but never *filled* — `TILE_FIELDS` carried custom text, a tier and a
    state, and no field carried content, so the library could only grow and the only way onto a
    node was the build-time pass. These pin the two powers that meet here and must not blur:
    **placing** a challenge on a node is the board Storyteller's, **editing or retiring** the
    library item is its author's or staff's — D26a and D26c.
    """

    def setUp(self):
        super().setUp()
        self.author = User.objects.create_user(username="author", password="pw")
        self.author_client = Client()
        self.author_client.force_login(self.author)
        self.staff = User.objects.create_user(username="staff", password="pw", is_staff=True)
        self.staff_client = Client()
        self.staff_client.force_login(self.staff)
        # REZ deliberately differs from the tier (3 vs 2), so a test can show editing one leaves the
        # other alone — and both are on the product's ladder, which is what a real row holds.
        self.mine = make_item(self.category, "mine", 3, 2, "Mine", created_by=self.author)
        self.theirs = make_item(self.category, "theirs", 1, 1, "Theirs", created_by=self.owner)
        self.curate_url = self.url("api_hex_curate")
        self.library_url = self.url("api_hex_library")

    def curate(self, client, payload):
        return post_json(client, self.curate_url, payload)

    def place(self, client, item, q=0, r=0):
        return self.curate(client, {"action": "place", "q": q, "r": r, "item_id": item.id})

    def get_json(self, client, url):
        response = client.get(url)
        return response.status_code, response.json()

    # ---- placing and clearing: the board Storyteller's power (D26a) ----

    def test_a_stranger_may_not_place_and_nothing_is_written(self):
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        before = (tile.challenge_item_id, tile.target_difficulty)
        status, payload = self.place(self.stranger_client, self.mine)
        self.assertEqual(status, 403)
        self.assertIn("Storyteller", payload["error"])
        tile.refresh_from_db()
        self.assertEqual((tile.challenge_item_id, tile.target_difficulty), before)

    def test_an_anonymous_reader_may_not_place(self):
        status, _payload = self.place(self.anon_client, self.mine)
        self.assertEqual(status, 403)

    def test_a_co_storyteller_may_place(self):
        self.grant_steward()
        status, payload = self.place(self.steward_client, self.mine)
        self.assertEqual(status, 200)
        self.assertEqual(payload["tile"]["challenge_item"]["id"], self.mine.id)

    def test_the_answers_node_carries_the_band_the_cell_is_drawn_in(self):
        """The board payload and the single node in the answer come from one read — a bug pass fix.

        Recomputing the node beside the board payload reads `session.tiles.all()`, which a
        prefetched session answers from the board as it was *before* the write, so the response's
        `display_tier` was the cell's previous band. The two must be the same answer.
        """
        status, payload = self.place(self.owner_client, self.mine)
        self.assertEqual(status, 200)
        row = [t for t in payload["board"]["tiles"] if (t["q"], t["r"]) == (0, 0)][0]
        self.assertEqual(payload["tile"], row)
        self.assertEqual(payload["tile"]["display_tier"], self.mine.difficulty)

    def test_the_storyteller_places_a_challenge_and_the_band_comes_with_it(self):
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertNotEqual(tile.challenge_item_id, self.mine.id)
        status, payload = self.place(self.owner_client, self.mine)
        self.assertEqual(status, 200)
        tile.refresh_from_db()
        self.assertEqual(tile.challenge_item_id, self.mine.id)
        # D14/Q8: a cell's name is `<Tier>-<Letter>`, so the band the *item* names is the band the
        # node must carry. A node holding a Red challenge and calling itself Green says two things.
        self.assertEqual(tile.target_difficulty, self.mine.difficulty)
        self.assertEqual(payload["tile"]["challenge_item"]["title"], "Mine")
        self.assertEqual(payload["tile"]["display_tier"], self.mine.difficulty)
        # The owner is not the item's author, so the edit form must not be offered to them.
        self.assertFalse(payload["tile"]["challenge_item"]["can_edit"])

    def test_placing_an_item_moves_the_node_out_of_the_tier_it_happened_to_be_in(self):
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        HexTile.objects.filter(pk=tile.pk).update(target_difficulty=1, challenge_item=None)
        status, _payload = self.place(self.owner_client, self.mine)
        self.assertEqual(status, 200)
        tile.refresh_from_db()
        self.assertEqual(tile.target_difficulty, 3)

    def test_clearing_a_node_returns_its_ground_to_undefined_and_keeps_its_text(self):
        HexTile.objects.filter(session=self.session, q=0, r=0).update(
            custom_title="Old words", custom_body_md="Body", challenge_item=self.mine,
            target_difficulty=3,
        )
        status, payload = self.curate(self.owner_client, {"action": "clear", "q": 0, "r": 0})
        self.assertEqual(status, 200)
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        self.assertIsNone(tile.challenge_item_id)
        # Band 0, not a remembered 3: the cell must stop claiming a difficulty nothing on it
        # supports, so it reads the gradient around it again (D22a/D25).
        self.assertEqual(tile.target_difficulty, UNCHARTED_BAND)
        self.assertEqual(tile.custom_title, "Old words")
        self.assertIsNone(payload["tile"].get("challenge_item"))

    def test_a_node_that_is_not_on_this_board_is_refused(self):
        status, payload = self.place(self.owner_client, self.mine, q=99, r=99)
        self.assertEqual(status, 400)
        # The endpoint answers for the board it was addressed to before the service sees a tile:
        # a coordinate the board has no node at is "no such tile", not "you may not".
        self.assertIn("on this board", payload["error"])

    def test_a_retired_challenge_cannot_be_placed_and_the_words_say_which_kind_of_no(self):
        HexChallengeItem.objects.filter(pk=self.mine.pk).update(is_active=False)
        status, payload = self.place(self.owner_client, self.mine)
        self.assertEqual(status, 400)
        # "Retired" and "no such challenge" are different problems with different fixes.
        self.assertIn("retired", payload["error"])

    def test_placing_a_challenge_that_does_not_exist_is_refused(self):
        status, payload = self.curate(
            self.owner_client, {"action": "place", "q": 0, "r": 0, "item_id": 999999}
        )
        self.assertEqual(status, 400)
        self.assertIn("No such challenge", payload["error"])

    def test_an_archived_board_accepts_no_placement(self):
        post_json(self.owner_client, self.url("api_hex_board_update"), {"action": "archive"})
        status, _payload = self.place(self.owner_client, self.mine)
        self.assertEqual(status, 400)

    # ---- editing a library challenge: its author's or staff's power (D26c) ----

    def test_the_author_edits_their_own_challenge_and_a_stranger_cannot(self):
        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id,
            "fields": {"title": "  Reworded  ", "rez_value": 4},
        })
        self.assertEqual(status, 200)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.title, "Reworded")
        self.assertEqual(self.mine.rez_value, 4)
        # Rewriting the score did not rewrite the tier with it.
        self.assertEqual(self.mine.difficulty, 3)
        self.assertEqual(payload["library"]["title"], "Reworded")
        # `can_edit` and `mine` are two questions: staff may change anything, but only the author
        # is told the challenge is theirs.
        self.assertTrue(payload["library"]["can_edit"])
        self.assertTrue(payload["library"]["mine"])

        status, payload = self.curate(self.stranger_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"title": "Mine now"},
        })
        self.assertEqual(status, 403)
        self.assertIn("author or staff", payload["error"])
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.title, "Reworded")

    def test_a_storyteller_of_the_board_does_not_own_the_item_on_it(self):
        """The two powers are separate: placing is the board's, rewriting is the author's."""
        self.place(self.owner_client, self.mine)
        status, payload = self.curate(self.owner_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"title": "Rewritten"},
        })
        self.assertEqual(status, 403)
        self.assertIn("author or staff", payload["error"])

    def test_staff_may_edit_anyones_challenge_and_is_not_told_it_is_theirs(self):
        status, payload = self.curate(self.staff_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"title": "Staff words"},
        })
        self.assertEqual(status, 200)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.title, "Staff words")
        self.assertTrue(payload["library"]["can_edit"])
        self.assertFalse(payload["library"]["mine"])

    def test_an_edit_that_sends_nothing_is_refused(self):
        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {},
        })
        self.assertEqual(status, 400)
        self.assertIn("No change was sent.", payload["error"])
        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"slug": "renamed"},
        })
        self.assertEqual(status, 400)
        self.assertIn("Unknown field", payload["error"])
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.slug, "mine")

    def test_a_tier_must_be_a_content_band_and_rez_must_be_on_the_ladder(self):
        cases = [
            {"title": ""},
            {"title": "x" * 141},
            {"difficulty": 0},
            {"difficulty": 5},
            {"difficulty": "3"},
            {"rez_value": -1},
            {"rez_value": 0},
            {"rez_value": 5},
            {"rez_value": "3"},
            {"category": "not-a-category"},
        ]
        for fields in cases:
            status, payload = self.curate(self.author_client, {
                "action": "item_edit", "item_id": self.mine.id, "fields": fields,
            })
            self.assertEqual(status, 400, fields)
            self.assertFalse(payload["ok"], fields)
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.title, "Mine")
        self.assertEqual(self.mine.difficulty, 3)
        self.assertEqual(self.mine.rez_value, 2)

    # ---- D26d: the coupling, recorded as a stopgap ----

    def test_editing_a_challenges_tier_re_bands_every_board_holding_it(self):
        other = make_session(mode="goals_map", grid_radius=2, created_by=self.steward)
        # The subject is the re-band statement, not placement, so the holders are set up directly
        # and normalised to the item's old tier first — the build may have spread it further.
        HexTile.objects.filter(challenge_item=self.mine).update(target_difficulty=3)
        HexTile.objects.filter(session=self.session, q=0, r=0).update(
            challenge_item=self.mine, target_difficulty=3
        )
        HexTile.objects.filter(session=other, q=0, r=0).update(
            challenge_item=self.mine, target_difficulty=3
        )
        holders = HexTile.objects.filter(challenge_item=self.mine).count()
        self.assertGreaterEqual(holders, 2)

        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"difficulty": 4},
        })
        self.assertEqual(status, 200)
        self.assertEqual(payload["moved"], holders)
        self.assertEqual(
            HexTile.objects.filter(challenge_item=self.mine).exclude(target_difficulty=4).count(), 0
        )
        # The author holds no Storyteller seat on `other`; the item's tier crosses boards anyway,
        # which is exactly why it cannot go through the per-node endpoint.
        self.assertFalse(HexSteward.objects.filter(session=other, user=self.author).exists())

    def test_a_tier_edit_that_changes_nothing_moves_nothing(self):
        self.place(self.owner_client, self.mine)
        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"difficulty": 3},
        })
        self.assertEqual(status, 200)
        self.assertEqual(payload["moved"], 0)

    def test_an_edit_that_is_not_a_tier_change_touches_no_tile(self):
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        HexTile.objects.filter(pk=tile.pk).update(challenge_item=None, target_difficulty=1)
        self.place(self.owner_client, self.mine)
        self.assertEqual(HexTile.objects.get(pk=tile.pk).target_difficulty, 3)
        status, payload = self.curate(self.author_client, {
            "action": "item_edit", "item_id": self.mine.id, "fields": {"title": "Renamed"},
        })
        self.assertEqual(status, 200)
        self.assertEqual(payload["moved"], 0)
        self.assertEqual(HexTile.objects.get(pk=tile.pk).target_difficulty, 3)

    # ---- retiring is a flag, not a delete (D26c) ----

    def test_retiring_leaves_every_board_carrying_it_reading_exactly_as_it_did(self):
        self.place(self.owner_client, self.mine)
        before = HexTile.objects.get(session=self.session, q=0, r=0)
        status, _payload = self.curate(
            self.author_client, {"action": "item_retire", "item_id": self.mine.id}
        )
        self.assertEqual(status, 200)
        after = HexTile.objects.get(pk=before.pk)
        self.assertEqual(after.challenge_item_id, self.mine.id)
        self.assertEqual(after.target_difficulty, before.target_difficulty)
        self.mine.refresh_from_db()
        self.assertFalse(self.mine.is_active)
        self.assertTrue(HexChallengeItem.objects.filter(pk=self.mine.pk).exists())

    def test_retiring_twice_is_refused_and_restoring_brings_it_back(self):
        self.curate(self.author_client, {"action": "item_retire", "item_id": self.mine.id})
        status, payload = self.curate(
            self.author_client, {"action": "item_retire", "item_id": self.mine.id}
        )
        self.assertEqual(status, 400)
        self.assertIn("already retired", payload["error"])

        status, payload = self.curate(
            self.author_client, {"action": "item_restore", "item_id": self.mine.id}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["library"]["is_active"])
        status, payload = self.curate(
            self.author_client, {"action": "item_restore", "item_id": self.mine.id}
        )
        self.assertEqual(status, 400)
        self.assertIn("already", payload["error"])

    def test_a_stranger_may_not_retire_a_challenge(self):
        status, _payload = self.curate(
            self.stranger_client, {"action": "item_retire", "item_id": self.mine.id}
        )
        self.assertEqual(status, 403)
        self.mine.refresh_from_db()
        self.assertTrue(self.mine.is_active)

    # ---- the endpoint's own contract ----

    def test_an_unknown_action_is_refused_and_names_the_ones_it_accepts(self):
        status, payload = self.curate(self.owner_client, {"action": "delete_everything"})
        self.assertEqual(status, 400)
        for word in ("place", "clear", "item_edit", "item_retire", "item_restore"):
            self.assertIn(word, payload["error"])

    def test_a_body_that_is_not_json_is_refused(self):
        response = self.owner_client.post(
            self.curate_url, data="not json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("JSON", response.json()["error"])

    def test_the_curation_door_is_a_post_and_the_library_is_a_get(self):
        self.assertEqual(self.owner_client.get(self.curate_url).status_code, 405)
        self.assertEqual(
            self.owner_client.post(
                self.library_url, data="{}", content_type="application/json"
            ).status_code,
            405,
        )

    # ---- the library listing (D4: the catalogue is public) ----

    def test_the_library_lists_by_tier_and_is_readable_without_signing_in(self):
        for n in range(3):
            make_item(self.category, f"t4-{n}", 4, 2, f"Tier four {n}", created_by=self.author)
        status, listing = self.get_json(self.anon_client, self.library_url + "?tier=4")
        self.assertEqual(status, 200)
        self.assertTrue(listing["items"])
        self.assertEqual({it["difficulty"] for it in listing["items"]}, {4})
        # `can_edit` is answered for the anonymous reader rather than dropped: nobody owns it.
        self.assertEqual({it["can_edit"] for it in listing["items"]}, {False})

    def test_the_library_hides_retired_challenges_from_everyone(self):
        HexChallengeItem.objects.filter(pk=self.mine.pk).update(is_active=False)
        status, listing = self.get_json(self.author_client, self.library_url)
        self.assertEqual(status, 200)
        self.assertNotIn(self.mine.id, [it["id"] for it in listing["items"]])

    def test_a_charters_catalogue_leaves_out_what_the_board_already_carries(self):
        """D39: a challenge standing on a node is this board's content — a charter may not chart it.

        Filtered **in the endpoint**, and a locked node is the reason: the board payload leaves out
        the content of a node a reader may not see, so a filter in the drawer would offer this item
        and learn about the hidden node only by being refused. (The first version of this filter was
        written in the template, read a JavaScript global named `board` that does not exist, and so
        filtered nothing at all — found in the browser check on 2026-12-11, which is why the rule
        lives here where a test owns the value and not the source text.)
        """
        self.place(self.owner_client, self.mine)  # the Storyteller puts it on the centre node
        tile = HexTile.objects.get(session=self.session, q=0, r=0)
        tile.state = "locked"
        tile.save(update_fields=["state"])

        status, listing = self.get_json(self.stranger_client, self.library_url)
        self.assertEqual(status, 200)
        listed = [it["id"] for it in listing["items"]]
        self.assertNotIn(self.mine.id, listed, "a challenge on a hidden node is still on the board")
        self.assertIn(self.theirs.id, listed)

    def test_the_storytellers_catalogue_is_the_whole_library(self):
        """Placing one challenge on two nodes is the curator's to do, so their list is unfiltered."""
        self.place(self.owner_client, self.mine)
        status, listing = self.get_json(self.owner_client, self.library_url)
        self.assertEqual(status, 200)
        self.assertIn(self.mine.id, [it["id"] for it in listing["items"]])

    def test_the_library_search_reads_title_and_description(self):
        for n in range(2):
            make_item(self.category, f"found-{n}", 2, 1, f"Tier four {n}", created_by=self.author)
        make_item(self.category, "unfound", 2, 1, "Something else", created_by=self.author)
        status, listing = self.get_json(self.owner_client, self.library_url + "?q=Tier+four")
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["items"]), 2)
        self.assertTrue(all("Tier four" in it["title"] for it in listing["items"]))

    def test_a_full_page_says_it_stopped(self):
        for n in range(3):
            make_item(self.category, f"page-{n}", 2, 1, f"Paged {n}", created_by=self.author)
        with patch("spacemarches.hex_views.LIBRARY_PAGE", 2):
            status, listing = self.get_json(self.owner_client, self.library_url)
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["items"]), 2)
        self.assertTrue(listing["truncated"])
        with patch("spacemarches.hex_views.LIBRARY_PAGE", 200):
            status, listing = self.get_json(self.owner_client, self.library_url)
        self.assertFalse(listing["truncated"])

    def test_the_library_carries_the_categories_the_edit_form_needs(self):
        status, listing = self.get_json(self.owner_client, self.library_url)
        self.assertEqual(status, 200)
        self.assertIn(self.category.slug, [c["slug"] for c in listing["categories"]])

    def test_a_nonsense_board_code_is_a_404_not_an_empty_library(self):
        url = reverse("spacemarches:api_hex_library", kwargs={"code": "ZZZZZZ"})
        self.assertEqual(self.owner_client.get(url).status_code, 404)
        curate = reverse("spacemarches:api_hex_curate", kwargs={"code": "ZZZZZZ"})
        self.assertEqual(
            self.owner_client.post(curate, data="{}", content_type="application/json").status_code,
            404,
        )

    # ---- the drawer's door ----

    def test_the_board_page_arms_the_curation_door_for_a_storyteller_only(self):
        canvas = reverse("spacemarches:hex_canvas", kwargs={"code": self.session.code})
        page = self.owner_client.get(canvas)
        self.assertContains(page, "var CURATE_URL =")
        self.assertContains(page, "Curate this node")
        # The section is drawn from `CAN_EDIT`, which the template derives from these two flags
        # rather than printing — so the flags are what a page can be asked about.
        self.assertContains(page, "var IS_STORYTELLER = true")
        self.assertContains(page, "var IS_ARCHIVED = false")
        stranger = self.stranger_client.get(canvas)
        self.assertContains(stranger, "var IS_STORYTELLER = false")
