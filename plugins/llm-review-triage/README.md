# Crucis · LLM Review Triage & Soul Guard (`v3.0.0`)

Standalone, **strictly on-demand** plugin (`0` plugin-level Always-On `rules/AGENTS.md` files; never auto-bundled into normal writing, ideation, or coding turns) activated **only** when triaging external LLM / Large Reasoning Model (LRM) peer reviews (`/llm-review-triage` or when pasting critiques from frontier reasoning models).

## Why Frontier Reasoning-Model Reviews Need an Area-Chair Filter

Modern frontier reasoning models have full-manuscript context and strong technical fluency, which makes their failure modes **subtle and seductive** rather than obviously broken:

1. **Adversarial Limitation Weaponization (诚实局限回旋镖)**: Given full-paper recall and a *"be a tough reviewer"* prompt, test-time reasoning chains actively hunt for logically irrefutable vulnerabilities—and latch onto the **exact simplifying assumptions, scale caps, or boundary regimes the authors already honestly disclosed in `Limitations` / `Discussion`**, spinning elaborate counter-scenarios that punish scientific candor.
2. **Test-Time Overthinking & Nitpick Inflation (过度推演找茬)**: Lacking a *"this draft is already sound—stop searching"* reward in critic mode, extended chain-of-thought elevates **measure-zero pathological corner cases, second-order confounders ($O(\epsilon^2)$), notation pedantry, and low-ROI auxiliary sweeps**, dressing minor flaws in intimidating technical prose so every nitpick masquerades as a fatal defect.
3. **Formalist Legalism & Multi-Round Contractive Soul Drift (防御性免责声明陷阱)**: Post-trained heavily against overclaiming, frontier critics treat bold conceptual synthesis and crisp `ABT` claims as "unproven leaps," pressuring authors to shrink insights into tautological empirical logs wrapped in stacked qualifiers. Across $\ge 2\text{–}3$ iterative critique-revision rounds, this acts as a **contractive smoothing operator** (*textual relaxation*) that sands away originality and leaves unreadable legalistic prose (*"不像人话"*).

## Bundled Components

1. **`llm-review-triage` Skill** (`skills/llm-review-triage/SKILL.md` + `references/`):
   - **Strict Two-Stage Anti-Sycophancy Gate**: Mandates **Stage A (Item-by-Item Adversarial Cross-Examination — Q1–Q5)** on every comment with **zero reflexive agreement and zero premature solution planning**; *only* comments proven valid, unstated, and first-order impactful (`survives_scrutiny = true`) advance to **Stage B (Surgical Resolution & Response Design)**.
   - **Pre-Gate -1 Internal Self-Falsification Audit & Pre-Triage Soul Lock**: Verifies that Main + Supplement tables do not contradict the Abstract (worse-than-random / 0-param floors, `t=0` scale artifacts, or null primary endpoints—blocking `ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION` and triggering `PIVOT_GENRE_OR_THESIS` when self-falsified) before locking the manuscript's `kABT` core insight and external `Limitations`.
   - **Anti-Defensive-Writing Charter**: Enforces **Exact Domain/Equation Scoping over Cowardly Qualifier Chains**, **Single-Locus Caveat Containment**, and **Multi-Round Contractive Drift Hard-Stops**.
2. **Deterministic Diff, Review-Citation & Triage Auditor (`scripts/audit_review_and_hedging.py`)**:
   - `verify-review <review.md> --tex <dir> --bib <refs.bib> --strict`: Fact-checks reviewer `Author (Year)` citations and `"..."` manuscript quotes before Stage-A triage.
   - `diff-audit <before> <after> --lock-invariants --strict`: Quantifies combined, English, and Chinese hedge-density surges, clause-level stacked qualifier chains (`might potentially appear to...` / `在一定程度上可能似乎...`), apologetic reviewer-appeasement scar tissue, length bloat, and dropped `\cite`/`\parencites`, `\ref`/`\label`, `\Metric`, unit-attached numbers, or inline/display math invariants.
   - `init-ledger` / `summarize-ledger [--prev-ledger prev.json]`: Enforces per-comment `critical_audit` presence, uncontestable cold-start `COMPREHENSION_GAP` resolution, verifiable in-manuscript `manuscript_evidence_anchor` on `CONTEST` (`UNANCHORED_CONTEST_REJECTION`), `ESCALATE_TO_AUTHOR` routing for external-context disputes, cross-round `Settled / Fixed / Churn` state-machine checks (`CROSS_ROUND_CHURN_DETECTED`), and compiles a Markdown **Area-Chair Action Brief**.
