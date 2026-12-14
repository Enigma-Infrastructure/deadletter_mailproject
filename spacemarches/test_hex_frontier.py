"""The frontier: the unclaimed ground at the fog line (D44, D58).

The pins here are about a **law**, not a feature: which tiles the frontier is, and the three things
that would silently change the answer — a claimed tile standing on the line, a charted tile sitting
under the fog, and a board with no fog at all.

Every pin states the answer, not the text of the thing computing it. The law is small enough that
a typo in the predicate would still pass a test that asserted the code's shape, and the shapes that
matter here are exactly the ones a reader is most tempted to take on faith: that the frontier has
both sides of the line, that it excludes what somebody holds, and that it needs no field.
"""
from __future__ import annotations

import inspect

from django.test import TestCase

from spacemarches.models import HexCategory, HexChallengeItem, HexParticipant, HexTile, HexTileClaim
from spacemarches.services import hex_engine


def make_category(slug="infosec-intrusion", name="Infosec & Mesh Intrusion"):
    return HexCategory.objects.create(
        slug=slug, name=name, icon="*", color_hex="#00E5FF", sort_order=0
    )


def make_item(category, slug, difficulty=1):
    return HexChallengeItem.objects.create(
        category=category,
        slug=slug,
        title=f"Item {slug}",
        description_md="Test objective.",
        difficulty=difficulty,
        rez_value=1,
        is_active=True,
    )


def make_session(*, mode="goals_map", grid_radius=3):
    return hex_engine.create_hex_session(mode=mode, grid_radius=grid_radius)


def frontier_coords(session):
    return {(t.q, t.r) for t in hex_engine.frontier_tiles(session)}


def make_participant(session, name="A-Wiz"):
    return HexParticipant.objects.create(session=session, display_name=name, user=None)


class FrontierLawTests(TestCase):
    """The law: on the fog line, and unclaimed."""

    def test_a_fresh_fogged_board_has_a_frontier_at_the_fog_line(self):
        # Radius 2 is 19 tiles: the centre, 6 in ring 1, 12 in ring 2. On a goals_map board the
        # centre is open and the other 18 are fogged, so the line is the centre plus the six ring-1
        # tiles -- the six are fogged and touch the centre, the centre is clear and touches them.
        session = make_session(mode="goals_map", grid_radius=3)
        coords = frontier_coords(session)
        self.assertEqual(len(coords), 7)
        self.assertIn((0, 0), coords)
        for dq, dr in hex_engine.AXIAL_DIRECTIONS:
            self.assertIn((dq, dr), coords)

    def test_the_frontier_has_both_sides_of_the_line(self):
        # Not an edge of *claimed* ground and not "the uncharted tiles": it is the two tiles that
        # straddle the fog line. A frontier player stands on the disclosed side, because a chart
        # can only land where a player can already see.
        session = make_session(mode="goals_map", grid_radius=3)
        tiles = {t.id: t for t in hex_engine.frontier_tiles(session)}
        states = {t.state for t in tiles.values()}
        self.assertEqual(states, {"locked", "open"})

    def test_a_charted_tile_can_be_in_the_frontier(self):
        # The board is born charted everywhere and the fog HIDES it: `allocate_challenges` runs on
        # the same objects `_initial_tile_state` set to "locked" and never looks at `state`. So a
        # fogged tile carries a challenge, which is why the frontier is ground nobody has *reached*
        # rather than ground nobody has written on.
        session = make_session(mode="goals_map", grid_radius=3)
        fogged = HexTile.objects.filter(session=session, state="locked")
        self.assertTrue(fogged.exists())
        target = fogged.first()
        target.challenge_item = make_item(make_category(), "fogged-chart")
        target.save(update_fields=["challenge_item"])
        self.assertIn((target.q, target.r), frontier_coords(session))

    def test_the_builder_places_content_on_fogged_tiles(self):
        # The structural fact behind the pin above, asserted where it is true rather than arranged
        # by hand: with a full pool the allocation puts content on ground that is still behind fog.
        category = make_category()
        for difficulty in (1, 2, 3, 4):
            make_item(category, f"item-{difficulty}", difficulty=difficulty)
        session = make_session(mode="goals_map", grid_radius=3)
        self.assertTrue(
            HexTile.objects.filter(session=session, state="locked", challenge_item__isnull=False).exists()
        )

    def test_a_claimed_tile_standing_on_the_line_is_not_the_frontier(self):
        # Somebody already holds it, so it is not frontier however close it is to the fog.
        session = make_session(mode="goals_map", grid_radius=3)
        participant = make_participant(session)
        hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        # The centre's neighbours are open now, so the ring-1 tiles are on the line and claimable.
        ring1 = hex_engine.get_neighbors(session, 0, 0)[0]
        hex_engine.claim_or_knockout_tile(session, participant, ring1.q, ring1.r)
        coords = frontier_coords(session)
        self.assertNotIn((ring1.q, ring1.r), coords)
        self.assertTrue(coords, "the line is still there; only the held tile left it")

    def test_a_claimed_tile_is_excluded_for_everybody(self):
        # The frontier is collective: one player's mark takes the tile off everyone's frontier.
        # There is no viewer to ask about, which is the whole of Q41's reversal.
        session = make_session(mode="goals_map", grid_radius=3)
        first = make_participant(session, "A-Wiz")
        second = make_participant(session, "Wiz")
        hex_engine.claim_or_knockout_tile(session, first, 0, 0)
        ring1 = hex_engine.get_neighbors(session, 0, 0)[0]
        hex_engine.claim_or_knockout_tile(session, second, ring1.q, ring1.r)
        self.assertNotIn((ring1.q, ring1.r), frontier_coords(session))
        self.assertTrue(HexTileClaim.objects.filter(tile__session=session).exists())

    def test_a_board_with_no_fog_has_no_frontier(self):
        # D58: the frontier is a fog property, and D44's "if enabled" is the switch. `bingo_standard`
        # and the contested modes have no fogged tiles, so they have no line.
        for mode in ("bingo_standard", "bingo_knockout"):
            with self.subTest(mode=mode):
                session = make_session(mode=mode, grid_radius=3)
                self.assertEqual(hex_engine.frontier_tiles(session), [])

    def test_the_frontier_takes_no_viewer(self):
        # Q41 fell: fog is a tile property, so there is no per-reader fog to compute and the
        # function has nowhere to take a reader. The signature is the pin, because a viewer added
        # later would be invisible in a render and in every result.
        self.assertEqual(
            list(inspect.signature(hex_engine.frontier_tiles).parameters), ["session"]
        )

    def test_the_frontier_needs_no_field(self):
        # D57: the frontier is a derivation, so there is nowhere on the model to store it. If this
        # fails, something has added a field that the law does not need.
        field_names = {f.name for f in HexTile._meta.get_fields()}
        self.assertNotIn("frontier", field_names)
        self.assertNotIn("is_frontier", field_names)

    def test_the_frontier_survives_a_resize(self):
        # D57: derived, and robust for board size changes -- correct the moment `resize_grid` adds
        # a ring, because there is no second copy to update.
        session = make_session(mode="goals_map", grid_radius=3)
        participant = make_participant(session)
        hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        before = frontier_coords(session)
        hex_engine.resize_grid(session, 4)
        after = frontier_coords(session)
        self.assertTrue(before <= after, "the old line is still the line")
        # The new ring is fogged and the ring inside it is fogged too, so it adds no line: the
        # frontier is the edge of what is DISCLOSED, and growing the board discloses nothing.
        new_ring = {(t.q, t.r) for t in HexTile.objects.filter(session=session, ring=4)}
        self.assertTrue(new_ring, "the resize added a ring")
        self.assertEqual(new_ring & after, set())

    def test_the_frontier_of_an_empty_board_is_empty(self):
        session = make_session(mode="goals_map", grid_radius=3)
        for tile in HexTile.objects.filter(session=session):
            tile.state = "locked"
            tile.save(update_fields=["state"])
        # Every tile fogged is not "no fog": there is still no clear ground to put a line against.
        self.assertEqual(hex_engine.frontier_tiles(session), [])
