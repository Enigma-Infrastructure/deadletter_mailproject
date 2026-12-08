"""Pure rules for Hex-Bingo / Simulspace Mesh App.

Independent of HTTP and Discord: web views and discord.py commands call the
exact same functions.
"""
from __future__ import annotations

import random

from django.db import transaction
from django.utils import timezone

from spacemarches.models import (
    HexCategory,
    HexChallengeItem,
    HexParticipant,
    HexSession,
    HexTile,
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

        selected = selection_by_tier.get(target_tier, [])
        chosen_item = selected.pop(0) if selected else None
        if chosen_item is not None:
            placed_selection += 1
        else:
            available = [it for it in pool if it.id not in used_ids]
            if available:
                weights = [
                    _score_candidate(it, target_tier, focus_ids, completed_ids)
                    for it in available
                ]
                chosen_item = random.choices(available, weights=weights, k=1)[0]
        if chosen_item is not None:
            used_ids.add(chosen_item.id)

        initial_state = "open"
        if mode == "goals_map" and ring > 0:
            initial_state = "locked"  # Fog of War: only entry node(s) start open

        tiles_to_create.append(
            HexTile(
                session=session,
                q=q,
                r=r,
                ring=ring,
                target_difficulty=target_tier,
                challenge_item=chosen_item,
                state=initial_state,
            )
        )

    HexTile.objects.bulk_create(tiles_to_create)
    # Ad-hoc (not persisted) so callers can report a selection that did not fit the board.
    session.placed_selection_count = placed_selection
    session.unplaced_selection_count = max(0, selection_total - placed_selection)
    return session


def get_neighbors(session: HexSession, q: int, r: int) -> list[HexTile]:
    neighbor_coords = {(q + dq, r + dr) for dq, dr in AXIAL_DIRECTIONS}
    return [t for t in session.tiles.all() if (t.q, t.r) in neighbor_coords]


def check_axial_win(session: HexSession, participant: HexParticipant) -> bool:
    """Return True if participant controls a complete straight axial line across the grid."""
    owned_coords = {
        (t.q, t.r)
        for t in session.tiles.filter(owner=participant, state="claimed")
    }
    R = session.grid_radius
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


@transaction.atomic
def record_category_progression(
    participant: HexParticipant, item: HexChallengeItem
) -> dict:
    """Award category XP, track escalating tier completion, and return achievement summary."""
    progress, _ = PlayerCategoryProgress.objects.get_or_create(
        user=participant.user,
        discord_user_id=participant.discord_user_id or "",
        category=item.category,
    )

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
    """
    Execute a move on tile (q, r):
    - Open / Contested: Participant claims tile; in knockout mode, open neighbors become contested.
    - Claimed by Rival (Knockout mode): Burns/knocks out the tile and reduces rival Mesh Integrity.
    - Goals-Map mode: Completing an open tile unlocks adjacent locked Fog-of-War tiles.
    """
    if session.status == "complete":
        return {"ok": False, "error": "Session is already complete."}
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

    events = []
    progression_result = None

    # Case 1: Claiming an open or contested tile
    if tile.state in ("open", "contested"):
        tile.state = "claimed"
        tile.owner = participant
        tile.claimed_at = timezone.now()
        tile.save()
        events.append(f"{participant.display_name} claimed ({q},{r}): {tile.label}")

        neighbors = get_neighbors(session, q, r)
        if session.mode == "bingo_knockout":
            for nb in neighbors:
                if nb.state == "open":
                    nb.state = "contested"
                    nb.save()
        elif session.mode == "goals_map":
            unlocked = 0
            for nb in neighbors:
                if nb.state == "locked":
                    nb.state = "open"
                    nb.save()
                    unlocked += 1
            if unlocked:
                events.append(f"Unlocked {unlocked} adjacent mission node(s).")

        if tile.challenge_item:
            progression_result = record_category_progression(participant, tile.challenge_item)

    # Case 2: Knockout strike on an opponent's claimed tile
    elif tile.state == "claimed":
        if tile.owner_id == participant.id:
            return {"ok": False, "error": "You already control this node."}
        if session.mode != "bingo_knockout":
            return {"ok": False, "error": "Node is already claimed in standard mode."}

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
    elif session.mode == "bingo_knockout" and session.participants.count() > 1 and len(active_players) == 1:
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
