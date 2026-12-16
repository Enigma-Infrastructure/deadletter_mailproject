"""D90: the official-pack door opens to the play layer, and the namer reads our table.

Two halves of one decision, both taken by Ari on 2026-12-16 (his answers are quoted in
docs/ep2-content-import.md section 18.6):

- the book packs are curated by **staff and Storytellers** -- ``roles.runs_the_play_layer``, the
  same rule the rest of the play layer asks;
- the authority for what a design is **called** is our table, so the sheet's namer consults it
  after the bundled export rather than stopping at the export (docs/play-layer.md Q19, decided).

The pins below ask both questions where they are answered, rather than through a page, because a
page can pass a check for a string it never contains (D85).

**What was not wired (D90; D91 closed it).** The sheet's read path takes the table's index
(`views._render_sheet_embed` and the revision page both pass `table_design_names()`). The rail's
summaries did not: their naming runs through seven `_rule_*` functions, so the index would have to
be threaded through all of them. **D91 (2026-12-16) threaded it** -- `sheet_history` takes `names`
and hands it down to the rules -- and closed the third path at the same time, the summary the export
and the review page read. The paragraph is kept because the shape of the seam is the thing worth
recording: a naming path is closed when the *surface* says the name, not when the resolver does.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import DesignPack, Ep2Entry
from spacemarches.services.character_sync_service import table_design_names
from spacemarches.services.design_pack_service import (
    can_edit_design_pack,
    ensure_canonical_design_packs,
)
from spacemarches.services.sheet_render_service import (
    _design_name,
    _placeholder_name,
    sheet_view,
)

User = get_user_model()


class TheDoorTests(TestCase):
    """Who may curate an official pack. Three states, and the third is what D90 changed."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.official = DesignPack.objects.get(slug="ep-crb")
        self.own = DesignPack.objects.get(slug=DesignPack.TIER_SPACEMARCHES)
        self.player = User.objects.create_user(username="door-player", password="pw-door-12345")
        self.storyteller = User.objects.create_user(
            username="door-st", password="pw-door-12345", is_st=True
        )
        self.staff = User.objects.create_user(
            username="door-staff", password="pw-door-12345", is_staff=True
        )
        self.unofficial = DesignPack.objects.create(
            slug="door-house-pack", name="House pack", owner=self.player
        )

    def test_a_book_pack_is_open_to_staff(self):
        self.assertTrue(can_edit_design_pack(self.staff, self.official))

    def test_a_book_pack_is_open_to_a_storyteller(self):
        """Not staff, no superuser flag -- and the table's staff for all that."""
        self.assertFalse(self.storyteller.is_staff)
        self.assertTrue(can_edit_design_pack(self.storyteller, self.official))

    def test_a_book_pack_is_closed_to_a_player(self):
        """The door is wider than it was; it is not a thoroughfare."""
        self.assertFalse(can_edit_design_pack(self.player, self.official))

    def test_a_book_pack_is_closed_to_a_stranger(self):
        from django.contrib.auth.models import AnonymousUser

        self.assertFalse(can_edit_design_pack(AnonymousUser(), self.official))
        self.assertFalse(can_edit_design_pack(None, self.official))

    def test_the_projects_own_pack_is_still_staff_only(self):
        """Unchanged by D90, and pinned so that stays a decision rather than an oversight."""
        self.assertTrue(can_edit_design_pack(self.staff, self.own))
        self.assertFalse(can_edit_design_pack(self.storyteller, self.own))
        self.assertFalse(can_edit_design_pack(self.player, self.own))

    def test_an_unofficial_pack_belongs_to_its_owner(self):
        """The third state, untouched: the owner, or staff."""
        self.assertTrue(can_edit_design_pack(self.player, self.unofficial))
        self.assertTrue(can_edit_design_pack(self.staff, self.unofficial))
        self.assertFalse(can_edit_design_pack(self.storyteller, self.unofficial))


class TheNamerReadsTheTableTests(TestCase):
    """Q19's naming half, decided: the table is the authority, and the match is exact."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.official = DesignPack.objects.get(slug="ep-copt")
        self.corpus_row = Ep2Entry.objects.create(
            design_pack=self.official,
            source="custom",
            pack="specialized-fabbers",
            entry_id="ep-copt:hypermesh-link",
            name="Hypermesh Link",
            entry_type="ware",
            category=Ep2Entry.CATEGORY_GEAR,
            description="Group mind-state, +1 Insight, can use Insight to borrow skills.",
            is_custom=True,
        )
        self.bare_id_row = Ep2Entry.objects.create(
            design_pack=self.official,
            source="custom",
            pack="substances",
            entry_id="vW9OmZaWgoVjJyzo",
            name="Freeq",
            entry_type="substance",
            category=Ep2Entry.CATEGORY_GEAR,
            is_custom=True,
        )

    def test_a_row_the_bundle_never_listed_is_named_from_the_table(self):
        """The walk's first case: a corpus id, `ep-crb:autocook`-shaped, showed as "Ep crb (unnamed)"."""
        names = table_design_names()
        self.assertEqual(
            _design_name({}, {}, self.corpus_row.entry_id, names=names), "Hypermesh Link"
        )

    def test_a_row_stored_under_a_bare_id_is_named_from_the_table(self):
        """The walk's second case: the line's reference is the row's own id, with no prefix."""
        names = table_design_names()
        self.assertEqual(_design_name({}, {}, self.bare_id_row.entry_id, names=names), "Freeq")

    def test_without_the_index_the_sheet_still_says_it_cannot_name_it(self):
        """The boundary, pinned: a renderer handed no table names nothing it does not already know.

        This is what keeps `sheet_render_service` a pure function of the document, and it is the
        property the first attempt at D90 broke -- twenty-eight pins that render without a database.
        """
        self.assertEqual(_design_name({}, {}, self.corpus_row.entry_id), "")
        self.assertEqual(_design_name({}, {}, self.bare_id_row.entry_id), "")

    def test_the_index_is_keyed_by_the_real_id_and_not_by_a_suffix(self):
        """No suffix scan: an id that merely *ends* like a row id is not that row."""
        names = table_design_names()
        self.assertIn(self.corpus_row.entry_id, names)
        self.assertNotIn("hypermesh-link", names)
        self.assertNotIn("notARealDesignKey", names)

    def test_a_uid_nothing_holds_is_still_refused(self):
        """The honest answer survives: no row, no name -- and never the uid as a name."""
        names = table_design_names()
        self.assertEqual(_design_name({}, {}, "ep-copt:not-a-real-design", names=names), "")
        placeholder = _placeholder_name("ep-copt:not-a-real-design")
        self.assertIn("unnamed", placeholder)
        self.assertNotIn("not-a-real-design", placeholder)

    def test_the_documents_own_name_still_wins(self):
        """The table is the last word, not the first: a name the document carries is kept.

        ``customName`` is the document's own name for the design (a player renaming a line), and it
        outranks both sources -- so a table lookup can never overwrite what a person typed.
        """
        entry = {"customName": "The house name", "design": {"uid": self.corpus_row.entry_id}}
        names = table_design_names()
        self.assertEqual(
            _design_name(entry, {}, self.corpus_row.entry_id, names=names), "The house name"
        )

    def test_the_rows_the_export_knows_still_answer_from_the_export(self):
        """Nothing that named a design yesterday names it differently today."""
        from spacemarches.services.character_sync_service import (
            _load_meshnet_design_lookup,
            design_name_by_uid,
        )

        bundled = _load_meshnet_design_lookup()
        key, row = next(iter(bundled.items()))
        self.assertEqual(design_name_by_uid(f"ep-crb:anytype:{key}"), row.get("name") or "")


class TheSheetReadsTheTableTests(TestCase):
    """The chain, not the resolver: a sheet rendered with the table's index names the row.

    The first attempt at D90 pinned the resolver and not the chain, and the chain was broken: the
    index stopped at ``_named_row`` and never reached the lookup, so the sheet still said
    "cannot name them" while every resolver pin was green. A pin that asserts the answer beats a
    pin that asserts the text of the thing computing it -- this one asks the sheet.
    """

    def setUp(self):
        ensure_canonical_design_packs()
        pack = DesignPack.objects.get(slug="ep-copt")
        self.row = Ep2Entry.objects.create(
            design_pack=pack,
            source="custom",
            pack="substances",
            entry_id="vW9OmZaWgoVjJyzo",
            name="Freeq",
            entry_type="substance",
            category=Ep2Entry.CATEGORY_GEAR,
            is_custom=True,
        )

    def document(self):
        """A sheet with one hand-submitted line, keyed by the row's own id."""
        return {"pointBuy": {"skills": {self.row.entry_id: {"points": 1}}}}

    def test_a_sheet_rendered_with_the_table_names_the_row(self):
        rows = sheet_view(self.document(), names=table_design_names())["skills"]
        self.assertEqual([(row["name"], row["named"]) for row in rows], [("Freeq", True)])
        self.assertEqual(rows[0]["placeholder"], "")

    def test_the_same_sheet_without_the_table_still_says_it_cannot_name_it(self):
        """The boundary again, from the other side: the honest answer when nothing is handed in."""
        rows = sheet_view(self.document())["skills"]
        self.assertEqual(rows[0]["name"], "")
        self.assertFalse(rows[0]["named"])
        self.assertIn("unnamed", rows[0]["placeholder"])

    def test_the_gap_text_is_gone_once_the_table_is_handed_in(self):
        """The sentence the walk read -- "this server cannot name them" -- depends on the same rows."""
        with_names = sheet_view(self.document(), names=table_design_names())
        without_names = sheet_view(self.document())
        self.assertNotIn("cannot name", " ".join(with_names["gaps"]))
        self.assertIn("cannot name", " ".join(without_names["gaps"]))
