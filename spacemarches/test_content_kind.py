"""The content-kind vocabulary (D110, ``docs/mesh-app.md`` sections 121-122).

What is pinned here is the thing the registry was asked for: **a category reaches its kind through the
table, and a category with no kind is not quietly turned into a skill.** The bug that made this a
correctness matter and not a tidiness one is D100's second, whose line was

    KIND_BY_CATEGORY.get(entry.category, SheetEntry.KIND_SKILL)

-- an unknown category became a skill, so a sub-strain arrived as one and an async's box produced no
rows. The old map is superseded and unread; the table is the authority, and these pins measure it.
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    ContentKind,
    ContentKindAlias,
    Ep2Entry,
    GeneratedCharacter,
)
from spacemarches.services.content_kind_service import (
    alias_map,
    collection_headings,
    heading_for_collection,
    kind_by_collection,
    line_fields,
    sheet_kind_choices,
    sheet_kind_for_category,
)
from spacemarches.services.character_card_service import collection_label
from spacemarches.services.design_pack_service import find_designs
from spacemarches.services.sheet_render_service import READOUT_FIELDS

User = get_user_model()


class ContentKindVocabularyTests(TestCase):
    """The table itself: completeness, the seven rulings, and the kind select's order."""

    def test_every_category_has_an_alias(self):
        """The loud half of the closed set.

        A category added to ``Ep2Entry.CATEGORY_CHOICES`` without an alias beside it fails here, which
        is what stops the set from being closed by forgetting rather than by decision.
        """
        mapped = set(alias_map())
        declared = {value for value, _ in Ep2Entry.CATEGORY_CHOICES}
        self.assertEqual(declared - mapped, set(), "categories with no alias and therefore no kind")

    def test_the_seven_categories_that_had_no_kind_resolve_as_ruled(self):
        """Section 122's table, measured: Ari's rulings against what the rows actually are."""
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_SUBSTANCE), "gear")
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_MISC), "gear")
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_MOVEMENT), "gear")
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_SPECIAL), "substrain")
        # The three that are not sheet lines say so with an empty string, not with a substitute.
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_CHARACTER), "")
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_ENVIRONMENT), "")
        self.assertEqual(sheet_kind_for_category(Ep2Entry.CATEGORY_MODIFIER), "")

    def test_an_unknown_category_is_not_a_skill(self):
        """The silent default, gone.

        Non-vacuity: against the code D110 replaced, this returned ``SheetEntry.KIND_SKILL`` -- the
        default was the bug. It returns nothing here, and nothing is a statement: the page offers no
        line rather than a wrong one.
        """
        self.assertEqual(sheet_kind_for_category("not_a_category"), "")
        self.assertEqual(sheet_kind_for_category(""), "")

    def test_the_kind_select_is_the_sheets_own_order_and_excludes_the_non_lines(self):
        values = [choice["value"] for choice in sheet_kind_choices()]
        self.assertEqual(
            values,
            [
                "aptitude",
                "skill",
                "morph",
                "trait",
                "sleight",
                "gear",
                "language",
                "motivation",
                "rep",
                "skill_pack",
                "substrain",
            ],
        )
        kinds = set(ContentKind.objects.values_list("slug", flat=True))
        self.assertEqual(len(kinds), len(ContentKind.objects.all()))
        for compendium_only in ("actor", "environment", "modifier"):
            self.assertIn(compendium_only, kinds, "the non-line kinds are rows too")
            self.assertNotIn(compendium_only, values, "a kind that is not a line is not offered as one")

    def test_the_vocabulary_is_seeded_once_and_idempotently(self):
        self.assertEqual(ContentKind.objects.count(), 14)
        self.assertEqual(ContentKindAlias.objects.count(), 20)
        self.assertEqual(ContentKind.objects.filter(slug="gear").count(), 1)


class ContentKindSurfaceTests(TestCase):
    """What the lookup and the page do with a kind, on the page that carries the editor.

    D122: that page is the **lines instrument** (`dossier_sheet_lines`), not the sheet page. D115.2
    moved the lookup, the add form and the kind select there and left these three pins fetching the
    sheet page, where they had been green since D110 -- so they were red from `263380e` until here,
    across five slices, because the whole-tree gate was not run in between. The surfaces are the
    same ones; only the page that renders them changed.
    """

    def setUp(self):
        self.owner = User.objects.create_user(username="kind-owner", password="pw-kind-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Kind Probe")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Kind Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"aptitudes": {"COG": 15}},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.embed = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )
        # The editor's page. The sheet page is still fetched above -- `test_display_consistency` and
        # the display pins read it -- but nothing in this class asserts an editor on it any more.
        self.lines = reverse(
            "spacemarches:dossier_sheet_lines",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )

    def _design(self, name, category, entry_id):
        return Ep2Entry.objects.create(
            pack="ep-crb", entry_id=entry_id, name=name, category=category, description="a probe design"
        )

    def test_the_lookup_hands_back_the_kinds_own_label_and_kind(self):
        self._design("Probe Drug", Ep2Entry.CATEGORY_SUBSTANCE, "ep-crb:probe-drug")
        found = {row["name"]: row for row in find_designs("Probe Drug")}
        self.assertEqual(found["Probe Drug"]["kind"], "gear")
        self.assertEqual(found["Probe Drug"]["kind_label"], "Gear")

    def test_a_design_that_is_not_a_sheet_line_offers_no_line(self):
        """An Actor Type in the lookup says what it is instead of handing the page an empty kind.

        Measured on the page rather than the dict: the old behaviour posted ``kind=skill`` from the
        lookup's own hidden input, so this asserts the page cannot post an empty kind at all.
        """
        self._design("Probe Creature", Ep2Entry.CATEGORY_CHARACTER, "ep-crb:probe-creature")
        self.client.force_login(self.owner)
        response = self.client.get(self.lines, {"q": "Probe Creature"})
        # The note wraps across lines in the template, so the assertion is on the parts, not the run.
        self.assertContains(response, "is not a sheet")
        self.assertContains(response, "it is read in the compendium")
        self.assertContains(response, "Actor", msg_prefix="the note names the kind it is")
        self.assertNotContains(response, 'name="kind" value=""')

    def test_a_substance_is_offered_as_the_gear_line_it_is(self):
        self._design("Probe Toxin", Ep2Entry.CATEGORY_SUBSTANCE, "ep-crb:probe-toxin")
        self.client.force_login(self.owner)
        response = self.client.get(self.lines, {"q": "Probe Toxin"})
        self.assertContains(response, 'name="kind" value="gear"')
        self.assertContains(response, ">Add</button>")

    def test_the_page_still_renders_its_own_manual_add_form(self):
        """The table's select is what the page offers a hand-written line with, in the sheet's order.

        D122: asked of the lines instrument, which is where D115.2 put the form. The page under test
        is still "the page", so the assertion is unchanged.
        """
        self.client.force_login(self.owner)
        response = self.client.get(self.lines)
        body = response.content.decode("utf-8")
        select = body.split('aria-label="What kind of line is this?"', 1)[1]
        options = select.split("</select>", 1)[0]
        self.assertEqual(options.count("<option"), 11, "the eleven kinds a sheet can hold a line for")
        self.assertLess(options.index("Aptitude"), options.index("Skill"))
        self.assertLess(options.index("Skill"), options.index("Gear"))
        self.assertLess(options.index("Gear"), options.index("Sub-strain"))
        self.assertNotIn("Actor", options)

    def test_the_sheet_page_hands_the_editor_off_instead_of_holding_it(self):
        """D122: the move itself, pinned -- so a hollowed sheet page cannot pass this class.

        D115.2 took the editor off the sheet page and left a panel naming where it went. Without this
        pin the three above would also be green on a sheet page that had simply *lost* its editor,
        which is the ambiguity that let them stay red for five slices: the sheet page is supposed to
        have no add form now, and this is the assertion that says so and says where it went.
        """
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        body = response.content.decode("utf-8")
        self.assertNotIn('aria-label="What kind of line is this?"', body)
        self.assertIn(self.lines, body)


class ContentKindCollectionTests(TestCase):
    """One name and one heading per collection, on every surface (D110.1).

    The sheet page and a card used to call the same collection two things -- the page said "Traits" and
    "Sleights", a card said "Ego Traits" and "Psi Sleights" (measured 2026-12-19) -- so the name and the
    heading live on one row now and every reader reads them there.
    """

    def test_every_collection_a_reader_asks_for_is_a_kind_with_a_heading(self):
        headings = collection_headings()
        for field in READOUT_FIELDS:
            self.assertIn(field, headings, "READOUT_FIELDS names a collection no kind holds")
            self.assertTrue(headings[field], "a collection with no heading would fall back to a guess")
        # The write path's map is these same eleven pairs, asked of the vocabulary (D110.2).
        for kind, field in line_fields().items():
            self.assertIn(field, headings, "line_fields() names a collection no kind holds: %s" % field)

    def test_the_vocabulary_reproduces_the_eleven_pairs(self):
        """The literal `LINE_FIELDS` was, verbatim -- now read off the table (D110.2).

        The expectation stays literal on purpose. Deriving it from the same rows the code reads would
        make this pin agree with whatever the code did: the value of the assertion is that these eleven
        spellings are the documents' own, written down where a reader can check them against the
        documents rather than against the code that reads them.
        """
        self.assertEqual(
            line_fields(),
            {
                "aptitude": "aptitudes",
                "skill": "skills",
                "morph": "morphs",
                "trait": "egoTraits",
                "sleight": "sleights",
                "gear": "gear",
                "language": "languages",
                "motivation": "motivations",
                "rep": "reputations",
                "skill_pack": "skillPacks",
                "substrain": "substrains",
            },
        )
        # Both directions come off the same rows, so one query answers the writer and the reader.
        self.assertEqual(kind_by_collection()["egoTraits"], "trait")
        self.assertEqual(len(kind_by_collection()), len(line_fields()))

    def test_a_card_and_the_page_call_a_collection_the_same_thing(self):
        shared = {
            "morphs": "morphs",
            "traits": "egoTraits",
            "sleights": "sleights",
            "substrains": "substrains",
            "gear": "gear",
            "skills": "skills",
        }
        for card_key, field in shared.items():
            self.assertEqual(collection_label(card_key), heading_for_collection(field), card_key)

    def test_the_two_surfaces_stopped_disagreeing(self):
        self.assertEqual(heading_for_collection("egoTraits"), "Ego Traits")
        self.assertEqual(heading_for_collection("sleights"), "Psi Sleights")
        self.assertEqual(collection_label("traits"), "Ego Traits")
        self.assertEqual(collection_label("sleights"), "Psi Sleights")
