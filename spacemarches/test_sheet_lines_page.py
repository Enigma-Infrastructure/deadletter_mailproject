"""D115.2: the line editor is an instrument with its own endpoint. Brief section 142.

Section 136's decision, put by Ari: the sheet page keeps the builder (the component -- its controls
and its save wiring are the editor of the *document*), and the **line editor** -- the lookup, the add
form, and the list of lines with their numbers, where each came from, and any erratum it is behind --
moves off it and becomes an instrument of the record's hub.

The write endpoints do not move: the lines page posts to the same four the sheet page has always
posted to. What is new is a page that can be linked to, and a hub that offers it.

The pins ask the page and the hub, not the view's bookkeeping. Two of them are about **who**: the
lines page is the owner's, so a stranger is refused it, and the hub offers it to the owner alone --
offering it to everyone and answering 403 later would be a promise the page does not keep.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import (
    DesignPack,
    Ep2Entry,
    GeneratedCharacter,
    SheetEntry,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.entry_version_service import revise_entry
from spacemarches.services.sheet_embed_service import add_hand_line
from spacemarches.services.sheet_entry_service import ensure_sheet

User = get_user_model()


class SheetLinesPageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="lines-owner", password="pw-lines-12345")
        self.stranger = User.objects.create_user(
            username="lines-stranger", password="pw-lines-12345"
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Lines Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Lines"}},
            summary={"character_name": "Lines Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        ensure_dossier_for_character(self.character)
        self.pack = DesignPack.objects.create(
            name="Lines Pack", slug="lines-pack", is_official=True, is_public=True
        )
        self.entry = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="lines-pack",
            entry_id="lines-pack:fray",
            name="Fray",
            entry_type="skill",
            category="skill",
        )
        self.sheet = ensure_sheet(self.character)
        # The line is added the way a person adds one, so it carries the copy D115.1 gives it: a
        # line written straight into the table has no copy and is therefore never behind.
        self.request = RequestFactory().get("/")
        self.line = add_hand_line(
            self.character,
            self.request,
            self.owner,
            kind=SheetEntry.KIND_SKILL,
            reference="lines-pack:fray",
            points=50,
        )[0]

    def lines_url(self):
        return reverse(
            "spacemarches:dossier_sheet_lines",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )

    def hub_url(self):
        return reverse("spacemarches:dossier_hub", kwargs={"slug": self.character.dossier.slug})

    def test_the_lines_page_lists_the_lines_with_their_number_and_their_source(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.lines_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fray")
        self.assertContains(response, "50")
        self.assertContains(response, "hand_submitted")

    def test_the_lines_page_carries_the_erratum_marker_and_the_upgrade(self):
        """The marker D115.1 put on the sheet page travels to the lines page with the editor."""
        revise_entry(self.entry, fields={"name": "Fray II"}, note="the book renames it")
        self.client.force_login(self.owner)
        response = self.client.get(self.lines_url())
        self.assertContains(response, "the entry now reads")
        self.assertContains(response, "Fray II")
        self.assertContains(response, "Take the erratum")

    def test_the_lookup_answers_on_the_lines_page(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.lines_url(), {"q": "Fray"})
        self.assertContains(response, "lines-pack")
        self.assertContains(response, "Add")

    def test_a_stranger_is_refused_the_lines_page(self):
        """A readable sheet refuses the change; a private one refuses to admit it exists."""
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.lines_url()).status_code, 403)

        self.character.public_view = False
        self.character.save(update_fields=["public_view"])
        self.assertEqual(self.client.get(self.lines_url()).status_code, 404)

    def test_an_anonymous_visitor_is_sent_to_the_login(self):
        response = self.client.get(self.lines_url())
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_the_hub_offers_the_lines_instrument_to_the_owner_alone(self):
        """Offering it to everyone and answering 403 later would be a promise the page does not keep."""
        self.client.force_login(self.owner)
        owner_html = self.client.get(self.hub_url()).content.decode()
        self.assertIn("Lines", owner_html)
        self.assertIn(self.lines_url(), owner_html)

        self.client.force_login(self.stranger)
        stranger_html = self.client.get(self.hub_url()).content.decode()
        self.assertNotIn(self.lines_url(), stranger_html)

    def test_the_sheet_page_now_points_at_the_instrument(self):
        """D115.2 moved the editor off the sheet page; the page keeps the builder and a link.

        This pin first asserted the opposite -- that the sheet page still carried the editor -- so
        that the change that removed it had to say so rather than quietly leaving the editor in two
        places or nowhere. It said so: the block's twenty inline styles would have counted twice,
        and the decision was never two editors.
        """
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse(
                "spacemarches:dossier_sheet_embed",
                kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
            )
        )
        self.assertContains(response, "Edit the lines")
        self.assertContains(response, self.lines_url())
        # The editor's own fields are the lines page's now: the sheet page does not carry the
        # lookup, and nothing it renders may claim to edit a line.
        self.assertNotContains(response, 'name="q"')
