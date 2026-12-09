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
    LABEL_MAX_LINES,
    LABEL_TOP_OFFSET,
    TIER_OFFSET,
    fit_label_lines,
    fit_selector,
    generate_axial_coords,
    hex_half_width,
    hex_ring,
    label_char_budget,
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
            self.assertLessEqual(len(lines), LABEL_MAX_LINES)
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
                top = size * LABEL_TOP_OFFSET
                for i, line in enumerate(lines):
                    edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h)) + 0.15 * font
                    chord = 2 * hex_half_width(edge, inner_at(size))
                    drawn = len(line) * font * GLYPH_WIDTH_RATIO
                    self.assertLessEqual(
                        drawn,
                        chord,
                        f"size {size} font {font} line {i} ({line!r}) is {drawn:.0f}px "
                        f"wide in a {chord:.0f}px cell",
                    )

    def test_the_budget_comes_from_the_cell_not_from_a_constant(self):
        self.assertGreater(
            label_char_budget(91, LABEL_FONT_FLOOR),
            label_char_budget(57, LABEL_FONT_FLOOR),
        )

    def test_a_small_cell_shrinks_the_font_before_it_ellipsises(self):
        # 23 characters in a radius-3 cell (size ~57): small, but it fits at a smaller font.
        medium = "Infosec & Mesh Intrusion"
        lines, font = fit_label_lines(medium, 57)
        self.assertFalse(any(line.endswith("…") for line in lines))
        self.assertLess(font, int(57 * LABEL_FONT_FRACTION))
        self.assertEqual("".join(lines).replace(" ", ""), medium.replace(" ", ""))

    def test_an_impossible_cell_ellipsises_exactly_one_line_at_the_floor(self):
        lines, font = fit_label_lines(LONG, 14)
        self.assertEqual(font, LABEL_FONT_FLOOR)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith("…"))

    def test_the_line_ceiling_is_a_ceiling_not_a_quota(self):
        # A short label in a small cell takes one or two lines, not three cramped ones.
        lines, _font = fit_label_lines("Red", 26)
        self.assertEqual(lines, ["Red"])
        lines, _font = fit_label_lines(SHORT, 26)
        self.assertEqual(lines, ["Mesh", "Node"])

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
        # Difficulty 1, because a radius-1 board's only tier-1 tile is its centre: an Orange item
        # has no band to land in at that radius and would leave the probe board empty (D18).
        item = HexChallengeItem.objects.create(
            category=category, slug="label-item", title=LONG, difficulty=1, rez_value=1, is_active=True
        )
        self.session = hex_engine.create_hex_session(
            title="Label probe", mode="bingo_standard", grid_radius=1, placed_items=[item]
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
            self.assertLessEqual(len(labels), LABEL_MAX_LINES)
            for y, font, content in labels:
                self.assertNotIn("\n", content)
                band_top = y - font * 0.78 - centre_y
                edge = max(
                    abs(band_top), abs(band_top + font * hex_layout.LABEL_LINE_RATIO)
                ) + 0.15 * font
                chord = 2 * hex_half_width(edge, size * 0.94)
                drawn = len(html.unescape(content)) * font * GLYPH_WIDTH_RATIO
                self.assertLessEqual(
                    drawn, chord + 1e-6, f"{content!r} at {drawn:.0f}px in a {chord:.0f}px cell"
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
        self.assertLessEqual(len(lines), LABEL_MAX_LINES)
        line_h = getattr(font, "size", LABEL_FONT_FLOOR) * hex_layout.LABEL_LINE_RATIO
        top = size * LABEL_TOP_OFFSET
        for i, line in enumerate(lines):
            edge = max(abs(top + i * line_h), abs(top + (i + 1) * line_h)) + 0.15 * font.size
            chord = 2 * hex_half_width(edge, size * 0.94)
            self.assertLessEqual(_measure(draw, line, font), chord + 1e-6, line)

    def test_an_impossible_cell_ellipsises(self):
        from PIL import Image, ImageDraw

        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines, font = _fit_label(draw, LONG, 14)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith("…"))
        self.assertEqual(getattr(font, "size", None), LABEL_FONT_FLOOR)

    def test_the_png_places_the_coordinate_above_the_label(self):
        # Same three bands as the SVG, so a Discord board and a web board read alike.
        self.assertLess(TIER_OFFSET, COORD_OFFSET)
        self.assertLess(COORD_OFFSET, LABEL_TOP_OFFSET)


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
        "LABEL_MAX_LINES",
        "LABEL_FONT_FRACTION",
        "LABEL_FONT_FLOOR",
        "LABEL_LINE_RATIO",
        "LABEL_INSET",
        "GLYPH_WIDTH_RATIO",
        "TIER_OFFSET",
        "TIER_FONT_FRACTION",
        "TIER_FONT_FLOOR",
        "COORD_OFFSET",
        "COORD_FONT_FRACTION",
        "COORD_FONT_FLOOR",
        "LABEL_TOP_OFFSET",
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
