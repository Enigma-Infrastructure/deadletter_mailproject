"""Moving rows between categories by a rule (D88).

Ari chose a management command over a data migration (`docs/ep2-content-import.md` §17.5.3): the
content this project carries has always been written by commands, and a rule that runs where the
seeding runs is the same rule on the dev box and on production.

What the pins hold: nothing is written without `--apply`; the filter is what decides, so the rows that
merely share a category stay where they are; and a row moved first is the row the corpus import then
merges onto, which is the order the command's own help names.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import create_custom_design_pack

User = get_user_model()

SHARED = (
    "key,name,category,pack,entry_type,ware_type,complexity,gear_points,description,reference,"
    "storyteller_only,long_description,source,page,editor_note"
)


class ReclassifyTests(TestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="mover", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="Move Pack", slug="move-pack")
        # The five the vendored packs wrote, and the five a different feeder wrote in the same
        # category: only the first five are the rule's business.
        self.vendored = [
            Ep2Entry.objects.create(
                design_pack=self.pack,
                source="meshnet",
                pack="ep-crb",
                entry_id=f"ep-crb:exovirusSubstrain:{index}",
                name=name,
                entry_type="exovirusSubstrain",
                category="special",
                is_custom=False,
            )
            for index, name in enumerate(
                ("The Architect", "The Beast", "The Haunter", "The Stranger", "The Xenomorph")
            )
        ]
        self.other = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="bubz-ep2e",
            pack="psi-sub-strains",
            entry_id="psi-sub-strains:architect",
            name="Architect",
            entry_type="psi",
            category="special",
            is_custom=False,
        )

    def _run(self, **over):
        out = io.StringIO()
        options = {"source": "special", "target": "exovirus_substrain", "entry_type": "exovirusSubstrain"}
        options.update(over)
        call_command("reclassify_ep2_entries", stdout=out, **options)
        return out.getvalue()

    def test_a_report_names_the_rows_and_writes_nothing(self):
        output = self._run()

        self.assertIn("The Architect", output)
        self.assertIn("5 row(s) would move", output)
        self.assertIn("1 would stay", output)
        self.assertIn("Nothing was written", output)
        self.assertEqual(Ep2Entry.objects.filter(category="exovirus_substrain").count(), 0)
        self.assertEqual(Ep2Entry.objects.filter(category="special").count(), 6)

    def test_apply_moves_the_rows_the_rule_names_and_leaves_the_others(self):
        output = self._run(apply=True)

        self.assertEqual(Ep2Entry.objects.filter(category="exovirus_substrain").count(), 5)
        moved = Ep2Entry.objects.get(name="The Architect")
        self.assertEqual(moved.category, "exovirus_substrain")
        self.assertEqual(moved.entry_id, "ep-crb:exovirusSubstrain:0")  # identity untouched
        # The other feeder's row shares the category, not the entry_type: it stays where it is.
        self.assertEqual(Ep2Entry.objects.get(pk=self.other.pk).category, "special")
        self.assertIn("Moved 5 row(s)", output)

    def test_a_category_the_model_does_not_have_is_refused(self):
        with self.assertRaises(CommandError):
            self._run(target="not-a-category")

    def test_moving_a_category_onto_itself_is_refused(self):
        with self.assertRaises(CommandError):
            call_command(
                "reclassify_ep2_entries",
                stdout=io.StringIO(),
                source="special",
                target="special",
            )


class MoveThenImportTests(TestCase):
    """The order the command's help states: a row moved first is the row the import merges onto."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="mover2", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="Order Pack", slug="order-pack")
        self.existing = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="ep-crb",
            entry_id="ep-crb:exovirusSubstrain:arch",
            name="The Architect",
            entry_type="exovirusSubstrain",
            category="special",
            is_custom=False,
        )
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def test_the_corpus_merges_onto_the_row_the_move_just_made(self):
        call_command(
            "reclassify_ep2_entries",
            apply=True,
            stdout=io.StringIO(),
            source="special",
            target="exovirus_substrain",
            entry_type="exovirusSubstrain",
        )
        line = ",".join(
            [
                "architect",
                "The Architect",
                "psi-substrain",
                "corpus-word",
                "psi-substrain",
                "",
                "",
                "",
                "",
                "EP2e p. 126",
                "no",
                "Longer text.",
                "ep2e-core",
                "126",
                "",
                "psychic-stab",
            ]
        )
        (self.directory / "ep2e_psi_substrains.csv").write_text(
            SHARED + ",free_sleight_keys\n" + line + "\n", encoding="utf-8", newline=""
        )
        call_command(
            "import_ep2_csv",
            corpus=str(self.directory),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=io.StringIO(),
        )

        rows = Ep2Entry.objects.filter(category="exovirus_substrain")
        self.assertEqual(rows.count(), 1)  # merged, not duplicated
        self.assertEqual(rows.get().entry_id, "ep-crb:exovirusSubstrain:arch")
        self.assertEqual(rows.get().system["corpus"]["free_sleight_keys"], "psychic-stab")
