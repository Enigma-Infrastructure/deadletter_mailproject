"""The clock: one answer to "has this instant passed?" (D43).

A deadline is a **stored instant, never a remaining duration.** A column holding "4 hours left" is
unrecoverable once nothing is sweeping it — and nothing in production can sweep anything: the prod
requirements are `gunicorn`, `mysqlclient` and `redis`, and Redis is a *cache client*, not a broker.
There is no Celery, no beat, no cron entry and no worker. So *reading* is the only thing that will
ever happen to a deadline, and state is therefore **derived at read time** — here, from a stored
instant and `now`.

Q21's four readings — the submission window, *until difficulty locks*, *until reputation changes
lock*, and *increased difficulty by timer-since-last-solve* — are four durations all asking this
module one question. They differ only in which field they read and how long their duration was,
which is what made them one primitive rather than four mechanisms.

**This module deliberately answers nothing else.** It does not know what an expired window *means* —
whether an opportunity closed, a claim stands, or a cell hardened. That is each reader's question.
A clock that decided it for everyone would turn four decisions into one wrong one, and §31's window
is the standing example: it looked like a submission's fate and turned out to be the frontier's
grace period.

**The cost, which belongs to D43 and is not a defect in it: nothing can push.** A state that changes
at a deadline changes when somebody looks, not when the deadline arrives — so "your tile locked" as
a Discord message cannot exist under this design alone. That is **D43b, a sweep**, and it is
*additive* precisely because it would read these same instants and write the transition a reader
would otherwise have derived. Its cost is a delay in the notification and never a disagreement about
the answer, because the answer is a function of the instant either way.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from django.utils import timezone


def now() -> datetime:
    """The one reading of the wall clock.

    Indirected so that callers pass `at=` instead of patching time, and so there is exactly one
    place to look when the clock is wrong. Nothing here calls it on a caller's behalf.
    """
    return timezone.now()


def has_passed(instant: datetime | None, *, at: datetime | None = None) -> bool:
    """Has `instant` already happened?

    **A missing instant is "no deadline", not "an expired one"** — a board with no window, a cell
    with nothing to lock — so `None` answers `False` and never `True`. The boundary is inclusive:
    at the instant itself the deadline *has* arrived, because the alternative is a duration that is
    unreachable at its own end.

    A naive `instant` raises `ValueError` naming the argument, rather than reaching the comparison
    and raising a `TypeError` that names neither the field nor the reason. `USE_TZ` is True, so
    everything the database hands back is aware; a naive one came from somewhere else.
    """
    if instant is None:
        return False
    return _aware(instant, where="instant") <= _present(at)


def remaining(instant: datetime | None, *, at: datetime | None = None) -> timedelta | None:
    """How long is left: `None` when there is no deadline, and never negative when there was one.

    Clamped rather than signed, because a caller rendering "how long has this got" wants one shape
    for both "no deadline" and "already gone" — both are nothing left. A caller that needs to tell
    them apart asks `has_passed`, which is the question that actually distinguishes them.
    """
    if instant is None:
        return None
    left = _aware(instant, where="instant") - _present(at)
    return left if left > timedelta() else timedelta()


def deadline(start: datetime, duration: timedelta) -> datetime:
    """The instant a duration begun at `start` runs out.

    The one place a **policy** duration becomes a **stored** instant — a board's "the window is 48
    hours" turning into this submission's `window_ends_at`. Holding the duration instead is what
    D43 forbids, and the difference is not pedantry: a policy is a rule that stays true while nobody
    looks, and a deadline is a fact whose whole value is that it can be read later.
    """
    return _aware(start, where="start") + duration


def _present(at: datetime | None) -> datetime:
    """`at` if the caller gave one, otherwise the wall clock — normalised either way."""
    return now() if at is None else _aware(at, where="at")


def _aware(instant: datetime, *, where: str) -> datetime:
    if timezone.is_naive(instant):
        raise ValueError(
            f"{where} is a naive datetime and cannot be compared with the clock. USE_TZ is True, so "
            "every stored instant is aware: read it from the database, or attach a timezone first."
        )
    return instant
