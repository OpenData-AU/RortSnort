"""Seat margins and the start of each uninterrupted run of marginal results."""
from __future__ import annotations

MARGINAL_MARGIN = 6


def result_history(polls):
    """Annotate one division's results in polling-date order."""
    start = previous = None
    for index, row in enumerate(polls):
        poll = dict(row)
        votes = poll["winner_votes"]
        total = votes + poll["runner_up_votes"]
        margin = 100 * votes / total - 50
        if 100 * votes < (50 + MARGINAL_MARGIN) * total:
            status = "Marginal"
        elif 100 * votes <= 60 * total:
            status = "Fairly safe"
        else:
            status = "Safe"

        if status == "Marginal":
            kind = "general election" if poll["event_kind"] == "general" else poll["event_kind"]
            if start is None:
                start = poll["poll_date"], kind, index == 0
            start_date, start_kind, first_available = start
            origin = "First recorded as marginal at" if first_available else "Marginal since"
            tooltip = (f"TCP margin {margin:.2f} percentage points at the {poll['poll_date']} {kind}. "
                       f"{origin} the {start_date} {start_kind}.")
        else:
            start = None
            tooltip = None
        poll.update(margin=margin, status=status, marginal_detail=tooltip,
                    prior_margin=previous["margin"] if previous else None,
                    prior_status=previous["status"] if previous else None,
                    prior_marginal_detail=previous["marginal_detail"] if previous else None)
        yield poll
        previous = poll
