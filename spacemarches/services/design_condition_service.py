"""What a design states about its own conditions -- the numbers that are not the sheet's.

Ari, 2026-12-22, asked whether the hub should reach into the entry for a trait's number, and
answered: *"Cost vs level/tier are two different conditions."*

Measured across the 2,903 rows in the table: `system["levels"]` is on **338 trait rows** (a list of
tiers -- one on 223 of them, two on 51, three on 62, four on 2), `system["complexity"]` on 1,209 rows
(gear, mostly), `system["cost"]` on 115, `system["points"]` on 69 and `system["flexPoints"]` on 5 --
and **no row carries both a cost-ish key and a level-ish key**. The two conditions are disjoint, so a
number that means "cost" is not a number that means "tier", and a bare number beside a skill's value
would read as one when it is not.

So a trait's numbers are read as a **ladder** and shown as one: `cost 2` for a single tier,
`costs 1, 2, 3` for three. The tier the character actually holds is **not** here -- the sheet's row
carries no points for a trait, and guessing it would be inventing a fact.
"""
from __future__ import annotations

#: The key a level states its cost under. The other spelling in the corpus is `pointValue`, which is
#: a different currency again (points rather than GP), and it is left out on purpose: showing it
#: would be the same conflation in a smaller font. The customs work (section 116) owns the question
#: of what a cost *is* here.
LEVEL_COST_KEY = "cost"


def trait_costs(entry) -> list:
    """The cost ladder a trait's levels state, or an empty list when it states none.

    Only tiers that state a cost of their own are counted, and a level with no cost is **not** a
    zero -- it is a tier whose cost the corpus does not give, and a ladder with a hole in it would
    misnumber the tiers after it.
    """
    if entry is None:
        return []
    system = getattr(entry, "system", None)
    if not isinstance(system, dict):
        return []
    levels = system.get("levels")
    if not isinstance(levels, list):
        return []
    costs = []
    for level in levels:
        if not isinstance(level, dict):
            continue
        cost = level.get(LEVEL_COST_KEY)
        if isinstance(cost, bool) or not isinstance(cost, (int, float)):
            continue
        costs.append(cost)
    return costs


def cost_phrase(costs: list) -> str:
    """A ladder as it reads on a page: `cost 2`, or `costs 1, 2, 3`."""
    if not costs:
        return ""
    if len(costs) == 1:
        return "cost %s" % costs[0]
    return "costs %s" % ", ".join(str(cost) for cost in costs)
