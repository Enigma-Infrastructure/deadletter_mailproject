"""Tests for the anon-saves-then-claim lifecycle, notes, and Life-Path .md import."""
import json
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    EclipsePhaseCensus,
    GeneratedCharacter,
    LifepathSession,
)
from spacemarches.services.lifepath_import import (
    parse_lifepath_markdown,
    save_lifepath_import,
)

User = get_user_model()

LIFEPATH_MD = """# Lyra — EP2e Life Path

- **Background:** Transhuman — Elite
- **Age:** Adult
- **Career:** Outlaw — Mercenary
- **Interest:** Fashion
- **Faction:** Astral Trilogy
- **Morph:**
- **Flex:** 10 (Rerolls unused: 1)

## Events & Incidents
- **Step 5** | System Failure / Fall | `4d6+1`
  The fall hit Kessler — something crystalline.

## Aptitudes & Derived Stats
| COG | INT | REF | SAV | SOM | WIL | INIT | LUC | TT | IR |
|---|---|---|---|---|---|---|---|---|---|
| 18 | 16 | 12 | 14 | 10 | 12 | 17 | 9 | 18 | 27 |

## Active Skills
- **Fray:** 25 (base 10 + REF 15)
- **Perceive:** 32 (base 16 + INT 16)
- **Firearms:** 18 (base 12 + REF 6)

## Know Skills
- **Know: Acrobatics:** 30 (base 20 + COG 10)

## Reputations
- **Astral Trilogy:** 8
- **X-Team:** 0

## Traits & Sleights
- Trait: Enhanced Reflexes (Level 2)
- Trait: Survivor (Level 1)
- Sleight: Deep Lore (Lore)

## Motivations & Languages
- **Languages:** English, Mandarin
- **Motivations:** Hunger, Revenge

## Starting Gear
- **Campaign Pack:** Astral Relic Set
- **Profession Pack:** Mercenary Kit
- Railgun — 3-round revolver
- Armor Vest
"""


class LifepathImportTests(TestCase):
    def test_parse_markdown_recovers_sheet_level_data(self):
        parsed = parse_lifepath_markdown(LIFEPATH_MD)
        self.assertEqual(parsed["character_name"], "Lyra")
        state = parsed["state"]
        self.assertEqual(state["background_group"], "Transhuman")
        self.assertEqual(state["background_sub"], "Elite")
        self.assertEqual(state["career_group"], "Outlaw")
        self.assertEqual(state["interest"], "Fashion")
        self.assertEqual(state["faction"], "Astral Trilogy")
        self.assertEqual(state["aptitudes"]["cog"], 18)
        self.assertEqual(state["aptitudes"]["wil"], 12)
        self.assertEqual(state["skills"], {"Fray": 10, "Perceive": 16, "Firearms": 12})
        self.assertEqual(state["know_skills"], {"Acrobatics": 20})
        self.assertEqual(state["rep"], {"Astral Trilogy": 8, "X-Team": 0})
        self.assertEqual(state["languages"], ["English", "Mandarin"])
        self.assertEqual(state["motivations"], ["Hunger", "Revenge"])
        self.assertEqual(state["gear_pack_campaign"], "Astral Relic Set")
        self.assertEqual(state["gear_pack_profession"], "Mercenary Kit")
        self.assertEqual(len(state["gear"]), 2)
        self.assertEqual(state["traits"], [
            {"name": "Enhanced Reflexes", "level": 2},
            {"name": "Survivor", "level": 1},
        ])
        self.assertEqual(state["sleights"], [{"name": "Deep Lore", "type": "Lore"}])
        self.assertEqual(state["flex_total"], 10)
        self.assertEqual(state["flex_rerolls_remaining"], 1)
        self.assertIn("Step 5", parsed["notes"])

    def test_parse_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_lifepath_markdown("just some random text")

    def test_save_lifepath_import_builds_owned_sheet_with_notes_and_events(self):
        user = User.objects.create_user(username="imp", password="pw12345!")
        gen = save_lifepath_import(user, LIFEPATH_MD)
        self.assertEqual(gen.user_id, user.pk)
        self.assertEqual(gen.source_system, GeneratedCharacter.SOURCE_LIFE_PATH)
        self.assertEqual(gen.character_name, "Lyra")
        self.assertIn("Step 5", gen.notes)
        self.assertEqual(gen.raw_data["lifePath"]["sheet"]["gear_pack_campaign"], "Astral Relic Set")
        self.assertEqual(gen.raw_data["lifePath"]["sheet"]["gear_pack_profession"], "Mercenary Kit")
        self.assertEqual(gen.summary["skill_packs"].get("background"), "Elite")

    def test_roster_import_accepts_markdown_file(self):
        user = User.objects.create_user(username="imp2", password="pw12345!")
        self.client.force_login(user)
        upload = SimpleUploadedFile(
            "lyra-sheet.md",
            LIFEPATH_MD.encode("utf-8"),
            content_type="text/markdown",
        )
        resp = self.client.post(
            reverse("spacemarches:character_roster"),
            {"character_file": upload},
        )
        self.assertEqual(resp.status_code, 302)
        ch = GeneratedCharacter.objects.filter(user=user, character_name="Lyra").first()
        self.assertIsNotNone(ch)
        self.assertIn("Step 5", ch.notes)


class UnclaimedClaimTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_lifepath_data", stdout=StringIO())

    def test_anon_character_saves_unclaimed_then_claims_on_login(self):
        resp = self.client.post(
            reverse("spacemarches:api_characters"),
            data=json.dumps(
                {
                    "external_id": "ext-1",
                    "character_name": "Anon Sentinel",
                    "source_system": "point_buy_v2",
                    "raw_data": {"name": "Anon Sentinel", "concept": "test"},
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        sheet_pk = resp.json()["character"]["id"]
        sheet = GeneratedCharacter.objects.get(pk=sheet_pk)
        self.assertIsNone(sheet.user_id)

        resp = self.client.get(reverse("spacemarches:api_characters"))
        data = resp.json()
        self.assertFalse(data["claimed"])
        self.assertEqual([c["id"] for c in data["characters"]], [sheet_pk])

        user = User.objects.create_user(username="claimer", password="pw12345!")
        self.client.force_login(user)
        self.client.get(reverse("spacemarches:portal"))

        sheet.refresh_from_db()
        self.assertEqual(sheet.user_id, user.pk)

        resp = self.client.get(reverse("spacemarches:api_characters"))
        data = resp.json()
        self.assertTrue(data["claimed"])
        self.assertEqual([c["id"] for c in data["characters"]], [sheet_pk])

    def test_anon_lifepath_saves_unclaimed_then_claims_on_login(self):
        start = self.client.post(
            reverse("spacemarches:lifepath_start"),
            {"character_name": "Anon Outcast"},
        )
        self.assertEqual(start.status_code, 302)
        binding = self.client.session["lifepath_session_id"]
        lifepath = LifepathSession.objects.get(pk=binding)
        self.assertIsNone(lifepath.user_id)

        resp = self.client.post(
            reverse("spacemarches:lifepath_finalize", kwargs={"session_id": binding}),
            {"character_name": "Anon Outcast"},
        )
        self.assertEqual(resp.status_code, 302)

        lifepath.refresh_from_db()
        self.assertEqual(lifepath.status, LifepathSession.STATUS_COMPLETED)
        gen = lifepath.generated_character
        self.assertIsNotNone(gen)
        self.assertIsNone(gen.user_id)

        user = User.objects.create_user(username="lp_claimer", password="pw12345!")
        self.client.force_login(user)
        self.client.get(reverse("spacemarches:portal"))

        lifepath.refresh_from_db()
        gen.refresh_from_db()
        self.assertEqual(lifepath.user_id, user.pk)
        self.assertEqual(gen.user_id, user.pk)

    def test_anon_census_saves_unclaimed_then_claims_on_login(self):
        resp = self.client.post(
            reverse("spacemarches:census_list"),
            {"character_name": "Anon Census", "narrative_voice": "first_person"},
        )
        self.assertEqual(resp.status_code, 302)
        census = EclipsePhaseCensus.objects.get(character_name="Anon Census", user__isnull=True)
        self.assertIsNone(census.user_id)

        # Session-bound anon can view and answer it.
        detail = self.client.get(reverse("spacemarches:census_detail", kwargs={"pk": census.pk}))
        self.assertEqual(detail.status_code, 200)

        user = User.objects.create_user(username="census_claimer", password="pw12345!")
        self.client.force_login(user)
        self.client.get(reverse("spacemarches:census_list"))

        census.refresh_from_db()
        self.assertEqual(census.user_id, user.pk)


class UnclaimedAnonSurfaceTests(TestCase):
    """Unclaimed records never leak to public surfaces and cannot be published."""

    def _make_unclaimed_census(self):
        resp = self.client.post(
            reverse("spacemarches:census_list"),
            {"character_name": "Anon Census", "narrative_voice": "first_person"},
        )
        self.assertEqual(resp.status_code, 302)
        return EclipsePhaseCensus.objects.get(character_name="Anon Census", user__isnull=True)

    def test_unclaimed_census_missing_from_review_and_cannot_publish(self):
        census = self._make_unclaimed_census()
        self.assertFalse(census.public_view)
        resp = self.client.get(reverse("spacemarches:census_review", kwargs={"pk": census.pk}))
        self.assertEqual(resp.status_code, 404)

        resp = self.client.post(
            reverse("spacemarches:census_settings", kwargs={"pk": census.pk}),
            {"action": "toggle_public"},
        )
        self.assertEqual(resp.status_code, 302)
        census.refresh_from_db()
        self.assertFalse(census.public_view)


class CharacterNotesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="notes_owner", password="pw12345!")
        self.other = User.objects.create_user(username="notes_other", password="pw12345!")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.user,
            character_name="Notes Target",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            summary={"character_name": "Notes Target"},
            raw_data={"name": "Notes Target"},
        )

    def test_notes_roundtrip(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("spacemarches:character_notes", kwargs={"pk": self.sheet.pk}),
            {"notes": "First walkthrough\nSecond — with an event"},
        )
        self.assertEqual(resp.status_code, 302)
        self.sheet.refresh_from_db()
        self.assertIn("First walkthrough", self.sheet.notes)

    def test_other_user_cannot_edit_notes(self):
        self.client.force_login(self.other)
        resp = self.client.post(
            reverse("spacemarches:character_notes", kwargs={"pk": self.sheet.pk}),
            {"notes": "hijack"},
        )
        self.assertEqual(resp.status_code, 404)
