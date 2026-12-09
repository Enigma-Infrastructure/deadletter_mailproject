"""Server-side SVG canvas for a HexSession (dark HUD style, matches the PNG renderer).

Pure rendering: takes a session and returns svg markup (html.escape-safe for any
user-authored tile labels). The interactive behavior (click -> drawer, claim) is
wired up in the template/JS — this only draws the board.
"""
from __future__ import annotations

import html
import re

from spacemarches.services.hex_layout import (
    BORDER_DIM,
    CONTESTED_RING,
    BURN_CROSS,
    COORD_OFFSET,
    DEFAULT_TIER_COLOR,
    LABEL_LINE_RATIO,
    STATE_FILL,
    TIER_COLORS,
    TIER_FONT_FLOOR,
    TIER_FONT_FRACTION,
    TIER_OFFSET,
    axial_to_pixel,
    fit_hex_size,
    fit_label_lines,
    fit_selector,
    label_top_offset,
    hex_vertices,
    selector_map,
    tier_name,
)

SVG_WIDTH = 800
SVG_HEIGHT = 820
BOARD_PADDING = 42


def _is_hex_color(value) -> bool:
    return bool(value) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)))


def render_hex_svg(
    session,
    *,
    include_locked: bool = False,
    claims: dict | None = None,
    viewer_color: str | None = None,
) -> str:
    """Draw the board.

    `claims` (a shared board only) maps `(q, r)` to `{"count", "mine"}`: a cell shows how many
    members have cleared it, and tints in `viewer_color` when the viewer is one of them. On a
    contested board `claims` is None and ownership drives the fill, as before.
    """
    tiles = list(
        session.tiles.select_related("challenge_item", "challenge_item__category", "owner").all()
    )
    tiles.sort(key=lambda t: (t.ring, t.q, t.r))
    # A tile's name is read off the whole board every time it is drawn (D14/Q10): the selector is
    # a position label, so nothing stores it and a resize re-letters it. One pass, no query.
    selectors = selector_map([(t.q, t.r, t.target_difficulty) for t in tiles])

    coords = [(t.q, t.r) for t in tiles]
    board_w = SVG_WIDTH - 2 * BOARD_PADDING
    board_h = SVG_HEIGHT - 2 * BOARD_PADDING

    size, origin_x, origin_y = fit_hex_size(coords, board_w, board_h, margin=1.05)

    # Shift the origin so the board sits inside the padding
    origin_x = BOARD_PADDING + origin_x
    origin_y = BOARD_PADDING + origin_y

    def pixel_of(t):
        ux, uy = axial_to_pixel(t.q, t.r, 1.0)
        return (origin_x + ux * size, origin_y + uy * size)

    parts = [f'<svg viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" class="hex-svg" role="img" aria-label="Simulspace hex board" xmlns="http://www.w3.org/2000/svg">']
    parts.append(f'<rect x="0" y="0" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" fill="#0B0F17" rx="14"/>')
    parts.append(f'<rect x="8" y="8" width="{SVG_WIDTH - 16}" height="{SVG_HEIGHT - 16}" fill="none" stroke="#1C2534" stroke-width="2" rx="10"/>')

    for tile in tiles:
        cx, cy = pixel_of(tile)
        state = tile.state
        tier = tile.target_difficulty or 1
        border = TIER_COLORS.get(tier, DEFAULT_TIER_COLOR)
        verts = hex_vertices(cx, cy, size * 0.94)
        points = " ".join(f"{x:.1f},{y:.1f}" for x, y in verts)

        if state == "locked" and not include_locked:
            fill = "#0C1119"
            stroke = BORDER_DIM
            dash = ""
        elif state == "burned":
            fill = "#241014"
            stroke = BURN_CROSS
            dash = ""
        elif state == "contested":
            fill = "#17130C"
            stroke = CONTESTED_RING
            dash = 'stroke-dasharray="7 5"'
        elif state == "claimed" and tile.owner_id:
            fc = tile.owner.faction_color or ""
            fill = fc if re.fullmatch(r"#[0-9a-fA-F]{6}", fc) else "#10161F"
            stroke = border
            dash = ""
        else:
            fill = STATE_FILL.get(state, STATE_FILL["open"])
            stroke = border
            dash = ""

        claim = (claims or {}).get((tile.q, tile.r))
        claim_count = claim["count"] if claim else 0
        mine = bool(claim and claim["mine"])

        # Shared board: a cleared field marks itself by *count* on top of the state fill.
        tint = False
        if claim_count and state not in ("burned", "locked"):
            stroke = border
            dash = ""
            if mine and _is_hex_color(viewer_color):
                fill = viewer_color
                tint = True
            else:
                fill = "#16202C"

        opacity = "0.92" if (state == "claimed" or tint) else "1"
        locked = state == "locked" and not include_locked
        # Raw text, escaped only when it is drawn: escaping before wrapping is how a title ends
        # up truncated *inside* `&amp;` and prints as mojibake.
        title = "" if locked else (tile.label or "")
        selector = selectors.get((tile.q, tile.r), "")
        aria = html.escape(f"{state} hex {selector}")

        parts.append(f'<g class="hex-tile hex-tile--{locked and "locked" or state}" data-q="{tile.q}" data-r="{tile.r}" data-selector="{html.escape(selector)}" data-state="{state}" data-tier="{tier}" data-claims="{claim_count}" data-mine="{"1" if mine else "0"}" role="button" tabindex="0" aria-label="{aria}">')
        claim_note = f" · {claim_count} cleared" if claim_count else ""
        parts.append(f'<title>{html.escape(f"{selector} · Ring {tile.ring} · {tier_name(tier)} · {state}{claim_note}")}</title>')
        if (state == "claimed" and tile.owner_id) or tint:
            parts.append(f'<polygon points="{points}" fill="{fill}" fill-opacity="0.22" stroke="{stroke}" stroke-width="3" {dash}/>')
        else:
            parts.append(f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="3" {dash}/>')

        if state == "burned":
            parts.append(f'<line x1="{cx - size * 0.55:.1f}" y1="{cy - size * 0.55:.1f}" x2="{cx + size * 0.55:.1f}" y2="{cy + size * 0.55:.1f}" stroke="{BURN_CROSS}" stroke-width="4" stroke-linecap="round" opacity="0.85"/>')
            parts.append(f'<line x1="{cx + size * 0.55:.1f}" y1="{cy - size * 0.55:.1f}" x2="{cx - size * 0.55:.1f}" y2="{cy + size * 0.55:.1f}" stroke="{BURN_CROSS}" stroke-width="4" stroke-linecap="round" opacity="0.85"/>')

        # tier badge — the colour's own name (Green / Orange / Red / White)
        tier_font = max(TIER_FONT_FLOOR, int(size * TIER_FONT_FRACTION))
        parts.append(f'<text x="{cx:.1f}" y="{cy + size * TIER_OFFSET:.1f}" text-anchor="middle" class="hex-tier" fill="{stroke if not locked else "#5A6878"}" font-size="{tier_font}">{html.escape(tier_name(tier))}</text>')
        # selector — directly under the tier name, so the middle of the cell is the label's. It
        # shrinks, then shortens (`White-AP` -> `W-AP`), rather than printing a raw axial pair.
        sel_text, sel_font = fit_selector(selector, size)
        parts.append(f'<text x="{cx:.1f}" y="{cy + size * COORD_OFFSET:.1f}" text-anchor="middle" class="hex-selector" fill="#7C8B9E" font-size="{sel_font}">{html.escape(sel_text)}</text>')
        # label — wrapped and shrunk to fit the cell (as many lines as the cell has room for)
        label_lines, label_font = fit_label_lines("LOCKED" if locked else title, size)
        label_color = "#4A5568" if locked else ("#B9586A" if state == "burned" else "#E6EDF3")
        label_line_h = label_font * LABEL_LINE_RATIO
        label_top = cy + label_top_offset(size)
        for i, line in enumerate(label_lines):
            line_y = label_top + i * label_line_h + label_font * 0.78
            parts.append(f'<text x="{cx:.1f}" y="{line_y:.1f}" text-anchor="middle" class="hex-label" fill="{label_color}" font-size="{label_font}">{html.escape(line)}</text>')
        # shared-board completion count (one badge, not one avatar per member)
        if claim_count:
            bx = cx + size * 0.52
            by = cy - size * 0.5
            parts.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{size * 0.2:.1f}" fill="#0B0F17" stroke="{stroke}" stroke-width="1.5" opacity="0.9"/>')
            parts.append(f'<text x="{bx:.1f}" y="{by + size * 0.075:.1f}" text-anchor="middle" class="hex-claims" fill="#E6EDF3" font-size="{max(8, int(size * 0.2))}" font-weight="700">{claim_count}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return "\n".join(parts)
