"""Reading a change report as events.

The deltas are already stored, complete and honest; `sheet-lifecycle-model.md` says the middle of
`deltas -> events -> narration` is where meaning is decided. These tests hold that layer to its
three promises: a rule reads what it can, **every** delta is accounted for, and a name comes from
data or is not used.

No database: classification is a pure function of a saved report and the state it reached, which is
what lets a better rule re-read history that was stored years earlier.
"""
from __future__ import annotations

from django.test import SimpleTestCase

from spacemarches.services.sheet_event_service import (
    FACT,
    MEANING,
    SheetEvent,
    describe_change,
    events_for,
    summarise,
)

# Real keys from the designs this server ships with, so a test failure means a rule broke and not
# that a fixture drifted. ATHLETICS is an active skill; ACUMEN is a trait (which is what a morph
# key resolves through normally).
ATHLETICS = "activeSkill:ep-crb:a0JqaPCfT0B5KYDp"
ACUMEN = "ep-crb:FZE66IEp8eKMoJlC"
GHOST = "ep-crb:36N5dXi28w5OUelK"
ALTER_EFFECT = "gammaSleight:ep-crb:dWWYSjyOrYDcB9yK"
UNKNOWN = "ep-crb:NotAKeyInAnyFixture00"


def changed(path, before, after):
    return {"path": path, "op": "changed", "before": before, "after": after}


def added(path, after):
    return {"path": path, "op": "added", "before": None, "after": after}


def removed(path, before):
    return {"path": path, "op": "removed", "before": before, "after": None}


def keys(events):
    return [event.key for event in events]


class EveryDeltaIsAccountedForTests(SimpleTestCase):
    """The promise that keeps the rail trustworthy: nothing is quietly dropped."""

    def test_one_event_per_delta_at_minimum(self):
        changes = [
            added(f"pointBuy.morphs.{ACUMEN}", ACUMEN),
            changed(f"pointBuy.skills.{ATHLETICS}", 30, 40),
            changed("pointBuy.flexPoints", 4, 3),
            changed("pointBuy.aptitudes.cog", 15, 20),
        ]
        events = events_for(changes)
        explained = [change for event in events for change in event.changes]
        self.assertEqual(len(explained), len(changes))
        for change in changes:
            self.assertTrue(any(change is seen for seen in explained), change)

    def test_a_delta_no_rule_reads_is_a_fact_rather_than_nothing(self):
        events = events_for([changed("pointBuy.flexPoints", 4, 3)])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].kind, FACT)
        self.assertEqual(events[0].detail, "flex points: 4 → 3")

    def test_a_report_bounded_for_size_says_so(self):
        event = events_for([{"path": "", "op": "truncated", "before": None, "after": None}])[0]
        self.assertEqual(event.detail, "the report was too large to store in full")

    def test_the_source_record_reads_as_the_source_record(self):
        events = events_for([changed("lifePath.history.3.roll", 12, 4)])
        self.assertEqual(events[0].detail, "the source record (history.3.roll): 12 → 4")

    def test_two_deltas_of_the_same_shape_are_two_events(self):
        # Identity, not equality: the same value moved twice is two changes.
        first = changed("pointBuy.flexPoints", 4, 3)
        second = changed("pointBuy.flexPoints", 4, 3)
        events = events_for([first, second])
        self.assertEqual(len(events), 2)

    def test_nothing_at_all_is_no_events(self):
        self.assertEqual(events_for([]), [])
        self.assertEqual(events_for(None), [])

    def test_rubbish_in_the_report_does_not_raise(self):
        self.assertEqual(events_for([None, "nonsense", {}, changed("pointBuy.flexPoints", 1, 2)])[0].kind, FACT)


class MindWipeTests(SimpleTestCase):
    """Every ego trait gone, with the state agreeing, is the model's own word: mind-wiped."""

    def test_every_trait_gone_and_none_left_is_a_mind_wipe(self):
        changes = [removed(f"pointBuy.egoTraits.{ACUMEN}", ACUMEN), removed(f"pointBuy.egoTraits.{GHOST}", GHOST)]
        events = events_for(changes, document={"pointBuy": {"egoTraits": {}}})
        self.assertEqual(keys(events), ["mind_wiped"])
        self.assertEqual(events[0].kind, MEANING)
        self.assertIn("Acumen", events[0].detail)
        self.assertIn("Adaptability", events[0].detail)
        self.assertEqual(len(events[0].changes), 2)

    def test_a_trait_removed_while_others_remain_is_an_edit(self):
        events = events_for(
            [removed(f"pointBuy.egoTraits.{ACUMEN}", ACUMEN)],
            document={"pointBuy": {"egoTraits": {GHOST: {}}}},
        )
        self.assertEqual(keys(events), ["egoTraits_removed"])
        self.assertEqual(events[0].detail, "Lost Acumen (ego trait).")

    def test_without_the_state_it_refuses_to_claim_a_wipe(self):
        # The deltas alone cannot tell an emptied collection from an edited one, so it says the
        # smaller true thing rather than the bigger false one.
        events = events_for([removed(f"pointBuy.egoTraits.{ACUMEN}", ACUMEN)])
        self.assertEqual(keys(events), ["egoTraits_removed"])

    def test_a_wipe_names_a_trait_it_cannot_name_honestly(self):
        events = events_for(
            [removed(f"pointBuy.egoTraits.{UNKNOWN}", UNKNOWN)],
            document={"pointBuy": {"egoTraits": {}}},
        )
        self.assertIn("a ego trait", events[0].detail)
        self.assertNotIn("NotAKeyInAnyFixture00", events[0].detail)


class SleeveTests(SimpleTestCase):
    def test_a_morph_arriving_is_being_sleeved_into_it(self):
        events = events_for([added(f"pointBuy.morphs.{ACUMEN}", ACUMEN)])
        self.assertEqual(events[0].key, "sleeved_in")
        self.assertEqual(events[0].detail, "Sleeved into Acumen.")

    def test_a_morph_leaving_is_leaving_it(self):
        events = events_for([removed(f"pointBuy.morphs.{ACUMEN}", ACUMEN)])
        self.assertEqual(events[0].key, "left_morph")
        self.assertEqual(events[0].detail, "Left Acumen.")

    def test_a_morph_that_changed_is_not_a_sleeving(self):
        # A morph swapped is a removal and an addition; a morph *edited* is neither, and saying
        # "sleeved into" for it would put words in the fiction's mouth.
        events = events_for([changed(f"pointBuy.morphs.{ACUMEN}", {"score": 1}, {"score": 2})])
        self.assertEqual(events[0].kind, FACT)

    def test_an_unnamed_morph_is_a_morph(self):
        events = events_for([added(f"pointBuy.morphs.{UNKNOWN}", UNKNOWN)])
        self.assertEqual(events[0].detail, "Sleeved into a morph.")


class SkillTests(SimpleTestCase):
    def test_a_skill_raised_names_the_skill_and_both_sides(self):
        events = events_for([changed(f"pointBuy.skills.{ATHLETICS}", 30, 40)])
        self.assertEqual(events[0].key, "skill_raised")
        self.assertEqual(events[0].detail, "Raised Athletics 30 → 40.")

    def test_a_skill_lowered_says_lowered(self):
        events = events_for([changed(f"pointBuy.skills.{ATHLETICS}", 40, 30)])
        self.assertEqual(events[0].key, "skill_lowered")
        self.assertEqual(events[0].label, "lowered")

    def test_an_unnamed_skill_is_not_reported_by_its_uid(self):
        events = events_for([changed(f"pointBuy.skills.{UNKNOWN}", 30, 40)])
        self.assertEqual(events[0].detail, "Raised a skill 30 → 40.")
        self.assertNotIn("NotAKeyInAny", events[0].detail)

    def test_a_skill_gained_is_a_headline_and_not_a_filed_delta(self):
        # Spending rez on a new skill is the most common thing a save does. It reads like every
        # other collection entry that arrives, rather than as a raw change in the change list.
        events = events_for([added(f"pointBuy.skills.{ATHLETICS}", 30)])
        self.assertEqual(events[0].kind, MEANING)
        self.assertEqual(events[0].key, "skill_gained")
        self.assertEqual(events[0].detail, "Gained Athletics (skill).")

    def test_a_skill_that_left_is_named(self):
        events = events_for([removed(f"pointBuy.skills.{ATHLETICS}", 30)])
        self.assertEqual(events[0].key, "skill_lost")
        self.assertEqual(events[0].label, "lost")
        self.assertEqual(events[0].detail, "Lost Athletics (skill).")

    def test_a_skill_change_whose_sides_are_not_numbers_is_reported_as_the_fact(self):
        events = events_for([{"path": f"pointBuy.skills.{ATHLETICS}", "op": "changed", "before": {"a": 1}, "after": {"a": 2}}])
        self.assertEqual(events[0].kind, FACT)


class AptitudeTests(SimpleTestCase):
    def test_an_aptitude_moved_reads_in_words(self):
        events = events_for([changed("pointBuy.aptitudes.cog", 15, 20)])
        self.assertEqual(events[0].detail, "Cognition 15 → 20.")

    def test_an_aptitude_with_no_delta_reads_as_the_fact(self):
        events = events_for([removed("pointBuy.aptitudes.wil", 20)])
        self.assertEqual(events[0].kind, FACT)
        self.assertEqual(events[0].detail, "Willpower: lost 20")

    def test_an_aptitude_key_that_is_not_a_short_key_is_never_printed_raw(self):
        # The short keys are named; anything else is an aptitude, because a design key in the
        # reader's face is the one thing this module promises never to do.
        events = events_for([removed(f"pointBuy.aptitudes.{ACUMEN}", 15)])
        self.assertEqual(events[0].detail, "an aptitude: lost 15")
        self.assertNotIn("FZE66IEp8eKMoJlC", events[0].detail)


class CollectionTests(SimpleTestCase):
    def test_a_sleight_gained_and_lost_are_named(self):
        gained = events_for([added(f"pointBuy.sleights.{ALTER_EFFECT}", ALTER_EFFECT)])[0]
        self.assertEqual(gained.detail, "Gained Alter Effect (sleight).")
        lost = events_for([removed(f"pointBuy.sleights.{ALTER_EFFECT}", ALTER_EFFECT)])[0]
        self.assertEqual(lost.label, "lost")

    def test_a_condition_save_is_two_facts_and_no_schema_path(self):
        events = events_for(
            [
                changed("state.condition", "unscathed", "hobbled"),
                changed("state.updatedAt", "a", "b"),
            ]
        )
        details = [event.detail for event in events]
        self.assertEqual(details[0], "the character's condition: unscathed → hobbled")
        self.assertNotIn("state.", " ".join(details))

    def test_a_reputation_entry_changed_shows_both_sides(self):
        events = events_for([changed("pointBuy.reputations.ep-crb:SomeRepKey00000000", {"score": 30}, {"score": 40})])
        self.assertEqual(events[0].detail, "a reputation (reputation): score 30 → score 40.")


class DescribeChangeTests(SimpleTestCase):
    def test_a_value_that_is_absent_is_a_dash_not_the_word_none(self):
        self.assertIn("→ 40", describe_change(changed("pointBuy.flexPoints", None, 40)))
        self.assertNotIn("None", describe_change(changed("pointBuy.flexPoints", None, 40)))

    def test_a_boolean_reads_as_yes_or_no(self):
        self.assertEqual(describe_change(changed("type", False, True)), "the document type: no → yes")

    def test_a_whole_document_change_is_named_for_what_it_is(self):
        self.assertEqual(describe_change(changed("", None, {"a": 1})), "the whole document: — → a 1")

    def test_the_durable_state_block_reads_in_words(self):
        """The block a wrap commits through, which no builder writes and every sheet can gain.

        It reached the reader as `state.condition: unscathed → hobbled` -- a schema path, in a
        report read by people. A condition is a meaning the table says out loud, so its paths are
        named; and a key this module has not been told about is named as the block rather than
        printed as whatever the key happens to be.
        """
        self.assertEqual(
            describe_change(changed("state.condition", "unscathed", "hobbled")),
            "the character's condition: unscathed → hobbled",
        )
        self.assertEqual(describe_change(changed("state.updatedAt", "a", "b")), "the condition's last change: a → b")
        self.assertEqual(describe_change(changed("state.aKeyFromLater", "a", "b")), "the character's state: a → b")

    def test_no_path_reaches_a_reader_as_a_path(self):
        # The promise, over the block that was breaking it.
        for path in (
            "state.condition",
            "state.since",
            "state.instance",
            "state.note",
            "state.reason",
            "state.updatedAt",
            "state.aKeyFromLater",
            "state.nested.key",
        ):
            self.assertNotIn("state.", describe_change(changed(path, "a", "b")), path)


class OrderingAndSummaryTests(SimpleTestCase):
    def test_meaning_comes_before_the_facts(self):
        changes = [
            changed("pointBuy.flexPoints", 4, 3),
            added(f"pointBuy.morphs.{ACUMEN}", ACUMEN),
        ]
        events = events_for(changes)
        self.assertTrue(events[0].is_meaning)
        self.assertEqual(events[0].key, "sleeved_in")
        self.assertFalse(events[-1].is_meaning)

    def test_a_summary_leads_with_the_meaning(self):
        events = events_for(
            [added(f"pointBuy.morphs.{ACUMEN}", ACUMEN), changed("pointBuy.flexPoints", 4, 3)]
        )
        self.assertEqual(summarise(events), "Sleeved into Acumen.")

    def test_a_summary_of_facts_counts_them(self):
        events = events_for([changed("pointBuy.flexPoints", 4, 3), changed("pointBuy.name", "a", "b")])
        self.assertEqual(summarise(events), "2 changes to the sheet.")

    def test_a_summary_of_one_fact_is_singular(self):
        self.assertEqual(summarise(events_for([changed("pointBuy.flexPoints", 4, 3)])), "1 change to the sheet.")

    def test_a_silent_save_says_it_was_silent(self):
        self.assertEqual(summarise(events_for([changed("revision", 1, 2)])), "1 change to the sheet.")
        self.assertEqual(summarise([]), "Saved with nothing to report.")

    def test_a_summary_of_many_meanings_does_not_run_on(self):
        # Five meanings: in, out, and three skills -- two are shown and the rest are counted.
        changes = [added(f"pointBuy.morphs.{ACUMEN}", ACUMEN), removed(f"pointBuy.morphs.{ACUMEN}", ACUMEN)]
        changes += [changed(f"pointBuy.skills.{ATHLETICS}", 10 + i, 20 + i) for i in range(3)]
        events = events_for(changes)
        self.assertEqual(len([e for e in events if e.is_meaning]), 5)
        self.assertTrue(summarise(events).endswith("(+3 more)"), summarise(events))


class ShelfLifeTests(SimpleTestCase):
    """The reason the classification is not stored: an old report re-reads with today's rules."""

    def test_classifying_the_same_report_twice_gives_the_same_answer(self):
        changes = [changed(f"pointBuy.skills.{ATHLETICS}", 30, 40), changed("pointBuy.flexPoints", 4, 3)]
        first = events_for(changes)
        second = events_for(changes)
        self.assertEqual([(e.key, e.detail) for e in first], [(e.key, e.detail) for e in second])

    def test_a_report_is_not_mutated_by_being_read(self):
        changes = [changed(f"pointBuy.skills.{ATHLETICS}", 30, 40)]
        before = [dict(change) for change in changes]
        events_for(changes)
        self.assertEqual(changes, before)

    def test_an_event_always_explains_something(self):
        events = events_for([added(f"pointBuy.morphs.{ACUMEN}", ACUMEN)])
        self.assertIsInstance(events[0], SheetEvent)
        self.assertTrue(events[0].changes)
