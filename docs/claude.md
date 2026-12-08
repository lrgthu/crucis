# Crucis — Claude Code Runtime Notes

See [harnesses.md](./harnesses.md) for cross-runtime invariants.

## 1. Subagent Adapter Frontmatter (`.claude-plugin/agents/*.md`)

Claude Code loads workspace `CLAUDE.md` files into subagents by default unless explicitly suppressed. Our three Claude subagent adapters (`crucis-blind-referee`, `crucis-evidence-extractor`, `crucis-synthesizer`) set:

- `omitClaudeMd: true` — prevents repository `CLAUDE.md` notes, revision logs, or thesis hints from spoiling cold-start PDF referees and single-paper evidence extractors.
- `tools: [Read, Grep, Glob]` on `crucis-blind-referee` and `crucis-evidence-extractor` — guarantees strict host-enforced read-only execution.
- `tools: [Agent, Read, Grep, Glob, Write]` on `crucis-synthesizer` — enables intermediate parallel dispatch and `Artifact-First` output compilation while keeping raw worker transcripts out of the parent context window.

## 2. Installation & Marketplace Usage

- **CLI Installer**: Run `./scripts/install.sh --target claude --pin-global` to sync all 7 skills into `~/.claude/skills/`, install the 3 `crucis-*` subagent adapters into `~/.claude/agents/`, and pin the Stage `0 -> 3` research router into `~/.claude/CLAUDE.md`.
- **Plugin Marketplace**: Register directly via `/plugin marketplace add lrgthu/scientific-research-skills`.
