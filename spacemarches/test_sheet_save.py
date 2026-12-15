"""The embedded sheet's write path: one endpoint, owner only, Django still authoritative.

The component holds a sheet document and posts it back. Everything that decides whether
that is allowed — visibility, ownership, size, shape — happens here, and ``summary`` and
the character name are always re-derived from the document on the server, so nothing the
client asserts about the character is believed.
"""
import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter, Sheet, SheetEntry, SheetRevision
from spacemarches.services.sheet_embed_service import (
    SHEET_DOCUMENT_TYPE,
    sheet_document,
    stored_document,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_entry_service import (
    document_to_rows,
    live_document_of,
    marker_of,
    store_document,
    write_sheet,
)

User = get_user_model()


def legacy_document(name="i_Curi", pack_id="crb"):
    """A document in the shape older MeshNet builds wrote: packs as a map."""
    return {
        "type": SHEET_DOCUMENT_TYPE,
        "createdAt": "2026-11-24T17:58:50.296",
        "packs": {pack_id: {"id": pack_id, "name": "Core Rules"}},
        "pointBuy": {
            "name": name,
            "concept": "i_test concept",
            "flexPoints": 2,
            "aptitudes": {"cog": 10, "int": 10, "ref": 10, "sav": 10, "som": 10, "wil": 10},
        },
    }


class SheetDocumentTranslationTests(TestCase):
    """The stored shape is the map; the wire shape is the array. One boundary, both ways."""

    def setUp(self):
        self.owner = User.objects.create_user(username="sheet-owner", password="pw-sheet-save-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=legacy_document(),
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )

    def test_the_document_is_served_in_the_wire_shape(self):
        document = sheet_document(self.character)
        self.assertEqual(document["type"], SHEET_DOCUMENT_TYPE)
        self.assertEqual(document["packs"], {"crb": {"id": "crb", "name": "Core Rules"}})
        # The current MeshNet model calls this dependencyPacks and holds an array.
        self.assertEqual(document["dependencyPacks"], [{"id": "crb", "name": "Core Rules"}])

    def test_a_document_with_no_packs_still_carries_both_spellings(self):
        bare = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Bare",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"type": SHEET_DOCUMENT_TYPE, "pointBuy": {"name": "i_Bare"}},
        )
        document = sheet_document(bare)
        self.assertEqual(document["packs"], {})
        self.assertEqual(document["dependencyPacks"], [])

    def test_a_character_with_no_document_yields_nothing(self):
        empty = GeneratedCharacter.objects.create(
            user=self.owner, character_name="Empty", source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2
        )
        self.assertEqual(sheet_document(empty), {})

    def test_the_array_spelling_is_not_stored_twice(self):
        wire = sheet_document(self.character)
        stored = stored_document(self.character, wire)
        self.assertNotIn("dependencyPacks", stored)
        self.assertEqual(stored["packs"], {"crb": {"id": "crb", "name": "Core Rules"}})

    def test_the_array_spelling_is_understood_on_the_way_in(self):
        stored = stored_document(
            self.character,
            {
                "type": SHEET_DOCUMENT_TYPE,
                "dependencyPacks": [{"id": "copt", "name": "CoPT"}],
                "pointBuy": {"name": "i_Array"},
            },
        )
        # The pack the save brought joins the one already stored.
        self.assertEqual(stored["packs"].get("copt"), {"id": "copt", "name": "CoPT"})
        self.assertEqual(stored["packs"].get("crb"), {"id": "crb", "name": "Core Rules"})

    def test_packs_are_never_lost_by_a_save_that_brings_none(self):
        """A sheet whose own block needs no packs must not discard a bundled one."""
        stored = stored_document(
            self.character,
            {"type": SHEET_DOCUMENT_TYPE, "dependencyPacks": [], "pointBuy": {"name": "i_N"}},
        )
        self.assertEqual(stored["packs"], {"crb": {"id": "crb", "name": "Core Rules"}})

    def test_a_non_object_document_is_rejected(self):
        with self.assertRaises(ValueError):
            stored_document(self.character, ["not", "a", "document"])



    def test_a_block_the_component_does_not_own_survives_a_save(self):
        """The builder only renders pointBuy; the life path beside it must not vanish."""
        self.character.raw_data = {**legacy_document(), "lifePath": {"steps": ["childhood", "career"]}}
        self.character.save(update_fields=["raw_data"])
        stored = stored_document(self.character, legacy_document(name="i_Edited"))
        self.assertEqual(stored["lifePath"], {"steps": ["childhood", "career"]})
        self.assertEqual(stored["pointBuy"]["name"], "i_Edited")

    def test_the_block_the_component_owns_is_replaced_not_merged(self):
        """Deleting a skill has to stick, so the owned block is taken whole."""
        stored = stored_document(self.character, {**legacy_document(), "pointBuy": {"name": "i_Bare"}})
        self.assertEqual(stored["pointBuy"], {"name": "i_Bare"})

    def test_a_block_may_be_cleared_by_sending_it_explicitly(self):
        self.character.raw_data = {**legacy_document(), "lifePath": {"steps": []}}
        self.character.save(update_fields=["raw_data"])
        stored = stored_document(self.character, {**legacy_document(), "lifePath": None})
        self.assertIsNone(stored["lifePath"])

    def test_a_record_with_no_document_at_all_can_still_be_saved(self):
        fresh = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Fresh",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
        )
        stored = stored_document(fresh, legacy_document())
        self.assertEqual(stored["packs"]["crb"]["id"], "crb")


class SheetSaveEndpointTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="save-owner", password="pw-sheet-save-12345")
        self.stranger = User.objects.create_user(username="save-stranger", password="pw-sheet-save-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=legacy_document(),
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.url = reverse("spacemarches:api_character_sheet", kwargs={"pk": self.character.pk})

    def held(self):
        """The sheet as it is now, read the way every reader reads it.

        D72 froze ``raw_data`` when the sheet was first written, so a test that asks
        the record directly asks the insurance copy. This is the question the renderer
        asks.
        """
        return live_document_of(self.character)

    def post(self, document, client=None):
        return (client or self.client).post(
            self.url, data=json.dumps(document), content_type="application/json"
        )

    def test_the_owner_can_save_and_gets_the_stored_document_back(self):
        self.client.force_login(self.owner)
        document = legacy_document(name="i_Renamed")
        document["pointBuy"]["flexPoints"] = 3
        response = self.post(document)
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["document"]["pointBuy"]["flexPoints"], 3)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["pointBuy"]["flexPoints"], 3)
        # Rows are the record now, so the insurance copy still says what it said before
        # the save: 2, the flexPoints this sheet started with.
        self.assertEqual(self.character.raw_data["pointBuy"]["flexPoints"], 2)

    def test_the_server_rederives_the_name_rather_than_trusting_the_client(self):
        self.client.force_login(self.owner)
        document = legacy_document(name="i_Server Named")
        # A client-asserted name/summary must not survive the round trip.
        document["character_name"] = "Client Claim"
        document["summary"] = {"character_name": "Client Claim", "aptitudes": {"cog": 99}}
        self.post(document)
        self.character.refresh_from_db()
        self.assertNotEqual(self.character.character_name, "Client Claim")
        self.assertNotEqual(self.character.summary.get("character_name"), "Client Claim")

    def test_the_summary_is_rebuilt_from_the_document(self):
        self.client.force_login(self.owner)
        self.post(legacy_document(name="i_From Document"))
        self.character.refresh_from_db()
        self.assertTrue(self.character.summary)
        self.assertNotEqual(self.character.summary.get("aptitudes", {}).get("cog"), 99)

    def test_a_save_keeps_the_records_status(self):
        self.client.force_login(self.owner)
        self.post(legacy_document(name="i_Still Done"))
        self.character.refresh_from_db()
        self.assertEqual(self.character.status, GeneratedCharacter.STATUS_COMPLETED)

    def test_the_whole_payload_may_be_echoed_back(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        echoed = response.json()
        echoed["document"]["pointBuy"]["flexPoints"] = 1
        self.assertEqual(self.post(echoed).status_code, 200)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["pointBuy"]["flexPoints"], 1)

    def test_a_read_only_viewer_may_not_save(self):
        self.character.public_view = True
        self.character.save(update_fields=["public_view"])
        self.client.force_login(self.stranger)
        self.assertEqual(self.post(legacy_document()).status_code, 403)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["pointBuy"]["name"], "i_Curi")

    def test_an_anonymous_visitor_may_not_save_a_public_sheet(self):
        self.character.public_view = True
        self.character.save(update_fields=["public_view"])
        self.assertEqual(self.post(legacy_document()).status_code, 403)

    def test_an_anonymous_visitor_cannot_probe_a_private_sheet(self):
        self.assertEqual(self.post(legacy_document()).status_code, 404)

    def test_a_stranger_cannot_probe_a_private_sheet(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.post(legacy_document()).status_code, 404)

    def test_a_refused_save_never_creates_a_second_character(self):
        self.client.force_login(self.stranger)
        before = GeneratedCharacter.objects.count()
        self.post(legacy_document())
        self.assertEqual(GeneratedCharacter.objects.count(), before)

    def test_an_owner_may_not_save_through_someone_elses_sheet_id(self):
        """Saving under a foreign pk must never conjure a character in your own roster."""
        other = GeneratedCharacter.objects.create(
            user=self.stranger,
            character_name="Theirs",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=legacy_document(name="i_Theirs"),
        )
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("spacemarches:api_character_sheet", kwargs={"pk": other.pk}),
            data=json.dumps(legacy_document(name="i_Hijack")),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)
        other.refresh_from_db()
        self.assertEqual(live_document_of(other)["pointBuy"]["name"], "i_Theirs")

    def test_malformed_json_is_refused(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, data="{not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_a_document_that_is_not_an_object_is_refused(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.post(["nope"]).status_code, 400)

    def test_an_oversized_document_is_refused(self):
        self.client.force_login(self.owner)
        huge = legacy_document(name="i_Huge")
        huge["pointBuy"]["description"] = "x" * (2 * 1024 * 1024 + 10)
        response = self.post(huge)
        self.assertEqual(response.status_code, 400)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["pointBuy"]["name"], "i_Curi")

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        response = client.post(
            self.url, data=json.dumps(legacy_document()), content_type="application/json"
        )
        self.assertEqual(response.status_code, 403)

    def test_a_read_only_viewer_receives_no_document(self):
        self.character.public_view = True
        self.character.save(update_fields=["public_view"])
        self.client.force_login(self.stranger)
        payload = self.client.get(self.url).json()
        self.assertEqual(payload["document"], {})
        self.assertNotIn("raw_data", payload["sheet"])
        self.assertFalse(payload["clearance"]["editable"])

    def test_the_owner_receives_the_document_and_a_marker_that_they_may_edit(self):
        self.client.force_login(self.owner)
        payload = self.client.get(self.url).json()
        self.assertTrue(payload["clearance"]["editable"])
        self.assertEqual(payload["document"]["type"], SHEET_DOCUMENT_TYPE)

    def test_the_pack_map_survives_a_save_that_omits_packs(self):
        self.client.force_login(self.owner)
        thin = {
            "type": SHEET_DOCUMENT_TYPE,
            "pointBuy": {"name": "i_Thin", "flexPoints": 1},
        }
        self.assertEqual(self.post(thin).status_code, 200)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["packs"], {"crb": {"id": "crb", "name": "Core Rules"}})

    def test_saving_a_lifepath_character_keeps_its_life_path(self):
        """End to end: the builder's own save must not cost a lifepath character its history."""
        self.character.raw_data = {
            **legacy_document(),
            "lifePath": {"steps": ["childhood", "career"], "version": 3},
        }
        self.character.save(update_fields=["raw_data"])
        self.client.force_login(self.owner)
        # What the component posts: an envelope carrying only what the builder knows.
        outbound = {
            "type": SHEET_DOCUMENT_TYPE,
            "createdAt": "2026-12-01T10:00:00.000",
            "dependencyPacks": [],
            "pointBuy": {"name": "i_Curi", "flexPoints": 2},
        }
        self.assertEqual(self.post(outbound).status_code, 200)
        self.character.refresh_from_db()
        self.assertEqual(self.held()["lifePath"]["version"], 3)
        self.assertEqual(live_document_of(self.character)["pointBuy"]["flexPoints"], 2)


    def test_the_server_clamps_a_value_the_schema_does_not_allow(self):
        """Out-of-range numbers are the server's call, whatever the component sends."""
        self.client.force_login(self.owner)
        self.post({**legacy_document(), "pointBuy": {"name": "i_Curi", "flexPoints": 99}})
        self.character.refresh_from_db()
        self.assertEqual(self.held()["pointBuy"]["flexPoints"], 3)


class SheetRowWriteTests(TestCase):
    """D72's cutover at the write path: the rows are the record, `raw_data` is the insurance copy.

    These are the pins that would go quiet if a save started reaching for the frozen copy again:
    the document a reader rebuilds is the one that was saved, a block the normalizer refuses
    survives somewhere, and a block the sheet has dropped stays dropped.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="row-owner", password="pw-sheet-save-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={**legacy_document(), "lifePath": {"steps": ["childhood", "career"]}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        # The production invariant: a character comes into being with the hub page that holds it,
        # and a sheet belongs to that hub (BD7) rather than to the character wearing it.
        ensure_dossier_for_character(self.character)
        self.url = reverse("spacemarches:api_character_sheet", kwargs={"pk": self.character.pk})
        self.client.force_login(self.owner)

    def save(self, document):
        return self.client.post(
            self.url, data=json.dumps(document), content_type="application/json"
        )

    def test_a_save_writes_rows_and_leaves_the_copy_it_froze(self):
        document = legacy_document(name="i_Renamed")
        document["pointBuy"]["flexPoints"] = 3
        self.assertEqual(self.save(document).status_code, 200)
        self.character.refresh_from_db()
        self.assertTrue(Sheet.objects.get(character=self.character).entries.exists())
        # The sheet holds what was saved...
        self.assertEqual(live_document_of(self.character)["pointBuy"]["flexPoints"], 3)
        # ...and the insurance copy still says what the sheet said before the save.
        self.assertEqual(self.character.raw_data["pointBuy"]["flexPoints"], 2)

    def test_a_block_the_normalizer_drops_survives_in_the_rows(self):
        """MeshNet's schema refuses an envelope-level `lifePath`; a sheet still has to keep one."""
        self.assertEqual(self.save(legacy_document(name="i_Edited")).status_code, 200)
        expected = {"steps": ["childhood", "career"]}
        self.assertEqual(live_document_of(self.character)["lifePath"], expected)
        self.assertEqual(sheet_document(self.character)["lifePath"], expected)

    def test_a_block_the_sheet_has_dropped_is_not_restored_from_the_frozen_copy(self):
        """The merge base is the live record, not the copy: a dropped block has to stay dropped.

        The frozen copy is exactly where a merge over `raw_data` would resurrect it from, which is
        what made that line worth changing and what this pin would catch.
        """
        document = legacy_document(name="i_Bare")
        write_sheet(
            self.character,
            document_to_rows(document, source=SheetEntry.SOURCE_POINTBUY),
        )
        self.assertIn("lifePath", self.character.raw_data)
        self.assertNotIn("lifePath", live_document_of(self.character))
        self.assertEqual(self.save(document).status_code, 200)
        self.character.refresh_from_db()
        self.assertNotIn("lifePath", live_document_of(self.character))

    def test_the_revision_keeps_the_document_the_sheet_was_given(self):
        self.assertEqual(self.save(legacy_document(name="i_Rev")).status_code, 200)
        self.character.refresh_from_db()
        held = live_document_of(self.character)
        row = SheetRevision.objects.filter(character=self.character).first()
        self.assertEqual(row.document, held)
        # Spelled twice while the cutover lasts, and both are written from one value.
        self.assertEqual(Sheet.objects.get(character=self.character).revision, marker_of(held))

    def test_a_document_waits_in_raw_data_until_there_is_a_hub_to_own_it(self):
        """A hubless character is refused rows rather than conjured an owner (BD7).

        So its document stays where a document has always lived, and is absorbed by the first write
        that does have a hub -- which is what makes the cutover lossless for a sheet nobody has
        written since.
        """
        hub = self.character.dossier
        self.character.dossier = None
        self.character.save(update_fields=["dossier"])
        self.assertFalse(store_document(self.character, legacy_document(name="i_Waiting")))
        self.character.refresh_from_db()
        self.assertEqual(self.character.raw_data["pointBuy"]["name"], "i_Waiting")
        self.assertFalse(Sheet.objects.filter(character=self.character).exists())
        # A hub arrives, and the next write converts whatever the live document then holds.
        self.character.dossier = hub
        self.character.save(update_fields=["dossier"])
        self.assertTrue(store_document(self.character, live_document_of(self.character)))
        self.assertEqual(live_document_of(self.character)["pointBuy"]["name"], "i_Waiting")
        self.assertEqual(Sheet.objects.get(character=self.character).revision, 0)
