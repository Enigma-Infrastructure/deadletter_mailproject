"""A hand-written line, one at a time, and the lines it does not touch (D74 slice 1).

§63 is the brief. The pin this file exists for is
:meth:`HandLineTests.test_adding_a_line_leaves_every_other_row_alone`: it is the gap §59 recorded as
deliberately not built -- a writer that holds only part of a sheet -- and it fails against
`store_document`, which replaces every row.
"""

import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase

from spacemarches.models import Ep2Entry, GeneratedCharacter, Sheet, SheetEntry, SheetRevision
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_embed_service import (
    SheetNotEditable,
    SheetNotVisible,
    add_hand_line,
    change_hand_line,
    remove_hand_line,
)
from spacemarches.services.sheet_entry_service import (
    live_document_of,
    marker_of,
    resolve_entry,
    store_document,
)
from spacemarches.services.sheet_render_service import sheet_view
from spacemarches.test_sheet_entries import RICH

User = get_user_model()


def rows_of(sheet):
    """Every row of a sheet, as plain values: what a partial write must leave alone."""
    return list(
        SheetEntry.objects.filter(sheet=sheet)
        .order_by("id")
        .values("id", "kind", "reference", "payload", "points", "source", "provenance", "entry_id")
    )


class HandLineTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="hand-owner", password="pw-hand-line-12345")
        self.stranger = User.objects.create_user(
            username="hand-stranger", password="pw-hand-line-12345"
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)
        Ep2Entry.objects.create(
            entry_id="7O13YYJMcejRbw1T",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
        )
        store_document(self.character, RICH)
        self.sheet = Sheet.objects.get(character=self.character)

    def add(self, **kwargs):
        return add_hand_line(self.character, self.request, self.owner, **kwargs)

    def run_check(self):
        """The rows check's report and exit code, so a hand write can be held to D73's three faults."""
        out = io.StringIO()
        code = 0
        try:
            call_command("check_sheet_rows", stdout=out)
        except SystemExit as exit_code:
            code = exit_code.code
        return out.getvalue(), code

    def test_adding_a_line_leaves_every_other_row_alone(self):
        """The pin this slice exists for: a partial write touches one row, not the sheet's rows."""
        before = rows_of(self.sheet)
        line, changes = self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        after = rows_of(self.sheet)

        self.assertEqual(len(after), len(before) + 1)
        self.assertEqual([row for row in after if row["id"] != line.pk], before)
        self.assertEqual(line.source, SheetEntry.SOURCE_HAND_SUBMITTED)
        # The sheet's own source still names how the sheet came to be; only the line's arrived by hand.
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.source, SheetEntry.SOURCE_POINTBUY)
        self.assertTrue(changes)

    def test_the_marker_advances_once_and_both_spellings_agree(self):
        """A hand write is a state a timeline can point at, and D73's marker fault stays closed."""
        self.assertEqual(self.sheet.revision, 0)
        self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.revision, 1)
        self.assertEqual(marker_of(live_document_of(self.character)), 1)
        revision = SheetRevision.objects.get(character=self.character)
        self.assertEqual(revision.revision, 1)
        self.assertTrue(revision.changes)
        self.assertEqual(revision.saved_by, self.owner)

    def test_the_rows_check_reports_no_faults_after_a_hand_write(self):
        """D73's three faults are exactly the ways a hand write could be wrong."""
        self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        report, code = self.run_check()
        self.assertEqual(code, 0, report)
        self.assertIn("FAULTS: 0", report)

    def test_a_line_naming_nothing_is_a_custom_line_and_creates_no_entry(self):
        """A name a sheet carries is not a compendium entry: that is the promotion verb's business."""
        before = Ep2Entry.objects.count()
        line, _changes = self.add(
            kind=SheetEntry.KIND_TRAIT, payload={"name": "Keen ears"}, points=5
        )
        self.assertEqual(line.reference, "")
        self.assertIsNone(line.entry)
        # A number is part of what the line says, so it lives in the document's value beside the name.
        self.assertEqual(line.payload["name"], "Keen ears")
        self.assertEqual(line.points, 5)
        self.assertEqual(Ep2Entry.objects.count(), before)
        self.assertEqual(line.provenance["half"], "pointBuy")

    def test_a_reference_nothing_answers_to_is_kept_and_counted(self):
        """Q9: an unmatched reference stays sayable, and the check counts it."""
        line, _changes = self.add(
            kind=SheetEntry.KIND_SKILL, reference="activeSkill:ep-crb:nobody-home"
        )
        self.assertEqual(line.reference, "activeSkill:ep-crb:nobody-home")
        self.assertIsNone(line.entry)
        report, code = self.run_check()
        self.assertEqual(code, 0)
        self.assertIn("activeSkill:ep-crb:nobody-home: 1", report)

    def test_a_reference_and_points_together_keep_both(self):
        """The pair the page's lookup posts, and the pair slice one's tests missed.

        `add_hand_line(kind, reference, points)` used to write the points and drop the reference: the
        design's uid went into the document only when the line said nothing else, so a linked line with
        a cost came back unlinked. What the page's add button sends is exactly this pair.
        """
        line, _ = self.add(
            kind=SheetEntry.KIND_SKILL, reference="activeSkill:ep-crb:7O13YYJMcejRbw1T", points=40
        )
        self.assertEqual(line.points, 40)
        self.assertTrue(line.reference)
        self.assertIsNotNone(resolve_entry(line.reference))

    def test_a_reference_that_resolves_is_linked(self):
        """A link, not a spelling: the row the converter makes carries a reference that answers.

        Which spelling that is, is the converter's business rather than this writer's -- it reads a
        design's uid the way the sheets it converted spell one -- and `resolve_entry` is asked in the
        same breath, so what a hand-written line ends up holding is a reference the compendium answers.
        """
        line, _changes = self.add(
            kind=SheetEntry.KIND_SKILL, reference="activeSkill:ep-crb:7O13YYJMcejRbw1T"
        )
        self.assertIsNotNone(line.entry)
        self.assertIsNotNone(resolve_entry(line.reference))
        self.assertIn("7O13YYJMcejRbw1T", line.reference)

    def test_changing_a_line_touches_only_that_line(self):
        before = rows_of(self.sheet)
        line, _changes = self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        middle = rows_of(self.sheet)
        changed, changes = change_hand_line(
            self.character, self.request, self.owner, line.pk, fields={"points": 3}
        )
        after = rows_of(self.sheet)
        self.assertEqual(changed.points, 3)
        self.assertTrue(changes)
        self.assertEqual(
            [row for row in after if row["id"] != line.pk],
            [row for row in middle if row["id"] != line.pk],
        )
        self.assertEqual(len(before) + 1, len(after))

    def test_what_a_line_cannot_be_changed_in(self):
        line, _changes = self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        with self.assertRaises(ValueError):
            change_hand_line(
                self.character, self.request, self.owner, line.pk, fields={"source": "import"}
            )

    def test_removing_a_line_leaves_the_rest_alone(self):
        line, _changes = self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        keep, _changes = self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A spare"})
        before = rows_of(self.sheet)
        remove_hand_line(self.character, self.request, self.owner, line.pk)
        after = rows_of(self.sheet)
        self.assertEqual(after, [row for row in before if row["id"] != line.pk])
        self.assertIn(keep.pk, [row["id"] for row in after])

    def test_a_line_that_is_not_on_this_sheet_records_nothing(self):
        """The change and its revision are one transaction, so a refusal leaves no revision behind."""
        with self.assertRaises(SheetEntry.DoesNotExist):
            remove_hand_line(self.character, self.request, self.owner, 999999)
        self.assertEqual(SheetRevision.objects.count(), 0)

    def test_a_hand_written_line_is_visible_on_the_sheet(self):
        """The point of a line: somebody can see it.

        Every other pin in this file is about the record -- the merge, the marker, the round trip. This
        one is about the page, because a line that is stored correctly and never shown is a line nobody
        added. It is also the question slice two has to be able to answer before its button is worth
        drawing.
        """
        self.add(kind=SheetEntry.KIND_GEAR, payload={"name": "A hardsuit"})
        view = sheet_view(live_document_of(self.character))
        shown = [row for section in view["readouts"] for row in section["rows"]]
        self.assertTrue(
            any(
                "A hardsuit" in (row.get("name") or "") or "A hardsuit" in (row.get("placeholder") or "")
                for row in shown
            ),
            f"the sheet shows {[row.get('name') or row.get('placeholder') for row in shown]}",
        )
        # And the export carries it, because the export is the document the rows rebuild.
        document = live_document_of(self.character)
        self.assertIn("A hardsuit", str(document.get("pointBuy", {}).get("gear", [])))

    def test_a_stranger_is_refused_and_a_reader_who_is_not_the_owner_is_refused_differently(self):
        """404 for a sheet they may not see, 403 for one they may see and may not change."""
        with self.assertRaises(SheetNotVisible):
            add_hand_line(
                self.character,
                self.request,
                self.stranger,
                kind=SheetEntry.KIND_GEAR,
                payload={"name": "A hardsuit"},
            )
        # A sheet anyone may read is refused differently: they can see it and may not change it.
        self.character.public_view = True
        self.character.save(update_fields=["public_view"])
        with self.assertRaises(SheetNotEditable):
            add_hand_line(
                self.character,
                self.request,
                self.stranger,
                kind=SheetEntry.KIND_GEAR,
                payload={"name": "A hardsuit"},
            )
        self.assertEqual(SheetRevision.objects.count(), 0)
        self.assertEqual(SheetEntry.objects.filter(source=SheetEntry.SOURCE_HAND_SUBMITTED).count(), 0)
