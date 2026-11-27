"""Command line: evidence-flow <command> ... (python -m evidence_flow works too)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import EvidenceError, __version__, importer, package, postmortem, render, snapshot


def _write_json(data, out):
    Path(out).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="evidence-flow", description="Incident diagrams, timelines and postmortems where every fact names its source.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render a spec and/or an overlay to one HTML page")
    r.add_argument("--spec")
    r.add_argument("--overlay")
    r.add_argument("--out", required=True)

    pm = sub.add_parser("postmortem", help="write a postmortem (Markdown + paste-ready HTML) from a content file")
    pm.add_argument("content")
    pm.add_argument("--out-dir", required=True)
    pm.add_argument("--name")
    pm.add_argument("--template", help="your own template JSON (default: the built-in neutral one)")

    sk = sub.add_parser("skeleton", help="write an empty postmortem content file for a template")
    sk.add_argument("--template")
    sk.add_argument("--title", default=postmortem.TODO)
    sk.add_argument("--out", required=True)

    im = sub.add_parser("import-md", help="import a Markdown postmortem or investigation")
    im.add_argument("markdown")
    im.add_argument("--tz", required=True, help="time zone of the times in the document, as a label (nothing is converted)")
    im.add_argument("--date", help="YYYY-MM-DD, needed when the timeline has only HH:MM")
    im.add_argument("--out", required=True, help="overlay JSON to write")
    im.add_argument("--content-out", help="also write a postmortem content file")
    im.add_argument("--template")

    sn = sub.add_parser("snapshot", help="keep a query or command result with its hash")
    sn.add_argument("result", help="the result file (CSV, JSON, text)")
    sn.add_argument("--source", required=True, help="the query or command that produced it")
    sn.add_argument("--tool", default="")
    sn.add_argument("--from", dest="window_from", default="")
    sn.add_argument("--to", dest="window_to", default="")
    sn.add_argument("--tz", default="")
    sn.add_argument("--out", required=True)

    vf = sub.add_parser("verify", help="check that snapshots still match their hash")
    vf.add_argument("snapshots", nargs="+")

    pk = sub.add_parser("package", help="zip the attachment with an index.html")
    pk.add_argument("--title", required=True)
    pk.add_argument("--summary", default="")
    for key, _, _ in package.SECTIONS:
        pk.add_argument(f"--{key}", action="append", default=[])
    pk.add_argument("--out", required=True)

    sub.add_parser("mcp", help="run the MCP server on stdio")

    a = p.parse_args(argv)
    try:
        if a.cmd == "render":
            print(render.render_files(a.spec, a.overlay, a.out))
        elif a.cmd == "postmortem":
            for path in postmortem.write(a.content, a.out_dir, a.name, a.template):
                print(path)
        elif a.cmd == "skeleton":
            print(_write_json(postmortem.skeleton(postmortem.load_template(a.template), a.title), a.out))
        elif a.cmd == "import-md":
            overlay, problems = importer.to_overlay(a.markdown, a.tz, a.date, a.out)
            print(_write_json(overlay, a.out))
            if a.content_out:
                content, more = importer.to_content(a.markdown, postmortem.load_template(a.template))
                problems += more
                print(_write_json(content, a.content_out))
            for line in problems:
                print(f"note: {line}", file=sys.stderr)
        elif a.cmd == "snapshot":
            snap = snapshot.create_from_file(a.result, a.source, tool=a.tool, window_from=a.window_from, window_to=a.window_to, tz=a.tz)
            print(snapshot.save(snap, a.out))
        elif a.cmd == "verify":
            for path in a.snapshots:
                s = snapshot.load_verified(path)
                print(f"ok  {path}  sha256 {s['sha256'][:12]}  taken {s['taken_at_utc']}")
        elif a.cmd == "package":
            files = {key: getattr(a, key) for key, _, _ in package.SECTIONS}
            print(package.build(a.title, a.summary, files, a.out))
        elif a.cmd == "mcp":
            from .mcp_server import serve
            serve()
    except EvidenceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
