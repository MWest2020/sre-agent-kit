"""Evidence snapshots: keep the result a query or command returned, with a hash, so a finding stays checkable.

A link to a dashboard or a saved query shows how something was measured, not what came out. Once the
monitoring tool's retention has removed the data, the same query returns nothing. A snapshot keeps the output
itself, with the query text, the window and when it was taken. Any tool works: the content is just text
(CSV, JSON, log lines, a table copied from a console).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import EvidenceError

FORMAT = "evidence-flow-snapshot/1"
REQUIRED = ("format", "source", "taken_at_utc", "content", "sha256")


def digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def create(content: str, source: str, tool: str = "", window_from: str = "", window_to: str = "", tz: str = "",
           content_type: str = "text/plain") -> dict:
    """A snapshot of one result. `source` is the query or command that produced it."""
    if not source.strip():
        raise EvidenceError("snapshot: 'source' (the query or command) is required")
    snap = {"format": FORMAT, "source": source, "tool": tool, "content_type": content_type,
            "taken_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "content": content, "sha256": digest(content)}
    if window_from or window_to:
        snap["window"] = {"from": window_from, "to": window_to, "tz": tz}
    return snap


def create_from_file(path: str | Path, source: str, **kwargs) -> dict:
    path = Path(path)
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise EvidenceError(f"{path}: {exc}") from None
    guess = {".csv": "text/csv", ".json": "application/json", ".jsonl": "application/x-ndjson"}
    kwargs.setdefault("content_type", guess.get(path.suffix.lower(), "text/plain"))
    return create(content, source, **kwargs)


def save(snap: dict, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def load_verified(path: str | Path) -> dict:
    """Load a snapshot and refuse it when it is not one, or when its content no longer matches the hash."""
    path = Path(path)
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{path}: {exc}") from None
    if not isinstance(snap, dict) or snap.get("format") != FORMAT:
        raise EvidenceError(f"{path}: not an {FORMAT} file")
    missing = [k for k in REQUIRED if k not in snap]
    if missing:
        raise EvidenceError(f"{path}: snapshot misses {', '.join(missing)}")
    if digest(snap["content"]) != snap["sha256"]:
        raise EvidenceError(f"{path}: content does not match sha256; the snapshot was changed")
    return snap
