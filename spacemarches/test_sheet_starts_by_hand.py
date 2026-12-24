"""D77: a sheet starts from its first hand-written line, and the editor addresses the character.

Six pins. The third is the one that fails before D77: the page URL the editor posts to used to be
built from the *sheet's* primary key while the page's own route resolves a *character's*, so the
answer to every successful write landed on a 404 whenever the two numbers differed.

The sixth pin was not in the brief: putting the first two to work found that the placement
fallback the hand writer takes on the first line *of a kind* named a constant that exists
nowhere, so that was a 500 waiting for the first person to add one. Both are the same shape of
bug -- the suite had only ever built sheets that were already populated, and whose ids happened
to match their characters'.
"""

from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import Ep2Entry, GeneratedCharacter, Sheet, SheetEntry
from spacemarches.services.dossier_service import ensure_dossier_for_character
from spacemarches.services.sheet_embed_service import add_hand_line
from spacemarches.services.sheet_entry_service import ensure_sheet, store_document

from django.contrib.auth import get_user_model

User = get_user_model()


class SheetStartsByHandTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="d77-owner", password="pw-d77-owner")

        # Two characters, and the one under test is the *second*: its pk is 2 while the first sheet
        # this database ever holds is pk 1, so a sheet's id and its character's id differ. That is
        # the only arrangement in which the third pin means anything -- see its docstring.
        self.earlier = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Other",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Other"}},
            summary={"character_name": "Other"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.earlier)
        ensure_dossier_for_character(self.character)
        self.dossier = self.character.dossier

        self.design = Ep2Entry.objects.create(
            entry_id="7O13YYJMcejRbw1T",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
            description="A quick and dirty splice",
        )

        # The parameter is called `sheet_pk` and carries a **character**. That misnomer is older
        # than D77 and belongs to both route families; the brief records it rather than renaming it
        # in the middle of a bug fix.
        self.page = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )
        # D122: the editor's own page (D115.2). The pins that ask *where the editor is* fetch this
        # one; the pins that ask what a write does still post to the same endpoints, which did not
        # move -- so `add_url` is unchanged.
        self.lines_page = reverse(
            "spacemarches:dossier_sheet_lines",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )
        self.add_url = reverse(
            "spacemarches:dossier_sheet_line_add",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.character.pk},
        )
        self.client.force_login(self.owner)

    def test_the_editor_renders_on_a_record_with_no_sheet(self):
        """Pin 1: the pages the product advertises have an editor on them.

        D122: two pages now, because D115.2 split the pair -- the sheet page advertises the editor
        and the lines instrument carries it. Asking only the sheet page is what made this pin red.
        """
        self.assertFalse(Sheet.objects.filter(character=self.character).exists())

        sheet_page = self.client.get(self.page)
        self.assertEqual(sheet_page.status_code, 200)
        self.assertContains(sheet_page, "Edit this sheet")

        response = self.client.get(self.lines_page)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add a line")
        # The form posts to the character's own address, which is the whole of D77.
        self.assertContains(response, self.add_url)

    def test_the_first_hand_written_line_starts_the_sheet(self):
        """Pin 2: the write creates the sheet, with the hand-submitted source and no remainder."""
        self.assertFalse(Sheet.objects.filter(character=self.character).exists())

        response = self.client.post(
            self.add_url,
            {"kind": SheetEntry.KIND_GEAR, "name": "Scrambler", "points": "2"},
        )

        self.assertEqual(response.status_code, 302)
        sheet = Sheet.objects.get(character=self.character)
        self.assertEqual(sheet.source, SheetEntry.SOURCE_HAND_SUBMITTED)
        # It is started empty and then stamped: the write advances the revision marker and writes it
        # in both of its spellings (stamp_sheet_revision), so the remainder holds that marker and no
        # document parts -- which is what "this sheet has no document yet" looks like.
        self.assertEqual(sheet.revision, 1)
        self.assertEqual(sheet.remainder.get("revision"), 1)
        self.assertNotIn("pointBuy", sheet.remainder)
        rows = list(sheet.entries.all())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].kind, SheetEntry.KIND_GEAR)
        self.assertEqual(rows[0].payload.get("name"), "Scrambler")
        self.assertEqual(rows[0].points, 2)
        self.assertEqual(rows[0].source, SheetEntry.SOURCE_HAND_SUBMITTED)

    def test_the_answer_to_a_write_resolves_when_the_two_ids_differ(self):
        """Pin 3: a sheet's pk is not its character's, and the redirect must not care.

        Before D77 the page URL was built from `sheet.pk` and that route reads a character, so this
        answer was a 404 -- invisible in the suite because the editor's own tests create the
        character and its sheet first, which makes the two numbers coincide.
        """
        response = self.client.post(
            self.add_url, {"kind": SheetEntry.KIND_GEAR, "name": "Scrambler"}
        )
        self.assertEqual(response.status_code, 302)

        sheet = Sheet.objects.get(character=self.character)
        self.assertNotEqual(
            sheet.pk,
            self.character.pk,
            "this pin is vacuous unless the sheet's id and its character's id differ",
        )
        followed = self.client.get(response["Location"])
        self.assertEqual(followed.status_code, 200)
        self.assertContains(followed, "Edit this sheet")

    def test_the_lookup_answers_on_a_record_with_no_sheet(self):
        """Pin 4: looking a design up is about the compendium, not about the sheet."""
        self.assertFalse(Sheet.objects.filter(character=self.character).exists())

        response = self.client.get(self.lines_page, {"q": "Fray"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.design.entry_id)
        self.assertNotContains(response, "Nothing in the compendium answers")

    def test_a_character_with_no_dossier_is_still_refused(self):
        """Pin 5: the ownership rule, unchanged -- a sheet with no owner is a row nobody can reach."""
        loose = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Loose",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )

        with self.assertRaises(ValueError):
            ensure_sheet(loose)
        with self.assertRaises(ValueError):
            add_hand_line(
                loose,
                self.request,
                self.owner,
                kind=SheetEntry.KIND_GEAR,
                payload={"name": "Nope"},
            )

        # And its document still waits where a document has always lived.
        self.assertFalse(store_document(loose, {"aptitudes": {"cog": 10}}))
        loose.refresh_from_db()
        loose.refresh_from_db()
        self.assertEqual(loose.raw_data, {"aptitudes": {"cog": 10}})
        self.assertFalse(Sheet.objects.filter(character=loose).exists())

    def test_the_first_line_of_a_kind_a_sheet_has_not_got_lands(self):
        """Pin 6: the placement fallback no sheet in the suite had ever reached.

        The half a new line belongs in is read off the sheet's own lines. A sheet that holds lines of
        other kinds and none of this one takes the fallback -- which named a constant that does not
        exist, so the first line of a kind was a 500. Every sheet the tests built already held a line
        of the kind they asked for, which is why it survived D74.
        """
        self.client.post(self.add_url, {"kind": SheetEntry.KIND_GEAR, "name": "Scrambler"})

        response = self.client.post(self.add_url, {"kind": SheetEntry.KIND_SKILL, "name": "Fray"})

        self.assertEqual(response.status_code, 302)
        sheet = Sheet.objects.get(character=self.character)
        self.assertEqual(sheet.entries.filter(kind=SheetEntry.KIND_SKILL).count(), 1)
        self.assertEqual(self.client.get(response["Location"]).status_code, 200)
