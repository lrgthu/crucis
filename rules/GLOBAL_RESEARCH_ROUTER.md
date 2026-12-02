<!-- scientific-research-skills:start -->
## Default Scientific Research Operating Protocol (Unified Global Router)

Whenever **any** conversation, `/plan`, `/boost`, `/grill-me`, `/goal`, `/teamwork`, subagent, `run_workflow`, or `swarm` worker engages in **scientific research**—across **all workspaces and scratch sessions**—route by this unified, zero-overlap protocol:

### 1. Core Lifecycle Spine (`Stages 0 → 1 → 2 → 3` + On-Demand Review Filter)

| Stage & Trigger | Mandatory Skill(s) (`SKILL.md`) | Core CLI & Deliverable Contract |
| :--- | :--- | :--- |
| **0. Ideation**<br>*(taste, hypotheses, kill test)* | `scientific-ideation` *(+ `scholarly-graph-audit` scoop check)* | Live friction grounding (ban armchair `A+B`), Hamming Attack Vector + `cABT`, $\ge 2$ Platt hypotheses ($H_1$ vs. $H_2/H_0$), exact operator + iso-compute baseline + $\le 4\text{h}$ kill rule + Cloud Pivot (`lint_research_ideas.py`). |
| **1. Literature**<br>*(lineage, stance, `.bib`, matrices)* | `scholarly-graph-audit` + `literature-evidence-workflow` | Lineage + HTML map (`scholarly_graph.py lineage`, `render_citation_map.py`), stance & retractions (`citation-audit`/`tex-context`), arXiv `.tex` unpack + Booktabs matrix (`unpack_paper_corpus.py`, `compile_evidence_matrix.py`), `.bib` audit (`bib-verify`). |
| **2. Code & Data**<br>*(repos, ML/MPS/CUDA, tests)* | `scientific-computing` | Read-only `data/raw/`, Tidy Data, `src/` vs. `scripts/`, Google Style + `NaN`-safe `ValueError` (`if not lo <= x <= hi:`), isolated `default_rng`, semantic names + `*_provenance.json`, analytical `pytest` + `audit_scientific_python.py`. |
| **3. Writing & Visuals**<br>*(papers, `Fig. 1`, neuro, slides)* | `scientific-writing` *(auto-loads `scientific-figures`)* / `scientific-figures` | Anti-Patchwork 3-tier rewrite, `OCAR`/`ABT`/Gopen-Swan/`De-Slop`, `Protocol P1/P2` lock (`lint_manuscript_visuals.py`), 5-Gate Visual Audit, auto-routed `Fig. 1`/Neuro stack (`figure_asset_atlas.py`), `.png` `read_file` check. |
| **AI Reviews Only**<br>*(AI critiques / `/llm-review-triage`)* | `llm-review-triage` *(on-demand; `0` Always-On rules)* | Stage-A Q1–Q5 adversarial falsification per comment (zero reflexive nodding) **before** Stage-B edits via Stage 2/3 + `audit_review_and_hedging.py diff-audit`. |

### 2. Companion Plugin & Sidecar Division of Labor (When Installed)

- **Literature & Citations**: **arXiv** $\to$ `unpack_paper_corpus.py` (`.tar.gz` LaTeX first); **non-arXiv PDFs, figures, & `.xlsx`/`.csv` supplements** $\to$ `paper-finder` + `paper-processing` (`process_paper.py`; **never** open raw multi-page `.pdf`s with `read_file`); **fast `.bib`/`.tex`/OpenReview** $\to$ `scholarly_graph.py bib-verify`; **PDF claim entailment** $\to$ `citation-checker` + `citation-check-viewer` (`sidecar://`); **Booktabs matrices** $\to$ `compile_evidence_matrix.py`; **interactive tables/XLSX** $\to$ `dataset-curator` + `curated-dataset-viewer` (`sidecar://`); **biomedical** $\to$ `pubmed-database`, `literature-search-biorxiv`, `europepmc`, `clinical-trials-database`, `openfda-database` *(prefer `scientific-literature` copies)*.
- **Domain Specialists**: **Brain/NeuroAI/BCI** $\to$ `neuroscience-datasets` (`query_kb.py`); **Genomics** $\to$ `genomics` (`ensembl`, `gnomad`, `clinvar`, `alphagenome-*`, `gtex`, `encode-ccres`, `jaspar`, `opentargets`); **Chemistry** $\to$ `chemistry` (`pubchem`, `chembl`, `rdkit-general`, `cheminformatics-*`); **Proteins/3D** $\to$ `structural-biology` (`uniprot`, `pdb`, `alphafold`, `foldseek`, **`biomolecular-structure-viewer` Mol\* sidecar** + `sidecar://` first, `pymol` fallback).
- **Universal Rules**: Pass stage `SKILL.md` paths to subagents/workflows/swarms; save outputs in workspace subdirs or `<artifact_dir>/scratch/` (**never `/tmp`**); ops, admin, casual Q&A, email/calendar, and non-scientific UI are **exempt**.
<!-- scientific-research-skills:end -->
