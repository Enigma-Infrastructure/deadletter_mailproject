"""The corpus measurement: what it reports, and that it reports only.

``measure_corpus_coverage`` is the corpus lane's first step, and the thing that makes it safe to run
against a foreign corpus is that it cannot write: it reads the CSVs, the designs and the shipped
fixture, and prints. These pins hold that -- the counting, the case folding, the refusal arithmetic,
and the row count of every table it could have touched.
"""

import io
import tempfile
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase

from spacemarches.models import DesignPack, Ep2Entry


def write_csv(directory, name, rows):
    """Write a corpus file with the columns the measurement reads."""
    lines = ["key,name,category,pack,entry_type"]
    lines += [",".join(row) for row in rows]
    (Path(directory) / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


class CorpusMeasurementTests(TestCase):
    def run_measurement(self, corpus_dir):
        out = io.StringIO()
        call_command("measure_corpus_coverage", corpus=str(corpus_dir), stdout=out)
        return out.getvalue()

    def test_it_reports_coverage_and_writes_nothing(self):
        """The whole point of running this against someone else's corpus first."""
        # The tables are read before and after rather than asserted empty: this database is seeded
        # by migrations, so the claim worth pinning is that the measurement moved nothing.
        before = (Ep2Entry.objects.count(), DesignPack.objects.count())
        with tempfile.TemporaryDirectory() as tmp:
            # `boat` lowercased: a design the vendored packs offer is named `Boat`, so this pins the
            # casefolded join as well as the count.
            write_csv(tmp, "gear.csv", [("a", "boat", "gear", "p1", "item")])
            report = self.run_measurement(tmp)
        self.assertIn("CORPUS FILES: 1 files, 1 rows", report)
        self.assertIn("DESIGN COVERAGE, by name, of 840 designs: corpus 1 (0%)", report)
        self.assertIn("ROWS REFUSED BY CATEGORY_CHOICES: 0 of 1", report)
        self.assertEqual((Ep2Entry.objects.count(), DesignPack.objects.count()), before)

    def test_a_category_the_model_refuses_is_counted_rather_than_stored(self):
        before = Ep2Entry.objects.count()
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(
                tmp,
                "lifepath.csv",
                [
                    ("a", "Belter", "background", "p1", "background"),
                    ("b", "Scum", "background", "p1", "background"),
                ],
            )
            write_csv(tmp, "gear.csv", [("c", "boat", "gear", "p1", "item")])
            report = self.run_measurement(tmp)
        self.assertIn("ROWS REFUSED BY CATEGORY_CHOICES: 2 of 3", report)
        self.assertIn("REFUSES", report)
        self.assertEqual(Ep2Entry.objects.count(), before)

    def test_a_file_that_mixes_categories_is_reported_as_mixed(self):
        """One category per file is the corpus's shape, not a promise this command assumes."""
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(
                tmp,
                "mixed.csv",
                [
                    ("a", "boat", "gear", "p1", "item"),
                    ("b", "Belter", "background", "p1", "background"),
                ],
            )
            report = self.run_measurement(tmp)
        self.assertIn("MIXED -- partly refused", report)
        self.assertIn("ROWS REFUSED BY CATEGORY_CHOICES: 1 of 2", report)

    def test_the_named_collections_are_reported_with_their_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(tmp, "psi.csv", [("a", "Sly", "psi-substrain", "p1", "psi-substrain")])
            report = self.run_measurement(tmp)
        # subStrains has exactly one candidate source, and the model refuses its category -- which is
        # the finding, so it belongs in the report rather than in a footnote.
        self.assertIn("subStrains", report)
        self.assertIn("psi.csv (1 rows, REFUSED)", report)

    def test_a_missing_corpus_directory_is_refused(self):
        with self.assertRaises(CommandError):
            call_command(
                "measure_corpus_coverage",
                corpus=str(Path(tempfile.gettempdir()) / "no-such-corpus-dir"),
                stdout=io.StringIO(),
            )

    def test_a_directory_with_no_corpus_csvs_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "notes.txt").write_text("nothing to measure\n", encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("measure_corpus_coverage", corpus=tmp, stdout=io.StringIO())
