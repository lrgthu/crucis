#!/usr/bin/env python3
r"""Single-source manuscript metric macro compiler, heterogeneity decomposer, and claim diff tool.

Bridges Stage-2 experimental JSON outputs (`scientific-computing`) and Stage-3
LaTeX manuscripts (`scientific-writing`) with three deterministic subcommands:
1. `init-template`: Emits a starter `metrics_registry.json` binding Protocol IDs
   (`P1`, `P2`), provenance SHAs, per-unit paired deltas/weights, and claims.
2. `compile`: Validates `P1/P2` protocol bindings, decomposes pooled-vs-macro
   sign reversals into exact sample-weight covariance vs. unit outlier leverage
   (Kitagawa covariance identity + Leave-One-Unit-Out jackknife), checks single-
   cohort dependency, evaluates claim predicates, and emits `metrics_macros.tex`
   (`\Metric{<id>}`).
3. `diff`: Compares `old` vs. `new` registries to pinpoint flipped claims and
   newly exposed sign reversals, deterministically recommending `TIER_1` numeric
   sync vs. `TIER_3` holistic manuscript reconstruction.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import fractions
import json
import math
import pathlib
import re
import sys
from typing import Any

VALID_PREDICATES = frozenset({
    "value_gt_threshold",
    "pooled_gt_threshold",
    "macro_gt_threshold",
    "ci95_lo_gt_threshold",
    "all_units_gt_threshold",
    "majority_units_gt_threshold",
    "abs_le_threshold",
})

VALID_GENRES = frozenset({"prescriptive_method", "diagnostic_refutation"})

SAFE_METRIC_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{0,63}$")


@dataclasses.dataclass(frozen=True)
class UnitDecomposition:
    """Exact pooled-vs-macro weight covariance and leave-one-out diagnostics.

    Implements the exact finite-sample identity:
        pooled_weighted - macro_mean = sum_i (w_i - 1/S) * delta_i
    where normalized weights satisfy sum_i w_i = 1 across S units.

    Attributes:
        num_units: Number of independent units/subjects/clusters S (>= 1).
        macro_mean: Unweighted mean across units (1/S) * sum_i delta_i.
        pooled_weighted: Weighted mean sum_i w_i * delta_i.
        weight_covariance_shift: Exact difference pooled_weighted - macro_mean.
        positive_fraction: Fraction of units strictly > 0.0.
        loco_min_pooled: Minimum pooled mean when dropping any single unit.
        loco_max_pooled: Maximum pooled mean when dropping any single unit.
        pooled_vs_macro_sign_flip: True iff pooled and macro have opposite signs.
        loco_sign_flip: True iff dropping one unit flips the pooled sign.
        diagnosis: Human-readable classification of consistency or heterogeneity.
    """

    num_units: int
    macro_mean: float
    pooled_weighted: float
    weight_covariance_shift: float
    positive_fraction: float
    loco_min_pooled: float
    loco_max_pooled: float
    pooled_vs_macro_sign_flip: bool
    loco_sign_flip: bool
    diagnosis: str


def _require_finite_float(val: Any, label: str) -> float:
    """Converts val to float and raises ValueError on bool, NaN, or Inf."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be a finite real number, got {val!r}.")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"{label} must be finite (got {fval!r}).")
    return fval


def _compute_loco_bounds(
    deltas: Sequence[float], norm_weights: Sequence[float], fallback: float
) -> tuple[float, float]:
    """Computes min/max leave-one-unit-out weighted means across S units."""
    count = len(deltas)
    if count <= 1:
        return (fallback, fallback)
    loco_vals: list[float] = []
    for drop_idx in range(count):
        rem_w = 1.0 - norm_weights[drop_idx]
        if rem_w <= 1e-12:
            continue
        rem_num = sum(
            norm_weights[i] * deltas[i] for i in range(count) if i != drop_idx
        )
        loco_vals.append(rem_num / rem_w)
    if not loco_vals:
        return (fallback, fallback)
    return (min(loco_vals), max(loco_vals))


def decompose_unit_effects(
    unit_deltas: Sequence[float],
    unit_weights: Sequence[float] | None = None,
) -> UnitDecomposition:
    """Decomposes per-unit effects into macro mean, pooled mean, and LOCO bounds.

    Args:
        unit_deltas: Non-empty sequence of per-unit effect sizes delta_i.
        unit_weights: Optional positive sample/trial weights n_i matching
            unit_deltas length; defaults to equal weights.

    Returns:
        UnitDecomposition summarizing weight-covariance shift and outlier leverage.

    Raises:
        ValueError: If sequences are empty, mismatched, non-finite, or non-positive
            in weights.
    """
    if not unit_deltas:
        raise ValueError("unit_deltas must be non-empty.")
    deltas = [
        _require_finite_float(x, f"unit_deltas[{i}]")
        for i, x in enumerate(unit_deltas)
    ]
    count = len(deltas)
    if unit_weights is None:
        raw_w = [1.0] * count
    else:
        if len(unit_weights) != count:
            raise ValueError(
                f"unit_weights length ({len(unit_weights)}) != unit_deltas ({count})."
            )
        raw_w = [
            _require_finite_float(w, f"unit_weights[{i}]")
            for i, w in enumerate(unit_weights)
        ]
    if any(not w > 0.0 for w in raw_w):
        raise ValueError("All unit_weights must be strictly positive (> 0).")

    total_w = sum(raw_w)
    norm_w = [w / total_w for w in raw_w]
    macro = sum(deltas) / count
    pooled = sum(w * d for w, d in zip(norm_w, deltas))
    cov_shift = pooled - macro
    pos_frac = sum(1 for d in deltas if d > 0.0) / count
    loco_lo, loco_hi = _compute_loco_bounds(deltas, norm_w, pooled)

    sign_flip = (pooled > 0.0 > macro) or (pooled < 0.0 < macro)
    loco_flip = (pooled > 0.0 and loco_lo <= 0.0) or (
        pooled < 0.0 and loco_hi >= 0.0
    )
    diagnosis = _classify_decomposition(sign_flip, loco_flip, pos_frac)
    return UnitDecomposition(
        num_units=count,
        macro_mean=macro,
        pooled_weighted=pooled,
        weight_covariance_shift=cov_shift,
        positive_fraction=pos_frac,
        loco_min_pooled=loco_lo,
        loco_max_pooled=loco_hi,
        pooled_vs_macro_sign_flip=sign_flip,
        loco_sign_flip=loco_flip,
        diagnosis=diagnosis,
    )


def _classify_decomposition(
    sign_flip: bool, loco_flip: bool, pos_frac: float
) -> str:
    """Assigns a concise mechanistic vs. arithmetic label to unit effects."""
    if sign_flip:
        return "ARITHMETIC_WEIGHT_REVERSAL"
    if loco_flip:
        return "SINGLE_UNIT_OUTLIER_LEVERAGE"
    if 0.0 < pos_frac < 1.0:
        return "SUBGROUP_SIGN_HETEROGENEITY"
    return "UNIFORM_DIRECTIONAL_SIGN"


def _opt_float(entry: Mapping[str, Any], key: str, mid: str) -> float | None:
    """Extracts an optional finite float field from a metric dictionary."""
    if entry.get(key) is None:
        return None
    return _require_finite_float(entry[key], f"metrics[{mid}].{key}")


def _extract_floor_and_scale_meta(
    entry: Mapping[str, Any], mid: str
) -> dict[str, Any]:
    """Extracts and validates optional floor, scale-symmetry, and construct fields."""
    feat_iqr = _opt_float(entry, "feature_iqr", mid)
    if feat_iqr is not None and not feat_iqr >= 0.0:
        raise ValueError(f"metrics[{mid}].feature_iqr must be >= 0, got {feat_iqr}.")
    holm_p = _opt_float(entry, "holm_p_vs_floor", mid)
    if holm_p is not None and not 0.0 <= holm_p <= 1.0:
        raise ValueError(f"metrics[{mid}].holm_p_vs_floor must be in [0, 1].")
    end_p = _opt_float(entry, "heldout_holm_p", mid)
    if end_p is not None and not 0.0 <= end_p <= 1.0:
        raise ValueError(f"metrics[{mid}].heldout_holm_p must be in [0, 1].")

    raw_end_ci = entry.get("heldout_endpoint_ci95")
    end_ci: tuple[float, float] | None = None
    if raw_end_ci is not None:
        if not isinstance(raw_end_ci, Sequence) or len(raw_end_ci) != 2:
            raise ValueError(f"metrics[{mid}].heldout_endpoint_ci95 must have length 2.")
        lo = _require_finite_float(raw_end_ci[0], f"metrics[{mid}].heldout_endpoint_ci95[0]")
        hi = _require_finite_float(raw_end_ci[1], f"metrics[{mid}].heldout_endpoint_ci95[1]")
        if not lo <= hi:
            raise ValueError(f"metrics[{mid}].heldout_endpoint_ci95 lo > hi ({lo} > {hi}).")
        end_ci = (lo, hi)

    forb_raw = entry.get("forbidden_prose_terms") or []
    forb = [str(t).strip() for t in forb_raw if str(t).strip()]
    return {
        "primary_benchmark": bool(entry.get("primary_benchmark", False)),
        "higher_is_better": bool(entry.get("higher_is_better", True)),
        "uniform_random_floor": _opt_float(entry, "uniform_random_floor", mid),
        "zero_param_prior_floor": _opt_float(entry, "zero_param_prior_floor", mid),
        "holm_p_vs_floor": holm_p,
        "feature_iqr": feat_iqr,
        "t0_gap": _opt_float(entry, "t0_gap", mid),
        "tend_gap": _opt_float(entry, "tend_gap", mid),
        "unstandardized_shared_temperature": bool(
            entry.get("unstandardized_shared_temperature", False)
        ),
        "heldout_endpoint_ci95": list(end_ci) if end_ci is not None else None,
        "heldout_holm_p": end_p,
        "math_formula": str(entry.get("math_formula") or "").strip(),
        "forbidden_prose_terms": forb,
    }


def _evaluate_metric_entry(
    entry: Mapping[str, Any], protocols: Mapping[str, Any]
) -> dict[str, Any]:
    """Validates and resolves one metric record from the registry."""
    mid = str(entry.get("id", "")).strip()
    if not SAFE_METRIC_ID_RE.match(mid):
        raise ValueError(f"Invalid metric id {mid!r}; use [A-Za-z0-9_:-].")
    pid = str(entry.get("protocol_id", "")).strip()
    if pid not in protocols:
        raise ValueError(f"Metric {mid!r} references unknown protocol_id {pid!r}.")
    digits = int(entry.get("digits", 4))
    if not 0 <= digits <= 8:
        raise ValueError(f"Metric {mid!r} digits must lie in [0, 8], got {digits}.")

    p_meta = protocols[pid]
    cohort_id = str(entry.get("cohort_id") or p_meta.get("cohort_id") or "").strip()
    if not cohort_id:
        raise ValueError(f"Metric {mid!r} (protocol {pid!r}) lacks a cohort_id.")

    raw_units = entry.get("unit_deltas")
    decomp: UnitDecomposition | None = None
    if raw_units is not None:
        decomp = decompose_unit_effects(raw_units, entry.get("unit_weights"))
        agg_mode = str(entry.get("primary_estimator", "macro")).lower()
        primary = (
            decomp.pooled_weighted if agg_mode == "pooled" else decomp.macro_mean
        )
    else:
        primary = _require_finite_float(entry.get("value"), f"metrics[{mid}].value")

    return {
        "id": mid,
        "protocol_id": pid,
        "cohort_id": cohort_id,
        "digits": digits,
        "formatted": f"{primary:.{digits}f}",
        "value": primary,
        "ci95_lo": _opt_float(entry, "ci95_lo", mid),
        "ci95_hi": _opt_float(entry, "ci95_hi", mid),
        "unit_deltas": [float(x) for x in raw_units] if raw_units is not None else None,
        "decomposition": dataclasses.asdict(decomp) if decomp is not None else None,
        **_extract_floor_and_scale_meta(entry, mid),
    }


def _check_claim(
    claim: Mapping[str, Any], resolved_metrics: Mapping[str, dict[str, Any]]
) -> dict[str, Any]:
    """Evaluates a declarative manuscript claim predicate against resolved metrics."""
    cid = str(claim.get("id", "")).strip()
    mid = str(claim.get("metric_id", "")).strip()
    pred = str(claim.get("predicate", "")).strip()
    if not cid or mid not in resolved_metrics:
        raise ValueError(f"Claim {cid!r} references missing metric_id {mid!r}.")
    if pred not in VALID_PREDICATES:
        raise ValueError(
            f"Claim {cid!r} uses unsupported predicate {pred!r}; "
            f"allowed: {sorted(VALID_PREDICATES)}."
        )
    thresh = _require_finite_float(claim.get("threshold", 0.0), f"claims[{cid}].threshold")
    mrec = resolved_metrics[mid]
    decomp = mrec["decomposition"]
    units = mrec["unit_deltas"]

    passed = _eval_predicate_bool(pred, thresh, mrec, decomp, units, cid)
    exploratory = bool(claim.get("exploratory_post_hoc", False))
    confirmed = bool(claim.get("independent_holdout_confirmed", False))
    harking_risk = exploratory and not confirmed
    return {
        "id": cid,
        "metric_id": mid,
        "cohort_id": mrec["cohort_id"],
        "predicate": pred,
        "threshold": thresh,
        "holds": passed,
        "exploratory_post_hoc": exploratory,
        "harking_unconfirmed_warning": harking_risk,
        "statement": str(claim.get("statement", "")).strip(),
    }


def _eval_predicate_bool(
    pred: str,
    thresh: float,
    mrec: Mapping[str, Any],
    decomp: Mapping[str, Any] | None,
    units: Sequence[float] | None,
    cid: str,
) -> bool:
    """Computes boolean satisfaction for a validated claim predicate."""
    if pred == "value_gt_threshold":
        return float(mrec["value"]) > thresh
    if pred == "abs_le_threshold":
        return abs(float(mrec["value"])) <= thresh
    if pred == "ci95_lo_gt_threshold":
        if mrec["ci95_lo"] is None:
            raise ValueError(f"Claim {cid!r} requires ci95_lo on {mrec['id']!r}.")
        return float(mrec["ci95_lo"]) > thresh
    if decomp is None or units is None:
        raise ValueError(f"Claim {cid!r} ({pred}) requires unit_deltas on {mrec['id']!r}.")
    if pred == "pooled_gt_threshold":
        return float(decomp["pooled_weighted"]) > thresh
    if pred == "macro_gt_threshold":
        return float(decomp["macro_mean"]) > thresh
    if pred == "all_units_gt_threshold":
        return all(u > thresh for u in units)
    return sum(1 for u in units if u > thresh) > (len(units) / 2.0)


def _audit_floor_and_genre_gates(
    m_out: Mapping[str, Any], paper_genre: str, warnings: list[dict[str, Any]]
) -> None:
    """Checks analytical random / 0-param floors and degenerate constant-feature strata."""
    mid = str(m_out["id"])
    val = float(m_out["value"])
    hib = bool(m_out["higher_is_better"])
    is_presc = paper_genre == "prescriptive_method"
    is_prim = bool(m_out["primary_benchmark"])

    iqr = m_out.get("feature_iqr")
    if iqr is not None and iqr <= 1e-12:
        warnings.append({
            "code": "DEGENERATE_CONSTANT_FEATURE_RANDOM_TIE",
            "target": mid,
            "blocking": is_presc and is_prim,
            "message": (
                f"Metric {mid!r} lies in a zero-IQR stratum (feature_iqr={iqr:.4g}); "
                "clamped features yield constant ties equal to Exact Uniform Random expectation."
            ),
        })

    failures: list[str] = []
    for label, key in (
        ("Uniform Random", "uniform_random_floor"),
        ("0-Param Prior", "zero_param_prior_floor"),
    ):
        fl = m_out.get(key)
        if fl is None:
            continue
        fval = float(fl)
        beats = (val > fval + 1e-12) if hib else (val < fval - 1e-12)
        if not beats:
            failures.append(f"fails to beat {label} ({val:.4f} vs {fval:.4f})")

    hp = m_out.get("holm_p_vs_floor")
    if hp is not None and float(hp) > 0.05:
        failures.append(f"non-significant vs floor (holm_p={float(hp):.4g} > 0.05)")

    if is_prim and is_presc and failures:
        warnings.append({
            "code": "GENRE_MELTDOWN_TO_DIAGNOSTIC",
            "target": mid,
            "blocking": True,
            "message": (
                f"Prescriptive primary metric {mid!r} {'; '.join(failures)}. "
                "Trigger Cloud Pivot: re-frame paper_genre as 'diagnostic_refutation'!"
            ),
        })


def _audit_scale_and_construct_gates(
    m_out: Mapping[str, Any],
    paper_genre: str,
    clean_tex_lower: str,
    warnings: list[dict[str, Any]],
) -> None:
    """Checks t=0 scale artifacts, null held-out endpoints, and construct overclaims."""
    mid = str(m_out["id"])
    is_presc = paper_genre == "prescriptive_method"
    t0 = m_out.get("t0_gap")
    tend = m_out.get("tend_gap")
    unstd_temp = bool(m_out["unstandardized_shared_temperature"])
    if unstd_temp or (
        t0 is not None
        and tend is not None
        and abs(float(t0)) >= 0.5 * max(abs(float(tend)), 1e-12)
    ):
        warnings.append({
            "code": "PRE_EXISTING_T0_SCALE_ARTIFACT",
            "target": mid,
            "blocking": is_presc,
            "message": (
                f"Metric {mid!r} exhibits a pre-feedback t=0 scale asymmetry "
                f"(t0_gap={t0}, tend_gap={tend}, unstandardized_temp={unstd_temp}); "
                "standardize score dispersion or calibrate equal t=0 entropy."
            ),
        })

    end_ci = m_out.get("heldout_endpoint_ci95")
    end_p = m_out.get("heldout_holm_p")
    ci_null = end_ci is not None and float(end_ci[0]) <= 0.0 <= float(end_ci[1])
    p_null = end_p is not None and float(end_p) > 0.05
    if is_presc and bool(m_out["primary_benchmark"]) and (ci_null or p_null):
        warnings.append({
            "code": "NULL_HELDOUT_DYNAMICAL_ENDPOINT",
            "target": mid,
            "blocking": True,
            "message": (
                f"Primary metric {mid!r} has a statistically null held-out endpoint "
                f"(ci95={end_ci}, holm_p={end_p}); do not claim closed-loop gains."
            ),
        })

    if clean_tex_lower and m_out["forbidden_prose_terms"]:
        hits = [
            term
            for term in m_out["forbidden_prose_terms"]
            if term.lower() in clean_tex_lower
        ]
        if hits:
            formula = m_out["math_formula"] or "(unspecified formula)"
            warnings.append({
                "code": "CONSTRUCT_NAMING_OVERCLAIM",
                "target": mid,
                "blocking": True,
                "message": (
                    f"Manuscript prose uses {hits} for metric {mid!r} whose mathematical "
                    f"definition is {formula}; rename prose to match the exact operator."
                ),
            })


def _strip_tex_comments(tex_text: str) -> str:
    """Strips unescaped LaTeX comments and collapses whitespace for phrase matching."""
    body = "\n".join(re.sub(r"(?<!\\)%.*$", "", ln) for ln in tex_text.splitlines())
    return re.sub(r"\s+", " ", body).lower()


def compile_registry(
    payload: Mapping[str, Any], tex_text: str | None = None
) -> dict[str, Any]:
    """Validates and compiles a complete metrics & claims registry dictionary.

    Args:
        payload: Parsed JSON dictionary conforming to the metrics registry schema.
        tex_text: Optional LaTeX manuscript text to verify construct-naming bijection.

    Returns:
        Structured report with resolved metrics, decompositions, claim statuses,
        floor/scale/construct checks, and warnings.

    Raises:
        ValueError: If required keys or numerical preconditions fail validation.
    """
    paper_genre = str(payload.get("paper_genre", "prescriptive_method")).strip()
    if paper_genre not in VALID_GENRES:
        raise ValueError(
            f"Unsupported paper_genre {paper_genre!r}; allowed: {sorted(VALID_GENRES)}."
        )
    protocols = payload.get("protocols")
    metrics_list = payload.get("metrics")
    if not isinstance(protocols, Mapping) or not protocols:
        raise ValueError("Registry must define a non-empty 'protocols' mapping.")
    if not isinstance(metrics_list, Sequence) or not metrics_list:
        raise ValueError("Registry must define a non-empty 'metrics' list.")

    clean_tex_lower = _strip_tex_comments(tex_text) if tex_text else ""
    resolved_metrics: dict[str, dict[str, Any]] = {}
    warnings: list[dict[str, Any]] = []
    for raw_m in metrics_list:
        m_out = _evaluate_metric_entry(raw_m, protocols)
        if m_out["id"] in resolved_metrics:
            raise ValueError(f"Duplicate metric id {m_out['id']!r}.")
        resolved_metrics[m_out["id"]] = m_out
        dec = m_out["decomposition"]
        if dec and dec["pooled_vs_macro_sign_flip"]:
            warnings.append({
                "code": "POOLED_VS_MACRO_SIGN_REVERSAL",
                "target": m_out["id"],
                "blocking": False,
                "message": (
                    f"Pooled ({dec['pooled_weighted']:.4f}) and macro ({dec['macro_mean']:.4f}) "
                    f"have opposite signs (weight covariance shift = {dec['weight_covariance_shift']:+.4f})."
                ),
            })
        _audit_floor_and_genre_gates(m_out, paper_genre, warnings)
        _audit_scale_and_construct_gates(m_out, paper_genre, clean_tex_lower, warnings)

    claims_out = [
        _check_claim(raw_c, resolved_metrics)
        for raw_c in payload.get("claims", [])
    ]
    _append_claim_and_cohort_warnings(claims_out, warnings)
    has_blocking = any(bool(w.get("blocking")) for w in warnings)
    has_meltdown = any(w["code"] == "GENRE_MELTDOWN_TO_DIAGNOSTIC" for w in warnings)
    prov = payload.get("provenance", {})
    return {
        "provenance_git_sha": str(prov.get("git_sha", "unknown")),
        "paper_genre": paper_genre,
        "recommended_genre_pivot": "diagnostic_refutation" if has_meltdown else None,
        "clean": (not any(not c["holds"] for c in claims_out)) and (not has_blocking),
        "metrics": resolved_metrics,
        "claims": claims_out,
        "warnings": warnings,
    }


def _append_claim_and_cohort_warnings(
    claims_out: Sequence[Mapping[str, Any]], warnings: list[dict[str, Any]]
) -> None:
    """Appends failed-claim, HARKing, and single-cohort concentration warnings."""
    cohorts = {str(c["cohort_id"]) for c in claims_out if c["holds"]}
    if len(claims_out) >= 2 and len(cohorts) == 1:
        sole = next(iter(cohorts))
        warnings.append({
            "code": "SINGLE_COHORT_EVIDENCE_MONOCULTURE",
            "target": sole,
            "message": (
                f"All holding claims depend on a single cohort ({sole!r}); "
                "scope generalization claims explicitly or add an independent cohort."
            ),
        })
    for c in claims_out:
        if not c["holds"]:
            warnings.append({
                "code": "CLAIM_PREDICATE_FAILED",
                "target": str(c["id"]),
                "message": f"Claim {c['id']!r} ({c['predicate']}) evaluated to False.",
            })
        if c["harking_unconfirmed_warning"]:
            warnings.append({
                "code": "POST_HOC_EXPLORATORY_CLAIM",
                "target": str(c["id"]),
                "message": (
                    f"Claim {c['id']!r} is marked exploratory_post_hoc without "
                    "independent holdout confirmation; frame as exploratory in prose."
                ),
            })


def render_latex_macros(compiled: Mapping[str, Any]) -> str:
    """Renders collision-safe LaTeX macros (`\\Metric{<id>}`) for `.tex` inclusion.

    Uses `\\csname srsmetric@<id>\\endcsname` so metric IDs containing digits,
    underscores, or hyphens work natively in pdflatex/xelatex/lualatex and flag
    undefined keys visibly as `??id??` instead of silently disappearing.

    Args:
        compiled: Output dictionary returned by `compile_registry`.

    Returns:
        Complete `.tex` macro file string.
    """
    sha = compiled.get("provenance_git_sha", "unknown")
    lines = [
        f"% Auto-generated by compile_manuscript_metrics.py (git_sha: {sha}) — DO NOT EDIT",
        r"\providecommand{\Metric}[1]{%",
        r"  \ifcsname srsmetric@#1\endcsname\csname srsmetric@#1\endcsname"
        r"\else\textbf{??#1??}\fi%",
        r"}",
    ]
    for mid, mrec in sorted(compiled["metrics"].items()):
        lines.append(
            f"\\expandafter\\def\\csname srsmetric@{mid}\\endcsname{{{mrec['formatted']}}}"
        )
        decomp = mrec.get("decomposition")
        digits = int(mrec["digits"])
        if decomp is not None:
            lines.append(
                f"\\expandafter\\def\\csname srsmetric@{mid}:macro\\endcsname"
                f"{{{decomp['macro_mean']:.{digits}f}}}"
            )
            lines.append(
                f"\\expandafter\\def\\csname srsmetric@{mid}:pooled\\endcsname"
                f"{{{decomp['pooled_weighted']:.{digits}f}}}"
            )
        for suffix, fkey in (
            ("random_floor", "uniform_random_floor"),
            ("zero_param_floor", "zero_param_prior_floor"),
        ):
            if mrec.get(fkey) is not None:
                lines.append(
                    f"\\expandafter\\def\\csname srsmetric@{mid}:{suffix}\\endcsname"
                    f"{{{float(mrec[fkey]):.{digits}f}}}"
                )
    return "\n".join(lines) + "\n"


def diff_registries(
    old_payload: Mapping[str, Any], new_payload: Mapping[str, Any]
) -> dict[str, Any]:
    """Compares old vs. new registries and recommends Tier-1 vs. Tier-3 revision.

    Args:
        old_payload: Previously locked metrics registry dictionary.
        new_payload: Updated metrics registry dictionary after new runs.

    Returns:
        Diff report listing changed metric values, flipped claims, newly exposed
        sign reversals, and deterministic `recommended_revision_tier`.
    """
    old_c = compile_registry(old_payload)
    new_c = compile_registry(new_payload)

    changed_metrics: list[dict[str, Any]] = []
    new_sign_flips: list[str] = []
    for mid, new_m in sorted(new_c["metrics"].items()):
        old_m = old_c["metrics"].get(mid)
        if old_m is None:
            continue
        delta = float(new_m["value"]) - float(old_m["value"])
        if abs(delta) > 1e-12 or new_m["formatted"] != old_m["formatted"]:
            changed_metrics.append({
                "id": mid,
                "old_formatted": old_m["formatted"],
                "new_formatted": new_m["formatted"],
                "raw_shift": delta,
            })
        old_flip = bool(
            old_m["decomposition"]
            and old_m["decomposition"]["pooled_vs_macro_sign_flip"]
        )
        new_flip = bool(
            new_m["decomposition"]
            and new_m["decomposition"]["pooled_vs_macro_sign_flip"]
        )
        if new_flip and not old_flip:
            new_sign_flips.append(mid)

    old_claims = {c["id"]: c for c in old_c["claims"]}
    flipped_claims = [
        {
            "id": nc["id"],
            "metric_id": nc["metric_id"],
            "old_holds": old_claims[nc["id"]]["holds"],
            "new_holds": nc["holds"],
            "statement": nc["statement"],
        }
        for nc in new_c["claims"]
        if nc["id"] in old_claims and old_claims[nc["id"]]["holds"] != nc["holds"]
    ]
    same_sha = (
        old_c["provenance_git_sha"] == new_c["provenance_git_sha"]
        and old_c["provenance_git_sha"] != "unknown"
        and not changed_metrics
    )
    tier = (
        "TIER_3_HOLISTIC_RECONSTRUCTION"
        if (flipped_claims or new_sign_flips or not new_c["clean"])
        else "TIER_1_NUMERIC_SYNC"
    )
    return {
        "old_git_sha": old_c["provenance_git_sha"],
        "new_git_sha": new_c["provenance_git_sha"],
        "identical_stale_snapshot_warning": same_sha,
        "changed_metrics": changed_metrics,
        "flipped_claims": flipped_claims,
        "newly_exposed_sign_reversals": new_sign_flips,
        "recommended_revision_tier": tier,
    }


def check_grim_mean(mean_str: str, sample_n: int) -> dict[str, Any]:
    """Tests exact rational GRIM granularity reachability for an integer-sum mean.

    Args:
        mean_str: Formatted decimal string of the sample mean (e.g. `'3.45'`).
        sample_n: Positive integer sample size `N >= 1`.

    Returns:
        Dictionary with `applicable`, `reachable`, and nearest integer sums.

    Raises:
        ValueError: If `sample_n < 1` or `mean_str` is non-numeric.
    """
    if sample_n < 1:
        raise ValueError(f"sample_n must be >= 1, got {sample_n}.")
    clean = mean_str.strip()
    dec = len(clean.split(".")[1]) if "." in clean else 0
    if dec == 0 or sample_n > (10**dec):
        return {"applicable": False, "reachable": True, "decimals": dec, "sample_n": sample_n}
    target = fractions.Fraction(clean)
    half_ulp = fractions.Fraction(1, 2 * (10**dec))
    lo_sum = math.floor(float(target * sample_n))
    reachable = any(
        abs(fractions.Fraction(cand_s, sample_n) - target) <= half_ulp
        for cand_s in (lo_sum, lo_sum + 1)
    )
    return {
        "applicable": True,
        "reachable": reachable,
        "decimals": dec,
        "sample_n": sample_n,
        "nearest_integer_sums": [lo_sum, lo_sum + 1],
    }


def _betacf(a: float, b: float, x: float) -> float:
    """Evaluates continued fraction for regularized incomplete beta (Lentz method)."""
    tiny = 1e-30
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 140):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    return h


def _reg_inc_beta(a: float, b: float, x: float) -> float:
    """Computes regularized incomplete beta I_x(a, b) for x in [0, 1]."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(a * math.log(x) + b * math.log(1.0 - x) + lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _reg_upper_gamma(a: float, x: float) -> float:
    """Computes regularized upper incomplete gamma Q(a, x) for a > 0, x >= 0."""
    if x <= 0.0:
        return 1.0
    lg = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(160):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-13:
                break
        return max(0.0, 1.0 - total * math.exp(-x + a * math.log(x) - lg))
    tiny = 1e-30
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / max(b, tiny)
    h = d
    for i in range(1, 160):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    return max(0.0, math.exp(-x + a * math.log(x) - lg) * h)


def recompute_two_sided_p(
    stat_kind: str, stat_val: float, df1: float = 0.0, df2: float = 0.0
) -> float:
    """Recomputes exact two-sided p-value from `(z, t, f, chi2)` and degrees of freedom."""
    kind = stat_kind.lower()
    if kind == "z":
        return math.erfc(abs(stat_val) / math.sqrt(2.0))
    if kind == "t":
        if not df1 > 0.0:
            raise ValueError(f"t-test requires df1 > 0, got {df1}.")
        x = df1 / (df1 + stat_val * stat_val)
        return _reg_inc_beta(0.5 * df1, 0.5, x)
    if kind == "f":
        if not (df1 > 0.0 and df2 > 0.0 and stat_val >= 0.0):
            raise ValueError("F-test requires df1 > 0, df2 > 0, and F >= 0.")
        x = df2 / (df2 + df1 * stat_val)
        return _reg_inc_beta(0.5 * df2, 0.5 * df1, x)
    if kind == "chi2":
        if not (df1 > 0.0 and stat_val >= 0.0):
            raise ValueError("chi2 test requires df1 > 0 and stat >= 0.")
        return _reg_upper_gamma(0.5 * df1, 0.5 * stat_val)
    raise ValueError(f"Unsupported stat_kind {stat_kind!r}.")


_STAT_TUPLE_RE = re.compile(
    r"(?:\b(t|F)\s*\(\s*(\d+(?:\.\d+)?)(?:\s*,\s*(\d+(?:\.\d+)?))?\s*\)|"
    r"(?:\\chi\^2|chi2|χ²)\s*\(\s*(\d+(?:\.\d+)?)\s*\)|"
    r"\b(z)\b)"
    r"\s*=\s*([+-]?\d+(?:\.\d+)?)\s*,\s*p\s*([=<>≤≥]+)\s*([0-9]*\.[0-9]+(?:[eE][+-]?\d+)?)",
    flags=re.IGNORECASE,
)


def _eval_reported_p_match(
    op: str, rep_p: float, rep_str: str, true_p: float
) -> tuple[bool, bool]:
    """Checks `(consistent_within_rounding, decision_flip_at_0_05)` for a reported p-value."""
    dec = len(rep_str.split(".")[1]) if "." in rep_str and "e" not in rep_str.lower() else 4
    tol = 0.5 * (10.0 ** (-dec)) + 1e-6
    if "<" in op or "≤" in op:
        consistent = true_p <= rep_p + tol
        rep_sig = rep_p <= 0.05 + 1e-9
    elif ">" in op or "≥" in op:
        consistent = true_p >= rep_p - tol
        rep_sig = False
    else:
        consistent = abs(true_p - rep_p) <= tol
        rep_sig = rep_p < 0.05
    decision_error = (not consistent) and (rep_sig != (true_p < 0.05))
    return consistent, decision_error


def audit_statistical_prose(text: str) -> dict[str, Any]:
    """Scans manuscript text for `(t, z, F, chi2, df, p)` inconsistencies (`statcheck`)."""
    clean = "\n".join(re.sub(r"(?<!\\)%.*$", "", ln) for ln in text.splitlines())
    checked: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for m in _STAT_TUPLE_RE.finditer(clean):
        tf_kind, df1_s, df2_s, chi_df_s, z_kind, val_s, op, p_s = m.groups()
        stat_val = float(val_s)
        rep_p = float(p_s)
        if tf_kind and tf_kind.lower() == "f" and df2_s:
            kind, df1, df2 = "f", float(df1_s), float(df2_s)
        elif tf_kind:
            kind, df1, df2 = "t", float(df1_s), 0.0
        elif chi_df_s:
            kind, df1, df2 = "chi2", float(chi_df_s), 0.0
        else:
            kind, df1, df2 = "z", 0.0, 0.0

        true_p = recompute_two_sided_p(kind, stat_val, df1, df2)
        consistent, dec_err = _eval_reported_p_match(op, rep_p, p_s, true_p)
        rec = {
            "expr": m.group(0),
            "kind": kind,
            "reported_p": rep_p,
            "recomputed_p": round(true_p, 6),
            "consistent": consistent,
            "decision_error_0_05": dec_err,
        }
        checked.append(rec)
        if not consistent or dec_err:
            issues.append({
                "code": "STATCHECK_DECISION_ERROR" if dec_err else "STATCHECK_P_MISMATCH",
                **rec,
            })
    return {"clean": len(issues) == 0, "checked_count": len(checked), "issues": issues, "records": checked}


_STARTER_TEMPLATE: Mapping[str, Any] = {
    "provenance": {
        "git_sha": "a1b2c3d",
        "source_script": "scripts/evaluate_encoding.py",
    },
    "protocols": {
        "P1": {
            "dataset": "NSD-7T",
            "cohort_id": "nsd_8subj",
            "mask": "train-fold ncsnr >= 0.1",
            "feature_rank": 4096,
            "split": "shared1000 held-out",
            "aggregation": "equal-subject macro mean vs trial-weighted pooled",
            "seeds_n": 5,
            "uncertainty": "paired subject bootstrap 95% CI",
        }
    },
    "metrics": [
        {
            "id": "nsd_v4_delta_r2",
            "protocol_id": "P1",
            "digits": 4,
            "primary_estimator": "macro",
            "unit_deltas": [0.024, 0.019, 0.015, 0.021, 0.011, 0.018, 0.016, 0.020],
            "unit_weights": [1000, 1000, 950, 1000, 750, 1000, 750, 1000],
            "ci95_lo": 0.0142,
            "ci95_hi": 0.0218,
        }
    ],
    "claims": [
        {
            "id": "C1_macro_positive",
            "metric_id": "nsd_v4_delta_r2",
            "predicate": "macro_gt_threshold",
            "threshold": 0.0,
            "exploratory_post_hoc": False,
            "statement": "Spectral gating improves subject-averaged V4 encoding R2.",
        },
        {
            "id": "C2_universal_subject_gain",
            "metric_id": "nsd_v4_delta_r2",
            "predicate": "all_units_gt_threshold",
            "threshold": 0.0,
            "exploratory_post_hoc": False,
            "statement": "Every NSD subject shows positive V4 ΔR2.",
        },
    ],
}


def build_parser() -> argparse.ArgumentParser:
    """Constructs the CLI argument parser for compile_manuscript_metrics."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-template", help="Write starter metrics_registry.json")
    p_init.add_argument("output_json", type=pathlib.Path, help="Output JSON path")

    p_comp = sub.add_parser("compile", help="Validate registry and emit LaTeX macros")
    p_comp.add_argument("registry_json", type=pathlib.Path, help="Input registry JSON")
    p_comp.add_argument("--tex", type=pathlib.Path, default=None, help="Optional .tex file or dir for construct-naming check")
    p_comp.add_argument("--tex-macros", type=pathlib.Path, default=None, help="Output .tex macro file")
    p_comp.add_argument("--report", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_comp.add_argument("--strict", action="store_true", help="Exit 1 if any claim or blocking gate fails")

    p_diff = sub.add_parser("diff", help="Diff old vs. new registry for flipped claims")
    p_diff.add_argument("old_json", type=pathlib.Path, help="Previous registry JSON")
    p_diff.add_argument("new_json", type=pathlib.Path, help="Updated registry JSON")
    p_diff.add_argument("--report", type=pathlib.Path, default=None, help="Optional diff JSON path")
    p_diff.add_argument("--strict", action="store_true", help="Exit 1 if Tier-3 rewrite is triggered")

    p_stat = sub.add_parser("statcheck", help="Recompute inline (t, z, F, chi2) p-values in .tex/.md")
    p_stat.add_argument("manuscript_path", type=pathlib.Path, help="Input .tex/.md file or directory")
    p_stat.add_argument("--strict", action="store_true", help="Exit 1 if any p-value mismatch is detected")
    return parser


def _write_json(path: pathlib.Path, data: Mapping[str, Any]) -> None:
    """Writes formatted JSON safely, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def _load_tex_target(tex_path: pathlib.Path | None) -> str | None:
    """Loads single .tex file or concatenates all .tex files under a directory."""
    if tex_path is None:
        return None
    if tex_path.is_file():
        return tex_path.read_text(encoding="utf-8", errors="ignore")
    return "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in sorted(tex_path.rglob("*.tex"))
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    if args.command == "init-template":
        _write_json(args.output_json, _STARTER_TEMPLATE)
        return 0
    if args.command == "compile":
        with args.registry_json.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        rep = compile_registry(payload, tex_text=_load_tex_target(args.tex))
        if args.tex_macros is not None:
            args.tex_macros.parent.mkdir(parents=True, exist_ok=True)
            args.tex_macros.write_text(render_latex_macros(rep), encoding="utf-8")
        if args.report is not None:
            _write_json(args.report, rep)
        else:
            sys.stdout.write(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
        return 1 if (args.strict and not rep["clean"]) else 0

    if args.command == "statcheck":
        txt = _load_tex_target(args.manuscript_path) or args.manuscript_path.read_text(encoding="utf-8")
        srep = audit_statistical_prose(txt)
        sys.stdout.write(json.dumps(srep, indent=2, ensure_ascii=False) + "\n")
        return 1 if (args.strict and not srep["clean"]) else 0

    with args.old_json.open("r", encoding="utf-8") as fh_old:
        old_p = json.load(fh_old)
    with args.new_json.open("r", encoding="utf-8") as fh_new:
        new_p = json.load(fh_new)
    drep = diff_registries(old_p, new_p)
    if args.report is not None:
        _write_json(args.report, drep)
    else:
        sys.stdout.write(json.dumps(drep, indent=2, ensure_ascii=False) + "\n")
    is_tier3 = drep["recommended_revision_tier"] == "TIER_3_HOLISTIC_RECONSTRUCTION"
    return 1 if (args.strict and is_tier3) else 0


if __name__ == "__main__":
    raise SystemExit(main())
