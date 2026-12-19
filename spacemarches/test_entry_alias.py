"""D111: an id a merge retires still names the design it was merged into. Brief §127.8.

A document states an id, so a merge that deletes the row an id names is a merge that makes the design
unnamable. These pins hold both halves of the answer: the id stays addressable through
`Ep2EntryAlias`, and **the surface** -- `resolve_entry`/`resolve_entries`, the one place a sheet's line
gets its design -- is what says so. A pin on the alias table alone would be green while the resolver
ignored it, which is D90's and D91's lesson twice over.
"""

from __future__ import annotations

from django.test import TestCase

from spacemarches.models import DesignPack, Ep2Entry, Ep2EntryAlias
from spacemarches.services.design_pack_service import ensure_canonical_design_packs
from spacemarches.services.entry_alias_service import (
    absorb,
    merge_pair,
    record_alias,
    refusals,
)
from spacemarches.services.sheet_entry_service import resolve_entries, resolve_entry

#: The id our lane writes -- the one that survives a merge (Ari, §127.8: "The Django sided row should
#: take priority").
OUR_ID = "ep-crb:arm-slide"
#: The id a document states -- the one that becomes an alias.
DOCUMENT_ID = "ySXzofJmeyT8Crst"


def design(entry_id, name="Arm Slide", category=Ep2Entry.CATEGORY_GEAR, description="", system=None,
           pack="weapon-accessories", entry_type="weapon-accessory", reference=""):
    """One compendium row. The defaults are the `misc`/`weapon-accessory` pair §127 measured."""
    return Ep2Entry.objects.create(
        design_pack=DesignPack.objects.get(slug="ep-crb"),
        source="bubz-ep2e",
        pack=pack,
        entry_id=entry_id,
        name=name,
        entry_type=entry_type,
        category=category,
        description=description,
        reference=reference,
        system=system or {},
    )


class AliasResolutionTests(TestCase):
    """The resolver is the surface: an alias has to reach it, and it must never make a guess."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.survivor = design(OUR_ID, description="Stops a weapon's slide.", system={"complexity": 1})
        self.loser = design(DOCUMENT_ID, description="", system={"acquisition": "minor"})

    def test_an_id_a_merge_retired_still_names_the_design(self):
        self.loser.delete()
        self.assertIsNone(resolve_entry(DOCUMENT_ID), "the id still resolved, which voided the pin")
        record_alias(self.survivor, DOCUMENT_ID, note="test")
        self.assertEqual(resolve_entry(DOCUMENT_ID), self.survivor)

    def test_the_retired_id_reaches_the_resolver_through_merge_pair(self):
        """The mechanism as the command will use it, end to end."""
        merge_pair(self.loser, self.survivor, note="test")
        self.assertFalse(Ep2Entry.objects.filter(entry_id=DOCUMENT_ID).exists())
        self.assertEqual(resolve_entry(DOCUMENT_ID), self.survivor)
        self.assertEqual(resolve_entry(OUR_ID), self.survivor)

    def test_two_spellings_of_one_row_are_one_answer_not_ambiguity(self):
        """A reference whose candidate set hits one row twice -- its id and its alias -- is one answer.

        This is why the candidate set is a set of *entries*: `_candidate_keys("ep-crb:arm-slide")` tries
        both `arm-slide` and `ep-crb:arm-slide`, and if one of those is this row's alias rather than
        another row's id, the reference must answer with the row rather than with ambiguity.
        """
        record_alias(self.survivor, "arm-slide", note="test")
        answers = resolve_entries([OUR_ID, "arm-slide"])
        self.assertEqual(answers[OUR_ID], self.survivor)
        self.assertEqual(answers["arm-slide"], self.survivor)

    def test_an_alias_and_a_live_id_for_a_different_row_is_ambiguous(self):
        """And the other way round: the same text naming two *rows* is nothing, not a choice."""
        record_alias(self.survivor, DOCUMENT_ID, note="test")
        # `self.loser` still holds that id, so the text now names two rows.
        self.assertEqual(self.loser.entry_id, DOCUMENT_ID)
        self.assertIsNone(resolve_entry(DOCUMENT_ID))
        self.assertEqual(resolve_entry(OUR_ID), self.survivor, "an unrelated id is unaffected")

    def test_an_alias_contradicting_a_real_id_answers_nothing(self):
        """Exact or nothing: a text that names one row's id and another row's alias is ambiguous."""
        other = design("ep-crb:other-scope", name="Imaging Scope")
        record_alias(other, "ep-crb:shared-text", note="test")
        base = design("ep-crb:shared-text", name="Shared Text")
        self.assertIsNone(resolve_entry("ep-crb:shared-text"))
        # And the ambiguity is between the two *entries*, not between the two spellings of one.
        self.assertNotEqual(other.pk, base.pk)
        self.assertEqual(resolve_entry(OUR_ID), self.survivor, "the rest of the resolver is unaffected")


class AliasRecordTests(TestCase):
    """An id names one thing. The table enforces it and so does the service, with the reason stated."""

    def setUp(self):
        ensure_canonical_design_packs()
        self.survivor = design(OUR_ID)
        self.other = design("ep-crb:gyromount", name="Gyromount")

    def test_an_alias_cannot_be_recorded_on_a_row_that_already_is_that_id(self):
        with self.assertRaises(ValueError) as caught:
            record_alias(self.survivor, OUR_ID)
        self.assertIn("already stored under that id", str(caught.exception))

    def test_an_alias_naming_a_different_row_is_refused_not_stolen(self):
        record_alias(self.other, DOCUMENT_ID, note="test")
        with self.assertRaises(ValueError) as caught:
            record_alias(self.survivor, DOCUMENT_ID)
        self.assertIn("already names", str(caught.exception))
        self.assertEqual(Ep2EntryAlias.objects.get(alias=DOCUMENT_ID).entry_id, self.other.pk)

    def test_recording_the_same_alias_twice_is_idempotent(self):
        first = record_alias(self.survivor, DOCUMENT_ID, note="test")
        second = record_alias(self.survivor, DOCUMENT_ID, note="test")
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Ep2EntryAlias.objects.filter(alias=DOCUMENT_ID).count(), 1)

    def test_an_empty_alias_is_refused(self):
        with self.assertRaises(ValueError):
            record_alias(self.survivor, "   ")


class AbsorbTests(TestCase):
    """What a merge keeps: both texts, and nothing overwritten."""

    def setUp(self):
        ensure_canonical_design_packs()

    def test_a_gap_is_filled_and_a_stated_field_is_left_alone(self):
        survivor = design(OUR_ID, description="The design's own text.", reference="p. 340")
        loser = design(DOCUMENT_ID, description="", reference="")
        absorb(loser, survivor)
        self.assertEqual(survivor.description, "The design's own text.")
        self.assertEqual(survivor.reference, "p. 340")

    def test_the_losers_text_is_taken_when_the_survivor_has_none(self):
        survivor = design(OUR_ID, description="")
        loser = design(DOCUMENT_ID, description="Stops a weapon's slide.")
        absorb(loser, survivor)
        self.assertEqual(survivor.description, "Stops a weapon's slide.")

    def test_two_differing_descriptions_are_refused_rather_than_chosen(self):
        survivor = design(OUR_ID, description="One text.")
        loser = design(DOCUMENT_ID, description="A completely different text.")
        reasons = refusals(loser, survivor)
        self.assertTrue(reasons, "a merge that has to pick a description must refuse")
        self.assertIn("differ", reasons[0])
        with self.assertRaises(ValueError):
            absorb(loser, survivor)
        # Refused before anything was written, so the refusal changed nothing.
        self.assertEqual(Ep2Entry.objects.filter(entry_id=DOCUMENT_ID).count(), 1)
        self.assertFalse(Ep2EntryAlias.objects.exists())

    def test_system_keys_are_gained_and_never_overwritten(self):
        survivor = design(OUR_ID, system={"complexity": 1, "acquisition": "major"})
        loser = design(DOCUMENT_ID, system={"acquisition": "minor", "corpus": {"file": "weapon-accessories.csv"}})
        absorb(loser, survivor)
        self.assertEqual(survivor.system["complexity"], 1)
        self.assertEqual(survivor.system["acquisition"], "major", "the survivor's own value must win")
        self.assertIn("corpus", survivor.system)

    def test_the_loser_is_deleted_and_its_id_left_addressable(self):
        survivor = design(OUR_ID)
        loser = design(DOCUMENT_ID)
        changed = merge_pair(loser, survivor, note="D111 test")
        self.assertEqual(changed["alias"], DOCUMENT_ID)
        self.assertEqual(changed["deleted"]["name"], "Arm Slide")
        self.assertFalse(Ep2Entry.objects.filter(entry_id=DOCUMENT_ID).exists())
        self.assertEqual(resolve_entry(DOCUMENT_ID), survivor)

    def test_a_pair_already_merged_is_reported_rather_than_repeated(self):
        """A re-run must not merge twice, and the reason it cannot is that the pair is gone.

        The first version of this pin asserted a silent no-op, because a docstring in the service claimed
        one. Deleting a row clears its primary key, so the checks that follow raised instead of answering:
        the claim was wrong and the pin is what found it. The honest statement is below.
        """
        survivor = design(OUR_ID)
        loser = design(DOCUMENT_ID)
        merge_pair(loser, survivor, note="D111 test")
        again = refusals(loser, survivor)
        self.assertEqual(again, ["the row is no longer in the table (already merged?)"])
        with self.assertRaises(ValueError):
            merge_pair(loser, survivor, note="D111 test")
        # What a re-run of the command actually sees: one row where it looked for two, one alias.
        self.assertEqual(Ep2Entry.objects.filter(name="Arm Slide").count(), 1)
        self.assertEqual(Ep2EntryAlias.objects.filter(alias=DOCUMENT_ID).count(), 1)
        self.assertEqual(resolve_entry(DOCUMENT_ID), survivor)

    def test_a_row_cannot_be_merged_into_itself(self):
        row = design(OUR_ID)
        self.assertEqual(refusals(row, row), ["a row cannot be merged into itself"])
