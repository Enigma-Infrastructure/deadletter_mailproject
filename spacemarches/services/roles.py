"""Who a viewer is, decided in one place.

Role checks decide whether a page opens and whether a number is shown, so they are answered
here rather than spelled out at each surface. Two surfaces disagreeing about what a Storyteller
is is a permission hole, and the way that happens is by writing the predicate twice.
"""
from __future__ import annotations


def _authenticated(user) -> bool:
    return bool(user and getattr(user, "is_authenticated", False))


def is_storyteller(user) -> bool:
    """A Storyteller: the table's staff. Reads every situation and every roll in one."""
    return _authenticated(user) and bool(getattr(user, "is_st", False))


def is_admin(user) -> bool:
    """Site-wide admin privilege (staff or superuser). Distinct from being a Storyteller."""
    return _authenticated(user) and bool(
        getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)
    )


def runs_the_play_layer(user) -> bool:
    """Whether this viewer sees the play layer from the storyteller's side of the table."""
    return is_storyteller(user) or is_admin(user)
