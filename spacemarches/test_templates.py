"""Template hygiene: a ``{# ... #}`` must open and close on the same line.

Django's ``{#`` comment is **single-line only**. A multi-line one is not a comment at
all -- the parser reads the whole thing as literal text and the page prints the author's
note to the reader. That is exactly what happened to the public bucket page, which served
``{# Public rendering of a dossier bucket. ... #}`` as body copy.

These tests read the template files directly (no database, no rendering), because the bug
is a property of the source text: if the closing ``#}`` is on a later line than the ``{#``,
the note will render. Use ``{% comment %}`` / ``{% endcomment %}`` for anything longer than
one line.
"""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

TEMPLATE_ROOT = Path(settings.BASE_DIR) / "templates"
APP_TEMPLATE_ROOT = Path(settings.BASE_DIR) / "spacemarches" / "templates"


def template_files():
    """Every template we ship, from both the project dir and the app."""
    for root in (TEMPLATE_ROOT, APP_TEMPLATE_ROOT):
        if root.is_dir():
            yield from sorted(root.rglob("*.html"))


def scan_multiline_comments(text):
    """Yield ``(open_line, close_line)`` for every ``{#`` closed on a different line.

    ``open_line`` and ``close_line`` are 1-indexed. Scanning walks past each closed
    comment, so a single-line ``{# ... #}`` is consumed whole and cannot be mistaken
    for the opener of a later one.
    """
    pos = 0
    while True:
        start = text.find("{#", pos)
        if start == -1:
            return
        end = text.find("#}", start)
        if end == -1:  # unclosed: the opener swallows the rest of the file
            yield text.count("\n", 0, start) + 1, None
            return
        segment = text[start : end + 2]
        if "\n" in segment:
            yield text.count("\n", 0, start) + 1, text.count("\n", 0, end) + 1
        pos = end + 2


def scan_unterminated_blocks(text):
    """Line numbers of ``{% comment %}`` blocks that never reach ``{% endcomment %}``."""
    opens = [i for i in range(len(text)) if text.startswith("{% comment %}", i)]
    closes = [i for i in range(len(text)) if text.startswith("{% endcomment %}", i)]
    return [
        text.count("\n", 0, open_at) + 1
        for open_at in opens[len(closes) :]
    ]


class SingleLineCommentTests(SimpleTestCase):
    def test_every_template_file_is_found(self):
        """Guard: a broken search root would make the scan below vacuously pass."""
        files = list(template_files())
        self.assertGreaterEqual(len(files), 20, "template scan found suspiciously few files")

    def test_no_comment_opens_and_closes_on_different_lines(self):
        offenders = []
        for path in template_files():
            text = path.read_text(encoding="utf-8-sig")
            for open_line, close_line in scan_multiline_comments(text):
                where = f"{path}:{open_line}"
                if close_line is not None:
                    where += f"-{close_line}"
                offenders.append(where)
        self.assertEqual(
            offenders,
            [],
            "Django's {# #} is single-line only; these render as visible text. "
            "Use {% comment %}...{% endcomment %} instead: " + ", ".join(offenders),
        )

    def test_no_unterminated_comment_block(self):
        offenders = []
        for path in template_files():
            text = path.read_text(encoding="utf-8-sig")
            for open_line in scan_unterminated_blocks(text):
                offenders.append(f"{path}:{open_line}")
        self.assertEqual(
            offenders,
            [],
            "{% comment %} without a matching {% endcomment %} swallows the page: "
            + ", ".join(offenders),
        )

    def test_a_multiline_comment_would_be_caught(self):
        """The scanner itself, so a future rewrite cannot silently stop detecting this."""
        bad = "before\n{# note\n   still the note #}\nafter\n"
        self.assertEqual(list(scan_multiline_comments(bad)), [(2, 3)])
        good = "before\n{# one line #}\n{% comment %}\nspans\n{% endcomment %}\nafter\n"
        self.assertEqual(list(scan_multiline_comments(good)), [])
        self.assertEqual(scan_unterminated_blocks("{% comment %}\nno end\n"), [1])
        self.assertEqual(
            scan_unterminated_blocks("{% comment %}\ndone\n{% endcomment %}\n"), []
        )
