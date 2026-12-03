"""The one decision every page used to make for itself.

`cleared_value` exists because Django's template language cannot tell a list from a string, and its
`join` filter will join a string's *characters*: a cleared field holding a character's name came out
as `R · y · k · e · r` on four viewer-facing pages at once. The fault was latent -- no row in the
dev database carries a summary -- so these are the tests that stop it returning with the first row
that does.

The page tests are the point of the unit tests: a filter that is correct but never reaches a
template fixes nothing. The template scan is the point of the page tests: it covers the pages that
have no test of their own, including two files another session has uncommitted work in.
"""
from __future__ import annotations

import re
from pathlib import Path

from django import template
from django.conf import settings
from django.contrib.auth import get_user_model
from django.template import Context
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from spacemarches.models import (
    CharacterDossier,
    CharacterSecretOverlay,
    GeneratedCharacter,
    ReputationGrant,
)
from spacemarches.services.clearance_service import GATE_REP, set_clearance
from spacemarches.templatetags.sm_display import EMPTY, SEPARATOR, cleared_value

User = get_user_model()

TEMPLATE_ROOT = Path(settings.BASE_DIR) / "spacemarches" / "templates"

#: `{% comment %}`/`{% endcomment %}` spans, and the single-line `{# #}` form.
COMMENT_SPAN = re.compile(r"\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}|\{#.*?#\}", re.DOTALL)


def _code_only(text: str) -> str:
    """A template with its comments taken out, so a comment *about* an idiom is not one."""
    return COMMENT_SPAN.sub("", text)


def _templates() -> list[Path]:
    return sorted(TEMPLATE_ROOT.rglob("*.html"))


def _offending_lines(needle: str) -> list[str]:
    """Every template line that contains ``needle`` outside a comment, as ``file:line``."""
    found = []
    for path in _templates():
        for number, line in enumerate(_code_only(path.read_text(encoding="utf-8")).splitlines(), 1):
            if needle in line:
                found.append(f"{path.relative_to(TEMPLATE_ROOT)}:{number}")
    return found


class ClearedValueTests(SimpleTestCase):
    """A cleared payload value, drawn as the thing it is."""

    def test_a_string_is_not_joined_into_its_characters(self):
        self.assertEqual(cleared_value("Ryker Hendrix"), "Ryker Hendrix")

    def test_a_number_is_itself_and_zero_is_not_the_empty_dash(self):
        self.assertEqual(cleared_value(15), "15")
        self.assertEqual(cleared_value(0), "0")
        self.assertEqual(cleared_value(2.5), "2.5")

    def test_a_list_is_joined_with_the_house_separator(self):
        self.assertEqual(cleared_value(["Fray", "Perceive"]), f"Fray{SEPARATOR}Perceive")

    def test_a_mapping_is_flattened_rather_than_shown_as_its_python_repr(self):
        self.assertEqual(cleared_value({"Firewall": 30, "c-rep": 10}), "Firewall 30 c-rep 10")
        self.assertNotIn("{", cleared_value({"Firewall": 30}))

    def test_nothing_at_all_is_a_dash_so_a_blank_row_is_distinguishable(self):
        for empty in (None, "", [], {}, (), set()):
            self.assertEqual(cleared_value(empty), EMPTY, empty)

    def test_a_stored_false_is_false_rather_than_a_dash(self):
        # The value that was stored is the value that gets shown.
        self.assertEqual(cleared_value(False), "False")

    def test_the_separator_is_an_argument_so_a_comma_list_stays_a_comma_list(self):
        self.assertEqual(cleared_value(["Fray", "Perceive"], ", "), "Fray, Perceive")

    def test_a_string_comes_back_whole_whatever_separator_is_asked_for(self):
        # This is the property `join` cannot be asked for, and the whole reason for the filter.
        self.assertEqual(cleared_value("White Vixen", ", "), "White Vixen")


class BuiltinRegistrationTests(SimpleTestCase):
    """Registered as a builtin, because a forgotten `{% load %}` fails as an empty value."""

    def test_the_filter_needs_no_load_to_be_available(self):
        rendered = template.Template("x{{ value|cleared_value }}x").render(Context({"value": "Face"}))
        self.assertEqual(rendered, "xFacex")

    def test_the_filter_takes_its_separator_without_a_load_too(self):
        rendered = template.Template('{{ value|cleared_value:", " }}').render(
            Context({"value": ["Fray", "Perceive"]})
        )
        self.assertEqual(rendered, "Fray, Perceive")


class TemplateDisplayRulesTests(SimpleTestCase):
    """Two rules, checked across every template at once.

    The first is the invariant, not just the bug: joining lives in one place. The second names the
    original fault, because `value|length` is true for a string -- that was the test that chose the
    join, and a template could choose it again without ever writing the word `join` next to it.
    """

    def test_no_template_joins_a_value_by_hand(self):
        offenders = _offending_lines("|join")
        self.assertEqual(offenders, [], "Use `cleared_value`; a joined string is its own characters.")

    def test_no_template_decides_a_cleared_value_by_its_length(self):
        offenders = _offending_lines("value|length")
        self.assertEqual(offenders, [], "Length cannot tell a list from a string; use `cleared_value`.")

    def test_the_scan_ignores_comments(self):
        # Otherwise the comment explaining the rule would be reported as breaking it.
        text = (
            "{% comment %} not a |join here {% endcomment %}\n"
            "{# nor a |join here #}\n"
            "{{ value|cleared_value }}"
        )
        self.assertEqual(_code_only(text).count("|join"), 0)
        self.assertEqual(_code_only("{{ value|join:', ' }}").count("|join"), 1)


class ClearedFieldPageTests(TestCase):
    """The pages that used to render a cleared field one character at a time."""

    def setUp(self):
        self.owner = User.objects.create_user(username="disp-owner", password="pw-disp-12345")
        self.storyteller = User.objects.create_user(
            username="disp-storyteller", password="pw-disp-12345", is_st=True
        )
        self.dossier = CharacterDossier.objects.create(user=self.owner, character_name="Ryker Hendrix")
        self.sheet = GeneratedCharacter.objects.create(
            user=self.owner,
            dossier=self.dossier,
            character_name="Ryker Hendrix",
            source_system=GeneratedCharacter.SOURCE_POINT_BUY_V2,
            # A shape the MeshNet component cannot hydrate, so the hub draws its cleared fields for
            # a viewer who is not the owner -- which is exactly the block that joined strings.
            raw_data={"aptitudes": {"COG": 15}},
            summary={"character_name": "Ryker Hendrix", "concept": "Async infiltrator"},
            status=GeneratedCharacter.STATUS_COMPLETED,
            public_view=True,
        )
        self.hub = reverse("spacemarches:dossier_hub", kwargs={"slug": self.dossier.slug})

    def test_the_hub_shows_a_cleared_string_field_as_words(self):
        self.client.force_login(self.storyteller)
        html = self.client.get(self.hub).content.decode()
        self.assertIn("Ryker Hendrix", html)
        self.assertNotIn("R &middot; y", html)
        self.assertIn("Async infiltrator", html)

    def test_the_review_page_shows_a_revealed_payload_value_as_words(self):
        overlay = CharacterSecretOverlay.objects.create(
            character=self.sheet,
            dossier=self.dossier,
            label="Hidden Async Virus",
            payload={"callsign": "White Vixen", "traits": ["Async Virus"]},
        )
        set_clearance(overlay, kind=GATE_REP, network="Firewall", value=10)
        ReputationGrant.objects.create(user=self.storyteller, network="Firewall", points=30)

        self.client.force_login(self.storyteller)
        html = self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.sheet.pk})
        ).content.decode()
        self.assertIn("White Vixen", html)
        self.assertNotIn("W, h", html)
        # A list still reads as a list.
        self.assertIn("Async Virus", html)

    def test_the_review_page_shows_a_summary_field_as_words_even_if_it_is_a_string(self):
        # The extractor always builds lists, so this shape only arrives from a legacy row or an
        # admin edit -- which is exactly the kind of row nobody tests until it is on a page.
        self.sheet.summary = {"character_name": "Ryker Hendrix", "morphs": "White Vixen"}
        self.sheet.save(update_fields=["summary"])

        self.client.force_login(self.storyteller)
        html = self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.sheet.pk})
        ).content.decode()
        self.assertIn("White Vixen", html)
        self.assertNotIn("W, h", html)

    def test_a_summary_list_still_reads_as_a_comma_list(self):
        self.sheet.summary = {"character_name": "Ryker Hendrix", "morphs": ["Fury", "Ghost"]}
        self.sheet.save(update_fields=["summary"])

        self.client.force_login(self.storyteller)
        html = self.client.get(
            reverse("spacemarches:character_review_by_id", kwargs={"pk": self.sheet.pk})
        ).content.decode()
        self.assertIn("Fury, Ghost", html)