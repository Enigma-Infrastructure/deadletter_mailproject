"""Duplication: what makes two submissions the same act (D64).

The ruling was **three phases**, and they are three different kinds of answer, which is why they live
in three different places:

1. **Identity** — the same Discord message is the same act. **Refused**, in the submission service,
   because no amount of re-submission makes one message into two pieces of evidence.
2. **Similarity** — a percentage. **Reported, never enforced**, and computed here: a machine that
   cannot tell a paraphrase from a repetition does not get to refuse one. It is also what sees the
   duplicates phase 1 deliberately lets through, a **re-filed rejected row** above all — the row reads
   100% against the very row that was refused, so the Storyteller is looking at it rather than at a
   wall.
3. **Verdict** — a Storyteller's ruling, with a reason. It needs no machinery of its own, because a
   refusal already frees the retry: a denial whose reason is *duplicate* is the whole mechanism.

**A bare paste has no identity, and that is the user's own rule.** Recorded when D62 was first
described as a slice: what makes two evidences the same is *"`message_id` for a link, **nothing** for
a paste"*. So phase 1 can only ever refuse something that resolves to a message; two identical pastes
are two submissions as far as identity is concerned, and it is the percentage and the Storyteller that
notice them.

**Why the percentage is computed and never stored.** It reads the *captured text*, which is immutable
by design — D31's whole point is that a deleted message cannot unscore a row — so recomputing it
cannot disagree with itself, and a number that can only ever come out the same is not worth a column.
That is the opposite of D59's `window_ends_at`, which is stored **because** it is a fact about a moving
frontier. The test to apply is whether the second reading could differ from the first.
"""
from __future__ import annotations

import difflib
import re

from spacemarches.models import HexTileSubmission

# The kinds duplication is about: the ones that carry evidence. A chart carries content and a claimed
# tier, and two people charting one node the same way is not a duplicated *act* — it is the same
# judgement, which is what `HexSubmissionRating` exists for.
EVIDENCE_KINDS = (HexTileSubmission.KIND_EVIDENCE, HexTileSubmission.KIND_SUGGESTION)

_WHITESPACE = re.compile(r"\s+")
_NOT_WORD = re.compile(r"[^\w\s]+", re.UNICODE)


def identity_of(*, message_id: str = "", link: str = "") -> str | None:
    """The key that makes two submissions the *same act*, or `None` when nothing does.

    A parsed message is the strongest identity there is: the same message id means the same message,
    whoever filed it and whenever. A link that did not parse to a message id falls back to the link
    itself, normalised — weaker, since two links can point at one message, but a link filed twice is
    at least filed twice. **A paste gets `None`**, deliberately and by ruling.
    """
    if message_id:
        return "message:" + str(message_id)
    raw = (link or "").strip()
    if raw:
        return "link:" + raw.rstrip("/").lower()
    return None


def normalise(text: str) -> str:
    """Text as the comparison sees it: case folded, punctuation dropped, whitespace collapsed.

    Punctuation goes because a quote reposted with different markdown is the same words, and case goes
    for the same reason. What is left is the words, which is what a reader would compare them by.
    """
    lowered = (text or "").casefold()
    return _WHITESPACE.sub(" ", _NOT_WORD.sub(" ", lowered)).strip()


def similarity_percent(a: str, b: str, *, a_link: str = "", b_link: str = "") -> int:
    """How alike two pieces of evidence are, 0-100, as an **advisory** number.

    `difflib`'s ratio over the normalised text: in the standard library, deterministic, and with no
    parameters to tune — which matters, because a tuned number is a policy nobody wrote down.

    **Its limits are real and belong in the open.** It compares character runs, so a long quote that
    *contains* a short one scores well below 100, and a paraphrase scores below a quotation however
    exactly it says the same thing. That is precisely why the number is only ever reported.

    When neither side carries text, the links decide: an identical link is 100 — one message, two
    filers — and two different links are 0, because there is nothing else to read. The link comparison
    is the *same* identity the refusal uses, so the two phases cannot disagree about what one message
    is.
    """
    left, right = normalise(a), normalise(b)
    if not left or not right:
        if a_link and b_link:
            return 100 if identity_of(link=a_link) == identity_of(link=b_link) else 0
        return 0
    return round(100 * difflib.SequenceMatcher(None, left, right).ratio())


def same_act(tile, participant, *, message_id: str = "", link: str = ""):
    """This participant's own earlier submission of the **same** act on this node, or `None`.

    **A rejected row does not count, and I first wrote this the other way round.** The argument for
    counting refused rows was that the message is still that message however the ruling went — and two
    pre-existing pins said otherwise the moment the check ran against the whole suite:
    `test_a_rejected_evidence_row_may_be_submitted_again` and
    `test_a_rejected_suggestion_may_be_made_again`. They were right, for a reason the argument missed:
    **a rejection asks for the evidence again, done properly.** A Storyteller who refuses a bare link
    because the words were never archived is not saying "never file this message", he is saying "file
    it with the words" — and that retry is the *same* message. Refusing it would have made the most
    common recovery in the whole rail impossible, which is the opposite of what a rejection is for.

    So the exclusion is `_live_submission`'s, deliberately the same one: the two rules differ in
    **scope** — live rows of one kind, versus any unrefused evidence row — and agree about what a
    refusal means. What notices a re-filed duplicate is the percentage (phase 2), which is what a
    refusal *should* leave behind: a fact a person can read rather than a wall.

    Scoped to this **participant** and this **node**: another member citing the same message is a
    different act on their own mark, and a Storyteller reviews that through the percentage instead
    (phase 2), where a human reads it rather than a check.
    """
    key = identity_of(message_id=message_id, link=link)
    if key is None:
        return None
    rows = HexTileSubmission.objects.filter(
        tile=tile, participant=participant, kind__in=EVIDENCE_KINDS
    ).exclude(state=HexTileSubmission.STATE_REJECTED)
    for row in rows:
        if identity_of(message_id=row.message_id, link=row.link) == key:
            return row
    return None


def nearest(tile, submission, *, rows=None):
    """The closest other evidence on this node and how close, or `None` when nothing is close.

    Scoped to the **node**, because that is the unit a Storyteller reviews: two people documenting one
    node is exactly where a duplicated proof matters, and the same message on two different nodes is a
    different question — each node's evidence stands on its own.

    `rows` is the caller's already-fetched list of this node's evidence-bearing submissions, so a rail
    of twenty rows does not cost twenty queries. Passing nothing reads them, which is what the
    single-row response wants.
    """
    if rows is None:
        rows = list(
            HexTileSubmission.objects.filter(tile=tile, kind__in=EVIDENCE_KINDS)
            .select_related("participant")
            .exclude(pk=submission.pk)
        )
    best_row, best_percent = None, 0
    for row in rows:
        if row.pk == submission.pk or row.tile_id != submission.tile_id:
            continue
        percent = similarity_percent(
            submission.captured_text,
            row.captured_text,
            a_link=submission.link,
            b_link=row.link,
        )
        if percent > best_percent:
            best_row, best_percent = row, percent
    if best_row is None:
        return None
    return {
        "percent": best_percent,
        "of": {
            "id": best_row.id,
            "by": best_row.participant.display_name,
            "same_author": best_row.participant_id == submission.participant_id,
            "link": best_row.link,
        },
    }
