"""Pure rules for Hex-Bingo / Simulspace Mesh App.

Independent of HTTP and Discord: web views and discord.py commands call the
exact same functions.
"""
from __future__ import annotations

import math
import random
import warnings
from dataclasses import dataclass, field
from typing import Mapping, NamedTuple

from django.db import transaction
from django.utils import timezone

from spacemarches.models import (
    HexBingo,
    HexCategory,
    HexChallengeItem,
    HexParticipant,
    HexSession,
    HexTile,
    HexTileClaim,
    PlayerCategoryProgress,
)
from spacemarches.services import hex_catalogue
# Geometry and the tier palette live in one module (`hex_layout`); `hex_ring` and
# `generate_axial_coords` are re-exported here so callers that imported them from the
# engine keep working. Do not redefine them — that is how two copies drift.
from spacemarches.services.hex_layout import (
    CONTENT_BANDS,
    UNCHARTED_BAND,
    clock_offset,
    generate_axial_coords,
    hex_ring,
    selector_key,
    selector_map,
    tier_color,
    tier_name,
)

AXIAL_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]

# The difficulty gradient's reach (D25): a cell the layer never banded reads the highest
# content-bearing band around it, one lower for every step away. A challenge of band *b* reaches
# exactly *b* steps and the fall-off never goes below Green, so a White lights four rings
# (Red, Orange, Green, Green) and a Green lights exactly the six cells touching it — which is where
# the old one-hop rule already put it. The bound comes from the band table, never from the board.
GRADIENT_MAX_REACH = max(CONTENT_BANDS)

RANK_TITLES = {
    0: "Uninitiated",
    1: "Mesh Novice",
    2: "Field Operative",
    3: "Firewall Specialist",
    4: "Prime Vector",
}

# Difficulty tiers are 1..4 in the model, read from `hex_layout` (see `docs/mesh-app.md` D1);
# their names/colours are Green -> Orange -> Red -> White. Which tier a cell *gets* is a **layer**
# (D21): `layer_tiers` is the one answer, and `map_ring_to_difficulty` is the ring law that two of
# the three layers are. The four bands live in `hex_layout.CONTENT_BANDS` — one home for "the
# bands a challenge can be", so band 0 (Uncharted, D22a) cannot be handed out as a data value.
TIERS = CONTENT_BANDS

# A board is either a **contested** board (knockout: one owner per tile, strike a rival) or a
# **shared** board (every non-knockout mode: a tile is a field everyone marks for themselves).
# `simulspace_net` is a knockout placeholder, so it stays contested.
SHARED_MODES = {"bingo_standard", "goals_map"}


def is_shared_board(session: HexSession) -> bool:
    return session.mode in SHARED_MODES


# The builder's own cap (`MAX_RADIUS` in the views). Held here as well because a grid edit
# goes through the engine, and a cap only one module knows about is a cap with two answers.
# The radius range the product supports (**D37**, 2026-12-10n): 3 rings is the smallest board the
# builder, the resize control and the Discord command offer, and 7 is the largest the canvas draws
# at a readable cell. Three doors enforce it — `_parse_builder`, `resize_grid` and the slash
# command — and `create_hex_session` only **warns** (a soft rail), because a test that needs a
# one-cell probe board must still be able to build one or the smallest board stops being testable.
# R6 and R7 do not squeeze into a fixed picture any more: `hex_svg` grows the canvas instead, which
# is what Q11 asked to see before the cap could pass 5.
MIN_GRID_RADIUS = 3
MAX_GRID_RADIUS = 7


def move_refusal(session: HexSession) -> str | None:
    """Why no *move* may be made on this board right now — asked by every claim path.

    Frozen for moves: archived (D12 — deleting a board hides it, and a hidden board is inert)
    and complete. Board **edits** are gated separately by `hex_edit_service`, because a
    completed board may still be renamed or archived while an archived one may only be
    restored. One answer to each question, in one place.
    """
    if session.archived_at is not None:
        return "This board is archived."
    if session.status == "complete":
        return "Session is already complete."
    return None


def map_ring_to_difficulty(ring: int, radius: int, profile: str = "outward") -> int:
    """The **ring law**: map a ring index (0..radius) to a tier (1..4).

    This is one layer of several, not the whole answer (D21) — it cannot describe a board whose
    difficulty is not shaped like a ring, which is why callers that assign a tier to a *cell*
    go through `layer_tiers`. Any profile that is not `inward` reads outward, so a layer may use
    this as its baseline and then override it per cell.
    """
    if radius <= 0:
        return 1
    normalized = ring / radius  # 0.0 at center -> 1.0 at outer edge
    if profile == "inward":
        normalized = 1.0 - normalized

    if normalized <= 0.25:
        return 1
    elif normalized <= 0.55:
        return 2
    elif normalized <= 0.85:
        return 3
    return 4


# ---------------------------------------------------------------------------
# The difficulty grid (D27) — creation's law for the ring profiles
# ---------------------------------------------------------------------------
# A ring ladder is a function of the ring, and a hex board's rings are not the same size, so the
# band *shares* it hands out are an accident of geometry rather than a design. At R4 outward the
# hardest band is the largest (7 / 12 / 18 / 24 cells), and inward is that ladder reversed ring for
# ring, so the two **easiest** bands land on the two biggest rings — 1 White / 6 Red / 12 Orange /
# 42 Green. The user's report was exactly that, and their instruction was not to invert the ladder
# but to cut the bands out of a *grid*, with mesh integrity as the intensity dial (`docs/mesh-app.md`
# §22).
#
# The law is a lattice value, `v = frac((P*q + Q*r) / PERIOD + PHASE + LEAN * ring / LEAN_RINGS)`,
# cut by the integrity mix's thresholds — and every number in that sentence is a field of `GridSpec`
# below, not a module constant the algorithm reaches for. The phase puts the centre on the lattice's
# own value, so the core reads White on an inward board and soft ground on an outward one; the lean
# is measured in *rings*, not in radius fractions, so a small board is not collapsed by it (R1 is a
# single ring, and a half-cycle shift measured in fractions turned its seven cells into a two-colour
# stripe). The profile decides one thing only — which end of the ladder is hard — and a guarantee
# pass gives every board all four bands, because R1 and R3 cannot carry four bands from a ring law
# at all.
#
# The period matters more than it looks: the pattern's resolution is what the dial cuts, so a
# period too coarse relative to the lean gives the dial a dead zone (see the comment on GRID_SPEC).
# The integrity dial (1..9): the four bands' shares **from the hard end of the ladder to the soft
# one** — White, Red, Orange, Green. Integrity 1 is a degraded mesh (a hard board) and 9 a soft one;
# each row sums to 1.0, and every row cuts the lattice differently, which is what makes the dial a
# dial. Measured at R4 inward, the landed shares track these within the lattice's own resolution
# (`docs/mesh-app.md` §22.6).
INTEGRITY_MIX = {
    1: (0.40, 0.30, 0.20, 0.10),
    2: (0.35, 0.30, 0.22, 0.13),
    3: (0.30, 0.28, 0.24, 0.18),
    4: (0.26, 0.26, 0.26, 0.22),
    5: (0.25, 0.25, 0.25, 0.25),
    6: (0.22, 0.25, 0.26, 0.27),
    7: (0.18, 0.24, 0.28, 0.30),
    8: (0.14, 0.22, 0.30, 0.34),
    9: (0.10, 0.20, 0.32, 0.38),
}
DEFAULT_INTEGRITY = 3
INTEGRITY_CHOICES = tuple(sorted(INTEGRITY_MIX))


@dataclass(frozen=True)
class GridSpec:
    """One generation mode: every number the lattice is built from, in one object.

    The law is a *value*, not a set of module constants the algorithm reaches for: a new generation
    mode is a new `GridSpec` (or a variation of the default), and its picture, the dial's cut points
    and the guarantee pass all travel with it. One pipeline reads it — `generate_bands` — so a caller
    chooses a mode by name (`GENERATION_MODES`) rather than editing the algorithm in place, which is
    what makes the pattern, its output and its randomised points easy to swap (the user's
    instruction, 2026-12-10; §22's numbers are `GRID_SPEC`'s own).

    Fields, and what each one moves:
      period      how many lattice steps the pattern repeats over — the dial's resolution, and the
                  knob that broke the old mod-4 period into dead zones (integrity 5 and 7 alike)
      basis       the lattice's `(q, r)` coefficients
      phase       where the pattern starts, in lattice steps (0.5 puts the centre on the first band)
      lean        how far the grid bends, in lattice steps per ring
      lean_rings  the ring span a full `lean` is measured over — **rings**, not radius fractions,
                  so R1's single ring is not collapsed by a half-cycle shift
      mix         the integrity dial: the four shares, hard end first (White, Red, Orange, Green)
      guarantee   whether a band the pattern missed is carried by moving its least-committed cell
      salt        a string mixed into the phase when non-empty — a **randomised** mode; empty is a
                  *design* (two boards of the same shape read alike), which is D27's choice
    """

    period: int = 9
    basis: tuple[int, int] = (1, 3)
    phase: float = 0.5 / 9
    lean: float = 0.25
    lean_rings: int = 4
    mix: Mapping[int, tuple[float, float, float, float]] = field(
        default_factory=lambda: INTEGRITY_MIX
    )
    guarantee: bool = True
    salt: str = ""

    def phase_for(self, seed: str = "") -> float:
        """Where this mode actually starts: the spec's own phase, plus the seed when it randomises."""
        salt = f"{self.salt}:{seed}" if self.salt else ""
        if not salt:
            return self.phase
        return self.phase + random.Random(f"grid-phase:{salt}").random()

    def value(self, q: int, r: int, seed: str = "") -> float:
        """A cell's lattice value in [0, 1) — pure geometry, no radius in it."""
        raw = (
            (self.basis[0] * q + self.basis[1] * r) / self.period
            + self.phase_for(seed)
            + self.lean * (hex_ring(q, r) / self.lean_rings)
        )
        return raw - math.floor(raw)

    def shares(self, integrity) -> tuple[float, float, float, float]:
        """The mix row for an integrity, clamped into the dial — the database does not enforce 1..9."""
        levels = tuple(sorted(self.mix))
        try:
            value = int(integrity)
        except (TypeError, ValueError):
            value = DEFAULT_INTEGRITY
        value = min(max(value, levels[0]), levels[-1])
        return self.mix[value]

    def cuts(self, integrity) -> list[float]:
        """The three cumulative thresholds this mode cuts the lattice into four bands with."""
        out, acc = [], 0.0
        for share in self.shares(integrity):
            acc += share
            out.append(acc)
        return out


# The mode the product ships (D27), and the register a caller names a mode from — a new construction
# (a different basis, a randomised `salt`, a mode that does not guarantee all four bands) is another
# entry here and nothing else changes.
#
# The shipped spec is **not** the one §22.5 was measured with. That prototype used period 8 with
# basis (1, 2), and measuring it against the dial found its own dead zone: at period 8 the lean's
# `0.5 * ring / 4` lands on the same 1/8 grid as the basis, so the lattice holds only **8 distinct
# values** and the cuts for integrity 4, 5 and 6 all fall between the same pair of them — three
# settings, one board (`docs/mesh-app.md` §22.5 annotates this). Period 9 with basis (1, 3) holds 33
# distinct values at R4, and every one of the nine integrity levels produces a different board at
# R2–R5; the brief's construction is kept as the `brief` mode so the maps it printed are still
# reproducible from the shipped pipeline.
GRID_SPEC = GridSpec()
BRIEF_SPEC = GridSpec(period=8, basis=(1, 2), phase=0.5 / 8, lean=0.5, lean_rings=4)
GENERATION_MODES: dict[str, GridSpec] = {
    "grid": GRID_SPEC,
    "brief": BRIEF_SPEC,
}
DEFAULT_MODE = "grid"


def resolve_mode(mode=None) -> GridSpec:
    """A generation mode by name (or a `GridSpec` itself, or nothing = the default mode).

    An unknown name is the default rather than an error, the same convention `layer_tiers` keeps for
    an unknown *profile* — the model's choices are not enforced by the database, and a board must
    still be buildable from a value this module has never heard of.
    """
    if isinstance(mode, GridSpec):
        return mode
    if isinstance(mode, str) and mode:
        return GENERATION_MODES.get(mode, GRID_SPEC)
    return GRID_SPEC


def grid_value(q: int, r: int, *, spec: GridSpec = None, seed: str = "") -> float:
    """A cell's lattice value under a mode — `GridSpec.value` with the default filled in."""
    return (spec or GRID_SPEC).value(q, r, seed)


# ---------------------------------------------------------------------------
# The seed gradient (D34/D35) — creation's law for every profile
# ---------------------------------------------------------------------------
# The difficulty grid (D27) cut bands *out of* a pattern: its areas were right and its adjacency
# was noise — measured on the boards left in the dev DB, **26%** of neighbouring cells sharing a
# band and **44** pairs jumping three bands. The user's report asked for the other construction,
# in their words: *"it's chosen every spot randomly, instead of choosing and placing the 'white'
# (hardest) spots, and generating the gradient from there"* (`docs/mesh-app.md` §24). So creation
# now **places the hard spots and grades outward from them**, and the lattice is no longer
# creation's law — it survives as `GridSpec`, which the `coarse` pattern still reads for its
# ordering (§24.3 D34).
#
# Three numbers decide a board, and each has exactly one home:
#   the pattern   which cells are *candidate* anchors, hardest-position first (the algorithm)
#   the dial      how many anchors there are, and what each one carries (integrity)
#   the gradient  every cell reads the strongest anchor that reaches it, one band down per ring
#
# `bands_from_seeds` is the gradient, and it is **1-Lipschitz by construction**: an anchor of band
# `b` reads `b` on its own cell and on the ring beside it, `b - 1` two steps out, and so on, floored
# at Green. A maximum over anchors of a function that can fall at most one band per step can only
# rise or fall at most one band across an edge — which is *why* no generated board has a three-band
# neighbour. The guarantee pass below therefore moves single cells and re-checks the same invariant
# rather than re-deriving it, and smoothing can never introduce a jump for the same reason it never
# accepts one.
#
# An anchor only ever speaks for `anchor` rings of ground: further out than that it has said
# nothing and the floor (Green) stands. Which is also why the anchors are **thinned** before they
# become seeds: a seed reads its own band on the cell beside it (D33), so a White anchor lights
# seven cells, and a board whose anchors sit closer together than that comes out nearly all White —
# measured at R4 inward, spacing 1 gave 53 of 61 cells White against a mix asking for 18. Four steps
# is the brief's own number for the same reason the module comment gives: it is the reach of the
# hardest band, so one anchor's ground is its own ring rather than its neighbour's.
ANCHOR_SPACING = 4


def bands_from_seeds(cells, seeds, *, floor: int = 1) -> dict[tuple[int, int], int]:
    """**The gradient**: every cell's band given the hard spots that were placed (D34).

    `seeds` is an iterable of `(cell, band)`. A cell reads the strongest seed that still reaches it:
    `max(floor, band - max(0, steps - 1))` over the seeds within `band` rings of it, and `floor`
    where nothing reaches — so a cell standing beside a White *is* White ground and the fall-off
    begins one ring out, which is the same reading `display_bands` gives an empty cell (D33). Born
    ground and read ground therefore agree by construction, rather than by two laws that agree by
    accident.

    Pure over its arguments: no database, no clock, no randomness, bounded by `len(cells) *
    len(seeds)`.
    """
    cells = list(cells)
    out: dict[tuple[int, int], int] = {cell: floor for cell in cells}
    for source, band in seeds:
        for target in cells:
            steps = _hex_distance(target, source)
            if steps > band:  # a band's reach comes from the band table, never from the board
                continue
            reading = max(floor, band - max(0, steps - 1))
            if reading > out[target]:
                out[target] = reading
    return out


# ---------------------------------------------------------------------------
# The three anchor patterns (D34) — where the hard spots are placed
# ---------------------------------------------------------------------------
# Each pattern returns **candidate cells hardest-position first**. The dial then thins the list to
# `anchor_spacing(integrity)` apart and gives the survivors their bands by the mix's cumulative
# shares over their rank — so the pattern decides the *shape* of the difficulty and the dial its
# *areas*, and neither has to know about the other.
#
# The model's choices are not enforced by the database, so every pattern is handed any `profile`
# this module has never heard of as an outward one — the one convention `map_ring_to_difficulty`
# already keeps — and `resolve_algorithm` falls back to the default rather than raising.


def _rings_from_hard_end(radius: int, profile: str) -> list[int]:
    """Ring indices, the profile's hard end first — the one reading of *which end is hard*."""
    if profile == "inward":
        return list(range(0, radius + 1))
    return list(range(radius, -1, -1))


def _ring_cells(cells, ring: int) -> list[tuple[int, int]]:
    """One ring's cells, clockwise from the north-east corner — a total, quotable order."""
    return sorted((c for c in cells if hex_ring(*c) == ring), key=lambda c: clock_offset(*c))


def _rotated(ring_cells, rng):
    """A ring's cells from a seeded start angle — a rotation moves every anchor on the ring."""
    if not ring_cells:
        return ring_cells
    pivot = rng.randrange(len(ring_cells))
    return ring_cells[pivot:] + ring_cells[:pivot]


def _pattern_rimcore(cells, *, radius, profile, spec, seed) -> list[tuple[int, int]]:
    """Rim & Core Anchors: rings from the hard end, each ring walked from a seeded angle.

    The smooth and predictable pattern: the profile's own rim or core first, then each ring inward,
    and the seed decides only where on the ring the walk begins.
    """
    rng = random.Random(f"{seed}:rimcore")
    out: list[tuple[int, int]] = []
    for ring in _rings_from_hard_end(radius, profile):
        out.extend(_rotated(_ring_cells(cells, ring), rng))
    return out


def _pattern_coarse(cells, *, radius, profile, spec, seed) -> list[tuple[int, int]]:
    """Coarse Anchor Grid: rings from the hard end, each ring ordered by the grid's own value.

    Where the other two walk a ring by angle, this one walks it by the lattice — `spec.value` with
    the spec's phase rotated by a seeded shift — which is what keeps `GridSpec`, `grid_value` and
    the `brief`/`grid` modes a caller's decision rather than dead code. The anchors therefore land
    on a *grid* rather than a spoke, and the seed moves the whole grid.
    """
    shift = random.Random(f"{seed}:coarse").random()
    out: list[tuple[int, int]] = []
    for ring in _rings_from_hard_end(radius, profile):
        out.extend(
            sorted(
                _ring_cells(cells, ring),
                key=lambda cell: ((spec.value(*cell) + shift) % 1.0, clock_offset(*cell)),
            )
        )
    return out


def _pattern_jitter(cells, *, radius, profile, spec, seed) -> list[tuple[int, int]]:
    """Ring Anchors with Jitter: rings ordered by the ring law, each ring shuffled by the seed.

    The pattern that keeps `map_ring_to_difficulty` a caller: the ring law still decides *which
    ring* is the hardest (its R1-R5 table pin stays honest), and the seed scatters the anchors that
    survive the thinning round that ring. This is D35's answer made literal — the randomness is
    **placement**, never a per-cell value.
    """
    rng = random.Random(f"{seed}:jitter")
    out: list[tuple[int, int]] = []
    for ring in sorted(
        range(radius + 1),
        key=lambda r: (map_ring_to_difficulty(r, radius, profile), r),
        reverse=True,
    ):
        ring_cells = _ring_cells(cells, ring)
        rng.shuffle(ring_cells)
        out.extend(ring_cells)
    return out


# The register a caller names an algorithm from — a new pattern is one entry here, one key in
# `HexSession.GENERATION_ALGORITHM_CHOICES` and nothing else changes (the builder's own seam,
# `test_the_engine_offers_every_algorithm_the_builder_offers`).
GENERATION_ALGORITHMS = {
    "rimcore": _pattern_rimcore,
    "coarse": _pattern_coarse,
    "jitter": _pattern_jitter,
}
DEFAULT_ALGORITHM = "coarse"


def resolve_algorithm(algorithm=None):
    """A pattern function by name, falling back to the default rather than raising.

    The model's choices are not enforced by the database and the builder already falls back to the
    default for an algorithm it does not know; the engine keeps the same convention, so an
    algorithm the builder offers and the engine has never heard of is impossible rather than a 500.
    """
    if callable(algorithm):
        return algorithm
    if isinstance(algorithm, str) and algorithm:
        return GENERATION_ALGORITHMS.get(algorithm, GENERATION_ALGORITHMS[DEFAULT_ALGORITHM])
    return GENERATION_ALGORITHMS[DEFAULT_ALGORITHM]


def _anchors(
    cells,
    *,
    radius: int,
    profile: str,
    spec: GridSpec,
    seed: str,
    algorithm=None,
) -> list[tuple[int, int]]:
    """The anchors of a profile, thinned to `ANCHOR_SPACING` and ordered hardest end first.

    Two steps, and they answer two different questions. The **pattern** decides which cells are
    anchors at all — that is what makes three algorithms three boards — and the thinning keeps them
    far enough apart that each one's reach is its own ground. Then the survivors are ordered by
    **how far they stand from the profile's hard end**, which is the only thing that decides which
    of them is White: an anchor on the rim gets the hardest band on an `outward` board and the
    softest on an `inward` one, so the profile keeps its one meaning ("the core is the hard end") no
    matter which pattern placed the anchor. The pattern's own order is the tie-break, so two anchors
    on the same ring keep the pattern's choice between them.
    """
    ordered = resolve_algorithm(algorithm)(
        cells, radius=radius, profile=profile, spec=spec, seed=seed
    )
    chosen: list[tuple[int, int]] = []
    for cell in ordered:
        if all(_hex_distance(cell, other) >= ANCHOR_SPACING for other in chosen):
            chosen.append(cell)
    inward = profile == "inward"
    return [
        cell
        for _, _, cell in sorted(
            (
                # steps from the profile's hard end: 0 at the core for `inward`, 0 at the rim
                # for everything else (the one convention `map_ring_to_difficulty` keeps)
                ((hex_ring(*cell) if inward else radius - hex_ring(*cell)), index, cell)
                for index, cell in enumerate(chosen)
            )
        )
    ]


def _seed_bands(
    anchors: list[tuple[int, int]], *, integrity, spec: GridSpec
) -> list[tuple[tuple[int, int], int]]:
    """What each anchor carries: the mix's cumulative shares cut over the anchor's rank.

    No spacing skips: every anchor takes its band from its own position in the ranking, so thinning
    the list moves every band with it. (Skipping an anchor that sat too close to one already chosen
    is what pushed a White onto an inward board's rim corner in the third prototype.)
    """
    cuts = spec.cuts(integrity)
    count = len(anchors)
    seeds: list[tuple[tuple[int, int], int]] = []
    for index, cell in enumerate(anchors):
        percentile = (index + 0.5) / count
        band = (
            4
            if percentile < cuts[0]
            else 3
            if percentile < cuts[1]
            else 2
            if percentile < cuts[2]
            else 1
        )
        seeds.append((cell, band))
    return seeds


def _adjacent_pairs(cells) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Every unordered pair of neighbours, each once — the probe every adjacency number here uses."""
    cells = set(cells)
    pairs: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    for cell in cells:
        for dq, dr in AXIAL_DIRECTIONS:
            other = (cell[0] + dq, cell[1] + dr)
            if other in cells:
                pairs.add(tuple(sorted((cell, other))))
    return sorted(pairs)


def _relax(bands, cells, edges=None):
    """Take the jump out of an edge by lowering the higher side — never raising the lower one.

    Lowering the harder cell is the only direction that cannot invent hard ground: the board was
    placed and graded, and a repair may soften what the placement over-reached, not sharpen what the
    gradient deliberately left easy. Bounded by construction — every move lowers the band of exactly
    one cell, and bands are positive integers.

    `edges` is the board's adjacency list, passed in by a caller that is testing many cells against
    the same board: recomputing it here made the guarantee pass quadratic in the board's edges, and
    the D34 sweep went from 4s to over 150s on that alone.
    """
    bands = dict(bands)
    edges = _adjacent_pairs(cells) if edges is None else edges
    for _ in range(len(cells) * len(CONTENT_BANDS) + 1):
        hit = False
        for a, b in edges:
            delta = bands[a] - bands[b]
            if delta >= 3:
                bands[a] = bands[b] + 2
                hit = True
                break
            if delta <= -3:
                bands[b] = bands[a] + 2
                hit = True
                break
        if not hit:
            return bands
    return bands


def _guarantee_all_bands(bands, cells, *, wanted=None):
    """Give a board every band it is meant to show, in **cell space** (D27e kept).

    `bands_from_seeds` cannot express a band the anchors cannot hold: one White anchor covers all
    seven cells of R1, so the colder bands are unreachable from seeds alone and the board would come
    out a single colour — which turns a tier bingo into a demand nobody can meet. So the missing
    bands are *demoted in* one at a time, coldest cell first, and every candidate is checked against
    the two promises the board still owes: the band must survive, and no band the cell was carrying
    may be robbed. A cell already tried for a band is never tried for it again, which is what stops
    two missing bands from trading the same cell forever (they did, in the first draft).
    """
    bands = dict(bands)
    cells = list(cells)
    wanted = wanted if wanted is not None else CONTENT_BANDS
    edges = _adjacent_pairs(cells)
    tried: dict[int, set] = {}
    for _ in range(len(cells) + 8):
        missing = [band for band in wanted if band not in bands.values()]
        if not missing:
            return bands
        moved = False
        for band in missing:
            order = sorted(cells, key=lambda cell: (bands[cell], hex_ring(*cell), cell))
            seen = tried.setdefault(band, set())
            for cell in order:
                if cell in seen or bands[cell] == band:
                    continue
                seen.add(cell)
                trial = dict(bands)
                trial[cell] = band
                relaxed = _relax(trial, cells, edges)
                if band not in relaxed.values():
                    continue
                if not (set(bands.values()) - {bands[cell]}) <= set(relaxed.values()):
                    continue  # a repair that eats a band is a new defect, not a fix
                bands = relaxed
                moved = True
                break
            if moved:
                break
        if not moved:
            return bands
    return bands


def generate_bands(
    cells,
    *,
    profile: str,
    integrity,
    spec: GridSpec = None,
    seed: str = "",
    algorithm: str | None = None,
    radius: int | None = None,
) -> dict[tuple[int, int], int]:
    """**The one generation pipeline**: a set of cells in, a band for each out (D34).

    1. the profile picks the pattern's hard end (`hotspot` picks its pockets instead — D35);
    2. the pattern ranks the cells, the dial thins the ranking and gives the survivors bands;
    3. `bands_from_seeds` grades every cell from those anchors;
    4. the guarantee pass supplies what seeds cannot express, re-checking the one invariant the
       gradient already guarantees.

    `profile` still decides which end of the ladder is hard and nothing else — `inward` puts the
    hard end at the core, any other profile at the rim. `integrity` picks the shares, `spec` is the
    mode and `seed` is read by the pattern. The guarantee pass is a *board* property and needs a
    board, so it is skipped for a set too small to carry four bands — `layer_tier`'s one-cell
    question then answers the ring law rather than inventing a band for a cell that is nobody's
    board.

    Pure over its arguments: it reads no database, writes nothing and is bounded by the cells it was
    handed.
    """
    cells = list(cells)
    if not cells:
        return {}
    radius = max(radius or 0, max(hex_ring(*cell) for cell in cells))
    spec = spec or GRID_SPEC
    if len(cells) < len(CONTENT_BANDS):
        # A set too small to carry a gradient is not a board — it is one question about one cell
        # (`layer_tier`), and the ring law is the only rule that can answer it without inventing
        # ground: a percentile over one anchor reads whatever the dial's first cut happens to be
        # (band 3 at integrity 3), which made a radius-0 board Red. §24.6 keeps the guarantee a
        # *board* property, and this is the same line drawn for the corners of a real board.
        return {
            cell: map_ring_to_difficulty(hex_ring(*cell), radius, profile) for cell in cells
        }
    if profile == HOTSPOT_PROFILE:
        # D35: the randomness is the *placement* — `hotspot_coords` chooses the pockets and the
        # gradient is generated from them, exactly like every other profile. The algorithm is not
        # consulted (Q23 keeps the pockets' base open); what it looks like is one law, not two.
        seeds: list[tuple[tuple[int, int], int]] = [
            (cell, HOTSPOT_TIER) for cell in hotspot_coords(radius, seed)
        ]
    else:
        seeds = _seed_bands(
            _anchors(
                cells,
                radius=radius,
                profile=profile,
                spec=spec,
                seed=seed,
                algorithm=algorithm,
            ),
            integrity=integrity,
            spec=spec,
        )
    bands = bands_from_seeds(cells, seeds)
    if len(cells) >= len(CONTENT_BANDS):
        bands = _guarantee_all_bands(bands, cells)
    return bands


# ---------------------------------------------------------------------------
# Difficulty layers (D21) — what tier a *cell* gets
# ---------------------------------------------------------------------------
# A layer plants difficulty deliberately instead of only scaling it from the edge. `hotspot` is
# the first one: elite pockets inside the board, with the difficulty boundary propagating outward
# from each, so the interior can be hard ground without the outer edge losing its scaling
# (`docs/meshapp-roadmap.md` S1/Q23).
HOTSPOT_PROFILE = "hotspot"
HOTSPOT_TIER = 4  # an elite pocket is White — the notes' "a set difficulty, like 'elites'"


def hotspot_count(radius: int) -> int:
    """How many elite pockets a hotspot layer plants: one per two rings, never none."""
    return max(1, radius // 2)


def hotspot_ground(radius: int) -> list[tuple[int, int]]:
    """The cells an elite may be planted on: the board's **inner half**.

    The inner half is the point of the layer. An elite on ring 4 of an R5 board sits where the
    ring law already said White, so it would change almost nothing; an elite where the ring law
    says Green is what makes the interior hard ground and breaks the board's difficulty out of a
    plain ring (`docs/meshapp-roadmap.md` S1). The outer ring is never elite, so the edge keeps
    reading as the hard boundary it is.
    """
    inner = max(0, radius // 2)
    return sorted((q, r) for q, r in generate_axial_coords(radius) if hex_ring(q, r) <= inner)


def hotspot_coords(radius: int, seed: str) -> list[tuple[int, int]]:
    """The elite cells of a hotspot layer, derived from the board's own code.

    Seeded by `(seed, radius)`: the same session code always yields the same board, which is what
    lets a resize re-derive the layer rather than store it. A hand-placed hotspot needs a field
    and an editor and is not this slice (Q23).

    Pockets are kept at least two steps apart, so `hotspot_count` elites are that many pockets
    rather than one blob. A board with no room for that many separated pockets gets fewer of them
    — taking them adjacent would be one pocket wearing two names.
    """
    candidates = hotspot_ground(radius)
    count = min(hotspot_count(radius), len(candidates))
    if not count:
        return []
    shuffled = list(candidates)
    random.Random(f"{seed}:hotspots:{radius}").shuffle(shuffled)
    chosen: list[tuple[int, int]] = []
    for cell in shuffled:
        if any(_hex_distance(cell, other) < 2 for other in chosen):
            continue
        chosen.append(cell)
        if len(chosen) == count:
            break
    return sorted(chosen)


def layer_tiers(
    cells,
    *,
    radius: int,
    profile: str,
    seed: str = "",
    integrity=DEFAULT_INTEGRITY,
    mode=None,
    algorithm: str | None = None,
) -> dict[tuple[int, int], int]:
    """Every cell's tier under one layer, in one pass — the single entry point (D21).

    `create_hex_session` is the only caller that *builds* from this (`resize_grid` deliberately does
    not read the layer at all since D25), so a board's bands have one author and no second caller
    can disagree about them.

    **All three profiles are now one law** (D34/D35): `generate_bands` places the hard spots and
    grades outward from them. The two ring profiles and the hotspot profile differ only in where the
    spots come from — the rim, the core, or the elites' own pockets (`hotspot_coords`, D35) — which
    is what the user asked for: *"it's chosen every spot randomly, instead of choosing and placing
    the 'white' (hardest) spots, and generating the gradient from there"*.

    Until 2026-12-10 this was two constructions: the ring profiles read the **difficulty grid**
    (D27, a lattice cut by the integrity mix) and the hotspot profile was the **maximum** of the
    ring law and the hotspot law. The lattice's areas were right and its adjacency was noise; the
    hotspot law was the gradient the user wanted and the two plain profiles read as the random one —
    exactly backwards (§24.1). Both are gone from creation. `map_ring_to_difficulty` keeps a caller
    (the `jitter` pattern's ordering) and its R1–R5 table pin, and `GridSpec` keeps one (the
    `coarse` pattern reads `spec.value`), so neither is dead code.

    `mode` names a generation mode (`GENERATION_MODES`) for the algorithms that read a lattice; the
    default is `DEFAULT_MODE`, and a caller may pass a `GridSpec` directly. The hotspot profile does
    not consult it (Q23 keeps the pockets' base open).

    A board built before D34 keeps the bands it stored: the no-migration promise of §22.9 still
    holds, because a band is a value on a tile and nothing re-derives it.
    """
    return generate_bands(
        list(cells),
        radius=radius,
        profile=profile,
        integrity=integrity,
        spec=resolve_mode(mode),
        seed=seed,
        algorithm=algorithm,
    )


def layer_tier(
    q: int,
    r: int,
    *,
    radius: int,
    profile: str,
    seed: str = "",
    integrity=DEFAULT_INTEGRITY,
    mode=None,
    algorithm: str | None = None,
) -> int:
    """One cell's tier under a layer — `layer_tiers` for a single cell (one implementation)."""
    return layer_tiers(
        [(q, r)],
        radius=radius,
        profile=profile,
        seed=seed,
        integrity=integrity,
        mode=mode,
        algorithm=algorithm,
    )[(q, r)]


CORNER_ANGLES = (0.0, 60.0, 120.0, 180.0, 240.0, 300.0)


class CellView(NamedTuple):
    """One cell as the display band needs it: **values, not a row** (D45).

    The gradient law is a law over *positions*, and it needs four facts about one. Two of them are
    independent, which is the reason this is not a `(q, r, band, state)` triple: `band` is the band
    the cell was **born** with, and an *empty* cell still has one — it is exactly that born band
    which survives under fog — while `has_content` says whether the cell is a gradient **source**.
    Folding the two into one field cannot spell "empty ground that was born White".
    """

    q: int
    r: int
    band: int
    has_content: bool
    state: str


def cell_views(tiles) -> list[CellView]:
    """The one place a `HexTile` row becomes a `CellView` (D45).

    `band` is `target_difficulty or 1` — the renderers' own reading of a null/0 data band (D1) —
    and `has_content` is the negation of `HexTile.is_empty`, so the border a reader sees and the
    drawer that names it still cannot disagree at the edges (D22). Nothing here loads a challenge
    row: an empty cell is exactly the case where there is none to load.
    """
    return [
        CellView(
            q=tile.q,
            r=tile.r,
            band=tile.target_difficulty or 1,
            has_content=not tile.is_empty,
            state=tile.state,
        )
        for tile in tiles
    ]


def display_bands(cells, *, include_locked: bool = False) -> dict[tuple[int, int], int]:
    """`(q, r) -> the band a reader *sees* on that cell (D22a, extended by D25).

    Takes `CellView`s (D45), not rows, so the law is over positions: a caller that holds no
    `HexTile` — a bingo layer, a test, another game's board — can still ask what a board reads as.
    `cell_views` is the adapter.

    A cell with content shows the band it was born with. A cell without one shows the **difficulty
    gradient** around it: the strongest band it is within reach of, the step down beginning **one
    ring out** from the challenge carrying it, never below Green, and `UNCHARTED_BAND` (grey) when
    nothing filled is within reach at all (F2's tile half: this is a fact about the *board*; fog of
    war, which is the reader's state, stays its own `locked` reading).

    **The ring touching a challenge is that challenge's own band (D33).** A cell beside a White asks
    for a White submission; Red begins two hops out. Until 2026-12-10k the decrement applied on the
    first hop (`source - (taken + 1)`), so the ground a player stood on beside White ground asked
    them for Red — which is the report that changed it: *"Rather than having the tiles next to a
    white, asking for a white submission - it now seems to prompt for a red ... Step down should be
    one further away."* That first-hop decrement was D25's own rule (`one band lower per step`),
    written to stop "the outer ring defaulting fully to white" — the reason survives, the ring it
    starts on does not.

    A band *b* still reaches exactly `b` steps — a White lights four rings (4, 3, 2, 1), a Green only
    the six cells touching it, which is where the old one-hop rule already put it — so the walk is
    bounded by the band table rather than by the board, and the floor keeps "something is near" from
    reading as "nothing is near": a cell beside a Green challenge is Green ground, not grey.

    `include_locked` is the fog switch, and it is here rather than in each renderer so the name,
    the border and the badge cannot apply it differently: a cell the reader may not learn about
    (`state == "locked"` and the caller has not lifted the fog) keeps **its own band**, which is
    what it drew before the display band existed (§17.4). Neighbours still inherit *from* it —
    its band is already drawn dimmed beside them under fog, so this leaks nothing new.

    Pure over the tiles in hand: it writes nothing, queries nothing, never loads a challenge row,
    and never touches `target_difficulty` — placement, tier bingos and the tile editor keep reading
    that, which is what makes command-driven checking off stable (F1). Bounded by construction: one
    pass over the board, and a walk no longer than the band table allows.

    Iterated twice — once to find the sources and the fog, once to write the answer — so `cells` is
    materialised rather than trusted to be a sequence. A generator would otherwise leave `out`
    silently empty, which is the kind of wrong answer that looks like a rendering bug.
    """
    cells = list(cells)
    own: dict[tuple[int, int], int] = {}
    empty: set[tuple[int, int]] = set()
    fogged: set[tuple[int, int]] = set()
    for cell in cells:
        coord = (cell.q, cell.r)
        if cell.has_content:
            # The renderers' own reading of a null/0 data band: a cell shows band 1 (D1).
            own[coord] = cell.band
        else:
            empty.add(coord)
        if cell.state == "locked" and not include_locked:
            fogged.add(coord)

    # The gradient, out from every content-bearing cell (D25). Each source carries its own reach,
    # so a White pocket decides its neighbourhood while a lone Green lights only the ring touching
    # it. A cell is only ever written by a *stronger* reading than it already holds, and only empty
    # ground is written at all — the walk is bounded by the band table, not by the board.
    best = dict(own)
    # `(q, r, the band of the challenge this front came from, steps taken so far)`
    frontier = [(q, r, band, 0) for (q, r), band in own.items()]
    for _step in range(GRADIENT_MAX_REACH):
        reached: list[tuple[int, int, int, int]] = []
        for q, r, source, taken in frontier:
            if taken >= source:
                continue  # this challenge has reached exactly as far as its own band allows
            # One band harder than the reading before D33: the first hop keeps the source's own band
            # (a cell beside a White is White ground) and the fall-off starts from there.
            reading = max(1, source - taken)
            for dq, dr in AXIAL_DIRECTIONS:
                coord = (q + dq, r + dr)
                if coord not in empty or best.get(coord, 0) >= reading:
                    continue
                best[coord] = reading
                reached.append((coord[0], coord[1], source, taken + 1))
        if not reached:
            break
        frontier = reached

    out: dict[tuple[int, int], int] = {}
    for cell in cells:
        coord = (cell.q, cell.r)
        if coord in fogged:
            # Fog keeps this cell's own badge and edge (§17.4): no inherited colour, no grey.
            out[coord] = own.get(coord, cell.band)
            continue
        if coord not in empty:
            out[coord] = own[coord]
            continue
        out[coord] = best.get(coord, UNCHARTED_BAND)
    return out


def selector_names(session: HexSession, tiles=None, *, include_locked: bool = False) -> dict[tuple[int, int], str]:
    """`(q, r) -> "White-C"` for every tile of a board, as the rows are right now.

    The name of a position is derived whenever it is needed and never stored (D14/Q10), and it
    takes the whole board to compute, so a caller that has not already read the tiles pays one
    query. Pass `tiles` when they are in hand — the payload and the two renderers all do.

    Tiles are lettered by the band a reader *sees* (`display_bands`, D22a), not by the band they
    were born with: an empty cell is lettered in the band it inherits, an undiscovered one under
    `Uncharted`, and a cell behind fog in its own band (so its name still matches the badge it
    draws). Grouping by the drawn band is what keeps a name unique (prefix and letter from the
    same set) and keeps "check this tile off by its name" one answer across the canvas, the SVG,
    the PNG and a command (the user's F1).
    """
    if tiles is None:
        tiles = list(session.tiles.all())
    bands = display_bands(cell_views(tiles), include_locked=include_locked)
    return selector_map((q, r, band) for (q, r), band in bands.items())


def _hex_distance(a: tuple[int, int], b: tuple[int, int]) -> int:
    """Hex distance between two axial cells (steps, not Euclidean)."""
    dq, dr = a[0] - b[0], a[1] - b[1]
    return max(abs(dq), abs(dr), abs(dq + dr))


def placement_order(coords, *, limit: int | None = None) -> list[tuple[int, int]]:
    """The order a scarce tier hands its items out in (D15).

    1. **Corners first** — the six cells of the set's outermost ring that sit on the corner
       directions (`(k,-k)`, `(k,0)`, `(0,k)` and their opposites), clockwise from the north-east
       corner. Those are the farthest points of the band, and the ones a player walks to last, so
       the rarest tier is what they find there.
    2. **Then the biggest gaps** — repeatedly the cell farthest from its nearest already-chosen
       cell, so a tier spreads across its whole band instead of clumping where it began. Ties go
       to the inner, then the clockwise cell, which makes the order total and quotable in a test.

    `limit` stops the walk once the caller has as many positions as it has items; the rest of the
    order is never read. With no corners in the set (a band sliver) the gap rule alone decides.
    """
    coords = list(dict.fromkeys(coords))
    if not coords:
        return []
    if limit is not None and limit >= len(coords):
        return coords
    max_ring = max(hex_ring(q, r) for q, r in coords)
    chosen: list[tuple[int, int]] = []
    for angle in CORNER_ANGLES:
        best = None
        for cell in coords:
            if hex_ring(*cell) != max_ring:
                continue
            off = clock_offset(*cell)
            delta = min((off - angle) % 360.0, (angle - off) % 360.0)
            if delta <= 0.5 and (best is None or selector_key(*cell) < selector_key(*best)):
                best = cell
        if best is not None and best not in chosen:
            chosen.append(best)
    chosen.sort(key=lambda cell: clock_offset(*cell))
    remaining = [cell for cell in coords if cell not in chosen]
    while remaining and (limit is None or len(chosen) < limit):
        best, best_key = None, None
        for cell in remaining:
            gap = min((_hex_distance(cell, picked) for picked in chosen), default=0)
            key = (-gap, selector_key(*cell))
            if best_key is None or key < best_key:
                best, best_key = cell, key
        chosen.append(best)
        remaining.remove(best)
    return chosen[:limit] if limit is not None else chosen


def allocate_positions(
    tiles: list[HexTile],
    *,
    supply_by_tier: Mapping[int, int],
) -> dict:
    """Which positions get content, and at which band — a law over cells, not over challenges.

    The half a second *game* keeps (D45c). Bands are read from each tile's geometric tier
    (`map_ring_to_difficulty`), and a band that cannot be filled hands its leftover positions to
    the band below it — **one step, per border** (D18), so the farthest corner of a board never
    comes out Green. Positions come from `placement_order`: corners first, then the biggest gaps. A
    tile nothing could fill keeps its own band and carries nothing, which the reader sees as
    `Unassigned` (D16) — a position the Storyteller or a later charting can still write into.

    `supply_by_tier` is the coupling, and it is a parameter rather than a pool because the law
    genuinely depends on it: a band with no supply places nothing, and *every one* of its own cells
    then steps down, which is a different board from one where that band was merely unlucky. Being
    handed a count keeps this half free of any catalogue — it never loads a challenge row.

    Mutates `target_difficulty` on the tiles in memory, writes nothing, and returns
    `{slots, degraded, unassigned}`, where `slots` is the `((q, r), band)` positions **in the order
    they were filled**.

    Order is a contract rather than an implementation detail: `hex_catalogue.fill_slots` consumes
    the list in sequence, takes the Storyteller's picks first-come-first-served and draws once per
    remaining slot. Worth being exact about what that buys, because it is easy to overclaim here —
    the **geometry** is pinned by `generation_seed` (see `layer_tiers`), but allocation draws from
    the global `random`, so two boards on one seed share their bands and not their items. This order
    is what keeps the two halves agreeing with each other; it is not, today, a reproducibility
    guarantee across processes.
    """
    tiles_by = {(t.q, t.r): t for t in tiles}
    geo: dict[tuple[int, int], int] = {}
    for coord, tile in tiles_by.items():
        try:
            band = int(tile.target_difficulty)
        except (TypeError, ValueError):
            band = 1
        geo[coord] = min(4, max(1, band))

    assigned: dict[tuple[int, int], int] = {}
    slots: list[tuple[tuple[int, int], int]] = []
    pending_above: list[tuple[int, int]] = []
    degraded = 0
    for tier in (4, 3, 2, 1):
        own = [coord for coord in tiles_by if coord not in assigned and geo[coord] == tier]
        # `pending_above` holds band `tier + 1`'s leftover positions: the one step down D18 allows.
        down = [coord for coord in pending_above if coord not in assigned]
        candidates = int(supply_by_tier.get(tier, 0))
        if (own or down) and candidates:
            # The band's **own** positions are filled first: a tier's items belong to the band it
            # names, and only what it cannot place goes to the positions that stepped down. A
            # single ordering over the whole demand looks right and is not — `placement_order`
            # corner-picks the outermost ring *of whatever set it is given*, so at R5 the four
            # Green items landed on ring 2 (cells that had stepped down from Orange) and the
            # Green band's own seven cells were left blank, which is exactly what the browser
            # check caught and no unit test had a case for.
            steps = placement_order(own, limit=candidates)
            if len(steps) < candidates:
                steps += placement_order(down, limit=candidates - len(steps))
            for coord in steps:
                tiles_by[coord].target_difficulty = tier
                assigned[coord] = tier
                slots.append((coord, tier))
                if geo[coord] != tier:
                    degraded += 1
        # Only a tile of band `tier` may step down again; a tile that has already stepped once is
        # finished here and keeps its own band (D18), which is what makes the step one step.
        pending_above = [coord for coord in own if coord not in assigned]

    unassigned = 0
    for coord, tile in tiles_by.items():
        if coord in assigned:
            continue
        tile.target_difficulty = geo[coord]
        unassigned += 1
    return {"slots": slots, "degraded": degraded, "unassigned": unassigned}


def allocate_challenges(
    tiles: list[HexTile],
    pool: list[HexChallengeItem],
    *,
    focus_category_ids=frozenset(),
    completed_item_ids=frozenset(),
    selection_by_tier: dict[int, list[HexChallengeItem]] | None = None,
) -> dict[str, int]:
    """Give every tile an item of its own tier, one tier down, or nothing at all.

    The coordinator, since D45c: `allocate_positions` decides **which cells** and
    `hex_catalogue.fill_slots` decides **which challenge**. This function only derives the supply
    the first one needs from the pool the second one draws out of, and then applies the result.

    The two halves are not independent, which is why a count crosses the boundary rather than
    nothing: a band with no supply places nothing and hands all of its own cells down (D18). So the
    supply is computed once, here, from the one reading of the pool both halves then share.

    Only a board being *built* comes through here. A resize does not: adding a ring leaves every
    existing tile's item and band exactly as they were and leaves the new positions unassigned,
    because a board people are already playing against is a record (see `resize_grid`).

    Mutates `target_difficulty` and `challenge_item` on the tiles in memory and writes nothing.
    Returns `{placed, degraded, unassigned, selection_used, selection_unplaced}`.
    """
    pool_by_tier = hex_catalogue.group_by_tier(pool)
    plan = allocate_positions(
        tiles, supply_by_tier=hex_catalogue.supply_by_tier(pool_by_tier, selection_by_tier)
    )
    filled = hex_catalogue.fill_slots(
        plan["slots"],
        pool_by_tier=pool_by_tier,
        selection_by_tier=selection_by_tier,
        focus_category_ids=set(focus_category_ids),
        completed_item_ids=set(completed_item_ids),
    )
    # A slot with nothing in it is an unassigned cell (D16), so the reset belongs here rather than
    # in the position law: the engine owns the band, this owns the item.
    tiles_by = {(t.q, t.r): t for t in tiles}
    for coord, item in filled["items"].items():
        tiles_by[coord].challenge_item = item
    for coord, tile in tiles_by.items():
        if coord not in filled["items"]:
            tile.challenge_item = None
    return {
        "placed": len(filled["items"]),
        "degraded": plan["degraded"],
        "unassigned": plan["unassigned"],
        "selection_used": filled["selection_used"],
        "selection_unplaced": filled["selection_unplaced"],
    }
def _initial_tile_state(mode: str, ring: int) -> str:
    """A brand-new tile's state: Fog of War opens only the entry ring(s), everywhere else open."""
    if mode == "goals_map" and ring > 0:
        return "locked"
    return "open"


@transaction.atomic
def create_hex_session(
    *,
    title: str = "Mesh Protocol: Hex-Knockout",
    mode: str = "bingo_knockout",
    ring_profile: str = "outward",
    grid_radius: int = 3,
    starting_integrity: int = 3,
    window_hours: int = 0,
    generation_algorithm: str = "coarse",
    generation_seed: str = "",
    created_by=None,
    discord_guild_id: str = "",
    discord_channel_id: str = "",
    focus_categories: list[HexCategory] | None = None,
    completed_item_ids: set[int] | None = None,
    placed_items: list[HexChallengeItem] | None = None,
) -> HexSession:
    """Instantiate a new HexSession and populate tiles by the difficulty layer's bands.

    Bands come from `layer_tiers` — the ring law, or a layer with elites in it (D21) — and the
    items that fill them come from `allocate_challenges`:
    a scarce tier takes the corners first and spreads inward, a band that runs out hands its
    positions one tier down, and anything still unfilled stays as an `Unassigned` position the
    reader can see and a charting pass can write into (D15–D18).

    `placed_items` is a Storyteller's explicit selection from the Mesh App builder: each item is
    offered to a tile of its own tier, corners first, before the weighted pool is consulted. A
    selection the board cannot take is never dropped silently — `session.placed_selection_count`
    reports what landed and `session.unplaced_selection_count` what did not.

    `session.unassigned_tile_count` (also ad-hoc) is how many positions came out with no content
    at all: a board whose supply is thin says so rather than looking finished.

    A radius outside `MIN_GRID_RADIUS`-`MAX_GRID_RADIUS` is built anyway and **warns** (D37's soft
    rail): the guard that refuses lives at the human doors, because a probe board or a test that
    wants one cell is a legitimate caller and a hard refusal here would take the smallest board out
    of the product's vocabulary.
    """
    if not (MIN_GRID_RADIUS <= grid_radius <= MAX_GRID_RADIUS):
        # The soft rail (D37): say it, do not stop it. Anything above the maximum is a board the
        # canvas will not draw at a readable cell, and anything below the minimum is a board the
        # builder no longer offers — both are worth a line in the log rather than a refusal, since
        # tests, the Discord bot and ad-hoc probes all come through this door.
        warnings.warn(
            f"create_hex_session built a radius-{grid_radius} board, outside the supported "
            f"range {MIN_GRID_RADIUS}-{MAX_GRID_RADIUS} (soft rail, D37).",
            RuntimeWarning,
            stacklevel=2,
        )
    session = HexSession.objects.create(
        title=title,
        mode=mode,
        ring_profile=ring_profile,
        grid_radius=grid_radius,
        starting_integrity=starting_integrity,
        window_hours=window_hours,
        generation_algorithm=generation_algorithm,
        generation_seed=(generation_seed or "").strip()[:40],
        created_by=created_by,
        discord_guild_id=discord_guild_id,
        discord_channel_id=discord_channel_id,
    )
    if not session.generation_seed:
        # The board's own code is a seed like any other: a board built without one is still
        # reproducible from what is already on its header (D34's shareable seed).
        session.generation_seed = session.code
        session.save(update_fields=["generation_seed"])

    pool = list(HexChallengeItem.objects.filter(is_active=True).select_related("category"))
    focus_ids = {c.id for c in (focus_categories or [])}
    completed_ids = completed_item_ids or set()

    # The builder's selection, bucketed by the tier each item belongs on.
    selection_by_tier: dict[int, list[HexChallengeItem]] = {}
    for item in (placed_items or []):
        selection_by_tier.setdefault(item.difficulty, []).append(item)

    # One read of the layer for the whole board, before a single tile is built: the elites a
    # hotspot layer plants are a property of the board, not of a tile (D21), and since D27 the
    # integrity is read here too — `starting_integrity` is the difficulty grid's intensity, and it
    # is read **once**, at creation, so a board people are playing against never re-shapes itself.
    coords = generate_axial_coords(grid_radius)
    tiers = layer_tiers(
        coords,
        radius=grid_radius,
        profile=ring_profile,
        seed=session.generation_seed,
        integrity=starting_integrity,
        algorithm=generation_algorithm,
    )

    tiles_to_create = []
    for q, r in coords:
        ring = hex_ring(q, r)
        tiles_to_create.append(
            HexTile(
                session=session,
                q=q,
                r=r,
                ring=ring,
                target_difficulty=tiers[(q, r)],
                state=_initial_tile_state(mode, ring),
            )
        )
    report = allocate_challenges(
        tiles_to_create,
        pool,
        focus_category_ids=focus_ids,
        completed_item_ids=completed_ids,
        selection_by_tier=selection_by_tier,
    )

    HexTile.objects.bulk_create(tiles_to_create)
    # Ad-hoc (not persisted) so callers can report a selection that did not fit the board.
    session.placed_selection_count = report["selection_used"]
    session.unplaced_selection_count = report["selection_unplaced"]
    session.unassigned_tile_count = report["unassigned"]
    return session


@transaction.atomic
def resize_grid(session: HexSession, new_radius: int) -> dict:
    """Grow or shrink a board by whole rings — **additively**, never by moving what is there.

    A resize adds a ring of empty positions or takes one away. Every tile that stays keeps its own
    `target_difficulty`, its challenge, its owner and its text exactly as they were, and that is the
    point: a board people are playing against is a **record**, so a bingo someone has already earned
    must not move because somebody else added a ring. Until 2026-12-09 this re-read the whole layer
    and re-dealt the challenges, because the ring law normalises the ring by the radius (ring 2 of a
    radius-2 board is tier 4, and tier 3 at radius 3 — the example the old docstring gave, *ring 1 is
    tier 2 at radius 2 and tier 1 at radius 3*, was wrong: ring 1 is tier 2 at both). The effect was reported as *"adding an
    additional row changed the placement of all the existing locations"*: measured on a radius-2
    board, growing it moved **6 of 19** challenges and re-banded **8 of 19** cells, and shrinking it
    back brought the bands home (19/19) but never the challenges (12/19) — the board you were given
    back was not the board you had.

    The added ring comes out **unassigned and unbanded**: every added cell stores `UNCHARTED_BAND`
    (0) — "undefined" — because a cell's difficulty now follows the challenges placed around it
    rather than the ring index (`display_bands`' gradient, D25). This replaces D24a, which stamped
    the layer's band for the new ring and so made every added ring come out **entirely White**: the
    ring law's outermost ring is band 4 at every radius, and one-hop inheritance gave the new ring 4
    as well on a board whose old edge was full of White challenges. The layer read went with it,
    which is why `layer_tiers` is now consulted only when a board is *created*.

    A pocket a hotspot layer would plant is therefore not planted by a growth at all: an elite is
    never re-drawn under a tile somebody has already walked across (D24b).

    A ring carrying anybody's mark is refused rather than dropped: a player's claim lives on
    its tile, and silently taking a player's mark away to satisfy a grid edit is a write nobody
    asked for. Raises `ValueError` with a reader-facing message for a radius the grid does not
    allow or a ring that is not empty to remove — the caller has already refused an archived
    board (see `move_refusal`).

    Returns a report: {added, removed, retiered, reallocated, unassigned, grid_radius}. `retiered`
    and `reallocated` are now always 0; the keys stay so a caller never has to ask which branch it
    is in, and so the report can say so again the day a resize does move something. `unassigned`
    counts the board's empty positions after the change. Asking for the radius the board already
    has is not an error and reports **no changes**.
    """
    if not (MIN_GRID_RADIUS <= new_radius <= MAX_GRID_RADIUS):
        raise ValueError(
            f"Choose a radius between {MIN_GRID_RADIUS} and {MAX_GRID_RADIUS}."
        )
    old_radius = session.grid_radius
    if new_radius == old_radius:
        return {
            "added": 0,
            "removed": 0,
            "retiered": 0,
            "reallocated": 0,
            "unassigned": 0,
            "grid_radius": old_radius,
        }

    wanted = set(generate_axial_coords(new_radius))
    existing = {(t.q, t.r): t for t in session.tiles.all()}
    dropped = [t for (q, r), t in existing.items() if (q, r) not in wanted]
    if dropped:
        if any(t.owner_id or t.state in {"contested", "claimed", "burned"} for t in dropped):
            raise ValueError("The outer ring has moves on it — clear those nodes before removing it.")
        # Standing marks only (D65): a field whose mark was taken back is not being worked. The
        # retracted row survives as history only as long as its tile does — dropping a ring takes its
        # claim rows with it (CASCADE), which is the one place this design loses a record.
        if HexTileClaim.objects.filter(tile__in=dropped).standing().exists():
            raise ValueError("The outer ring has marks on it — clear those fields before removing it.")

    # The layer is **not** read here at all (D25): a surviving tile is what the board wrote down,
    # and an added tile has no band of its own until something is placed on it.
    kept = {(q, r): t for (q, r), t in existing.items() if (q, r) in wanted}

    for q, r in sorted(wanted - set(existing)):
        ring = hex_ring(q, r)
        # Unassigned *and unbanded* (D25): empty ground for a charting pass to write into, whose
        # difficulty reads from the challenges around it rather than from the ring index. Stamping
        # the layer's band here is what made every added ring come out White.
        kept[(q, r)] = HexTile(
            session=session,
            q=q,
            r=r,
            ring=ring,
            target_difficulty=UNCHARTED_BAND,
            state=_initial_tile_state(session.mode, ring),
        )

    to_create = [tile for tile in kept.values() if tile.pk is None]
    if dropped:
        HexTile.objects.filter(id__in=[t.id for t in dropped]).delete()
    if to_create:
        HexTile.objects.bulk_create(to_create)
    session.grid_radius = new_radius
    session.save(update_fields=["grid_radius", "updated_at"])
    return {
        "added": len(to_create),
        "removed": len(dropped),
        "retiered": 0,
        "reallocated": 0,
        "unassigned": sum(
            1
            for tile in kept.values()
            if tile.challenge_item_id is None and not (tile.custom_title or "").strip()
        ),
        "grid_radius": new_radius,
    }


def get_neighbors(session: HexSession, q: int, r: int) -> list[HexTile]:
    neighbor_coords = {(q + dq, r + dr) for dq, dr in AXIAL_DIRECTIONS}
    return [t for t in session.tiles.all() if (t.q, t.r) in neighbor_coords]


def frontier_tiles(session: HexSession) -> list[HexTile]:
    """The frontier: the unclaimed ground at the fog line (D44, D58).

    **The law.** A tile is *on the line* when it shares an edge with a tile on the other side
    of the fog: for each neighbour, `(this is fogged) != (that is fogged)`. **Both endpoints
    of every crossing edge are on the line**, which is what makes the two sides of it *one*
    line rather than two. A tile is *in the frontier* when it is on the line **and nobody has
    claimed it**.

    *Corrected in D69, in place and visibly.* This paragraph used to say "one of its
    neighbours is fogged and another is not", which describes a **mixed neighbourhood** and
    is not the rule the code below implements. The two differ on exactly the cell that
    matters: on a fresh `goals_map` board the centre is the only clear tile and *all six* of
    its neighbours are fogged, so a mixed-neighbourhood test would put the held ground **off
    its own front line** — the one tile every other tile on the line is measured
    from. The prose said the centre was not on the line, the code said it was, and nothing
    noticed until D69 drew the line and the ring landed on a cell the paraphrase excluded
    (`docs/mesh-app.md` §51). The code was right: the frontier is *the ground nobody has
    reached*, and both sides of the line are that ground.

    **Both sides of the line count, and they are not interchangeable.** The disclosed side is where
    play happens — `submit_chart` refuses a locked tile, so a chart can only ever land on ground a
    player can already see — and the fogged side is where play is going. A frontier player stands on
    the disclosed side with the unknown on the other half, which is the shape the hexcrawl target
    needs: *"the edge of what is held"*.

    **Charted tiles are in the frontier, and that is not a metaphor.** The builder gives every tile
    its challenge *before* the fog is respected: `allocate_challenges` runs on the very objects
    `_initial_tile_state` has already set to "locked", and it never looks at `state`. So a fogged
    tile carries content, and the frontier is not "the uncharted ground" — it is the ground nobody
    has *reached*.

    **The claim clause is load-bearing on the disclosed side.** A claimed tile next to the fog is on
    the line and is not frontier: somebody already holds it. (A fogged tile can never be claimed —
    `claim_or_knockout_tile` refuses a locked tile — so the clause can only ever remove tiles from
    the disclosed side.)

    **No fog means no frontier.** `bingo_standard` and the contested modes have no fogged tiles, so
    there is no line and the frontier is empty. That is deliberate (D58): the frontier is a fog
    property, and D44's *"if enabled"* is the switch.

    **No field, no migration.** The frontier is a derivation over `HexTile.state` and the claim rows,
    so it cannot drift from the board it describes and it is correct the moment `resize_grid` adds a
    ring (D57). There is no viewer parameter, because there is no per-reader fog to compute (Q41).
    """
    tiles = list(session.tiles.all())
    if not tiles:
        return []
    by_coord = {(t.q, t.r): t for t in tiles}
    coords = set(by_coord)
    fog = {c for c, t in by_coord.items() if t.state == "locked"}
    if not fog or len(fog) == len(coords):
        # No fog, or no clear ground to put a line against: there is no frontier either way.
        return []
    on_line: set[tuple[int, int]] = set()
    for (q, r) in coords:
        for dq, dr in AXIAL_DIRECTIONS:
            n = (q + dq, r + dr)
            if n not in coords:
                continue
            if ((q, r) in fog) != (n in fog):
                on_line.add((q, r))
                break
    claimed = _claimed_tile_ids(session, tiles)
    return [t for (q, r), t in by_coord.items() if (q, r) in on_line and t.id not in claimed]


def _claimed_tile_ids(session: HexSession, tiles: list[HexTile]) -> set[int]:
    """Every tile somebody holds, on either kind of board.

    A shared board's holder is a `HexTileClaim` row — the tile itself carries no owner, because the
    board is a map everyone reads — and a contested board's holder is the tile's `owner`. Both are
    asked of the board and neither is per-viewer: the frontier is collective (D44, Q42).
    """
    if is_shared_board(session):
        # Standing claims only (D65): a mark that was taken back does not hold the ground it was made
        # on, or the frontier would keep counting places nobody is standing.
        return set(
            HexTileClaim.objects.filter(tile__session=session)
            .standing()
            .values_list("tile_id", flat=True)
        )
    return {t.id for t in tiles if t.owner_id is not None}


def _has_axial_line(coords: set[tuple[int, int]], radius: int) -> bool:
    """True if `coords` contain a full straight axial line across a radius-`radius` grid.

    One rule, two readings: `check_axial_win` feeds it a knockout player's owned tiles, and
    `check_bingos` feeds it a shared player's claims.
    """
    owned_coords = coords
    R = radius
    if not owned_coords:
        return False

    # Check constant-q lines, constant-r lines, and constant-s lines (minimum length R + 1)
    for const_val in range(-R, R + 1):
        line_q = {
            (const_val, r)
            for r in range(max(-R, -const_val - R), min(R, -const_val + R) + 1)
        }
        if len(line_q) >= R + 1 and line_q.issubset(owned_coords):
            return True

        line_r = {
            (q, const_val)
            for q in range(max(-R, -const_val - R), min(R, -const_val + R) + 1)
        }
        if len(line_r) >= R + 1 and line_r.issubset(owned_coords):
            return True

        line_s = {
            (q, -q - const_val)
            for q in range(-R, R + 1)
            if -R <= (-q - const_val) <= R
        }
        if len(line_s) >= R + 1 and line_s.issubset(owned_coords):
            return True

    return False


def check_axial_win(session: HexSession, participant: HexParticipant) -> bool:
    """Knockout: does this participant *own* a complete straight axial line?"""
    owned_coords = {
        (t.q, t.r)
        for t in session.tiles.filter(owner=participant, state="claimed")
    }
    return _has_axial_line(owned_coords, session.grid_radius)


@transaction.atomic
def record_category_progression(
    participant: HexParticipant, item: HexChallengeItem, *, first_only: bool = False
) -> dict | None:
    """Award category XP, track escalating tier completion, and return achievement summary."""
    progress, _ = PlayerCategoryProgress.objects.get_or_create(
        user=participant.user,
        discord_user_id=participant.discord_user_id or "",
        category=item.category,
    )

    # On a shared board a field is cleared once per person: retracting a mark and re-marking it
    # must not farm REZ, so only the first completion pays. Knockout keeps paying per claim.
    if first_only and progress.completed_items.filter(id=item.id).exists():
        return None

    # REZ is single-digit: the claim is worth the item's tier (1..4), and clearing the next
    # consecutive tier in the category adds +1 (so one award may read 5). Repeat claims still
    # award the base — the item is worth what it is worth.
    base_rez = max(1, int(item.rez_value or 1))

    escalation_bonus = 0
    if item.difficulty == progress.highest_tier_cleared + 1:
        escalation_bonus = 1
        progress.highest_tier_cleared = item.difficulty
        progress.unlocked_rank_title = RANK_TITLES.get(item.difficulty, "Prime Vector")
    elif item.difficulty > progress.highest_tier_cleared:
        progress.highest_tier_cleared = item.difficulty
        progress.unlocked_rank_title = RANK_TITLES.get(item.difficulty, "Prime Vector")

    rez_gained = base_rez + escalation_bonus
    progress.rez_points += rez_gained
    progress.save()
    progress.completed_items.add(item)

    return {
        "category": item.category.name,
        "rez_gained": rez_gained,
        "base_rez": base_rez,
        "escalation_bonus": escalation_bonus,
        "highest_tier": progress.highest_tier_cleared,
        "tier_name": tier_name(progress.highest_tier_cleared),
        "rank_title": progress.unlocked_rank_title
        or RANK_TITLES.get(progress.highest_tier_cleared, "Uninitiated"),
    }


@transaction.atomic
def claim_or_knockout_tile(
    session: HexSession, participant: HexParticipant, q: int, r: int
) -> dict:
    """Act on tile (q, r). The board's kind decides what acting means:

    - **Shared board** (standard / goals-map): mark the field complete for yourself.
    - **Contested board** (knockout): claim an open/contested tile, or burn a rival's.
    """
    refusal = move_refusal(session)
    if refusal:
        return {"ok": False, "error": refusal}
    if participant.is_eliminated:
        return {"ok": False, "error": "Your Mesh Integrity is depleted (eliminated)."}

    # Bounds check lives here, not in each caller, so a web POST and a slash command get the
    # same answer (previously only the Discord path checked, and an off-board web claim 500'd).
    R = session.grid_radius
    if not (-R <= q <= R and -R <= r <= R):
        return {
            "ok": False,
            "error": f"Coordinates ({q},{r}) are outside a radius-{R} grid.",
        }

    tile = HexTile.objects.select_for_update().get(session=session, q=q, r=r)

    if tile.state == "burned":
        return {"ok": False, "error": "Node is burned and permanently offline."}
    if tile.state == "locked":
        return {"ok": False, "error": "Node is locked behind Fog of War."}

    if is_shared_board(session):
        return _mark_shared_tile(session, participant, tile)
    return _contested_move(session, participant, tile)


@transaction.atomic
def _mark_shared_tile(session: HexSession, participant: HexParticipant, tile: HexTile) -> dict:
    """A shared board: the caller marks this field complete *for themselves*.

    No owner is set and the tile's state is left alone -- the board is a map everyone reads,
    and a claim row is one person's progress across it.
    """
    # **One mark per person per node — unless the node repeats (D62).** The same question the
    # submission rule asks, and it is asked here for the same reason: the flag is a column on the
    # tile, so no constraint on this table can see it (`HexTileClaim.Meta` records where the
    # constraint was). The refusal keeps its exact words — a player marking twice on a one-shot node
    # should not be able to tell that the enforcement moved.
    own = HexTileClaim.objects.filter(tile=tile, participant=participant)
    if not tile.is_repeatable and own.standing().exists():
        return {"ok": False, "error": "You have already marked this field complete."}

    # **A mark taken back and put again (D65).** On a *one-shot* node it is **revived** — the same
    # attempt continued, so the row keeps its original `claimed_at` and the node does not come to read
    # as two attempts. On a **repeatable** node a second row is written instead, because there each
    # attempt is its own record; that is the history the ruling was for: *"as I understand, this allows
    # us to modify the flag later for rez/ludonarrative tools? Things like 'user lost a tile due to
    # virus and had to recapture it.'"*
    earlier = None if tile.is_repeatable else own.order_by("-claimed_at", "-id").first()
    if earlier is not None:
        earlier.retracted_at = None
        earlier.save(update_fields=["retracted_at"])
    else:
        HexTileClaim.objects.create(tile=tile, participant=participant)
    where = selector_names(session).get((tile.q, tile.r)) or "a node"
    events = [f"{participant.display_name} marked {where}: {tile.label}"]

    # Goals-Map: charting a field opens the fog around it (shared -- unlocking is idempotent).
    if session.mode == "goals_map":
        unlocked = 0
        for nb in get_neighbors(session, tile.q, tile.r):
            if nb.state == "locked":
                nb.state = "open"
                nb.save()
                unlocked += 1
        if unlocked:
            events.append(f"Unlocked {unlocked} adjacent mission node(s).")

    progression_result = None
    if tile.challenge_item:
        progression_result = record_category_progression(
            participant, tile.challenge_item, first_only=True
        )

    new_bingos = check_bingos(session, participant)
    for bingo in new_bingos:
        events.append(f"BINGO -- {participant.display_name}: {bingo['label']}!")

    return {
        "ok": True,
        "events": events,
        "progression": progression_result,
        "bingos": new_bingos,
        "session_status": session.status,
    }


@transaction.atomic
def unclaim_tile(session: HexSession, participant: HexParticipant, q: int, r: int) -> dict:
    """Take back the caller's **own** mark on a shared board. Nobody else's is touched.

    The REZ already awarded stays awarded: clearing a mark is a board fact, not a rewrite of
    what the participant has done (the rail's rule, applied here).
    """
    refusal = move_refusal(session)
    if refusal:
        return {"ok": False, "error": refusal}
    if not is_shared_board(session):
        return {"ok": False, "error": "Only a shared board lets you take a mark back."}
    tile = HexTile.objects.filter(session=session, q=q, r=r).first()
    if tile is None:
        return {"ok": False, "error": "No such tile on this board."}
    # **The latest standing mark, and nothing is deleted (D65).** The user's ruling: *"narrow to latest
    # claim - and to expand. I think we might need to make sure this command does not 'delete' only
    # 'update'. I think this kind of interaction (approval -> deny) should reverse it. But keep the
    # record in the history (important to rep tracking later)"*. So this dates the newest standing row
    # and leaves every earlier attempt exactly where it is — claiming again writes another row on a
    # repeatable node, which is the history the ruling was about. Newest first, with `-id` breaking the
    # tie, which is the same sort the rail's own page uses.
    claim = (
        HexTileClaim.objects.filter(tile=tile, participant=participant)
        .standing()
        .order_by("-claimed_at", "-id")
        .first()
    )
    if claim is None:
        return {"ok": False, "error": "You have not marked this field."}
    claim.retracted_at = timezone.now()
    claim.save(update_fields=["retracted_at"])
    where = selector_names(session).get((q, r)) or "a node"
    return {
        "ok": True,
        "events": [f"{participant.display_name} cleared their mark on {where}."],
        "session_status": session.status,
    }


def check_bingos(session: HexSession, participant: HexParticipant) -> list[dict]:
    """Patterns this participant has just finished: a line, a full tier, the full board.

    Writes a `HexBingo` row per newly-finished pattern (idempotent per kind + detail) and
    returns the ones created *now*, so a caller can announce them.
    """
    # Standing claims only (D65). **This is the reader the change was most likely to be shipped
    # without**: a retracted mark would otherwise still complete an axial line, scoring a bingo off a
    # mark the player had taken back.
    claimed = {
        (c.tile.q, c.tile.r)
        for c in HexTileClaim.objects.filter(participant=participant, tile__session=session)
        .standing()
        .select_related("tile")
    }
    if not claimed:
        return []

    tiles = list(session.tiles.all())
    earned: list[tuple[str, str]] = []
    if _has_axial_line(claimed, session.grid_radius):
        earned.append((HexBingo.KIND_LINE, ""))
    for tier in CONTENT_BANDS:
        tier_coords = {(t.q, t.r) for t in tiles if t.target_difficulty == tier}
        if tier_coords and tier_coords <= claimed:
            earned.append((HexBingo.KIND_TIER, str(tier)))
    all_coords = {(t.q, t.r) for t in tiles}
    if all_coords and all_coords <= claimed:
        earned.append((HexBingo.KIND_BOARD, ""))

    created = []
    for kind, detail in earned:
        _, made = HexBingo.objects.get_or_create(
            participant=participant, kind=kind, detail=detail
        )
        if made:
            created.append({"kind": kind, "detail": detail, "label": _bingo_label(kind, detail)})
    return created


def _bingo_label(kind: str, detail: str) -> str:
    if kind == HexBingo.KIND_TIER:
        return f"the full {tier_name(int(detail))} tier"
    if kind == HexBingo.KIND_BOARD:
        return "the full board"
    return "an axial line"


@transaction.atomic
def _contested_move(session: HexSession, participant: HexParticipant, tile: HexTile) -> dict:
    """A contested (knockout) board: claim an open/contested tile, or burn a rival's."""
    q, r = tile.q, tile.r
    events = []
    progression_result = None

    # Case 1: Claiming an open or contested tile
    if tile.state in ("open", "contested"):
        tile.state = "claimed"
        tile.owner = participant
        tile.claimed_at = timezone.now()
        tile.save()
        where = selector_names(session).get((q, r)) or "a node"
        events.append(f"{participant.display_name} claimed {where}: {tile.label}")

        for nb in get_neighbors(session, q, r):
            if nb.state == "open":
                nb.state = "contested"
                nb.save()

        if tile.challenge_item:
            progression_result = record_category_progression(participant, tile.challenge_item)

    # Case 2: Knockout strike on an opponent's claimed tile
    elif tile.state == "claimed":
        if tile.owner_id == participant.id:
            return {"ok": False, "error": "You already control this node."}

        defender = tile.owner
        tile.state = "burned"
        tile.owner = None
        tile.save()
        where = selector_names(session).get((q, r)) or "a node"
        events.append(
            f"KNOCKOUT! {participant.display_name} burned {defender.display_name}'s {where}!"
        )

        if defender:
            defender.mesh_integrity = max(0, defender.mesh_integrity - 1)
            if defender.mesh_integrity == 0:
                defender.is_eliminated = True
                events.append(f"SYSTEM PURGE: {defender.display_name} has been knocked out!")
            defender.save()

        if tile.challenge_item:
            progression_result = record_category_progression(participant, tile.challenge_item)

    # Evaluate win conditions
    active_players = list(session.participants.filter(is_eliminated=False))
    if check_axial_win(session, participant):
        participant.is_winner = True
        participant.save()
        session.status = "complete"
        session.save()
        events.append(f"VICTORY! {participant.display_name} completed an axial line!")
    elif session.participants.count() > 1 and len(active_players) == 1:
        survivor = active_players[0]
        survivor.is_winner = True
        survivor.save()
        session.status = "complete"
        session.save()
        events.append(f"LAST EGO STANDING! {survivor.display_name} wins by knockout!")

    return {
        "ok": True,
        "events": events,
        "progression": progression_result,
        "session_status": session.status,
    }
