"""D101: no culling -- every surface shows the whole sheet. Brief §108.

Ari: *"All sheets of a character need to show all information (culling is not good -- unless
explicitly in 'secrets')."*

Measured before this slice: the summary behind the export, the hub's card and the review page had
**no gear** (Dante carries 15 rows and a 1,315-character export named none of them), **no async box**,
and the skill list replaced by its count; five collections were silently truncated (`morphs[:10]`,
`traits[:20]`, `sleights[:20]`, `languages[:15]`, `motivations[:10]`); and the sheet's own read only
showed the collections its one list named -- which is why an async's box was invisible until D100.

Each pin asks a surface for its answer: the export's text, the summary the export reads, the sheet's
readout sections. (Note for the record: §108.1 said the sheet's read had no key for skill packs. It
does -- `_readouts` builds that section itself -- and that claim is corrected in place, because the
instrument there was the view model's top-level keys rather than the sections it renders.)
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import DesignPack, Ep2Entry, GeneratedCharacter
from spacemarches.services.character_sync_service import (
    ensure_dossier_for_character,
    export_generated_character_html,
    export_generated_character_markdown,
    extract_point_buy_summary,
    summary_for_export,
    table_design_names,
)
from spacemarches.services.design_pack_service import ensure_canonical_design_packs
from spacemarches.services.sheet_entry_service import live_document_of
from spacemarches.services.sheet_render_service import sheet_view

User = get_user_model()


def design(entry_id, name, category=Ep2Entry.CATEGORY_GEAR, pack="gear"):
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="meshnet",
        pack=pack,
        entry_id=entry_id,
        name=name,
        entry_type="ware",
        category=category,
    )


def rich_document():
    """A point-buy document carrying every collection, including one nothing knows by name."""
    return {
        "type": "point-buy-exported",
        "pointBuy": {
            "name": "i_Curi",
            "fullName": "Curi Two",
            "concept": "C" * 900,
            "gear": {f"gear:{n}": {"design": {"uid": f"gear:{n}"}} for n in range(15)},
            "skills": {f"skill:{n}": {"design": {"uid": f"skill:{n}"}} for n in range(12)},
            "morphs": {f"morph:{n}": {"design": {"uid": f"morph:{n}"}} for n in range(25)},
            "sleights": {"sleight:1": {"design": {"uid": "sleight:1"}}},
            "substrains": {"sub:1": {"design": {"uid": "sub:1"}}},
            "languages": [f"Language {n}" for n in range(20)],
            "motivations": {f"mot:{n}": {"cause": f"Cause {n}", "supportCause": True} for n in range(15)},
            "reputations": {"rep:1": {"score": 30}},
            "expertTraining": {"x:1": {"design": {"uid": "x:1"}}},
            "currentStep": 4,
            "config": {"theme": "dark"},
        },
    }


class TheExportShowsWhatTheSheetHas(TestCase):
    """The surface Ari named: a character's own sheet, exported."""

    def setUp(self):
        ensure_canonical_design_packs()
        for n in range(3):
            design(f"gear:{n}", f"Gear Item {n}")

    def character(self, summary=None, raw=None):
        owner = User.objects.create_user(username="cull-owner", password="pw-no-culling-12345")
        c = GeneratedCharacter.objects.create(
            user=owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=raw if raw is not None else rich_document(),
            summary=summary if summary is not None else {"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(c)
        return c

    def test_the_export_names_gear(self):
        text = export_generated_character_markdown(self.character())
        self.assertIn("## Gear", text)
        self.assertIn("Gear Item 0", text)

    def test_the_export_keeps_the_skill_list_and_not_only_its_count(self):
        """Twelve skills, twelve lines -- an entry the table cannot name still shows as unnamable."""
        text = export_generated_character_markdown(self.character())
        self.assertIn("## Skills", text)
        block = text.split("## Skills")[1].split("## ")[0].strip().splitlines()
        self.assertEqual(len(block), 12)
        self.assertTrue(all(line.startswith("- ") for line in block))

    def test_nothing_is_truncated(self):
        """Twenty-five morphs, twenty languages, fifteen motivations: all of them."""
        c = self.character()
        summary = extract_point_buy_summary(live_document_of(c), names=table_design_names())
        self.assertEqual(len(summary["morphs"]), 25)
        self.assertEqual(len(summary["languages"]), 20)
        self.assertEqual(len(summary["motivations"]), 15)
        self.assertEqual(len(summary["gear"]), 15)
        self.assertEqual(len(summary["skills"]), 12)
        self.assertEqual(len(summary["concept"]), 900)
        self.assertEqual(len(export_generated_character_markdown(c).split("## Morphs")[1].split("##")[0].strip().splitlines()), 25)

    def test_the_async_box_is_in_the_export(self):
        text = export_generated_character_markdown(self.character())
        self.assertIn("## Async Powers", text)

    def test_a_stored_summary_written_before_this_slice_is_filled_and_not_replaced(self):
        """Only what is missing is added: every saved value stays as it was saved."""
        c = self.character(summary={"character_name": "The Saved Name", "concept": "Saved concept"})
        filled = summary_for_export(c)
        self.assertEqual(filled["character_name"], "The Saved Name")
        self.assertEqual(filled["concept"], "Saved concept")
        self.assertEqual(len(filled["gear"]), 15)
        self.assertIn("Gear Item 0", export_generated_character_html(c))

    def test_a_character_with_no_record_still_exports(self):
        c = self.character(raw={}, summary={})
        self.assertIn("Curi", export_generated_character_markdown(c))


class TheSheetReadShowsWhatTheDocumentCarries(TestCase):
    """The other surface: the sheet's own read, which is where 'the page does not show X' kept landing."""

    def setUp(self):
        ensure_canonical_design_packs()
        design("x:1", "Expert Training", category=Ep2Entry.CATEGORY_KNOW_SKILL, pack="know-skills")
        design("sub:1", "The Architect", category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN, pack="psi-substrains")

    def test_a_collection_no_list_names_is_shown_under_its_own_name(self):
        view = sheet_view(rich_document(), names=table_design_names())
        headings = [section["heading"] for section in view["readouts"]]
        self.assertIn("expertTraining", headings)
        self.assertIn("Async Powers", headings)

    def test_every_collection_the_document_carries_reaches_a_section(self):
        """One heading per collection -- and the process keys are the whole of what is left out."""
        document = rich_document()
        headings = [section["heading"] for section in sheet_view(document, names=table_design_names())["readouts"]]
        # D110.1, 2026-12-19: the keys are the **document's** spelling and the headings are the
        # vocabulary's. Two corrections here. (1) `traits` was a **summary** key, absent from every
        # document, so `pointBuy.get("traits")` was always falsy and that entry never ran: the same
        # test could not have caught the collection going missing. The document spells it `egoTraits`.
        # (2) The headings are literal on purpose -- asking the table for them would make this pin agree
        # with whatever the renderer did -- and the rename means two of them gained a word.
        expected = {
            "morphs": "Morphs",
            "egoTraits": "Ego Traits",
            "sleights": "Psi Sleights",
            "substrains": "Async Powers",
            "gear": "Gear",
            "languages": "Languages",
            "motivations": "Motivations",
            "expertTraining": "expertTraining",
        }
        for key, heading in expected.items():
            if document["pointBuy"].get(key):
                self.assertIn(heading, headings, f"{key} reached no section")
        # The builder's own state, and only that. (`skills`, `reputations` and the aptitudes are read by
        # the view's own panels; the read does not repeat them -- `ALREADY_SHOWN`.)
        for key in ("currentStep", "config"):
            self.assertNotIn(key, headings)
