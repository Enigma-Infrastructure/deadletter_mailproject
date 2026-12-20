"""The point-buy config the vendored MeshNet components require (D108).

The bundle's ``PointBuy`` model declares ``config`` as a **required** ref to its
``PointBuyConfig``, and a document without one does not mount: the builder reads the config's
node out of the document's tree and throws, and the page falls back to the server's copy of
the sheet, which looks like a sheet that simply never started.

Nothing in this tree mounted the component until D108. The config slot held the ego design's
four flags -- ``canDefault``, ``trackMentalHealth``, ``trackRezPoints``, ``useThreatPool`` --
which are the **EgoDesign** model's fields: a morph's ego, not the point buy's budgets.

These pins hold four things:

* **the numbers** -- the point-buy economics in EP2e's own figures, which are also the
  bundle's own defaults. The pin states the answer rather than the code that produces it.
* **whose config it is** -- a record that carries a real one keeps it; a record that carries
  something else (the old ego flags, or nothing) is given the ruleset's.
* **what the component is handed** -- the document on the page carries a config, for a record
  that has none as well as one that has, and the sixteen premades are the records that have
  none.
* **that the declaration knows** -- the contract check refuses a document the component could
  not mount. Before D108 the declaration said nothing about the config, which is why the
  contract check was green on a document that could not mount at all.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.test import TestCase
from django.utils import timezone

from spacemarches.contract_support import hydratable_violations
from spacemarches.services.character_sync_service import ensure_valid_point_buy_payload
from spacemarches.services.point_buy_config_service import (
    POINT_BUY_CONFIG,
    config_for,
    point_buy_config,
)
from spacemarches.services.sheet_embed_service import component_document

FIXTURE = Path(settings.BASE_DIR) / "spacemarches" / "fixtures" / "ep2e_premade_characters.json"

#: The point-buy economics, in EP2e's figures: 20 customization points, 6 morph points, 20
#: gear points; 90 aptitude points, 400 active skill points, 250 know skill points, 100
#: reputation points; two languages and one flex point. These are also the bundle's own
#: defaults, read off its ``PointBuyConfig`` model.
EXPECTED = {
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

#: The ego design's flags, which is what the config slot held until D108.
EGO_FLAGS = {
    "canDefault": True,
    "trackMentalHealth": True,
    "trackRezPoints": True,
    "useThreatPool": True,
}


def a_character():
    """The one thing ``component_document`` reads off a character: when it was created."""
    return SimpleNamespace(created_at=timezone.now())


class TheConfigTests(TestCase):
    """The config itself: the numbers, the copy, and whose config it is."""

    def test_the_config_is_the_point_buy_economics(self):
        self.assertEqual(point_buy_config(), EXPECTED)

    def test_a_caller_gets_a_copy(self):
        """The ruleset cannot be edited by accident: what a caller holds is not the constant."""
        config = point_buy_config()
        config["currency"]["cp"] = 999
        self.assertEqual(POINT_BUY_CONFIG["currency"]["cp"], 20)
        self.assertEqual(point_buy_config()["currency"]["cp"], 20)

    def test_a_config_that_is_not_a_point_buy_config_is_replaced(self):
        """The ego design's flags are not a point buy's budgets.

        They were in this slot until D108, and handing them back would leave the component
        exactly as unable to mount as it was before.
        """
        self.assertEqual(config_for({"config": EGO_FLAGS}), EXPECTED)
        self.assertEqual(config_for({"config": {}}), EXPECTED)
        self.assertEqual(config_for({}), EXPECTED)

    def test_a_point_buy_config_is_kept(self):
        """A record's own config is its own: the server states the ruleset, not the record."""
        own = dict(EXPECTED, currency={"cp": 30, "mp": 6, "gp": 20})
        self.assertEqual(config_for({"config": own})["currency"]["cp"], 30)


class TheDocumentHandedToTheComponentTests(TestCase):
    """What the component is handed, whatever the record holds."""

    def test_a_record_with_no_config_is_given_one(self):
        document = component_document(
            {"type": "point-buy-exported", "pointBuy": {"name": "i_Dante"}},
            a_character(),
        )
        self.assertEqual(document["pointBuy"]["config"], EXPECTED)

    def test_a_record_with_the_old_ego_flags_is_given_one(self):
        document = component_document(
            {"pointBuy": {"name": "i_Dante", "config": EGO_FLAGS}},
            a_character(),
        )
        self.assertEqual(document["pointBuy"]["config"], EXPECTED)

    def test_a_record_with_a_real_config_keeps_it(self):
        own = dict(EXPECTED, currency={"cp": 30, "mp": 6, "gp": 20})
        document = component_document(
            {"pointBuy": {"name": "i_Dante", "config": own}},
            a_character(),
        )
        self.assertEqual(document["pointBuy"]["config"], own)


class TheContractHoldsTheConfigTests(TestCase):
    """The declaration knows about the config, so the check refuses what cannot mount."""

    DOCUMENT = {
        "type": "point-buy-exported",
        "createdAt": "2026-12-19T00:00:00Z",
        "packs": {},
        "pointBuy": {
            "aptitudes": {},
            "egoTraits": {},
            "expertTraining": {},
            "gear": {},
            "morphs": {},
            "motivations": {},
            "reputations": {},
            "skills": {},
            "sleights": {},
            "subStrains": {},
        },
    }

    def with_config(self, config):
        return dict(self.DOCUMENT, pointBuy=dict(self.DOCUMENT["pointBuy"], config=config))

    def test_a_document_with_the_config_is_hydratable(self):
        self.assertEqual(hydratable_violations(self.with_config(EXPECTED)), [])

    def test_a_document_without_a_config_is_not(self):
        problems = hydratable_violations(self.DOCUMENT)
        self.assertTrue(any("pointBuy.config" in problem for problem in problems), problems)

    def test_a_config_missing_a_declared_field_is_not(self):
        broken = {key: value for key, value in EXPECTED.items() if key != "currency"}
        problems = hydratable_violations(self.with_config(broken))
        self.assertTrue(any("pointBuy.config.currency" in problem for problem in problems), problems)

    def test_a_config_with_a_value_the_model_would_refuse_is_not(self):
        broken = dict(EXPECTED, currency={"cp": 0, "mp": 6, "gp": 20})
        problems = hydratable_violations(self.with_config(broken))
        self.assertTrue(problems, "a currency of zero is not a count of points")


class TheExportPathTests(TestCase):
    """The exported document is a document the component can mount too."""

    def test_the_export_carries_the_config(self):
        document = ensure_valid_point_buy_payload({"pointBuy": {"name": "i_Dante"}})
        self.assertEqual(document["pointBuy"]["config"], EXPECTED)

    def test_the_export_replaces_the_old_ego_flags(self):
        document = ensure_valid_point_buy_payload(
            {"pointBuy": {"name": "i_Dante", "config": EGO_FLAGS}}
        )
        self.assertEqual(document["pointBuy"]["config"], EXPECTED)

    def test_the_export_keeps_a_real_config(self):
        own = dict(EXPECTED, currency={"cp": 30, "mp": 6, "gp": 20})
        document = ensure_valid_point_buy_payload({"pointBuy": {"name": "i_Dante", "config": own}})
        self.assertEqual(document["pointBuy"]["config"], own)


class ThePremadeFixtureTests(TestCase):
    """The sixteen premades are the records that carry no config at all.

    This is the pin that should have existed: real exported documents, read back out of the
    fixture, handed to the component and checked against the declaration. Before D108 it would
    have failed on every one of the sixteen.
    """

    def setUp(self):
        self.records = json.loads(FIXTURE.read_text(encoding="utf-8"))["characters"]

    def test_there_are_sixteen_of_them(self):
        self.assertEqual(len(self.records), 16)

    def test_every_premade_document_is_hydratable(self):
        for record in self.records:
            document = component_document(record["document"], a_character())
            self.assertEqual(hydratable_violations(document), [], record.get("key"))

    def test_every_premade_document_is_given_the_config(self):
        for record in self.records:
            document = component_document(record["document"], a_character())
            self.assertEqual(document["pointBuy"]["config"], EXPECTED, record.get("key"))
