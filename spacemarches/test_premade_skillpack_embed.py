"""D93.1: the premade's four lifepath names are embedded designs, not empty spans.

Section 96 settled the render form from the vendored resolver: the client builds its
four ego-detail values from ``skillPacks.<slot>?.design.name`` and ``resolve.plain``
reads a text object's ``.value``.  A name that is a bare string, or a ``msgPlain``
carrying one of our ids, resolves to nothing -- the two id spaces are disjoint.  So
the design an embedded pack carries has to name itself as ``{"type":"plain","value":
<table name>}``.

These pins ask the payload the sheet page hands the component, not the fixture alone: a design
embedded in the file but dropped on the way to the page is the failure these catch.

Revised 2026-12-22 (D116, docs/mesh-app.md section 137): the hub no longer mounts the stats
component, so the payload under test is the **sheet page's** component_payload. The fact is
unchanged -- the four embedded skillPack designs have to reach the document -- only the
surface that hands it out.
They are pins on the *payload*, which is as far as a test can reach; that the component
then draws the four rows is a walk question and stays open (section 96.5).
"""
from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter
from spacemarches.services.character_sync_service import table_design_names

User = get_user_model()
SLOTS = ("background", "career", "interest", "faction")
FIXTURE = Path(settings.BASE_DIR) / "spacemarches" / "fixtures" / "ep2e_premade_characters.json"


class PremadeSkillPackEmbedTests(TestCase):
    """Each of the four lifepath slots, on the document the sheet page hands the component."""

    @classmethod
    def setUpTestData(cls):
        # The table must hold the rows whose names the embedded designs carry, or the
        # "resolves to the table's name" pin would compare against an empty table.
        call_command("seed_meshnet_data", verbosity=0)
        cls.owner = User.objects.create_user(
            username="premade-skillpack-owner", password="pw-skillpack-2026"
        )
        call_command("seed_premade_characters", owner=cls.owner.username, verbosity=0)
        cls.names = table_design_names()
        cls.characters = list(
            GeneratedCharacter.objects.filter(external_id__startswith="premade:")
        )

    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)

    def _sheet_document(self, character):
        response = self.client.get(
            reverse(
                "spacemarches:dossier_sheet_embed",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            )
        )
        self.assertEqual(response.status_code, 200, character.external_id)
        return response.context["component_payload"]["document"]

    def _slot_uids(self, character):
        """(slot, third-segment key, uid) for the four lifepath design references."""
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        entry = next(c for c in fixture["characters"] if f"premade:{c['key']}" == character.external_id)
        skill_packs = entry["document"]["pointBuy"]["skillPacks"]
        out = []
        for slot in SLOTS:
            uid = skill_packs[slot]["design"]["uid"]
            out.append((slot, uid.split(":")[2], uid))
        return out

    def _embedded(self, document, key):
        return document["packs"]["ep-crb"]["designs"]["skillPack"][key]

    def test_every_slot_resolves_to_a_design_in_the_same_embedded_pack(self):
        """A uid in a slot with no design beside it is the gap section 90.4 found."""
        self.assertEqual(len(self.characters), 16)
        for character in self.characters:
            document = self._sheet_document(character)
            for _slot, key, uid in self._slot_uids(character):
                self.assertIn(
                    key,
                    document["packs"]["ep-crb"]["designs"]["skillPack"],
                    f"{character.external_id}: {uid} has no embedded design",
                )

    def test_each_embedded_design_carries_the_slots_skill_pack_type(self):
        """The design says which of the four detail rows it answers."""
        for character in self.characters:
            document = self._sheet_document(character)
            for slot, key, _uid in self._slot_uids(character):
                design = self._embedded(document, key)
                self.assertEqual(design["type"], "skillPack", character.external_id)
                self.assertEqual(design["skillPackType"], slot, character.external_id)

    def test_each_embedded_name_is_a_plain_object_resolving_to_the_table_name(self):
        """The name is the plain text object the resolver reads, not a bare string or a hash."""
        for character in self.characters:
            document = self._sheet_document(character)
            for _slot, key, _uid in self._slot_uids(character):
                design = self._embedded(document, key)
                expected = self.names[f"ep-crb:skillPack:{key}"]
                self.assertEqual(
                    design["name"],
                    {"type": "plain", "value": expected},
                    f"{character.external_id}: {key}",
                )
