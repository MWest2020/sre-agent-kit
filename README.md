# sre-agent-kit

A Claude Code plugin for SRE incident work. It investigates read-only with cited evidence, maps where a data flow
went wrong, tracks the hypotheses the team followed and how long each took, and writes postmortems where every
fact names its source.

![Cloudflare's 18 November 2025 outage, redrawn from their public postmortem](docs/cloudflare-example.png)

*The example above is Cloudflare's public postmortem of 18 November 2025, redrawn with `evidence-flow`. Every
fact links to [the post](https://blog.cloudflare.com/18-november-2025-outage/). Not affiliated with Cloudflare.*

## Install

```
/plugin marketplace add MWest2020/sre-agent-kit
/plugin install sre-agent-kit@sre-agent-kit
```

Needs Python 3.9 or later on the path; the tools use the standard library only and contact nothing.

## What is in it

| Part | What it does |
| --- | --- |
| Agent [`incident-investigator`](agents/incident-investigator.md) | Scopes the question, plans bounded read-only checks with a purpose each, reads every result for what it is (failed, empty, sampled, found), tracks hypotheses and answers with a finding, an assessment, cited observations and explicit gaps. |
| Agent [`evidence-critic`](agents/evidence-critic.md) | Reviews a draft RCA or postmortem against a strict evidence bar: sources, labels, empty results, cause versus correlation, times, invented detail, leaks. |
| Skill [`evidence-flow`](skills/evidence-flow/SKILL.md) | Turns an investigation or an existing postmortem (yours or a third party's) into a clickable diagram, a timeline with the hypotheses, a postmortem in your template and an attachment zip. |
| MCP server `evidence-flow` | The skill's tools: `guide`, `render`, `postmortem`, `import_markdown`, `snapshot`, `verify_snapshot`, `package`. Starts with the plugin. |
| [`tools/evidence-flow`](tools/evidence-flow/) | The engine behind the skill, also usable as a CLI. Formats, examples and tests. |

## The example

[`tools/evidence-flow/examples/cloudflare-2025-11-18`](tools/evidence-flow/examples/cloudflare-2025-11-18/) shows:

- **Where it went wrong**: the permissions change on the database (amber: trigger, not the defect), the feature file
  and the Bot Management module (red), and the products that failed only because they depend on the core proxy
  (amber).
- **The timeline** per component, with derived times: 11 min to detect, 2 h 17 min to identify, 5 h 46 min to
  resolve.
- **The wrong track**: "degraded Workers KV drives the impact", open for 2 h 05 min before the feature file was
  identified as the trigger, and the lesson that follows from it.
- **What the post does not say stays open.** It gives 11:20 and 11:28 for the start; both are shown. It gives no
  time for when the DDoS theory was dropped, so that is an `[open]` finding, not a bar on the timeline.
- **The postmortem** in the default template, with Cloudflare's own follow-up actions.

The post itself also imports as is: converted to Markdown, `import-md --tz UTC --date 2025-11-18` reads all nine
rows of its timeline table, including the `11:32-13:05` range, and reports the headings it could not place.

A second, fictional example (`examples/checkout`) has query snapshots and a third-party Markdown postmortem to import.

Try it without installing anything:

```bash
cd tools/evidence-flow
python3 -m evidence_flow render --spec examples/cloudflare-2025-11-18/spec.json \
  --overlay examples/cloudflare-2025-11-18/incident.json --out cloudflare.html
python3 -m evidence_flow postmortem examples/cloudflare-2025-11-18/postmortem.json --out-dir out
python3 -m unittest discover -s tests
```

## The rules everything here follows

- **Every fact names a source**: a query, a snapshot, a document or a link.
- **Colour only on evidence.** A component is red or amber because a note says why.
- **Findings are labelled** `[proven]`, `[derived]`, `[hypothesis]`, `[assumption]` or `[open]`. An empty search
  result is not proof that something is healthy.
- **Durations are derived** from recorded times, never typed in. Nothing is estimated.
- **Hypotheses are kept**, the wrong ones too, with when they were opened and closed. "How long were we on the wrong
  track" is usually where the lesson is.
- **Results are snapshotted** with their query and a hash, so a postmortem can be checked again after dashboards
  have rolled off retention.

## Licence

MIT, see [LICENSE](LICENSE).
