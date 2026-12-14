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

from spacemarches.contract_support import hydratable_violations, load_contract
from spacemarches.services import sheet_embed_service as svc
from spacemarches.services.character_sync_service import APTITUDE_FULL_KEYS


def character(raw_data):
    """A character-shaped object: the document helpers read ``raw_data`` and ``created_at``.

    They also ask whether the character has a *stored sheet*, which is answered by primary key -- and
    a stand-in has none, so the answer is no and the record serves from ``raw_data``, as it did
    before rows existed.
    """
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


# --- The declared contract --------------------------------------------------------------------
#
# ``fixtures/meshnet_document_contract.json`` names what the vendored component reads out of a
# served document, read off its own schema. These are the tests that go red when the component
# and this server disagree -- which is the point of writing it down: both real drifts were a key
# that file names, and nothing in the suite would otherwise have noticed either.

#: A record in the envelope the current exporter writes -- packs as a map, and a block the
#: builder has never heard of (``lifePath``), which a save must not be able to lose.
ENVELOPE = {
    "type": "point-buy-exported",
    "revision": 3,
    "revisedAt": "2026-01-02T00:00:00+00:00",
    "createdAt": "2026-01-01T00:00:00+00:00",
    "packs": {"ep-crb": {"id": "ep-crb", "name": "Core Rulebook", "designs": {}}},
    "pointBuy": {
        "name": "i_Test",
        "aptitudes": {"cog": 10, "int": 20, "ref": 30, "sav": 5, "som": 15, "wil": 25},
        "substrains": {"abc": {"design": {"uid": "exovirusSubStrain:ep-crb:x"}}},
        "skills": {"activeSkill:ep-crb:k": {"points": 90}},
        "currentStep": "finalize",
    },
    "lifePath": {"sheet": {"aptitudes": {"cog": 10}}},
}


class SheetDocumentContractTests(SimpleTestCase):
    """``sheet_document`` satisfies the contract the vendored component reads."""

    def setUp(self):
        self.contract = load_contract()
        self.served = svc.sheet_document(character(copy.deepcopy(ENVELOPE)))

    def _assert_hydratable(self, document):
        # One shared definition of "the component would mount this", so this file and the page
        # tests cannot drift into two different ideas of it.
        self.assertEqual(hydratable_violations(document, self.contract), [])

    def test_a_stored_record_is_served_hydratable(self):
        self._assert_hydratable(self.served)

    def test_aptitudes_are_served_in_the_family_the_summary_reads(self):
        self.assertEqual(
            set(self.served["pointBuy"]["aptitudes"]),
            set(self.contract["aptitude_full_keys"]),
        )

    def test_a_collection_the_record_never_had_is_served_empty_not_absent(self):
        self.assertEqual(self.served["pointBuy"]["morphs"], {})
        self.assertEqual(self.served["pointBuy"]["egoTraits"], {})

    def test_a_collection_the_record_had_is_left_alone(self):
        self.assertEqual(
            self.served["pointBuy"]["skills"], {"activeSkill:ep-crb:k": {"points": 90}}
        )

    def test_a_save_round_trips_back_to_a_served_document_that_still_hydrates(self):
        stored = svc.stored_document(character(copy.deepcopy(ENVELOPE)), copy.deepcopy(self.served))
        self._assert_hydratable(svc.sheet_document(character(stored)))

    def test_a_save_keeps_the_blocks_the_builder_never_heard_of(self):
        stored = svc.stored_document(character(copy.deepcopy(ENVELOPE)), copy.deepcopy(self.served))
        self.assertIn("lifePath", stored)

    def test_the_fixture_and_the_service_name_the_same_keys(self):
        """One fact in two places (this file and the service) must not drift apart.

        Deliberately reading the service's private constants: this test exists to make the
        duplicated declaration safe, so if the service learns a new collection the fixture has
        to learn it too, or the suite says so.
        """
        self.assertEqual(
            set(self.contract["pointBuy_collection_keys"]), set(svc._POINT_BUY_COLLECTION_KEYS)
        )
        self.assertEqual(
            set(self.contract["pointBuy_legacy_keys"]), set(svc._POINT_BUY_KEYS_TO_MESHNET)
        )
        self.assertEqual(
            set(self.contract["aptitude_full_keys"]), set(APTITUDE_FULL_KEYS.values())
        )
