# skills

Agent skills for Claude Code and other agents that read `SKILL.md`. Each folder is self-contained: the skill, its
tools, an MCP server where useful, examples and tests.

| Skill | What it does |
| --- | --- |
| [evidence-flow](evidence-flow/) | Turns an incident investigation or an existing postmortem (yours or a third party's) into a clickable diagram, a timeline with the hypotheses the team followed, a postmortem and an attachment zip, where every fact names its source. |

## Install a skill

1. Install the tools of the skill (see its README), for example `cd evidence-flow && pip install .`.
2. Copy its `skill/` folder to `~/.claude/skills/<name>/`, or to a project's `.claude/skills/<name>/`.
3. Add the MCP server from `skill/mcp.example.json` to your MCP configuration, if the skill has one.

## Licence

MIT, see [LICENSE](LICENSE).
