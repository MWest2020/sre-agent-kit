"""MCP server on stdio (newline-delimited JSON-RPC 2.0), standard library only.

Tools work on files: they take paths and write their output where you say. They only read the inputs you name
and write the outputs you name; they contact no network service.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

from . import EvidenceError, __version__, importer, package, postmortem, render, snapshot

PROTOCOL = "2025-06-18"
FORMATS = Path(__file__).with_name("FORMATS.md")


def _s(desc):
    return {"type": "string", "description": desc}


TOOLS = [
    {"name": "guide", "description": "The input formats (spec, overlay, timeline, hypotheses, postmortem content, snapshots) and the evidence rules. Read this first.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "render", "description": "Render a spec (architecture diagram) and/or an overlay (incident: marks, notes, timeline, hypotheses) to one offline HTML page.",
     "inputSchema": {"type": "object", "properties": {"spec": _s("path to spec JSON (optional)"), "overlay": _s("path to overlay JSON (optional)"),
                                                     "out": _s("HTML file to write")}, "required": ["out"]}},
    {"name": "postmortem", "description": "Write a postmortem as Markdown and paste-ready HTML from a content JSON, in the built-in or a custom template.",
     "inputSchema": {"type": "object", "properties": {"content": _s("content JSON"), "out_dir": _s("directory"), "name": _s("file name without extension"),
                                                     "template": _s("custom template JSON (optional)")}, "required": ["content", "out_dir"]}},
    {"name": "import_markdown", "description": "Import an existing Markdown postmortem: its timeline table becomes an overlay; optionally a postmortem content draft. Reports rows and headings it could not use.",
     "inputSchema": {"type": "object", "properties": {"markdown": _s("Markdown file"), "tz": _s("time zone label of the document's times"),
                                                     "date": _s("YYYY-MM-DD when times are HH:MM only"), "out": _s("overlay JSON to write"),
                                                     "content_out": _s("postmortem content JSON to write (optional)"), "template": _s("custom template (optional)")},
                     "required": ["markdown", "tz", "out"]}},
    {"name": "snapshot", "description": "Keep a query or command result (CSV, JSON, text file) with its source, window and SHA-256, so it stays checkable after retention.",
     "inputSchema": {"type": "object", "properties": {"result": _s("result file"), "source": _s("the query or command"), "tool": _s("tool name"),
                                                     "window_from": _s("start of the window"), "window_to": _s("end of the window"), "tz": _s("time zone label"),
                                                     "out": _s("snapshot JSON to write")}, "required": ["result", "source", "out"]}},
    {"name": "verify_snapshot", "description": "Check that a snapshot still matches its hash.",
     "inputSchema": {"type": "object", "properties": {"path": _s("snapshot JSON")}, "required": ["path"]}},
    {"name": "package", "description": "Zip a postmortem attachment with an index.html. files maps a section (postmortem, report, diagram, data, evidence) to a list of paths.",
     "inputSchema": {"type": "object", "properties": {"title": _s("title"), "summary": _s("one paragraph"), "out": _s("zip to write"),
                                                     "files": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "string"}}}},
                     "required": ["title", "out", "files"]}},
]


def call(name: str, a: dict) -> str:
    if name == "guide":
        return FORMATS.read_text(encoding="utf-8")
    if name == "render":
        return f"Wrote {render.render_files(a.get('spec'), a.get('overlay'), a['out'])}"
    if name == "postmortem":
        md, page = postmortem.write(a["content"], a["out_dir"], a.get("name"), a.get("template"))
        return f"Wrote {md} and {page}. Paste the HTML into the wiki; drop images where it says so."
    if name == "import_markdown":
        overlay, problems = importer.to_overlay(a["markdown"], a["tz"], a.get("date"), a["out"])
        Path(a["out"]).write_text(json.dumps(overlay, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        lines = [f"Wrote {a['out']} with {len(overlay.get('timeline', {}).get('events', []))} event(s)."]
        if a.get("content_out"):
            content, more = importer.to_content(a["markdown"], postmortem.load_template(a.get("template")))
            problems += more
            Path(a["content_out"]).write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            lines.append(f"Wrote {a['content_out']}.")
        return "\n".join(lines + [f"note: {p}" for p in problems])
    if name == "snapshot":
        snap = snapshot.create_from_file(a["result"], a["source"], tool=a.get("tool", ""), window_from=a.get("window_from", ""),
                                         window_to=a.get("window_to", ""), tz=a.get("tz", ""))
        return f"Wrote {snapshot.save(snap, a['out'])} (sha256 {snap['sha256'][:12]})"
    if name == "verify_snapshot":
        s = snapshot.load_verified(a["path"])
        return f"ok: sha256 {s['sha256']} taken {s['taken_at_utc']}"
    if name == "package":
        return f"Wrote {package.build(a['title'], a.get('summary', ''), a['files'], a['out'])}"
    raise EvidenceError(f"unknown tool {name!r}")


def handle(msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:  # a notification, such as notifications/initialized
        return None
    if method == "initialize":
        result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", PROTOCOL), "capabilities": {"tools": {}},
                  "serverInfo": {"name": "evidence-flow", "version": __version__},
                  "instructions": "Call 'guide' first. Every fact needs a source; never invent times, owners or durations."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params", {})
        try:
            text, error = call(params.get("name", ""), params.get("arguments") or {}), False
        except (EvidenceError, KeyError) as exc:
            text, error = f"error: {exc}", True
        except Exception:  # report, keep serving
            text, error = "internal error:\n" + traceback.format_exc(limit=3), True
        result = {"content": [{"type": "text", "text": text}], "isError": error}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(stdin=sys.stdin, stdout=sys.stdout) -> None:
    for line in stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg)
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()
