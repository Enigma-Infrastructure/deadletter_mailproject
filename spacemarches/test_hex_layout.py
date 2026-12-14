"""Text inside a hex: the fitting contract, and the two renderers that honour it.

A board is drawn three times — the server SVG, the template's JS re-render and the Pillow PNG
that Discord attaches. All three place the tier name, the coordinate and the label by the same
numbers in `services/hex_layout.py`, and none of them may let a label leave its cell: the old
`trunc_text(label, 18)` at a fixed font size did exactly that, because a character count knows
nothing about the shape of a hexagon.

The JS half cannot be executed here (it lives inside a template, not a module), so it is pinned
by reading its constants back out of the file and comparing them with the Python ones — the
strongest check available without a browser, and the browser is where the rest is verified.
"""
from __future__ import annotations

import ast
import html
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase

from spacemarches.models import HexCategory, HexChallengeItem
from spacemarches.services import hex_engine, hex_layout
from spacemarches.services.hex_layout import (
    COORD_OFFSET,
    GLYPH_WIDTH_RATIO,
    LABEL_FONT_FLOOR,
    LABEL_FONT_FRACTION,
    LABEL_SIDE_PAD,
    LABEL_TOP_GAP,
    SELECTOR_DESCENT_RATIO,
    TIER_OFFSET,
    fit_label_lines,
    fit_selector,
    generate_axial_coords,
    hex_half_width,
    hex_ring,
    label_char_budget,
    label_line_ceiling,
    label_top_offset,
    letter_for,
    selector_key,
    selector_map,
    selector_short,
    clock_offset,
    wrap_to_budgets,
)
from spacemarches.services.hex_engine import map_ring_to_difficulty
from spacemarches.services.hex_renderer import _fit_label, _load_font, _measure
from spacemarches.services.hex_svg import render_hex_svg

TEMPLATE = Path(settings.BASE_DIR) / "spacemarches" / "templates" / "spacemarches" / "simulspace_hex.html"

LONG = "Infosec & Mesh Intrusion & <the long tail of a title that will not fit>"
# Two short words, which is what the ceiling-not-a-quota test needs. It used to be the fallback
# label `Node (0,0)`; a tile with no content is `Unassigned` now (D16) and never a coordinate.
SHORT = "Mesh Node"
# Sizes a board actually renders at: a radius-2 board fills the 800x820 canvas (size ~79),
# radius 3 is about 57, and the PNG uses the same geometry at the same sizes.
REAL_SIZES = (91, 79, 57)


class HexGeometryTests(SimpleTestCase):
    """The chord a line of text is measured against."""

    def test_flat_between_the_shoulders_and_narrowing_above_them(self):
        size = 100.0
        full = 3 ** 0.5 / 2 * size  # 86.6 — the vertical sides of a pointy-top hexagon
        self.assertAlmostEqual(hex_half_width(0.0, size), full, places=6)
        self.assertAlmostEqual(hex_half_width(size / 2, size), full, places=6)
        self.assertAlmostEqual(hex_half_width(0.9 * size, size), 0.1 * 3 ** 0.5 * size, places=6)

    def test_nothing_outside_the_cell(self):
        self.assertEqual(hex_half_width(100.0, 100.0), 0.0)
        self.assertEqual(hex_half_width(140.0, 100.0), 0.0)
        self.assertEqual(hex_half_width(0.0, 0.0), 0.0)


class LabelFittingTests(SimpleTestCase):
    """`fit_label_lines` — the one rule the three renderers share."""

    def test_a_long_title_wraps_and_stays_within_the_line_ceiling(self):
        for size in REAL_SIZES:
            lines, font = fit_label_lines(LONG, size)
            self.assertTrue(lines, f"size {size} produced no lines")
            # The ceiling is the cell's own answer, not a constant (D23): bands 4, 5 … are as
            # legal as bands 1, 2, 3.
            self.assertLessEqual(len(lines), label_line_ceiling(size, font))
            self.assertGreaterEqual(font, LABEL_FONT_FLOOR)
            self.assertLessEqual(font, int(size * LABEL_FONT_FRACTION))

    def test_every_line_fits_the_chord_at_its_own_height(self):
        # The check the old character-count rule could not pass: a line is measured where it is
        # drawn, not as if the cell were a rectangle.
        inner_at = lambda size: size * 0.94  # noqa: E731 - the drawn polygon, not the radius
        for size in REAL_SIZES:
            for title in (LONG, SHORT, "SURVEILLANCE", "a b c d e f g h i j k l m n o p"):
                lines, font = fit_label_lines(title, size)
                line_h = font * hex_layout.LABEL_LINE_RATIO
                top = label_top_offset(size)
                for i, line in enumerate(lines):
                    edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h))
                    usable = 2 * hex_half_width(edge, inner_at(size)) - 2 * LABEL_SIDE_PAD
                    drawn = len(line) * font * GLYPH_WIDTH_RATIO
                    self.assertLessEqual(
                        drawn,
                        usable + 1e-9,
                        f"size {size} font {font} line {i} ({line!r}) is {drawn:.0f}px "
                        f"wide in a {usable:.0f}px band",
                    )

    def test_the_budget_comes_from_the_cell_not_from_a_constant(self):
        self.assertGreater(
            label_char_budget(91, LABEL_FONT_FLOOR, 1),
            label_char_budget(57, LABEL_FONT_FLOOR, 1),
        )

    def test_a_small_cell_shrinks_the_font_before_it_ellipsises(self):
        # 38 characters in a radius-3 cell (size ~57): small, but it fits at a smaller font.
        medium = "Infosec & Mesh Intrusion Response Team"
        lines, font = fit_label_lines(medium, 57)
        self.assertFalse(any(line.endswith("…") for line in lines))
        self.assertLess(font, int(57 * LABEL_FONT_FRACTION))
        self.assertEqual("".join(lines).replace(" ", ""), medium.replace(" ", ""))

    def test_a_title_that_used_to_be_cut_now_uses_the_room_the_cell_has(self):
        # D23: the floor font is still the floor, but the *number of lines* is the cell's own
        # answer. At every real size the old rule ellipsised this title at three lines while the
        # bands below it sat empty; now the whole 69 characters are drawn, at a font above the
        # floor, because a roomy cell holds four, five, six bands.
        for size in REAL_SIZES:
            lines, font = fit_label_lines(LONG, size)
            self.assertFalse(any(line.endswith("…") for line in lines), (size, lines))
            self.assertEqual(
                "".join(line.replace(" ", "") for line in lines),
                LONG.replace(" ", ""),
                (size, lines),
            )
            self.assertGreater(len(lines), 3, f"size {size} still stops at three: {lines}")
            self.assertLessEqual(len(lines), label_line_ceiling(size, font))

    def test_where_the_cell_really_cannot_hold_it_the_cut_lands_on_the_last_line(self):
        # D19 + D23c: a cell smaller than the title still answers honestly — the ellipsis on the
        # last line only, the lines before it exact prefixes of the title, and the block chosen
        # is the one whose levelled budget carries the most characters (not automatically the
        # deepest one: at size 26 a third band narrows the level and carries no more text).
        lines, font = fit_label_lines(LONG, 26)
        self.assertEqual(font, LABEL_FONT_FLOOR)
        self.assertTrue(lines[-1].endswith("…"))
        self.assertFalse(any(line.endswith("…") for line in lines[:-1]))
        ceiling = label_line_ceiling(26, font)
        capacities = {
            n: n * max(1, label_char_budget(26, font, n)) for n in range(1, ceiling + 1)
        }
        widest = min(n for n, c in capacities.items() if c == max(capacities.values()))
        self.assertEqual(len(lines), widest, (ceiling, capacities))
        head = " ".join(lines[:-1])
        self.assertTrue(LONG.startswith(head), (head, lines))
        tail = lines[-1][:-1].strip()  # drop the ellipsis
        if tail:
            self.assertTrue(LONG.startswith(head + " " + tail), (head, tail))
        # …and the block is inside the cell: a band past the tip would print on the neighbours.
        line_h = font * hex_layout.LABEL_LINE_RATIO
        top = label_top_offset(26)
        for i in range(len(lines)):
            edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h))
            self.assertLess(edge, 26 * 0.94, f"line {i} at size 26 is outside the cell")

    def test_the_line_ceiling_is_the_cell_s_answer_not_a_constant(self):
        # D23a: the same font holds different numbers of lines in different cells, and no cell
        # ever claims zero — the walk is bounded by the polygon, not by a number in the module.
        self.assertEqual(label_line_ceiling(14.0, LABEL_FONT_FLOOR), 1)
        self.assertGreater(label_line_ceiling(57, LABEL_FONT_FLOOR), 1)
        self.assertGreater(
            label_line_ceiling(91, LABEL_FONT_FLOOR), label_line_ceiling(57, LABEL_FONT_FLOOR)
        )
        # A bigger font is fewer bands: the same cell at the largest font still fits its lines.
        self.assertGreater(label_line_ceiling(91, LABEL_FONT_FLOOR), label_line_ceiling(91, 23))
        for size in REAL_SIZES + (14.0, 26.0):
            for font in (LABEL_FONT_FLOOR, 16, 23):
                self.assertGreaterEqual(label_line_ceiling(size, font), 1)

    def test_a_cell_too_small_for_a_word_cuts_only_its_last_line(self):
        # A cell smaller than one word still answers honestly: one ellipsised line, never text
        # drawn outside the cell, and never a line count the hexagon has no room for.
        for size in (14.0, 20.0):
            lines, font = fit_label_lines(LONG, size)
            self.assertEqual(font, LABEL_FONT_FLOOR)
            self.assertTrue(lines[-1].endswith("…"))
            self.assertFalse(any(line.endswith("…") for line in lines[:-1]))
            line_h = font * hex_layout.LABEL_LINE_RATIO
            top = label_top_offset(size)
            for i in range(len(lines)):
                edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h))
                self.assertLess(edge, size, f"line {i} at size {size} is outside the cell")

    def test_the_buffer_is_two_pixels_of_cell_not_a_percentage(self):
        # D20: the line may use its band's chord less LABEL_SIDE_PAD on each side. The old rule
        # (90% of the chord, less a margin proportional to the font) is computed here to show the
        # direction of the change: a wider budget at every real size, and it is the *2 px* doing it.
        for size in REAL_SIZES:
            # A three-line block, for the arithmetic below: the point of this test is the 2 px
            # side pad (D20), not the depth of the block.
            budget = label_char_budget(size, LABEL_FONT_FLOOR, 3)
            inner = size * 0.94
            line_h = LABEL_FONT_FLOOR * hex_layout.LABEL_LINE_RATIO
            top = label_top_offset(size)
            narrowest = min(
                hex_half_width(max(abs(top + i * line_h), abs(top + (i + 1) * line_h)), inner)
                for i in range(3)
            )
            old = int(2 * narrowest * 0.90 / (LABEL_FONT_FLOOR * GLYPH_WIDTH_RATIO))
            self.assertGreater(budget, old, f"size {size}: {budget} vs the old {old}")
            self.assertEqual(budget, int(2 * (narrowest - LABEL_SIDE_PAD) / (LABEL_FONT_FLOOR * GLYPH_WIDTH_RATIO)))

    def test_the_label_starts_two_pixels_under_the_selector_line(self):
        # D20: computed, not a fraction, so it holds at every size rather than only where it was
        # eyeballed. The selector's own font and descent are what the gap is measured from.
        for size in tuple(REAL_SIZES) + (14.0,):
            selector_font = max(hex_layout.COORD_FONT_FLOOR, int(size * hex_layout.COORD_FONT_FRACTION))
            selector_bottom = size * hex_layout.COORD_OFFSET + selector_font * SELECTOR_DESCENT_RATIO
            self.assertAlmostEqual(label_top_offset(size) - selector_bottom, LABEL_TOP_GAP, places=6)
            self.assertGreater(label_top_offset(size), size * hex_layout.COORD_OFFSET)

    def test_the_line_ceiling_is_a_ceiling_not_a_quota(self):
        # A short label in a small cell takes as many lines as it needs — one, here — instead of
        # being laid out against a deeper block's narrower budget (the old descending order).
        lines, _font = fit_label_lines("Red", 26)
        self.assertEqual(lines, ["Red"])
        lines, _font = fit_label_lines(SHORT, 26)
        self.assertEqual(lines, ["Mesh Node"])

    def test_a_word_is_never_split(self):
        lines, _font = fit_label_lines("Requisition a morph and its ware", 57)
        for line in lines:
            self.assertNotIn("-", line)
            self.assertTrue(all(word in "Requisition a morph and its ware" for word in line.split()))

    def test_wrap_reports_what_it_cannot_hold(self):
        self.assertIsNone(wrap_to_budgets("alpha beta", [5, 3]))
        self.assertEqual(wrap_to_budgets("alpha beta", [5, 4]), ["alpha", "beta"])


class SvgLabelTests(TestCase):
    """What the server actually draws."""

    def setUp(self):
        category = HexCategory.objects.create(slug="label-cat", name="Label")
        # Difficulty 1, because a radius-1 board has exactly one tier-1 tile whatever the seed
        # does with the rest: an Orange item has no band to land in at that radius and would leave
        # the probe board empty (D18). The seed is pinned because D34 made a board's bands part of
        # its recipe — how much ground carries a band decides how many badges are drawn, and the
        # layout assertions below read the *topmost* badge against the topmost selector.
        item = HexChallengeItem.objects.create(
            category=category, slug="label-item", title=LONG, difficulty=1, rez_value=1, is_active=True
        )
        self.session = hex_engine.create_hex_session(
            title="Label probe", mode="bingo_standard", grid_radius=1, placed_items=[item],
            generation_seed="LABEL-PROBE",
        )

    @staticmethod
    def _texts(svg: str, css_class: str):
        """Every `<text>` of a class, as (y, font_size, content)."""
        out = []
        for match in re.finditer(
            rf'<text [^>]*class="{css_class}"[^>]*>(.*?)</text>', svg, re.S
        ):
            tag = match.group(0).split(">")[0]
            y = float(re.search(r'y="([-\d.]+)"', tag).group(1))
            font = int(re.search(r'font-size="(\d+)"', tag).group(1))
            out.append((y, font, match.group(1)))
        return out

    def test_a_long_label_is_drawn_as_wrapped_lines_inside_the_cell(self):
        # Per tile, from what was drawn: the coordinate's own y says where the cell's centre is,
        # so each label line is measured against the chord at *its* height in *that* cell.
        svg = render_hex_svg(self.session)
        size, _origin_x, _origin_y = hex_layout.fit_hex_size(
            [(t.q, t.r) for t in self.session.tiles.all()], 800 - 2 * 42, 820 - 2 * 42, margin=1.05
        )
        groups = re.findall(r'<g class="hex-tile[^>]*>.*?</g>', svg, re.S)
        self.assertEqual(len(groups), self.session.tiles.count())
        checked = 0
        for group in groups:
            selector = self._texts(group, "hex-selector")
            self.assertEqual(len(selector), 1, group[:200])
            centre_y = selector[0][0] - size * COORD_OFFSET
            labels = self._texts(group, "hex-label")
            self.assertTrue(labels)
            self.assertLessEqual(len(labels), label_line_ceiling(size, labels[0][1]))
            # The first label line is drawn LABEL_TOP_GAP under the selector's descent (D20).
            first_y, first_font, _first = labels[0]
            # One decimal: the SVG rounds a coordinate to 0.1px on the way out, so the drawn
            # line can sit half a unit (0.05px) from the formula — plus float noise. D20's 2px
            # gap is two orders of magnitude larger than that.
            self.assertAlmostEqual(
                first_y - first_font * 0.78 - centre_y, label_top_offset(size), delta=0.055
            )
            for y, font, content in labels:
                self.assertNotIn("\n", content)
                band_top = y - font * 0.78 - centre_y
                edge = max(abs(band_top), abs(band_top + font * hex_layout.LABEL_LINE_RATIO))
                usable = 2 * hex_half_width(edge, size * 0.94) - 2 * LABEL_SIDE_PAD
                drawn = len(html.unescape(content)) * font * GLYPH_WIDTH_RATIO
                self.assertLessEqual(
                    drawn, usable + 1e-6, f"{content!r} at {drawn:.0f}px in a {usable:.0f}px band"
                )
                checked += 1
        self.assertGreater(checked, 0)

    def test_the_selector_sits_under_the_tier_name_above_the_label(self):
        # 2.1: the middle of the cell belongs to the label, so the selector moved up.
        svg = render_hex_svg(self.session)
        tier_y = min(y for y, _f, _c in self._texts(svg, "hex-tier"))
        sel_y = min(y for y, _f, _c in self._texts(svg, "hex-selector"))
        label_y = min(y for y, _f, _c in self._texts(svg, "hex-label"))
        self.assertLess(tier_y, sel_y)
        self.assertLess(sel_y, label_y)

    def test_no_raw_coordinate_is_drawn_for_a_reader(self):
        # `(q,r)` is an axial address — the API takes it, the reader never sees it (D14/D16).
        svg = render_hex_svg(self.session)
        self.assertNotRegex(svg, r"\(\s*-?\d+\s*,\s*-?\d+\s*\)")
        self.assertIn("hex-selector", svg)

    def test_every_cell_carries_its_own_name_and_no_two_share_one(self):
        svg = render_hex_svg(self.session)
        names = re.findall(r'data-selector="([^"]*)"', svg)
        self.assertEqual(len(names), self.session.tiles.count())
        self.assertTrue(all(names))
        self.assertEqual(len(set(names)), len(names))

    def test_a_cell_with_no_content_says_so(self):
        session = hex_engine.create_hex_session(
            title="Blank probe", mode="bingo_standard", grid_radius=1
        )
        blank = [t for t in session.tiles.all() if not t.challenge_item_id]
        self.assertTrue(blank, "this probe needs a board with a hole in it")
        for tile in blank:
            self.assertEqual(tile.label, "Unassigned")
        self.assertIn("Unassigned", render_hex_svg(session))

    def test_escaping_happens_after_wrapping_so_no_entity_is_cut(self):
        svg = render_hex_svg(self.session)
        content = " ".join(c for _y, _f, c in self._texts(svg, "hex-label"))
        # Every ampersand must open a whole entity: the old escape-then-truncate left `&am`.
        self.assertNotRegex(content, r"&(?!(amp|lt|gt|quot|#39);)", content)
        self.assertIn("&amp;", content)
        self.assertIn("&lt;", content)
        # …and the reader gets the characters back, not the markup.
        self.assertIn("Infosec & Mesh", html.unescape(content))

    def test_a_short_label_still_renders(self):
        session = hex_engine.create_hex_session(title="Short", mode="bingo_standard", grid_radius=1)
        svg = render_hex_svg(session)
        self.assertTrue(self._texts(svg, "hex-label"))


class PngLabelTests(TestCase):
    """The Discord attachment reads the same contract, measured instead of budgeted."""

    def test_the_drawn_lines_fit_the_cell(self):
        from PIL import Image, ImageDraw

        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        size = 79.0
        lines, font = _fit_label(draw, LONG, size)
        self.assertTrue(lines)
        self.assertLessEqual(len(lines), label_line_ceiling(size, getattr(font, "size", LABEL_FONT_FLOOR)))
        line_h = getattr(font, "size", LABEL_FONT_FLOOR) * hex_layout.LABEL_LINE_RATIO
        top = label_top_offset(size)
        for i, line in enumerate(lines):
            edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h))
            usable = 2 * hex_half_width(edge, size * 0.94) - 2 * LABEL_SIDE_PAD
            self.assertLessEqual(_measure(draw, line, font), usable + 1e-6, line)

    def test_the_png_draws_the_whole_title_when_the_cell_has_room(self):
        # The Discord attachment takes the same room the web does: measured in pixels instead of
        # characters, but the ceiling and the order are one contract (D23).
        from PIL import Image, ImageDraw

        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines, font = _fit_label(draw, LONG, 79)
        self.assertFalse(any(line.endswith("…") for line in lines), lines)
        self.assertEqual("".join(l.replace(" ", "") for l in lines), LONG.replace(" ", ""))
        self.assertLessEqual(
            len(lines), label_line_ceiling(79, getattr(font, "size", LABEL_FONT_FLOOR))
        )

    def test_an_impossible_cell_uses_every_line_before_it_cuts_the_last(self):
        # D19 in the Discord attachment too: measured in pixels, wrapped across every line the
        # cell has room for, and the block is the one that carries the most characters (D23c) —
        # the same number Python chooses at this size and font.
        from PIL import Image, ImageDraw

        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines, font = _fit_label(draw, LONG + LONG + LONG + LONG, 57)
        self.assertEqual(getattr(font, "size", None), LABEL_FONT_FLOOR)
        self.assertTrue(lines[-1].endswith("…"))
        self.assertFalse(any(line.endswith("…") for line in lines[:-1]))
        capacities = {
            n: n * max(1, label_char_budget(57, LABEL_FONT_FLOOR, n))
            for n in range(1, label_line_ceiling(57, LABEL_FONT_FLOOR) + 1)
        }
        widest = min(n for n, c in capacities.items() if c == max(capacities.values()))
        self.assertEqual(len(lines), widest, (capacities, lines))
        head = " ".join(lines[:-1])
        self.assertTrue((LONG * 4).startswith(head), (head, lines))

    def test_the_png_places_the_coordinate_above_the_label(self):
        # Same three bands as the SVG, so a Discord board and a web board read alike. The label's
        # band is computed from the selector line above it (D20), not a fixed fraction.
        for size in (36.9, 57.3, 128.7):
            self.assertLess(TIER_OFFSET * size, COORD_OFFSET * size)
            self.assertLess(COORD_OFFSET * size, label_top_offset(size))


class SelectorTests(SimpleTestCase):
    """The name of a position: `<Tier>-<Letter>`, derived at read time and never stored (D14).

    The letters are a *position* label, not an identity: a resize re-letters, and no claim, roll
    or bingo ever references one. What has to hold is that a reader can name a cell out loud and
    that the name is unique on its board.
    """

    @staticmethod
    def _board(radius):
        return [
            (q, r, map_ring_to_difficulty(hex_ring(q, r), radius, "outward"))
            for q, r in generate_axial_coords(radius)
        ]

    def test_the_letters_run_a_to_z_and_then_aa(self):
        self.assertEqual(
            [letter_for(i) for i in (0, 1, 25, 26, 27, 51, 52)],
            ["A", "B", "Z", "AA", "AB", "AZ", "BA"],
        )
        self.assertEqual(letter_for(701), "ZZ")
        self.assertEqual(letter_for(702), "AAA")

    def test_a_position_before_the_first_is_a_programming_error_not_a_name(self):
        with self.assertRaises(ValueError):
            letter_for(-1)

    def test_ring_one_reads_clockwise_from_the_north_east_corner(self):
        ring = [(1, -1), (1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1)]
        self.assertEqual(sorted(ring, key=lambda cell: selector_key(*cell)), ring)
        self.assertEqual(
            [clock_offset(*cell) for cell in ring],
            [0.0, 60.0, 120.0, 180.0, 240.0, 300.0],
        )

    def test_the_inner_ring_is_counted_before_the_outer_one(self):
        self.assertLess(selector_key(0, 0), selector_key(1, -1))
        self.assertLess(selector_key(1, -1), selector_key(2, -2))

    def test_a_band_that_spans_two_rings_is_lettered_inner_ring_first(self):
        # R4 is why the cap went to 5 (D17): Green covers rings 0-1, so one continuous run of
        # letters crosses two rings rather than restarting at A on each.
        names = selector_map(self._board(4))
        green = [cell for cell, name in names.items() if name.startswith("Green")]
        self.assertEqual(len(green), 7)
        self.assertEqual(names[(0, 0)], "Green-A")
        ring_one = sorted(
            (cell for cell in green if hex_ring(*cell) == 1), key=lambda cell: selector_key(*cell)
        )
        self.assertEqual(
            [names[cell] for cell in ring_one],
            ["Green-B", "Green-C", "Green-D", "Green-E", "Green-F", "Green-G"],
        )

    def test_every_position_on_a_board_has_a_name_of_its_own(self):
        for radius in (1, 2, 3, 4, 5):
            with self.subTest(radius=radius):
                names = selector_map(self._board(radius))
                self.assertEqual(len(names), len(generate_axial_coords(radius)))
                self.assertEqual(len(set(names.values())), len(names))

    def test_the_names_carry_the_band_sizes_the_cap_was_chosen_for(self):
        names = selector_map(self._board(5))
        letters: dict[str, list[str]] = {}
        for name in names.values():
            tier, _sep, letter = name.partition("-")
            letters.setdefault(tier, []).append(letter)
        self.assertEqual(sorted(letters["Green"]), ["A", "B", "C", "D", "E", "F", "G"])
        # 42 Red positions are A..Z then AA..AP; 30 White are A..Z then AA..AD.
        self.assertEqual(len(letters["Red"]), 42)
        self.assertIn("AP", letters["Red"])
        self.assertNotIn("AQ", letters["Red"])
        self.assertEqual(len(letters["White"]), 30)
        self.assertIn("AD", letters["White"])
        self.assertNotIn("AE", letters["White"])

    def test_a_name_shrinks_before_it_shortens_and_shortens_before_it_ellipsises(self):
        self.assertEqual(fit_selector("White-AP", 79), ("White-AP", 15))
        self.assertEqual(fit_selector("White-AP", 16), ("W-AP", 7))
        self.assertEqual(selector_short("Green-A"), "G-A")
        self.assertTrue(fit_selector("White-AP", 6)[0].endswith("\u2026"))


class JavaScriptMirrorTests(SimpleTestCase):
    """The template cannot be imported, so its constants are read back out of the file."""

    CONSTANTS = (
        "UNCHARTED_BAND",
        "LABEL_FONT_FRACTION",
        "LABEL_FONT_FLOOR",
        "LABEL_LINE_RATIO",
        "LABEL_SIDE_PAD",
        "LABEL_TOP_GAP",
        "SELECTOR_DESCENT_RATIO",
        "GLYPH_WIDTH_RATIO",
        "TIER_OFFSET",
        "TIER_FONT_FRACTION",
        "TIER_FONT_FLOOR",
        "COORD_OFFSET",
        "COORD_FONT_FRACTION",
        "COORD_FONT_FLOOR",
        "FRONTIER_WIDTH",
    )

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding="utf-8")

    def test_every_constant_matches_hex_layout(self):
        for name in self.CONSTANTS:
            match = re.search(rf"\b{name}\s*=\s*(-?[\d.]+)", self.source)
            self.assertIsNotNone(match, f"{name} is missing from the template")
            self.assertAlmostEqual(
                float(match.group(1)),
                float(getattr(hex_layout, name)),
                places=4,
                msg=f"{name}: template says {match.group(1)}, hex_layout.py says {getattr(hex_layout, name)}",
            )

    def test_the_template_no_longer_clips_by_character_count(self):
        self.assertNotIn("truncText", self.source)
        self.assertIn("fitLabelLines", self.source)

    def test_the_computed_offsets_are_mirrored_as_functions(self):
        # Two of the contract's numbers are computed rather than fixed (D20), so the mirror test
        # cannot be a constant lookup for them: the function has to exist and read the constants.
        self.assertIn("function labelTopOffset(size)", self.source)
        self.assertIn("SELECTOR_DESCENT_RATIO", self.source)
        self.assertIn("LABEL_SIDE_PAD", self.source)

    def test_the_line_ceiling_is_mirrored_as_a_function_not_a_constant(self):
        # D23: how many lines a label may take is the cell's answer, so the template must compute
        # it the same way and must not still be carrying a fixed line count of its own.
        self.assertIn("function labelLineCeiling(size, font)", self.source)
        self.assertIn("labelLineCeiling(size, font)", self.source)
        self.assertNotIn("var LABEL_MAX_LINES", self.source)
        self.assertNotIn("for (var allowed = LABEL_MAX_LINES", self.source)

    def test_the_grey_band_and_the_checker_dash_are_mirrored(self):
        # D22a: band 0 rides in the same two tables as the four EP colours, so the border, the
        # badge and the name it prints cannot disagree — and the checkered edge is the same
        # dash/gap pair the SVG and the Pillow renderer draw.
        dash = re.search(r"var CHECKER_DASH\s*=\s*\[(\d+),\s*(\d+)\]", self.source)
        self.assertIsNotNone(dash, "CHECKER_DASH is missing from the template")
        self.assertEqual(
            (int(dash.group(1)), int(dash.group(2))), tuple(hex_layout.CHECKER_DASH)
        )
        for name in ("TIER_NAMES", "TIER_COLORS"):
            table = re.search(rf"var {name} = \{{([^}}]*)\}}", self.source)
            self.assertIsNotNone(table, f"{name} is missing from the template")
            pairs = re.findall(r"(\d+): \"([^\"]+)\"", table.group(1))
            mirrored = {int(k): v for k, v in pairs}
            self.assertEqual(
                mirrored,
                {k: v for k, v in getattr(hex_layout, name).items()},
                f"{name} in the template does not match hex_layout.py",
            )
            self.assertIn(hex_layout.UNCHARTED_BAND, mirrored, f"{name} has no band 0")

    def test_the_front_line_numbers_are_mirrored(self):
        # D69: the front line is drawn twice — once in services/hex_svg.py and once in the template's
        # `buildSvg` — so the numbers that decide what it looks like are the ones that must not
        # drift. The width is checked by `test_every_constant_matches_hex_layout` above; the colour
        # and the dash/gap pair are strings, so they are read the way CHECKER_DASH is.
        ring = re.search(r'var FRONTIER_RING\s*=\s*"([^"]+)"', self.source)
        self.assertIsNotNone(ring, "FRONTIER_RING is missing from the template")
        self.assertEqual(ring.group(1), hex_layout.FRONTIER_RING)
        dash = re.search(r"var FRONTIER_DASH\s*=\s*\[(\d+),\s*(\d+)\]", self.source)
        self.assertIsNotNone(dash, "FRONTIER_DASH is missing from the template")
        self.assertEqual(
            (int(dash.group(1)), int(dash.group(2))), tuple(hex_layout.FRONTIER_DASH)
        )

    def test_the_template_names_hex_layout_as_the_source(self):
        # A mirror without a pointer goes stale quietly; this one says where to look.
        self.assertIn("services/hex_layout.py", self.source)

    def test_the_template_mirrors_the_selector_fit(self):
        # The letters are computed on the server and shipped in the payload (D14/Q10); what the
        # client mirrors is the fit, so a cell reads the same in the SVG and after a re-render.
        self.assertIn("function fitSelector(", self.source)
        self.assertIn("function selectorShort(", self.source)
        self.assertIn("function selectorCharBudget(", self.source)
        self.assertIn("class=\"hex-selector\"", self.source)
        self.assertIn("fitSelector(selector, size)", self.source)
        self.assertNotIn("hex-coord", self.source)
        self.assertIn("tile.selector", self.source)


class TierVocabularySeamTests(SimpleTestCase):
    """The band vocabulary is injectable, and `hex_layout` is its only door (D45b/D54).

    The axis itself is deferred (D52); what is pinned here is that the *seam* is real. A parameter
    nothing walks through is a comment, and before D45b two renderers named the tables directly.
    """

    def test_the_accessors_still_answer_without_an_argument(self):
        # The reason the parameter could arrive without moving a single pin: no caller changed.
        self.assertEqual(hex_layout.tier_name(3), "Red")
        self.assertEqual(hex_layout.tier_name(0), "Uncharted")
        self.assertEqual(hex_layout.tier_color(2), hex_layout.TIER_COLORS[2])
        self.assertEqual(
            hex_layout.content_tier_names(), hex_layout.CONTENT_TIER_NAMES
        )

    def test_an_injected_vocabulary_is_the_one_used(self):
        # What a second catalogue does: names its own ladder, and the renderers follow.
        self.assertEqual(hex_layout.tier_name(3, names={3: "Amber"}), "Amber")
        self.assertEqual(hex_layout.tier_color(3, colors={3: "#123456"}), "#123456")

    def test_an_injected_vocabulary_still_falls_back(self):
        # Injection must not be able to *remove* a band: a mapping that omits one leaves the cell
        # nameable and paintable rather than blank.
        self.assertEqual(hex_layout.tier_name(9, names={3: "Amber"}), "T9")
        self.assertEqual(
            hex_layout.tier_color(9, colors={3: "#123456"}), hex_layout.DEFAULT_TIER_COLOR
        )

    def test_a_picker_is_offered_the_content_bands_and_not_band_zero(self):
        # Band 0 is a display value and never a data value (D22a), so the projection excludes it --
        # and must do so for an injected vocabulary too, not only for EP's.
        self.assertEqual(set(hex_layout.content_tier_names()), set(hex_layout.CONTENT_BANDS))
        injected = hex_layout.content_tier_names({0: "Void", 1: "Amber", 2: "Rust"})
        self.assertEqual(injected, {1: "Amber", 2: "Rust", 3: "T3", 4: "T4"})

    def test_only_hex_layout_names_the_tier_tables(self):
        # The invariant the seam exists for. A per-game vocabulary can only reach the SVG, the PNG
        # and the payload through `tier_name`/`tier_color`, so no other module may read the tables
        # directly -- which is exactly what both renderers did before D45b, making the accessors a
        # door nobody walked through. Read from the AST, so a mention in a comment or a docstring
        # (models.py has one) is not a bypass.
        root = Path(hex_layout.__file__).resolve().parent.parent
        tables = {"TIER_NAMES", "TIER_COLORS", "DEFAULT_TIER_COLOR"}
        offenders = []
        for path in sorted(root.rglob("*.py")):
            if path.name == "hex_layout.py" or path.name.startswith("test_"):
                continue
            used = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Name):
                    used.add(node.id)
                elif isinstance(node, ast.Attribute):
                    used.add(node.attr)
            for token in sorted(tables & used):
                offenders.append(f"{path.relative_to(root)} names {token}")
        self.assertEqual(offenders, [])
