# Global Scientific Writing & Figure Rules (Schimel · Olson · Gopen & Swan · Doumont · Alley · Frankel & DePace · Wilke · Rougier)

## 1. Dual-Skill Scope Gate (Research Only; Everyday & Ops Exempt)

- **GATE A — Scholarly Research Prose & Talks (`scientific-writing` $\implies$ Auto-Loads `scientific-figures`)**:
  Whenever `/scientific-writing` is invoked or **any** research session, subagent, workflow, or swarm involves **formal scientific writing or oral storytelling**—manuscripts, paper sections, grant proposals, peer reviews, author rebuttals, theses, research talks/pitches, or formal science outreach:
  - You **MUST** read **BOTH** `scientific-writing` (`skills/scientific-writing/SKILL.md`) **AND** `scientific-figures` (`skills/scientific-figures/SKILL.md`) **before** outlining, drafting, or revising (plus `references/figure-table-assertion-evidence-audit.md` whenever storyboarding, auditing, or revising figures/tables/slides), and propagate **both** skills to subagents/workflows.
  - **Conditional Literature Bridge**: Invoke `scholarly-graph-audit` / `literature-evidence-workflow` selectively for (1) ungrounded `Intro`/`Related Work`/`Background`/`Rebuttal` positioning, (2) `Tier-3` thesis pivots ($H_1 \to H_2$), and (3) verifying new/final `.bib` entries (`bib-verify`). Exempt pure prose tightening and locked internal `Methods`/`Results` edits.
- **GATE B — Standalone 2D Scientific Figures, Tables, Storyboards, & Slides (`scientific-figures`)**:
  Whenever `/scientific-figures` is invoked or **any** task involves **auditing/planning visuals, or designing, coding, refactoring, or captioning 2D research plots, `Figure 1` schematics, brain maps, tables, posters, or slides**:
  - Read `scientific-figures` (`skills/scientific-figures/SKILL.md` + task-relevant `references/*.md`), **inspect rendered `.png` outputs via `read_file`**, and **auto-route by content**: **(1) `Figure 1`/Schematics** $\to$ `figure_asset_atlas.py` (`fig1`, `tikz`, `bioicons`; **ban uneditable raster text-to-image PNGs**); **(2) Brain/Neuro Data** $\to$ `python-ggseg`, `yabplot`/`nilearn`/`pycortex`, `brainglobe-heatmap`, `mne`, or sorted rasters + **Noise-Ceiling bands**; **(3) Tight Labels** $\to$ `adjustText` + **Hero-Panel** (`45–60%` area).
- **EXPLICIT EXEMPTION**: Everyday chat, software `README.md`/docstrings/PRs/commits, non-scientific UI, ops dashboards/runbooks, routine emails, and 3D biomolecular structures (`biomolecular-structure-viewer` sidecar) are **exempt**.

---

## 2. Core Architecture, Prose, Visual & Consistency Guardrails

1. **Anti-Patchwork Holistic Reconstruction (反补丁写作铁律)**:
   - Never bolt new experiments onto older drafts via `"Moreover..."` insertions. Triage every existing draft first:
     - **Tier 1 (Minor Fix)**: In-place edit *only* for typos, `\cite`/`\ref`, or pure numeric sync with zero claim/arc change.
     - **Tier 2 (Bounded Reinforcement)**: Rewrite the entire affected subsection/section as a nested `ABT` arc.
     - **Tier 3 (Thesis/Scope Shift or Patchwork Debt — Default)**: Lock verified metrics/protocols/citations, re-distill one Master `kABT` bottom-up via the Dobzhansky Template (reframing null/boundary results as Assumption-Refutation `ABT`s), run the 5-Gate Visual Audit, and rewrite top-down (`O → C → A → R`).
2. **Storytelling & Sentence Mechanics (Schimel · Olson · Gopen & Swan)**:
   - Build abstracts, funnels, and talks on **`ABT`** (ban `AAA` fact dumps, `DHY` multi-turn zig-zags, `"little is known"`, author-subject lists, and solution-first Bizzwidgets).
   - State Challenge as `"To determine X, we evaluated Y"`, separate **Data → Inference → Interpretation** via effect sizes, air caveats cleanly (`"But, yes"`), match `Resolution` width to `Opening`, align **Topic (Old) $\to$ Concrete Verb $\to$ Stress (New)**, and scrub AI-slop clichés (`De-Slop`).
3. **5-Gate Visual Audit, Perceptual Integrity & Prose ⇄ Visual Lock**:
   - Every visual must pass Deletion Counterfactual & Right Medium, 1-Sentence Verb-Driven Claim, Unique Story Slot, Unbroken Visual Inference Bridge, and `<2 s` Signal-to-Noise.
   - Start linear bars/areas at `0`, plot ratios on log scales anchored at `1`, scale bubble **area** $\propto$ value, ban `Mean ± 2·SD` spread bars / `jet` / static 3D / `.jpeg`, rebuild slides at `16:9` (`14–18 pt` text, assertion headline), put scientific findings in Topic (`"Error spiked 4.8-fold (Fig. 2b)"`, never `"Figure 2 shows..."`), and cite 100% of visuals in order (`lint_manuscript_visuals.py`).
4. **Protocol Lock, Analytical Floors, Scale Symmetry & Blind-PDF Gate**:
   - Verify every primary metric against its **8-Tuple Protocol**, **Exact Uniform Random & 0-Param floors**, **`t=0` scale symmetry**, and **formula-to-prose noun fidelity** (`compile_manuscript_metrics.py compile <registry.json> --tex <dir> --strict`); pivot to `diagnostic_refutation` if prescriptive claims fail floor/scale checks.
   - Enforce multi-root `Companion Table~S*` entailment, zero undiscussed superior table rivals, and **1 isolated cross-family pure-PDF blind review (`--stage-blind-pdf-pack`)** before submission.
