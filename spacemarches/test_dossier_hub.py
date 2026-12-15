"""Tests for the dossier hub: the character's holding cell and its instrument menu.

The hub exists so a character has one authoritative record and each exploration of
that character — the profile questionnaire, a census, the narrative rail, the
clearance-tiered files, the point-buy sheets — lives on its own nested page. These
tests cover the routing that enforces the nesting, what the hub reports, and that
it inherits the bucket's rule: sealed content is stripped server-side.
"""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DossierSection,
    DossierTimelineEvent,
    EclipsePhaseCensus,
    GeneratedCharacter,
    ReputationGrant,
)
from spacemarches.services.census_service import create_census

User = get_user_model()


class DossierHubTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="hub-owner", password="pw-hub-12345")
        self.other = User.objects.create_user(username="hub-other", password="pw-hub-12345")
        self.admin = User.objects.create_superuser(
            username="hub-admin", password="pw-hub-12345", email="hub@example.com"
        )
        self.dossier = CharacterDossier.objects.create(
            user=self.owner, character_name="Ryker Hendrix", slug="ryker-hendrix"
        )
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data={"aptitudes": {"COG": 15}},
            summary={"character_name": "Ryker Hendrix", "concept": "Async infiltrator"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.hub_slug = reverse("spacemarches:dossier_hub", kwargs={"slug": self.dossier.slug})
        self.hub_pk = reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": self.dossier.pk})
        self.questionnaire = reverse(
            "spacemarches:dossier_detail", kwargs={"slug": self.dossier.slug}
        )


class HubAccessTests(DossierHubTestCase):
    def test_hub_requires_login(self):
        response = self.client.get(self.hub_slug)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_another_player_gets_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.hub_slug).status_code, 404)
        self.assertEqual(self.client.get(self.hub_pk).status_code, 404)

    def test_owner_and_admin_can_open_it(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.hub_slug).status_code, 200)
        self.assertEqual(self.client.get(self.hub_pk).status_code, 200)
        self.client.force_login(self.admin)
        response = self.client.get(self.hub_pk)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Admin View")


class HubContentTests(DossierHubTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)

    def test_hub_is_the_holding_cell_not_the_questionnaire(self):
        response = self.client.get(self.hub_slug)
        self.assertContains(response, "What this dossier holds")
        self.assertContains(response, "Ryker Hendrix")
        # The questionnaire prompts live on the nested page, not here.
        self.assertNotContains(response, "Dive Deeper")
        self.assertNotContains(response, 'data-question-id="1"')

    def test_hub_offers_every_instrument_in_its_category(self):
        response = self.client.get(self.hub_slug)
        self.assertContains(response, "Questionnaires")
        self.assertContains(response, "Scenario paths")
        self.assertContains(response, "Records")
        self.assertContains(response, "Profile Questionnaire")
        self.assertContains(response, "Eclipse Phase Census")
        self.assertContains(response, "Narrative Rail")
        self.assertContains(response, "Clearance-Tiered Files")
        self.assertContains(response, "Point-Buy Sheets")

    def test_hub_links_to_the_nested_questionnaire_page(self):
        response = self.client.get(self.hub_slug)
        self.assertContains(response, self.questionnaire)
        # ...and the questionnaire page itself links back up to the hub.
        questionnaire = self.client.get(self.questionnaire)
        self.assertContains(questionnaire, self.hub_slug)

    def test_hub_links_to_the_nested_sheet_embed(self):
        embed = reverse(
            "spacemarches:dossier_sheet_embed",
            kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk},
        )
        response = self.client.get(self.hub_slug)
        self.assertContains(response, embed)
        self.assertContains(response, "Async infiltrator")

    def test_hub_counts_what_the_dossier_holds(self):
        DossierSection.objects.create(dossier=self.dossier, title="BIO", body="text")
        DossierTimelineEvent.objects.create(dossier=self.dossier, title="Mission 1")
        create_census(self.owner, character_name="Ryker Hendrix", dossier=self.dossier)
        response = self.client.get(self.hub_slug)
        # D89 (2026-12-16): the count row says "writeups" -- the count is of DossierSection
        # rows, and nothing here is a file -- and the row agrees with itself in the singular.
        self.assertContains(response, "1 sheet")
        self.assertContains(response, "1 census")
        self.assertContains(response, "1 writeup")
        self.assertContains(response, "1 rail entry")

    def test_hub_reports_questionnaire_progress_and_owner_actions(self):
        response = self.client.get(self.hub_slug)
        self.assertContains(response, "answers")
        self.assertContains(response, "Export Markdown")
        self.assertContains(response, reverse("spacemarches:dossier_bucket_manage", kwargs={"pk": self.dossier.pk}))

    def test_hub_no_longer_hides_the_dossier_level_governance(self):
        response = self.client.get(self.hub_slug)
        self.assertContains(response, "Protection &amp; Review")
        self.assertContains(response, "Clearance")


class HubCensusNestingTests(DossierHubTestCase):
    def setUp(self):
        super().setUp()
        self.census = create_census(self.owner, character_name="Ryker Hendrix", dossier=self.dossier)
        self.client.force_login(self.owner)

    def test_hub_lists_censuses_bound_to_this_character(self):
        response = self.client.get(self.hub_slug)
        nested = reverse(
            "spacemarches:dossier_census",
            kwargs={"slug": self.dossier.slug, "census_pk": self.census.pk},
        )
        self.assertContains(response, nested)
        self.assertContains(response, "Censuses on file")

    def test_census_without_a_dossier_is_not_listed_on_a_hub(self):
        loose = create_census(self.owner, character_name="Loose Census")
        response = self.client.get(self.hub_slug)
        self.assertNotContains(
            response,
            reverse("spacemarches:dossier_census", kwargs={"slug": self.dossier.slug, "census_pk": loose.pk}),
        )

    def test_nested_census_page_renders_and_points_back_at_the_hub(self):
        response = self.client.get(
            reverse("spacemarches:dossier_census", kwargs={"slug": self.dossier.slug, "census_pk": self.census.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Census")
        self.assertContains(response, self.hub_slug)

    def test_nested_census_page_works_on_the_pk_route_too(self):
        response = self.client.get(
            reverse(
                "spacemarches:dossier_census_by_id",
                kwargs={"pk": self.dossier.pk, "census_pk": self.census.pk},
            )
        )
        self.assertEqual(response.status_code, 200)

    def test_a_census_from_another_dossier_cannot_be_reached_through_this_hub(self):
        other_dossier = CharacterDossier.objects.create(user=self.other, character_name="Other Character")
        foreign = create_census(self.other, character_name="Other Character", dossier=other_dossier)
        response = self.client.get(
            reverse("spacemarches:dossier_census", kwargs={"slug": self.dossier.slug, "census_pk": foreign.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_a_loose_census_cannot_be_reached_through_a_hub(self):
        loose = create_census(self.owner, character_name="Loose Census")
        response = self.client.get(
            reverse("spacemarches:dossier_census", kwargs={"slug": self.dossier.slug, "census_pk": loose.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_anonymous_census_viewer_is_not_offered_a_hub_link(self):
        shared = EclipsePhaseCensus.objects.get(pk=self.census.pk)
        shared.public_view = True
        shared.save(update_fields=["public_view"])
        self.client.logout()
        response = self.client.get(reverse("spacemarches:census_review", kwargs={"pk": self.census.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.hub_slug)

    def test_owner_of_a_shared_census_is_offered_the_hub_link(self):
        shared = EclipsePhaseCensus.objects.get(pk=self.census.pk)
        shared.public_view = True
        shared.save(update_fields=["public_view"])
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:census_review", kwargs={"pk": self.census.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.hub_pk)


class HubSealedContentTests(DossierHubTestCase):
    """The hub is a summary surface, so it must obey the same rule as the bucket."""

    def setUp(self):
        super().setUp()
        self.sealed = DossierSection.objects.create(
            dossier=self.dossier,
            title="Sealed file",
            body="THE HIDDEN ASYNC VIRUS",
            clearance_kind="rep",
            required_rep_network="Firewall",
            required_rep_value=30,
        )

    def test_owner_sees_everything_and_no_seal_warning(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_slug)
        self.assertContains(response, "1 writeup")  # D89: the count row's noun, revised in place
        self.assertNotContains(response, "sealed from you")

    def test_another_viewer_is_told_something_is_sealed_without_seeing_it(self):
        self.client.force_login(self.admin)
        response = self.client.get(self.hub_pk)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "sealed from you")
        self.assertNotContains(response, "THE HIDDEN ASYNC VIRUS")

    def test_reputation_releases_the_sealed_file_on_the_hub_too(self):
        viewer = User.objects.create_user(
            username="hub-cleared", password="pw-hub-12345", is_staff=True
        )
        ReputationGrant.objects.create(user=viewer, network="Firewall", points=30)
        self.client.force_login(viewer)
        response = self.client.get(self.hub_pk)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "sealed from you")

    def test_hub_marks_a_protected_sheet_as_sealed_for_a_non_owner(self):
        protected = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Hidden Sheet",
            status=GeneratedCharacter.STATUS_COMPLETED,
            protection=GeneratedCharacter.PROTECTION_ST_ONLY,
            summary={"concept": "Deep cover"},
        )
        self.client.force_login(self.admin)
        response = self.client.get(self.hub_pk)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Sealed Sheet")
        self.assertNotContains(response, "Hidden Sheet")
        self.assertNotContains(response, "Deep cover")


class HubRouteFormTests(DossierHubTestCase):
    def test_owner_stays_on_slug_routes_and_admin_override_uses_pk_routes(self):
        self.client.force_login(self.owner)
        owned = self.client.get(self.hub_slug).content.decode()
        self.assertIn(
            reverse("spacemarches:dossier_sheet_embed", kwargs={"slug": self.dossier.slug, "sheet_pk": self.sheet.pk}),
            owned,
        )

        self.client.force_login(self.admin)
        override = self.client.get(self.hub_pk).content.decode()
        self.assertIn(
            reverse(
                "spacemarches:dossier_sheet_embed_by_id",
                kwargs={"pk": self.dossier.pk, "sheet_pk": self.sheet.pk},
            ),
            override,
        )

    def test_hub_start_census_link_prefills_the_binding(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_slug)
        self.assertContains(response, f"?dossier_id={self.dossier.pk}")
