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
        self.assertIn("ROWS THE LANE REFUSES: 0 of 1", report)
        self.assertEqual((Ep2Entry.objects.count(), DesignPack.objects.count()), before)

    def test_a_word_the_lane_maps_is_accepted_rather_than_refused(self):
        """D88 inverted this pin, and the inversion is the finding of §16.2.

        It asserted that `background` was counted as refused. The lane has mapped that word onto
        `skill_pack` since D76, so what the instrument was reporting was its own question -- it asked
        `Ep2Entry.CATEGORY_CHOICES` -- and two rows the tree can take were read as a gap.
        """
        before = Ep2Entry.objects.count()
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(
                tmp,
                "backgrounds.csv",
                [
                    ("a", "Belter", "background", "p1", "background"),
                    ("b", "Scum", "background", "p1", "background"),
                ],
            )
            write_csv(tmp, "gear.csv", [("c", "boat", "gear", "p1", "item")])
            report = self.run_measurement(tmp)
        self.assertIn("ROWS THE LANE REFUSES: 0 of 3", report)
        self.assertIn("category=background", report)
        self.assertIn("accepts", report)
        self.assertEqual(Ep2Entry.objects.count(), before)

    def test_a_word_nobody_has_is_still_counted_as_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(
                tmp,
                "future.csv",
                [
                    ("a", "Thing", "a-category-from-the-future", "p1", "thing"),
                    ("c", "boat", "gear", "p1", "item"),
                ],
            )
            report = self.run_measurement(tmp)
        self.assertIn("ROWS THE LANE REFUSES: 1 of 2", report)
        self.assertIn("REFUSES", report)

    def test_a_file_that_mixes_categories_is_reported_as_mixed(self):
        """One category per file is the corpus's shape, not a promise this command assumes."""
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(
                tmp,
                "mixed.csv",
                [
                    ("a", "boat", "gear", "p1", "item"),
                    ("b", "Thing", "a-category-from-the-future", "p1", "thing"),
                ],
            )
            report = self.run_measurement(tmp)
        self.assertIn("MIXED -- partly refused", report)
        self.assertIn("ROWS THE LANE REFUSES: 1 of 2", report)

    def test_the_named_collections_are_reported_with_their_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_csv(tmp, "psi.csv", [("a", "Sly", "psi-substrain", "p1", "psi-substrain")])
            report = self.run_measurement(tmp)
        # D88 (§16.2): subStrains' one candidate source is a file the lane can take now. Before, the
        # verdict read REFUSED, which is why the collection was read as having no source at all.
        self.assertIn("subStrains", report)
        self.assertIn("psi.csv (1 rows, accepted)", report)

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
