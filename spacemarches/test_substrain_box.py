"""D100: a sub-strain maps into the async box, not among the skills. Brief §107.

Ari, 2026-12-16: *"Substrain needs to map into a Async power box (RE: EP2e foundry)."*

The box is already in our documents -- `pointBuy.substrains`, keyed by the document's own uid spelling
and valued with a design reference, held by 18 of the 22 sheets on this box. Before this slice the
converter produced **zero rows** for it (it was left in the remainder), so a sub-strain was not a line
at all, and `KIND_BY_CATEGORY` had no entry for its category either -- picked from the lookup it
arrived as a **skill** line, which is D99's bug one category over.

Each pin asks a surface: the rows a document makes, the document those rows rebuild, the lookup's own
result, the sheet's readout sections, and the line list.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from spacemarches.models import DesignPack, Ep2Entry, GeneratedCharacter, SheetEntry
from spacemarches.services.character_sync_service import (
    ensure_dossier_for_character,
    table_design_names,
)
from spacemarches.services.design_pack_service import ensure_canonical_design_packs, find_designs
from spacemarches.services.sheet_embed_service import add_hand_line, ensure_sheet, sheet_lines
from spacemarches.services.sheet_entry_service import (
    document_to_rows,
    live_document_of,
    rows_to_document,
)
from spacemarches.services.sheet_render_service import sheet_view

User = get_user_model()

#: Our table's id, pack first -- what the corpus import wrote.
TABLE_ID = "ep-crb:exovirusSubstrain:probeSubstrainKey"
#: The same design as the documents state it, type first's own key.
DOCUMENT_UID = "exovirusSubstrain:ep-crb:probeSubstrainKey"
SUBSTRAIN_NAME = "The Architect"
OTHER_ID = "ep-crb:exovirusSubstrain:probeSwarmKey"
OTHER_UID = "exovirusSubstrain:ep-crb:probeSwarmKey"


def substrain_row(entry_id=TABLE_ID, name=SUBSTRAIN_NAME):
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="meshnet",
        pack="psi-substrains",
        entry_id=entry_id,
        name=name,
        entry_type="exovirusSubstrain",
        category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
        description="A mind you did not choose.",
        system={"corpus": {"free_sleight_keys": ["a"], "negative_trait_keys": ["b"]}},
    )


def document_with_substrain(uid=DOCUMENT_UID, key=None):
    """The Foundry shape, as the premades carry it."""
    return {
        "type": "point-buy-exported",
        "pointBuy": {
            "name": "i_Whisper",
            "substrains": {key or uid: {"design": {"uid": uid}}},
            "morphs": {},
            "skills": {},
        },
    }


class TheBoxIsARowNow(TestCase):
    """The converter's own two directions, which is where a sub-strain was invisible."""

    def setUp(self):
        ensure_canonical_design_packs()

    def test_a_substrain_in_the_box_becomes_a_line(self):
        conversion = document_to_rows(document_with_substrain(), source=SheetEntry.SOURCE_IMPORT)
        rows = [row for row in conversion.rows if row["kind"] == SheetEntry.KIND_SUBSTRAIN]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reference"], DOCUMENT_UID)
        self.assertEqual(rows[0]["payload"], {"design": {"uid": DOCUMENT_UID}})
        # Read, so it is not also left in the remainder -- the round trip would then hold two copies.
        self.assertNotIn("substrains", (conversion.remainder.get("pointBuy") or {}))

    def test_the_box_comes_back_byte_identical(self):
        document = document_with_substrain()
        back = rows_to_document(document_to_rows(document, source=SheetEntry.SOURCE_IMPORT))
        self.assertEqual(back["pointBuy"]["substrains"], document["pointBuy"]["substrains"])

    def test_a_collection_nothing_knows_still_survives_in_the_remainder(self):
        """The rule that kept the box safe before this slice, still true for the next one."""
        document = document_with_substrain()
        document["pointBuy"]["somethingNew"] = {"x": {"design": {"uid": "x:y:z"}}}
        back = rows_to_document(document_to_rows(document, source=SheetEntry.SOURCE_IMPORT))
        self.assertEqual(back["pointBuy"]["somethingNew"], document["pointBuy"]["somethingNew"])


class TheLookupSendsASubstrainToTheBox(TestCase):
    def setUp(self):
        ensure_canonical_design_packs()
        substrain_row()

    def test_the_lookup_calls_a_substrain_a_substrain_and_not_a_skill(self):
        match = next(m for m in find_designs(SUBSTRAIN_NAME) if m["entry_id"] == TABLE_ID)
        self.assertEqual(match["kind"], SheetEntry.KIND_SUBSTRAIN)
        self.assertNotEqual(match["kind"], SheetEntry.KIND_SKILL)


class TheSheetShowsTheBoxAndTheEditorWritesIt(TestCase):
    """An owner, a character, and the whole path a person takes."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="sub-owner", password="pw-substrain-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Async Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=document_with_substrain(),
            summary={"character_name": "Async Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)
        substrain_row()

    def test_the_two_names_for_the_box_agree(self):
        """One box, two names -- and the serving map and the reading map cannot drift apart."""
        from spacemarches.services.sheet_embed_service import _POINT_BUY_KEYS_TO_MESHNET
        from spacemarches.services.sheet_render_service import FIELD_ALIASES

        self.assertEqual(FIELD_ALIASES["substrains"], _POINT_BUY_KEYS_TO_MESHNET["substrains"])
        self.assertEqual(FIELD_ALIASES["subStrains"], "substrains")

    def test_the_sheet_reads_the_box_from_the_wire_document_too(self):
        """The walk's own failure: the page is handed the *remapped* document, not the record.

        `_point_buy_to_meshnet` renames this collection to `subStrains`, so a read that only knew the
        record's spelling showed an async's box on no page at all.
        """
        document = live_document_of(self.character)
        document["pointBuy"]["subStrains"] = document["pointBuy"].pop("substrains")
        view = sheet_view(document, character=self.character, names=table_design_names())
        sections = {s["heading"]: s for s in view["readouts"]}
        self.assertIn("Async Powers", sections)
        self.assertEqual([row["name"] for row in sections["Async Powers"]["rows"]], [SUBSTRAIN_NAME])

    def test_the_sheet_reads_the_box_under_its_own_heading(self):
        # The table's own index, which is what the page hands it (views.py:2025): without it the
        # renderer falls back to the bundled export, and the pin would be asking about that instead.
        view = sheet_view(
            live_document_of(self.character),
            character=self.character,
            names=table_design_names(),
        )
        sections = {s["heading"]: s for s in view["readouts"]}
        self.assertIn("Async Powers", sections)
        self.assertEqual([row["name"] for row in sections["Async Powers"]["rows"]], [SUBSTRAIN_NAME])

    def test_a_line_written_from_the_lookup_lands_in_the_box(self):
        add_hand_line(
            self.character,
            self.request,
            self.owner,
            kind=SheetEntry.KIND_SUBSTRAIN,
            reference=DOCUMENT_UID,
        )
        # D122: the design now rides *with* the name the line copied from it. That is D115.1's rule --
        # a new line takes its entry's active name and records the version it came from
        # (`_store_hand_row`, sheet_embed_service.py:730, Ari: "adding to a sheet adds the current
        # 'active' instance") -- so the box states both. This pin's pre-D115.1 expectation of a design
        # and nothing else went red at `263380e`. The reference is unchanged: `design.uid` is still
        # the uid the document states, which is what the box is keyed by.
        self.assertEqual(
            live_document_of(self.character)["pointBuy"]["substrains"],
            {DOCUMENT_UID: {"design": {"uid": DOCUMENT_UID}, "name": SUBSTRAIN_NAME}},
        )
        lines = [line for line in sheet_lines(self.character) if line["kind"] == "substrain"]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["label"], SUBSTRAIN_NAME)

    def test_a_box_stored_the_old_way_keeps_its_entry_and_takes_the_new_one(self):
        """The pre-D100 shape: a sheet whose `substrains` still sits in its remainder."""
        substrain_row(entry_id=OTHER_ID, name="The Swarm")
        sheet = ensure_sheet(self.character)
        sheet.remainder = {
            **(sheet.remainder or {}),
            "pointBuy": {**(sheet.remainder or {}).get("pointBuy", {}), "substrains": {
                DOCUMENT_UID: {"design": {"uid": DOCUMENT_UID}}
            }},
        }
        sheet.save(update_fields=["remainder", "updated_at"])
        add_hand_line(
            self.character,
            self.request,
            self.owner,
            kind=SheetEntry.KIND_SUBSTRAIN,
            reference=OTHER_UID,
        )
        box = live_document_of(self.character)["pointBuy"]["substrains"]
        self.assertEqual(sorted(box), sorted([DOCUMENT_UID, OTHER_UID]))
