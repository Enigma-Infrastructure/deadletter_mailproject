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
    hex_half_width,
    hex_ring,
    label_char_budget,
    wrap_to_budgets,
)
from spacemarches.services.hex_renderer import _fit_label, _load_font, _measure
from spacemarches.services.hex_svg import render_hex_svg

TEMPLATE = Path(settings.BASE_DIR) / "spacemarches" / "templates" / "spacemarches" / "simulspace_hex.html"

LONG = "Infosec & Mesh Intrusion & <the long tail of a title that will not fit>"
SHORT = "Node (0,0)"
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
        self.assertEqual(lines, ["Node", "(0,0)"])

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
        item = HexChallengeItem.objects.create(
            category=category, slug="label-item", title=LONG, difficulty=2, rez_value=2, is_active=True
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
            coord = self._texts(group, "hex-coord")
            self.assertEqual(len(coord), 1, group[:200])
            centre_y = coord[0][0] - size * COORD_OFFSET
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

    def test_the_coordinate_sits_under_the_tier_name_above_the_label(self):
        # 2.1: the middle of the cell belongs to the label, so (q,r) moved up.
        svg = render_hex_svg(self.session)
        tier_y = min(y for y, _f, _c in self._texts(svg, "hex-tier"))
        coord_y = min(y for y, _f, _c in self._texts(svg, "hex-coord"))
        label_y = min(y for y, _f, _c in self._texts(svg, "hex-label"))
        self.assertLess(tier_y, coord_y)
        self.assertLess(coord_y, label_y)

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
