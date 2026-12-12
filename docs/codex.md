# Crucis (`v1.0.1`) — OpenAI Codex CLI & Skill Picker Notes

See [harnesses.md](./harnesses.md) for cross-runtime invariants.

## 1. Zero-Context Worker Isolation (`--sandbox read-only` & `fork_context: false`)

`./scripts/install.sh --target codex --pin-global` installs all 7 skills (each bundling `agents/openai.yaml` UI picker metadata and `assets/icon.svg`) into `~/.codex/skills/` and pins the global router into `~/.codex/AGENTS.md` if it fits. A skipped pin fails `--target codex --pin-global --check`. The all-target check reports `SKIPPED BY CAP` as a warning. Because Codex custom subagents are configured separately via TOML or per-spawn options rather than Markdown agent auto-registration:

1. For cold-start blind PDF reviews (`crucis-blind-referee`), run a clean read-only process rooted directly inside the outside-repository staged pack:
   `codex exec --sandbox read-only -C ../crucis_blind_pdf_pack "Follow BLIND_REFEREE_PROMPT.md and write nothing; output your full review."`
2. When spawning in-session subagents in Codex for blind review or per-paper evidence extraction (`crucis-evidence-extractor`), set `fork_context: false` (so parent drafting history is excluded), enforce read-only sandboxing on workers (reserving file writes for the synthesizer/coordinator), and pass the prompt contract from `BLIND_REFEREE_PROMPT.md` or `agents/crucis-*.md`.

## 2. Portable Codex Distribution Bundle (`crucis-codex.zip`)

`uv run python scripts/pack_runtime.py --target codex --output dist/` builds a self-contained flat bundle containing `skills/<skill>/`, `agents/crucis-*.md` prompt references, `docs/`, and a layout-verified `.codex-plugin/marketplace.json` indexing `./skills/<skill>` and `./agents/crucis-*.md`.
