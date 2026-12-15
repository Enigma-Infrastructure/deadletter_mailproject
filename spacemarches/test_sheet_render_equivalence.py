"""The equivalence pin the D72 brief asked for: the renderer cannot tell the rows from the document.

§54.12 item 3 said to write this first, because it is what makes re-pointing the renderer's input a
substitution rather than a rewrite. The re-pointing turned out not to be needed at all (§62), and the
pin is still the thing that makes the *live* path safe. That path is a document rebuilt from the rows
-- `render_sheet(component_document(live_document_of(character)))`, `views.py:1913` -- so this is the
statement that a reader of a converted sheet sees what the document would have shown one, without the
renderer ever having to know which of the two it was handed.

What it is *not*: a claim that the rebuilt document equals the frozen `raw_data`. They differ by design
(D73's check is built around that), and the difference is the insurance copy working.
"""

from django.test import SimpleTestCase

from spacemarches.models import SheetEntry
from spacemarches.services.sheet_entry_service import document_to_rows, rows_to_document
from spacemarches.services.sheet_render_service import sheet_view
from spacemarches.test_sheet_entries import LINES_ONLY, RICH

#: Both halves at once, with a lifepath half that carries a sheet of its own and history beside it.
LIFEPATH = {
    "pointBuy": {"aptitudes": {"cog": 10}},
    "lifePath": {
        "sheet": {"morphs": {"morph:ep-crb:shell": {"name": "A shell"}}},
        "history": [{"step": 4, "table": "background", "roll": 7}],
    },
}

#: (what it is, the document, the method that hands it over). The source is included so the sub-tests
#: name the route as well as the shape; `test_..._does_not_depend_on_which_method` is what holds the
#: principle that it must not matter.
DOCUMENTS = (
    ("a rich point-buy export", RICH, SheetEntry.SOURCE_POINTBUY),
    ("a document that is nothing but lines", LINES_ONLY, SheetEntry.SOURCE_POINTBUY),
    ("a lifepath document with its point-buy half", LIFEPATH, SheetEntry.SOURCE_LIFEPATH),
    ("nothing at all", {}, SheetEntry.SOURCE_POINTBUY),
    ("a bare point-buy half", {"pointBuy": {}}, SheetEntry.SOURCE_POINTBUY),
    ("a marker the document carries about itself", {"pointBuy": {"aptitudes": {"cog": 10}}, "revision": 7}, SheetEntry.SOURCE_POINTBUY),
    ("a line nothing can read", {"pointBuy": {"skills": {"Athletics": ["not", "a", "shape"]}}}, SheetEntry.SOURCE_POINTBUY),
    ("a half that is not a mapping", {"pointBuy": ["not", "a", "mapping"]}, SheetEntry.SOURCE_POINTBUY),
)


class RenderEquivalenceTests(SimpleTestCase):
    def test_the_renderer_cannot_tell_the_rows_from_the_document(self):
        """The substitution's contract, document by document.

        This is stronger than the converter's own losslessness pins: it also holds the *renderer's*
        reading of the rebuilt shape -- the wrapper keys, the fallback chains, which key family names
        a design, and the order rows come back in.
        """
        for name, document, source in DOCUMENTS:
            with self.subTest(document=name):
                rebuilt = rows_to_document(document_to_rows(document, source=source))
                self.assertEqual(sheet_view(rebuilt), sheet_view(document))

    def test_what_a_reader_sees_does_not_depend_on_which_method_handed_the_document_over(self):
        """`source` is a box fact: it stamps rows and it never reaches the page (D72)."""
        two_routes = (SheetEntry.SOURCE_POINTBUY, SheetEntry.SOURCE_HAND_SUBMITTED)
        for name, document, _source in DOCUMENTS:
            with self.subTest(document=name):
                renders = [
                    sheet_view(rows_to_document(document_to_rows(document, source=source)))
                    for source in two_routes
                ]
                self.assertEqual(renders[0], renders[1])

    def test_the_round_trip_keeps_the_marker_the_document_carries(self):
        """The revision page reads `document["revision"]` off a stored snapshot, so a rebuild keeps it."""
        document = {"pointBuy": {"aptitudes": {"cog": 10}}, "revision": 7}
        rebuilt = rows_to_document(document_to_rows(document, source=SheetEntry.SOURCE_POINTBUY))
        self.assertEqual(rebuilt["revision"], 7)
        self.assertEqual(sheet_view(rebuilt), sheet_view(document))
