"""The three surfaces the reframe touches: the hub, the archive, and the dossiers list.

The hub is the authoritative record, so it says out loud what state the character is in rather
than making a reader open the sheet. The archive leads *into* that record for viewers the hub
would actually open for. And the dossiers list stops presenting an empty dossier as the thing
you create first, because a character now brings its own -- while keeping the empty-record path
the Discord intake flow still needs.
"""
import io

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    DesignPack,
    Ep2Entry,
    GeneratedCharacter,
    NarrativeCondition,
    SheetEntry,
    Situation,
    SituationParticipant,
    TestRecord,
)
from spacemarches.services.dossier_service import ensure_dossier_for_character
from spacemarches.services.sheet_entry_service import ensure_sheet

User = get_user_model()


def sheet_document(condition=None, revision=3):
    document = {
        "type": "point-buy-exported",
        "revision": revision,
        "packs": [{"id": "crb", "name": "Core Rules"}],
        "pointBuy": {"name": "i_Curi", "aptitudes": {"cog": 10, "int": 10, "ref": 10}},
    }
    if condition is not None:
        document["state"] = {"condition": condition}
    return document


class HubSurfaceTestCase(TestCase):
    def setUp(self):
        self.vocabulary = [
            NarrativeCondition.objects.create(
                slug="unscathed", name="Unscathed", description="Nothing has happened to you yet.",
                scope=NarrativeCondition.SCOPE_DURABLE, order=0,
            ),
            NarrativeCondition.objects.create(
                slug="hobbled", name="Hobbled", description="You are moving on a broken leg.",
                scope=NarrativeCondition.SCOPE_DURABLE, order=10,
            ),
        ]
        self.owner = User.objects.create_user(username="hub-surface-owner", password="pw-hub-12345")

    def character(self, *, user=None, condition=None, public=False, name="i_Curi", document=None):
        character = GeneratedCharacter.objects.create(
            user=user if user is not None else self.owner,
            character_name=name,
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=sheet_document(condition) if document is None else document,
            summary={"character_name": name},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=public,
        )
        ensure_dossier_for_character(character)
        return character


class HubStateTests(HubSurfaceTestCase):
    """The hub says what state the character is in, in the vocabulary's words."""

    def test_the_hub_shows_the_characters_state(self):
        character = self.character(condition="hobbled")
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "State:")
        self.assertContains(response, "Hobbled")

    def test_a_sheet_with_no_state_reads_as_the_default(self):
        character = self.character(condition=None)
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )
        self.assertContains(response, "Unscathed")

    def test_a_condition_that_left_the_vocabulary_is_shown_not_hidden(self):
        character = self.character(condition="sandblasted")
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )
        # An unknown slug is reported as itself: a reader should see the disagreement.
        self.assertContains(response, "sandblasted")
        self.assertContains(response, "not in the vocabulary")


class HubStatsEmbedTests(HubSurfaceTestCase):
    """The hub carries the character's numbers: read-only, the server's own rendering (D116).

    Revised in place 2026-12-22 (docs/mesh-app.md section 137). Until D116 the hub mounted the
    vendored stats component for the sheet's owner and rendered its own cleared fields for everyone
    else -- two renderings of one record, and the owner's was the one that could not name anything.
    The component resolves a design's uid against a catalogue baked into the bundle; our ids are not
    in it, so it drew its translated "unknown" for every skill and ego trait while the names sat in
    the summary beside it. Ari: *"'The Record Itself' (as displayed on the dossier page) shows all
    the skills as ???, motiviations as '+' and Ego traits as ???"*.

    Two pins **retired** with the mount, because their subject is gone rather than changed: the
    attribute list the declaration names for the stats host, and the deployment-without-the-build
    case. Nothing mounts the stats bundle now, so nothing can fail to mount it. The bundle is still
    vendored and still described by the contract fixture's `mounts.stats` entry.
    """

    def hub_url(self, character):
        return reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})

    def test_the_hub_ships_no_stats_bundle_and_no_mount(self):
        character = self.character()
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertNotContains(response, "meshnet-stats.js")
        self.assertNotContains(response, "meshnet-stats.css")
        self.assertNotContains(response, 'id="meshnet-stats"')
        self.assertNotContains(response, 'id="meshnet-stats-payload"')

    def test_the_payload_is_the_cleared_summary_and_not_a_document(self):
        """One source: the same `merged` dict the sheet page's own summary is built from."""
        character = self.character(condition="hobbled")
        self.client.force_login(self.owner)
        payload = self.client.get(self.hub_url(character)).context["stats_embed"]
        self.assertEqual(sorted(payload), ["fields", "source_label"])
        self.assertIn("character_name", payload["fields"])

    def test_the_owner_sees_the_summarys_names_and_no_unknowns(self):
        """The pin D116 exists for: the names the component could not resolve."""
        character = self.character()
        character.summary = {
            "character_name": character.character_name,
            "traits": ["Adaptability", "Psi Defense"],
            "skills": ["Athletics", "Kinesics"],
        }
        character.save(update_fields=["summary"])
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertContains(response, "Adaptability")
        self.assertContains(response, "Kinesics")
        self.assertNotContains(response, "???")

    def test_a_skill_shows_the_number_its_line_spent(self):
        """D116.1: the summary keeps names, the number is the row's own, joined on read.

        Ari, 2026-12-22: *"make sure that traits & skills show their skill numbers"*. The join is
        by name and it is a read: nothing stored changes, so the sheet page's summary and the hub's
        readout stay one fact.
        """
        character = self.character()
        character.summary = {
            "character_name": character.character_name,
            "skills": ["Athletics", "Kinesics"],
            "traits": ["Adaptability"],
        }
        character.save(update_fields=["summary"])
        sheet = ensure_sheet(character)
        for name, points in (("Athletics", 50), ("Kinesics", 35)):
            SheetEntry.objects.create(
                sheet=sheet,
                kind=SheetEntry.KIND_SKILL,
                payload={"name": name},
                points=points,
                source=SheetEntry.SOURCE_HAND_SUBMITTED,
            )
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertContains(response, "Athletics 50")
        self.assertContains(response, "Kinesics 35")
        # A line with no number of its own is left as its name, not given a made-up one.
        self.assertContains(response, "Adaptability")
        self.assertNotContains(response, "Adaptability 0")

    def test_a_trait_states_its_cost_ladder_and_never_a_bare_number(self):
        """Ari, 2026-12-22: *"Cost vs level/tier are two different conditions."*

        A trait's row carries no points, so the hub reaches into the entry for what the entry
        states -- and shows it **named**: `cost 2` for one tier, `costs 1, 2, 3` for a ladder. The
        tier the character holds is not stated by anyone, so it is not shown.
        """
        character = self.character()
        character.summary = {
            "character_name": character.character_name,
            "traits": ["Depression"],
        }
        character.save(update_fields=["summary"])
        pack = DesignPack.objects.create(
            name="Trait Pack", slug="trait-pack", is_official=True, is_public=True
        )
        entry = Ep2Entry.objects.create(
            design_pack=pack,
            source="meshnet",
            pack="trait-pack",
            entry_id="trait-pack:depression",
            name="Depression",
            entry_type="trait",
            category="trait",
            system={
                "levels": [
                    {"cost": 1, "effects": []},
                    {"cost": 2, "effects": []},
                    {"cost": 3, "effects": []},
                ]
            },
        )
        sheet = ensure_sheet(character)
        SheetEntry.objects.create(
            sheet=sheet,
            kind=SheetEntry.KIND_TRAIT,
            reference="trait-pack:depression",
            payload={"name": "Depression"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertContains(response, "Depression (costs 1, 2, 3)")
        # Not a bare number: a cost is not a value, and it is not a tier.
        self.assertNotContains(response, "Depression 1")

    def test_a_trait_with_no_cost_states_is_left_as_its_name(self):
        character = self.character()
        character.summary = {"character_name": character.character_name, "traits": ["Bare"]}
        character.save(update_fields=["summary"])
        sheet = ensure_sheet(character)
        SheetEntry.objects.create(
            sheet=sheet,
            kind=SheetEntry.KIND_TRAIT,
            reference="trait-pack:bare",
            payload={"name": "Bare"},
            source=SheetEntry.SOURCE_HAND_SUBMITTED,
        )
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertContains(response, "Bare")
        self.assertNotContains(response, "Bare (")

    def test_a_non_owner_gets_the_same_rendering_as_the_owner(self):
        # The sheet service gives the raw document to its owner alone. D116 made the owner's hub
        # render the cleared summary too, so there is one rendering and it is read-only for
        # everyone: no endpoint, no token, no save path.
        #
        # Unpublished, which is the case that matters: protection is consent to Storyteller eyes
        # and publication asks a different question of a different audience.
        character = self.character()
        character.summary = {"character_name": character.character_name, "concept": "capsule tech"}
        character.protection = GeneratedCharacter.PROTECTION_ST_ONLY
        character.save(update_fields=["summary", "protection"])
        storyteller = User.objects.create_user(
            username="hub-surface-st-stats", password="pw-hub-12345", is_st=True
        )
        self.client.force_login(storyteller)
        response = self.client.get(
            reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": character.dossier.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "capsule tech")
        self.assertIn("concept", response.context["stats_embed"]["fields"])
        self.assertNotContains(response, "data-sheet-save-api")
        self.assertNotContains(response, 'id="meshnet-sheet-csrf"')

    def test_a_sheet_with_no_numbers_still_renders_the_record(self):
        # A life path has no point-buy block, so there is no document to hydrate -- which no longer
        # matters here: the section renders the server's account of the record either way.
        character = self.character(document={"lifePath": {"name": "Efriel"}})
        self.client.force_login(self.owner)
        response = self.client.get(self.hub_url(character))
        self.assertNotContains(response, 'id="meshnet-stats"')
        self.assertContains(response, "The record itself")
        self.assertContains(response, character.dossier.character_name)

    def test_being_signed_in_is_not_being_allowed(self):
        # A player who is neither the owner nor a Storyteller gets nothing, by the same rule.
        character = self.character()
        stranger = User.objects.create_user(
            username="hub-surface-nobody", password="pw-hub-12345"
        )
        self.client.force_login(stranger)
        response = self.client.get(
            reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": character.dossier.pk})
        )
        self.assertEqual(response.status_code, 404)


class ArchiveLeadTests(HubSurfaceTestCase):
    """The archive leads into the record for viewers the record would open for."""

    def test_the_owner_is_led_into_the_hub(self):
        character = self.character(public=True)
        hub_url = reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:archive_list"))
        self.assertContains(response, hub_url)
        self.assertContains(response, "Open hub")

    def test_a_stranger_is_given_the_publication_instead(self):
        character = self.character(public=True)
        stranger = User.objects.create_user(username="hub-surface-stranger", password="pw-hub-12345")
        self.client.force_login(stranger)
        response = self.client.get(reverse("spacemarches:archive_list"))
        self.assertNotContains(
            response,
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug}),
        )
        self.assertContains(
            response, reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk})
        )

    def test_an_anonymous_reader_gets_the_publication(self):
        character = self.character(public=True)
        response = self.client.get(reverse("spacemarches:archive_list"))
        self.assertNotContains(response, "Open hub")
        self.assertContains(
            response, reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk})
        )

    def test_a_storyteller_is_led_into_the_hub_by_id(self):
        character = self.character(public=True)
        storyteller = User.objects.create_user(
            username="hub-surface-st", password="pw-hub-12345", is_st=True
        )
        self.client.force_login(storyteller)
        response = self.client.get(reverse("spacemarches:archive_list"))
        self.assertContains(
            response, reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": character.dossier.pk})
        )


class DossierListFramingTests(HubSurfaceTestCase):
    """A character and its dossier are one record, and the page says so."""

    def test_the_page_says_a_character_brings_its_hub(self):
        character = self.character()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:dossier_list"))
        # D80: the old sentence ended "so there is nothing to create here first",
        # which D79 made false by putting two creation forms on this page. The hub
        # claim survives in new words; the retired clause has its own pin in
        # test_copy_pass, so it cannot come back unnoticed.
        self.assertContains(response, "the hub page, created with the character")
        self.assertContains(response, character.dossier.character_name)
        self.assertContains(
            response, reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )

    def test_the_empty_record_path_survives_for_discord_intake(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:dossier_list"))
        # The form stays reachable, relabelled again. It said "Open an empty record (Discord
        # intake, or a character with no sheet yet)" until D79, which is a label for two internal
        # cases; it now names the records it is actually for -- a location, a threat, an intake
        # recruit -- because D79 put a character door beside it and the two have to be told apart.
        self.assertContains(response, "Open a record with no character behind it")
        self.assertContains(response, "a location, a threat, or the")
        self.assertContains(response, "Discord intake")


class ProvisionHubsCommandTests(HubSurfaceTestCase):
    """Existing characters get the hub they should always have had."""

    def test_characters_without_a_hub_get_one(self):
        bare = GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=sheet_document(),
            summary={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        self.assertIsNone(bare.dossier_id)
        out = io.StringIO()
        call_command("provision_dossier_hubs", stdout=out)
        bare.refresh_from_db()
        self.assertIsNotNone(bare.dossier)
        self.assertEqual(bare.dossier.user, self.owner)
        self.assertIn("Provisioned 1 hub(s)", out.getvalue())

    def test_it_is_idempotent(self):
        self.character()
        self.character(name="Second")
        before = CharacterDossier.objects.count()
        for _ in range(2):
            call_command("provision_dossier_hubs", stdout=io.StringIO())
        self.assertEqual(CharacterDossier.objects.count(), before)

    def test_a_dry_run_writes_nothing(self):
        GeneratedCharacter.objects.create(
            user=self.owner,
            character_name="Nothing Yet",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            raw_data=sheet_document(),
            summary={},
            status=GeneratedCharacter.STATUS_COMPLETED,
        )
        before = CharacterDossier.objects.count()
        out = io.StringIO()
        call_command("provision_dossier_hubs", "--dry-run", stdout=out)
        self.assertEqual(CharacterDossier.objects.count(), before)
        self.assertIn("Nothing was written", out.getvalue())


class PlayLayerOnTheHubTests(HubSurfaceTestCase):
    """A test recorded in a situation is readable later without the situation being open."""

    def test_a_wrapped_situation_still_explains_its_tests(self):
        character = self.character()
        simulspace = Situation.objects.create(
            kind=Situation.KIND_SIMULSPACE, title="Arecibo", status=Situation.STATUS_WRAPPED
        )
        record = TestRecord.objects.create(
            situation=simulspace,
            character=character,
            test_type=TestRecord.TEST_TYPE_SKILL,
            label="Fray the edge",
            base_points=45,
            target=45,
            roll=40,
            result="superior_success",
            succeeded=True,
            superior_effects=1,
        )
        self.assertEqual(record.reproduce(), record.result)
        self.assertEqual(simulspace.tests.get(), record)
        self.assertTrue(simulspace.is_wrapped)


class HubCentredNavigationTests(HubSurfaceTestCase):
    """A sheet and a census are reached from the character, not offered beside it.

    The character is the record, so the row of links leads to the character list. Everything
    else that is real is an extension of one character, and the census is the clearest case:
    it is a questionnaire *about* somebody. Links that contradict that are the reframe leaking.
    """

    def test_the_row_of_links_leads_with_the_character(self):
        self.client.force_login(self.owner)
        body = self.client.get(reverse("spacemarches:portal")).content.decode()
        nav = body.split("<nav", 1)[1].split("</nav>", 1)[0]
        self.assertIn(reverse("spacemarches:dossier_list"), nav)
        # Not peers of the record: the sheet list and the census are reached through it.
        self.assertNotIn(reverse("spacemarches:character_roster"), nav)
        self.assertNotIn(reverse("spacemarches:census_list"), nav)

    def test_the_extensions_are_reached_through_the_character_not_beside_it(self):
        # Retired from navigation, not removed from the site: the sheet inventory and the
        # censuses keep their own pages and keep working.
        self.client.force_login(self.owner)
        portal = self.client.get(reverse("spacemarches:portal"))
        self.assertContains(portal, reverse("spacemarches:census_list"))
        self.assertContains(portal, reverse("spacemarches:character_roster"))
        self.assertEqual(self.client.get(reverse("spacemarches:census_list")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("spacemarches:character_roster")).status_code, 200
        )

    def test_a_census_arrives_from_the_characters_hub(self):
        character = self.character()
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )
        self.assertContains(response, "Start a census for this character")


class TheCharacterPageCarriesItsSheetsTests(HubSurfaceTestCase):
    """A sheet is listed on the character it belongs to, not behind a button somewhere else.

    The split this closes: the character list showed characters and the sheet list showed
    sheets, so the one page that is supposed to be the record could not tell you what had been
    built in it, and the page that could had no door to the hub.
    """

    def test_the_character_card_lists_its_sheets(self):
        character = self.character()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:dossier_list"))
        self.assertContains(response, "Sheets")
        self.assertContains(response, character.character_name)
        # Both surfaces: the sheet's own page, and the hub that holds it.
        self.assertContains(
            response,
            reverse(
                "spacemarches:dossier_sheet_embed_by_id",
                kwargs={"pk": character.dossier.pk, "sheet_pk": character.pk},
            ),
        )
        self.assertContains(
            response,
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug}),
        )

    def test_a_character_with_no_sheet_says_so(self):
        CharacterDossier.objects.create(user=self.owner, character_name="Unbuilt Recruit")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:dossier_list"))
        self.assertContains(response, "Unbuilt Recruit")
        self.assertContains(response, "No sheet yet")

    def test_the_sheet_inventory_names_the_hub(self):
        character = self.character()
        self.client.force_login(self.owner)
        response = self.client.get(reverse("spacemarches:character_roster"))
        self.assertContains(response, "Open hub")
        self.assertContains(
            response,
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug}),
        )

    def test_the_publication_leads_back_to_the_record(self):
        character = self.character(public=True)
        response = self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": character.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": character.dossier.pk}),
        )


class TheDoorsBetweenPagesTests(HubSurfaceTestCase):
    """Four things a reader does on a character and could not do, checked where they were broken.

    The hub's MeshNet door opened a bare builder; making a character landed on the questionnaire
    instead of the record's front page; the play layer could not be reached from the character it
    was about, nor from the site at all by anyone who was not already looking at the portal; and
    the reverse door -- play to character -- has worked since the cast list landed.
    """

    def storyteller(self):
        if not hasattr(self, "_flow_st"):
            self._flow_st = User.objects.create_user(
                username="flow-storyteller", password="pw-flow-12345", is_st=True
            )
        return self._flow_st

    def hub(self, character):
        return reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})

    def nav(self):
        body = self.client.get(reverse("spacemarches:portal")).content.decode()
        return body.split("<nav", 1)[1].split("</nav>", 1)[0]

    def test_the_hubs_meshnet_door_opens_this_character(self):
        character = self.character()
        GeneratedCharacter.objects.filter(pk=character.pk).update(external_id="client-9")
        self.client.force_login(self.owner)
        response = self.client.get(self.hub(character))
        # Both halves: which record to open, and the identity MeshNet keys the draft by, so the
        # save lands on this sheet instead of minting a second one. The ampersand is escaped in
        # the attribute, which is the HTML being correct rather than the URL being wrong.
        self.assertContains(response, f"load={character.pk}&amp;external_id=client-9")

    def test_making_a_character_lands_on_its_front_page(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("spacemarches:dossier_list"), {"character_name": "A New Recruit"}
        )
        self.assertEqual(response.status_code, 302)
        dossier = CharacterDossier.objects.get(character_name="A New Recruit")
        self.assertEqual(
            response.url, reverse("spacemarches:dossier_hub", kwargs={"slug": dossier.slug})
        )

    def test_the_hub_shows_where_the_character_has_been_to_the_people_who_run_play(self):
        character = self.character()
        situation = Situation.objects.create(kind=Situation.KIND_SCENE, title="The airlock")
        SituationParticipant.objects.create(
            situation=situation, character=character, label="i_Curi", role="security contractor"
        )

        # The count beside a scene is the scene's rolls, counted once for the whole panel.
        TestRecord.objects.create(
            situation=situation,
            character=character,
            actor_label="i_Curi",
            roll=7,
            base_points=60,
            target=60,
            label="force the airlock",
        )

        self.client.force_login(self.storyteller())
        response = self.client.get(self.hub(character))
        self.assertContains(response, "Where this character has been")
        self.assertContains(response, "1 roll")
        self.assertContains(
            response, reverse("spacemarches:situation_detail", kwargs={"pk": situation.pk})
        )

        TestRecord.objects.create(
            situation=situation, character=character, actor_label="i_Curi",
            roll=88, base_points=60, target=60, label="force it again",
        )
        response = self.client.get(self.hub(character))
        self.assertContains(response, "2 rolls")

        # The owner is in the scene, so it is theirs to read.
        self.client.force_login(self.owner)
        response = self.client.get(self.hub(character))
        self.assertContains(response, "Where this character has been")
        self.assertContains(response, "The airlock")

        # A character who was not in it is not told about it, even to the Storyteller looking at
        # that character: the panel offers only scenes that character was actually part of.
        bystander = self.character(name="Bystander")
        self.client.force_login(self.storyteller())
        response = self.client.get(self.hub(bystander))
        self.assertNotContains(response, "Where this character has been")
        self.assertNotContains(response, "The airlock")

    def test_the_play_layer_is_in_the_nav_for_the_people_who_run_play(self):
        """The link is the storyteller's row, and it follows the role module rather than a copy.

        It is narrower than the page it points at, which is "every situation this viewer may
        read" -- a player reaches their own scenes from their character's hub. `TheFrontDoorTests`
        in test_play_visibility holds the link against `services/roles.py` and records that
        asymmetry; `test_roll_ui` holds the portal's copy of it.
        """
        play_layer = reverse("spacemarches:situation_list")

        self.client.force_login(self.storyteller())
        self.assertIn(play_layer, self.nav())

        self.client.force_login(self.owner)
        self.assertNotIn(play_layer, self.nav())



class UnclaimedSheetDoorTests(HubSurfaceTestCase):
    """The hub offers a sheet door only when it opens -- one predicate, both surfaces.

    An unclaimed record (``user_id`` empty) used to be refused by the sheet service while
    the dossier holding it stayed open to the same Storyteller, so the hub rendered
    "Open a sheet" into a 404; and a viewer the service refuses was handed the same link,
    because the hub was deciding visibility for itself. The service that answers the
    embed page decides for both, and it asks ``roles.runs_the_play_layer`` for a record
    nobody owns.
    """

    def unclaimed_character(self):
        character = self.character()
        # Claimed by no account at all, while still linked to a dossier somebody owns.
        GeneratedCharacter.objects.filter(pk=character.pk).update(user=None)
        return GeneratedCharacter.objects.get(pk=character.pk)

    def test_a_storyteller_reads_an_unclaimed_sheet_through_the_hub(self):
        character = self.unclaimed_character()
        storyteller = User.objects.create_user(
            username="unclaimed-storyteller", password="pw-hub-12345", is_st=True
        )
        embed = reverse(
            "spacemarches:dossier_sheet_embed_by_id",
            kwargs={"pk": character.dossier.pk, "sheet_pk": character.pk},
        )
        self.client.force_login(storyteller)
        response = self.client.get(
            reverse("spacemarches:dossier_hub_by_id", kwargs={"pk": character.dossier.pk})
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, embed)
        # The door opens rather than answering 404.
        self.assertEqual(self.client.get(embed).status_code, 200)

    def test_a_viewer_who_may_not_read_it_is_offered_no_link(self):
        character = self.unclaimed_character()
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("spacemarches:dossier_hub", kwargs={"slug": character.dossier.slug})
        )
        self.assertEqual(response.status_code, 200)
        # The dossier's owner is not this sheet's owner, because the sheet has none: the
        # hub keeps the sheet on the page as a sealed stub and renders no url for it.
        self.assertContains(response, "Sealed Sheet")
        self.assertNotContains(
            response,
            reverse(
                "spacemarches:dossier_sheet_embed",
                kwargs={"slug": character.dossier.slug, "sheet_pk": character.pk},
            ),
        )
        self.assertNotContains(
            response,
            reverse(
                "spacemarches:dossier_sheet_embed_by_id",
                kwargs={"pk": character.dossier.pk, "sheet_pk": character.pk},
            ),
        )
