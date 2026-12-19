"""D111.1: the merge command's rules, and the surface a merge has to leave working. Brief §127.8.

Every pin below asks the **command** -- its report and its writes -- rather than the rule functions, and
the last two ask the thing that actually matters: a reference a document states still resolving after the
row that stated it is gone. `docs/mesh-app.md` §127.8 is the rule set; the survivor is "the Django sided
row" (Ari's words), which is mechanically a row whose id is in our spelling, `ep-crb:` first.
"""

from __future__ import annotations

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import (
    DesignPack,
    Ep2Entry,
    Ep2EntryAlias,
    GeneratedCharacter,
    Sheet,
    SheetEntry,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.design_pack_service import ensure_canonical_design_packs
from spacemarches.services.sheet_entry_service import resolve_entry

User = get_user_model()

#: Our lane's spelling for a design: two parts, `ep-crb:` first.
OUR_ID = "ep-crb:arm-slide"
#: The other side: a bare key, which is what a document's uid carries as its third segment.
DOCUMENT_ID = "ySXzofJmeyT8Crst"


def row(entry_id, name="Arm Slide", *, pack="weapon-accessories", entry_type="", system=None,
        description="", category=Ep2Entry.CATEGORY_GEAR):
    """One compendium row. The defaults are the *stub* half of the `misc` pair §127 measured."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="bubz-ep2e",
        pack=pack,
        entry_id=entry_id,
        name=name,
        entry_type=entry_type,
        category=category,
        description=description,
        system=system or {},
    )


def report(rule, apply=False):
    """Run the command and hand back its report. `apply` is a flag, so it is passed as one."""
    out = StringIO()
    call_command("merge_design_pairs", rule=rule, apply=apply, stdout=out)
    return out.getvalue()


def a_sheet_with_a_line(reference):
    """A stored sheet line, because the report's citation count is read off the rows themselves."""
    owner = User.objects.create_user(username="merge-owner", password="pw-merge-12345")
    character = GeneratedCharacter.objects.create(
        user=owner,
        character_name="Merge Probe",
        source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
        raw_data={"pointBuy": {"name": "i_Merge"}},
        status=GeneratedCharacter.STATUS_COMPLETED,
    )
    ensure_dossier_for_character(character)
    sheet = Sheet.objects.create(dossier=character.dossier, character=character, source="pointbuy")
    return SheetEntry.objects.create(
        sheet=sheet,
        kind=SheetEntry.KIND_GEAR,
        reference=reference,
        payload={"name": "Arm Slide"},
        source=SheetEntry.SOURCE_HAND_SUBMITTED,
    )


class StubRuleTests(TestCase):
    """A row that states nothing beside the row that states the design."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.survivor = row(OUR_ID, entry_type="weapon-accessory", system={"complexity": 1})
        self.stub = row(DOCUMENT_ID)

    def test_the_report_names_the_survivor_the_alias_and_changes_nothing(self):
        text = report("stub")
        self.assertIn("1 pair(s), 0 refused", text)
        self.assertIn(OUR_ID, text)
        self.assertIn(DOCUMENT_ID, text)
        self.assertIn("report only: nothing was written", text)
        self.assertEqual(Ep2EntryAlias.objects.count(), 0)
        self.assertEqual(Ep2Entry.objects.count(), 2)

    def test_applying_merges_the_pair_and_leaves_the_document_id_resolving(self):
        self.assertEqual(resolve_entry(DOCUMENT_ID), self.stub)
        call_command("merge_design_pairs", rule="stub", apply=True, stdout=StringIO())
        self.assertFalse(Ep2Entry.objects.filter(entry_id=DOCUMENT_ID).exists())
        self.assertEqual(Ep2EntryAlias.objects.get(alias=DOCUMENT_ID).entry_id, self.survivor.pk)
        # The one that matters: the spelling a document used still names the design.
        self.assertEqual(resolve_entry(DOCUMENT_ID), self.survivor)
        self.assertEqual(resolve_entry(OUR_ID), self.survivor)

    def test_a_second_run_finds_nothing_because_the_pair_is_gone(self):
        call_command("merge_design_pairs", rule="stub", apply=True, stdout=StringIO())
        self.assertIn("0 pair(s), 0 refused", report("stub"))

    def test_a_third_row_sharing_the_name_is_refused_even_with_apply(self):
        row("ep-crb:arm-slide-mk2", name="Arm Slide", entry_type="weapon-accessory")
        text = report("stub")
        self.assertIn("refused", text)
        self.assertIn("shares its name with 2 rows", text)
        applied = report("stub", apply=True)
        self.assertIn("0 pair(s), 1 refused", applied)
        self.assertEqual(Ep2Entry.objects.count(), 3, "a refusal must apply nothing")

    def test_a_pair_whose_own_row_states_nothing_is_refused(self):
        """The stub holds our id and the content is on the bare key: there is no survivor to prefer."""
        Ep2Entry.objects.all().delete()
        ours_but_empty = row(OUR_ID)
        states_it = row(DOCUMENT_ID, entry_type="weapon-accessory", system={"complexity": 1})
        text = report("stub")
        self.assertIn("1 refused", text)
        self.assertIn("our lane owns states nothing", text)
        call_command("merge_design_pairs", rule="stub", apply=True, stdout=StringIO())
        self.assertEqual(Ep2Entry.objects.count(), 2)
        self.assertEqual(resolve_entry(DOCUMENT_ID), states_it)
        self.assertEqual(resolve_entry(OUR_ID), ours_but_empty)

    def test_the_report_states_how_many_lines_spell_each_side(self):
        a_sheet_with_a_line(DOCUMENT_ID)
        text = report("stub")
        self.assertIn("(1 references, survivor has 0)", text)


class ArticleRuleTests(TestCase):
    """A `special` row against the sub-strain whose name differs only by a leading article."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.row = row("4x2zB4cTZd8gw1yN", name="Architect", pack="psi-sub-strains",
                       entry_type="psi", category=Ep2Entry.CATEGORY_SPECIAL,
                       system={"strain": "architect"})
        self.sub = row("ep-crb:exovirusSubstrain:lsNJB6Qdq1yK3jm8", name="The Architect",
                       pack="psi-substrains", entry_type="psi-substrain",
                       category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
                       system={"strain": "architect", "freeSleightOptions": []})

    def test_the_pair_is_found_across_the_article(self):
        text = report("article")
        self.assertIn("1 pair(s), 0 refused", text)
        self.assertIn("exovirusSubstrain:lsNJB6Qdq1yK3jm8", text)
        self.assertIn("4x2zB4cTZd8gw1yN", text)

    def test_the_document_spelling_resolves_to_the_substrain_before_and_after(self):
        """`exovirusSubstrain:ep-crb:<corpus key>` is what the premade documents state."""
        stated = "exovirusSubstrain:ep-crb:4x2zB4cTZd8gw1yN"
        self.assertEqual(resolve_entry(stated), self.row)
        call_command("merge_design_pairs", rule="article", apply=True, stdout=StringIO())
        self.assertFalse(Ep2Entry.objects.filter(pk=self.row.pk).exists())
        self.assertEqual(resolve_entry(stated), self.sub, "the document's own spelling must survive")
        self.assertEqual(resolve_entry("4x2zB4cTZd8gw1yN"), self.sub)

    def test_two_variants_of_one_text_take_the_corpus_text_and_keep_the_other(self):
        """Ari's ruling (2026-12-19): the corpus's text is the design. The other text is kept, not lost."""
        Ep2Entry.objects.all().delete()
        corpus = row("4x2zB4cTZd8gw1yN", name="Architect", pack="psi-sub-strains", entry_type="psi",
                     category=Ep2Entry.CATEGORY_SPECIAL,
                     description="Your infection is a ravenous, bloodthirsty monster, yearning to break free.")
        ours = row("ep-crb:exovirusSubstrain:lsNJB6Qdq1yK3jm8", name="The Architect",
                   pack="psi-substrains", entry_type="psi-substrain",
                   category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
                   description="Your infection is a ravenous, bloodthirsty monster, yearning.")
        ours_own_text = ours.description
        text = report("article")
        self.assertIn("1 pair(s), 0 refused", text)
        self.assertIn("the corpus's text wins", text)
        self.assertIn("survivor 61 chars, corpus 75 chars", text)
        applied = report("article", apply=True)
        self.assertIn("merged 1 pair(s), skipped 0", applied)
        survivor = Ep2Entry.objects.get(pk=ours.pk)
        self.assertEqual(survivor.description, corpus.description)
        self.assertEqual(survivor.system["supersededDescription"], ours_own_text)
        self.assertEqual(resolve_entry("4x2zB4cTZd8gw1yN"), survivor)

    def test_two_designs_that_share_no_opening_are_still_refused(self):
        """The ruling is about which of one text's variants wins; two designs still stop."""
        Ep2Entry.objects.all().delete()
        row("4x2zB4cTZd8gw1yN", name="Architect", pack="psi-sub-strains", entry_type="psi",
            category=Ep2Entry.CATEGORY_SPECIAL,
            description="A cold intelligence watches from behind your eyes.")
        row("ep-crb:exovirusSubstrain:lsNJB6Qdq1yK3jm8", name="The Architect", pack="psi-substrains",
            entry_type="psi-substrain", category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
            description="Your infection is a ravenous, bloodthirsty monster.")
        text = report("article")
        self.assertIn("REFUSED", text)
        self.assertIn("a person picks which text", text)
        applied = report("article", apply=True)
        self.assertIn("merged 0 pair(s), skipped 1", applied)
        self.assertEqual(Ep2Entry.objects.count(), 2)
        self.assertEqual(Ep2EntryAlias.objects.count(), 0)

    def test_a_substrain_with_no_partner_is_not_a_pair(self):
        row("ep-crb:the-swarm", name="The Swarm", pack="psi-substrains", entry_type="psi-substrain",
            category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN)
        self.assertIn("1 pair(s)", report("article"))
