"""The corpus lane's door (docs/ep2-content-import.md section 11).

The corpus is not in this repository and must not be: these pins build a small corpus in a temp
directory, in the corpus's own column names, and assert what section 11 promises -- the projection
is exact, the map is total and named, the door reports what it refused rather than failing on it, a
dry run writes nothing, a re-run updates in place, and what is imported is reachable by a reader.

D88 revised the map's *contents* (`docs/ep2-content-import.md` §16.2, §17): the seven words section 11
recorded as refused are mapped now, so the pins here assert the map's behaviour rather than which
words are in it, and the module that carries D88's own pins is `test_corpus_categories`.

The last pin is the one the lane exists for, and it is not the one section 11 first assumed: the
corpus's keys are slugs while a sheet's design references are MeshNet uids, so an import does not
make a design nameable on a sheet (section 10.1 says the join is by *name*, and nothing reads a
compendium entry by name). What it does reach is the readers that already ask the compendium by
category -- the sheet's morph options among them.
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
from spacemarches.services.character_sync_service import get_sheet_morph_choices
from spacemarches.services.design_pack_service import create_custom_design_pack
from spacemarches.services.ep2_corpus_service import (
    CATEGORY_MAP,
    REFUSED_CATEGORIES,
    mapped_category,
    project_file,
    read_corpus,
    refusal_reason,
)
from spacemarches.services.ep2_csv_service import CSV_COLUMNS, import_csv, import_rows, validate_rows
from spacemarches.services.sheet_entry_service import resolve_entry

User = get_user_model()

#: The corpus's shared block, checked against the real files on 2026-12-14: its first eleven columns
#: are `CSV_COLUMNS` exactly, and the rest are the corpus's own.
SHARED = (
    "key,name,category,pack,entry_type,ware_type,complexity,gear_points,description,reference,"
    "storyteller_only,long_description,source,page,editor_note"
)
#: The categories section 11 records, as the corpus declares them (one per file, fifteen files).
ACCEPTED = {"gear", "morph", "trait", "sleight", "skill"}


def corpus_file(path: Path, rows: list[str], *, extra: str = "polarity") -> Path:
    """One corpus file: the shared block, one category-specific column, and rows."""
    path.write_text("\n".join([SHARED + "," + extra, *rows]) + "\n", encoding="utf-8", newline="")
    return path


def row(key: str, name: str, category: str, **over: str) -> str:
    fields = {
        "pack": "physical-augmentations",
        "entry_type": category,
        "ware_type": "",
        "complexity": "minor",
        "gear_points": "1",
        "description": "Short text.",
        "reference": "EP2e p. 1",
        "storyteller_only": "no",
        "long_description": "Longer text.",
        "source": "EP2e",
        "page": "1",
        "editor_note": "",
    }
    fields.update(over)
    ordered = [key, name, category] + [fields[column] for column in SHARED.split(",")[3:]]
    return ",".join(ordered) + ",positive"


class CorpusProjectionTests(TestCase):
    """The projection and the map, with no database involved beyond the choices they read."""

    def test_the_projection_keeps_the_lanes_columns_and_carries_the_rest(self):
        """D88 revised this pin: the corpus's own columns are no longer dropped.

        Section 11 projected the lane's eleven and dropped whatever else the file carried, which is
        where a sub-strain's grants and a gear pack's contents were being lost (§16.2). They travel
        now, under one key, and the lane's eleven are still the row's own columns in its own order.
        """
        header = SHARED.split(",")
        rows = [dict(zip(header, row("grip-pads", "Grip Pads", "gear", entry_type="ware").split(",")))]
        projection = project_file(rows)

        self.assertEqual(projection.refused_total, 0)
        self.assertEqual([c for c in projection.rows[0] if not c.startswith("_")], list(CSV_COLUMNS))
        self.assertEqual(
            projection.rows[0]["_corpus_bin"],
            {"long_description": "Longer text.", "source": "EP2e", "page": "1"},
        )
        # The corpus's own word survives where the model's would lose what the row is.
        self.assertEqual(projection.rows[0]["entry_type"], "ware")
        self.assertEqual(projection.rows[0]["name"], "Grip Pads")

    def test_a_mapped_row_keeps_its_own_entry_type(self):
        header = SHARED.split(",")
        rows = [
            dict(zip(header, row("a-disorder", "A Disorder", "disorder").split(","))),
            dict(zip(header, row("a-pack", "A Ware Pack", "ware-package").split(","))),
        ]
        projection = project_file(rows)

        self.assertEqual([r["category"] for r in projection.rows], ["trait", "gear"])
        self.assertEqual([r["entry_type"] for r in projection.rows], ["disorder", "ware-package"])

    def test_the_map_is_total_over_the_fifteen_categories_the_corpus_declares(self):
        """The decision section 11 records, as D88 revised it: every word lands somewhere.

        Section 11's version of this pin asserted that seven of the fifteen words were refused, which
        section 16.2 withdrew -- they are core 2e content and the lane maps them now. What the pin is
        for is unchanged: the map is asserted as behaviour, and a word nobody has heard of is still
        refused at the door rather than passed through.
        """
        self.assertEqual(REFUSED_CATEGORIES, {})
        for category in sorted(ACCEPTED):
            self.assertEqual(mapped_category(category), category)
        for source, target in CATEGORY_MAP.items():
            self.assertEqual(mapped_category(source), target)
        # Anything the model does not have and this lane does not map is refused, not passed through.
        self.assertIsNone(mapped_category("a-category-from-the-future"))
        self.assertTrue(refusal_reason("a-category-from-the-future"))

    def test_a_word_with_no_mapping_is_counted_with_its_reason_rather_than_dropped(self):
        """D88 emptied the refusal list, so the arm to pin is the one for a word nobody knows."""
        header = SHARED.split(",")
        rows = [
            dict(zip(header, row("a-thing", "A Thing", "a-category-from-the-future").split(","))),
            dict(zip(header, row("grip-pads", "Grip Pads", "gear").split(","))),
        ]
        projection = project_file(rows)

        self.assertEqual([r["name"] for r in projection.rows], ["Grip Pads"])
        self.assertEqual(projection.refused, {"a-category-from-the-future": 1})
        self.assertIn("not a category", projection.reasons["a-category-from-the-future"])

    def test_the_corpus_reader_keeps_the_files_that_carry_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            corpus_file(directory / "ep2e_gear.csv", [row("grip-pads", "Grip Pads", "gear")])
            corpus_file(directory / "ep2e_empty.csv", [])
            corpus = read_corpus(directory)

            self.assertEqual(sorted(corpus), ["ep2e_gear.csv"])
            self.assertEqual(len(corpus["ep2e_gear.csv"]), 1)
            with self.assertRaises(ValueError):
                read_corpus(directory / "nowhere")


class CorpusDoorTests(TestCase):
    """The command on a corpus in a temp directory, and what it reaches."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="corpusowner", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="Corpus Test Pack", slug="corpus-test-pack")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def _corpus(self) -> Path:
        corpus_file(
            self.directory / "ep2e_gear.csv",
            [row("grip-pads", "Grip Pads", "gear", entry_type="ware", ware_type="BCH")],
        )
        corpus_file(
            self.directory / "ep2e_disorders.csv",
            [row("a-disorder", "A Disorder", "disorder")],
        )
        corpus_file(
            self.directory / "ep2e_backgrounds.csv",
            [row("a-background", "A Background", "background")],
        )
        return self.directory

    def _run(self, **over):
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            corpus=str(self._corpus()),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=out,
            **over,
        )
        return out.getvalue()

    def test_the_door_imports_every_file_including_the_words_it_used_to_refuse(self):
        output = self._run()

        names = set(Ep2Entry.objects.filter(design_pack=self.pack).values_list("name", flat=True))
        self.assertEqual(names, {"Grip Pads", "A Disorder", "A Background"})
        self.assertIn("0 refused by category", output)
        # D88: the background arrives as the skill pack the sheet already reads, not as nothing.
        background = Ep2Entry.objects.get(design_pack=self.pack, name="A Background")
        self.assertEqual(background.category, "skill_pack")
        self.assertEqual(background.system["skillPackType"], "background")

    def test_a_dry_run_writes_nothing(self):
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            corpus=str(self._corpus()),
            pack=self.pack.slug,
            user=self.owner.username,
            dry_run=True,
            stdout=out,
        )

        self.assertEqual(Ep2Entry.objects.filter(design_pack=self.pack).count(), 0)
        self.assertIn("Nothing was written", out.getvalue())
        self.assertIn("0 refused by category", out.getvalue())

    def test_a_dry_run_reports_the_split_the_import_makes(self):
        """D92.1 (2026-12-16): the report adopts identity at the point the apply does.

        The sub-strain here is the shape D92 created and D88 made possible: an entry the tree
        already has under an id the corpus's key cannot derive (`...:exovirusSubstrain:...`), which
        `adopt_existing_identity` is the only thing that recognises as the row being imported. Run
        before that adoption, the report counted the row by the id its key *would* have made -- an
        id no row carries -- and called it new, where the apply called it updated. On the run that
        landed D92 the same corpus read "5 new, 15 updated" from the dry run against the apply's
        "15 new, 5 updated". A report is an instrument, and it was answering a different question.
        """
        Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="ep-crb",
            entry_id=f"{self.pack.slug}:exovirusSubstrain:uid0",
            name="The Architect",
            entry_type="exovirusSubstrain",
            category="exovirus_substrain",
            system={"freeSleightOptions": {"uid0": "Enhanced Creativity"}},
        )
        corpus_file(
            self.directory / "ep2e_psi_substrains.csv",
            [row("the-architect", "The Architect", "psi-substrain")],
            extra="free_sleight_keys",
        )

        dry = self._run(dry_run=True)

        # `_corpus()` writes three files, all new; the sub-strain is the one row that updates.
        self.assertIn("3 new, 1 updated", dry)
        seeded = Ep2Entry.objects.get(design_pack=self.pack, name="The Architect")
        self.assertEqual(seeded.entry_id, f"{self.pack.slug}:exovirusSubstrain:uid0")
        # The report wrote nothing, so the corpus's grants are not on the row yet.
        self.assertNotIn("corpus", seeded.system)

        applied = self._run()

        self.assertIn("Imported 3 new, 1 updated", applied)
        self.assertEqual(Ep2Entry.objects.filter(design_pack=self.pack).count(), 4)

    def test_create_only_refuses_the_rows_the_apply_would_update(self):
        """The same adoption, and the promise `--create-only` makes in its own help text.

        The flag says "refuse rows whose key already exists instead of updating them". Asked before
        the adoption, it could not see that a name-matched row's entry exists, so it let the file
        through -- and the apply, which does adopt, updated the row `--create-only` had promised to
        refuse. Prepared wrong, refused wrong.
        """
        Ep2Entry.objects.create(
            design_pack=self.pack,
            entry_id=f"{self.pack.slug}:exovirusSubstrain:uid0",
            name="The Architect",
            category="exovirus_substrain",
            entry_type="exovirusSubstrain",
            system={},
        )
        corpus_file(
            self.directory / "ep2e_psi_substrains.csv",
            [row("the-architect", "The Architect", "psi-substrain")],
            extra="free_sleight_keys",
        )

        with self.assertRaises(CommandError):
            self._run(create_only=True)

        # The whole file is refused, so none of its three new rows were written either.
        self.assertEqual(Ep2Entry.objects.filter(design_pack=self.pack).count(), 1)

    def test_a_rerun_updates_in_place_rather_than_duplicating(self):
        self._run()
        after_first = Ep2Entry.objects.filter(design_pack=self.pack).count()
        self._run()

        self.assertEqual(Ep2Entry.objects.filter(design_pack=self.pack).count(), after_first)
        self.assertEqual(after_first, 3)

    def test_exactly_one_door_is_required(self):
        with self.assertRaises(CommandError):
            call_command("import_ep2_csv", pack=self.pack.slug, user=self.owner.username)
        with self.assertRaises(CommandError):
            call_command(
                "import_ep2_csv",
                file=str(self.directory / "ep2e_gear.csv"),
                corpus=str(self.directory),
                pack=self.pack.slug,
                user=self.owner.username,
            )

    def test_an_imported_key_resolves_for_the_id_the_lane_gives_it(self):
        """What the door imports answers to `<pack slug>:<corpus key>`, and to a uid built on it.

        Section 11 first read this promise as "a sheet line naming a corpus key resolves", and the
        shape of the id is why that is narrower than it sounds: the lane prefixes its pack's slug
        (`_prepare_row`), while a sheet's design references are MeshNet uids in MeshNet's own
        namespace -- so the two meet only where pack and key coincide, which for a shipped design
        they do not. What is exact is the promise asserted here.
        """
        self._run()

        entry = Ep2Entry.objects.get(design_pack=self.pack, name="Grip Pads")
        self.assertEqual(entry.entry_id, f"{self.pack.slug}:grip-pads")
        for reference in (entry.entry_id, f"gear:{entry.entry_id}"):
            resolved = resolve_entry(reference)
            self.assertIsNotNone(resolved)
            self.assertEqual(resolved.name, "Grip Pads")

    def test_an_imported_morph_reaches_the_sheets_morph_choices(self):
        """The user-visible payoff: the point-buy morph list asks the compendium by category."""
        corpus_file(
            self.directory / "ep2e_morphs.csv",
            [row("a-synth", "A Synth", "morph", entry_type="synthmorph")],
        )
        self._run()

        names = {choice["name"] for choice in get_sheet_morph_choices()}
        self.assertIn("A Synth", names)


class OneWriterTwoDoorsTests(TestCase):
    """`import_csv` is `import_rows` with the text parsed first -- asserted, not assumed."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="writerowner", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="Writer Pack", slug="writer-pack")

    def test_the_two_doors_agree_row_for_row(self):
        text = SHARED.split(",")[:11]
        header = ",".join(text)
        body = "grip-pads,Grip Pads,gear,physical-augmentations,ware,BCH,minor,1,Short text.,EP2e p. 1,no"
        csv_text = header + "\n" + body + "\n"

        file_result = import_csv(self.owner, self.pack, csv_text)
        rows = [dict(zip(text, body.split(",")))]
        prepared, errors = validate_rows(self.pack, rows)
        self.assertEqual(errors, [])
        self.assertEqual(file_result.rows, len(prepared))

        # The same rows through the rows door update in place rather than duplicating.
        again = import_rows(self.owner, self.pack, rows)
        self.assertEqual(again.created, 0)
        self.assertEqual(Ep2Entry.objects.filter(design_pack=self.pack).count(), 1)
