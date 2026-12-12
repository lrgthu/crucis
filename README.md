<div align="center">
  <img src="./assets/crucis-logo.svg" alt="Crucis v1.0.1 — Strong-Inference Scientific Research Skills" width="840">

  <p>
    <strong>English</strong> · <a href="./README_zh.md">中文文档 (README_zh.md)</a>
  </p>

  <p>
    <a href="https://github.com/lrgthu/crucis/releases"><img src="https://img.shields.io/badge/Crucis-v1.0.1-0EA5E9.svg" alt="Crucis v1.0.1"></a>
    <a href="./tests/test_suite.py"><img src="https://img.shields.io/badge/Verification-124%2F124%20Offline%20Tests-10B981.svg" alt="Verification: 124/124 Offline Tests"></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
    <a href="https://docs.astral.sh/uv/"><img src="https://img.shields.io/badge/Python-3.10%2B%20(uv%20PEP%20723)-3776AB.svg" alt="Python 3.10+ (uv)"></a>
    <a href="#installation--runtime-packaging"><img src="https://img.shields.io/badge/Agents-Antigravity%20%C2%B7%20Claude%20%C2%B7%20Codex%20%C2%B7%20Gemini%20%C2%B7%20Cursor-10B981.svg" alt="Supported Agents"></a>
  </p>

  <p>
    <a href="#why-crucis">Why Crucis</a> ·
    <a href="#lifecycle-architecture">Architecture</a> ·
    <a href="#5-plugins-7-skills--3-subagents">Plugins &amp; Subagents</a> ·
    <a href="#installation--runtime-packaging">Install &amp; Packaging</a> ·
    <a href="#end-to-end-cli-quickstart-zero-api-keys">CLI Quickstart</a> ·
    <a href="#companion-domain--science-plugin-routing">Companion Ecosystem</a> ·
    <a href="#methodological-foundations--credits">Foundations</a>
  </p>
</div>

---

**Crucis** (**v1.0.1**) is an end-to-end, **zero-subscription Strong-Inference scientific research skill suite** (*Experimentum Crucis*) for coding and research agents (**Google Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Gemini CLI**, and **Cursor**).

Named after Francis Bacon and Isaac Newton's ***Experimentum Crucis***—a decisive experiment whose outcome splits two competing hypotheses at a crossroad—and ***Crux*** (the Southern Cross navigational constellation), Crucis replaces ad-hoc LLM brainstorming, fragmented commercial SaaS literature tabs, uncalibrated experiment scripts, patchwork LaTeX edits, and sycophantic AI peer-review loops with **deterministic falsification gates** across the entire scientific lifecycle.

---

## Why Crucis?

Most AI-assisted research workflows fracture across four failure modes:
1. **Stage-0 Armchair Slop**: Unconstrained LLM brainstorming recombines trendy buzzwords (`Method A + Domain B`), hides unsolved oracles behind poetic nouns, omits compute-matched trivial baselines, and inflates self-scores *(Si, Yang & Hashimoto, ICLR 2025)*.
2. **Stage-1 SaaS Fragmentation & Chunked-PDF Loss**: Researchers bounce across paid subscriptions (**Undermind**, **ResearchRabbit**, **Scite**, **Elicit**, **SciSpace**) while chunked-PDF RAG drops equations, appendix ablations, and retraction notices.
3. **Stage-2/3 Silent Drift & Unverified Floors**: Code, tables, and prose drift apart across experimental rounds; models failing to beat **Exact Uniform Random** or **0-parameter priors** (or asymmetric `t=0` temperatures) slip into manuscripts undetected.
4. **Recursive AI-Review Contractive Drift**: Running repeated full-repo LLM critique loops weaponizes honest `Limitations` disclosures (*Limitation Boomerangs*), triggers cross-round flip-flops, and sands crisp scientific claims down into lawyerly stacked hedges.

Crucis solves all four in a single **MIT-licensed, keyless-first** architecture comprising **5 decoupled plugins**, **7 natural-intent skills**, **3 `crucis-*` subagents** (2 read-only anti-spoiler workers + 1 Artifact-First synthesizer), **12 standalone PEP-723 `uv` Python CLIs + 1 deterministic runtime packager**, **2 shared publication/accessibility Python resource modules**, and **1 parallel extraction workflow template**.

### Open-Stack Replacement for Fragmented Commercial SaaS (`$0` Subscription)

| Research Capability | Commercial SaaS | How Crucis Solves It Openly & Deterministically |
| :--- | :--- | :--- |
| **Deep Iterative Recall** | *Undermind* | Pre-registered inclusion/exclusion rubric + tri-framing query expansion + positive/negative SPECTER2 seed snowballing until `<10%` marginal hit saturation. |
| **Seed Lineage & Visual Maps** | *ResearchRabbit / Litmaps* | `scholarly_graph.py lineage` + `render_citation_map.py`: computes specificity-weighted co-cited roots, forward-citing active frontier, and SPECTER2 siblings into an offline interactive Timeline (`X = Year`) & Force HTML map. |
| **Citation Stance & Retractions** | *Scite* | `scholarly_graph.py citation-audit` & `tex-context`: inspects Semantic Scholar citing contexts, **extracts verbatim `\cite{}` sentences directly from arXiv `.tar.gz` LaTeX sources**, and checks OpenAlex + Crossref Retraction Watch. |
| **Full-Text Evidence Matrices** | *Elicit* | `unpack_paper_corpus.py` unpacks arXiv `.tar.gz` LaTeX (`fulltext.tex` + `tables.tex`) and OA PDFs with locked provenance tiers; parallel read-only extractors + `compile_evidence_matrix.py` emit `CSV`, `Markdown`, and Booktabs `.tex` (`not_run != 0 findings`). |
| **Synthesis & Manuscript Gates** | *SciSpace / Overleaf AI* | Bridges verified evidence directly into Schimel `OCAR`/`ABT` prose, single-source `\Metric{...}` macros (`compile_manuscript_metrics.py`), 5-Gate Assertion-Evidence figures (`figure_asset_atlas.py`), and pure-PDF cold-start blind review (`lint_manuscript_visuals.py`). |

---

## Lifecycle Architecture

```mermaid
flowchart LR
    S0["<b>Stage 0 · Ideation</b><br/><code>scientific-ideation</code><br/>Hamming Lever · Platt H1 vs H2<br/>TRIZ · ≤4h Kill Test · Cloud Pivot"]
    S1["<b>Stage 1 · Literature</b><br/><code>research-literature</code><br/>Lineage HTML Map · Stance/Retractions<br/>LaTeX Unpack · Booktabs Matrix · bib-verify"]
    S2["<b>Stage 2 · Computing</b><br/><code>scientific-computing</code><br/>Immutable data/raw (0444) · Tidy Data<br/>Google Style · NaN/RNG AST Audit · Floors"]
    S3["<b>Stage 3 · Writing &amp; Visuals</b><br/><code>scientific-writing</code> + <code>scientific-figures</code><br/>check-prereg · SSOT \\Metric{} · statcheck<br/>5-Gate Visuals · Pure-PDF Blind Pack"]
    RT["<b>On-Demand · AI Review Filter</b><br/><code>llm-review-triage</code> (0 B Always-On)<br/>Q1–Q5 Cross-Exam · Anchor CONTEST<br/>Settled/Fixed/Churn · Anti-Hedging Diff"]

    S0 <-->|"Anti-scoop &amp;<br/>baseline friction"| S1
    S0 -->|"Pre-registered<br/>kill test"| S2
    S2 -->|"Provenance JSON &amp;<br/>8-tuple P1/P2"| S3
    S1 <-->|"Intro / Related Work,<br/>H1→H2 pivot &amp; .bib"| S3
    S3 -.->|"External AI critique<br/>or cold-start PDF review"| RT
    RT -.->|"Verified survivors<br/>only"| S3
```

---

## 5 Plugins, 7 Skills & 3 Subagents

> **Zero-Breaking Naming Architecture**: Crucis serves as the unified suite brand (`v1.0.1`) and subagent namespace (`crucis-*`), while preserving natural-intent plugin and skill directory names (`scientific-ideation`, `scholarly-graph-audit`, `scientific-writing`, etc.) so host agents trigger them automatically from user intent with zero breaking changes.

### Plugin & Skill Matrix

| Stage | Plugin (`v1.0.1`) | Skills (`SKILL.md`) | Always-On Budget | Deterministic CLIs (`uv run`) |
| :--- | :--- | :--- | :---: | :--- |
| **Stage 0** | [`scientific-ideation`](./plugins/scientific-ideation/README.md) | `scientific-ideation` | `2,596 B` | `lint_research_ideas.py` · `research_status.py` |
| **Stage 1** | [`research-literature`](./plugins/research-literature/README.md) | `scholarly-graph-audit`<br/>`literature-evidence-workflow` | `2,509 B` | `scholarly_graph.py` · `render_citation_map.py`<br/>`unpack_paper_corpus.py` · `compile_evidence_matrix.py` |
| **Stage 2** | [`scientific-computing`](./plugins/scientific-computing/README.md) | `scientific-computing` | `3,260 B` | `scaffold_research_project.py` · `audit_scientific_python.py` |
| **Stage 3** | [`scientific-writing`](./plugins/scientific-writing/README.md) | `scientific-writing` *(auto-loads `scientific-figures`)*<br/>`scientific-figures` | `3,732 B` | `compile_manuscript_metrics.py` · `lint_manuscript_visuals.py`<br/>`figure_asset_atlas.py` *(+ `publication_rcparams.py`)* |
| **On-Demand** | [`llm-review-triage`](./plugins/llm-review-triage/README.md) | `llm-review-triage` | **`0 B`** *(none)* | `audit_review_and_hedging.py` |

*(Optional global router [`rules/GLOBAL_RESEARCH_ROUTER.md`](./rules/GLOBAL_RESEARCH_ROUTER.md): `3,700 B` `< 4,000 B`; 4-plugin `AGENTS.md` total: `12,097 B` `<= 18,500 B`; every YAML `description <= 355` chars.)*

### Context-Isolated `crucis-*` Subagents (2 Read-Only Workers + 1 Artifact-First Coordinator)

Both `.claude-plugin/agents/` (used by `install.sh --target claude`) and `plugins/*/agents/` (used by `/plugin marketplace add`) ship **identical security frontmatter and single-source prompt contracts**, while `pack_runtime.py --target antigravity` and `install.sh --target antigravity` automatically emit native Antigravity subagent frontmatter (`subagent: true`, `tools: [...]`). See [`docs/harnesses.md`](./docs/harnesses.md), [`docs/claude.md`](./docs/claude.md), and [`docs/codex.md`](./docs/codex.md) for host-specific details.

| Subagent | Role & Access Profile | Enforced Tool Policy | Key Scientific Guarantee |
| :--- | :--- | :--- | :--- |
| **`crucis-blind-referee`** | **Read-Only Cold-Start Referee** (`scientific-writing`) | `tools: [Read, Grep, Glob]` · `disallowedTools: [Write, Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` · Antigravity `[read_file]` | Operates **strictly inside an outside-repo `../<project>_blind_pdf_pack` directory** in an orthogonal model family; halts with `CONTAMINATED_BLIND_CONTEXT` on repo spoilers; enforces Step-0 `Paraphrase-First` (`0A`/`0B`) before 4 mathematical/table audits. |
| **`crucis-evidence-extractor`** | **Read-Only Single-Paper Extractor** (`research-literature`) | `tools: [Read, Grep, Glob]` · `disallowedTools: [Write, Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` · Antigravity `[read_file]` | Reads `tables.tex` + `fulltext.tex` / `fulltext.txt` / `abstract_only.txt` / `metadata_only.txt` in 800-line chunks; returns schema-locked JSON (`canonical_id`, `status`, locked `provenance_tier`, verbatim quote); never guesses unstated numbers. |
| **`crucis-synthesizer`** | **Artifact-First Coordinator & Compiler** (`research-literature`) | `tools: [Agent, Read, Grep, Glob, Write]` · `disallowedTools: [Edit, MultiEdit, Bash, NotebookEdit]` · `omitClaudeMd: true` | Coordinates bounded parallel batches (`<= 8` workers), retries failed workers once, stamps incomplete items `"status": "not_run"` (**`not_run != 0 findings`**), writes full artifacts to disk, and returns summaries of at most 12 lines. |

---

## Repository Structure

```text
crucis/
├── assets/crucis-logo.svg               # Vector Crucis v1.0.1 hero emblem (Light/Dark GitHub ready)
├── .claude-plugin/{marketplace.json, agents/crucis-*.md} # Claude Code marketplace & `omitClaudeMd: true` subagents
├── .codex-plugin/marketplace.json       # Codex CLI / OpenAI skill & subagent catalog
├── docs/{harnesses.md, claude.md, codex.md} # Cross-harness anti-spoiler isolation & Artifact-First guide
├── rules/GLOBAL_RESEARCH_ROUTER.md      # Optional Always-On Stage 0–3 global research router (--pin-global)
├── scripts/{install.sh, install_runtime.py, pack_runtime.py}  # Safe atomic installer & deterministic 4-target runtime packager
├── tests/test_suite.py                  # Full offline regression suite (Python 3.10+ verified)
└── plugins/
    ├── scientific-ideation/             # Stage 0: Problem Taste, Strong Inference, TRIZ & Kill Tests
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md
    │   └── skills/scientific-ideation/{SKILL.md, agents/openai.yaml, references/*, scripts/{lint_research_ideas.py, research_status.py}}
    ├── research-literature/             # Stage 1: Open Scholarly Graph, Stance/Retractions & Evidence Matrices
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md · agents/{crucis-evidence-extractor.md, crucis-synthesizer.md}
    │   └── skills/
    │       ├── scholarly-graph-audit/{SKILL.md, agents/openai.yaml, scripts/{scholarly_graph.py, render_citation_map.py}}
    │       └── literature-evidence-workflow/{SKILL.md, agents/openai.yaml, references/{ml_extraction_schemas.md, evidence_matrix_workflow_template.py}, scripts/{unpack_paper_corpus.py, compile_evidence_matrix.py}}
    ├── scientific-computing/            # Stage 2: Reproducible Scientific Python & Google Style AST Audit
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md
    │   └── skills/scientific-computing/{SKILL.md, agents/openai.yaml, references/*, scripts/{scaffold_research_project.py, audit_scientific_python.py}}
    ├── scientific-writing/              # Stage 3: Anti-Patchwork Writing, SSOT Metrics, Figures & Blind-PDF Gate
    │   ├── plugin.json · README.md · assets/logo.svg · rules/AGENTS.md · agents/crucis-blind-referee.md
    │   └── skills/
    │       ├── scientific-writing/{SKILL.md, agents/openai.yaml, references/*, scripts/{compile_manuscript_metrics.py, lint_manuscript_visuals.py}}
    │       └── scientific-figures/{SKILL.md, agents/openai.yaml, references/*, resources/{publication_rcparams.py, palette_accessibility.py}, scripts/figure_asset_atlas.py}
    └── llm-review-triage/               # On-Demand: Area-Chair Filter & Anti-Hedging Diff Guard (0 B Always-On)
        ├── plugin.json · README.md · assets/logo.svg
        └── skills/llm-review-triage/{SKILL.md, agents/openai.yaml, references/*, scripts/audit_review_and_hedging.py}
```

---

## Installation & Runtime Packaging

### 1. Prerequisite: `uv`
All 12 skill CLIs and `scripts/pack_runtime.py` declare inline [PEP 723](https://peps.python.org/pep-0723/) dependencies and execute in isolated ephemeral environments via `uv`—zero manual virtualenvs or `pip install` steps:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Install Across Coding & Research Agents (`scripts/install.sh`)
`scripts/install.sh` performs atomic staged swaps with signal-safe rollback, protects unmanaged or user-modified local skills unless `--force` is passed, strips development-only `test_scenarios.yaml` files, and converts subagent headers for native Antigravity discovery:

```bash
git clone https://github.com/lrgthu/crucis.git
cd crucis

# Google Antigravity (~/.gemini/config/plugins/ + native subagents + global router)
./scripts/install.sh --target antigravity --pin-global

# Claude Code (~/.claude/skills/ + ~/.claude/agents/crucis-*.md + ~/.claude/CLAUDE.md router)
./scripts/install.sh --target claude --pin-global

# OpenAI Codex CLI (~/.codex/skills/), Gemini CLI (~/.gemini/skills/), or Cursor (~/.cursor/skills/)
./scripts/install.sh --target codex
./scripts/install.sh --target gemini
./scripts/install.sh --target cursor

# Install across all local agent targets at once and run full runtime integrity check
./scripts/install.sh --target all --pin-global
./scripts/install.sh --target all --pin-global --check
```

SHA-256 manifests protect skills, plugins and Claude agents. A legacy install without valid hashes must match the staged files exactly. Back up any local changes before choosing `--force`. A skipped 32,768 B pin fails `--target codex --pin-global --check`. With `--target all`, the check reports `SKIPPED BY CAP` and continues checking the other hosts.

**Claude Code Plugin Marketplace** users can also add the repository directly (receiving the exact same `omitClaudeMd: true` and read-only `tools` restrictions):
```text
/plugin marketplace add lrgthu/crucis
```

### 3. Build Deterministic Distribution Bundles (`scripts/pack_runtime.py`)
Package clean, byte-reproducible `.zip` archives and directory bundles (`antigravity`, `claude`, `codex` with layout-rewritten manifest paths, and `openai`) verified for symlink confinement, normalized `0755`/`0644` modes, and internal Markdown links/anchors:

```bash
uv run python scripts/pack_runtime.py --check-only
uv run python scripts/pack_runtime.py --target all --output ./dist
```

---

## End-to-End CLI Quickstart (Zero API Keys)

All online queries in `research-literature` work **keyless out of the box**, caching responses in `~/.cache/research-literature/http_cache.sqlite3` (pass `--no-cache` for `:memory:` SQLite and auto-deleted ephemeral TeX extraction directories) and failing over across **Semantic Scholar → OpenAlex → Crossref (DOI) → arXiv `.tar.gz` LaTeX → OpenReview API v2**. Optional rate-limit keys (`S2_API_KEY`, `OPENALEX_API_KEY`, `CROSSREF_MAILTO`) in `~/.env` are picked up silently without ever reading untrusted `./.env` files.

### Stage 0 — Workspace Status Discovery, Strong-Inference Ideation & Murder Board
```bash
IDEATION_DIR="plugins/scientific-ideation/skills/scientific-ideation/scripts"

# Polymorphic Stage 0 -> 3 workspace inspector & shell-safe next-gate commands
uv run "$IDEATION_DIR/research_status.py" . --markdown

# Scaffold a compliant candidate-portfolio JSON template (refuses overwrite unless --force)
uv run "$IDEATION_DIR/lint_research_ideas.py" --init-template ./ideation/ideas_spec.json

# Audit competing hypotheses (H1 vs H2/H0), TRIZ false compromises, numeric kill rules, & Alon Pareto tiers
uv run "$IDEATION_DIR/lint_research_ideas.py" ./ideation/ideas_spec.json \
  --markdown-out ./ideation/murder_board.md \
  --strict
```

### Stage 1 — Citation Lineage Map, Stance/Retraction Audit, `.bib` Upgrade & Evidence Matrix
```bash
GRAPH_CLI="plugins/research-literature/skills/scholarly-graph-audit/scripts"
WF_CLI="plugins/research-literature/skills/literature-evidence-workflow/scripts"

# 1. Build seed lineage (co-cited roots, forward-citing frontier, SPECTER2 siblings) & interactive HTML map
uv run "$GRAPH_CLI/scholarly_graph.py" lineage \
  --seeds "arXiv:2305.18290" "arXiv:2203.02155" \
  --max-per-group 12 \
  --output ./literature/dpo_lineage.json

uv run "$GRAPH_CLI/render_citation_map.py" ./literature/dpo_lineage.json \
  --mode standalone \
  --title "RLHF & DPO Citation Lineage" \
  --output ./literature/dpo_citation_map.html

# 2. Audit citing stance, Crossref Retraction Watch, & verbatim arXiv LaTeX \cite{} sentences
uv run "$GRAPH_CLI/scholarly_graph.py" citation-audit "arXiv:2305.18290" \
  --max-citing 50 \
  --output ./literature/dpo_audit.json

uv run "$GRAPH_CLI/scholarly_graph.py" tex-context \
  --arxiv "2305.18290" \
  --query "ouyang" \
  --output ./literature/dpo_tex_cites.json

# 3. Verify .bib + recursive \input{} .tex citations; block hallucinations, venue/author tampering & retractions
uv run "$GRAPH_CLI/scholarly_graph.py" bib-verify \
  --bib references.bib \
  --tex-dir ./manuscript \
  --output-bib references_verified.bib \
  --report ./literature/bib_audit_report.json \
  --strict

# 4. Unpack arXiv .tar.gz LaTeX / OA PDFs, extract schema-locked rows, & compile CSV + Markdown + Booktabs .tex
uv run "$WF_CLI/unpack_paper_corpus.py" \
  --from-json ./literature/dpo_lineage.json \
  --max-papers 15 \
  --out-dir ./literature/corpus

# Have extraction workers write one row per paper to ./literature/extractions.json first.
# Use status=ok with included=true/false, or status=not_run with included=null.
uv run "$WF_CLI/compile_evidence_matrix.py" \
  ./literature/extractions.json \
  --manifest ./literature/corpus/corpus_manifest.json \
  --out-dir ./literature/matrix \
  --strict
```

### Stage 2 — Reproducible Scientific Python Scaffolding & Static AST Audit
```bash
SCICOMP_CLI="plugins/scientific-computing/skills/scientific-computing/scripts"

# Scaffold immutable data/raw/ (0444 guard) + src/ + PID-safe provenance runner + Google-docstring Ruff & pytest
uv run "$SCICOMP_CLI/scaffold_research_project.py" ./my-experiment --author "Your Lab"

# Audit Python code for NaN-unsafe bounds, global RNGs, unclosed figures/files, array truthiness, & >65-line functions
uv run "$SCICOMP_CLI/audit_scientific_python.py" --strict ./my-experiment
```

### Stage 3 — Pre-Reg Reconciliation, Single-Source `\Metric{...}`, Vector Figures & Pure-PDF Blind Pack
```bash
METRICS_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/compile_manuscript_metrics.py"
FIG_CLI="plugins/scientific-writing/skills/scientific-figures/scripts/figure_asset_atlas.py"
LINT_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/lint_manuscript_visuals.py"

# 1. Reconcile Stage-0 pre-registration vs. Stage-3 metrics (catches domain mismatch, dropped baselines & kill triggers)
# The KV example matches Stage 0. Omitting --domain kv creates an independent NSD example.
uv run "$METRICS_CLI" init-template ./results/metrics_registry.json --domain kv
uv run "$METRICS_CLI" check-prereg ./ideation/ideas_spec.json ./results/metrics_registry.json \
  --candidate-id idea_1_mechanism \
  --strict

# 2. Compile collision-safe \Metric{<id>} macros, verify random/0-param floors & LOCO stability, & run statcheck
# Supply your manuscript and compiled artifacts below. The diff needs two registry snapshots.
# Strict statcheck fails on zero tuples. Use --allow-empty only when you expect none.
uv run "$METRICS_CLI" compile ./results/metrics_registry.json \
  --tex ./manuscript \
  --tex-macros ./manuscript/generated/metrics_macros.tex \
  --strict
uv run "$METRICS_CLI" statcheck ./manuscript --check-grim --strict
uv run "$METRICS_CLI" diff ./results/metrics_round1.json ./results/metrics_round2.json

# 3. Auto-route visualizations, retrieve Oral/Spotlight layouts/TikZ/Bioicons, & audit CVD palettes and rendered pt sizes
uv run "$FIG_CLI" route --task "Design Figure 1 architecture diagram for sparse KV-cache transformer routing"
uv run "$FIG_CLI" fig1 --query "sparse routing" --tier oral,spotlight --include-rivals --limit 5
uv run "$FIG_CLI" tikz --query "attention" --limit 5
uv run "$FIG_CLI" bioicons --query "macaque cortex" --free-only
uv run "$FIG_CLI" audit-palette --mode qualitative --strict
uv run "$FIG_CLI" audit-render ./manuscript/figures/fig1_overview.pdf --strict

# 4. Lint prose <-> visuals, S-table entailment, superior rivals, PDF fonts/pages, & stage outside-repo blind-PDF pack
uv run "$LINT_CLI" ./manuscript \
  --pdf ./manuscript/main.pdf \
  --tex-log ./manuscript/main.log \
  --stage-blind-pdf-pack ../crucis_blind_pdf_pack \
  --strict
```
*(Important: Always stage `--stage-blind-pdf-pack` **outside** the manuscript repository and ancestor `AGENTS.md`/`CLAUDE.md`/`.git` trees—such as `../crucis_blind_pdf_pack`—so `outside_repo_context_verified` and cold-start subagent isolation hold strictly.)*

The visual linter loads `pypdf` through `uv`, checks the PDF page tree and stages neutral filenames. Regenerate older blind packs without SHA-256 hashes in a fresh directory.

### On-Demand — Area-Chair Triage & Anti-Hedging Diff Guard (`/llm-review-triage`)
```bash
TRIAGE_CLI="plugins/llm-review-triage/skills/llm-review-triage/scripts/audit_review_and_hedging.py"

# 1. Verify reviewer quotes & citations against manuscript + .bib, then validate 2-stage triage ledger
uv run "$TRIAGE_CLI" verify-review ./reviews/llm_review.md --tex ./manuscript --bib references.bib --strict
uv run "$TRIAGE_CLI" init-ledger ./reviews/round1_ledger.json
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/round1_ledger.json \
  --markdown-out ./reviews/round1_brief.md \
  --strict

# 2. On Round >= 2, link --prev-ledger to block cross-round flip-flop churn, then audit prose diff invariants
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/round2_ledger.json \
  --prev-ledger ./reviews/round1_ledger.json \
  --markdown-out ./reviews/round2_brief.md \
  --strict
uv run "$TRIAGE_CLI" diff-audit ./manuscript/before.tex ./manuscript/after.tex --lock-invariants --strict
```

---

## Companion Domain & Science Plugin Routing

When installed alongside domain knowledge bases or Google Antigravity's Science plugins, `GLOBAL_RESEARCH_ROUTER.md` and each `SKILL.md` coordinate a clean division of labor:

| Companion Plugin / KB | How Crucis Routes & Chains Into It |
| :--- | :--- |
| **`neuroscience-datasets`** *(Companion KB)* | Queried across **Stages 0 → 3** via `query_kb.py` to lock verified sample sizes ($N$), canonical holdout splits (`NSD shared1000`, `wheretheressmoke`, `TVSD`, `FALCON`), confound/leakage traps, noise-ceiling formulas (`ncsnr`, `SPE`, `cvPCA`, `co-bps`), and verified dataset BibTeX keys. |
| **`scientific-literature`** *(Official Plugin + Viewers)* | `unpack_paper_corpus.py` unpacks arXiv `.tar.gz`/`.tex` first and `scholarly_graph.py bib-verify` runs fast deterministic `.bib`/OpenReview checks; chains into **`paper-finder` + `paper-processing`** for non-arXiv PDFs, cropped 300-PPI figures, and `.xlsx`/`.csv` supplements, **`pubmed-database` / `literature-search-biorxiv` / `literature-search-europepmc`** for biomedical recall, **`citation-checker`** (+ `citation-check-viewer` sidecar) for full-PDF claim-entailment audits, and **`dataset-curator`** (+ `curated-dataset-viewer` sidecar) for interactive measurement tables. |
| **`genomics` · `chemistry` · `structural-biology`** | Routes variant/regulatory queries (`alphagenome-*`, `gnomad`, `clinvar`, `ensembl`, `gtex`), molecular/SAR workflows (`chembl`, `pubchem`, `rdkit`, `cheminformatics-*`), and 3D biomolecular visualization (**`biomolecular-structure-viewer` Mol\*** preferred when supported by host IDE, with `pymol` static fallback). |

---

## Methodological Foundations & Credits

All rules, prompts, schemas, and Python CLIs in Crucis are clean-room `MIT` implementations inspired by classic works in scientific methodology, reproducible computing, narrative architecture, visual perception, and open bibliometrics:

- **Problem Selection, Strong Inference & Ideation (Stage 0)**:
  - John R. Platt, *"Strong Inference,"* *Science* 146(3642), 347–353 (1964, `10.1126/science.146.3642.347`).
  - Richard W. Hamming, *"You and Your Research,"* Bellcore Colloquium Seminar (March 7, 1986).
  - Uri Alon, *"How To Choose a Good Scientific Problem,"* *Molecular Cell* 35(6), 726–728 (2009, `10.1016/j.molcel.2009.09.013`).
  - Zachary C. Lipton & Jacob Steinhardt, *"Troubling Trends in Machine Learning Scholarship,"* *ICML Debates* (2018) / *ACM Queue* 17(1), 45–77 (2019, `arXiv:1807.03341`).
  - Chenglei Si, Diyi Yang & Tatsunori Hashimoto, *"Can LLMs Generate Novel Research Ideas? A Large-Scale Human Study with 100+ NLP Researchers,"* *ICLR* (2025, `arXiv:2409.04109`).
- **Scientific Computing, Reproducibility & Engineering (Stage 2)**:
  - Greg Wilson et al., *"Best Practices for Scientific Computing,"* *PLOS Biology* 12(1): e1001745 (2014, `arXiv:1210.0530`, CC BY).
  - Greg Wilson et al., *"Good Enough Practices in Scientific Computing,"* *PLOS Computational Biology* 13(6): e1005510 (2017, `arXiv:1609.00037`, CC BY).
  - Google, *[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)* (CC BY 3.0).
- **Scientific Storytelling, Visual Auditing & Data Visualization (Stage 3)**:
  - Joshua Schimel, *Writing Science: How to Write Papers That Get Cited and Proposals That Get Funded* (Oxford University Press, 2012).
  - Margaret Cargill & Patrick O'Connor, *Writing Scientific Research Articles: Strategy and Steps* (3rd ed., Wiley-Blackwell, 2021).
  - Randy Olson, *Houston, We Have a Narrative: Why Science Needs Story* (University of Chicago Press, 2015).
  - George D. Gopen & Judith A. Swan, *"The Science of Scientific Writing,"* *American Scientist* 78(6), 550–558 (1990).
  - Jean-luc Doumont, *Trees, Maps, and Theorems: Effective Communication for Rational Minds* (Principiae, 2009).
  - Michael Alley, *The Craft of Scientific Writing* (4th ed., Springer, 2018) & *The Craft of Scientific Presentations* (2nd ed., Springer, 2013).
  - Felice C. Frankel & Angela H. DePace, *Visual Strategies: A Practical Guide to Graphics for Scientists and Engineers* (Yale University Press, 2012).
  - Claus O. Wilke, *Fundamentals of Data Visualization* (O'Reilly Media, 2019).
  - Nicolas P. Rougier, Michael Droettboom & Philip E. Bourne, *"Ten Simple Rules for Better Figures,"* *PLOS Computational Biology* 10(9): e1003833 (2014, CC BY 4.0).
  - Masataka Okabe & Kei Ito, *Color Universal Design (CUD)* palette (2008).
- **Open Scholarly Infrastructure (Stage 1)**:
  - [Semantic Scholar Academic Graph & Recommendations API](https://www.semanticscholar.org/product/api) (AI2 / SPECTER2), [OpenAlex](https://openalex.org/), [Crossref REST API & Retraction Watch](https://www.crossref.org/documentation/retrieve-metadata/rest-api/), [OpenReview API v2](https://docs.openreview.net/), and [arXiv](https://info.arxiv.org/help/api/index.html). Please respect each provider's API terms of service and individual paper licenses.

---

## Verification & License

Run the full offline validation matrix locally before contributing:
```bash
bash -n scripts/install.sh
uvx ruff check plugins scripts tests
uv run python plugins/scientific-computing/skills/scientific-computing/scripts/audit_scientific_python.py --strict plugins/
uv run python scripts/pack_runtime.py --check-only
uv run tests/test_suite.py
```

Released under the [MIT License](./LICENSE).
