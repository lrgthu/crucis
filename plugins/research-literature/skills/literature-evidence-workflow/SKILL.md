---
name: literature-evidence-workflow
description: >-
  Executes iterative multi-hop literature pursuit with positive/negative
  SPECTER2 seeds, unpacks arXiv .tar.gz LaTeX corpora (chaining into
  paper-finder + paper-processing for non-arXiv PDFs/supplements), runs parallel
  evidence extraction, and compiles taxonomic Related Work + Booktabs LaTeX
  tables.
---

# Iterative Deep Literature Pursuit & Evidence Matrix Skill

Replaces chunked PDF RAG with a **source-level, provenance-anchored literature pipeline**:
- Set `WORKFLOW_DIR="<SKILL_DIR>"` and `GRAPH_SCRIPTS="<SKILL_DIR>/../scholarly-graph-audit/scripts"`.
- Save all outputs inside workspace subdirectories or your session scratch directory (**never `/tmp`**).

---

## Phase 1: Iterative Multi-Hop Pursuit (Undermind Pattern)

1. **Pre-Register Rubric Before Searching**: Write explicit **Inclusion Criteria** (problem setting, math structure, empirical regime) and **Exclusion Criteria** (adjacent buzzword false positives).
2. **Tri-Framing Recall + `Antecedents` Pass**:
   - Query **3 orthogonal terminological framings** (e.g., ML phrasing, optimization/statistics phrasing, failure-mode phrasing) plus an **`Antecedents` pass targeting foundational works $\ge 5$ years old** to defeat recency bias.
   - Seed only with verified DOIs, arXiv IDs, or exact titles (never unverified `Author (Year)` strings from memory); add `pubmed-database` / `literature-search-biorxiv` / `literature-search-europepmc` on biomedical topics.
3. **Positive + Negative Seed Snowballing (`scholarly_graph.py lineage`)**:
   - Promote true hits—**including same-protocol null or disconfirming counterexamples**—to `--seeds`.
   - Put **only off-topic subfield collisions** into `--negatives` (never silence genuine counterexamples).
4. **Saturation Rule**: Stop snowballing when the top-20 new neighbors yield `$<10\%$` (`<= 1` of top `20`) new on-rubric papers, and report `Surfaced -> Abstract Screened -> Full-Text Included`.

---

## Phase 2: Local Corpus Unpack & Parallel Evidence Matrix (Elicit++ Pattern)

### Step 2.1 — Unpack Source Corpus (`unpack_paper_corpus.py`)
```bash
uv run "$WORKFLOW_DIR/scripts/unpack_paper_corpus.py" \
  --from-json ./literature/round2_lineage.json \
  --roles seed ancestor frontier semantic_sibling \
  --max-papers 20 \
  --out-dir ./literature/corpus
```
*(Or pass explicit IDs/PDFs via `--papers "arXiv:2305.18290" "10.1038/..." "/path/to/paper.pdf"`.)*
- Writes `corpus_manifest.json` and per-paper slots with `fulltext.tex` and `tables.tex` (`latex_source`), page-stamped `fulltext.txt` (`oa_pdf_fulltext`), or `abstract_only.txt` / `metadata_only.txt`. Inspect `unresolved_inputs`, `source_completeness` and `missing_tex_includes` before screening. Supply a complete archive when a standalone TeX file depends on other files.
- Use `--papers` for local files. JSON cannot name local sources unless you pass `--allow-local-from-json` for a trusted file. That flag limits file access to the JSON directory and its descendants. Downloads check public DNS addresses and each redirect.
- Rebuilds preflight the entire batch, keep previous slots for rollback, and replace the manifest last. Added files, changed SHA-256 hashes, and legacy slots without ownership records stop the rebuild. For migration, use a new output directory or back up the old corpus before passing `--force` to replace affected slots. Symlinks are rejected even with `--force`.
- **Non-arXiv PDFs, Figures & Supplements (`paper-finder` + `paper-processing`, when installed)**: For journals without arXiv `.tex` source or papers needing 300-PPI figures and `.xlsx`/`.csv` supplement parsing, download via `paper-finder` (`get_papers.py`) and decompose via `paper-processing` (`process_paper.py`) instead of settling for `[abstract-only]` / `[metadata-only]`.

### Step 2.2 — Structured Screening & Extraction ([ml_extraction_schemas.md](./references/ml_extraction_schemas.md))
- **$\le 4$ Core Papers**: Read `fulltext.tex` / `tables.tex` directly and run **Whiteboard X-Ray Decomposition**: label each component `Load-bearing` (ablation-proven primary driver), `Contributing` (minor gain), `Decoration` (un-ablated ornament), or `Unestablished` (never guess internal flaws on `[abstract-only]` / `[metadata-only]` items!), and trace 1 small-number micro-example per core equation.
- **$5\text{–}30+$ Papers**:
  - **Parallel Delegation**: Fan out one read-only **`crucis-evidence-extractor`** subagent per manifest entry coordinated via **`crucis-synthesizer`** (or run [`./references/evidence_matrix_workflow_template.py`](./references/evidence_matrix_workflow_template.py) in hosts supporting `run_workflow` with `Args={"manifest_path", "research_question", "inclusion_rubric", "output_json_path", "batch_size"}`, `1 <= batch_size <= 8`).
  - **Schema & Provenance Lock**: Follow [`./references/ml_extraction_schemas.md`](./references/ml_extraction_schemas.md) (`canonical_id`, `status`, locked `provenance_tier`), paginating `>800`-line `fulltext.tex` files and recording non-empty `provenance_anchor` + `verbatim_quote` on every included row.
  - **Strict `not_run != 0 findings` Law**. Accept only `"status": "ok"` with boolean `included`, the assigned ID and tier. Retry failures and mismatches once. Record remaining failures as `"status": "not_run"` with `"included": null` and `failure_reason`.

### Step 2.3 — Compile CSV, Markdown & Booktabs LaTeX (`compile_evidence_matrix.py`)
```bash
uv run "$WORKFLOW_DIR/scripts/compile_evidence_matrix.py" \
  ./literature/extractions.json \
  --manifest ./literature/corpus/corpus_manifest.json \
  --out-dir ./literature/matrix \
  --columns "citation_label:Study,problem_regime:Regime,core_mechanism:Mechanism,key_assumptions:Assumptions,primary_metric_delta:Headline Result,verified_limitation:Limitation" \
  --caption "Comparison of prior approaches across problem regimes, mechanisms, and verified limitations." \
  --label "tab:related_work" \
  --strict
```
- `--manifest` locks each paper's `provenance_tier` and detects missing extractions. The compiler accepts legacy boolean decisions with omitted status or `completed` as `ok`. Other unknown statuses fail validation.
- Successful runs write `evidence_matrix.csv`, `evidence_matrix.md`, and `comparison_table.tex` (`booktabs` + `tabularx`). Use a dedicated output directory. A strict run removes the previous table before validation and withholds the new table on failure. Missing or `not_run` workers return exit 1 (`INCOMPLETE_EXTRACTION_WORKERS`) with a CSV and Markdown audit. Invalid data returns exit 2. Formula-like text is quoted in CSV.
- **Interactive Quantitative Tables (`dataset-curator` + `curated-dataset-viewer`, when installed)**: When curating multi-paper numerical measurement tables requiring interactive filtering, quote inspection, and `.xlsx` export, pair with `dataset-curator` (+ `curated-dataset-viewer` when supported by host IDE).

---

## Phase 3: Handoff to `scientific-writing`
1. **Taxonomic `Related Work`**: Group `method_family` clusters into 2–4 mechanistic camps (shared mechanism in `Topic` $\to$ structural `verified_limitation` in `Stress`; ban chronological `"Author (Year) did X"` lists).
2. **Concrete `Introduction` Gap**: Intersect camp limitations to define the exact unsolved regime (`"To enable X without suffering Y, we..."`).
3. **Final `.bib` Verification**: Run `scholarly_graph.py bib-verify --strict` on every cited paper before compiling LaTeX.
