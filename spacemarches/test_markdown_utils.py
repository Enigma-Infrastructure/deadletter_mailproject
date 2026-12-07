"""`render_markdown_document_safe`: authored Markdown for a page that prints its own title.

The property under test is narrow on purpose. A document\'s *leading* heading that repeats the
section heading is dropped; everything else stays, including a later heading with those same
words, because no panel printed that one. The stored document is never touched: the life-path
export parser reads its heading back and the roster textarea shows it raw.

The other half is the reason this helper exists at all. It returns HTML that is sanitized *and*
marked safe, because the public character review printed a whole walkthrough as visible markup:
the view sanitized, and nothing in the template said the string was HTML, so Django escaped it a
second time. Splitting the pair across two files is how that happens again.
"""
from __future__ import annotations

from django.test import SimpleTestCase

from spacemarches.markdown_utils import render_markdown_document_safe as render


class LeadingTitleTests(SimpleTestCase):
    def test_a_leading_heading_that_repeats_the_section_title_is_dropped(self):
        html = render("## History & Events\n\n- Step 2: Factotum", without_title="History & Events")
        self.assertNotIn("<h2>", html)
        self.assertIn("<li>Step 2: Factotum</li>", html)

    def test_the_match_ignores_case_and_the_heading_level(self):
        for heading in ("## history & events", "# History & Events", "   ###  History & events   "):
            with self.subTest(heading=heading):
                html = render(f"{heading}\n\n- Step 2: Factotum", without_title="History & Events")
                self.assertNotIn("<h", html, heading)
                self.assertIn("<li>Step 2: Factotum</li>", html)

    def test_a_leading_heading_of_its_own_is_kept(self):
        # A title nobody printed is a title nobody may lose.
        html = render("## Session 3\n\n- Step 2: Factotum", without_title="History & Events")
        self.assertIn("Session 3", html)
        self.assertIn("<h2>", html)

    def test_only_the_first_line_is_examined(self):
        # The document opens with a note, so the heading below it is the author's own structure --
        # the renderer escapes the ampersand, hence the entity in the expectation.
        html = render("A note first.\n\n## History & Events\n\n- Step 2", without_title="History & Events")
        self.assertIn("<h2>History &amp; Events</h2>", html)
        self.assertIn("<li>Step 2</li>", html)

    def test_without_a_title_nothing_is_dropped(self):
        html = render("## History & Events\n\n- Step 2: Factotum")
        self.assertIn("<h2>", html)
        self.assertIn("<li>Step 2: Factotum</li>", html)

    def test_an_empty_document_renders_as_nothing(self):
        self.assertEqual(render("", without_title="History & Events"), "")
        self.assertEqual(render(None, without_title="History & Events"), "")


class SafeToPrintTests(SimpleTestCase):
    def test_the_result_is_marked_safe(self):
        # The half that was missing: a sanitized string Django still escapes is markup the reader sees.
        html = render("**Step 1**", without_title="History & Events")
        self.assertTrue(hasattr(html, "__html__"), type(html))
        self.assertEqual(str(html), "<p><strong>Step 1</strong></p>")

    def test_the_dropped_heading_does_not_skip_the_sanitizer(self):
        html = render("## History & Events\n\n<script>alert(1)</script>ok", without_title="History & Events")
        self.assertNotIn("script", html)
        self.assertIn("ok", html)

    def test_everything_else_still_got_sanitized(self):
        html = render("<img src=x onerror=alert(1)>**bold**", without_title="History & Events")
        self.assertNotIn("onerror", html)
        self.assertIn("<strong>bold</strong>", html)