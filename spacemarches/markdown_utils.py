"""Safe Markdown rendering for Spacemarches archives, forums, and dossiers."""
import re

import markdown
import nh3
from django.utils.safestring import SafeString, mark_safe

_DANGEROUS_SCHEME = re.compile(r"^\s*(javascript|data|vbscript)", re.IGNORECASE)
_HREF_ATTR = re.compile(r'href=["\']([^"\']*)["\']')


def _strip_dangerous_href(match: re.Match) -> str:
    value = match.group(1)
    if _DANGEROUS_SCHEME.match(value):
        return ""
    return match.group(0)


def render_markdown_safe(text: str) -> str:
    html = markdown.markdown(
        text or "",
        extensions=["extra", "sane_lists"],
        output_format="html5",
    )
    html = nh3.clean(
        html,
        tags={
            "p",
            "em",
            "strong",
            "ul",
            "ol",
            "li",
            "blockquote",
            "a",
            "span",
            "h1",
            "h2",
            "h3",
            "h4",
            "code",
            "pre",
            "hr",
        },
        attributes={"a": {"href", "title"}, "span": {"class"}},
    )
    return _HREF_ATTR.sub(_strip_dangerous_href, html)


def render_markdown_document_safe(text: str, *, without_title: str = "") -> SafeString:
    """Render authored Markdown for a page that prints the section title itself.

    A document kept in a sheet's notes opens with its own heading -- the life-path walkthrough
    always writes "## History & Events" -- because that heading is part of the *export* format: it
    is what `parse_lifepath_markdown` reads back, and the roster textarea shows it raw. A panel
    that prints the same words as its section heading would say them twice, so a leading heading
    equal to `without_title` is dropped here, at the render boundary, and nothing else is: the
    stored document keeps everything it had, and a document opening with a heading of its own
    keeps it too -- a title nobody printed is a title nobody may lose.

    The return value is already sanitized *and* marked safe, so a caller cannot hold one half of
    that pair without the other (the reason the review panel leaked its own markup as text for a
    while: the view sanitized, and nothing said the result was HTML).
    """
    body = text or ""
    wanted = (without_title or "").strip().casefold()
    if wanted:
        lines = body.splitlines()
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            candidate = line.strip()
            if candidate.startswith("#") and candidate.lstrip("#").strip().casefold() == wanted:
                body = "\n".join(lines[index + 1 :]).lstrip("\n")
            # Only the document's *first* line is ever examined: a matching heading further down
            # is a heading the author put there, and no panel printed it.
            break
    return mark_safe(render_markdown_safe(body))


def render_markdown_inline_safe(text: str) -> str:
    """Render sanitized Markdown for inline contexts (strips a single outer <p>...</p> wrapper)."""
    rendered = render_markdown_safe(text).strip()
    if rendered.startswith("<p>") and rendered.endswith("</p>") and rendered.count("<p>") == 1:
        return rendered[3:-4]
    return rendered
