"""D98: the editor's line list names the design the table already has. Brief §104.

The walk (§103) found the fourth naming surface D91 did not cover: the editor's own line list prints
the stored ``SheetEntry.entry`` and falls back to the **reference** when that is empty, so a line whose
reference is the *document's* spelling of a design the table holds arrived as a bare uid:

    | pk   | kind  | reference                             | line list showed |
    | 4034 | skill | ep-crb:activeSkill:a0JqaPCfT0B5KYDp   | the uid          |

while the summary pane on the same page named the same row "Athletics". The reference was three-part
and neither of the two spellings `_candidate_keys` tried was it (§104 measured 77 of 222 resolving,
196 with the two spellings this slice adds).

Each pin below asks a **surface** -- the line list, the stored row's link -- rather than the resolver,
which is D90's and D91's lesson both times.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from spacemarches.models import DesignPack, Ep2Entry, GeneratedCharacter, SheetEntry
from spacemarches.services.character_sync_service import ensure_dossier_for_character
from spacemarches.services.design_pack_service import ensure_canonical_design_packs
from spacemarches.services.sheet_embed_service import (
    SheetNotVisible,
    add_hand_line,
    ensure_sheet,
    sheet_lines,
)

User = get_user_model()

#: Our table's id for a design, in the pack-first spelling the corpus import writes.
TABLE_ID = "ep-crb:activeSkill:a0JqaPCfT0B5KYDp"
#: The same design as a document states it -- type first, which is what a person's line points at.
DOCUMENT_UID = "activeSkill:ep-crb:a0JqaPCfT0B5KYDp"
DESIGN_NAME = "Athletics"


def design_row(entry_id=TABLE_ID, name=DESIGN_NAME, category=Ep2Entry.CATEGORY_SKILL):
    """The table's row for the design the pins below ask about."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="meshnet",
        pack="active-skills",
        entry_id=entry_id,
        name=name,
        entry_type="activeSkill",
        category=category,
    )


class LineResolutionTests(TestCase):
    """One owner, one character, and the lines the lookup and the walk leave behind."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="res-owner", password="pw-line-res-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Resolution Probe",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Resolution"}},
            summary={"character_name": "Resolution Probe"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)

    def hand_row(self, reference, kind=SheetEntry.KIND_SKILL):
        """A line as D72 stores one: the reference, and **no** entry attached.

        This is the shape the walk found -- a line written before this slice resolved the reference
        and stored the link, so the label has to come from re-resolving it now. Note what the pins
        assert: the **label**, not `linked`. `linked` is the stored FK and a hand row carries none;
        the walk's failure was the name on the line.
        """
        return SheetEntry.objects.create(
            sheet=self.sheet(),
            kind=kind,
            reference=reference,
            payload={"name": reference},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
            provenance={"half": "pointBuy", "container": "dict", "shape": "entry", "key": reference},
        )

    def sheet(self):
        return ensure_sheet(self.character)

    def test_the_line_list_names_a_design_stated_in_the_documents_own_spelling(self):
        """The walk's row 4034: the uid on the line, and the table's name available."""
        design_row()
        row = self.hand_row(DOCUMENT_UID)
        lines = {line["id"]: line for line in sheet_lines(self.character)}
        self.assertEqual(lines[row.pk]["label"], DESIGN_NAME)

    def test_the_line_list_names_a_design_stated_in_our_own_spelling(self):
        """The other direction: pack first, which is what our table's id looks like."""
        design_row()
        row = self.hand_row(TABLE_ID)
        lines = {line["id"]: line for line in sheet_lines(self.character)}
        self.assertEqual(lines[row.pk]["label"], DESIGN_NAME)

    def test_the_bare_key_still_resolves(self):
        """The spelling that always worked, kept: a table row whose id *is* the bare key."""
        design_row(entry_id="a0JqaPCfT0B5KYDp")
        row = self.hand_row("activeSkill:ep-crb:a0JqaPCfT0B5KYDp")
        lines = {line["id"]: line for line in sheet_lines(self.character)}
        self.assertEqual(lines[row.pk]["label"], DESIGN_NAME)

    def test_a_line_written_now_records_the_link_on_the_row(self):
        """The write path widened too: `add_hand_line` stores the entry it resolved."""
        design_row()
        add_hand_line(
            self.character,
            self.request,
            self.owner,
            kind=SheetEntry.KIND_SKILL,
            reference=DOCUMENT_UID,
        )
        row = SheetEntry.objects.get(sheet=self.sheet(), reference=DOCUMENT_UID)
        self.assertIsNotNone(row.entry_id)
        self.assertEqual(row.entry.name, DESIGN_NAME)

    def test_two_designs_answering_two_spellings_resolve_to_nothing(self):
        """Four spellings add a link, never a guess: two entries is not a name."""
        design_row(entry_id=DOCUMENT_UID, name="One Thing")
        design_row(entry_id=TABLE_ID, name="Another Thing")
        row = self.hand_row(DOCUMENT_UID)
        lines = {line["id"]: line for line in sheet_lines(self.character)}
        self.assertFalse(lines[row.pk]["linked"])

    def test_a_reference_naming_nothing_still_shows_itself(self):
        """Q9 survives: a line with a reference nothing answers keeps it, named as itself."""
        row = self.hand_row("activeSkill:ep-crb:notARealDesignKey")
        lines = {line["id"]: line for line in sheet_lines(self.character)}
        self.assertFalse(lines[row.pk]["linked"])
        self.assertIn("notARealDesignKey", lines[row.pk]["label"])


class TheRefusalsAreUnchanged(TestCase):
    """A widening is not a loosening of the writers' own rules."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.request = RequestFactory().get("/")
        self.owner = User.objects.create_user(username="res-owner2", password="pw-line-res-12345")
        self.stranger = User.objects.create_user(username="res-stranger", password="pw-line-res-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Resolution Refusal",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Refusal"}},
            summary={"character_name": "Resolution Refusal"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        ensure_dossier_for_character(self.character)

    def test_a_stranger_still_cannot_write_a_line(self):
        with self.assertRaises(SheetNotVisible):
            add_hand_line(
                self.character,
                self.request,
                self.stranger,
                kind=SheetEntry.KIND_SKILL,
                reference=DOCUMENT_UID,
            )
        self.assertFalse(SheetEntry.objects.filter(reference=DOCUMENT_UID).exists())
