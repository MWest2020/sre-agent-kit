"""Write a postmortem as Markdown and as plain HTML you can paste into a wiki (Confluence, Notion, Google Docs).

The structure comes from a template: the built-in neutral one, or your own JSON file with the same keys
(see FORMATS.md). Content that leaves the template is refused, so every postmortem has the same shape. Unknown
values stay "*to fill*"; never invent owners, dates or severities.

Optional "milestones" give derived times to detect, identify, mitigate and resolve. Optional "tracks" list every
hypothesis the team followed; each ruled-out track needs "sooner" (what would have ruled it out sooner), which
becomes a bullet under the lessons section.
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path

from . import EvidenceError, derive

TODO = "*to fill*"
DEFAULT_TEMPLATE = {
    "name": "default",
    "fields": ["Owner", "Incident", "Severity", "Services impacted", "Start (UTC)", "End (UTC)", "Review date", "Participants"],
    "sections": ["Background", "What happened", "Impact", "Detection", "Response", "Recovery", "Root cause",
                 "Contributing factors", "What went well", "What could be better", "Lessons learned"],
    "response_section": "Response",
    "lessons_section": "Lessons learned",
    "whys": [],
    "action_columns": ["Item", "Owner", "Due", "Link"],
}
VERDICTS = {"ruled_out": "ruled out", "confirmed": "confirmed", "open": "still open"}
TRACK_COLUMNS = ["Opened", "Closed", "Open for [derived]", "Hypothesis", "Verdict", "Decided by", "Evidence"]
UTC = "%Y-%m-%d %H:%M"


def load_template(path: str | None) -> dict:
    if not path:
        return DEFAULT_TEMPLATE
    try:
        tpl = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{path}: {exc}") from None
    for key in ("fields", "sections", "action_columns"):
        if not isinstance(tpl.get(key), list) or not tpl[key]:
            raise EvidenceError(f"template {path}: '{key}' must be a non-empty list")
    for key in ("response_section", "lessons_section"):
        if tpl.get(key) and tpl[key] not in tpl["sections"]:
            raise EvidenceError(f"template {path}: '{key}' must name one of its sections")
    tpl.setdefault("whys", [])
    return tpl


def _time(value, where):
    try:
        return datetime.strptime(str(value), UTC)
    except ValueError:
        raise EvidenceError(f"{where}: time {value!r} is not 'YYYY-MM-DD HH:MM'") from None


def check(c: dict, tpl: dict) -> None:
    for key in ("title", "summary", "fields", "timeline", "sections", "actions"):
        if key not in c:
            raise EvidenceError(f"content: missing {key!r}")
    if [row[0] for row in c["fields"]] != tpl["fields"]:
        raise EvidenceError(f"content: 'fields' must be exactly {tpl['fields']}, in that order")
    if [s for s, _ in c["sections"]] != tpl["sections"]:
        raise EvidenceError(f"content: 'sections' must be exactly {tpl['sections']}, in that order")
    if tpl["whys"] and [q for q, _ in c.get("whys", [])] != tpl["whys"]:
        raise EvidenceError(f"content: 'whys' must answer {tpl['whys']}, in that order")
    for row in c["timeline"]:
        if not isinstance(row, list) or len(row) != 3:
            raise EvidenceError("content: every timeline row is [time, who, what]")
    for row in c["actions"]:
        if not isinstance(row, list) or len(row) != len(tpl["action_columns"]):
            raise EvidenceError(f"content: every action row is {tpl['action_columns']}")
    stamps = {}
    for name, value in c.get("milestones", {}).items():
        if name not in derive.MARKS:
            raise EvidenceError(f"milestones: {name!r} is not one of {list(derive.MARKS)}")
        stamps[name] = _time(value, f"milestone {name}")
    if "start" in stamps and any(t < stamps["start"] for t in stamps.values()):
        raise EvidenceError("milestones: a milestone lies before start")
    for i, t in enumerate(c.get("tracks", []), 1):
        where = f"track {i}"
        if not isinstance(t, dict) or not t.get("v"):
            raise EvidenceError(f"{where}: needs the hypothesis in 'v'")
        if t.get("verdict") not in VERDICTS:
            raise EvidenceError(f"{where}: verdict must be one of {list(VERDICTS)}")
        opened = _time(t.get("opened"), where)
        if t.get("main") and t["verdict"] != "confirmed":
            raise EvidenceError(f"{where}: only a confirmed track can be the main cause")
        if t["verdict"] == "open":
            if t.get("closed"):
                raise EvidenceError(f"{where}: an open track has no 'closed'")
            continue
        for key in ("closed", "because", "evidence"):
            if not t.get(key):
                raise EvidenceError(f"{where}: a track {VERDICTS[t['verdict']]} needs {key!r}")
        if _time(t["closed"], where) <= opened:
            raise EvidenceError(f"{where}: closed is not after opened")
        if t["verdict"] == "ruled_out" and not t.get("sooner"):
            raise EvidenceError(f"{where}: a ruled-out track needs 'sooner': what would have ruled it out sooner")
    if sum(bool(t.get("main")) for t in c.get("tracks", [])) > 1:
        raise EvidenceError("tracks: at most one main cause")
    for section, images in c.get("images", {}).items():
        if section not in tpl["sections"]:
            raise EvidenceError(f"images: unknown section {section!r}")
        for image in images:
            if not re.fullmatch(r"[A-Za-z0-9._-]+\.(png|jpg|jpeg|svg)", image):
                raise EvidenceError(f"images: {image!r} must be a plain image file name")


def _tracks(c):
    return [{"verdict": t["verdict"], "opened": _time(t["opened"], ""), "closed": _time(t["closed"], "") if t.get("closed") else None,
             "main": bool(t.get("main"))} for t in c.get("tracks", [])]


def derived(c) -> list[list[str]]:
    at = {k: _time(v, k) for k, v in c.get("milestones", {}).items()}
    rows = derive.milestones(at) + derive.tracks(_tracks(c))
    return [[f"{k} [derived]", v, f"{a:{UTC}}", f"{b:{UTC}}"] for k, v, a, b in rows]


def track_rows(c) -> list[list[str]]:
    return [[t["opened"], t.get("closed") or "…",
             derive.span(_time(t["closed"], "") - _time(t["opened"], "")) if t.get("closed") else "",
             t["v"] + (" (main cause)" if t.get("main") else ""), VERDICTS[t["verdict"]], t.get("because", ""), t.get("evidence", "")]
            for t in c.get("tracks", [])]


def lessons(c) -> list[str]:
    return [f"Track ruled out after {derive.span(_time(t['closed'], '') - _time(t['opened'], ''))}: {t['v']}. "
            f"Would have been ruled out sooner with: {t['sooner']}" for t in c.get("tracks", []) if t["verdict"] == "ruled_out"]


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def markdown(c: dict, tpl: dict) -> str:
    out = [f"# {c['title']}", "", "| | |", "|---|---|"] + [f"| **{k}** | {_cell(v)} |" for k, v in c["fields"]]
    out += ["", "## Summary", "", c["summary"], "", "## Timeline", "", c.get("timeline_note", "All times UTC."), "",
            "| Time | Who | What |", "|---|---|---|"] + [f"| {_cell(a)} | {_cell(b)} | {_cell(d)} |" for a, b, d in c["timeline"]]
    for title, bullets in c["sections"]:
        extra = lessons(c) if title == tpl.get("lessons_section") else []
        out += ["", f"## {title}", ""] + [f"- {b}" for b in bullets + extra]
        out += [f"- Image: `{i}`" for i in c.get("images", {}).get(title, [])]
        if title == tpl.get("response_section"):
            if derived(c):
                out += ["", "| Measure | Value | From | To |", "|---|---|---|---|"] + ["| " + " | ".join(map(_cell, r)) + " |" for r in derived(c)]
            if c.get("tracks"):
                out += ["", "**Tracks followed**", "", "| " + " | ".join(TRACK_COLUMNS) + " |", "|" + "---|" * len(TRACK_COLUMNS)]
                out += ["| " + " | ".join(map(_cell, r)) + " |" for r in track_rows(c)]
    if tpl["whys"]:
        out += ["", "## 5 whys", "", "| Question | Answer |", "|---|---|"] + [f"| {_cell(q)} | {_cell(a)} |" for q, a in c["whys"]]
    out += ["", "## Action items", "", "| " + " | ".join(tpl["action_columns"]) + " |", "|" + "---|" * len(tpl["action_columns"])]
    out += ["| " + " | ".join(map(_cell, r)) + " |" for r in c["actions"]]
    if c.get("attachments"):
        out += ["", "## Attachments", ""] + [f"- {a}" for a in c["attachments"]]
    return "\n".join(out) + "\n"


def _h(text):
    s = html.escape(str(text))
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)


def _table(head, rows, first_bold=False):
    top = "" if head is None else "<tr>" + "".join(f"<th>{_h(x)}</th>" for x in head) + "</tr>"
    body = "".join("<tr>" + "".join(f"<th>{_h(x)}</th>" if first_bold and i == 0 else f"<td>{_h(x)}</td>" for i, x in enumerate(r)) + "</tr>"
                   for r in rows)
    return f"<table>{top}{body}</table>"


def page(c: dict, tpl: dict) -> str:
    parts = [f"<h1>{_h(c['title'])}</h1>", _table(None, c["fields"], True), "<h2>Summary</h2>", f"<p>{_h(c['summary'])}</p>",
             "<h2>Timeline</h2>", f"<p>{_h(c.get('timeline_note', 'All times UTC.'))}</p>", _table(["Time", "Who", "What"], c["timeline"])]
    for title, bullets in c["sections"]:
        extra = lessons(c) if title == tpl.get("lessons_section") else []
        parts += [f"<h2>{_h(title)}</h2>", "<ul>" + "".join(f"<li>{_h(b)}</li>" for b in bullets + extra) + "</ul>"]
        parts += [f"<p><strong>[Insert image {_h(i)} here]</strong></p>" for i in c.get("images", {}).get(title, [])]
        if title == tpl.get("response_section"):
            if derived(c):
                parts.append(_table(["Measure", "Value", "From", "To"], derived(c)))
            if c.get("tracks"):
                parts += ["<p><strong>Tracks followed</strong></p>", _table(TRACK_COLUMNS, track_rows(c))]
    if tpl["whys"]:
        parts += ["<h2>5 whys</h2>", _table(["Question", "Answer"], c["whys"])]
    parts += ["<h2>Action items</h2>", _table(tpl["action_columns"], c["actions"])]
    if c.get("attachments"):
        parts += ["<h2>Attachments</h2>", "<ul>" + "".join(f"<li>{_h(a)}</li>" for a in c["attachments"]) + "</ul>"]
    style = ("body{font:14px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px;color:#172b4d;background:#fff}"
             "table{border-collapse:collapse;width:100%;margin:8px 0 16px}th,td{border:1px solid #c1c7d0;padding:6px 8px;text-align:left;vertical-align:top}"
             "th{background:#f4f5f7}code{background:#f4f5f7;padding:0 3px}.howto{background:#deebff;border:1px solid #4c9aff;padding:8px 12px;border-radius:4px}")
    howto = ('<p class="howto">To copy into a wiki: select from the title to the end, copy, and paste into an empty page. Then drop each '
             'image where the page says "Insert image". This box is not part of the postmortem.</p>')
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{_h(c["title"])}</title><style>{style}</style></head>'
            f'<body>{howto}{"".join(parts)}</body></html>')


def write(content_path: str, out_dir: str, name: str | None = None, template: str | None = None) -> tuple[Path, Path]:
    try:
        c = json.loads(Path(content_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{content_path}: {exc}") from None
    tpl = load_template(template or c.get("template_file"))
    check(c, tpl)
    out, name = Path(out_dir), name or Path(content_path).stem
    out.mkdir(parents=True, exist_ok=True)
    md, page_path = out / f"{name}.md", out / f"{name}.html"
    md.write_text(markdown(c, tpl), encoding="utf-8")
    page_path.write_text(page(c, tpl), encoding="utf-8")
    return md, page_path


def skeleton(tpl: dict, title: str = TODO) -> dict:
    """An empty content file for a template, every value '*to fill*'."""
    return {"title": title, "fields": [[f, TODO] for f in tpl["fields"]], "summary": TODO, "timeline_note": "All times UTC.",
            "timeline": [], "sections": [[s, [TODO]] for s in tpl["sections"]],
            "whys": [[q, TODO] for q in tpl["whys"]], "actions": [], "milestones": {}, "tracks": []}
