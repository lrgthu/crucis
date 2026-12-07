"""Publication & Slide Matplotlib Presets (Wilke 2019 + Rougier, Droettboom & Bourne 2014).

Provides:
- Colorblind-safe Okabe-Ito qualitative palette + paired light-fill / dark-text shades (Wilke Ch. 19-20)
- Exact physical journal column widths (Nature/Science, NeurIPS/ICML, IEEE/PLOS, 16:9 Slides)
- High-data-ink, despined Matplotlib rcParams with Type-42 TrueType vector PDF embedding (Wilke Ch. 23-27)
- Perpendicular context-grid, direct-label, and repeatable RNG helpers
"""

from __future__ import annotations

import math
import pathlib
from collections.abc import Sequence
from typing import Any

import matplotlib as mpl
import matplotlib.collections as mpl_collections
import numpy as np

# Colorblind-safe Okabe-Ito palette (Wilke Table 19.1)
OKABE_ITO = {
    "orange": "#E69F00",
    "sky_blue": "#56B4E9",
    "bluish_green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermilion": "#D55E00",
    "reddish_purple": "#CC79A7",
    "black": "#000000",
    "gray": "#7F7F7F",
    "light_gray": "#CCCCCC",
}

# Paired (light_fill, dark_stroke_or_text) hues so thin direct-label text stays crisp (Wilke Ch. 20)
OKABE_ITO_PAIRED_SHADES = {
    "blue": ("#A6CEE3", "#004C7A"),
    "vermilion": ("#F4B69C", "#9E3D00"),
    "bluish_green": ("#9FD8C7", "#006B4D"),
    "orange": ("#F9DFA2", "#A36E00"),
    "reddish_purple": ("#E8C4D8", "#8C436A"),
    "gray": ("#E0E0E0", "#4D4D4D"),
}

OKABE_ITO_CYCLE = [
    "#0072B2",  # blue
    "#D55E00",  # vermilion
    "#009E73",  # bluish green
    "#E69F00",  # orange
    "#CC79A7",  # reddish purple
    "#56B4E9",  # sky blue
    "#000000",  # black
]

# Solid filled marker cycle for redundant coding without noisy hollow line-drawings (Wilke Ch. 20 & 25)
SOLID_MARKERS = ["o", "s", "^", "D", "v", "P"]

# Exact physical column widths in inches (include in LaTeX at scale=1.0, Wilke Ch. 24 & Rougier Rule 3)
COLUMN_WIDTHS_IN = {
    "single": 3.50,
    "double": 7.00,
    "nature_1col": 3.50,      # 89 mm
    "nature_1.5col": 4.72,    # 120 mm
    "nature_2col": 7.20,      # 183 mm
    "neurips_half": 2.70,
    "neurips_full": 5.50,
    "icml_1col": 3.25,
    "icml_2col": 6.75,
    "ieee_1col": 3.45,
    "ieee_2col": 7.00,
    "slide_half": 6.00,
    "slide_full": 11.50,
}


def apply_publication_style(medium: str = "paper") -> None:
    """Apply clean, balanced rcParams adapted to 'paper' or 'slide' (Wilke Ch. 23-27, Rougier Rules 3 & 5)."""
    is_slide = medium.lower() == "slide"
    base_font = 16 if is_slide else 8.5
    line_width = 2.4 if is_slide else 1.3
    axes_lw = 1.2 if is_slide else 0.7

    mpl.rcParams.update({
        # Editable TrueType fonts in PDF/PS & preserved text in SVG (Wilke Ch. 27)
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        # Typography (Wilke Ch. 24: never tiny unreadable labels!)
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica", "Liberation Sans"],
        "font.size": base_font,
        "axes.titlesize": base_font + (2 if is_slide else 0.5),
        "axes.labelsize": base_font,
        "xtick.labelsize": base_font - (2 if is_slide else 1.0),
        "ytick.labelsize": base_font - (2 if is_slide else 1.0),
        "legend.fontsize": base_font - (2 if is_slide else 1.0),
        # Balanced data & context: despined top/right, clean outward ticks (Wilke Ch. 23)
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": axes_lw,
        "axes.grid": False,
        "grid.color": "#E2E2E2",
        "grid.linewidth": 0.6,
        "axes.prop_cycle": mpl.cycler(color=OKABE_ITO_CYCLE),
        # Lines & Solid Markers (scaled proportionally with font size, Wilke Ch. 24-25)
        "lines.linewidth": line_width,
        "lines.markersize": 7.2 if is_slide else 4.5,
        "patch.edgecolor": "none",  # Solid fills without noisy outlines by default (Wilke Ch. 25)
        # Ticks
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": axes_lw,
        "ytick.major.width": axes_lw,
        "xtick.major.size": 5.0 if is_slide else 3.0,
        "ytick.major.size": 5.0 if is_slide else 3.0,
        # Clean legend without chartjunk box
        "legend.frameon": False,
        # Layout & lossless high-DPI PNG fallback (preserve exact figsize width for scale=1.0; never JPEG!)
        "figure.constrained_layout.use": True,
        "savefig.dpi": 300 if is_slide else 600,
        "savefig.bbox": "standard",
        "savefig.pad_inches": 0.03,
        # Monotonic perceptually uniform default colormap (never jet/rainbow, Wilke Ch. 4 & 19)
        "image.cmap": "viridis",
    })


def figsize_for(preset: str = "icml_1col", aspect: float = 0.68) -> tuple[float, float]:
    """Return (width_in, height_in) for a given venue preset and height/width aspect ratio."""
    if preset not in COLUMN_WIDTHS_IN:
        valid = ", ".join(sorted(COLUMN_WIDTHS_IN))
        raise ValueError(f"Unknown figure width preset {preset!r}; expected one of: {valid}")
    if not 0.1 <= aspect <= 5.0:
        raise ValueError(f"aspect must lie in [0.1, 5.0], got {aspect!r}")
    w = COLUMN_WIDTHS_IN[preset]
    return (w, round(w * aspect, 2))


def add_perpendicular_grid(ax: mpl.axes.Axes, vary_along: str = "y") -> None:
    """Add light-gray major gridlines perpendicular to the primary variable of interest (Wilke Ch. 23)."""
    grid_axis = "y" if vary_along == "y" else "x"
    ax.grid(axis=grid_axis, color="#E2E2E2", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)


def repeatable_rng(seed: int = 42) -> np.random.Generator:
    """Return a seeded Generator so jitter/bootstrap/draws are pixel-repeatable (Wilke Ch. 28)."""
    return np.random.default_rng(seed)


def _collect_off_axis_tick_texts(fig: mpl.figure.Figure) -> set[mpl.text.Text]:
    """Collects pre-allocated tick Text artists lying outside active axis view limits."""
    off_axis: set[mpl.text.Text] = set()
    for ax in fig.axes:
        x_lo, x_hi = sorted(ax.get_xlim())
        for tick in list(ax.xaxis.get_major_ticks()) + list(ax.xaxis.get_minor_ticks()):
            if not (x_lo - 1e-9 <= float(tick.get_loc()) <= x_hi + 1e-9):
                off_axis.add(tick.label1)
                off_axis.add(tick.label2)
        y_lo, y_hi = sorted(ax.get_ylim())
        for tick in list(ax.yaxis.get_major_ticks()) + list(ax.yaxis.get_minor_ticks()):
            if not (y_lo - 1e-9 <= float(tick.get_loc()) <= y_hi + 1e-9):
                off_axis.add(tick.label1)
                off_axis.add(tick.label2)
    return off_axis


def check_text_overlaps(
    fig: mpl.figure.Figure, pad_px: float = 1.0
) -> list[str]:
    """Detects overlapping visible Text artists or canvas clipping at physical size.

    Args:
        fig: Matplotlib Figure to inspect prior to final export.
        pad_px: Minimum pixel clearance required between distinct text bboxes.

    Returns:
        List of human-readable warning strings (`TEXT_OVERLAP` or `CANVAS_CLIP`);
        empty list when all visible text labels are cleanly separated inside canvas.

    Raises:
        ValueError: If pad_px is negative, out of bounds, or NaN.
    """
    if not 0.0 <= pad_px <= 100.0:
        raise ValueError(f"pad_px must lie in [0.0, 100.0], got {pad_px!r}.")
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    canvas_bbox = fig.bbox
    off_axis = _collect_off_axis_tick_texts(fig)
    boxes: list[tuple[str, Any]] = []
    for txt in fig.findobj(mpl.text.Text):
        if txt in off_axis:
            continue
        label = txt.get_text().strip()
        if not txt.get_visible() or not label:
            continue
        bb = txt.get_window_extent(renderer=renderer)
        if bb.width <= 0.5 or bb.height <= 0.5:
            continue
        boxes.append((label[:28], bb))

    issues: list[str] = []
    for idx, (lbl_a, bb_a) in enumerate(boxes):
        if (
            bb_a.x0 < canvas_bbox.x0 - 1.0
            or bb_a.y0 < canvas_bbox.y0 - 1.0
            or bb_a.x1 > canvas_bbox.x1 + 1.0
            or bb_a.y1 > canvas_bbox.y1 + 1.0
        ):
            issues.append(f"CANVAS_CLIP: {lbl_a!r} extends outside figure bounds.")
        for lbl_b, bb_b in boxes[idx + 1 :]:
            if (
                bb_a.x0 - pad_px < bb_b.x1
                and bb_a.x1 + pad_px > bb_b.x0
                and bb_a.y0 - pad_px < bb_b.y1
                and bb_a.y1 + pad_px > bb_b.y0
            ):
                issues.append(f"TEXT_OVERLAP: {lbl_a!r} collides with {lbl_b!r}.")
    return issues


def _srgb_channel_to_linear(chan_255: int) -> float:
    """Converts an 8-bit sRGB channel (0..255) to IEC 61966-2-1 linear light."""
    norm = chan_255 / 255.0
    if norm <= 0.04045:
        return norm / 12.92
    return ((norm + 0.055) / 1.055) ** 2.4


def _hex_to_luminance_and_lab(hex_code: str) -> tuple[float, float, float, float]:
    """Computes relative luminance Y in [0, 1] and CIE 1976 `(L*, a*, b*)` (D65)."""
    raw = hex_code.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {hex_code!r}.")
    r_lin = _srgb_channel_to_linear(int(raw[0:2], 16))
    g_lin = _srgb_channel_to_linear(int(raw[2:4], 16))
    b_lin = _srgb_channel_to_linear(int(raw[4:6], 16))
    lum = 0.2126 * r_lin + 0.7152 * g_lin + 0.0722 * b_lin
    xr = (0.4124564 * r_lin + 0.3575761 * g_lin + 0.1804375 * b_lin) / 0.95047
    zr = (0.0193339 * r_lin + 0.1191920 * g_lin + 0.9503041 * b_lin) / 1.08883
    eps = 216.0 / 24389.0
    kap = 24389.0 / 27.0
    fx = xr ** (1.0 / 3.0) if xr > eps else (kap * xr + 16.0) / 116.0
    fy = lum ** (1.0 / 3.0) if lum > eps else (kap * lum + 16.0) / 116.0
    fz = zr ** (1.0 / 3.0) if zr > eps else (kap * zr + 16.0) / 116.0
    l_star = max(0.0, 116.0 * fy - 16.0)
    return lum, l_star, 500.0 * (fx - fy), 200.0 * (fy - fz)


_CVD_MATRICES: dict[str, tuple[tuple[float, float, float], ...]] = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}


def _linear_rgb_to_lab(r_lin: float, g_lin: float, b_lin: float) -> tuple[float, float, float]:
    """Converts clamped linear sRGB `(r, g, b)` to CIE 1976 `(L*, a*, b*)` (D65)."""
    rl = max(0.0, min(1.0, r_lin))
    gl = max(0.0, min(1.0, g_lin))
    bl = max(0.0, min(1.0, b_lin))
    xr = (0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl) / 0.95047
    yr = 0.2126 * rl + 0.7152 * gl + 0.0722 * bl
    zr = (0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl) / 1.08883
    eps, kap = 216.0 / 24389.0, 24389.0 / 27.0
    fx = xr ** (1.0 / 3.0) if xr > eps else (kap * xr + 16.0) / 116.0
    fy = yr ** (1.0 / 3.0) if yr > eps else (kap * yr + 16.0) / 116.0
    fz = zr ** (1.0 / 3.0) if zr > eps else (kap * zr + 16.0) / 116.0
    return max(0.0, 116.0 * fy - 16.0), 500.0 * (fx - fy), 200.0 * (fy - fz)


def _hex_to_lin_rgb(hex_code: str) -> tuple[float, float, float]:
    """Parses `#RRGGBB` into linear sRGB `(r, g, b)` in `[0, 1]`."""
    raw = hex_code.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in raw):
        raise ValueError(f"Expected 6-digit hex color, got {hex_code!r}.")
    vals: list[float] = []
    for pos in (0, 2, 4):
        c = int(raw[pos : pos + 2], 16) / 255.0
        vals.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return vals[0], vals[1], vals[2]


def _check_cvd_separability(
    hex_colors: Sequence[str], lin_rgbs: Sequence[tuple[float, float, float]], min_cvd_de: float = 11.0
) -> tuple[dict[str, float], list[str]]:
    """Checks pairwise CIE ΔE*ab under Protanopia, Deuteranopia, and Tritanopia simulation."""
    min_by_cvd: dict[str, float] = {}
    warnings: list[str] = []
    for cvd_name, mat in _CVD_MATRICES.items():
        sim_labs = [
            _linear_rgb_to_lab(
                sum(mat[0][k] * rgb[k] for k in range(3)),
                sum(mat[1][k] * rgb[k] for k in range(3)),
                sum(mat[2][k] * rgb[k] for k in range(3)),
            )
            for rgb in lin_rgbs
        ]
        m_de = math.inf
        for i in range(len(sim_labs)):
            for j in range(i + 1, len(sim_labs)):
                de = math.dist(sim_labs[i], sim_labs[j])
                m_de = min(m_de, de)
                if de < min_cvd_de:
                    warnings.append(
                        f"CVD_COLOR_COLLISION ({cvd_name}): {hex_colors[i]} vs {hex_colors[j]} (ΔE*ab={de:.1f} < {min_cvd_de:.1f})."
                    )
        min_by_cvd[cvd_name] = round(m_de if math.isfinite(m_de) else 0.0, 2)
    return min_by_cvd, warnings


def audit_palette_accessibility(
    hex_colors: Sequence[str],
    min_delta_lstar: float | None = None,
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """Audits WCAG contrast, CVD dichromacy safety, and sequential/qualitative spacing."""
    if not hex_colors:
        raise ValueError("hex_colors must be non-empty.")
    eff_mode = (mode or ("sequential" if min_delta_lstar is not None else "qualitative")).strip().lower()
    eff_dl = 10.0 if min_delta_lstar is None else float(min_delta_lstar)
    if not 0.0 <= eff_dl <= 80.0:
        raise ValueError(f"min_delta_lstar must lie in [0, 80], got {eff_dl!r}.")
    if eff_mode not in {"qualitative", "sequential"}:
        raise ValueError(f"mode must be 'qualitative' or 'sequential', got {mode!r}.")
    wcag_floor = 2.1 if eff_mode == "qualitative" else 3.0

    entries: list[dict[str, Any]] = []
    lin_rgbs: list[tuple[float, float, float]] = []
    labs: list[tuple[float, float, float]] = []
    warnings: list[str] = []
    for hx in hex_colors:
        rgb = _hex_to_lin_rgb(hx)
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        lab = _linear_rgb_to_lab(*rgb)
        wcag_white = 1.05 / (lum + 0.05)
        lin_rgbs.append(rgb)
        labs.append(lab)
        entries.append({
            "hex": hx,
            "relative_luminance": round(lum, 4),
            "cie_lstar": round(lab[0], 2),
            "wcag_contrast_on_white": round(wcag_white, 2),
            "wcag_on_white": round(wcag_white, 2),
        })
        if wcag_white < wcag_floor:
            warnings.append(f"LOW_WCAG_CONTRAST: {hx} ({wcag_white:.2f}:1 < {wcag_floor:.1f}:1 on white).")

    min_dl, min_de = math.inf, math.inf
    for i in range(len(labs)):
        for j in range(i + 1, len(labs)):
            dl, de = abs(labs[i][0] - labs[j][0]), math.dist(labs[i], labs[j])
            min_dl, min_de = min(min_dl, dl), min(min_de, de)
            if eff_mode == "sequential" and dl < eff_dl:
                warnings.append(f"GRAYSCALE_COLLISION: {hex_colors[i]} vs {hex_colors[j]} (ΔL*={dl:.1f} < {eff_dl:.1f}).")
            elif eff_mode == "qualitative" and de < 12.0:
                warnings.append(f"PERCEPTUAL_COLOR_COLLISION: {hex_colors[i]} vs {hex_colors[j]} (ΔE*ab={de:.1f} < 12.0).")

    if eff_mode == "sequential" and len(labs) >= 3:
        lstars = [lb[0] for lb in labs]
        inc = all(lstars[k] < lstars[k + 1] for k in range(len(lstars) - 1))
        dec = all(lstars[k] > lstars[k + 1] for k in range(len(lstars) - 1))
        if not (inc or dec):
            warnings.append("NON_MONOTONIC_LUMINANCE: Sequential palette L* values are not strictly monotonic.")

    cvd_mins, cvd_warns = ({}, []) if eff_mode == "sequential" else _check_cvd_separability(hex_colors, lin_rgbs)
    warnings.extend(cvd_warns)
    return {
        "clean": len(warnings) == 0,
        "mode": eff_mode,
        "min_pairwise_delta_lstar": round(min_dl if math.isfinite(min_dl) else 0.0, 2),
        "min_pairwise_delta_eab": round(min_de if math.isfinite(min_de) else 0.0, 2),
        "min_cvd_delta_eab": cvd_mins,
        "colors": entries,
        "warnings": warnings,
    }


def _collect_axis_chrome_texts(ax: mpl.axes.Axes) -> set[mpl.text.Text]:
    """Collects axis ticks, titles, labels, and scientific offsetText excluded from spine checks."""
    chrome: set[mpl.text.Text] = {
        ax.title,
        ax.xaxis.label,
        ax.yaxis.label,
        ax.xaxis.get_offset_text(),
        ax.yaxis.get_offset_text(),
    }
    for attr in ("_left_title", "_right_title"):
        extra = getattr(ax, attr, None)
        if isinstance(extra, mpl.text.Text):
            chrome.add(extra)
    for tick in list(ax.xaxis.get_major_ticks()) + list(ax.xaxis.get_minor_ticks()):
        chrome.add(tick.label1)
        chrome.add(tick.label2)
    for tick in list(ax.yaxis.get_major_ticks()) + list(ax.yaxis.get_minor_ticks()):
        chrome.add(tick.label1)
        chrome.add(tick.label2)
    return chrome


def _check_spines_and_scatter(
    fig: mpl.figure.Figure, renderer: Any, min_pt: float
) -> list[str]:
    """Checks Text-vs-Spine collisions, min font size, and non-finite scatter points."""
    issues: list[str] = []
    off_axis = _collect_off_axis_tick_texts(fig)
    for txt in fig.findobj(mpl.text.Text):
        if txt in off_axis:
            continue
        lbl = txt.get_text().strip()
        if not txt.get_visible() or not lbl:
            continue
        fsize = float(txt.get_fontsize())
        if fsize < min_pt - 1e-6:
            issues.append(f"MIN_FONT_VIOLATION: {lbl[:24]!r} is {fsize:.2f} pt (< {min_pt:.1f} pt).")

    for ax in fig.axes:
        if not ax.get_visible() or ax.get_label() == "<colorbar>":
            continue
        chrome_texts = _collect_axis_chrome_texts(ax)
        ax_texts = [
            t for t in ax.findobj(mpl.text.Text)
            if t.get_visible() and t.get_text().strip() and t not in chrome_texts
        ]
        for sp_name, spine in ax.spines.items():
            if not spine.get_visible():
                continue
            s_bb = spine.get_window_extent(renderer=renderer)
            if s_bb.width <= 0.1 and s_bb.height <= 0.1:
                continue
            for txt in ax_texts:
                t_bb = txt.get_window_extent(renderer=renderer).expanded(0.85, 0.85)
                if t_bb.overlaps(s_bb):
                    issues.append(
                        f"TEXT_SPINE_COLLISION: {txt.get_text().strip()[:24]!r} crosses {sp_name} spine."
                    )
        for coll in ax.collections:
            if isinstance(coll, mpl_collections.PathCollection):
                offs = np.asarray(coll.get_offsets(), dtype=float)
                if offs.size > 0 and not np.isfinite(offs).all():
                    issues.append("NON_FINITE_SCATTER: PathCollection contains NaN/Inf coordinates.")
    return issues


def _check_panel_grid_alignment(
    fig: mpl.figure.Figure, align_tol_pt: float
) -> list[str]:
    """Checks 1.5-pt edge alignment across subplots sharing the same parent GridSpec row/col."""
    issues: list[str] = []
    px_to_pt = 72.0 / float(fig.dpi)
    by_row_top: dict[tuple[int, int], list[float]] = {}
    by_col_left: dict[tuple[int, int], list[float]] = {}
    for ax in fig.axes:
        if not ax.get_visible() or ax.get_label() == "<colorbar>" or ax.get_aspect() != "auto":
            continue
        spec = ax.get_subplotspec()
        if spec is None:
            continue
        gs_id = id(spec.get_gridspec())
        bb = ax.bbox
        by_row_top.setdefault((gs_id, spec.rowspan.start), []).append(bb.y1 * px_to_pt)
        by_col_left.setdefault((gs_id, spec.colspan.start), []).append(bb.x0 * px_to_pt)
    for (_, r_idx), vals in by_row_top.items():
        if len(vals) >= 2 and (max(vals) - min(vals)) > align_tol_pt:
            issues.append(
                f"PANEL_ALIGNMENT_DRIFT: Row {r_idx} top edges drift by {max(vals) - min(vals):.2f} pt (> {align_tol_pt} pt)."
            )
    for (_, c_idx), vals in by_col_left.items():
        if len(vals) >= 2 and (max(vals) - min(vals)) > align_tol_pt:
            issues.append(
                f"PANEL_ALIGNMENT_DRIFT: Col {c_idx} left edges drift by {max(vals) - min(vals):.2f} pt (> {align_tol_pt} pt)."
            )
    return issues


def audit_matplotlib_figure(
    fig: mpl.figure.Figure, min_pt: float = 5.0, align_tol_pt: float = 1.5
) -> dict[str, Any]:
    """Runs full rendered geometry, font-size, spine-crossing, and panel-alignment QA."""
    if not 1.0 <= min_pt <= 36.0:
        raise ValueError(f"min_pt must lie in [1.0, 36.0], got {min_pt!r}.")
    if not 0.1 <= align_tol_pt <= 20.0:
        raise ValueError(f"align_tol_pt must lie in [0.1, 20.0], got {align_tol_pt!r}.")
    issues = check_text_overlaps(fig, pad_px=1.0)
    renderer = fig.canvas.get_renderer()
    issues.extend(_check_spines_and_scatter(fig, renderer, min_pt))
    issues.extend(_check_panel_grid_alignment(fig, align_tol_pt))
    return {"clean": len(issues) == 0, "issue_count": len(issues), "issues": issues}


def export_panel_crops(
    fig: mpl.figure.Figure,
    out_dir: str | pathlib.Path,
    dpi: int = 300,
    pad_in: float = 0.06,
) -> list[str]:
    """Exports native-DPI per-subplot PNG crops for crisp multimodal visual inspection."""
    if not 72 <= dpi <= 1200:
        raise ValueError(f"dpi must lie in [72, 1200], got {dpi!r}.")
    dest = pathlib.Path(out_dir).expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    written: list[str] = []
    panel_idx = 0
    for ax in fig.axes:
        if not ax.get_visible() or ax.get_label() == "<colorbar>":
            continue
        tb = ax.get_tightbbox(renderer=renderer)
        if tb is None or tb.width <= 1.0 or tb.height <= 1.0:
            continue
        panel_idx += 1
        bbox_in = tb.transformed(fig.dpi_scale_trans.inverted()).padded(pad_in)
        crop_path = dest / f"panel_{panel_idx:02d}.png"
        fig.savefig(crop_path, dpi=dpi, bbox_inches=bbox_in)
        written.append(str(crop_path))
    return written
