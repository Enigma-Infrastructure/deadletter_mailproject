"""The play layer is readable in the Django admin, and a roll is not editable there.

The play layer is Django-authoritative: the models, one write path
(`services/roll_service.py`), and the admin. These tests pin the admin half down -- the three
models are registered, a situation carries its cast inline, and a `TestRecord` cannot be added
or have its numbers edited, because the arithmetic belongs to the server and a correction is a
new roll rather than an edit to what happened.
"""
from django.contrib import admin
from django.test import TestCase

from spacemarches.admin import (
    SituationAdmin,
    SituationParticipantAdmin,
    SituationParticipantInline,
    TestRecordAdmin,
)
from spacemarches.models import Situation, SituationParticipant, TestRecord


class PlayLayerAdminTests(TestCase):
    def test_the_play_layer_models_are_registered(self):
        for model in (Situation, SituationParticipant, TestRecord):
            with self.subTest(model=model.__name__):
                self.assertTrue(admin.site.is_registered(model))

    def test_a_situation_carries_its_cast_list_inline(self):
        # The cast is part of reading a situation, not a page of its own in the admin.
        self.assertIn(SituationParticipantInline, SituationAdmin.inlines)
        self.assertEqual(SituationParticipantInline.model, SituationParticipant)

    def test_a_participant_can_be_looked_up_by_its_character(self):
        # The whole point of the row is the link; autocomplete must be able to find the sheet.
        self.assertIn("character", SituationParticipantAdmin.autocomplete_fields)
        self.assertTrue(SituationParticipantAdmin.search_fields)
        self.assertTrue(SituationAdmin.search_fields)

    def test_a_test_record_cannot_be_added_in_the_admin(self):
        # A test is written by roll_service.roll_and_record or not at all.
        self.assertFalse(TestRecordAdmin.has_add_permission(TestRecordAdmin, None))

    def test_a_rolls_numbers_are_read_only_in_the_admin(self):
        # What happened is not editable: only the describing fields (label, in-fiction time) stay.
        for field in (
            "roll",
            "target",
            "base_points",
            "result",
            "succeeded",
            "modifier_parts",
            "pools",
            "sheet_revision",
        ):
            with self.subTest(field=field):
                self.assertIn(field, TestRecordAdmin.readonly_fields)
