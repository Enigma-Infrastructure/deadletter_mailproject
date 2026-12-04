"""The graph beside the rail: a node, the path above it, the paths off it.

`sheet-lifecycle-model.md` settles that relationships are edges and that the network is historical;
the edge is `DossierTimelineEvent.parent`. These tests hold the four promises the read model makes:
the walk goes the way the links point, a node the viewer may not know about is **absent** (not a
stub, and not a gap that says it was there), a node whose words are sealed is a stub with its date
and its marker, and a walk that stops early says so instead of passing a truncated path off as the
whole one.

No page here: this is the service, so it is a pure function over rows plus the clearance gate, in
the style of the rail's own tests.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory, TestCase

from spacemarches.models import CharacterDossier, DossierTimelineEvent, GeneratedCharacter
from spacemarches.services.clearance_service import GATE_SECRET, set_clearance
from spacemarches.services.timeline_graph_service import MAX_ANCESTRY, anchor_family

User = get_user_model()


class GraphTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="graph-owner", password="pw-graph-1234")
        self.storyteller = User.objects.create_user(
            username="graph-st", password="pw-graph-1234", is_st=True
        )
        self.other = User.objects.create_user(username="graph-other", password="pw-graph-1234")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Curi", slug="curi"
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )

    def request(self, user=None):
        # A session, because clearance asks one: a node unlocked by cipher is unlocked for the
        # session, and the gate reads `request.session` even when nobody has submitted anything.
        request = RequestFactory().get("/")
        request.session = SessionStore()
        request.user = user or self.owner
        return request

    def node(self, title, *, parent=None, kind=None, character=True, **kwargs):
        return DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.sheet if character else None,
            parent=parent,
            kind=kind or DossierTimelineEvent.KIND_EVENT,
            title=title,
            is_published=kwargs.pop("is_published", True),
            **kwargs,
        )

    def family(self, node, viewer=None):
        return anchor_family(node, self.request(viewer), viewer or self.owner)

    def titles(self, rows):
        return [row["title"] for row in rows]


class WalkDirectionTests(GraphTestCase):
    def test_ancestors_are_the_path_upward_nearest_first(self):
        root = self.node("Arecibo")
        middle = self.node("The ward", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        tip = self.node("The other path", parent=middle, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(tip)
        self.assertEqual(self.titles(family["ancestors"]), ["The ward", "Arecibo"])
        self.assertEqual(family["anchor"]["title"], "The other path")

    def test_branches_are_the_paths_that_came_off_it(self):
        root = self.node("Arecibo")
        self.node("The ward", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        self.node("The quiet way", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(root)
        self.assertEqual(sorted(self.titles(family["branches"])), ["The quiet way", "The ward"])
        # One level: the graph, not the tree. Each branch has a page of its own to walk onward from.
        self.assertEqual(family["ancestors"], [])

    def test_a_node_that_forks_from_nothing_has_an_empty_path(self):
        family = self.family(self.node("Arecibo"))
        self.assertEqual(family["ancestors"], [])
        self.assertEqual(family["branches"], [])
        self.assertFalse(family["truncated"])
        self.assertFalse(family["cycle"])

    def test_the_edge_is_named_in_the_serialized_rows(self):
        root = self.node("Arecibo")
        fork = self.node("The ward", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(fork)
        self.assertEqual(family["anchor"]["fork_of"], root.pk)
        self.assertIsNone(family["ancestors"][0]["fork_of"])


class BoundsTests(GraphTestCase):
    def test_a_ring_of_parents_stops_the_walk_instead_of_circling_it(self):
        first = self.node("One", kind=DossierTimelineEvent.KIND_FORK)
        second = self.node("Two", parent=first, kind=DossierTimelineEvent.KIND_FORK)
        # A ring the console cannot make and the database does not refuse: two rows pointing at
        # each other. The walk has to end, and it has to say why.
        first.parent = second
        first.save(update_fields=["parent"])
        family = self.family(second)
        self.assertTrue(family["cycle"])
        self.assertTrue(all(row["id"] != second.pk for row in family["ancestors"]))

    def test_a_chain_longer_than_the_walk_says_it_was_cut_short(self):
        node = self.node("Root")
        for number in range(MAX_ANCESTRY + 5):
            node = self.node(f"Fork {number}", parent=node, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(node)
        self.assertEqual(len(family["ancestors"]), MAX_ANCESTRY)
        self.assertTrue(family["truncated"])

    def test_a_short_chain_is_not_reported_as_cut_short(self):
        root = self.node("Root")
        fork = self.node("Fork", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(fork)
        self.assertFalse(family["truncated"])


class VisibilityTests(GraphTestCase):
    def test_an_unpublished_ancestor_is_absent_and_the_walk_continues_past_it(self):
        """A draft is the owner's alone: it is not a stub, and nothing says it was there.

        The walk goes *through* it, though -- the nodes above it are still this viewer's to read,
        and hiding them behind somebody else's draft would be the draft deciding what they see.
        """
        root = self.node("Arecibo")
        draft = self.node("Not yet told", parent=root, is_published=False)
        tip = self.node("The day after", parent=draft)
        family = self.family(tip, self.other)
        self.assertEqual(self.titles(family["ancestors"]), ["Arecibo"])

    def test_the_owner_sees_their_own_draft_in_the_path(self):
        root = self.node("Arecibo")
        draft = self.node("Not yet told", parent=root, is_published=False)
        family = self.family(draft)
        self.assertEqual(self.titles(family["ancestors"]), ["Arecibo"])
        self.assertEqual(family["anchor"]["title"], "Not yet told")

    def test_an_unpublished_branch_is_absent_from_the_list(self):
        root = self.node("Arecibo")
        self.node("Draft branch", parent=root, is_published=False)
        family = self.family(root, self.other)
        self.assertEqual(family["branches"], [])

    def test_a_sealed_ancestor_keeps_its_place_without_its_words(self):
        root = self.node("Arecibo", body="THE REAL EVENTS")
        set_clearance(root, kind=GATE_SECRET, puzzle="Where?", answer="vanish")
        fork = self.node("The ward", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        family = self.family(fork, self.other)
        sealed = family["ancestors"][0]
        self.assertTrue(sealed["locked"])
        self.assertNotIn("title", sealed)
        self.assertNotIn("THE REAL EVENTS", str(sealed))
        # The metadata a reader needs to place the line stays: a sealed node is still a node.
        self.assertEqual(sealed["occurred_on"], root.occurred_on.isoformat() if root.occurred_on else None)

    def test_a_sealed_branch_keeps_its_place_without_its_words(self):
        root = self.node("Arecibo")
        branch = self.node("The ward", parent=root, body="THE REAL EVENTS")
        set_clearance(branch, kind=GATE_SECRET, puzzle="Where?", answer="vanish")
        family = self.family(root, self.other)
        self.assertEqual(len(family["branches"]), 1)
        self.assertTrue(family["branches"][0]["locked"])

    def test_the_owner_reads_their_own_sealed_node(self):
        root = self.node("Arecibo")
        branch = self.node("The ward", parent=root, body="THE REAL EVENTS")
        set_clearance(branch, kind=GATE_SECRET, puzzle="Where?", answer="vanish")
        family = self.family(root)
        self.assertFalse(family["branches"][0]["locked"])
        self.assertEqual(family["branches"][0]["title"], "The ward")


class ThroughlineTests(GraphTestCase):
    def test_a_throughline_is_a_node_with_no_edges_to_walk(self):
        """Nothing on the model says which nodes share a throughline, so nothing is invented.

        A shared title is not an identity: two entries can be called the same thing and be about
        different lives. Until a throughline carries something that says it *is* one thread, it gets
        a page like any other node and no traversal.
        """
        first = self.node("The long road", kind=DossierTimelineEvent.KIND_THROUGHLINE)
        self.node("The long road", kind=DossierTimelineEvent.KIND_THROUGHLINE)
        family = self.family(first)
        self.assertEqual(family["ancestors"], [])
        self.assertEqual(family["branches"], [])
