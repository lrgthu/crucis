---
name: scientific-figures
description: >-
  Scientific figure & table assertion-evidence auditing, data visualization,
  schematic routing, Booktabs table design, and slide visual storytelling
  (Doumont, Alley, Frankel & DePace, Wilke, Rougier). Use when auditing visuals,
  planning storyboards, or coding/styling 2D research plots, Figure 1
  schematics, brain maps, tables, or 16:9 slides.
---

# Scientific Figures, Tables & Assertion-Evidence Audit Skill

> **Core Premise**: Every scientific figure, sub-panel, and table is an **active deductive step**, never a trophy of lab effort. Each visual must earn its medium, state a **one-sentence verb-driven claim**, occupy a unique **`OCAR`/`ABT` slot**, and honor visual perception *(Doumont 2009; Alley; Frankel & DePace 2012; Cargill & O'Connor; Wilke 2019; Rougier et al. 2014)*.

## Task Routing, Helper Module & Bundled CLIs

| Task | Reference / Resource | CLI Command (`<SKILL_DIR>/scripts/figure_asset_atlas.py`) |
| :--- | :--- | :--- |
| **Auditing visuals & keep/cut/merge ledger** | [figure-table-assertion-evidence-audit.md](./references/figure-table-assertion-evidence-audit.md) | `uv run "<SKILL_DIR>/../scientific-writing/scripts/lint_manuscript_visuals.py" main.tex` |
| **`Figure 1` schematics, Neuro maps & tight labels** | [ml-and-neuroscience-figure-workflows.md](./references/ml-and-neuroscience-figure-workflows.md) | `uv run "<SKILL_DIR>/scripts/figure_asset_atlas.py" route --task "..."` |
| **Choosing chart types, scales & uncertainty encodings** | [chart-directory-and-encodings.md](./references/chart-directory-and-encodings.md) | — |
| **Styling plots, Booktabs tables & `16:9` slides** | [design-principles-tables-and-storytelling.md](./references/design-principles-tables-and-storytelling.md) | `uv run "<SKILL_DIR>/scripts/figure_asset_atlas.py" audit-palette --mode qualitative` |
| **Matplotlib `scale=1.0`, palettes & geometry QA** | [publication_rcparams.py](./resources/publication_rcparams.py) | `uv run "<SKILL_DIR>/scripts/figure_asset_atlas.py" audit-render fig.pdf --strict` |

---

## Mandatory 5-Phase Audit & Visualization Workflow

### Phase 0: 5-Gate Visual Assertion-Evidence Audit ([figure-table-assertion-evidence-audit.md](./references/figure-table-assertion-evidence-audit.md))
Before coding or polishing any visual (inspecting existing `.png` renders via `read_file` or decomposing multi-page `.pdf`s via `paper-processing` when installed), test all 5 gates—if Gates 1–4 fail, refactor, inline, or cut:
1. **Existence & Right Medium**: `<= 4` flat numbers $\to$ **inline prose**; exact decimal lookup $\to$ **Booktabs Table**; trends, distributions, scaling, Pareto fronts $\to$ **Figure** (**zero duplicate main-text table + plot**).
2. **One-Sentence Claim**: Complete verb-driven finding (*what it proves*, never `"Ablation study"`).
3. **Unique Story Slot & Panel Unity**: `Assertion 1 → Assertion K` reconstructs `[BUT] → [HOW] → [THEREFORE] → [WHY] → [SCOPE]`; every compound sub-panel is cited and shares one umbrella claim.
4. **Unbroken Visual Inference Bridge**: Shared baselines, aligned facet scales, explicit uncertainty/CIs, and honest `"But, yes"` calibration to outliers.
5. **`<2 s` Signal-to-Noise**: Upgrade accuracy+latency tables to **2D Pareto plots**, tall `90%` bars to **$\Delta$ contrast plots**, and code-box `Fig. 1`s to **`[BUT] Bottleneck (a) → [THEREFORE] Mechanism (b)`**. Emit the **Visual Audit Ledger** (`KEEP` / `REFACTOR` / `SPLIT` / `MERGE` / `INLINE TO PROSE` / `DEMOTE OR DELETE`).

### Phase 1: Medium Adaptation & Repeatable Code ([publication_rcparams.py](./resources/publication_rcparams.py))
- **Triage `Wrong → Bad → Ugly`**: Fix broken math/units/impossible KDE tails (`Wrong`) and perceptual distortions (`Bad`) before cosmetic polish (`Ugly`).
- **Scripted & Seeded**: Generate figures from tidy data with explicit `np.random.default_rng(42)` and `apply_publication_style()` (`pdf.fonttype = 42`, `savefig.bbox = "standard"`).
- **Never Copy-Paste Paper Figures Into Slides**:
  - **Paper**: Exact physical column width (`figsize_for("single")` = `3.5 in`, `"double"` = `7.0 in`), **`7–9 pt` fonts** (use `>= 7.2 pt` when labels contain `$R^2$` sub/superscripts so `0.7x` math scripts stay `>= 5.0 pt`), included in LaTeX at `scale=1.0`.
  - **Oral Slides (`16:9` Alley Assertion-Evidence)**: Rebuild from scratch with a `1–2` line (`8–14` word) **full-sentence Assertion headline**, **`14–18 pt` horizontal text**, `2.0–3.0 pt` lines, and zero bullet lists.

### Phase 2: Automatic Domain & Chart Routing ([ml-and-neuroscience-figure-workflows.md](./references/ml-and-neuroscience-figure-workflows.md) · [chart-directory-and-encodings.md](./references/chart-directory-and-encodings.md))
Auto-dispatch by content without waiting for user tool names:
1. **`Figure 1` / Conceptual / Paradigm Schematics**:
   - Run `figure_asset_atlas.py fig1 -q "..." --tier oral,spotlight --include-rivals` (normative exemplars + anti-clone check), `tikz -q "..."` (`OpenTikZ` `.tex` + `edit_contract`), and `bioicons -q "..."` (`CC0`/`MIT`/`CC-BY` vector `.svg` icons). **Strictly ban uneditable raster text-to-image PNGs!**
2. **Brain / Neuroscience Quantitative Data**:
   - Auto-select `python-ggseg` (2D atlas polygons), `yabplot` / `nilearn` / `pycortex` (3D surfaces/flatmaps), `brainglobe-heatmap` (Allen CCF slices), `mne` (joint topomaps), optimal-leaf-ordered rasters + PSTHs, and **shaded Noise-Ceiling (`NC`) bands**.
   - For 3D proteins/complexes, prefer interactive `biomolecular-structure-viewer` (when supported by host IDE), falling back to `pymol` for static print plates.
3. **Quantitative Encoding Essentials** (full matrix in [chart-directory-and-encodings.md](./references/chart-directory-and-encodings.md)):
   - **Amounts & Ratios**: Linear bars/areas **start at `0`**; Cleveland dots for tight non-zero ranges; **ratios/fold-changes ALWAYS on log scale anchored at `1`**.
   - **Distributions & Uncertainty**: Prefer sina/violin/boxplot/ECDF/ridgelines (ban `Mean ± 2·SD` spread bars and overlapping histograms); plot **contrast CIs directly vs. $\Delta = 0$** (use $t_{0.975, N-1}$ for small-$N$ cohorts; never eyeball overlapping group error bars).
   - **Multi-Panel & Tight Labels**: Allocate **`45–60%` area** to the Hero Panel on asymmetric plates and resolve tight direct labels with `adjustText` / `matplotlib-label-lines`.

### Phase 3: Color, Typography, Captions & Booktabs Tables ([design-principles-tables-and-storytelling.md](./references/design-principles-tables-and-storytelling.md))
- **Color & CVD Modes**: Use neutral gray for context and vivid accent for focal findings (`<= 8` categories, synchronized 8-color `OKABE_ITO_CYCLE` + 8 `SOLID_MARKERS` + direct labels; ban `jet`/`rainbow` and static 3D; center diverging maps via `TwoSlopeNorm(vmin=-m, vcenter=0, vmax=m)`).
  - Verify categorical series via `audit-palette --mode qualitative` (CIE $\Delta E^*_{ab} \ge 12$, Brettel dichromatic CVD $\Delta E^*_{ab} \ge 10.5$, `WCAG >= 2.1`) and ordered lightness ramps via `--mode sequential` (strict monotonic $L^*$, adjacent $\Delta L^* \ge 10$ scaled for $>6$ stops, dark anchor `WCAG >= 3.0`, per-stop `WCAG >= 1.4` or `>= 1.6` for high-chroma yellows).
- **Captions & Booktabs Tables**: Omit top canvas titles on paper plots; place a **self-contained declarative takeaway caption below** figures (units, $n$, error-bar definition). Format tables with **zero vertical lines**, **zero inter-row lines**, **right-aligned numbers and numeric headers**, and **caption above**.
- **Formats**: Export TrueType `.pdf` (`rasterized=True` on `>100k`-point scatter layers) or `.svg` + lossless `>=300 DPI` `.png`; **strictly ban `.jpeg`**.

### Phase 4: Mandatory Post-Render Visual & Geometry QA Gate
Before delivering any generated figure:
1. Run `audit_matplotlib_figure(fig)` + `export_panel_crops(fig, out_dir)` from `publication_rcparams.py` (catches `text-text` overlaps, `text-spine` crossings, `<5 pt` text, and `>1.5 pt` spine misalignments), plus `figure_asset_atlas.py audit-render <fig.pdf|fig.svg> --strict`.
2. **Visually inspect** the rendered `.png` (and per-panel crops on dense plates) via `read_file` to confirm zero clipped/colliding labels, exact protocol/sign match with manuscript tables, and `<2 s` claim legibility (running a caption-stripped cold-start `Paraphrase-First` subagent check on flagship `Figure 1` / discovery plates, and delivering saved `Artifact-First` figure files). Iterate until 100% clean.
