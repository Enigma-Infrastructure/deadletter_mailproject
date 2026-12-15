"""D80: copy that names what it offers, and a tile that names what it counts.

The PACKS figure is not wrong -- it counts distinct Ep2Entry.pack values, which are subject
sections, not DesignPack rows. The word was wrong. The other four pins are copy that D79 made
stale or ambiguous: a page that says there is nothing to create while showing two forms, an
empty state with two possible referents, a header button that claims a sheet is embedded when
there is none, and public copy that pitches building a character without saying what signing
in keeps.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, Ep2Entry, GeneratedCharacter
from spacemarches.services.ep2_service import get_ep2_catalog_summary
from spacemarches.services.sheet_entry_service import ensure_sheet

User = get_user_model()
VOICE = CharacterDossier.VOICE_FIRST_PERSON


def make_section_entry(pack, entry_id):
    return Ep2Entry.objects.create(
        entry_id=entry_id,
        pack=pack,
        name=f"{pack} entry",
        entry_type="armor",
        category=Ep2Entry.CATEGORY_GEAR,
        description="A test entry.",
        reference="Eclipse Phase Second Edition p. 999",
        system={
            "description": "A test entry.",
            "reference": "Eclipse Phase Second Edition p. 999",
        },
    )


class DossierListCopyTests(TestCase):
    def setUp(self):
        self.visitor = User.objects.create_user(
            username="copy-reader", password="pw-copy-12345"
        )
        self.assertTrue(self.client.login(username="copy-reader", password="pw-copy-12345"))
        self.body = self.client.get(reverse("spacemarches:dossier_list")).content.decode()

    def test_the_page_names_both_doors_and_stops_saying_there_is_nothing_to_create(self):
        # D79 put two creation forms on this page; its own opening sentence did not follow.
        self.assertNotIn("nothing to create here first", self.body)
        self.assertIn("Start a character here", self.body)
        self.assertIn("a record with no character behind it", self.body)

    def test_the_empty_state_names_the_door_it_means(self):
        self.assertNotIn("Create one above to begin", self.body)
        self.assertIn("Start a character above", self.body)


class PortalCopyTests(TestCase):
    def setUp(self):
        # The tile only renders when the table has entries, so give it two sections.
        make_section_entry("copy-armor", "d80-copy-0001")
        make_section_entry("copy-apps", "d80-copy-0002")
        self.body = self.client.get(reverse("spacemarches:portal")).content.decode()

    def test_the_compendium_tile_calls_the_section_count_sections_and_keeps_the_number(self):
        self.assertNotIn('sm-meta-key">Packs<', self.body)
        match = re.search(
            r'sm-meta-key">Sections</span>\s*<span class="sm-meta-val">(\d+)<',
            self.body,
        )
        self.assertIsNotNone(match, "the compendium tile no longer shows a section count")
        # The answer, not the text computing it: the tile and the service must agree.
        self.assertEqual(int(match.group(1)), get_ep2_catalog_summary()["pack_count"])

    def test_a_stranger_is_told_what_signing_in_keeps_without_being_promised_an_import(self):
        tile = re.search(
            r"Build complete Eclipse Phase 2e characters(.+?)</p>", self.body, re.S
        )
        self.assertIsNotNone(tile)
        self.assertIn("Sign in and your character keeps its own record here", tile.group(1))
        # The MeshNet export landing here is still unverified (72.6): do not promise it.
        self.assertNotIn("import", tile.group(1).lower())


class HubSheetDoorTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="hub-copy-owner", password="pw-hub-copy-123"
        )
        self.assertTrue(self.client.login(username="hub-copy-owner", password="pw-hub-copy-123"))

    def _start_character(self, name):
        response = self.client.post(
            reverse("spacemarches:dossier_list"),
            {"character_name": name, "narrative_voice": VOICE, "intent": "character"},
        )
        self.assertEqual(response.status_code, 302)
        return CharacterDossier.objects.get(character_name=name)

    def _body(self, dossier):
        return self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug})
        ).content.decode()

    def test_a_character_with_no_sheet_has_one_door_labelled_for_its_state(self):
        body = self._body(self._start_character("No Sheet Yet"))
        self.assertNotIn('>Embedded sheet</a>', body)
        self.assertIn("Start the sheet", body)

    def test_a_character_with_a_sheet_keeps_the_header_button(self):
        dossier = self._start_character("Sheet Already")
        ensure_sheet(GeneratedCharacter.objects.get(dossier=dossier))
        body = self._body(dossier)
        self.assertIn('>Embedded sheet</a>', body)
