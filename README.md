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
