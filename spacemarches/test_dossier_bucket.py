"""Tests for the SCP-style dossier bucket clearance gate.

The property under test is a security property, not a rendering preference:
sealed content must never reach the client payload.

Covers:
- rep gates (grants + the viewer's own sheet reputations, highest not summed)
- cipher gates (submit via the bucket API, log the access, rotate the answer)
- rep_or_secret gates (either path clears)
- ST-only gates (logged for the owner)
- owner preview (sees unpublished blocks; strangers never do)
- secret overlays (a sealed overlay must not leak its label or payload)
- cross-dossier isolation and unclaimed-dossier refusal
"""
from __future__ import annotations

import json

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import (
    CharacterDossier,
    CharacterSecretOverlay,
    DossierSection,
    DossierTimelineEvent,
    GeneratedCharacter,
    ProtectionAccessLog,
    ReputationGrant,
)
from spacemarches.services.clearance_service import (
    GATE_REP,
    GATE_REP_OR_SECRET,
    GATE_SECRET,
    GATE_ST_ONLY,
    bucket_payload,
    clearance_state,
    merge_overlay_payload,
    reputation_score,
    set_clearance,
)

User = get_user_model()


class BucketTestCase(TestCase):
    """Shared fixtures: an owner with a dossier, a stranger, a Storyteller."""

    def setUp(self):
        self.owner = User.objects.create_user(username="bucket-owner", password="pw-owner-12345")
        self.stranger = User.objects.create_user(username="bucket-stranger", password="pw-stranger-12345")
        self.st = User.objects.create_user(username="bucket-st", password="pw-st-12345", is_st=True)
        self.dossier = CharacterDossier.objects.create(
            user=self.owner,
            character_name="Ryker Hendrix",
            narrative_voice=CharacterDossier.VOICE_FIRST_PERSON,
        )
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            summary={"character_name": "Ryker Hendrix", "reputations": {"Firewall": 10}},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )

    def section(self, **kwargs):
        defaults = {
            "dossier": self.dossier,
            "kind": DossierSection.KIND_BIO,
            "title": "Subject background",
            "body": "Public background text.",
            "order": 1,
        }
        defaults.update(kwargs)
        return DossierSection.objects.create(**defaults)

    def sections_by_id(self, payload):
        return {item["id"]: item for item in payload["sections"]}

    def timeline_by_id(self, payload):
        return {item["id"]: item for item in payload["timeline"]}


class ReputationGateTests(BucketTestCase):
    def test_grant_opens_a_rep_gated_section(self):
        section = self.section(title="Sealed bio", body="THE HIDDEN ASYNC VIRUS")
        set_clearance(section, kind=GATE_REP, network="Firewall", value=30)

        blocked = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[section.pk]
        self.assertTrue(blocked["locked"])
        self.assertNotIn("body_markdown", blocked)
        self.assertNotIn("THE HIDDEN ASYNC VIRUS", json.dumps(blocked))
        self.assertEqual(blocked["clearance"]["required_rep_network"], "Firewall")
        self.assertEqual(blocked["clearance"]["required_rep_value"], 30)

        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=31)
        cleared = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[section.pk]
        self.assertFalse(cleared["locked"])
        self.assertEqual(cleared["clearance"]["cleared_via"], "rep")
        self.assertIn("THE HIDDEN ASYNC VIRUS", cleared["body_html"])

    def test_rep_is_case_insensitive_and_network_specific(self):
        section = self.section(body="gated")
        set_clearance(section, kind=GATE_REP, network="firewall", value=10)
        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=10)
        state = clearance_state(section, self._request(), self.stranger)
        self.assertTrue(state["allowed"])

        other = self.section(title="Other net", body="gated")
        set_clearance(other, kind=GATE_REP, network="Gatekeeper", value=10)
        self.assertFalse(clearance_state(other, self._request(), self.stranger)["allowed"])

    def test_viewer_sheet_reputation_contributes_highest_not_sum(self):
        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=5)
        for name, score in (("A", 20), ("B", 25), ("C", 4)):
            GeneratedCharacter.objects.create(
                user=self.stranger,
                character_name=f"Sheet {name}",
                summary={"reputations": {"Firewall": score}},
            )
        # 5 grant + best sheet (25), never 5 + 20 + 25 + 4
        self.assertEqual(reputation_score(self.stranger, "Firewall"), 30)

    def test_negative_grant_lowers_the_total(self):
        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=30)
        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=-5, reason="Correction")
        self.assertEqual(reputation_score(self.stranger, "Firewall"), 25)


class CipherGateTests(BucketTestCase):
    def test_stub_exposes_prompt_and_hint_but_never_the_body(self):
        section = self.section(title="Sealed", body="CLASSIFIED")
        set_clearance(
            section,
            kind=GATE_SECRET,
            puzzle="A word hidden in another dossier's BIO.",
            answer="vanish",
        )
        stub = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[section.pk]
        self.assertEqual(stub["puzzle_prompt"], "A word hidden in another dossier's BIO.")
        self.assertNotIn("CLASSIFIED", json.dumps(stub))

    def test_api_submit_correct_cipher_unlocks_and_logs(self):
        section = self.section(title="Sealed", body="CLASSIFIED")
        set_clearance(section, kind=GATE_SECRET, puzzle="Hint", answer="vanish")

        client = self.client
        client.force_login(self.stranger)
        sealed = client.post(
            f"/spacemarches/api/dossier/{self.dossier.pk}/bucket/",
            {"action": "cipher", "target_kind": "dossier_section", "target_pk": section.pk, "answer": "wrong"},
        )
        self.assertEqual(sealed.status_code, 403)

        ok = client.post(
            f"/spacemarches/api/dossier/{self.dossier.pk}/bucket/",
            {"action": "cipher", "target_kind": "dossier_section", "target_pk": section.pk, "answer": "vanish"},
        )
        self.assertEqual(ok.status_code, 200)
        payload = ok.json()
        self.assertEqual(payload["status"], "unlocked")
        unlocked = {item["id"]: item for item in payload["bucket"]["sections"]}[section.pk]
        self.assertIn("CLASSIFIED", unlocked["body_html"])

        logged = ProtectionAccessLog.objects.filter(
            target_kind=ProtectionAccessLog.TARGET_DOSSIER_SECTION,
            target_pk=section.pk,
            viewer=self.stranger,
        )
        self.assertEqual(logged.count(), 1)
        self.assertEqual(logged.first().note, "Bypass cipher accepted")

    def test_api_rejects_cross_dossier_target(self):
        other_owner = User.objects.create_user(username="bucket-other")
        other_dossier = CharacterDossier.objects.create(user=other_owner, character_name="Someone Else")
        foreign = DossierSection.objects.create(dossier=other_dossier, title="Not yours", body="secret")

        client = self.client
        client.force_login(self.stranger)
        resp = client.post(
            f"/spacemarches/api/dossier/{self.dossier.pk}/bucket/",
            {"action": "cipher", "target_kind": "dossier_section", "target_pk": foreign.pk, "answer": "anything"},
        )
        self.assertEqual(resp.status_code, 404)

    def test_rep_or_secret_clears_either_way(self):
        by_rep = self.section(title="Either way", body="REP-PATH")
        set_clearance(by_rep, kind=GATE_REP_OR_SECRET, network="Firewall", value=30)
        by_cipher = self.section(title="Either way 2", body="CIPHER-PATH")
        set_clearance(by_cipher, kind=GATE_REP_OR_SECRET, network="Firewall", value=30, answer="vanish")

        payload = bucket_payload(self.dossier, self._request(), self.stranger)
        locked = self.sections_by_id(payload)
        self.assertTrue(locked[by_rep.pk]["locked"])
        self.assertIn("or find the bypass cipher", locked[by_cipher.pk]["clearance"]["reason"])

        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=30)
        payload = bucket_payload(self.dossier, self._request(), self.stranger)
        revealed = self.sections_by_id(payload)
        self.assertEqual(revealed[by_rep.pk]["clearance"]["cleared_via"], "rep")
        # Still sealed by cipher for a viewer with rep 0 who has not submitted it.
        other = User.objects.create_user(username="bucket-poor")
        payload = bucket_payload(self.dossier, self._request(), other)
        self.assertTrue(self.sections_by_id(payload)[by_rep.pk]["locked"])


class StOnlyAndOwnerTests(BucketTestCase):
    def test_st_only_is_staff_gated_and_logged(self):
        section = self.section(title="ST debrief", body="ST-ONLY-TEXT")
        set_clearance(section, kind=GATE_ST_ONLY)

        stranger_view = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[section.pk]
        self.assertTrue(stranger_view["locked"])
        self.assertNotIn("ST-ONLY-TEXT", json.dumps(stranger_view))

        st_view = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.st))[section.pk]
        self.assertIn("ST-ONLY-TEXT", st_view["body_html"])
        self.assertTrue(
            ProtectionAccessLog.objects.filter(
                target_kind=ProtectionAccessLog.TARGET_DOSSIER_SECTION,
                target_pk=section.pk,
                viewer=self.st,
                protection_type=GATE_ST_ONLY,
            ).exists()
        )

    def test_owner_sees_sealed_blocks_and_reports_the_path(self):
        section = self.section(title="Mine", body="OWNER-VIEW")
        set_clearance(section, kind=GATE_REP, network="Firewall", value=99)
        mine = self.sections_by_id(bucket_payload(self.dossier, self._request(), self.owner))[section.pk]
        self.assertFalse(mine["locked"])
        self.assertEqual(mine["clearance"]["cleared_via"], "owner")
        self.assertIn("OWNER-VIEW", mine["body_html"])

    def test_unpublished_blocks_are_owner_only(self):
        draft = self.section(title="Draft", body="NOT YET PUBLISHED", is_published=False)
        stranger_payload = bucket_payload(self.dossier, self._request(), self.stranger)
        self.assertNotIn(draft.pk, self.sections_by_id(stranger_payload))
        owner_payload = bucket_payload(self.dossier, self._request(), self.owner)
        self.assertIn(draft.pk, self.sections_by_id(owner_payload))


class SecretOverlayTests(BucketTestCase):
    def overlay(self, **kwargs):
        defaults = {
            "character": self.character,
            "dossier": self.dossier,
            "label": "Hidden Async Virus",
            "payload": {"traits": ["Async Virus"], "sleights": ["Deep Learning"]},
            "note": "Concealed strain surfaced under stress.",
        }
        defaults.update(kwargs)
        return CharacterSecretOverlay.objects.create(**defaults)

    def test_sealed_overlay_leaks_neither_label_nor_payload(self):
        overlay = self.overlay()
        set_clearance(overlay, kind=GATE_REP, network="Firewall", value=30)
        payload = bucket_payload(self.dossier, self._request(), self.stranger)
        stub = payload["overlays"][0]
        self.assertTrue(stub["locked"])
        self.assertNotIn("label", stub)
        self.assertNotIn("payload", stub)
        self.assertNotIn("Async", json.dumps(stub))

    def test_cleared_overlay_merges_into_the_sheet_payload(self):
        overlay = self.overlay()
        set_clearance(overlay, kind=GATE_REP, network="Firewall", value=30)
        ReputationGrant.objects.create(user=self.stranger, network="Firewall", points=30)

        payload = bucket_payload(self.dossier, self._request(), self.stranger)
        cleared = payload["overlays"][0]
        self.assertEqual(cleared["label"], "Hidden Async Virus")

        base = {"traits": ["Baseline Trait"], "sleights": ["Standard"], "flex": 1}
        merged = merge_overlay_payload(base, [cleared])
        self.assertEqual(merged["traits"], ["Baseline Trait", "Async Virus"])
        self.assertEqual(merged["sleights"], ["Standard", "Deep Learning"])
        self.assertEqual(merged["flex"], 1)
        self.assertEqual(merged["secret_overlays_applied"], ["Hidden Async Virus"])

    def test_character_overlay_endpoint_gates_by_viewer(self):
        overlay = self.overlay()
        set_clearance(overlay, kind=GATE_ST_ONLY)

        client = self.client
        # A published sheet serves anonymice sealed stubs only (the cipher prompt is public).
        anon = client.get(f"/spacemarches/api/characters/{self.character.pk}/secret-overlays/")
        self.assertEqual(anon.status_code, 200)
        anon_overlay = anon.json()["overlays"][0]
        self.assertTrue(anon_overlay["locked"])
        self.assertNotIn("Async", json.dumps(anon.json()))

        # An unpublished sheet is never served to a stranger at all.
        self.character.public_view = False
        self.character.save(update_fields=["public_view"])
        private = client.get(f"/spacemarches/api/characters/{self.character.pk}/secret-overlays/")
        self.assertEqual(private.status_code, 404)
        self.character.public_view = True
        self.character.save(update_fields=["public_view"])

        client.force_login(self.stranger)
        resp = client.get(f"/spacemarches/api/characters/{self.character.pk}/secret-overlays/")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["overlays"][0]["locked"])

        client.force_login(self.st)
        resp = client.get(f"/spacemarches/api/characters/{self.character.pk}/secret-overlays/")
        self.assertFalse(resp.json()["overlays"][0]["locked"])


class TimelineTests(BucketTestCase):
    def event(self, **kwargs):
        defaults = {
            "dossier": self.dossier,
            "kind": DossierTimelineEvent.KIND_MISSION_LOG,
            "title": "Operation Iapetus",
            "body": "Chronological detail.",
            "sort_order": 1,
        }
        defaults.update(kwargs)
        return DossierTimelineEvent.objects.create(**defaults)

    def test_locked_event_is_redacted_but_stays_on_the_rail(self):
        event = self.event(title="Redacted run", body="THE REAL EVENTS")
        set_clearance(event, kind=GATE_SECRET, puzzle="Where is it hidden?", answer="vanish")
        stub = self.timeline_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[event.pk]
        self.assertTrue(stub["locked"])
        self.assertEqual(stub["redaction_label"], "REDACTED")
        self.assertNotIn("THE REAL EVENTS", json.dumps(stub))
        self.assertEqual(stub["event_kind"], DossierTimelineEvent.KIND_MISSION_LOG)
        # A sealed line still says what kind of line it is, and says it in words: the token is for
        # code, and the rail that prints the stub must not put `mission_log` in front of a reader.
        self.assertEqual(stub["event_kind_label"], "Mission log")

    def test_a_locked_stub_keeps_the_metadata_a_reader_needs_to_place_it(self):
        """Sealing hides the words, not the fact that a line exists or where it belongs.

        The sheet and the revision marker are what let a sealed note stay *on* the rail attached
        to the save it is about. Leaving them out did not make the note private -- it made it
        disappear, which is a different thing and a worse one.
        """
        event = self.event(
            title="Redacted run",
            character=self.character,
            revision=2,
            kind=DossierTimelineEvent.KIND_NOTE,
        )
        set_clearance(event, kind=GATE_SECRET, puzzle="Where is it hidden?", answer="vanish")
        stub = self.timeline_by_id(bucket_payload(self.dossier, self._request(), self.stranger))[event.pk]
        self.assertTrue(stub["locked"])
        self.assertEqual(stub["character_id"], self.character.pk)
        self.assertEqual(stub["revision"], 2)
        self.assertNotIn("Redacted run", json.dumps(stub))

    def test_forks_reference_their_parent(self):
        root = self.event(title="Root", sort_order=1)
        fork = self.event(title="Alternate outcome", kind=DossierTimelineEvent.KIND_FORK, parent=root, sort_order=2)
        payload = bucket_payload(self.dossier, self._request(), self.owner)
        by_id = self.timeline_by_id(payload)
        self.assertIsNone(by_id[root.pk]["fork_of"])
        self.assertEqual(by_id[fork.pk]["fork_of"], root.pk)

    def test_root_only_leaks_when_public(self):
        draft = self.event(title="Draft event", is_published=False)
        stranger_payload = bucket_payload(self.dossier, self._request(), self.stranger)
        self.assertNotIn(draft.pk, self.timeline_by_id(stranger_payload))
        owner_payload = bucket_payload(self.dossier, self._request(), self.owner)
        self.assertIn(draft.pk, self.timeline_by_id(owner_payload))


class BucketEndpointTests(BucketTestCase):
    def test_unclaimed_dossier_is_never_served(self):
        unclaimed = CharacterDossier.objects.create(user=None, character_name="Drifting Ghost")
        resp = self.client.get(f"/spacemarches/api/dossier/{unclaimed.pk}/bucket/")
        self.assertEqual(resp.status_code, 404)

    def test_claimed_dossier_serves_a_filtered_bucket(self):
        public = self.section(title="Public BIO", body="Everyone sees this.")
        sealed = self.section(title="Sealed", body="NOBODY SEES THIS")
        set_clearance(sealed, kind=GATE_REP, network="Firewall", value=30)

        resp = self.client.get(f"/spacemarches/api/dossier/{self.dossier.pk}/bucket/")
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        by_id = {item["id"]: item for item in payload["sections"]}
        self.assertIn("Everyone sees this.", by_id[public.pk]["body_html"])
        self.assertNotIn("NOBODY SEES THIS", json.dumps(payload))
        self.assertFalse(payload["viewer"]["is_owner"])

    def test_clear_clearance_returns_a_block_to_plain_content(self):
        from spacemarches.services.clearance_service import clear_clearance

        section = self.section(title="Was sealed", body="NOW OPEN")
        set_clearance(section, kind=GATE_SECRET, puzzle="?", answer="vanish")
        section.refresh_from_db()
        self.assertTrue(section.secret_answer_hash)
        clear_clearance(section)
        section.refresh_from_db()
        self.assertEqual(section.clearance_kind, "none")
        self.assertEqual(section.secret_answer_hash, "")
        payload = bucket_payload(self.dossier, self._request(), self.stranger)
        self.assertIn("NOW OPEN", self.sections_by_id(payload)[section.pk]["body_html"])

    def test_rotating_the_cipher_keeps_the_prompt(self):
        section = self.section(title="Rotate", body="SEALED")
        set_clearance(section, kind=GATE_SECRET, puzzle="Old hint", answer="vanish")
        set_clearance(section, kind=GATE_SECRET, puzzle="New hint", answer="scram")
        section.refresh_from_db()
        self.assertEqual(section.secret_puzzle_prompt, "New hint")
        self.assertTrue(section.secret_answer_hash)
        state = clearance_state(section, self._request(), self.stranger)
        self.assertFalse(state["allowed"])


def _request(client=None, session=None):
    """Build a lightweight request carrying a mutable session for session unlocks."""
    from django.contrib.sessions.backends.db import SessionStore
    from django.test import RequestFactory

    factory = RequestFactory()
    request = factory.get("/")
    request.session = session if session is not None else SessionStore()
    request.user = None
    return request


# Bind the session-aware request helper onto the test case so each test gets a fresh session.
BucketTestCase._request = staticmethod(_request)
