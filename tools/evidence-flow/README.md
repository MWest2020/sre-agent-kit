# evidence-flow

Incident diagrams, timelines and postmortems where **every fact names its source**.

Open the page, click a component or a flow, and see what was measured and how we know it: the query, the
document or a saved result with its hash. Colours appear only where an incident's evidence puts them. Times to
detect, mitigate and resolve are derived from marked moments, never typed in. So is the time the team spent on
tracks that turned out wrong.

- **Diagram + overlay**: a JSON spec of your architecture, and an overlay per incident that marks what went
  wrong, adds notes and findings. One self-contained HTML file; opens offline.
- **Timeline with hypotheses**: swimlanes, events, and a row per hypothesis the team followed, with when it was
  opened and ruled out or confirmed. That is where the lesson usually is.
- **Postmortem**: Markdown and paste-ready HTML in a neutral template or your own (Confluence, Notion, Docs).
  Each ruled-out track needs "what would have ruled it out sooner"; that becomes a lesson.
- **Import**: bring in an existing postmortem written in Markdown (yours or a third party's). Its timeline
  becomes a rendered page; its sections fill a postmortem draft. Nothing is guessed.
- **Evidence snapshots**: keep the result of a query, not only the query, with a SHA-256, so the postmortem can be
  checked after your monitoring tool's retention has removed the data.
- **Package**: one zip with an index.html for the postmortem attachment.
- **MCP server** and a **Claude Code skill**, so an assistant can do all of this with the same rules.

Python 3.9+, standard library only. No network access.

## Install

```bash
git clone https://github.com/MWest2020/skills
cd skills/evidence-flow
pip install .            # or: pipx install .
evidence-flow --help
```

Without installing: `python3 -m evidence_flow --help` from this directory.

## Try the example

```bash
cd examples/checkout
evidence-flow render --spec spec.json --overlay incident.json --out incident.html
evidence-flow postmortem postmortem.json --out-dir out
evidence-flow import-md third-party-postmortem.md --tz UTC --date 2026-03-14 --out imported.json --content-out imported-content.json
evidence-flow render --overlay imported.json --out imported.html
evidence-flow verify snapshots/*.json
evidence-flow package --title "Delayed orders" --postmortem out/postmortem.md --diagram incident.html \
    --evidence snapshots/worker-lag.json --evidence snapshots/db-pool.json --out attachment.zip
```

The example is fictional: a web shop whose order worker ran out of database connections.

## Use it for your own incident

1. **Describe the chain once**: `spec.json` with components, flows, zones and sources (`evidence_flow/FORMATS.md`).
   For a third-party investigation without an architecture, skip the spec. An overlay renders on its own.
2. **Save results as you go**: `evidence-flow snapshot result.csv --source "<query>" --tool "<tool>" --from ... --to ... --out snapshots/x.json`.
3. **Write the overlay**: marks, notes and findings, all sourced. Add a timeline and every hypothesis, the
   wrong ones too.
4. **Render and check**: every coloured item has a note, and every time matches its source.
5. **Postmortem**: `evidence-flow skeleton --out content.json` (or `import-md --content-out`), fill it, then
   `evidence-flow postmortem content.json --out-dir out`. Use `--template` for your team's template.
6. **Package** the attachment and paste the postmortem HTML into your wiki.

## Examples

- [`examples/checkout`](examples/checkout/): a fictional web shop whose worker ran out of database connections, with
  query snapshots and a third-party Markdown postmortem to import.
- [`examples/cloudflare-2025-11-18`](examples/cloudflare-2025-11-18/): Cloudflare's public postmortem of
  18 November 2025, redrawn: where it went wrong, the timeline per component, the Workers KV track that was ruled
  out after 2 h 05 min, and the postmortem in the default template. Every fact links to
  [the post](https://blog.cloudflare.com/18-november-2025-outage/). Not affiliated with Cloudflare.

```bash
evidence-flow render --spec examples/cloudflare-2025-11-18/spec.json \
  --overlay examples/cloudflare-2025-11-18/incident.json --out cloudflare.html
```

## MCP server

Installed as part of the `sre-agent-kit` plugin, the server starts on its own. Otherwise:

```json
{"mcpServers": {"evidence-flow": {"command": "evidence-flow", "args": ["mcp"]}}}
```

Or, without installing: `"command": "python3", "args": ["-m", "evidence_flow", "mcp"], "cwd": "/path/to/evidence-flow"`.

| Tool | What it does |
| --- | --- |
| `guide` | Returns the formats and the evidence rules |
| `render` | Spec and/or overlay to HTML |
| `postmortem` | Content to Markdown + paste-ready HTML |
| `import_markdown` | Markdown postmortem to overlay (+ content draft) |
| `snapshot`, `verify_snapshot` | Keep and check results |
| `package` | Zip with index.html |

The tools read only the paths you give and write only the outputs you name.

## Claude Code skill

The skill is in [`skills/evidence-flow`](../../skills/evidence-flow/SKILL.md) at the root of this repository and comes
with the plugin. Without the plugin, copy that folder to `~/.claude/skills/evidence-flow/` and add the MCP server.
The skill tells the assistant how to investigate with these rules: source every fact, record hypotheses with
their times, never estimate, and keep snapshots.

## Tests

```bash
python3 -m unittest discover -s tests
```

## What it is not

- Not a monitoring tool: it does not query anything. You run queries in your own tools and save the results.
- Not a drawing tool: the diagram is a description of your system in JSON, kept next to the evidence.

## License

MIT, see `LICENSE`.
