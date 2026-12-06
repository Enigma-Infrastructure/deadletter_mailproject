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
from spacemarches.services import roles, roll_service, situation_service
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

    def other_player_row(self):
        """The other player's seat at this table: unrevealed until a storyteller says otherwise."""
        return self.scene.participants.get(character=self.theirs)


class TheFrontDoorTests(PlayVisibilityTestCase):
    """The play layer's nav entry is the storyteller's, and it is asked of the role module.

    The header spelled the predicate out itself, as `user.is_st or user.is_staff or
    user.is_superuser` -- a second copy of `services/roles.py` that would have gone on offering a
    link the day the table's roles moved. It asks the module now, through a template filter.

    It is a narrower door than the page behind it, and that is deliberate rather than an
    oversight: the index is "every situation this viewer may read", so a player may open it and
    see the scenes they were in -- their route to those is their character's hub. Two existing
    tests already pin the narrow link (`test_roll_ui`, `test_hub_surface`), so this file pins the
    *wider page* beside it and the asymmetry is recorded as a question in `docs/play-layer.md`
    instead of being settled by a template edit.
    """

    def offers_the_play_layer(self, user) -> bool:
        if user is None:
            self.client.logout()
        else:
            self.client.force_login(user)
        html = self.client.get(reverse("spacemarches:dossier_list")).content.decode()
        return reverse("spacemarches:situation_list") in html

    def test_the_link_follows_the_module_that_decides_the_role(self):
        admin = User.objects.create_user(
            username="vis-admin", password="pw-vis-12345", is_staff=True
        )
        for user in (None, self.player, self.other, self.st, admin):
            self.assertEqual(self.offers_the_play_layer(user), roles.runs_the_play_layer(user), user)

    def test_the_index_opens_wider_than_the_link_that_leads_to_it(self):
        # Recorded, not hidden: not offered the row, and able to open it anyway. If either half of
        # that changes, the question in play-layer.md is the place it was decided.
        self.assertFalse(self.offers_the_play_layer(self.player))

        elsewhere = Situation.objects.create(kind=Situation.KIND_SCENE, title="Elsewhere")
        situation_service.add_participant(elsewhere, character=self.theirs, label="Second Cousin")

        self.client.force_login(self.player)
        response = self.client.get(reverse("spacemarches:situation_list"))
        self.assertEqual(response.status_code, 200)
        # Wider than the link, and no wider than the rule: the scenes they were in, and not the
        # scenes somebody else was.
        self.assertContains(response, "The airlock")
        self.assertNotContains(response, "Elsewhere")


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


class RevealedCastTests(PlayVisibilityTestCase):
    """A player sees their own part and the parts the storytellers have shown, and no others.

    The three cases are deliberately separate: what a player is shown, what a storyteller is
    shown, and who is allowed to change the answer.
    """

    def cast(self, user):
        self.client.force_login(user)
        return self.client.get(
            reverse("spacemarches:situation_detail", kwargs={"pk": self.scene.pk})
        )

    def test_a_player_sees_their_own_part_and_not_an_unrevealed_one(self):
        response = self.cast(self.player)
        self.assertContains(response, "Lightbringer")
        self.assertNotContains(response, "Second Cousin")

    def test_a_revealed_part_reaches_the_players(self):
        situation_service.set_revealed(self.other_player_row())
        self.assertContains(self.cast(self.player), "Second Cousin")

    def test_hiding_a_revealed_part_takes_it_back(self):
        row = self.other_player_row()
        situation_service.set_revealed(row, revealed=True)
        situation_service.set_revealed(row, revealed=False)
        self.assertNotContains(self.cast(self.player), "Second Cousin")

    def test_an_extra_can_be_revealed_before_anybody_plays_it(self):
        # The common case: the narrators bring someone on. An extra has no owner to see it, so
        # unrevealed it is a name nobody has, which is exactly what "not yet said out loud" means.
        situation_service.add_participant(self.scene, label="A station cat", role="cat")
        self.assertNotContains(self.cast(self.player), "A station cat")
        situation_service.set_revealed(self.scene.participants.get(label="A station cat"))
        self.assertContains(self.cast(self.player), "A station cat")

    def test_the_storyteller_sees_the_whole_cast_revealed_or_not(self):
        response = self.cast(self.st)
        self.assertContains(response, "Lightbringer")
        self.assertContains(response, "Second Cousin")

    def test_the_storyteller_reveals_from_the_page_and_a_player_cannot(self):
        row = self.other_player_row()

        # A player posting the storyteller's control is refused, and nothing changes.
        self.client.force_login(self.player)
        response = self.client.post(
            reverse("spacemarches:situation_detail", kwargs={"pk": self.scene.pk}),
            {"action": "reveal", "participant": str(row.pk)},
        )
        self.assertEqual(response.status_code, 404)
        row.refresh_from_db()
        self.assertFalse(row.revealed)

        # The storyteller's own POST does the thing the button says.
        self.client.force_login(self.st)
        response = self.client.post(
            reverse("spacemarches:situation_detail", kwargs={"pk": self.scene.pk}),
            {"action": "reveal", "participant": str(row.pk)},
        )
        self.assertEqual(response.status_code, 302)
        row.refresh_from_db()
        self.assertTrue(row.revealed)
        self.assertContains(self.cast(self.player), "Second Cousin")

class NestedRollTests(PlayVisibilityTestCase):
    """A nested situation is a door of its own, and the parent's door is not a key to it.

    The page withholds the list of nested scenes from a player with the words "a player reading
    their own scene has no business walking down into the scene that holds it" -- so listing those
    scenes' rolls would be the same walk, printed instead of linked.
    """

    def setUp(self):
        super().setUp()
        self.nested = Situation.objects.create(
            kind=Situation.KIND_ENCOUNTER,
            title="Below the airlock",
            created_by=self.st,
            parent=self.scene,
        )
        situation_service.add_participant(self.nested, label="A station cat", role="cat")

    def roll_inside(self):
        """An announced roll in the nested scene, made by a part the player cannot see."""
        with mock.patch.object(roll_service, "roll_percentile", return_value=DIE):
            return roll_service.roll_and_record(
                situation=self.nested,
                actor_label="A station cat",
                base_points=60,
                label="swipes at the hatch",
                visibility=TestRecord.VISIBILITY_PUBLIC,
                actor=self.st,
            )

    def test_a_player_does_not_read_a_nested_scene_through_their_own(self):
        self.roll_inside()
        response = self.page(self.player)
        self.assertContains(response, "Lightbringer")
        self.assertNotContains(response, "swipes at the hatch")
        self.assertNotContains(response, "A station cat")

    def test_the_storyteller_reads_the_whole_subtree(self):
        self.roll_inside()
        response = self.page(self.st)
        self.assertContains(response, "Below the airlock")
        self.assertContains(response, "swipes at the hatch")

    def test_a_player_who_is_in_the_nested_situation_reads_its_rolls(self):
        situation_service.add_participant(self.nested, character=self.mine, label="Lightbringer")
        self.roll_inside()
        self.assertContains(self.page(self.player), "swipes at the hatch")


class AnnouncedNameTests(PlayVisibilityTestCase):
    """An announced roll is legible; the part it names still has to be one the reader may see.

    Announcing a roll says the table saw it. It does not introduce the part that rolled -- an
    announced roll would otherwise be a second way to reveal a participant, and `set_revealed` is
    the one act that does that (``services/situation_service.py``).
    """

    def announced_roll_for_the_hidden_character(self):
        with mock.patch.object(roll_service, "roll_percentile", return_value=DIE):
            return roll_service.roll_and_record(
                character=self.theirs,
                situation=self.scene,
                actor_label="Second Cousin",
                base_points=60,
                label="cracks the seal",
                visibility=TestRecord.VISIBILITY_PUBLIC,
                actor=self.st,
            )

    def test_an_announced_roll_does_not_name_a_part_the_page_hides(self):
        self.announced_roll_for_the_hidden_character()
        response = self.page(self.player)
        # The roll is legible, and so is its number: it was announced to the table.
        self.assertContains(response, "cracks the seal")
        self.assertTrue(self.shows_the_number(response))
        # The name is not, because the cast list above is not showing it either.
        self.assertNotContains(response, "Second Cousin")
        self.assertContains(response, "A part not yet revealed")

    def test_the_storyteller_still_reads_the_name(self):
        self.announced_roll_for_the_hidden_character()
        response = self.page(self.st)
        self.assertContains(response, "Second Cousin")
        self.assertNotContains(response, "A part not yet revealed")

    def test_a_part_that_left_the_scene_still_names_its_rolls(self):
        # A cast list is not a history: taking the row out of the cast takes the part out of the
        # scene, and the tests they rolled happened. So the name stays on the roll -- the rule is
        # "a part that is here and unrevealed", not "a character this viewer cannot look up".
        row = self.other_player_row()
        situation_service.set_revealed(row)
        self.announced_roll_for_the_hidden_character()
        situation_service.remove_participant(row)
        response = self.page(self.player)
        self.assertContains(response, "cracks the seal")
        self.assertContains(response, "Second Cousin")
        self.assertNotContains(response, "A part not yet revealed")

    def test_revealing_the_part_is_what_puts_the_name_on_the_roll(self):
        self.announced_roll_for_the_hidden_character()
        situation_service.set_revealed(self.other_player_row())
        response = self.page(self.player)
        self.assertContains(response, "Second Cousin")
        self.assertNotContains(response, "A part not yet revealed")


class BadRevealPostTests(PlayVisibilityTestCase):
    """The reveal control refuses with a 404, which is what its own neighbour promises."""

    def test_a_participant_that_is_not_a_number_is_not_a_participant(self):
        self.client.force_login(self.st)
        url = reverse("spacemarches:situation_detail", kwargs={"pk": self.scene.pk})
        for raw in ("not-a-number", "", "  "):
            with self.subTest(posted=raw):
                response = self.client.post(url, {"action": "reveal", "participant": raw})
                self.assertEqual(response.status_code, 404)
        self.assertFalse(self.other_player_row().revealed)

