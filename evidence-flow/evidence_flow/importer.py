"""Import an existing postmortem or investigation written in Markdown (yours or a third party's).

It reads the headings and the first table under a heading that contains "timeline". It writes:
- an overlay with that timeline as events, each sourced to the document itself, ready to render;
- optionally a postmortem content file in a template, with the sections whose headings match.

It never guesses: a row whose time it cannot read is reported and left out, headings that match no template
section are reported, and hypotheses are not invented (add them by hand with their times and evidence).
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import EvidenceError
from .postmortem import skeleton

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
CLOCK = re.compile(r"^(\d{1,2}):(\d{2})")
ISO = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})")


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


def parse(text: str) -> dict:
    """{'title', 'sections': [(heading, [lines])], 'timeline': (heading, header, rows) or None}."""
    title, sections, current = "", [], None
    for line in text.splitlines():
        hm = HEADING.match(line)
        if hm:
            if len(hm.group(1)) == 1 and not title:
                title = hm.group(2)
                current = None
                continue
            current = (hm.group(2), [])
            sections.append(current)
        elif current is not None:
            current[1].append(line)
    timeline = None
    for heading, lines in sections:
        if "timeline" not in heading.lower() and "tijdlijn" not in heading.lower():
            continue
        rows = [l for l in lines if l.strip().startswith("|")]
        if len(rows) >= 3 and re.fullmatch(r"[\s|:-]+", rows[1]):
            timeline = (heading, _cells(rows[0]), [_cells(r) for r in rows[2:]])
            break
    return {"title": title, "sections": sections, "timeline": timeline}


def _column(header, words, default):
    for i, name in enumerate(header):
        if any(w in name.lower() for w in words):
            return i
    return default


def _strip_md(text: str) -> str:
    return re.sub(r"[*_`]", "", text).replace("\\|", "|").strip()


def timeline_events(parsed: dict, date: str | None) -> tuple[list[dict], list[str]]:
    """Rows to events with full times. HH:MM needs --date; a jump back of more than 6 h is read as the next day."""
    if not parsed["timeline"]:
        return [], ["no table found under a heading with 'timeline'"]
    _, header, rows = parsed["timeline"]
    t_col = _column(header, ("time", "when", "tijd", "date"), 0)
    w_col = _column(header, ("who", "actor", "owner", "wie"), None)
    d_col = _column(header, ("description", "what", "event", "wat", "omschrijving"), len(header) - 1)
    day = datetime.strptime(date, "%Y-%m-%d") if date else None
    events, problems, last = [], [], None
    for row in rows:
        if len(row) <= max(t_col, d_col):
            problems.append(f"skipped (too few cells): {' | '.join(row)}")
            continue
        raw = _strip_md(row[t_col])
        approx = raw.startswith(("~", "≈", "ca.", "approx"))
        raw = re.sub(r"^(~|≈|ca\.|approx\.?)\s*", "", raw)
        iso, clock = ISO.match(raw), CLOCK.match(raw)
        if iso:
            t = datetime.strptime(f"{iso.group(1)} {iso.group(2)}:{iso.group(3)}", "%Y-%m-%d %H:%M")
        elif clock and day:
            t = day.replace(hour=int(clock.group(1)), minute=int(clock.group(2)))
            while last and t < last - timedelta(hours=6):
                t += timedelta(days=1)
        else:
            problems.append(f"skipped (time not readable{'' if day else '; pass --date for HH:MM times'}): {raw!r}")
            continue
        last = t
        text = _strip_md(row[d_col])
        if w_col is not None and w_col < len(row) and _strip_md(row[w_col]):
            text = f"{_strip_md(row[w_col])}: {text}"
        if approx:
            text += " (time approximate in the document)"
        events.append({"t": t.strftime("%Y-%m-%dT%H:%M"), "v": text or "(no description)", "source": "document"})
    return events, problems


def to_overlay(markdown_path: str, tz: str, date: str | None = None, out: str | None = None) -> tuple[dict, list[str]]:
    """`out` is where the overlay will be written, so the document is referenced relative to it."""
    path = Path(markdown_path)
    rel = os.path.relpath(path.resolve(), Path(out).resolve().parent) if out else path.name
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise EvidenceError(f"{path}: {exc}") from None
    parsed = parse(text)
    events, problems = timeline_events(parsed, date)
    overlay = {"title": parsed["title"] or path.stem, "subtitle": f"Imported from {path.name}. Times as written in the document ({tz}).",
               "sources": {"document": {"title": path.name, "file": rel}}, "findings": []}
    if len(events) >= 2:
        times = sorted(e["t"] for e in events)
        overlay["timeline"] = {"tz": tz, "window": [times[0], times[-1]], "lanes": [], "events": events, "hypotheses": []}
    elif events:
        problems.append("only one timeline row could be read; a timeline needs a window, so none was written")
    return overlay, problems


def to_content(markdown_path: str, tpl: dict) -> tuple[dict, list[str]]:
    """A postmortem content file: matching sections filled, the rest '*to fill*', unmatched headings reported."""
    parsed = parse(Path(markdown_path).read_text(encoding="utf-8"))
    content = skeleton(tpl, parsed["title"] or Path(markdown_path).stem)
    wanted = {s.lower(): i for i, s in enumerate(tpl["sections"])}
    problems = []
    for heading, lines in parsed["sections"]:
        key = heading.lower()
        if parsed["timeline"] and heading == parsed["timeline"][0]:
            content["timeline"] = [[r[0], "", r[-1]] if len(r) < 3 else [r[0], r[1], r[-1]] for r in parsed["timeline"][2]]
            continue
        if key in ("summary", "samenvatting"):
            content["summary"] = " ".join(l.strip() for l in lines if l.strip()) or content["summary"]
            continue
        if key not in wanted:
            problems.append(f"heading not in the template, not imported: {heading!r}")
            continue
        bullets = [re.sub(r"^\s*([-*+]|\d+\.)\s+", "", l).strip() for l in lines if l.strip() and not l.strip().startswith("|")]
        if bullets:
            content["sections"][wanted[key]][1] = bullets
    return content, problems
