# Global Scientific Writing & Figure Rules (Schimel · Olson · Gopen & Swan · Doumont · Alley · Wilke · Rougier)

## 1. Dual-Skill Scope Gate (Research Only; Everyday & Ops Exempt)

- **GATE A — Scholarly Research Prose & Talks (`scientific-writing` $\implies$ Auto-Loads `scientific-figures`)**:
  Whenever `/scientific-writing` is invoked or **any** research session, subagent, workflow, or swarm involves **formal scientific writing or oral storytelling** (manuscripts, proposals, peer reviews, rebuttals, theses, talks):
  - You **MUST** read **BOTH** `scientific-writing` (`skills/scientific-writing/SKILL.md`) **AND** `scientific-figures` (`skills/scientific-figures/SKILL.md`) **before** outlining, drafting, or revising (plus `references/figure-table-assertion-evidence-audit.md` when auditing/revising visuals), and propagate both to subagents.
  - **Conditional Bridges**: Load `scholarly-graph-audit` / `literature-evidence-workflow` only for `Intro`/`Related Work`/`Rebuttal` positioning, `Tier-3` pivots ($H_1 \to H_2$), or `.bib` verification (`bib-verify`). On **AI/LRM reviews**, run `llm-review-triage` first.
- **GATE B — Standalone 2D Scientific Figures, Tables, Storyboards, & Slides (`scientific-figures`)**:
  Whenever designing, auditing, or refactoring 2D research plots, `Figure 1` schematics, brain maps, tables, posters, or `16:9` slides:
  - Read `scientific-figures` (`skills/scientific-figures/SKILL.md`), **inspect rendered `.png`s via `read_file`**, and auto-route: **(1) `Figure 1`/Schematics** $\to$ `figure_asset_atlas.py` (`fig1`, `tikz`, `bioicons`; **ban raster text-to-image PNGs**); **(2) Brain/Neuro** $\to$ `python-ggseg`, `yabplot`/`nilearn`/`pycortex`, `brainglobe-heatmap`, `mne`, or sorted rasters + **Noise-Ceiling bands**; **(3) Tight Labels** $\to$ `adjustText` + **Hero-Panel** (`45–60%` area).
- **EXEMPT**: Everyday chat, software `README.md`/docstrings/PRs, non-scientific UI, ops runbooks, and 3D biomolecular sidecars (`biomolecular-structure-viewer`).

---

## 2. Core Architecture, Visual & Consistency Guardrails

1. **Anti-Patchwork Triage**: Never bolt new results onto older drafts (`"Moreover..."`). Triage first: **Tier 1** (typos/`\ref`/pure numeric sync); **Tier 2** (rewrite affected section as nested `ABT`); **Tier 3 — Default** (lock metrics/citations, re-distill one Dobzhansky `kABT` bottom-up, run 5-Gate Visual Audit, rewrite `O → C → A → R` top-down).
2. **Narrative & Sentence Mechanics**: Build on **`ABT`** (ban `AAA` dumps, `DHY` zig-zags, `"little is known"`, Bizzwidgets); state Challenge as `"To determine X, we evaluated Y"`; separate **Data → Inference → Interpretation** via effect sizes; contain caveats in one `"But, yes"` locus; align **Topic (Old) $\to$ Action Verb $\to$ Stress (New)** and run `De-Slop`.
3. **5-Gate Visuals & Perceptual Integrity**: Pass Necessity/Medium, 1-Sentence Claim, Unique Slot, Inference Bridge, and `<2 s` SNR. Start linear bars at `0`, plot ratios on log scale at `1`, scale bubble **area**, ban `Mean ± 2·SD` bars / `jet` / static 3D / `.jpeg`, put findings in Topic (`"Error spiked 4.8x (Fig. 2b)"`, never `"Figure 2 shows..."`), and cite 100% of visuals in order.
4. **Protocol, Floor, Scale & Blind-PDF Lock**: Verify `primary_benchmark` metrics against 8-Tuple Protocols, **Uniform Random & 0-Param floors**, **`t=0` scale symmetry**, and **formula-to-prose noun fidelity** (`compile_manuscript_metrics.py compile ... --strict`, pivoting to `diagnostic_refutation` / `benchmark_audit` on floor meltdown), enforce `Companion Table~S*` & rival-row checks (`lint_manuscript_visuals.py ... --strict`), and run **1 isolated cross-family pure-PDF blind review (`--stage-blind-pdf-pack`)**.
