"""Tests for the embedded-sheet contract (Phase 4).

MeshNet is narrowed to one component inside a dossier: a ``<div id="meshnet-sheet">``
that renders a single sheet and reads only the payload Django cleared for that
viewer. These tests pin the authorization matrix, that ``raw_data`` only ever
travels to the sheet's owner, and that a sealed sub-sheet stays a stub — no label,
no payload, no answer hash — on both the JSON endpoint and the rendered mount.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse

from spacemarches.contract_support import hydratable_violations, load_contract
from spacemarches.models import (
    CharacterDossier,
    CharacterSecretOverlay,
    GeneratedCharacter,
    ProtectionAccessLog,
    ReputationGrant,
)
from spacemarches.services.clearance_service import set_clearance

User = get_user_model()

SECRET_LABEL = "Hidden Async Virus"
SECRET_TRAIT = "Async Virus Conduit"


class SheetEmbedTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="embed-owner", password="pw-embed-12345")
        self.stranger = User.objects.create_user(username="embed-stranger", password="pw-embed-12345")
        self.admin = User.objects.create_superuser(
            username="embed-admin", password="pw-embed-12345", email="embed@example.com"
        )
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker Hendrix")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"aptitudes": {"COG": 15}, "internal_notes": "EDITABLE STATE"},
            summary={
                "character_name": "Ryker Hendrix",
                "concept": "Async infiltrator",
                "reputations": {"Firewall": 30},
            },
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.api = reverse("spacemarches:api_character_sheet", kwargs={"pk": self.sheet.pk})
        self.embed = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )
        self.embed_pk = reverse(
            "spacemarches:dossier_sheet_embed_by_id",
            kwargs={"pk": self.dossier.pk, "sheet_pk": self.sheet.pk},
        )

    def _grant(self, user, *, network="Firewall", points=30):
        ReputationGrant.objects.create(user=user, network=network, points=points)

    def storyteller(self):
        """A Storyteller account, shared within a test rather than created per call."""
        if not hasattr(self, "_storyteller"):
            self._storyteller = User.objects.create_user(
                username="embed-storyteller", password="pw-embed-12345", is_st=True
            )
        return self._storyteller


class SheetPayloadVisibilityTests(SheetEmbedTestCase):
    def test_owner_receives_the_editable_state(self):
        self.client.force_login(self.owner)
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["sheet"]["id"], self.sheet.pk)
        self.assertEqual(payload["sheet"]["raw_data"]["aptitudes"]["COG"], 15)
        self.assertTrue(payload["clearance"]["editable"])
        self.assertTrue(payload["clearance"]["is_owner"])

    def test_anonymous_viewer_of_a_public_sheet_gets_the_summary_only(self):
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["sheet"]["summary"]["concept"], "Async infiltrator")
        self.assertNotIn("raw_data", payload["sheet"])
        self.assertFalse(payload["clearance"]["editable"])

    def test_signed_in_visitor_also_gets_no_editable_state(self):
        self.client.force_login(self.stranger)
        payload = self.client.get(self.api).json()
        self.assertNotIn("raw_data", payload["sheet"])

    def test_private_sheet_404s_for_everyone_else(self):
        self.sheet.public_view = False
        self.sheet.save(update_fields=["public_view"])
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.api).status_code, 404)
        # Standing as a Storyteller is not reach: this sheet is private, not st_only.
        self.client.force_login(self.storyteller())
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.api).status_code, 200)

    def test_st_only_sheet_reaches_a_storyteller_without_being_published(self):
        # The owner's choice of protection is consent to Storyteller eyes, and that is a
        # different question from publication. Both flags are against the sheet here: a
        # Storyteller still reads it, because the record they need to make something happen
        # cannot be the record they are held out of.
        self.sheet.public_view = False
        self.sheet.status = GeneratedCharacter.STATUS_DRAFT
        self.sheet.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        self.sheet.save(update_fields=["public_view", "status", "protection"])
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.force_login(self.storyteller())
        response = self.client.get(self.api)
        self.assertEqual(response.status_code, 200)
        # Behind the scenes means read, not rewrite: the editable state stays with the owner.
        self.assertNotIn("raw_data", response.json()["sheet"])
        self.assertFalse(response.json()["clearance"]["editable"])
        # The owner keeps reading their own sheet, and is still the one who can edit it.
        self.client.force_login(self.owner)
        self.assertTrue(self.client.get(self.api).json()["clearance"]["editable"])

    def test_draft_sheet_is_not_published_to_viewers(self):
        self.sheet.status = GeneratedCharacter.STATUS_DRAFT
        self.sheet.save(update_fields=["status"])
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.api).status_code, 200)

    def test_unclaimed_sheet_never_appears(self):
        self.sheet.user = None
        self.sheet.save(update_fields=["user"])
        self.assertEqual(self.client.get(self.api).status_code, 404)

    def test_st_only_sheet_is_sealed_from_viewers_and_logged_for_storytellers(self):
        self.sheet.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        self.sheet.save(update_fields=["protection"])
        self.assertEqual(self.client.get(self.api).status_code, 404)

        storyteller = User.objects.create_user(
            username="embed-st", password="pw-embed-12345", is_st=True
        )
        self.client.force_login(storyteller)
        self.assertEqual(self.client.get(self.api).status_code, 200)
        self.assertEqual(
            ProtectionAccessLog.objects.filter(
                target_kind=ProtectionAccessLog.TARGET_CHARACTER,
                target_pk=self.sheet.pk,
                note="Embedded sheet read",
            ).count(),
            1,
        )

    def test_secret_locked_sheet_opens_when_the_cipher_is_entered(self):
        self.sheet.protection = GeneratedCharacter.PROTECTION_SECRET
        self.sheet.secret_puzzle_prompt = "What did the muse forget?"
        self.sheet.save(update_fields=["protection", "secret_puzzle_prompt"])
        from spacemarches.services.protection_service import set_secret

        set_secret(self.sheet, "What did the muse forget?", "vanish")

        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.api).status_code, 404)
        self.client.post(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.sheet.pk}),
            {"action": "unlock_character", "answer": "vanish"},
        )
        self.assertEqual(self.client.get(self.api).status_code, 200)


class SealedOverlayOnSheetTests(SheetEmbedTestCase):
    def setUp(self):
        super().setUp()
        self.overlay = CharacterSecretOverlay.objects.create(
            character=self.sheet,
            dossier=self.dossier,
            label=SECRET_LABEL,
            payload={"traits": [SECRET_TRAIT]},
            note="Surfaces under stress.",
        )
        set_clearance(self.overlay, kind="secret", puzzle="A word hidden elsewhere.", answer="vanish")

    def test_sealed_overlay_is_a_stub_with_no_label_payload_or_answer(self):
        response = self.client.get(self.api)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertNotIn(SECRET_LABEL, body)
        self.assertNotIn(SECRET_TRAIT, body)
        self.assertNotIn("vanish", body)

        payload = response.json()
        self.assertEqual(len(payload["locked_overlays"]), 1)
        stub = payload["locked_overlays"][0]
        self.assertTrue(stub["locked"])
        self.assertEqual(stub["id"], self.overlay.pk)
        self.assertNotIn("label", stub)
        self.assertNotIn("payload", stub)
        self.assertEqual(stub["puzzle_prompt"], "A word hidden elsewhere.")

    def test_the_owner_always_sees_their_own_overlay(self):
        self.client.force_login(self.owner)
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["clearance"]["is_owner"], True)
        cleared = [o for o in payload["overlays"] if not o["locked"]]
        self.assertEqual(cleared[0]["label"], SECRET_LABEL)
        self.assertEqual(payload["merged"]["traits"], [SECRET_TRAIT])

    def test_reputation_releases_the_overlay_onto_the_sheet(self):
        self.overlay.clearance_kind = "rep"
        self.overlay.required_rep_network = "Firewall"
        self.overlay.required_rep_value = 30
        self.overlay.save(update_fields=["clearance_kind", "required_rep_network", "required_rep_value"])

        self.client.force_login(self.stranger)
        sealed = self.client.get(self.api).json()
        self.assertEqual(len(sealed["locked_overlays"]), 1)
        self.assertNotIn("traits", sealed["merged"])

        self._grant(self.stranger)
        released = self.client.get(self.api).json()
        self.assertEqual(released["locked_overlays"], [])
        self.assertEqual(released["merged"]["traits"], [SECRET_TRAIT])
        self.assertEqual(released["merged"]["secret_overlays_applied"], [SECRET_LABEL])

    def test_cipher_entered_on_the_embed_page_releases_the_overlay(self):
        self.client.force_login(self.stranger)
        self.client.post(self.embed, {"action": "unlock_overlay", "target_pk": str(self.overlay.pk), "answer": "vanish"})
        payload = self.client.get(self.api).json()
        self.assertEqual(payload["locked_overlays"], [])
        self.assertEqual(payload["merged"]["traits"], [SECRET_TRAIT])

    def test_wrong_cipher_leaves_the_seal_in_place(self):
        self.client.force_login(self.stranger)
        self.client.post(self.embed, {"action": "unlock_overlay", "target_pk": str(self.overlay.pk), "answer": "nope"})
        payload = self.client.get(self.api).json()
        self.assertEqual(len(payload["locked_overlays"]), 1)
        self.assertNotIn("traits", payload["merged"])

    def test_clearing_a_sibling_sheets_overlay_does_not_leak_onto_this_mount(self):
        other_sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Other",
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        foreign = CharacterSecretOverlay.objects.create(
            character=other_sheet, dossier=self.dossier, label="Foreign", payload={"traits": ["Sibling Trait"]}
        )
        set_clearance(foreign, kind="secret", puzzle="p", answer="vanish")

        self.client.force_login(self.stranger)
        self.client.post(self.embed, {"action": "unlock_overlay", "target_pk": str(foreign.pk), "answer": "vanish"})

        # The cipher is accepted for the dossier, but this mount reads one sheet: the
        # sibling's overlay must not surface here.
        mine = self.client.get(self.api).json()
        self.assertEqual(len(mine["locked_overlays"]), 1)
        self.assertNotIn("traits", mine["merged"])

        sibling = self.client.get(
            reverse("spacemarches:api_character_sheet", kwargs={"pk": other_sheet.pk})
        ).json()
        self.assertEqual(sibling["locked_overlays"], [])
        self.assertEqual(sibling["merged"]["traits"], ["Sibling Trait"])


class SheetEmbedPageTests(SheetEmbedTestCase):
    def test_page_renders_the_embed_mount_and_its_cleared_payload(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="meshnet-sheet"')
        self.assertContains(response, f'data-sheet-api="{self.api}"')
        self.assertContains(response, 'id="meshnet-sheet-payload"')
        # The page renders the character; the component's JSON carries the document.
        self.assertContains(response, "Ryker Hendrix")
        self.assertContains(response, 'data-sheet-mode="edit"')
        self.assertIn("pointBuy", self.component_payload(response)["document"])

    def test_viewer_page_is_read_only_and_carries_no_editable_state(self):
        self.client.force_login(self.stranger)
        response = self.client.get(self.embed)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-sheet-mode="read"')
        self.assertNotContains(response, "EDITABLE STATE")

    def test_page_is_reachable_anonymously_for_a_shared_public_sheet(self):
        response = self.client.get(self.embed)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ryker Hendrix")

    def test_page_404s_for_a_sheet_that_is_not_this_dossier(self):
        other_dossier = CharacterDossier.objects.create(user=self.stranger, character_name="Other Character")
        other_sheet = GeneratedCharacter.objects.create(
            user=self.stranger,
            dossier=other_dossier,
            character_name="Other Sheet",
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        response = self.client.get(
            reverse(
                "spacemarches:dossier_sheet_embed",
                kwargs={"slug": self.dossier.slug, "sheet_pk": other_sheet.pk},
            )
        )
        self.assertEqual(response.status_code, 404)

    def component_payload(self, response) -> dict:
        """The JSON the vendored component hydrates from, as the page ships it."""
        body = response.content.decode("utf-8")
        start = body.index('id="meshnet-sheet-payload"')
        chunk = body[start:]
        return json.loads(chunk[chunk.index(">") + 1 : chunk.index("</script>")])

    def test_the_owner_hydrates_an_editable_sheet(self):
        """The component's contract is `{document, editable}` -- and the owner may edit.

        The page's own payload keeps `editable` under `clearance`, and the component
        looks for it at the top level. Handing it the page payload unchanged made every
        reader read-only, owner included: the document rendered, the save button never
        did, and a sheet that could not be saved looked like a sheet that had not changed.
        """
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        component = self.component_payload(response)
        self.assertTrue(component["editable"])
        self.assertIn("pointBuy", component["document"])
        self.assertNotIn("clearance", component)
        self.assertNotIn("raw_data", component)

    def test_a_viewer_hydrates_nothing_to_edit(self):
        """A viewer gets no document, so the component leaves the server-rendered copy."""
        self.client.force_login(self.stranger)
        component = self.component_payload(self.client.get(self.embed))
        self.assertFalse(component["editable"])
        self.assertEqual(component["document"], {})

    def test_the_document_handed_to_the_component_satisfies_the_declared_contract(self):
        """The page ships a document the component can actually mount.

        ``sheet_document`` is the one place the translation happens, so this checks the whole
        chain: a record stored in the server's own spelling, served on a real page, read back
        out of the payload the component parses. The owner's record here is a pre-envelope one
        -- no ``pointBuy`` block, uppercase aptitude keys -- which is the shape that used to
        mount nothing at all.
        """
        self.client.force_login(self.owner)
        document = self.component_payload(self.client.get(self.embed))["document"]
        self.assertEqual(hydratable_violations(document), [])

    def test_the_component_payload_carries_the_keys_the_declaration_names(self):
        self.client.force_login(self.owner)
        payload = self.component_payload(self.client.get(self.embed))
        for key in load_contract()["mounts"]["sheet"]["payload_keys"]:
            self.assertIn(key, payload)

    def test_the_page_declines_the_site_text_scale_for_the_component(self):
        """The vendored component is rem-sized, so a root text scale inflates it (D106).

        Measured in a browser 2026-12-17: at ``data-sm-scale="112"`` the root went 16px -> 18px,
        the component's first text node 12.16px -> 13.68px, and its content 280px -> 316px inside a
        box that *shrank* 253px -> 246px -- the fields moving off screen a reader reported. The
        bundle is byte-fingerprinted and cannot be patched, so the page declines the scale instead.

        A markup pin: it asserts the rule that answers that, not the rendering. The browser
        measurement it stands for is recorded in docs/mesh-app.md section 118.
        """
        self.client.force_login(self.owner)
        body = self.client.get(self.embed).content.decode("utf-8")
        self.assertIn("html[data-sm-scale] { font-size: 100%; }", body)

    def test_a_failed_mount_is_announced(self):
        """The server-rendered fallback looks identical to a component that has not hydrated (D106).

        Measured in a browser 2026-12-17: the sheet bundle sets ``data-meshnet="failed"`` on every
        sheet page here -- its model wants a ``pointBuy.config`` our documents carry empty -- and
        the page said nothing, so a dead editor read as a working one. Markup pin, as above.
        """
        self.client.force_login(self.owner)
        body = self.client.get(self.embed).content.decode("utf-8")
        self.assertIn('.sheet-embed-mount[data-meshnet="failed"]::before', body)
        self.assertIn("could not start on this sheet", body)

    def test_a_document_the_component_cannot_mount_does_not_ship_it(self):
        """The bundle is a condition, not a fixture of the page (D107; revised by D108).

        Measured 2026-12-17 (docs/mesh-app.md section 118): the vendored bundle's model requires
        ``pointBuy.config``, ours is empty, and the mount throws before it renders anything -- so
        every sheet page shipped 2.9MB of JavaScript that could not start, behind a fallback that
        made it look like it had not hydrated yet. The server-rendered sheet is still the page.

        D108 gave the server that block to state, so "cannot mount" is no longer about the config:
        the guard asks the declaration, which names everything the component reads. What is left
        for it to refuse is a document the declaration refuses -- here an aptitude the summary
        cannot read, which the component would render as NaN -- and that still does not ship the
        bundle.
        """
        self.sheet.raw_data = {"pointBuy": {"name": "i_Ryker", "aptitudes": {"NOTANAPTITUDE": 15}}}
        self.sheet.save(update_fields=["raw_data"])
        self.client.force_login(self.owner)
        body = self.client.get(self.embed).content.decode("utf-8")
        self.assertNotIn("meshnet-embed/meshnet-embed.js", body)
        self.assertIn('id="meshnet-sheet"', body)
        self.assertIn('data-meshnet="pending"', body)

    def test_a_document_the_component_can_mount_ships_it(self):
        """The other direction, so the guard is a condition and not a removal.

        D107 saved a document carrying the ``config`` the component's own schema names and the
        bundle was served again. D108: the server states that config itself -- the point-buy rules
        are a ruleset constant, not per-character data -- so the bundle is served without anybody
        saving anything, and the guard's question is the declaration's. This is the pin that keeps
        D107 from hardening into "the embed is retired", which is a decision and not a side effect.
        """
        self.client.force_login(self.owner)
        body = self.client.get(self.embed).content.decode("utf-8")
        self.assertIn("meshnet-embed/meshnet-embed.js", body)

    def test_the_page_does_not_ship_template_comment_text(self):
        """`{# #}` does not span lines; a multi-line one renders as visible text."""
        self.client.force_login(self.owner)
        body = self.client.get(self.embed).content.decode("utf-8")
        self.assertNotIn("{#", body)
        self.assertNotIn("#}", body)

    def test_the_page_does_not_carry_the_questionnaires_attribution(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        self.assertNotContains(response, "ShadowDragon8685")
        self.assertNotContains(response, "GearheadLydia")

    def test_pk_form_of_the_mount_works_too(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.embed_pk).status_code, 200)

    def test_owner_mount_links_back_to_the_dossier_hub(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        self.assertContains(
            response, reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.dossier.pk})
        )

    def test_a_stranger_gets_no_dead_hub_link(self):
        self.client.force_login(self.stranger)
        response = self.client.get(self.embed)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response, reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.dossier.pk})
        )

    def test_sealed_overlay_is_shown_as_a_stub_with_its_prompt_only(self):
        overlay = CharacterSecretOverlay.objects.create(
            character=self.sheet, dossier=self.dossier, label=SECRET_LABEL, payload={"traits": [SECRET_TRAIT]}
        )
        set_clearance(overlay, kind="secret", puzzle="A word hidden elsewhere.", answer="vanish")
        response = self.client.get(self.embed)
        self.assertContains(response, "A word hidden elsewhere.")
        self.assertContains(response, "Submit cipher")
        self.assertNotContains(response, SECRET_LABEL)
        self.assertNotContains(response, SECRET_TRAIT)


class SheetEmbedBundleWiringTests(SheetEmbedTestCase):
    """The built component is loaded when present *and mountable*, and the page works when it is not."""

    def test_the_page_loads_the_vendored_component(self):
        """Revised 2026-12-17 (D107): a mountable document is now half the condition.

        This pin used to assert the bundle is served whenever the deployment vendored it. Measured
        alongside D107: the fixture's own document carries an empty ``pointBuy.config``, the bundle's
        model requires one, and the mount throws before it renders -- so "vendored" alone shipped
        2.9MB of JavaScript that could not start. The assertion is the same one made of a document
        that *can* mount; ``test_a_document_the_component_cannot_mount_does_not_ship_it`` is the
        other side of it.
        """
        self.client.force_login(self.owner)
        document = json.loads(self.client.get(self.api).content)["document"]
        point_buy = dict(document.get("pointBuy") or {})
        point_buy["config"] = {"currency": 1000}
        self.client.post(
            self.api,
            data=json.dumps({"document": {**document, "pointBuy": point_buy}}),
            content_type="application/json",
        )
        response = self.client.get(self.embed)
        self.assertContains(response, "spacemarches/meshnet-embed/meshnet-embed.js")
        self.assertContains(response, "spacemarches/meshnet-embed/meshnet-embed.css")

    def test_the_owner_is_told_where_to_save_and_what_to_send(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        self.assertContains(response, 'data-sheet-mode="edit"')
        self.assertContains(response, "data-sheet-save-api=")
        self.assertContains(response, 'id="meshnet-sheet-csrf"')

    def test_a_viewer_is_given_neither_a_save_target_nor_a_token(self):
        self.sheet.public_view = True
        self.sheet.save(update_fields=["public_view"])
        self.client.force_login(self.stranger)
        response = self.client.get(self.embed)
        self.assertContains(response, 'data-sheet-mode="read"')
        self.assertNotContains(response, 'id="meshnet-sheet-csrf"')

    def test_the_mount_carries_the_standalone_app_url_for_design_links(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        self.assertContains(response, "data-app-url=")

    def test_the_page_still_renders_the_cleared_sheet_without_the_bundle(self):
        """A deployment that never built the component still shows the sheet."""
        self.client.force_login(self.owner)
        with patch("spacemarches.views.SHEET_EMBED_ENTRY", "spacemarches/meshnet-embed/missing.js"):
            response = self.client.get(self.embed)
        self.assertEqual(response.status_code, 200, response.context)
        self.assertNotContains(response, "meshnet-embed.js")
        # The server-rendered copy and the payload are still there to be read.
        self.assertContains(response, 'id="meshnet-sheet"')
        self.assertContains(response, 'id="meshnet-sheet-payload"')

    def test_the_mount_element_carries_the_attributes_the_declaration_names(self):
        """Every attribute the component reads off its host element is actually emitted."""
        self.client.force_login(self.owner)
        response = self.client.get(self.embed)
        for attribute in load_contract()["mounts"]["sheet"]["attributes"]:
            self.assertContains(response, f"{attribute}=")

    def test_the_vendored_bundles_match_their_recorded_fingerprints(self):
        """The vendored copies are the deployment's only record of what shipped.

        Rebuilding the component and copying it in is a deliberate act, so the recorded bytes
        and hash move with it, and this failing is how a silent swap gets noticed. Update
        ``fixtures/meshnet_document_contract.json`` and ``static/spacemarches/README_DROPIN.md``
        together when you rebuild.
        """
        recorded = load_contract()["vendored_bundles"]["files"]
        root = (
            Path(settings.BASE_DIR) / "spacemarches" / "static" / "spacemarches" / "meshnet-embed"
        )
        for name, expected in recorded.items():
            path = root / name
            self.assertTrue(path.exists(), f"{name} was never vendored")
            raw = path.read_bytes()
            self.assertEqual(
                len(raw), expected["bytes"], f"{name} changed size -- was a rebuild recorded?"
            )
            self.assertEqual(
                hashlib.sha256(raw).hexdigest()[:16],
                expected["sha256_prefix"],
                f"{name} changed content -- was a rebuild recorded?",
            )


class UnclaimedSheetVisibilityTests(SheetEmbedTestCase):
    """The claim gate and the dossier door are the same rule, asked in one place.

    There is no owner whose consent an unclaimed record could carry, so the table reads it
    exactly as it may read the dossier holding it -- and everyone the dossier door would
    refuse is refused here too, which is what lets the hub stop offering them a link.
    """

    def _unclaim(self):
        GeneratedCharacter.objects.filter(pk=self.sheet.pk).update(user=None)
        self.sheet.refresh_from_db()

    def test_a_storyteller_reads_an_unclaimed_sheet(self):
        self._unclaim()
        self.client.force_login(self.storyteller())
        self.assertEqual(self.client.get(self.embed_pk).status_code, 200)

    def test_nobody_the_dossier_door_would_refuse_is_offered_it(self):
        self._unclaim()
        self.assertEqual(self.client.get(self.embed_pk).status_code, 404)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self.embed_pk).status_code, 404)
        # The dossier's owner is not this sheet's owner, because the sheet has none.
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.embed_pk).status_code, 404)
