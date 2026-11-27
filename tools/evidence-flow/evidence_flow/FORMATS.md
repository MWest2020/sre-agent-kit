# evidence-flow formats

All inputs are JSON. Paths in `file` and `snapshot` are relative to the JSON file that names them.
A complete example is in `examples/checkout/`.

## The evidence rules

1. **Every fact names a source.** Facts, timeline bars and events, and closed hypotheses carry `"source": "<name>"`,
   and the name must be defined in `sources`. A missing or unknown source is an error, not a warning.
2. **Colours only on evidence.** A spec has no colours; an overlay marks items `fail`, `warn` or `ok`, and each
   marked item should have a note that explains why.
3. **Findings are labelled**: `[proven]`, `[derived]`, `[hypothesis]`, `[assumption]` or `[open]`.
4. **Durations are derived**, never typed: from marked events, milestones and hypotheses.
5. **Never estimate a time.** Leave a mark, milestone or hypothesis out rather than guess. Mark approximate times
   as approximate in the text.
6. **Keep the result, not only the query.** Save results as snapshots; dashboards and logs roll off retention.

## Sources

```json
"sources": {
  "runbook":    {"title": "Fulfilment runbook", "url": "https://example.com/runbook"},
  "lag_query":  {"title": "Queue lag query", "text": "SELECT ... FROM queue_metrics ..."},
  "report":     {"title": "Vendor report", "file": "vendor-report.pdf"},
  "worker_lag": {"title": "Queue depth 09:00-12:00", "snapshot": "snapshots/worker-lag.json"}
}
```

A source has a `title` and at least one of `url`, `text` (a query or command, shown in the page), `file`, `snapshot`.
A snapshot is verified when the page is rendered; a changed snapshot stops the render.

## Spec (the diagram)

| Field | Required | Meaning |
| --- | --- | --- |
| `title`, `subtitle` | title | Page heading |
| `kinds` | no | `{"app": {"label": "Our services", "color": "#2f7fb8"}}`: colour per kind of component (fill derived from it) |
| `nodes` | yes | `{"id", "label", "sub", "kind", "x", "y", "w", "h", "facts": [...]}` |
| `edges` | no | `{"id", "from", "to", "label", "title", "path": [[x, y], ...], "facts": [...]}`; without `path` a straight line between the boxes |
| `zones` | no | `{"label", "x", "y", "w", "h"}`: dashed areas such as "Our platform" |
| `sources` | no | See above |
| `findings` | no | Labelled bullets for the page without an overlay |

A fact is `{"k": "Normal", "v": "Oldest order under 10 s", "source": "worker_lag"}`. IDs are letters, digits, `.`, `_`, `-`
and unique across nodes and edges.

## Overlay (one incident or moment)

| Field | Required | Meaning |
| --- | --- | --- |
| `spec` | no | File name of its spec; rendering with another spec fails |
| `title`, `subtitle` | title without a spec | Page heading |
| `sources` | no | Extra sources; names must not clash with the spec's |
| `marks` | no | `{"<id>": "fail" \| "warn" \| "ok"}` (needs a spec) |
| `notes` | no | `{"<id>": [fact, ...]}`, shown first as "Now" (needs a spec) |
| `findings` | no | Labelled bullets |
| `timeline` | no | See below |

An overlay without a spec renders the timeline and findings only. That is how imported postmortems are shown.

## Timeline

```json
"timeline": {
  "tz": "UTC",
  "window": ["2026-03-14T09:00", "2026-03-14T12:00"],
  "lanes": ["queue-worker", "response", {"id": "cdn", "label": "CDN (vendor)"}],
  "bars": [{"lane": "queue-worker", "from": "2026-03-14T09:30", "to": "2026-03-14T11:45", "status": "fail", "v": "Backlog grows", "source": "worker_lag"}],
  "events": [{"t": "2026-03-14T09:30", "v": "Backlog starts", "source": "worker_lag", "marks": ["start"]}],
  "hypotheses": [...]
}
```

- Times are `YYYY-MM-DDTHH:MM`, local to `tz`. `tz` is a label; nothing is converted.
- Lanes: a node or edge id of the spec, `"response"`, or a free lane `{"id", "label"}`.
- Bar status: `fail`, `warn`, `ok`; in the `response` lane `lead` (a wrong track) or `fix` (work on the real cause).
- Event marks: `start`, `detect`, `identify`, `mitigate`, `resolve`, each at most once. Tiles show the time from
  `start` to each other mark, labelled `[derived]`.

### Hypotheses

How long the team was on a wrong track is often where the lesson is.

```json
{"v": "The warehouse API is slow", "opened": "2026-03-14T10:05", "closed": "2026-03-14T10:25", "verdict": "ruled_out",
 "because": "Warehouse response times normal", "source": "postmortem"}
```

- `verdict`: `ruled_out`, `confirmed` or `open`. Ruled out and confirmed need `closed`, `because` and a `source`.
  An open one has no `closed` and runs to the end of the window.
- `"main": true` on the one confirmed hypothesis that is the main cause.
- Derived: **time on tracks ruled out** (overlaps counted once) and **first track to main cause**. Both are
  elapsed time. If nobody worked on the incident for a while, say so in the subtitle or the postmortem.
- `opened` and `closed` are when the team worked on it. Take them from the chat, the incident record or the
  investigation log.

## Postmortem content

`evidence-flow skeleton --out content.json` writes an empty file for the template. Fields:

| Field | Required | Meaning |
| --- | --- | --- |
| `title`, `summary` | yes | |
| `fields` | yes | `[[name, value], ...]` with exactly the template's fields, in order |
| `timeline_note`, `timeline` | timeline | `[[time, who, what], ...]`; who is a role, not a name |
| `sections` | yes | `[[section, [bullet, ...]], ...]` with exactly the template's sections, in order |
| `whys` | if the template has them | `[[question, answer], ...]` |
| `actions` | yes | Rows with the template's action columns |
| `milestones` | no | `{"start": "YYYY-MM-DD HH:MM", "detect": ..., ...}`; derived times appear under the response section |
| `tracks` | no | Hypotheses: `v`, `opened`, `closed`, `verdict`, `because`, `evidence`, `main`; a ruled-out track needs `sooner`, which becomes a lesson |
| `images` | no | `{"<section>": ["chart.png"]}`: the page says where to drop each image |
| `attachments` | no | Bullets |

Write `*to fill*` for anything not known. The HTML output is plain (headings, lists, tables): select all, copy,
paste into Confluence, Notion or Google Docs.

### Your own template

```json
{"name": "team", "fields": ["Owner", "Incident", ...], "sections": ["Run up", "Fault", ...],
 "response_section": "Response", "lessons_section": "Lessons learned",
 "whys": ["What is the problem?", "Why?", "Why?", "Why?", "Root cause?"],
 "action_columns": ["Date", "Item", "Owner", "Link"]}
```

Pass it with `--template`, or put `"template_file": "team-template.json"` in the content.

## Snapshot

```json
{"format": "evidence-flow-snapshot/1", "source": "the query or command", "tool": "metrics database",
 "window": {"from": "...", "to": "...", "tz": "UTC"}, "taken_at_utc": "...", "content_type": "text/csv",
 "content": "...", "sha256": "..."}
```

Make one with `evidence-flow snapshot result.csv --source "<query>" --out snap.json`; check with `evidence-flow verify`.

## Importing a Markdown postmortem

`evidence-flow import-md doc.md --tz UTC --date 2026-03-14 --out overlay.json [--content-out content.json]`

- The first table under a heading containing "timeline" becomes events. Without one, the first table with a time
  column whose rows mostly start with a readable time is used, and the import says which section it came from
  (published postmortems often put the table at the end without its own heading). Time, who, status and
  description columns are found by their header names.
- A range such as `11:32-13:05` becomes an event at the start, with the range kept in the text.
- Times `YYYY-MM-DD HH:MM` are read as they are. `HH:MM` needs `--date`; a jump back of more than 6 hours is read
  as the next day. A leading `~` is kept as "approximate" in the text.
- Rows it cannot read and headings that match no template section are reported, never guessed.
- Hypotheses are never invented. Add them yourself, with times and evidence.
