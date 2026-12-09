"""Pure rules for Hex-Bingo / Simulspace Mesh App.

Independent of HTTP and Discord: web views and discord.py commands call the
exact same functions.
"""
from __future__ import annotations

import random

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
# Geometry and the tier palette live in one module (`hex_layout`); `hex_ring` and
# `generate_axial_coords` are re-exported here so callers that imported them from the
# engine keep working. Do not redefine them — that is how two copies drift.
from spacemarches.services.hex_layout import (
    generate_axial_coords,
    hex_ring,
    tier_color,
    tier_name,
)

AXIAL_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]

RANK_TITLES = {
    0: "Uninitiated",
    1: "Mesh Novice",
    2: "Field Operative",
    3: "Firewall Specialist",
    4: "Prime Vector",
}

# Difficulty tiers are 1..4 in the model; rings map onto them via
# map_ring_to_difficulty(). Their names/colours are Green -> Orange -> Red -> White,
# read from `hex_layout` (see `docs/mesh-app.md` D1).
TIERS = (1, 2, 3, 4)

# A board is either a **contested** board (knockout: one owner per tile, strike a rival) or a
# **shared** board (every non-knockout mode: a tile is a field everyone marks for themselves).
# `simulspace_net` is a knockout placeholder, so it stays contested.
SHARED_MODES = {"bingo_standard", "goals_map"}


def is_shared_board(session: HexSession) -> bool:
    return session.mode in SHARED_MODES


# The builder's own cap (`MAX_RADIUS` in the views). Held here as well because a grid edit
# goes through the engine, and a cap only one module knows about is a cap with two answers.
MAX_GRID_RADIUS = 3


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
    """Map ring index (0..radius) to difficulty tier (1..4)."""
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


def _pick_challenge(
    target_tier: int,
    pool: list[HexChallengeItem],
    used_ids: set[int],
    *,
    focus_category_ids: set[int],
    completed_item_ids: set[int],
    selection: list[HexChallengeItem] | None = None,
) -> tuple[HexChallengeItem | None, bool]:
    """One tile's challenge, and whether it came from the Storyteller's own selection.

    Shared by `create_hex_session` and `resize_grid` so a board grown *after* it was built
    chooses items by exactly the rule the fresh board was built with — a second placement rule
    is how two boards in one campaign end up weighted differently.
    """
    if selection:
        return selection.pop(0), True
    available = [it for it in pool if it.id not in used_ids]
    if not available:
        return None, False
    weights = [
        _score_candidate(it, target_tier, focus_category_ids, completed_item_ids)
        for it in available
    ]
    return random.choices(available, weights=weights, k=1)[0], False


def _initial_tile_state(mode: str, ring: int) -> str:
    """A brand-new tile's state: Fog of War opens only the entry ring(s), everywhere else open."""
    if mode == "goals_map" and ring > 0:
        return "locked"
    return "open"


def _score_candidate(
    item: HexChallengeItem,
    target_tier: int,
    focus_category_ids: set[int],
    completed_item_ids: set[int],
) -> float:
    """Soft-weighted selection preferring exact ring difficulty tier and active focus tracks."""
    diff_delta = abs(item.difficulty - target_tier)
    if diff_delta == 0:
        weight = 12.0
    elif diff_delta == 1:
        weight = 3.5
    else:
        weight = 0.5

    if item.category_id in focus_category_ids:
        weight *= 2.2
    if item.id not in completed_item_ids:
        weight *= 1.5  # Prefer uncompleted achievements for meta-progression
    return weight


@transaction.atomic
def create_hex_session(
    *,
    title: str = "Mesh Protocol: Hex-Knockout",
    mode: str = "bingo_knockout",
    ring_profile: str = "outward",
    grid_radius: int = 2,
    starting_integrity: int = 3,
    created_by=None,
    discord_guild_id: str = "",
    discord_channel_id: str = "",
    focus_categories: list[HexCategory] | None = None,
    completed_item_ids: set[int] | None = None,
    placed_items: list[HexChallengeItem] | None = None,
) -> HexSession:
    """Instantiate a new HexSession and populate tiles by ring difficulty.

    `placed_items` is a Storyteller's explicit selection from the Mesh App builder: each
    item lands on a tile whose target tier matches its difficulty, in ring order. Tiles the
    selection cannot fill fall back to the weighted pool; selections beyond the tile count
    are not dropped silently — they are reported as `session.unplaced_selection_count`
    (`placed_selection_count` for what landed).
    """
    session = HexSession.objects.create(
        title=title,
        mode=mode,
        ring_profile=ring_profile,
        grid_radius=grid_radius,
        starting_integrity=starting_integrity,
        created_by=created_by,
        discord_guild_id=discord_guild_id,
        discord_channel_id=discord_channel_id,
    )

    pool = list(HexChallengeItem.objects.filter(is_active=True).select_related("category"))
    used_ids: set[int] = set()
    focus_ids = {c.id for c in (focus_categories or [])}
    completed_ids = completed_item_ids or set()

    # The builder's selection, bucketed by the tier each item belongs on.
    selection_by_tier: dict[int, list[HexChallengeItem]] = {}
    for item in (placed_items or []):
        selection_by_tier.setdefault(item.difficulty, []).append(item)
    selection_total = sum(len(v) for v in selection_by_tier.values())
    placed_selection = 0

    coords = generate_axial_coords(grid_radius)
    # Shuffle within rings so placement isn't predictable
    random.shuffle(coords)

    tiles_to_create = []
    for q, r in coords:
        ring = hex_ring(q, r)
        target_tier = map_ring_to_difficulty(ring, grid_radius, ring_profile)

        chosen_item, from_selection = _pick_challenge(
            target_tier,
            pool,
            used_ids,
            focus_category_ids=focus_ids,
            completed_item_ids=completed_ids,
            selection=selection_by_tier.get(target_tier),
        )
        if from_selection:
            placed_selection += 1
        if chosen_item is not None:
            used_ids.add(chosen_item.id)

        tiles_to_create.append(
            HexTile(
                session=session,
                q=q,
                r=r,
                ring=ring,
                target_difficulty=target_tier,
                challenge_item=chosen_item,
                state=_initial_tile_state(mode, ring),
            )
        )

    HexTile.objects.bulk_create(tiles_to_create)
    # Ad-hoc (not persisted) so callers can report a selection that did not fit the board.
    session.placed_selection_count = placed_selection
    session.unplaced_selection_count = max(0, selection_total - placed_selection)
    return session


@transaction.atomic
def resize_grid(session: HexSession, new_radius: int) -> dict:
    """Grow or shrink a board by whole rings, and re-read every ring's tier.

    Tiers are re-read because `map_ring_to_difficulty` normalises the ring by the *current*
    radius: ring 1 of a radius-2 board is tier 2 and of a radius-3 board tier 1. Leaving the
    old rings as they were would leave a board that reads as two different builds. Challenges
    already on a tile, and the Storyteller's own text, survive the change untouched.

    A ring carrying anybody's mark is refused rather than dropped: a player's claim lives on
    its tile, and silently taking a player's mark away to satisfy a grid edit is a write nobody
    asked for. Raises `ValueError` with a reader-facing message for a radius the grid does not
    allow or a ring that is not empty to remove — the caller has already refused an archived
    board (see `move_refusal`).

    Returns a report: {added, removed, retiered, grid_radius}.
    """
    if not (1 <= new_radius <= MAX_GRID_RADIUS):
        raise ValueError(
            f"Choose a radius between 1 and {MAX_GRID_RADIUS}."
        )
    old_radius = session.grid_radius
    if new_radius == old_radius:
        return {"added": 0, "removed": 0, "retiered": 0, "grid_radius": old_radius}

    wanted = set(generate_axial_coords(new_radius))
    existing = {(t.q, t.r): t for t in session.tiles.all()}
    dropped = [t for (q, r), t in existing.items() if (q, r) not in wanted]
    if dropped:
        if any(t.owner_id or t.state in {"contested", "claimed", "burned"} for t in dropped):
            raise ValueError("The outer ring has moves on it — clear those nodes before removing it.")
        if HexTileClaim.objects.filter(tile__in=dropped).exists():
            raise ValueError("The outer ring has marks on it — clear those fields before removing it.")

    profile = session.ring_profile
    retiered = 0
    for (q, r), tile in existing.items():
        if (q, r) not in wanted:
            continue
        tier = map_ring_to_difficulty(tile.ring, new_radius, profile)
        if tile.target_difficulty != tier:
            tile.target_difficulty = tier
            tile.save(update_fields=["target_difficulty"])
            retiered += 1

    # Tiles that survive the change are the ones whose challenges are "taken" — a dropped
    # ring frees its items again before the new ring asks for one.
    kept = {(q, r): t for (q, r), t in existing.items() if (q, r) in wanted}
    pool = list(HexChallengeItem.objects.filter(is_active=True).select_related("category"))
    used_ids = {t.challenge_item_id for t in kept.values() if t.challenge_item_id}
    to_create = []
    for q, r in sorted(wanted - set(existing)):
        ring = hex_ring(q, r)
        target_tier = map_ring_to_difficulty(ring, new_radius, profile)
        chosen_item, _from_selection = _pick_challenge(
            target_tier,
            pool,
            used_ids,
            focus_category_ids=set(),
            completed_item_ids=set(),
        )
        if chosen_item is not None:
            used_ids.add(chosen_item.id)
        to_create.append(
            HexTile(
                session=session,
                q=q,
                r=r,
                ring=ring,
                target_difficulty=target_tier,
                challenge_item=chosen_item,
                state=_initial_tile_state(session.mode, ring),
            )
        )
    if dropped:
        HexTile.objects.filter(id__in=[t.id for t in dropped]).delete()
    if to_create:
        HexTile.objects.bulk_create(to_create)
    session.grid_radius = new_radius
    session.save(update_fields=["grid_radius", "updated_at"])
    return {
        "added": len(to_create),
        "removed": len(dropped),
        "retiered": retiered,
        "grid_radius": new_radius,
    }


def get_neighbors(session: HexSession, q: int, r: int) -> list[HexTile]:
    neighbor_coords = {(q + dq, r + dr) for dq, dr in AXIAL_DIRECTIONS}
    return [t for t in session.tiles.all() if (t.q, t.r) in neighbor_coords]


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
    if HexTileClaim.objects.filter(tile=tile, participant=participant).exists():
        return {"ok": False, "error": "You have already marked this field complete."}

    HexTileClaim.objects.create(tile=tile, participant=participant)
    events = [f"{participant.display_name} marked ({tile.q},{tile.r}): {tile.label}"]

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
    removed, _ = HexTileClaim.objects.filter(tile=tile, participant=participant).delete()
    if not removed:
        return {"ok": False, "error": "You have not marked this field."}
    return {
        "ok": True,
        "events": [f"{participant.display_name} cleared their mark on ({q},{r})."],
        "session_status": session.status,
    }


def check_bingos(session: HexSession, participant: HexParticipant) -> list[dict]:
    """Patterns this participant has just finished: a line, a full tier, the full board.

    Writes a `HexBingo` row per newly-finished pattern (idempotent per kind + detail) and
    returns the ones created *now*, so a caller can announce them.
    """
    claimed = {
        (c.tile.q, c.tile.r)
        for c in HexTileClaim.objects.filter(
            participant=participant, tile__session=session
        ).select_related("tile")
    }
    if not claimed:
        return []

    tiles = list(session.tiles.all())
    earned: list[tuple[str, str]] = []
    if _has_axial_line(claimed, session.grid_radius):
        earned.append((HexBingo.KIND_LINE, ""))
    for tier in TIERS:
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
        events.append(f"{participant.display_name} claimed ({q},{r}): {tile.label}")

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
        events.append(
            f"KNOCKOUT! {participant.display_name} burned {defender.display_name}'s node ({q},{r})!"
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
