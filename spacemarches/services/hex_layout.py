"""Shared pointy-top hex geometry for Simulspace Mesh App renderers.

One source of truth: the Pillow PNG renderer and the server-side SVG canvas
both use these helpers so a board looks identical in Discord and on the web.
"""
from __future__ import annotations

import math
from typing import Mapping

# Tiers are named and coloured after Eclipse Phase's Zone Stalkers sector-surveillance
# tab, in the order that table escalates: Green -> Orange -> Red -> White. White is the
# deep-TQZ no-go, so it sits at the top as the prime tier. One source: the SVG builder,
# the JS re-render, the legend and the seed all read from here.
TIER_NAMES = {
    0: "Uncharted",
    1: "Green",
    2: "Orange",
    3: "Red",
    4: "White",
}
# The bands a challenge can *be*: a stored `difficulty` is one of these and nothing else. Band 0
# is the absence of a band — what a cell shows when it holds nothing and nothing beside it does
# (D22a) — so it is a display value, never a data one: nothing stores it, and every form that
# offers a band (the builder's catalogue, an item's difficulty) offers these four.
CONTENT_BANDS = (1, 2, 3, 4)
CONTENT_TIER_NAMES = {band: TIER_NAMES[band] for band in CONTENT_BANDS}
TIER_COLORS = {
    0: "#9AA5B1",  # Uncharted — grey: nothing filled touches this cell (D22a)
    1: "#69F0AE",  # Green — routine / entry
    2: "#FF8A65",  # Orange — escalated / operative
    3: "#FF5252",  # Red — hardened / specialist
    4: "#FFFFFF",  # White — TQZ / prime
}
DEFAULT_TIER_COLOR = "#9AA5B1"

# Band 0 is not a difficulty anyone can have: it is the *absence* of one, drawn for a cell nothing
# filled is near enough to reach (`hex_engine.display_bands`, D22a). It rides in these tables so
# naming, colour and the three renderers stay one rule.
#
# Until D25 `target_difficulty` could never be 0 — the model's default and every placement rule write
# 1..4 — so no stored value could collide with this one. Since D25 a cell the layer never banded
# (every cell a resize adds) *stores* 0, which is the same absence said in the data: an added cell is
# undefined until something is placed on it, and what a reader sees there is the gradient from the
# challenges around it. Nothing else may write it — `hex_edit_service.update_tile` still refuses a
# tier outside 1..4, so a band, once given, is never taken away by a form.
UNCHARTED_BAND = 0
# The checkered edge of a cell with no content (D22): an SVG/JS `stroke-dasharray` pair, and the
# same two numbers for Pillow, which takes a dash and a gap rather than a string.
CHECKER_DASH = (4, 4)


def tier_name(tier: int, *, names: Mapping[int, str] | None = None) -> str:
    """The colour name for a difficulty band: 1..4, plus 0 = "Uncharted" (D22a).

    `names` is the seam the deferred game axis will plug into (D52/D54). It is **injected rather
    than looked up**: there is no axis row to look one up from yet, and most callers genuinely have
    no board in hand — the "Added …" flash message, the library tally, the selector prefix.
    Called with no argument this is EP's set, exactly as before, which is why 352 tests did not move
    when the parameter arrived.
    """
    return (names or TIER_NAMES).get(tier, f"T{tier}")


def tier_color(tier: int, *, colors: Mapping[int, str] | None = None) -> str:
    """The paint for a band — the colour half of `tier_name`, and the one door to it (D54).

    The renderers used to call `TIER_COLORS.get(…)` themselves, which made this function a door
    nobody walked through: a per-game vocabulary could not have reached the SVG or the PNG. They
    route through here since D45b, and a test asserts no module outside this one names the tables.
    """
    return (colors or TIER_COLORS).get(tier, DEFAULT_TIER_COLOR)


def content_tier_names(names: Mapping[int, str] | None = None) -> dict[int, str]:
    """The bands a challenge can *be* (`CONTENT_BANDS`), named — the projection a picker wants.

    Band 0 is a display value and never a data value (D22a), so a form asking "which tier is this
    challenge" is handed the four, not the five.
    """
    if names is None:
        return CONTENT_TIER_NAMES
    return {band: names.get(band, f"T{band}") for band in CONTENT_BANDS}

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

# **The front line** (D69). A frontier cell is ringed. The law has two clauses — a tile is on the line
# when it shares an edge with a tile on the other side of the fog, and is *in the frontier* only if nobody
# has claimed it — and only the first of them is the one a reader normally sees drawn.
#
# **How much the second clause actually does: not much, and that was measured rather than assumed.**
# Marking a node unlocks its fogged neighbours — the engine says so in as many words ("Unlocked 6
# adjacent mission node(s)") — so a marked node stops being beside fog at all and leaves the *line*,
# not merely the frontier. Measured on a fresh goals_map r3 board: the line is the centre plus ring 1 (7
# cells); marking the centre moves it out to ring 1 + ring 2 (18 cells) with the centre on neither list.
# **The drawn line is solid in normal play.** The gap needs the one path that puts a held tile beside fog
# again — a Storyteller re-locking a node next to ground somebody holds (measured: 18 -> 17, the
# held centre back on the line and now unmarked).
#
# A ring per cell rather than a joined stroke is what makes that difference cheap: the frontier is a *set*,
# not an ordered walk, so a stroke would have to invent a boundary the law never computed, and every gap
# in it would be a hole to explain. An unmarked cell is simply unmarked.
#
# The ring surrounds the **cell**, not the cell's fog-facing edge. Which edge faces the fog is a
# per-viewer fact — a Storyteller sees through it (`include_locked`, D42) — while the frontier is not
# (D58: "no viewer parameter, because there is no per-reader fog to compute"). An edge-following line
# would have to be re-derived per viewer, would come out different for a Storyteller, and is D63's
# defect class one more time: one rule answered off two different fields.
#
# All three numbers are mirrored by the template and pinned in `test_hex_layout`: the colour, the
# dash/gap pair, and the width the ring is drawn at — the three facts the two renderers must agree on
# or the first paint and every re-render would draw different lines.
FRONTIER_RING = "#4DD0E1"
FRONTIER_DASH = (2, 5)
FRONTIER_WIDTH = 2

# ---------------------------------------------------------------------------
# Text inside a cell
# ---------------------------------------------------------------------------
# A hex is small and a title can be long, so a label is *wrapped and shrunk to fit the cell*
# rather than clipped at a character count — a character count knows nothing about the hexagon,
# which is why the old `trunc_text(label, 18)` at a fixed font-size spilled over the neighbouring
# cells. These numbers are one contract, read by the server SVG, the Pillow PNG and the template's
# JS re-render (the JS mirrors them; a test reads them back out of the template).
# There is deliberately no "max lines" number here: how many lines a label may take is the
# cell's own answer (`label_line_ceiling`), because a band only counts while the hexagon is
# wide enough to hold it. A constant 3 cut titles in cells that had room for 4, 5, 6 (D23).
LABEL_FONT_FRACTION = 0.26  # of the hex size, the largest the label may start at
LABEL_FONT_FLOOR = 7  # px — the smallest it may shrink to before an ellipsis is honest
LABEL_LINE_RATIO = 1.00  # line height as a fraction of the font size (baseline to baseline)
LABEL_SIDE_PAD = 2.0  # px of cell a line of text may **not** use, on each side (D20)
LABEL_TOP_GAP = 2.0  # px between the selector line's descent and the first label line (D20)
GLYPH_WIDTH_RATIO = 0.60  # average advance width of the UI font, as a fraction of its size
SELECTOR_DESCENT_RATIO = 0.25  # of the selector font: how far its glyphs hang below the baseline

# Where the three text blocks sit, as a fraction of the hex size from its centre. The coordinate
# line lives *directly under the tier name*: the middle of the cell belongs to the label, and the
# old centre placement (`cy + size * 0.06`) was taking the room the label needed.
TIER_OFFSET = -0.60
TIER_FONT_FRACTION = 0.22
TIER_FONT_FLOOR = 8
COORD_OFFSET = -0.34
COORD_FONT_FRACTION = 0.20
COORD_FONT_FLOOR = 7


def label_top_offset(size: float) -> float:
    """Top edge of the first label line, as an offset from the cell's centre (D20).

    The label starts `LABEL_TOP_GAP` px under the selector line's **own** descent, which is
    computed rather than a fixed fraction of the cell: a fraction left about a quarter of the cell
    height unused between the two lines, which on a small hex is a whole line of text the label
    could not reach.
    """
    selector_font = max(COORD_FONT_FLOOR, int(size * COORD_FONT_FRACTION))
    return size * COORD_OFFSET + selector_font * SELECTOR_DESCENT_RATIO + LABEL_TOP_GAP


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
    top = label_top_offset(size)
    return [(top + i * line_h, top + (i + 1) * line_h) for i in range(max_lines)]


def label_char_budget(size: float, font: int, max_lines: int) -> int:
    """How many characters a label line may hold, from the hexagon's own chord width.

    One budget for every line, taken from the *worst* line of the block: the cell narrows
    towards its top and bottom tips, so a line low in the block has less room than one in the
    middle. Levelling them keeps the label a rectangle the cell can actually hold — a per-line
    budget looked thrifty and produced a 2-character third line.

    The line may use the chord it is drawn in less `LABEL_SIDE_PAD` on each side, and no more: a
    percentage of the chord plus a margin proportional to the font grew with the very font it was
    guarding, which is what left small cells short of room (D20).

    Returns **0** when a band is outside the cell altogether, so a caller can tell "no room for a
    line" (the block is lower than the hexagon is tall) from "room for one character" — the two
    need different answers.
    """
    inner = size * 0.94  # the drawn polygon, not the circumradius
    narrowest = inner
    for top, bottom in _line_bands(size, font, max_lines):
        # Measured at the line's widest end: the band is a rectangle in a hexagon.
        edge = max(abs(top), abs(bottom))
        narrowest = min(narrowest, hex_half_width(edge, inner))
    available = 2.0 * (narrowest - LABEL_SIDE_PAD)
    if available <= 0:
        return 0
    return max(1, int(available / max(font * GLYPH_WIDTH_RATIO, 1e-6)))


def label_line_ceiling(size: float, font: int) -> int:
    """How many label lines a cell of `size` can hold at `font` (D23) — the bottom buffer.

    The bands run down from `label_top_offset(size)` by `font * LABEL_LINE_RATIO` each, and a
    band counts while the hexagon is wide enough there for text (`label_char_budget` returns 0
    for a band that is not). So the answer is read from the cell, never from a constant: a
    roomy R5 cell holds four or five lines where a cramped R1 one holds two.

    The budgets are monotone in `max_lines` (a deeper block can only take a narrower level),
    so the first failure ends the walk — bounded by arithmetic, not by a magic ceiling.
    """
    if font < 1 or size <= 0:
        return 1
    inner = size * 0.94  # the drawn polygon, not the circumradius
    line_h = max(font * LABEL_LINE_RATIO, 1e-6)
    n_max = max(1, int((inner - label_top_offset(size)) / line_h))
    ceiling = 1
    for n in range(1, n_max + 1):
        if label_char_budget(size, font, n) <= 0:
            break
        ceiling = n
    return ceiling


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


def fit_label_lines(text: str, size: float):
    """Wrap `text` into lines that fit *inside* a hex of `size`. Returns (lines, font_size).

    Steps the font down from `LABEL_FONT_FRACTION * size` to `LABEL_FONT_FLOOR`, and at each
    font tries the line counts **ascending** (D23b): the first count that holds the text is the
    smallest block at the widest budget the cell allows for it, so a title that fits on two
    lines is never laid out against a three-line budget's narrower one. The ceiling is the
    cell's own (`label_line_ceiling`), not a constant — bands 4, 5 … exist in a roomy cell and
    a title used to be cut before they were reached (D23).

    Only at the floor, and only when it still cannot fit, does the last line take an ellipsis
    (D19) — and then the block is the one that carries the most characters, because a levelled
    budget shrinks as the block descends: more lines is not automatically more text (D23c).
    """
    text = (text or "").strip()
    biggest = max(LABEL_FONT_FLOOR, int(size * LABEL_FONT_FRACTION))
    if not text:
        return [], biggest
    for font in range(biggest, LABEL_FONT_FLOOR - 1, -1):
        for allowed in range(1, label_line_ceiling(size, font) + 1):
            budget = label_char_budget(size, font, allowed)
            lines = wrap_to_budgets(text, [budget] * allowed)
            if lines is not None:
                return [line for line in lines if line], font

    # The floor font still cannot hold it: the font is the floor here, the number of lines is
    # not — use every line the cell has room for and cut only the last one (D19). "Every line"
    # means the block that carries the most characters (D23c), so a deep block whose levelled
    # budget has collapsed to a couple of characters does not win by being the longest.
    font = LABEL_FONT_FLOOR
    allowed, best = 1, 0
    for n in range(1, label_line_ceiling(size, font) + 1):
        capacity = n * max(1, label_char_budget(size, font, n))
        if capacity > best:
            allowed, best = n, capacity
    budget = max(1, label_char_budget(size, font, allowed))
    words = text.split()
    lines: list[str] = []
    i = 0
    for idx in range(allowed):
        cur = ""
        while i < len(words):
            candidate = words[i] if not cur else f"{cur} {words[i]}"
            if len(candidate) > budget:
                break
            cur, i = candidate, i + 1
        if idx == allowed - 1 and i < len(words):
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


# ---------------------------------------------------------------------------
# Selector ids — a tile's name, for a reader
# ---------------------------------------------------------------------------
# A hex used to be identified to the reader by its raw axial pair, `(q,r)` — a server value the
# player never asked for ("never emit a raw uid or server value to a reader"). The replacement is
# `<Tier>-<Letter>`, e.g. `White-C`: the tier it carries, and its letter within the tiles that
# share that tier, counted clockwise from the band's north-east corner and continuing outward
# ring by ring. Derived from the board every time it is read — never stored — so a resize or a
# re-tier re-letters, and a claim, a TestRecord or a HexBingo never references a letter.
# One function here, called by the server SVG, the Pillow PNG and the payload the JS renders
# (`docs/mesh-app.md` D14, Q10).
SELECTOR_SEP = "-"
# The short form is the tier's own initial plus the letters (`White-AP` -> `W-AP`), which is what
# a cell falls back to when the full name will not fit inside its chord. Green / Orange / Red /
# White have four different initials, so it is unambiguous, and taking it from the tier's name
# rather than a second table is what keeps the client's mirror of this rule in step.


def letter_for(index: int) -> str:
    """0-based index as a spreadsheet letter: 0 -> `A`, 25 -> `Z`, 26 -> `AA`, 701 -> `ZZ`.

    Bijective base-26 (no zero digit), which is the sequence the request named: `A -> Z -> ZZ`.
    """
    n = int(index)
    if n < 0:
        raise ValueError("letter_for() needs a position, not a negative offset")
    letters = ""
    n += 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(ord("A") + rem) + letters
    return letters


def clock_offset(q: int, r: int) -> float:
    """Angle of a tile's centre from the north-east corner, ascending clockwise **on screen**.

    `axial_to_pixel` is the mathematical orientation (y up: `y = 1.5 * r`), so atan2's angle runs
    east (0°) → north (90°) → west (180°) — counter-clockwise — and it is the screen's own y flip
    in the renderers that makes the same sequence read **clockwise** to a player. Rotating so the
    north-east direction (`(k,-k)`, always -60°) lands on 0 makes "start at the north-east corner"
    a modulo rather than a special case, and is what puts `(1,-1), (1,0), (0,1), (-1,1), (-1,0),
    (0,-1)` in that order on ring 1 — the order `hex_neighbors` calls clockwise.
    """
    x, y = axial_to_pixel(q, r, 1.0)
    angle = math.degrees(math.atan2(y, x))
    offset = (angle + 60.0) % 360.0
    # The north-east direction is exactly -60°, and floating point hands back -60.00000000000001
    # for the corner tiles — whose offset then lands on 359.999… and wraps to **360**, i.e. after
    # every other tile instead of first. A tile that sits exactly at the north-east corner starts
    # the count, which is the whole point of the rotation.
    if offset > 359.999999 or offset < 1e-9:
        return 0.0
    return offset


def selector_key(q: int, r: int) -> tuple[float, float, int, int]:
    """Order a tile's name is counted in: inner ring first, then clockwise from north-east.

    The band's innermost ring starts the letters ("the closest in point") and the walk continues
    outward, so a band that spans several rings has one continuous A…Z…ZZ run rather than one
    alphabet per ring — which would name two tiles alike. `(q, r)` closes the key so the order is
    total and a test can quote it exactly.
    """
    return (hex_ring(q, r), clock_offset(q, r), q, r)


def selector_map(entries) -> dict[tuple[int, int], str]:
    """`(q, r) -> "White-A"` for every tile of a board.

    `entries` is an iterable of `(q, r, tier)`. Tiles are grouped by the tier they **carry**
    (`target_difficulty`, which follows the challenge — `docs/mesh-app.md` Q8), and each group is
    lettered from A. Grouping by carried tier is what keeps the name unique: the tier prefix and
    the letter always come from the same set, so no two tiles on a board can share a name.
    """
    groups: dict[int, list[tuple[int, int]]] = {}
    for q, r, tier in entries:
        groups.setdefault(int(tier), []).append((int(q), int(r)))
    out: dict[tuple[int, int], str] = {}
    for tier, coords in groups.items():
        coords.sort(key=lambda qr: selector_key(*qr))
        prefix = f"{tier_name(tier)}{SELECTOR_SEP}"
        for i, (q, r) in enumerate(coords):
            out[(q, r)] = f"{prefix}{letter_for(i)}"
    return out


def selector_short(name: str) -> str:
    """The cramped form of a selector: `White-AP` -> `W-AP`. Mirrored by `selectorShort` in the
    board template, which reads the initial off the same tier name."""
    tier_part, _, letters = name.partition(SELECTOR_SEP)
    if not letters:
        return name
    return f"{tier_part[:1].upper()}{SELECTOR_SEP}{letters}"


def selector_char_budget(size: float, font: int) -> int:
    """How many characters the selector line may hold at its own height in the cell.

    Same geometry as `label_char_budget`, measured at the selector's band (`COORD_OFFSET`) rather
    than the label's, and at the line's lower edge too — the cell narrows towards its tips.
    """
    inner = size * 0.94
    edge = abs(COORD_OFFSET) * size + SELECTOR_DESCENT_RATIO * font
    half = hex_half_width(edge, inner)
    available = 2.0 * (half - LABEL_SIDE_PAD)
    return max(1, int(available / max(font * GLYPH_WIDTH_RATIO, 1e-6)))


def fit_selector(name: str, size: float) -> tuple[str, int]:
    """`(text, font)` to draw a selector inside a hex of `size`.

    Full name first, stepping the font down from `COORD_FONT_FRACTION * size` to
    `COORD_FONT_FLOOR`; then the short form; only if even `W-AP` will not fit does the letters
    line take an ellipsis. The tier name and the letter must both survive if either can: a
    truncated letter is a name that no longer names anything.
    """
    name = (name or "").strip()
    if not name:
        return "", max(COORD_FONT_FLOOR, int(size * COORD_FONT_FRACTION))
    biggest = max(COORD_FONT_FLOOR, int(size * COORD_FONT_FRACTION))
    short = selector_short(name)
    for font in range(biggest, COORD_FONT_FLOOR - 1, -1):
        budget = selector_char_budget(size, font)
        if len(name) <= budget:
            return name, font
        if len(short) <= budget:
            return short, font
    # Nothing fits at the floor: keep as much of the short form as the cell can hold.
    budget = selector_char_budget(size, COORD_FONT_FLOOR)
    return short[: max(1, budget - 1)] + "…", COORD_FONT_FLOOR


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


def unit_extents(coords: list[tuple[int, int]], margin: float = 0.0) -> tuple[float, float]:
    """The board's footprint in unit space: `(width, height)` for a hex of size 1, margin included.

    This is the one place that measures a board, so `fit_hex_size` and the canvas a *grown* board
    asks for (`hex_svg`) cannot disagree about how much room it needs — a cell size the two
    compute differently is a board drawn twice.
    """
    if not coords:
        return 0.0, 0.0
    xs, ys = [], []
    for q, r in coords:
        ux, uy = axial_to_pixel(q, r, 1.0)
        xs.append(ux)
        ys.append(uy)
    return (max(xs) - min(xs)) + 2.0 * margin, (max(ys) - min(ys)) + 2.0 * margin


def fit_hex_size(coords: list[tuple[int, int]], box_w: float, box_h: float, margin: float = 1.0):
    """Return (size, origin_x, origin_y) fitting the flower of axial coords into a box."""
    if not coords:
        return 40.0, box_w / 2.0, box_h / 2.0
    xs, ys = [], []
    for q, r in coords:
        ux, uy = axial_to_pixel(q, r, 1.0)
        xs.append(ux)
        ys.append(uy)
    unit_w, unit_h = unit_extents(coords, margin)
    size = min(box_w / max(unit_w, 1e-6), box_h / max(unit_h, 1e-6))
    origin_x = box_w / 2.0 - (min(xs) + max(xs)) / 2.0 * size
    origin_y = box_h / 2.0 - (min(ys) + max(ys)) / 2.0 * size
    return size, origin_x, origin_y


def pixel_of(q: int, r: int, size: float, origin_x: float, origin_y: float) -> tuple[float, float]:
    ux, uy = axial_to_pixel(q, r, 1.0)
    return (origin_x + ux * size, origin_y + uy * size)



