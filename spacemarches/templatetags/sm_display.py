"""One way to draw a cleared payload value.

The cleared payloads -- `merged` on a sheet, `payload` on a revealed overlay -- are plain dicts a
viewer is entitled to see, and a value in one can be a string, a number, a list or a mapping.
Three templates each decided that for themselves, with

    {% if value.items %}{{ value }}{% elif value|length %}{{ value|join:", " }}{% else %}{{ value }}{% endif %}

and Django's template language cannot express the test that line needs: `join` is perfectly happy
to join a *string*, so `"Ryker"` came out as `R · y · k · e · r`, and a mapping fell through to its
Python repr. The decision is made once, here, where `isinstance` exists.

Registered as a template **builtin** (`settings.TEMPLATES[0]["OPTIONS"]["builtins"]`) rather than
loaded per template: a builtin cannot be forgotten, and the failure mode of a forgotten `{% load %}`
is a silently empty value, which is the kind of bug this module exists to end.

The separator is an argument so the same filter can replace the plain `join` in the summary lines,
where lists are joined with a comma: `{{ summary.morphs|cleared_value:", " }}` behaves exactly as
`|join:", "` for a list and as *the string itself* for a string, which is the whole point.
"""

from django import template

register = template.Library()

#: What a list's items are joined with. Matches the separator the templates used before.
SEPARATOR = " · "
#: What a value with nothing in it is drawn as.
EMPTY = "—"


@register.filter(name="cleared_value")
def cleared_value(value, separator: str = SEPARATOR) -> str:
    """A cleared payload value as text: mappings flattened, lists joined, scalars as themselves.

    An empty anything is a dash rather than a blank, so a reader can tell "nothing here" from "this
    page did not render". A false is ``False``, not a dash -- the value that was stored is the
    value that gets shown.

    A string is returned whole, whatever separator was passed: that is the behaviour `join` cannot
    be asked for, and the reason this filter exists.
    """
    if value is None or value == "":
        return EMPTY
    if isinstance(value, dict):
        return " ".join(f"{name} {number}" for name, number in value.items()) or EMPTY
    if isinstance(value, (list, tuple, set)):
        return separator.join(str(item) for item in value) or EMPTY
    return str(value)
