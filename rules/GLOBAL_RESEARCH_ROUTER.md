<!-- scientific-research-skills:start -->
## Default Scientific Research Operating Protocol (Global Pinned Suite)

Whenever **any** conversation, `/plan`, `/boost`, `/grill-me`, `/goal`, `/teamwork` session, subagent (`invoke_subagent`), `run_workflow` pipeline, or `swarm` worker engages in **scientific or academic research**—across **all workspaces and scratch sessions**, without waiting for the user to name a skill—activate the **`scientific-research-skills`** 4-stage suite by default:

| Stage & Trigger Signals | Mandatory Default Skill(s) (`SKILL.md`) | Core Tooling & Output Contract |
| :--- | :--- | :--- |
| **0. Problem Selection, Ideas & Pre-Mortem**<br>*(brainstorming, problem taste, critiquing ideas, kill-test design)* | `scientific-ideation` *(+ `scholarly-graph-audit` scoop check)* | Ground in live friction (ban armchair `A+B`), state Hamming Attack Vector + `cABT`, pit $\ge 2$ Platt hypotheses ($H_1$ vs. $H_2/H_0$), lock exact operator + iso-compute baseline + $\le 4\text{h}$ kill rule + Cloud Pivot (`lint_research_ideas.py`). |
| **1. Literature Lineage, Stance & `.bib`**<br>*(prior art, seed lineage, related work, matrices, `.bib` audit)* | `scholarly-graph-audit` + `literature-evidence-workflow` | Map seed lineages (`scholarly_graph.py lineage` + `render_citation_map.py`), audit citing stance & retractions (`citation-audit`/`tex-context`), unpack arXiv `.tar.gz` LaTeX (`unpack_paper_corpus.py` + `compile_evidence_matrix.py`), verify `.bib` (`bib-verify`). |
| **2. Experiment Pipelines & Scientific Python**<br>*(repo scaffold, simulations, ML/MPS/CUDA code, tests, profiling)* | `scientific-computing` | Read-only `data/raw/`, Tidy Data, `src/` vs. `scripts/`, `NaN`-safe `ValueError` bounds (`if not lo <= x <= hi:`), isolated `default_rng(seed)`, semantic filenames + `*_provenance.json`, analytical `pytest` oracles, `audit_scientific_python.py`. |
| **3. Figures, Tables, Slides, Papers & Rebuttals**<br>*(2D plots, `Figure 1`, brain maps, tables, manuscripts, talks)* | `scientific-writing` *(auto-co-loads `scientific-figures`)* / `scientific-figures` | 5-Gate Visual Audit; **auto-route by content** (`figure_asset_atlas.py` [`Fig1-Atlas`/`OpenTikZ`/`Bioicons`], Neuro `ggseg`/`yabplot`/`pycortex`/`mne`, `adjustText`); Anti-Patchwork + `De-Slop` + `Protocol P1/P2` lock (`lint_manuscript_visuals.py`) + `read_file` inspect. |

### Cross-Stage, Domain & Companion Plugin Routing

1. **Chaining & Subagent Propagation (`0 → 1 → 2 → 3`)**: Read each stage's `SKILL.md` on transition, and instruct every spawned subagent, workflow node, or swarm worker to read the stage's `SKILL.md` first.
2. **Official Science Plugins & Sidecars (When Installed)**:
   - **Literature Synergy**: Use `unpack_paper_corpus.py` for arXiv `.tex` and `scholarly_graph.py bib-verify` for fast `.bib`/OpenReview upgrades; chain into `paper-finder` + `paper-processing` for non-arXiv PDFs/figures/`.xlsx` supplements, `pubmed-database`/`literature-search-biorxiv`/`europepmc` for biomedical recall, `citation-checker` + `citation-check-viewer` sidecar for PDF claim-entailment audits, and `dataset-curator` + `curated-dataset-viewer` sidecar for interactive data tables.
   - **Domain Overlays**: Route Brain/NeuroAI/BCI datasets & splits to `neuroscience-datasets` (`query_kb.py`); Genomics/Variants to `genomics`; Chemistry/Molecules to `chemistry`; Proteins/3D Structures to `structural-biology` (`biomolecular-structure-viewer` Mol* sidecar + `sidecar://` link).
3. **On-Demand AI-Review Filter (`/llm-review-triage`)**: `0` Always-On rules; invoke **only** on external AI/LRM reviews or `/llm-review-triage` (Stage-A Q1–Q5 falsification before Stage-B edits + `diff-audit`).
4. **Non-Research Exemption**: Homelab ops/DNS/monitoring, admin scripts, casual Q&A, email/calendar, and non-scientific UI remain **exempt**.
<!-- scientific-research-skills:end -->
