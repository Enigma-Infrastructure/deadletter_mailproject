"""A character is born with its hub: the provisioning rule and the claim flow.

The hub page is the authoritative surface for a character, and a character that has no
dossier has no hub -- so the dossier is provisioned *when the character comes into being*,
from a point-buy sheet, a life path, or an anonymous draft, rather than when someone goes
looking for a page that does not exist yet and finds a "create an empty dossier" form. An
anonymous draft gets an unclaimed hub (``CharacterDossier.user`` is nullable precisely for
this) and the claim flow hands that hub to whoever the draft turns out to belong to.
"""
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse

from spacemarches.models import CharacterDossier, GeneratedCharacter
from spacemarches.services.character_sync_service import (
    save_generated_character,
    save_unclaimed_character,
)
from spacemarches.services.dossier_service import unique_dossier_slug

User = get_user_model()

DOC = {
    "type": "point-buy-exported",
    "packs": [{"id": "crb", "name": "Core Rules"}],
    "pointBuy": {
        "name": "i_Curi",
        "concept": "a capsule",
        "flexPoints": 0,
        "aptitudes": {"cog": 10, "int": 10, "ref": 10, "sav": 10, "som": 10, "wil": 10},
    },
}


class ProvisioningTests(TestCase):
    """What creating a character means from now on."""

    def setUp(self):
        self.owner = User.objects.create_user(username="hub-owner", password="pw-hub-12345")

    def test_a_character_is_created_with_its_hub(self):
        character, created = save_generated_character(
            self.owner,
            character_name="Sanity Sheet 1",
            external_id="hub-one",
            raw_data=dict(DOC),
        )
        self.assertTrue(created)
        dossier = character.dossier
        self.assertIsNotNone(dossier, "a new character should arrive with a hub")
        self.assertEqual(dossier.character_name, "Sanity Sheet 1")
        self.assertEqual(dossier.user, self.owner)
        self.assertEqual(character.dossier_id, dossier.pk)

    def test_saving_again_does_not_multiply_hubs(self):
        character, _ = save_generated_character(
            self.owner,
            character_name="Sanity Sheet 1",
            external_id="hub-one",
            raw_data=dict(DOC),
        )
        first_pk = character.dossier_id
        save_generated_character(
            self.owner,
            character_name="Sanity Sheet 1 (edited)",
            character_pk=character.pk,
            external_id="hub-one",
            raw_data=dict(DOC),
        )
        self.assertEqual(CharacterDossier.objects.filter(user=self.owner).count(), 1)
        character.refresh_from_db()
        self.assertEqual(character.dossier_id, first_pk)
        # The name on the hub follows the character it holds.
        self.assertEqual(CharacterDossier.objects.get(pk=first_pk).character_name, "Sanity Sheet 1 (edited)")

    def test_same_name_characters_get_distinct_addresses(self):
        save_generated_character(self.owner, character_name="Ryker Hendrix", external_id="a", raw_data=dict(DOC))
        second, _ = save_generated_character(
            self.owner, character_name="Ryker Hendrix", external_id="b", raw_data=dict(DOC)
        )
        self.assertEqual(second.dossier.slug, "ryker-hendrix-2")

    def test_the_address_is_global_and_another_user_cannot_take_it(self):
        """Was `test_the_address_is_scoped_to_its_user`, and it asserted the defect.

        The old body created a second user's dossier at the owner's slug, commented "Nothing held
        under the other user's name blocks the first user's address", and asserted the owner's
        address was unchanged. That was true, and it was the bug: the page resolves by slug alone
        (`_get_accessible_dossier`, `dossier_review`), so the second dossier shadowed the first's
        public address. Corrected 2026-12-14 (bucket spec section 7.3).
        """
        other = User.objects.create_user(username="hub-other", password="pw-hub-12345")
        self.assertEqual(unique_dossier_slug(self.owner, "Sanity Sheet 1"), "sanity-sheet-1")
        # Somebody else's dossier now holds that address, and the address is public, so it blocks.
        CharacterDossier.objects.create(user=other, character_name="Other Sheet", slug="sanity-sheet-1")
        self.assertEqual(unique_dossier_slug(self.owner, "Sanity Sheet 1"), "sanity-sheet-1-2")

    def test_two_dossiers_cannot_share_an_address(self):
        """The constraint itself, because the route queries by slug alone."""
        other = User.objects.create_user(username="hub-third", password="pw-hub-12345")
        CharacterDossier.objects.create(user=self.owner, character_name="One", slug="shared-address")
        with self.assertRaises(IntegrityError):
            CharacterDossier.objects.create(
                user=other, character_name="Two", slug="shared-address"
            )

    def test_a_generated_slug_suffixes_across_users(self):
        """`save()` generates a blank slug, so the generator must honour the global constraint."""
        other = User.objects.create_user(username="hub-fourth", password="pw-hub-12345")
        self.assertEqual(
            CharacterDossier.objects.create(user=self.owner, character_name="Same Name").slug,
            "same-name",
        )
        # A different owner, the same name: the generator must not hand out an address in use.
        self.assertEqual(
            CharacterDossier.objects.create(user=other, character_name="Same Name").slug,
            "same-name-2",
        )

    def test_the_meshnet_tag_prefix_does_not_reach_the_name_or_the_address(self):
        """The reported symptom: the MeshNet app posts `character_name` as "i_rain-kannon".

        Nothing decoded it, so the name and the hub address both carried the tag, and the hub was
        reachable at /dossier/i_rain-kannon/. The tag means "this is an instance string"; it belongs
        to the MeshNet document, not to a name (D71).
        """
        character, _ = save_generated_character(
            self.owner,
            external_id="tagged-name",
            character_name="i_rain-kannon",
            raw_data=dict(DOC),
        )
        self.assertEqual(character.character_name, "rain-kannon")
        self.assertEqual(character.dossier.slug, "rain-kannon")
        # The stored document keeps its tag, because the export has to stay importable into MeshNet.
        self.assertEqual(character.raw_data["pointBuy"]["name"], "i_Curi")

    def test_a_lifepath_character_is_provisioned_the_same_way(self):
        # Life Path finalization goes through the same save, so it gets a hub by the same rule.
        character, _ = save_generated_character(
            self.owner,
            character_name="Efriel",
            external_id="lp-1",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            raw_data={"lifePath": {"name": "Efriel"}},
        )
        self.assertIsNotNone(character.dossier)


class AnonymousDraftTests(TestCase):
    """A page for a draft nobody has claimed yet, then the claim."""

    def test_an_anonymous_draft_gets_an_unclaimed_hub(self):
        session = {}
        character, created = save_unclaimed_character(
            session,
            character_name="capsule draft",
            external_id="anon-1",
            raw_data=dict(DOC),
        )
        self.assertTrue(created)
        self.assertIsNone(character.user)
        dossier = character.dossier
        self.assertIsNotNone(dossier, "a draft gets its own page before anyone logs in")
        self.assertIsNone(dossier.user)
        self.assertEqual(dossier.character_name, "capsule draft")

    def test_claiming_hands_the_hub_over(self):
        session = {}
        character, _ = save_unclaimed_character(
            session,
            character_name="capsule draft",
            external_id="anon-1",
            raw_data=dict(DOC),
        )
        claimant = User.objects.create_user(username="hub-claimant", password="pw-hub-12345")
        client = Client()
        bound = client.session
        bound["unclaimed_character_ids"] = [character.pk]
        bound.save()
        client.force_login(claimant)
        # Any authenticated request runs the claim middleware once.
        client.get(reverse("home"))

        character.refresh_from_db()
        self.assertEqual(character.user, claimant)
        character.dossier.refresh_from_db()
        self.assertEqual(
            character.dossier.user,
            claimant,
            "the hub belongs to whoever the draft turns out to belong to",
        )

    def test_a_draft_from_before_provisioning_gains_a_hub_on_claim(self):
        # A record created before this rule existed has no dossier at all.
        claimant = User.objects.create_user(username="hub-claimant2", password="pw-hub-12345")
        character = GeneratedCharacter.objects.create(
            user=None,
            character_name="legacy capsule draft",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=dict(DOC),
            summary={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.assertIsNone(character.dossier_id)
        client = Client()
        bound = client.session
        bound["unclaimed_character_ids"] = [character.pk]
        bound.save()
        client.force_login(claimant)
        client.get(reverse("home"))

        character.refresh_from_db()
        self.assertEqual(character.user, claimant)
        self.assertIsNotNone(character.dossier, "claiming provisions what was missing")
        self.assertEqual(character.dossier.user, claimant)