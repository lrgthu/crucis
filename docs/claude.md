# Crucis (`v1.0.0`) — Claude Code Runtime Notes

See [harnesses.md](./harnesses.md) for cross-runtime invariants.

## 1. Unified Subagent Frontmatter Across CLI & Marketplace Installs

Claude Code loads workspace `CLAUDE.md` files into subagents by default unless suppressed via `omitClaudeMd: true` (supported on current Claude Code releases for fresh subagent invocations). Both `.claude-plugin/agents/crucis-*.md` (installed by `install.sh`) and `plugins/*/agents/crucis-*.md` (discovered directly by `/plugin marketplace add`) carry identical security frontmatter:

- `omitClaudeMd: true` — suppresses parent-workspace `CLAUDE.md` injection so repository notes or revision logs do not spoil cold-start PDF referees and single-paper evidence extractors. Pair with an outside-repository `../<project>_blind_pdf_pack` directory (and cross-family CLI execution when available) for complete physical and model-family independence.
- `tools: [Read, Grep, Glob]` + `disallowedTools: [Write, Edit, MultiEdit, Bash, NotebookEdit]` on `crucis-blind-referee` and `crucis-evidence-extractor` — enforces read-only execution.
- `tools: [Agent, Read, Grep, Glob, Write]` on `crucis-synthesizer` — enables bounded parallel worker dispatch and `Artifact-First` file compilation while keeping raw worker transcripts out of the parent context window.

## 2. Installation & Marketplace Usage

- **CLI Installer**: Run `./scripts/install.sh --target claude --pin-global` to sync all 7 skills into `~/.claude/skills/`, install the 3 `crucis-*` subagents into `~/.claude/agents/`, and pin the Stage `0 -> 3` research router into `~/.claude/CLAUDE.md`.
- **Plugin Marketplace**: Register directly via `/plugin marketplace add lrgthu/scientific-research-skills`.
