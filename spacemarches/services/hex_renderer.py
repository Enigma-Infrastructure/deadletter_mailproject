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

from spacemarches.services.hex_layout import (
    BORDER_DIM,
    BURN_CROSS,
    CONTESTED_RING,
    DEFAULT_TIER_COLOR,
    STATE_FILL,
    TIER_COLORS,
    axial_to_pixel,
    tier_name,
    hex_vertices,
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
        tier = tile.target_difficulty or 1
        border = TIER_COLORS.get(tier, DEFAULT_TIER_COLOR)

        if state == "locked":
            fill = STATE_FILL["locked"]
            border = BORDER_DIM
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
        else:
            draw.polygon(verts, outline=border, width=3)

        # Burned: red crosshatch across the hex
        if state == "burned":
            _crosshatch(img, cx, cy, hsize)

        # Text
        coord_font = _load_font(max(8, int(hsize * 0.24)))
        title_font = _load_font(max(9, int(hsize * 0.30)))

        coord = f"({tile.q},{tile.r})"
        coord_y = cy - hsize * 0.52
        draw.text((cx - _measure(draw, coord, coord_font) / 2, coord_y), coord, fill=TEXT_DIM, font=coord_font)

        # Title
        if state == "locked" and not include_locked:
            label = "LOCKED"
            label_color = "#4A5568"
        elif state == "burned":
            label = "BURNED"
            label_color = "#B9586A"
        else:
            label = tile.label
            label_color = TEXT
        max_w = hsize * 1.72
        title_line = _truncate(draw, label, title_font, max_w)
        tw = _measure(draw, title_line, title_font)
        title_y = cy + hsize * 0.04
        draw.text((cx - tw / 2, title_y), title_line, fill=label_color, font=title_font)

        # Tier badge in the top corner of each hex — the colour's own name (Green/Orange/Red/White)
        tier_badge = tier_name(tier)
        tb_font = _load_font(max(8, int(hsize * 0.2)))
        tb_w = _measure(draw, tier_badge, tb_font)
        draw.text((cx - tb_w / 2, cy - hsize * 0.86), tier_badge, fill=border if border != BORDER_DIM else "#5A6878", font=tb_font)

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
