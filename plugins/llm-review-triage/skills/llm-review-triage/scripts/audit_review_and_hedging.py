#!/usr/bin/env python3
r"""Audits LLM-review triage ledgers, verifies AI review quotes, and guards diffs against hedging.

Provides four deterministic, zero-dependency subcommands:
1. `init-ledger` / `summarize-ledger`: Enforces a strict two-stage Area-Chair
   gate (Pre-Gate -1 + Stage-A item-by-item critical cross-examination BEFORE
   Stage-B solution planning), blocks reflexive sycophancy and compromise edits
   on rejected comments, checks Round >= 2/3 drift & cross-round churn, and
   renders a Markdown brief.
2. `diff-audit`: Compares `before` and `after` manuscript drafts (.tex / .md,
   English & Chinese) to catch stacked qualifier chains, reviewer-appeasement
   scar tissue, Abstract hook dilution, and invariant token drift.
3. `verify-review`: Cross-checks external AI review quotes and citation demands
   against manuscript `.tex`/`.md` and `.bib` ground truth.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import collections
import difflib
import json
import pathlib
import re
import sys
import unicodedata
from collections.abc import Mapping, Sequence
from typing import Any

VALID_BUCKETS = frozenset({
    "DO_NOW_SUBSTANCE",
    "CLARIFY_STRUCTURALLY",
    "PIVOT_GENRE_OR_THESIS",
    "ESCALATE_TO_AUTHOR",
    "IGNORE_LIMITATION_BOOMERANG",
    "IGNORE_OVERTHINKING_OR_HEDGE",
    "REJECTED_AT_AUDIT",
})

ACCEPTED_BUCKETS = frozenset({
    "DO_NOW_SUBSTANCE",
    "CLARIFY_STRUCTURALLY",
    "PIVOT_GENRE_OR_THESIS",
})
SETTLED_BUCKETS = frozenset({
    "IGNORE_LIMITATION_BOOMERANG",
    "IGNORE_OVERTHINKING_OR_HEDGE",
    "REJECTED_AT_AUDIT",
})
NON_FACT_REJECTION_TAGS = frozenset({
    "DEFENSIVE_HEDGING_TRAP",
    "OVERTHINKING_NITPICK",
    "LOW_ROI_SWEEP",
})
NO_OP_PLANS = frozenset({
    "",
    "none",
    "none.",
    "none (0 edits)",
    "none (0 edits).",
    "0 edits",
    "0 edits.",
    "discard",
    "ignore",
    "无（0 字修改）",
    "0 字修改",
})

EN_HEDGE_RE = re.compile(
    r"(?:(?-i:\bmay\b)|\b(?:might|could|perhaps|possibly|potentially|somewhat|preliminar(?:y|ily)|"
    r"arguably|tentatively|modestly|conceivably|appear(?:s)?\s+to|seem(?:s)?\s+to|"
    r"tend(?:s)?\s+to|to\s+(?:some|a\s+certain)\s+extent|"
    r"under\s+certain\s+(?:specific\s+|constrained\s+)?(?:conditions|settings|regimes|configurations))\b)",
    re.IGNORECASE,
)

ZH_HEDGE_RE = re.compile(
    r"(?:在(?:一定|某种)(?:程度|意义|范围)上|在(?:部分)?特定(?:受限)?(?:实验)?(?:条件|设定|配置|场景)下|"
    r"或许|可能|似乎|有望|初步(?:暗示|表明|显示)?|较为有效)"
)

MATH_IMPOSSIBILITY_CLAUSE_RE = re.compile(
    r"(?:\b(?:no|zero)\s+[A-Za-z0-9_-]+\s+(?:could|can|may|might)\s+(?:possibly|conceivably)\b|"
    r"\bcannot\s+possibly\b|理论上不可能|数学上不可能|无任何可能)",
    re.IGNORECASE,
)

SCAR_TISSUE_RE = re.compile(
    r"(?:\bit\s+(?:is\s+worth\s+noting|should\s+be\s+noted|is\s+important\s+to\s+note)\s+that\b|"
    r"\bto\s+address\s+potential\s+concerns\b|"
    r"\bnot\s+a\s+(?:silver\s+bullet|panacea)\b|"
    r"\bdo\s+not\s+claim\s+universal\s+superiority\b|"
    r"值得注意的是|需要指出的是|应当指出的是|为了回应潜在的(?:顾虑|质疑)|并非万能)",
    re.IGNORECASE,
)

SELF_UNDERMINING_RE = re.compile(
    r"(?:\bunfortunately\b|\bmerely\b|\bonly\s+achieves?\b|"
    r"\bstill\s+lags?\s+(?:far\s+)?behind\b|\blimited\s+improvement\b|"
    r"\bseverely\s+insufficient\b|"
    r"遗憾的是|仅实现|仍明显落后|效果有限|存在严重不足)",
    re.IGNORECASE,
)

CITE_CMD_RE = re.compile(
    r"\\(?:cite|Cite|citep|Citep|citet|Citet|citealt|Citealt|citealp|Citealp|"
    r"citeauthor|Citeauthor|citeyear|citeyearpar|autocite|Autocite|autocites|Autocites|"
    r"parencite|Parencite|parencites|textcite|Textcite|textcites|cites|Cites|"
    r"footcite|footcitetext|smartcite|supercite|nocite)\*?"
    r"((?:\s*\[[^\]]*\])*\s*\{[^}]+\}(?:(?:\s*\[[^\]]*\])*\s*\{[^}]+\})*)"
)
CITE_BRACE_GROUP_RE = re.compile(r"\{([^}]+)\}")
PANDOC_CITE_BLOCK_RE = re.compile(r"\[([^\[\]]*@[A-Za-z0-9_:-][^\[\]]*)\]")
PANDOC_CITE_KEY_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_:-]+)")
LABEL_CMD_RE = re.compile(r"\\label\{([^}]+)\}")
REF_CMD_RE = re.compile(
    r"\\(?:ref|cref|Cref|autoref|Autoref|eqref|pageref|nameref)\*?(?:\[[^\]]*\])*\{([^}]+)\}"
)
METRIC_CMD_RE = re.compile(r"\\Metric\{([^}]+)\}")
INLINE_MATH_RE = re.compile(
    r"(?<!\\)\$(?!\$)((?:[^$\n]|\n(?!\s*\n))+?)(?<!\\)\$|\\\((.+?)\\\)",
    re.DOTALL,
)
DISPLAY_MATH_RE = re.compile(
    r"(?:\\\[(.*?)\\\]|\$\$(.*?)\$\$|\\begin\{(?:equation|align|gather|multline)\*?\}(.*?)\\end\{(?:equation|align|gather|multline)\*?\})",
    re.DOTALL,
)
CAUSAL_VERB_RE = re.compile(
    r"\b(?:causes?|eliminates?|prevents?|guarantees?|proves?)\b",
    re.IGNORECASE,
)
NUM_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_\\])[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?:[A-Za-zµμΩ°]+(?:/[A-Za-zµμΩ°]+)?|%)?(?![A-Za-z0-9_])"
)
ATTRIB_CONTEXT_RE = re.compile(
    r"(?:\b(?:paper|manuscript|authors?|abstract|section|sec\.|table|caption|draft|"
    r"states?|claims?|writes?|asserts?|quotes?|quoted|says?|mentions?|line)\b|"
    r"原文|论文|正文|摘要|文中|作者|声称|写道|写到|提到|引述)",
    re.IGNORECASE,
)

DEFENSIVE_PLAN_RE = re.compile(
    r"(?:\b(?:soften|tone\s+down|water\s+down|add\s+qualifiers|add\s+hedges)\b|"
    r"弱化(?:表述|结论)|加(?:上|入)?限定词|降低调门)",
    re.IGNORECASE,
)

SYCOPHANCY_RE = re.compile(
    r"(?:\b(?:the\s+reviewer\s+(?:makes|raises)\s+a\s+(?:very\s+)?(?:valid|good|great|fair|strong)\s+point|"
    r"we\s+(?:fully\s+|completely\s+)?agree\s+with\s+the\s+reviewer|"
    r"this\s+is\s+a\s+very\s+reasonable\s+concern)\b|"
    r"审稿人(?:说|提)得很有道理|完全同意审稿人|确实如审稿人所言)",
    re.IGNORECASE,
)

FATAL_SELF_FALSIFICATION_RE = re.compile(
    r"(?:\b(?:worse|lower|inferior)\s+than\s+(?:(?:the\s+)?exact\s+)?(?:uniform\s+|pure\s+)?random(?:\s+expectation)?\b|"
    r"\bfails?\s+to\s+beat\s+(?:(?:the\s+)?exact\s+)?(?:uniform\s+|pure\s+)?random(?:\s+expectation)?\b|"
    r"\b(?:ties?\s+or\s+loses?\s+to|indistinguishable\s+from)\s+(?:(?:the\s+)?exact\s+)?(?:uniform\s+|pure\s+)?random(?:\s+expectation)?\b|"
    r"\bzero[- ]param(?:eter)?\s+prior\s+(?:ties\s+or\s+)?beats?\b|"
    r"\bpre[- ]existing\s+(?:round[- ]?[01]|t\s*=\s*0)\s+(?:entropy|scale)\b|"
    r"\bunstandardized\s+(?:shared\s+|fixed\s+)?temperature\b|"
    r"\bp(?:_h|_holm|_fwer)?\s*=\s*1\.00\b|"
    r"\bghost\s+(?:supplement|companion)\s+table\b|"
    r"差于(?:均匀|纯)?随机|零参数(?:先验)?(?:追平或)?击败|未标准化(?:固定)?温度|幽灵(?:附表|引用))",
    re.IGNORECASE,
)

ABSTRACT_TEX_RE = re.compile(
    r"\\begin\{abstract\}(.*?)\\end\{abstract\}", re.DOTALL | re.IGNORECASE
)
ABSTRACT_MD_RE = re.compile(
    r"(?:^|\n)#+\s*(?:Abstract|摘要)\s*\n(.*?)(?=\n#+\s|\Z)",
    re.DOTALL | re.IGNORECASE,
)
_SPECIFIC_LOCATOR_ANCHOR_RE = re.compile(
    r"(?:\b(?:abstract|intro(?:duction)?|discussion|limitations?|conclusion)\b|"
    r"\b(?:app(?:endix)?|supp(?:lement)?)\.?\s*(?:[A-Z]\d*|\d+)\b|"
    r"\b(?:sec(?:tion)?|eq(?:uation)?|tab(?:le)?|fig(?:ure)?|alg(?:orithm)?|thm|theorem|"
    r"lemma|prop(?:osition)?|cor(?:ollary)?|line|page|caption)s?\s*(?:[:.#~(]*\s*(?:S?\d+|[IVX]+\b|[A-Z]\b|\\ref))|"
    r"§\s*\d|第\s*[0-9一二三四五六七八九十]+\s*[章节部分行页]|[表图]\s*S?\d+|式\s*\(?[0-9]|摘要|引言|讨论|局限)",
    re.IGNORECASE,
)
_EXTERNAL_ONLY_ANCHOR_RE = re.compile(
    r"\b(?:unpublished|unreported|internal\s+log|local\s+script|private\s+repo|"
    r"slack|email|not\s+in\s+(?:the\s+)?(?:paper|manuscript))\b",
    re.IGNORECASE,
)
_ESCALATION_DECISION_RE = re.compile(
    r"(?:\?|？|\b(?:ask|decide|choose|confirm|clarify|whether|should|approve|sign[- ]?off|option|or)\b|"
    r"请(?:作者)?(?:确认|决定|选择|裁决)|是否)",
    re.IGNORECASE,
)
_CHURN_REVERSAL_RE = re.compile(
    r"(?:\b(?:revert|undo|remove\s+the\s+newly|delete\s+the\s+newly|restore\s+original|"
    r"roll\s*back|switch\s+back|change\s+back)\b|撤回|撤销|删掉刚|删除刚|改回|恢复原)",
    re.IGNORECASE,
)
_ABBREV_DOT_RE = re.compile(
    r"\b(e\.g|i\.e|cf|vs|et\s+al|fig|figs|eq|eqs|sec|secs|tab|tabs|app|dr|prof)\.",
    re.IGNORECASE,
)

_STARTER_LEDGER: dict[str, Any] = {
    "manuscript_title": "Streaming Residual Key Sketching for Multi-Hop Long-Context Retrieval",
    "soul_anchor": {
        "core_thesis_kabt": (
            "Score-accumulating KV eviction drops dormant multi-hop bridge keys [BUT]; "
            "streaming rank-r residual sketching recovers 99% recall at fixed memory [THEREFORE]."
        ),
        "paper_archetype": "algorithmic_mechanism",
        "appendix_vs_abstract_verified": True,
        "disclosed_limitations": [
            "Section 6 (Limitations): Evaluated on 7B-14B causal decoders up to 128k tokens; multimodal vision-language KV caches are left to future work."
        ],
        "round_index": 1,
    },
    "comments": [
        {
            "id": "C1",
            "prior_comment_id": None,
            "scope_locus": "tab:1:int4",
            "source_model": "Frontier-LRM-A",
            "summary": "Compare against an iso-byte INT4 KV quantization baseline at matched 20% memory budget.",
            "critical_audit": {
                "manuscript_fact_check": "Checked Section 4 & Table 1: baselines include H2O and SnapKV in FP16, without a uniform INT4 KV baseline at identical byte budget.",
                "premise_validity_challenge": "Tested whether INT4 could rival rank-r sketching: plausible, because INT4 keeps all token positions at lower precision rather than evicting tokens.",
                "first_order_impact": "High (>25% chance of narrowing or flipping memory-recall Pareto dominance if untested).",
                "survives_scrutiny": True,
            },
            "bucket": "DO_NOW_SUBSTANCE",
            "pathology_tag": "NONE",
            "objective_bug": False,
            "rationale": "Survived Q1-Q5: genuine competing mechanism H2 testable in ~1.5 GPU-hours.",
            "planned_action": "Run INT4 KV baseline on the 200-sample 2-hop RULER slice (~1.5 GPU-hours) and add row to Table 1.",
        },
        {
            "id": "C2",
            "prior_comment_id": None,
            "scope_locus": "sec:6:limitations",
            "source_model": "Frontier-LRM-A",
            "summary": "The paper fails to evaluate 70B+ models or multimodal video-LLM caches.",
            "critical_audit": {
                "manuscript_fact_check": "Checked Section 6 lines 412-418 & Abstract: scope is explicitly bounded to 7B-14B text decoders.",
                "premise_validity_challenge": "Subspace decay of attention keys is architectural across GQA/MHA heads; multimodal video tokens are a distinct problem domain.",
                "first_order_impact": "Zero impact on validity of the 7B-14B text-decoder mechanism claim.",
                "survives_scrutiny": False,
            },
            "bucket": "REJECTED_AT_AUDIT",
            "pathology_tag": "LIMITATION_BOOMERANG",
            "manuscript_evidence_anchor": "Section 6, lines 412-418 & Abstract",
            "objective_bug": False,
            "rationale": "Failed Q3 (Limitation Boomerang): weaponizes an already-transparent boundary.",
            "planned_action": "None (0 edits).",
        },
        {
            "id": "C3",
            "prior_comment_id": None,
            "scope_locus": "abstract:recall_claim",
            "source_model": "Frontier-LRM-B",
            "summary": "Claims in the Abstract are too strong; replace 'recovers 99.1% recall' with 'may preliminarily help mitigate recall loss under certain configurations'.",
            "critical_audit": {
                "manuscript_fact_check": "Checked Table 1: 99.1% recall is the exact macro-mean across 5 seeds on RULER-128k.",
                "premise_validity_challenge": "Reviewer conflates precision scoping with epistemic timidity; exact numbers on stated benchmarks are factual, not overclaims.",
                "first_order_impact": "Negative impact: obeying would inject stacked hedges and obscure empirical effect size.",
                "survives_scrutiny": False,
            },
            "bucket": "REJECTED_AT_AUDIT",
            "pathology_tag": "DEFENSIVE_HEDGING_TRAP",
            "manuscript_evidence_anchor": "Table 1 (RULER-128k 5-seed macro-mean)",
            "objective_bug": False,
            "rationale": "Failed Q2 & Q5: formalist hedging demand that would degrade prose clarity.",
            "planned_action": "None (0 edits).",
        },
    ],
}


_NEGATION_PREFIX_RE = re.compile(
    r"(?:\b(?:no|not|never|neither|nor|without\s+any|free\s+of|verified\s+absent)\b|并无|未发现|不存在|并非)"
    r"(?!\s*(?:to\s+)?(?:note|mention|disclose|report|acknowledge|admit)\b)\s*(?:[A-Za-z_]+\s+){0,3}$",
    re.IGNORECASE,
)
_URL_CMD_SPAN_RE = re.compile(r"\\(?:url|href)\{[^{}]*\}")
_LATEX_DOC_HINT_RE = re.compile(
    r"\\(?:documentclass|begin\{|end\{|section\*?\{|cite\w*\{|label\{|ref\{|Metric\{)"
)
_AUTHOR_YEAR_REVIEW_RE = re.compile(
    r"(?<![\w])([A-Z\u00C0-\u017F][a-zA-Z\u00C0-\u017F'`-]{1,28})"
    r"(?:\s+(?:et\s+al\.?|and\s+[A-Z\u00C0-\u017F][a-zA-Z\u00C0-\u017F'`-]{1,28}))?"
    r"\s*\(((?:19|20)\d{2}[a-z]?)\)"
)
_AUTHOR_STOPWORDS = frozenset({
    "In", "On", "At", "To", "By", "Of", "As", "Or", "If", "We", "It", "No", "An", "Vs", "Eq",
    "Table", "Figure", "Section", "Appendix", "Equation", "Algorithm", "Theorem",
    "Lemma", "Proposition", "Corollary", "Protocol", "Round", "Stage", "Model",
    "Dataset", "Benchmark", "Baseline", "Method", "January", "February", "March",
    "April", "May", "June", "July", "August", "September", "October", "November", "December",
})
_TRANSLIT_MAP = str.maketrans({
    "ø": "o",
    "Ø": "o",
    "ł": "l",
    "Ł": "l",
    "đ": "d",
    "Đ": "d",
})


def _fold_author_ascii(raw: str) -> str:
    """Folds LaTeX accent commands and European letters (`ø`, `ł`, `ß`, `{\"u}`) to lowercase ASCII."""
    cleaned = re.sub(r"\\[\"'`^~=.uvHckbdrt]\s*\{?\s*([A-Za-z])\s*\}?", r"\1", raw)
    cleaned = re.sub(r"\{\\ss\}|\\ss\b", "ss", cleaned)
    cleaned = re.sub(r"\{\\([oOlL])\}|\\([oOlL])\b", lambda m: (m.group(1) or m.group(2) or ""), cleaned)
    cleaned = cleaned.replace("ß", "ss").translate(_TRANSLIT_MAP).replace("{", "").replace("}", "")
    return unicodedata.normalize("NFKD", cleaned.lower()).encode("ascii", "ignore").decode("ascii")


def _has_affirmative_self_falsification(text: str) -> bool:
    """Returns True when text contains an un-negated self-falsification indicator."""
    for match in FATAL_SELF_FALSIFICATION_RE.finditer(text):
        prefix = text[max(0, match.start() - 40) : match.start()]
        if not _NEGATION_PREFIX_RE.search(prefix):
            return True
    return False


def _mask_urls_in_line(raw: str) -> tuple[str, list[str]]:
    """Masks LaTeX `\\url{...}` / `\\href{...}` spans in a single line without loop closures."""
    stash: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        stash.append(match.group(0))
        return f"@@URLSPAN{len(stash) - 1}@@"

    return _URL_CMD_SPAN_RE.sub(_repl, raw), stash


def strip_comments(text: str, *, is_tex: bool = True) -> str:
    """Strips unescaped LaTeX `%` comments when `is_tex=True`, preserving URLs and Markdown `%`."""
    if not is_tex:
        return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    cleaned_lines: list[str] = []
    for raw in text.splitlines():
        masked, stash = _mask_urls_in_line(raw)
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@URLSPAN{idx}@@", orig)
        cleaned_lines.append(stripped)
    return "\n".join(cleaned_lines)


def count_units(text: str) -> int:
    """Counts English words plus CJK characters for bilingual density metrics."""
    en_words = len(re.findall(r"[A-Za-z0-9_]+", text))
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    return max(1, en_words + cjk_chars)


def count_hedges(text: str) -> int:
    """Counts total English and Chinese epistemic hedge matches outside impossibility theorems."""
    filtered = MATH_IMPOSSIBILITY_CLAUSE_RE.sub(" ", text)
    return len(EN_HEDGE_RE.findall(filtered)) + len(ZH_HEDGE_RE.findall(filtered))


def extract_abstract(text: str) -> str:
    """Extracts LaTeX or Markdown abstract text if present."""
    tex_match = ABSTRACT_TEX_RE.search(text)
    if tex_match:
        return tex_match.group(1)
    md_match = ABSTRACT_MD_RE.search(text)
    return md_match.group(1) if md_match else ""


_CLAUSE_SPLIT_RE = re.compile(r"(?:(?<!\d)\.(?!\d)|[!;?。！？；]|\n\s*\n)+")


def split_clauses(line: str) -> list[str]:
    """Splits prose into sentence/clause spans while protecting `e.g.`, `i.e.`, and decimals."""
    protected = _ABBREV_DOT_RE.sub(lambda m: f"{m.group(1)}@@DOT@@", line)
    collapsed = re.sub(r"[ \t]*\n[ \t]*", " ", protected)
    return [
        seg.replace("@@DOT@@", ".").strip()
        for seg in _CLAUSE_SPLIT_RE.split(collapsed)
        if seg.strip()
    ]


def split_clauses_with_lines(text: str) -> list[tuple[int, str]]:
    """Splits full multi-line text into `(1_indexed_line, clause)` tuples preserving source lines."""
    protected = _ABBREV_DOT_RE.sub(lambda m: f"{m.group(1)}@@DOT@@", text)
    out: list[tuple[int, str]] = []
    pos = 0
    for match in re.finditer(_CLAUSE_SPLIT_RE.pattern + r"|\Z", protected):
        raw_span = protected[pos : match.start()]
        pos = match.end()
        if not raw_span.strip():
            continue
        lead_ws = len(raw_span) - len(raw_span.lstrip())
        start_offset = match.start() - len(raw_span) + lead_ws
        lineno = protected.count("\n", 0, max(0, start_offset)) + 1
        collapsed = re.sub(r"[ \t]*\n[ \t]*", " ", raw_span).replace("@@DOT@@", ".").strip()
        if collapsed:
            out.append((lineno, collapsed))
    return out


def audit_added_lines(added_lines: Sequence[tuple[int, str]]) -> list[dict[str, Any]]:
    """Scans newly added/modified lines in `after` for stacked hedges and scar tissue."""
    findings: list[dict[str, Any]] = []
    for lineno, line in added_lines:
        for clause in split_clauses(line):
            if MATH_IMPOSSIBILITY_CLAUSE_RE.search(clause):
                continue
            hits = [m.group(0) for m in EN_HEDGE_RE.finditer(clause)] + [
                m.group(0) for m in ZH_HEDGE_RE.finditer(clause)
            ]
            if len(hits) >= 2:
                findings.append({
                    "line": lineno,
                    "severity": "ERROR",
                    "code": "STACKED_HEDGE_CHAIN",
                    "matches": hits,
                    "excerpt": clause[:160],
                    "message": (
                        f"Clause stacks {len(hits)} epistemic hedges ({', '.join(hits)}); "
                        "replace qualifier soup with an exact domain/numeric scope."
                    ),
                })
        scar = SCAR_TISSUE_RE.search(line)
        if scar:
            findings.append({
                "line": lineno,
                "severity": "WARNING",
                "code": "APOLOGETIC_SCAR_TISSUE",
                "matches": [scar.group(0)],
                "excerpt": line.strip()[:160],
                "message": (
                    f"Reviewer-appeasement meta-discourse `{scar.group(0)}` disrupts "
                    "reader flow; state facts directly or confine boundaries to Limitations."
                ),
            })
        underm = SELF_UNDERMINING_RE.search(line)
        if underm:
            findings.append({
                "line": lineno,
                "severity": "WARNING",
                "code": "SELF_UNDERMINING_PHRASE",
                "matches": [underm.group(0)],
                "excerpt": line.strip()[:160],
                "message": (
                    f"Self-undermining phrasing `{underm.group(0)}` weakens valid findings; "
                    "state exact regime trade-offs neutrally instead."
                ),
            })
    return findings


def _fold_text(text: str) -> str:
    """Applies NFKC normalization and folds Unicode minus/dash variants to ASCII `-`."""
    norm = unicodedata.normalize("NFKC", text)
    return norm.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")


def _extract_invariant_counters(
    clean_text: str, protected_terms: Sequence[str]
) -> dict[str, collections.Counter[str]]:
    """Extracts separate multisets of citations, labels, refs, metrics, math, numbers, and terms."""
    folded = _fold_text(clean_text)
    cites: collections.Counter[str] = collections.Counter()
    for m_cite in CITE_CMD_RE.finditer(folded):
        for grp in CITE_BRACE_GROUP_RE.findall(m_cite.group(1)):
            for raw_k in grp.split(","):
                ck = raw_k.strip()
                if ck and ck != "*":
                    cites[ck] += 1
    for m_pb in PANDOC_CITE_BLOCK_RE.finditer(folded):
        for m_pk in PANDOC_CITE_KEY_RE.finditer(m_pb.group(1)):
            cites[m_pk.group(1).strip()] += 1

    labels = collections.Counter(
        m.group(1).strip() for m in LABEL_CMD_RE.finditer(folded) if m.group(1).strip()
    )
    refs: collections.Counter[str] = collections.Counter()
    for m_ref in REF_CMD_RE.finditer(folded):
        for rk in m_ref.group(1).split(","):
            if rk.strip():
                refs[rk.strip()] += 1
    metrics = collections.Counter(
        m.group(1).strip() for m in METRIC_CMD_RE.finditer(folded) if m.group(1).strip()
    )
    without_display = DISPLAY_MATH_RE.sub(" ", folded)
    inline_math = collections.Counter(
        re.sub(r"\s+", "", (m.group(1) or m.group(2) or ""))
        for m in INLINE_MATH_RE.finditer(without_display)
        if (m.group(1) or m.group(2) or "").strip()
    )
    for m_dm in DISPLAY_MATH_RE.finditer(folded):
        dm_body = re.sub(r"\s+", "", (m_dm.group(1) or m_dm.group(2) or m_dm.group(3) or ""))
        if dm_body:
            inline_math[f"display:{dm_body}"] += 1
    stripped = re.sub(
        r"\\(?:[A-Za-z]*cite[A-Za-z]*|label|ref|cref|Cref|autoref|Autoref|eqref|pageref|nameref|Metric)\*?(?:\s*\[[^\]]*\])*(?:\s*\{[^}]*\})+",
        " ",
        folded,
    ).replace(r"\%", "%")
    nums = collections.Counter(
        m.group(0).replace(",", "") for m in NUM_TOKEN_RE.finditer(stripped)
    )
    prot: collections.Counter[str] = collections.Counter()
    low_str = folded.lower()
    for term in protected_terms:
        clean_t = _fold_text(term).strip().lower()
        if clean_t:
            prot[clean_t] = low_str.count(clean_t)
    causal = collections.Counter(m.group(0).lower() for m in CAUSAL_VERB_RE.finditer(stripped))
    return {
        "citations": cites,
        "labels": labels,
        "refs": refs,
        "metrics": metrics,
        "inline_math": inline_math,
        "numbers": nums,
        "protected": prot,
        "causal": causal,
    }


def compute_token_conservation(
    clean_before: str,
    clean_after: str,
    protected_terms: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Computes before-vs-after multiset conservation across distinct scientific token namespaces."""
    pterms = [t.strip() for t in (protected_terms or ()) if str(t).strip()]
    cb = _extract_invariant_counters(clean_before, pterms)
    ca = _extract_invariant_counters(clean_after, pterms)
    dropped_cites = sorted((cb["citations"] - ca["citations"]).elements())
    dropped_labels = sorted((cb["labels"] - ca["labels"]).elements())
    dropped_refs = sorted((cb["refs"] - ca["refs"]).elements())
    dropped_metrics = sorted((cb["metrics"] - ca["metrics"]).elements())
    dropped_math = sorted((cb["inline_math"] - ca["inline_math"]).elements())
    removed_nums = sorted((cb["numbers"] - ca["numbers"]).elements())
    added_nums = sorted((ca["numbers"] - cb["numbers"]).elements())
    dropped_prot = sorted(
        t
        for t in pterms
        if ca["protected"][_fold_text(t).lower()] < cb["protected"][_fold_text(t).lower()]
    )
    return {
        "dropped_citations": dropped_cites,
        "dropped_labels": dropped_labels,
        "dropped_refs": dropped_refs,
        "dropped_metrics": dropped_metrics,
        "dropped_inline_math": dropped_math[:20],
        "removed_numbers": removed_nums[:40],
        "added_numbers": added_nums[:40],
        "dropped_protected_terms": dropped_prot,
        "causal_verb_delta": sum(ca["causal"].values()) - sum(cb["causal"].values()),
    }


def _macro_diff_warnings(
    clean_before: str,
    clean_after: str,
    units_before: int,
    units_after: int,
    density_before: float,
    density_after: float,
) -> list[dict[str, Any]]:
    """Checks document-level hedge surges, abstract dilution, and prose bloat."""
    warnings: list[dict[str, Any]] = []
    density_delta = round(density_after - density_before, 3)
    length_growth_pct = round(100.0 * (units_after - units_before) / units_before, 2)

    if units_after >= 80 and density_delta > 0.40 and count_hedges(clean_after) > count_hedges(clean_before):
        warnings.append({
            "line": 1,
            "severity": "WARNING",
            "code": "HEDGE_DENSITY_SURGE",
            "matches": [],
            "excerpt": "",
            "message": (
                f"Overall hedge density jumped by +{density_delta:.2f} per 100 units "
                f"({density_before:.2f} -> {density_after:.2f}); check for defensive over-editing."
            ),
        })

    abs_before = extract_abstract(clean_before)
    abs_after = extract_abstract(clean_after)
    if abs_after and count_hedges(abs_after) > count_hedges(abs_before):
        warnings.append({
            "line": 1,
            "severity": "WARNING",
            "code": "ABSTRACT_HOOK_HEDGED",
            "matches": [],
            "excerpt": abs_after.strip()[:160],
            "message": (
                "Revision injected new epistemic hedges into the Abstract; keep Abstract "
                "claims crisp and scope via concrete nouns/numbers instead."
            ),
        })

    if units_before >= 250 and length_growth_pct > 12.0:
        warnings.append({
            "line": 1,
            "severity": "WARNING",
            "code": "PROSE_BLOAT_SURGE",
            "matches": [],
            "excerpt": "",
            "message": (
                f"Manuscript grew by +{length_growth_pct:.1f}% ({units_before} -> {units_after} units); "
                "verify edits did not bolt on defensive patch paragraphs."
            ),
        })
    return warnings


def _check_invariant_lock_finding(
    conservation: Mapping[str, Any], lock_invariants: bool
) -> list[dict[str, Any]]:
    """Builds an ERROR finding when `lock_invariants=True` and locked tokens drifted."""
    if not lock_invariants:
        return []
    drifted = (
        list(conservation["dropped_citations"])
        + list(conservation["dropped_labels"])
        + list(conservation["dropped_refs"])
        + list(conservation["dropped_metrics"])
        + list(conservation["dropped_inline_math"][:6])
        + list(conservation["dropped_protected_terms"])
        + list(conservation["removed_numbers"][:8])
        + list(conservation["added_numbers"][:8])
    )
    if not drifted:
        return []
    return [{
        "line": 1,
        "severity": "ERROR",
        "code": "INVARIANT_TOKEN_DRIFT",
        "matches": drifted,
        "excerpt": "",
        "message": "Revision dropped or mutated locked citations, labels, refs, metrics, math, numbers, or protected terms.",
    }]


def _new_language_findings(before: str, after: str) -> list[dict[str, Any]]:
    """Compares clause-level findings as multisets, preserving repeated and intensified chains."""
    def signature(finding: Mapping[str, Any]) -> tuple[str, tuple[str, ...]]:
        return finding["code"], tuple(re.sub(r"\s+", " ", hit.casefold()) for hit in finding["matches"])

    old = collections.Counter(signature(f) for f in audit_added_lines(split_clauses_with_lines(before)))
    novel: list[dict[str, Any]] = []
    for finding in audit_added_lines(split_clauses_with_lines(after)):
        key = signature(finding)
        if old[key]:
            old[key] -= 1
        else:
            novel.append(finding)
    return novel


def _compute_bilingual_hedge_metrics(clean_before: str, clean_after: str) -> dict[str, Any]:
    """Computes combined, English-word, and Chinese-character hedge density metrics."""
    units_before, units_after = count_units(clean_before), count_units(clean_after)
    hedges_before, hedges_after = count_hedges(clean_before), count_hedges(clean_after)
    density_before = round(100.0 * hedges_before / units_before, 3)
    density_after = round(100.0 * hedges_after / units_after, 3)
    filt_b = MATH_IMPOSSIBILITY_CLAUSE_RE.sub(" ", clean_before)
    filt_a = MATH_IMPOSSIBILITY_CLAUSE_RE.sub(" ", clean_after)
    en_words_b = max(1, len(re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", filt_b)))
    en_words_a = max(1, len(re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", filt_a)))
    zh_chars_b = max(1, len(re.findall(r"[\u4e00-\u9fff]", filt_b)))
    zh_chars_a = max(1, len(re.findall(r"[\u4e00-\u9fff]", filt_a)))
    en_hedges_b, en_hedges_a = len(EN_HEDGE_RE.findall(filt_b)), len(EN_HEDGE_RE.findall(filt_a))
    zh_hedges_b, zh_hedges_a = len(ZH_HEDGE_RE.findall(filt_b)), len(ZH_HEDGE_RE.findall(filt_a))
    return {
        "units_before": units_before,
        "units_after": units_after,
        "length_growth_pct": round(100.0 * (units_after - units_before) / units_before, 2),
        "hedges_before": hedges_before,
        "hedges_after": hedges_after,
        "hedge_density_per_100_before": density_before,
        "hedge_density_per_100_after": density_after,
        "combined_hedge_density_per_100_units_before": density_before,
        "combined_hedge_density_per_100_units_after": density_after,
        "en_hedge_density_per_100_words_before": round(100.0 * en_hedges_b / en_words_b, 3),
        "en_hedge_density_per_100_words_after": round(100.0 * en_hedges_a / en_words_a, 3),
        "zh_hedge_density_per_100_chars_before": round(100.0 * zh_hedges_b / zh_chars_b, 3),
        "zh_hedge_density_per_100_chars_after": round(100.0 * zh_hedges_a / zh_chars_a, 3),
        "hedge_density_delta": round(density_after - density_before, 3),
    }


def run_diff_audit(
    before_text: str,
    after_text: str,
    lock_invariants: bool = False,
    protected_terms: Sequence[str] | None = None,
    *,
    is_tex: bool | None = None,
) -> dict[str, Any]:
    """Compares `before` and `after` drafts for hedging surges, soul dilution, and token drift."""
    tex_mode = (
        bool(_LATEX_DOC_HINT_RE.search(f"{before_text}\n{after_text}"))
        if is_tex is None
        else is_tex
    )
    clean_before = strip_comments(before_text, is_tex=tex_mode)
    clean_after = strip_comments(after_text, is_tex=tex_mode)
    metrics = _compute_bilingual_hedge_metrics(clean_before, clean_after)

    findings = _new_language_findings(clean_before, clean_after)
    findings.extend(
        _macro_diff_warnings(
            clean_before,
            clean_after,
            metrics["units_before"],
            metrics["units_after"],
            metrics["hedge_density_per_100_before"],
            metrics["hedge_density_per_100_after"],
        )
    )
    conservation = compute_token_conservation(clean_before, clean_after, protected_terms)
    findings.extend(_check_invariant_lock_finding(conservation, lock_invariants))
    unified_preview = list(
        difflib.unified_diff(
            clean_before.splitlines(), clean_after.splitlines(),
            fromfile="before", tofile="after", lineterm="", n=1,
        )
    )[:40]
    errors = sum(1 for f in findings if f["severity"] == "ERROR")
    warnings = sum(1 for f in findings if f["severity"] == "WARNING")
    return {
        "clean": errors == 0 and warnings == 0,
        "metrics": metrics,
        "token_conservation": conservation,
        "counts": {"errors": errors, "warnings": warnings},
        "findings": findings,
        "diff_preview": unified_preview,
    }


def _normalize_for_quote_match(text: str, *, is_tex: bool = True) -> str:
    """Normalizes LaTeX/Markdown text while preserving relational math operators (`<`, `>`, `<=`, `>=`, `!=`)."""
    folded = _fold_text(strip_comments(text, is_tex=is_tex))
    folded = folded.replace(r"\%", "%").replace("---", "-").replace("--", "-").replace("~", " ")
    for tex_op, sym in (
        (r"\leq", " <= "),
        (r"\le", " <= "),
        (r"\geq", " >= "),
        (r"\ge", " >= "),
        (r"\neq", " != "),
        (r"\ne", " != "),
        (r"\lt", " < "),
        (r"\gt", " > "),
        (r"\pm", " +- "),
        (r"\times", " x "),
        ("≤", " <= "),
        ("≥", " >= "),
        ("≠", " != "),
    ):
        folded = re.sub(re.escape(tex_op) + (r"\b" if tex_op.startswith("\\") else ""), sym, folded)
    folded = re.sub(r"\\(?:textbf|textit|emph|texttt|textrm)\{([^{}]*)\}", r"\1", folded)
    folded = re.sub(r"\\[A-Za-z]+\*?", " ", folded)
    folded = re.sub(r"[{}$`*_]+", " ", folded)
    return re.sub(r"\s+", " ", folded).strip().lower()


def _compact_cjk_preserving_ops(norm_text: str) -> str:
    """Compacts CJK text while preserving decimal points, signs and mathematical operators."""
    return re.sub(r"[^\w<>=!+\-%/.]+", "", norm_text, flags=re.UNICODE).replace("_", "")


def _bib_author_year_fields(entry: str) -> dict[str, str]:
    """Reads top-level fields, keeping quoted names and nested title braces intact."""
    fields: dict[str, str] = {}
    depth = 0
    start = 0
    quoted = escaped = False
    for i, char in enumerate(entry + ","):
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "{":
            depth += 1
        elif char == "}" and depth:
            depth -= 1
        elif not depth and char == '"':
            quoted = not quoted
        elif not depth and not quoted and char in ",})":
            key, sep, value = entry[start:i].partition("=")
            if sep and key.strip().lower() in {"author", "editor", "year"}:
                fields[key.strip().lower()] = value.strip(' \t\r\n{}"')
            start = i + 1
            if char != ",":
                break
    return fields


def _author_year_is_grounded(s_ascii: str, y_digits: str, ms_ascii: str, bib_raw: str) -> bool:
    """Verifies a paired author and year field or an explicit author-year prose citation."""
    if not s_ascii:
        return False
    surname = rf"\b{re.escape(s_ascii)}\b"
    year = rf"{re.escape(y_digits)}[a-z]?"
    for block in re.split(r"@\w+\s*[{(]", bib_raw)[1:]:
        fields = _bib_author_year_fields(block)
        authors = " ".join(fields.get(field, "") for field in ("author", "editor"))
        if re.search(surname, _fold_author_ascii(authors)) and re.fullmatch(year, fields.get("year", "")):
            return True
    return bool(re.search(rf"{surname}(?:\s+et\s+al\.?)?[\s,~]*\(?\s*{year}\b", ms_ascii))


def _extract_unverified_author_years(
    review_text: str, manuscript_tex: str, bib_text: str
) -> list[dict[str, str]]:
    """Detects `Author (Year)` / `Author et al. (Year)` review citations absent from manuscript/bib."""
    unverified: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    ms_ascii = _fold_author_ascii(manuscript_tex)
    for am in _AUTHOR_YEAR_REVIEW_RE.finditer(review_text):
        surname, year = am.group(1), am.group(2)
        if surname in _AUTHOR_STOPWORDS:
            continue
        s_ascii = _fold_author_ascii(surname)
        key = (s_ascii or surname.lower(), year.lower())
        if key in seen:
            continue
        seen.add(key)
        if _author_year_is_grounded(s_ascii, year[:4], ms_ascii, bib_text):
            continue
        unverified.append({
            "citation": am.group(0),
            "author": surname,
            "year": year,
            "code": "UNVERIFIED_AUTHOR_YEAR_CITATION",
        })
    return unverified


def _quote_in_text(quote: str, text: str) -> bool:
    """Avoids matching a decimal prefix, suffix, or a fraction of a longer number."""
    if not quote:
        return False
    left = r"(?<![0-9.+-])" if quote[0].isdigit() else ""
    right = r"(?!\d|\.\d|%)" if quote[-1].isdigit() else ""
    return bool(re.search(left + re.escape(quote) + right, text))


def verify_external_review(
    review_text: str,
    manuscript_tex: str,
    bib_text: str = "",
    *,
    bib_provided: bool = False,
    is_tex: bool | None = None,
) -> dict[str, Any]:
    """Cross-checks external AI review quotes and recommended citations against manuscript truth."""
    tex_mode = bool(_LATEX_DOC_HINT_RE.search(manuscript_tex)) if is_tex is None else is_tex
    norm_ms = _normalize_for_quote_match(manuscript_tex, is_tex=tex_mode)
    norm_ms_cjk = _compact_cjk_preserving_ops(norm_ms)
    combined_bib_tex = f"{manuscript_tex}\n{bib_text}".lower()
    unverified_quotes: list[dict[str, str]] = []
    quote_re = re.compile(r'(?:"([^"]{1,260})"|“([^”]{1,260})”|「([^」]{1,260})」)')
    for qm in quote_re.finditer(review_text):
        raw_q = (qm.group(1) or qm.group(2) or qm.group(3) or "").strip()
        if "\n\n" in raw_q:
            continue
        ctx_lo = max(0, qm.start() - 70)
        ctx_hi = min(len(review_text), qm.end() + 50)
        context = review_text[ctx_lo:ctx_hi]
        if not ATTRIB_CONTEXT_RE.search(context):
            continue
        norm_q = _normalize_for_quote_match(raw_q, is_tex=False)
        cjk_len = len(re.findall(r"[\u4e00-\u9fff]", norm_q))
        numeric_quote = bool(re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)%?", norm_q))
        is_substantive = len(norm_q.split()) >= 4 or cjk_len >= 6 or numeric_quote
        matched = _quote_in_text(norm_q, norm_ms) or (
            cjk_len >= 6 and _quote_in_text(_compact_cjk_preserving_ops(norm_q), norm_ms_cjk)
        )
        if is_substantive and not matched:
            unverified_quotes.append({
                "quoted_text": re.sub(r"\s+", " ", raw_q),
                "context": re.sub(r"\s+", " ", context).strip()[:160],
                "code": "UNVERIFIED_REVIEWER_QUOTE",
            })

    ext_ids = sorted({
        raw_id.rstrip(".,;:)")
        for raw_id in re.findall(
            r"(?:arXiv:\d{4}\.\d{4,5}|10\.\d{4,9}/[^\s,;)\]\"'>]+)",
            review_text,
            flags=re.IGNORECASE,
        )
    })
    already_cited = [eid for eid in ext_ids if eid.lower().replace("arxiv:", "") in combined_bib_tex]
    needs_bib_verify = [eid for eid in ext_ids if eid not in already_cited]
    unverified_ay = _extract_unverified_author_years(review_text, manuscript_tex, bib_text)
    check_novel_ids = bib_provided or bool(bib_text.strip())
    is_clean = (
        len(unverified_quotes) == 0
        and len(already_cited) == 0
        and len(unverified_ay) == 0
        and (not check_novel_ids or len(needs_bib_verify) == 0)
    )
    return {
        "clean": is_clean,
        "unverified_reviewer_quotes": unverified_quotes,
        "unverified_author_year_citations": unverified_ay,
        "already_cited_in_manuscript": already_cited,
        "external_recommended_ids_to_verify": needs_bib_verify,
    }


def _issue(code: str, message: str, severity: str = "ERROR") -> dict[str, str]:
    """Builds a standardized triage diagnostic entry."""
    return {"severity": severity, "code": code, "message": message}


def _audit_critical_scrutiny_block(
    item: Mapping[str, Any], cid: str, bucket: str
) -> list[dict[str, str]]:
    """Enforces Stage-A per-comment critical cross-examination BEFORE Stage-B planning."""
    crit = item.get("critical_audit")
    if not isinstance(crit, Mapping):
        return [_issue(
            "MISSING_CRITICAL_AUDIT",
            f"Comment `{cid}` lacks a `critical_audit` block; interrogate every comment against manuscript facts and premise validity BEFORE planning actions.",
        )]

    fact_chk = str(crit.get("manuscript_fact_check") or "").strip()
    prem_chk = str(crit.get("premise_validity_challenge") or "").strip()
    impact_chk = str(crit.get("first_order_impact") or "").strip()
    survives = crit.get("survives_scrutiny")
    fields = ("manuscript_fact_check", "premise_validity_challenge", "first_order_impact")
    if (not all(isinstance(crit.get(key), str) for key in fields)
            or len(fact_chk) < 20 or len(prem_chk) < 20 or len(impact_chk) < 10 or not isinstance(survives, bool)):
        return [_issue(
            "MISSING_CRITICAL_AUDIT",
            f"Comment `{cid}` has incomplete `critical_audit` fields; require substantive `manuscript_fact_check`, `premise_validity_challenge`, `first_order_impact`, and boolean `survives_scrutiny`.",
        )]

    issues: list[dict[str, str]] = []
    combined_reasoning = " ".join(
        str(x)
        for x in (
            fact_chk,
            prem_chk,
            crit.get("scope_boundary_check", ""),
            impact_chk,
            crit.get("soul_hedging_risk", ""),
            item.get("rationale", ""),
        )
    )
    if SYCOPHANCY_RE.search(combined_reasoning):
        issues.append(_issue(
            "SYCOPHANTIC_AGREEMENT_PHRASE",
            f"Comment `{cid}` contains reflexive sycophancy; replace polite agreement with concrete verification.",
        ))

    raw_plan = str(item.get("planned_action") or "").strip()
    plan_norm = raw_plan.lower()
    if bucket == "ESCALATE_TO_AUTHOR":
        if (
            len(plan_norm) < 12
            or plan_norm in NO_OP_PLANS
            or not _ESCALATION_DECISION_RE.search(raw_plan)
        ):
            issues.append(_issue(
                "MISSING_ESCALATION_QUESTION",
                f"Comment `{cid}` is in `ESCALATE_TO_AUTHOR` and requires an explicit author decision question in `planned_action` (`?` or `Ask/Decide/Choose/Whether`).",
            ))
        return issues
    if bucket in ACCEPTED_BUCKETS and not survives:
        issues.append(_issue("UNAUDITED_ACCEPTANCE", f"Comment `{cid}` is in `{bucket}` despite `survives_scrutiny=false`."))
    if survives and bucket in VALID_BUCKETS and bucket not in ACCEPTED_BUCKETS:
        issues.append(_issue(
            "SURVIVING_COMMENT_IN_REJECTED_BUCKET",
            f"Comment `{cid}` passed Stage-A scrutiny (`survives_scrutiny=true`) yet was placed in `{bucket}`; assign an accepted bucket or set `survives_scrutiny=false`.",
        ))
    if not survives and (bucket in ACCEPTED_BUCKETS or plan_norm not in NO_OP_PLANS):
        issues.append(_issue(
            "COMPROMISE_EDIT_ON_REJECTED_COMMENT",
            f"Comment `{cid}` failed Stage-A scrutiny (`survives_scrutiny=false`) but still proposes an action (`{item.get('planned_action')}`); enforce 0 compromise edits.",
        ))
    return issues


def _audit_contest_and_comprehension_rules(
    item: Mapping[str, Any], cid: str, bucket: str
) -> list[dict[str, str]]:
    """Enforces uncontestable comprehension gaps and specific in-manuscript anchors on CONTEST."""
    issues: list[dict[str, str]] = []
    ptag = str(item.get("pathology_tag") or item.get("pathology") or "").strip().upper()
    disp = str(item.get("disposition") or "").strip().upper()
    crit = item.get("critical_audit") if isinstance(item.get("critical_audit"), Mapping) else {}
    survives = crit.get("survives_scrutiny")

    if ptag == "COMPREHENSION_GAP" and (
        disp == "CONTEST" or bucket not in {"CLARIFY_STRUCTURALLY", "ESCALATE_TO_AUTHOR"}
        or (bucket == "CLARIFY_STRUCTURALLY" and survives is False)
    ):
        issues.append(_issue(
            "ILLEGAL_CONTEST_OF_COMPREHENSION_GAP",
            f"Comment `{cid}` is tagged `COMPREHENSION_GAP` yet contested or rejected (`{bucket}`); clarify exposition structurally instead of contesting a cold-start reader comprehension gap.",
        ))

    if disp == "CONTEST" and bucket not in SETTLED_BUCKETS:
        issues.append(_issue(
            "INCOMPATIBLE_CONTEST_BUCKET",
            f"Comment {cid} cannot be contested in {bucket}. Reject with a locator or escalate without CONTEST.",
        ))
    needs_anchor = (
        ptag in {"PHANTOM_OR_MISREAD", "ALREADY_ADDRESSED_IN_TEXT", "LIMITATION_BOOMERANG"}
        or disp == "CONTEST"
        or (bucket == "REJECTED_AT_AUDIT" and ptag not in NON_FACT_REJECTION_TAGS)
    )
    if disp == "CONTEST" or (needs_anchor and bucket in SETTLED_BUCKETS):
        anchor = str(item.get("manuscript_evidence_anchor") or "").strip()
        if (
            not isinstance(item.get("manuscript_evidence_anchor"), str)
            or _EXTERNAL_ONLY_ANCHOR_RE.search(anchor)
            or not _SPECIFIC_LOCATOR_ANCHOR_RE.search(anchor)
        ):
            issues.append(_issue(
                "UNANCHORED_CONTEST_REJECTION",
                f"Comment `{cid}` contested/rejected as `{ptag or disp or bucket}` requires a specific in-manuscript `manuscript_evidence_anchor` (e.g., `Section 3.2, Eq. (4)` or `Table 1`, never a bare noun or unpublished local note); route external facts to `ESCALATE_TO_AUTHOR`.",
            ))
    return issues


def _strict_opt_bool(
    item: Mapping[str, Any], key: str, cid: str, issues: list[dict[str, str]]
) -> bool:
    """Validates an optional boolean ledger field, flagging string booleans like `'false'`."""
    raw = item.get(key)
    if raw is None:
        return False
    if not isinstance(raw, bool):
        issues.append(_issue("INVALID_BOOLEAN_FIELD", f"Comment `{cid}` field `{key}` must be a JSON boolean, got {raw!r}."))
        return False
    return raw


def _audit_single_comment(
    item: Any, round_idx: int, by_bucket: dict[str, int]
) -> list[dict[str, str]]:
    """Validates one triaged review comment across Stage A and Stage B."""
    if not isinstance(item, Mapping):
        return [_issue("INVALID_COMMENT_ENTRY", f"Each entry in `comments` must be a JSON object, got {type(item).__name__}.")]
    raw_id = item.get("id")
    raw_sum = item.get("summary")
    cid = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else "unnamed"
    bucket = item.get("bucket").strip() if isinstance(item.get("bucket"), str) else ""
    ptag = str(item.get("pathology_tag") or item.get("pathology") or "").strip().upper()
    issues = _audit_critical_scrutiny_block(item, cid, bucket)
    issues.extend(_audit_contest_and_comprehension_rules(item, cid, bucket))
    if not isinstance(raw_id, str) or not raw_id.strip():
        issues.append(_issue("MISSING_COMMENT_ID", "Each comment must provide a non-empty string `id`."))
    if not isinstance(raw_sum, str) or len(raw_sum.strip()) < 10:
        issues.append(_issue("MISSING_COMMENT_SUMMARY", f"Comment `{cid}` must provide a string `summary` (>=10 chars)."))
    obj_bug = _strict_opt_bool(item, "objective_bug", cid, issues)
    fatal_flag = _strict_opt_bool(item, "fatal_falsification", cid, issues)

    if bucket not in VALID_BUCKETS:
        issues.append(_issue("INVALID_BUCKET", f"Comment `{cid}` has invalid bucket `{bucket}`."))
    else:
        by_bucket[bucket] += 1

    raw_plan = item.get("planned_action")
    plan = raw_plan.strip() if isinstance(raw_plan, str) else ""
    if bucket in ACCEPTED_BUCKETS and (len(plan) < 8 or plan.lower() in NO_OP_PLANS):
        issues.append(_issue("MISSING_PLANNED_ACTION", f"Accepted comment `{cid}` requires a concrete `planned_action` string (>=8 chars)."))
    crit = item.get("critical_audit") if isinstance(item.get("critical_audit"), Mapping) else {}
    _strict_opt_bool(item, "reverts_prior_fix", cid, issues)
    # Reviewer allegations prompt scrutiny but never authorize a late-round edit.
    allegation = _has_affirmative_self_falsification(
        f"{item.get('summary', '')}. {crit.get('manuscript_fact_check', '')}"
    )
    if (fatal_flag or allegation) and bucket in SETTLED_BUCKETS:
        issues.append(_issue(
            "ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION",
            f"Comment {cid} raises possible internal falsification. Verify the evidence or escalate before dismissal.",
        ))
    if bucket in ACCEPTED_BUCKETS and DEFENSIVE_PLAN_RE.search(plan):
        issues.append(_issue("DEFENSIVE_ACTION_PLAN", f"Accepted comment `{cid}` plans to soften/add qualifiers (`{plan}`); scope by exact domain noun/number instead."))

    if round_idx >= 2 and bucket == "PIVOT_GENRE_OR_THESIS" and not (obj_bug or fatal_flag):
        issues.append(_issue(
            "UNGROUNDED_LATE_ROUND_PIVOT",
            f"Comment `{cid}` requests `PIVOT_GENRE_OR_THESIS` in Round {round_idx} without a verified objective bug or fatal falsification.",
        ))

    is_exempt_cold_gap = ptag == "COMPREHENSION_GAP" and bucket == "CLARIFY_STRUCTURALLY"
    non_pivot_non_bug = (
        bucket in ACCEPTED_BUCKETS
        and bucket != "PIVOT_GENRE_OR_THESIS"
        and not obj_bug
        and not is_exempt_cold_gap
    )
    if round_idx == 2 and non_pivot_non_bug:
        issues.append(_issue("ROUND_2_NON_BUG_EDIT", f"Comment `{cid}` accepted in Round 2 without `objective_bug=true` (or cold-start `COMPREHENSION_GAP`); Round 2 freezes stylistic/scope edits."))
    if round_idx >= 3 and non_pivot_non_bug:
        issues.append(_issue("ROUND_3_DRIFT_RISK", f"Comment `{cid}` accepted in Round {round_idx} without an objective bug or cold-start clarification; halt recursive edits at Round >= 3."))
    return issues


def _parse_round_index(soul: Mapping[str, Any], issues: list[dict[str, str]]) -> int:
    """Extracts and validates `round_index` (or fallback `review_round`) as a positive integer."""
    raw_r = soul.get("round_index", soul.get("review_round"))
    if isinstance(raw_r, bool) or not isinstance(raw_r, int) or raw_r < 1:
        issues.append(_issue("INVALID_ROUND_INDEX", f"`soul_anchor.round_index` must be an integer >= 1, got {raw_r!r}."))
        return 1
    return raw_r


def _validate_ledger_soul_and_title(
    payload: Mapping[str, Any], soul: Mapping[str, Any], issues: list[dict[str, str]]
) -> int:
    """Validates manuscript title, `disclosed_limitations`, `core_thesis_kabt`, and `round_index`."""
    raw_title = payload.get("manuscript_title")
    ms_title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not ms_title:
        issues.append(_issue("MISSING_MANUSCRIPT_TITLE", "A nonempty manuscript_title is required."))
    if "manuscript_id" in payload and not (isinstance(payload["manuscript_id"], str) and payload["manuscript_id"].strip()):
        issues.append(_issue("INVALID_MANUSCRIPT_ID", "manuscript_id must be a nonempty string."))
    genre = soul.get("paper_archetype", soul.get("paper_genre"))
    if not isinstance(genre, str) or not genre.strip():
        issues.append(_issue("MISSING_PAPER_ARCHETYPE", "Specify soul_anchor.paper_archetype."))
    if ms_title.lower().startswith("replace with your"):
        issues.append(_issue("UNEDITED_TEMPLATE_TITLE", "`manuscript_title` still uses starter placeholder text.", severity="WARNING"))
    raw_lims = soul.get("disclosed_limitations")
    if not isinstance(raw_lims, list) or any(not isinstance(x, str) for x in raw_lims):
        issues.append(_issue("INVALID_DISCLOSED_LIMITATIONS", "`soul_anchor.disclosed_limitations` must be a list of strings."))
    thesis = soul.get("core_thesis_kabt") or soul.get("core_thesis")
    if not isinstance(thesis, str) or len(thesis.strip()) < 25:
        issues.append(_issue("MISSING_SOUL_ANCHOR", "`soul_anchor.core_thesis_kabt` must be locked (>=25 chars) before triaging comments."))
    return _parse_round_index(soul, issues)


def _match_prior_comments(
    item: Mapping[str, Any],
    cid: str,
    prev_by_id: Mapping[str, Mapping[str, Any]],
    prev_by_locus: Mapping[str, list[Mapping[str, Any]]],
    issues: list[dict[str, str]],
) -> list[Mapping[str, Any]]:
    """Resolves matching prior-round comments via explicit `prior_comment_id`, `scope_locus`, or same `id`."""
    raw_ref = item.get("prior_comment_id")
    ref_id = str(raw_ref).strip() if raw_ref is not None else ""
    if ref_id:
        if ref_id not in prev_by_id:
            issues.append(_issue(
                "DANGLING_PRIOR_COMMENT_ID",
                f"Comment `{cid}` references `prior_comment_id={ref_id!r}`, which does not exist in `--prev-ledger`.",
            ))
            return []
        return [prev_by_id[ref_id]]
    locus = str(item.get("scope_locus") or "").strip().lower()
    if locus and locus in prev_by_locus:
        return list(prev_by_locus[locus])
    if cid in prev_by_id:
        return [prev_by_id[cid]]
    return []


def _audit_cross_round_transitions(
    comments: Sequence[Any], prev_payload: Mapping[str, Any] | None
) -> tuple[list[dict[str, str]], list[str], list[dict[str, str]]]:
    """Tracks Settled / Fixed / Churn cross-round state transitions against a prior round ledger."""
    if not isinstance(prev_payload, Mapping):
        return [], [], []
    prev_list = [c for c in (prev_payload.get("comments") or []) if isinstance(c, Mapping)]
    prev_by_id = {str(c.get("id")).strip(): c for c in prev_list if str(c.get("id") or "").strip()}
    prev_by_locus: dict[str, list[Mapping[str, Any]]] = {}
    for c in prev_list:
        loc = str(c.get("scope_locus") or "").strip().lower()
        if loc:
            prev_by_locus.setdefault(loc, []).append(c)

    transitions: list[dict[str, str]] = []
    unmatched: list[str] = []
    issues: list[dict[str, str]] = []
    for item in comments:
        if not isinstance(item, Mapping):
            continue
        cid = str(item.get("id") or "unnamed").strip()
        bucket = str(item.get("bucket") or "").strip()
        locus = str(item.get("scope_locus") or "").strip().lower()
        priors = _match_prior_comments(item, cid, prev_by_id, prev_by_locus, issues)
        if not priors:
            unmatched.append(cid)
            continue
        is_churn = (item.get("reverts_prior_fix") is True) or bool(
            _CHURN_REVERSAL_RE.search(f"{item.get('summary', '')} {item.get('planned_action', '')}")
        )
        # Prioritize accepted prior fixes first so a later rejected comment at the same locus never masks churn
        ordered_priors = sorted(priors, key=lambda p: 0 if str(p.get("bucket") or "") in ACCEPTED_BUCKETS else 1)
        for prev in ordered_priors:
            pid = str(prev.get("id") or "").strip()
            pbucket = str(prev.get("bucket") or "").strip()
            if pbucket in ACCEPTED_BUCKETS and is_churn:
                if bucket == "ESCALATE_TO_AUTHOR":
                    transitions.append({"id": cid, "prior_id": pid, "state": "CHURN_ESCALATED"})
                elif bucket in ACCEPTED_BUCKETS:
                    transitions.append({"id": cid, "prior_id": pid, "state": "CHURN_BLOCKED"})
                    issues.append(_issue(
                        "CROSS_ROUND_CHURN_DETECTED",
                        f"Comment `{cid}` reverses or contradicts prior round's accepted fix `{pid}`; halt automatic oscillation and set bucket to `ESCALATE_TO_AUTHOR`.",
                    ))
                break
            if pbucket in ACCEPTED_BUCKETS and bucket in ACCEPTED_BUCKETS:
                transitions.append({"id": cid, "prior_id": pid, "state": "RECURRING_FIX_REOPENED"})
                issues.append(_issue(
                    "UNRESOLVED_PRIOR_FIX",
                    f"Comment `{cid}` re-flags scope `{locus or pid}` modified in prior round `{pid}`; verify prior edit landed cleanly.",
                    severity="WARNING",
                ))
                break
            if pbucket in SETTLED_BUCKETS and bucket in ACCEPTED_BUCKETS:
                if not (item.get("objective_bug") is True or item.get("fatal_falsification") is True):
                    transitions.append({"id": cid, "prior_id": pid, "state": "SETTLED_REOPENED"})
                    issues.append(_issue(
                        "REOPENED_SETTLED_FINDING",
                        f"Comment `{cid}` re-opens previously settled item `{pid}` without `objective_bug=true` or `fatal_falsification=true`.",
                        severity="WARNING",
                    ))
                break
    return transitions, unmatched, issues


def _verify_appendix_soul_lock(
    soul: Mapping[str, Any], comments: Sequence[Any], issues: list[dict[str, str]]
) -> None:
    """Checks `appendix_vs_abstract_verified` against active `PIVOT_GENRE_OR_THESIS` actions."""
    app_ver = soul.get("appendix_vs_abstract_verified")
    has_active_pivot = any(
        isinstance(it, Mapping)
        and it.get("bucket") == "PIVOT_GENRE_OR_THESIS"
        and isinstance(it.get("critical_audit"), Mapping)
        and it["critical_audit"].get("survives_scrutiny") is True
        for it in comments
    )
    has_boomerang_err = any(i["code"] == "ILLEGAL_BOOMERANG_ON_SELF_FALSIFICATION" for i in issues)
    if app_ver is not True and not (app_ver is False and has_active_pivot and not has_boomerang_err):
        issues.append(_issue(
            "UNVERIFIED_SOUL_LOCK_AGAINST_APPENDIX",
            "`soul_anchor.appendix_vs_abstract_verified` must be boolean `true` (or `false` paired with an approved `PIVOT_GENRE_OR_THESIS` action and zero dismissed self-falsifications).",
        ))


def _validated_previous_ledger(
    payload: Mapping[str, Any], previous: Any, current_round: int, issues: list[dict[str, str]]
) -> Mapping[str, Any] | None:
    """Validates the previous ledger independently before indexing any of its comments."""
    if previous is None:
        return None
    report = summarize_triage_ledger(previous)
    if not report["clean"]:
        issues.append(_issue("INVALID_PREVIOUS_LEDGER", "Resolve prior-ledger findings before comparing rounds."))
        for problem in report["issues"]:
            issues.append({**problem, "message": "Previous ledger: " + problem["message"]})
        return None
    if report["round_index"] + 1 != current_round:
        issues.append(_issue("NONCONSECUTIVE_REVIEW_ROUNDS", "--prev-ledger must immediately precede this round."))
        return None
    field = "manuscript_id" if "manuscript_id" in previous or "manuscript_id" in payload else "manuscript_title"
    if str(previous.get(field, "")).strip() != str(payload.get(field, "")).strip():
        issues.append(_issue("MANUSCRIPT_IDENTITY_MISMATCH", f"The ledgers disagree on {field}."))
        return None
    return previous


def summarize_triage_ledger(
    payload: Any, prev_payload: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Audits an Area-Chair review triage ledger for two-stage scrutiny, soul lock, and churn."""
    if not isinstance(payload, Mapping):
        return {
            "clean": False,
            "manuscript_title": "",
            "round_index": 1,
            "counts": {"total_comments": 0, "accepted_actions": 0, "escalated_to_author": 0, "discarded_noise": 0, "accepted_ratio": 0.0, "by_bucket": {}, "errors": 1, "warnings": 0},
            "cross_round_transitions": [],
            "unmatched_new_comment_ids": [],
            "issues": [_issue("INVALID_LEDGER_ROOT", "Ledger root must be a JSON object.")],
        }
    soul = payload.get("soul_anchor") if isinstance(payload.get("soul_anchor"), Mapping) else {}
    issues: list[dict[str, str]] = []
    round_idx = _validate_ledger_soul_and_title(payload, soul, issues)
    raw_comments = payload.get("comments")
    comments = raw_comments if isinstance(raw_comments, list) else []
    if not isinstance(raw_comments, list) or not comments:
        issues.append(_issue("EMPTY_COMMENTS", "Ledger `comments` must be a non-empty JSON array."))

    by_bucket: dict[str, int] = {b: 0 for b in sorted(VALID_BUCKETS)}
    seen: set[str] = set()
    for item in comments:
        issues.extend(_audit_single_comment(item, round_idx, by_bucket))
        cid = str(item.get("id") or "").strip() if isinstance(item, Mapping) else ""
        if cid and cid in seen:
            issues.append(_issue("DUPLICATE_COMMENT_ID", f"Repeated comment ID {cid!r} within one round."))
        seen.add(cid)
    previous = _validated_previous_ledger(payload, prev_payload, round_idx, issues)
    transitions, unmatched_ids, churn_issues = _audit_cross_round_transitions(comments, previous)
    issues.extend(churn_issues)
    _verify_appendix_soul_lock(soul, comments, issues)

    total = len(comments)
    accepted = sum(by_bucket[b] for b in ACCEPTED_BUCKETS)
    escalated = by_bucket["ESCALATE_TO_AUTHOR"]
    accepted_ratio = round(accepted / total, 3) if total else 0.0
    if total >= 5 and accepted_ratio > 0.45:
        issues.append(_issue(
            "UNFILTERED_APPEASEMENT_RISK",
            f"Accepted {accepted}/{total} ({accepted_ratio:.0%}) raw AI comments (>45%); prune low-ROI overthinking items harder.",
            severity="WARNING",
        ))
    errors = sum(1 for i in issues if i["severity"] == "ERROR")
    warnings = sum(1 for i in issues if i["severity"] == "WARNING")
    return {
        "clean": errors == 0 and warnings == 0,
        "manuscript_title": str(payload.get("manuscript_title") or ""),
        "round_index": round_idx,
        "counts": {
            "total_comments": total,
            "accepted_actions": accepted,
            "escalated_to_author": escalated,
            "discarded_noise": max(0, total - accepted - escalated),
            "accepted_ratio": accepted_ratio,
            "by_bucket": by_bucket,
            "errors": errors,
            "warnings": warnings,
        },
        "cross_round_transitions": transitions,
        "unmatched_new_comment_ids": unmatched_ids,
        "issues": issues,
    }


def _md_cell(val: Any) -> str:
    """Escapes pipe characters and newlines inside Markdown table cells."""
    return str(val or "").replace("|", "\\|").replace("\r\n", " ").replace("\n", "<br>").strip()


def _render_rejected_and_escalated_tables(comments: Sequence[Any]) -> list[str]:
    """Renders escalated-to-author and rejected Stage-A Markdown tables."""
    out: list[str] = []
    escalated_items = [
        it for it in comments if isinstance(it, Mapping) and it.get("bucket") == "ESCALATE_TO_AUTHOR"
    ]
    if escalated_items:
        out.extend([
            "",
            "## 4. Escalated to Author (Human Adjudication Required)",
            "",
            "| ID | Comment Summary | Author Decision Question |",
            "| :--- | :--- | :--- |",
        ])
        for item in escalated_items:
            out.append(
                f"| `{_md_cell(item.get('id'))}` | {_md_cell(item.get('summary'))} | "
                f"{_md_cell(item.get('planned_action'))} |"
            )

    rej_sec_num = 5 if escalated_items else 4
    out.extend([
        "",
        f"## {rej_sec_num}. Rejected at Stage-A Audit (`0` Compromise Edits)",
        "",
        "| ID | Tag | Anchor | Comment Summary | Stage-A Rejection Grounds |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for item in comments:
        crit = item.get("critical_audit") if isinstance(item, Mapping) and isinstance(item.get("critical_audit"), Mapping) else {}
        if (
            isinstance(item, Mapping)
            and item.get("bucket") != "ESCALATE_TO_AUTHOR"
            and (item.get("bucket") not in ACCEPTED_BUCKETS or crit.get("survives_scrutiny") is not True)
        ):
            ptag = item.get("pathology_tag") or item.get("pathology") or item.get("bucket")
            anc = item.get("manuscript_evidence_anchor") or "—"
            out.append(
                f"| `{_md_cell(item.get('id'))}` | `{_md_cell(ptag)}` | {_md_cell(anc)} | "
                f"{_md_cell(item.get('summary'))} | {_md_cell(item.get('rationale'))} |"
            )
    return out


def render_ledger_markdown(
    payload: Mapping[str, Any], report: Mapping[str, Any]
) -> str:
    """Renders a Two-Stage Area-Chair Triage Markdown brief for author sign-off."""
    soul = payload.get("soul_anchor") if isinstance(payload.get("soul_anchor"), Mapping) else {}
    comments = payload.get("comments") if isinstance(payload.get("comments"), list) else []
    raw_lims = soul.get("disclosed_limitations")
    safe_lims = [str(x) for x in raw_lims] if isinstance(raw_lims, list) else ([str(raw_lims)] if raw_lims else [])
    lines = [
        f"# Area-Chair LLM Review Triage Brief — {report['manuscript_title']} (Round {report['round_index']})",
        "",
        "## 1. Locked Manuscript Soul & Disclosed Scope",
        f"- **Core Thesis (`kABT`)**: {soul.get('core_thesis_kabt') or soul.get('core_thesis') or ''}",
        f"- **Paper Archetype**: `{soul.get('paper_archetype') or soul.get('paper_genre') or ''}`",
        f"- **Already-Disclosed Limitations**: {'; '.join(safe_lims)}",
        "",
        "## 2. Stage-A Item-by-Item Critical Cross-Examination Log",
        "",
        "| ID | Survives? | Fact-Check vs. Manuscript | Premise Falsification & Causal Flip Test |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for item in comments:
        if not isinstance(item, Mapping):
            continue
        crit = item.get("critical_audit") if isinstance(item.get("critical_audit"), Mapping) else {}
        verdict = "YES" if crit.get("survives_scrutiny") else "NO"
        prem_cell = f"{crit.get('premise_validity_challenge', '')} ({crit.get('first_order_impact', '')})"
        lines.append(
            f"| `{_md_cell(item.get('id'))}` | **{verdict}** | {_md_cell(crit.get('manuscript_fact_check'))} | "
            f"{_md_cell(prem_cell)} |"
        )

    lines.extend([
        "",
        "## 3. Stage-B Approved Surgical Actions (Stage-A Survivors Only)",
        "",
        "| ID | Bucket | Comment Summary | Surgical Non-Defensive Action |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for item in comments:
        crit = item.get("critical_audit") if isinstance(item, Mapping) and isinstance(item.get("critical_audit"), Mapping) else {}
        if (
            isinstance(item, Mapping)
            and item.get("bucket") in ACCEPTED_BUCKETS
            and crit.get("survives_scrutiny") is True
        ):
            lines.append(
                f"| `{_md_cell(item.get('id'))}` | `{_md_cell(item.get('bucket'))}` | "
                f"{_md_cell(item.get('summary'))} | {_md_cell(item.get('planned_action'))} |"
            )

    lines.extend(_render_rejected_and_escalated_tables(comments))
    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Builds the CLI argument parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser(
        "init-ledger", aliases=["init-template"], help="Write a starter triage JSON ledger."
    )
    p_init.add_argument("output_json", type=pathlib.Path)
    p_init.add_argument("--force", "-f", action="store_true", help="Allow overwriting an existing file")

    p_sum = sub.add_parser("summarize-ledger", help="Validate and render triage ledger.")
    p_sum.add_argument("ledger_json", type=pathlib.Path)
    p_sum.add_argument("--prev-ledger", type=pathlib.Path, default=None, help="Optional prior-round ledger JSON for Settled/Fixed/Churn auditing")
    p_sum.add_argument("--output", "-o", type=pathlib.Path, default=None)
    p_sum.add_argument("--markdown-out", type=pathlib.Path, default=None)
    p_sum.add_argument("--strict", action="store_true")

    p_diff = sub.add_parser("diff-audit", help="Audit before/after draft diff for hedging and token drift.")
    p_diff.add_argument("before_file", type=pathlib.Path)
    p_diff.add_argument("after_file", type=pathlib.Path)
    p_diff.add_argument("--lock-invariants", action="store_true", help="Fail if citations, labels, numbers, or protected terms drop")
    p_diff.add_argument("--protected-terms", default="", help="Comma-separated protected domain terms")
    p_diff.add_argument("--output", "-o", type=pathlib.Path, default=None)
    p_diff.add_argument("--strict", action="store_true")

    p_ver = sub.add_parser("verify-review", help="Verify external AI review quotes and citation demands against manuscript.")
    p_ver.add_argument("review_file", type=pathlib.Path)
    p_ver.add_argument("--tex", required=True, type=pathlib.Path, help="Manuscript .tex/.md file or directory")
    p_ver.add_argument("--bib", default=None, type=pathlib.Path, help="Optional .bib file")
    p_ver.add_argument("--output", "-o", type=pathlib.Path, default=None)
    p_ver.add_argument("--strict", action="store_true")
    return parser


def _read_tex_bundle(
    target: pathlib.Path, *, exclude_paths: Sequence[pathlib.Path] = ()
) -> tuple[str, bool]:
    """Reads a single `.tex`/`.md` file or directory, excluding the review file itself."""
    if not target.exists():
        raise FileNotFoundError(f"Manuscript path does not exist: {target}")
    excluded = {p.resolve() for p in exclude_paths}
    if target.is_file():
        if target.resolve() in excluded:
            raise ValueError(f"Manuscript path {target} cannot be the review file itself.")
        is_tex = target.suffix.lower() in {".tex", ".sty", ".cls"}
        return target.read_text(encoding="utf-8", errors="ignore"), is_tex
    tex_files = [p for p in sorted(target.rglob("*.tex")) if p.resolve() not in excluded]
    if tex_files:
        return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in tex_files), True
    md_files = [
        p
        for p in sorted(target.rglob("*.md"))
        if p.name.lower() != "readme.md" and p.resolve() not in excluded
    ]
    if not md_files:
        raise FileNotFoundError(f"No .tex or .md manuscript files found under: {target}")
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in md_files), False


def _dispatch_audit_command(args: argparse.Namespace) -> dict[str, Any]:
    """Executes `summarize-ledger`, `verify-review`, or `diff-audit` and returns its JSON report."""
    if args.command == "summarize-ledger":
        if not args.ledger_json.is_file():
            raise FileNotFoundError(f"Ledger file not found: {args.ledger_json}")
        with args.ledger_json.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        prev_payload: Mapping[str, Any] | None = None
        if args.prev_ledger is not None:
            if not args.prev_ledger.is_file():
                raise FileNotFoundError(f"Previous ledger file not found: {args.prev_ledger}")
            with args.prev_ledger.open("r", encoding="utf-8") as prev_h:
                prev_payload = json.load(prev_h)
            if prev_payload is None:
                raise ValueError("--prev-ledger cannot be null")
        report = summarize_triage_ledger(payload, prev_payload=prev_payload)
        if args.markdown_out is not None and isinstance(payload, Mapping) and not (args.strict and not report["clean"]):
            md_content = render_ledger_markdown(payload, report)
            args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
            args.markdown_out.write_text(md_content, encoding="utf-8")
        return report
    if args.command == "verify-review":
        if not args.review_file.is_file():
            raise FileNotFoundError(f"Review file not found: {args.review_file}")
        if args.bib is not None and not args.bib.is_file():
            raise FileNotFoundError(f"Bibliography file not found: {args.bib}")
        rev_txt = args.review_file.read_text(encoding="utf-8", errors="ignore")
        excl = [args.review_file, *( [args.bib] if args.bib is not None else [] )]
        ms_txt, ms_is_tex = _read_tex_bundle(args.tex, exclude_paths=excl)
        bib_txt = args.bib.read_text(encoding="utf-8", errors="ignore") if args.bib else ""
        report = verify_external_review(
            rev_txt, ms_txt, bib_txt, bib_provided=(args.bib is not None), is_tex=ms_is_tex
        )
        err_n = len(report["unverified_reviewer_quotes"]) + len(report["unverified_author_year_citations"])
        if args.bib is not None:
            err_n += len(report["external_recommended_ids_to_verify"])
        report["counts"] = {"errors": err_n, "warnings": len(report["already_cited_in_manuscript"])}
        return report
    if not args.before_file.is_file() or not args.after_file.is_file():
        raise FileNotFoundError("Both `before_file` and `after_file` must exist.")
    before_txt = args.before_file.read_text(encoding="utf-8")
    after_txt = args.after_file.read_text(encoding="utf-8")
    is_tex = args.after_file.suffix.lower() in {".tex", ".sty", ".cls"} or (
        args.before_file.suffix.lower() in {".tex", ".sty", ".cls"}
    )
    pterms = [t.strip() for t in args.protected_terms.split(",") if t.strip()]
    return run_diff_audit(
        before_txt,
        after_txt,
        lock_invariants=args.lock_invariants,
        protected_terms=pterms,
        is_tex=is_tex,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    if args.command in {"init-ledger", "init-template"}:
        if args.output_json.exists() and not args.force:
            sys.stderr.write(
                f"Refusing to overwrite existing file {args.output_json} (pass --force to overwrite).\n"
            )
            return 1
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        with args.output_json.open("w", encoding="utf-8") as handle:
            json.dump(_STARTER_LEDGER, handle, indent=2, ensure_ascii=False, allow_nan=False)
            handle.write("\n")
        sys.stdout.write(f"Wrote starter ledger -> {args.output_json}\n")
        return 0

    try:
        report = _dispatch_audit_command(args)
    except (FileNotFoundError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    out_json = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8") as handle:
            handle.write(out_json)
    sys.stdout.write(out_json)
    if args.strict and not report["clean"]:
        return 1
    return 1 if report["counts"]["errors"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
