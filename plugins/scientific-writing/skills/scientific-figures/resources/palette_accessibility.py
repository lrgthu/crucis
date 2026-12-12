"""Shared CIE-Lab, WCAG contrast, and Brettel (1997) dichromacy palette auditor.

Pure Python standard-library module shared by `publication_rcparams.py` and
`figure_asset_atlas.py` so CLI and Python API enforce identical perceptual
accessibility thresholds without requiring Matplotlib/NumPy in lightweight CLIs.
"""

from __future__ import annotations

import math
import types
from collections.abc import Mapping, Sequence
from typing import Any

_SRGB_TO_HPE_LMS: tuple[tuple[float, float, float], ...] = (
    (0.31399022, 0.63951294, 0.04649755),
    (0.15537241, 0.75789446, 0.08670142),
    (0.01775239, 0.10944209, 0.87256922),
)
_HPE_LMS_TO_SRGB: tuple[tuple[float, float, float], ...] = (
    (5.47221206, -4.64196010, 0.16963708),
    (-1.12524190, 2.29317094, -0.16789520),
    (0.02980165, -0.19318073, 1.16364789),
)
_BRETTEL_NORMALS: Mapping[
    str, tuple[tuple[float, float, float], tuple[float, float, float]]
] = types.MappingProxyType({
    "protanopia": ((-0.874515, 0.983106, -0.108591), (0.810224, -0.904540, 0.094316)),
    "deuteranopia": ((-0.874515, 0.983106, -0.108591), (0.810224, -0.904540, 0.094316)),
    "tritanopia": ((-0.033768, 0.109157, -0.075389), (0.353602, -0.472709, 0.119108)),
})


def simulate_brettel_dichromacy(
    rgb: tuple[float, float, float], cvd_name: str
) -> tuple[float, float, float]:
    """Projects linear sRGB onto Brettel, Vienot & Mollon (1997) rank-2 dichromatic half-planes."""
    l_cone = sum(_SRGB_TO_HPE_LMS[0][k] * rgb[k] for k in range(3))
    m_cone = sum(_SRGB_TO_HPE_LMS[1][k] * rgb[k] for k in range(3))
    s_cone = sum(_SRGB_TO_HPE_LMS[2][k] * rgb[k] for k in range(3))
    n1, n2 = _BRETTEL_NORMALS[cvd_name]
    if cvd_name == "protanopia":
        n_vec = n1 if s_cone < m_cone else n2
        l_cone = -(n_vec[1] * m_cone + n_vec[2] * s_cone) / n_vec[0]
    elif cvd_name == "deuteranopia":
        n_vec = n1 if s_cone < l_cone else n2
        m_cone = -(n_vec[0] * l_cone + n_vec[2] * s_cone) / n_vec[1]
    else:
        n_vec = n1 if m_cone < l_cone else n2
        s_cone = -(n_vec[0] * l_cone + n_vec[1] * m_cone) / n_vec[2]
    lms = (l_cone, m_cone, s_cone)
    return (
        sum(_HPE_LMS_TO_SRGB[0][k] * lms[k] for k in range(3)),
        sum(_HPE_LMS_TO_SRGB[1][k] * lms[k] for k in range(3)),
        sum(_HPE_LMS_TO_SRGB[2][k] * lms[k] for k in range(3)),
    )


def linear_rgb_to_lab(
    r_lin: float, g_lin: float, b_lin: float
) -> tuple[float, float, float]:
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


def hex_to_lin_rgb(hex_code: str) -> tuple[float, float, float]:
    """Parses `#RRGGBB` or `#RGB` into linear sRGB `(r, g, b)` in `[0, 1]`."""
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


def check_cvd_separability(
    hex_colors: Sequence[str],
    lin_rgbs: Sequence[tuple[float, float, float]],
    min_cvd_de: float = 10.5,
) -> tuple[dict[str, float], list[str]]:
    """Checks pairwise CIE ΔE*ab under Brettel (1997) Protanopia, Deuteranopia, and Tritanopia."""
    if not 0.0 <= min_cvd_de <= 100.0:
        raise ValueError(f"min_cvd_de must lie in [0, 100], got {min_cvd_de!r}.")
    min_by_cvd: dict[str, float] = {}
    warnings: list[str] = []
    for cvd_name in ("protanopia", "deuteranopia", "tritanopia"):
        sim_labs = [
            linear_rgb_to_lab(*simulate_brettel_dichromacy(rgb, cvd_name))
            for rgb in lin_rgbs
        ]
        m_de = math.inf
        for i in range(len(sim_labs)):
            for j in range(i + 1, len(sim_labs)):
                de = math.dist(sim_labs[i], sim_labs[j])
                m_de = min(m_de, de)
                if de < min_cvd_de:
                    warnings.append(
                        f"CVD_COLOR_COLLISION ({cvd_name}): {hex_colors[i]} vs {hex_colors[j]} "
                        f"(ΔE*ab={de:.1f} < {min_cvd_de:.1f})"
                    )
        min_by_cvd[cvd_name] = round(m_de if math.isfinite(m_de) else 0.0, 2)
    return min_by_cvd, warnings


def _check_pairwise_and_monotonic_lab(
    hex_colors: Sequence[str],
    labs: Sequence[tuple[float, float, float]],
    eff_mode: str,
    step_dl_floor: float,
) -> tuple[float, float, list[str]]:
    """Evaluates pairwise ΔL* / ΔE*ab spacing and sequential luminance monotonicity."""
    warnings: list[str] = []
    min_dl, min_de = math.inf, math.inf
    for i in range(len(labs)):
        for j in range(i + 1, len(labs)):
            dl, de = abs(labs[i][0] - labs[j][0]), math.dist(labs[i], labs[j])
            min_dl, min_de = min(min_dl, dl), min(min_de, de)
            if eff_mode == "sequential" and j == i + 1 and dl < step_dl_floor:
                warnings.append(
                    f"GRAYSCALE_COLLISION: {hex_colors[i]} vs {hex_colors[j]} "
                    f"(ΔL*={dl:.1f} < {step_dl_floor:.1f})"
                )
            elif eff_mode == "qualitative" and de < 12.0:
                warnings.append(
                    f"PERCEPTUAL_COLOR_COLLISION: {hex_colors[i]} vs {hex_colors[j]} "
                    f"(ΔE*ab={de:.1f} < 12.0)"
                )
    if eff_mode == "sequential" and len(labs) >= 2:
        lstars = [lb[0] for lb in labs]
        inc = all(lstars[k] < lstars[k + 1] for k in range(len(lstars) - 1))
        dec = all(lstars[k] > lstars[k + 1] for k in range(len(lstars) - 1))
        if not (inc or dec):
            warnings.append(
                "NON_MONOTONIC_LUMINANCE: Sequential palette L* values are not strictly monotonic."
            )
    return min_dl, min_de, warnings


def _evaluate_palette_stops(
    hex_colors: Sequence[str], eff_mode: str
) -> tuple[
    list[dict[str, Any]],
    list[tuple[float, float, float]],
    list[tuple[float, float, float]],
    list[str],
]:
    """Computes linear sRGB, CIE-Lab, and WCAG white-background contrast per palette stop."""
    entries: list[dict[str, Any]] = []
    lin_rgbs: list[tuple[float, float, float]] = []
    labs: list[tuple[float, float, float]] = []
    contrasts: list[float] = []
    warnings: list[str] = []
    for hx in hex_colors:
        rgb = hex_to_lin_rgb(hx)
        lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
        lab = linear_rgb_to_lab(*rgb)
        wcag_white = 1.05 / (lum + 0.05)
        lin_rgbs.append(rgb)
        labs.append(lab)
        contrasts.append(wcag_white)
        entries.append({
            "hex": hx,
            "relative_luminance": round(lum, 4),
            "cie_lstar": round(lab[0], 2),
            "wcag_contrast_on_white": round(wcag_white, 2),
        })
        if eff_mode == "qualitative" and wcag_white < 2.1:
            warnings.append(f"LOW_WCAG_CONTRAST: {hx} ({wcag_white:.2f}:1 < 2.1:1 on white)")
        elif eff_mode == "sequential":
            if wcag_white < 1.4:
                warnings.append(
                    f"LOW_WCAG_CONTRAST: {hx} ({wcag_white:.2f}:1 < 1.4:1 per-stop minimum on white)"
                )
            elif lab[2] > 40.0 and wcag_white < 1.6:
                warnings.append(
                    f"LOW_WCAG_CONTRAST: high-chroma yellow {hx} ({wcag_white:.2f}:1 < 1.6:1 on white)"
                )
    if eff_mode == "sequential" and max(contrasts) < 3.0:
        warnings.append(
            f"LOW_WCAG_CONTRAST: darkest sequential stop ({max(contrasts):.2f}:1 < 3.0:1 on white)"
        )
    return entries, lin_rgbs, labs, warnings


def audit_palette_accessibility(
    hex_colors: Sequence[str],
    min_delta_lstar: float | None = None,
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """Audits WCAG white-background contrast, CVD dichromacy safety, and CIE-Lab spacing."""
    if not hex_colors:
        raise ValueError("hex_colors must be non-empty.")
    eff_mode = (
        mode or ("sequential" if min_delta_lstar is not None else "qualitative")
    ).strip().lower()
    if eff_mode not in {"qualitative", "sequential"}:
        raise ValueError(f"mode must be 'qualitative' or 'sequential', got {mode!r}.")
    eff_dl = 10.0 if min_delta_lstar is None else float(min_delta_lstar)
    if isinstance(min_delta_lstar, bool) or not 0.0 <= eff_dl <= 80.0:
        raise ValueError(f"min_delta_lstar must lie in [0, 80], got {min_delta_lstar!r}.")

    step_dl_floor = (
        min(eff_dl, 35.0 / max(1, len(hex_colors) - 1))
        if (eff_mode == "sequential" and min_delta_lstar is None and len(hex_colors) > 6)
        else eff_dl
    )
    entries, lin_rgbs, labs, warnings = _evaluate_palette_stops(hex_colors, eff_mode)
    min_dl, min_de, lab_warns = _check_pairwise_and_monotonic_lab(
        hex_colors, labs, eff_mode, step_dl_floor
    )
    warnings.extend(lab_warns)
    cvd_mins, cvd_warns = (
        ({}, []) if eff_mode == "sequential" else check_cvd_separability(hex_colors, lin_rgbs)
    )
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
