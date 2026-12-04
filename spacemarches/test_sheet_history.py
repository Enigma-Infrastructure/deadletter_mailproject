"""The rail: retained states and authored nodes read back as one history.

Two things these tests are here to hold, because both are easy to lose later:

* **the fiction orders the rail, and the wall clock does not.** A line is in the dated group
  because the author dated it -- a save enters the story by being given a note with a date --
  and the saves nobody has written about sit in their own group, in save order;
* **nothing is listed twice, and nothing is lost.** A note is a node that names a save, so it is
  attached to that save rather than appearing again as a node of its own -- but the attach is one
  slot, not a filter, so a second note on the same save, or a note naming a save this rail does not
  hold, stands beside it. Both of those used to be lines that simply were not there.

Clearance is not tested here on purpose: the read model takes nodes that have already been
serialized for a viewer, and the door is `sheet_embed_service.sheet_visibility`.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import GeneratedCharacter, SheetRevision
from spacemarches.services.sheet_history_service import (
    UNDATED_LIMIT,
    rail_counts,
    sheet_history,
)

User = get_user_model()

ATHLETICS = "activeSkill:ep-crb:a0JqaPCfT0B5KYDp"
ACUMEN = "ep-crb:FZE66IEp8eKMoJlC"


def skill_raised(before=30, after=40):
    return {"path": f"pointBuy.skills.{ATHLETICS}", "op": "changed", "before": before, "after": after}


class HistoryTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="hist-owner", password="pw-hist-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.other_character = GeneratedCharacter.objects.create(
            user=self.owner, character_name="Someone Else", source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2
        )

    def add_state(self, revision, *, changes=None, document=None):
        return SheetRevision.objects.create(
            character=self.character,
            revision=revision,
            document=document or {"pointBuy": {"name": "i_Curi"}},
            changes=changes if changes is not None else [skill_raised()],
            saved_by=self.owner,
        )

    def node(self, **overrides):
        node = {
            "id": 1,
            "kind": "timeline",
            "event_kind": "note",
            "title": "skyworm ate my leg",
            "body_markdown": "It did.",
            "body_html": "<p>It did.</p>",
            "occurred_on": None,
            "sort_order": 0,
            "fork_of": None,
            "character_id": self.character.pk,
            "revision": None,
            "locked": False,
            "clearance": {"kind": "open", "cleared_via": None},
        }
        node.update(overrides)
        return node


class OrderingTests(HistoryTestCase):
    def test_a_save_nobody_dated_sits_in_the_undated_group(self):
        self.add_state(1)
        history = sheet_history(self.character)
        self.assertEqual([line.revision for line in history["dated"]], [])
        self.assertEqual([line.revision for line in history["undated"]], [1])

    def test_a_note_with_a_date_puts_its_save_in_the_fiction_order(self):
        self.add_state(1)
        self.add_state(2)
        history = sheet_history(
            self.character,
            nodes=[self.node(revision=2, title="skyworm ate my leg", occurred_on="2190-04-01")],
        )
        self.assertEqual([line.revision for line in history["dated"]], [2])
        self.assertEqual([line.revision for line in history["undated"]], [1])
        self.assertEqual(history["dated"][0].when, "2190-04-01")

    def test_the_dated_group_is_in_the_order_the_author_set(self):
        self.add_state(1)
        self.add_state(2)
        self.add_state(3)
        history = sheet_history(
            self.character,
            nodes=[
                self.node(id=1, revision=3, occurred_on="2190-06-01"),
                self.node(id=2, revision=2, occurred_on="2190-01-01"),
                self.node(id=3, revision=1, occurred_on="2190-01-01", sort_order=5),
            ],
        )
        self.assertEqual([line.revision for line in history["dated"]], [2, 1, 3])

    def test_the_undated_group_reads_forward(self):
        for revision in (3, 1, 2):
            self.add_state(revision)
        history = sheet_history(self.character)
        self.assertEqual([line.revision for line in history["undated"]], [1, 2, 3])

    def test_a_wall_clock_never_orders_the_dated_group(self):
        # Two states saved in order, dated in the opposite order: the fiction wins.
        self.add_state(1)
        self.add_state(2)
        history = sheet_history(
            self.character,
            nodes=[
                self.node(id=1, revision=2, occurred_on="2180-01-01"),
                self.node(id=2, revision=1, occurred_on="2199-01-01"),
            ],
        )
        self.assertEqual([line.revision for line in history["dated"]], [2, 1])
        # And the audit trail is still there, unsubstituted.
        self.assertNotEqual(history["dated"][0].when, history["dated"][0].saved_at)


class NodeAndNoteTests(HistoryTestCase):
    def test_a_note_is_attached_to_its_save_and_not_listed_again(self):
        self.add_state(1)
        node = self.node(revision=1, title="1 rez", occurred_on="2190-04-01")
        history = sheet_history(self.character, nodes=[node])
        self.assertEqual(len(history["dated"]), 1)
        self.assertEqual(history["dated"][0].note["title"], "1 rez")
        self.assertEqual(history["node_count"], 0)
        self.assertEqual(history["note_count"], 1)

    def test_a_node_about_no_save_stands_on_its_own(self):
        history = sheet_history(self.character, nodes=[self.node(title="Debrief")])
        # Undated, because the fiction has not dated it -- a node is not dated by having been typed.
        self.assertEqual(history["dated"], [])
        self.assertEqual([line.kind for line in history["undated"]], ["node"])
        self.assertEqual(history["undated"][0].title, "Debrief")
        self.assertEqual(history["node_count"], 1)

    def test_a_dated_node_that_is_not_about_a_save_joins_the_fiction_order(self):
        self.add_state(1)
        self.add_state(2)
        history = sheet_history(
            self.character,
            nodes=[
                self.node(id=1, title="Debrief", occurred_on="2190-02-01"),
                self.node(id=2, revision=1, occurred_on="2190-05-01"),
            ],
        )
        self.assertEqual([line.key for line in history["dated"]], [("node", 1), ("state", history["dated"][1].key[1])])
        self.assertEqual([line.when for line in history["dated"]], ["2190-02-01", "2190-05-01"])
        # The second save is still waiting for somebody to write about it.
        self.assertEqual([line.revision for line in history["undated"]], [2])

    def test_a_node_about_another_character_is_not_on_this_rail(self):
        history = sheet_history(
            self.character,
            nodes=[self.node(character_id=self.other_character.pk, title="Theirs", occurred_on="2190-01-01")],
        )
        self.assertEqual(history["dated"], [])
        self.assertEqual(history["node_count"], 0)

    def test_a_dossier_level_node_is_not_on_a_character_rail(self):
        # Nodes with no character belong to the dossier's published rail, which still exists.
        history = sheet_history(self.character, nodes=[self.node(character_id=None, title="Dossier-wide")])
        self.assertEqual(history["dated"], [])

    def test_a_sealed_note_still_names_the_save_it_is_about(self):
        self.add_state(1)
        sealed = self.node(revision=1, title="", body_html="", locked=True, redaction_label="REQUIRES: Firewall 10")
        history = sheet_history(self.character, nodes=[sealed])
        line = history["undated"][0]
        self.assertIsNotNone(line.note)
        self.assertTrue(line.note["locked"])
        self.assertEqual(line.note["redaction_label"], "REQUIRES: Firewall 10")
        # The save itself is still readable: sealing the note does not seal the sheet.
        self.assertEqual(line.summary, "Raised Athletics 30 → 40.")

    def test_a_note_that_is_not_about_a_save_is_not_attached_to_one(self):
        self.add_state(1)
        history = sheet_history(self.character, nodes=[self.node(revision=None, title="Debrief")])
        self.assertIsNone(history["undated"][0].note)


class StateLineTests(HistoryTestCase):
    def test_a_state_line_carries_its_classification(self):
        self.add_state(1, changes=[skill_raised(30, 40)])
        line = sheet_history(self.character)["undated"][0]
        self.assertEqual(line.summary, "Raised Athletics 30 → 40.")
        self.assertEqual([event.key for event in line.meanings], ["skill_raised"])

    def test_facts_are_kept_separate_from_meanings(self):
        self.add_state(1, changes=[skill_raised(30, 40), {"path": "pointBuy.flexPoints", "op": "changed", "before": 4, "after": 3}])
        line = sheet_history(self.character)["undated"][0]
        self.assertEqual(len(line.meanings), 1)
        self.assertEqual(len(line.facts), 1)
        self.assertEqual(line.facts[0].detail, "flex points: 4 → 3")

    def test_a_state_is_classified_against_its_own_document(self):
        # Every snapshot renders from itself: the state's document is what its changes reached.
        traits = [{"path": f"pointBuy.egoTraits.{ACUMEN}", "op": "removed", "before": ACUMEN, "after": None}]
        self.add_state(1, changes=traits, document={"pointBuy": {"egoTraits": {}}})
        line = sheet_history(self.character)["undated"][0]
        self.assertEqual([event.key for event in line.meanings], ["mind_wiped"])

    def test_a_state_can_be_linked_to_its_own_page(self):
        self.add_state(7)
        history = sheet_history(self.character, state_url=lambda revision: f"/state/{revision}/")
        self.assertEqual(history["undated"][0].url, "/state/7/")

    def test_without_a_url_builder_a_state_carries_no_link(self):
        self.add_state(1)
        self.assertEqual(sheet_history(self.character)["undated"][0].url, "")

    def test_the_saver_is_named_when_there_is_one(self):
        self.add_state(1)
        self.assertEqual(sheet_history(self.character)["undated"][0].saved_by, "hist-owner")


class LoudnessTests(HistoryTestCase):
    """A long history is truncated out loud, never silently."""

    def test_a_long_undated_run_is_capped_and_counted(self):
        for revision in range(1, UNDATED_LIMIT + 4):
            self.add_state(revision)
        history = sheet_history(self.character)
        self.assertEqual(len(history["undated"]), UNDATED_LIMIT)
        self.assertEqual(history["hidden"], 3)
        self.assertEqual(history["state_count"], UNDATED_LIMIT + 3)

    def test_the_oldest_are_the_ones_dropped(self):
        for revision in range(1, UNDATED_LIMIT + 2):
            self.add_state(revision)
        history = sheet_history(self.character)
        self.assertEqual(history["undated"][0].revision, 2)
        self.assertEqual(history["undated"][-1].revision, UNDATED_LIMIT + 1)

    def test_dated_lines_are_not_capped(self):
        for revision in range(1, UNDATED_LIMIT + 4):
            self.add_state(revision)
        nodes = [
            self.node(id=revision, revision=revision, occurred_on=f"2190-01-{revision:02d}")
            for revision in range(1, UNDATED_LIMIT + 3)
        ]
        history = sheet_history(self.character, nodes=nodes)
        self.assertEqual(len(history["dated"]), UNDATED_LIMIT + 2)
        self.assertEqual(history["hidden"], 0)

    def test_an_authored_node_is_never_dropped_by_the_cap_on_saves(self):
        for revision in range(1, UNDATED_LIMIT + 5):
            self.add_state(revision)
        history = sheet_history(self.character, nodes=[self.node(id=99, title="A debrief nobody dated")])
        self.assertEqual(history["hidden"], 4)
        self.assertIn("A debrief nobody dated", [line.title for line in history["undated"]])


class NothingIsLostTests(HistoryTestCase):
    """A node is somebody's words: whatever save it names, it ends up on the rail.

    Both ways a note used to disappear are here. The attach is a slot rather than a filter, so a
    second note on one save cannot overwrite the first, and a note naming a save this rail does
    not hold matches nothing and so used to appear nowhere at all.
    """

    def test_a_second_note_on_one_save_stands_on_its_own(self):
        self.add_state(1)
        first = self.node(id=1, title="1 rez", revision=1)
        second = self.node(id=2, title="skyworm ate my leg", revision=1)
        history = sheet_history(self.character, nodes=[first, second])
        nodes = [line.title for line in history["undated"] if line.kind == "node"]
        self.assertEqual(nodes, ["skyworm ate my leg"])
        # One note is the save's own line, the other stands beside it, and neither is listed twice.
        attached = [line.note["title"] for line in history["undated"] if line.is_state and line.note]
        self.assertEqual(attached, ["1 rez"])
        self.assertEqual(history["note_count"], 1)
        self.assertEqual(history["node_count"], 1)

    def test_a_dated_note_takes_the_save_and_the_undated_one_stands_beside_it(self):
        self.add_state(1)
        remark = self.node(id=1, title="a remark", revision=1)
        rez = self.node(id=2, title="1 rez", revision=1, occurred_on="2190-04-01")
        history = sheet_history(self.character, nodes=[remark, rez])
        # Dating is what puts a save in the fiction, so the dated note is the rail's line for it.
        self.assertEqual(
            [(line.kind, (line.note or {}).get("title")) for line in history["dated"]],
            [("state", "1 rez")],
        )
        self.assertEqual([line.title for line in history["undated"] if line.kind == "node"], ["a remark"])

    def test_a_note_naming_a_save_that_is_not_here_still_appears(self):
        self.add_state(1)
        orphan = self.node(id=5, title="about a save that is gone", revision=9)
        history = sheet_history(self.character, nodes=[orphan])
        self.assertEqual(
            [line.title for line in history["undated"] if line.kind == "node"],
            ["about a save that is gone"],
        )
        # Nothing was attached to a save, and the rail does not claim otherwise.
        self.assertEqual(history["note_count"], 0)

    def test_a_revision_this_module_cannot_read_does_not_take_the_node_with_it(self):
        self.add_state(1)
        odd = self.node(id=6, title="unreadable marker", revision="")
        history = sheet_history(self.character, nodes=[odd])
        self.assertIn("unreadable marker", [line.title for line in history["undated"] if line.kind == "node"])

    def test_every_node_and_state_is_on_the_rail_exactly_once(self):
        """The invariant both defects broke, checked as one property."""
        for revision in (1, 2, 3):
            self.add_state(revision)
        nodes = [
            self.node(id=1, title="plain node"),
            self.node(id=2, title="a note", revision=2),
            self.node(id=3, title="second note", revision=2),
            self.node(id=4, title="orphan note", revision=7, occurred_on="2190-01-01"),
            self.node(id=5, title="other character", character_id=self.other_character.pk),
        ]
        history = sheet_history(self.character, nodes=nodes)
        lines = history["dated"] + history["undated"]
        keys = [line.key for line in lines]
        self.assertEqual(len(keys), len(set(keys)), "a line was listed twice")
        # Three of the four nodes on this sheet stand alone: the plain one, the second note on a
        # save, and the note naming a save that is not here.
        self.assertEqual(
            {key for key in keys if key[0] == "node"},
            {("node", 1), ("node", 3), ("node", 4)},
        )
        # The fourth is the save's own line, and it is there once.
        self.assertEqual(
            [line.note["title"] for line in lines if line.is_state and line.note], ["a note"]
        )
        self.assertEqual(len({key for key in keys if key[0] == "state"}), 3)
        # And the other sheet's node is not on this character's rail at all.
        self.assertNotIn("other character", [line.title for line in lines])


class CountsTests(HistoryTestCase):
    def test_an_empty_history_says_so(self):
        self.assertEqual(rail_counts(sheet_history(self.character)), "Nothing recorded yet")

    def test_counts_read_in_plain_words(self):
        self.add_state(1)
        self.add_state(2)
        history = sheet_history(self.character, nodes=[self.node(revision=2, occurred_on="2190-01-01")])
        self.assertEqual(rail_counts(history), "2 saved states · 1 noted")

    def test_one_state_is_not_one_states(self):
        self.add_state(1)
        self.assertEqual(rail_counts(sheet_history(self.character)), "1 saved state")

    def test_the_latest_revision_is_reported(self):
        self.add_state(1)
        self.add_state(4)
        self.assertEqual(sheet_history(self.character)["latest_revision"], 4)

    def test_a_character_with_no_states_has_no_latest(self):
        self.assertIsNone(sheet_history(self.character)["latest_revision"])
