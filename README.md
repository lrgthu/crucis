# Crucis — Scientific Research Skills

**English** | [中文文档 (README_zh.md)](./README_zh.md)

[![CI](https://github.com/lrgthu/scientific-research-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/lrgthu/scientific-research-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20(uv)-3776AB.svg)](https://docs.astral.sh/uv/)
[![Agent Skills](https://img.shields.io/badge/Standard-SKILL.md%20%2B%20AGENTS.md-10B981.svg)](#installation)

An end-to-end, **zero-subscription Strong-Inference scientific research skill suite** (*Experimentum Crucis*) for coding and research agents (**Google Antigravity**, **Claude Code**, **OpenAI Codex CLI**, **Gemini CLI**, and **Cursor**).

Most AI research workflows break in the middle: researchers juggle naive LLM armchair "brainstorming" at the start, fragmented paid SaaS tabs (**Undermind**, **ResearchRabbit**, **Scite**, **Elicit**, **SciSpace**) in literature review, ad-hoc unseeded experiment scripts in coding, patchwork LLM prose edits, and unfiltered multi-round AI referee critiques that sand off a paper's soul into defensive disclaimers. **`Crucis`** (`scientific-research-skills`) unifies the **Stage 0 → Stage 3** scientific method plus a **standalone on-demand AI-review filter** into **five decoupled plugins** (`7` natural-intent skills, `3` `crucis-*` read-only anti-spoiler subagents, `12` standalone `uv` Python CLIs + `1` deterministic runtime packager, `1` Matplotlib publication helper module, and `1` parallel workflow template):

```text
Raw Curiosity / Seed Papers / Observed Anomaly
 │
 ├──► [0. scientific-ideation]   (Stage 0: Problem Taste, Strong Inference & Rapid Falsification)
 │     └── scientific-ideation:
 │          • Hamming Attack Vector ("Why Now?") & Alon 2D `Feasibility × Knowledge Gain` Pareto Frontier
 │          • Platt Competing Hypotheses (H1 vs. H2/H0), TRIZ False-Compromise vs. Theoretical-Invariant Separation & Anti-Slop Guardrails (Si et al. ICLR 2025)
 │          • Exact Operator + Iso-Compute Baseline + <=4h Crucial Kill Test + Cloud Pivot (`lint_research_ideas.py`, `research_status.py`)
 │
 ├──► [1. research-literature]   (Stage 1: 100% Open Scholarly Graph & Full-Text Evidence — $0 SaaS)
 │     ├── scholarly-graph-audit:
 │     │    • Seed-to-Lineage Graph (Co-Cited Roots + Coupling Frontier + SPECTER2 Siblings)
 │     │    • Interactive HTML Citation Map (Timeline X=Year & Force Network, Offline-Ready)
 │     │    • Smart Citation Stance & Retraction Audit (S2 Contexts + arXiv .tex \cite{} + Crossref)
 │     │    • Zero-Hallucination .bib Verifier & Preprint-to-Published Venue Upgrader
 │     └── literature-evidence-workflow:
 │          • Iterative Multi-Hop Deep Recall with Positive/Negative Seeds (Undermind Pattern)
 │          • Local arXiv .tar.gz LaTeX / OA PDF Unpacker + Read-Only Parallel Subagents (`crucis-evidence-extractor`, `crucis-synthesizer`, `not_run != 0 findings`)
 │
 ├──► [2. scientific-computing]  (Stage 2: Reproducible Engineering & Google-Style Scientific Python)
 │     └── scientific-computing:
 │          • Canonical Layout (`data/raw/` Immutable (`0444` files) -> `src/` Guts -> `scripts/` Drivers -> `results/`)
 │          • Tidy Data, Config-Hashed Semantic Naming, & Provenance JSON Sidecars (`scaffold_research_project.py`)
 │          • Google Python Style Adapted for NumPy/SciPy/PyTorch/JAX (`NaN`-Safe Guards, `.size` Truthiness, §3.16.5 Math)
 │          • Analytical/Conservation Oracles, Isolated `default_rng`, & AST Static Auditor (`audit_scientific_python.py`)
 │
 └──► [3. scientific-writing]    (Stage 3: Manuscript Architecture & Publication Visuals — Bidirectional ⇄ Bridge)
       ├── scientific-writing:   (Automatically co-invokes `scientific-figures` on every writing/revision task)
       │    • Conditional Literature Bridge (Calls back to [1] for Intro/Related Work, H1->H2 Pivots & .bib Verify)
       │    • Anti-Patchwork Holistic Reconstruction Protocol (Zero Factual/LaTeX Regression)
       │    • Narrative Spectrum (`AAA/ABT/DHY`), Dobzhansky Theme, `iABT->cABT->kABT`, Null-Result Reframing & Talks
       │    • Stage-0 -> Stage-3 Pre-Registration Drift Reconciliation (`check-prereg`) + `P1/P2` + Random/0-Param Floor Meltdown Fuse + `t=0` Scale/Construct Lock (`compile_manuscript_metrics.py`)
       │    • Multi-Root `Companion Table~S*` Entailment, Superior-Rival Check & `Paraphrase-First` Anti-Spoiler Blind-PDF Referee (`crucis-blind-referee`, `lint_manuscript_visuals.py`)
       │    • Macro Storytelling (Schimel OCAR / Telegraphed OCAR / ABDCE / LDR / Hourglass / Rebuttals)
       │    • Reader-Expectation Mechanics (Gopen & Swan Topic -> Action Verb -> Stress + SCFL + De-Slop)
       └── scientific-figures:
            • 5-Gate Figure/Table Assertion-Evidence Audit (Doumont + Alley + Frankel & DePace + Cargill/Schimel)
            • Auto-Routed ML & Neuroscience Visual Stack (`figure_asset_atlas.py`: Fig1-Atlas + OpenTikZ + Bioicons + ggseg/yabplot/pycortex/mne)
            • Perceptual & Scale Laws (Wilke Ch. 1–29 + Rougier Ten Simple Rules + Hero-Panel + `adjustText`)
            • Okabe–Ito CVD-Safe Palettes, Exact Journal Widths, & Clean Booktabs Tables

 [Standalone On-Demand: llm-review-triage]  (0 Plugin-Level Always-On Rule Files — Invoked ONLY on External AI Reviews / `/llm-review-triage`)
  └── llm-review-triage:
       • Pre-Gate -1 Self-Falsification Audit + Soul Lock + Uncontestable `COMPREHENSION_GAP` + Verifiable `manuscript_evidence_anchor` (`CONTEST` vs. `ESCALATE_TO_AUTHOR`)
       • Cross-Round `Settled / Fixed / Churn` State Machine (`--prev-ledger`), Round >= 3 Hard-Stop & Anti-Hedging Diff Auditor (`audit_review_and_hedging.py`)
```

---

## Why Native Open-Stack Skills Over Fragmented SaaS?

| Capability | Typical Commercial SaaS | How `scientific-research-skills` Solves It Openly |
| :--- | :--- | :--- |
| **Deep Iterative Discovery** | *Undermind* | Multi-framing query expansion + strict pre-registered screening rubric + positive/negative SPECTER2 seed snowballing until $<10\%$ marginal hit saturation. |
| **Seed Lineage & Visual Maps** | *ResearchRabbit 2.0 / Litmaps* | `scholarly_graph.py lineage` + `render_citation_map.py`: computes specificity-weighted co-cited roots, active citing frontier, and SPECTER2 siblings, compiling an interactive Timeline/Force HTML map. |
| **Citation Stance & Retractions** | *Scite* | `scholarly_graph.py citation-audit` & `tex-context`: pulls S2 verbatim citing `contexts`/`intents`, **automatically extracts exact `\cite{}` sentences from citing arXiv `.tex` sources**, and checks OpenAlex + Crossref (Retraction Watch). |
| **Structured Evidence Tables** | *Elicit* | `unpack_paper_corpus.py` flattens arXiv `.tar.gz` LaTeX (`fulltext.tex` + `tables.tex` — zero PDF chunking loss!) for parallel subagent extraction into `CSV`, `Markdown`, and Booktabs `.tex`. |
| **Library RAG & Drafting** | *SciSpace* | Replaces lossy PDF-chunk RAG and generic gap-spotting clichés with local LaTeX/full-text inspection bridged directly into Schimel `OCAR` Funnels and taxonomic `Related Work`. |

---

## Repository Structure

```text
scientific-research-skills/
├── .claude-plugin/{marketplace.json, agents/crucis-*.md} # Claude Code marketplace & `omitClaudeMd: true` read-only subagent adapters
├── .codex-plugin/marketplace.json       # Codex CLI / OpenAI skill & subagent catalog
├── docs/{harnesses.md, claude.md, codex.md} # Cross-harness subagent anti-spoiler isolation & Artifact-First guide
├── rules/GLOBAL_RESEARCH_ROUTER.md      # Optional Always-On Stage 0–3 global research router (--pin-global)
├── scripts/{install.sh, pack_runtime.py}# Cross-agent installer & deterministic runtime ZIP packager
└── plugins/
    ├── scientific-ideation/             # Plugin 0: Problem Taste, Strong Inference & Pareto Ideation
    │   ├── plugin.json
    │   ├── rules/AGENTS.md              # Anti-armchair-slop, competing hypotheses & 1–4h kill-test rules
    │   └── skills/
    │       └── scientific-ideation/
    │           ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │           ├── references/{problem-taste-and-pareto-selection.md, strong-inference-and-anti-slop-audit.md, crucial-experiment-and-murder-board.md}
    │           └── scripts/{lint_research_ideas.py, research_status.py}
    ├── research-literature/             # Plugin 1: Literature Graph, Audit & Evidence Matrices
    │   ├── plugin.json · agents/{crucis-evidence-extractor.md, crucis-synthesizer.md}
    │   ├── rules/AGENTS.md              # Zero-hallucination .bib, retraction & provenance guardrails
    │   └── skills/
    │       ├── scholarly-graph-audit/
    │       │   ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │       │   └── scripts/{scholarly_graph.py, render_citation_map.py}
    │       └── literature-evidence-workflow/
    │           ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │           ├── references/{ml_extraction_schemas.md, evidence_matrix_workflow_template.py}
    │           └── scripts/{unpack_paper_corpus.py, compile_evidence_matrix.py}
    ├── scientific-computing/            # Plugin 2: Reproducible Scientific Python & Google Style
    │   ├── plugin.json
    │   ├── rules/AGENTS.md              # Read-only raw data, NaN-safe guards, RNG & Google Style rules
    │   └── skills/
    │       └── scientific-computing/
    │           ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │           ├── references/{project-data-and-reproducibility.md, google-python-scientific-style.md, testing-profiling-and-numerical-rigor.md}
    │           └── scripts/{scaffold_research_project.py, audit_scientific_python.py}
    ├── scientific-writing/              # Plugin 3: Scholarly Writing & Publication Figures
    │   ├── plugin.json · agents/crucis-blind-referee.md
    │   ├── rules/AGENTS.md              # Scope gates + Anti-Patchwork & Proportional-Ink rules
    │   └── skills/
    │       ├── scientific-writing/
    │       │   ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │       │   ├── scripts/{compile_manuscript_metrics.py, lint_manuscript_visuals.py}
    │       │   └── references/{macro-structure-and-sections.md, micro-style-flow-and-condensing.md, scfl-editing-and-examples.md, cross-artifact-consistency-audit.md}
    │       └── scientific-figures/
    │           ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
    │           ├── scripts/figure_asset_atlas.py
    │           ├── references/{figure-table-assertion-evidence-audit.md, ml-and-neuroscience-figure-workflows.md, chart-directory-and-encodings.md, design-principles-tables-and-storytelling.md}
    │           └── resources/publication_rcparams.py
    └── llm-review-triage/               # Standalone On-Demand Plugin: Area-Chair Filter for AI Reviews
        ├── plugin.json                  # (Intentionally NO rules/AGENTS.md -> 0 plugin-level Always-On rule files)
        └── skills/
            └── llm-review-triage/
                ├── SKILL.md · agents/openai.yaml · test_scenarios.yaml
                ├── references/{lrm-critic-pathologies-and-ac-triage.md, anti-hedging-and-soul-preservation.md}
                └── scripts/audit_review_and_hedging.py
```

---

## Installation

### Prerequisite: `uv` (for Python CLI tools)
All 12 standalone skill CLI scripts (plus `scripts/pack_runtime.py`) use inline [PEP 723](https://peps.python.org/pep-0723/) metadata and manage isolated environments automatically via `uv`—no manual `pip install` or virtual environment setup required (`evidence_matrix_workflow_template.py` runs inside `run_workflow`-capable hosts; see [docs/harnesses.md](./docs/harnesses.md) for cross-harness subagent anti-spoiler flags):
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Quick Install Across Agents

Clone this repository and run `scripts/install.sh`:
```bash
git clone https://github.com/lrgthu/scientific-research-skills.git
cd scientific-research-skills

# Install for Google Antigravity (~/.gemini/config/plugins/) and pin global default research router
./scripts/install.sh --target antigravity --pin-global

# Install skills for Claude Code (~/.claude/skills/), Codex (~/.codex/skills/), Gemini CLI (~/.gemini/skills/), or Cursor (~/.cursor/skills/)
./scripts/install.sh --target claude --pin-global
./scripts/install.sh --target codex
./scripts/install.sh --target gemini
./scripts/install.sh --target cursor

# Install everywhere at once, pin global Always-On research routing, and verify status
./scripts/install.sh --target all --pin-global
./scripts/install.sh --target all --pin-global --check
```

For **Claude Code Plugin Marketplace** users, you can also register the repository directly:
```text
/plugin marketplace add lrgthu/scientific-research-skills
```

---

## Standalone CLI Quickstart (Zero API Keys Required)

Every online query subcommand in `research-literature` works out of the box **without API keys**—caching HTTP responses locally in `~/.cache/research-literature/http_cache.sqlite3` (`--no-cache` runs purely in memory) and automatically falling back across **Semantic Scholar → OpenAlex → Crossref (DOI) → arXiv LaTeX source → OpenReview API v2** whenever public rate limits are encountered (`render_citation_map.py` and `compile_evidence_matrix.py` compile local JSON inputs completely offline).

### 1. Map Citation Lineage & Render an Interactive Graph (ResearchRabbit + Litmaps)
```bash
GRAPH_CLI="plugins/research-literature/skills/scholarly-graph-audit/scripts"

uv run "$GRAPH_CLI/scholarly_graph.py" lineage \
  --seeds "arXiv:2305.18290" "arXiv:2203.02155" \
  --max-per-group 12 \
  --output ./literature/dpo_lineage.json

uv run "$GRAPH_CLI/render_citation_map.py" ./literature/dpo_lineage.json \
  --mode standalone \
  --title "RLHF & DPO Citation Lineage" \
  --output ./literature/dpo_citation_map.html
```

### 2. Audit In-Text Citation Stance, LaTeX `\cite{}` Sentences & Retractions (Scite Pattern)
```bash
# Corpus-wide citation context + Crossref Retraction Watch audit
uv run "$GRAPH_CLI/scholarly_graph.py" citation-audit "arXiv:2305.18290" \
  --max-citing 50 \
  --output ./literature/dpo_audit.json

# Extract verbatim \cite{} sentences + resolved bibliography keys directly from any arXiv .tar.gz source
uv run "$GRAPH_CLI/scholarly_graph.py" tex-context \
  --arxiv "2305.18290" \
  --query "ouyang" \
  --output ./literature/dpo_tex_cites.json
```

### 3. Verify `.bib` Files, Lint `.tex` Citations, Catch Hallucinations & Upgrade Stale Preprints
```bash
uv run "$GRAPH_CLI/scholarly_graph.py" bib-verify \
  --bib references.bib \
  --tex-dir ./manuscript \
  --output-bib references_verified.bib \
  --report ./literature/bib_audit_report.json
```
- Flags fabricated/unresolvable entries as `UNVERIFIED_HALLUCINATION_RISK` and author collisions as `METADATA_AUTHOR_MISMATCH`.
- Flags retracted/withdrawn works via OpenAlex `is_retracted`, Crossref Retraction Watch, and OpenReview (`RETRACTED_OR_WITHDRAWN`).
- Upgrades stale `arXiv` `@misc` entries to peer-reviewed venue records across Crossref, OpenAlex, and **OpenReview** (`UPGRADE_AVAILABLE_TO_PUBLISHED`, e.g., NeurIPS/ICLR/ICML/TMLR) while preserving your existing BibTeX citation keys.
- Audits `.tex` manuscripts for undefined `[?]` citations (`undefined_cite_keys_in_tex`), duplicate papers under multiple keys (`duplicate_work_keys`), and unused `.bib` entries.

### 4. Unpack arXiv LaTeX Corpus & Compile Booktabs Evidence Matrices (Elicit++)
```bash
WF_CLI="plugins/research-literature/skills/literature-evidence-workflow/scripts"

uv run "$WF_CLI/unpack_paper_corpus.py" \
  --from-json ./literature/dpo_lineage.json \
  --max-papers 15 \
  --out-dir ./literature/corpus

# Extract structured JSON rows per manifest entry (subagents or evidence_matrix_workflow_template.py), then compile CSV + Markdown + Booktabs .tex:
uv run "$WF_CLI/compile_evidence_matrix.py" \
  ./literature/extractions.json \
  --manifest ./literature/corpus/corpus_manifest.json \
  --out-dir ./literature/matrix
```

### 5. Scaffold a Reproducible Scientific Python Repo & Run Static Scientific/Google-Style Audits
```bash
SCICOMP_CLI="plugins/scientific-computing/skills/scientific-computing/scripts"

# Scaffold src/ + immutable data/raw/ (0444 files) + Google-docstring Ruff + pytest + config-hashed provenance runner
uv run "$SCICOMP_CLI/scaffold_research_project.py" ./my-experiment --author "Your Lab"

# Audit any research codebase for NaN range traps, global RNGs, mutable defaults, array truthiness, & Google Style
uv run "$SCICOMP_CLI/audit_scientific_python.py" --strict ./my-experiment
```

### 6. Inspect Lifecycle Stage & Pareto-Rank Candidate Research Ideas (Stage-0 Strong Inference & Murder Board)
```bash
IDEATION_DIR="plugins/scientific-ideation/skills/scientific-ideation/scripts"

# Polymorphic Stage 0 -> 3 workspace status discovery & exact next-gate recommendations
uv run "$IDEATION_DIR/research_status.py" . --markdown

# Generate a structured candidate-portfolio JSON template
uv run "$IDEATION_DIR/lint_research_ideas.py" --init-template ./ideation/candidate_ideas.json

# Validate competing hypotheses, TRIZ false compromises, anti-slop terminology, & kill conditions
uv run "$IDEATION_DIR/lint_research_ideas.py" ./ideation/candidate_ideas.json \
  --markdown-out ./ideation/ideation_murder_board.md \
  --strict
```

### 7. Triage External Reasoning-Model Reviews & Guard Diffs Against Defensive Hedging (`/llm-review-triage`)
```bash
TRIAGE_CLI="plugins/llm-review-triage/skills/llm-review-triage/scripts/audit_review_and_hedging.py"

# Fact-check reviewer citations/quotes, then scaffold & validate an Area-Chair triage ledger (pass --prev-ledger on Round >= 2)
uv run "$TRIAGE_CLI" verify-review ./reviews/llm_review.md --tex ./manuscript --bib references.bib --strict
uv run "$TRIAGE_CLI" init-ledger ./reviews/triage_ledger.json
uv run "$TRIAGE_CLI" summarize-ledger ./reviews/triage_ledger.json --markdown-out ./reviews/review_triage_brief.md --strict

# Audit a manuscript diff before/after review edits to block stacked hedge chains, scar tissue, & dropped invariants
uv run "$TRIAGE_CLI" diff-audit ./manuscript/before.tex ./manuscript/after.tex --lock-invariants --strict
```

### 8. Reconcile Stage-0 Pre-Registration, Compile Single-Source `\Metric{...}` Macros & Auto-Route Figures
```bash
METRICS_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/compile_manuscript_metrics.py"
FIG_CLI="plugins/scientific-writing/skills/scientific-figures/scripts/figure_asset_atlas.py"
LINT_CLI="plugins/scientific-writing/skills/scientific-writing/scripts/lint_manuscript_visuals.py"

# Reconcile Stage-0 pre-registration vs. Stage-3 metrics, compile LaTeX \Metric{<id>} macros, & run statcheck/GRIM
uv run "$METRICS_CLI" init-template ./results/metrics_registry.json
uv run "$METRICS_CLI" check-prereg ./ideation/candidate_ideas.json ./results/metrics_registry.json --candidate-id idea_1_mechanism --tex ./manuscript --strict
uv run "$METRICS_CLI" compile ./results/metrics_registry.json --tex ./manuscript --tex-macros ./manuscript/generated/metrics_macros.tex --strict
uv run "$METRICS_CLI" statcheck ./manuscript --check-grim --strict
uv run "$METRICS_CLI" diff ./results/metrics_round1.json ./results/metrics_round2.json

# Auto-route a visualization task, search exemplars/templates/icons, & audit rendered vector typography/palettes
uv run "$FIG_CLI" route --task "Design Figure 1 architecture diagram for sparse KV-cache transformer routing"
uv run "$FIG_CLI" fig1 --query "sparse routing" --tier oral,spotlight --include-rivals --limit 5
uv run "$FIG_CLI" tikz --query "attention" --limit 5
uv run "$FIG_CLI" bioicons --query "macaque cortex" --free-only
uv run "$FIG_CLI" audit-palette --mode qualitative
uv run "$FIG_CLI" audit-render ./manuscript/figures/fig1_overview.pdf --strict

# Lint multi-root main.tex + supplementary.tex for orphan/out-of-order visuals, S-table entailment, rivals, PDF fonts, & blind-PDF pack
uv run "$LINT_CLI" ./manuscript \
  --pdf ./manuscript/main.pdf \
  --tex-log ./manuscript/main.log \
  --stage-blind-pdf-pack ./scratch/blind_pdf_pack \
  --strict
```

*(Optional Rate-Limit Keys)*: For heavy batch workloads, literature scripts automatically pick up `S2_API_KEY`, `OPENALEX_API_KEY`, and `CROSSREF_MAILTO` from `~/.env` if defined.

---

## Companion Domain & Official Science Plugin Routing

When installed alongside companion domain knowledge bases or Google Antigravity's official Science plugins, `GLOBAL_RESEARCH_ROUTER.md` and each `SKILL.md` coordinate a clean, zero-overlap division of labor:

| Companion Plugin / KB | How `scientific-research-skills` Routes & Chains Into It |
| :--- | :--- |
| **`neuroscience-datasets`** *(Companion KB)* | Automatically queried in **Stage 0 (`scientific-ideation`)**, **Stage 1 (`scholarly-graph-audit`)**, **Stage 2 (`scientific-computing`)**, and **Stage 3 (`scientific-figures`)** via `query_kb.py` to lock verified sample sizes ($N$), canonical holdout splits (`NSD shared1000`, `TVSD`, `FALCON`), confound/leakage guards, noise-ceiling formulas, and dataset BibTeX keys. |
| **`scientific-literature`** *(Official Plugin + Viewers)* | `unpack_paper_corpus.py` handles arXiv `.tar.gz`/`.tex` LaTeX first and `scholarly_graph.py bib-verify` runs fast deterministic `.bib`/OpenReview checks; chains into **`paper-finder` + `paper-processing`** for non-arXiv PDFs, cropped 300-PPI figures, and `.xlsx`/`.csv` supplements, **`pubmed-database` / `literature-search-biorxiv` / `literature-search-europepmc`** for biomedical recall, **`citation-checker`** (+ `citation-check-viewer` when supported by host IDE) for full-PDF claim-entailment audits, and **`dataset-curator`** (+ `curated-dataset-viewer` when supported by host IDE) for interactive data tables. |
| **`genomics` · `chemistry` · `structural-biology`** | Routes variant/regulatory queries (`alphagenome-*`, `gnomad`, `clinvar`, `ensembl`, `gtex`), molecular/SAR workflows (`chembl`, `pubchem`, `rdkit`, `cheminformatics-*`), and 3D biomolecular visualization (**`biomolecular-structure-viewer` Mol\*** preferred when supported by host IDE, with `pymol` static fallback). |

---

## Methodological Foundations & Credits

The rules, workflows, and presets in this repository are clean-room operationalizations inspired by foundational works in scientific inquiry, scientific computing, scientific communication, data visualization, and open bibliometrics:

- **Problem Selection, Strong Inference & Research Ideation**:
  - John R. Platt, *"Strong Inference,"* *Science* 146(3642), 347–353 (1964, `10.1126/science.146.3642.347`).
  - Richard W. Hamming, *"You and Your Research,"* Bell Communications Research Colloquium Seminar (March 7, 1986).
  - Uri Alon, *"How To Choose a Good Scientific Problem,"* *Molecular Cell* 35(6), 726–728 (2009, `10.1016/j.molcel.2009.09.013`).
  - Zachary C. Lipton & Jacob Steinhardt, *"Troubling Trends in Machine Learning Scholarship,"* *ICML Debates* (2018) / *ACM Queue* 17(1), 45–77 (2019, `arXiv:1807.03341`).
  - Chenglei Si, Diyi Yang & Tatsunori Hashimoto, *"Can LLMs Generate Novel Research Ideas? A Large-Scale Human Study with 100+ NLP Researchers,"* *ICLR* (2025, `arXiv:2409.04109`).

- **Scientific Computing, Reproducibility & Python Engineering**:
  - Greg Wilson, D. A. Aruliah, C. Titus Brown, Neil P. Chue Hong, Matt Davis, Richard T. Guy, Steven H. D. Haddock, Kathryn D. Huff, Ian M. Mitchell, Mark D. Plumbley, Ben Waugh, Ethan P. White & Paul Wilson, *"Best Practices for Scientific Computing,"* *PLOS Biology* 12(1): e1001745 (2014, `arXiv:1210.0530`, CC BY).
  - Greg Wilson, Jennifer Bryan, Karen Cranston, Justin Kitzes, Lex Nederbragt & Tracy K. Teal, *"Good Enough Practices in Scientific Computing,"* *PLOS Computational Biology* 13(6): e1005510 (2017, `arXiv:1609.00037`, CC BY).
  - Google, *[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)* (CC BY 3.0).

- **Scientific Storytelling & Prose Architecture**:
  - Joshua Schimel, *Writing Science: How to Write Papers That Get Cited and Proposals That Get Funded* (Oxford University Press, 2012).
  - Margaret Cargill & Patrick O'Connor, *Writing Scientific Research Articles: Strategy and Steps* (3rd ed., Wiley-Blackwell, 2021).
  - Randy Olson, *Houston, We Have a Narrative: Why Science Needs Story* (University of Chicago Press, 2015).
  - George D. Gopen & Judith A. Swan, *"The Science of Scientific Writing,"* *American Scientist* 78(6), 550–558 (1990).
- **Assertion-Evidence Visual Auditing, Data Visualization & Publication Tables**:
  - Jean-luc Doumont, *Trees, Maps, and Theorems: Effective Communication for Rational Minds* (Principiae, 2009).
  - Michael Alley, *The Craft of Scientific Writing* (4th ed., Springer, 2018) & *The Craft of Scientific Presentations* (2nd ed., Springer, 2013).
  - Felice C. Frankel & Angela H. DePace, *Visual Strategies: A Practical Guide to Graphics for Scientists and Engineers* (Yale University Press, 2012).
  - Claus O. Wilke, *Fundamentals of Data Visualization* (O'Reilly Media, 2019).
  - Nicolas P. Rougier, Michael Droettboom & Philip E. Bourne, *"Ten Simple Rules for Better Figures,"* *PLOS Computational Biology* 10(9): e1003833 (2014, CC BY 4.0).
  - Masataka Okabe & Kei Ito, *Color Universal Design (CUD)* palette (2008).
- **Open Scholarly Infrastructure**:
  - [Semantic Scholar Academic Graph & Recommendations API](https://www.semanticscholar.org/product/api) (AI2 / SPECTER2), [OpenAlex](https://openalex.org/), [Crossref REST API & Retraction Watch](https://www.crossref.org/documentation/retrieve-metadata/rest-api/), [OpenReview API v2](https://docs.openreview.net/), and [arXiv](https://info.arxiv.org/help/api/index.html). Please respect each provider's API terms of service and individual paper licenses.

---

## License

Released under the [MIT License](./LICENSE).
