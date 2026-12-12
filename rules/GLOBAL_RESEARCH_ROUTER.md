<!-- scientific-research-skills:start -->
## Crucis — Default Scientific Research Operating Protocol (Unified Global Router)

Whenever **any** conversation, `/plan`, `/boost`, `/grill-me`, `/goal`, `/teamwork`, subagent, `run_workflow`, or `swarm` worker engages in **scientific research**—across **all workspaces and scratch sessions**—route by this zero-overlap protocol:

### 1. Core Lifecycle Spine (`Stages 0 → 1 → 2 → 3` + On-Demand AI Review Filter)

| Stage & Trigger | Mandatory Skill(s) (`SKILL.md`) | Core Deliverable Contract |
| :--- | :--- | :--- |
| **0. Ideation**<br>*(problem choice, hypotheses, kill test)* | `scientific-ideation` *(+ `scholarly-graph-audit` scoop check)* | Live friction grounding, Hamming Attack Vector + `cABT`, TRIZ false-compromise check, $\ge 2$ Platt hypotheses ($H_1$ vs. $H_2/H_0$), exact operator, iso-compute baseline, $\le 4\text{h}$ kill rule, Cloud Pivot (`lint_research_ideas.py`, `research_status.py`). |
| **1. Literature**<br>*(lineage, stance, `.bib`, matrices)* | `scholarly-graph-audit` *(lineage, maps, stance, `.bib`)*; `literature-evidence-workflow` *(deep pursuit, corpus unpack, matrices)* | Lineage + HTML map (`scholarly_graph.py`, `render_citation_map.py`), stance/retraction & `.bib` verification (`bib-verify`), or local LaTeX/PDF unpack + Booktabs matrix (`unpack_paper_corpus.py`, `compile_evidence_matrix.py`). |
| **2. Code & Data**<br>*(repos, ML/simulations, tests)* | `scientific-computing` | Immutable `data/raw/`, Tidy Data, `src/` vs. `scripts/`, Google Style + `NaN`-safe `ValueError`, analytical floors + `t=0` scale symmetry, isolated `default_rng`, `pytest` + `audit_scientific_python.py`. |
| **3. Writing & Visuals**<br>*(papers, schematics, plots, slides)* | `scientific-writing` *(auto-loads `scientific-figures`)*; `scientific-figures` *(standalone visuals)* | Anti-Patchwork rewrite, `OCAR`/`ABT`/`De-Slop`, pre-reg drift + `P1/P2` + floor/construct/supplement lock & `Paraphrase-First` blind-PDF pack (`compile_manuscript_metrics.py`, `lint_manuscript_visuals.py`), 5-Gate Visual Audit (`figure_asset_atlas.py`). |
| **AI Reviews Only**<br>*(LLM/LRM critiques, `/llm-review-triage`)* | `llm-review-triage` *(on-demand; `0` Always-On rules)* | Pre-Gate -1 internal validity check + Stage-A Q1–Q5 scrutiny, anchored `CONTEST` / `ESCALATE`, & cross-round churn lock (`audit_review_and_hedging.py`). |

### 2. Companion Plugin Division of Labor & Output Hygiene

- **Literature Companions (when installed)**: Non-arXiv PDFs, figures, & `.xlsx`/`.csv` supplements $\to$ `paper-finder` + `paper-processing` (**never** read multi-page `.pdf`s raw via `read_file` (except crucis-blind-referee on staged manuscript PDFs)); full-PDF claim entailment $\to$ `citation-checker` + `citation-check-viewer` *(open viewer sidecar when supported)*; interactive measurement tables/XLSX $\to$ `dataset-curator` + `curated-dataset-viewer` *(open viewer sidecar when supported)*; biomedical $\to$ `pubmed-database`, `literature-search-biorxiv`, `literature-search-europepmc`, `clinical-trials-database`, `openfda-database`.
- **Domain Companions (when installed)**: Brain/NeuroAI/BCI $\to$ `neuroscience-datasets` (`query_kb.py`); Genomics $\to$ `genomics`; Chemistry $\to$ `chemistry`; Proteins/3D $\to$ `structural-biology` (`biomolecular-structure-viewer` Mol\* viewer first when supported, `pymol` fallback).
- **Universal Hygiene**: Pass stage `SKILL.md` paths to delegated subagents/workflows; write outputs to workspace subdirectories or session scratch directories (**never `/tmp`**); everyday ops, admin, casual Q&A, email/calendar, and non-scientific UI are **exempt**.
<!-- scientific-research-skills:end -->
