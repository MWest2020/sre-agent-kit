"""Load and check specs (the diagram) and overlays (one incident or moment). Every rule failure is an EvidenceError.

The rules that make the output trustworthy:
- every fact, bar, event and closed hypothesis names a source that is defined;
- colours (fail / warn / ok) are set per incident, never in the spec;
- findings start with a label: [proven], [derived], [hypothesis], [assumption] or [open];
- durations are derived from marked moments, never typed in.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from . import EvidenceError
from . import snapshot as snapshots

NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
STATUSES = ("fail", "warn", "ok")
RESPONSE = "response"
RESPONSE_STATUSES = ("lead", "fix")
MARKS = ("start", "detect", "identify", "mitigate", "resolve")
VERDICTS = ("ruled_out", "confirmed", "open")
LABELS = ("[proven]", "[derived]", "[hypothesis]", "[assumption]", "[open]")


def load_json(path: str | Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{path}: {exc}") from None
    if not isinstance(data, dict):
        raise EvidenceError(f"{path}: must hold a JSON object")
    return data


def parse_time(value, where: str) -> datetime:
    if not isinstance(value, str) or not TIME.fullmatch(value):
        raise EvidenceError(f"{where}: time {value!r} is not YYYY-MM-DDTHH:MM")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise EvidenceError(f"{where}: {value!r} is not a valid date and time") from None


def check_sources(raw, base: Path, where: str) -> dict:
    """Named sources: each has a title and at least one of url, text (a query), file, snapshot."""
    if not isinstance(raw, dict):
        raise EvidenceError(f"{where}: 'sources' must be an object")
    out = {}
    for name, s in raw.items():
        w = f"{where} source {name!r}"
        if not NAME.fullmatch(name):
            raise EvidenceError(f"{w}: use letters, digits, '.', '_' or '-'")
        if not isinstance(s, dict) or not s.get("title"):
            raise EvidenceError(f"{w}: needs a 'title'")
        src = {"title": str(s["title"])}
        if "url" in s:
            if not re.match(r"^https?://", str(s["url"])):
                raise EvidenceError(f"{w}: url must start with http:// or https://")
            src["url"] = str(s["url"])
        if "text" in s:
            src["text"] = str(s["text"])
        if "file" in s:
            if not (base / s["file"]).is_file():
                raise EvidenceError(f"{w}: file {s['file']!r} not found next to the input")
            src["file"] = str(s["file"])
        if "snapshot" in s:
            snap = snapshots.load_verified(base / s["snapshot"])
            src["snapshot"] = {"file": str(s["snapshot"]), "sha256": snap["sha256"], "taken_at_utc": snap["taken_at_utc"],
                               "tool": snap.get("tool", ""), "window": snap.get("window")}
            src.setdefault("text", snap["source"])
        if len(src) == 1:
            raise EvidenceError(f"{w}: needs at least one of url, text, file, snapshot")
        out[name] = src
    return out


def check_fact(raw, sources: dict, where: str, default_k: str = "") -> dict:
    if not isinstance(raw, dict) or not raw.get("v"):
        raise EvidenceError(f"{where}: a fact is {{'v': ..., 'source': ...}}")
    if raw.get("source") not in sources:
        known = ", ".join(sorted(sources)) or "none defined"
        raise EvidenceError(f"{where}: source {raw.get('source')!r} is not defined (known: {known})")
    return {"k": str(raw.get("k", default_k)), "v": str(raw["v"]), "source": raw["source"]}


def _number(item, key, where):
    if not isinstance(item.get(key), (int, float)):
        raise EvidenceError(f"{where}: '{key}' must be a number")
    return item[key]


def check_spec(spec: dict, base: Path) -> dict:
    """The diagram: kinds (colours per kind of component), nodes, edges, zones and sources."""
    if not spec.get("title"):
        raise EvidenceError("spec: needs a 'title'")
    sources = check_sources(spec.get("sources", {}), base, "spec")
    kinds = {}
    for name, kind in spec.get("kinds", {}).items():
        if not NAME.fullmatch(name) or not isinstance(kind, dict) or not COLOR.fullmatch(str(kind.get("color", ""))):
            raise EvidenceError(f"spec kind {name!r}: needs a name of letters/digits and a 'color' like #2f7fb8")
        kinds[name] = {"label": str(kind.get("label", name)), "color": kind["color"]}
    items, nodes, edges, zones = {}, [], [], []
    if not isinstance(spec.get("nodes"), list) or not spec["nodes"]:
        raise EvidenceError("spec: 'nodes' must be a non-empty list")
    for i, n in enumerate(spec["nodes"]):
        w = f"spec node {n.get('id', i) if isinstance(n, dict) else i}"
        if not isinstance(n, dict) or not NAME.fullmatch(str(n.get("id", ""))):
            raise EvidenceError(f"{w}: needs an 'id' of letters, digits, '.', '_' or '-'")
        if n["id"] in items:
            raise EvidenceError(f"{w}: id used twice")
        if n.get("kind") and n["kind"] not in kinds:
            raise EvidenceError(f"{w}: kind {n['kind']!r} is not in 'kinds'")
        node = {"id": n["id"], "label": str(n.get("label", n["id"])), "sub": str(n.get("sub", "")), "kind": n.get("kind"),
                "x": _number(n, "x", w), "y": _number(n, "y", w), "w": _number(n, "w", w), "h": _number(n, "h", w),
                "facts": [check_fact(f, sources, w) for f in n.get("facts", [])], "type": "node"}
        node["heading"] = node["label"]
        items[n["id"]] = node
        nodes.append(node)
    for i, e in enumerate(spec.get("edges", [])):
        w = f"spec edge {e.get('id', i) if isinstance(e, dict) else i}"
        if not isinstance(e, dict) or not NAME.fullmatch(str(e.get("id", ""))):
            raise EvidenceError(f"{w}: needs an 'id'")
        if e["id"] in items:
            raise EvidenceError(f"{w}: id used twice")
        for end in ("from", "to"):
            if e.get(end) not in items or items[e[end]]["type"] != "node":
                raise EvidenceError(f"{w}: '{end}' must be a node id")
        path = e.get("path")
        if path is not None and (not isinstance(path, list) or len(path) < 2 or not all(
                isinstance(p, list) and len(p) == 2 and all(isinstance(c, (int, float)) for c in p) for p in path)):
            raise EvidenceError(f"{w}: 'path' must be a list of at least two [x, y] points")
        edge = {"id": e["id"], "from": e["from"], "to": e["to"], "label": str(e.get("label", "")), "path": path,
                "facts": [check_fact(f, sources, w) for f in e.get("facts", [])], "type": "edge"}
        edge["heading"] = str(e.get("title") or f"{items[e['from']]['label']} → {items[e['to']]['label']}")
        items[e["id"]] = edge
        edges.append(edge)
    for i, z in enumerate(spec.get("zones", [])):
        w = f"spec zone {i + 1}"
        zones.append({"label": str(z.get("label", "")), "x": _number(z, "x", w), "y": _number(z, "y", w),
                      "w": _number(z, "w", w), "h": _number(z, "h", w)})
    return {"title": str(spec["title"]), "subtitle": str(spec.get("subtitle", "")), "kinds": kinds, "nodes": nodes,
            "edges": edges, "zones": zones, "items": items, "sources": sources,
            "findings": [check_finding(f, "spec finding") for f in spec.get("findings", [])]}


def check_finding(text, where: str) -> str:
    if not isinstance(text, str) or not text.startswith(LABELS):
        raise EvidenceError(f"{where}: start with one of {', '.join(LABELS)}: {str(text)[:60]!r}")
    return text


def check_overlay(overlay: dict, model: dict | None, base: Path) -> dict:
    """One incident or moment: marks, notes, findings and an optional timeline, on top of a spec (or alone)."""
    sources = dict(model["sources"]) if model else {}
    extra = check_sources(overlay.get("sources", {}), base, "overlay")
    clash = sorted(set(extra) & set(sources))
    if clash:
        raise EvidenceError(f"overlay: source names already defined in the spec: {', '.join(clash)}")
    sources.update(extra)
    items = model["items"] if model else {}
    marks, notes = {}, {}
    for item_id, status in overlay.get("marks", {}).items():
        if item_id not in items:
            raise EvidenceError(f"overlay mark: {item_id!r} is not a node or edge of the spec")
        if status not in STATUSES:
            raise EvidenceError(f"overlay mark {item_id}: status must be one of {', '.join(STATUSES)}")
        marks[item_id] = status
    for item_id, facts in overlay.get("notes", {}).items():
        if item_id not in items:
            raise EvidenceError(f"overlay note: {item_id!r} is not a node or edge of the spec")
        notes[item_id] = [check_fact(f, sources, f"overlay note {item_id}", "Now") for f in facts]
    timeline = check_timeline(overlay["timeline"], items, sources) if "timeline" in overlay else None
    title = overlay.get("title") or (model["title"] if model else "")
    if not title:
        raise EvidenceError("overlay: needs a 'title' when there is no spec")
    return {"title": str(title), "subtitle": str(overlay.get("subtitle", model["subtitle"] if model else "")),
            "marks": marks, "notes": notes, "sources": sources, "timeline": timeline,
            "findings": [check_finding(f, "overlay finding") for f in overlay.get("findings", [])]}


def _lanes(raw, items):
    if not isinstance(raw, list):
        raise EvidenceError("timeline: 'lanes' must be a list")
    lanes = []
    for lane in raw:
        if isinstance(lane, dict):
            if not NAME.fullmatch(str(lane.get("id", ""))) or not lane.get("label") or lane["id"] in items:
                raise EvidenceError(f"timeline lane {lane!r}: a free lane is {{'id': ..., 'label': ...}} with an id not in the spec")
            lanes.append({"id": lane["id"], "label": str(lane["label"])})
        elif lane == RESPONSE:
            lanes.append({"id": RESPONSE, "label": "Response"})
        elif lane in items:
            lanes.append({"id": lane, "label": items[lane]["heading"]})
        else:
            raise EvidenceError(f"timeline lane {lane!r}: not a node or edge id, not 'response', not {{'id', 'label'}}")
    ids = [lane["id"] for lane in lanes]
    if len(set(ids)) != len(ids):
        raise EvidenceError("timeline: a lane is listed twice")
    return lanes


def check_timeline(tl, items: dict, sources: dict) -> dict:
    if not isinstance(tl, dict):
        raise EvidenceError("timeline: must be an object")
    if not isinstance(tl.get("tz"), str) or not tl["tz"].strip():
        raise EvidenceError("timeline: 'tz' is required, a label such as 'UTC' or 'Europe/Berlin'; nothing is converted")
    window = tl.get("window")
    if not isinstance(window, list) or len(window) != 2:
        raise EvidenceError("timeline: 'window' must be [from, to]")
    w0, w1 = parse_time(window[0], "timeline window"), parse_time(window[1], "timeline window")
    if w0 >= w1:
        raise EvidenceError("timeline window: from is not before to")
    lanes = _lanes(tl.get("lanes", []), items)
    lane_ids = [lane["id"] for lane in lanes]

    def inside(t, raw, where):
        if not w0 <= t <= w1:
            raise EvidenceError(f"{where}: {raw} falls outside the window {window[0]} – {window[1]}")

    def sourced(entry, where):
        if not entry.get("v"):
            raise EvidenceError(f"{where}: needs a description 'v'")
        if entry.get("source") not in sources:
            raise EvidenceError(f"{where}: source {entry.get('source')!r} is not defined")

    bars = []
    for i, bar in enumerate(tl.get("bars", []), 1):
        where = f"timeline bar {i}"
        if bar.get("lane") not in lane_ids:
            raise EvidenceError(f"{where}: lane {bar.get('lane')!r} is not in the timeline's lanes")
        allowed = RESPONSE_STATUSES if bar["lane"] == RESPONSE else STATUSES
        if bar.get("status") not in allowed:
            raise EvidenceError(f"{where}: status must be one of {', '.join(allowed)} in lane {bar['lane']!r}")
        start, end = parse_time(bar.get("from"), where), parse_time(bar.get("to"), where)
        if start >= end:
            raise EvidenceError(f"{where}: from is not before to")
        inside(start, bar["from"], where)
        inside(end, bar["to"], where)
        sourced(bar, where)
        bars.append({"lane": bar["lane"], "status": bar["status"], "start": start, "end": end, "v": str(bar["v"]),
                     "source": bar["source"]})

    events, seen = [], {}
    for i, ev in enumerate(tl.get("events", []), 1):
        where = f"timeline event {i}"
        t = parse_time(ev.get("t"), where)
        inside(t, ev["t"], where)
        sourced(ev, where)
        for mark in ev.get("marks", []):
            if mark not in MARKS:
                raise EvidenceError(f"{where}: mark {mark!r} is not one of {', '.join(MARKS)}")
            if mark in seen:
                raise EvidenceError(f"{where}: mark {mark!r} already used by event {seen[mark]}")
            seen[mark] = i
        events.append({"t": t, "v": str(ev["v"]), "source": ev["source"], "marks": list(ev.get("marks", []))})
    events.sort(key=lambda e: e["t"])
    at = {m: e["t"] for e in events for m in e["marks"]}
    for mark, t in at.items():
        if "start" in at and t < at["start"]:
            raise EvidenceError(f"timeline: mark {mark!r} lies before 'start'")

    hypotheses = []
    for i, h in enumerate(tl.get("hypotheses", []), 1):
        where = f"timeline hypothesis {i}"
        if not isinstance(h, dict) or not h.get("v"):
            raise EvidenceError(f"{where}: needs the hypothesis in 'v'")
        if h.get("verdict") not in VERDICTS:
            raise EvidenceError(f"{where}: verdict must be one of {', '.join(VERDICTS)}")
        opened = parse_time(h.get("opened"), where)
        inside(opened, h["opened"], where)
        closed = None
        if h["verdict"] == "open":
            if "closed" in h:
                raise EvidenceError(f"{where}: an open hypothesis has no 'closed'")
            if "source" in h and h["source"] not in sources:
                raise EvidenceError(f"{where}: source {h['source']!r} is not defined")
        else:
            # Ruled out or confirmed only on evidence, the same rule as for colours.
            closed = parse_time(h.get("closed"), where)
            inside(closed, h["closed"], where)
            if closed <= opened:
                raise EvidenceError(f"{where}: closed is not after opened")
            if not h.get("because"):
                raise EvidenceError(f"{where}: needs 'because': the evidence that decided it")
            if h.get("source") not in sources:
                raise EvidenceError(f"{where}: needs a defined 'source' for that evidence")
        if h.get("main") and h["verdict"] != "confirmed":
            raise EvidenceError(f"{where}: only a confirmed hypothesis can be the main cause")
        hypotheses.append({"v": str(h["v"]), "verdict": h["verdict"], "opened": opened, "closed": closed,
                           "because": str(h.get("because", "")), "source": h.get("source"), "main": bool(h.get("main"))})
    if sum(h["main"] for h in hypotheses) > 1:
        raise EvidenceError("timeline: at most one hypothesis can be the main cause")
    return {"tz": tl["tz"], "w0": w0, "w1": w1, "lanes": lanes, "bars": bars, "events": events, "hypotheses": hypotheses}
