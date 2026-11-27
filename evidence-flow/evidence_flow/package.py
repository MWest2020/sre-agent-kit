"""Bundle a postmortem's attachment into one zip with an index.html: reports, diagrams, data and evidence snapshots.

Markdown reports also get an HTML version, so everything opens in a browser. Snapshots are verified before the
zip is written; a changed snapshot stops the build.
"""
from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

from . import EvidenceError
from . import snapshot as snapshots

E = lambda v: html.escape(str(v), quote=True)
SECTIONS = (("postmortem", "1-postmortem", "Postmortem"), ("report", "2-reports", "Reports (full evidence)"),
            ("diagram", "3-diagrams", "Diagrams (click a block or line; every fact names its source)"),
            ("data", "4-data", "Data"), ("evidence", "5-evidence", "Evidence snapshots (results as they were, with SHA-256)"))
STYLE = (":root{--bg:#f7f8fa;--panel:#fff;--ink:#1d2530;--muted:#5b6675;--line:#d5dbe3;--accent:#2f7fb8}"
         "@media (prefers-color-scheme: dark){:root:not([data-theme=light]){--bg:#12161c;--panel:#1a2029;--ink:#e5e9ef;--muted:#9aa6b4;--line:#2c3440;--accent:#4a9bd6}}"
         "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif}"
         "main{max-width:900px;margin:0 auto;padding:28px 16px 48px}.sub{color:var(--muted)}.card{background:var(--panel);border:1px solid var(--line);"
         "border-radius:10px;padding:14px 16px;margin-bottom:14px}.card h2{font-size:16px;margin:0 0 8px}a{color:var(--accent)}li{margin:4px 0}")


def markdown_to_html(text: str) -> str:
    """A small Markdown subset (headings, lists, tables, code, bold) to a standalone page. Everything is escaped."""
    out, para, in_code, table, items = [], [], False, [], []

    def inline(s):
        s = E(s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)

    def flush():
        nonlocal para, table, items
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
        if table:
            rows = [r for r in table if not re.fullmatch(r"[\s|:-]+", r)]
            cells = lambda r: [c.strip() for c in r.strip().strip("|").split("|")]
            head, body = rows[0], rows[1:]
            out.append("<table><tr>" + "".join(f"<th>{inline(c)}</th>" for c in cells(head)) + "</tr>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in cells(r)) + "</tr>" for r in body) + "</table>")
        para, table, items = [], [], []

    title = ""
    for line in text.splitlines():
        if line.startswith("```"):
            flush()
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(E(line) + "\n")
            continue
        hm = re.match(r"^(#{1,6})\s+(.*)", line)
        if hm:
            flush()
            title = title or hm.group(2)
            out.append(f"<h{len(hm.group(1))}>{inline(hm.group(2))}</h{len(hm.group(1))}>")
        elif line.strip().startswith("|"):
            if para or items:
                flush()
            table.append(line)
        elif re.match(r"^\s*[-*]\s+", line):
            if para or table:
                flush()
            items.append(re.sub(r"^\s*[-*]\s+", "", line))
        elif not line.strip():
            flush()
        elif items and line.startswith("  "):
            items[-1] += " " + line.strip()
        else:
            para.append(line.strip())
    flush()
    if in_code:
        out.append("</pre>")
    style = "body{font:15px/1.55 -apple-system,Segoe UI,Roboto,sans-serif;max-width:960px;margin:24px auto;padding:0 16px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}pre{background:#f4f5f7;padding:8px;overflow:auto}"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{E(title or "Report")}</title><style>{style}</style></head><body>{"".join(out)}</body></html>')


def build(title: str, summary: str, files: dict[str, list[str]], out: str) -> Path:
    unknown = set(files) - {k for k, _, _ in SECTIONS}
    if unknown:
        raise EvidenceError(f"package: unknown sections {sorted(unknown)}")
    paths = [Path(f) for group in files.values() for f in group]
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise EvidenceError("package: not found: " + ", ".join(missing))
    names = [p.name for p in paths]
    if len(names) != len(set(names)):
        raise EvidenceError("package: two files have the same name; rename one")
    snaps = {Path(f): snapshots.load_verified(f) for f in files.get("evidence", [])}  # before the zip is written
    cards = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for key, folder, heading in SECTIONS:
            links = []
            for path in map(Path, files.get(key, [])):
                z.write(path, f"{folder}/{path.name}")
                if path.suffix == ".md" and key in ("postmortem", "report"):
                    page = path.with_suffix(".html").name
                    if page not in names:
                        z.writestr(f"{folder}/{page}", markdown_to_html(path.read_text(encoding="utf-8")))
                        links.append(f'<li><a href="{folder}/{E(page)}">{E(path.stem)}</a> (<a href="{folder}/{E(path.name)}">Markdown</a>)</li>')
                        continue
                if key == "evidence":
                    s = snaps[path]
                    window = s.get("window") or {}
                    when = f"{window.get('from', '')} – {window.get('to', '')} {window.get('tz', '')}".strip(" –")
                    links.append(f'<li><a href="{folder}/{E(path.name)}">{E(path.name)}</a>: {E(s.get("tool") or "result")}'
                                 + (f", {E(when)}" if when else "") + f', taken {E(s["taken_at_utc"])}, '
                                 f'SHA-256 <code>{E(s["sha256"][:12])}</code> (verified)</li>')
                    continue
                links.append(f'<li><a href="{folder}/{E(path.name)}">{E(path.name)}</a></li>')
            if links:
                cards.append(f'<div class="card"><h2>{E(heading)}</h2><ul>{"".join(links)}</ul></div>')
        index = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
                 f'<title>{E(title)}</title><style>{STYLE}</style></head><body><main><h1>{E(title)}</h1>'
                 '<p class="sub">Unzip, then open this index.html. Everything opens offline except external links.</p>'
                 + (f'<div class="card"><h2>In one paragraph</h2><p>{E(summary)}</p></div>' if summary else "")
                 + "".join(cards) + "</main></body></html>")
        z.writestr("index.html", index)
    return Path(out)
