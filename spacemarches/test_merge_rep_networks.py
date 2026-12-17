"""D104: the Rep pass. Brief §115.

D92 left it open: *"the seven rep networks arrive beside the seven code-keyed rows, not in place of
them. That reconciliation is the Rep pass, not this slice."* This is that slice, and its pins ask
the **surface** -- `find_designs`, the function the sheet page's catalogue lookup calls -- and the
identity the sheets carry, not the command's own bookkeeping.

The pairing rule under test is the one that makes it a command rather than a table of guesses: an
export row's own text names exactly one network, and anything that is not 1:1 is reported, never
guessed.
"""

from __future__ import annotations

import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import (
    DesignPack,
    Ep2Entry,
    GeneratedCharacter,
    Sheet,
    SheetEntry,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.design_pack_service import find_designs
from spacemarches.services.ep2_csv_service import MERGE_BY_NAME
from spacemarches.services.sheet_entry_service import resolve_entry

User = get_user_model()

CIVICNET_TEXT = "<p>CivicNet is popular among the citizens of the inner system.</p>"
GUANXI_TEXT = "<p>Guanxi is one of the more unusual networks.</p>"


class RepPassTests(TestCase):
    def setUp(self) -> None:
        self.pack = DesignPack.objects.create(name="Rep Pack", slug="rep-pack", is_official=True)
        self.civicnet = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="rep-pack",
            entry_id="rep-pack:rep:hAGEplF9qrTYDJuF",
            name="c-rep",
            entry_type="rep",
            category="rep",
            description=CIVICNET_TEXT,
            reference="307, 367, 37",
            system={"type": "rep", "summary": "m_CKDNXW"},
        )
        self.civicnet_corpus = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="custom",
            pack="corpus-word",
            entry_id="rep-pack:civicnet",
            name="CivicNet",
            entry_type="rep-network",
            category="rep",
            description="",
            reference="Eclipse Phase Second Edition p. 307",
            is_custom=True,
            system={"corpus": {"long_description": CIVICNET_TEXT, "page": "307"}},
        )

    def run_command(self, *args) -> str:
        out = io.StringIO()
        call_command("merge_rep_networks", *args, stdout=out)
        return out.getvalue()

    def test_the_report_names_the_pair_and_writes_nothing(self):
        text = self.run_command()
        self.assertIn("CivicNet", text)
        self.assertIn("c-rep", text)
        self.assertIn("Report only", text)
        self.civicnet.refresh_from_db()
        self.civicnet_corpus.refresh_from_db()
        self.assertEqual(self.civicnet.name, "c-rep")

    def test_apply_names_the_export_row_and_retires_the_corpus_row(self):
        self.run_command("--apply")
        self.civicnet.refresh_from_db()
        self.assertEqual(self.civicnet.name, "CivicNet")
        self.assertFalse(Ep2Entry.objects.filter(pk=self.civicnet_corpus.pk).exists())

    def test_the_surviving_row_keeps_the_id_the_sheets_cite(self):
        """D72: the reference is the identity, and the premades cite the export's ids."""
        self.run_command("--apply")
        self.civicnet.refresh_from_db()
        self.assertEqual(self.civicnet.entry_id, "rep-pack:rep:hAGEplF9qrTYDJuF")
        resolved = resolve_entry("rep:rep-pack:hAGEplF9qrTYDJuF")
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.pk, self.civicnet.pk)

    def test_the_surviving_row_keeps_its_own_text_and_takes_the_corpus_columns(self):
        self.run_command("--apply")
        self.civicnet.refresh_from_db()
        self.assertEqual(self.civicnet.description, CIVICNET_TEXT)
        self.assertEqual((self.civicnet.system or {}).get("type"), "rep")
        self.assertEqual(
            (self.civicnet.system or {}).get("corpus"), {"long_description": CIVICNET_TEXT, "page": "307"}
        )
        self.assertEqual(self.civicnet.reference, "Eclipse Phase Second Edition p. 307")

    def test_the_catalogue_lookup_answers_once(self):
        """The surface: the sheet page's `q=CivicNet` returned two rows for one network."""
        before = find_designs("CivicNet")
        self.assertEqual(len(before), 2)
        self.run_command("--apply")
        after = find_designs("CivicNet")
        self.assertEqual(len(after), 1)
        self.assertEqual(after[0]["name"], "CivicNet")
        self.assertEqual(after[0]["entry_id"], "rep-pack:rep:hAGEplF9qrTYDJuF")

    def test_a_name_two_export_rows_carry_is_reported_not_guessed_at(self):
        Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="rep-pack",
            entry_id="rep-pack:rep:secondOne",
            name="c-rep-two",
            entry_type="rep",
            category="rep",
            description=CIVICNET_TEXT,
        )
        text = self.run_command("--apply")
        self.assertIn("skipped", text)
        self.civicnet_corpus.refresh_from_db()
        self.civicnet.refresh_from_db()
        self.assertEqual(self.civicnet.name, "c-rep")

    def test_a_corpus_row_no_export_row_names_is_left_alone(self):
        lonely = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="custom",
            pack="corpus-word",
            entry_id="rep-pack:nobody",
            name="Nobody's Network",
            entry_type="rep-network",
            category="rep",
            description="",
            is_custom=True,
            system={"corpus": {}},
        )
        self.run_command("--apply")
        lonely.refresh_from_db()
        self.assertEqual(lonely.name, "Nobody's Network")

    def test_the_sheet_row_citing_it_does_not_move(self):
        owner = User.objects.create_user(username="repowner", password="pw-rep-12345")
        character = GeneratedCharacter.objects.create(
            user=owner,
            character_name="Rep Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {}},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(character)
        sheet = Sheet.objects.create(
            dossier=character.dossier, character=character, source="pointbuy"
        )
        line = SheetEntry.objects.create(
            sheet=sheet,
            kind=SheetEntry.KIND_REP,
            reference="rep:rep-pack:hAGEplF9qrTYDJuF",
            entry=self.civicnet,
            payload={"name": "CivicNet"},
            source=SheetEntry.SOURCE_POINTBUY,
        )
        self.run_command("--apply")
        line.refresh_from_db()
        self.assertEqual(line.reference, "rep:rep-pack:hAGEplF9qrTYDJuF")
        self.assertEqual(line.entry_id, self.civicnet.pk)

    def test_the_import_will_adopt_the_merged_row_by_name(self):
        """The rule that keeps a re-import from recreating the duplicate (D88's machinery)."""
        self.assertIn("rep", MERGE_BY_NAME)
        self.run_command("--apply")
        self.civicnet.refresh_from_db()
        adopted = Ep2Entry.objects.get(
            design_pack=self.pack, category="rep", name__iexact="CivicNet"
        )
        self.assertEqual(adopted.pk, self.civicnet.pk)

    def test_running_it_twice_merges_nothing_the_second_time(self):
        self.run_command("--apply")
        text = self.run_command("--apply")
        self.assertIn("0 pair(s)", text)
        self.assertEqual(Ep2Entry.objects.filter(category="rep").count(), 1)
