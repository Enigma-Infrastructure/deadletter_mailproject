"""D113: the aptitude-template binding, in one place, where it runs. Brief section 131.

Two defects, one cause. The binding used to be pasted inline into templates, and one copy landed inside
``{% block title %}`` -- where the markup is RCDATA, so the script was inert text and the roster's select
filled nothing. The census and dossier question cards carry the same select and had no binding at all.

So the pins here are about *where* code lives, not about what it computes:

* the binding is loaded once, by the site base, from a file;
* no template carries a copy of it;
* **no page title carries markup** -- the class the roster's defect belonged to;
* the file the base asks for exists, so a deployment cannot ship a 404.
"""

from __future__ import annotations

import re
from pathlib import Path

from django.test import TestCase

TEMPLATES = Path(__file__).resolve().parent / "templates" / "spacemarches"
STATIC = Path(__file__).resolve().parent / "static" / "spacemarches"

#: The marker a select carries so the binding can find it.
MARKER = "data-sm-apt-template"


class TheAptitudeTemplateBinding(TestCase):
    def test_the_base_loads_the_binding_from_a_file(self):
        base = (TEMPLATES / "base_spacemarches.html").read_text(encoding="utf-8")
        self.assertIn("spacemarches/spacemarches-aptitude-template.js", base)
        self.assertLess(
            base.index("spacemarches-aptitude-template.js"),
            base.index("</body>"),
            "the binding must be loaded before the body closes, or the page never has it",
        )

    def test_the_file_the_base_asks_for_exists(self):
        self.assertTrue((STATIC / "spacemarches-aptitude-template.js").is_file())

    def test_the_binding_names_the_six_aptitudes_and_the_marker(self):
        source = (STATIC / "spacemarches-aptitude-template.js").read_text(encoding="utf-8")
        for key in ("cog", "int", "ref", "sav", "som", "wil"):
            self.assertIn('"%s"' % key, source)
        self.assertIn(MARKER, source)
        self.assertIn('name="aptitude_', source)

    def test_no_template_carries_a_copy_of_the_binding(self):
        """One binding, in one file. A second copy is a second thing that can silently stop working."""
        offenders = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            text = path.read_text(encoding="utf-8")
            if "__smAptTemplateBound" in text:
                offenders.append(path.name)
        self.assertEqual(offenders, [], "these templates still paste the binding in: %s" % offenders)

    def test_no_page_title_carries_markup(self):
        """The defect the roster's inert script belonged to: `<title>` is RCDATA, so markup in it is text.

        A title may hold text and template variables; it may not hold tags. A script in here is the
        loudest version of the mistake -- it reads as working code and runs never.
        """
        offenders = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            text = path.read_text(encoding="utf-8")
            for match in re.finditer(r"{%\s*block\s+title\s*%}(.*?){%\s*endblock\s*%}", text, re.S):
                if "<" in match.group(1):
                    offenders.append("%s: %r" % (path.name, match.group(1)[:60]))
        self.assertEqual(offenders, [], "a title carries markup: %s" % offenders)

    def test_the_surfaces_that_offer_the_select_are_still_reachable(self):
        """The select is offered in three places; the binding is now shared by all of them."""
        offered = []
        for path in sorted(TEMPLATES.rglob("*.html")):
            if MARKER in path.read_text(encoding="utf-8"):
                offered.append(path.name)
        self.assertEqual(
            sorted(offered),
            ["_census_question_card.html", "_dossier_question_card.html", "_sheet_sync_panel.html",
             "character_roster.html"],
            "a surface offering the select appeared or vanished",
        )
