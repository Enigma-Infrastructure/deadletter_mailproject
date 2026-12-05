"""The role questions a template has to ask, answered where roles are decided.

A nav link is a promise. `_spacemarches_header.html` offered the Play Layer entry behind

    {% if user.is_st or user.is_staff or user.is_superuser %}

which was true, and was a second copy of an answer that already lives in
`spacemarches/services/roles.py`. Two copies do not disagree today; they disagree the day the
table's roles move, and the way that shows up is a link offered to someone the view then refuses.
The views reach the predicate as a function, so a template reaches the same function here.

The link is the storyteller's reading of the table, and it is narrower than the index it points
at: that page is "every situation this viewer may read", so a player reaches the scenes they were
in through it, and the player's route to them is their character's hub rather than this row. That
asymmetry is deliberate as far as two existing tests say (`test_roll_ui`, `test_hub_surface`) and
is recorded as a numbered question in `docs/play-layer.md` rather than settled by a template edit.

Registered as a template **builtin** (`settings.TEMPLATES[0]["OPTIONS"]["builtins"]`) for the
reason `sm_display` states: a forgotten `{% load %}` fails as a silently empty value, and a role
test that fails silently is a link that disappears for everyone, including the people it is for.
"""

from django import template

from spacemarches.services import roles

register = template.Library()


@register.filter(name="runs_the_play_layer")
def runs_the_play_layer(user) -> bool:
    """Whether this viewer sees the play layer from the storyteller's side of the table."""
    return roles.runs_the_play_layer(user)
