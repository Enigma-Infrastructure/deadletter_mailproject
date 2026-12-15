"""The editor on the sheet's own page, and the lookup that fills it (D74 slice 2).

§65 is the brief. These are the eight things it promised to pin. The endpoints reach slice one's
writers and nothing else, so the pins here are mostly about *reach*: that a URL adds one row, that
changing points leaves the other rows alone, and that a stranger can neither post nor see the editor.
"""

import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from spacemarches.models import Ep2Entry, GeneratedCharacter, Sheet, SheetEntry
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_embed_service import sheet_lines
from spacemarches.services.sheet_entry_service import (
    live_document_of,
    resolve_entry,
    store_document,
)
from spacemarches.services.sheet_render_service import sheet_view
from spacemarches.test_sheet_entries import RICH

User = get_user_model()

EDITOR_HEADING = "Edit this sheet"


def rows_of(sheet):
    """Every row of a sheet, as plain values: what a page-driven change must leave alone."""
    return list(
        SheetEntry.objects.filter(sheet=sheet)
        .order_by("id")
        .values("id", "kind", "reference", "payload", "points", "source", "provenance", "entry_id")
    )


class SheetEditorTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="editor-owner", password="pw-editor-12345")
        self.stranger = User.objects.create_user(
            username="editor-stranger", password="pw-editor-12345"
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
        self.design = Ep2Entry.objects.create(
            entry_id="7O13YYJMcejRbw1T",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
            description="A quick and dirty splice",
        )
        store_document(self.character, RICH)
        self.sheet = Sheet.objects.get(character=self.character)
        self.dossier = self.character.dossier
        self.page = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )
        self.add_url = reverse(
            "spacemarches:dossier_sheet_line_add",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )

    def line_url(self, name, line_id):
        return reverse(
            f"spacemarches:dossier_sheet_line_{name}",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk, "line_id": line_id},
        )

    def add_line(self, **post):
        self.client.force_login(self.owner)
        return self.client.post(self.add_url, post)

    def run_check(self):
        """The rows check's report and exit code, so an endpoint can be held to D73's three faults."""
        out = io.StringIO()
        code = 0
        try:
            call_command("check_sheet_rows", stdout=out)
        except SystemExit as exit_code:
            code = exit_code.code
        return out.getvalue(), code

    # 1 -------------------------------------------------------------------------------------
    def test_the_editor_is_the_owners_and_a_stranger_cannot_reach_the_page(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.page), EDITOR_HEADING)

        # The page's own gate is visibility, which is narrower than ownership: a stranger does not
        # get a sheet with the editor hidden, they get no sheet. (A reader who may see the sheet and
        # not change it is refused by the writers with a 403 -- pinned in slice one.)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.page).status_code, 404)
        self.assertEqual(self.client.post(self.add_url, {"kind": "gear"}).status_code, 404)

    # 2 -------------------------------------------------------------------------------------
    def test_adding_a_line_through_the_endpoint_adds_one_row(self):
        before = rows_of(self.sheet)
        response = self.add_line(kind=SheetEntry.KIND_GEAR, name="A hardsuit", points="1000")
        self.assertEqual(response.status_code, 302)

        after = rows_of(self.sheet)
        self.assertEqual(len(after), len(before) + 1)
        added = [row for row in after if row["id"] not in {row["id"] for row in before}]
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["source"], SheetEntry.SOURCE_HAND_SUBMITTED)
        self.assertEqual(added[0]["points"], 1000)
        # The page it returns to lists it.
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.page), "A hardsuit")

    # 3 -------------------------------------------------------------------------------------
    def test_changing_points_through_the_endpoint_changes_that_line_only(self):
        self.add_line(kind=SheetEntry.KIND_GEAR, name="A hardsuit", points="1000")
        line = SheetEntry.objects.filter(sheet=self.sheet).order_by("-id").first()
        before = [row for row in rows_of(self.sheet) if row["id"] != line.pk]

        self.client.force_login(self.owner)
        response = self.client.post(self.line_url("points", line.pk), {"points": "250"})
        self.assertEqual(response.status_code, 302)

        line.refresh_from_db()
        self.assertEqual(line.points, 250)
        self.assertEqual([row for row in rows_of(self.sheet) if row["id"] != line.pk], before)

    # 4 -------------------------------------------------------------------------------------
    def test_removing_a_line_through_the_endpoint_removes_that_line_only(self):
        self.add_line(kind=SheetEntry.KIND_GEAR, name="A hardsuit", points="1000")
        line = SheetEntry.objects.filter(sheet=self.sheet).order_by("-id").first()
        before = [row for row in rows_of(self.sheet) if row["id"] != line.pk]

        self.client.force_login(self.owner)
        response = self.client.post(self.line_url("remove", line.pk))
        self.assertEqual(response.status_code, 302)

        self.assertFalse(SheetEntry.objects.filter(pk=line.pk).exists())
        self.assertEqual(rows_of(self.sheet), before)

    # 5 -------------------------------------------------------------------------------------
    def test_a_design_picked_from_the_lookup_arrives_as_a_link(self):
        self.add_line(
            kind=SheetEntry.KIND_SKILL, reference=self.design.entry_id, points="40"
        )
        line = SheetEntry.objects.filter(sheet=self.sheet).order_by("-id").first()
        # A hand line writes the reference, in the compendium's own spelling, and does not attach the
        # entry itself: the link is the resolver's on read (D72's one resolver), so this pins the
        # resolution rather than a foreign key the writer never had to fill.
        self.assertEqual(line.reference, self.design.entry_id)
        self.assertEqual(resolve_entry(line.reference), self.design)
        # The link is real: the sheet's own document names the design.
        document = live_document_of(self.character)
        self.assertIn("Fray", str(document))

    # 6 -------------------------------------------------------------------------------------
    def test_the_lookup_finds_by_name_by_pack_and_by_words(self):
        self.client.force_login(self.owner)
        for query in ("Fray", "ep-crb", "splice"):
            with self.subTest(query=query):
                response = self.client.get(self.page, {"q": query})
                self.assertContains(response, "Fray")
                self.assertContains(response, self.design.entry_id)

    def test_the_lookup_creates_nothing(self):
        """Looking is looking: episodes of searching leave the compendium and the sheet alone."""
        before = Ep2Entry.objects.count()
        rows = rows_of(self.sheet)
        self.client.force_login(self.owner)
        self.client.get(self.page, {"q": "Fray"})
        self.assertEqual(Ep2Entry.objects.count(), before)
        self.assertEqual(rows_of(self.sheet), rows)

    # 7 -------------------------------------------------------------------------------------
    def test_a_stranger_cannot_post_and_is_refused(self):
        before = rows_of(self.sheet)
        self.client.force_login(self.stranger)
        response = self.client.post(self.add_url, {"kind": SheetEntry.KIND_GEAR, "name": "Nope"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(rows_of(self.sheet), before)

    # 8 -------------------------------------------------------------------------------------
    def test_the_rows_check_stays_green_through_the_page(self):
        self.add_line(kind=SheetEntry.KIND_GEAR, name="A hardsuit", points="1000")
        line = SheetEntry.objects.filter(sheet=self.sheet).order_by("-id").first()
        self.client.force_login(self.owner)
        self.client.post(self.line_url("points", line.pk), {"points": "250"})
        self.client.post(
            self.add_url, {"kind": SheetEntry.KIND_SKILL, "reference": self.design.entry_id}
        )
        report, code = self.run_check()
        self.assertEqual(code, 0, report)
        self.client.force_login(self.owner)
        self.client.post(self.line_url("remove", line.pk))
        report, code = self.run_check()
        self.assertEqual(code, 0, report)

    def test_the_editor_does_not_ask_the_compendium_once_per_line(self):
        """AGENTS.md §5 rule 29: the line list's cost must not grow with the number of lines."""
        with CaptureQueriesContext(connection) as one:
            before = sheet_lines(self.character)
        for index in range(5):
            SheetEntry.objects.create(
                sheet=self.sheet,
                kind=SheetEntry.KIND_SKILL,
                reference=f"activeSkill:ep-crb:hand{index}",
                payload={"name": f"Hand {index}"},
                source=SheetEntry.SOURCE_HAND_SUBMITTED,
            )
        with CaptureQueriesContext(connection) as many:
            lines = sheet_lines(self.character)
        self.assertEqual(len(lines), len(before) + 5)
        self.assertGreater(len(one), 0)
        self.assertEqual(len(many), len(one))

    def test_the_sheet_still_renders_after_a_hand_change(self):
        """The page's own view is the authority a reader sees; a hand line has to reach it."""
        self.add_line(kind=SheetEntry.KIND_GEAR, name="A hardsuit", points="1000")
        view = sheet_view(live_document_of(self.character))
        self.assertTrue(view["has_document"])
        self.assertIn("A hardsuit", str(view))
