"""D118: a character is created once. Brief section 145, ruling 145.7.

Ari, 2026-12-22:

> The first finalize wins, and further finalizations must be added to the timeline as a entry.

and, on what a later finalization does to the document:

> The character stands.

So the writer has three paths and these pins ask each of them:

* the first finalize creates the character, leaves the first state and a node on the rail;
* a re-finalize of the session that owns the character overwrites it and keeps the state;
* a session that owns no character, on a dossier that already has one, mints nothing and
  overwrites nothing -- it leaves a fork whose parent is the creation node.

The pins ask the writer and the surface, not the helper: section 142's lesson is that a pin
asserting our own declaration is not a pin asserting the mount.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DossierTimelineEvent,
    GeneratedCharacter,
    LifepathSession,
    SheetRevision,
)
from spacemarches.services.dossier_hub_service import _lifepath_instrument
from spacemarches.services.lifepath_service import (
    finalize_and_export_session,
    start_lifepath_session,
)

User = get_user_model()


class CharacterCreatedOnceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="once-owner", password="pw-once-12345")
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Once", slug="once"
        )

    def walk(self, name="Once"):
        """A walkthrough on this dossier, ready to finalize."""
        return start_lifepath_session(
            character_name=name, user=self.owner, dossier=self.dossier
        )

    def hub(self, slug="once"):
        return self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": slug})
        ).content.decode()

    # ---------------------------------------------------------------- the creation

    def test_the_first_finalize_creates_the_character(self):
        _session, gen = finalize_and_export_session(self.walk(), user=self.owner)
        self.assertIsNotNone(gen)
        self.assertEqual(self.dossier.generated_characters.count(), 1)
        self.assertEqual(gen.dossier, self.dossier)
        self.assertEqual(gen.source_system, GeneratedCharacter.SOURCE_LIFE_PATH)

    def test_the_creation_leaves_a_state_and_a_node_on_the_rail(self):
        """A state needs a before, so the creation leaves one -- and the rail says so."""
        _session, gen = finalize_and_export_session(self.walk(), user=self.owner)
        states = SheetRevision.objects.filter(character=gen)
        self.assertEqual(states.count(), 1)
        self.assertEqual(states.first().revision, 1)
        # The marker inside the document agrees with the state's number: SheetRevision.revision
        # "matches the revision marker stored inside the document".
        self.assertEqual(states.first().document.get("revision"), 1)

        note = DossierTimelineEvent.objects.get(
            dossier=self.dossier, character=gen, kind=DossierTimelineEvent.KIND_NOTE
        )
        self.assertEqual(note.revision, 1)

    # ---------------------------------------------------------------- the second session

    def test_a_second_walkthrough_mints_nothing_and_leaves_a_fork(self):
        _first, standing = finalize_and_export_session(self.walk(name="Once"), user=self.owner)
        before = dict(standing.raw_data)

        second, gen2 = finalize_and_export_session(self.walk(name="Twice"), user=self.owner)

        self.assertIsNone(gen2)
        self.assertEqual(self.dossier.generated_characters.count(), 1)
        standing.refresh_from_db()
        self.assertEqual(standing.raw_data, before)

        fork = DossierTimelineEvent.objects.get(
            dossier=self.dossier, kind=DossierTimelineEvent.KIND_FORK
        )
        self.assertEqual(fork.character, standing)
        self.assertIsNone(fork.revision)
        self.assertIsNotNone(fork.parent)
        self.assertEqual(fork.parent.kind, DossierTimelineEvent.KIND_NOTE)
        self.assertEqual(fork.parent.character, standing)

        # The walkthrough itself finished and kept its own chronology; it just produced no
        # character, and it did not claim the one that already stood.
        second.refresh_from_db()
        self.assertEqual(second.status, LifepathSession.STATUS_COMPLETED)
        self.assertIsNone(second.generated_character)

    def test_a_second_walkthrough_leaves_the_first_characters_state_alone(self):
        _first, standing = finalize_and_export_session(self.walk(), user=self.owner)
        finalize_and_export_session(self.walk(name="Twice"), user=self.owner)
        self.assertEqual(
            list(
                SheetRevision.objects.filter(character=standing).values_list(
                    "revision", flat=True
                )
            ),
            [1],
        )

    # ---------------------------------------------------------------- the re-finalize

    def test_a_re_finalize_overwrites_the_character_and_keeps_the_state(self):
        session, standing = finalize_and_export_session(self.walk(), user=self.owner)
        _again, gen2 = finalize_and_export_session(session, user=self.owner)

        self.assertEqual(gen2.pk, standing.pk)
        self.assertEqual(self.dossier.generated_characters.count(), 1)
        self.assertEqual(
            sorted(
                SheetRevision.objects.filter(character=standing).values_list(
                    "revision", flat=True
                )
            ),
            [1, 2],
        )
        self.assertEqual(gen2.raw_data.get("revision"), 2)
        notes = DossierTimelineEvent.objects.filter(
            dossier=self.dossier, character=standing, kind=DossierTimelineEvent.KIND_NOTE
        ).order_by("id")
        self.assertEqual([note.revision for note in notes], [1, 2])

    # ---------------------------------------------------------------- no dossier

    def test_a_walkthrough_with_no_dossier_creates_as_before(self):
        """The rule is about a dossier's character, so a loose walkthrough is untouched."""
        session = start_lifepath_session(character_name="Loose", user=self.owner)
        _session, gen = finalize_and_export_session(session, user=self.owner)

        self.assertIsNotNone(gen)
        self.assertIsNone(gen.dossier)
        self.assertEqual(DossierTimelineEvent.objects.count(), 0)
        # The state is kept anyway: it belongs to the character, not to a dossier.
        self.assertEqual(SheetRevision.objects.filter(character=gen).count(), 1)

    # ---------------------------------------------------------------- the offer

    def test_the_instrument_offers_no_creation_once_a_character_exists(self):
        """The defect itself: the card offered "New walkthrough" exactly when one existed."""
        _session, gen = finalize_and_export_session(self.walk(), user=self.owner)
        sessions = list(LifepathSession.objects.filter(dossier=self.dossier))

        instrument = _lifepath_instrument(
            sessions=sessions,
            session_url=lambda session: f"/spacemarches/lifepath/{session.pk}/",
            start_url="/spacemarches/lifepath/?dossier=1",
            is_owner=True,
            has_character=True,
        )
        self.assertEqual(instrument["actions"], [])
        self.assertEqual(instrument["primary_label"], "Open walkthrough")

    def test_a_character_record_with_no_walkthrough_still_offers_one(self):
        """The primary is not the door. With no walkthrough to open, starting one is honest --
        a walkthrough on a record that already has a character is a fork, and Ari wants forking
        available ("Allow forking/updating of the character sheets"). So the entry stays and
        only the "New walkthrough" action goes."""
        instrument = _lifepath_instrument(
            sessions=[],
            session_url=lambda session: f"/spacemarches/lifepath/{session.pk}/",
            start_url="/spacemarches/lifepath/?dossier=1",
            is_owner=True,
            has_character=True,
        )
        self.assertEqual(instrument["primary_label"], "Start a walkthrough")
        self.assertEqual(instrument["primary_url"], "/spacemarches/lifepath/?dossier=1")
        self.assertEqual(instrument["actions"], [])

    def test_the_instrument_still_offers_a_walkthrough_before_the_first_finalize(self):
        instrument = _lifepath_instrument(
            sessions=[],
            session_url=lambda session: f"/spacemarches/lifepath/{session.pk}/",
            start_url="/spacemarches/lifepath/?dossier=1",
            is_owner=True,
            has_character=False,
        )
        self.assertEqual(instrument["primary_label"], "Start a walkthrough")
        self.assertEqual(instrument["primary_url"], "/spacemarches/lifepath/?dossier=1")

    def test_the_hub_offers_no_new_walkthrough_once_a_character_exists(self):
        finalize_and_export_session(self.walk(), user=self.owner)
        self.client.force_login(self.owner)
        html = self.hub()
        self.assertIn("Open walkthrough", html)
        self.assertNotIn("New walkthrough", html)

    def test_the_hub_offers_a_walkthrough_on_a_record_with_no_character(self):
        CharacterDossier.objects.create(user=self.owner, character_name="Fresh", slug="fresh")
        self.client.force_login(self.owner)
        html = self.hub("fresh")
        self.assertIn("Start a walkthrough", html)
