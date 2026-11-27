"""Durations derived from marked moments and hypotheses. Nothing here is estimated or typed in by hand."""
from __future__ import annotations

from datetime import datetime, timedelta

MARKS = ("start", "detect", "identify", "mitigate", "resolve")


def span(delta: timedelta) -> str:
    minutes = int(delta.total_seconds() // 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min"


def milestones(at: dict[str, datetime]) -> list[tuple[str, str, datetime, datetime]]:
    """Time from 'start' to each later milestone that exists."""
    if "start" not in at:
        return []
    return [(f"Time to {m}", span(at[m] - at["start"]), at["start"], at[m]) for m in MARKS[1:] if m in at]


def tracks(hypotheses: list[dict]) -> list[tuple[str, str, datetime, datetime]]:
    """Time on tracks ruled out (overlaps counted once) and from the first track to the (main) cause.

    Each hypothesis is {'verdict', 'opened', 'closed', 'main'} with datetimes. This is elapsed time: it includes
    any stretch in which nobody worked on the incident. Say so where that matters.
    """
    out = []
    spans = sorted((h["opened"], h["closed"]) for h in hypotheses if h["verdict"] == "ruled_out")
    if spans:
        total, (a0, a1) = timedelta(), spans[0]
        for b0, b1 in spans[1:]:
            if b0 > a1:
                total, a0, a1 = total + (a1 - a0), b0, b1
            else:
                a1 = max(a1, b1)
        total += a1 - a0
        out.append(("Time on tracks ruled out", span(total), spans[0][0], max(b for _, b in spans)))
    main = [h["closed"] for h in hypotheses if h.get("main")]
    confirmed = main or sorted(h["closed"] for h in hypotheses if h["verdict"] == "confirmed")
    if confirmed:
        first = min(h["opened"] for h in hypotheses)
        label = "First track to main cause" if main else "First track to confirmed cause"
        out.append((label, span(min(confirmed) - first), first, min(confirmed)))
    return out
