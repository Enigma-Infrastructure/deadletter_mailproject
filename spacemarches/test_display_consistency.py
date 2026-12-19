"""The display layer's ratchet (D109, ``docs/mesh-app.md`` section 120).

Ari, 2026-12-17: *"we have created a bunch of bespoke (non reusable) code. Rather than having our
display/UX code be consistant"*. Measured the same day: the design system exists and is bypassed --
1,247 lines of theme with 74 classes and 42 tokens against **1,432 inline ``style`` attributes**, of
which 70 used a token.

Two things are pinned here, and neither of them requires migrating anything to be useful:

1. **The debt may not grow.** ``INLINE_STYLE_BUDGET`` is the count measured at D109, and it comes down
   only in a commit that migrates a surface -- the same shape as the suite count in this project's
   notes: take the number from the run, and a pin revised in place says why.
2. **A migrated surface stays migrated.** ``MIGRATED`` lists the templates that have moved onto the
   primitives; each one may carry no inline ``style`` whose declarations do not use a token. The tuple
   is **empty on purpose at D109** -- D109.1 adds ``character_roster.html``, whose 126 styles are 54
   distinct compositions and therefore a design act rather than a substitution.

The check reads the template files rather than rendering a page: an inline attribute is a property of
the source, and a page that happens not to render a branch would make a render-based count lie.
"""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

TEMPLATES = Path(settings.BASE_DIR) / "spacemarches" / "templates"

#: Measured 2026-12-17 (D109). Lower it in the commit that migrates a surface; never raise it.
INLINE_STYLE_BUDGET = 1432

#: Templates that have moved onto the primitives in the theme. Each may carry no non-token inline style.
MIGRATED: tuple[str, ...] = ()


def _inline_styles(text: str) -> list[str]:
    """Every ``style="..."`` value in a template, whitespace-normalised."""
    found = []
    for part in text.split('style="')[1:]:
        found.append(" ".join(part.split('"', 1)[0].split()))
    return found


def _uses_a_token(value: str) -> bool:
    return "var(--sm-" in value


class DisplayConsistencyTests(SimpleTestCase):
    def test_the_inline_style_debt_does_not_grow(self):
        counted: dict[str, int] = {}
        for path in sorted(TEMPLATES.rglob("*.html")):
            found = _inline_styles(path.read_text(encoding="utf-8"))
            if found:
                counted[str(path.relative_to(TEMPLATES))] = len(found)
        total = sum(counted.values())
        worst = ", ".join(
            "%s %d" % (name, count) for name, count in sorted(counted.items(), key=lambda kv: -kv[1])[:5]
        )
        self.assertLessEqual(
            total,
            INLINE_STYLE_BUDGET,
            "Inline style attributes in spacemarches/templates: %d, budget %d. An inline style is the "
            "display layer's debt, not a shortcut: use the primitives in spacemarches-theme.css "
            "(sm-row, sm-stack, sm-gap-N, sm-text-*, sm-flush) or add the class that is missing -- "
            "docs/mesh-app.md section 120. Worst offenders: %s" % (total, INLINE_STYLE_BUDGET, worst),
        )

    def test_a_migrated_template_carries_no_hand_written_style(self):
        # Empty at D109 by design; D109.1 adds character_roster.html. This is the half that makes a
        # migration stick, and the loop is deliberately visible rather than replaced by an assert on
        # a literal, so the next slice adds one line and no thinking.
        for name in MIGRATED:
            path = TEMPLATES / name
            self.assertTrue(path.exists(), "MIGRATED names a template that is not there: %s" % name)
            offenders = [v for v in _inline_styles(path.read_text(encoding="utf-8")) if not _uses_a_token(v)]
            self.assertEqual(
                offenders,
                [],
                "%s still carries hand-written inline styles: %s" % (name, offenders[:5]),
            )
