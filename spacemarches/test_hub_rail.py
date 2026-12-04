"""The rail panel on the hub: what happened to this character, in one place.

The read model is tested on its own in `test_sheet_history.py`; what these tests hold is that the
panel is *there*, that it is there for the people entitled to it, and that the two things a reader
must never confuse -- the fiction's dates and the table's timestamps -- arrive labelled as what they
are.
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
from spacemarches.services.clearance_service import GATE_REP, set_clearance

User = get_user_model()

ATHLETICS = "activeSkill:ep-crb:a0JqaPCfT0B5KYDp"


class HubRailTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="rail-owner", password="pw-rail-12345")
        self.storyteller = User.objects.create_user(
            username="rail-st", password="pw-rail-12345", is_st=True
        )
        self.other = User.objects.create_user(username="rail-other", password="pw-rail-12345")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Curi", slug="curi"
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Curi",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Curi"}},
            summary={"character_name": "Curi"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.hub = reverse("spacemarches:dossier_hub", kwargs={"slug": self.dossier.slug})

    def add_state(self, revision, *, changes=None, document=None):
        return SheetRevision.objects.create(
            character=self.sheet,
            revision=revision,
            document=document or {"pointBuy": {"name": "i_Curi"}},
            changes=changes
            if changes is not None
            else [{"path": f"pointBuy.skills.{ATHLETICS}", "op": "changed", "before": 30, "after": 40}],
            saved_by=self.owner,
        )

    def note(self, *, revision=None, title="skyworm ate my leg", occurred_on=None, **kwargs):
        return DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.sheet,
            revision=revision,
            kind=DossierTimelineEvent.KIND_NOTE if revision else DossierTimelineEvent.KIND_EVENT,
            title=title,
            occurred_on=occurred_on,
            is_published=kwargs.pop("is_published", True),
            **kwargs,
        )

    def page(self, as_user=None):
        self.client.force_login(as_user or self.owner)
        return self.client.get(self.hub).content.decode()


class PanelPresenceTests(HubRailTestCase):
    def test_the_owner_gets_the_rail(self):
        self.add_state(1)
        html = self.page()
        self.assertIn("What has happened to Curi", html)
        self.assertIn("Raised Athletics 30 → 40.", html)

    def test_a_storyteller_gets_the_rail_too(self):
        self.add_state(1)
        self.assertIn("What has happened to Curi", self.page(self.storyteller))

    def test_a_character_with_no_history_is_told_so_plainly(self):
        html = self.page()
        self.assertIn("Nothing here yet", html)

    def test_a_save_carries_the_tables_timestamp_as_well(self):
        state = self.add_state(4)
        html = self.page()
        self.assertIn("revision 4", html)
        self.assertIn(state.created_at.strftime("%Y-%m-%d"), html)

    def test_a_state_links_to_its_own_page(self):
        self.add_state(2)
        url = reverse("spacemarches:character_sheet_revision", kwargs={"pk": self.sheet.pk, "revision": 2})
        self.assertIn(url, self.page())

    def test_the_changes_are_behind_a_disclosure(self):
        self.add_state(1)
        html = self.page()
        self.assertIn("What this save changed", html)
        self.assertIn("<details", html)


class ClocksTests(HubRailTestCase):
    def test_a_dated_note_puts_its_save_in_the_fictions_order(self):
        self.add_state(1)
        self.note(revision=1, title="1 rez", occurred_on="2190-04-01")
        html = self.page()
        fiction = html.split("In the fiction's order")[1]
        self.assertIn("1 rez", fiction)
        self.assertIn("2190-04-01", fiction)

    def test_an_undated_save_is_not_in_the_fictions_order(self):
        self.add_state(1)
        html = self.page()
        # The state's own line is under the undated heading, and the dated group is not even
        # rendered -- there is nothing in it.
        self.assertNotIn("In the fiction's order", html)
        self.assertIn("Saves nobody has dated yet", html)

    def test_a_node_with_a_date_joins_the_fiction_order_without_a_save(self):
        self.note(title="Debrief", occurred_on="2190-05-01")
        html = self.page()
        self.assertIn("In the fiction's order", html)
        self.assertIn("Debrief", html)


class NoteDisplayTests(HubRailTestCase):
    def test_a_note_is_shown_against_the_save_it_is_about(self):
        self.add_state(1)
        self.note(revision=1, title="skyworm ate my leg", occurred_on="2190-04-01")
        html = self.page()
        self.assertIn("skyworm ate my leg", html)
        # And not a second time as a node of its own.
        self.assertEqual(html.count("skyworm ate my leg"), 1)

    def test_a_sealed_note_shows_a_lock_and_never_its_title(self):
        # The owner clears everything by definition, so the lock has to be looked at by somebody
        # else. A storyteller is the other viewer this page has, and a rep gate is not one they
        # bypass -- only a Storyteller-only gate is.
        self.add_state(1)
        sealed = self.note(revision=1, title="The secret twist")
        set_clearance(
            sealed,
            kind=GATE_REP,
            network="Firewall",
            value=40,
            redaction_label="Firewall 40",
        )
        html = self.page(self.storyteller)
        self.assertNotIn("The secret twist", html)
        self.assertIn("Firewall 40", html)
        self.assertIn("Requires Firewall 40", html)

    def test_the_owner_reads_their_own_sealed_note(self):
        self.add_state(1)
        sealed = self.note(revision=1, title="The secret twist")
        set_clearance(sealed, kind=GATE_REP, network="Firewall", value=40)
        self.assertIn("The secret twist", self.page())

    def test_an_unpublished_note_is_the_owners_alone(self):
        self.add_state(1)
        self.note(revision=1, title="Private note", is_published=False)
        self.assertIn("Private note", self.page())
        self.assertNotIn("Private note", self.page(self.storyteller))

    def test_two_notes_on_one_save_are_both_on_the_page(self):
        # One of them is the save's own note and the other stands beside it; both are somebody's
        # words, and a rail that showed only the last one would be losing a note without saying so.
        self.add_state(1)
        self.note(revision=1, title="1 rez")
        self.note(revision=1, title="skyworm ate my leg")
        html = self.page()
        self.assertIn("1 rez", html)
        self.assertIn("skyworm ate my leg", html)

    def test_a_note_naming_a_save_that_is_gone_is_still_on_the_page(self):
        self.add_state(1)
        self.note(revision=9, title="about a save that is gone")
        self.assertIn("about a save that is gone", self.page())

    def test_a_sealed_note_does_not_seal_the_save_itself(self):
        self.add_state(1)
        sealed = self.note(revision=1, title="The secret twist")
        set_clearance(sealed, kind=GATE_REP, network="Firewall", value=40)
        self.assertIn("Raised Athletics 30 → 40.", self.page())

    def test_a_fork_reads_as_a_branch(self):
        self.note(title="Alternate outcome", occurred_on="2190-06-01")
        parent = DossierTimelineEvent.objects.get(title="Alternate outcome")
        DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.sheet,
            parent=parent,
            kind=DossierTimelineEvent.KIND_FORK,
            title="The other path",
            occurred_on="2190-07-01",
        )
        html = self.page()
        self.assertIn("The other path", html)
        self.assertIn("branch", html)


class RailLinkTests(HubRailTestCase):
    """A line that cannot be opened is a line a reader can only look at."""

    def anchor_url(self, node):
        return reverse(
            "spacemarches:dossier_anchor", kwargs={"slug": self.dossier.slug, "pk": node.pk}
        )

    def test_a_node_on_the_rail_opens_its_own_page(self):
        event = self.note(title="What happened at Arecibo")
        html = self.page()
        self.assertIn(f'href="{self.anchor_url(event)}"', html)

    def test_the_branch_chip_walks_up_to_the_node_it_diverged_from(self):
        root = self.note(title="Arecibo")
        fork = DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.sheet,
            parent=root,
            kind=DossierTimelineEvent.KIND_FORK,
            title="The ward",
        )
        html = self.page()
        # The chip is the edge, and the edge is walkable: `branch` links to what it branched from.
        self.assertIn(f'href="{self.anchor_url(root)}"', html)
        self.assertIn(f'href="{self.anchor_url(fork)}"', html)

    def test_a_note_attached_to_a_save_opens_its_own_page(self):
        self.add_state(1)
        note = self.note(revision=1, title="skyworm ate my leg")
        html = self.page()
        self.assertIn(f'href="{self.anchor_url(note)}"', html)
        # And the save it is about still links to the state, which is a different page.
        self.assertIn(
            reverse(
                "spacemarches:character_sheet_revision",
                kwargs={"pk": self.sheet.pk, "revision": 1},
            ),
            html,
        )


class NodeKindTests(HubRailTestCase):
    """A node's kind is said to the reader, not printed as the database's word for it."""

    def test_a_node_says_its_kind_the_way_the_model_labels_it(self):
        event = self.note(title="What happened at Arecibo")
        event.kind = DossierTimelineEvent.KIND_MISSION_LOG
        event.save(update_fields=["kind"])
        html = self.page()
        self.assertIn("Mission log", html)
        # `mission_log` is a stored value. Nobody reads a rail to see an underscore.
        self.assertNotIn("mission_log", html)

    def test_a_debrief_reads_as_a_debrief(self):
        # The kind the wrap writes: the newest token on a rail, and the one most likely to be
        # printed raw because it has no precedent in the template.
        event = self.note(title="The ward came apart")
        event.kind = DossierTimelineEvent.KIND_DEBRIEF
        event.save(update_fields=["kind"])
        html = self.page()
        self.assertIn("Debrief", html)


class LoudnessTests(HubRailTestCase):
    def test_a_long_run_of_saves_says_how_many_it_is_not_showing(self):
        for revision in range(1, 20):
            self.add_state(revision)
        html = self.page()
        # Nineteen saves, twelve shown: the seven oldest are counted, not silently gone.
        self.assertIn("7 earlier saves not shown here", html)

    def test_the_panel_counts_what_it_holds(self):
        self.add_state(1)
        self.add_state(2)
        self.note(revision=1, title="1 rez", occurred_on="2190-01-01")
        self.assertIn("2 saved states · 1 noted", self.page())
