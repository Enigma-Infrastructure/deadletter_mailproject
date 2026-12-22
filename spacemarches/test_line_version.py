"""D115.1: a line records the version of the entry it copied. Brief section 139.

Ari, 2026-12-22: *"We should do a foundry-like system, where adding to a sheet adds the current
'active' instance. Thus it will pull the most recent errata, but will not override old sheets."*

The measurement that shaped this (section 139.2): of 540 linked lines, **0** carried text in their
payload -- every linked line held a design reference, and the 206 text-carrying payloads were all
unlinked hand lines. So a version column alone would have compared nothing, and the copy is what makes
the rule real: a new line takes the entry's **name**, and the version it took is recorded beside it.

The pins ask the **line** and the **page**, not the service's bookkeeping. Two of them are the ones
that could quietly go wrong: an edit must not re-take the copy (editing a line is not re-issuing it),
and a version that moved only a field the sheet does not show must not report the line as behind --
otherwise every sheet in the app grows a marker for a description nobody displays.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import (
    Ep2Entry,
    GeneratedCharacter,
    SheetEntry,
    SheetRevision,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.entry_version_service import (
    NAME_COPY_KEY,
    name_behind,
    name_copy,
    revise_entry,
    stamp_for,
)
from spacemarches.services.sheet_embed_service import (
    add_hand_line,
    change_hand_line,
    save_sheet_document,
    sheet_lines,
    upgrade_line,
)
from spacemarches.services.sheet_entry_service import ROW_FIELDS, live_document_of

User = get_user_model()


class LineVersionTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="line-owner", password="pw-line-ver-12345")
        self.stranger = User.objects.create_user(
            username="line-stranger", password="pw-line-ver-12345"
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Version Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Version"}},
            summary={"character_name": "Version Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            # Published, so the door pins below ask the **door** rather than the visibility rule: a
            # private sheet answers 404 before anyone is asked whether they may edit it.
            public_view=True,
        )
        ensure_dossier_for_character(self.character)
        self.entry = Ep2Entry.objects.create(
            entry_id="version-pack:actioneer",
            name="Actioneer",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="version-pack",
        )

    # -- the copy and the stamp -------------------------------------------------------------------

    def add(self, **kwargs):
        return add_hand_line(self.character, self.request, self.owner, **kwargs)[0]

    def test_a_new_line_takes_the_entrys_name_and_records_the_version(self):
        """The foundry rule: adding to a sheet adds the current instance, and says which one."""
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "Actioneer")
        self.assertEqual(line.entry_version, 0)
        self.assertEqual(line.entry_id, self.entry.pk)

    def test_a_line_added_after_an_erratum_takes_the_newer_name(self):
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "Actioneer II")
        self.assertEqual(line.entry_version, 1)

    def test_a_line_that_names_nothing_records_no_version(self):
        """A custom line has no entry to copy from, and says so rather than guessing one."""
        line = self.add(kind=SheetEntry.KIND_SKILL, payload={"name": "My Own Trick"})
        self.assertEqual(line.entry_version, 0)
        self.assertIsNone(line.entry_id)
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "My Own Trick")

    def test_an_edit_leaves_the_copy_and_the_version_alone(self):
        """Editing a line is not re-issuing it: only the opt-in upgrade moves them."""
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        self.assertEqual(line.entry_version, 1)
        revise_entry(self.entry, fields={"name": "Actioneer III"}, note="and again")

        change_hand_line(
            self.character, self.request, self.owner, line.pk, fields={"points": 12}
        )
        line.refresh_from_db()
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "Actioneer II")
        self.assertEqual(line.entry_version, 1)
        self.assertEqual(line.points, 12)

    def test_an_upgrade_moves_the_line_to_the_entrys_active_version(self):
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")

        upgrade_line(self.character, self.request, self.owner, line.pk)
        line.refresh_from_db()
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "Actioneer II")
        self.assertEqual(line.entry_version, 1)

    def test_a_line_that_names_no_entry_has_nothing_to_upgrade_from(self):
        line = self.add(kind=SheetEntry.KIND_SKILL, payload={"name": "My Own Trick"})
        with self.assertRaisesMessage(ValueError, "no compendium entry"):
            upgrade_line(self.character, self.request, self.owner, line.pk)

    # -- the marker --------------------------------------------------------------------------------

    def test_a_rename_marks_a_line_behind_with_the_entrys_own_name(self):
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")

        shown = {row["id"]: row for row in sheet_lines(self.character)}[line.pk]
        self.assertEqual(shown["behind"]["line_name"], "Actioneer")
        self.assertEqual(shown["behind"]["entry_name"], "Actioneer II")
        self.assertEqual(shown["behind"]["entry_version"], 1)

    def test_a_description_only_erratum_does_not_mark_a_line_behind(self):
        """A version that moves a field no sheet shows is a version the line does not need."""
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"description": "<p>Corrected.</p>"}, note="prose only")

        shown = {row["id"]: row for row in sheet_lines(self.character)}[line.pk]
        self.assertIsNone(shown["behind"])

    def test_an_upgraded_line_is_no_longer_behind(self):
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        upgrade_line(self.character, self.request, self.owner, line.pk)

        shown = {row["id"]: row for row in sheet_lines(self.character)}[line.pk]
        self.assertIsNone(shown["behind"])
        self.assertEqual(shown["entry_version"], 1)

    def test_the_copy_survives_a_builder_save_and_the_version_does_not(self):
        """A builder save replaces the rows (D72), so the column resets -- the copy does not.

        The copy round-trips through the document, which is what keeps the sheet showing what it
        said; `entry_version` is a row field the rebuild does not carry, so it falls back to 0.
        Provenance is lost, and the marker is not: it compares names (section 140.3).
        """
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        upgrade_line(self.character, self.request, self.owner, line.pk)

        document = live_document_of(self.character)
        save_sheet_document(self.character, self.request, self.owner, document)

        rebuilt = SheetEntry.objects.get(
            sheet__character=self.character, reference="version-pack:actioneer"
        )
        self.assertEqual(rebuilt.payload.get(NAME_COPY_KEY), "Actioneer II")
        self.assertEqual(rebuilt.entry_version, 0)

    # -- the invariant the stamp must not break ----------------------------------------------------

    def test_the_stamp_never_enters_the_document(self):
        """The premade digests are the check: a column that is not a row field cannot move one."""
        self.assertNotIn("entry_version", ROW_FIELDS)
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        before = live_document_of(self.character)
        SheetEntry.objects.filter(pk=line.pk).update(entry_version=99)
        self.assertEqual(live_document_of(self.character), before)

    # -- the surface -------------------------------------------------------------------------------

    def _url(self, line_id):
        return reverse(
            "spacemarches:dossier_sheet_line_upgrade",
            kwargs={
                "slug": self.character.dossier.slug,
                "sheet_pk": self.character.pk,
                "line_id": line_id,
            },
        )

    def test_a_non_owner_cannot_upgrade_a_line(self):
        """A readable sheet refuses the change; an unreadable one refuses to admit it exists."""
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.post(self._url(line.pk)).status_code, 403)

        self.character.public_view = False
        self.character.save(update_fields=["public_view"])
        self.assertEqual(self.client.post(self._url(line.pk)).status_code, 404)

        line.refresh_from_db()
        self.assertEqual(line.payload.get(NAME_COPY_KEY), "Actioneer")

    def test_an_upgrade_advances_the_sheets_revision(self):
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        before = SheetRevision.objects.filter(character=self.character).count()

        self.client.force_login(self.owner)
        response = self.client.post(self._url(line.pk))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            SheetRevision.objects.filter(character=self.character).count(), before + 1
        )
        line.refresh_from_db()
        self.assertEqual(line.entry_version, 1)

    def test_the_owners_page_offers_the_erratum_and_a_strangers_does_not(self):
        """Revised 2026-12-22 by D115.2: the marker travels with the editor.

        D115.1 put the marker and the upgrade button on the sheet page, because that is where the
        editor was. D115.2 moved the editor to the sheet's lines instrument, so the page this pin
        asks is the lines page -- and the stranger's answer is the page's own refusal (403) rather
        than a page without the button.
        """
        line = self.add(kind=SheetEntry.KIND_SKILL, reference="version-pack:actioneer")
        revise_entry(self.entry, fields={"name": "Actioneer II"}, note="the book renames it")
        page = reverse(
            "spacemarches:dossier_sheet_lines",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )
        self.client.force_login(self.owner)
        owner_html = self.client.get(page).content.decode()
        self.assertIn("Take the erratum", owner_html)
        self.assertIn("Actioneer II", owner_html)
        # A `{# ... #}` comment is single-line in Django; a two-line one renders as page text. The
        # walk found it, the pins did not (2026-12-22) -- so the pins say it now.
        self.assertNotIn("D115.1", owner_html)
        self.assertNotIn("opt-in, owner-only", owner_html)

        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(page).status_code, 403)
        # The sheet page keeps no editor, so it offers no erratum to anyone.
        sheet_page = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )
        self.client.force_login(self.owner)
        self.assertNotIn("Take the erratum", self.client.get(sheet_page).content.decode())


class LineVersionHelperTests(TestCase):
    """The three helpers on their own, including the two shapes a line can arrive in."""

    def test_name_copy_of_no_entry_is_empty(self):
        self.assertEqual(name_copy(None), {})
        self.assertEqual(stamp_for(None), 0)

    def test_name_behind_ignores_a_payload_with_no_copy(self):
        entry = Ep2Entry.objects.create(
            entry_id="helper-pack:thing",
            name="Thing",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="helper-pack",
        )
        self.assertIsNone(name_behind(entry, {"design": {"uid": "helper-pack:thing"}}))
        self.assertIsNone(name_behind(entry, None))
        self.assertIsNone(name_behind(None, {"name": "Thing"}))
