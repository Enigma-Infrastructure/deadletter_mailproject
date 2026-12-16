"""D91: the three naming paths, closed.

Section 86's brief (docs/mesh-app.md) audited the three places a design's name is asked for, and
measured that D90 had wired exactly one of them:

- the sheet's read view -- done in D90;
- the rail's summaries (``sheet_event_service``);
- the summary the export, the hub's card and the review page read
  (``character_sync_service.extract_point_buy_summary``).

The third failed **silently**. Its five collections were built ``if label:`` -- a collection entry
nothing could name was not shown as unnamed, it was *absent*. A morph could be on the sheet and
missing from the export with nothing anywhere saying anything was missing.

Each pin below asks a **surface** for its answer rather than the resolver behind it: the rail's
summary string, the stored summary, the export's HTML, the review page's HTML. A pin that asserts
the resolver is not a pin that asserts the sheet -- D90's lesson, and the reason D90's first
attempt was green over a broken chain.
"""
from __future__ import annotations

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DesignPack,
    Ep2Entry,
    GeneratedCharacter,
    SheetRevision,
)
from spacemarches.services.character_sync_service import (
    design_display_name,
    export_generated_character_html,
    export_generated_character_markdown,
    extract_point_buy_summary,
    save_generated_character,
    table_design_names,
)
from spacemarches.services.design_pack_service import ensure_canonical_design_packs
from spacemarches.services.sheet_history_service import sheet_history

User = get_user_model()

#: A row of our table the bundled export never listed -- the shape the walk found.
CORPUS_ID = "ep-copt:hypermesh-link"
CORPUS_NAME = "Hypermesh Link"


def corpus_row():
    """The table's own row for the design the pins below ask about."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-copt"),
        source="custom",
        pack="specialized-fabbers",
        entry_id=CORPUS_ID,
        name=CORPUS_NAME,
        entry_type="ware",
        category=Ep2Entry.CATEGORY_GEAR,
        description="Group mind-state, +1 Insight.",
        is_custom=True,
    )


def document_with_morph(uid: str = CORPUS_ID):
    """A point-buy document whose morph is the design named by ``uid``."""
    return {
        "pointBuy": {
            "name": "i_Specter",
            "morphs": {uid: {"design": {"uid": uid}}},
            "egoTraits": {},
            "skills": {},
        }
    }


class TheResolverAnswersInOneOrder(SimpleTestCase):
    """One order, three surfaces: the document's own name, then the table, then nothing."""

    def test_the_document_names_a_design_before_the_table_is_asked(self):
        """A name a person typed outranks both sources -- the table can never overwrite it."""
        entry = {"customName": "The house name", "design": {"uid": CORPUS_ID}}
        self.assertEqual(
            design_display_name(entry, {}, CORPUS_ID, names={CORPUS_ID: CORPUS_NAME}),
            "The house name",
        )

    def test_the_table_names_a_design_the_document_cannot(self):
        """The second source: our row is the authority for what a design is called."""
        self.assertEqual(
            design_display_name({"design": {"uid": CORPUS_ID}}, {}, CORPUS_ID, names={CORPUS_ID: CORPUS_NAME}),
            CORPUS_NAME,
        )

    def test_nothing_names_a_design_the_table_does_not_know(self):
        """The honest answer survives: no row, no name -- and never the uid as a name."""
        self.assertEqual(design_display_name({"design": {"uid": "ep-copt:not-real"}}, {}, "ep-copt:not-real"), "")

    def test_a_uid_is_never_returned_as_a_name(self):
        """The last resort used to be the uid's own words. It is not a name; it is the thing."""
        uid = "ep-copt:not-real"
        self.assertEqual(design_display_name({"design": {"uid": uid}}, {}, uid), "")


class TheSummaryKeepsWhatItCannotName(SimpleTestCase):
    """The silent failure, closed: an entry nothing can name is kept, not dropped."""

    def test_the_summary_names_a_morph_from_the_table(self):
        summary = extract_point_buy_summary(
            document_with_morph(), names={CORPUS_ID: CORPUS_NAME}
        )
        self.assertEqual(summary["morphs"], [CORPUS_NAME])

    def test_the_summary_keeps_an_entry_nothing_can_name(self):
        """Before D91 this list was empty for an unnameable morph, and empty means absent."""
        summary = extract_point_buy_summary(document_with_morph("ep-copt:not-real"))
        self.assertEqual(len(summary["morphs"]), 1)
        self.assertIn("unnamed", summary["morphs"][0])

    def test_the_summary_keeps_the_entry_with_or_without_the_table(self):
        """The table changes what a reader is told, never whether the entry is there."""
        with_table = extract_point_buy_summary(
            document_with_morph(), names={CORPUS_ID: CORPUS_NAME}
        )
        without_table = extract_point_buy_summary(document_with_morph())
        self.assertEqual(len(with_table["morphs"]), 1)
        self.assertEqual(len(without_table["morphs"]), 1)
        self.assertNotEqual(with_table["morphs"], without_table["morphs"])


class TheRailNamesFromTheTable(TestCase):
    """The rail's own summary string, asked of the rail and not of the resolver."""

    def setUp(self):
        ensure_canonical_design_packs()
        corpus_row()
        self.owner = User.objects.create_user(username="rail-names", password="pw-rail-names-12345")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Specter", slug="specter-names"
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Specter",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=document_with_morph(),
            summary={"character_name": "Specter"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        SheetRevision.objects.create(
            character=self.sheet,
            revision=1,
            document=document_with_morph(),
            changes=[
                {
                    "path": f"pointBuy.morphs.{CORPUS_ID}",
                    "op": "added",
                    "after": {"design": {"uid": CORPUS_ID}},
                }
            ],
            saved_by=self.owner,
        )

    def test_a_rail_line_names_the_design_the_table_knows(self):
        history = sheet_history(self.sheet, names=table_design_names())
        line = history["undated"][0]
        self.assertIn(CORPUS_NAME, line.summary)

    def test_without_the_index_the_rail_says_what_it_can(self):
        """The old behaviour, pinned so the difference is visible rather than assumed."""
        history = sheet_history(self.sheet)
        line = history["undated"][0]
        self.assertNotIn(CORPUS_NAME, line.summary)
        self.assertIn("a morph", line.summary)


class TheSavedSummaryCarriesTheNames(TestCase):
    """The stored summary, which is what the export, the hub's card and the review page read."""

    def setUp(self):
        ensure_canonical_design_packs()
        corpus_row()
        self.owner = User.objects.create_user(username="save-names", password="pw-save-names-12345")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Specter", slug="specter-save-names"
        )
        self.character, _ = save_generated_character(
            self.owner,
            character_name="Specter",
            raw_data=document_with_morph(),
            dossier_id=self.dossier.pk,
        )

    def test_a_saved_character_carries_the_table_names(self):
        self.assertEqual(self.character.summary["morphs"], [CORPUS_NAME])

    def test_the_export_shows_the_name(self):
        html = export_generated_character_html(self.character)
        self.assertIn(CORPUS_NAME, html)

    def test_the_markdown_export_shows_the_name(self):
        text = export_generated_character_markdown(self.character)
        self.assertIn(CORPUS_NAME, text)


class TheReviewPageShowsTheName(TestCase):
    """The page a reader actually opens. The chain, end to end, in one assertion."""

    def setUp(self):
        ensure_canonical_design_packs()
        corpus_row()
        self.owner = User.objects.create_user(username="review-names", password="pw-review-names-12345")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Specter", slug="specter-review-names"
        )
        self.character, _ = save_generated_character(
            self.owner,
            character_name="Specter",
            raw_data=document_with_morph(),
            dossier_id=self.dossier.pk,
        )

    def page(self):
        self.client.force_login(self.owner)
        return self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.character.pk})
        ).content.decode()

    def test_the_page_shows_the_name_the_table_holds(self):
        self.assertIn(CORPUS_NAME, self.page())

    def test_the_page_reads_the_stored_summary(self):
        """The page reads the stored copy, so the writer is what names it -- and what has to name it.

        This is also the seam the backfill works at: a character saved before D91 carries a summary
        with the morph *missing* rather than unnamed, and no page can recover that on its own.
        """
        self.character.summary = {"character_name": "Specter", "morphs": ["White Vixen"]}
        self.character.save(update_fields=["summary"])
        self.assertIn("White Vixen", self.page())
        self.assertNotIn(CORPUS_NAME, self.page())


class TheBackfillNamesTheOldCharacters(TestCase):
    """A character saved before D91: its summary lost the entry, and only a backfill finds it."""

    def setUp(self):
        ensure_canonical_design_packs()
        corpus_row()
        self.owner = User.objects.create_user(username="backfill-names", password="pw-backfill-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Specter",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=document_with_morph(),
            # What a writer that could not name the morph left behind: the entry is *absent*, not
            # unnamed. No page can tell an absent entry from a character with no morph.
            summary={"character_name": "Specter", "morphs": []},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )

    def test_the_command_reports_without_writing(self):
        out = StringIO()
        call_command("resummarise_characters", stdout=out)
        self.assertIn("Report only", out.getvalue())
        self.character.refresh_from_db()
        self.assertEqual(self.character.summary["morphs"], [])

    def test_the_command_writes_when_told_to(self):
        out = StringIO()
        call_command("resummarise_characters", **{"apply": True}, stdout=out)
        self.character.refresh_from_db()
        self.assertEqual(self.character.summary["morphs"], [CORPUS_NAME])

    def test_the_page_shows_the_name_after_the_backfill(self):
        """The chain end to end: the command, the stored summary, the page a reader opens."""
        call_command("resummarise_characters", **{"apply": True}, stdout=StringIO())
        self.client.force_login(self.owner)
        html = self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.character.pk})
        ).content.decode()
        self.assertIn(CORPUS_NAME, html)

    def test_a_character_that_is_already_right_is_left_alone(self):
        """The backfill rewrites only what differs: a summary the writer would have written stays."""
        self.character.summary = extract_point_buy_summary(
            document_with_morph(), names=table_design_names()
        )
        self.character.summary["character_name"] = "Specter"
        self.character.save(update_fields=["summary"])
        out = StringIO()
        call_command("resummarise_characters", **{"apply": True}, stdout=out)
        self.assertIn("Re-summarised 0 character(s)", out.getvalue())
