"""The declared MeshNet document contract, and the check that a document satisfies it.

``fixtures/meshnet_document_contract.json`` is the declaration -- what the vendored component
reads out of a served document, taken from its own schema. This module is the one place that
reads it, so the sheet's tests and the page tests cannot drift into two different ideas of what
"hydratable" means.

Deliberately not named ``test*.py``: it is shared support, not a suite, and the tests that need
it import it. Deliberately free of Django imports too -- the check is a pure function over a
document, so it can be called from a service, a management command or a test alike.
"""
from __future__ import annotations

import json
from pathlib import Path

CONTRACT_PATH = Path(__file__).resolve().parent / "fixtures" / "meshnet_document_contract.json"


def load_contract() -> dict:
    """The declaration as data. Read fresh each call: it is small, and it can be edited."""
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _config_problems(config, declared: dict) -> list[str]:
    """Why this is not the point-buy config the component's model requires.

    D108: ``PointBuy.config`` is a required ref to the bundle's ``PointBuyConfig``, and a
    document without one does not mount at all -- the builder reads the config's node out of
    the document's tree and throws. The declaration names the model's own fields, so a config
    that is missing one of them, or that carries a value outside the model's range, is a
    document the component would refuse.
    """
    if not isinstance(config, dict) or not config:
        return [
            "pointBuy.config is absent or empty -- PointBuy.config is a required ref to the "
            "bundle's PointBuyConfig model, and without one the mount throws rather than "
            "rendering an empty sheet"
        ]
    problems: list[str] = []
    for key in declared.get("required") or []:
        if key not in config:
            problems.append(f"pointBuy.config.{key} is absent -- the PointBuyConfig model declares it")
    currency = config.get("currency")
    if isinstance(currency, dict):
        for key in declared.get("currency_keys") or []:
            if key not in currency:
                problems.append(f"pointBuy.config.currency.{key} is absent")
            elif not isinstance(currency[key], int) or not 1 <= currency[key] <= 99:
                # The model declares these as a positive count, capped at 99.
                problems.append(f"pointBuy.config.currency.{key} is not a count of points")
    for block in declared.get("cost_blocks") or []:
        value = config.get(block)
        if not isinstance(value, dict):
            continue
        if not isinstance(value.get("base"), int) or value.get("base", -1) < 0:
            problems.append(f"pointBuy.config.{block}.base is not a count")
        cost = value.get("cost")
        if not isinstance(cost, dict):
            problems.append(f"pointBuy.config.{block}.cost is absent")
            continue
        amount = cost.get("amount")
        currency_index = cost.get("currency")
        if not isinstance(amount, int) or amount < 1:
            problems.append(f"pointBuy.config.{block}.cost.amount is not a positive count")
        if not isinstance(currency_index, int) or not 1 <= currency_index <= 9:
            problems.append(f"pointBuy.config.{block}.cost.currency is not a currency index")
    for block in declared.get("base_only_blocks") or []:
        value = config.get(block)
        if isinstance(value, dict) and (
            not isinstance(value.get("base"), int) or value.get("base", -1) < 0
        ):
            problems.append(f"pointBuy.config.{block}.base is not a count")
    for key in declared.get("bonus_keys") or []:
        value = config.get(key)
        if not isinstance(value, int) or value < 0:
            problems.append(f"pointBuy.config.{key} is not a count")
    return problems


def hydratable_violations(document, contract: dict | None = None) -> list[str]:
    """Why the vendored component would refuse to mount this document, or ``[]`` if it would not.

    An empty list is a real statement rather than a formality: both faults that ever broke the
    mount were a single key named in the declaration, and each one cost a session to find.
    """
    contract = contract or load_contract()
    if not isinstance(document, dict) or not document:
        return ["the document is empty: there is nothing to hydrate"]

    problems: list[str] = [
        f"the document is missing the envelope key {key!r}"
        for key in contract["envelope_keys"]
        if key not in document
    ]

    point_buy = document.get("pointBuy")
    if not isinstance(point_buy, dict):
        return problems + ["there is no pointBuy block to hydrate"]

    for key in contract["pointBuy_collection_keys"]:
        if not isinstance(point_buy.get(key), dict):
            problems.append(
                f"pointBuy.{key} is absent or not a map -- the builder wraps it in a "
                "MappedCollection at construction, so a missing collection throws rather than "
                "reading as empty, and the whole mount is lost"
            )
    for key in contract["pointBuy_legacy_keys"]:
        if key in point_buy:
            problems.append(f"pointBuy.{key} is a pre-`rework` spelling of a renamed key")

    problems.extend(_config_problems(point_buy.get("config"), contract.get("pointBuy_config") or {}))

    # Only *unknown* keys are a fault: a partly-built sheet legitimately states fewer than six
    # aptitudes, but one stating a name the summary cannot read renders as NaN.
    aptitudes = point_buy.get("aptitudes")
    if isinstance(aptitudes, dict) and aptitudes:
        unknown = sorted(set(aptitudes) - set(contract["aptitude_full_keys"]))
        if unknown:
            problems.append(
                f"aptitudes are keyed {unknown}; the summary reads "
                f"{sorted(contract['aptitude_full_keys'])}"
            )
    return problems
