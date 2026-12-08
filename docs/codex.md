# Crucis — OpenAI Codex CLI & Skill Picker Notes

See [harnesses.md](./harnesses.md) for cross-runtime invariants.

## 1. Zero-Context Worker Isolation (`fork_context: false`)

When spawning subagents in Codex for blind PDF refereeing (`crucis-blind-referee`) or per-paper evidence extraction (`crucis-evidence-extractor`):

1. Always set `fork_context: false` (or `fork_turns: "none"`) so the worker starts with a clean context window free of parent drafting history.
2. For blind PDF reviews, set the worker's working directory (`cwd`) directly to the staged `blind_pdf_pack` directory outside your manuscript repository so Codex does not auto-discover parent `AGENTS.md` files.

## 2. Skill UI Metadata (`agents/openai.yaml`)

Every skill directory ships a self-contained `agents/openai.yaml` and `assets/icon.svg` for Codex / OpenAI skill pickers, and `.codex-plugin/marketplace.json` indexes all 7 skills and 3 read-only subagent personas at the repository root. Install locally via `./scripts/install.sh --target codex --pin-global`.
