"""The point-buy economics the vendored MeshNet components require (D108).

The bundle's own model, read out of ``static/spacemarches/meshnet-embed/meshnet-embed.js``
(the ``PointBuy`` and ``PointBuyConfig`` models; ``meshnet-stats.js`` declares the same one)::

    PointBuy.config : PointBuyConfig.ref      -- required

A document without one does not mount, and it does not fail quietly: the builder builds the
config's node out of the document's tree, so a missing config is a ``TypeError`` --
"Cannot read properties of undefined (reading 'nodes')" -- and the page falls back to the
server's own copy of the sheet, which looks like a sheet that simply never started.

The numbers below are EP2e's own, and they are also the bundle's own defaults, read off the
model rather than guessed at:

    customization points 20, morph points 6, gear points 20
    aptitude points 90, active skill points 400, know skill points 250, reputation points 100
    two languages, one flex point

What was in this slot before was not a point-buy config at all. ``canDefault``,
``trackMentalHealth``, ``trackRezPoints`` and ``useThreatPool`` are the **EgoDesign** model's
fields -- a morph's ego, not the point buy's budgets -- pasted into the config slot by the
export path. The bundle reads them off an ego design, where they belong; the point buy's
config carries no such key.

The config is the **server's** to state: the point-buy rules are a ruleset constant rather
than per-character data, and the same config has to reach both components -- the sheet
builder and the hub's stats readout -- which are two bundles declaring the same model.
"""
from __future__ import annotations

import copy

#: The bundle's ``PointBuyConfig``, with its own defaults.
POINT_BUY_CONFIG: dict = {
    "currency": {"cp": 20, "mp": 6, "gp": 20},
    "activeSkills": {"base": 400, "cost": {"amount": 5, "currency": 1}},
    "aptitudes": {"base": 90, "cost": {"amount": 1, "currency": 1}},
    "flex": {"base": 1, "cost": {"amount": 1, "currency": 2}},
    "knowSkills": {"base": 250},
    "languages": {"base": 2, "cost": {"amount": 1, "currency": 1}},
    "maxEgoTraitCurrencyBonus": 6,
    "maxMorphTraitCurrencyBonus": 6,
    "reputations": {"base": 100, "cost": {"amount": 5, "currency": 1}},
    "sleights": {"base": 0, "cost": {"amount": 1, "currency": 1}},
    "specializations": {"base": 0, "cost": {"amount": 1, "currency": 1}},
}


def point_buy_config() -> dict:
    """The config, as a fresh copy: a caller cannot edit the ruleset by accident."""
    return copy.deepcopy(POINT_BUY_CONFIG)


def config_for(point_buy) -> dict:
    """The config a point-buy block carries: its own if it is one, else the ruleset's.

    "Its own if it is one" is doing work here. A document written before D108 carries the ego
    design's four flags in this slot, and handing those back would leave the component exactly
    as unable to mount as it was before -- so a config that does not carry the currency block is
    not a point-buy config, and the server's replaces it.
    """
    if isinstance(point_buy, dict):
        own = point_buy.get("config")
        if isinstance(own, dict) and isinstance(own.get("currency"), dict) and own["currency"]:
            return copy.deepcopy(own)
    return point_buy_config()
