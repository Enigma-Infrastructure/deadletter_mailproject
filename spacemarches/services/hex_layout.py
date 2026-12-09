"""Shared pointy-top hex geometry for Simulspace Mesh App renderers.

One source of truth: the Pillow PNG renderer and the server-side SVG canvas
both use these helpers so a board looks identical in Discord and on the web.
"""
from __future__ import annotations

import math

# Tiers are named and coloured after Eclipse Phase's Zone Stalkers sector-surveillance
# tab, in the order that table escalates: Green -> Orange -> Red -> White. White is the
# deep-TQZ no-go, so it sits at the top as the prime tier. One source: the SVG builder,
# the JS re-render, the legend and the seed all read from here.
TIER_NAMES = {
    1: "Green",
    2: "Orange",
    3: "Red",
    4: "White",
}
TIER_COLORS = {
    1: "#69F0AE",  # Green — routine / entry
    2: "#FF8A65",  # Orange — escalated / operative
    3: "#FF5252",  # Red — hardened / specialist
    4: "#FFFFFF",  # White — TQZ / prime
}
DEFAULT_TIER_COLOR = "#9AA5B1"


def tier_name(tier: int) -> str:
    """The EP colour name for a difficulty tier (1..4)."""
    return TIER_NAMES.get(tier, f"T{tier}")


def tier_color(tier: int) -> str:
    return TIER_COLORS.get(tier, DEFAULT_TIER_COLOR)

STATE_FILL = {
    "open": "#10161F",
    "locked": "#0C1119",
    "contested": "#17130C",
    "claimed": "#10161F",
    "burned": "#241014",
}
CONTESTED_RING = "#FFB300"
BURN_CROSS = "#FF5252"
BORDER_DIM = "#2E3A4E"

# ---------------------------------------------------------------------------
# Text inside a cell
# ---------------------------------------------------------------------------
# A hex is small and a title can be long, so a label is *wrapped and shrunk to fit the cell*
# rather than clipped at a character count — a character count knows nothing about the hexagon,
# which is why the old `trunc_text(label, 18)` at a fixed font-size spilled over the neighbouring
# cells. These numbers are one contract, read by the server SVG, the Pillow PNG and the template's
# JS re-render (the JS mirrors them; a test reads them back out of the template).
LABEL_MAX_LINES = 3
LABEL_FONT_FRACTION = 0.26  # of the hex size, the largest the label may start at
LABEL_FONT_FLOOR = 7  # px — the smallest it may shrink to before an ellipsis is honest
LABEL_LINE_RATIO = 1.06  # line height as a fraction of the font size
LABEL_INSET = 0.90  # how much of the available chord a line of text may use
GLYPH_WIDTH_RATIO = 0.60  # average advance width of the UI font, as a fraction of its size

# Where the three text blocks sit, as a fraction of the hex size from its centre. The coordinate
# line lives *directly under the tier name*: the middle of the cell belongs to the label, and the
# old centre placement (`cy + size * 0.06`) was taking the room the label needed.
TIER_OFFSET = -0.60
TIER_FONT_FRACTION = 0.22
TIER_FONT_FLOOR = 8
COORD_OFFSET = -0.34
COORD_FONT_FRACTION = 0.20
COORD_FONT_FLOOR = 7
LABEL_TOP_OFFSET = -0.10  # the top edge of the first label line


def hex_half_width(dy: float, size: float) -> float:
    """Half the width of a pointy-top hexagon at vertical offset `dy` from its centre.

    Flat between the shoulders (|dy| <= size/2) and narrowing to a point above and below.
    """
    dy = abs(dy)
    if size <= 0 or dy >= size:
        return 0.0
    if dy <= size / 2.0:
        return math.sqrt(3) / 2.0 * size
    return math.sqrt(3) * (size - dy)


def _line_bands(size: float, font: int, max_lines: int) -> list[tuple[float, float]]:
    """Each label line's (top, bottom) offset from the hex centre, in pixels."""
    line_h = font * LABEL_LINE_RATIO
    top = size * LABEL_TOP_OFFSET
    return [(top + i * line_h, top + (i + 1) * line_h) for i in range(max_lines)]


def label_char_budget(size: float, font: int, max_lines: int = LABEL_MAX_LINES) -> int:
    """How many characters a label line may hold, from the hexagon's own chord width.

    One budget for every line, taken from the *worst* line of the block: the cell narrows
    towards its top and bottom tips, so a line low in the block has less room than one in the
    middle. Levelling them keeps the label a rectangle the cell can actually hold — a per-line
    budget looked thrifty and produced a 2-character third line.
    """
    inner = size * 0.94  # the drawn polygon, not the circumradius
    narrowest = inner
    for top, bottom in _line_bands(size, font, max_lines):
        # Measure each line at its widest end, plus a little for glyph overshoot.
        edge = max(abs(top), abs(bottom)) + 0.15 * font
        narrowest = min(narrowest, hex_half_width(edge, inner))
    available = 2.0 * narrowest * LABEL_INSET
    return max(1, int(available / max(font * GLYPH_WIDTH_RATIO, 1e-6)))


def wrap_to_budgets(text: str, budgets: list[int]) -> list[str] | None:
    """Greedy word wrap into at most `len(budgets)` lines, each within its own budget.

    Returns None when the words do not fit — the caller then either shrinks the font or
    ellipsises the last line. Never splits a word.
    """
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    i = 0
    for budget in budgets:
        if budget < 1:
            return None
        cur = ""
        while i < len(words):
            candidate = words[i] if not cur else f"{cur} {words[i]}"
            if len(candidate) > budget:
                break
            cur, i = candidate, i + 1
        if cur:
            lines.append(cur)
        if i >= len(words):
            return lines
    return None


def fit_label_lines(text: str, size: float, *, max_lines: int = LABEL_MAX_LINES):
    """Wrap `text` into at most `max_lines` lines that fit *inside* a hex of `size`.

    Steps the font down from `LABEL_FONT_FRACTION * size` to `LABEL_FONT_FLOOR`; only at the
    floor, and only when it still cannot fit, does the last line take an ellipsis. Returns
    (lines, font_size).
    """
    text = (text or "").strip()
    biggest = max(LABEL_FONT_FLOOR, int(size * LABEL_FONT_FRACTION))
    if not text:
        return [], biggest
    # Largest font first; `max_lines` is a ceiling, not a quota, so a small cell gets two
    # comfortable lines instead of three cramped ones (the tips of a hexagon are narrow).
    for font in range(biggest, LABEL_FONT_FLOOR - 1, -1):
        for allowed in range(max_lines, 0, -1):
            budget = label_char_budget(size, font, allowed)
            lines = wrap_to_budgets(text, [budget] * allowed)
            if lines is not None:
                return [line for line in lines if line], font

    # The floor and a single line still cannot hold it: say so on that line.
    font = LABEL_FONT_FLOOR
    max_lines = 1
    budget = label_char_budget(size, font, max_lines)
    words = text.split()
    lines: list[str] = []
    i = 0
    for idx in range(max_lines):
        cur = ""
        while i < len(words):
            candidate = words[i] if not cur else f"{cur} {words[i]}"
            if len(candidate) > budget:
                break
            cur, i = candidate, i + 1
        if idx == max_lines - 1 and i < len(words):
            rest = (f"{cur} " if cur else "") + " ".join(words[i:])
            cur = rest[: max(1, budget - 1)].rstrip() + "…"
            i = len(words)
        if cur:
            lines.append(cur)
        if i >= len(words):
            break
    return lines, font


def hex_ring(q: int, r: int) -> int:
    return max(abs(q), abs(r), abs(-q - r))


def generate_axial_coords(radius: int) -> list[tuple[int, int]]:
    coords = []
    for q in range(-radius, radius + 1):
        r1 = max(-radius, -q - radius)
        r2 = min(radius, -q + radius)
        for r in range(r1, r2 + 1):
            coords.append((q, r))
    return coords


def axial_to_pixel(q: int, r: int, size: float) -> tuple[float, float]:
    """Pointy-top layout: x = size*sqrt(3)*(q + r/2), y = size*1.5*r."""
    return (
        size * math.sqrt(3) * (q + r / 2),
        size * 1.5 * r,
    )


def hex_vertices(cx: float, cy: float, size: float) -> list[tuple[float, float]]:
    """Pointy-top hexagon vertices (flat top is False)."""
    return [
        (
            cx + size * math.cos(math.radians(60 * i + 30)),
            cy + size * math.sin(math.radians(60 * i + 30)),
        )
        for i in range(6)
    ]


def hex_polygon_points(cx: float, cy: float, size: float) -> str:
    """SVG points string for a pointy-top hexagon."""
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in hex_vertices(cx, cy, size))


def fit_hex_size(coords: list[tuple[int, int]], box_w: float, box_h: float, margin: float = 1.0):
    """Return (size, origin_x, origin_y) fitting the flower of axial coords into a box."""
    if not coords:
        return 40.0, box_w / 2.0, box_h / 2.0
    xs, ys = [], []
    for q, r in coords:
        ux, uy = axial_to_pixel(q, r, 1.0)
        xs.append(ux)
        ys.append(uy)
    unit_min_x, unit_max_x = min(xs), max(xs)
    unit_min_y, unit_max_y = min(ys), max(ys)
    unit_w = (unit_max_x - unit_min_x) + 2.0 * margin
    unit_h = (unit_max_y - unit_min_y) + 2.0 * margin
    size = min(box_w / max(unit_w, 1e-6), box_h / max(unit_h, 1e-6))
    origin_x = box_w / 2.0 - (unit_min_x + unit_max_x) / 2.0 * size
    origin_y = box_h / 2.0 - (unit_min_y + unit_max_y) / 2.0 * size
    return size, origin_x, origin_y


def pixel_of(q: int, r: int, size: float, origin_x: float, origin_y: float) -> tuple[float, float]:
    ux, uy = axial_to_pixel(q, r, 1.0)
    return (origin_x + ux * size, origin_y + uy * size)



