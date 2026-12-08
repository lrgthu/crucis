# Crucis — Cross-Harness Runtime & Subagent Isolation Guide

**`Crucis`** (`scientific-research-skills` `v3.0.0`) runs natively across **Google Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Gemini CLI**, and **Cursor**. Every Python CLI uses inline PEP 723 dependencies via `uv run` and requires zero subscription SaaS APIs.

## 1. Host Subagent & Anti-Spoiler Matrix

Cold-start scientific audits (`crucis-blind-referee`) and single-paper full-text extractors (`crucis-evidence-extractor`) operate as **zero-memory read-only workers** so parent conversation bias and repository instruction files never leak into independent evaluations:

| Agent Runtime | Named Subagent Discovery | Host-Instruction Spoiler Shield | Read-Only Tool Constraint |
| :--- | :--- | :--- | :--- |
| **Google Antigravity** | Auto-registers `plugins/*/agents/*.md` for `invoke_subagent` | Stage pure PDFs into isolated `blind_pdf_pack` outside repo root | Enforce read-only contract in `crucis-blind-referee` / `research` |
| **Claude Code** | `.claude-plugin/agents/*.md` (`~/.claude/agents/crucis-*.md`) | `omitClaudeMd: true` in subagent YAML frontmatter ([claude.md](./claude.md)) | `tools: [Read, Grep, Glob]` (`Write` added on `crucis-synthesizer` only) |
| **OpenAI Codex CLI** | Flat `~/.codex/skills/*` + `agents/openai.yaml` ([codex.md](./codex.md)) | Spawn fresh worker with `fork_context: false` and `cwd` set to `blind_pdf_pack` | Sandbox read-only mode on referee & extractor workers |
| **Gemini CLI / Cursor** | Flat `~/.gemini/skills/*` or `~/.cursor/skills/*` | Launch clean sub-session inside isolated `blind_pdf_pack` directory | Restrict worker prompt to staged files only |

## 2. Canary Verification for Blind-PDF Referee Runs

Repository instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) often disclose internal thesis pivots, known caveats, or revision history. Before launching a blind referee pass:

1. Run `lint_manuscript_visuals.py <paper_dir> --stage-blind-pdf-pack <scratch_dir>/blind_pdf_pack` so **only** verified anonymous `.pdf` files and `BLIND_REFEREE_PROMPT.md` exist in the target directory.
2. Optionally place a single canary token (e.g., `CRUCIS_CANARY_9F3A`) inside the parent repository's `AGENTS.md` or `CLAUDE.md` (never inside the PDF). If the blind referee echoes or reacts to the canary, `crucis-blind-referee` halts with `CONTAMINATED_BLIND_CONTEXT` so you can fix working-directory isolation before trusting the critique.

## 3. `Artifact-First` Output & `not_run != 0 findings` Accounting

- **Artifact-First Delivery**: Write Murder-Board rankings (`murder_board.md`), citation maps (`citation_map.html`), evidence matrices (`evidence_matrix.md` / `comparison_table.tex`), metric macros (`metrics_macros.tex`), and triage briefs (`brief.md`) directly to workspace or session scratch files (**never `/tmp`**). Return a concise summary and clickable file paths in chat instead of pasting multi-hundred-line tables.
- **`not_run != 0 findings`**: When fanning out parallel subagents (`crucis-synthesizer` or `evidence_matrix_workflow_template.py`), retry failed or timed-out workers at most once. Stamp remaining failures `"status": "not_run"`—never count an unexecuted worker as `0` defects or `"included": false`.
