"""Server-side SVG canvas for a HexSession (dark HUD style, matches the PNG renderer).

Pure rendering: takes a session and returns svg markup (html.escape-safe for any
user-authored tile labels). The interactive behavior (click -> drawer, claim) is
wired up in the template/JS — this only draws the board.
"""
from __future__ import annotations

import html
import math
import re

from spacemarches.services import hex_engine
from spacemarches.services.hex_layout import (
    BORDER_DIM,
    CHECKER_DASH,
    CONTESTED_RING,
    BURN_CROSS,
    FRONTIER_DASH,
    FRONTIER_RING,
    FRONTIER_WIDTH,
    COORD_OFFSET,
    LABEL_LINE_RATIO,
    STATE_FILL,
    TIER_FONT_FLOOR,
    TIER_FONT_FRACTION,
    TIER_OFFSET,
    UNCHARTED_BAND,
    axial_to_pixel,
    fit_hex_size,
    fit_label_lines,
    fit_selector,
    generate_axial_coords,
    label_top_offset,
    hex_vertices,
    tier_color,
    tier_name,
    unit_extents,
)

# The canvas a board is drawn into. It used to be a fixed box, which meant every board was
# *squeezed* into it: a radius-7 board came out with cells a third the size of a radius-5 one and
# labels at 7px (measured 2026-12-10n, `docs/mesh-app.md` §24.10). It is now a **minimum** — a
# board that fits keeps exactly the drawing it had, and a board that would need smaller cells makes
# the canvas grow instead of the cells shrinking. That is what Q11 asked to see before the cap was
# allowed past 5 ("a cap the canvas cannot draw is not a cap, it is a hang").
#
# `MIN_CELL_SIZE` is the cell a radius-5 board gets in this box, so every board up to the old cap
# is drawn pixel-for-pixel as it was, and only R6 and R7 grow — which the page then scrolls.
SVG_WIDTH = 800
SVG_HEIGHT = 820
BOARD_PADDING = 42
MIN_CELL_SIZE = fit_hex_size(
    generate_axial_coords(5),
    SVG_WIDTH - 2 * BOARD_PADDING,
    SVG_HEIGHT - 2 * BOARD_PADDING,
    margin=1.05,
)[0]


def _is_hex_color(value) -> bool:
    return bool(value) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)))


def render_hex_svg(
    session,
    *,
    include_locked: bool = False,
    claims: dict | None = None,
    viewer_color: str | None = None,
    frontier: set | None = None,
) -> str:
    """Draw the board.

    `claims` (a shared board only) maps `(q, r)` to `{"count", "mine"}`: a cell shows how many
    members have cleared it, and tints in `viewer_color` when the viewer is one of them. On a
    contested board `claims` is None and ownership drives the fill, as before.

    `frontier` (D69) is the set of `(q, r)` the engine calls the front line — handed in rather than
    re-derived here, which is how the SVG and the client's re-render mark the same cells without
    either of them owning the law. A claimed tile beside the fog is on the line and is **not** in the
    set, so the line can have gaps — a possibility the law allows rather than the normal case, and
    `hex_layout.FRONTIER_RING` carries the measurement. `include_locked` deliberately does not enter
    it: the fog is the viewer's, the frontier is not.

    Each cell draws the band it *shows* rather than the band it was born with — its own when it
    holds content, the highest filled neighbour's when it does not, grey when nothing filled is
    beside it (`hex_engine.display_bands`, D22a) — and a cell holding nothing wears a checkered
    edge, except under fog of war or where the state (burned, contested) already speaks. The name
    beside the badge is lettered by that same band, so the two can never disagree.
    """
    tiles = list(
        session.tiles.select_related("challenge_item", "challenge_item__category", "owner").all()
    )
    tiles.sort(key=lambda t: (t.ring, t.q, t.r))
    # A tile's name is read off the whole board every time it is drawn (D14/Q10): the selector is
    # a position label, so nothing stores it and a resize re-letters it. One pass, no query — and
    # the name and the border both come from the engine's display bands (D22a), so the two cannot
    # drift apart.
    selectors = hex_engine.selector_names(session, tiles, include_locked=include_locked)
    bands = hex_engine.display_bands(hex_engine.cell_views(tiles), include_locked=include_locked)

    coords = [(t.q, t.r) for t in tiles]
    board_w = SVG_WIDTH - 2 * BOARD_PADDING
    board_h = SVG_HEIGHT - 2 * BOARD_PADDING
    size, origin_x, origin_y = fit_hex_size(coords, board_w, board_h, margin=1.05)

    # ...and if that fit would push the cells under the floor, the **canvas** grows (D37). The box
    # is the floor, not the ceiling: what a reader gets is a bigger picture to pan across, never a
    # smaller hexagon to squint at.
    canvas_w, canvas_h = SVG_WIDTH, SVG_HEIGHT
    if size < MIN_CELL_SIZE:
        unit_w, unit_h = unit_extents(coords, margin=1.05)
        canvas_w = max(SVG_WIDTH, math.ceil(unit_w * MIN_CELL_SIZE) + 2 * BOARD_PADDING)
        canvas_h = max(SVG_HEIGHT, math.ceil(unit_h * MIN_CELL_SIZE) + 2 * BOARD_PADDING)
        size, origin_x, origin_y = fit_hex_size(
            coords,
            canvas_w - 2 * BOARD_PADDING,
            canvas_h - 2 * BOARD_PADDING,
            margin=1.05,
        )

    # Shift the origin so the board sits inside the padding
    origin_x = BOARD_PADDING + origin_x
    origin_y = BOARD_PADDING + origin_y

    def pixel_of(t):
        ux, uy = axial_to_pixel(t.q, t.r, 1.0)
        return (origin_x + ux * size, origin_y + uy * size)

    parts = [f'<svg width="{canvas_w}" height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}" class="hex-svg" role="img" aria-label="Simulspace hex board" xmlns="http://www.w3.org/2000/svg">']
    parts.append(f'<rect x="0" y="0" width="{canvas_w}" height="{canvas_h}" fill="#0B0F17" rx="14"/>')
    parts.append(f'<rect x="8" y="8" width="{canvas_w - 16}" height="{canvas_h - 16}" fill="none" stroke="#1C2534" stroke-width="2" rx="10"/>')

    for tile in tiles:
        cx, cy = pixel_of(tile)
        state = tile.state
        # Under fog of war the cell renders exactly as it did before the display band existed
        # (docs/mesh-app.md §17.4): dim, dashed, its own badge, and the label says LOCKED. The
        # drawn band — own, inherited, or grey — is what a reader who *can* see the cell gets.
        fogged = state == "locked" and not include_locked
        band = bands.get((tile.q, tile.r), tile.target_difficulty or 1)
        border = tier_color(band)
        # A cell with no content marks itself with a checkered edge (D22), except where the state
        # already speaks: a burned or contested ring is a stronger reading than "nothing here".
        empty = tile.is_empty and not fogged
        # **The front line, and the mark the law allows** (D69). Read from the set the caller was
        # handed, never re-derived: a renderer that worked it out for itself would be a second answer
        # to a question the engine already answers (`frontier_tiles`), and the first paint and the
        # re-render would eventually disagree about where the edge of the known is.
        on_line = bool(frontier) and (tile.q, tile.r) in frontier
        checker = (
            ' stroke-dasharray="' + " ".join(str(v) for v in CHECKER_DASH) + '"'
            if empty and state not in ("burned", "contested")
            else ""
        )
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
            dash = checker
        else:
            fill = STATE_FILL.get(state, STATE_FILL["open"])
            stroke = border
            dash = checker

        claim = (claims or {}).get((tile.q, tile.r))
        claim_count = claim["count"] if claim else 0
        mine = bool(claim and claim["mine"])

        # Shared board: a cleared field marks itself by *count* on top of the state fill.
        tint = False
        if claim_count and state not in ("burned", "locked"):
            # The mark keeps its own layer (fill/tint + the count badge) without clearing the
            # cell's own reading: an empty cell stays checkered even when someone marked it
            # (§17.4 — claimed-but-empty is still empty).
            stroke = border
            dash = checker
            if mine and _is_hex_color(viewer_color):
                fill = viewer_color
                tint = True
            else:
                fill = "#16202C"

        opacity = "0.92" if (state == "claimed" or tint) else "1"
        locked = fogged
        # Raw text, escaped only when it is drawn: escaping before wrapping is how a title ends
        # up truncated *inside* `&amp;` and prints as mojibake.
        title = "" if locked else (tile.label or "")
        selector = selectors.get((tile.q, tile.r), "")
        aria = html.escape(f"{state} hex {selector}")

        parts.append(f'<g class="hex-tile hex-tile--{locked and "locked" or state}" data-q="{tile.q}" data-r="{tile.r}" data-selector="{html.escape(selector)}" data-state="{state}" data-tier="{band}" data-empty="{1 if empty else 0}" data-claims="{claim_count}" data-mine="{"1" if mine else "0"}" data-frontier="{"1" if on_line else "0"}" role="button" tabindex="0" aria-label="{aria}">')
        claim_note = f" · {claim_count} cleared" if claim_count else ""
        # The line is on the tile's own tooltip too, so it is something a reader is *told* and not
        # only something they are shown a colour for.
        front_note = " · front line" if on_line else ""
        parts.append(f'<title>{html.escape(f"{selector} · Ring {tile.ring} · {tier_name(band)} · {state}{claim_note}{front_note}")}</title>')
        if (state == "claimed" and tile.owner_id) or tint:
            parts.append(f'<polygon points="{points}" fill="{fill}" fill-opacity="0.22" stroke="{stroke}" stroke-width="3" {dash}/>')
        else:
            parts.append(f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="3" {dash}/>')

        # The ring sits at the **full** cell radius, in the gap the 0.94 cell outline leaves, so it
        # never paints over the fill or the text of either life.
        if on_line:
            ring_points = " ".join(f"{x:.1f},{y:.1f}" for x, y in hex_vertices(cx, cy, size))
            parts.append(f'<polygon points="{ring_points}" fill="none" stroke="{FRONTIER_RING}" stroke-width="{FRONTIER_WIDTH}" stroke-dasharray="{FRONTIER_DASH[0]} {FRONTIER_DASH[1]}" class="hex-frontier"/>')

        if state == "burned":
            parts.append(f'<line x1="{cx - size * 0.55:.1f}" y1="{cy - size * 0.55:.1f}" x2="{cx + size * 0.55:.1f}" y2="{cy + size * 0.55:.1f}" stroke="{BURN_CROSS}" stroke-width="4" stroke-linecap="round" opacity="0.85"/>')
            parts.append(f'<line x1="{cx + size * 0.55:.1f}" y1="{cy - size * 0.55:.1f}" x2="{cx - size * 0.55:.1f}" y2="{cy + size * 0.55:.1f}" stroke="{BURN_CROSS}" stroke-width="4" stroke-linecap="round" opacity="0.85"/>')

        # tier badge — the colour's own name (Green / Orange / Red / White). A cell with no zone
        # to show (band 0) draws no badge: it has nothing to name itself after (D22a).
        if band != UNCHARTED_BAND:
            tier_font = max(TIER_FONT_FLOOR, int(size * TIER_FONT_FRACTION))
            parts.append(f'<text x="{cx:.1f}" y="{cy + size * TIER_OFFSET:.1f}" text-anchor="middle" class="hex-tier" fill="{stroke if not locked else "#5A6878"}" font-size="{tier_font}">{html.escape(tier_name(band))}</text>')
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
