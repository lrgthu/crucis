---
name: scientific-writing
description: >-
  Scientific writing, narrative architecture, and manuscript revision skill
  (Schimel, Olson ABT/Dobzhansky, Gopen & Swan) with Anti-Patchwork Holistic
  Reconstruction. Always auto-loads sibling scientific-figures. Use when
  outlining, drafting, revising, condensing, or reviewing papers, proposals,
  rebuttals, theses, or research talks.
---

# Scientific Writing & Storytelling Skill (Schimel · Olson · Gopen & Swan)

> **Core Premise**: Readers interpret scientific substance from **structural location cues** and hypothetico-deductive tension (`AND → BUT → THEREFORE`), never from disconnected fact dumps (`AAA`). Every paper, proposal, rebuttal, and talk must advance **one singular Dobzhansky theme** with unbroken `Old (Topic) → Concrete Action Verb → New (Stress)` clarity *(Schimel 2012; Olson 2015; Gopen & Swan 1990)*.

## Mandatory Automatic Co-Invocation (`/scientific-writing` $\implies$ `/scientific-figures`)

> **REQUIRED ON EVERY INVOCATION**: Whenever `scientific-writing` is activated, you **MUST immediately read [`../scientific-figures/SKILL.md`](../scientific-figures/SKILL.md)** before outlining, drafting, or revising, and pass **both** skills to delegated subagents/workflows. Read [`../scientific-figures/references/figure-table-assertion-evidence-audit.md`](../scientific-figures/references/figure-table-assertion-evidence-audit.md) whenever storyboarding, auditing, or modifying figures, tables, or slides (*skip L2 visual references on pure Tier-1 typo/`\ref` fixes*).

## Task Routing & Executable CLIs

| Task | Reference to Read | CLI Command (`<SKILL_DIR>/scripts/`) |
| :--- | :--- | :--- |
| **Outlining, sections, proposals, rebuttals & talks** | [macro-structure-and-sections.md](./references/macro-structure-and-sections.md) | — |
| **Paragraphs, `Topic → Verb → Stress` & condensing** | [micro-style-flow-and-condensing.md](./references/micro-style-flow-and-condensing.md) | — |
| **Multi-round revision, `SCFL` loop & examples** | [scfl-editing-and-examples.md](./references/scfl-editing-and-examples.md) | `uv run "<SKILL_DIR>/scripts/compile_manuscript_metrics.py" diff old.json new.json` |
| **Metric SSOT, pre-reg drift, floors, `t=0` & `statcheck`** | [cross-artifact-consistency-audit.md](./references/cross-artifact-consistency-audit.md) | `uv run "<SKILL_DIR>/scripts/compile_manuscript_metrics.py" compile reg.json --tex dir --tex-macros macros.tex --strict` *(+ `check-prereg ideas.json reg.json --strict`)* |
| **LaTeX visual/supplement/PDF/rebuttal & blind-PDF gate** | [figure-table-assertion-evidence-audit.md](../scientific-figures/references/figure-table-assertion-evidence-audit.md) | `uv run "<SKILL_DIR>/scripts/lint_manuscript_visuals.py" dir [--pdf main.pdf --tex-log main.log] [--supplement-tex supp.tex] [--response-tex resp.tex --marked-tex marked.tex] [--stage-blind-pdf-pack ../project_blind_pdf_pack] --strict` |

- **Conditional Bridges**:
  - **Literature (`scholarly-graph-audit` / `literature-evidence-workflow`)**: Load only for ungrounded `Intro`/`Related Work`/`Background`/`Rebuttal` positioning, `Tier-3` thesis pivots ($H_1 \to H_2$), or final `.bib` verification (`bib-verify`). Skip on pure prose flow or locked internal edits.
  - **AI/LRM Reviews (`llm-review-triage`)**: When revising from **AI/LLM-generated critiques** (not human venue referees), invoke `llm-review-triage` **first** to run Stage-A Q1–Q5 adversarial filtering before editing prose.

---

## Mandatory 5-Phase Workflow

### Phase 0: Anti-Patchwork Triage (Mandatory Before Editing Existing Drafts)
Audit the whole draft for Hourglass drift, `"Moreover..."` `AAA` patches, `"However... Yet..."` `DHY` zig-zags, lab-log chronology, and severed `Stress → Topic` relays:
- **Tier 1 (Minor Fix)**: In-place edit allowed *only* for typos, `\cite`/`\ref`, or pure numeric sync with zero claim/arc change.
- **Tier 2 (Bounded Reinforcement)**: Rewrite the entire affected subsection/section as one coherent nested `ABT` arc.
- **Tier 3 (Thesis/Scope Shift or Patchwork Debt — Default)**: Follow [scfl-editing-and-examples.md](./references/scfl-editing-and-examples.md) §1:
  1. **Lock Hard Assets**: Freeze verified metrics (`compile_manuscript_metrics.py`), `P1/P2` protocols, equations, `\cite{}` keys, and `\label{}` tags.
  2. **Bottom-Up Re-Distillation**: Pool old + new results, run the **Dobzhansky Test** to lock **one Master `kABT`** (reframing null/boundary findings as **Assumption-Refutation `ABT`s** and labeling post-hoc holdout subgroup patterns honestly as exploratory), run the **5-Gate Visual Audit** (*"murder your darlings"*), and refresh literature if pivoting $H_1 \to H_2$.
  3. **Top-Down Clean Rewrite**: Reconstruct `Opening → Funnel → Challenge → Action → Resolution` seamlessly.

### Phase 1: Match Macro Structure to Genre & Audience
- **Specialist Journal**: `OCAR` (Opening → Challenge → Action → Resolution).
- **ML/CS Conference (NeurIPS/ICML/ICLR/CVPR/ACL) & Biomedical**: Telegraphed `OCAR` (`"In this paper, we show..."` at end of Intro + full Resolution).
- **Grant Proposal**: `ABDCE` or `LDR` (win pages 1–2 with Dobzhansky stakes + `kABT`, close with synthesis Resolution).
- **Generalist (*Nature*/*Science*/*PNAS*) & Abstract**: `LDR` / `ABT` (`1–2` `AND` setup beats → **single** `BUT` gap → `THEREFORE` action & consequence).
- **Methods / Results Paragraph**: Point-first `LD` (`Lead → Development`).
- **Research Talk / Pitch**: `Arouse & Fulfill` + `2–3` nested `ABT` slide modules (rebuild visuals at `16:9`, zero bullet walls).

### Phase 2: Distill Story Spine & Visual Storyboard (`WSP`)
1. **Dobzhansky Word & Goldilocks `ABT`**: Compress `iABT` (all facts) $\to$ jargon-free `cABT` (bare logic test) $\to$ `kABT` (crisp abstract/pitch spine).
2. **Figure-First Storyboard**: Write one verb-driven Assertion sentence per Figure/Table; verify `Assertion 1 → Assertion K` reconstructs `[BUT] → [HOW] → [THEREFORE] → [WHY] → [SCOPE]`, cutting or inlining any visual that fails Deletion Counterfactual.

### Phase 3: Section & Sentence Execution ([macro-structure-and-sections.md](./references/macro-structure-and-sections.md) · [micro-style-flow-and-condensing.md](./references/micro-style-flow-and-condensing.md))
- **Abstract & Funnel**: Hit clean `ABT`; ban Sentence-1 `"However..."` / `"We measured..."`, `AAA` lists, `3+`-turn `DHY` zig-zags, `"little is known"`, author-subject lists, and solution-first Bizzwidgets.
- **Challenge**: State `"To determine X [question], we evaluated Y [approach]"`.
- **Prose ⇄ Visual Symbiosis**: Never recite table cells row-by-row. Put the **scientific finding in Topic** and callout at closure (`"Error spiked 4.8-fold above 32k tokens (Fig. 2b)"`, never `"Figure 2 shows..."`; conceptual `"Figure 1 illustrates..."` architecture introductions are exempt). Cite 100% of figures, sub-panels, and tables in strict order with identical symbols.
- **Results & Limitations**: Present **Data → Inference → Interpretation** via effect sizes ($\Delta, R^2$, fold-change). State methodological caveats cleanly in one dedicated `"But, yes"` locus and end on `"Yes"` (close `Resolution` matching `Opening` width; ban `"more research is needed"`).
- **Sentence Mechanics (Gopen & Swan)**: Backward-linking **Topic (`Subject`)** $\to$ **Immediate Concrete Action Verb** (no `>15`-word Subject–Verb gaps) $\to$ **New Emphasis in Stress (`Syntactic Closure`)**; supply hidden logical bridges explicitly (applies equally to English and Chinese).

### Phase 4: `SCFL` Sweep & Two-Track Pre-Submission Gate
1. **`SCFL` + `De-Slop`**: Verify **S**tructure (`O == R`, `ABT`), **C**larity (Subject–Verb, Stress), **F**low (Topic strings, `Stress → Topic` Janus relay), and **L**anguage (`10–20%` condensing; scrub AI-slop words *delve, tapestry, underscores, intricate*, trailing `", highlighting..."`, `"Not X, but Y"` inflation, and em-dash overuse).
2. **Track A — Deterministic Repo CLI Gate**:
   - `compile_manuscript_metrics.py check-prereg ideas_spec.json metrics_registry.json [--candidate-id ID] [--tex paper_dir] --strict` when a Stage-0 pre-registration exists (verifies study-domain alignment and halts on `PREREG_STUDY_DOMAIN_MISMATCH`, `PREREG_KILL_METRIC_MISSING`, `PREREG_KILL_CONDITION_TRIGGERED`, `DROPPED_COMPUTE_MATCHED_BASELINE`, `UNDECLARED_GENRE_PIVOT`, or `UNDECLARED_POST_HOC_ADDITION`). A documented Cloud Pivot requires `--ack-author-signoff` after author approval.
   - `compile_manuscript_metrics.py compile metrics_registry.json --tex paper_dir --tex-macros paper_dir/metrics_macros.tex --strict`:
     - Supports `"paper_genre": "prescriptive_method" | "diagnostic_refutation" | "benchmark_audit"`; use `init-template registry.json --domain kv` for the matching Stage-0 example and `diff` to classify `TIER_1_NUMERIC_SYNC`, `TIER_2_SECTION_REWRITE`, or `TIER_3_HOLISTIC_RECONSTRUCTION`.
     - Enforces complete 8-tuple protocols (`INCOMPLETE_PROTOCOL_SPEC`), `>= 1` `"primary_benchmark": true` with `"uniform_random_floor"` / `"zero_param_prior_floor"` (`UNVERIFIED_PRIMARY_BENCHMARK_FLOOR`), Kitagawa/LOCO sign stability (`LOCO_SINGLE_UNIT_SIGN_FLIP`), `t=0` scale symmetry, and formula-to-prose noun fidelity.
   - `compile_manuscript_metrics.py statcheck paper_dir --check-grim --strict` (recomputes `(t, z, r, F, chi2, df, p)` consistency and discrete-scale GRIM reachability). Zero checked tuples fail strict mode unless `--allow-empty` is explicit.
   - `lint_manuscript_visuals.py paper_dir --pdf main.pdf --tex-log main.log --strict` (pass `--supplement-tex` for multi-root `xr` builds, `--macros-tex`, `--bib`, `--baseline-tex`, or `--response-tex` + `--marked-tex` for 3-way rebuttal lock; blocks orphan/out-of-order visuals, ghost `Companion Table~S*` callouts, unexplained superior table rivals, cross-table/abstract unit & numeric mismatches, Type-3/unembedded fonts, and 0-page/corrupt PDFs).
3. **Track B — Isolated Cross-Family Pure-PDF Blind Referee (`crucis-blind-referee`)**:
   - Stage an isolated PDF-only directory **outside** the repository and ancestor instruction trees (`AGENTS.md`/`CLAUDE.md`/`GEMINI.md`/`.git`) via `lint_manuscript_visuals.py paper_dir --stage-blind-pdf-pack ../<project>_blind_pdf_pack --strict` to check reachable PDF page trees and scan author metadata. Inspect the rendered pages for identifying text. Keep `--output` outside the pack. Staging uses neutral PDF names and records their SHA-256 hashes in `BLIND_REFEREE_PROMPT.md`. For an older unhashed pack or a modified pack, choose a fresh directory.
   - Dispatch **`crucis-blind-referee`** in an orthogonal model family with anti-spoiler isolation (`omitClaudeMd: true` / `fork_context: false` / locked `cwd`) and mandatory Step-0 **`Paraphrase-First`** (`0A` claims & `0B` baseline/operator/protocol retained even at 0 defects).
