# Crucis — Cross-Harness Runtime & Subagent Isolation Guide

**`Crucis`** (`v1.0.0`, repository `lrgthu/scientific-research-skills`) runs natively across **Google Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Gemini CLI**, and **Cursor**. Every Python CLI uses inline PEP 723 dependencies via `uv run` and requires zero subscription SaaS APIs.

## 1. Host Subagent & Anti-Spoiler Matrix

Crucis ships **2 read-only isolated workers** (`crucis-blind-referee` and `crucis-evidence-extractor`) plus **1 Artifact-First parallel coordinator** (`crucis-synthesizer`, which has `Write` access solely to compile output artifacts while keeping raw worker logs out of the parent context window):

| Agent Runtime | Subagent & Skill Discovery | Host-Instruction Spoiler Shield | Tool & Model-Family Isolation |
| :--- | :--- | :--- | :--- |
| **Google Antigravity** | Auto-registers `plugins/*/agents/*.md` for `invoke_subagent` (rewritten to native `subagent: true` + `tools` on install/pack) | Stage pure PDFs into `../<project>_blind_pdf_pack` outside repo root | Native `[read_file]` on referee & extractor; `[read_file, write_file, invoke_subagent, ...]` on synthesizer |
| **Claude Code** | Unified frontmatter in both `plugins/*/agents/*.md` (Marketplace) and `~/.claude/agents/crucis-*.md` (CLI installer) | `omitClaudeMd: true` in subagent YAML frontmatter ([claude.md](./claude.md)) + outside-repo `blind_pdf_pack` | `tools: [Read, Grep, Glob]` on referee & extractor; `Write` enabled on `crucis-synthesizer` only |
| **OpenAI Codex CLI** | Flat `~/.codex/skills/*` (`agents/openai.yaml` picker metadata; [codex.md](./codex.md)) | Launch clean worker (`codex exec --sandbox read-only -C ../<project>_blind_pdf_pack` or `fork_context: false`) | OS-enforced `--sandbox read-only` on referee & extractor workers |
| **Gemini CLI / Cursor** | Flat `~/.gemini/skills/*` or `~/.cursor/skills/*` | Launch clean sub-session inside `../<project>_blind_pdf_pack` outside repo root | Restrict worker session to staged PDF directory only |

> **Cross-Family vs. In-Harness Blind Review**: For pre-submission blind review, the gold standard is a **separate CLI process from a different model family** started directly inside `../<project>_blind_pdf_pack` (e.g., `codex exec --sandbox read-only` when drafted with Claude/Gemini, or `claude` / `agy` when drafted with GPT/Codex). When only one runtime is available, `crucis-blind-referee` provides zero-history context isolation within that harness.

## 2. Canary Verification for Blind-PDF Referee Runs

Repository instruction files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) often disclose internal thesis pivots, known caveats, or revision history. Before launching a blind referee pass:

1. Run `lint_manuscript_visuals.py <paper_dir> --stage-blind-pdf-pack ../<project>_blind_pdf_pack` (always **outside** the manuscript repository root) so **only** verified anonymous `.pdf` files and `BLIND_REFEREE_PROMPT.md` exist in the target directory and `outside_repo_context_verified` passes.
2. Optionally place a single canary token (e.g., `CRUCIS_CANARY_9F3A`) inside the parent repository's `AGENTS.md` or `CLAUDE.md` (never inside the PDF). If the blind referee echoes or reacts to the canary, `crucis-blind-referee` halts with `CONTAMINATED_BLIND_CONTEXT` so you can fix working-directory isolation before trusting the critique.

## 3. `Artifact-First` Output & `not_run != 0 findings` Accounting

- **Artifact-First Delivery**: Write Murder-Board rankings (`murder_board.md`), citation maps (`citation_map.html`), evidence matrices (`evidence_matrix.md` / `comparison_table.tex`), metric macros (`metrics_macros.tex`), and triage briefs (`brief.md`) directly to workspace or session scratch files (**never `/tmp`**). Return a concise summary and clickable file paths in chat instead of pasting multi-hundred-line tables.
- **`not_run != 0 findings`**: When fanning out parallel subagents (`crucis-synthesizer` or `evidence_matrix_workflow_template.py`), retry failed or timed-out workers at most once. Stamp remaining failures `"status": "not_run"`—never count an unexecuted worker as `0` defects or `"included": false`.
