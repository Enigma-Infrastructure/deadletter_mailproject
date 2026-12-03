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
