"""Continuing from a past state (D74 slice 2b).

§68 is the brief. The pin this file exists for is the first: continuing from revision N makes revision
N's state the sheet's -- taken as it stands, not re-derived from the live sheet -- on top of the latest
one, with the state it came from recorded. Branch, not rewrite: nothing that was recorded changes.
"""

import copy

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter, Sheet, SheetEntry, SheetRevision
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_embed_service import save_sheet_document
from spacemarches.services.sheet_entry_service import live_document_of
from spacemarches.test_sheet_entries import RICH

User = get_user_model()

#: The keys a write stamps on a document about itself. Two states compared for *content* differ in these
#: by design -- the marker is restamped to the new revision -- so they are dropped rather than asserted.
STAMPS = ("revision", "revisedAt")


def body(document):
    """A document without the keys every write restamps, for comparing states as states."""
    return {key: value for key, value in (document or {}).items() if key not in STAMPS}


def rows_of(sheet):
    return list(
        SheetEntry.objects.filter(sheet=sheet)
        .order_by("id")
        .values("kind", "reference", "payload", "points", "source")
    )


class ForkTests(TestCase):
    def setUp(self):
        self.request = RequestFactory().post("/")
        self.owner = User.objects.create_user(username="fork-owner", password="pw-fork-12345")
        # A Storyteller: `roles.runs_the_play_layer` is what the page's door asks, and an `st_only`
        # sheet is readable by one whether or not it is published -- so this is the account that can
        # read the history and still not continue from it.
        self.reader = User.objects.create_user(
            username="fork-reader", password="pw-fork-12345", is_st=True
        )
        self.stranger = User.objects.create_user(username="fork-stranger", password="pw-fork-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            protection=GeneratedCharacter.PROTECTION_ST_ONLY,
        )
        ensure_dossier_for_character(self.character)

        #: The first state, and a second one that says something the first does not. Two states are what
        #: a fork has to choose between: one alone cannot tell "took the old state" from "kept the new".
        self.first = copy.deepcopy(RICH)
        self.second = copy.deepcopy(RICH)
        self.second["pointBuy"]["skills"]["onlyInSecond"] = {
            "name": "A skill only the second state has",
            "points": 33,
        }
        save_sheet_document(self.character, self.request, self.owner, self.first)
        save_sheet_document(self.character, self.request, self.owner, self.second)
        self.sheet = Sheet.objects.get(character=self.character)
        self.page = reverse(
            "spacemarches:character_sheet_revision",
            kwargs={"pk": self.character.pk, "revision": 1},
        )
        self.continue_url = reverse(
            "spacemarches:character_sheet_continue",
            kwargs={"pk": self.character.pk, "revision": 1},
        )

    def continue_from(self, revision=1, user=None):
        self.client.force_login(user or self.owner)
        return self.client.post(
            reverse(
                "spacemarches:character_sheet_continue",
                kwargs={"pk": self.character.pk, "revision": revision},
            )
        )

    def run_check(self):
        import io

        out = io.StringIO()
        code = 0
        try:
            call_command("check_sheet_rows", stdout=out)
        except SystemExit as exit_code:
            code = exit_code.code
        return out.getvalue(), code

    # 1 --------------------------------------------------------------------------------------
    def test_continuing_from_a_revision_makes_that_state_the_sheet(self):
        """The state that was chosen, not the one that was live: the pin this slice exists for."""
        chosen = SheetRevision.objects.get(character=self.character, revision=1)
        live_before = live_document_of(self.character)
        self.assertIn("onlyInSecond", str(live_before))

        response = self.continue_from()
        self.assertEqual(response.status_code, 302)

        now = live_document_of(self.character)
        self.assertEqual(body(now), body(chosen.document))
        # And the difference that proves it was taken rather than re-derived.
        self.assertNotIn("onlyInSecond", str(now))

    # 2 --------------------------------------------------------------------------------------
    def test_the_rows_agree_with_the_state_that_was_continued_from(self):
        """The rows are the record (D72): after the fork they say what the chosen state said."""
        chosen = SheetRevision.objects.get(character=self.character, revision=1)
        self.continue_from()
        self.assertEqual(body(live_document_of(self.character)), body(chosen.document))
        report, code = self.run_check()
        self.assertEqual(code, 0, report)
        self.assertEqual(rows_of(self.sheet), rows_of(Sheet.objects.get(character=self.character)))

    # 3 --------------------------------------------------------------------------------------
    def test_the_new_revision_records_where_it_came_from(self):
        self.continue_from()
        continued = SheetRevision.objects.filter(character=self.character).order_by("-revision").first()
        self.assertEqual(continued.revision, 3)
        self.assertEqual(continued.from_revision, 1)
        self.assertEqual(continued.saved_by, self.owner)
        # An ordinary save is not a fork, and says so by recording nothing.
        for number in (1, 2):
            self.assertIsNone(
                SheetRevision.objects.get(character=self.character, revision=number).from_revision
            )

    # 4 --------------------------------------------------------------------------------------
    def test_a_fork_of_an_older_state_lands_on_top_and_keeps_what_came_after(self):
        self.continue_from(revision=1)
        numbers = sorted(self.character.sheet_revisions.values_list("revision", flat=True))
        self.assertEqual(numbers, [1, 2, 3])
        # Revision 2 is untouched: branch, not rewrite.
        second = SheetRevision.objects.get(character=self.character, revision=2)
        self.assertIn("onlyInSecond", str(second.document))

    # 5 --------------------------------------------------------------------------------------
    def test_the_marker_advances_by_one(self):
        from spacemarches.services.sheet_entry_service import marker_of

        self.continue_from()
        self.sheet.refresh_from_db()
        self.assertEqual(self.sheet.revision, 3)
        self.assertEqual(marker_of(live_document_of(self.character)), 3)

    # 6 --------------------------------------------------------------------------------------
    def test_a_play_layer_reader_sees_the_page_without_the_button_and_cannot_post(self):
        """They may read history -- that is what the page is for -- and they may not continue from it."""
        self.client.force_login(self.reader)
        page = self.client.get(self.page)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Continue from this state")

        before = rows_of(self.sheet)
        response = self.continue_from(user=self.reader)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(rows_of(self.sheet), before)

    # 7 --------------------------------------------------------------------------------------
    def test_a_stranger_gets_404_from_the_page_and_from_the_action(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.page).status_code, 404)
        before = SheetRevision.objects.filter(character=self.character).count()
        self.assertEqual(self.continue_from(user=self.stranger).status_code, 404)
        self.assertEqual(SheetRevision.objects.filter(character=self.character).count(), before)

    # 8 --------------------------------------------------------------------------------------
    def test_a_revision_with_no_document_is_not_continued_from(self):
        SheetRevision.objects.create(
            character=self.character, revision=9, document={}, changes=[], saved_by=self.owner
        )
        self.assertEqual(self.continue_from(revision=9).status_code, 404)
        self.assertFalse(
            SheetRevision.objects.filter(character=self.character, revision=10).exists()
        )
