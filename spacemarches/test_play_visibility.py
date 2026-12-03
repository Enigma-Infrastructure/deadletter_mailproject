"""Who reads a roll: the three modes the table distinguishes, enforced beside the write path.

A player reads the scene they are in, their own rolls in it, and the rolls announced to the
table. Anything else is kept -- and kept means *the number*, not the fact: the roller is still
told that something was rolled, because a roll nobody can be told about is not a roll anybody
can act on.

The filter lives in the service rather than in the view that happens to render it, because a
surface that forgets to filter is a leak, and the way that happens is by making the filter
something a caller opts into.
"""
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from spacemarches.models import GeneratedCharacter, Situation, TestRecord
from spacemarches.services import roll_service, situation_service
from spacemarches.services.character_sync_service import save_generated_character

User = get_user_model()

# A number no other part of the page is likely to carry, so "the number is not on this page"
# is an assertion about the roll rather than about the fixture.
DIE = 88


def sheet(user, name):
    record, _ = save_generated_character(
        user,
        character_name=name,
        source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
        raw_data={"lifePath": {"name": name}},
    )
    return record


class PlayVisibilityTestCase(TestCase):
    def setUp(self):
        self.st = User.objects.create_user(
            username="vis-storyteller", password="pw-vis-12345", is_st=True
        )
        self.player = User.objects.create_user(username="vis-player", password="pw-vis-12345")
        self.other = User.objects.create_user(username="vis-other", password="pw-vis-12345")

        self.scene = Situation.objects.create(
            kind=Situation.KIND_SCENE, title="The airlock", created_by=self.st
        )
        self.mine = sheet(self.player, "Lightbringer")
        self.theirs = sheet(self.other, "Second Cousin")
        situation_service.add_participant(self.scene, character=self.mine, label="Lightbringer")
        situation_service.add_participant(
            self.scene, character=self.theirs, label="Second Cousin"
        )

    def page(self, user):
        self.client.force_login(user)
        return self.client.get(
            reverse("spacemarches:situation_detail", kwargs={"pk": self.scene.pk})
        )

    def roll(self, visibility, *, for_whom=None, label="force the airlock"):
        """A roll the Storyteller makes: today the Storyteller is the only roller there is."""
        with mock.patch.object(roll_service, "roll_percentile", return_value=DIE):
            return roll_service.roll_and_record(
                character=for_whom if for_whom is not None else self.mine,
                situation=self.scene,
                actor_label="Lightbringer",
                base_points=60,
                label=label,
                visibility=visibility,
                actor=self.st,
            )

    def shows_the_number(self, response):
        return f'sm-meta-val">{DIE}<' in response.content.decode()


class TheThreeModesTests(PlayVisibilityTestCase):
    def test_a_storyteller_reads_every_number(self):
        self.roll(TestRecord.VISIBILITY_PUBLIC, label="announced")
        self.roll(TestRecord.VISIBILITY_GM_AND_ROLLER, label="shared")
        self.roll(TestRecord.VISIBILITY_GM, label="kept")

        response = self.page(self.st)
        self.assertContains(response, "announced")
        self.assertContains(response, "shared")
        self.assertContains(response, "kept")
        self.assertTrue(self.shows_the_number(response))
        self.assertNotContains(response, "Kept by the storytellers")

    def test_an_announcement_reaches_the_whole_table(self):
        self.roll(TestRecord.VISIBILITY_PUBLIC)
        response = self.page(self.other)
        self.assertContains(response, "force the airlock")
        self.assertTrue(self.shows_the_number(response))

    def test_a_shared_roll_reaches_the_storytellers_and_the_roller(self):
        self.roll(TestRecord.VISIBILITY_GM_AND_ROLLER)
        self.assertTrue(self.shows_the_number(self.page(self.player)))
        # The other player is neither the roller nor the storyteller, so it is not their roll.
        response = self.page(self.other)
        self.assertFalse(self.shows_the_number(response))
        self.assertNotContains(response, "force the airlock")

    def test_a_kept_roll_tells_the_roller_it_happened_without_the_number(self):
        self.roll(TestRecord.VISIBILITY_GM)
        response = self.page(self.player)
        # Told that it happened...
        self.assertContains(response, "Kept by the storytellers")
        # ...and not what it was.
        self.assertFalse(self.shows_the_number(response))

    def test_a_kept_roll_is_not_even_that_much_to_anyone_else(self):
        self.roll(TestRecord.VISIBILITY_GM)
        response = self.page(self.other)
        self.assertFalse(self.shows_the_number(response))
        self.assertNotContains(response, "Kept by the storytellers")
        self.assertNotContains(response, "force the airlock")

    def test_an_unknown_visibility_is_refused_rather_than_defaulted(self):
        with self.assertRaises(roll_service.TestNotRecordable):
            self.roll("everyone-and-their-cat")
        # Refused, not written as public: a roll the table believes is private must never be
        # stored as an announcement because a caller sent a word nobody defined.
        self.assertEqual(TestRecord.objects.count(), 0)


class WhatAPlayerCanReachTests(PlayVisibilityTestCase):
    def test_the_list_shows_a_player_the_scenes_they_are_in_and_no_others(self):
        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="Elsewhere")
        situation_service.add_participant(elsewhere, character=self.theirs, label="Second Cousin")

        self.client.force_login(self.player)
        response = self.client.get(reverse("spacemarches:situation_list"))
        self.assertContains(response, "The airlock")
        self.assertNotContains(response, "Elsewhere")

        # The Storyteller sees both, which is the point of the rule being about the reader.
        self.client.force_login(self.st)
        response = self.client.get(reverse("spacemarches:situation_list"))
        self.assertContains(response, "The airlock")
        self.assertContains(response, "Elsewhere")

    def test_a_players_record_cannot_be_read_through_a_scene_they_are_not_in(self):
        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="Elsewhere")
        situation_service.add_participant(elsewhere, character=self.theirs, label="Second Cousin")
        with mock.patch.object(roll_service, "roll_percentile", return_value=DIE):
            roll_service.roll_and_record(
                character=self.theirs,
                situation=elsewhere,
                actor_label="Second Cousin",
                base_points=60,
                visibility=TestRecord.VISIBILITY_PUBLIC,
                actor=self.st,
            )

        # An announced roll is announced *to a table*, and being announced does not open the room
        # it was rolled in: the scene still answers 404 to somebody who was not there.
        self.client.force_login(self.player)
        response = self.client.get(
            reverse("spacemarches:situation_detail", kwargs={"pk": elsewhere.pk})
        )
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(str(DIE), response.content.decode())

    def test_the_roll_form_offers_the_three_modes(self):
        response = self.page(self.st)
        self.assertContains(response, "Announced to the table")
        self.assertContains(response, "Storytellers and the roller")
        self.assertContains(response, "Storytellers only")

    def test_a_player_is_not_offered_the_roller(self):
        response = self.page(self.player)
        self.assertNotContains(response, "Roll and record")
        self.assertNotContains(response, "Who may read it")
