"""D72 slice 2c: the export — the document handed out, rebuilt from the rows.

The embedded component reads a *document* and posts a document back, and since slice 2a the rows are
the record behind it. The read half therefore has to produce, from rows, exactly what the server
handed out before the sheet was converted: same keys, same spellings, still mountable by the vendored
component. That is what makes the cutover invisible — rows for the sheets written since, `raw_data`
for the ones that have not.

The pins here are about *sameness* rather than shape. A conversion that lost the sheet's dependency
packs, dropped a block the component never renders, or forgot a collection it found empty would still
export a document that mounts; it would just be a different sheet.
"""
from __future__ import annotations

from copy import deepcopy

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.contract_support import hydratable_violations, load_contract
from spacemarches.models import CharacterDossier, GeneratedCharacter, SheetEntry
from spacemarches.services.sheet_embed_service import sheet_document
from spacemarches.services.sheet_entry_service import (
    document_to_rows,
    stored_document_of,
    write_sheet,
)

User = get_user_model()

#: A stored document in the server's own spelling: the envelope, a point-buy block holding every
#: collection the component wraps (most of them empty, as a part-built sheet's are), a dependency
#: pack the pack translation has to walk, and a `lifePath` block the component never renders — so it
#: is exactly the shape of thing a save is meant to leave alone. `createdAt` is absent on purpose: the
#: read invents it from the character, so a conversion that copied one into the remainder would show
#: up as a difference.
DOCUMENT = {
    "type": "point-buy-exported",
    "packs": {"ep-crb": {"id": "ep-crb", "name": "Core Rulebook"}},
    "pointBuy": {
        "flexPoints": 1,
        "aptitudes": {"cognition": 15, "intuition": 15},
        "skills": {"activeSkill:ep-crb:Athletics": {"name": "Athletics", "points": 40}},
        "gear": {},
        "morphs": {},
        "egoTraits": {},
        "subStrains": {},
        "reputations": {},
        "sleights": {},
        "motivations": {},
        "expertTraining": {},
    },
    "lifePath": {"sheet": {"aptitude_checks": {"cognition": 99}}},
}


class SheetExportTests(TestCase):
    """The document handed to the component, before and after the sheet behind it became rows."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="export-owner",
            password="not-a-real-password",
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Export Holder",
            slug="export-holder-sheet-export",
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Export Sheet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=deepcopy(DOCUMENT),
            summary={},
        )

    def convert(self):
        """What slice 2d will do to a posted document: read it into rows and store those."""
        write_sheet(
            self.character,
            document_to_rows(deepcopy(DOCUMENT), source=SheetEntry.SOURCE_IMPORT),
        )

    def rows(self):
        return [
            (row.kind, row.reference, row.points)
            for row in SheetEntry.objects.filter(sheet__character=self.character)
        ]

    def test_the_stored_document_is_rebuilt_from_the_rows_exactly(self):
        self.convert()
        self.assertEqual(stored_document_of(self.character), DOCUMENT)

    def test_a_converted_sheet_exports_exactly_what_it_exported_before_conversion(self):
        before = sheet_document(self.character)
        self.assertEqual(hydratable_violations(before), [])
        self.convert()
        self.assertEqual(sheet_document(self.character), before)

    def test_the_export_still_mounts_after_the_sheet_is_converted(self):
        self.convert()
        self.assertEqual(hydratable_violations(sheet_document(self.character)), [])

    def test_the_export_names_every_key_the_declaration_asks_for(self):
        self.convert()
        document = sheet_document(self.character)
        for key in load_contract()["envelope_keys"]:
            self.assertIn(key, document)

    def test_the_export_falls_back_to_the_stored_document_until_the_sheet_is_converted(self):
        """The cutover half: a sheet nobody has written since still reads from `raw_data`."""
        self.assertIsNone(stored_document_of(self.character))
        self.assertEqual(sheet_document(self.character)["pointBuy"]["flexPoints"], 1)

    def test_what_the_export_hands_out_imports_back_to_the_same_rows(self):
        """The export has to stay importable (D71): read it back in and nothing moves."""
        self.convert()
        first = self.rows()
        write_sheet(
            self.character,
            document_to_rows(stored_document_of(self.character), source=SheetEntry.SOURCE_IMPORT),
        )
        self.assertEqual(self.rows(), first)
        self.assertEqual(stored_document_of(self.character), DOCUMENT)

    def test_a_character_with_no_document_exports_nothing(self):
        blank = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Blank Sheet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )
        self.assertIsNone(stored_document_of(blank))
        self.assertEqual(sheet_document(blank), {})
