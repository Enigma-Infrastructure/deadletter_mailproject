"""Tests for the owner bucket console (Phase 2) and bucket publication rendering (Phase 3).

Covers:
- ownership: only the dossier owner authors the bucket
- section / timeline / overlay create, edit, delete through the console views
- lock arming from form fields (including clamping junk input)
- the "preview as a stranger" mode showing exactly what an anonymous viewer gets
- publication pages rendering redacted stubs plus a working cipher terminal
- character publication surfacing hidden sub-sheets only once cleared
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase

from spacemarches.models import (
    CharacterDossier,
    CharacterSecretOverlay,
    DossierSection,
    DossierTimelineEvent,
    GeneratedCharacter,
    ReputationGrant,
    SheetRevision,
)

User = get_user_model()

BUCKET = "/spacemarches/dossier/id/{pk}/bucket/"


class BucketConsoleTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="console-owner", password="pw-owner-12345")
        self.other = User.objects.create_user(username="console-other", password="pw-other-12345")
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker Hendrix")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            summary={"character_name": "Ryker Hendrix", "reputations": {"Firewall": 5}},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.client.force_login(self.owner)


class ConsoleAccessTests(BucketConsoleTestCase):
    def test_anonymous_visitors_are_sent_to_login(self):
        self.client.logout()
        response = self.client.get(BUCKET.format(pk=self.dossier.pk))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_another_user_cannot_open_someone_elses_bucket(self):
        self.client.force_login(self.other)
        response = self.client.get(BUCKET.format(pk=self.dossier.pk))
        self.assertEqual(response.status_code, 404)

    def test_owner_opens_the_console(self):
        response = self.client.get(BUCKET.format(pk=self.dossier.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "owner console")
        self.assertContains(response, "Ryker Hendrix")


class SectionAuthoringTests(BucketConsoleTestCase):
    def test_create_a_public_section(self):
        response = self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/" % self.dossier.pk,
            {"title": "Subject background", "kind": "bio", "body": "Public text.", "order": "1", "is_published": "1"},
        )
        self.assertEqual(response.status_code, 302)
        section = DossierSection.objects.get(dossier=self.dossier)
        self.assertEqual(section.title, "Subject background")
        self.assertFalse(section.is_gated)
        self.assertEqual(section.order, 1)

    def test_create_a_firewall_gated_section_with_a_cipher(self):
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/" % self.dossier.pk,
            {
                "title": "Concealed strain",
                "kind": "secret_note",
                "body": "THE HIDDEN ASYNC VIRUS",
                "clearance_kind": "rep_or_secret",
                "required_rep_network": "Firewall",
                "required_rep_value": "30",
                "secret_puzzle_prompt": "A word hidden in another dossier.",
                "secret_answer": "vanish",
                "redaction_label": "DATA EXPUNGED",
                "is_published": "1",
            },
        )
        section = DossierSection.objects.get(dossier=self.dossier)
        self.assertEqual(section.clearance_kind, "rep_or_secret")
        self.assertEqual(section.required_rep_network, "Firewall")
        self.assertEqual(section.required_rep_value, 30)
        self.assertEqual(section.redaction_label, "DATA EXPUNGED")
        self.assertTrue(section.secret_answer_hash)
        self.assertNotIn("vanish", section.secret_answer_hash)

    def test_junk_clearance_input_is_clamped_not_trusted(self):
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/" % self.dossier.pk,
            {
                "title": "Junk gate",
                "body": "body",
                "clearance_kind": "definitely-not-a-gate",
                "required_rep_value": "not-a-number",
                "is_published": "1",
            },
        )
        section = DossierSection.objects.get(dossier=self.dossier)
        self.assertEqual(section.clearance_kind, "none")
        self.assertEqual(section.required_rep_value, 0)

    def test_title_is_required(self):
        response = self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/" % self.dossier.pk,
            {"title": "   ", "body": "x"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(DossierSection.objects.exists())

    def test_edit_then_delete_a_section(self):
        section = DossierSection.objects.create(dossier=self.dossier, title="Old", body="old body")
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/%d/" % (self.dossier.pk, section.pk),
            {"title": "New", "kind": "writeup", "body": "new body", "is_published": "1"},
        )
        section.refresh_from_db()
        self.assertEqual(section.title, "New")
        self.assertEqual(section.kind, "writeup")

        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/%d/delete/" % (self.dossier.pk, section.pk)
        )
        self.assertFalse(DossierSection.objects.filter(pk=section.pk).exists())

    def test_altering_another_users_section_is_impossible(self):
        foreign_dossier = CharacterDossier.objects.create(user=self.other, character_name="Other")
        foreign = DossierSection.objects.create(dossier=foreign_dossier, title="Theirs", body="secret")
        response = self.client.post(
            "/spacemarches/dossier/id/%d/bucket/section/%d/" % (self.dossier.pk, foreign.pk),
            {"title": "Hijacked", "body": "nope"},
        )
        self.assertEqual(response.status_code, 404)
        foreign.refresh_from_db()
        self.assertEqual(foreign.title, "Theirs")


class TimelineAuthoringTests(BucketConsoleTestCase):
    def test_create_entries_and_a_fork(self):
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/" % self.dossier.pk,
            {"title": "Root event", "kind": "event", "occurred_on": "2190-04-01", "sort_order": "1", "is_published": "1"},
        )
        root = DossierTimelineEvent.objects.get(title="Root event")
        self.assertEqual(root.occurred_on.isoformat(), "2190-04-01")

        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/" % self.dossier.pk,
            {
                "title": "Alternate outcome",
                "kind": "fork",
                "parent": str(root.pk),
                "character": str(self.character.pk),
                "cipher_hint": "Ask the White Vixen.",
                "clearance_kind": "secret",
                "secret_answer": "vanish",
                "is_published": "1",
            },
        )
        fork = DossierTimelineEvent.objects.get(title="Alternate outcome")
        self.assertEqual(fork.parent_id, root.pk)
        self.assertEqual(fork.character_id, self.character.pk)
        self.assertEqual(fork.cipher_hint, "Ask the White Vixen.")
        self.assertEqual(fork.clearance_kind, "secret")

    def test_a_fork_cannot_reference_an_event_from_another_dossier(self):
        foreign_dossier = CharacterDossier.objects.create(user=self.other, character_name="Other")
        foreign = DossierTimelineEvent.objects.create(dossier=foreign_dossier, title="Foreign")
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/" % self.dossier.pk,
            {"title": "Mine", "parent": str(foreign.pk), "is_published": "1"},
        )
        mine = DossierTimelineEvent.objects.get(title="Mine")
        self.assertIsNone(mine.parent_id)

    def test_delete_a_timeline_entry(self):
        event = DossierTimelineEvent.objects.create(dossier=self.dossier, title="Doomed")
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/%d/delete/" % (self.dossier.pk, event.pk)
        )
        self.assertFalse(DossierTimelineEvent.objects.filter(pk=event.pk).exists())


class TimelineStateNoteTests(BucketConsoleTestCase):
    """Attaching an entry to one save: the note the rail reads back against the changes.

    A note is not a new record type. It is an entry that names the state it happened at, which is
    what `revision` is for, and the state decides the sheet as well because a revision marker is
    only meaningful with the sheet it belongs to.
    """

    def setUp(self):
        super().setUp()
        self.state = SheetRevision.objects.create(
            character=self.character,
            revision=1,
            document={"pointBuy": {"name": "i_First"}},
            changes=[{"path": "pointBuy.flexPoints", "op": "changed", "before": 4, "after": 3}],
            saved_by=self.owner,
        )
        self.create_url = "/spacemarches/dossier/id/%d/bucket/timeline/" % self.dossier.pk

    def test_an_entry_attached_to_a_save_becomes_a_note_on_it(self):
        self.client.post(
            self.create_url,
            {"title": "skyworm ate my leg", "kind": "event", "state": str(self.state.pk), "is_published": "1"},
        )
        note = DossierTimelineEvent.objects.get(title="skyworm ate my leg")
        self.assertEqual(note.character_id, self.character.pk)
        self.assertEqual(note.revision, 1)
        # A node about one save is a note, whatever the form's kind said.
        self.assertEqual(note.kind, DossierTimelineEvent.KIND_NOTE)
        self.assertTrue(note.is_note_on_a_state)

    def test_a_node_not_about_a_save_stays_a_node(self):
        self.client.post(self.create_url, {"title": "Root event", "kind": "event", "is_published": "1"})
        node = DossierTimelineEvent.objects.get(title="Root event")
        self.assertIsNone(node.revision)
        self.assertFalse(node.is_note_on_a_state)

    def test_another_dossiers_state_cannot_be_attached(self):
        foreign_dossier = CharacterDossier.objects.create(user=self.other, character_name="Other")
        foreign_character = GeneratedCharacter.objects.create(
            user=self.other, dossier=foreign_dossier, character_name="Other"
        )
        foreign_state = SheetRevision.objects.create(
            character=foreign_character, revision=1, document={}, changes=[]
        )
        self.client.post(
            self.create_url,
            {"title": "Not mine", "state": str(foreign_state.pk), "is_published": "1"},
        )
        event = DossierTimelineEvent.objects.get(title="Not mine")
        self.assertIsNone(event.revision)
        self.assertIsNone(event.character_id)

    def test_junk_in_the_state_field_is_ignored_rather_than_stored(self):
        self.client.post(
            self.create_url,
            {"title": "Junk", "state": "drop table", "is_published": "1"},
        )
        self.assertIsNone(DossierTimelineEvent.objects.get(title="Junk").revision)

    def test_the_console_offers_the_retained_states(self):
        html = self.client.get("/spacemarches/dossier/id/%d/bucket/" % self.dossier.pk).content.decode()
        self.assertIn("Note on a save", html)
        self.assertIn(f"{self.character.character_name} — revision 1", html)

    def test_an_existing_note_shows_its_state_as_selected(self):
        note = DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.character,
            revision=1,
            kind=DossierTimelineEvent.KIND_NOTE,
            title="1 rez",
        )
        html = self.client.get("/spacemarches/dossier/id/%d/bucket/" % self.dossier.pk).content.decode()
        self.assertIn(f'value="{self.state.pk}" selected', html)
        self.assertEqual(note.revision, 1)

    def test_a_fork_with_a_state_chosen_does_not_stay_a_fork(self):
        # The state control sits beside the kind control, so an operator can pick both. A node
        # that names a save is a note on it, and the rail reads it back as that note -- leaving
        # the kind alone made a fork vanish from the rail as a fork and arrive as a save's meaning.
        self.client.post(
            self.create_url,
            {"title": "Branched", "kind": "fork", "state": str(self.state.pk), "is_published": "1"},
        )
        fork = DossierTimelineEvent.objects.get(title="Branched")
        self.assertEqual(fork.kind, DossierTimelineEvent.KIND_NOTE)
        self.assertEqual(fork.revision, 1)

    def test_the_database_refuses_a_revision_with_no_sheet(self):
        # A marker is a marker *on a sheet*; the constraint says so, so no write path can forget.
        with self.assertRaises(IntegrityError):
            DossierTimelineEvent.objects.create(dossier=self.dossier, title="Nowhere", revision=3)

    def test_the_database_refuses_a_revision_on_anything_but_a_note(self):
        # The other half of the same decision, and the half that has no form in front of it: a
        # fork, a debrief or a log cannot name a save, or the rail would file it as that save's
        # note and the entry would stop reading as what it says it is.
        for kind in (
            DossierTimelineEvent.KIND_FORK,
            DossierTimelineEvent.KIND_DEBRIEF,
            DossierTimelineEvent.KIND_MISSION_LOG,
            DossierTimelineEvent.KIND_EVENT,
        ):
            # Each attempt gets its own atomic block: a refused insert leaves the connection's
            # transaction unusable, and a TestCase is already inside one.
            with self.assertRaises(IntegrityError, msg=kind), transaction.atomic():
                DossierTimelineEvent.objects.create(
                    dossier=self.dossier, character=self.character, kind=kind, title="Wrong", revision=1
                )

    def test_the_state_is_offered_again_when_the_entry_is_edited(self):
        self.client.post(
            self.create_url, {"title": "1 rez", "state": str(self.state.pk), "is_published": "1"}
        )
        note = DossierTimelineEvent.objects.get(title="1 rez")
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/%d/" % (self.dossier.pk, note.pk),
            {"title": "2 rez", "state": str(self.state.pk), "is_published": "1"},
        )
        note.refresh_from_db()
        self.assertEqual(note.title, "2 rez")
        self.assertEqual(note.revision, 1)

    def test_detaching_a_note_from_its_save_clears_the_revision(self):
        note = DossierTimelineEvent.objects.create(
            dossier=self.dossier,
            character=self.character,
            revision=1,
            kind=DossierTimelineEvent.KIND_NOTE,
            title="1 rez",
        )
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/timeline/%d/" % (self.dossier.pk, note.pk),
            {"title": "1 rez", "state": "", "is_published": "1"},
        )
        note.refresh_from_db()
        self.assertIsNone(note.revision)


class OverlayAuthoringTests(BucketConsoleTestCase):
    def test_create_an_overlay_with_a_json_payload(self):
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/overlay/" % self.dossier.pk,
            {
                "character": str(self.character.pk),
                "label": "Hidden Async Virus",
                "payload": json.dumps({"traits": ["Async Virus"], "sleights": ["Deep Learning"]}),
                "note": "Surfaces under stress.",
                "clearance_kind": "rep",
                "required_rep_network": "Firewall",
                "required_rep_value": "30",
            },
        )
        overlay = CharacterSecretOverlay.objects.get(dossier=self.dossier)
        self.assertEqual(overlay.label, "Hidden Async Virus")
        self.assertEqual(overlay.payload["traits"], ["Async Virus"])
        self.assertEqual(overlay.clearance_kind, "rep")

    def test_invalid_json_is_rejected_without_saving(self):
        response = self.client.post(
            "/spacemarches/dossier/id/%d/bucket/overlay/" % self.dossier.pk,
            {"character": str(self.character.pk), "label": "Broken", "payload": "{not json"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CharacterSecretOverlay.objects.exists())

    def test_overlay_label_is_required(self):
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/overlay/" % self.dossier.pk,
            {"character": str(self.character.pk), "label": "  ", "payload": "{}"},
        )
        self.assertFalse(CharacterSecretOverlay.objects.exists())

    def test_overlay_must_target_a_sheet_in_the_bucket(self):
        stranger_sheet = GeneratedCharacter.objects.create(user=self.other, character_name="Not mine")
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/overlay/" % self.dossier.pk,
            {"character": str(stranger_sheet.pk), "label": "Nope", "payload": "{}"},
        )
        self.assertFalse(CharacterSecretOverlay.objects.exists())

    def test_delete_an_overlay(self):
        overlay = CharacterSecretOverlay.objects.create(
            character=self.character, dossier=self.dossier, label="Temp", payload={}
        )
        self.client.post(
            "/spacemarches/dossier/id/%d/bucket/overlay/%d/delete/" % (self.dossier.pk, overlay.pk)
        )
        self.assertFalse(CharacterSecretOverlay.objects.filter(pk=overlay.pk).exists())


class StrangerPreviewTests(BucketConsoleTestCase):
    def setUp(self):
        super().setUp()
        self.open_section = DossierSection.objects.create(
            dossier=self.dossier, title="Open file", body="Everyone reads this.", order=1
        )
        self.sealed = DossierSection.objects.create(
            dossier=self.dossier,
            title="Sealed file",
            body="NOBODY READS THIS WITHOUT CLEARANCE",
            clearance_kind="rep",
            required_rep_network="Firewall",
            required_rep_value=30,
            redaction_label="DATA EXPUNGED",
        )

    def test_preview_mode_renders_the_stranger_view(self):
        response = self.client.get(BUCKET.format(pk=self.dossier.pk) + "?preview=public")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Stranger preview")
        self.assertContains(response, "Everyone reads this.")
        self.assertContains(response, "DATA EXPUNGED")
        self.assertNotContains(response, "NOBODY READS THIS WITHOUT CLEARANCE")

    def test_console_reports_the_owners_live_reputation(self):
        response = self.client.get(BUCKET.format(pk=self.dossier.pk))
        self.assertContains(response, "Firewall")

    def test_owner_console_never_leaks_a_sealed_body_either(self):
        # The console lists blocks as stubs plus edit forms; sealed bodies are the owner's own
        # content, so they may appear here — but the *preview* payload must not. Assert the
        # service-level guarantee rather than the template's.
        from spacemarches.services.clearance_service import bucket_payload

        payload = bucket_payload(self.dossier, None, None)
        self.assertNotIn("NOBODY READS THIS WITHOUT CLEARANCE", json.dumps(payload))


class BucketPublicationTests(BucketConsoleTestCase):
    def setUp(self):
        super().setUp()
        self.review_url = "/spacemarches/dossier/id/%d/review/" % self.dossier.pk
        self.sealed = DossierSection.objects.create(
            dossier=self.dossier,
            title="Sealed file",
            body="THE HIDDEN ASYNC VIRUS",
            clearance_kind="secret",
            secret_puzzle_prompt="A word hidden elsewhere.",
            redaction_label="DATA EXPUNGED",
        )
        from spacemarches.services.clearance_service import set_clearance

        set_clearance(self.sealed, kind="secret", puzzle="A word hidden elsewhere.", answer="vanish")

    def test_publication_renders_the_redacted_block_and_a_cipher_terminal(self):
        self.client.logout()
        response = self.client.get(self.review_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "DATA EXPUNGED")
        self.assertContains(response, "A word hidden elsewhere.")
        self.assertContains(response, "Submit cipher")
        self.assertNotContains(response, "THE HIDDEN ASYNC VIRUS")

    def test_submitting_the_cipher_on_the_publication_reveals_the_block(self):
        self.client.logout()
        response = self.client.post(
            self.review_url,
            {"action": "unlock_block", "target_kind": "dossier_section", "target_pk": str(self.sealed.pk), "answer": "vanish"},
        )
        self.assertEqual(response.status_code, 302)
        follow = self.client.get(self.review_url)
        self.assertContains(follow, "THE HIDDEN ASYNC VIRUS")

    def test_wrong_cipher_keeps_the_seal(self):
        self.client.logout()
        self.client.post(
            self.review_url,
            {"action": "unlock_block", "target_kind": "dossier_section", "target_pk": str(self.sealed.pk), "answer": "nope"},
        )
        response = self.client.get(self.review_url)
        self.assertNotContains(response, "THE HIDDEN ASYNC VIRUS")

    def test_rep_gate_releases_the_block_on_the_publication(self):
        section = DossierSection.objects.create(
            dossier=self.dossier,
            title="Firewall file",
            body="FIREWALL CLEARED TEXT",
            clearance_kind="rep",
            required_rep_network="Firewall",
            required_rep_value=30,
        )
        viewer = User.objects.create_user(username="console-cleared", password="pw-viewer-12345")
        ReputationGrant.objects.create(user=viewer, network="Firewall", points=30)
        self.client.force_login(viewer)
        response = self.client.get(self.review_url)
        self.assertContains(response, "FIREWALL CLEARED TEXT")
        self.assertContains(response, "Released on reputation.")

        # A viewer without the reputation still gets the stub.
        self.client.force_login(self.other)
        response = self.client.get(self.review_url)
        self.assertNotContains(response, "FIREWALL CLEARED TEXT")
        self.assertContains(response, "Firewall 30")

    def test_character_publication_shows_a_sealed_sub_sheet_then_reveals_it(self):
        overlay = CharacterSecretOverlay.objects.create(
            character=self.character,
            dossier=self.dossier,
            label="Hidden Async Virus",
            payload={"traits": ["Async Virus"]},
            clearance_kind="secret",
        )
        from spacemarches.services.clearance_service import set_clearance

        set_clearance(overlay, kind="secret", puzzle="Where?", answer="vanish")

        char_url = "/spacemarches/character/%d/review/" % self.character.pk
        self.client.logout()
        response = self.client.get(char_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Hidden Sub-Sheets")
        self.assertNotContains(response, "Hidden Async Virus")

        self.client.post(char_url, {"action": "unlock_overlay", "target_pk": str(overlay.pk), "answer": "vanish"})
        response = self.client.get(char_url)
        self.assertContains(response, "Hidden Async Virus")
        self.assertContains(response, "revealed")

    def test_owner_sees_their_own_sealed_blocks_on_the_publication(self):
        response = self.client.get(self.review_url)
        self.assertContains(response, "THE HIDDEN ASYNC VIRUS")
