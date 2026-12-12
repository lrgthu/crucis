---
name: scientific-ideation
description: >-
  Stage-0 scientific problem selection, competing-hypothesis design, anti-scoop
  grounding, Alon Pareto ranking, and 1–4 hour crucial falsification tests
  (Platt, Hamming, Alon, Lipton & Steinhardt, Si et al.). Use when brainstorming
  or critiquing research ideas, formulating hypotheses, or ranking candidate
  directions before coding.
---

# Scientific Ideation, Problem Taste & Strong Inference Skill (Stage 0)

> **Core Premise**: Unconstrained LLM brainstorming recombines buzzwords (`Method A + Domain B`), collapses onto near-duplicates, hides impossible oracle sub-steps behind poetic labels, and inflates self-ratings *(Si, Yang & Hashimoto, ICLR 2025, `arXiv:2409.04109`)*. Strong ideas start from **verified baseline friction**, an explicit **Hamming Attack Vector**, **Platt's competing hypotheses ($H_1$ vs. $H_2/H_0$)**, and a **$\le 4\text{h}$ Crucial Experiment** designed to *falsify* weak ideas early.

## Task Routing & Executable CLI

| Task | Reference to Read | CLI Command (`<SKILL_DIR>/scripts/`) |
| :--- | :--- | :--- |
| **Inspect workspace lifecycle stage & next gates** | — | `uv run "<SKILL_DIR>/scripts/research_status.py" . --markdown` |
| **Scouting directions & Pareto ranking** | [problem-taste-and-pareto-selection.md](./references/problem-taste-and-pareto-selection.md) | `uv run "<SKILL_DIR>/scripts/lint_research_ideas.py" --init-template ./ideation/ideas_spec.json` |
| **Hypothesis forks, TRIZ & anti-slop filtering** | [strong-inference-and-anti-slop-audit.md](./references/strong-inference-and-anti-slop-audit.md) | `uv run "<SKILL_DIR>/scripts/lint_research_ideas.py" ./ideation/ideas_spec.json --strict` |
| **Kill test, Murder Board & Cloud Pivot** | [crucial-experiment-and-murder-board.md](./references/crucial-experiment-and-murder-board.md) | `uv run "<SKILL_DIR>/scripts/lint_research_ideas.py" ./ideation/ideas_spec.json --markdown-out ./ideation/murder_board.md --strict` |

*(Use only workspace subdirectories or your session scratch directory for outputs. A failed `--strict` audit leaves `--markdown-out` untouched. Inspect the JSON findings and rerun before using a ranking.)*

---

## Mandatory 5-Phase Workflow

### Phase 1: Anchor Constraints & Mine Live Friction (`Stage 0 ⇄ Stage 1`)
1. **Calibrate Resource Envelope (Alon 2009 · Si et al. F5)**: Lock compute budget, timeline, and available data/simulators first. Never propose cluster-scale runs or human annotation campaigns outside the user's budget.
2. **Verify Live Prior Art (`scholarly-graph-audit` + `literature-evidence-workflow`)**:
   - Run `scholarly_graph.py lineage` on 1–4 seed papers to inspect `active_frontier` and `semantic_siblings` (**anti-scoop check** across adjacent terminology).
   - Run `citation-audit` / `tex-context` (or `unpack_paper_corpus.py`) to extract verbatim baseline failure modes and trade-off walls.
3. **Ground Domain Datasets & Benchmarks (When Installed)**:
   - **Brain / NeuroAI / BCI / Connectomics**: Read `neuroscience-datasets` and run `query_kb.py --pitfalls --show-cards` to lock sample sizes, canonical splits (`shared1000`, `wheretheressmoke`, `TVSD`, `FALCON`), noise-ceiling formulas, and known confound/leakage traps.
   - **Life & Physical Sciences**: Cross-check feasibility via `pubmed-database`, `gnomad-database` / `clinvar-database` / `alphagenome-*`, `chembl-database` / `pubchem-database`, or `uniprot-database` / `pdb-database`.

### Phase 2: Divergent Generation or Single-Idea Stress Test (`Hamming 1986`)
- **Single-Idea Critique Mode ($K = 1\text{–}2$)**: When the user asks to stress-test a specific raw idea, encode that idea plus its strongest simpler alternative (`exact_simplification` or `diagnostic_refutation`) for head-to-head comparison.
- **Portfolio Generation Mode ($K = 3\text{–}5$)**: Span **orthogonal mechanistic axes** across the 7 valid archetypes (`prescriptive_method`, `algorithmic_mechanism`, `diagnostic_refutation`, `benchmark_audit`, `exact_simplification`, `scaling_or_boundary_law`, `systems_or_regime_shift`) so no two candidates share the same lever.

### Phase 3: Strong Inference, TRIZ False-Compromise & Anti-Slop Gate (`Platt 1964 · Lipton & Steinhardt 2018`)
Every candidate must specify all 6 elements or be rewritten/cut:
1. **1-Sentence Jargon-Free `cABT`**: `[What works] AND [Exact regime where & why it breaks] BUT [Falsifiable single mechanism] THEREFORE`.
2. **Competing Hypotheses ($H_1$ vs. $H_2$ / $H_0$)**: $\ge 2$ mutually exclusive explanations ($H_1$: proposed mechanism; $H_2$: implicit regularization, extra compute, or tuning artifact; $H_0$: null effect under matched protocol).
3. **Exact Mathematical / Algorithmic Operator**: Concrete objective, tensor operator, or diagnostic probe—zero anthropomorphic or sci-fi labels (*"Semantic Resonance"*, *"Cognitive Lattice"*).
4. **TRIZ False-Compromise vs. Theoretical-Invariant Separation**:
   - Never claim to violate mathematical or information-theoretic bounds (Fano, Shannon, Bayes, DPI; `THEORETICAL_INVARIANT_VIOLATION`) without explicitly relaxing an underlying assumption (refuting *prior* papers' boundary violations is allowed).
   - Target a concrete technical trade-off (`false_compromise_targeted`: `"Parameter X vs. Parameter Y"`, or `"No false compromise detected"` only for `diagnostic_refutation` and `scaling_or_boundary_law`) and disclose honest `secondary_liabilities` (`UNDECLARED_SECONDARY_LIABILITY`).
5. **Single Causal Lever**: Strip un-ablated multi-loss bundles.
6. **Iso-Compute Simple Baseline**: Strongest trivial baseline given identical parameters, tokens, FLOPs, and tuning budget.

### Phase 4: Pairwise Murder Board, Alon Pareto Ranking & Cloud Pivot
1. **Calibrate Numeric Scores via Pairwise Comparisons**: Assign `feasibility`, `knowledge_gain`, `attack_clarity`, and `scoop_safety` (`1–10`) ONLY *after* comparing candidates head-to-head on hidden oracle risk, kill-test clarity, and #1 Area-Chair weakness—never from unanchored single-idea LLM excitement.
2. **Validate & Rank**: Only candidates without validation errors enter Pareto ranking. Run `lint_research_ideas.py ./ideation/ideas_spec.json --markdown-out ./ideation/murder_board.md --strict` and prune candidates in Alon's Hard + Low-Gain quadrant (`feasibility <= 5` and `knowledge_gain <= 5`).
3. **Pre-Register Cloud Pivot & Floor-Inversion Trigger ($A \to \text{Cloud} \to C$)**: State the publishable boundary/diagnostic finding ($C$) preserved if $H_1$ fails. If evaluation later shows trained baselines + your operator fail to beat **Exact Uniform Random** or **0-Parameter Priors**, pivot immediately from `"prescriptive_method"` to `"diagnostic_refutation"` or `"benchmark_audit"` (both accepted directly as `paper_genre` in Stage-3 `compile_manuscript_metrics.py`).

### Phase 5: $\le 4\text{h}$ Crucial Experiment Handoff (`Stage 0 → Stage 2`)
1. Define the **Crucial Experiment (*Experimentum Crucis*)**: minimal synthetic or real slice runnable in `<= 4.0` hours (`constraints.max_crucial_test_hours`; values `> 4.0` emit `RELAXED_CRUCIAL_HOUR_BUDGET`, hard cap `24.0`), exact metric, and quantitative **Kill Condition** (outcome-bound comparison such as `recall gain < 5 pp` or structured `kill_criteria` with `metric_id`, `operator` and `threshold`). Stage 3 requires the structured rule to verify alignment.
2. Once approved, load `scientific-computing` (`SKILL.md`) to implement the seeded falsification test first.
