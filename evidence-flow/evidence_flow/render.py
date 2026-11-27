"""Render a spec (diagram) and/or an overlay (incident) as one self-contained HTML page.

The page has no external scripts or fonts and opens offline. Click a block or a line for its facts and how we
know each one. A timeline (if the overlay has one) is static SVG plus tables and works without JavaScript.
"""
from __future__ import annotations

import html
import json
from datetime import timedelta
from pathlib import Path

from . import EvidenceError, derive, model as m

E = lambda value: html.escape(str(value), quote=True)
STATUS_TEXT = {"fail": "Goes wrong here", "warn": "Suspect / under pressure", "ok": "Checked: fine"}
BAR_COLOURS = {"fail": "var(--fail)", "warn": "var(--warn)", "ok": "var(--ok)", "lead": "var(--muted)", "fix": "var(--accent)"}
VERDICT_LOOK = {"ruled_out": ("var(--muted)", "✕", "ruled out"), "confirmed": ("var(--ok)", "✓", "confirmed"),
                "open": ("var(--warn)", "", "still open")}

CSS = """
:root{--bg:#f7f8fa;--panel:#fff;--ink:#1d2530;--muted:#5b6675;--line:#9aa6b4;--fail:#c8412f;--warn:#c98a00;--ok:#3b8a4f;--accent:#2f7fb8}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#12161c;--panel:#1a2029;--ink:#e5e9ef;--muted:#9aa6b4;--line:#5b6675;--fail:#ef6b57;--warn:#e3a92b;--ok:#5cb874;--accent:#4a9bd6}}
:root[data-theme="dark"]{--bg:#12161c;--panel:#1a2029;--ink:#e5e9ef;--muted:#9aa6b4;--line:#5b6675;--fail:#ef6b57;--warn:#e3a92b;--ok:#5cb874;--accent:#4a9bd6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1180px;margin:0 auto;padding:24px 16px 48px}h1{font-size:24px;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 20px}
.grid{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px}@media (max-width:900px){.grid{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid color-mix(in srgb,var(--line) 40%,transparent);border-radius:10px;padding:14px;margin-bottom:16px}
svg{width:100%;height:auto;display:block}
.node{cursor:pointer}.node rect{stroke-width:1.5;fill:color-mix(in srgb,var(--line) 12%,var(--panel));stroke:var(--line)}
.node text{fill:var(--ink);font-size:13px;text-anchor:middle;dominant-baseline:middle;pointer-events:none}.node .small{font-size:11px;fill:var(--muted)}
.node.s-fail rect{stroke:var(--fail);stroke-width:3.5}.node.s-warn rect{stroke:var(--warn);stroke-width:3;stroke-dasharray:7 4}.node.s-ok rect{stroke:var(--ok);stroke-width:2.5}
.node.sel rect,.edge.sel .line{filter:drop-shadow(0 0 3px var(--accent))}
.zone{fill:none;stroke:var(--line);stroke-dasharray:4 4}.zone-label{fill:var(--muted);font-size:12px}
.edge .line{fill:none;stroke:var(--line);stroke-width:2}.edge .hit{fill:none;stroke:transparent;stroke-width:16;cursor:pointer}
.edge text{fill:var(--muted);font-size:11px;text-anchor:middle;pointer-events:none}
.edge.s-fail .line{stroke:var(--fail);stroke-width:3.5}.edge.s-warn .line{stroke:var(--warn);stroke-width:3;stroke-dasharray:7 4}.edge.s-ok .line{stroke:var(--ok)}
#detail h2{font-size:17px;margin:0 0 6px}#detail dl{margin:0;display:grid;grid-template-columns:90px 1fr;gap:4px 10px}#detail dt{color:var(--muted)}#detail dd{margin:0}
.how{font-size:12px;color:var(--muted)}.how a,summary{color:var(--accent)}summary{cursor:pointer}
pre{white-space:pre-wrap;word-break:break-word;font-size:11px;background:color-mix(in srgb,var(--line) 15%,transparent);padding:8px;border-radius:6px;max-height:260px;overflow:auto}
.badge{display:inline-block;font-size:12px;padding:1px 8px;border-radius:10px;color:#fff;margin-bottom:8px}
.legend{display:flex;flex-wrap:wrap;gap:12px;margin-top:10px;color:var(--muted);font-size:13px}
.sw{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
h2{font-size:17px;margin:0 0 8px}ul{margin:0;padding-left:18px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:12px}
.tile{border:1px solid color-mix(in srgb,var(--line) 40%,transparent);border-radius:8px;padding:8px 10px}.tile .k,.tile .w{color:var(--muted);font-size:12px}.tile .v{font-size:20px;font-weight:600}
.lane-label{fill:var(--ink);font-size:12px}.hyp-label{fill:var(--ink);font-size:12px;font-style:italic}
.lane-row{fill:color-mix(in srgb,var(--line) 10%,transparent)}.hyp-row{fill:color-mix(in srgb,var(--accent) 6%,transparent)}
.grid-line{stroke:color-mix(in srgb,var(--line) 45%,transparent)}.tick{fill:var(--muted);font-size:11px;text-anchor:middle}
.event-line{stroke:var(--ink);stroke-dasharray:3 3;opacity:.6}.marker circle{fill:var(--panel);stroke:var(--ink);stroke-width:1.5}
.marker text{fill:var(--ink);font-size:10px;text-anchor:middle;dominant-baseline:central}.verdict{fill:var(--ink);font-size:12px;font-weight:700;dominant-baseline:central}
table{width:100%;border-collapse:collapse;margin-top:12px;font-size:13px}th,td{text-align:left;vertical-align:top;padding:6px 8px;border-top:1px solid color-mix(in srgb,var(--line) 35%,transparent)}
th{color:var(--muted);font-weight:600}.nw{white-space:nowrap}.scroll{overflow-x:auto}
"""

SCRIPT = """
const data = JSON.parse(document.getElementById("data").textContent);
const STATUS = {fail: ["var(--fail)", "Goes wrong here"], warn: ["var(--warn)", "Suspect / under pressure"], ok: ["var(--ok)", "Checked: fine"]};
const detail = document.getElementById("detail");
const make = (tag, props = {}, ...kids) => { const n = document.createElement(tag); Object.assign(n, props); n.append(...kids); return n; };
function how(name) {
  const s = data.sources[name], box = make("div", {className: "how"}, "How we know: ");
  if (s.url) box.append(make("a", {href: s.url, target: "_blank", rel: "noopener", textContent: s.title}));
  else if (s.file) box.append(make("a", {href: s.file, textContent: s.title}));
  else box.append(s.title);
  if (s.snapshot) box.append(make("div", {textContent: "Snapshot " + s.snapshot.file + ", taken " + s.snapshot.taken_at_utc + ", SHA-256 " + s.snapshot.sha256.slice(0, 12) + " (verified when rendered)"}));
  if (s.text) box.append(make("details", {}, make("summary", {textContent: "Query or command"}), make("pre", {textContent: s.text})));
  return box;
}
document.querySelectorAll(".item").forEach(g => {
  const item = data.items[g.dataset.id];
  const show = () => {
    document.querySelectorAll(".item.sel").forEach(x => x.classList.remove("sel"));
    g.classList.add("sel");
    detail.replaceChildren(make("h2", {textContent: item.heading}));
    if (item.status) { const b = make("span", {className: "badge", textContent: STATUS[item.status][1]}); b.style.background = STATUS[item.status][0]; detail.append(b); }
    const dl = make("dl");
    for (const f of item.facts) dl.append(make("dt", {textContent: f.k}), make("dd", {}, make("div", {textContent: f.v}), how(f.source)));
    if (!item.facts.length) dl.append(make("dt", {textContent: ""}), make("dd", {textContent: "No facts recorded yet."}));
    detail.append(dl);
  };
  g.addEventListener("click", show);
  g.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); show(); } });
});
"""


def _anchor(node, toward):
    """Where the line from the centre of `node` toward a point leaves the node's box."""
    cx, cy = node["x"] + node["w"] / 2, node["y"] + node["h"] / 2
    dx, dy = toward[0] - cx, toward[1] - cy
    if dx == 0 and dy == 0:
        return cx, cy
    t = min((node["w"] / 2) / abs(dx) if dx else float("inf"), (node["h"] / 2) / abs(dy) if dy else float("inf"))
    return round(cx + dx * t, 1), round(cy + dy * t, 1)


def _edge_points(edge, items):
    if edge["path"]:
        return [tuple(p) for p in edge["path"]]
    a, b = items[edge["from"]], items[edge["to"]]
    ca, cb = (a["x"] + a["w"] / 2, a["y"] + a["h"] / 2), (b["x"] + b["w"] / 2, b["y"] + b["h"] / 2)
    return [_anchor(a, cb), _anchor(b, ca)]


def diagram_svg(spec, marks):
    items = spec["items"]
    width = max([n["x"] + n["w"] for n in spec["nodes"]] + [z["x"] + z["w"] for z in spec["zones"]]) + 20
    height = max([n["y"] + n["h"] for n in spec["nodes"]] + [z["y"] + z["h"] for z in spec["zones"]]) + 20
    kind_css = "".join(f".k-{k} rect{{fill:color-mix(in srgb,{v['color']} 14%,var(--panel));stroke:{v['color']}}}"
                       for k, v in spec["kinds"].items())
    out = [f'<style>{kind_css}</style><svg viewBox="0 0 {width} {height}" role="img" aria-label="{E(spec["title"])}">'
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
           '<path d="M0,0 L10,5 L0,10 z" fill="var(--line)"/></marker></defs>']
    for z in spec["zones"]:
        out.append(f'<rect class="zone" x="{z["x"]}" y="{z["y"]}" width="{z["w"]}" height="{z["h"]}" rx="10"/>'
                   f'<text class="zone-label" x="{z["x"] + 8}" y="{z["y"] + 16}">{E(z["label"])}</text>')
    for e in spec["edges"]:
        pts = _edge_points(e, items)
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        (x1, y1), (x2, y2) = pts[(len(pts) - 1) // 2], pts[(len(pts) - 1) // 2 + 1]
        status = f" s-{marks[e['id']]}" if e["id"] in marks else ""
        out.append(f'<g class="item edge{status}" data-id="{E(e["id"])}" tabindex="0" role="button" aria-label="{E(e["heading"])}">'
                   f'<path class="line" d="{d}" marker-end="url(#arr)"/><path class="hit" d="{d}"/>'
                   + (f'<text x="{(x1 + x2) / 2}" y="{(y1 + y2) / 2 - 6}">{E(e["label"])}</text>' if e["label"] else "") + "</g>")
    for n in spec["nodes"]:
        cx, cy = n["x"] + n["w"] / 2, n["y"] + n["h"] / 2
        cls = f" k-{n['kind']}" if n["kind"] else ""
        status = f" s-{marks[n['id']]}" if n["id"] in marks else ""
        label = (f'<text x="{cx}" y="{cy - 9}">{E(n["label"])}</text><text class="small" x="{cx}" y="{cy + 10}">{E(n["sub"])}</text>'
                 if n["sub"] else f'<text x="{cx}" y="{cy}">{E(n["label"])}</text>')
        out.append(f'<g class="item node{cls}{status}" data-id="{E(n["id"])}" tabindex="0" role="button" aria-label="{E(n["label"])}">'
                   f'<rect x="{n["x"]}" y="{n["y"]}" width="{n["w"]}" height="{n["h"]}" rx="8"/>{label}</g>')
    out.append("</svg>")
    legend = [f'<span><span class="sw" style="background:{v["color"]}"></span>{E(v["label"])}</span>' for v in spec["kinds"].values()]
    legend += [f'<span><span class="sw" style="background:var(--{s})"></span>{E(STATUS_TEXT[s])}</span>'
               for s in m.STATUSES if s in marks.values()]
    return "".join(out) + f'<div class="legend">{"".join(legend)}</div>'


def how_html(name, sources):
    s = sources[name]
    if s.get("url"):
        head = f'<a href="{E(s["url"])}" target="_blank" rel="noopener">{E(s["title"])}</a>'
    elif s.get("file"):
        head = f'<a href="{E(s["file"])}">{E(s["title"])}</a>'
    else:
        head = E(s["title"])
    snap = s.get("snapshot")
    if snap:
        head += f' <span class="nw">(snapshot, SHA-256 <code>{E(snap["sha256"][:12])}</code>)</span>'
    if s.get("text"):
        head += f'<details><summary>Query or command</summary><pre>{E(s["text"])}</pre></details>'
    return f'<span class="how">{head}</span>'


def timeline_html(tl, sources):
    w0, w1 = tl["w0"], tl["w1"]
    width, label_w, right, top, row_h, marker_row = 1100, 190, 24, 26, 30, 22
    plot, total = width - label_w - right, (w1 - w0).total_seconds()
    x = lambda t: round(label_w + plot * (t - w0).total_seconds() / total, 1)
    fmt = lambda t: f"{t:%H:%M}" if w0.date() == w1.date() else f"{t:%d %b %H:%M}"
    lanes, hyps = tl["lanes"], tl["hypotheses"]
    rows_h = row_h * (len(lanes) + len(hyps))

    rows_last, placed = [], []
    for n, ev in enumerate(tl["events"], 1):
        ex = x(ev["t"])
        row = next((r for r, last in enumerate(rows_last) if ex - last >= 20), None)
        if row is None:
            row = len(rows_last) if len(rows_last) < 3 else min(range(3), key=lambda r: rows_last[r])
            if row == len(rows_last):
                rows_last.append(ex)
        rows_last[row] = ex
        placed.append((n, ev, ex, row))
    height = top + rows_h + 12 + marker_row * max(1, len(rows_last)) + 6

    step = next(s for s in (15, 30, 60, 120, 240, 720, 1440) if total / 60 / s <= 24)
    first = w0 + timedelta(minutes=(-(w0.hour * 60 + w0.minute)) % step)
    ticks = []
    while first <= w1:
        ticks.append(first)
        first += timedelta(minutes=step)
    every = max(1, -(-44 // max(1, int(plot / max(1, len(ticks))))))

    out = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Timeline">']
    for i, lane in enumerate(lanes):
        y = top + i * row_h
        if i % 2 == 0:
            out.append(f'<rect class="lane-row" x="{label_w}" y="{y}" width="{plot}" height="{row_h}"/>')
        out.append(f'<text class="lane-label" x="8" y="{y + row_h / 2 + 4}"><title>{E(lane["id"])}</title>{E(lane["label"][:26])}</text>')
    for j, h in enumerate(hyps):
        y = top + (len(lanes) + j) * row_h
        name = f"H{j + 1} {h['v']}"
        colour, sign, word = VERDICT_LOOK[h["verdict"]]
        end = h["closed"] or w1
        when = f'{fmt(h["opened"])}–{fmt(h["closed"]) if h["closed"] else "…"}'
        out.append(f'<rect class="hyp-row" x="{label_w}" y="{y}" width="{plot}" height="{row_h}"/>'
                   f'<text class="hyp-label" x="8" y="{y + row_h / 2 + 4}"><title>{E(name)}</title>'
                   f'{E(name if len(name) <= 26 else name[:25] + chr(8230))}</text>'
                   f'<rect x="{x(h["opened"])}" y="{y + 9}" width="{max(2, round(x(end) - x(h["opened"]), 1))}" height="{row_h - 18}" rx="3" fill="{colour}">'
                   f'<title>H{j + 1} {E(when)} {E(word)}: {E(h["v"])}{(" — " + E(h["because"])) if h["because"] else ""}</title></rect>'
                   + (f'<text class="verdict" x="{x(end) + 4}" y="{y + row_h / 2}">{sign}</text>' if sign else ""))
    for i, tick in enumerate(ticks):
        tx = x(tick)
        out.append(f'<line class="grid-line" x1="{tx}" y1="{top}" x2="{tx}" y2="{top + rows_h}"/>')
        if i % every == 0:
            label = f"{tick:%d %b}" if (tick.hour, tick.minute) == (0, 0) and w0.date() != w1.date() else f"{tick:%H:%M}"
            out.append(f'<text class="tick" x="{tx}" y="{top - 8}">{E(label)}</text>')
    lane_index = {lane["id"]: i for i, lane in enumerate(lanes)}
    for b in tl["bars"]:
        y = top + lane_index[b["lane"]] * row_h + 6
        out.append(f'<rect x="{x(b["start"])}" y="{y}" width="{max(2, round(x(b["end"]) - x(b["start"]), 1))}" height="{row_h - 12}" rx="3" '
                   f'fill="{BAR_COLOURS[b["status"]]}"><title>{E(fmt(b["start"]))}–{E(fmt(b["end"]))} {E(b["status"])}: {E(b["v"])}</title></rect>')
    for n, ev, ex, row in placed:
        my = top + rows_h + 12 + row * marker_row + 9
        out.append(f'<line class="event-line" x1="{ex}" y1="{top}" x2="{ex}" y2="{my - 9}"/><g class="marker">'
                   f'<title>{n}. {E(fmt(ev["t"]))} {E(ev["v"])}</title><circle cx="{ex}" cy="{my}" r="9"/><text x="{ex}" y="{my}">{n}</text></g>')
    out.append("</svg>")

    at = {mark: ev["t"] for ev in tl["events"] for mark in ev["marks"]}
    tiles = "".join(f'<div class="tile"><div class="k">{E(k)} [derived]</div><div class="v">{E(v)}</div>'
                    f'<div class="w">{E(fmt(a))} → {E(fmt(b))}</div></div>'
                    for k, v, a, b in derive.milestones(at) + derive.tracks(hyps))
    ev_rows = "".join(f'<tr><td>{n}</td><td class="nw">{E(fmt(ev["t"]))}</td><td>{E(ev["v"])}'
                      + (f' <span class="how">({E(", ".join(ev["marks"]))})</span>' if ev["marks"] else "")
                      + f'</td><td>{how_html(ev["source"], sources)}</td></tr>' for n, ev, _, _ in placed)
    labels = {lane["id"]: lane["label"] for lane in lanes}
    bar_rows = "".join(f'<tr><td>{E(labels[b["lane"]])}</td><td class="nw">{E(fmt(b["start"]))}–{E(fmt(b["end"]))}</td>'
                       f'<td class="nw"><span class="sw" style="background:{BAR_COLOURS[b["status"]]}"></span>{E(b["status"])}</td>'
                       f'<td>{E(b["v"])}</td><td>{how_html(b["source"], sources)}</td></tr>' for b in tl["bars"])
    hyp_rows = "".join(
        f'<tr><td>H{j}</td><td>{E(h["v"])}{" <strong>(main cause)</strong>" if h["main"] else ""}</td>'
        f'<td class="nw">{E(fmt(h["opened"]))}–{E(fmt(h["closed"])) if h["closed"] else "…"}</td>'
        f'<td class="nw">{E(derive.span(h["closed"] - h["opened"])) if h["closed"] else ""}</td>'
        f'<td class="nw"><span class="sw" style="background:{VERDICT_LOOK[h["verdict"]][0]}"></span>{VERDICT_LOOK[h["verdict"]][2]}</td>'
        f'<td>{E(h["because"])}</td><td>{how_html(h["source"], sources) if h["source"] else "<span class=how>no evidence yet</span>"}</td></tr>'
        for j, h in enumerate(hyps, 1))
    table = lambda head, body: (f'<div class="scroll"><table><thead><tr>{"".join(f"<th>{c}</th>" for c in head)}</tr></thead>'
                                f'<tbody>{body}</tbody></table></div>') if body else ""
    return (f'<div class="card"><h2>Timeline</h2><p class="how">Times in {E(tl["tz"])}</p>'
            + (f'<div class="tiles">{tiles}</div>' if tiles else "") + "".join(out)
            + table(["#", "Time", "What happened", "How we know"], ev_rows)
            + table(["Lane", "When", "Status", "What", "How we know"], bar_rows)
            + table(["#", "Hypothesis", "Open", "For [derived]", "Verdict", "Decided by", "How we know"], hyp_rows) + "</div>")


def page(spec: dict | None, overlay: dict | None) -> str:
    """spec and overlay are checked models (model.check_spec / model.check_overlay); either may be None, not both."""
    if spec is None and overlay is None:
        raise EvidenceError("give a spec, an overlay, or both")
    marks = overlay["marks"] if overlay else {}
    sources = overlay["sources"] if overlay else spec["sources"]
    title = overlay["title"] if overlay else spec["title"]
    subtitle = overlay["subtitle"] if overlay else spec["subtitle"]
    findings = (overlay["findings"] if overlay and overlay["findings"] else (spec["findings"] if spec else []))
    body = [f'<h1>{E(title)}</h1><p class="sub">{E(subtitle)}</p>']
    data = {"sources": sources, "items": {}}
    if spec:
        notes = overlay["notes"] if overlay else {}
        for item_id, item in spec["items"].items():
            data["items"][item_id] = {"heading": item["heading"], "status": marks.get(item_id),
                                      "facts": notes.get(item_id, []) + item["facts"]}
        body.append(f'<div class="grid"><div class="card">{diagram_svg(spec, marks)}</div>'
                    '<div class="card" id="detail" aria-live="polite"><h2>Click a block or a line</h2><p>Blocks are components, '
                    'lines are flows. Each shows its facts and how we know them. Coloured items are marked for this incident.</p></div></div>')
    if overlay and overlay["timeline"]:
        body.append(timeline_html(overlay["timeline"], sources))
    if findings:
        body.append('<div class="card"><h2>What the evidence says</h2><ul>' + "".join(f"<li>{E(f)}</li>" for f in findings) + "</ul></div>")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{E(title)}</title><style>{CSS}</style></head><body><main>{"".join(body)}</main>'
            f'<script id="data" type="application/json">{payload}</script><script>{SCRIPT}</script></body></html>')


def render_files(spec_path: str | None, overlay_path: str | None, out: str) -> Path:
    """Check and render. Relative source files and snapshots resolve next to the file that names them."""
    spec = overlay = None
    if spec_path:
        spec = m.check_spec(m.load_json(spec_path), Path(spec_path).resolve().parent)
    if overlay_path:
        raw = m.load_json(overlay_path)
        if spec_path and raw.get("spec") and raw["spec"] != Path(spec_path).name:
            raise EvidenceError(f"{overlay_path} is for spec {raw['spec']!r}, not {Path(spec_path).name!r}")
        overlay = m.check_overlay(raw, spec, Path(overlay_path).resolve().parent)
    Path(out).write_text(page(spec, overlay), encoding="utf-8")
    return Path(out)
