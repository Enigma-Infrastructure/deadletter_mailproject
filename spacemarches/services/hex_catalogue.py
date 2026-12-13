"""Which challenge fills a slot: the catalogue half of a board's allocation (D45c).

`allocate_challenges` did two jobs that are not the same job. One is a **law over positions** — which
cells want content, at which band, and which of them step down (D18) when their own band cannot be
filled. The other is a **catalogue decision** — which item goes in a slot, given what the board's
library holds and what the Storyteller picked.

They are not independent, and that is why the split carries a number rather than nothing: the
position law reads how many items each band can *supply*, because a band with no candidates places
nothing and hands every one of its own cells down to the band below. So the engine is told the
supply, and this module is the one that computes it.

What lives here is the half a second **catalogue** would replace: the order a selection is consumed
in, and the weighting that prefers the Storyteller's focus tracks and an achievement nobody has
earned yet. What stays in `hex_engine` is the half a second **game** keeps: the geometry, the
corner-first `placement_order`, and the one-step degradation.

`services/discord_bingo.py` is a different thing with a similar name — that one is the Discord
surface, not the catalogue.
"""
from __future__ import annotations

import random
from typing import Iterable, Mapping, Sequence

from spacemarches.models import HexChallengeItem


def score_candidate(
    item: HexChallengeItem,
    focus_category_ids: set[int],
    completed_item_ids: set[int],
) -> float:
    """Weight one candidate against the others **of its own tier**.

    The tier delta that used to be scored here went with `_pick_challenge`: an item is now only
    ever offered to a tile of its own tier, and a band that cannot be filled hands its leftover
    positions one tier down (D18) instead of quietly taking a near-miss item. What is left is the
    choice *within* a tier — the Storyteller's focus tracks, and an achievement nobody has earned
    yet. `random.choices` then picks, so a board is not the same board every time.
    """
    weight = 1.0
    if item.category_id in focus_category_ids:
        weight *= 2.2
    if item.id not in completed_item_ids:
        weight *= 1.5
    return weight


def group_by_tier(pool: Iterable[HexChallengeItem]) -> dict[int, list[HexChallengeItem]]:
    """The library, bucketed by the band each item carries.

    An item is only ever offered to a cell of its own band, so the bucket *is* the index the rest
    of this module works from.
    """
    by_tier: dict[int, list[HexChallengeItem]] = {}
    for item in pool:
        by_tier.setdefault(item.difficulty, []).append(item)
    return by_tier


def supply_by_tier(
    pool_by_tier: Mapping[int, list[HexChallengeItem]],
    selection_by_tier: Mapping[int, Sequence[HexChallengeItem]] | None = None,
) -> dict[int, int]:
    """How many items each band can offer: the Storyteller's picks **and** the rest of the pool.

    Counted rather than assumed, because a band whose only entries were already picked is not
    supply — the selection is excluded from the pool it is drawn out of, so the two do not
    double-count. This is the number the position law needs (see the module docstring): a band with
    no supply places nothing at all.
    """
    selection = selection_by_tier or {}
    supply: dict[int, int] = {}
    for tier, items in pool_by_tier.items():
        selected_ids = {item.id for item in selection.get(tier, ())}
        supply[tier] = len(selection.get(tier, ())) + sum(
            1 for item in items if item.id not in selected_ids
        )
    for tier, items in selection.items():
        supply.setdefault(tier, len(items))
    return supply


def fill_slots(
    slots: Sequence[tuple[tuple[int, int], int]],
    *,
    pool_by_tier: Mapping[int, list[HexChallengeItem]],
    selection_by_tier: Mapping[int, Sequence[HexChallengeItem]] | None = None,
    focus_category_ids: set[int] = frozenset(),
    completed_item_ids: set[int] = frozenset(),
) -> dict:
    """Decide what goes in each slot the engine handed over, **in the order it handed them over**.

    That order is the whole contract: the picks are consumed first-come-first-served and the
    weighted draw takes one `random.choices` call per unfilled slot, so a seeded board is only
    reproducible if the slots arrive in the sequence the position law fills them in. Nothing here
    reads a tile — a slot is a coordinate and a band, which is what makes this half swappable.

    Returns `{items, selection_used, selection_unplaced}`: the coordinate-to-item map, and the two
    counts the caller reports as "your picks did not all fit".
    """
    selection = {tier: list(items) for tier, items in (selection_by_tier or {}).items()}
    selection_total = sum(len(items) for items in selection.values())
    # Built once per band, before any pick is consumed, and with the picks excluded — the same
    # reading the single-pass version had, kept because the draw order is a reproducibility contract.
    rest_by_tier: dict[int, list[HexChallengeItem]] = {}
    for tier, items in pool_by_tier.items():
        selected_ids = {item.id for item in selection.get(tier, ())}
        rest_by_tier[tier] = [item for item in items if item.id not in selected_ids]

    items: dict[tuple[int, int], HexChallengeItem] = {}
    selection_used = 0
    for coord, tier in slots:
        picked = selection.setdefault(tier, [])
        rest = rest_by_tier.setdefault(tier, [])
        if picked:
            item = picked.pop(0)
            selection_used += 1
        elif rest:
            weights = [
                score_candidate(item, focus_category_ids, completed_item_ids) for item in rest
            ]
            item = random.choices(rest, weights=weights, k=1)[0]
            rest.remove(item)
        else:
            # Unreachable while `supply_by_tier` is what the slots were sized from; a slot with
            # nothing to put in it stays empty rather than raising inside a board build.
            continue
        items[coord] = item

    return {
        "items": items,
        "selection_used": selection_used,
        "selection_unplaced": selection_total - selection_used,
    }
