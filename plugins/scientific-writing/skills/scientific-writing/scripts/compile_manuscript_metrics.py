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

    ci_lo = (
        _require_finite_float(entry["ci95_lo"], f"metrics[{mid}].ci95_lo")
        if entry.get("ci95_lo") is not None
        else None
    )
    ci_hi = (
        _require_finite_float(entry["ci95_hi"], f"metrics[{mid}].ci95_hi")
        if entry.get("ci95_hi") is not None
        else None
    )
    return {
        "id": mid,
        "protocol_id": pid,
        "cohort_id": cohort_id,
        "digits": digits,
        "formatted": f"{primary:.{digits}f}",
        "value": primary,
        "ci95_lo": ci_lo,
        "ci95_hi": ci_hi,
        "unit_deltas": [float(x) for x in raw_units] if raw_units is not None else None,
        "decomposition": dataclasses.asdict(decomp) if decomp is not None else None,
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


def compile_registry(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validates and compiles a complete metrics & claims registry dictionary.

    Args:
        payload: Parsed JSON dictionary conforming to the metrics registry schema.

    Returns:
        Structured report with resolved metrics, decompositions, claim statuses,
        cohort concentration checks, and warnings.

    Raises:
        ValueError: If required keys or numerical preconditions fail validation.
    """
    protocols = payload.get("protocols")
    metrics_list = payload.get("metrics")
    if not isinstance(protocols, Mapping) or not protocols:
        raise ValueError("Registry must define a non-empty 'protocols' mapping.")
    if not isinstance(metrics_list, Sequence) or not metrics_list:
        raise ValueError("Registry must define a non-empty 'metrics' list.")

    resolved_metrics: dict[str, dict[str, Any]] = {}
    warnings: list[dict[str, str]] = []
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
                "message": (
                    f"Pooled ({dec['pooled_weighted']:.4f}) and macro ({dec['macro_mean']:.4f}) "
                    f"have opposite signs (weight covariance shift = {dec['weight_covariance_shift']:+.4f})."
                ),
            })

    claims_out = [
        _check_claim(raw_c, resolved_metrics)
        for raw_c in payload.get("claims", [])
    ]
    _append_claim_and_cohort_warnings(claims_out, warnings)
    prov = payload.get("provenance", {})
    return {
        "provenance_git_sha": str(prov.get("git_sha", "unknown")),
        "clean": not any(not c["holds"] for c in claims_out),
        "metrics": resolved_metrics,
        "claims": claims_out,
        "warnings": warnings,
    }


def _append_claim_and_cohort_warnings(
    claims_out: Sequence[Mapping[str, Any]], warnings: list[dict[str, str]]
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
        if decomp is not None:
            digits = int(mrec["digits"])
            lines.append(
                f"\\expandafter\\def\\csname srsmetric@{mid}:macro\\endcsname"
                f"{{{decomp['macro_mean']:.{digits}f}}}"
            )
            lines.append(
                f"\\expandafter\\def\\csname srsmetric@{mid}:pooled\\endcsname"
                f"{{{decomp['pooled_weighted']:.{digits}f}}}"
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
    p_comp.add_argument("--tex-macros", type=pathlib.Path, default=None, help="Output .tex macro file")
    p_comp.add_argument("--report", type=pathlib.Path, default=None, help="Optional JSON report path")
    p_comp.add_argument("--strict", action="store_true", help="Exit 1 if any claim fails")

    p_diff = sub.add_parser("diff", help="Diff old vs. new registry for flipped claims")
    p_diff.add_argument("old_json", type=pathlib.Path, help="Previous registry JSON")
    p_diff.add_argument("new_json", type=pathlib.Path, help="Updated registry JSON")
    p_diff.add_argument("--report", type=pathlib.Path, default=None, help="Optional diff JSON path")
    p_diff.add_argument("--strict", action="store_true", help="Exit 1 if Tier-3 rewrite is triggered")
    return parser


def _write_json(path: pathlib.Path, data: Mapping[str, Any]) -> None:
    """Writes formatted JSON safely, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    if args.command == "init-template":
        _write_json(args.output_json, _STARTER_TEMPLATE)
        return 0
    if args.command == "compile":
        with args.registry_json.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        rep = compile_registry(payload)
        if args.tex_macros is not None:
            args.tex_macros.parent.mkdir(parents=True, exist_ok=True)
            args.tex_macros.write_text(render_latex_macros(rep), encoding="utf-8")
        if args.report is not None:
            _write_json(args.report, rep)
        else:
            sys.stdout.write(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
        return 1 if (args.strict and not rep["clean"]) else 0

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
