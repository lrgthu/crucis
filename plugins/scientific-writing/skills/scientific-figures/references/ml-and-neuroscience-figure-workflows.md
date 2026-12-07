# Automatic Content-Driven Router: ML & Neuroscience `Figure 1` Schematics, Brain Maps, & Collision-Free Plots

> **Zero-Memory-Burden Principle**: Never ask the user to remember or name external galleries, icon libraries, or brain-plotting packages (`Fig1-Atlas`, `OpenTikZ`, `Bioicons`, `python-ggseg`, `yabplot`, `pycortex`, `brainglobe-heatmap`, `mne`, `adjustText`). **Inspect the task/manuscript content and route automatically** using the decision matrix and bundled CLI (`scripts/figure_asset_atlas.py`) below.

---

## 1. Automatic Content-to-Toolchain Router (Auto-Triggered)

Whenever planning, drafting, or refactoring any scientific figure, run mental (or CLI `figure_asset_atlas.py route --task "..."`) classification first and dispatch **automatically**:

| Detected Content / Task Signal | Automatic Toolchain Dispatch (Permissive `MIT` / `BSD` / `CC0` Stack) | Hard Guardrails |
| :--- | :--- | :--- |
| **ML Conceptual `Figure 1`, Architecture, or Method Teaser**<br>*(new model, algorithm, kernel, routing, training/inference mechanism)* | 1. **`figure_asset_atlas.py fig1`** (`--role prior-vs-ours,problem-setup,concept --tier oral,spotlight --include-rivals`)<br>2. **`figure_asset_atlas.py tikz`** (`OpenTikZ` compiling standalone `.tex` + `edit_contract`) *or* programmatic Matplotlib/SVG | **STRICTLY BAN** uneditable raster text-to-image PNG generators (`Nano Banana` / raw `gpt-image`); **BAN** pure code-wiring `pipeline` boxes lacking a `[BUT]` failure contrast! |
| **Neuroscience / NeuroAI `Figure 1` Experimental Paradigm & Hypothesis**<br>*(stimulus timeline, fMRI/M-EEG/Utah/Neuropixels/2P rig, cross-species bridge)* | 1. **`neuroscience-datasets` `query_kb.py`** (lock exact $N$, TR/Hz, canonical split, noise ceiling)<br>2. **`figure_asset_atlas.py fig1 --neuro --tier oral,spotlight --include-rivals`**<br>3. **`figure_asset_atlas.py bioicons`** (`macaque`, `mouse`, `neuron`, `cortex`, `apparatus` vector `.svg`s) + **TikZ / SVG / Matplotlib** | Prefer `--free-only` (`CC0`/`MIT`) icons, or print exact `CC-BY` author attribution in caption/acknowledgments; never use watermarked closed-source icons. |
| **Human Parcellated Cortical / Subcortical ROI Metrics**<br>*($R^2$, $\Delta R^2$, encoding weights, gradients across `V1..IT`, `Schaefer`, `Glasser`, `DKT`, `aseg`)* | - **Multi-panel 2D vector paper plates**: **`python-ggseg`** (`MIT`, pure 2D Matplotlib polygon `Axes`—zero headless OpenGL/VTK crashes!)<br>- **Unified 3D cortex + subcortex + `XTRACT` white-matter tracts**: **`yabplot`** (`MIT`) or **`BrainSpace`** (`BSD-3`) | Center diverging $\Delta R^2$ strictly at `0` (`TwoSlopeNorm(vcenter=0)`); use monotonic `viridis`/`cividis` for non-negative $R^2$. |
| **Whole-Cortex High-Resolution Voxelwise fMRI Maps**<br>*(`NSD` 7T, `UT-Natural-Speech`, `THINGS-fMRI` semantic/visual tuning)* | **`pycortex`** (`BSD-2`, flattened cortical sheets & 2D RGB/alpha maps) or **`nilearn.plotting.plot_surf_stat_map`** (`BSD-3`, `fsaverage` inflated meshes) | Export high-DPI (`600 DPI`) rasterized surface mesh inside vector axes/labels (`PDF` Type-42 fonts) so PDF viewers never lag. |
| **Rodent / NHP Brain Atlas Slices & Probe Tracks**<br>*(`Allen CCF`, mouse/macaque Neuropixels / 2-Photon regional scores)* | - **2D paper subplot heatmaps**: **`brainglobe-heatmap`** (`MIT`, native Matplotlib coronal/sagittal slice `Axes`)<br>- **3D probe trajectories & cell clouds**: **`brainrender`** (`BSD-3`) | Include explicit anatomical orientation (`A–P / D–V` or bregma mm) and scale bar. |
| **M/EEG & iEEG Spatiotemporal / Spectral Plots**<br>*(ERPs, scalp topographies, time-frequency ERSPs, sensor layouts)* | **`mne-python`** (`BSD-3`, `evoked.plot_joint` butterfly + peak topomaps, Morlet time-frequency spectrograms) | Mark stimulus onset (`t = 0 ms`, vertical dashed line), baseline window (`[-200, 0] ms`), and explicit physical units (`µV`, `fT/cm`, `dB`). |
| **Single-Unit / MUA / Ca²⁺ Population Rasters, PSTHs & State-Space Manifolds** | **Optimal-leaf-ordered raster** (`scipy.cluster.hierarchy.leaves_list` — `MIT`/`BSD`, zero `GPL` contamination) + **PSTH (`mean ± SEM`)** + **`dPCA`** (`MIT`) / PCA trajectories | Annotate stimulus/delay/go epochs with subtle gray spans; mark `t = 0` onset and trajectory arrows; include **Noise Ceiling (`NC`)** band on encoding plots. |
| **Dense Multi-Curve / Scatter Quantitative Plots with Tight Direct Labels** | **`publication_rcparams.py`** + **`adjustText`** (`MIT`) / **`matplotlib-label-lines`** (`MIT`) via `uv` PEP 723 inline dependencies | Eliminate legend boxes via right-hand or inline curve labels (`Wilke Law 4`), auto-repelling text collisions before `read_file` visual check. |

---

## 2. Closed-Loop Vector `Figure 1` Engineering Workflow (`Retrieve → Plan → Vector Render → Critic`)

Synthesizes the multi-stage orchestration of *PaperBanana* (`Retrieve → Plan → Style → Render → Critic`) while **replacing uneditable bitmap image generation with 100% editable vector code (`TikZ` / `Matplotlib` / `SVG`)** and our **5-Gate Assertion-Evidence Audit**:

### Step 1: Lock the Single Claim & Run Exemplar + Anti-Clone Retrieval
Run `<FIG_SKILL_DIR>/scripts/figure_asset_atlas.py` automatically:

```bash
ATLAS_CLI="<FIG_SKILL_DIR>/scripts/figure_asset_atlas.py"

# 1A. Retrieve Oral/Spotlight layouts matching your rhetorical argument + check closest rivals to avoid cloning
uv run "$ATLAS_CLI" fig1 \
  --role prior-vs-ours,problem-setup,concept \
  --tier oral,spotlight \
  --q "key-value cache sparse routing" \
  --include-rivals \
  --hosted --limit 8

# (Add --neuro for Neuroscience / Brain / fMRI / EEG / Spiking papers)
uv run "$ATLAS_CLI" fig1 --neuro --role prior-vs-ours,analysis-finding --tier oral,spotlight --limit 8

# 1B. Fetch top 2-3 CC-licensed reference thumbnails to local cache (or --out-dir ./figures/refs) and inspect via read_file
uv run "$ATLAS_CLI" fig1 --fetch iclr26-1449,icml26-0825 --thumb

# 1C. Pull parametric compiling TikZ templates (ML/Systems) or vector SVG Bioicons (Neuro/Bio)
uv run "$ATLAS_CLI" tikz --query "attention transformer" --limit 6
uv run "$ATLAS_CLI" tikz --pull flash-attention --out-dir ./figures/tikz_ref

uv run "$ATLAS_CLI" bioicons --query "macaque mouse neuron" --free-only --limit 8
uv run "$ATLAS_CLI" bioicons --pull Macaque,Pyramidal_Neuron --out-dir ./figures/icons
```

- **Rival Differentiation Rule**: Always inspect `closest_rivals_avoid_cloning`. Borrow spatial composition from *cross-topic* Oral/Spotlight exemplars making the same structural argument, and **deliberately differentiate** visual layout from your closest direct competitors!

### Step 2: Draft the Domain-Specific `[BUT → THEREFORE]` ASCII Blueprint + Hero-Panel Hierarchy
- **ML `Figure 1` Blueprint**:
  - **Left Panel `(a)` `[BUT — Concrete Prior Bottleneck]`**: Show a specific failure state on a concrete toy input (e.g., frozen wrong token, quadratic cache explosion, collapsed expert routing—marked with muted gray + subtle red/orange fault cue).
  - **Right Hero Panel `(b)` `[THEREFORE — Proposed Operator]`**: Allocate **45–60% visual area (*Hero Panel*)** to your core mathematical/system transformation (`① → ② → ③` with explicit tensor shapes/dimensions, never vague code class names!).
  - **Optional Bottom/Right Strip `(c)` `[Payoff]`**: Compact quantitative Pareto badge (`4.2× lower memory at 99.4% recall`).
- **Neuroscience / NeuroAI `Figure 1` Blueprint**:
  - **Panel `(a)` `[Stimulus & Recording Modality]`**: Naturalistic stimulus timeline (`TR` or `ms` scale bar) + vector subject/rig icon (`Bioicons` `Macaque` / `Mouse` / human fMRI-EEG) + exact cohort size ($N$) and canonical held-out split (`shared1000`, `wheretheressmoke`, `30-repeat test`).
  - **Panel `(b)` `[Anatomical / Parcellation Scope]`**: Clean 2D vector ROI map (`V1 → V2 → V4 → IT` or language network) in unified Okabe–Ito palette.
  - **Hero Panel `(c)` `[Competing Mechanistic Hypotheses — Strong Inference]`**: Visual contrast between $H_0 / H_1$ (*e.g.*, static divisive normalization vs. active stimulus-gated routing) showing what distinct empirical signature separates them.

### Step 3: Hero-Panel Layout & Pre-Render Data Sanity Gate
1. **Hero-Panel Visual Weight Law (Asymmetric Multi-Panel Plates)**:
   - Never give 6 panels equal `1/6` postage-stamp boxes when Panel `b` carries the main discovery! Allocate **45–60% of canvas area** (`GridSpec` width/height ratios like `[1.0, 1.65]`) to the **Hero Panel**, flanking it with compact context/control panels.
2. **Pre-Render Data Sanity Gate**:
   - Before rendering any empirical panel, assert programmatically: **(a)** non-degenerate variance across rows/ROIs (`np.nanstd(vals) > 0`), **(b)** zero `NaN`/`Inf` silent drops without explicit count disclosure, and **(c)** error bars (`95% CI` / `SEM`) match the exact replicate unit ($N$ subjects/seeds, never inflating $N$ by pooling correlated timepoints/voxels!).

---

## 3. Ready-to-Adapt ML & Neuroscience Production Recipes (`uv` PEP 723 Ready)

### Recipe 1: Cross-ROI Brain Encoding Plot with Noise-Ceiling (`NC`) Band & Paired Subject Dots
```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26", "scipy>=1.11"]
# ///
import matplotlib.pyplot as plt
import numpy as np
import scipy.stats


def plot_roi_encoding_with_noise_ceiling(
    rois: list[str],
    subj_scores_baseline: np.ndarray,  # shape: (n_subjects, n_rois)
    subj_scores_model: np.ndarray,     # shape: (n_subjects, n_rois)
    noise_ceiling_lo: np.ndarray,      # shape: (n_rois,)
    noise_ceiling_hi: np.ndarray,      # shape: (n_rois,)
    ylabel: str = "Held-out prediction ($R^2$)",
    width_in: float = 3.5,
) -> tuple[plt.Figure, plt.Axes]:
    """Plots paired across-subject ROI encoding performance bounded by each ROI's noise ceiling."""
    rng = np.random.default_rng(42)
    n_subj, n_rois = subj_scores_model.shape
    if n_subj < 2:
        raise ValueError(f"Across-subject Student-t 95% CI requires n_subj >= 2, got {n_subj}.")
    fig, ax = plt.subplots(figsize=(width_in, width_in * 0.72), constrained_layout=True)
    ax.grid(axis="y", color="#E5E5E5", linewidth=0.6, zorder=0)

    x = np.arange(n_rois, dtype=float)
    dx = 0.16

    for r_idx in range(n_rois):
        # Shaded Noise Ceiling band per ROI (standard in NSD / THINGS / TVSD)
        ax.fill_between(
            [r_idx - 0.32, r_idx + 0.32],
            noise_ceiling_lo[r_idx],
            noise_ceiling_hi[r_idx],
            color="#D9D9D9",
            alpha=0.65,
            lw=0,
            zorder=1,
        )
        # Paired individual subject lines + dots (honest N visibility!)
        jit = rng.uniform(-0.025, 0.025, size=n_subj)
        for s_idx in range(n_subj):
            ax.plot(
                [r_idx - dx + jit[s_idx], r_idx + dx + jit[s_idx]],
                [subj_scores_baseline[s_idx, r_idx], subj_scores_model[s_idx, r_idx]],
                color="#BDBDBD",
                lw=0.6,
                alpha=0.7,
                zorder=2,
            )
        ax.scatter(
            np.full(n_subj, r_idx - dx) + jit, subj_scores_baseline[:, r_idx],
            s=11, color="#7F7F7F", alpha=0.75, edgecolors="none", zorder=3,
        )
        ax.scatter(
            np.full(n_subj, r_idx + dx) + jit, subj_scores_model[:, r_idx],
            s=12, color="#0072B2", alpha=0.85, edgecolors="none", zorder=3,
        )

    # Group means + marginal Student-t 95% CI bars (paired within-subject slope direction
    # is shown by the connecting lines above; pair with a Delta = M_i - B_i contrast inset for paired CIs)
    t_crit = float(scipy.stats.t.ppf(0.975, df=n_subj - 1))
    for offset, mat, col, label in (
        (-dx, subj_scores_baseline, "#4D4D4D", "Baseline"),
        (+dx, subj_scores_model, "#004C7A", "Proposed"),
    ):
        mean = mat.mean(axis=0)
        sem = mat.std(axis=0, ddof=1) / np.sqrt(n_subj)
        ax.errorbar(
            x + offset, mean, yerr=t_crit * sem, fmt="o", color=col,
            markersize=4.5, lw=1.4, capsize=0, zorder=5, label=label,
        )

    ax.axhline(0.0, color="#888888", linestyle="--", lw=0.7, zorder=1)
    ax.text(
        n_rois - 0.68, noise_ceiling_hi[-1] + 0.01, "Noise ceiling",
        fontsize=7.5, color="#4D4D4D", ha="right", va="bottom",
    )
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    ax.set_xticks(x)
    ax.set_xticklabels(rois)
    ax.set_ylabel(ylabel)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return fig, ax
```

### Recipe 2: Optimal-Leaf-Ordered Population Raster + Stimulus Window + PSTH (Zero-GPL `rastermap` Alternative)
```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26", "scipy>=1.11"]
# ///
import matplotlib.pyplot as plt
import numpy as np
import scipy.cluster.hierarchy as sch
import scipy.spatial.distance as ssd


def plot_sorted_population_raster_psth(
    time_ms: np.ndarray,         # shape: (n_time,), stimulus onset at 0.0 ms
    trial_rates_hz: np.ndarray,  # shape: (n_trials, n_units, n_time)
    stim_window_ms: tuple[float, float] = (0.0, 250.0),
    width_in: float = 3.5,
) -> tuple[plt.Figure, tuple[plt.Axes, plt.Axes]]:
    """Sorts neural units by 1D hierarchical optimal-leaf similarity and plots heatmap + PSTH."""
    if trial_rates_hz.shape[0] < 2:
        raise ValueError(f"Trial SEM requires n_trials >= 2, got {trial_rates_hz.shape[0]}.")
    mean_unit_time = np.nanmean(trial_rates_hz, axis=0)  # (n_units, n_time)
    unit_std = np.nanstd(mean_unit_time, axis=1, keepdims=True)
    active_mask = np.isfinite(unit_std[:, 0]) & (unit_std[:, 0] > 1e-12)
    n_excluded = int((~active_mask).sum())
    if int(active_mask.sum()) < 2:
        raise ValueError("At least 2 non-constant units are required for correlation clustering.")
    active_rates = mean_unit_time[active_mask]
    z_units = (active_rates - np.nanmean(active_rates, axis=1, keepdims=True)) / unit_std[active_mask]
    dist = ssd.pdist(z_units, metric="correlation")
    linkage = sch.linkage(dist, method="average")
    order = sch.leaves_list(sch.optimal_leaf_ordering(linkage, dist))

    fig, (ax_top, ax_bot) = plt.subplots(
        2, 1, figsize=(width_in, width_in * 0.85),
         sharex=True, gridspec_kw={"height_ratios": [2.2, 1.0]}, constrained_layout=True,
    )
    im = ax_top.imshow(
        z_units[order], aspect="auto", cmap="viridis", vmin=-1.5, vmax=2.5,
        extent=[time_ms[0], time_ms[-1], len(order), 0], rasterized=True,
    )
    ax_top.axvline(0.0, color="#FFFFFF", linestyle="--", lw=0.9)
    excl_note = f", {n_excluded} silent excluded" if n_excluded > 0 else ""
    ax_top.set_ylabel(f"Sorted units ($n={len(order)}${excl_note})")
    fig.colorbar(im, ax=ax_top, fraction=0.035, pad=0.02, label="Z-scored rate")

    pop_trials = trial_rates_hz.mean(axis=1)  # (n_trials, n_time)
    pop_mean = pop_trials.mean(axis=0)
    pop_sem = pop_trials.std(axis=0, ddof=1) / np.sqrt(pop_trials.shape[0])

    ax_bot.axvspan(stim_window_ms[0], stim_window_ms[1], color="#EAEAEA", zorder=0)
    ax_bot.axvline(0.0, color="#555555", linestyle="--", lw=0.8, zorder=1)
    ax_bot.fill_between(time_ms, pop_mean - pop_sem, pop_mean + pop_sem, color="#56B4E9", alpha=0.4, zorder=2)
    ax_bot.plot(time_ms, pop_mean, color="#0072B2", lw=1.5, zorder=3)
    ax_bot.set_xlabel("Time from stimulus onset (ms)")
    ax_bot.set_ylabel("Rate (Hz)")
    for sp in ("top", "right"):
        ax_bot.spines[sp].set_visible(False)
    return fig, (ax_top, ax_bot)
```

### Recipe 3: Collision-Free Direct-Labeled Pareto Frontier (`adjustText` + `uv` Inline)
```python
# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8", "numpy>=1.26", "adjustText>=1.2"]
# ///
import adjustText
import matplotlib.pyplot as plt
import numpy as np


def plot_pareto_frontier_direct_labeled(
    names: list[str],
    cost_x: np.ndarray,
    quality_y: np.ndarray,
    focal_name: str,
    xlabel: str,
    ylabel: str,
    width_in: float = 3.5,
) -> tuple[plt.Figure, plt.Axes]:
    """Plots a true non-dominated 2D cost-quality Pareto frontier (lower cost_x, higher quality_y)."""
    cost_arr = np.asarray(cost_x, dtype=float)
    qual_arr = np.asarray(quality_y, dtype=float)
    if len(names) != cost_arr.size or cost_arr.size != qual_arr.size or cost_arr.size == 0:
        raise ValueError("names, cost_x, and quality_y must have equal non-zero length.")

    # Non-dominated frontier: no j has cost_j <= cost_i and qual_j >= qual_i with >=1 strict inequality
    on_frontier = np.ones(cost_arr.size, dtype=bool)
    for idx in range(cost_arr.size):
        dominated = (
            (cost_arr <= cost_arr[idx])
            & (qual_arr >= qual_arr[idx])
            & ((cost_arr < cost_arr[idx]) | (qual_arr > qual_arr[idx]))
        )
        if np.any(dominated):
            on_frontier[idx] = False

    fig, ax = plt.subplots(figsize=(width_in, width_in * 0.72), constrained_layout=True)
    ax.grid(True, color="#EAEAEA", linewidth=0.6, zorder=0)

    front_idx = np.flatnonzero(on_frontier)
    front_order = front_idx[np.argsort(cost_arr[front_idx])]
    ax.plot(
        cost_arr[front_order], qual_arr[front_order],
        color="#0072B2", linestyle="--", lw=1.1, zorder=2,
    )

    texts = []
    for idx, (name, cx, qy) in enumerate(zip(names, cost_arr, qual_arr)):
        is_focal = name == focal_name
        is_front = bool(on_frontier[idx])
        pt_col = "#D55E00" if is_focal else ("#0072B2" if is_front else "#8C8C8C")
        txt_col = "#9E4300" if is_focal else ("#004C7A" if is_front else "#4D4D4D")
        marker = "o" if is_front else "s"
        ax.scatter(cx, qy, s=36 if is_focal else 22, marker=marker, color=pt_col, zorder=4 if is_focal else 3)
        texts.append(
            ax.text(
                cx, qy, f" {name}", fontsize=7.5, color=txt_col,
                fontweight="bold" if is_focal else "normal",
            )
        )

    adjustText.adjust_text(
        texts, x=cost_arr, y=qual_arr, ax=ax,
        arrowprops={"arrowstyle": "-", "color": "#BFBFBF", "lw": 0.5},
    )
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return fig, ax
```
