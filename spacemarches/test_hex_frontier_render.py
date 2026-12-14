"""The front line, drawn (D69, §51).

D58 derived the frontier; D61 let one gate read it; nothing had ever *shown* it. Two renderers draw
it — the server's SVG and the client's re-render — and neither of them owns the law: the view hands
the renderer the same `frontier_nodes` the payload carries, and the client reads those rows out of
that same payload.

Two things had to be measured rather than assumed, and both came out against the obvious guess.

The claim clause — **a claimed tile beside the fog is on the line and not in the frontier** — does
not bite on the ordinary path at all: marking a node unlocks its fogged neighbours, so a marked node
leaves the *line* rather than merely the frontier, and **the drawn line is solid in normal play**.
The gap needs the one path that puts a held tile beside fog again: a Storyteller re-locking a node
next to ground somebody holds.

And `frontier_tiles`' own docstring paraphrased its rule as "one of its neighbours is fogged and
another is not", which describes a mixed neighbourhood. The code tests each edge and adds both
endpoints, so the centre of a fresh `goals_map` board — all six of whose neighbours are fogged — is
on the line. Nothing noticed while the frontier was only read; D69 draws it and the ring landed on a
cell the paraphrase excluded. The docstring is corrected in place in this commit, and both findings
are pinned below.
"""
from __future__ import annotations

import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase

from spacemarches.models import HexParticipant, HexTile
from spacemarches.services import hex_engine
from spacemarches.services.hex_svg import render_hex_svg
from spacemarches.test_hex_pane_fog import (
    TEMPLATE,
    _function_spans,
    _script_regions,
    _without_comments,
)

VIEWS = Path(settings.BASE_DIR) / "spacemarches/hex_views.py"
TILE_GROUP = re.compile(r'<g class="hex-tile[^>]*>')


def make_participant(session, name="A-Wiz"):
    return HexParticipant.objects.create(session=session, display_name=name, user=None)


def marked_cells(svg):
    """The cells an SVG rings as the front line, read off `data-frontier` — the same attribute the
    client sets, so a pin here and a pin on the template are pins on one contract."""
    cells = set()
    for tag in TILE_GROUP.findall(svg):
        if 'data-frontier="1"' not in tag:
            continue
        q, r = re.search(r'data-q="(-?\d+)" data-r="(-?\d+)"', tag).groups()
        cells.add((int(q), int(r)))
    return cells


def on_the_line(session):
    """The line itself, recomputed from the definition rather than asked of the engine.

    A pin should assert the **answer**, not the text of the thing that computes it. This is what lets
    the tests below tell *not in the frontier* apart from *not on the line* — the whole distinction
    D69 draws.
    """
    tiles = {(t.q, t.r): t for t in session.tiles.all()}
    fog = {coord for coord, tile in tiles.items() if tile.state == "locked"}
    line = set()
    for (q, r) in tiles:
        for dq, dr in hex_engine.AXIAL_DIRECTIONS:
            neighbour = (q + dq, r + dr)
            if neighbour in tiles and ((q, r) in fog) != (neighbour in fog):
                line.add((q, r))
                break
    return line


def the_frontier(session):
    return {(t.q, t.r) for t in hex_engine.frontier_tiles(session)}


def fogged_board(radius=3):
    return hex_engine.create_hex_session(mode="goals_map", grid_radius=radius)


class TheDrawnLineTests(TestCase):
    def test_the_svg_rings_exactly_the_engines_frontier(self):
        session = fogged_board()
        frontier = the_frontier(session)
        # The fixture, stated so a change to the fog is a failure and not a silent re-baselining: a
        # fresh goals_map board discloses the centre alone, so the line is the centre plus the six
        # ring-1 cells across from it.
        self.assertEqual(len(frontier), 7, "the fixture moved: a fresh goals_map r3 has 7")
        self.assertEqual(marked_cells(render_hex_svg(session, frontier=frontier)), frontier)

    def test_a_renderer_that_is_handed_no_frontier_rings_nothing(self):
        # The renderer draws what it is given, so "no frontier" comes out as nothing rather than as a
        # guess: it has no way to invent a line.
        self.assertEqual(marked_cells(render_hex_svg(fogged_board())), set())

    def test_no_fog_means_no_line(self):
        # D58's switch. The frontier is a fog property, so a board without fog has no line at all —
        # and the renderer, handed the empty answer, must draw none.
        session = hex_engine.create_hex_session(mode="bingo_standard", grid_radius=3)
        self.assertEqual(the_frontier(session), set())
        self.assertEqual(
            marked_cells(render_hex_svg(session, frontier=the_frontier(session))), set()
        )

    def test_the_view_does_not_move_the_line(self):
        """**The invariant worth having.** A Storyteller sees through the fog (`include_locked`) and a
        player does not, so anything derived from the *view* would draw one line for the Storyteller
        and another for the table. The frontier is not a view (D58: "no viewer parameter, because
        there is no per-reader fog to compute"), and this is what catches a renderer that starts
        working it out from `locked` instead of being handed it — D63's defect class, one more time.
        """
        session = fogged_board()
        frontier = the_frontier(session)
        seen = marked_cells(render_hex_svg(session, include_locked=True, frontier=frontier))
        unseen = marked_cells(render_hex_svg(session, include_locked=False, frontier=frontier))
        self.assertEqual(seen, unseen)
        self.assertEqual(seen, frontier)

    def test_marking_a_tile_moves_the_line_past_it(self):
        """**The measurement that decided the drawing.** Marking unlocks the fogged neighbours (the
        engine returns that in its own words), so a marked node stops being beside fog and leaves the
        *line*, not merely the frontier. The line therefore comes out **solid**, and the law's second
        clause is not what a reader sees.
        """
        session = fogged_board()
        participant = make_participant(session)
        self.assertEqual(len(the_frontier(session)), 7, "the fixture moved")
        result = hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        # The mechanism, in the engine's own words, so a change to it fails here rather than in a
        # drawing nobody predicted.
        self.assertTrue(
            any("Unlocked" in event for event in result["events"]),
            "a mark no longer unlocks its fogged neighbours: %r" % (result["events"],),
        )
        self.assertNotIn((0, 0), on_the_line(session), "the marked node should be off the line")
        frontier = the_frontier(session)
        self.assertNotIn((0, 0), frontier)
        self.assertEqual(len(frontier), 18, "the line moved out to ring 1 + ring 2")
        self.assertEqual(
            len(frontier), len(on_the_line(session)), "the line is solid: nothing was withheld"
        )
        marked = marked_cells(render_hex_svg(session, frontier=frontier))
        self.assertEqual(marked, frontier)
        self.assertNotIn((0, 0), marked, "the line was drawn over a tile somebody holds")

    def test_the_gap_appears_when_a_held_tile_is_put_back_beside_the_fog(self):
        """**The one reachable path, and the clause it exercises.** A Storyteller can re-lock a node,
        so ground somebody holds can end up beside fog again: then it is on the line and out of the
        frontier, and the drawn line breaks exactly there. This is what the law's second clause is
        for, and what a joined stroke would have had to draw as a hole.
        """
        session = fogged_board()
        participant = make_participant(session)
        hex_engine.claim_or_knockout_tile(session, participant, 0, 0)
        HexTile.objects.filter(session=session, q=1, r=0).update(state="locked")
        self.assertIn(
            (0, 0), on_the_line(session), "the re-lock did not put the centre back on the line"
        )
        frontier = the_frontier(session)
        self.assertNotIn((0, 0), frontier, "ground somebody holds is not frontier")
        self.assertEqual(len(frontier), 17, "18 minus the held cell the clause withholds")
        marked = marked_cells(render_hex_svg(session, frontier=frontier))
        self.assertEqual(marked, frontier)
        self.assertNotIn((0, 0), marked, "the line was drawn over a tile somebody holds")

    def test_the_ring_is_a_ring_and_not_a_fill(self):
        # The mark is an outline at the cell's own radius, in the gap the 0.94 cell outline leaves, so
        # it can paint over neither the fill nor the text of either cell beside it.
        session = fogged_board()
        svg = render_hex_svg(session, frontier=the_frontier(session))
        rings = re.findall(
            r'<polygon points="([^"]+)" fill="none" stroke="#4DD0E1"[^>]*class="hex-frontier"/>', svg
        )
        self.assertEqual(len(rings), 7, "one ring per frontier cell, and no other")
        cell = re.search(r'<polygon points="([^"]+)" fill="#10161F"', svg)
        self.assertIsNotNone(cell, "the open cell's fill moved")
        self.assertNotEqual(rings[0], cell.group(1), "the ring must not be the cell's own outline")


class OneAnswerTwoRenderersTests(SimpleTestCase):
    """The canvas and the client cannot disagree, because neither owns the law: the view passes the
    renderer the payload's own `frontier_nodes` — the engine's answer — and the client reads the same
    rows out of that payload."""

    def _canvas_body(self):
        source = VIEWS.read_text(encoding="utf-8")
        found = re.search(r"def hex_canvas\(.*?\n(?=\ndef |\Z)", source, re.S)
        self.assertIsNotNone(found, "hex_canvas moved")
        return found.group(0)

    def test_the_canvas_hands_the_renderer_the_boards_own_answer(self):
        body = self._canvas_body()
        self.assertIn('board["frontier_nodes"]', body)
        self.assertIn("frontier=frontier_map", body)

    def test_the_view_re_derives_nothing(self):
        # Re-deriving it here is exactly how the two renderers would come apart: one would be drawing
        # the engine's line and the other a second opinion about it.
        self.assertNotIn("frontier_tiles", self._canvas_body())


class ThePaneDrawsTheSameLineTests(SimpleTestCase):
    """The static half: nothing here executes the pane's JavaScript, so these are shapes and rules."""

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")
        self.spans = _function_spans(_script_regions(self.source))

    def test_the_builder_marks_the_line_on_the_cell(self):
        body = _without_comments(self.spans["buildSvg"])
        self.assertIn(
            "isFrontier(tile, board)", body, "the builder must read the board it was handed"
        )
        self.assertIn("data-frontier", body)
        self.assertIn("hex-frontier", body)

    def test_the_ring_is_drawn_at_the_full_cell_radius(self):
        body = _without_comments(self.spans["buildSvg"])
        self.assertIn("hexPoints(cx, cy, size * 0.94)", body, "the cell's own outline moved")
        self.assertIsNotNone(
            re.search(r"hexPoints\(cx, cy, size\)", body),
            "the ring must sit in the gap the 0.94 cell outline leaves",
        )

    def test_the_front_line_is_read_in_exactly_one_place(self):
        """One derivation, one reader — the shape D67 gave the repeatable flag and D68 the window. A
        second reader is how the canvas and the drawer would come to disagree about where the edge of
        the known is."""
        readers = sorted(
            name for name, body in self.spans.items() if "frontier_nodes" in _without_comments(body)
        )
        self.assertEqual(readers, ["isFrontier"], "the front line is read outside its one reader")

    def test_is_frontier_takes_the_board_to_read_it_off(self):
        self.assertIn("function isFrontier(tile, source)", self.source)
