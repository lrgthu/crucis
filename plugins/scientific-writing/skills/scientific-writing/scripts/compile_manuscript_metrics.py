#!/usr/bin/env python3
r"""Single-source manuscript metric macro compiler, pre-reg reconciler, and statcheck CLI.

Bridges Stage-0 pre-registrations (`scientific-ideation`), Stage-2 experimental
JSON outputs (`scientific-computing`), and Stage-3 LaTeX manuscripts
(`scientific-writing`) with five deterministic subcommands:
1. `init-template`: Emits a starter `metrics_registry.json` binding 8-tuple
   Protocol IDs (`P1`, `P2`), pre-registration links, provenance SHAs,
   per-unit deltas/weights, and declarative claims.
2. `compile`: Validates `P1/P2` protocol bindings, decomposes pooled-vs-macro
   sign reversals (Kitagawa covariance identity + Leave-One-Unit-Out jackknife),
   enforces random/0-param floors, scale symmetry, and construct naming, and
   emits collision-safe `metrics_macros.tex` (`\Metric{<id>}`).
3. `diff`: Compares `old` vs. `new` registries for added/removed/modified/flipped
   claims, estimator switches, and sign reversals (`TIER_1` / `TIER_2` / `TIER_3`).
4. `statcheck`: Recomputes two-sided `(t, z, r, F, chi2)` p-values and optional
   GRIM integer-mean granularity checks across `.tex`/`.md` manuscripts.
5. `check-prereg`: Reconciles Stage-0 `ideas_spec.json` against Stage-3
   `metrics_registry.json` for domain identity, compute-matched baselines,
   primary kill conditions, and Cloud Pivots.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import dataclasses
import fractions
import json
import math
import pathlib
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any, NoReturn

VALID_PREDICATES = frozenset({
    "value_gt_threshold",
    "value_lt_threshold",
    "pooled_gt_threshold",
    "pooled_lt_threshold",
    "macro_gt_threshold",
    "macro_lt_threshold",
    "ci95_lo_gt_threshold",
    "ci95_hi_lt_threshold",
    "all_units_gt_threshold",
    "all_units_lt_threshold",
    "majority_units_gt_threshold",
    "majority_units_lt_threshold",
    "abs_le_threshold",
})

VALID_GENRES = frozenset({"prescriptive_method", "diagnostic_refutation", "benchmark_audit"})

_PRESCRIPTIVE_ARCHETYPES = frozenset({
    "prescriptive_method",
    "algorithmic_mechanism",
    "exact_simplification",
    "systems_or_regime_shift",
})
_DIAGNOSTIC_ARCHETYPES = frozenset({
    "diagnostic_refutation",
    "scaling_or_boundary_law",
    "scaling_law_or_boundary",
})
_VALID_IDEA_ARCHETYPES = _PRESCRIPTIVE_ARCHETYPES | _DIAGNOSTIC_ARCHETYPES | {"benchmark_audit"}

_BASELINE_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "over", "under", "using", "matched",
    "identical", "total", "bytes", "byte", "token", "tokens", "per", "full",
    "baseline", "baselines", "model", "models", "method", "methods", "budget",
    "compute", "iso", "fp16", "bf16", "fp32", "inference", "training",
    "standard", "simple", "uniform", "fixed", "same", "equal", "versus",
    "eviction", "quantization", "heavy-hitter", "heavy", "hitter", "hitters", "cache", "rescaled",
    "kv", "attention", "network", "networks", "layer", "layers", "score", "scores",
    "at", "in", "on", "to", "of", "by", "or", "vs",
})

_DOMAIN_STOPWORDS = _BASELINE_STOPWORDS | frozenset({
    "accuracy", "error", "loss", "score", "scores", "metric", "metrics",
    "mean", "macro", "pooled", "delta", "gain", "drop", "improve", "improves",
    "improved", "improving", "evaluate", "evaluated", "evaluation", "test",
    "held", "out", "split", "seed", "seeds", "sample", "samples", "slice",
    "study", "paper", "experiment", "experiments", "proposed", "operator",
    "rank", "streaming", "residual", "linear", "paired", "bootstrap",
    "percentage", "points", "oracle", "exact", "single", "multi", "without",
    "across", "every", "shows", "positive", "negative", "data", "results",
    "summary", "scripts", "json", "true", "false",
})

SAFE_METRIC_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")


@dataclasses.dataclass(frozen=True)
class UnitDecomposition:
    """Exact pooled-vs-macro weight covariance and leave-one-out diagnostics."""

    num_units: int
    macro_mean: float
    pooled_weighted: float
    weight_covariance_shift: float
    positive_fraction: float
    loco_min_pooled: float | None
    loco_max_pooled: float | None
    pooled_vs_macro_sign_flip: bool
    loco_sign_flip: bool | None
    diagnosis: str
    loco_status: str = "computed"
    loco_min_macro: float | None = None
    loco_max_macro: float | None = None
    pooled_loco_sign_flip: bool | None = False
    macro_loco_sign_flip: bool | None = False


def _fail_registry(msg: str) -> NoReturn:
    """Raises a ValueError for invalid registry schema fields."""
    raise ValueError(msg)


def _require_finite_float(val: Any, label: str) -> float:
    """Converts val to float and raises ValueError on bool, NaN, or Inf."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        _fail_registry(f"{label} must be a finite real number, got {val!r}.")
    try:
        fval = float(val)
    except OverflowError:
        _fail_registry(f"{label} overflowed float64 range.")
    if not math.isfinite(fval):
        _fail_registry(f"{label} must be finite (got {fval!r}).")
    return fval


def _require_bool(val: Any, label: str) -> bool:
    """Validates a strict JSON boolean, rejecting truthy strings like `'false'`."""
    if not isinstance(val, bool):
        _fail_registry(f"{label} must be a JSON boolean (true/false), got {val!r}.")
    return val


def _compute_loco_bounds(
    deltas: Sequence[float], raw_weights: Sequence[float]
) -> tuple[float | None, float | None]:
    """Computes min/max leave-one-unit-out weighted means with per-subset rescaling."""
    count = len(deltas)
    if count <= 1:
        return None, None
    loco_vals: list[float] = []
    for drop_idx in range(count):
        rem_w_list = [raw_weights[i] for i in range(count) if i != drop_idx]
        rem_d_list = [deltas[i] for i in range(count) if i != drop_idx]
        sub_max_w = max(rem_w_list, default=0.0)
        if sub_max_w <= 0.0:
            continue
        sub_scaled_w = [w / sub_max_w for w in rem_w_list]
        sub_tot_w = sum(sub_scaled_w)
        if sub_tot_w <= 0.0:
            continue
        val = sum((w / sub_tot_w) * d for w, d in zip(sub_scaled_w, rem_d_list))
        loco_vals.append(val)
    return (min(loco_vals), max(loco_vals))


def decompose_unit_effects(
    unit_deltas: Sequence[float],
    unit_weights: Sequence[float] | None = None,
) -> UnitDecomposition:
    """Decomposes per-unit effects into macro mean, pooled mean, and LOCO bounds."""
    if not unit_deltas:
        raise ValueError("unit_deltas must be non-empty.")
    deltas = [_require_finite_float(x, f"unit_deltas[{i}]") for i, x in enumerate(unit_deltas)]
    count = len(deltas)
    if unit_weights is None:
        raw_w = [1.0] * count
    else:
        if len(unit_weights) != count:
            raise ValueError(f"unit_weights length ({len(unit_weights)}) != unit_deltas ({count}).")
        raw_w = [_require_finite_float(w, f"unit_weights[{i}]") for i, w in enumerate(unit_weights)]
    if any(not w > 0.0 for w in raw_w):
        raise ValueError("All unit_weights must be strictly positive (> 0).")

    max_w = max(raw_w)
    scaled_w = [w / max_w for w in raw_w]
    total_w = sum(scaled_w)
    norm_w = [w / total_w for w in scaled_w]
    max_abs_d = max(abs(d) for d in deltas)
    macro = sum(d / count for d in deltas) if max_abs_d > 1e290 else (sum(deltas) / count)
    pooled = sum(w * d for w, d in zip(norm_w, deltas))
    cov_shift = pooled - macro
    pos_frac = sum(1 for d in deltas if d > 0.0) / count
    loco_lo, loco_hi = _compute_loco_bounds(deltas, raw_w)
    macro_loco_lo, macro_loco_hi = _compute_loco_bounds(deltas, [1.0] * count)
    if not all(
        v is None or math.isfinite(v)
        for v in (macro, pooled, cov_shift, loco_lo, loco_hi, macro_loco_lo, macro_loco_hi)
    ):
        _fail_registry("Derived unit decomposition overflowed to non-finite float.")

    deadband = 1e-12 * max_abs_d
    sign_flip = (pooled > deadband and macro < -deadband) or (
        pooled < -deadband and macro > deadband
    )
    pooled_loco_flip = loco_lo is not None and loco_hi is not None and (
        (pooled > deadband and loco_lo <= 0.0) or (pooled < -deadband and loco_hi >= 0.0)
    )
    macro_loco_flip = macro_loco_lo is not None and macro_loco_hi is not None and (
        (macro > deadband and macro_loco_lo <= 0.0) or (macro < -deadband and macro_loco_hi >= 0.0)
    )
    loco_flip = pooled_loco_flip or macro_loco_flip
    diagnosis = _classify_decomposition(sign_flip, loco_flip, pos_frac)
    return UnitDecomposition(
        num_units=count,
        loco_status="insufficient_units" if count < 2 else "computed",
        macro_mean=macro,
        pooled_weighted=pooled,
        weight_covariance_shift=cov_shift,
        positive_fraction=pos_frac,
        loco_min_pooled=loco_lo,
        loco_max_pooled=loco_hi,
        pooled_vs_macro_sign_flip=sign_flip,
        loco_sign_flip=loco_flip if count > 1 else None,
        diagnosis=diagnosis if count > 1 else "insufficient_units",
        loco_min_macro=macro_loco_lo,
        loco_max_macro=macro_loco_hi,
        pooled_loco_sign_flip=pooled_loco_flip if count > 1 else None,
        macro_loco_sign_flip=macro_loco_flip if count > 1 else None,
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
        if (
            isinstance(raw_end_ci, (str, bytes))
            or not isinstance(raw_end_ci, Sequence)
            or len(raw_end_ci) != 2
        ):
            raise ValueError(f"metrics[{mid}].heldout_endpoint_ci95 must have length 2.")
        lo = _require_finite_float(raw_end_ci[0], f"metrics[{mid}].heldout_endpoint_ci95[0]")
        hi = _require_finite_float(raw_end_ci[1], f"metrics[{mid}].heldout_endpoint_ci95[1]")
        if not lo <= hi:
            raise ValueError(f"metrics[{mid}].heldout_endpoint_ci95 lo > hi ({lo} > {hi}).")
        end_ci = (lo, hi)

    n_uniq_raw = entry.get("feature_n_unique")
    n_uniq: int | None = None
    if n_uniq_raw is not None:
        if isinstance(n_uniq_raw, bool) or not isinstance(n_uniq_raw, int) or n_uniq_raw < 1:
            raise ValueError(f"metrics[{mid}].feature_n_unique must be an int >= 1.")
        n_uniq = n_uniq_raw

    forb_raw = entry.get("forbidden_prose_terms")
    if forb_raw is not None and (
        isinstance(forb_raw, (str, bytes)) or not isinstance(forb_raw, Sequence)
    ):
        raise ValueError(f"metrics[{mid}].forbidden_prose_terms must be a sequence of strings.")
    forb = [str(t).strip() for t in (forb_raw or []) if str(t).strip()]
    return {
        "primary_benchmark": _require_bool(
            entry.get("primary_benchmark", False), f"metrics[{mid}].primary_benchmark"
        ),
        "higher_is_better": _require_bool(
            entry.get("higher_is_better", True), f"metrics[{mid}].higher_is_better"
        ),
        "uniform_random_floor": _opt_float(entry, "uniform_random_floor", mid),
        "zero_param_prior_floor": _opt_float(entry, "zero_param_prior_floor", mid),
        "holm_p_vs_floor": holm_p,
        "feature_iqr": feat_iqr,
        "feature_n_unique": n_uniq,
        "constant_feature": _require_bool(
            entry.get("constant_feature", False), f"metrics[{mid}].constant_feature"
        ),
        "t0_gap": _opt_float(entry, "t0_gap", mid),
        "tend_gap": _opt_float(entry, "tend_gap", mid),
        "unstandardized_shared_temperature": _require_bool(
            entry.get("unstandardized_shared_temperature", False),
            f"metrics[{mid}].unstandardized_shared_temperature",
        ),
        "heldout_endpoint_ci95": list(end_ci) if end_ci is not None else None,
        "heldout_holm_p": end_p,
        "math_formula": str(entry.get("math_formula") or "").strip(),
        "forbidden_prose_terms": forb,
    }


def _resolve_unit_series(
    entry: Mapping[str, Any], mid: str
) -> tuple[list[float] | None, Sequence[float] | None]:
    """Extracts unit_deltas + unit_weights, or derives them from unit_numerators/denominators."""
    raw_num = entry.get("unit_numerators")
    raw_den = entry.get("unit_denominators")
    if raw_num is not None or raw_den is not None:
        if (
            raw_num is None
            or raw_den is None
            or isinstance(raw_num, (str, bytes))
            or isinstance(raw_den, (str, bytes))
            or not isinstance(raw_num, Sequence)
            or not isinstance(raw_den, Sequence)
            or len(raw_num) == 0
            or len(raw_num) != len(raw_den)
        ):
            _fail_registry(
                f"metrics[{mid}] unit_numerators and unit_denominators must be equal-length numeric lists."
            )
        nums = [_require_finite_float(x, f"metrics[{mid}].unit_numerators[{i}]") for i, x in enumerate(raw_num)]
        dens = [_require_finite_float(w, f"metrics[{mid}].unit_denominators[{i}]") for i, w in enumerate(raw_den)]
        if any(not d > 0.0 for d in dens):
            _fail_registry(f"metrics[{mid}].unit_denominators must all be > 0.")
        return [n / d for n, d in zip(nums, dens)], dens
    raw_units = entry.get("unit_deltas")
    if raw_units is None:
        return None, None
    if isinstance(raw_units, (str, bytes)) or not isinstance(raw_units, Sequence):
        _fail_registry(f"metrics[{mid}].unit_deltas must be a numeric list.")
    return [_require_finite_float(x, f"metrics[{mid}].unit_deltas[{i}]") for i, x in enumerate(raw_units)], entry.get(
        "unit_weights"
    )


def _evaluate_metric_entry(
    entry: Mapping[str, Any], protocols: Mapping[str, Any]
) -> dict[str, Any]:
    """Validates and resolves one metric record from the registry."""
    if not isinstance(entry, Mapping):
        _fail_registry(f"Each entry in 'metrics' must be an object, got {type(entry).__name__}.")
    mid = str(entry.get("id", "")).strip()
    if not SAFE_METRIC_ID_RE.match(mid):
        _fail_registry(f"Invalid metric id {mid!r}; use [A-Za-z][A-Za-z0-9_-]* (':' reserved).")
    pid = str(entry.get("protocol_id", "")).strip()
    if pid not in protocols or not isinstance(protocols[pid], Mapping):
        _fail_registry(f"Metric {mid!r} references unknown or non-object protocol_id {pid!r}.")
    raw_digits = entry.get("digits", 4)
    if isinstance(raw_digits, bool) or not isinstance(raw_digits, int):
        _fail_registry(f"Metric {mid!r} digits must be an integer in [0, 8], got {raw_digits!r}.")
    if not 0 <= raw_digits <= 8:
        raise ValueError(f"Metric {mid!r} digits must lie in [0, 8], got {raw_digits}.")

    p_meta = protocols[pid]
    m_cohort = str(entry.get("cohort_id") or "").strip()
    p_cohort = str(p_meta.get("cohort_id") or "").strip()
    if m_cohort and p_cohort and m_cohort != p_cohort:
        raise ValueError(
            f"Metric {mid!r} cohort_id {m_cohort!r} contradicts protocol {pid!r} cohort_id {p_cohort!r}."
        )
    cohort_id = m_cohort or p_cohort or str(p_meta.get("dataset") or "").strip()
    if not cohort_id:
        raise ValueError(f"Metric {mid!r} (protocol {pid!r}) lacks a cohort_id.")

    unit_deltas, unit_weights = _resolve_unit_series(entry, mid)
    decomp: UnitDecomposition | None = None
    agg_mode = "scalar"
    if unit_deltas is not None:
        decomp = decompose_unit_effects(unit_deltas, unit_weights)
        agg_mode = str(entry.get("primary_estimator", "macro")).strip().lower()
        if agg_mode not in {"macro", "pooled"}:
            raise ValueError(
                f"metrics[{mid}].primary_estimator must be 'macro' or 'pooled', got {agg_mode!r}."
            )
        primary = decomp.pooled_weighted if agg_mode == "pooled" else decomp.macro_mean
    else:
        primary = _require_finite_float(entry.get("value"), f"metrics[{mid}].value")

    ci_lo = _opt_float(entry, "ci95_lo", mid)
    ci_hi = _opt_float(entry, "ci95_hi", mid)
    if ci_lo is not None and ci_hi is not None and not ci_lo <= ci_hi:
        raise ValueError(f"metrics[{mid}] has inverted confidence interval: ci95_lo ({ci_lo}) > ci95_hi ({ci_hi}).")

    return {
        "id": mid,
        "protocol_id": pid,
        "cohort_id": cohort_id,
        "primary_estimator": agg_mode,
        "digits": raw_digits,
        "formatted": f"{primary:.{raw_digits}f}",
        "value": primary,
        "ci95_lo": ci_lo,
        "ci95_hi": ci_hi,
        "unit_deltas": unit_deltas,
        "unit_weights": list(unit_weights) if unit_weights is not None else None,
        "macro_mean": decomp.macro_mean if decomp is not None else None,
        "pooled_mean": decomp.pooled_weighted if decomp is not None else None,
        "decomposition": dataclasses.asdict(decomp) if decomp is not None else None,
        **_extract_floor_and_scale_meta(entry, mid),
    }


def _check_claim(
    claim: Mapping[str, Any], resolved_metrics: Mapping[str, dict[str, Any]]
) -> dict[str, Any]:
    """Evaluates a declarative manuscript claim predicate against resolved metrics."""
    if not isinstance(claim, Mapping):
        _fail_registry(f"Each entry in 'claims' must be an object, got {type(claim).__name__}.")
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
    passed = _eval_predicate_bool(pred, thresh, mrec, mrec["decomposition"], mrec["unit_deltas"], cid)
    exploratory = _require_bool(
        claim.get("exploratory_post_hoc", False), f"claims[{cid}].exploratory_post_hoc"
    )
    confirmed = _require_bool(
        claim.get("independent_holdout_confirmed", False),
        f"claims[{cid}].independent_holdout_confirmed",
    )
    return {
        "id": cid,
        "metric_id": mid,
        "cohort_id": mrec["cohort_id"],
        "predicate": pred,
        "threshold": thresh,
        "holds": passed,
        "exploratory_post_hoc": exploratory,
        "independent_holdout_confirmed": confirmed,
        "harking_unconfirmed_warning": exploratory and not confirmed,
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
    val = float(mrec["value"])
    scalar_map = {
        "value_gt_threshold": val > thresh,
        "value_lt_threshold": val < thresh,
        "abs_le_threshold": abs(val) <= thresh,
    }
    if pred in scalar_map:
        return scalar_map[pred]
    if pred == "ci95_lo_gt_threshold":
        if mrec["ci95_lo"] is None:
            raise ValueError(f"Claim {cid!r} requires ci95_lo on {mrec['id']!r}.")
        return float(mrec["ci95_lo"]) > thresh
    if pred == "ci95_hi_lt_threshold":
        if mrec["ci95_hi"] is None:
            raise ValueError(f"Claim {cid!r} requires ci95_hi on {mrec['id']!r}.")
        return float(mrec["ci95_hi"]) < thresh
    if decomp is None or units is None:
        raise ValueError(f"Claim {cid!r} ({pred}) requires unit_deltas on {mrec['id']!r}.")
    unit_map = {
        "pooled_gt_threshold": float(decomp["pooled_weighted"]) > thresh,
        "pooled_lt_threshold": float(decomp["pooled_weighted"]) < thresh,
        "macro_gt_threshold": float(decomp["macro_mean"]) > thresh,
        "macro_lt_threshold": float(decomp["macro_mean"]) < thresh,
        "all_units_gt_threshold": all(u > thresh for u in units),
        "all_units_lt_threshold": all(u < thresh for u in units),
        "majority_units_gt_threshold": sum(1 for u in units if u > thresh) > (len(units) / 2.0),
        "majority_units_lt_threshold": sum(1 for u in units if u < thresh) > (len(units) / 2.0),
    }
    return unit_map[pred]


def _audit_feature_degeneracy(
    m_out: Mapping[str, Any], is_presc: bool, is_prim: bool, warnings: list[dict[str, Any]]
) -> None:
    """Distinguishes true constant-feature ties (`n_unique == 1`) from sparse zero-IQR features."""
    mid = str(m_out["id"])
    iqr = m_out.get("feature_iqr")
    n_uniq = m_out.get("feature_n_unique")
    is_const = bool(m_out.get("constant_feature")) or (n_uniq is not None and n_uniq <= 1)
    if is_const or (iqr is not None and iqr <= 1e-12 and n_uniq is None):
        warnings.append({
            "code": "DEGENERATE_CONSTANT_FEATURE_RANDOM_TIE",
            "target": mid,
            "blocking": is_presc and is_prim,
            "message": (
                f"Metric {mid!r} has constant/zero-IQR feature dispersion "
                f"(feature_iqr={iqr}, feature_n_unique={n_uniq}); constant predictions equal "
                "Exact Uniform Random tie expectation (pass `feature_n_unique>=2` if sparse binary)."
            ),
        })
    elif iqr is not None and iqr <= 1e-12 and n_uniq is not None and n_uniq >= 2:
        warnings.append({
            "code": "SPARSE_ZERO_IQR_FEATURE_NOTE",
            "target": mid,
            "blocking": False,
            "message": (
                f"Metric {mid!r} has feature_iqr=0 with {n_uniq} distinct values (sparse/heavy-zero "
                "feature); verify non-trivial tie fraction and floor separation directly."
            ),
        })


_PRIMARY_FLOOR_ANCHOR_KEYS: tuple[str, ...] = (
    "uniform_random_floor",
    "zero_param_prior_floor",
)


def _audit_floor_and_genre_gates(
    m_out: Mapping[str, Any], paper_genre: str, warnings: list[dict[str, Any]]
) -> None:
    """Checks analytical random / 0-param floors and unverified primary benchmarks."""
    mid, val, hib = str(m_out["id"]), float(m_out["value"]), bool(m_out["higher_is_better"])
    is_presc, is_prim = (paper_genre == "prescriptive_method"), bool(m_out["primary_benchmark"])
    has_explicit_floor = any(m_out.get(k) is not None for k in _PRIMARY_FLOOR_ANCHOR_KEYS)
    is_dynamical_rollout = m_out.get("t0_gap") is not None and m_out.get("tend_gap") is not None
    _audit_feature_degeneracy(m_out, is_presc, is_prim or has_explicit_floor, warnings)
    has_endpoint = is_dynamical_rollout and m_out.get("heldout_endpoint_ci95") is not None
    if is_prim and is_presc and not (has_explicit_floor or has_endpoint):
        warnings.append({
            "code": "UNVERIFIED_PRIMARY_BENCHMARK_FLOOR",
            "target": mid,
            "blocking": True,
            "message": (
                f"Prescriptive primary metric {mid!r} requires an explicit random or "
                "zero-parameter floor, or a rollout with t0_gap, tend_gap and heldout_endpoint_ci95."
            ),
        })

    floor_failures: list[str] = []
    for label, key in (("Uniform Random", "uniform_random_floor"), ("0-Param Prior", "zero_param_prior_floor")):
        fl = m_out.get(key)
        if fl is not None:
            fval = float(fl)
            if not ((val > fval + 1e-12) if hib else (val < fval - 1e-12)):
                floor_failures.append(f"fails to beat {label} ({val:.4f} vs {fval:.4f})")

    hp = m_out.get("holm_p_vs_floor")
    sig_failure = hp is not None and float(hp) > 0.05
    if is_presc and (is_prim or has_explicit_floor) and floor_failures:
        extra = [f"non-significant vs floor (holm_p={float(hp):.4g} > 0.05)"] if sig_failure else []
        warnings.append({
            "code": "GENRE_MELTDOWN_TO_DIAGNOSTIC",
            "target": mid,
            "blocking": is_prim,
            "primary_benchmark": is_prim,
            "message": (
                f"Prescriptive metric {mid!r} {'; '.join(floor_failures + extra)}. "
                "Trigger Cloud Pivot: re-frame paper_genre as 'diagnostic_refutation'!"
            ),
        })
    elif is_presc and (is_prim or has_explicit_floor) and sig_failure:
        warnings.append({
            "code": "INSUFFICIENT_FLOOR_SEPARATION",
            "target": mid,
            "blocking": is_prim,
            "primary_benchmark": is_prim,
            "message": f"Prescriptive metric {mid!r} lacks statistical floor separation (holm_p={float(hp):.4g} > 0.05).",
        })


def _audit_heldout_endpoint_gate(
    m_out: Mapping[str, Any], is_presc: bool, warnings: list[dict[str, Any]]
) -> None:
    """Checks held-out endpoints against tight floor or 0-contrast reference bounds."""
    has_end = m_out.get("heldout_endpoint_ci95") is not None or m_out.get("heldout_holm_p") is not None
    is_prim = bool(m_out["primary_benchmark"])
    if not (is_presc and (is_prim or has_end)):
        return
    mid, hib = str(m_out["id"]), bool(m_out["higher_is_better"])
    end_ci, end_p = m_out.get("heldout_endpoint_ci95"), m_out.get("heldout_holm_p")
    floors = [
        float(m_out[k])
        for k in ("uniform_random_floor", "zero_param_prior_floor")
        if m_out.get(k) is not None
    ]
    is_gap_contrast = m_out.get("tend_gap") is not None
    if is_gap_contrast or not floors:
        ref_bound = 0.0
    else:
        ref_bound = max(floors) if hib else min(floors)

    ci_null = False
    ci_adverse = False
    if end_ci is not None:
        ci_lo, ci_hi = float(end_ci[0]), float(end_ci[1])
        ci_null = ci_lo <= ref_bound <= ci_hi
        ci_adverse = (ci_hi < ref_bound) if hib else (ci_lo > ref_bound)
    p_null = end_p is not None and float(end_p) > 0.05
    if ci_adverse:
        warnings.append({
            "code": "ADVERSE_HELDOUT_DYNAMICAL_ENDPOINT",
            "target": mid,
            "blocking": is_prim,
            "primary_benchmark": is_prim,
            "message": f"Metric {mid!r} has a statistically adverse held-out endpoint (ci95={end_ci}, ref={ref_bound}).",
        })
    elif ci_null or p_null:
        warnings.append({
            "code": "NULL_HELDOUT_DYNAMICAL_ENDPOINT",
            "target": mid,
            "blocking": is_prim,
            "primary_benchmark": is_prim,
            "message": f"Metric {mid!r} has a statistically null held-out endpoint (ci95={end_ci}, ref={ref_bound}, holm_p={end_p}).",
        })


def _prose_contains_term(clean_tex_lower: str, raw_term: str) -> bool:
    """Matches a forbidden construct phrase with word boundaries after LaTeX tie/macro cleanup."""
    norm_t = re.sub(r"\s+", " ", raw_term.replace("~", " ").strip().lower())
    if not norm_t:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(norm_t)}(?![a-z0-9])", clean_tex_lower))


def _audit_scale_and_construct_gates(
    m_out: Mapping[str, Any],
    paper_genre: str,
    clean_tex_lower: str,
    warnings: list[dict[str, Any]],
) -> None:
    """Checks t=0 scale artifacts, null held-out endpoints, and construct overclaims."""
    mid = str(m_out["id"])
    is_presc = paper_genre == "prescriptive_method"
    t0, tend = m_out.get("t0_gap"), m_out.get("tend_gap")
    unstd_temp = bool(m_out["unstandardized_shared_temperature"])
    if unstd_temp or (
        t0 is not None
        and tend is not None
        and abs(float(t0)) > 1e-4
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

    _audit_heldout_endpoint_gate(m_out, is_presc, warnings)
    if clean_tex_lower and m_out["forbidden_prose_terms"]:
        hits = [t for t in m_out["forbidden_prose_terms"] if _prose_contains_term(clean_tex_lower, t)]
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


_LATEX_PROSE_HINT_RE = re.compile(
    r"\\(?:documentclass|begin\{|end\{|section\*?\{|cite\w*\{|label\{|ref\{|Metric\{|%)"
)


def _strip_prose_comments(prose_text: str, *, is_tex: bool | None = None) -> str:
    """Strips LaTeX `%` comments (preserving Markdown `%`), unwraps text macros, and collapses whitespace."""
    tex_mode = bool(_LATEX_PROSE_HINT_RE.search(prose_text)) if is_tex is None else is_tex
    if not tex_mode:
        no_html = re.sub(r"<!--.*?-->", " ", prose_text, flags=re.DOTALL)
        return re.sub(r"\s+", " ", no_html.replace("~", " ")).lower()
    url_re = re.compile(r"\\(?:url|href)\{[^{}]*\}")
    lines: list[str] = []
    for raw in prose_text.splitlines():
        stash: list[str] = []

        def _mask(match: re.Match[str], bucket: list[str] = stash) -> str:
            bucket.append(match.group(0))
            return f"@@U{len(bucket) - 1}@@"

        masked = url_re.sub(_mask, raw)
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@U{idx}@@", orig)
        lines.append(stripped)
    joined = "\n".join(lines).replace("~", " ")
    for _ in range(2):
        joined = re.sub(r"\\(?:emph|textbf|textit|textrm|texttt|text)\{([^{}]*)\}", r"\1", joined)
    return re.sub(r"\s+", " ", joined).lower()


# The protocol ID is the map key. Coordinate seven (replicates and uncertainty)
# can be supplied as a combined descriptor or the two original template fields.
_PROTOCOL_COORDINATES = (
    ("dataset", "cohort_id"),
    ("mask", "sample_mask", "sample_or_mask", "unit_mask"),
    ("feature_rank", "feature_or_rank", "representation", "feature_version"),
    ("split_or_holdout", "split", "holdout"),
    ("aggregation", "aggregation_formula"),
    ("seed_count_or_ci", "seeds_n", "seed_count", "n_seeds", "seeds"),
    ("seed_count_or_ci", "uncertainty", "ci", "ci_method"),
    ("source_artifact", "source", "artifact"),
)


def _protocol_value_present(value: Any) -> bool:
    """Rejects placeholders such as whitespace, empty arrays and JSON booleans."""
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return bool(value) and all(isinstance(v, int) and not isinstance(v, bool) for v in value)
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _audit_protocols_completeness(
    protocols: Mapping[str, Any], warnings: list[dict[str, Any]]
) -> None:
    """Checks every coordinate of every protocol, including unreferenced protocols."""
    for pid, raw in protocols.items():
        pmeta = raw if isinstance(raw, Mapping) else {}
        missing = [
            "/".join(keys)
            for keys in _PROTOCOL_COORDINATES
            if not any(_protocol_value_present(pmeta.get(k)) for k in keys)
        ]
        if not isinstance(pid, str) or not pid.strip():
            missing.append("protocol_id")
        if missing:
            warnings.append({
                "code": "INCOMPLETE_PROTOCOL_SPEC",
                "target": str(pid),
                "blocking": True,
                "missing_fields": missing,
                "message": f"Protocol {pid!r} needs a non-empty value for each of {', '.join(missing)}.",
            })


def _append_pooled_macro_warning(
    m_out: Mapping[str, Any], paper_genre: str, warnings: list[dict[str, Any]]
) -> None:
    """Appends pooled-vs-macro sign reversal and estimator-specific LOCO flip warnings."""
    dec = m_out.get("decomposition")
    if not dec:
        return
    is_presc_prim = paper_genre == "prescriptive_method" and bool(m_out["primary_benchmark"])
    if dec["pooled_vs_macro_sign_flip"]:
        warnings.append({
            "code": "POOLED_VS_MACRO_SIGN_REVERSAL",
            "target": str(m_out["id"]),
            "blocking": is_presc_prim,
            "message": (
                f"Pooled ({dec['pooled_weighted']:.4f}) and macro ({dec['macro_mean']:.4f}) "
                f"have opposite signs (weight covariance shift = {dec['weight_covariance_shift']:+.4f})."
            ),
        })
    if dec["loco_sign_flip"]:
        parts: list[str] = []
        if dec.get("pooled_loco_sign_flip"):
            parts.append(
                f"pooled LOCO=[{dec['loco_min_pooled']:.4f}, {dec['loco_max_pooled']:.4f}]"
            )
        if dec.get("macro_loco_sign_flip"):
            parts.append(
                f"macro LOCO=[{dec['loco_min_macro']:.4f}, {dec['loco_max_macro']:.4f}]"
            )
        detail = "; ".join(parts) or f"LOCO=[{dec['loco_min_pooled']:.4f}, {dec['loco_max_pooled']:.4f}]"
        est_key = f"{m_out.get('primary_estimator', 'macro')}_loco_sign_flip"
        blocks_primary = is_presc_prim and bool(dec.get(est_key, True))
        warnings.append({
            "code": "LOCO_SINGLE_UNIT_SIGN_FLIP",
            "target": str(m_out["id"]),
            "blocking": blocks_primary,
            "message": (
                f"Leave-one-unit-out interval reaches or crosses zero ({detail}) "
                f"for metric {m_out['id']!r}; single-unit outlier drives aggregate sign."
            ),
        })


def compile_registry(
    payload: Mapping[str, Any],
    tex_text: str | None = None,
    *,
    tex_is_latex: bool | None = None,
) -> dict[str, Any]:
    """Validates and compiles a complete metrics & claims registry dictionary."""
    if not isinstance(payload, Mapping):
        _fail_registry("Registry root must be a JSON object.")
    paper_genre = str(payload.get("paper_genre", "prescriptive_method")).strip()
    if paper_genre not in VALID_GENRES:
        _fail_registry(f"Unsupported paper_genre {paper_genre!r}; allowed: {sorted(VALID_GENRES)}.")
    protocols = payload.get("protocols")
    metrics_list = payload.get("metrics")
    if not isinstance(protocols, Mapping) or not protocols:
        _fail_registry("Registry must define a non-empty 'protocols' mapping.")
    if isinstance(metrics_list, (str, bytes)) or not isinstance(metrics_list, Sequence) or not metrics_list:
        _fail_registry("Registry must define a non-empty 'metrics' list.")

    clean_tex_lower = _strip_prose_comments(tex_text, is_tex=tex_is_latex) if tex_text else ""
    resolved_metrics: dict[str, dict[str, Any]] = {}
    warnings: list[dict[str, Any]] = []
    _audit_protocols_completeness(protocols, warnings)
    for raw_m in metrics_list:
        m_out = _evaluate_metric_entry(raw_m, protocols)
        if m_out["id"] in resolved_metrics:
            _fail_registry(f"Duplicate metric id {m_out['id']!r}.")
        resolved_metrics[m_out["id"]] = m_out
        _append_pooled_macro_warning(m_out, paper_genre, warnings)
        _audit_floor_and_genre_gates(m_out, paper_genre, warnings)
        _audit_scale_and_construct_gates(m_out, paper_genre, clean_tex_lower, warnings)

    if paper_genre == "prescriptive_method" and not any(
        m["primary_benchmark"] for m in resolved_metrics.values()
    ):
        warnings.append({
            "code": "MISSING_PRIMARY_BENCHMARK_DECLARATION",
            "target": "metrics",
            "blocking": True,
            "message": "Prescriptive registry marks zero metrics with `primary_benchmark: true`.",
        })

    raw_claims = payload.get("claims", [])
    if isinstance(raw_claims, (str, bytes)) or not isinstance(raw_claims, Sequence):
        _fail_registry("Registry 'claims' must be a JSON list.")
    claims_out = [_check_claim(raw_c, resolved_metrics) for raw_c in raw_claims]
    claim_ids: set[str] = set()
    for claim in claims_out:
        if claim["id"] in claim_ids:
            _fail_registry(f"Duplicate claim id {claim['id']!r}.")
        claim_ids.add(claim["id"])
    _append_claim_and_cohort_warnings(claims_out, paper_genre, warnings)
    has_blocking = any(bool(w.get("blocking")) for w in warnings)
    has_meltdown = any(
        w["code"] == "GENRE_MELTDOWN_TO_DIAGNOSTIC" and bool(w.get("blocking"))
        for w in warnings
    )
    prov = payload.get("provenance") if isinstance(payload.get("provenance"), Mapping) else {}
    git_sha = re.sub(r"[\r\n]+", " ", str(prov.get("git_sha", "unknown"))).strip()
    return {
        "provenance_git_sha": git_sha,
        "paper_genre": paper_genre,
        "recommended_genre_pivot": "diagnostic_refutation" if has_meltdown else None,
        "clean": (not any(not c["holds"] for c in claims_out)) and (not has_blocking),
        "metrics": resolved_metrics,
        "claims": claims_out,
        "warnings": warnings,
    }


def _append_claim_and_cohort_warnings(
    claims_out: Sequence[Mapping[str, Any]],
    paper_genre: str,
    warnings: list[dict[str, Any]],
) -> None:
    """Appends failed-claim, HARKing, and single-cohort concentration warnings."""
    cohorts = {str(c["cohort_id"]) for c in claims_out if c["holds"]}
    if len(claims_out) >= 2 and len(cohorts) == 1:
        sole = next(iter(cohorts))
        warnings.append({
            "code": "SINGLE_COHORT_EVIDENCE_MONOCULTURE",
            "target": sole,
            "blocking": False,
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
                "blocking": True,
                "message": f"Claim {c['id']!r} ({c['predicate']}) evaluated to False.",
            })
        if c["harking_unconfirmed_warning"]:
            warnings.append({
                "code": "POST_HOC_EXPLORATORY_CLAIM",
                "target": str(c["id"]),
                "blocking": paper_genre == "prescriptive_method",
                "message": (
                    f"Claim {c['id']!r} is marked exploratory_post_hoc without "
                    "independent holdout confirmation; confirm on independent holdout or reframe genre."
                ),
            })


def render_latex_macros(compiled: Mapping[str, Any]) -> str:
    """Renders collision-safe LaTeX macros (`\\Metric{<id>}`) for `.tex` inclusion."""
    sha = re.sub(r"[\r\n]+", " ", str(compiled.get("provenance_git_sha", "unknown"))).strip()
    lines = [
        f"% Auto-generated by compile_manuscript_metrics.py (git_sha: {sha}) — DO NOT EDIT",
        r"\providecommand{\Metric}[1]{%",
        (
            r"  \ifcsname srsmetric@#1\endcsname\csname srsmetric@#1\endcsname"
            r"\else\texttt{\detokenize{??#1??}}\fi%"
        ),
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


def _compare_registry_metrics(
    old_metrics: Mapping[str, Any], new_metrics: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Computes value shifts, protocol/cohort/estimator rebindings, and new sign flips."""
    changed_metrics: list[dict[str, Any]] = []
    rebound_metrics: list[str] = []
    new_sign_flips: list[str] = []
    for mid, new_m in sorted(new_metrics.items()):
        old_m = old_metrics.get(mid)
        if old_m is None:
            continue
        old_bind = (
            old_m["protocol_id"],
            old_m["cohort_id"],
            old_m["higher_is_better"],
            old_m.get("primary_estimator", "scalar"),
        )
        new_bind = (
            new_m["protocol_id"],
            new_m["cohort_id"],
            new_m["higher_is_better"],
            new_m.get("primary_estimator", "scalar"),
        )
        if old_bind != new_bind:
            rebound_metrics.append(mid)
        delta = float(new_m["value"]) - float(old_m["value"])
        changed_fields = sorted(k for k in new_m if new_m[k] != old_m[k])
        if changed_fields:
            changed_metrics.append({
                "id": mid,
                "changed_fields": changed_fields,
                "old_formatted": old_m["formatted"],
                "old_pooled_mean": old_m["pooled_mean"],
                "new_pooled_mean": new_m["pooled_mean"],
                "old_macro_mean": old_m["macro_mean"],
                "new_macro_mean": new_m["macro_mean"],
                "new_formatted": new_m["formatted"],
                "raw_shift": delta,
                "old_protocol_id": old_m["protocol_id"],
                "new_protocol_id": new_m["protocol_id"],
                "old_estimator": old_m.get("primary_estimator", "scalar"),
                "new_estimator": new_m.get("primary_estimator", "scalar"),
            })
        old_flip = bool(old_m["decomposition"] and old_m["decomposition"]["pooled_vs_macro_sign_flip"])
        new_flip = bool(new_m["decomposition"] and new_m["decomposition"]["pooled_vs_macro_sign_flip"])
        if new_flip and not old_flip:
            new_sign_flips.append(mid)
    return changed_metrics, rebound_metrics, new_sign_flips


def _diff_protocols(
    old_protocols: Mapping[str, Any], new_protocols: Mapping[str, Any]
) -> list[str]:
    """Identifies added, removed, or modified protocol definitions between two snapshots."""
    all_pids = sorted(set(old_protocols.keys()) | set(new_protocols.keys()))
    return [
        pid
        for pid in all_pids
        if json.dumps(old_protocols.get(pid), sort_keys=True, allow_nan=False)
        != json.dumps(new_protocols.get(pid), sort_keys=True, allow_nan=False)
    ]


def _compare_registry_claims(
    old_claims_list: Sequence[Mapping[str, Any]],
    new_claims_list: Sequence[Mapping[str, Any]],
) -> tuple[list[str], list[str], list[str], list[dict[str, Any]], list[dict[str, Any]]]:
    """Computes added, removed, modified-definition/statement/exploratory, and truth-flipped claims."""
    old_claims = {str(c["id"]): c for c in old_claims_list}
    new_claims = {str(c["id"]): c for c in new_claims_list}
    added = sorted(set(new_claims) - set(old_claims))
    removed = sorted(set(old_claims) - set(new_claims))
    tracked_fields = (
        "metric_id",
        "predicate",
        "threshold",
        "exploratory_post_hoc",
        "independent_holdout_confirmed",
        "statement",
    )
    modified: list[str] = []
    mod_details: list[dict[str, Any]] = []
    for cid in sorted(set(old_claims) & set(new_claims)):
        oc, nc = old_claims[cid], new_claims[cid]
        changed_f = [k for k in tracked_fields if oc.get(k) != nc.get(k)]
        if changed_f:
            modified.append(cid)
            mod_details.append({"id": cid, "changed_fields": changed_f})
    flipped = [
        {
            "id": nc["id"],
            "metric_id": nc["metric_id"],
            "old_holds": old_claims[str(nc["id"])]["holds"],
            "new_holds": nc["holds"],
            "statement": nc["statement"],
        }
        for nc in new_claims_list
        if str(nc["id"]) in old_claims and old_claims[str(nc["id"])]["holds"] != nc["holds"]
    ]
    return added, removed, modified, mod_details, flipped


def diff_registries(
    old_payload: Mapping[str, Any], new_payload: Mapping[str, Any]
) -> dict[str, Any]:
    """Compares old vs. new registries and recommends Tier-1, Tier-2, or Tier-3 revision."""
    old_c, new_c = compile_registry(old_payload), compile_registry(new_payload)
    changed_metrics, rebound_metrics, new_sign_flips = _compare_registry_metrics(
        old_c["metrics"], new_c["metrics"]
    )
    old_mids, new_mids = set(old_c["metrics"]), set(new_c["metrics"])
    added_metrics, removed_metrics = sorted(new_mids - old_mids), sorted(old_mids - new_mids)
    modified_protocols = _diff_protocols(old_payload["protocols"], new_payload["protocols"])
    added_claims, removed_claims, modified_claims, mod_details, flipped_claims = (
        _compare_registry_claims(old_c["claims"], new_c["claims"])
    )
    genre_changed = old_c["paper_genre"] != new_c["paper_genre"]
    structural_change = bool(
        added_metrics or removed_metrics or added_claims or removed_claims
        or modified_claims or modified_protocols or rebound_metrics or genre_changed
    )
    same_sha = (
        old_c["provenance_git_sha"] == new_c["provenance_git_sha"]
        and old_c["provenance_git_sha"] != "unknown"
        and not changed_metrics
        and not structural_change
    )
    if (
        flipped_claims or removed_claims or modified_claims or removed_metrics
        or modified_protocols or rebound_metrics or genre_changed
        or new_sign_flips or not new_c["clean"]
    ):
        tier = "TIER_3_HOLISTIC_RECONSTRUCTION"
    elif added_metrics or added_claims:
        tier = "TIER_2_SECTION_REWRITE"
    else:
        tier = "TIER_1_NUMERIC_SYNC"
    return {
        "old_git_sha": old_c["provenance_git_sha"],
        "new_git_sha": new_c["provenance_git_sha"],
        "identical_stale_snapshot_warning": same_sha,
        "modified_protocols": modified_protocols,
        "rebound_metrics": rebound_metrics,
        "changed_metrics": changed_metrics,
        "added_metrics": added_metrics,
        "removed_metrics": removed_metrics,
        "added_claims": added_claims,
        "removed_claims": removed_claims,
        "modified_claims": modified_claims,
        "modified_claim_details": mod_details,
        "flipped_claims": flipped_claims,
        "newly_exposed_sign_reversals": new_sign_flips,
        "recommended_revision_tier": tier,
    }


def check_grim_mean(mean_str: str, sample_n: int, items: int = 1) -> dict[str, Any]:
    """Tests exact rational GRIM granularity reachability for an integer-sum mean."""
    if sample_n < 1 or items < 1:
        raise ValueError(f"sample_n and items must be >= 1, got sample_n={sample_n}, items={items}.")
    clean = mean_str.strip()
    dec = len(clean.split(".")[1]) if "." in clean else 0
    eff_n = sample_n * items
    if dec == 0 or eff_n > (10**dec):
        return {"applicable": False, "reachable": True, "decimals": dec, "sample_n": sample_n, "items": items}
    target = fractions.Fraction(clean)
    half_ulp = fractions.Fraction(1, 2 * (10**dec))
    prod = target * eff_n
    lo_sum = prod.numerator // prod.denominator
    reachable = any(
        abs(fractions.Fraction(cand_s, eff_n) - target) <= half_ulp
        for cand_s in (lo_sum, lo_sum + 1)
    )
    return {
        "applicable": True,
        "reachable": reachable,
        "decimals": dec,
        "sample_n": sample_n,
        "items": items,
        "nearest_integer_sums": [lo_sum, lo_sum + 1],
    }


def _betacf(a: float, b: float, x: float) -> float:
    """Evaluates continued fraction for regularized incomplete beta (Lentz method)."""
    tiny = 1e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 20000):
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
    """Computes regularized upper incomplete gamma Q(a, x) accurately across all df scales."""
    if x <= 0.0:
        return 1.0
    # Factor out exp(-x) x**a / Gamma(a). Near the mode, subtracting
    # O(a log a) logs loses digits. Use Stirling's log-Gamma correction
    # (next term < 3e-17 for a >= 32) and log1p around x/a = 1.
    if a >= 32.0 and abs(x - a) <= 0.5 * a:
        z = (x - a) / a
        inv = 1.0 / a
        correction = inv / 12 - inv**3 / 360 + inv**5 / 1260 - inv**7 / 1680
        log_prefactor = a * (math.log1p(z) - z) + 0.5 * math.log(a / math.tau) - correction
    else:
        log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(100000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        else:
            raise ValueError("Incomplete gamma series failed to converge.")
        return max(0.0, min(1.0, 1.0 - total * math.exp(log_prefactor)))
    tiny = 1e-30
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / max(b, tiny)
    h = d
    for i in range(1, 10000):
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
        if abs(delta - 1.0) < 1e-14:
            break
    else:
        raise ValueError("Incomplete gamma continued fraction failed to converge.")
    return max(0.0, min(1.0, math.exp(log_prefactor) * h))


def recompute_two_sided_p(
    stat_kind: str, stat_val: float, df1: float = 0.0, df2: float = 0.0
) -> float:
    """Recomputes exact two-sided p-value from `(z, t, r, f, chi2)` and degrees of freedom."""
    if not math.isfinite(stat_val) or not math.isfinite(df1) or not math.isfinite(df2):
        raise ValueError("Statistic and degrees of freedom must be finite numbers.")
    kind = stat_kind.lower()
    if kind == "z":
        return math.erfc(abs(stat_val) / math.sqrt(2.0))
    if kind == "t":
        if not df1 > 0.0:
            raise ValueError(f"t-test requires df1 > 0, got {df1}.")
        try:
            t2 = stat_val * stat_val
        except OverflowError:
            return 0.0
        if t2 == 0.0:
            return 1.0
        if not math.isfinite(t2):
            return 0.0
        if df1 > 50000.0:
            c = df1 - 0.5
            b = 48.0 * c * c
            z0 = math.sqrt(c * math.log1p(t2 / df1))
            z_corr = (
                z0
                + (z0**3 + 3.0 * z0) / b
                - (4.0 * z0**7 + 33.0 * z0**5 + 240.0 * z0**3 + 855.0 * z0)
                / (10.0 * b * b + 80.0 * b * z0**4 + 100.0 * b * z0**2)
            )
            return math.erfc(z_corr / math.sqrt(2.0))
        x = df1 / (df1 + t2)
        return _reg_inc_beta(0.5 * df1, 0.5, x)
    if kind == "r":
        if not (df1 > 0.0 and -1.0 <= stat_val <= 1.0):
            raise ValueError(f"r-test requires df > 0 and |r| <= 1, got df={df1}, r={stat_val}.")
        if abs(stat_val) >= 1.0 - 1e-15:
            return 0.0
        t_equiv = abs(stat_val) * math.sqrt(df1 / max(1.0 - stat_val * stat_val, 1e-30))
        return recompute_two_sided_p("t", t_equiv, df1, 0.0)
    if kind == "f":
        if not (df1 > 0.0 and df2 > 0.0 and stat_val >= 0.0):
            raise ValueError("F-test requires df1 > 0, df2 > 0, and F >= 0.")
        if stat_val == 0.0:
            return 1.0
        if min(df1, df2) > 5000.0:
            a1, a2 = 2.0 / (9.0 * df1), 2.0 / (9.0 * df2)
            cube = stat_val ** (1.0 / 3.0)
            z_p = ((1.0 - a2) * cube - (1.0 - a1)) / math.sqrt(a2 * cube * cube + a1)
            return max(0.0, min(1.0, 0.5 * math.erfc(z_p / math.sqrt(2.0))))
        try:
            x = df2 / (df2 + df1 * stat_val)
        except OverflowError:
            return 0.0
        return _reg_inc_beta(0.5 * df2, 0.5 * df1, x)
    if kind == "chi2":
        if not (df1 > 0.0 and stat_val >= 0.0):
            raise ValueError("chi2 test requires df1 > 0 and stat >= 0.")
        return _reg_upper_gamma(0.5 * df1, 0.5 * stat_val)
    raise ValueError(f"Unsupported stat_kind {stat_kind!r}.")


_STAT_TUPLE_RE = re.compile(
    r"(?:\b(t|F|r)\s*\(\s*([+-]?\d+(?:\.\d+)?)(?:\s*,\s*([+-]?\d+(?:\.\d+)?))?\s*\)|"
    r"(?:chi2|χ²)\s*\(\s*([+-]?\d+(?:\.\d+)?)(?:\s*,\s*[nN]\s*=\s*[\d,]+)?\s*\)|"
    r"\b(z)\b)"
    r"\s*=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[eE][+-]?\d+)?)\s*(?:[,;]\s*|\(\s*)p\s*(<=|>=|<|>|=|≤|≥)\s*"
    r"([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[eE][+-]?\d+)?)",
    flags=re.IGNORECASE,
)
_GRIM_INLINE_RE = re.compile(
    r"(?:\b(?:M|mean)\s*=\s*([+-]?\d+\.\d+)(?:\s*[,;]\s*(?:SD|sd|SE|se)\s*=\s*[+-]?\d+(?:\.\d+)?)?\s*[,;(]\s*[nN]\s*=\s*(\d+)\b|"
    r"\b[nN]\s*=\s*(\d+)\s*[,;]\s*(?:M|mean)\s*=\s*([+-]?\d+\.\d+)\b)"
)
_CONTINUOUS_UNIT_RE = re.compile(
    r"\b(?:continuous|loss|r2|rmse|mse|mae|ndcg|auc|auroc|latency|reaction\s+time|time|seconds?|secs?|ms|"
    r"minutes?|hours?|meters?|grams?|mg|ml|mm|cm|kg|hz|khz|db|bits|nats|fold|folds|concentration|"
    r"voltage|temperature|visual\s+analog(?:\s+scale)?|vas|percentage|percent)\b|%",
    flags=re.IGNORECASE,
)
_INTEGER_SCALE_HINT_RE = re.compile(
    r"\b(?:likert|item|items|count|counts|integer|discrete|ordinal|rating|ratings|survey|questionnaire)\b",
    flags=re.IGNORECASE,
)
_MULTI_ITEM_SCALE_RE = re.compile(r"\b(\d+)\s*[- ]\s*items?\b", flags=re.IGNORECASE)


def _normalize_stat_prose(text: str, *, is_tex: bool | None = None) -> str:
    """Normalizes LaTeX math wrappers, operators, thousands-separated single dfs, and TeX comments."""
    tex_mode = bool(_LATEX_PROSE_HINT_RE.search(text)) if is_tex is None else is_tex
    if tex_mode:
        url_re = re.compile(r"\\(?:url|href)\{[^{}]*\}")
        out_lines: list[str] = []
        for ln in text.splitlines():
            stash: list[str] = []
            masked = url_re.sub(lambda m, b=stash: (b.append(m.group(0)) or f"@@U{len(b)-1}@@"), ln)
            stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
            for idx_u, orig_u in enumerate(stash):
                stripped = stripped.replace(f"@@U{idx_u}@@", orig_u)
            out_lines.append(stripped)
        no_comments = "\n".join(out_lines)
    else:
        no_comments = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
    norm = re.sub(r"\\(?:[,;:! ]|q?quad\b)|~", " ", no_comments.replace("$", " "))
    for _ in range(2):
        norm = re.sub(r"\\(?:text|mathrm|textit|textbf|emph|mathit|mathbf)\{([^{}]*)\}", r"\1", norm)
    norm = re.sub(r"\b([tr])\s*_\s*\{\s*(\d{1,3}(?:,\d{3})+)\s*\}", lambda m: f"{m.group(1)}({m.group(2).replace(',', '')})", norm)
    norm = re.sub(r"\b([tr])\s*\(\s*(\d{1,3}(?:,\d{3})+)\s*\)", lambda m: f"{m.group(1)}({m.group(2).replace(',', '')})", norm)
    norm = re.sub(r"\\chi\s*\^\s*\{?\s*2\s*\}?\s*_\s*\{?\s*(\d+(?:\.\d+)?)\s*\}?", r"chi2(\1)", norm)
    norm = re.sub(r"\\chi\s*\^\s*\{?\s*2\s*\}?", "chi2", norm)
    norm = re.sub(r"\bchi2\s*_\s*\{?\s*(\d+(?:\.\d+)?)\s*\}?", r"chi2(\1)", norm)
    norm = re.sub(r"\b([tFr])\s*_\s*\{\s*([0-9.,\s]+)\s*\}", r"\1(\2)", norm)
    norm = re.sub(r"\b([tr])\s*_\s*(\d+)\b", r"\1(\2)", norm)
    norm = re.sub(r"\\(?:leq|le)\b", "≤", norm)
    norm = re.sub(r"\\(?:geq|ge)\b", "≥", norm)
    norm = re.sub(
        r"(\d+(?:\.\d+)?)\s*(?:\\times|×)\s*10\s*\^\s*\{?\s*([+-]?\d+)\s*\}?",
        r"\1e\2",
        norm,
    )
    norm = re.sub(r"(?<![0-9.])10\s*\^\s*\{?\s*([+-]?\d+)\s*\}?", r"1e\1", norm)
    return norm.replace("\u2212", "-")


def _half_ulp_for_p_string(rep_str: str) -> float:
    """Computes exact half-last-place rounding tolerance (0.0 for integer `0`/`1`)."""
    s = rep_str.strip().lower().lstrip("+-")
    if "e" in s:
        mant, exp_s = s.split("e", 1)
        m_dec = len(mant.split(".")[1]) if "." in mant else 0
        return 0.5 * (10.0 ** (int(exp_s) - m_dec))
    if "." not in s:
        return 0.0
    dec = len(s.split(".")[1])
    return 0.5 * (10.0 ** (-dec))


def _stat_rounding_p_bounds(
    kind: str, val_s: str, stat_val: float, df1: float, df2: float
) -> tuple[float, float, float]:
    """Computes `(true_p, p_min, p_max)` accounting for Nuijten decimal rounding of `val_s`."""
    true_p = recompute_two_sided_p(kind, stat_val, df1, df2)
    clean_v = val_s.strip().lstrip("+-")
    if "." not in clean_v:
        return true_p, true_p, true_p
    half_stat = _half_ulp_for_p_string(clean_v)
    mag = abs(stat_val)
    lo_mag = max(0.0, mag - half_stat)
    hi_mag = min(1.0, mag + half_stat) if kind == "r" else (mag + half_stat)
    p_at_lo = recompute_two_sided_p(kind, lo_mag, df1, df2)
    p_at_hi = recompute_two_sided_p(kind, hi_mag, df1, df2)
    return true_p, min(true_p, p_at_lo, p_at_hi), max(true_p, p_at_lo, p_at_hi)


def _eval_reported_p_match(
    op: str, rep_p: float, rep_str: str, true_p: float, p_min: float, p_max: float
) -> tuple[bool, bool]:
    """Checks `(consistent, decision_flip_at_0_05)` using Nuijten p-envelope without inequality slack."""
    half_ulp = _half_ulp_for_p_string(rep_str)
    rel_eps = 1e-14 * max(abs(rep_p), abs(true_p))
    if op == "<":
        consistent = (true_p < 1.0 - 1e-12) if rep_p >= 1.0 else (p_min < rep_p)
        rep_sig = rep_p <= 0.05 + 1e-12
    elif op in {"<=", "≤"}:
        consistent = p_min <= rep_p + rel_eps
        rep_sig = rep_p <= 0.05 + 1e-12
    elif op == ">":
        consistent = p_max > rep_p
        rep_sig = False
    elif op in {">=", "≥"}:
        consistent = p_max >= rep_p - rel_eps
        rep_sig = False
    else:
        consistent = (
            rep_p > 0.0 or true_p <= half_ulp + rel_eps
        ) and (p_min <= rep_p + half_ulp + rel_eps) and (p_max >= rep_p - half_ulp - rel_eps)
        if rep_p == 0.0 and half_ulp == 0.0:
            consistent = true_p == 0.0
        rep_sig = rep_p < 0.05
    true_sig = (p_min < 0.05) if rep_sig else (p_max < 0.05)
    decision_error = rep_sig != true_sig
    return consistent, (not consistent) and decision_error


def _scan_inline_grim_issues(clean: str) -> list[dict[str, Any]]:
    """Scans normalized prose for impossible integer-mean `(M = ..., N = ...)` pairs."""
    grim_issues: list[dict[str, Any]] = []
    for gm in _GRIM_INLINE_RE.finditer(clean):
        mean_s = gm.group(1) or gm.group(4)
        n_val = int(gm.group(2) or gm.group(3))
        if n_val < 1:
            grim_issues.append({
                "code": "GRIM_INVALID_SAMPLE_SIZE",
                "expr": gm.group(0),
                "mean": mean_s,
                "sample_n": n_val,
            })
            continue
        ctx = clean[max(0, gm.start() - 65) : min(len(clean), gm.end() + 50)]
        if _CONTINUOUS_UNIT_RE.search(ctx) and not _INTEGER_SCALE_HINT_RE.search(ctx):
            continue
        item_m = _MULTI_ITEM_SCALE_RE.search(ctx)
        n_items = int(item_m.group(1)) if item_m and int(item_m.group(1)) >= 1 else 1
        grep = check_grim_mean(mean_s, n_val, items=n_items)
        if grep["applicable"] and not grep["reachable"]:
            grim_issues.append({
                "code": "GRIM_GRANULARITY_IMPOSSIBLE",
                "expr": gm.group(0),
                "mean": mean_s,
                "sample_n": n_val,
                "nearest_integer_sums": grep["nearest_integer_sums"],
            })
    return grim_issues


def audit_statistical_prose(
    text: str, *, check_grim: bool = False, is_tex: bool | None = None
) -> dict[str, Any]:
    """Scans manuscript text for `(t, z, r, F, chi2, df, p)` mismatches and optional GRIM errors."""
    clean = _normalize_stat_prose(text, is_tex=is_tex)
    checked: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for m in _STAT_TUPLE_RE.finditer(clean):
        tf_kind, df1_s, df2_s, chi_df_s, _, val_s, op, p_s = m.groups()
        expr = re.sub(r"\s+", " ", m.group(0)).strip()
        low_tf = tf_kind.lower() if tf_kind else ""
        if low_tf == "f" and not df2_s:
            issues.append({"code": "STATCHECK_MALFORMED_DF", "expr": expr, "message": "F requires two dfs `F(df1, df2)`."})
            continue
        if low_tf in {"t", "r"} and df2_s:
            issues.append({"code": "STATCHECK_MALFORMED_DF", "expr": expr, "message": f"{low_tf} expects one df `{low_tf}(df)`."})
            continue
        try:
            stat_val, rep_p = float(val_s), float(p_s)
        except (OverflowError, ValueError) as exc:
            issues.append({"code": "STATCHECK_INVALID_PARAMETERS", "expr": expr, "message": str(exc)})
            continue
        if not (math.isfinite(stat_val) and math.isfinite(rep_p)):
            issues.append({"code": "STATCHECK_INVALID_PARAMETERS", "expr": expr, "message": "Non-finite statistic or p-value."})
            continue
        invalid_ineq_p = (op == "<" and not 0.0 < rep_p <= 1.0) or (
            op == ">" and not 0.0 <= rep_p < 1.0
        )
        if not 0.0 <= rep_p <= 1.0 or invalid_ineq_p:
            issues.append({"code": "STATCHECK_INVALID_P_RANGE", "expr": expr, "reported_p": rep_p})
            continue
        kind, df1, df2 = _resolve_tuple_kind_and_dfs(low_tf, df1_s, df2_s, chi_df_s)
        try:
            true_p, p_min, p_max = _stat_rounding_p_bounds(kind, val_s, stat_val, df1, df2)
        except (OverflowError, ValueError) as exc:
            issues.append({"code": "STATCHECK_INVALID_PARAMETERS", "expr": expr, "message": str(exc)})
            continue
        consistent, dec_err = _eval_reported_p_match(op, rep_p, p_s, true_p, p_min, p_max)
        fmt_p = float(f"{true_p:.8g}") if true_p < 1e-4 else round(true_p, 8)
        rec = {
            "expr": expr,
            "kind": kind,
            "reported_p": rep_p,
            "recomputed_p": fmt_p,
            "consistent": consistent,
            "decision_error_0_05": dec_err,
        }
        checked.append(rec)
        if not consistent or dec_err:
            issues.append({"code": "STATCHECK_DECISION_ERROR" if dec_err else "STATCHECK_P_MISMATCH", **rec})

    if check_grim:
        issues.extend(_scan_inline_grim_issues(clean))
    return {
        "clean": len(issues) == 0,
        "checked_count": len(checked),
        "zero_tuples_detected": len(checked) == 0,
        "issues": issues,
        "records": checked,
    }


def _resolve_tuple_kind_and_dfs(
    low_tf: str, df1_s: str | None, df2_s: str | None, chi_df_s: str | None
) -> tuple[str, float, float]:
    """Extracts `(kind, df1, df2)` from regex capture groups."""
    if low_tf == "f":
        return "f", float(df1_s or 0.0), float(df2_s or 0.0)
    if low_tf in {"t", "r"}:
        return low_tf, float(df1_s or 0.0), 0.0
    if chi_df_s:
        return "chi2", float(chi_df_s), 0.0
    return "z", 0.0, 0.0


_STARTER_TEMPLATE: Mapping[str, Any] = {
    "paper_genre": "prescriptive_method",
    "preregistered_candidate_id": "idea_1_spectral_gating",
    "preregistered_metric_ids": ["nsd_v4_delta_r2"],
    "evaluated_baselines": ["RidgeCV", "PCA-4096 linear encoding"],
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
            "aggregation": "equal-subject macro mean vs SST-weighted pooled delta R2",
            "seeds_n": 5,
            "uncertainty": "paired subject bootstrap 95% CI",
            "source_artifact": "results/nsd_v4_encoding_summary.json",
        }
    },
    "metrics": [
        {
            "id": "nsd_v4_delta_r2",
            "protocol_id": "P1",
            "digits": 4,
            "primary_benchmark": True,
            "primary_estimator": "macro",
            "uniform_random_floor": 0.0,
            "zero_param_prior_floor": 0.0,
            "holm_p_vs_floor": 0.0012,
            "unit_deltas": [0.024, 0.019, 0.015, 0.021, 0.011, 0.018, 0.016, 0.020],
            "unit_weights": [248.5, 251.2, 236.0, 249.8, 188.4, 252.1, 186.9, 247.3],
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


# Synthetic registry paired with scientific-ideation's first starter candidate.
_KV_TEMPLATE: Mapping[str, Any] = {
    "paper_genre": "prescriptive_method",
    "preregistered_candidate_id": "idea_1_mechanism",
    "preregistered_metric_ids": ["ruler_2hop_recall_gain_pp"],
    "evaluated_baselines": ["SnapKV", "H2O", "INT4 KV quantization"],
    "provenance": {
        "git_sha": "a1b2c3d",
        "source_script": "scripts/eval_ruler32k.py"
    },
    "protocols": {
        "P1": {
            "dataset": "RULER-32k",
            "cohort_id": "llama3_8b_ruler200",
            "mask": "200 synthetic needle and RULER 2-hop probes at 20% KV byte budget",
            "feature_rank": 32,
            "split": "official held-out evaluation seeds",
            "aggregation": "macro mean across 5 evaluation seeds (percentage points)",
            "seeds_n": 5,
            "uncertainty": "paired bootstrap 95% CI",
            "source_artifact": "results/ruler32k_kv_sketch_p1.json"
        }
    },
    "metrics": [
        {
            "id": "ruler_2hop_recall_gain_pp",
            "protocol_id": "P1",
            "digits": 2,
            "primary_benchmark": True,
            "primary_estimator": "macro",
            "uniform_random_floor": 0.0,
            "zero_param_prior_floor": 1.2,
            "holm_p_vs_floor": 0.004,
            "unit_deltas": [7.4, 8.1, 6.9, 7.8, 7.3],
            "ci95_lo": 6.98,
            "ci95_hi": 7.98
        }
    ],
    "claims": [
        {
            "id": "C_ruler",
            "metric_id": "ruler_2hop_recall_gain_pp",
            "statement": "The rank-32 SVD oracle improves RULER-32k 2-hop recall by >5 pp over INT4 KV.",
            "predicate": "ci95_lo_gt_threshold",
            "threshold": 5.0
        }
    ]
}


def _select_prereg_candidate(
    ideas_payload: Mapping[str, Any],
    registry_payload: Mapping[str, Any],
    candidate_id: str | None,
) -> Mapping[str, Any]:
    """Selects and validates a unique Stage-0 pre-registered candidate card."""
    if not isinstance(ideas_payload, Mapping):
        _fail_registry("Pre-registration ideas payload must be a JSON object.")
    if not isinstance(registry_payload, Mapping):
        _fail_registry("Registry root must be a JSON object.")
    raw_cands = ideas_payload.get("candidates")
    cands = [c for c in (raw_cands or []) if isinstance(c, Mapping)] if isinstance(raw_cands, list) else []
    if not cands:
        raise ValueError("Pre-registration ideas payload contains zero valid candidates.")

    seen_ids: set[str] = set()
    for idx, c in enumerate(cands):
        cid = str(c.get("id") or "").strip() if isinstance(c.get("id"), str) else ""
        if not cid:
            raise ValueError(f"Stage-0 candidate at index {idx} lacks a non-empty string `id`.")
        if cid in seen_ids:
            raise ValueError(f"Stage-0 ideas specification contains duplicate candidate id {cid!r}.")
        seen_ids.add(cid)

    prereg_meta = registry_payload.get("preregistration")
    reg_cid = (
        registry_payload.get("preregistered_candidate_id")
        or (prereg_meta.get("candidate_id") if isinstance(prereg_meta, Mapping) else None)
    )
    target_id = str(candidate_id or reg_cid or "").strip()
    if not target_id:
        if len(cands) == 1:
            selected = cands[0]
        else:
            raise ValueError(
                "Multiple Stage-0 candidates exist; pass `--candidate-id` or set `preregistered_candidate_id`."
            )
    else:
        matches = [c for c in cands if str(c.get("id") or "").strip() == target_id]
        if not matches:
            raise ValueError(f"Candidate id {target_id!r} not found in Stage-0 ideas specification.")
        selected = matches[0]

    arch = str(selected.get("archetype") or "").strip()
    if arch not in _VALID_IDEA_ARCHETYPES:
        raise ValueError(
            f"Candidate {selected.get('id')!r} has invalid archetype {arch!r}; "
            f"allowed: {sorted(_VALID_IDEA_ARCHETYPES)}."
        )
    return selected


def _extract_study_domain_tokens(text_blob: str) -> set[str]:
    """Extracts domain-identifying technical tokens for Stage-0 <-> Stage-3 study matching."""
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{2,}", text_blob.lower())
        if tok not in _DOMAIN_STOPWORDS and not tok.isdigit()
    }


def _check_prereg_domain_overlap(
    ideas_payload: Mapping[str, Any],
    cand: Mapping[str, Any],
    registry_payload: Mapping[str, Any],
    compiled: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Blocks cross-study mismatches where Stage-0 and Stage-3 share zero domain/dataset tokens."""
    crucial = cand.get("crucial_experiment") if isinstance(cand.get("crucial_experiment"), Mapping) else {}
    s0_blob = " ".join(
        str(x or "")
        for x in (
            ideas_payload.get("topic"),
            cand.get("title"),
            cand.get("c_abt"),
            cand.get("proposed_operator"),
            crucial.get("setup"),
            crucial.get("metric"),
        )
    )
    s3_parts: list[str] = []
    for pmeta in (registry_payload.get("protocols") or {}).values():
        if isinstance(pmeta, Mapping):
            s3_parts.extend(
                str(pmeta.get(k) or "")
                for k in ("dataset", "cohort_id", "mask", "split", "split_or_holdout", "source_artifact")
            )
    for mid, mrec in compiled["metrics"].items():
        s3_parts.append(mid.replace("_", " "))
        s3_parts.append(str(mrec.get("math_formula") or ""))
    for cl in compiled["claims"]:
        s3_parts.append(str(cl.get("statement") or ""))
    s0_toks = _extract_study_domain_tokens(s0_blob)
    s3_toks = _extract_study_domain_tokens(" ".join(s3_parts))
    if s0_toks and s3_toks and not (s0_toks & s3_toks):
        return [{
            "code": "PREREG_STUDY_DOMAIN_MISMATCH",
            "blocking": True,
            "message": (
                "Stage-0 pre-registration and Stage-3 metrics registry share zero study/dataset/endpoint "
                "tokens; verify you paired the matching study artifacts."
            ),
        }]
    return []


def _evaluate_structured_kill_criteria(
    crucial: Mapping[str, Any], compiled: Mapping[str, Any]
) -> tuple[str, str]:
    """Returns the kill decision and how the structured predicate was verified."""
    kc = crucial.get("kill_criteria")
    if not isinstance(kc, Mapping):
        return "UNVERIFIABLE", "floor_gate_only_narrative_kill_unverified"
    mid = kc.get("metric_id")
    if not isinstance(mid, str) or mid.strip() not in compiled["metrics"]:
        return "UNVERIFIABLE", "structured_predicate_metric_missing"
    val = compiled["metrics"][mid.strip()]["value"]
    op = str(kc.get("operator") or "").strip()
    try:
        thr = _require_finite_float(kc.get("threshold"), "kill_criteria.threshold")
    except ValueError:
        return "UNVERIFIABLE", "structured_predicate_invalid_threshold"
    op_map = {
        "<": val < thr,
        "<=": val <= thr,
        ">": val > thr,
        ">=": val >= thr,
        "==": abs(val - thr) <= 1e-12,
    }
    if op not in op_map:
        return "UNVERIFIABLE", "structured_predicate_invalid_operator"
    return ("TRIGGERED" if op_map[op] else "NOT_TRIGGERED"), "structured_predicate_verified"


def _primary_floor_failed(compiled: Mapping[str, Any]) -> bool:
    """Checks independent benchmark failures separately from the Stage-0 predicate."""
    kill_codes = {
        "GENRE_MELTDOWN_TO_DIAGNOSTIC",
        "INSUFFICIENT_FLOOR_SEPARATION",
        "NULL_HELDOUT_DYNAMICAL_ENDPOINT",
        "ADVERSE_HELDOUT_DYNAMICAL_ENDPOINT",
    }
    return any(
        w.get("code") in kill_codes
        and bool(compiled["metrics"].get(str(w.get("target") or ""), {}).get("primary_benchmark"))
        for w in compiled.get("warnings", [])
    )


def _audit_prereg_genre_and_kill(
    cand: Mapping[str, Any],
    registry_payload: Mapping[str, Any],
    compiled: Mapping[str, Any],
) -> tuple[str, str, str, list[dict[str, Any]]]:
    """Reconciles Stage-0 archetype and primary kill criteria against Stage-3 genre and floors."""
    arch = str(cand.get("archetype") or "").strip()
    ms_genre = str(compiled["paper_genre"])
    prereg_meta = registry_payload.get("preregistration")
    pivot_note = str(
        registry_payload.get("pivot_rationale")
        or (prereg_meta.get("pivot_rationale") if isinstance(prereg_meta, Mapping) else "")
        or ""
    ).strip()
    findings: list[dict[str, Any]] = []
    status = "ALIGNED"
    crucial = cand.get("crucial_experiment") if isinstance(cand.get("crucial_experiment"), Mapping) else {}
    decision, kc_mode = _evaluate_structured_kill_criteria(crucial, compiled)
    kill_triggered = _primary_floor_failed(compiled) or decision == "TRIGGERED"

    if arch in _PRESCRIPTIVE_ARCHETYPES and ms_genre == "prescriptive_method" and kill_triggered:
        status = "KILL_TRIGGERED_UNPIVOTED"
        findings.append({
            "code": "PREREG_KILL_CONDITION_TRIGGERED",
            "blocking": True,
            "message": (
                "Stage-0 prescriptive candidate triggered primary floor/kill threshold; "
                "execute pre-registered `cloud_pivot_plan` and pause for author sign-off."
            ),
        })
    elif arch in _PRESCRIPTIVE_ARCHETYPES and ms_genre in {"diagnostic_refutation", "benchmark_audit"}:
        if len(pivot_note) >= 15:
            status = "CLOUD_PIVOT_EXECUTED"
        else:
            status = "UNDECLARED_PIVOT"
            findings.append({
                "code": "UNDECLARED_GENRE_PIVOT",
                "blocking": True,
                "message": (
                    f"Manuscript pivoted from Stage-0 `{arch}` to `{ms_genre}` without recording "
                    "`pivot_rationale` (>=15 chars) for author sign-off."
                ),
            })
    elif arch in (_DIAGNOSTIC_ARCHETYPES | {"benchmark_audit"}) and ms_genre == "prescriptive_method":
        status = "POST_HOC_ESCALATION"
        findings.append({
            "code": "PREREG_HYPOTHESIS_CONTRADICTION",
            "blocking": True,
            "message": f"Stage-0 pre-registered `{arch}`, yet Stage-3 escalated post-hoc to `prescriptive_method`.",
        })
    if decision == "UNVERIFIABLE":
        status = "UNVERIFIABLE_KILL_CRITERIA"
        missing = kc_mode == "structured_predicate_metric_missing"
        findings.append({
            "code": "PREREG_KILL_METRIC_MISSING" if missing else "PREREG_KILL_CRITERIA_UNVERIFIABLE",
            "target": str(crucial["kill_criteria"].get("metric_id") or "") if missing else "kill_criteria",
            "blocking": True,
            "message": (
                f"Cannot verify the Stage-0 kill rule ({kc_mode}). Supply a registered metric ID, "
                "a supported comparison operator and a finite threshold."
            ),
        })
    return status, decision, kc_mode, findings


def _parse_baseline_clause_groups(base_spec: str) -> list[list[str]]:
    """Splits `compute_matched_baseline` into conjoined baseline groups of slash-alternative tokens."""
    groups: list[list[str]] = []
    for clause in re.split(r"\band\b|[,;]", base_spec.lower()):
        alts: list[str] = []
        for tok in re.findall(r"[a-z0-9][a-z0-9_-]{1,}", clause):
            if tok not in _BASELINE_STOPWORDS and not tok.isdigit():
                alts.append(tok)
        if alts:
            groups.append(sorted(set(alts)))
    return groups


def _audit_post_hoc_primary_metrics(
    registry_payload: Mapping[str, Any], compiled: Mapping[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Checks `preregistered_metric_ids` and summarizes exploratory post-hoc claims."""
    findings: list[dict[str, Any]] = []
    post_hoc = [
        {"claim_id": c["id"], "metric_id": c["metric_id"], "confirmed": not c["harking_unconfirmed_warning"]}
        for c in compiled["claims"]
        if c["exploratory_post_hoc"]
    ]
    raw_pre_m = registry_payload.get("preregistered_metric_ids")
    if raw_pre_m is not None and (isinstance(raw_pre_m, (str, bytes)) or not isinstance(raw_pre_m, Sequence)):
        _fail_registry("`preregistered_metric_ids` must be a JSON list of metric ID strings.")
    justif = str(registry_payload.get("post_hoc_justification") or "").strip()
    if isinstance(raw_pre_m, Sequence):
        allowed_m = {str(x).strip() for x in raw_pre_m if str(x).strip()}
        extra_prim = sorted(
            mid for mid, mrec in compiled["metrics"].items() if mrec["primary_benchmark"] and mid not in allowed_m
        )
        if extra_prim and len(justif) < 15:
            findings.append({
                "code": "UNDECLARED_POST_HOC_ADDITION",
                "blocking": True,
                "added_primary_metrics": extra_prim,
                "message": (
                    f"Primary benchmark metrics {extra_prim} were not in `preregistered_metric_ids` "
                    "and lack `post_hoc_justification` (>=15 chars)."
                ),
            })
    return findings, post_hoc


def _audit_prereg_baselines_and_metrics(
    cand: Mapping[str, Any],
    registry_payload: Mapping[str, Any],
    compiled: Mapping[str, Any],
    tex_text: str | None,
    *,
    tex_is_latex: bool | None,
    reconciliation_status: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Verifies every conjoined compute-matched baseline group and checks post-hoc primary metrics."""
    findings: list[dict[str, Any]] = []
    base_spec = str(cand.get("compute_matched_baseline") or "")
    clause_groups = _parse_baseline_clause_groups(base_spec)
    eval_bases = registry_payload.get("evaluated_baselines")
    if eval_bases is not None and (
        isinstance(eval_bases, (str, bytes)) or not isinstance(eval_bases, Sequence)
    ):
        _fail_registry("`evaluated_baselines` must be a JSON list of baseline names.")
    clean_tex = _strip_prose_comments(tex_text, is_tex=tex_is_latex) if tex_text else ""
    has_eval_list = isinstance(eval_bases, Sequence) and len(eval_bases) > 0
    has_evidence = has_eval_list or bool(clean_tex.strip())

    if clause_groups and reconciliation_status != "CLOUD_PIVOT_EXECUTED":
        if not has_evidence:
            findings.append({
                "code": "MISSING_BASELINE_EVIDENCE",
                "blocking": True,
                "message": (
                    "Cannot verify pre-registered `compute_matched_baseline`: provide non-empty "
                    "`evaluated_baselines` in `metrics_registry.json` or pass `--tex`."
                ),
            })
        else:
            haystack = " ".join([" ".join(str(x) for x in (eval_bases or ())), clean_tex]).lower()
            missing_groups = [
                grp
                for grp in clause_groups
                if not any(re.search(rf"(?<![a-z0-9]){re.escape(tok)}(?![a-z0-9])", haystack) for tok in grp)
            ]
            if missing_groups:
                findings.append({
                    "code": "DROPPED_COMPUTE_MATCHED_BASELINE",
                    "blocking": True,
                    "missing_baseline_groups": missing_groups,
                    "message": (
                        f"Pre-registered compute-matched baseline group(s) {missing_groups} from "
                        f"{base_spec!r} are absent from `evaluated_baselines`/manuscript."
                    ),
                })

    ph_findings, post_hoc = _audit_post_hoc_primary_metrics(registry_payload, compiled)
    return findings + ph_findings, post_hoc


def reconcile_preregistration(
    ideas_payload: Mapping[str, Any],
    registry_payload: Mapping[str, Any],
    *,
    candidate_id: str | None = None,
    tex_text: str | None = None,
    tex_is_latex: bool | None = None,
) -> dict[str, Any]:
    """Reconciles Stage-0 pre-registered candidate hypotheses/baselines against Stage-3 metrics."""
    cand = _select_prereg_candidate(ideas_payload, registry_payload, candidate_id)
    compiled = compile_registry(registry_payload, tex_text=tex_text, tex_is_latex=tex_is_latex)
    domain_findings = _check_prereg_domain_overlap(ideas_payload, cand, registry_payload, compiled)
    status, decision, kc_mode, genre_findings = _audit_prereg_genre_and_kill(cand, registry_payload, compiled)
    base_findings, post_hoc = _audit_prereg_baselines_and_metrics(
        cand,
        registry_payload,
        compiled,
        tex_text,
        tex_is_latex=tex_is_latex,
        reconciliation_status=status,
    )
    drift_findings = domain_findings + genre_findings + base_findings
    has_blocking_drift = any(bool(f.get("blocking")) for f in drift_findings)
    if domain_findings:
        status = "DOMAIN_MISMATCH"
    elif has_blocking_drift and status == "ALIGNED":
        status = "DRIFT_BLOCKED"
    elif not compiled["clean"] and status == "ALIGNED":
        status = "REGISTRY_GATE_FAILED"
    crucial = cand.get("crucial_experiment") if isinstance(cand.get("crucial_experiment"), Mapping) else {}
    return {
        "clean": compiled["clean"] and not has_blocking_drift,
        "registry_clean": compiled["clean"],
        "requires_author_signoff": has_blocking_drift or status == "CLOUD_PIVOT_EXECUTED",
        "reconciliation_status": status,
        "kill_status": decision,
        "kill_verification_mode": kc_mode,
        "selected_candidate_id": str(cand.get("id") or "").strip(),
        "preregistered_archetype": str(cand.get("archetype") or "").strip(),
        "manuscript_genre": compiled["paper_genre"],
        "kill_condition": str(crucial.get("kill_condition") or ""),
        "cloud_pivot_plan": str(cand.get("cloud_pivot_plan") or ""),
        "drift_findings": drift_findings,
        "post_hoc_additions": post_hoc,
    }


def build_parser() -> argparse.ArgumentParser:
    """Constructs the CLI argument parser for compile_manuscript_metrics."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-template", help="Write starter metrics_registry.json")
    p_init.add_argument("--domain", choices=("nsd", "kv"), default="nsd", help="Use kv for the Stage-0 starter")
    p_init.add_argument("output_json", type=pathlib.Path, help="Output JSON path")
    p_init.add_argument("--force", "-f", action="store_true", help="Allow overwriting an existing file")

    p_comp = sub.add_parser("compile", help="Validate registry and emit LaTeX macros")
    p_comp.add_argument("registry_json", type=pathlib.Path, help="Input registry JSON")
    p_comp.add_argument("--tex", type=pathlib.Path, default=None, help="Optional .tex file or dir for construct-naming check")
    p_comp.add_argument("--tex-macros", type=pathlib.Path, default=None, help="Output .tex macro file")
    p_comp.add_argument("--report", "--output", "-o", dest="report", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_comp.add_argument("--strict", action="store_true", help="Exit 1 if any claim or blocking gate fails")

    p_diff = sub.add_parser("diff", help="Diff old vs. new registry for flipped claims")
    p_diff.add_argument("old_json", type=pathlib.Path, help="Previous registry JSON")
    p_diff.add_argument("new_json", type=pathlib.Path, help="Updated registry JSON")
    p_diff.add_argument("--report", "--output", "-o", dest="report", type=pathlib.Path, default=None, help="Optional diff JSON path")
    p_diff.add_argument("--strict", action="store_true", help="Exit 1 if Tier-3 rewrite is triggered")

    p_stat = sub.add_parser("statcheck", help="Recompute inline (t, z, r, F, chi2) p-values in .tex/.md")
    p_stat.add_argument("manuscript_path", type=pathlib.Path, help="Input .tex/.md file or directory")
    p_stat.add_argument("--check-grim", action="store_true", help="Also run GRIM integer-granularity check on inline (M, N) pairs")
    p_stat.add_argument("--report", "--output", "-o", dest="report", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_stat.add_argument("--strict", action="store_true", help="Exit 1 for mismatches or zero checked tuples")
    p_stat.add_argument("--allow-empty", action="store_true", help="Allow zero checked tuples in strict mode")

    p_pre = sub.add_parser("check-prereg", help="Reconcile Stage-0 ideas_spec.json against Stage-3 metrics_registry.json")
    p_pre.add_argument("ideas_json", type=pathlib.Path, help="Stage-0 ideas_spec.json path")
    p_pre.add_argument("registry_json", type=pathlib.Path, help="Stage-3 metrics_registry.json path")
    p_pre.add_argument("--candidate-id", default=None, help="Target candidate id when ideas_json has >=2 candidates")
    p_pre.add_argument("--tex", type=pathlib.Path, default=None, help="Optional manuscript .tex/.md file or dir")
    p_pre.add_argument("--report", "--output", "-o", dest="report", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_pre.add_argument("--ack-author-signoff", action="store_true", help="Confirm author approval for a documented pivot")
    p_pre.add_argument("--strict", action="store_true", help="Exit 1 if any pre-registration drift or registry gate fails")
    return parser


def _write_json(path: pathlib.Path, data: Mapping[str, Any]) -> None:
    """Writes RFC-8259 strict finite JSON safely, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False, allow_nan=False)
        fh.write("\n")


def _emit_report(report_path: pathlib.Path | None, data: Mapping[str, Any]) -> None:
    """Writes report JSON to `report_path` or stdout using strict finite serialization."""
    if report_path is not None:
        _write_json(report_path, data)
    else:
        sys.stdout.write(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def _load_tex_target(tex_path: pathlib.Path | None) -> tuple[str | None, bool | None]:
    """Loads a single `.tex`/`.md` file or `.tex` directory (falling back to `.md` only if zero `.tex`)."""
    if tex_path is None:
        return None, None
    if not tex_path.exists():
        raise FileNotFoundError(f"Manuscript path does not exist: {tex_path}")
    if tex_path.is_file():
        is_tex = tex_path.suffix.lower() in {".tex", ".sty", ".cls"}
        return tex_path.read_text(encoding="utf-8", errors="ignore"), is_tex
    tex_files = sorted(tex_path.rglob("*.tex"))
    if tex_files:
        return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in tex_files), True
    md_files = [
        p
        for p in sorted(tex_path.rglob("*.md"))
        if p.name.lower() not in {"readme.md", "todo.md", "notes.md", "changelog.md"}
    ]
    if not md_files:
        raise FileNotFoundError(f"No .tex or .md manuscript files found in: {tex_path}")
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in md_files), False


def _run_check_prereg_cli(args: argparse.Namespace) -> int:
    """Executes the `check-prereg` CLI subcommand."""
    if not args.ideas_json.is_file():
        raise FileNotFoundError(f"Ideas JSON not found: {args.ideas_json}")
    if not args.registry_json.is_file():
        raise FileNotFoundError(f"Registry JSON not found: {args.registry_json}")
    with args.ideas_json.open("r", encoding="utf-8") as fh_i:
        ideas_p = json.load(fh_i)
    with args.registry_json.open("r", encoding="utf-8") as fh_r:
        reg_p = json.load(fh_r)
    ms_txt, ms_is_tex = _load_tex_target(args.tex)
    prep = reconcile_preregistration(
        ideas_p,
        reg_p,
        candidate_id=args.candidate_id,
        tex_text=ms_txt,
        tex_is_latex=ms_is_tex,
    )
    prep["author_signoff_acknowledged"] = args.ack_author_signoff
    _emit_report(args.report, prep)
    needs_signoff = prep["requires_author_signoff"] and not args.ack_author_signoff
    return 1 if args.strict and (not prep["clean"] or needs_signoff) else 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    if args.command == "init-template":
        if args.output_json.exists() and not args.force:
            sys.stderr.write(
                f"Refusing to overwrite existing file {args.output_json} (pass --force to overwrite).\n"
            )
            return 1
        _write_json(args.output_json, _KV_TEMPLATE if args.domain == "kv" else _STARTER_TEMPLATE)
        return 0
    try:
        if args.command == "check-prereg":
            return _run_check_prereg_cli(args)
        if args.command == "compile":
            if not args.registry_json.is_file():
                raise FileNotFoundError(f"Registry JSON not found: {args.registry_json}")
            with args.registry_json.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
            ms_txt, ms_is_tex = _load_tex_target(args.tex)
            rep = compile_registry(payload, tex_text=ms_txt, tex_is_latex=ms_is_tex)
            strict_fail = bool(args.strict and not rep["clean"])
            if args.tex_macros is not None and not strict_fail:
                args.tex_macros.parent.mkdir(parents=True, exist_ok=True)
                args.tex_macros.write_text(render_latex_macros(rep), encoding="utf-8")
            _emit_report(args.report, rep)
            return 1 if strict_fail else 0

        if args.command == "statcheck":
            txt, is_tex = _load_tex_target(args.manuscript_path)
            srep = audit_statistical_prose(txt or "", check_grim=args.check_grim, is_tex=is_tex)
            if args.strict and srep["zero_tuples_detected"] and not args.allow_empty:
                srep["clean"] = False
                srep["issues"].append({"code": "STATCHECK_ZERO_TUPLES_DETECTED"})
            _emit_report(args.report, srep)
            return 1 if (args.strict and not srep["clean"]) else 0

        if not args.old_json.is_file() or not args.new_json.is_file():
            raise FileNotFoundError("Both `old_json` and `new_json` must exist.")
        with args.old_json.open("r", encoding="utf-8") as fh_old:
            old_p = json.load(fh_old)
        with args.new_json.open("r", encoding="utf-8") as fh_new:
            new_p = json.load(fh_new)
        drep = diff_registries(old_p, new_p)
        _emit_report(args.report, drep)
        is_tier3 = drep["recommended_revision_tier"] == "TIER_3_HOLISTIC_RECONSTRUCTION"
        return 1 if (args.strict and is_tier3) else 0
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
