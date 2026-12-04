"""`GET /spacemarches/dossier/<slug>/anchor/<pk>/` -- one node of the rail, on its own page.

The route's jobs, in the order they matter: it must not be a door of its own (the hub's door decides,
plus the node's two questions -- may this viewer know it exists, may they read its words), it must
open the things a line only points at, and it must not become a second way to see something the rail
hides.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DossierTimelineEvent,
    GeneratedCharacter,
    SheetRevision,
)
from spacemarches.services.clearance_service import GATE_SECRET, set_clearance

User = get_user_model()


class AnchorRouteTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="anchor-owner", password="pw-anchor-123")
        self.stranger = User.objects.create_user(username="anchor-stranger", password="pw-anchor-123")
        self.storyteller = User.objects.create_user(
            username="anchor-st", password="pw-anchor-123", is_st=True
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Curi", slug="curi"
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}, "revision": 1},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        SheetRevision.objects.create(
            character=self.sheet,
            revision=1,
            document={"pointBuy": {"name": "i_Curi"}, "revision": 1},
            changes=[{"path": "pointBuy.flexPoints", "op": "changed", "before": 5, "after": 3}],
            saved_by=self.owner,
        )
        self.root = self.node("Arecibo")
        self.fork = self.node(
            "The ward", parent=self.root, kind=DossierTimelineEvent.KIND_FORK
        )
        self.branch = self.node(
            "The quiet way", parent=self.root, kind=DossierTimelineEvent.KIND_FORK
        )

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

    def url(self, node):
        return reverse(
            "spacemarches:dossier_anchor", kwargs={"slug": self.dossier.slug, "pk": node.pk}
        )

    def get(self, node, as_user=None):
        if as_user is not None:
            self.client.force_login(as_user)
        return self.client.get(self.url(node))


class AccessTests(AnchorRouteTests):
    def test_the_owner_gets_the_page(self):
        response = self.get(self.fork, self.owner)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The ward")

    def test_a_storyteller_gets_the_page(self):
        self.assertEqual(self.get(self.fork, self.storyteller).status_code, 200)

    def test_a_stranger_is_told_nothing(self):
        self.assertEqual(self.get(self.fork, self.stranger).status_code, 404)

    def test_an_anonymous_reader_is_sent_to_sign_in(self):
        response = self.get(self.fork)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_a_node_in_another_dossier_is_not_reachable_through_this_one(self):
        other_owner = User.objects.create_user(username="anchor-other", password="pw-anchor-123")
        other = CharacterDossier.objects.create(
            user=other_owner, character_name="Juno", slug="juno"
        )
        theirs = DossierTimelineEvent.objects.create(
            dossier=other, kind=DossierTimelineEvent.KIND_EVENT, title="Not yours"
        )
        response = self.get(theirs, self.owner)
        self.assertEqual(response.status_code, 404)

    def test_a_node_that_does_not_exist_is_a_404(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_anchor", kwargs={"slug": self.dossier.slug, "pk": 999999})
        )
        self.assertEqual(response.status_code, 404)

    def test_a_draft_is_absent_for_anyone_but_its_author(self):
        """Not a stub: a page for a draft nobody has told the table about must not exist."""
        draft = self.node("Not yet told", is_published=False)
        self.assertEqual(self.get(draft, self.storyteller).status_code, 404)
        self.assertEqual(self.get(draft, self.owner).status_code, 200)


class ThePageTests(AnchorRouteTests):
    def test_the_kind_is_said_in_words(self):
        html = self.get(self.fork, self.owner).content.decode()
        self.assertIn("Fork", html)
        self.assertNotIn("mission_log", html)

    def test_a_fork_points_at_the_node_it_diverged_from(self):
        html = self.get(self.fork, self.owner).content.decode()
        self.assertIn(self.url(self.root), html)
        self.assertIn("The path it branched from", html)

    def test_a_node_lists_the_paths_that_came_off_it(self):
        html = self.get(self.root, self.owner).content.decode()
        self.assertIn(self.url(self.fork), html)
        self.assertIn(self.url(self.branch), html)
        self.assertIn("What branches off it", html)

    def test_a_node_that_forks_from_nothing_says_so(self):
        html = self.get(self.root, self.owner).content.decode()
        self.assertIn("this node stands on its own", html)

    def test_the_body_is_rendered_markdown_and_never_raw_html(self):
        node = self.node(
            "Arecibo",
            body="The ward came apart.\n\n**Nobody** was hurt.\n\n<script>alert(1)</script>",
        )
        html = self.get(node, self.owner).content.decode()
        self.assertIn("<strong>Nobody</strong>", html)
        # The authored body is markdown rendered server-side through the project's sanitiser: the
        # script tag and what it contained never reach the page. (Asserting on the tag alone would
        # be asserting against the base template, which has scripts of its own.)
        self.assertNotIn("alert(1)", html)

    def test_both_clocks_are_shown_and_neither_stands_in_for_the_other(self):
        node = self.node("Arecibo", occurred_on="2190-04-01")
        html = self.get(node, self.owner).content.decode()
        self.assertIn("2190-04-01", html)
        self.assertIn("Written ", html)

    def test_an_undated_node_says_nobody_has_dated_it(self):
        html = self.get(self.root, self.owner).content.decode()
        self.assertIn("nobody has dated it in the fiction", html)

    def test_a_note_opens_the_save_it_is_about(self):
        note = self.node(
            "skyworm ate my leg",
            kind=DossierTimelineEvent.KIND_NOTE,
            revision=1,
        )
        html = self.get(note, self.owner).content.decode()
        self.assertIn(
            reverse(
                "spacemarches:character_sheet_revision",
                kwargs={"pk": self.sheet.pk, "revision": 1},
            ),
            html,
        )
        self.assertIn("revision 1", html)

    def test_a_sealed_node_the_viewer_wrote_shows_its_words_to_them(self):
        node = self.node("Arecibo", body="THE REAL EVENTS")
        set_clearance(node, kind=GATE_SECRET, puzzle="Where?", answer="vanish")
        html = self.get(node, self.owner).content.decode()
        self.assertIn("THE REAL EVENTS", html)

    def test_a_sealed_ancestor_is_a_lock_with_no_title(self):
        root = self.node("Arecibo", body="THE REAL EVENTS")
        set_clearance(root, kind=GATE_SECRET, puzzle="Where?", answer="vanish")
        fork = self.node("The ward", parent=root, kind=DossierTimelineEvent.KIND_FORK)
        html = self.get(fork, self.storyteller).content.decode()
        self.assertNotIn("THE REAL EVENTS", html)
        # Sealed means sealed: not the body, and not the title either.
        self.assertNotIn("Arecibo", html)
        self.assertIn("a node you have not cleared", html)
