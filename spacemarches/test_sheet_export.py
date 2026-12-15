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

import json
from copy import deepcopy

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.contract_support import hydratable_violations, load_contract
from spacemarches.models import CharacterDossier, GeneratedCharacter, SheetEntry
from spacemarches.services.roll_service import current_revision
from spacemarches.services.sheet_embed_service import sheet_document
from spacemarches.services.sheet_entry_service import (
    document_to_rows,
    stored_document_of,
    write_sheet,
)
from spacemarches.services.sheet_stat_service import raw_document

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

#: The same sheet, changed in ways only a reader of the *live* record can see: a different build
#: budget, a second skill, a different aptitude check in the audit trail, and a revision marker the
#: frozen copy never carried. Every pin below converts the sheet to this and then asks a reader for it,
#: so a reader still reaching for `raw_data` answers with the sheet as it was -- and looks healthy
#: doing it, which is the whole point.
CHANGED = deepcopy(DOCUMENT)
CHANGED["pointBuy"]["flexPoints"] = 3
CHANGED["pointBuy"]["skills"]["activeSkill:ep-crb:Perception"] = {
    "name": "Perception",
    "points": 30,
}
CHANGED["lifePath"]["sheet"]["aptitude_checks"]["intuition"] = 88
CHANGED["revision"] = 4


class SheetDocumentFixture(TestCase):
    """A character holding a stored document, for the tests that read it back out."""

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

    def convert_to(self, document):
        """What the writer does to a document: read it into rows and store those."""
        write_sheet(
            self.character,
            document_to_rows(deepcopy(document), source=SheetEntry.SOURCE_IMPORT),
        )

    def convert(self):
        self.convert_to(DOCUMENT)

    def rows(self):
        return [
            (row.kind, row.reference, row.points)
            for row in SheetEntry.objects.filter(sheet__character=self.character)
        ]

class SheetExportTests(SheetDocumentFixture):
    """The document handed to the component, before and after the sheet behind it became rows."""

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


class SheetRecordReadersTests(SheetDocumentFixture):
    """Every reader of a sheet's document goes through the live record, not the frozen copy.

    D72 freezes `raw_data` when a sheet is first written. Each pin therefore converts the sheet to a
    *changed* document before asking its reader, because the failure this guards is not a crash: a
    reader reading the frozen copy answers with the sheet as it was, and the numbers it reports are
    the sheet's own, just not the ones the player last saved.
    """

    def test_the_stored_copy_stays_frozen_while_the_rows_move(self):
        """The premise of the other three: reading the live record writes nothing."""
        self.convert_to(CHANGED)
        self.character.refresh_from_db()
        self.assertEqual(self.character.raw_data, DOCUMENT)

    def test_the_document_the_renderer_reads_comes_from_the_rows(self):
        """`raw_document` is what the renderer, the stats and the console all read."""
        self.convert_to(CHANGED)
        self.assertEqual(raw_document(self.character), CHANGED)

    def test_a_roll_reads_the_revision_the_sheet_holds_now(self):
        """A test records the revision it was made with, so a stale one is a dispute."""
        self.assertIsNone(current_revision(self.character))
        self.convert_to(CHANGED)
        self.assertEqual(current_revision(self.character), 4)

    def test_the_character_download_serves_the_sheet_the_player_has(self):
        self.client.force_login(self.user)
        self.convert_to(CHANGED)
        response = self.client.get(
            reverse("spacemarches:character_export", kwargs={"pk": self.character.pk})
            + "?format=json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content.decode("utf-8")), CHANGED)
