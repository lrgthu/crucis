#!/usr/bin/env python3
r"""Validates, stress-tests, and Pareto-ranks structured research idea portfolios.

Operationalizes Stage-0 scientific ideation checks synthesized from:
- John R. Platt (1964), "Strong Inference" (10.1126/science.146.3642.347)
- Richard W. Hamming (1986), "You and Your Research"
- Uri Alon (2009), "How To Choose a Good Scientific Problem" (10.1016/j.molcel.2009.09.013)
- Lipton & Steinhardt (2018), "Troubling Trends in ML Scholarship" (arXiv:1807.03341)
- Si, Yang & Hashimoto (2025), "Can LLMs Generate Novel Research Ideas?" (arXiv:2409.04109)
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
from collections.abc import Mapping, Sequence
from typing import Any

VALID_ARCHETYPES = frozenset({
    "prescriptive_method",
    "algorithmic_mechanism",
    "diagnostic_refutation",
    "benchmark_audit",
    "exact_simplification",
    "scaling_or_boundary_law",
    "systems_or_regime_shift",
})

PRIOR_ART_ID_RE = re.compile(
    r"^(?:arxiv:\s*(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z-]+)?/\d{7})(?:v\d+)?|"
    r"(?:https?://)?arxiv\.org/(?:abs|pdf|html)/(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z-]+)?/\d{7})(?:v\d+)?(?:\.pdf)?|"
    r"(?:https?://(?:dx\.)?doi\.org/|doi:\s*)?10\.\d{4,9}/\S+|"
    r"openreview:\s*[A-Za-z0-9_-]{6,}|(?:https?://)?openreview\.net/(?:forum|pdf)\?id=[A-Za-z0-9_-]{6,}|"
    r"(?:oa:|openalex:\s*|(?:https?://)?openalex\.org/(?:works/)?)?W\d{6,}|"
    r"s2:[0-9a-f]{40}|pmid:\s*\d{4,}|(?:pmcid:\s*)?pmc\d{4,})$",
    re.IGNORECASE,
)

ABT_CONTRAST_RE = re.compile(
    r"(?:\[BUT\]|\b(?:but|however|whereas|yet|although|despite|fails?|breaks?|collapses?|"
    r"degrades?|suffers?|bottleneck|violates?|ignores?)\b|但是|然而|却|失效|崩溃|瓶颈)",
    re.IGNORECASE,
)

ABT_RESOLUTION_RE = re.compile(
    r"(?:\[THEREFORE\]|\b(?:therefore|thus|hence|consequently|we\s+(?:propose|introduce|derive|maintain|isolate|evaluate|design|test|construct|replace|prove)|"
    r"to\s+(?:resolve|isolate|preserve|recover|disentangle|test|derive|eliminate|bound))\b|因此|为此|所以|我们(?:提出|引入|设计|推导|构建))",
    re.IGNORECASE,
)

# Bind the bound to an outcome. A setup value (n=10, 4 h, 20% budget)
# somewhere else in the sentence cannot define a decision rule.
_OUTCOME = (
    r"\b(?:accuracy|recall|precision|f1|auc|auroc|ndcg|accuracy@\d+|recall@\d+|loss|error|"
    r"perplexity|latency|throughput|gain|improvement|drop|change|difference|delta|"
    r"effect(?:\s+size)?|score|correlation|p(?:-value)?|r2|r²|rmse|mae|mse|"
    r"improve[sd]?|recover[sd]?|increase[sd]?|decrease[sd]?|reduce[sd]?)\b"
    r"|准确率|召回率|延迟|吞吐量|误差|损失|增益|提升"
)
_BOUND = (
    r"(?:[<>≤≥]=?|==?|\b(?:below|above|under|over|less\s+than|greater\s+than|"
    r"at\s+least|at\s+most|within|exceeds?)\b|低于|高于|小于|大于|不足)"
    r"\s*[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?"
)
QUANT_KILL_RE = re.compile(
    rf"(?:{_OUTCOME})\s*(?:(?:is|falls?|drops?|stays?|remains?|by|of|gain|improvement)\s+)*{_BOUND}"
    rf"|{_BOUND}\s*(?:%|pp|percentage\s+points?|ms|s|db)?\s*(?:{_OUTCOME})",
    re.IGNORECASE,
)

BUZZWORD_SLOP_RE = re.compile(
    r"\b(?:consciousness|sentient|quantum\s+resonance|semantic\s+resonance|"
    r"cognitive\s+lattice|pivot\s+constellation|thought\s+lattice|thought\s+vector|"
    r"cognitive\s+synergy|holistic\s+synergy|seamless\s+synergy|paradigm[- ]shifting|"
    r"soul|telepathy|magic(?:al)?)\b",
    re.IGNORECASE,
)

THEORETICAL_IMPOSSIBILITY_RE = re.compile(
    r"\b(?:violat(?:e|es|ing)|break(?:s|ing)?|circumvent(?:s|ing)?|bypass(?:es|ing)?|"
    r"exceed(?:s|ing)?|beat(?:s|ing)?|overcom(?:e|es|ing))\s+(?:the\s+|universal\s+)?"
    r"(?:shannon(?:'s)?\s+(?:capacity|limit|bound)|fano(?:'s)?\s+(?:inequality|bound)|"
    r"data[- ]processing\s+inequality|bayes(?:[- ]optimal)?\s+(?:error|risk|bound|limit)|"
    r"cram[eé]r[- ]rao\s+(?:lower\s+)?bound|no[- ]free[- ]lunch(?:\s+theorem)?|"
    r"heisenberg(?:'s)?\s+uncertainty|second\s+law\s+of\s+thermodynamics|halting\s+problem)\b",
    re.IGNORECASE,
)

NEGATED_OR_ATTRIBUTED_BOUND_RE = re.compile(
    r"(?:\b(?:not|never|cannot|can't|does\s+not|do\s+not|did\s+not|without|rather\s+than|"
    r"instead\s+of|refut\w*|debunk\w*|disprov\w*|audit\w*|expos\w*)\b|"
    r"\b(?:prior\s+(?:work|papers?|studies|claims?)|baselines?\s+claim\w*|"
    r"erroneously\s+claim\w*|falsely\s+claim\w*|apparent(?:ly)?)\b)\s*(?:to\s+)?$",
    re.IGNORECASE,
)

COMPROMISE_TENSION_RE = re.compile(
    r"(?:\b(?:vs\.?|versus|without|while|against|trade[- ]?off|at\s+fixed|at\s+matched)\b|"
    r"<->|↔|牺牲|兼顾|同时|矛盾|权衡)",
    re.IGNORECASE,
)

PRESCRIPTIVE_LIABILITY_ARCHETYPES = frozenset({
    "prescriptive_method",
    "algorithmic_mechanism",
    "exact_simplification",
    "systems_or_regime_shift",
})

KILL_OPERATORS = frozenset({"<", "<=", ">", ">=", "=="})

STOPWORDS = frozenset({
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "into",
    "using",
    "via",
    "over",
    "under",
    "through",
    "across",
    "model",
    "models",
    "method",
    "methods",
    "based",
    "novel",
    "improve",
    "improving",
    "to",
    "of",
    "in",
    "on",
    "at",
    "by",
    "as",
    "is",
    "be",
    "or",
    "an",
    "it",
    "we",
    "no",
    "if",
    "do",
    "so",
    "up",
})

SCORE_KEYS = ("knowledge_gain", "feasibility", "attack_clarity", "scoop_safety")

_STARTER_TEMPLATE: dict[str, Any] = {
    "topic": "Long-context KV-cache compression without multi-hop retrieval collapse",
    "constraints": {
        "compute_budget": "Local prototyping + 1x GPU (<= 24h per full run)",
        "max_crucial_test_hours": 4.0,
        "target_venue": "ICLR / NeurIPS / ICML",
    },
    "candidates": [
        {
            "id": "idea_1_mechanism",
            "title": "Subspace-Preserving Key Sketching for Multi-Hop Retrieval",
            "archetype": "algorithmic_mechanism",
            "c_abt": (
                "Attention-score KV eviction preserves single-hop perplexity [AND], "
                "but multi-hop reasoning queries keys that stay dormant during early "
                "hops and get prematurely evicted [BUT]; therefore we maintain a "
                "streaming Frequent-Directions residual sketch of evicted keys at "
                "matched byte budget [THEREFORE]."
            ),
            "attack_vector": (
                "Layerwise key matrices exhibit rapid singular-value decay while "
                "hard eviction zeroes out low-score orthogonal directions."
            ),
            "false_compromise_targeted": (
                "Multi-hop dormant-key recall vs. fixed per-token KV memory footprint"
            ),
            "secondary_liabilities": [
                "Adds O(r * d_k) Frequent-Directions sketch update cost on evicted blocks and degrades when evicted keys approach isotropic white noise."
            ],
            "competing_hypotheses": [
                "H1 (Dormant Subspace Loss): Recall drops because evicted tokens carry unique key directions queried only at hop >= 2.",
                "H2 (Logit Entropy Dilution): Recall drops from softmax denominator growth even when exact keys remain in cache.",
            ],
            "proposed_operator": (
                "Retain top-k heavy-hitter tokens plus a rank-r Frequent-Directions "
                "sketch K_sketch in R^{r x d_k} of evicted keys with log-mass correction."
            ),
            "compute_matched_baseline": (
                "SnapKV / H2O heavy-hitter eviction and uniform INT4 KV quantization "
                "at identical total bytes per token."
            ),
            "verified_prior_art": ["arXiv:2306.14048", "arXiv:2404.14469"],
            "crucial_experiment": {
                "setup": "200-sample 2-hop synthetic needle + RULER slice at 32k tokens.",
                "metric": "Exact 2-hop recall gain (pp) at 20% KV byte budget vs. INT4 KV quantization.",
                "kill_condition": (
                    "Falsify H1 if exact SVD rank-32 residual oracle improves 2-hop "
                    "recall by < 5 percentage points over INT4 KV quantization."
                ),
                "kill_criteria": {
                    "metric_id": "ruler_2hop_recall_gain_pp",
                    "operator": "<",
                    "threshold": 5.0,
                },
                "estimated_hours": 2.0,
            },
            "cloud_pivot_plan": (
                "If oracle rank-32 SVD fails (< 5 pp gain), H1 is refuted in favor of "
                "H2; pivot to a diagnostic study of head-wise softmax dilution."
            ),
            "scores": {
                "knowledge_gain": 8.5,
                "feasibility": 8.0,
                "attack_clarity": 8.5,
                "scoop_safety": 7.5,
            },
        },
        {
            "id": "idea_2_diagnostic",
            "title": "Disentangling Eviction Loss from Length-Induced Entropy Dilution",
            "archetype": "diagnostic_refutation",
            "c_abt": (
                "Recent KV-compression benchmarks attribute long-context multi-hop "
                "failures to token eviction [AND], but full-cache baselines also "
                "degrade sharply when distractor entropy increases [BUT]; therefore "
                "we isolate eviction error from attention-temperature dilution via "
                "controlled counterfactual interventions [THEREFORE]."
            ),
            "attack_vector": (
                "Exact counterfactual cache injection separates missing-key errors "
                "from attention-score calibration errors without retraining."
            ),
            "false_compromise_targeted": "No false compromise detected",
            "secondary_liabilities": [
                "Requires bridge-token ground-truth annotations on controlled multi-hop slices; diagnostic probe rather than a deployment compressor."
            ],
            "competing_hypotheses": [
                "H1 (Calibration Bottleneck): Injecting ground-truth bridge tokens into evicted caches still fails without position-aware temperature scaling.",
                "H2 (Pure Eviction Bottleneck): Restoring bridge tokens alone recovers >= 95% of short-context accuracy.",
            ],
            "proposed_operator": (
                "Counterfactual 2x2 factorial probe crossing {evicted vs. oracle-retained "
                "bridge keys} x {unit softmax vs. length-scaled softmax temperature}."
            ),
            "compute_matched_baseline": (
                "Full FP16 KV cache and Yarn/RoPE-rescaled full-cache inference."
            ),
            "verified_prior_art": ["arXiv:2306.14048", "arXiv:2309.00071"],
            "crucial_experiment": {
                "setup": "300 2-hop retrieval prompts across 4k, 16k, 32k, and 64k lengths.",
                "metric": "Factorial attribution of recall drop (%) across eviction vs. dilution.",
                "kill_condition": (
                    "Falsify H1 if oracle-retained bridge keys alone recover >= 95% "
                    "accuracy at 64k without temperature rescaling."
                ),
                "estimated_hours": 1.5,
            },
            "cloud_pivot_plan": (
                "If bridge-key retention recovers >= 95% accuracy, use that exact "
                "oracle upper bound to train a lightweight bridge-key predictor."
            ),
            "scores": {
                "knowledge_gain": 8.0,
                "feasibility": 9.0,
                "attack_clarity": 9.0,
                "scoop_safety": 8.0,
            },
        },
    ],
}


def content_tokens(text: str) -> set[str]:
    """Extracts normalized English technical tokens (>=2 chars) plus CJK character bigrams."""
    low = text.lower()
    words = {w for w in re.findall(r"[a-z0-9]{2,}", low) if w not in STOPWORDS}
    cjk_runs = re.findall(r"[\u4e00-\u9fff]{2,}", low)
    cjk_bigrams = {
        run[idx : idx + 2]
        for run in cjk_runs
        for idx in range(len(run) - 1)
    }
    return words | cjk_bigrams


def validate_scores(
    raw_scores: Mapping[str, Any], cid: str
) -> tuple[dict[str, float], list[dict[str, str]]]:
    """Validates 1-10 numeric scores using NaN-safe range checks."""
    clean: dict[str, float] = {}
    issues: list[dict[str, str]] = []
    for key in SCORE_KEYS:
        val = raw_scores.get(key)
        if not _is_real_num(val):
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "INVALID_SCORE",
                "message": f"Missing, non-numeric, or overflowing score `{key}` (expected 1.0..10.0).",
            })
            clean[key] = 0.0
            continue
        fval = float(val)
        if not math.isfinite(fval) or not 1.0 <= fval <= 10.0:
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "INVALID_SCORE",
                "message": f"Score `{key}={val!r}` outside [1.0, 10.0] (or NaN).",
            })
            clean[key] = 0.0
        else:
            clean[key] = fval
    return clean, issues


def _req_str(mapping: Mapping[str, Any], key: str) -> str | None:
    """Returns stripped string when `mapping[key]` is a genuine `str`, else `None`."""
    raw = mapping.get(key)
    return raw.strip() if isinstance(raw, str) else None


def _has_ordered_abt_structure(c_abt: str) -> bool:
    """Checks that setup precedes contrast (`BUT`), and contrast precedes first resolution (`THEREFORE`)."""
    c_matches = list(ABT_CONTRAST_RE.finditer(c_abt))
    r_matches = list(ABT_RESOLUTION_RE.finditer(c_abt))
    if not c_matches or not r_matches:
        return False
    first_c = c_matches[0]
    first_r = r_matches[0]
    last_r = r_matches[-1]
    return first_c.start() >= 8 and first_r.start() > first_c.start() and last_r.start() > first_c.end()


def _audit_competing_hypotheses(cand: Mapping[str, Any], cid: str) -> list[dict[str, str]]:
    """Checks that `competing_hypotheses` contains >= 2 distinct, substantive string hypotheses."""
    hyps = cand.get("competing_hypotheses")
    has_non_str = not isinstance(hyps, list) or any(
        not isinstance(h, str) or len(h.strip()) < 10 for h in hyps
    )
    valid = [h.strip() for h in hyps if isinstance(h, str) and len(h.strip()) >= 10] if isinstance(hyps, list) else []
    distinct = {re.sub(r"\s+", " ", h).lower() for h in valid}
    if has_non_str or len(distinct) < 2:
        return [{
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "SINGLE_PET_HYPOTHESIS",
            "message": "`competing_hypotheses` must be a list of >= 2 distinct, substantive string hypotheses (>=10 chars each).",
        }]
    return []


def _audit_candidate_core(cand: Mapping[str, Any], cid: str) -> list[dict[str, str]]:
    """Checks required string types, archetype, ordered cABT, distinct hypotheses, and core specs."""
    issues: list[dict[str, str]] = []
    if not _req_str(cand, "id"):
        issues.append({"candidate_id": cid, "severity": "ERROR", "code": "VAGUE_OR_MISSING_SPEC", "message": "Candidate `id` must be a non-empty string."})
    title_val = _req_str(cand, "title")
    if title_val is None or len(title_val) < 5:
        issues.append({"candidate_id": cid, "severity": "ERROR", "code": "VAGUE_OR_MISSING_SPEC", "message": "Candidate `title` must be a string (>=5 chars)."})
    archetype = _req_str(cand, "archetype") or ""
    if archetype not in VALID_ARCHETYPES:
        issues.append({"candidate_id": cid, "severity": "ERROR", "code": "UNKNOWN_ARCHETYPE", "message": f"Archetype `{archetype}` not in {sorted(VALID_ARCHETYPES)}."})
    c_abt = _req_str(cand, "c_abt") or ""
    if len(c_abt) < 35 or not _has_ordered_abt_structure(c_abt):
        issues.append({"candidate_id": cid, "severity": "ERROR", "code": "MISSING_ABT_CONTRADICTION", "message": "`c_abt` must be a string stating setup [AND] -> bottleneck contrast [BUT] -> falsifiable resolution [THEREFORE] in order."})
    issues.extend(_audit_competing_hypotheses(cand, cid))
    for field_name in ("attack_vector", "proposed_operator", "compute_matched_baseline", "cloud_pivot_plan"):
        val = _req_str(cand, field_name)
        if val is None or len(val) < 20:
            issues.append({"candidate_id": cid, "severity": "ERROR", "code": "VAGUE_OR_MISSING_SPEC", "message": f"Field `{field_name}` must be a concrete string (>=20 chars)."})
    return issues


def _check_scoop_window_match(
    cand: Mapping[str, Any], cid: str, weekly_focus_hours: float | None
) -> list[dict[str, str]]:
    """Validates `scoop_window_months` positivity and warns on low weekly bandwidth."""
    scoop_mo = cand.get("scoop_window_months")
    if scoop_mo is None:
        return []
    if not _is_real_num(scoop_mo) or float(scoop_mo) <= 0.0:
        return [{
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "INVALID_CONSTRAINT",
            "message": f"`scoop_window_months={scoop_mo!r}` must be a positive finite number.",
        }]
    if weekly_focus_hours is not None and float(scoop_mo) <= 6.0 and weekly_focus_hours < 15.0:
        return [{
            "candidate_id": cid,
            "severity": "WARNING",
            "code": "SCOOP_TIMELINE_MISMATCH",
            "message": (
                f"Fast-moving topic (`scoop_window_months={scoop_mo}`) paired with low "
                f"weekly focus (`{weekly_focus_hours}h/wk < 15h/wk`) carries high scoop risk."
            ),
        }]
    return []


def _find_affirmative_bound_violation(text: str) -> str | None:
    """Finds an un-negated, un-attributed claim to break a mathematical or physical invariant."""
    for match in THEORETICAL_IMPOSSIBILITY_RE.finditer(text):
        prefix = text[max(0, match.start() - 60) : match.start()]
        clause_prefix = re.split(r"[.;!?]\s+", prefix)[-1]
        if NEGATED_OR_ATTRIBUTED_BOUND_RE.search(clause_prefix):
            continue
        return match.group(0)
    return None


def _audit_secondary_liabilities(
    cand: Mapping[str, Any], cid: str, *, fc_active: bool, is_prescriptive: bool
) -> list[dict[str, str]]:
    """Validates `secondary_liabilities` structure or warns when omitted on active TRIZ compromises."""
    raw_liab = cand.get("secondary_liabilities")
    if raw_liab is not None:
        valid_str = isinstance(raw_liab, str) and len(raw_liab.strip()) >= 15
        valid_list = (
            isinstance(raw_liab, list)
            and len(raw_liab) > 0
            and all(isinstance(x, str) and len(x.strip()) >= 10 for x in raw_liab)
        )
        if not (valid_str or valid_list):
            return [{
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "VAGUE_OR_MISSING_SPEC",
                "message": "`secondary_liabilities` must be a concrete string (>=15 chars) or non-empty list of strings (>=10 chars each).",
            }]
        return []
    if fc_active and is_prescriptive:
        return [{
            "candidate_id": cid,
            "severity": "WARNING",
            "code": "UNDECLARED_SECONDARY_LIABILITY",
            "message": "Candidate targets a technical false compromise without declaring `secondary_liabilities` (compute, memory, calibration sensitivity, or failure regime).",
        }]
    return []


def _audit_triz_and_liabilities(
    cand: Mapping[str, Any], cid: str
) -> list[dict[str, str]]:
    """Distinguishes theoretical invariants from TRIZ false compromises and checks secondary liabilities."""
    issues: list[dict[str, str]] = []
    hyps = cand.get("competing_hypotheses")
    hyp_str = " ".join(h for h in hyps if isinstance(h, str)) if isinstance(hyps, list) else ""
    law_text = " ".join([
        *(
            str(cand.get(k) or "")
            for k in ("title", "c_abt", "attack_vector", "proposed_operator", "false_compromise_targeted")
            if isinstance(cand.get(k), str)
        ),
        hyp_str,
    ])
    violated_bound = _find_affirmative_bound_violation(law_text)
    if violated_bound:
        issues.append({
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "THEORETICAL_INVARIANT_VIOLATION",
            "message": (
                f"Detected claim to break an immutable theoretical bound (`{violated_bound}`); "
                "relax a modeling assumption explicitly rather than contesting mathematical invariants."
            ),
        })

    archetype = _req_str(cand, "archetype")
    is_prescriptive = archetype in PRESCRIPTIVE_LIABILITY_ARCHETYPES
    raw_fc = cand.get("false_compromise_targeted")
    fc_active = False
    if raw_fc is None:
        if is_prescriptive:
            fc_active = True
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "MISSING_FALSE_COMPROMISE_SPEC",
                "message": "Prescriptive candidates must state the trade-off in `false_compromise_targeted`.",
            })
    elif not isinstance(raw_fc, str) or len(raw_fc.strip()) < 12:
        issues.append({"candidate_id": cid, "severity": "ERROR", "code": "VAGUE_OR_MISSING_SPEC", "message": "`false_compromise_targeted` must be a string (>=12 chars) or `'No false compromise detected'`."})
    else:
        fc_clean = raw_fc.strip()
        fc_active = not re.match(r"no\s+false\s+compromise\b", fc_clean, flags=re.IGNORECASE)
        if not fc_active and archetype not in {"diagnostic_refutation", "scaling_or_boundary_law"}:
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "MALFORMED_FALSE_COMPROMISE",
                "message": "Only diagnostic refutations and boundary laws may declare no false compromise.",
            })
        elif fc_active and not COMPROMISE_TENSION_RE.search(fc_clean):
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "MALFORMED_FALSE_COMPROMISE",
                "message": "Describe the trade-off as 'Parameter X vs. Parameter Y'.",
            })
    issues.extend(_audit_secondary_liabilities(cand, cid, fc_active=fc_active, is_prescriptive=is_prescriptive))
    return issues


def _audit_crucial_experiment(
    cand: Mapping[str, Any], cid: str, max_hours: float
) -> list[dict[str, str]]:
    """Validates `crucial_experiment` setup, metric, quantitative kill threshold, and runtime cap."""
    crucial = cand.get("crucial_experiment")
    if not isinstance(crucial, Mapping):
        return [{
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "MISSING_CRUCIAL_EXPERIMENT",
            "message": "Missing `crucial_experiment` object.",
        }]
    issues: list[dict[str, str]] = []
    for c_field, min_len in (("setup", 8), ("metric", 4)):
        c_val = _req_str(crucial, c_field)
        if c_val is None or len(c_val) < min_len:
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "VAGUE_OR_MISSING_SPEC",
                "message": f"`crucial_experiment.{c_field}` must be a string (>={min_len} chars).",
            })
    kill = _req_str(crucial, "kill_condition")
    kc = crucial.get("kill_criteria")
    if kc is None and not QUANT_KILL_RE.search(kill or ""):
        issues.append({
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "MISSING_KILL_CONDITION",
            "message": "Supply a numeric comparison tied to an outcome (e.g. recall gain < 5 pp), or structured `kill_criteria`.",
        })
    if kc is not None:
        valid_kc = (
            isinstance(kc, Mapping)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", _req_str(kc, "metric_id") or "")
            and (_req_str(kc, "operator") in KILL_OPERATORS)
            and _is_real_num(kc.get("threshold"))
        )
        if not valid_kc:
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "INVALID_KILL_CRITERIA",
                "message": "`crucial_experiment.kill_criteria` must specify `{metric_id, operator in (<,<=,>,>=,==), threshold}`.",
            })
    hours = crucial.get("estimated_hours")
    if not _is_real_num(hours) or not 0.0 < float(hours) <= max_hours:
        issues.append({
            "candidate_id": cid,
            "severity": "WARNING",
            "code": "CRUCIAL_TEST_TOO_SLOW",
            "message": f"`estimated_hours={hours!r}` is non-finite or exceeds `{max_hours}h` fast-falsification budget.",
        })
    return issues


def _audit_candidate_fields(
    cand: Mapping[str, Any],
    cid: str,
    max_hours: float,
    weekly_focus_hours: float | None = None,
) -> list[dict[str, str]]:
    """Checks prior-art grounding, crucial-experiment kill rules, scoop window, TRIZ, and slop."""
    issues = _audit_candidate_core(cand, cid)
    issues.extend(_check_scoop_window_match(cand, cid, weekly_focus_hours))
    issues.extend(_audit_triz_and_liabilities(cand, cid))

    prior = cand.get("verified_prior_art")
    if (
        not isinstance(prior, list)
        or not prior
        or any(not isinstance(it, str) or not PRIOR_ART_ID_RE.match(it.strip()) for it in prior)
    ):
        issues.append({
            "candidate_id": cid,
            "severity": "ERROR",
            "code": "UNGROUNDED_PRIOR_ART",
            "message": "`verified_prior_art` must be a non-empty list where every entry is a canonical arXiv, DOI, OpenAlex (`W...`), OpenReview, 40-hex `s2:`, PMID, or PMCID.",
        })
    issues.extend(_audit_crucial_experiment(cand, cid, max_hours))

    hyps = cand.get("competing_hypotheses")
    hyp_str = " ".join(h for h in hyps if isinstance(h, str)) if isinstance(hyps, list) else ""
    combined_text = " ".join([
        *(
            str(cand.get(k) or "")
            for k in ("title", "c_abt", "attack_vector", "proposed_operator", "cloud_pivot_plan")
            if isinstance(cand.get(k), str)
        ),
        hyp_str,
    ])
    slop_match = BUZZWORD_SLOP_RE.search(combined_text)
    if slop_match:
        issues.append({
            "candidate_id": cid,
            "severity": "WARNING",
            "code": "ANTHROPOMORPHIC_OR_BUZZWORD_SLOP",
            "message": f"Detected anthropomorphic/buzzword term `{slop_match.group(0)}`; replace with sober mathematical/functional terminology (Lipton & Steinhardt §3.4).",
        })
    return issues


def compute_pareto_tiers(points: Sequence[tuple[float, float]]) -> list[int]:
    """Computes 1-indexed Pareto dominance tiers on (feasibility, knowledge_gain)."""
    remaining = set(range(len(points)))
    tiers = [0] * len(points)
    current_tier = 1
    while remaining:
        front: list[int] = []
        for idx in remaining:
            fx, gy = points[idx]
            dominated = any(
                other != idx
                and points[other][0] >= fx
                and points[other][1] >= gy
                and (points[other][0] > fx or points[other][1] > gy)
                for other in remaining
            )
            if not dominated:
                front.append(idx)
        for idx in front:
            tiers[idx] = current_tier
            remaining.remove(idx)
        current_tier += 1
    return tiers


def _check_portfolio_diversity(
    candidates: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    """Flags archetype monoculture and high-overlap duplicate ideas (Si et al. §6.1)."""
    issues: list[dict[str, str]] = []
    if len(candidates) >= 3:
        archetypes = {str(c.get("archetype") or "") for c in candidates}
        if len(archetypes) == 1:
            issues.append({
                "candidate_id": "PORTFOLIO",
                "severity": "WARNING",
                "code": "ARCHETYPE_MONOCULTURE",
                "message": "All >=3 candidates use the exact same archetype; diversify across mechanism, diagnostic refutation, simplification, or scaling-law axes.",
            })

    token_sets = [
        (
            str(c.get("id") or f"idea_{i + 1}"),
            content_tokens(f"{c.get('title', '')} {c.get('proposed_operator', '')}"),
        )
        for i, c in enumerate(candidates)
    ]
    for i in range(len(token_sets)):
        id_a, set_a = token_sets[i]
        for j in range(i + 1, len(token_sets)):
            id_b, set_b = token_sets[j]
            union = set_a | set_b
            jaccard = len(set_a & set_b) / len(union) if union else 0.0
            if jaccard >= 0.50:
                issues.append({
                    "candidate_id": f"{id_a} vs {id_b}",
                    "severity": "WARNING",
                    "code": "DUPLICATE_IDEA_PAIR",
                    "message": f"High lexical overlap (Jaccard={jaccard:.2f} >= 0.50); enforce orthogonal candidate mechanisms.",
                })
    return issues


def _build_ranked_entries(
    raw_cands: Sequence[Mapping[str, Any]],
    parsed_scores: Sequence[dict[str, float]],
    issues: Sequence[Mapping[str, str]],
) -> list[dict[str, Any]]:
    """Builds Pareto-sorted candidate summary records."""
    ranked: list[dict[str, Any]] = []
    invalid_ids = {i["candidate_id"] for i in issues if i["severity"] == "ERROR"}
    eligible = [
        idx for idx, cand in enumerate(raw_cands)
        if _req_str(cand, "id") and cand["id"] not in invalid_ids
    ]
    points = [(parsed_scores[i]["feasibility"], parsed_scores[i]["knowledge_gain"]) for i in eligible]
    for idx, tier in zip(eligible, compute_pareto_tiers(points)):
        cand, sdict = raw_cands[idx], parsed_scores[idx]
        composite = round(
            0.35 * sdict["knowledge_gain"]
            + 0.30 * sdict["feasibility"]
            + 0.20 * sdict["attack_clarity"]
            + 0.15 * sdict["scoop_safety"],
            2,
        )
        raw_crucial = cand.get("crucial_experiment")
        crucial = raw_crucial if isinstance(raw_crucial, Mapping) else {}
        est_h = crucial.get("estimated_hours")
        rule = crucial.get("kill_criteria")
        kill = _req_str(crucial, "kill_condition")
        if not kill and isinstance(rule, Mapping):
            kill = f"{rule['metric_id']} {rule['operator']} {rule['threshold']}"
        raw_liab = cand.get("secondary_liabilities")
        liab_list = (
            [x.strip() for x in raw_liab if isinstance(x, str) and x.strip()]
            if isinstance(raw_liab, list)
            else ([raw_liab.strip()] if isinstance(raw_liab, str) and raw_liab.strip() else [])
        )
        ranked.append({
            "id": str(cand.get("id") or f"idea_{idx + 1}"),
            "source_index": idx,
            "title": str(cand.get("title") or ""),
            "archetype": str(cand.get("archetype") or ""),
            "pareto_tier": tier,
            "is_pareto_optimal": tier == 1,
            "composite_score": composite,
            "scores": sdict,
            "false_compromise_targeted": str(cand.get("false_compromise_targeted") or ""),
            "secondary_liabilities": liab_list,
            "kill_condition": kill,
            "estimated_hours": float(est_h) if _is_real_num(est_h) else None,
            "cloud_pivot_plan": str(cand.get("cloud_pivot_plan") or ""),
        })
    ranked.sort(key=lambda item: (item["pareto_tier"], -item["composite_score"]))
    return ranked


def _is_real_num(val: Any) -> bool:
    """Returns True when val is a finite int/float (overflow-safe) and not a bool."""
    if not isinstance(val, (int, float)) or isinstance(val, bool):
        return False
    try:
        return math.isfinite(float(val))
    except OverflowError:
        return False


def _evaluate_all_candidates(
    raw_cands: Sequence[Mapping[str, Any]],
    max_hours: float,
    weekly_focus: float | None,
) -> tuple[list[dict[str, str]], list[dict[str, float]]]:
    """Audits every candidate card for uniqueness, required fields, and score traps."""
    issues: list[dict[str, str]] = []
    parsed_scores: list[dict[str, float]] = []
    seen_ids: set[str] = set()
    for idx, cand in enumerate(raw_cands):
        cid = str(cand.get("id") or f"idea_{idx + 1}").strip()
        if cid in seen_ids:
            issues.append({
                "candidate_id": cid,
                "severity": "ERROR",
                "code": "DUPLICATE_CANDIDATE_ID",
                "message": f"Duplicate candidate id `{cid}`; assign each idea a unique `id`.",
            })
        seen_ids.add(cid)
        issues.extend(_audit_candidate_fields(cand, cid, max_hours, weekly_focus))
        sdict, s_issues = validate_scores(
            cand.get("scores") if isinstance(cand.get("scores"), Mapping) else {},
            cid,
        )
        issues.extend(s_issues)
        if 0.0 < sdict["feasibility"] <= 5.0 and 0.0 < sdict["knowledge_gain"] <= 5.0:
            issues.append({
                "candidate_id": cid,
                "severity": "WARNING",
                "code": "HARD_LOW_GAIN_TRAP",
                "message": f"Candidate sits in Alon's Hard + Low-Gain trap (feasibility={sdict['feasibility']}, gain={sdict['knowledge_gain']}); prune immediately.",
            })
        elif sdict["feasibility"] >= 8.0 and 0.0 < sdict["knowledge_gain"] <= 4.0:
            issues.append({
                "candidate_id": cid,
                "severity": "WARNING",
                "code": "LOW_GAIN_COMMODITY_IDEA",
                "message": f"Candidate sits in Alon's Easy + Low-Gain commodity zone (feasibility={sdict['feasibility']}, gain={sdict['knowledge_gain']}); high scoop/apathy risk.",
            })
        parsed_scores.append(sdict)
    return issues, parsed_scores


def _parse_portfolio_constraints(
    constraints: Any, issues: list[dict[str, str]]
) -> tuple[float, float | None]:
    """Validates `constraints` numeric fields (`max_crucial_test_hours`, `weekly_focus_hours`)."""
    max_hours = 4.0
    weekly_focus: float | None = None
    if constraints is not None and not isinstance(constraints, Mapping):
        issues.append({
            "candidate_id": "PORTFOLIO",
            "severity": "ERROR",
            "code": "INVALID_CONSTRAINT",
            "message": "`constraints` must be a JSON object.",
        })
        return max_hours, weekly_focus
    if isinstance(constraints, Mapping):
        raw_mh = constraints.get("max_crucial_test_hours")
        if raw_mh is not None:
            if not _is_real_num(raw_mh) or not 0.0 < float(raw_mh) <= 24.0:
                issues.append({
                    "candidate_id": "PORTFOLIO",
                    "severity": "ERROR",
                    "code": "INVALID_CONSTRAINT",
                    "message": f"`max_crucial_test_hours={raw_mh!r}` must be a rapid falsification budget in (0, 24] hours (recommended <= 4h).",
                })
            else:
                max_hours = float(raw_mh)
                if max_hours > 4.0:
                    issues.append({
                        "candidate_id": "PORTFOLIO",
                        "severity": "WARNING",
                        "code": "RELAXED_CRUCIAL_HOUR_BUDGET",
                        "message": f"`max_crucial_test_hours={max_hours}` exceeds the 4.0h rapid-falsification target; extract a smaller toy slice if possible.",
                    })
        raw_wf = constraints.get("weekly_focus_hours")
        if raw_wf is not None:
            if not _is_real_num(raw_wf) or not 0.0 < float(raw_wf) <= 168.0:
                issues.append({
                    "candidate_id": "PORTFOLIO",
                    "severity": "ERROR",
                    "code": "INVALID_CONSTRAINT",
                    "message": f"`weekly_focus_hours={raw_wf!r}` must be a finite number in (0, 168].",
                })
            else:
                weekly_focus = float(raw_wf)
    return max_hours, weekly_focus


def _extract_valid_candidates(
    raw_list: Any, top_issues: list[dict[str, str]]
) -> list[Mapping[str, Any]]:
    """Filters `candidates` into Mapping objects while recording non-object item errors."""
    raw_cands: list[Mapping[str, Any]] = []
    if isinstance(raw_list, list):
        for idx, item in enumerate(raw_list):
            if isinstance(item, Mapping):
                normalized = {
                    key: value.strip() if isinstance(value, str) else value
                    for key, value in item.items()
                }
                if normalized.get("archetype") == "scaling_law_or_boundary":
                    normalized["archetype"] = "scaling_or_boundary_law"
                raw_cands.append(normalized)
            else:
                top_issues.append({
                    "candidate_id": f"candidates[{idx}]",
                    "severity": "ERROR",
                    "code": "INVALID_CANDIDATE_ENTRY",
                    "message": f"Each item in `candidates` must be a JSON object, got {type(item).__name__}.",
                })
    return raw_cands


def audit_portfolio(payload: Any) -> dict[str, Any]:
    """Audits an entire research idea portfolio and ranks candidates on Alon's Pareto front."""
    if not isinstance(payload, Mapping):
        return {
            "clean": False,
            "topic": "",
            "counts": {"candidates": 0, "pareto_optimal": 0, "errors": 1, "warnings": 0},
            "issues": [{"candidate_id": "PORTFOLIO", "severity": "ERROR", "code": "INVALID_PORTFOLIO_ROOT", "message": "Portfolio root must be a JSON object."}],
            "ranked_candidates": [],
        }

    top_issues: list[dict[str, str]] = []
    raw_topic = payload.get("topic")
    topic_str = raw_topic.strip() if isinstance(raw_topic, str) else ""
    if len(topic_str) < 5:
        top_issues.append({
            "candidate_id": "PORTFOLIO",
            "severity": "ERROR",
            "code": "MISSING_PORTFOLIO_TOPIC",
            "message": "Portfolio `topic` must be a non-empty string (>=5 chars).",
        })
    elif topic_str.lower().startswith("replace with your"):
        top_issues.append({
            "candidate_id": "PORTFOLIO",
            "severity": "WARNING",
            "code": "UNEDITED_TEMPLATE_TOPIC",
            "message": "Portfolio `topic` still uses a placeholder string; customize before auditing.",
        })
    max_hours, weekly_focus = _parse_portfolio_constraints(payload.get("constraints"), top_issues)
    raw_cands = _extract_valid_candidates(payload.get("candidates"), top_issues)
    if not raw_cands:
        top_issues.append({
            "candidate_id": "PORTFOLIO",
            "severity": "ERROR",
            "code": "EMPTY_CANDIDATES",
            "message": "Portfolio must contain a non-empty `candidates` list of objects.",
        })
        return {
            "clean": False,
            "topic": topic_str,
            "counts": {"candidates": 0, "pareto_optimal": 0, "errors": len(top_issues), "warnings": 0},
            "issues": top_issues,
            "ranked_candidates": [],
        }

    issues, parsed_scores = _evaluate_all_candidates(raw_cands, max_hours, weekly_focus)
    issues = top_issues + issues
    issues.extend(_check_portfolio_diversity(raw_cands))
    ranked = _build_ranked_entries(raw_cands, parsed_scores, issues)
    errors = sum(1 for item in issues if item["severity"] == "ERROR")
    warnings = sum(1 for item in issues if item["severity"] == "WARNING")
    return {
        "clean": errors == 0 and warnings == 0,
        "topic": topic_str,
        "counts": {
            "candidates": len(raw_cands),
            "pareto_optimal": sum(1 for r in ranked if r["is_pareto_optimal"]),
            "errors": errors,
            "warnings": warnings,
        },
        "ranked_candidates": ranked,
        "issues": issues,
    }


def _render_candidate_card(item: Mapping[str, Any], raw: Mapping[str, Any]) -> list[str]:
    """Formats one ranked candidate card for the Stage-0 Murder-Board Markdown brief."""
    raw_hyps = raw.get("competing_hypotheses")
    valid_hyps = (
        [h.strip() for h in raw_hyps if isinstance(h, str) and h.strip()]
        if isinstance(raw_hyps, list)
        else []
    )
    card = [
        f"### `{item['id']}` — {item['title']}",
        f"- **`cABT`**: {raw.get('c_abt', '')}",
        f"- **Hamming Attack Vector**: {raw.get('attack_vector', '')}",
    ]
    if item.get("false_compromise_targeted"):
        card.append(f"- **False Compromise Targeted**: {item['false_compromise_targeted']}")
    card.extend([
        f"- **Proposed Operator**: {raw.get('proposed_operator', '')}",
        f"- **Iso-Compute Baseline**: {raw.get('compute_matched_baseline', '')}",
    ])
    if item.get("secondary_liabilities"):
        card.append(f"- **Secondary Liabilities**: {'; '.join(item['secondary_liabilities'])}")
    card.extend([
        f"- **Competing Hypotheses**: {'; '.join(valid_hyps)}",
        f"- **Kill Condition (`Experimentum Crucis`)**: {item['kill_condition']}",
        f"- **Cloud Pivot ($A \\to \\text{{Cloud}} \\to C$)**: {item['cloud_pivot_plan']}",
        "",
    ])
    return card


def render_markdown_brief(
    payload: Mapping[str, Any], report: Mapping[str, Any]
) -> str:
    """Renders a clean Markdown Murder-Board & Alon Pareto decision brief."""
    lines = [
        f"# Stage-0 Ideation & Strong Inference Brief: {report['topic']}",
        "",
        "## 1. Alon Pareto Frontier & Priority Ranking",
        "",
        "| Rank | ID | Archetype | Pareto Tier | Gain | Feasibility | Attack | Scoop Safety | Composite | Crucial Test (h) |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for rank_idx, item in enumerate(report["ranked_candidates"], start=1):
        sc = item["scores"]
        badge = "Tier 1 (Optimal)" if item["is_pareto_optimal"] else f"Tier {item['pareto_tier']}"
        lines.append(
            f"| {rank_idx} | `{item['id']}` | `{item['archetype']}` | {badge} | "
            f"{sc['knowledge_gain']:.1f} | {sc['feasibility']:.1f} | "
            f"{sc['attack_clarity']:.1f} | {sc['scoop_safety']:.1f} | "
            f"**{item['composite_score']:.2f}** | {item['estimated_hours']} |"
        )

    raw_cands_val = payload.get("candidates")
    raw_list = [c for c in raw_cands_val if isinstance(c, Mapping)] if isinstance(raw_cands_val, list) else []
    cand_by_id = {str(c.get("id") or f"idea_{i + 1}"): c for i, c in enumerate(raw_list)}
    lines.extend(["", "## 2. Strong Inference & Crucial Falsification Cards", ""])
    for item in report["ranked_candidates"]:
        src_idx = item.get("source_index")
        raw = (
            raw_list[src_idx]
            if isinstance(src_idx, int) and 0 <= src_idx < len(raw_list)
            else cand_by_id.get(item["id"], {})
        )
        lines.extend(_render_candidate_card(item, raw))

    if report["issues"]:
        lines.extend(["## 3. Audit Findings", ""])
        for iss in report["issues"]:
            lines.append(
                f"- **[{iss['severity']}] `{iss['code']}`** (`{iss['candidate_id']}`): {iss['message']}"
            )
        lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Builds the Stage-0 candidate audit parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input_json",
        nargs="?",
        type=pathlib.Path,
        default=None,
        help="Path to candidate ideas JSON file.",
    )
    parser.add_argument(
        "--init-template",
        type=pathlib.Path,
        default=None,
        help="Write a starter candidate-ideas JSON template to this path and exit.",
    )
    parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Allow `--init-template` to overwrite an existing file.",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=pathlib.Path,
        default=None,
        help="Optional path to save JSON audit report.",
    )
    parser.add_argument(
        "--markdown-out",
        type=pathlib.Path,
        default=None,
        help="Optional path to render Markdown Murder-Board decision brief.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 if any ERROR or WARNING is found.",
    )
    return parser


def parse_cli(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parses CLI arguments for lint_research_ideas."""
    return build_parser().parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_cli(argv)
    if args.init_template is not None:
        if args.init_template.exists() and not args.force:
            sys.stderr.write(
                f"Refusing to overwrite existing file {args.init_template} (pass --force to overwrite).\n"
            )
            return 1
        args.init_template.parent.mkdir(parents=True, exist_ok=True)
        with args.init_template.open("w", encoding="utf-8") as handle:
            json.dump(_STARTER_TEMPLATE, handle, indent=2)
            handle.write("\n")
        sys.stdout.write(f"Wrote template -> {args.init_template}\n")
        return 0

    if args.input_json is None or not args.input_json.is_file():
        sys.stderr.write("Provide an existing `input_json` or `--init-template <path>`.\n")
        return 2

    try:
        with args.input_json.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"Failed to load UTF-8 JSON from {args.input_json}: {exc}\n")
        return 2

    report = audit_portfolio(payload)
    out_text = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8") as handle:
            handle.write(out_text)
    if args.markdown_out is not None and isinstance(payload, Mapping) and (not args.strict or report["clean"]):
        md_text = render_markdown_brief(payload, report)
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        with args.markdown_out.open("w", encoding="utf-8") as handle:
            handle.write(md_text)

    sys.stdout.write(out_text)
    if args.strict and not report["clean"]:
        return 1
    return 1 if report["counts"]["errors"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
