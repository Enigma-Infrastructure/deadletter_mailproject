"""The document contract between this server and the embedded MeshNet component.

Django stores a sheet in its own spelling and the bundle reads MeshNet's; the two drifted
apart (``mesh-net`` ``rework``), and the boundary is the one place that translation is
allowed to happen. These tests pin both directions and, just as importantly, that serving a
record never rewrites the record.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone as dt_timezone
from types import SimpleNamespace

from django.test import SimpleTestCase

from spacemarches.services import sheet_embed_service as svc


def character(raw_data):
    """A character-shaped object: the document helpers read raw_data and created_at only."""
    return SimpleNamespace(
        raw_data=raw_data, created_at=datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
    )


#: A record in the shape this server stores: short aptitude keys, ``substrains``.
LEGACY = {
    "type": "point-buy-exported",
    "createdAt": "2026-01-01T00:00:00+00:00",
    "packs": {},
    "pointBuy": {
        "name": "i_Test",
        "aptitudes": {"cog": 10, "int": 20, "ref": 30, "sav": 5, "som": 15, "wil": 25},
        "substrains": {"abc": {"design": {"uid": "exovirusSubStrain:ep-crb:x"}}},
        "skills": {},
        "currentStep": "finalize",
    },
}


class SheetDocumentServingTests(SimpleTestCase):
    def test_aptitudes_are_served_by_full_name(self):
        document = svc.sheet_document(character(copy.deepcopy(LEGACY)))
        self.assertEqual(
            document["pointBuy"]["aptitudes"],
            {
                "cognition": 10,
                "intuition": 20,
                "reflexes": 30,
                "savvy": 5,
                "somatics": 15,
                "willpower": 25,
            },
        )

    def test_the_sub_strain_collection_is_served_as_subStrains(self):
        document = svc.sheet_document(character(copy.deepcopy(LEGACY)))
        self.assertIn("subStrains", document["pointBuy"])
        self.assertNotIn("substrains", document["pointBuy"])
        self.assertEqual(
            document["pointBuy"]["subStrains"]["abc"]["design"]["uid"],
            "exovirusSubStrain:ep-crb:x",
        )

    def test_a_document_already_in_the_current_schema_is_left_alone(self):
        current = copy.deepcopy(LEGACY)
        current["pointBuy"]["aptitudes"] = {"cognition": 12, "willpower": 1}
        current["pointBuy"]["subStrains"] = {"abc": {}}
        current["pointBuy"].pop("substrains")
        document = svc.sheet_document(character(current))
        self.assertEqual(document["pointBuy"]["aptitudes"], {"cognition": 12, "willpower": 1})
        self.assertEqual(document["pointBuy"]["subStrains"], {"abc": {}})

    def test_serving_never_rewrites_the_stored_record(self):
        raw = copy.deepcopy(LEGACY)
        svc.sheet_document(character(raw))
        # The served translation is a copy; the row it came from keeps its own spelling.
        self.assertIn("cog", raw["pointBuy"]["aptitudes"])
        self.assertIn("substrains", raw["pointBuy"])
        self.assertNotIn("subStrains", raw["pointBuy"])


class SheetDocumentStoringTests(SimpleTestCase):
    def test_a_save_in_the_current_schema_round_trips_back_to_the_server_shape(self):
        raw = copy.deepcopy(LEGACY)
        record = character(raw)
        served = svc.sheet_document(record)
        stored = svc.stored_document(record, copy.deepcopy(served))
        self.assertEqual(
            stored["pointBuy"]["aptitudes"],
            {"cog": 10, "int": 20, "ref": 30, "sav": 5, "som": 15, "wil": 25},
        )
        self.assertIn("substrains", stored["pointBuy"])
        self.assertNotIn("subStrains", stored["pointBuy"])

    def test_an_unknown_aptitude_key_is_preserved_rather_than_dropped(self):
        document = {"pointBuy": {"aptitudes": {"cognition": 10, "houseRule": 3}}}
        stored = svc.stored_document(character({}), document)
        self.assertEqual(stored["pointBuy"]["aptitudes"], {"cog": 10, "houseRule": 3})
