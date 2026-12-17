"""D94: an erratum is a new revision of the row. Brief §112.6, and §19 in the content lane.

Ari, verbatim: *"Anyone who may edit the sheet"* and *"A new revision of the row."*

So an erratum does **not** edit a line: it appends a **version** of it, the sheet reads the newest,
and the version before it stays readable. It is a step on the sheet's rail like any other change to
the record -- which is the shape Ari asked for when he called errata a timeline step.

The pins ask surfaces: the document the sheet reads, the editor's line list, the sheet's rail, and
the door itself (who may write one, and what is refused).
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from spacemarches.models import (
    GeneratedCharacter,
    Sheet,
    SheetEntry,
    SheetEntryRevision,
    SheetRevision,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_embed_service import (
    SheetNotEditable,
    SheetNotVisible,
    append_erratum,
    may_erratum,
    sheet_lines,
)
from spacemarches.services.sheet_entry_service import live_document_of

User = get_user_model()


def make_character(owner, name, *, public=False):
    character = GeneratedCharacter.objects.create(
        user=owner,
        character_name=name,
        source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
        raw_data={"pointBuy": {"name": "i_Erratum"}},
        status=GeneratedCharacter.STATUS_COMPLETED,
        public_view=public,
    )
    ensure_dossier_for_character(character)
    sheet = Sheet.objects.create(
        dossier=character.dossier, character=character, source="pointbuy"
    )
    line = SheetEntry.objects.create(
        sheet=sheet,
        kind=SheetEntry.KIND_GEAR,
        reference="ep-crb:ware:glove",
        payload={"name": "Glove", "points": 3},
        points=3,
        source=SheetEntry.SOURCE_HAND_SUBMITTED,
    )
    return character, sheet, line


class TheErratumDoor(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="errata-owner", password="pw-errata-12345")
        self.stranger = User.objects.create_user(
            username="errata-stranger", password="pw-errata-12345"
        )
        self.storyteller = User.objects.create_user(username="errata-st", password="pw-errata-12345")
        self.storyteller.is_st = True
        self.storyteller.save(update_fields=["is_st"])
        self.character, self.sheet, self.line = make_character(self.owner, "Erratum Probe", public=True)
        self.request = RequestFactory().post("/")

    def test_the_owner_may_correct(self):
        self.assertTrue(may_erratum(self.character, self.request, self.owner))

    def test_the_play_layer_may_correct(self):
        """"Anyone who may edit the sheet" -- and an erratum corrects published content, which is
        the play layer's business (the official-pack door, D90)."""
        self.assertTrue(may_erratum(self.character, self.request, self.storyteller))

    def test_a_stranger_may_not_correct(self):
        self.assertFalse(may_erratum(self.character, self.request, self.stranger))

    def test_a_stranger_is_refused_with_the_writers_own_refusal(self):
        with self.assertRaises(SheetNotEditable):
            append_erratum(
                self.character,
                self.request,
                self.stranger,
                self.line.pk,
                fields={"points": 9},
                note="not yours",
            )
        self.assertEqual(SheetEntryRevision.objects.count(), 0)

    def test_a_private_sheet_is_not_even_reached(self):
        """A sheet the viewer may not see is a 404 before it is a 403."""
        private, _sheet, private_line = make_character(self.owner, "Private Probe", public=False)
        with self.assertRaises(SheetNotVisible):
            append_erratum(
                private, self.request, self.stranger, private_line.pk, fields={"points": 9}
            )

    def test_a_line_that_is_not_on_this_sheet_is_refused(self):
        other, _other_sheet, other_line = make_character(self.owner, "Other Probe", public=True)
        with self.assertRaises(SheetEntry.DoesNotExist):
            append_erratum(
                self.character, self.request, self.owner, other_line.pk, fields={"points": 4}
            )


class TheErratumItself(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="erratum-owner2", password="pw-errata-12345")
        self.character, self.sheet, self.line = make_character(self.owner, "Erratum Probe", public=True)
        self.request = RequestFactory().post("/")

    def test_the_sheet_reads_the_newest_version(self):
        append_erratum(self.character, self.request, self.owner, self.line.pk, fields={"points": 7})
        document = live_document_of(self.character)
        values = list(document.get("pointBuy", {}).get("gear", {}).values())
        self.assertTrue(values, "the sheet lost the line")
        self.assertTrue(
            any(str(v.get("points")) == "7" for v in values), f"the sheet still reads {values}"
        )

    def test_the_version_before_it_stays_readable(self):
        append_erratum(
            self.character, self.request, self.owner, self.line.pk, fields={"points": 7}, note="the book says 7"
        )
        revision = SheetEntryRevision.objects.get(entry=self.line)
        self.assertEqual(revision.version, 1)
        # The number moves in the payload too, because the document holds it there -- so the sheet
        # reads the correction and the line still says what it was imported as.
        self.assertEqual(revision.snapshot["points"], 7)
        self.assertEqual(revision.snapshot["payload"]["points"], 7)
        self.assertEqual(revision.note, "the book says 7")
        self.assertEqual(revision.author, self.owner)
        self.line.refresh_from_db()
        self.assertEqual(self.line.points, 3)
        self.assertEqual(self.line.payload["points"], 3)

    def test_a_second_correction_is_a_second_version(self):
        append_erratum(self.character, self.request, self.owner, self.line.pk, fields={"points": 7})
        append_erratum(self.character, self.request, self.owner, self.line.pk, fields={"points": 9})
        self.assertEqual(
            sorted(SheetEntryRevision.objects.values_list("version", flat=True)), [1, 2]
        )
        line = sheet_lines(self.character)[0]
        self.assertEqual(line["points"], 9)
        self.assertEqual(line["version"], 2)

    def test_the_editor_says_the_line_was_revised(self):
        append_erratum(
            self.character, self.request, self.owner, self.line.pk, fields={"points": 7}, note="the book says 7"
        )
        line = sheet_lines(self.character)[0]
        self.assertTrue(line["revised"])
        self.assertEqual(line["version"], 1)
        self.assertEqual(line["erratum_note"], "the book says 7")
        self.assertEqual(line["erratum_changes"], ["payload", "points"])

    def test_the_correction_is_a_step_on_the_sheets_rail(self):
        """The timeline shape: the change is recorded as a state like any other."""
        append_erratum(self.character, self.request, self.owner, self.line.pk, fields={"points": 7})
        revisions = SheetRevision.objects.filter(character=self.character)
        self.assertGreaterEqual(revisions.count(), 1)
        self.assertTrue(revisions.order_by("-id").first().changes)

    def test_a_correction_that_changes_nothing_is_refused(self):
        with self.assertRaises(ValueError):
            append_erratum(self.character, self.request, self.owner, self.line.pk, fields={"points": 3})
        self.assertEqual(SheetEntryRevision.objects.count(), 0)

    def test_a_correction_of_a_field_a_line_has_no_such_field_is_refused(self):
        with self.assertRaises(ValueError):
            append_erratum(
                self.character, self.request, self.owner, self.line.pk, fields={"source": "import"}
            )
