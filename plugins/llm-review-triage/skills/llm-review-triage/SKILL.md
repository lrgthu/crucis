---
name: llm-review-triage
description: >-
  Area-Chair triage filter and manuscript soul-guard for AI / Large Reasoning
  Model (LRM) peer reviews and simulated critique loops. Enforces item-by-item
  adversarial scrutiny before edit planning and blocks limitation boomerangs,
  contractive drift, and defensive hedging. Invoke ONLY on AI-generated reviews
  or /llm-review-triage.
---

# LLM Review Triage & Manuscript Soul-Guard Skill (`/llm-review-triage`)

> **Ironclad Two-Stage Law — Zero Reflexive Agreement**:
> Reasoning models produce authoritative-sounding critiques even when their premise is false, already disclosed, or second-order trivial. **Never nod along (*"The reviewer raises a valid point..."*) or brainstorm fixes while reading comments.**
> - **Stage A (Adversarial Cross-Examination)**: Interrogate **every comment `C1..CN` individually** against the manuscript's text, math, and data across Q1–Q5. **Zero edit planning is allowed in Stage A.**
> - **Stage B (Survivor Resolution Only)**: **Only** comments passing all Q1–Q5 advance to Stage B. Rejected comments (`REJECTED_AT_AUDIT`) receive **zero** compromise edits or footnotes.

## Task Routing & Deterministic CLI (`<SKILL_DIR>/scripts/audit_review_and_hedging.py`)

| Step | Reference to Read | CLI Command |
| :--- | :--- | :--- |
| **0. Fact-check raw AI review citations/quotes** | [lrm-critic-pathologies-and-ac-triage.md](./references/lrm-critic-pathologies-and-ac-triage.md) | `uv run "<SKILL_DIR>/scripts/audit_review_and_hedging.py" verify-review review.md --tex paper_dir --bib refs.bib --strict` |
| **1. Scaffold & validate 2-stage triage ledger** | [lrm-critic-pathologies-and-ac-triage.md](./references/lrm-critic-pathologies-and-ac-triage.md) | `uv run "<SKILL_DIR>/scripts/audit_review_and_hedging.py" init-ledger ./reviews/ledger.json` (alias `init-template`) $\to$ `summarize-ledger ./reviews/ledger.json [--prev-ledger ./reviews/round1.json] --markdown-out ./reviews/brief.md --strict` |
| **2. Audit post-edit prose diff & invariants** | [anti-hedging-and-soul-preservation.md](./references/anti-hedging-and-soul-preservation.md) | `uv run "<SKILL_DIR>/scripts/audit_review_and_hedging.py" diff-audit before.tex after.tex --lock-invariants --strict` |

*(Write outputs to workspace subdirectories or your session scratch directory—never `/tmp`.)*

---

## Mandatory Execution Workflow

### Pre-Gate -1: Internal Thesis Validity & Appendix-vs-Abstract Gate (掀桌检查门)
**Before** locking Soul/Genre, verify that the manuscript's own Main + Supplement tables do not refute its Abstract:
1. **Analytical Floors**: Primary prescriptive claims significantly beat **Exact Uniform Random** and **0-parameter priors** (including `n_unique == 1` clamped strata).
2. **`t=0` Scale Symmetry & Endpoints**: Longitudinal/closed-loop comparisons equalize `t=0` entropy/dispersion and hold at held-out endpoints ($p_{\mathrm{Holm}} \le 0.05$).
3. **Construct & Supplement Entailment**: Prose nouns match exact formulas, and `(Companion Table~S*)` callouts match actual supplement rows.
- **Hard Rule**: If any check fails on a `"prescriptive_method"` draft, **refuse Soul-Lock** (`appendix_vs_abstract_verified = false`)! Hiding worse-than-random rows or `p_H = 1.00` in footnotes is **internal self-falsification, never an honest boundary shield (`ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION`)**—trigger **`PIVOT_GENRE_OR_THESIS`** immediately.

### Pre-Gate 0: Lock Soul, Genre, External Scope & Round Cap
Record in `soul_anchor`: (1) **`core_thesis_kabt`** (`kABT` + Dobzhansky spine), (2) **`paper_archetype`**, (3) **`disclosed_limitations`** (external scope boundaries only), (4) **`appendix_vs_abstract_verified`** (`true`, or `false` only when paired with an approved `PIVOT_GENRE_OR_THESIS`), and (5) **`round_index`**:
- `round_index == 1`: surviving high-ROI substance (`DO_NOW_SUBSTANCE`, `CLARIFY_STRUCTURALLY`, `PIVOT_GENRE_OR_THESIS`); `round_index == 2`: objective math/code/metric bugs (`objective_bug = true`), cold-start `COMPREHENSION_GAP` clarifications (`CLARIFY_STRUCTURALLY`), or verified fatal self-falsification pivots (`PIVOT_GENRE_OR_THESIS`) only (`ROUND_2_NON_BUG_EDIT`); `round_index >= 3`: **HARD CONVERGENCE STOP** (`ROUND_3_DRIFT_RISK`, overridden **only** by `objective_bug = true`, `COMPREHENSION_GAP` in `CLARIFY_STRUCTURALLY`, or `fatal_falsification = true` **with** `PIVOT_GENRE_OR_THESIS`).
- **Anti-Monoculture Law**: Never run `>2` full-repo AI critique loops in one model family; pair deterministic CLIs with **1 isolated cross-family pure-PDF blind pass** (`lint_manuscript_visuals.py --stage-blind-pdf-pack`).

### Stage A: Per-Comment Q1–Q5 Cross-Examination (Zero Edit Planning!)
Run `verify-review` first to catch fabricated reviewer `Author (Year)` citations and misquoted `"..."` excerpts. Then test every atomic comment `Ci` across all 5 gates:
1. **Q1 — Text/Math Fact-Check**: Did the reviewer misread notation, miss an existing ablation/proof, or attack a strawman (`PHANTOM_OR_MISREAD`)?
2. **Q2 — Reviewer Premise Falsification**: Is the reviewer's counter-claim mathematically or empirically false in our regime (`FLAWED_REVIEWER_PREMISE`)?
3. **Q3 — External Scope & Genre Immunity**: Was this external boundary already disclosed honestly without Abstract overclaiming (`LIMITATION_BOOMERANG`), or does it violate our genre (`GENRE_MISMATCH`)?
4. **Q4 — First-Order Causal Flip Test**: Is there a `>10%` chance this reverses a primary conclusion, rather than measure-zero overthinking (`OVERTHINKING_NITPICK`)?
5. **Q5 — Soul & ROI Gate**: Does fixing it yield high `Signal / (Compute + Prose Cost)` without blunting the `kABT` (`LOW_ROI_SCOPE_CREEP` / `DEFENSIVE_HEDGING_TRAP`)?
- **Ledger `critical_audit`, Anchor & Comprehension Laws**:
  1. Record `manuscript_fact_check` (Q1), `premise_validity_challenge` (Q2/Q3), `first_order_impact` (Q4/Q5), and boolean `survives_scrutiny`. Failed any Q1–Q5 $\to$ `survives_scrutiny = false`, `pathology_tag = "<CODE>"`, `bucket = "REJECTED_AT_AUDIT"`, `planned_action = "None (0 edits)."`.
  2. **Do Not Contest a Comprehension Gap (`ILLEGAL_CONTEST_OF_COMPREHENSION_GAP`)**: If a cold-start referee's Step-0 paraphrase misunderstood the claim or protocol (`pathology_tag = "COMPREHENSION_GAP"`), use `CLARIFY_STRUCTURALLY` or ask a concrete question in `ESCALATE_TO_AUTHOR`.
  3. **Verifiable In-Manuscript Anchor on `CONTEST` (`UNANCHORED_CONTEST_REJECTION`) & `ESCALATE_TO_AUTHOR`**: Contesting a factual critique (`PHANTOM_OR_MISREAD` / `disposition = "CONTEST"`) requires a non-empty in-manuscript `manuscript_evidence_anchor` (`Section/Eq./Table/Fig./Line`). If refuting facts live outside the manuscript, set `bucket = "ESCALATE_TO_AUTHOR"` with the decision question in `planned_action`.
  4. **Cross-Round `Settled / Fixed / Churn` State Machine (`--prev-ledger`)**: Validate unique IDs, consecutive rounds and the same manuscript title or stable `manuscript_id`. The CLI tracks `Settled` rejections (`REOPENED_SETTLED_FINDING`), recurring `Fixed` scopes (`UNRESOLVED_PRIOR_FIX`), and blocks flip-flop demands reversing a prior round's applied fix (`CROSS_ROUND_CHURN_DETECTED` $\to$ escalate via `ESCALATE_TO_AUTHOR`).

### Stage B: Surgical Resolution for Survivors Only (`survives_scrutiny = true`)
1. **Assign Surviving Bucket**:
   - `DO_NOW_SUBSTANCE`: Fix verified equation/code/scale-symmetry bugs or run bounded iso-compute control.
   - `PIVOT_GENRE_OR_THESIS`: Execute Tier-3 Cloud Pivot (e.g., reframing floor/selection inversion as *Benchmark-Validity & Selection-Inversion Refutation*).
   - `CLARIFY_STRUCTURALLY`: Clarify notation at first use, fix `(Companion Table~S*)` pointers, or add `<= 1` crisp future-work/boundary sentence in `Limitations` (out-of-scope compute demands fail Q5 and stay `REJECTED_AT_AUDIT` with `planned_action = "None"`).
2. **Pause for Researcher Sign-Off**: Present the validated `summarize-ledger` brief before modifying files unless instructed to apply directly.
3. **Execute Under Anti-Hedging Charter**: Scope claims with exact nouns/equations (never stacked hedges like `"might potentially..."` / `"在一定程度上可能..."` or scar phrases like `"It is worth noting that..."`), delegate code/prose edits to `scientific-computing` and `scientific-writing` (`lint_manuscript_visuals.py`), and verify via `audit_review_and_hedging.py diff-audit <before> <after> --lock-invariants --strict`.
