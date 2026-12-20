"""Pins for a sheet's rows: what a line names, what it keeps, and what it keeps when the target goes.

Slice 1 of D72 (`docs/mesh-app.md` 54). The renderer is not re-pointed here, so nothing in this file
asserts what the sheet *displays*; these are the model's own invariants, and the ones the converter
and the renderer change will lean on.
"""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from spacemarches.models import (
    CharacterDossier,
    Ep2Entry,
    GeneratedCharacter,
    Sheet,
    SheetEntry,
)
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.sheet_entry_service import (
    document_of,
    document_to_rows,
    resolve_entries,
    resolve_entry,
    rows_to_document,
    write_sheet,
)

User = get_user_model()

#: A document of every shape a point-buy export arrives in: both key families of aptitude, skills
#: keyed by identity and by name and one nothing can read, a gear list holding a string and a design,
#: and the collections the renderer reads through its fallback chain.
RICH = {
    "type": "point-buy-exported",
    "pointBuy": {
        "aptitudes": {"cog": 15, "int": 10, "ref": 15},
        "flexPoints": 1,
        "description": "A character",
        "skills": {
            "activeSkill:ep-crb:7O13YYJMcejRbw1T": {
                "design": {"uid": "activeSkill:ep-crb:7O13YYJMcejRbw1T"},
                "points": 90,
                "type": "activeSkill",
            },
            "Athletics": 40,
            "Fray": {"points": 0},
            "knowSkill:ep-crb:notARealDesignKey": {"points": 10},
        },
        "morphs": {
            "morph:ep-crb:7O13YYJMcejRbw1T": {
                "design": {"uid": "morph:ep-crb:7O13YYJMcejRbw1T"},
                "points": 2,
            }
        },
        "egoTraits": {"Ambidextrous": {"name": "Ambidextrous"}},
        "sleights": {"sleight:ep-crb:y": {"customName": "Quick Draw"}},
        "gear": ["Grip Pads", {"gear:ep-crb:z": {"points": 1}}],
        "languages": ["Japanese", "Cantonese"],
        "motivations": {"m1": {"cause": "Acceptance", "supportCause": True}},
        "skillPacks": {"background": {"design": {"uid": "skillPack:ep-crb:bg"}}},
        "reputations": {"r-rep": {"score": 40, "isTracked": True}},
    },
}

#: A document that is nothing but lines: neither wrapped in `pointBuy` nor carrying a `lifePath`.
#: The renderer reads one as a point-buy document made of the document itself, and its lines are at
#: the root because of it.
LINES_ONLY = {
    "aptitudes": {"cog": 10},
    "skills": {"Athletics": 40},
    "gear": ["Grip Pads"],
}


class SheetEntryModelTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="sheet-entry-owner",
            password="not-a-real-password",
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Row Holder",
            slug="row-holder-sheet-entry",
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Row Holder Sheet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )
        self.sheet = Sheet.objects.create(
            dossier=self.dossier,
            character=self.character,
            source=SheetEntry.SOURCE_POINTBUY,
        )

    def test_a_line_may_carry_its_own_content_with_no_entry_behind_it(self):
        """A custom line is a line: its own fields, with nothing in the compendium behind it.

        This is the "custom fields" half of the premise, and it has to stand on its own -- a sheet
        a player typed in has no compendium entry to point at and is not therefore second class.
        """
        row = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_MOTIVATION,
            payload={"cause": "Acceptance", "supportCause": True},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.assertIsNone(row.entry)
        self.assertEqual(row.payload["cause"], "Acceptance")
        self.assertEqual(row.source, "hand_submitted")

    def test_a_line_may_name_a_compendium_entry(self):
        """The compendium half of the premise: a line links, and does not restate the name."""
        entry = Ep2Entry.objects.create(
            entry_id="activeSkill:ep-crb:test-fray",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
        )
        row = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_SKILL,
            entry=entry,
            reference="activeSkill:ep-crb:test-fray",
            points=90,
            source=SheetEntry.SOURCE_IMPORT,
        )
        self.assertEqual(row.entry.name, "Fray")
        # The row carries an identity and a number, and no name of its own: the name it shows is
        # the entry's, which is the difference between a link and a copy.
        self.assertNotIn("Fray", row.reference)
        self.assertEqual(row.payload, {})

    def test_deleting_the_entry_leaves_the_reference_behind_to_report(self):
        """An unmatched reference has to stay *sayable*, so the link is SET_NULL, not a cascade.

        The alternative -- refusing the delete -- would put a player's sheet in the way of
        reseeding the corpus, and a cascade would take the line off the sheet without a word.
        """
        entry = Ep2Entry.objects.create(
            entry_id="gear:ep-crb:test-grip-pads",
            name="Grip Pads",
            category=Ep2Entry.CATEGORY_GEAR,
            pack="ep-crb",
        )
        row = SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            entry=entry,
            reference="gear:ep-crb:test-grip-pads",
            source=SheetEntry.SOURCE_IMPORT,
        )
        entry.delete()
        row.refresh_from_db()
        self.assertIsNone(row.entry)
        self.assertEqual(row.reference, "gear:ep-crb:test-grip-pads")

    def test_deleting_the_dossier_takes_its_sheets_and_their_lines_with_it(self):
        """The dossier owns the sheet (BD1), so its removal is what takes the lines along."""
        SheetEntry.objects.create(
            sheet=self.sheet,
            kind=SheetEntry.KIND_GEAR,
            source=SheetEntry.SOURCE_POINTBUY,
        )
        self.dossier.delete()
        self.assertEqual(SheetEntry.objects.count(), 0)
        self.assertEqual(Sheet.objects.count(), 0)

    def test_deleting_the_character_leaves_the_sheet_standing_unnamed(self):
        """Removing the actor does not remove the tracked entity's sheet."""
        self.character.delete()
        sheet = Sheet.objects.get(pk=self.sheet.pk)
        self.assertIsNone(sheet.character_id)
        self.assertEqual(sheet.dossier_id, self.dossier.pk)

    def test_a_sheet_can_have_no_actor_at_all(self):
        """A location's or a polity's sheet -- the reason the owner is the dossier."""
        sheet = Sheet.objects.create(
            dossier=self.dossier,
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.assertIsNone(sheet.character_id)
        self.assertEqual(list(self.dossier.sheets.order_by("id")), [self.sheet, sheet])

    def test_a_dossier_may_hold_several_sheets(self):
        """One per actor: the snapshot model's *each sheet is an actor of the larger bucket*."""
        other = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Second Actor",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )
        Sheet.objects.create(
            dossier=self.dossier,
            character=other,
            source=SheetEntry.SOURCE_POINTBUY,
        )
        self.assertEqual(self.dossier.sheets.count(), 2)

    def test_a_character_has_one_sheet(self):
        """One per actor still holds: a second for the same actor is a mistake, not a snapshot."""
        with self.assertRaises(IntegrityError):
            Sheet.objects.create(
                dossier=self.dossier,
                character=self.character,
                source=SheetEntry.SOURCE_POINTBUY,
            )

    def test_writing_a_sheet_for_a_character_with_no_hub_is_refused(self):
        """No hub means no owner, and an unowned sheet would be unreachable."""
        rootless = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=None,
            character_name="Hubless",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )
        with self.assertRaises(ValueError):
            write_sheet(rootless, document_to_rows(LINES_ONLY, source=SheetEntry.SOURCE_IMPORT))

    def test_lines_come_back_in_the_order_they_went_in(self):
        """A readout list is shown in the document's order, so the rows have to keep it.

        Skills are re-sorted by the renderer and skill packs have fixed slots, but a gear list or a
        language list is shown in the order the document held it, and no row has a sortable label
        to fall back on.
        """
        made = [
            SheetEntry.objects.create(
                sheet=self.sheet,
                kind=SheetEntry.KIND_GEAR,
                payload={"name": name},
                source=SheetEntry.SOURCE_POINTBUY,
            )
            for name in ("Grip Pads", "Smartlink", "Vacsuit")
        ]
        self.assertEqual(
            [row.pk for row in SheetEntry.objects.filter(sheet=self.sheet)],
            [row.pk for row in made],
        )


class SheetConversionTests(TestCase):
    """The converter's round trip, which is the pin the rest of D72 leans on.

    It asserts *equality with the document*, not that the two render alike: a reading that is only
    render-equivalent leaves no way to tell a lossless conversion from one that lost something the
    sheet happened not to show.
    """

    def test_a_document_round_trips_through_its_rows_exactly(self):
        conversion = document_to_rows(RICH, source=SheetEntry.SOURCE_POINTBUY)
        self.assertEqual(rows_to_document(conversion), RICH)

    def test_a_document_that_is_only_lines_round_trips_from_the_rows_alone(self):
        """With no remainder to lean on, every line still has to come back on its own."""
        conversion = document_to_rows(LINES_ONLY, source=SheetEntry.SOURCE_POINTBUY)
        self.assertEqual(conversion.remainder, {})
        self.assertEqual(rows_to_document(conversion), LINES_ONLY)

    def test_the_life_path_half_round_trips_and_keeps_its_audit_trail(self):
        """A morph the point-buy half does not hold is read from the sheet half, and goes back there.

        The life path's own history is not a line and is not read as one, so it rides in the
        remainder rather than being mistaken for a collection of designs.
        """
        document = {
            "pointBuy": {"aptitudes": {"cog": 10}},
            "lifePath": {
                "sheet": {"morphs": {"morph:ep-crb:shell": {"name": "A shell"}}},
                "history": [{"step": 4, "table": "background", "roll": 7}],
            },
        }
        conversion = document_to_rows(document, source=SheetEntry.SOURCE_LIFEPATH)
        self.assertEqual([row["kind"] for row in conversion.rows], ["aptitude", "morph"])
        self.assertEqual(conversion.rows[1]["provenance"]["half"], "sheet")
        self.assertEqual(rows_to_document(conversion), document)

    def test_the_rows_link_by_reference_rather_than_repeating_a_name(self):
        """The reference is the identity as stated, which is what the compendium is asked about."""
        conversion = document_to_rows(RICH, source=SheetEntry.SOURCE_POINTBUY)
        skills = {row["reference"]: row for row in conversion.rows if row["kind"] == "skill"}
        self.assertIn("activeSkill:ep-crb:7O13YYJMcejRbw1T", skills)
        self.assertEqual(skills["activeSkill:ep-crb:7O13YYJMcejRbw1T"]["points"], 90)
        # A skill the document keyed by name names no design, so it has no reference to resolve.
        named = [row for row in conversion.rows if row["kind"] == "skill" and row["reference"] == ""]
        self.assertEqual(named[0]["payload"]["name"], "Athletics")

    def test_a_line_nothing_can_read_is_kept_and_reported(self):
        """An unreadable shape is not the same as a missing line, and neither is dropped in silence."""
        document = {"pointBuy": {"skills": {"Athletics": ["not", "a", "shape"]}}}
        conversion = document_to_rows(document, source=SheetEntry.SOURCE_POINTBUY)
        self.assertEqual(len(conversion.rows), 1)
        self.assertTrue(any("nothing can read" in note for note in conversion.notes))
        self.assertEqual(rows_to_document(conversion), document)

    def test_a_collection_in_a_place_nothing_reads_is_reported_and_kept(self):
        """The renderer's fallback chain means a collection can sit where no sheet would show it.

        The rows keep it -- it stays in the remainder, so the round trip is exact -- and the
        conversion says so, because the renderer skips these in silence.
        """
        document = {
            "pointBuy": {"morphs": {"morph:ep-crb:a": {"name": "Read"}}},
            "lifePath": {"sheet": {"morphs": {"morph:ep-crb:b": {"name": "Never read"}}}},
            "skills": {"Athletics": 40},
        }
        conversion = document_to_rows(document, source=SheetEntry.SOURCE_POINTBUY)
        self.assertTrue(any("at its root" in note for note in conversion.notes))
        self.assertEqual(rows_to_document(conversion), document)
        # The life-path morphs are *not* read, because the point-buy half answered first, so they
        # are held whole rather than converted into rows nothing would show.
        self.assertEqual(
            [row["provenance"]["half"] for row in conversion.rows if row["kind"] == "morph"],
            ["pointBuy"],
        )


class SheetEntryLinkTests(TestCase):
    """Resolving a reference against the compendium: exact or nothing, and never silent."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="sheet-entry-linker",
            password="not-a-real-password",
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Link Holder",
            slug="link-holder-sheet-entry",
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Link Holder Sheet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )
        self.sheet = Sheet.objects.create(
            dossier=self.dossier,
            character=self.character,
            source=SheetEntry.SOURCE_IMPORT,
        )

    def test_a_written_row_links_to_the_entry_and_keeps_what_the_document_said(self):
        """Link-additive: the link is added on top, and nothing the document stated is replaced."""
        entry = Ep2Entry.objects.create(
            entry_id="7O13YYJMcejRbw1T",
            name="Fray",
            category=Ep2Entry.CATEGORY_SKILL,
            pack="ep-crb",
        )
        document = {
            "pointBuy": {
                "skills": {
                    "activeSkill:ep-crb:7O13YYJMcejRbw1T": {
                        "design": {"uid": "activeSkill:ep-crb:7O13YYJMcejRbw1T"},
                        "points": 90,
                    }
                }
            }
        }
        notes = write_sheet(self.character, document_to_rows(document, source=SheetEntry.SOURCE_IMPORT))
        self.assertEqual(notes, [])
        row = SheetEntry.objects.get(sheet=self.sheet)
        self.assertEqual(row.entry, entry)
        self.assertEqual(row.points, 90)
        self.assertEqual(row.payload["design"]["uid"], "activeSkill:ep-crb:7O13YYJMcejRbw1T")
        self.assertEqual(row.source, "import")

    def test_a_reference_nothing_answers_to_is_written_anyway_and_reported(self):
        """An unmatched reference stays reportable rather than being dropped (Q9)."""
        document = {"pointBuy": {"skills": {"activeSkill:ep-crb:missing": {"points": 10}}}}
        notes = write_sheet(self.character, document_to_rows(document, source=SheetEntry.SOURCE_IMPORT))
        row = SheetEntry.objects.get(sheet=self.sheet)
        self.assertIsNone(row.entry)
        self.assertEqual(row.reference, "activeSkill:ep-crb:missing")
        self.assertTrue(any("activeSkill:ep-crb:missing" in note for note in notes))

    def test_a_reference_two_entries_answer_to_is_left_unresolved(self):
        """Exact or nothing. Two answers to one key is not a name to take.

        This is the rule `sheet_render_service` removed a fallback over: a uid reads `type:pack:key`
        while `entry_id` is usually the bare key and sometimes `pack:key`, so both are tried -- and
        when both answer, the honest answer is that nothing resolves it.
        """
        for entry_id, name in (("k1", "Bare"), ("ep-crb:k1", "Prefixed")):
            Ep2Entry.objects.create(
                entry_id=entry_id,
                name=name,
                category=Ep2Entry.CATEGORY_SKILL,
                pack="ep-crb",
            )
        self.assertIsNone(resolve_entry("activeSkill:ep-crb:k1"))

    def test_a_reference_is_resolved_from_the_key_alone_when_the_type_is_all_it_has(self):
        entry = Ep2Entry.objects.create(
            entry_id="bareKeyOnly",
            name="Something",
            category=Ep2Entry.CATEGORY_GEAR,
            pack="ep-crb",
        )
        self.assertEqual(resolve_entry("bareKeyOnly"), entry)
        self.assertEqual(resolve_entry("gear:ep-crb:bareKeyOnly"), entry)
        self.assertIsNone(resolve_entry(""))


class BatchedResolutionTests(TestCase):
    """One query for many references, and the same answers as asking one at a time.

    The rule is `resolve_entry`'s, so the pin that matters is that the batched form cannot answer
    differently -- not that it is implemented a particular way. The second pin is the defect itself:
    a sheet's lines each carry a reference, and asking one at a time is a query per line
    (`AGENTS.md` §5 rule 29).
    """

    #: Every shape a reference takes, including the two that resolve through *both* of their
    #: spellings, the one two entries answer to, and the ones that are not references at all.
    CASES = (
        "bareKeyOnly",
        "gear:ep-crb:bareKeyOnly",
        "activeSkill:ep-crb:k1",
        "ep-crb:k1",
        "single",
        "ep-crb:single",
        "activeSkill:ep-crb:nobody-home",
        "",
        "   ",
    )

    def setUp(self):
        for entry_id, name in (
            ("bareKeyOnly", "Bare"),
            ("k1", "Bare K"),
            ("ep-crb:k1", "Prefixed K"),
            ("single", "One Entry, Two Spellings"),
        ):
            Ep2Entry.objects.create(
                entry_id=entry_id,
                name=name,
                category=Ep2Entry.CATEGORY_SKILL,
                pack="ep-crb",
            )

    def test_the_batched_form_answers_exactly_as_the_single_one(self):
        """Same rule or it is a second rule: every case, both ways, the same answer.

        The answer is keyed by the reference as it was given *stripped*, which is why `"   "` and `""`
        are the same key: whitespace is not part of a reference anywhere else either.
        """
        batched = resolve_entries(self.CASES)
        for case in self.CASES:
            with self.subTest(reference=case):
                self.assertEqual(batched[case.strip()], resolve_entry(case))
        # And the answers are the interesting ones rather than all None.
        self.assertIsNotNone(batched["bareKeyOnly"])
        self.assertIsNotNone(batched["single"])
        self.assertIsNotNone(batched["ep-crb:single"])
        # Two entries answering one key stays unresolved, exactly as one entry never heard of does.
        self.assertIsNone(batched["activeSkill:ep-crb:k1"])
        self.assertIsNone(batched["activeSkill:ep-crb:nobody-home"])
        self.assertIsNone(batched[""])
        self.assertIsNone(batched["   ".strip()])

    def test_a_reference_asked_twice_gets_one_answer(self):
        """Spelled three ways, one key: the answer is keyed by the reference as given, stripped."""
        resolved = resolve_entries(["single", "single", "  single  "])
        self.assertEqual(len(resolved), 1)
        self.assertIsNotNone(resolved["single"])

    def test_many_references_are_batched(self):
        """Many references cost two queries, not one each (D114, 2026-12-19).

        The intent is the *shape* of the answer rather than a number: asking about twenty
        references must not ask twenty times, so the count is compared against itself at two
        sizes, the way `WholeSheetWriteQueryTests` does it.

        The number is pinned beside it because a count that moves silently is exactly how this
        pin broke. D111 added the alias lookup beside the id lookup, the count went from one to
        two, and the pin still said one -- and nothing noticed, because the pin was only ever
        run by the module that owns it. The full-suite gate on 2026-12-19 is what found it, on
        a tree that had not been run whole since 224fe5f.
        """
        with self.assertNumQueries(2):
            resolved = resolve_entries([f"activeSkill:ep-crb:k{i}" for i in range(20)])
        self.assertEqual(len(resolved), 20)
        with self.assertNumQueries(2):
            resolve_entries([f"activeSkill:ep-crb:k{i}" for i in range(2)])

    def test_nothing_to_resolve_asks_nothing(self):
        """An empty reference is answered, not skipped: a caller reads its own key back, and no query runs."""
        with self.assertNumQueries(0):
            self.assertEqual(resolve_entries(["", "   "]), {"": None})
            self.assertEqual(resolve_entries([]), {})


class WholeSheetWriteQueryTests(TestCase):
    """`write_sheet` is the other caller that asked per row, and this is what says so.

    The count is compared against itself at two sizes rather than asserted as a number: the point is
    that it does not grow with the rows, and a future refactor is free to change the constant.
    """

    def rows_document(self, count):
        """`count` skill rows, each naming a design by uid: the shape a point-buy export arrives in."""
        return {
            "type": "point-buy-exported",
            "pointBuy": {
                "skills": {
                    f"k{index}": {"design": {"uid": f"activeSkill:ep-crb:k{index}"}}
                    for index in range(count)
                }
            },
        }

    def setUp(self):
        self.user = User.objects.create_user(username="bulk-owner", password="pw-bulk-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.user,
            character_name="Bulk",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Bulk"}},
            summary={"character_name": "Bulk"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)

    def test_the_write_does_not_ask_the_compendium_once_per_row(self):
        # A warm-up write, so both measured writes take the same path -- replacing an existing sheet
        # rather than the first one being created. The point is that the count does not grow with the
        # rows, not that two different operations happen to cost the same.
        write_sheet(
            self.character,
            document_to_rows(self.rows_document(3), source=SheetEntry.SOURCE_POINTBUY),
        )
        with CaptureQueriesContext(connection) as one:
            write_sheet(
                self.character,
                document_to_rows(self.rows_document(1), source=SheetEntry.SOURCE_POINTBUY),
            )
        with CaptureQueriesContext(connection) as many:
            write_sheet(
                self.character,
                document_to_rows(self.rows_document(6), source=SheetEntry.SOURCE_POINTBUY),
            )
        self.assertGreater(len(one), 0)
        self.assertEqual(len(many), len(one))
        self.assertEqual(SheetEntry.objects.filter(sheet__character=self.character).count(), 6)


class SheetStorageTests(TestCase):
    """The round trip through the database, which is the pin slice 2 rests on.

    In memory the converter round-trips by construction. What also has to be true is that a *stored*
    sheet holds enough to rebuild the document it came from, and that the parts a row cannot carry
    are kept somewhere with that document's shape. Without this, re-pointing the renderer at rows
    would be a rewrite with no way to tell it apart from a loss.
    """

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="sheet-storage",
            password="not-a-real-password",
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Storage Holder",
            slug="storage-holder-sheet-entry",
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.user,
            dossier=self.dossier,
            character_name="Storage Sheet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={},
            summary={},
        )

    def test_a_document_survives_a_trip_through_the_database_exactly(self):
        write_sheet(self.character, document_to_rows(RICH, source=SheetEntry.SOURCE_POINTBUY))
        self.assertEqual(document_of(self.character), RICH)

    def test_the_sheet_keeps_what_the_rows_cannot_carry(self):
        """`flexPoints`, the document's `type` and its `packs` are not lines, so the sheet holds them.

        They are the reason a sheet is a record of its own rather than only its lines: without them
        a rebuilt document is a document with the character's build budget and dependency packs
        missing.
        """
        write_sheet(self.character, document_to_rows(RICH, source=SheetEntry.SOURCE_POINTBUY))
        sheet = Sheet.objects.get(character=self.character)
        self.assertEqual(sheet.remainder["type"], "point-buy-exported")
        self.assertEqual(sheet.remainder["pointBuy"]["flexPoints"], 1)
        self.assertEqual(sheet.remainder["pointBuy"]["description"], "A character")

    def test_a_second_write_replaces_the_lines_rather_than_adding_to_them(self):
        """The conversion is a whole sheet, so writing it is a replacement and not a merge."""
        write_sheet(self.character, document_to_rows(RICH, source=SheetEntry.SOURCE_POINTBUY))
        write_sheet(
            self.character,
            document_to_rows(LINES_ONLY, source=SheetEntry.SOURCE_HAND_SUBMITTED),
        )
        self.assertEqual(document_of(self.character), LINES_ONLY)
        self.assertEqual(Sheet.objects.get(character=self.character).source, "hand_submitted")

    def test_the_revision_marker_is_stored_rather_than_inferred(self):
        """The timeline and the throughline are built from markers, not from timestamps."""
        write_sheet(
            self.character,
            document_to_rows(LINES_ONLY, source=SheetEntry.SOURCE_POINTBUY),
            revision=7,
        )
        self.assertEqual(Sheet.objects.get(character=self.character).revision, 7)

    def test_a_character_with_no_sheet_rebuilds_to_nothing_rather_than_failing(self):
        """Most characters on the server have no sheet yet, and asking must not be an error."""
        self.assertEqual(document_of(self.character), {})
