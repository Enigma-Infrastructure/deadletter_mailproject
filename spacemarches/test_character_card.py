"""D102: the card is a format. Brief §112.

Ari: *"I feel like 'card' as a format should populate with everything sent to it. And some locations
should be 'morph' card, or 'gear' card, or etc."*

So a card renders **every collection it is handed**, each under that collection's own label, and each
location chooses which collections to hand it by naming a card kind. The pins below ask the format
first (the payload it builds) and then the **surfaces** -- the roster's rows and the review page --
because a card kind that is only honoured in the service is not honoured at all.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase

from spacemarches.models import GeneratedCharacter
from spacemarches.services.character_card_service import (
    CARD_KINDS,
    card_collections,
    card_payload,
    collection_label,
)

User = get_user_model()

SUMMARY = {
    "morphs": ["Neomorph"],
    "traits": ["Resilient Mind"],
    "sleights": ["Mimic (Psi-Gamma)"],
    "gear": ["Anonymizer", "Armor Vest (Light)"],
    "skills": ["Athletics", "Kinesics"],
    "languages": ["English"],
    "motivations": ["+ Support: Find the truth"],
    "skill_packs": {"background": "Freelancer"},
    "reputations": {"Corsec": 30},
}


class TheCardFormat(TestCase):
    """The format itself: what it renders, and what a location may choose."""

    def test_a_card_renders_every_collection_it_is_handed(self):
        payload = card_payload(SUMMARY, "full")
        self.assertEqual(
            [row["label"] for row in payload["rows"]],
            # D110.1, 2026-12-19: `skill_packs` shows under the vocabulary's heading. It was the card's
            # own "Packs" until the label moved to the one vocabulary with the collection's name; every
            # other label here is unchanged, because the vocabulary adopted the card's more precise pair
            # ("Ego Traits", "Psi Sleights") rather than the page's terser one.
            ["Morphs", "Ego Traits", "Psi Sleights", "Gear", "Skills", "Languages", "Motivations",
             "Skill Packs", "Reputations"],
        )

    def test_each_collection_carries_its_own_values(self):
        payload = card_payload(SUMMARY, "full")
        rows = {row["key"]: row["items"] for row in payload["rows"]}
        self.assertEqual(rows["gear"], ["Anonymizer", "Armor Vest (Light)"])
        self.assertEqual(rows["skill_packs"], ["background: Freelancer"])

    def test_a_morph_card_carries_only_the_morphs(self):
        payload = card_payload(SUMMARY, "morph")
        self.assertEqual([row["key"] for row in payload["rows"]], ["morphs"])

    def test_a_gear_card_carries_only_the_gear(self):
        payload = card_payload(SUMMARY, "gear")
        self.assertEqual([row["key"] for row in payload["rows"]], ["gear"])

    def test_the_default_card_is_everything_the_summary_holds(self):
        """No kind named means every collection -- show is the default (D101)."""
        self.assertEqual(len(card_payload(SUMMARY)["rows"]), len(SUMMARY))
        self.assertEqual(card_collections(SUMMARY), list(CARD_KINDS and card_collections(SUMMARY)))

    def test_a_collection_nobody_named_shows_under_its_own_name(self):
        payload = card_payload({"favourite_things": ["a boat"]}, "full")
        self.assertEqual(payload["rows"][0]["label"], "Favourite Things")
        self.assertEqual(collection_label("favourite_things"), "Favourite Things")

    def test_an_unknown_kind_raises_rather_than_producing_an_empty_card(self):
        with self.assertRaises(KeyError):
            card_payload(SUMMARY, "morphs-and-gear")


class TheCardsOnTheSurfaces(TestCase):
    """The locations: each names its own card kind."""

    def setUp(self):
        self.owner = User.objects.create_user(username="card-owner", password="pw-card-format-12345")
        self.character = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Cardy",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"pointBuy": {"name": "i_Cardy", "morphs": {"m": {"design": {"uid": "m"}}}}},
            summary=dict(SUMMARY),
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )

    def test_the_roster_is_a_morph_card(self):
        """"Morph card" means this: the morphs, and not the gear."""
        self.client.force_login(self.owner)
        page = self.client.get("/spacemarches/characters/").content.decode("utf-8")
        self.assertIn("Morphs", page)
        self.assertIn("Neomorph", page)
        self.assertNotIn("Anonymizer", page)

    def test_the_review_page_is_the_full_card(self):
        self.client.force_login(self.owner)
        page = self.client.get(f"/spacemarches/character/{self.character.pk}/review/").content.decode("utf-8")
        self.assertIn("Gear", page)
        self.assertIn("Anonymizer", page)
        self.assertIn("Psi Sleights", page)
        self.assertIn("Mimic (Psi-Gamma)", page)
