"""Shared pointy-top hex geometry for Simulspace Mesh App renderers.

One source of truth: the Pillow PNG renderer and the server-side SVG canvas
both use these helpers so a board looks identical in Discord and on the web.
"""
from __future__ import annotations

import math

TIER_COLORS = {
    1: "#69F0AE",  # routine / entry (green)
    2: "#FFD54F",  # operative (amber)
    3: "#FF8A65",  # specialist (orange)
    4: "#FF5252",  # prime (red)
}
DEFAULT_TIER_COLOR = "#9AA5B1"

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
    drawn_w = (unit_max_x - unit_min_x) * size
    drawn_h = (unit_max_y - unit_min_y) * size
    origin_x = box_w / 2.0 - (unit_min_x + unit_max_x) / 2.0 * size
    origin_y = box_h / 2.0 - (unit_min_y + unit_max_y) / 2.0 * size
    return size, origin_x, origin_y


def pixel_of(q: int, r: int, size: float, origin_x: float, origin_y: float) -> tuple[float, float]:
    ux, uy = axial_to_pixel(q, r, 1.0)
    return (origin_x + ux * size, origin_y + uy * size)


def trunc_text(text: str, max_chars: int) -> str:
    text = (text or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max(1, max_chars - 1)].rstrip() + "…"
