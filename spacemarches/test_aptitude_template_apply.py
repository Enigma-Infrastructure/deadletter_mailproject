"""D99: an aptitude template assigns the six, and stays a trope. Brief §105.

Ari, 2026-12-16: *"Fix the aptitude templates. If they're landing in the wrong spot, they can't
provide their matching Attributes. Although, in character creation this matters ('IE: assigned
attributes') afterwards, it's simply a 'Approach trope' on the character sheet (and has no more
automation/mechanical need)."*

The walk (§103) found the wrong spot: `find_designs` labels every result
`KIND_BY_CATEGORY.get(category, KIND_SKILL)` and the map had no entry for the category D88 added, so
Actioneer arrived as a **skill** line and carried none of the six numbers it exists to assign. Each
pin below asks a **surface** -- the lookup's own result, the document the sheet is read from, the page
a person uses -- rather than the resolver behind it.

The table's row and the shipped constant hold the same seven templates: one fact in two places. The
row is the authority for the numbers and the constant is the fallback, which is the order Ari already
answered for names in Q19. Remove the map entry and the apply path and the first two pins fail; this
file was checked that way (non-vacuity, §105.4).
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from spacemarches.models import DesignPack, Ep2Entry, GeneratedCharacter, SheetEntry
from spacemarches.services.character_sync_service import (
    APTITUDE_TEMPLATES,
    ensure_dossier_for_character,
)
from spacemarches.services.design_pack_service import ensure_canonical_design_packs, find_designs
from spacemarches.services.sheet_embed_service import (
    SheetNotVisible,
    apply_aptitude_template,
    sheet_of,
)
from spacemarches.services.sheet_entry_service import live_document_of
from spacemarches.services.sheet_render_service import sheet_view

User = get_user_model()

ACTIONEER_ID = "ep-crb:actioneer"
#: The corpus keeps its numbers as the strings the CSV held, which is what the row has to survive.
ACTIONEER_CORPUS = {"cog": "10", "int": "15", "ref": "20", "sav": "10", "som": "20", "wil": "15"}
ACTIONEER = {"cog": 10, "int": 15, "ref": 20, "sav": 10, "som": 20, "wil": 15}


def template_row(entry_id=ACTIONEER_ID, name="Actioneer", corpus=None):
    """The table's own row for a template -- the authority for the six numbers."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="meshnet",
        pack="aptitude-templates",
        entry_id=entry_id,
        name=name,
        entry_type="aptitudeTemplate",
        category=Ep2Entry.CATEGORY_APTITUDE_TEMPLATE,
        description="An approach: the six aptitudes a character starts from.",
        system={"corpus": dict(corpus if corpus is not None else ACTIONEER_CORPUS)},
    )


def skill_row():
    """A design that really is a skill, so the template's kind is not every result's kind."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="meshnet",
        pack="active-skills",
        entry_id="ep-crb:activeSkill:actionHero",
        name="Action Hero",
        entry_type="activeSkill",
        category=Ep2Entry.CATEGORY_SKILL,
        description="Doing the thing, loudly.",
    )


class SheetOwnerCase(TestCase):
    """An owner, a stranger, and a character whose sheet this file writes to."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="tpl-owner", password="pw-template-12345")
        self.stranger = User.objects.create_user(username="tpl-stranger", password="pw-template-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Approach Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Approach"}},
            summary={"character_name": "Approach Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)

    def apply(self, viewer=None, reference=ACTIONEER_ID):
        return apply_aptitude_template(
            self.character, self.request, viewer or self.owner, reference=reference
        )

    def page_url(self):
        return reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )

    def lines_url(self):
        """D122: the page that carries the lookup and the add form since D115.2.

        The lookup moved to the lines instrument; the write endpoints did not, so `apply_url` below
        is unchanged. A pin that asks what the *lookup* offers fetches this page.
        """
        return reverse(
            "spacemarches:dossier_sheet_lines",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )

    def apply_url(self):
        return reverse(
            "spacemarches:dossier_sheet_apply_template",
            kwargs={"slug": self.character.dossier.slug, "sheet_pk": self.character.pk},
        )


class TheLookupSendsATemplateToTheAptitudes(SheetOwnerCase):
    """The wrong spot itself, asked of the lookup a person reads."""

    def test_the_lookup_calls_a_template_an_aptitude_and_not_a_skill(self):
        template_row()
        match = next(m for m in find_designs("Actioneer") if m["entry_id"] == ACTIONEER_ID)
        self.assertEqual(match["kind"], SheetEntry.KIND_APTITUDE)
        self.assertTrue(match["applies_template"])

    def test_the_lookup_still_calls_a_skill_a_skill(self):
        """The kind and the flag belong to the template, not to every result."""
        skill_row()
        match = next(m for m in find_designs("Action Hero") if m["entry_id"].endswith("actionHero"))
        self.assertEqual(match["kind"], SheetEntry.KIND_SKILL)
        self.assertFalse(match["applies_template"])


class ApplyingATemplateWritesTheSix(SheetOwnerCase):
    """What the person gets: the six numbers, no skill line, and the trope it came from."""

    def test_applying_writes_the_six_and_no_line_among_the_skills(self):
        template_row()
        self.apply()
        document = live_document_of(self.character)
        self.assertEqual(document["pointBuy"]["aptitudes"], ACTIONEER)
        self.assertFalse(document["pointBuy"].get("skills"))
        self.assertFalse(SheetEntry.objects.filter(sheet=sheet_of(self.character), kind="skill").exists())
        self.assertEqual(
            SheetEntry.objects.filter(sheet=sheet_of(self.character), kind="aptitude").count(), 6
        )

    def test_the_six_are_stored_the_way_the_sheet_reads_them(self):
        """Not a design-shaped seventh key under `aptitudes`, which is what a line there would be."""
        template_row()
        self.apply()
        row = SheetEntry.objects.filter(sheet=sheet_of(self.character), reference="cog").first()
        self.assertIsNotNone(row)
        self.assertEqual(row.points, 10)
        self.assertIsNone(row.entry_id)
        self.assertEqual(row.payload, {"name": "cog"})

    def test_the_trope_is_recorded_and_named_where_the_numbers_are_read(self):
        template_row()
        self.apply()
        document = live_document_of(self.character)
        self.assertEqual(document["pointBuy"]["aptitudeTemplate"], "actioneer")
        view = sheet_view(document, character=self.character)
        self.assertEqual(view["approach"], "Actioneer")

    def test_applying_a_second_template_leaves_six_lines_and_not_twelve(self):
        template_row()
        self.apply()
        self.apply(reference="ep-crb:extrovert")
        document = live_document_of(self.character)
        self.assertEqual(
            SheetEntry.objects.filter(sheet=sheet_of(self.character), kind="aptitude").count(), 6
        )
        shipped = next(t for t in APTITUDE_TEMPLATES if t["key"] == "extrovert")
        self.assertEqual(document["pointBuy"]["aptitudes"], shipped["aptitudes"])
        self.assertEqual(document["pointBuy"]["aptitudeTemplate"], "extrovert")

    def test_the_refusal_is_the_writers_own_rule(self):
        """This sheet is private, so a stranger gets the writers' 404 rather than their 403."""
        template_row()
        with self.assertRaises(SheetNotVisible):
            self.apply(viewer=self.stranger)
        self.assertFalse(SheetEntry.objects.filter(sheet=sheet_of(self.character)).exists())

    def test_an_unknown_template_is_refused(self):
        with self.assertRaises(ValueError):
            self.apply(reference="ep-crb:not-a-template")


class TheTableIsTheAuthorityAndTheConstantIsTheFallback(SheetOwnerCase):
    """One fact in two places: the order between them is the pin."""

    def test_the_rows_numbers_win_where_the_constant_disagrees(self):
        """Factotum is 15 everywhere in the constant; this row says 21 for cog."""
        template_row(
            entry_id="ep-crb:factotum",
            name="Factotum",
            corpus={"cog": "21", "int": "15", "ref": "15", "sav": "15", "som": "15", "wil": "15"},
        )
        self.apply(reference="ep-crb:factotum")
        self.assertEqual(live_document_of(self.character)["pointBuy"]["aptitudes"]["cog"], 21)

    def test_a_template_the_table_does_not_hold_still_applies(self):
        """The roster's door cannot break because a row is missing."""
        self.apply(reference="ep-crb:thrill-seeker")
        document = live_document_of(self.character)
        shipped = next(t for t in APTITUDE_TEMPLATES if t["key"] == "thrillSeeker")
        self.assertEqual(document["pointBuy"]["aptitudes"], shipped["aptitudes"])
        # The key stays the constant's spelling: one vocabulary, and it is the one the sync door writes.
        self.assertEqual(document["pointBuy"]["aptitudeTemplate"], "thrillSeeker")


class ThePageOffersApplyAndTheSheetShowsTheTrope(SheetOwnerCase):
    """The whole path, through the page a person uses."""

    def test_the_lookup_offers_apply_and_posts_it(self):
        template_row()
        self.client.force_login(self.owner)
        page = self.client.get(self.lines_url(), {"q": "Actioneer"})
        self.assertEqual(page.status_code, 200)
        html = page.content.decode("utf-8")
        self.assertIn(self.apply_url(), html)
        self.assertIn("Apply", html)

        posted = self.client.post(self.apply_url(), {"reference": ACTIONEER_ID})
        self.assertEqual(posted.status_code, 302)
        document = live_document_of(self.character)
        self.assertEqual(document["pointBuy"]["aptitudes"], ACTIONEER)

        sheet_page = self.client.get(self.page_url())
        self.assertIn("Approach", sheet_page.content.decode("utf-8"))
        self.assertIn("Actioneer", sheet_page.content.decode("utf-8"))
