"""Pillow PNG renderer for Simulspace Hex-Bingo boards (dark HUD style).

Pure rendering: takes a HexSession (plus optional payload overrides) and returns
bytes suitable for a Discord attachment or a CDN snapshot. No DB access beyond
the passed session's tiles, so callers decide what to include.
"""
from __future__ import annotations

import math
from io import BytesIO
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from spacemarches.services import hex_engine
from spacemarches.services.hex_layout import (
    BORDER_DIM,
    BURN_CROSS,
    CHECKER_DASH,
    CONTESTED_RING,
    COORD_OFFSET,
    DEFAULT_TIER_COLOR,
    LABEL_FONT_FLOOR,
    LABEL_FONT_FRACTION,
    LABEL_LINE_RATIO,
    LABEL_SIDE_PAD,
    STATE_FILL,
    TIER_COLORS,
    TIER_FONT_FLOOR,
    TIER_FONT_FRACTION,
    TIER_OFFSET,
    UNCHARTED_BAND,
    axial_to_pixel,
    fit_selector,
    hex_half_width,
    hex_vertices,
    label_char_budget,
    label_line_ceiling,
    label_top_offset,
    tier_name,
)

BG = "#0B0F17"
FRAME = "#1C2534"
TEXT = "#E6EDF3"
TEXT_DIM = "#7C8B9E"

CANVAS = 800
TITLE_BAR = 74
FOOTER = 34


def _hex_vertices(cx: float, cy: float, size: float) -> list[tuple[float, float]]:
    return hex_vertices(cx, cy, size)


def _axial_to_pixel(q: int, r: int, size: float) -> tuple[float, float]:
    return axial_to_pixel(q, r, size)


def _parse_hex(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    color = (color or "#10161F").strip()
    if not color.startswith("#") or len(color) != 7:
        color = "#10161F"
    return (
        int(color[1:3], 16),
        int(color[3:5], 16),
        int(color[5:7], 16),
        alpha,
    )


def _load_font(size: int) -> Any:
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _measure(draw: ImageDraw.ImageDraw, text: str, font: Any) -> int:
    try:
        return draw.textlength(text, font=font)
    except AttributeError:
        return draw.textsize(text, font=font)[0]


def _truncate(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> str:
    text = (text or "").strip()
    if _measure(draw, text, font) <= max_width:
        return text
    ellipsis = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _measure(draw, text[:mid] + ellipsis, font) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    out = text[:lo].rstrip() + ellipsis if lo > 0 else ellipsis
    return out


def _wrap_to_width(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int, max_lines: int):
    """Greedy word wrap into at most `max_lines` lines; None when the words do not fit."""
    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    i = 0
    for _ in range(max_lines):
        cur = ""
        while i < len(words):
            candidate = words[i] if not cur else f"{cur} {words[i]}"
            if _measure(draw, candidate, font) > max_width:
                break
            cur, i = candidate, i + 1
        if cur:
            lines.append(cur)
        if i >= len(words):
            return lines
    return None


def _fit_label(draw: ImageDraw.ImageDraw, text: str, size: float):
    """The PNG reading of `hex_layout.fit_label_lines`: (lines, font) that fit inside the cell.

    The web renderers budget characters from the hexagon's chord; here the glyphs are measured,
    which is exact — but the placement, the line ceiling and the font steps are the same
    contract, so a Discord board and a web board read alike. The ceiling is the cell's own
    (`label_line_ceiling`), fewest lines first (D23b), and the cut takes the widest block (D23c).
    """
    text = (text or "").strip()
    inner = size * 0.94
    biggest = max(LABEL_FONT_FLOOR, int(size * LABEL_FONT_FRACTION))
    if not text:
        return [], _load_font(biggest)

    def block_width(px: int, allowed: int) -> float:
        # The block's usable width: the narrowest band it would occupy, less the side pad (D20).
        line_h = px * LABEL_LINE_RATIO
        top = label_top_offset(size)
        width = inner * 2.0
        for idx in range(allowed):
            edge = max(abs(top + idx * line_h), abs(top + (idx + 1) * line_h))
            width = min(width, 2.0 * hex_half_width(edge, inner))
        return width - 2.0 * LABEL_SIDE_PAD

    for px in range(biggest, LABEL_FONT_FLOOR - 1, -1):
        font = _load_font(px)
        for allowed in range(1, label_line_ceiling(size, px) + 1):
            width = int(block_width(px, allowed))
            lines = _wrap_to_width(draw, text, font, width, allowed)
            if lines is not None:
                return [line for line in lines if line], font

    # The floor font still cannot hold it: every line, and only the last one cut (D19) — the same
    # reading `hex_layout.fit_label_lines` takes, measured in pixels instead of characters.
    # "Every line" means the block that carries the most characters (D23c), so a deep block whose
    # levelled width has collapsed does not win by being the longest, and every band still sits
    # inside the hexagon below it.
    floor_lines, best = 1, 0
    for n in range(1, label_line_ceiling(size, LABEL_FONT_FLOOR) + 1):
        capacity = n * max(1, label_char_budget(size, LABEL_FONT_FLOOR, n))
        if capacity > best:
            floor_lines, best = n, capacity
    font = _load_font(LABEL_FONT_FLOOR)
    width = int(block_width(LABEL_FONT_FLOOR, floor_lines))
    words = text.split()
    lines = []
    i = 0
    for idx in range(floor_lines):
        cur = ""
        while i < len(words):
            candidate = words[i] if not cur else f"{cur} {words[i]}"
            if _measure(draw, candidate, font) > width:
                break
            cur, i = candidate, i + 1
        if idx == floor_lines - 1 and i < len(words):
            rest = (f"{cur} " if cur else "") + " ".join(words[i:])
            cur = _truncate(draw, rest, font, width)
            i = len(words)
        if cur:
            lines.append(cur)
        if i >= len(words):
            break
    return lines, font


def _dash_line(draw: ImageDraw.ImageDraw, p1: tuple[float, float], p2: tuple[float, float], dash: float, gap: float, fill: str, width: int):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length <= 0:
        return
    ux, uy = dx / length, dy / length
    pos = 0.0
    while pos < length:
        end_pos = min(pos + dash, length)
        draw.line([(x1 + ux * pos, y1 + uy * pos), (x1 + ux * end_pos, y1 + uy * end_pos)], fill=fill, width=width)
        pos = end_pos + gap


def _crosshatch(img: Image.Image, cx: float, cy: float, size: float) -> None:
    """Draw a red crosshatch over the hex interior (clipped to the polygon)."""
    hatch = Image.new("RGBA", (img.width, img.height), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hatch)
    step = size * 0.42
    for k in range(-8, 9):
        off = k * step
        hd.line(
            [(cx - size + off, cy - size), (cx - size + off + 2 * size, cy + size)],
            fill=(255, 82, 82, 150),
            width=max(2, int(size * 0.08)),
        )
    # Clip to the hex polygon
    mask = Image.new("L", (img.width, img.height), 0)
    ImageDraw.Draw(mask).polygon(_hex_vertices(cx, cy, size), fill=255)
    img.paste(hatch, (0, 0), mask)


def render_session_png(
    session,
    *,
    include_locked: bool = False,
    pixel_size: int = CANVAS,
) -> BytesIO:
    """Render a HexSession to a PNG (dark HUD style). Returns a BytesIO buffer.

    include_locked=False (default): locked fog-of-war tiles render as dimmed
    "LOCKED" nodes with no prompt contents.
    """
    tiles = list(session.tiles.select_related("challenge_item", "challenge_item__category", "owner", "owner__session").all())
    tiles.sort(key=lambda t: (t.ring, t.q, t.r))
    # Same reading of the selector as the SVG and the JS — one path through the engine, so a
    # Discord board and a web board name the same cell the same way (D14/D22a).
    selectors = hex_engine.selector_names(session, tiles, include_locked=include_locked)
    bands = hex_engine.display_bands(hex_engine.cell_views(tiles), include_locked=include_locked)

    img = Image.new("RGBA", (pixel_size, pixel_size), BG)
    draw = ImageDraw.Draw(img)

    # Corner frame brackets (HUD feel)
    margin = 10
    corner = 18
    draw.rectangle([margin, margin, pixel_size - margin - 1, pixel_size - margin - 1], outline=FRAME, width=2)
    for cx, cy, dx, dy in [
        (margin, margin, 1, 1),
        (pixel_size - margin, margin, -1, 1),
        (margin, pixel_size - margin, 1, -1),
        (pixel_size - margin, pixel_size - margin, -1, -1),
    ]:
        draw.line([(cx, cy), (cx + dx * corner, cy)], fill="#3D4A60", width=3)
        draw.line([(cx, cy), (cx, cy + dy * corner)], fill="#3D4A60", width=3)

    # Title bar
    font_lg = _load_font(20)
    font_sm = _load_font(11)
    font_xs = _load_font(10)
    title = session.title or "Hex-Knockout"
    mode_label = session.get_mode_display() if hasattr(session, "get_mode_display") else session.mode
    draw.text((24, 16), _truncate(draw, title.upper(), font_lg, pixel_size - 48), fill=TEXT, font=font_lg)
    draw.text((24, 42), f"{mode_label}  ·  R{session.grid_radius}  ·  {session.ring_profile.upper()} PROFILE  ·  CODE {session.code}", fill=TEXT_DIM, font=font_sm)
    draw.line([(24, TITLE_BAR - 6), (pixel_size - 24, TITLE_BAR - 6)], fill=FRAME, width=2)

    # Board area
    board_top = TITLE_BAR
    board_bottom = pixel_size - FOOTER
    board_w = pixel_size - 2 * 22
    board_h = board_bottom - board_top - 10

    unit_min_x = unit_max_x = unit_min_y = unit_max_y = 0.0
    if tiles:
        coords = [_axial_to_pixel(t.q, t.r, 1.0) for t in tiles]
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        unit_min_x = min(xs)
        unit_max_x = max(xs)
        unit_min_y = min(ys)
        unit_max_y = max(ys)

    # Account for hex radius (1 unit each side)
    unit_w = (unit_max_x - unit_min_x) + 2.0
    unit_h = (unit_max_y - unit_min_y) + 2.0

    size = min(board_w / max(unit_w, 1e-6), board_h / max(unit_h, 1e-6))

    # Center the board
    drawn_w = (unit_max_x - unit_min_x) * size
    drawn_h = (unit_max_y - unit_min_y) * size
    origin_x = 22 + (board_w - drawn_w) / 2 - unit_min_x * size
    origin_y = board_top + 10 + (board_h - drawn_h) / 2 - unit_min_y * size

    def pixel_of(t) -> tuple[float, float]:
        ux, uy = _axial_to_pixel(t.q, t.r, 1.0)
        return (origin_x + ux * size, origin_y + uy * size)

    def hex_size() -> float:
        return size * 0.94  # slight gap between hexes

    # --- Draw tiles (locked ones first so anything above them shows) ---
    for tile in tiles:
        cx, cy = pixel_of(tile)
        hsize = hex_size()
        verts = _hex_vertices(cx, cy, hsize)
        state = tile.state
        # The drawn band (D22a): the tile's own, the highest filled neighbour's when it has no
        # content, grey when nothing filled touches it. Under fog of war the cell keeps the
        # reading it had before any of this: dim, dashed, its own badge (§17.4).
        fogged = state == "locked" and not include_locked
        band = bands.get((tile.q, tile.r), tile.target_difficulty or 1)
        border = TIER_COLORS.get(band, DEFAULT_TIER_COLOR)
        empty = tile.is_empty and not fogged

        if fogged:
            fill = STATE_FILL["locked"]
            border = BORDER_DIM
        elif state == "locked":
            # include_locked: the reader is told what sits behind the fog, so the border tells
            # them which zone it is in — the same as the SVG does (this used to stay dim here).
            fill = STATE_FILL["locked"]
        elif state == "burned":
            fill = STATE_FILL["burned"]
            border = BURN_CROSS
        elif state == "contested":
            fill = STATE_FILL["contested"]
            border = CONTESTED_RING
        elif state == "claimed" and tile.owner_id:
            fill = _rgba(_parse_hex(tile.owner.faction_color, 110))  # owner tint (semi-transparent)
            border = TIER_COLORS.get(tier, DEFAULT_TIER_COLOR)
        else:
            fill = STATE_FILL.get(state, STATE_FILL["open"])

        if isinstance(fill, tuple):
            fill = fill  # already RGBA
        else:
            fill = (*_parse_hex(fill)[:3], 255)

        # Base fill
        draw.polygon(verts, fill=fill)

        # Subtle inner shading line (darker bottom edge)
        # (skip fancy gradients — keep the HUD flat look)

        # Border
        if state == "contested":
            # dashed amber ring around the hex edges
            for i in range(6):
                p1 = verts[i]
                p2 = verts[(i + 1) % 6]
                _dash_line(draw, p1, p2, dash=6, gap=4, fill=CONTESTED_RING, width=3)
        elif empty and state != "burned":
            # The checkered edge of a cell with no content (D22) — the SVG's stroke-dasharray,
            # drawn here as the same dash/gap run, and never in place of a burned ring.
            for i in range(6):
                _dash_line(
                    draw,
                    verts[i],
                    verts[(i + 1) % 6],
                    dash=CHECKER_DASH[0],
                    gap=CHECKER_DASH[1],
                    fill=border,
                    width=3,
                )
        else:
            draw.polygon(verts, outline=border, width=3)

        # Burned: red crosshatch across the hex
        if state == "burned":
            _crosshatch(img, cx, cy, hsize)

        # Text — the same three blocks in the same places as the server SVG and the JS
        # (services/hex_layout.py is the contract; the PNG measures where they budget).
        sel_text, sel_font = fit_selector(selectors.get((tile.q, tile.r), ""), hsize)
        sel_font = _load_font(sel_font)
        sel_y = cy + hsize * COORD_OFFSET
        draw.text((cx - _measure(draw, sel_text, sel_font) / 2, sel_y), sel_text, fill=TEXT_DIM, font=sel_font)

        if state == "locked" and not include_locked:
            label = "LOCKED"
            label_color = "#4A5568"
        elif state == "burned":
            label = "BURNED"
            label_color = "#B9586A"
        else:
            label = tile.label
            label_color = TEXT
        label_lines, label_font = _fit_label(draw, label, hsize)
        label_px = getattr(label_font, "size", LABEL_FONT_FLOOR)
        label_line_h = label_px * LABEL_LINE_RATIO
        label_top = cy + label_top_offset(hsize)
        for i, line in enumerate(label_lines):
            line_w = _measure(draw, line, label_font)
            draw.text((cx - line_w / 2, label_top + i * label_line_h), line, fill=label_color, font=label_font)

        # Tier badge — the colour's own name (Green/Orange/Red/White), under the top vertex
        # where the selector line now sits below it. No zone to show (band 0) means no badge
        # (D22a): the cell names itself through the selector instead.
        if band != UNCHARTED_BAND:
            tier_badge = tier_name(band)
            tb_font = _load_font(max(TIER_FONT_FLOOR, int(hsize * TIER_FONT_FRACTION)))
            tb_w = _measure(draw, tier_badge, tb_font)
            draw.text((cx - tb_w / 2, cy + hsize * TIER_OFFSET), tier_badge, fill=border if border != BORDER_DIM else "#5A6878", font=tb_font)

    # Footer legend
    footer_y = pixel_size - FOOTER + 8
    legend = "TIER BORDER:  GREEN\u2009ORANGE\u2009RED\u2009WHITE"
    draw.text((24, footer_y), legend, fill=TEXT_DIM, font=_load_font(10))
    total = len(tiles)
    claimed = sum(1 for t in tiles if t.state == "claimed")
    burned = sum(1 for t in tiles if t.state == "burned")
    contested = sum(1 for t in tiles if t.state == "contested")
    draw.text((pixel_size - 330, footer_y), f"CLAIMED {claimed}/{total}   BURNED {burned}   CONTESTED {contested}", fill=TEXT_DIM, font=_load_font(10))

    # Update RGBA->RGB compositing onto darker background for crispness
    out = Image.new("RGBA", (pixel_size, pixel_size), BG)
    out.paste(img, (0, 0), img)
    rgb = out.convert("RGB")

    buf = BytesIO()
    rgb.save(buf, format="PNG")
    buf.seek(0)
    return buf


def _rgba(rgba: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return rgba
