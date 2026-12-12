#!/usr/bin/env python3
r"""Deterministic LaTeX Prose <-> Visual Symbiosis, Abstract Narrative & Cross-Artifact Consistency Linter.

Audits LaTeX manuscripts (flattening `\input{}` / `\include{}` across main text + appendix in reading order) for:
1. Orphan Visuals: Figures or tables never cited in prose (`\label{fig:...}` / `\label{tab:...}` with zero `\ref`/`\cref`).
2. Out-of-Order Callouts: Figures or tables cited out of sequence relative to their appearance order (e.g., citing Fig. 3 before Fig. 2).
3. Undefined Visual References: Prose `\ref{fig:...}` / `\cref{tab:...}` pointing to non-existent labels.
4. Pointer-Topic Sentences: Sentences wasting the Topic position on `"Figure \ref{...} shows"` / `"Table \ref{...} summarizes"` instead of leading with the scientific finding.
5. Descriptive vs. Declarative Figure Captions: Empirical figure captions starting with weak catalog/topic phrases (`"Relationship between..."`, `"Ablation study on..."`) instead of a takeaway claim.
6. Abstract Narrative Spectrum (`AAA` / `DHY` — Randy Olson): Flags bare Sentence-1 contradictions, zero-context `"We measured..."` openers, `DHY` contradiction zig-zags, and zero-conflict `AAA` abstracts.
7. Cross-Artifact Numeric & Protocol Consistency: Parses all LaTeX tables (`tabular`/`tabularx`/`\multicolumn`/`\multirow`) across main text and appendix to detect shared `(Dataset/Condition, Method, Metric)` cells that disagree beyond rounding without explicit `Protocol P1/P2` disambiguation, plus stale decimal metrics in the Abstract unmatched anywhere in the body/tables.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf>=4.0.0"]
# ///

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import io
import json
import pathlib
import re
import shutil
import sys
import tempfile
import zlib
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import pypdf

INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
SUBFLOAT_ENV_RE = re.compile(
    r"\\begin\{(subfigure|subtable|subfloat)\*?\}(.*?)\\end\{\1\*?\}",
    flags=re.DOTALL,
)
FLOAT_ENV_RE = re.compile(
    r"\\begin\{(figure\*?|table\*?|sidewaysfigure\*?|sidewaystable\*?|wrapfigure|wraptable|longtable)\}(.*?)\\end\{\1\}",
    flags=re.DOTALL,
)
ABSTRACT_ENV_RE = re.compile(
    r"\\begin\{abstract\}(.*?)\\end\{abstract\}",
    flags=re.DOTALL | re.IGNORECASE,
)
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(
    r"\\(?:ref|cref|Cref|autoref|figureref|tableref)\*?\{([^}]+)\}"
)
CREFRANGE_RE = re.compile(
    r"\\(?:crefrange|Crefrange)\*?\{([^}]+)\}\{([^}]+)\}"
)

POINTER_TOPIC_RE = re.compile(
    r"(?:^\s*|[.!?]\s+|\\(?:section|subsection|subsubsection|paragraph)\*?\{[^}]*\}\s*)"
    r"(?:As\s+(?:shown|illustrated|seen|reported|summarized|depicted)\s+in\s+(?:Fig(?:ure)?\.?|Tab(?:le)?\.?)\s*~?\s*\\(?:ref|cref|Cref|autoref)\{[^}]+\}\s*,|"
    r"(?:Fig(?:ure)?\.?|Tab(?:le)?\.?)\s*~?\s*\\(?:ref|cref|Cref|autoref)\{[^}]+\}\s+(?:shows?|presents?|illustrates?|depicts?|summarizes?|lists?|compares?|plots?|displays?)\b)",
    flags=re.IGNORECASE,
)

WEAK_CAPTION_START_RE = re.compile(
    r"^(?:This\s+figure\s+(?:shows|illustrates|depicts|presents)|"
    r"(?:A\s+|The\s+)?(?:plot|graph|chart|bar\s+chart|scatter\s+plot|histogram|comparison|summary|relationship|results?|illustration)\s+(?:of|between|showing|comparing)\b|"
    r"(?:An?\s+|The\s+)?(?:ablation\s+(?:study|results?|analysis|experiments?)|experimental\s+(?:results?|evaluation|comparison|setup)|"
    r"(?:performance|accuracy|perplexity|latency|throughput|evaluation)\s+(?:comparison|results?|evaluation|study|analysis))\s+(?:of|on|for|across|between)\b)",
    flags=re.IGNORECASE,
)
SECTION_HEADING_RE = re.compile(r"\\(?:section|subsection)\*?\{([^{}]+)\}")
SUBPANEL_CAP_RE = re.compile(r"\(\s*([a-h])\s*\)")

# Olson Narrative Spectrum (AAA / ABT / DHY) patterns for abstracts
BARE_CONTRADICTION_S1_RE = re.compile(
    r"^(?:However|Yet|Nevertheless|Nonetheless|Conversely|Instead)\b",
    flags=re.IGNORECASE,
)
ZERO_CONTEXT_ACTION_S1_RE = re.compile(
    r"^(?:We\s+(?:examined|measured|investigated|tested|evaluated|conducted|collected|analyzed|performed|trained|sampled|probed|propose|present|introduce)\b|"
    r"In\s+this\s+(?:paper|study|work|article|letter)\s*,?\s*we\s+(?:examine|measure|investigate|test|evaluate|present|propose|introduce|analyze)\b)",
    flags=re.IGNORECASE,
)
SENT_CONTRADICTION_START_RE = re.compile(
    r"^(?:However|Yet|Despite|Although|Nevertheless|Nonetheless|Conversely|Whereas|Instead|Still|Unfortunately|In\s+contrast|On\s+the\s+other\s+hand)\b",
    flags=re.IGNORECASE,
)
ANY_CONTRADICTION_OR_GAP_RE = re.compile(
    r"\b(?:but|however|yet|despite|although|though|whereas|nevertheless|nonetheless|instead|conversely|while|unfortunately|unlike|rather\s+than|"
    r"challeng\w*|bottleneck\w*|limit\w*|fail\w*|degrad\w*|suffer\w*|lack\w*|unclear|unknown|unsolved|unresolved|poorly\s+understood|elusive|"
    r"inability|prohibitive\w*|intractable|unstabl\w*|instabilit\w*|collaps\w*|diverg\w*|unsatisfactor\w*|obstacl\w*|barrier\w*|trade-?off\w*|"
    r"dilemma\w*|paradox\w*|contradict\w*|conflict\w*|erases?|erasing|loses?|losing|miss(?:es|ing)?|overlook\w*|cannot|unable|stall\w*)\b",
    flags=re.IGNORECASE,
)
ABBREV_PROTECT_RE = re.compile(
    r"\b(?:e\.g|i\.e|et\s+al|Fig|Figs|Tab|Tabs|Sec|Secs|Eq|Eqs|vs|cf|approx|Dr|Prof)\.",
    flags=re.IGNORECASE,
)

TABULAR_ENV_RE = re.compile(
    r"\\begin\{(tabular\*?|tabularx|tabulary|longtable)\}(.*?)\\end\{\1\}",
    flags=re.DOTALL,
)
PROTO_TAG_RE = re.compile(
    r"(?:\bProtocol\s+([A-Za-z0-9_-]+)|\b(P[1-9](?:-[A-Za-z0-9]+)?)\b)",
    flags=re.IGNORECASE,
)
METRIC_CELL_RE = re.compile(
    r"^\s*([+-]?\d+\.\d+)\s*(?:%|\\?%)?\s*"
    r"(?:(?:\+-|\\pm|±)\s*[+-]?\d+(?:\.\d+)?\s*(?:%|\\?%)?"
    r"|\[\s*[+-]?\d+(?:\.\d+)?\s*,\s*[+-]?\d+(?:\.\d+)?\s*\]"
    r"|\(\s*[+-]?\d+(?:\.\d+)?(?:\s*,\s*[+-]?\d+(?:\.\d+)?)?\s*\))?\s*$"
)
RIVAL_SCORE_CELL_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*(?:%|\\?%)?\s*"
    r"(?:(?:\+-|\\pm|±)\s*[+-]?\d+(?:\.\d+)?\s*(?:%|\\?%)?"
    r"|\[\s*[+-]?\d+(?:\.\d+)?\s*,\s*[+-]?\d+(?:\.\d+)?\s*\]"
    r"|\(\s*[+-]?\d+(?:\.\d+)?(?:\s*,\s*[+-]?\d+(?:\.\d+)?)?\s*\))?\s*$"
)
GENERIC_ROLE_HEADERS = frozenset({
    "method", "methods", "model", "models", "baseline", "baselines", "approach", "approaches",
    "dataset", "datasets", "benchmark", "benchmarks", "cohort", "cohorts", "region", "regions",
    "task", "tasks", "setting", "settings", "condition", "conditions", "subset", "variant", "system",
})
SKIP_INDEX_HEADERS = frozenset({"rank", "#", "id", "idx", "index", "no", "row"})
GENERIC_SINGLE_ENTITIES = frozenset({
    "mean", "average", "avg", "total", "overall", "all", "median", "std", "sd", "sem",
    "ours", "proposed", "baseline", "random", "oracle",
})
METRIC_KEYWORDS = (
    ("r2", ("r 2", "r2", "rsq")),
    ("accuracy", ("acc", "accuracy", "top 1", "top 5")),
    ("perplexity", ("ppl", "perplexity")),
    ("latency", ("latency", "runtime", "wall clock", "ms token", "time")),
    ("throughput", ("throughput", "tok s", "tokens s", "samples s")),
    ("memory", ("memory", "vram", "hbm", "kv size", "footprint")),
    ("f1", ("f1", "f 1")),
    ("auc", ("auc", "auroc", "auprc")),
    ("recall", ("recall", "passkey")),
    ("precision", ("precision",)),
    ("loss", ("loss", "nll", "bpb")),
    ("rmse", ("rmse", "mse")),
    ("mae", ("mae",)),
    ("corr", ("pearson", "spearman", "corr")),
)


_URL_CMD_SPAN_RE = re.compile(r"\\(?:url|href)\{[^{}]*\}")
_VERB_SPAN_RE = re.compile(r"\\verb\*?([^a-zA-Z0-9\s])(.*?)\1")
_SRSMETRIC_DEF_RE = re.compile(
    r"\\expandafter\\def\\csname\s*srsmetric@([^\\]+)\\endcsname\{([^{}]*)\}"
)
_METRIC_CALL_RE = re.compile(r"\\Metric\{([^{}]+)\}")


def strip_comments(tex: str) -> str:
    """Strips unescaped LaTeX `%` comments while preserving `%` inside `\\verb`, `\\url`, and `\\href`."""
    out_lines: list[str] = []
    for raw in tex.splitlines():
        stash: list[str] = []

        def _mask(match: re.Match[str], bucket: list[str] = stash) -> str:
            bucket.append(match.group(0))
            return f"@@SPAN{len(bucket) - 1}@@"

        masked = _VERB_SPAN_RE.sub(_mask, raw)
        masked = _URL_CMD_SPAN_RE.sub(_mask, masked)
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@SPAN{idx}@@", orig)
        out_lines.append(stripped)
    return "\n".join(out_lines)


def expand_metric_macros(tex: str, extra_macros_tex: str = "") -> str:
    """Expands `\\Metric{<id>}` macros and strips macro-definition preamble lines."""
    macro_map = {
        m.group(1).strip(): m.group(2).strip()
        for m in _SRSMETRIC_DEF_RE.finditer(f"{extra_macros_tex}\n{tex}")
    }
    cleaned = _apply_balanced_macro_op(
        tex, r"\\providecommand\{\\Metric\}(?:\[\d+\])?\s*(?=\{)", "drop"
    )
    cleaned = _SRSMETRIC_DEF_RE.sub(" ", cleaned)
    if not macro_map:
        return cleaned
    return _METRIC_CALL_RE.sub(
        lambda m: macro_map.get(m.group(1).strip(), m.group(0)), cleaned
    )


def _protect_abbrev_dots(text: str) -> str:
    """Protects abbreviations (`e.g.`, `Fig.`) and decimal dots from sentence splitting."""
    protected = ABBREV_PROTECT_RE.sub(lambda am: am.group(0).replace(".", "<DOT>"), text)
    return re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)


def flatten_manuscript(
    entry_path: pathlib.Path,
    base_dir: pathlib.Path | None = None,
    active_stack: frozenset[pathlib.Path] | None = None,
) -> str:
    """Recursively inlines `\\input{}` / `\\include{}` files confined within `base_dir`."""
    resolved = entry_path.expanduser().resolve()
    bdir = (base_dir or resolved.parent).expanduser().resolve()
    if not resolved.is_relative_to(bdir):
        raise ValueError(f"Blocked manuscript path outside root {bdir}: {resolved}")
    stack = active_stack or frozenset()
    if resolved in stack or len(stack) > 24 or not resolved.is_file():
        return ""
    next_stack = stack | {resolved}
    raw = strip_comments(resolved.read_text(encoding="utf-8", errors="ignore"))

    def _repl(m: re.Match[str]) -> str:
        rel = m.group(1).strip()
        if not rel:
            return m.group(0)
        if pathlib.Path(rel).is_absolute():
            raise ValueError(f"Blocked absolute \\input path outside {bdir}: {rel!r}")
        for cand in (
            resolved.parent / rel,
            resolved.parent / f"{rel}.tex",
            bdir / rel,
            bdir / f"{rel}.tex",
        ):
            cand_res = cand.resolve()
            if not cand_res.is_relative_to(bdir):
                raise ValueError(f"Blocked \\input path traversal outside {bdir}: {rel!r}")
            if cand_res.is_file():
                return "\n" + flatten_manuscript(cand_res, bdir, next_stack) + "\n"
        return m.group(0)

    return INPUT_RE.sub(_repl, raw)


def extract_balanced_braces(text: str, macro_regex: str) -> str:
    """Extracts the balanced `{...}` argument immediately following `macro_regex`."""
    m = re.search(macro_regex, text)
    if not m:
        return ""
    i = m.end()
    depth = 1
    n = len(text)
    while i < n and depth > 0:
        if text[i] == "\\" and i + 1 < n:
            i += 2
            continue
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    return text[m.end() : max(m.end(), i - 1)]


def extract_balanced_caption(block: str) -> str:
    """Extracts normalized parent caption text (ignoring nested subfigure/subtable blocks)."""
    outer_block = SUBFLOAT_ENV_RE.sub(" ", block)
    raw_cap = extract_balanced_braces(outer_block, r"\\caption(?:\[[^\]]*\])?\s*\{")
    if not raw_cap:
        return ""
    clean = _apply_balanced_macro_op(raw_cap, r"\\(?:textbf|textit|emph)\s*(?=\{)", "keep")
    return re.sub(r"\s+", " ", clean).strip()


def extract_abstract_sentences(clean_tex: str) -> list[str]:
    """Splits LaTeX abstract environment or macro into normalized prose sentences."""
    m = ABSTRACT_ENV_RE.search(clean_tex)
    raw_abs = m.group(1) if m else extract_balanced_braces(clean_tex, r"\\abstract\s*\{")
    if not raw_abs.strip():
        return []
    txt = re.sub(r"\$[^$]*\$", " MATH ", raw_abs)
    txt = re.sub(r"\\(?:cite\w*|ref|cref|Cref|autoref|label)\*?(?:\[[^\]]*\])*\{[^}]*\}", " ", txt)
    txt = re.sub(r"\\(?:textbf|textit|emph|textrm|texttt)\{([^{}]*)\}", r"\1", txt)
    txt = re.sub(r"\\[a-zA-Z]+\*?", " ", txt)
    txt = txt.replace("{", " ").replace("}", " ").replace("~", " ")
    txt = re.sub(r"\s+", " ", _protect_abbrev_dots(txt)).strip()
    parts = [p.replace("<DOT>", ".").strip() for p in re.split(r"[.!?]+\s+", txt) if p.strip()]
    if parts:
        parts[-1] = parts[-1].rstrip(".!?").strip()
    return [s for s in parts if len(s.split()) >= 3]


def lint_abstract_narrative(clean_tex: str) -> dict[str, Any]:
    """Audits Abstract narrative structure against Olson's AAA / ABT / DHY spectrum."""
    sentences = extract_abstract_sentences(clean_tex)
    if not sentences:
        return {"present": False, "sentence_count": 0, "warnings": []}

    warnings: list[dict[str, str]] = []
    s1 = sentences[0]

    if BARE_CONTRADICTION_S1_RE.search(s1):
        warnings.append(
            {
                "code": "PREMATURE_CONTRADICTION_OPENER",
                "message": "Abstract Sentence 1 starts with a bare contradiction connector before establishing shared 'AND' context (Olson DHY trap).",
                "excerpt": s1[:200],
            }
        )
    elif len(sentences) >= 2 and ZERO_CONTEXT_ACTION_S1_RE.search(s1):
        warnings.append(
            {
                "code": "ZERO_CONTEXT_ACTION_OPENER",
                "message": "Abstract Sentence 1 jumps straight into 'We measured/propose...' without establishing the motivating problem or 'AND/BUT' context first (Olson DHY / Schimel Bizzwidget trap).",
                "excerpt": s1[:200],
            }
        )

    flags = [bool(SENT_CONTRADICTION_START_RE.search(s)) for s in sentences]
    max_consec = 0
    cur_run = 0
    for fl in flags:
        cur_run = cur_run + 1 if fl else 0
        max_consec = max(max_consec, cur_run)
    total_turns = sum(flags)

    if max_consec >= 3 or total_turns >= 4:
        warnings.append(
            {
                "code": "CONSECUTIVE_CONTRADICTION_ZIGZAG",
                "message": f"Abstract fires {total_turns} sentence-initial contradiction turns (max consecutive={max_consec}), creating multi-directional 'DHY' (Despite, However, Yet) confusion instead of a singular 'BUT' pivot.",
                "excerpt": " | ".join(s[:80] for s, fl in zip(sentences, flags) if fl),
            }
        )

    joined = " ".join(sentences)
    if len(sentences) >= 4 and not ANY_CONTRADICTION_OR_GAP_RE.search(joined):
        warnings.append(
            {
                "code": "NO_CONTRADICTION_AAA_ABSTRACT",
                "message": f"Abstract ({len(sentences)} sentences) contains zero contradiction, bottleneck, or knowledge-gap pivot ('AAA: And, And, And' non-narrative fact dump).",
                "excerpt": joined[:220],
            }
        )

    return {
        "present": True,
        "sentence_count": len(sentences),
        "warnings": warnings,
    }


def extract_first_sentence(text: str) -> str:
    """Extracts the opening sentence (up to 220 chars) from a caption or block."""
    if not text:
        return ""
    protected = _protect_abbrev_dots(text)
    m = re.search(r"[.!?](?:\s+|$)", protected)
    first = protected[: m.start() + 1] if m else protected
    return first.replace("<DOT>", ".").strip()[:220]


def extract_subpanels_from_caption(caption: str) -> list[str]:
    """Returns declared sub-panel letters `(a)`, `(b)`, ... when at least `a` and `b` appear."""
    found = sorted({ch.lower() for ch in SUBPANEL_CAP_RE.findall(caption)})
    if "a" in found and "b" in found:
        return found
    return []


def extract_cited_subpanels(prose_only: str, labels: list[str]) -> list[str]:
    """Extracts sub-panel letters explicitly referenced in prose (including `a--c` ranges)."""
    cited: set[str] = set()
    for lb in labels:
        esc = re.escape(lb)
        for m in re.finditer(
            rf"\\(?:ref|cref|Cref|autoref|figureref)\*?\{{[^}}]*\b{esc}\b[^}}]*\}}\s*(?:\(\s*([a-h])\s*\)|([a-h])(?:\s*(?:--|-|,|\band\b)\s*([a-h]))?(?![a-zA-Z]))",
            prose_only,
        ):
            p1 = m.group(1) or m.group(2)
            p2 = m.group(3)
            if p1:
                cited.add(p1.lower())
            if p1 and p2 and ord(p1.lower()) <= ord(p2.lower()):
                for code in range(ord(p1.lower()), ord(p2.lower()) + 1):
                    cited.add(chr(code))
    return sorted(cited)


def extract_first_callout_sentence(prose_only: str, labels: list[str]) -> str:
    """Extracts the prose sentence containing the earliest callout to `labels`."""
    protected = _protect_abbrev_dots(prose_only)
    best_pos: int | None = None
    for lb in labels:
        esc = re.escape(lb)
        m = re.search(rf"\\(?:ref|cref|Cref|autoref|figureref|tableref)\*?\{{[^}}]*\b{esc}\b[^}}]*\}}", protected)
        if m and (best_pos is None or m.start() < best_pos):
            best_pos = m.start()
    if best_pos is None:
        return ""
    left = max(
        protected.rfind(".", 0, best_pos),
        protected.rfind("!", 0, best_pos),
        protected.rfind("?", 0, best_pos),
        protected.rfind("\n\n", 0, best_pos),
    )
    right_candidates = [idx for idx in (protected.find(".", best_pos), protected.find("!", best_pos), protected.find("?", best_pos)) if idx != -1]
    right = min(right_candidates) + 1 if right_candidates else min(len(protected), best_pos + 180)
    raw_sent = protected[(left + 1 if left != -1 else 0) : right].replace("<DOT>", ".")
    raw_sent = re.sub(r"\\(?:section|subsection|subsubsection|paragraph)\*?\{[^}]*\}", " ", raw_sent)
    return re.sub(r"\s+", " ", raw_sent).strip()[:240]


def _strip_leading_tabular_args(env_name: str, raw_body: str) -> str:
    i = 0
    n = len(raw_body)
    n_brace_args = 2 if env_name in {"tabular*", "tabularx", "tabulary"} else 1
    consumed = 0
    while i < n and consumed < n_brace_args:
        while i < n and raw_body[i].isspace():
            i += 1
        if i < n and raw_body[i] == "[":
            depth_b = 1
            i += 1
            while i < n and depth_b > 0:
                if raw_body[i] == "[":
                    depth_b += 1
                elif raw_body[i] == "]":
                    depth_b -= 1
                i += 1
            continue
        if i < n and raw_body[i] == "{":
            depth = 1
            i += 1
            while i < n and depth > 0:
                if raw_body[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if raw_body[i] == "{":
                    depth += 1
                elif raw_body[i] == "}":
                    depth -= 1
                i += 1
            consumed += 1
        else:
            break
    return raw_body[i:]


def _clean_latex_cell(cell: str) -> str:
    """Strips LaTeX cell formatting while preserving directional arrows (`↑` / `↓`) and signs."""
    s = re.sub(r"(\d)\{,\}(\d)", r"\1\2", cell)
    s = (
        s.replace("\u2212", "-")
        .replace("$-$", "-")
        .replace("$+$", "+")
        .replace("--", "-")
        .replace(r"\ ", " ")
    )
    s = re.sub(r"\\uparrow\b", " ↑ ", s)
    s = re.sub(r"\\downarrow\b", " ↓ ", s)
    s = re.sub(r"\\textsuperscript\{[^{}]*\}", "", s)
    s = re.sub(r"\^\s*\{?\s*(?:\*+|\\dagger|\\ddagger|\\ast|\\star)\s*\}?", "", s)
    for _ in range(3):
        s_next = re.sub(
            r"\\(?:textbf|mathbf|textit|mathit|textrm|mathrm|texttt|emph|underline)\{([^{}]*)\}",
            r"\1",
            s,
        )
        if s_next == s:
            break
        s = s_next
    s = re.sub(r"\\(?:cellcolor|rowcolor|cite\w*|ref|cref|Cref|label)(?:\[[^\]]*\])*\{[^}]*\}", " ", s)
    s = re.sub(r"\\(?:dag|ddag|dagger|ddagger|ast|star)\b", " ", s)
    s = re.sub(r"(?<=\d)\*+", "", s)
    s = s.replace("$", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "").replace("~", " ")
    s = re.sub(r"\s+", " ", s).strip()
    while len(s) >= 2 and s[0] == "{" and s[-1] == "}":
        depth = 0
        wraps_all = True
        for idx, ch in enumerate(s):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0 and idx < len(s) - 1:
                    wraps_all = False
                    break
        if not wraps_all or depth != 0:
            break
        s = s[1:-1].strip()
    return s


def _extract_proto_tag(text: str) -> str:
    tags = sorted(
        {
            (m.group(1) or m.group(2)).lower()
            for m in PROTO_TAG_RE.finditer(text)
            if (m.group(1) or m.group(2))
        }
    )
    return "+".join(tags) if tags else "canonical"


def _norm_descriptor(text: str) -> str:
    # Strip protocol annotations and benign sample-count tags `(N=8)` from entity labels
    t = PROTO_TAG_RE.sub(" ", text)
    t = re.sub(r"\(\s*[Nn]\s*=\s*\d+\s*\)", " ", t)
    t = re.sub(r"\\[a-zA-Z]+\*?", " ", t)
    t = re.sub(r"[^a-zA-Z0-9]+", " ", t).lower().strip()
    return re.sub(r"\s+", " ", t)


def _classify_metric_hint(norm_txt: str) -> str:
    padded = f" {norm_txt} "
    for canonical, aliases in METRIC_KEYWORDS:
        if any(f" {al} " in padded for al in aliases):
            return canonical
    return ""


def _split_tabular_rows(chunk: str) -> list[list[str]]:
    cleaned = re.sub(
        r"\\(?:toprule|bottomrule|cmidrule(?:\([^)]*\))?\{[^}]*\}|cline\{[^}]*\}|addlinespace(?:\[[^\]]*\])?)",
        " ",
        chunk,
    )
    cleaned = re.sub(r"\\(?:midrule|hline)\b", " ", cleaned)
    raw_rows = re.split(r"\\\\(?:\s*\[[^\]]*\])?", cleaned)
    rows: list[list[str]] = []
    for rr in raw_rows:
        if not rr.strip():
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)&", rr)]
        if any(c for c in cells):
            rows.append(cells)
    return rows


def _parse_multi_cmd(cell: str, cmd_name: str) -> tuple[int, str] | None:
    """Parses balanced-brace `\\multicolumn{span}{align}{body}` or `\\multirow{span}{width}{body}`."""
    m = re.match(rf"^\s*\\{cmd_name}\s*\{{(\d+)\}}", cell, flags=re.DOTALL)
    if not m:
        return None
    i, n = m.end(), len(cell)
    args: list[str] = []
    for _ in range(2):
        while i < n and cell[i].isspace():
            i += 1
        if i < n and cell[i] == "[":
            while i < n and cell[i] != "]":
                i += 1
            i += 1
            while i < n and cell[i].isspace():
                i += 1
        if i >= n or cell[i] != "{":
            return None
        depth, i, start = 1, i + 1, i + 1
        while i < n and depth > 0:
            if cell[i] == "\\" and i + 1 < n:
                i += 2
                continue
            depth += (1 if cell[i] == "{" else (-1 if cell[i] == "}" else 0))
            i += 1
        if depth != 0:
            return None
        args.append(cell[start : i - 1])
    if cell[i:].strip():
        return None
    return max(1, int(m.group(1))), args[1]


def _expand_header_row(cells: list[str]) -> list[str]:
    expanded: list[str] = []
    for c in cells:
        mc = _parse_multi_cmd(c, "multicolumn")
        if mc is not None:
            expanded.extend([_clean_latex_cell(mc[1])] * mc[0])
        else:
            expanded.append(_clean_latex_cell(c))
    return expanded


def _row_has_decimal_metric(row_cells: list[str]) -> bool:
    cleaned_cells = [_clean_latex_cell(rc) for rc in row_cells]
    if any(bool(METRIC_CELL_RE.match(cc)) for cc in cleaned_cells):
        return True
    non_empty = [cc for cc in cleaned_cells if cc]
    if len(non_empty) >= 2 and not RIVAL_SCORE_CELL_RE.match(non_empty[0]):
        return any(bool(RIVAL_SCORE_CELL_RE.match(cc)) for cc in non_empty[1:])
    return False


def _expand_data_row_cells(
    drow: list[str], max_cols: int, multirow_carry: dict[int, list[Any]]
) -> list[str]:
    """Expands `\\multicolumn` and carries `\\multirow` text across table data rows."""
    expanded_drow: list[str] = []
    for raw_c in drow:
        mc = _parse_multi_cmd(raw_c, "multicolumn")
        if mc is not None:
            expanded_drow.extend([mc[1]] * mc[0])
        else:
            expanded_drow.append(raw_c)

    cleaned_row: list[str] = []
    for c_idx in range(max(len(expanded_drow), max_cols)):
        raw_val = expanded_drow[c_idx] if c_idx < len(expanded_drow) else ""
        mr = _parse_multi_cmd(raw_val, "multirow")
        if mr is not None:
            span_r, inner_r = mr
            txt_r = _clean_latex_cell(inner_r)
            if span_r > 1:
                multirow_carry[c_idx] = [span_r - 1, txt_r]
            cleaned_row.append(txt_r)
        else:
            c_txt = _clean_latex_cell(raw_val)
            if not c_txt and c_idx in multirow_carry and multirow_carry[c_idx][0] > 0:
                c_txt = multirow_carry[c_idx][1]
                multirow_carry[c_idx][0] -= 1
            cleaned_row.append(c_txt)
    return cleaned_row


def _is_metric_cell_in_col(val_txt: str, hdr_norm_full: str) -> re.Match[str] | None:
    """Matches decimal metric cells or integer cells under an explicit metric column header."""
    m_dec = METRIC_CELL_RE.match(val_txt)
    if m_dec is not None:
        return m_dec
    m_int = RIVAL_SCORE_CELL_RE.match(val_txt)
    if m_int is not None and ("%" in val_txt or bool(_classify_metric_hint(hdr_norm_full))):
        return m_int
    return None


def _build_cells_from_cleaned_row(
    cleaned_row: list[str],
    active_col_headers: list[list[str]],
    ctx: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Extracts entity-bound numeric metric cells from one cleaned table row."""
    skip_words = ("sites", "voxels", "samples", "params", "channels", "layers", "epochs", "seeds")
    col_hdr_norms = [
        _norm_descriptor(" ".join(active_col_headers[idx])) if idx < len(active_col_headers) else ""
        for idx in range(len(cleaned_row))
    ]
    first_metric_col = next(
        (
            idx
            for idx, v in enumerate(cleaned_row)
            if _is_metric_cell_in_col(v, col_hdr_norms[idx]) is not None
            and col_hdr_norms[idx] not in SKIP_INDEX_HEADERS
        ),
        len(cleaned_row),
    )
    row_descriptors: list[str] = []
    row_proto_parts: list[str] = []
    for c_idx in range(first_metric_col):
        val_txt = cleaned_row[c_idx]
        if not val_txt or re.match(r"^[+-]?\d+(?:\.\d+)?%?$", val_txt) or val_txt in {"-", "--", "—", "N/A", "n/a"}:
            continue
        hdr_norm = col_hdr_norms[c_idx]
        if hdr_norm in SKIP_INDEX_HEADERS or any(w in hdr_norm.split() for w in skip_words):
            continue
        row_descriptors.append(val_txt)
        p = _extract_proto_tag(val_txt)
        if p != "canonical":
            row_proto_parts.append(p)

    row_cells: list[dict[str, Any]] = []
    for c_idx, val_txt in enumerate(cleaned_row):
        col_stack = active_col_headers[c_idx] if c_idx < len(active_col_headers) else []
        hdr_raw = " ".join(col_stack)
        hdr_norm_full = col_hdr_norms[c_idx]
        if hdr_norm_full in SKIP_INDEX_HEADERS or any(w in hdr_norm_full.split() for w in skip_words):
            continue
        mm = _is_metric_cell_in_col(val_txt, hdr_norm_full)
        if mm is None:
            continue
        num_str = mm.group(1)
        col_proto = _extract_proto_tag(hdr_raw)
        proto_cands = [p for p in [ctx["table_proto"], ctx["block_proto"], col_proto, *row_proto_parts] if p != "canonical"]
        eff_proto = "+".join(sorted(set(proto_cands))) if proto_cands else "canonical"
        entities, metric_hints = _extract_entities_and_hints([*row_descriptors, *col_stack])
        eff_metric = metric_hints[-1] if metric_hints else (ctx["block_metric"] or ctx["caption_metric"])
        if len(entities) >= 2 or (len(entities) == 1 and eff_metric):
            row_cells.append({
                "table_label": ctx["table_label"],
                "proto": eff_proto,
                "entities": frozenset(entities),
                "caption_scope": ctx.get("caption_scope", ""),
                "metric_hint": eff_metric,
                "value": float(num_str),
                "decimals": len(num_str.split(".")[1]) if "." in num_str else 0,
                "raw": num_str,
            })
    return row_cells


def _extract_entities_and_hints(pieces: Sequence[str]) -> tuple[set[str], list[str]]:
    """Splits normalized row/column header pieces into entity names and metric hints."""
    entities: set[str] = set()
    metric_hints: list[str] = []
    strip_re = re.compile(
        r"\b(?:test|val|validation|train|mean|avg|average|pooled|score|scores|"
        r"r\s*2|r2|rsq|acc|accuracy|top\s*1|top\s*5|ppl|perplexity|latency|"
        r"runtime|time|ms|gb|mb|s|f1|auc|auroc|recall|precision|loss|nll|rmse|mse|mae|corr)\b"
    )
    for raw_piece in pieces:
        nd = _norm_descriptor(raw_piece)
        if not nd or nd in GENERIC_ROLE_HEADERS or nd in SKIP_INDEX_HEADERS:
            continue
        mh = _classify_metric_hint(nd)
        if mh:
            metric_hints.append(mh)
            rem = re.sub(r"\s+", " ", strip_re.sub(" ", nd)).strip()
            if len(rem) >= 2 and rem not in GENERIC_ROLE_HEADERS:
                entities.add(rem)
        else:
            entities.add(nd)
    return entities, metric_hints


def _merge_pending_headers(pending_header_rows: list[list[str]]) -> list[list[str]]:
    """Merges stacked Booktabs header rows into per-column header stacks."""
    max_h_cols = max(len(hr) for hr in pending_header_rows)
    active: list[list[str]] = [[] for _ in range(max_h_cols)]
    for hr in pending_header_rows:
        for c_idx, htxt in enumerate(hr):
            if htxt and (not active[c_idx] or active[c_idx][-1] != htxt):
                active[c_idx].append(htxt)
    return active


def _extract_caption_dataset_scope(caption: str) -> str:
    """Extracts explicit `on <Dataset>` benchmark scope from a caption to disambiguate 1-entity tables."""
    m = re.search(
        r"\b(?:on|for)\s+(?:the\s+)?([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)?)\b",
        caption,
    )
    if not m:
        return ""
    cand = m.group(1).lower()
    if cand in CALLOUT_STOPWORDS or cand in GENERIC_ROLE_HEADERS:
        return ""
    return cand


def extract_table_metric_cells(table_rec: dict[str, Any]) -> list[dict[str, Any]]:
    """Extracts structured `(proto, entities, metric_hint, value)` cells from a LaTeX table."""
    body, caption = table_rec.get("raw_body", ""), table_rec.get("caption_full", "")
    table_proto = _extract_proto_tag(caption)
    clean_cap = _clean_latex_cell(caption)
    table_caption_metric = _classify_metric_hint(_norm_descriptor(clean_cap))
    caption_scope = _extract_caption_dataset_scope(clean_cap)
    out_cells: list[dict[str, Any]] = []

    for tm in TABULAR_ENV_RE.finditer(body):
        tab_content = _strip_leading_tabular_args(tm.group(1), tm.group(2))
        segments = re.split(r"\\(?:midrule|hline)\b", tab_content)
        active_col_headers: list[list[str]] = []
        pending_header_rows: list[list[str]] = []
        block_proto, block_metric = "canonical", ""

        for seg_idx, seg in enumerate(segments):
            seg_rows = _split_tabular_rows(seg)
            if not seg_rows:
                continue
            if len(segments) == 1 and seg_idx == 0 and len(seg_rows) >= 2 and not _row_has_decimal_metric(seg_rows[0]):
                pending_header_rows.append(_expand_header_row(seg_rows[0]))
                seg_rows = seg_rows[1:]

            if not any(_row_has_decimal_metric(r) for r in seg_rows):
                for r in seg_rows:
                    mc = _parse_multi_cmd(r[0], "multicolumn") if len(r) == 1 else None
                    if mc is not None:
                        banner_txt = _clean_latex_cell(mc[1])
                        block_proto = _extract_proto_tag(banner_txt)
                        block_metric = _classify_metric_hint(_norm_descriptor(banner_txt))
                        pending_header_rows = []
                    else:
                        pending_header_rows.append(_expand_header_row(r))
                continue

            if pending_header_rows:
                active_col_headers = _merge_pending_headers(pending_header_rows)
                pending_header_rows = []

            max_cols = max([len(active_col_headers), *(len(r) for r in seg_rows)])
            while len(active_col_headers) < max_cols:
                active_col_headers.append([])

            multirow_carry: dict[int, list[Any]] = {}
            for drow in seg_rows:
                if not _row_has_decimal_metric(drow):
                    mc = _parse_multi_cmd(drow[0], "multicolumn") if len(drow) == 1 else None
                    if mc is not None:
                        block_proto = _extract_proto_tag(_clean_latex_cell(mc[1]))
                    continue
                cleaned_row = _expand_data_row_cells(drow, max_cols, multirow_carry)
                ctx = {
                    "table_label": str(table_rec["label"]),
                    "table_proto": table_proto,
                    "block_proto": block_proto,
                    "block_metric": block_metric,
                    "caption_metric": table_caption_metric,
                    "caption_scope": caption_scope,
                }
                out_cells.extend(_build_cells_from_cleaned_row(cleaned_row, active_col_headers, ctx))
    return out_cells


def _named_table_entities(cells: Sequence[Mapping[str, Any]]) -> set[frozenset[str]]:
    """Returns non-generic row/column entity sets declared in a table."""
    return {
        c["entities"]
        for c in cells
        if not (len(c["entities"]) == 1 and next(iter(c["entities"])) in GENERIC_SINGLE_ENTITIES)
    }


def _cells_share_comparable_identity(
    c1: Mapping[str, Any], c2: Mapping[str, Any], shares_named_baseline: bool
) -> bool:
    """Checks whether two extracted table cells refer to the same protocol, entity, and scope."""
    if c1["proto"] != c2["proto"] or c1["entities"] != c2["entities"]:
        return False
    s1, s2 = c1.get("caption_scope", ""), c2.get("caption_scope", "")
    if s1 and s2 and s1 != s2:
        return False
    if len(c1["entities"]) == 1 and next(iter(c1["entities"])) in GENERIC_SINGLE_ENTITIES:
        return bool(shares_named_baseline or (s1 and s1 == s2))
    return True


def lint_cross_table_consistency(declared_tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flags conflicting values across tables sharing `(protocol, entities, metric)`."""
    per_table_cells: list[list[dict[str, Any]]] = [extract_table_metric_cells(t) for t in declared_tables]
    entity_mult_per_table: list[dict[tuple[str, frozenset[str]], int]] = []
    for cells in per_table_cells:
        counts: dict[tuple[str, frozenset[str]], int] = {}
        for c in cells:
            k = (c["proto"], c["entities"])
            counts[k] = counts.get(k, 0) + 1
        entity_mult_per_table.append(counts)

    conflicts: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, tuple[str, ...], str]] = set()
    named_sets = [_named_table_entities(cells) for cells in per_table_cells]

    for i in range(len(per_table_cells)):
        for j in range(i + 1, len(per_table_cells)):
            shares_named = bool(named_sets[i] & named_sets[j])
            for c1 in per_table_cells[i]:
                for c2 in per_table_cells[j]:
                    if not _cells_share_comparable_identity(c1, c2, shares_named):
                        continue
                    m1, m2 = c1["metric_hint"], c2["metric_hint"]
                    if m1 and m2:
                        if m1 != m2:
                            continue
                    elif (m1 or m2) and (
                        entity_mult_per_table[i][(c1["proto"], c1["entities"])] > 1
                        or entity_mult_per_table[j][(c2["proto"], c2["entities"])] > 1
                    ):
                        continue

                    min_dec = min(c1["decimals"], c2["decimals"])
                    tol = 0.500001 * (10.0 ** (-min_dec))
                    diff = abs(c1["value"] - c2["value"])
                    if diff > tol:
                        ent_tuple = tuple(sorted(c1["entities"]))
                        pair_sig = (c1["table_label"], c2["table_label"], ent_tuple, m1 or m2)
                        if pair_sig not in seen_pairs:
                            seen_pairs.add(pair_sig)
                            conflicts.append(
                                {
                                    "table_a": c1["table_label"],
                                    "table_b": c2["table_label"],
                                    "protocol": c1["proto"],
                                    "shared_entities": list(ent_tuple),
                                    "metric": m1 or m2 or "(implicit)",
                                    "value_a": c1["raw"],
                                    "value_b": c2["raw"],
                                    "abs_diff": round(diff, 6),
                                }
                            )
    return conflicts


_COMPARATIVE_ABS_CUE_RE = re.compile(
    r"(?:[+-]\d|\b(?:delta|gain|drop|over|versus|vs\.?|than|fold|times|percentage\s+points?|pp|improv\w*|reduc\w*|increas\w*|decreas\w*|lift)\b|[×x]\b)",
    flags=re.IGNORECASE,
)


def _extract_col_and_sentence_groups(body_rest: str) -> list[list[float]]:
    """Collects co-occurring float groups within the same table column or same prose sentence."""
    groups: list[list[float]] = []
    for tm in TABULAR_ENV_RE.finditer(body_rest):
        tab_content = _strip_leading_tabular_args(tm.group(1), tm.group(2))
        _, drows = _parse_tabular_headers_and_data(tab_content)
        if not drows:
            continue
        max_c = max(len(r) for r in drows)
        carry: dict[int, list[Any]] = {}
        expanded_rows = [_expand_data_row_cells(r, max_c, carry) for r in drows]
        for c_idx in range(max_c):
            col_vals: list[float] = []
            for er in expanded_rows:
                if c_idx < len(er):
                    mm = RIVAL_SCORE_CELL_RE.match(er[c_idx])
                    if mm:
                        col_vals.append(float(mm.group(1)))
            if len(col_vals) >= 2:
                groups.append(sorted(set(col_vals)))

    prose_wo_tabs = TABULAR_ENV_RE.sub(" ", body_rest)
    for sent in split_prose_sentences_keep_cites(prose_wo_tabs):
        s_vals = [
            float(tok)
            for tok in re.findall(r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)(?![A-Za-z0-9_])", sent)
        ]
        if 2 <= len(s_vals) <= 20:
            groups.append(sorted(set(s_vals)))
    return groups


_PHYSICAL_UNIT_SUFFIX_RE = re.compile(
    r"^\s*(?:~|\\,|\\;)?\s*(?:ms|s|sec|secs|seconds?|min|mins|minutes?|h|hr|hrs|hours?|days?|"
    r"hz|khz|mhz|ghz|mm|cm|m|km|um|nm|mg|g|kg|mw|w|kw|mv|v|db|bits?|bytes?|kb|mb|gb|tb|gib|mib|"
    r"params?|tokens?|tok/s|samples?/s|fps|flops?|gflops?|tflops?)\b",
    flags=re.IGNORECASE,
)
_PERCENT_SUFFIX_RE = re.compile(r"^\s*(?:\\?%|~?\\?%|\bpercent(?:age)?\b)", flags=re.IGNORECASE)


def _matches_body_number(
    abs_num: tuple[float, int, float, bool, bool],
    has_comp_cue: bool,
    body_parsed: Sequence[tuple[float, int, bool, bool]],
    co_groups: Sequence[Sequence[float]],
) -> bool:
    """Checks sign-consistent direct/percentage match, or co-located diff/ratio when comparative."""
    av, ad, tol_a, abs_pct, abs_unit = abs_num
    for bv, bd, body_pct, body_unit in body_parsed:
        tol_pair = 0.500001 * (10.0 ** (-min(ad, bd))) if bd > 0 else tol_a
        if abs(av - bv) <= tol_pair:
            return True
        allow_pct_scale = (abs_pct != body_pct) and not abs_unit and not body_unit
        if allow_pct_scale and abs_pct and abs(av - 100.0 * bv) <= tol_a:
            return True
        if allow_pct_scale and body_pct and abs(av / 100.0 - bv) <= tol_a / 100.0:
            return True
    if not has_comp_cue:
        return False
    for grp in co_groups:
        for idx_a, x in enumerate(grp):
            for y in grp[idx_a + 1 :]:
                if abs((y - x) - av) <= tol_a or abs((x - y) - av) <= tol_a:
                    return True
                if (
                    av > 0.0
                    and x > 1e-9
                    and y > 1e-9
                    and (abs((y / x) - av) <= tol_a or abs((x / y) - av) <= tol_a)
                ):
                    return True
    return False


def lint_abstract_body_numbers(
    clean_tex: str, has_body: bool, extra_body_tex: str = ""
) -> list[dict[str, str]]:
    """Flags decimal numbers in the Abstract unmatched in manuscript body or tables."""
    if not has_body:
        return []
    m = ABSTRACT_ENV_RE.search(clean_tex)
    if m:
        raw_abs = m.group(1)
        body_rest = clean_tex[: m.start()] + " " + clean_tex[m.end() :]
    else:
        bm = re.search(r"\\abstract\s*\{", clean_tex)
        if not bm:
            return []
        raw_abs = extract_balanced_braces(clean_tex, r"\\abstract\s*\{")
        body_rest = clean_tex.replace(raw_abs, " ", 1)
    if extra_body_tex:
        body_rest = body_rest + "\n" + extra_body_tex

    abs_clean = re.sub(r"\\(?:cite\w*|ref|cref|Cref|label)(?:\[[^\]]*\])*\{[^}]*\}", " ", raw_abs)
    abs_clean = re.sub(r"\b(?:p|alpha|\\alpha)\s*[<=]\s*0\.0\d+\b", " ", abs_clean, flags=re.IGNORECASE)
    abs_clean = re.sub(r"\bv\d+\.\d+\b", " ", abs_clean, flags=re.IGNORECASE)

    abs_matches = list(
        re.finditer(r"(?<![A-Za-z0-9_.])([+-]?\d+\.\d+)(?![A-Za-z0-9_])(?!\.\d)", abs_clean)
    )
    if not abs_matches:
        return []

    body_parsed: list[tuple[float, int, bool, bool]] = []
    for bm_num in re.finditer(r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)(?![A-Za-z0-9_])", body_rest):
        bt = bm_num.group(1)
        tail = body_rest[bm_num.end() : bm_num.end() + 20]
        try:
            body_parsed.append((
                float(bt),
                len(bt.split(".")[1]) if "." in bt else 0,
                bool(_PERCENT_SUFFIX_RE.search(tail)),
                bool(_PHYSICAL_UNIT_SUFFIX_RE.search(tail)),
            ))
        except ValueError:
            continue

    co_groups = _extract_col_and_sentence_groups(body_rest)
    unmatched: list[dict[str, str]] = []
    seen_sigs: set[tuple[str, bool, bool]] = set()
    for nm in abs_matches:
        raw_n = nm.group(1)
        tail_a = abs_clean[nm.end() : nm.end() + 20]
        abs_pct = bool(_PERCENT_SUFFIX_RE.search(tail_a))
        abs_unit = bool(_PHYSICAL_UNIT_SUFFIX_RE.search(tail_a))
        sig = (raw_n, abs_pct, abs_unit)
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        av = float(raw_n)
        ad = len(raw_n.split(".")[1])
        tol_a = 0.55 * (10.0 ** (-ad))
        ctx = abs_clean[max(0, nm.start() - 35) : min(len(abs_clean), nm.end() + 45)]
        has_cue = raw_n.startswith(("+", "-")) or bool(_COMPARATIVE_ABS_CUE_RE.search(ctx))
        if not _matches_body_number((av, ad, tol_a, abs_pct, abs_unit), has_cue, body_parsed, co_groups):
            unmatched.append({
                "number": raw_n,
                "message": (
                    f"Decimal metric '{raw_n}' in Abstract does not match any unit-consistent "
                    "number (or same-column/same-sentence diff/ratio) in manuscript body or tables."
                ),
            })
    return unmatched


AI_SLOP_TELLS_RE = re.compile(
    r"(?:\bdelv(?:e|es|ed|ing)\s+into\b|"
    r"\bintricate\s+tapestr(?:y|ies)\b|\btapestr(?:y|ies)\s+of\b|"
    r"\bserves?\s+as\s+a\s+testament\s+to\b|\btestament\s+to\s+the\b|"
    r"\bnavigat(?:e|es|ing)\s+the\s+(?:complex\s+|evolving\s+)?landscape\b|"
    r",\s*(?:thereby\s+)?(?:highlighting|underscoring|showcasing)\s+(?:its|the)\s+(?:pivotal\s+|crucial\s+|critical\s+)?(?:importance|significance|potential|utility)\b)",
    flags=re.IGNORECASE,
)


def lint_ai_slop_tells(prose_only: str) -> list[dict[str, str]]:
    """Detects high-signal AI-generated filler phrases (`delve into`, `tapestry`, etc.)."""
    normalized = re.sub(r"\s+", " ", prose_only)
    hits: list[dict[str, str]] = []
    for m in AI_SLOP_TELLS_RE.finditer(normalized):
        left = max(0, m.start() - 45)
        right = min(len(normalized), m.end() + 55)
        hits.append({
            "match": m.group(0),
            "excerpt": normalized[left:right].strip(),
        })
    return hits[:25]


CITE_HEAD_RE = re.compile(
    r"\\(?:citeauthor|Citeauthor|citeyear|Citeyear|citealp|Citealp|citealt|Citealt|"
    r"citet|Citet|citep|Citep|autocites?|Autocites?|parencites?|Parencites?|"
    r"textcites?|Textcites?|footcites?|nocite|cites?|Cites?)\*?"
)
_CITE_ARG_STEP_RE = re.compile(r"\s*(?:\[[^\]]*\]\s*)*\{([^}]*)\}")


def _iter_cite_key_groups(tex: str) -> Iterator[list[str]]:
    """Yields ordered citation-key lists for every single- or multi-brace `\\cite*` command."""
    for mh in CITE_HEAD_RE.finditer(tex):
        pos = mh.end()
        keys: list[str] = []
        while pos < len(tex):
            ma = _CITE_ARG_STEP_RE.match(tex, pos)
            if not ma:
                break
            for raw_k in ma.group(1).split(","):
                k = raw_k.strip()
                if k and k != "*":
                    keys.append(k)
            pos = ma.end()
        if keys:
            yield keys
ORIGIN_CLAIM_RE = re.compile(
    r"\b(?:first\s+(?:shown|showed|reported|described|demonstrated|proposed|identified|observed|introduced|established|discovered)|"
    r"was\s+(?:first\s+)?(?:coined|pioneered|originated)|"
    r"pioneered\s+by|seminal\s+(?:work|paper|study)|dates?\s+back\s+to)\b",
    flags=re.IGNORECASE,
)
SELF_CONTRIB_RE = re.compile(
    r"\b(?:we|our\s+(?:method|work|model|approach|study|framework|paper)|in\s+this\s+(?:paper|work|study))\b",
    flags=re.IGNORECASE,
)
KEY_YEAR_RE = re.compile(r"((?:18|19|20)\d{2})")
BIB_ENTRY_HEAD_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
BIB_YEAR_FIELD_RE = re.compile(r"\byear\s*=\s*[\{\"']?\s*((?:18|19|20)\d{2})\b", flags=re.IGNORECASE)


def parse_bib_years(bib_text: str) -> dict[str, int]:
    """Extracts a lightweight `{cite_key: year}` map from BibTeX content."""
    years: dict[str, int] = {}
    parts = re.split(r"(?=@\w+\s*\{)", bib_text)
    for part in parts:
        mh = BIB_ENTRY_HEAD_RE.match(part.strip())
        my = BIB_YEAR_FIELD_RE.search(part)
        if mh and my:
            years[mh.group(1).strip()] = int(my.group(1))
    return years


def extract_tex_cited_keys(clean_tex: str) -> set[str]:
    """Returns all citation keys referenced via `\\cite*` commands in comment-stripped TeX."""
    keys: set[str] = set()
    for grp in _iter_cite_key_groups(clean_tex):
        keys.update(grp)
    return keys


def split_prose_sentences_keep_cites(prose_only: str) -> list[str]:
    """Splits LaTeX prose into sentences while preserving `\\cite*` commands and `et al.`."""
    txt = re.sub(r"\\(?:section|subsection|subsubsection|paragraph)\*?\{[^{}]*\}", ". ", prose_only)
    txt = re.sub(r"\s+", " ", _protect_abbrev_dots(txt)).strip()
    return [
        p.replace("<DOT>", ".").strip()
        for p in re.split(r"[.!?]+(?:\s+|$)", txt)
        if len(p.split()) >= 3
    ]


def lint_priority_claims(
    prose_only: str, bib_years: Mapping[str, int] | None = None
) -> list[dict[str, Any]]:
    """Checks origin/priority claims for missing citations or inverted chronological order."""
    by_key = bib_years or {}
    issues: list[dict[str, Any]] = []
    for sent in split_prose_sentences_keep_cites(prose_only):
        if not ORIGIN_CLAIM_RE.search(sent) or SELF_CONTRIB_RE.search(sent):
            continue
        groups = list(_iter_cite_key_groups(sent))
        if not groups and not KEY_YEAR_RE.search(sent):
            issues.append({
                "code": "UNCITED_ORIGIN_CLAIM",
                "sentence": sent[:220],
                "message": "Origin/priority claim names no source; cite the earliest primary paper.",
            })
            continue
        for keys in groups:
            if len(keys) < 2:
                continue
            key_years: list[tuple[str, int]] = []
            for k in keys:
                yr = by_key.get(k)
                if yr is None:
                    ym = KEY_YEAR_RE.search(k)
                    yr = int(ym.group(1)) if ym else None
                if yr is not None:
                    key_years.append((k, yr))
            if len(key_years) >= 2:
                yrs = [y for _, y in key_years]
                if yrs != sorted(yrs):
                    ordered = [k for k, _ in sorted(key_years, key=lambda x: x[1])]
                    issues.append({
                        "code": "OUT_OF_ORDER_PRIORITY_CITATIONS",
                        "cited_keys": keys,
                        "years": yrs,
                        "expected_oldest_first": ordered,
                        "sentence": sent[:220],
                    })
    return issues


def lint_section_citation_overlap(
    clean_tex: str, min_shared: int = 8
) -> list[dict[str, Any]]:
    """Reports pairs of manuscript sections sharing >= min_shared identical citations."""
    headings = list(SECTION_HEADING_RE.finditer(clean_tex))
    if len(headings) < 2:
        return []
    sec_cites: list[tuple[str, set[str]]] = []
    for idx, hm in enumerate(headings):
        start = hm.end()
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(clean_tex)
        title = re.sub(r"\s+", " ", hm.group(1)).strip()
        cset = extract_tex_cited_keys(clean_tex[start:end])
        if len(cset) >= min_shared:
            sec_cites.append((title, cset))
    overlaps: list[dict[str, Any]] = []
    for i, (sec_a, set_a) in enumerate(sec_cites):
        for sec_b, set_b in sec_cites[i + 1 :]:
            shared = sorted(set_a & set_b)
            if len(shared) >= min_shared:
                overlaps.append({
                    "section_a": sec_a,
                    "section_b": sec_b,
                    "shared_count": len(shared),
                    "shared_keys_sample": shared[:12],
                })
    return overlaps


SUPP_ROOT_STEM_RE = re.compile(
    r"^(?:supp|supplement|supplemental|supplementary|appendix|companion|si|sm|supporting)(?:[_-].*)?$",
    flags=re.IGNORECASE,
)
SUPP_CALLOUT_RE = re.compile(
    r"\b(?:Companion\s+|Supplementary\s+|Appendix\s+)?(Tables?|Tabs?\.?|Figures?|Figs?\.?)"
    r"\s*~?\s*S(\d+)(?:\s*(?:--|-|–|to)\s*S?(\d+))?",
    flags=re.IGNORECASE,
)
SUPP_FIG_CAP_RE = re.compile(
    r"^\s*(?:Supplementary\s+|Companion\s+|Appendix\s+)?(?:Figure|Fig\.)\s*~?\s*S(\d+)\b",
    flags=re.IGNORECASE,
)
SUPP_TAB_CAP_RE = re.compile(
    r"^\s*(?:Supplementary\s+|Companion\s+|Appendix\s+)?(?:Table|Tab\.)\s*~?\s*S(\d+)\b",
    flags=re.IGNORECASE,
)
NON_MANUSCRIPT_STEM_RE = re.compile(
    r"^(?:response|rebuttal|author_response|marked|diff|latexdiff|metrics_macros|cover_letter)(?:[_-].*)?$",
    flags=re.IGNORECASE,
)
AUX_SUBDIR_NAMES = frozenset({
    "figures", "figs", "tikz", "tikz_ref", "assets", "blind_review", "rebuttal",
})
CALLOUT_STOPWORDS = frozenset({
    "companion", "supplementary", "supplement", "appendix", "table", "tables",
    "figure", "figures", "section", "sections", "show", "shows", "shown",
    "report", "reports", "reported", "summarize", "summarizes", "summarized",
    "present", "presents", "presented", "list", "lists", "listed", "appear",
    "appears", "detail", "details", "detailed", "across", "every", "each",
    "both", "remain", "remains", "remained", "positive", "negative", "higher",
    "lower", "significant", "significantly", "consistent", "consistently",
    "protocol", "protocols", "method", "methods", "model", "models", "baseline",
    "baselines", "result", "results", "value", "values", "metric", "metrics",
    "additional", "complete", "full", "breakdown", "analysis", "experiment",
    "experiments", "evaluation", "stratum", "strata", "subset", "subsets",
    "cohort", "cohorts", "dataset", "datasets", "benchmark", "benchmarks",
    "with", "without", "from", "into", "under", "over", "than", "that",
    "this", "these", "those", "where", "while", "whereas", "also", "confirm",
    "confirms", "confirmed", "verify", "verified", "provide", "provides",
    "within", "between", "among",
})
HIGHER_METRIC_COL_RE = re.compile(
    r"(?:\\uparrow|↑|\b(?:r\s*2|r2|rsq|acc|accuracy|top\s*1|top\s*5|ndcg|mrr|map|"
    r"auc|auroc|auprc|f1|recall|precision|corr|pearson|spearman|lift|gain|z|"
    r"score|bleu|rouge|iou|dice|psnr|ssim|reward|throughput)\b)",
    flags=re.IGNORECASE,
)
LOWER_METRIC_COL_RE = re.compile(
    r"(?:\\downarrow|↓|\b(?:loss|nll|bpb|ppl|perplexity|rmse|mse|mae|error|err|"
    r"latency|runtime|wall\s*clock)\b)",
    flags=re.IGNORECASE,
)
NON_COMPETING_ROW_RE = re.compile(
    r"\b(?:oracle|upper\s*bound|ceiling|skyline|human|ground\s*truth|random|chance)\b",
    flags=re.IGNORECASE,
)
SKIP_NON_SCORE_COL_RE = re.compile(
    r"\b(?:p|pval|p_h|fwer|fdr|ci|dof|df|n|samples|params|voxels|sites|tau|temp|temperature|rank|idx)\b",
    flags=re.IGNORECASE,
)


def _domain_word_stems(text: str) -> set[str]:
    """Extracts normalized >=4-char domain word stems stripped of LaTeX commands."""
    cleaned = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    words = re.findall(r"[A-Za-z]{4,}", cleaned.lower())
    stems: set[str] = set()
    for w in words:
        if w in CALLOUT_STOPWORDS:
            continue
        stems.add(w[:6] if len(w) >= 7 else (w[:-1] if w.endswith("s") and len(w) >= 5 else w))
    return stems


def parse_supplement_floats(
    supplement_tex: str, *, explicit_s_only: bool = False
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """Indexes supplement figures (`S1..SK`) and tables (`S1..SM`) from flattened TeX."""
    clean_supp = strip_comments(supplement_tex)
    app_m = re.search(r"\\appendix\b", clean_supp)
    app_pos = app_m.start() if app_m else len(clean_supp) + 1
    redef_s_fig = bool(re.search(r"\\renewcommand\*?\s*\{\s*\\thefigure\s*\}\s*\{\s*S", clean_supp))
    redef_s_tab = bool(re.search(r"\\renewcommand\*?\s*\{\s*\\thetable\s*\}\s*\{\s*S", clean_supp))
    s_figs: dict[int, dict[str, Any]] = {}
    s_tabs: dict[int, dict[str, Any]] = {}
    all_supp_tables: list[dict[str, Any]] = []
    fig_idx = 0
    tab_idx = 0
    for m in FLOAT_ENV_RE.finditer(clean_supp):
        raw_kind = m.group(1).rstrip("*")
        env_type = "figure" if "figure" in raw_kind else "table"
        body = m.group(2)
        stored_body = m.group(0) if raw_kind == "longtable" else body
        outer_body = SUBFLOAT_ENV_RE.sub(" ", body)
        caption = extract_balanced_caption(body)
        labels = [lb.strip() for lb in LABEL_RE.findall(outer_body) if lb.strip()]
        lbl_s_m = re.search(r"(?:^|[:_-])s(\d+)\b", " ".join(labels), flags=re.IGNORECASE)
        in_app = m.start() >= app_pos
        if env_type == "figure":
            cap_m = SUPP_FIG_CAP_RE.search(caption)
            if explicit_s_only and not (cap_m or lbl_s_m or (in_app and redef_s_fig)):
                continue
            fig_idx += 1
            snum = int(cap_m.group(1)) if cap_m else (int(lbl_s_m.group(1)) if lbl_s_m else fig_idx)
            s_figs[snum] = {
                "snum": snum,
                "kind": "figure",
                "label": labels[0] if labels else f"supp_fig_S{snum}",
                "caption_full": caption,
                "raw_body": body,
                "stems": _domain_word_stems(f"{caption} {body} {' '.join(labels)}"),
            }
        else:
            cap_m = SUPP_TAB_CAP_RE.search(caption)
            if explicit_s_only and not (cap_m or lbl_s_m or (in_app and redef_s_tab)):
                continue
            tab_idx += 1
            snum = int(cap_m.group(1)) if cap_m else (int(lbl_s_m.group(1)) if lbl_s_m else tab_idx)
            rec = {
                "snum": snum,
                "kind": "table",
                "label": labels[0] if labels else f"supp_tab_S{snum}",
                "all_labels": labels or [f"supp_tab_S{snum}"],
                "section": f"Supplement S{snum}",
                "caption_full": caption,
                "caption_preview": caption[:200],
                "raw_body": stored_body,
                "stems": _domain_word_stems(f"{caption} {body} {' '.join(labels)}"),
            }
            s_tabs[snum] = rec
            all_supp_tables.append(rec)
    return s_figs, s_tabs, all_supp_tables


def _ubiquitous_supplement_stems(
    index_map: Mapping[int, dict[str, Any]]
) -> set[str]:
    """Finds background stems appearing in >=45% of supplement floats (when >=4 exist)."""
    if len(index_map) < 4:
        return set()
    df_counts: dict[str, int] = {}
    for rec in index_map.values():
        for st in rec["stems"]:
            df_counts[st] = df_counts.get(st, 0) + 1
    cutoff = max(3, int(0.45 * len(index_map)))
    return {st for st, cnt in df_counts.items() if cnt >= cutoff}


_CLAIM_NUMBER_RE = re.compile(r"(?<![\w.+-])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?!\d|\.\d)")


def _unsupported_table_values(clause: str, body: str) -> list[str]:
    """Checks literal numbers against the cited table, restricting named comparisons to their rows."""
    claim = _clean_latex_cell(SUPP_CALLOUT_RE.sub(" ", clause))
    claim = re.sub(r"\\(?:cite\w*|ref|label)\{[^}]*\}|\b95\\?%\s*CI\b", " ", claim)
    numbers = _CLAIM_NUMBER_RE.findall(claim)
    if not numbers:
        return []
    rows: list[str] = []
    named: list[str] = []
    for tab in TABULAR_ENV_RE.finditer(body):
        _, data = _parse_tabular_headers_and_data(_strip_leading_tabular_args(tab[1], tab[2]))
        for cells in data:
            name = _clean_latex_cell(cells[0]).strip()
            row = " ".join(_clean_latex_cell(c) for c in cells)
            rows.append(row)
            if len(name) >= 2 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", claim, re.IGNORECASE):
                named.append(row)
    found = {float(n) for row in (named or rows) for n in _CLAIM_NUMBER_RE.findall(row)}
    return [value for value in numbers if float(value) not in found]


def _check_callout_topic_entailment(
    sent: str,
    cm: re.Match[str],
    s_num: int,
    kind_label: str,
    index_map: Mapping[int, dict[str, Any]],
    ubiq: set[str],
) -> dict[str, Any] | None:
    """Returns a `SUPPLEMENT_CALLOUT_TOPIC_MISMATCH` issue when claim stems miss target S-float."""
    clause_split_re = re.compile(
        r"[;:—]|,\s+(?:confirming|showing|indicating|demonstrating|while|whereas|and\b)",
        flags=re.IGNORECASE,
    )
    target_rec = index_map[s_num]
    clauses = clause_split_re.split(sent)
    local_clause = next((cl for cl in clauses if cm.group(0) in cl), sent)
    clause_wo_ref = re.sub(re.escape(cm.group(0)), " ", local_clause)
    if kind_label == "Table":
        missing = _unsupported_table_values(clause_wo_ref, target_rec.get("raw_body", ""))
        if missing:
            return {
                "code": "SUPPLEMENT_CALLOUT_NUMBER_MISMATCH",
                "target": f"{kind_label} S{s_num}", "sentence": sent[:220], "missing": missing,
                "message": f"Check the claimed values {missing} against the cited table rows.",
            }
    claim_stems = _domain_word_stems(clause_wo_ref) - ubiq
    if len(claim_stems) < 3 or (claim_stems & target_rec["stems"]):
        return None
    best_alt = None
    best_score = 0
    for alt_num, alt_rec in index_map.items():
        if alt_num == s_num:
            continue
        sc = len(claim_stems & alt_rec["stems"])
        if sc > best_score:
            best_score = sc
            best_alt = f"{kind_label} S{alt_num}"
    target_tag = f"{kind_label} S{s_num}"
    return {
        "code": "SUPPLEMENT_CALLOUT_TOPIC_MISMATCH",
        "target": target_tag,
        "target_caption": target_rec["caption_full"][:160],
        "claim_stems": sorted(claim_stems)[:10],
        "suggested_supplement_float": best_alt if best_score >= 2 else None,
        "sentence": sent[:220],
        "message": (
            f"Prose attributes {sorted(claim_stems)[:6]} to {target_tag} "
            f"('{target_rec['caption_full'][:90]}'), which shares zero domain terms with the claim."
        ),
    }


def lint_companion_supplement_callouts(
    prose_only: str,
    s_figs: Mapping[int, dict[str, Any]],
    s_tabs: Mapping[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Verifies plain-text `(Companion Table~S10)` callouts for existence and topic match."""
    issues: list[dict[str, Any]] = []
    seen_sigs: set[tuple[str, str]] = set()
    ubiq_figs = _ubiquitous_supplement_stems(s_figs)
    ubiq_tabs = _ubiquitous_supplement_stems(s_tabs)
    for sent in split_prose_sentences_keep_cites(prose_only):
        for cm in SUPP_CALLOUT_RE.finditer(sent):
            is_fig = cm.group(1).lower().startswith("fig")
            kind_label = "Figure" if is_fig else "Table"
            index_map = s_figs if is_fig else s_tabs
            ubiq = ubiq_figs if is_fig else ubiq_tabs
            s_start = int(cm.group(2))
            s_end = int(cm.group(3)) if cm.group(3) else s_start
            span_nums = list(range(s_start, max(s_start, s_end) + 1))
            for snum in span_nums:
                target_tag = f"{kind_label} S{snum}"
                if snum not in index_map and ("GHOST", target_tag) not in seen_sigs:
                    seen_sigs.add(("GHOST", target_tag))
                    issues.append({
                        "code": "GHOST_SUPPLEMENT_CALLOUT",
                        "target": target_tag,
                        "available_count": len(index_map),
                        "sentence": sent[:220],
                        "message": f"Prose cites {target_tag}, which does not exist in the supplement ({len(index_map)} {kind_label.lower()}s declared).",
                    })
            if all(sn in index_map for sn in span_nums):
                sig = ("MISMATCH", f"{kind_label} S{s_start}-S{s_end}:{sent}")
                if sig not in seen_sigs:
                    if len(span_nums) == 1:
                        eff_map: Mapping[int, dict[str, Any]] = index_map
                    else:
                        union_stems: set[str] = set()
                        for sn in span_nums:
                            union_stems.update(index_map[sn]["stems"])
                        eff_map = {
                            **index_map,
                            s_start: {
                                "caption_full": " / ".join(index_map[sn]["caption_full"][:60] for sn in span_nums),
                                "stems": union_stems,
                                "raw_body": "\n".join(index_map[sn]["raw_body"] for sn in span_nums),
                            },
                        }
                    mismatch = _check_callout_topic_entailment(
                        sent, cm, s_start, kind_label, eff_map, ubiq
                    )
                    if mismatch is not None:
                        if len(span_nums) > 1:
                            mismatch["target"] = f"{kind_label}s S{s_start}--S{s_end}"
                        seen_sigs.add(sig)
                        issues.append(mismatch)
    return issues


def _infer_column_direction(hdr: str) -> bool | None:
    """Infers metric polarity (`True` = higher-is-better, `False` = lower-is-better)."""
    leaf = hdr.split("/")[-1]
    if "↓" in hdr:
        return False
    if "↑" in hdr:
        return True
    if re.search(r"\b(?:error|loss)\s+reduction\b", hdr, flags=re.IGNORECASE):
        return True
    if HIGHER_METRIC_COL_RE.search(leaf) and not LOWER_METRIC_COL_RE.search(leaf):
        return True
    if LOWER_METRIC_COL_RE.search(leaf) and not HIGHER_METRIC_COL_RE.search(leaf):
        return False
    if LOWER_METRIC_COL_RE.search(hdr):
        return False
    if HIGHER_METRIC_COL_RE.search(hdr):
        return True
    return None


def _row_has_rival_score(row_cells: list[str]) -> bool:
    """Returns True when at least one cell in `row_cells` parses as a numeric score."""
    return any(bool(RIVAL_SCORE_CELL_RE.match(_clean_latex_cell(rc))) for rc in row_cells)


def _parse_tabular_headers_and_data(tab_content: str) -> tuple[list[str], list[list[str]]]:
    """Merges multi-row Booktabs headers (`/`-separated) and collects metric data rows."""
    segments = re.split(r"\\(?:midrule|hline)\b", tab_content)
    header_rows: list[list[str]] = []
    data_rows: list[list[str]] = []
    for seg in segments:
        rows = [r for r in _split_tabular_rows(seg) if any(_clean_latex_cell(c) for c in r)]
        for r in rows:
            if _row_has_rival_score(r):
                data_rows.append(r)
            elif not data_rows:
                if len(r) == 1 and r[0].lstrip().startswith(r"\multicolumn"):
                    continue
                header_rows.append(_expand_header_row(r))
    if not header_rows:
        return [], data_rows
    max_c = max(len(hr) for hr in header_rows)
    merged: list[str] = []
    for c_idx in range(max_c):
        parts: list[str] = []
        for hr in header_rows:
            if c_idx < len(hr) and hr[c_idx] and (not parts or parts[-1] != hr[c_idx]):
                parts.append(hr[c_idx])
        merged.append(" / ".join(parts))
    return merged, data_rows


def _detect_method_column(expanded_rows: Sequence[Sequence[str]], has_multirow_col0: bool) -> int:
    """Identifies the method-name column (`1` when column `0` is a `\\multirow` dataset group)."""
    if has_multirow_col0 and expanded_rows and all(len(r) >= 3 for r in expanded_rows):
        col1_vals = [r[1] for r in expanded_rows if r[1] and not RIVAL_SCORE_CELL_RE.match(r[1])]
        if len(set(col1_vals)) >= 2:
            return 1
    return 0


def _strip_related_work_sections(prose: str) -> str:
    """Removes `Related Work` / `Background` sections so background mentions don't mask rival wins."""
    headings = list(re.finditer(r"\\section\*?\{([^{}]+)\}", prose))
    if not headings:
        return prose
    kept: list[str] = [prose[: headings[0].start()]]
    for idx, hm in enumerate(headings):
        end = headings[idx + 1].start() if idx + 1 < len(headings) else len(prose)
        title_low = hm.group(1).lower()
        if not any(kw in title_low for kw in ("related work", "prior work", "background", "literature")):
            kept.append(prose[hm.start() : end])
    return "\n".join(kept)


_RIVAL_EXPLAIN_CUE_RE = re.compile(
    r"\b(?:although|though|while|whereas|despite|outperform\w*|exceed\w*|surpass\w*|beat\w*|"
    r"higher|lower|stronger|better|superior|unconstrained|supervised|full[- ]rank|trade[- ]?off)\b",
    flags=re.IGNORECASE,
)


def lint_unexplained_superior_rows(
    all_tables: list[dict[str, Any]], prose_only: str
) -> list[dict[str, Any]]:
    """Flags >=2-row directional metric columns where an undiscussed/unbolded row beats highlighted rows."""
    active_prose = _strip_related_work_sections(prose_only)
    prose_lower = re.sub(r"\s+", " ", active_prose).lower()
    prose_sents = [s.lower() for s in split_prose_sentences_keep_cites(active_prose)]
    findings: list[dict[str, Any]] = []
    for tab in all_tables:
        for tm in TABULAR_ENV_RE.finditer(tab["raw_body"]):
            tab_content = _strip_leading_tabular_args(tm.group(1), tm.group(2))
            headers, data_rows = _parse_tabular_headers_and_data(tab_content)
            if len(data_rows) < 2 or not headers:
                continue
            max_cols = max(len(headers), *(len(r) for r in data_rows))
            has_mr0 = any(r"\multirow" in (r[0] if r else "") for r in data_rows)
            carry: dict[int, list[Any]] = {}
            expanded_rows = [_expand_data_row_cells(r, max_cols, carry) for r in data_rows]
            m_col = _detect_method_column(expanded_rows, has_mr0)
            for col_idx, hdr in enumerate(headers):
                if col_idx <= m_col or SKIP_NON_SCORE_COL_RE.search(hdr.split("/")[-1]):
                    continue
                hib = _infer_column_direction(hdr)
                if hib is None:
                    continue
                col_entries = _collect_rival_column_entries(
                    data_rows, expanded_rows, m_col, col_idx, prose_lower, prose_sents
                )
                has_bold = any(e["is_bold"] for e in col_entries)
                highlighted = [e for e in col_entries if (e["is_bold"] if has_bold else e["in_prose"])]
                if len(col_entries) < 2 or not highlighted:
                    continue
                best_hi = max(highlighted, key=lambda e: e["val"]) if hib else min(highlighted, key=lambda e: e["val"])
                for rival in col_entries:
                    gap = (rival["val"] - best_hi["val"]) * (1 if hib else -1)
                    if gap <= 1e-9 or (rival["explained_in_prose"] if has_bold else rival["in_prose"]):
                        continue
                    clean_hdr = hdr.replace(" / ", " ")
                    findings.append({
                        "table_label": tab["label"],
                        "column": clean_hdr,
                        "winning_row": rival["method"],
                        "winning_value": rival["raw"],
                        "highlighted_rival": best_hi["method"],
                        "highlighted_value": best_hi["raw"],
                        "message": (
                            f"In {tab['label']} ({clean_hdr}), unhighlighted row '{rival['method']}' ({rival['raw']}) "
                            f"strictly outperforms highlighted '{best_hi['method']}' ({best_hi['raw']}) without prose explanation."
                        ),
                    })
    return findings


def _collect_rival_column_entries(
    raw_rows: Sequence[list[str]],
    expanded_rows: Sequence[list[str]],
    method_col: int,
    col_idx: int,
    prose_lower: str,
    prose_sents: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """Extracts competing numeric entries in column `col_idx` across `expanded_rows`."""
    col_entries: list[dict[str, Any]] = []
    bold_re = re.compile(r"\\(?:textbf|mathbf|bf|underline)\b")
    for raw_r, exp_r in zip(raw_rows, expanded_rows):
        if col_idx >= len(exp_r) or method_col >= len(exp_r):
            continue
        method_name = exp_r[method_col]
        if not method_name or NON_COMPETING_ROW_RE.search(method_name):
            continue
        mm = RIVAL_SCORE_CELL_RE.match(exp_r[col_idx])
        if not mm:
            continue
        raw_cell = raw_r[col_idx] if col_idx < len(raw_r) else ""
        raw_mcell = raw_r[method_col] if method_col < len(raw_r) else ""
        m_low = method_name.lower().strip()
        m_pat = re.compile(rf"(?<![a-z0-9]){re.escape(m_low)}(?![a-z0-9])") if len(m_low) >= 2 else None
        in_prose = bool(m_pat and m_pat.search(prose_lower))
        raw_num = mm.group(1)
        explained = bool(
            m_pat
            and any(
                m_pat.search(s) and (_matches_excerpt(raw_num, s, allow_unit=True) or _RIVAL_EXPLAIN_CUE_RE.search(s))
                for s in prose_sents
            )
        )
        is_bold = bool(bold_re.search(raw_cell) or bold_re.search(raw_mcell))
        col_entries.append({
            "method": method_name,
            "val": float(raw_num),
            "raw": raw_num,
            "is_bold": is_bold,
            "highlighted": is_bold or in_prose,
            "in_prose": in_prose,
            "explained_in_prose": explained,
        })
    return col_entries


def _is_candidate_manuscript_tex(tex_path: pathlib.Path, root_dir: pathlib.Path) -> bool:
    """Excludes rebuttal letters, latexdiff files, macro files, and standalone TikZ subfiles."""
    if NON_MANUSCRIPT_STEM_RE.match(tex_path.stem):
        return False
    rel_parts = tex_path.relative_to(root_dir).parts[:-1]
    return not any(p.lower() in AUX_SUBDIR_NAMES for p in rel_parts)


def _flatten_headless_tex_dir(tex_files: Sequence[pathlib.Path], root_dir: pathlib.Path) -> str:
    """Flattens a `.documentclass`-less `.tex` directory in `\\input{}` reading order without duplication."""
    included: set[pathlib.Path] = set()
    for tf in tex_files:
        clean_t = strip_comments(tf.read_text(encoding="utf-8", errors="ignore"))
        for m_in in INPUT_RE.finditer(clean_t):
            rel = m_in.group(1).strip()
            if not rel or pathlib.Path(rel).is_absolute():
                continue
            for cand in (tf.parent / rel, tf.parent / f"{rel}.tex", root_dir / rel, root_dir / f"{rel}.tex"):
                cand_res = cand.resolve()
                if cand_res.is_relative_to(root_dir) and cand_res.is_file():
                    included.add(cand_res)
                    break
    entry_files = [t for t in tex_files if t.resolve() not in included] or list(tex_files)
    entry_files.sort(key=lambda r: (0 if r.stem.lower() in {"main", "paper", "manuscript"} else 1, str(r)))
    return "\n".join(flatten_manuscript(ef, root_dir) for ef in entry_files)


def discover_manuscript_roots(
    target_path: pathlib.Path, supplement_override: pathlib.Path | None = None
) -> tuple[str, str | None, list[pathlib.Path]]:
    """Resolves primary manuscript TeX and optional companion supplement TeX."""
    supp_tex: str | None = None
    doc_roots: list[pathlib.Path] = []
    supp_resolved: pathlib.Path | None = None
    if supplement_override is not None:
        supp_resolved = supplement_override.expanduser().resolve()
        if target_path.resolve() == supp_resolved:
            raise ValueError("Main manuscript and supplement must refer to different files")
        supp_tex = flatten_manuscript(supp_resolved)

    if target_path.is_file():
        full_tex = flatten_manuscript(target_path)
        doc_roots.append(target_path.resolve())
        if supp_resolved is not None and supp_resolved not in doc_roots:
            doc_roots.append(supp_resolved)
        elif supp_tex is None:
            for sib in sorted(target_path.parent.glob("*.tex")):
                if sib.resolve() == target_path.resolve() or NON_MANUSCRIPT_STEM_RE.match(sib.stem):
                    continue
                if SUPP_ROOT_STEM_RE.match(sib.stem):
                    txt = sib.read_text(encoding="utf-8", errors="ignore")
                    if "\\documentclass" in txt:
                        supp_tex = (supp_tex + "\n" if supp_tex else "") + flatten_manuscript(sib)
                        doc_roots.append(sib.resolve())
        return full_tex, supp_tex, doc_roots

    root_dir = target_path.resolve()
    tex_files = [
        t for t in sorted(root_dir.rglob("*.tex")) if _is_candidate_manuscript_tex(t, root_dir)
    ]
    roots = [
        t for t in tex_files if "\\documentclass" in t.read_text(encoding="utf-8", errors="ignore")
    ]
    if supp_resolved is not None:
        tex_files = [path for path in tex_files if path.resolve() != supp_resolved and not SUPP_ROOT_STEM_RE.match(path.stem)]
        roots = [r for r in roots if r.resolve() != supp_resolved and not SUPP_ROOT_STEM_RE.match(r.stem)]
    if not roots:
        combined = _flatten_headless_tex_dir(tex_files, root_dir)
        extra_roots = [t for t in tex_files if t.with_suffix(".pdf").is_file()]
        if supp_resolved is not None:
            extra_roots = [*(extra_roots or tex_files[:1]), supp_resolved]
        return combined, supp_tex, extra_roots

    supp_roots = [r for r in roots if SUPP_ROOT_STEM_RE.match(r.stem)]
    main_roots = [r for r in roots if not SUPP_ROOT_STEM_RE.match(r.stem)]
    if not main_roots:
        main_roots, supp_roots = [roots[0]], roots[1:]
    else:
        main_roots.sort(key=lambda r: (0 if r.stem.lower() in {"main", "paper", "manuscript"} else 1, r.name))

    full_tex = "\n".join(flatten_manuscript(mr, root_dir) for mr in main_roots)
    if supp_tex is None and supp_roots:
        supp_tex = "\n".join(flatten_manuscript(sr, root_dir) for sr in supp_roots)
    final_roots = [*main_roots, *supp_roots]
    if supp_resolved is not None and supp_resolved not in final_roots:
        final_roots.append(supp_resolved)
    return full_tex, supp_tex, final_roots


def _decompress_pdf_blobs(raw: bytes, max_bytes: int = 32 * 1024 * 1024) -> tuple[bytes, bool]:
    """Concatenates raw PDF bytes with bounded tail-first decompressed `/FlateDecode` streams."""
    chunks: list[bytes] = []
    decompressed_total = 0
    truncated = False
    matches = list(re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, flags=re.DOTALL))
    for sm in reversed(matches):
        rem = max_bytes - decompressed_total
        if rem <= 0:
            truncated = True
            break
        payload = sm.group(1)
        per_cap = min(4 * 1024 * 1024, rem)
        for wbits in (15, -15):
            try:
                decomp = zlib.decompressobj(wbits)
                dec = decomp.decompress(payload, per_cap)
                if decomp.unconsumed_tail:
                    truncated = True
                chunks.append(dec)
                decompressed_total += len(dec)
                break
            except zlib.error:
                continue
    return b"\n".join([raw, *chunks]), truncated


def _decode_pdf_string_bytes(raw_bytes: bytes) -> str:
    """Decodes PDF UTF-16BE (with BOM or null-interleaved) or UTF-8/Latin-1 bytes."""
    if raw_bytes.startswith(b"\xfe\xff"):
        return raw_bytes[2:].decode("utf-16-be", errors="ignore").strip()
    if raw_bytes.startswith(b"\xff\xfe"):
        return raw_bytes[2:].decode("utf-16-le", errors="ignore").strip()
    if len(raw_bytes) >= 4 and len(raw_bytes) % 2 == 0 and raw_bytes[0:1] == b"\x00":
        return raw_bytes.decode("utf-16-be", errors="ignore").strip()
    try:
        return raw_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw_bytes.decode("latin-1", errors="ignore").strip()


def _extract_pdf_paren_string(blob: bytes, start_paren: int) -> bytes:
    """Unescapes a balanced PDF literal string `(...)` including octal `\\ddd` and `\\(` `\\)`."""
    out = bytearray()
    i, n = start_paren + 1, len(blob)
    depth = 1
    esc_map = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
    while i < n and depth > 0:
        b = blob[i]
        if b == 0x5C:  # backslash
            i += 1
            if i >= n:
                break
            nxt = blob[i]
            if 0x30 <= nxt <= 0x37:
                oct_digits = bytes([nxt])
                for _ in range(2):
                    if i + 1 < n and 0x30 <= blob[i + 1] <= 0x37:
                        i += 1
                        oct_digits += bytes([blob[i]])
                    else:
                        break
                out.append(int(oct_digits, 8) & 0xFF)
            elif nxt in (0x0A, 0x0D):
                if nxt == 0x0D and i + 1 < n and blob[i + 1] == 0x0A:
                    i += 1
            else:
                out.append(esc_map.get(nxt, nxt))
            i += 1
            continue
        if b == 0x28:
            depth += 1
            out.append(b)
        elif b == 0x29:
            depth -= 1
            if depth > 0:
                out.append(b)
        else:
            out.append(b)
        i += 1
    return bytes(out)


def _is_non_anonymous_author(val: str) -> bool:
    """Returns True when a decoded author string represents non-anonymous identity metadata."""
    clean = re.sub(r"\s+", " ", val).strip()
    return bool(clean) and clean.lower() not in {"anonymous", "anonymous authors", "unknown", "none", "n/a"}


def _decode_pdf_hex_token(raw_hex: bytes) -> str:
    """Decodes a PDF `<hex>` token (with odd-digit trailing-zero padding) to text."""
    hex_clean = re.sub(rb"\s+", b"", raw_hex)
    if not hex_clean:
        return ""
    if len(hex_clean) % 2 == 1:
        hex_clean += b"0"
    return _decode_pdf_string_bytes(bytes.fromhex(hex_clean.decode("ascii")))


def _detect_indirect_pdf_author(blob: bytes, pdf_name: str) -> str | None:
    """Resolves indirect `/Author N G R` object references and checks for non-anonymous names."""
    refs = list(re.finditer(rb"/Author\s+(\d+)\s+(\d+)\s+R\b", blob))
    if not refs:
        return None
    obj_map = {
        (int(m.group(1)), int(m.group(2))): m.group(3)
        for m in re.finditer(rb"\b(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj\b", blob, flags=re.DOTALL)
    }
    for rm in refs:
        oid, gid = int(rm.group(1)), int(rm.group(2))
        body = obj_map.get((oid, gid), b"")
        p_idx = body.find(b"(")
        if p_idx != -1:
            val = _decode_pdf_string_bytes(_extract_pdf_paren_string(body, p_idx))
            if _is_non_anonymous_author(val):
                return f"{pdf_name}: /Author {oid} {gid} R ({val[:80]})"
        hm = re.search(rb"<([0-9A-Fa-f\s]+)>", body)
        if hm:
            val = _decode_pdf_hex_token(hm.group(1))
            if _is_non_anonymous_author(val):
                return f"{pdf_name}: /Author {oid} {gid} R <hex> ({val[:80]})"
    return None


def _detect_pdf_author_leak(pdf_path: pathlib.Path) -> str | None:
    """Checks direct/indirect PDF `/Author` (`(...)`, `<FEFF...>`, `N G R`) and XMP metadata."""
    blob, truncated = _decompress_pdf_blobs(pdf_path.read_bytes(), max_bytes=32 * 1024 * 1024)
    return _scan_pdf_author_metadata(pdf_path.name, blob, truncated)


def _scan_pdf_author_metadata(name: str, blob: bytes, truncated: bool) -> str | None:
    """Scans the same expanded bytes used for validation, including escaped PDF Names."""
    blob = re.sub(
        rb"/[^\x00\s()<>\[\]{}/%]*#[^\x00\s()<>\[\]{}/%]*",
        lambda token: re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), token[0]),
        blob,
    )
    for m_par in re.finditer(rb"/Author\s*\(", blob):
        val = _decode_pdf_string_bytes(_extract_pdf_paren_string(blob, m_par.end() - 1))
        if _is_non_anonymous_author(val):
            return f"{name}: /Author ({val[:80]})"
    for m_hex in re.finditer(rb"/Author\s*<([0-9A-Fa-f\s]+)>", blob):
        val = _decode_pdf_hex_token(m_hex.group(1))
        if _is_non_anonymous_author(val):
            return f"{name}: /Author <hex> ({val[:80]})"
    ind_leak = _detect_indirect_pdf_author(blob, name)
    if ind_leak:
        return ind_leak
    for tag_pat in (
        rb"<[\w.-]+:creator\b[^>]*>(.*?)</[\w.-]+:creator>",
        rb"<[\w.-]+:Author\b[^>]*>(.*?)</[\w.-]+:Author>",
    ):
        for m_xml in re.finditer(tag_pat, blob, flags=re.DOTALL | re.IGNORECASE):
            inner = re.sub(rb"<[^>]+>", b" ", m_xml.group(1)).decode("utf-8", errors="ignore").strip()
            if _is_non_anonymous_author(inner):
                return f"{name}: XMP author ({inner[:80]})"
    for attr_pat in (
        rb'\b[\w.-]+:creator\s*=\s*["\']([^"\']+)["\']',
        rb'\b[\w.-]+:Author\s*=\s*["\']([^"\']+)["\']',
    ):
        for m_at in re.finditer(attr_pat, blob, flags=re.IGNORECASE):
            inner = m_at.group(1).decode("utf-8", errors="ignore").strip()
            if _is_non_anonymous_author(inner):
                return f"{name}: XMP attribute ({inner[:80]})"
    if truncated:
        return f"{name}: PDF stream exceeded decompression budget; anonymity unverified"
    return None


def _neutral_staged_pdf_name(stem: str, used_names: set[str]) -> str:
    """Avoids exposing author or project names through filenames in the staged directory."""
    base = "supplementary" if SUPP_ROOT_STEM_RE.match(stem) else "main"
    candidate = f"{base}.pdf"
    suffix = 2
    while candidate in used_names:
        candidate = f"{base}_{suffix}.pdf"
        suffix += 1
    return candidate


@dataclasses.dataclass(frozen=True)
class _BlindPdf:
    """Immutable link between a verified source digest and its neutral filename."""

    source: pathlib.Path
    name: str
    sha256: str


def _resolve_blind_pack_sources(
    base_dir: pathlib.Path, doc_roots: Sequence[pathlib.Path]
) -> tuple[list[_BlindPdf], list[str]]:
    """Resolves manuscript PDFs and validates headers, page trees, and anonymity."""
    errors: list[str] = []
    sources: list[pathlib.Path] = []
    if doc_roots:
        for root_tex in doc_roots:
            pdf_cand = root_tex.with_suffix(".pdf")
            if not pdf_cand.is_file():
                errors.append(f"MISSING_PDF:{pdf_cand.name}")
            elif pdf_cand not in sources:
                sources.append(pdf_cand)
    else:
        for top_pdf in sorted(base_dir.glob("*.pdf")):
            if top_pdf.is_file() and not NON_MANUSCRIPT_STEM_RE.match(top_pdf.stem):
                sources.append(top_pdf)
    if not sources and not errors:
        errors.append("NO_COMPILED_MANUSCRIPT_PDF_FOUND")

    staged_pairs: list[_BlindPdf] = []
    used_names: set[str] = set()
    for sp in sources:
        raw_pdf = sp.read_bytes()
        if not raw_pdf[:64].lstrip().startswith(b"%PDF-"):
            errors.append(f"INVALID_PDF_HEADER:{sp.name}")
            continue
        blob, truncated = _decompress_pdf_blobs(raw_pdf, max_bytes=32 * 1024 * 1024)
        page_issues = [
            it["code"]
            for it in _scan_pdf_fonts_and_pages(blob, raw_pdf)
            if it["code"] in {"INVALID_OR_CORRUPT_PDF", "PDF_PAGE_COUNT_CORRUPTION"}
        ]
        if truncated or page_issues:
            reason = "TRUNCATED_STREAM" if truncated else ",".join(sorted(set(page_issues)))
            errors.append(f"CORRUPT_OR_EMPTY_PDF:{sp.name}:{reason}")
        leak = _scan_pdf_author_metadata(sp.name, blob, truncated)
        if leak:
            errors.append(f"DEANONYMIZED_PDF_METADATA:{leak}")
        dest_name = _neutral_staged_pdf_name(sp.stem, used_names)
        used_names.add(dest_name)
        staged_pairs.append(_BlindPdf(sp, dest_name, hashlib.sha256(raw_pdf).hexdigest()))
    return staged_pairs, errors


_BLIND_REFEREE_PROMPT_MD = (
    "# Zero-Context Pure-PDF Adversarial Blind Referee Protocol\n\n"
    "> **Physical & Host-Instruction Anti-Spoiler Isolation Contract**:\n"
    "> 1. Run this review in an **orthogonal model family** from the drafting/compliance model.\n"
    "> 2. Lock working directory (`cwd`) strictly to this isolated `blind_pdf_pack` folder—**outside** any repository\n"
    ">    containing `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.tex`, `.py`, `.json`, or git history.\n"
    "> 3. Enforce read-only zero-context subagent isolation (`crucis-blind-referee`; Claude Code: `omitClaudeMd: true` +\n"
    ">    `tools: [Read, Grep, Glob]`; Codex: `fork_context: false`). If a parent-repo canary token appears in your\n"
    ">    context, halt immediately and report `CONTAMINATED_BLIND_CONTEXT`.\n\n"
    "## Mandatory Step 0 — `Paraphrase-First` Naive Comprehension Gate (Never Omit, Even at 0 Defects)\n"
    "Before writing *any* critique, open your report with both 2–5 sentence sections below derived **solely** from the staged PDF(s):\n"
    "- `## 0A. What This Paper Claims (Cold-Start Referee Paraphrase)` — State the core thesis, regime scope, and headline claim in your own words.\n"
    "- `## 0B. How the Baseline, Proposed Operator & Evaluation Protocol Work (Per PDF Only)` — Reconstruct the exact baseline, proposed mechanism/equation, split/unit of inference, and analytical floor from the PDF text and tables.\n"
    "*(Note for authors: If `0A` or `0B` misstates your intended method or protocol, treat it as an **uncontestable `COMPREHENSION_GAP`** and clarify the manuscript/figures structurally—never argue with a cold-start misread.)*\n\n"
    "## Mandatory 4 First-Principles Mathematical & Empirical Audits\n"
    "1. **Degenerate Strata & Analytical Random / 0-Param Floor Audit**:\n"
    "   - Inspect feature quantiles and tie rates across cohorts/strata. Where inputs are constant/clamped, verify analytical Uniform Random expectation and compare proposed methods against every 0-parameter heuristic across Main and Supplement tables.\n"
    "2. **Cross-Protocol Dimensionless Scale Symmetry & Construct Fidelity Audit**:\n"
    "   - Check whether shared temperatures/thresholds (`T`, `tau`, `lambda`) act on objectives with unequal ranges; compare `t=0` initial gaps vs. endpoint gaps and verify prose nouns match exact mathematical operators in table headers.\n"
    "3. **Same-Column Unexplained Superior Rivals & Noise-Flip Fraction**:\n"
    "   - Scan every Main and Supplement table column for unbolded/undiscussed rows outperforming highlighted rows, and verify how many claimed sign flips have two-sided 95% CIs excluding `0`.\n"
    "4. **Main <-> Supplement Claim-to-Table Entailment**:\n"
    "   - Verify every `(Companion Table S*)` / `(Supplementary Fig. S*)` callout sentence against the actual target S-table/figure rows, loss/estimator, and p-values.\n"
)


_PACK_STAGED_META_RE = re.compile(r"<!--\s*srs_staged_pdfs:\s*(\[[^\n]*?\])\s*-->")
_REPO_SPOILER_MARKERS = (
    ".git",
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    ".claude",
    ".codex",
    ".cursorrules",
)


def _is_safe_bare_pdf_filename(name: Any) -> bool:
    """Verifies that a manifest entry is a bare `.pdf` filename free of path separators or `..`."""
    return (
        isinstance(name, str)
        and bool(name)
        and name not in {".", ".."}
        and "/" not in name
        and "\\" not in name
        and name.lower().endswith(".pdf")
        and pathlib.Path(name).name == name
    )


def _verify_outside_repo_context(
    out_resolved: pathlib.Path, source_dirs: Sequence[pathlib.Path]
) -> tuple[bool, list[str]]:
    """Checks that `out_resolved` lies outside manuscript source dirs and ancestor instruction/git trees."""
    reasons: list[str] = []
    for sdir in source_dirs:
        s_res = sdir.resolve()
        if out_resolved == s_res or out_resolved.is_relative_to(s_res):
            reasons.append(f"INSIDE_MANUSCRIPT_SOURCE_DIR:{s_res.name}")
    home_dir = pathlib.Path.home().resolve()
    stop_ancestors = {
        pathlib.Path(tempfile.gettempdir()).resolve(),
        home_dir,
        home_dir / ".gemini",
        home_dir / ".gemini" / "antigravity",
        home_dir / ".gemini" / "antigravity" / "scratch",
    }
    for anc in (out_resolved, *out_resolved.parents):
        if anc in stop_ancestors or anc.parent == anc:
            break
        for marker in _REPO_SPOILER_MARKERS:
            if (anc / marker).exists():
                reasons.append(f"ANCESTOR_REPO_CONTEXT:{anc.name}/{marker}")
    return len(reasons) == 0, reasons


def _pack_prompt(hashes: dict[str, str]) -> str:
    """Binds the generated prompt to the exact bytes of its PDFs without source paths."""
    names = list(hashes)
    return (
        _BLIND_REFEREE_PROMPT_MD
        + f"\n<!-- srs_staged_pdfs: {json.dumps(names)} -->\n"
        + f"<!-- srs_pdf_sha256: {json.dumps(hashes)} -->\n"
    )


def _ensure_safe_blind_pack_dir(out_resolved: pathlib.Path, marker_name: str) -> list[pathlib.Path]:
    """Refuses foreign, legacy, modified, and incomplete packs before replacing any file."""
    if out_resolved.is_symlink():
        raise ValueError(f"Refusing symlink blind pack directory: {out_resolved}")
    if not out_resolved.exists():
        return []
    existing = list(out_resolved.iterdir())
    if not existing:
        return []
    marker_file = out_resolved / marker_name
    if any(e.is_symlink() or not e.is_file() for e in existing) or not marker_file.is_file():
        raise ValueError(f"Refusing to overwrite unmanaged blind pack: {out_resolved}")
    marker_txt = marker_file.read_text(encoding="utf-8")
    matches = _PACK_STAGED_META_RE.findall(marker_txt)
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous srs_staged_pdfs manifest in {marker_file}")
    names = json.loads(matches[0])
    if not isinstance(names, list) or not names or not all(_is_safe_bare_pdf_filename(n) for n in names):
        raise ValueError(f"Invalid srs_staged_pdfs manifest in {marker_file}")
    if len(names) != len(set(names)) or {e.name for e in existing} != {*names, marker_name}:
        raise ValueError(f"Duplicate, missing or foreign file in blind pack: {out_resolved}")
    hashes = {name: hashlib.sha256((out_resolved / name).read_bytes()).hexdigest() for name in names}
    if marker_txt != _pack_prompt(hashes):
        raise ValueError(f"Modified or unhashed blind pack, choose an empty directory: {out_resolved}")
    return existing


def _commit_blind_pack(
    destination: pathlib.Path, marker: str, pairs: Sequence[_BlindPdf]
) -> list[str]:
    """Writes a complete sibling pack first, rolling back on a failed final rename."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    names = [pdf.name for pdf in pairs]
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".blind-stage-") as tmp:
        stage = pathlib.Path(tmp) / "new"
        stage.mkdir()
        for pdf in pairs:
            shutil.copyfile(pdf.source, stage / pdf.name)
        verified = {pdf.name: pdf.sha256 for pdf in pairs}
        (stage / marker).write_text(_pack_prompt(verified), encoding="utf-8")
        _ensure_safe_blind_pack_dir(stage, marker)
        _ensure_safe_blind_pack_dir(destination, marker)
        if not destination.exists():
            stage.rename(destination)
            return names
        # Keep the prior pack outside the staging tree so a failed recovery preserves it.
        backup = pathlib.Path(tmp).with_name(pathlib.Path(tmp).name + ".previous")
        destination.rename(backup)
        try:
            stage.rename(destination)
        except BaseException:
            backup.rename(destination)
            raise
        for old_file in _ensure_safe_blind_pack_dir(backup, marker):
            old_file.unlink()
        backup.rmdir()
    return names


def _build_failed_blind_pack_report(
    out_resolved: pathlib.Path,
    marker_name: str,
    staged_pairs: Sequence[_BlindPdf],
    preflight_errors: Sequence[str],
    outside_ok: bool,
    context_reasons: list[str],
) -> dict[str, Any]:
    """Formats a structured failure report when blind-PDF staging preflight checks fail."""
    has_anon_err = any(e.startswith("DEANONYMIZED_PDF_METADATA:") for e in preflight_errors)
    has_page_err = any(
        e.startswith(("INVALID_PDF_HEADER:", "CORRUPT_OR_EMPTY_PDF:", "MISSING_PDF:", "NO_COMPILED_"))
        for e in preflight_errors
    )
    return {
        "clean": False,
        "isolated_dir": str(out_resolved),
        "staged_pdfs": [],
        "prompt_file": str(out_resolved / marker_name),
        "anonymity_metadata_verified": bool(staged_pairs) and not has_anon_err,
        "pdf_page_tree_verified": bool(staged_pairs) and not has_page_err,
        "pdf_only_directory_verified": False,
        "outside_repo_context_verified": outside_ok,
        "zero_source_leakage_verified": False,
        "context_leakage_reasons": context_reasons,
        "error": "; ".join([*preflight_errors, *context_reasons]) or "NO_COMPILED_MANUSCRIPT_PDF_FOUND",
    }


def stage_blind_pdf_pack(
    target_path: pathlib.Path, out_dir: pathlib.Path, doc_roots: list[pathlib.Path]
) -> dict[str, Any]:
    """Stages ONLY verified manuscript PDFs + Blind Referee brief outside repo/instruction trees."""
    base_dir = (target_path.parent if target_path.is_file() else target_path).resolve()
    if out_dir.expanduser().is_symlink():
        raise ValueError(f"Refusing symlink blind pack target: {out_dir}")
    out_resolved = out_dir.expanduser().resolve()
    marker_name = "BLIND_REFEREE_PROMPT.md"
    source_dirs = [base_dir, *(rt.resolve().parent for rt in doc_roots)]
    outside_ok, context_reasons = _verify_outside_repo_context(out_resolved, source_dirs)
    if not outside_ok:
        return _build_failed_blind_pack_report(
            out_resolved, marker_name, [], [], False, context_reasons
        )
    _ensure_safe_blind_pack_dir(out_resolved, marker_name)
    staged_pairs, preflight_errors = _resolve_blind_pack_sources(base_dir, doc_roots)
    if preflight_errors or not staged_pairs:
        return _build_failed_blind_pack_report(
            out_resolved, marker_name, staged_pairs, preflight_errors, outside_ok, context_reasons
        )

    copied_names = _commit_blind_pack(out_resolved, marker_name, staged_pairs)
    prompt_path = out_resolved / marker_name
    actual_entries = list(out_resolved.iterdir())
    exact_match = (
        len(copied_names) > 0
        and all(e.is_file() and not e.is_symlink() for e in actual_entries)
        and {e.name for e in actual_entries} == {*copied_names, marker_name}
    )
    zero_leak = bool(exact_match and outside_ok)
    out_rep: dict[str, Any] = {
        "clean": zero_leak,
        "isolated_dir": str(out_resolved),
        "staged_pdfs": copied_names,
        "prompt_file": str(prompt_path),
        "anonymity_metadata_verified": True,
        "pdf_page_tree_verified": True,
        "pdf_only_directory_verified": exact_match,
        "outside_repo_context_verified": outside_ok,
        "zero_source_leakage_verified": zero_leak,
        "context_leakage_reasons": context_reasons,
    }
    if not zero_leak and context_reasons:
        out_rep["error"] = "; ".join(context_reasons)
    return out_rep


CROSS_TYPE_REF_RE = re.compile(
    r"(?:\b(?:Fig(?:ure)?s?\.?)\s*~?\s*\\(?:ref|cref|Cref|autoref)\{(?:tab|tbl|sec|eq):[^}]+\}|"
    r"\b(?:Tab(?:le)?s?\.?)\s*~?\s*\\(?:ref|cref|Cref|autoref)\{(?:fig|sec|eq):[^}]+\})",
    flags=re.IGNORECASE,
)
WORKFLOW_LEAK_RE = re.compile(
    r"(?:\ball\s+dois?\s+verified\s+against\s+crossref\b|"
    r"\[claim:\s*[A-Za-z0-9_-]+\]|"
    r"\breflects\s+user-confirmed\b|"
    r"\bindependent\s+review\s+pending\b|"
    r"\bthe\s+honest\s+(?:answer|assessment|take)\s+is\b)",
    flags=re.IGNORECASE,
)
PAREN_DOI_URL_RE = re.compile(r"https?://(?:dx\.)?doi\.org/10\.[^\s}<>]*[()][^\s}<>]*")
BASE14_PDF_FONTS = frozenset({
    "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic",
    "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
    "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique",
    "Symbol", "ZapfDingbats",
})


def lint_surface_and_linkage(
    clean_tex: str, prose_only: str, has_cite_macros: bool
) -> list[dict[str, str]]:
    """Checks cross-type \\ref typos, unlinked literal `[1]` citations, workflow leaks, and paren DOIs."""
    issues: list[dict[str, str]] = []
    for m_ct in CROSS_TYPE_REF_RE.finditer(prose_only):
        issues.append({
            "code": "CROSS_TYPE_REF_MISMATCH",
            "match": re.sub(r"\s+", " ", m_ct.group(0)),
            "message": "Float callout noun disagrees with target label prefix (e.g., Figure \\ref{tab:...}).",
        })
    for m_wl in WORKFLOW_LEAK_RE.finditer(clean_tex):
        issues.append({
            "code": "WORKFLOW_NARRATION_LEAK",
            "match": m_wl.group(0),
            "message": "Internal agent/workflow audit narration leaked into manuscript text.",
        })
    for m_pd in PAREN_DOI_URL_RE.finditer(clean_tex):
        issues.append({
            "code": "UNENCODED_PAREN_DOI",
            "match": m_pd.group(0),
            "message": "Encode parentheses in SICI DOI URLs as %28 and %29 to prevent broken links.",
        })
    for m_ur in _METRIC_CALL_RE.finditer(clean_tex):
        issues.append({
            "code": "UNRESOLVED_METRIC_MACRO",
            "match": m_ur.group(0),
            "message": f"Unexpanded metric macro {m_ur.group(0)} (typo or missing metrics_macros.tex definition).",
        })
    for m_qq in re.finditer(r"\?\?[A-Za-z0-9_:-]+\?\?", clean_tex):
        issues.append({
            "code": "UNRESOLVED_METRIC_MACRO",
            "match": m_qq.group(0),
            "message": f"Rendered placeholder {m_qq.group(0)} indicates an undefined \\Metric key.",
        })
    if has_cite_macros:
        # Mask math and LaTeX command optional arguments before scanning for dead literal `[1]`
        no_math = re.sub(r"\$\$?[^$]*\$\$?|\\\[.*?\\\]", " ", prose_only, flags=re.DOTALL)
        no_opt = re.sub(r"(\\[A-Za-z]+\*?|\})\s*\[[^\]]*\]", r"\1 ", no_math)
        for m_lit in re.finditer(
            r"(?<=[A-Za-z\u4e00-\u9fff])\s+(\[\d{1,3}(?:\s*,\s*\d{1,3})*\])(?=\s+[a-z\u4e00-\u9fff]|\s*[.,;:!?)])",
            no_opt,
        ):
            issues.append({
                "code": "UNLINKED_LITERAL_CITATION",
                "match": m_lit.group(1),
                "message": f"Hard-coded bracket citation {m_lit.group(1)} lacks a \\cite{{}} macro.",
            })
    return issues[:30]


def _audit_tex_log_issues(log_path: pathlib.Path) -> list[dict[str, str]]:
    """Extracts missing-glyph and severe overfull-hbox issues from a TeX `.log` file."""
    issues: list[dict[str, str]] = []
    raw_lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    unwrapped: list[str] = []
    for ln in raw_lines:
        if unwrapped and 78 <= len(unwrapped[-1]) <= 80 and not unwrapped[-1].endswith(("!", ".")):
            unwrapped[-1] += ln
        else:
            unwrapped.append(ln)
    log_txt = "\n".join(unwrapped)
    for m_miss in re.finditer(r"Missing character: There is no (.+?) in font ([^!\n]+)!", log_txt):
        issues.append({
            "code": "MISSING_GLYPH_IN_TEX_LOG",
            "match": f"{m_miss.group(1)} in {m_miss.group(2)}",
            "message": "TeX silently dropped an unrenderable character; check font or math package.",
        })
    for m_ov in re.finditer(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", log_txt):
        if float(m_ov.group(1)) > 15.0:
            issues.append({
                "code": "SEVERE_OVERFULL_HBOX",
                "match": f"{m_ov.group(1)}pt",
                "message": f"Line or float overflows margin by {m_ov.group(1)} pt (> 15 pt).",
            })
    return issues


def _iter_pdf_dicts(blob: bytes) -> Iterator[bytes]:
    """Yields top-level balanced `<< ... >>` PDF dictionaries while skipping nested sub-dicts."""
    i, n = 0, len(blob) - 1
    while i < n:
        pos = blob.find(b"<<", i)
        if pos == -1:
            break
        depth, cur = 1, pos + 2
        while cur < n and depth > 0:
            if blob[cur : cur + 2] == b"<<":
                depth += 1
                cur += 2
            elif blob[cur : cur + 2] == b">>":
                depth -= 1
                cur += 2
            elif blob[cur : cur + 1] == b"(":
                p_depth = 1
                cur += 1
                while cur <= n and p_depth > 0:
                    if blob[cur : cur + 1] == b"\\":
                        cur += 2
                        continue
                    p_depth += (1 if blob[cur : cur + 1] == b"(" else (-1 if blob[cur : cur + 1] == b")" else 0))
                    cur += 1
            else:
                cur += 1
        if depth == 0:
            yield blob[pos:cur]
        i = pos + 2


def _walk_pdf_pages(node: Any, seen: set[tuple[int, int]], depth: int = 0) -> int:
    """Counts a rooted page tree, rejecting repeated nodes, cycles and inconsistent counts."""
    if depth > 128 or not isinstance(node, pypdf.generic.IndirectObject):
        raise ValueError("Missing or excessively deep PDF page tree")
    key = (node.idnum, node.generation)
    if key in seen:
        raise ValueError("Repeated PDF page tree node")
    seen.add(key)
    obj = node.get_object()
    if not isinstance(obj, pypdf.generic.DictionaryObject):
        raise TypeError("Invalid PDF page tree node")
    if depth and obj.get("/Type") == "/Page":
        return 1
    if obj.get("/Type") != "/Pages":
        raise ValueError("Expected /Pages")
    kids, expected = obj["/Kids"], obj["/Count"]
    if not isinstance(kids, list) or not kids or not isinstance(expected, int):
        raise ValueError("Missing PDF page children or count")
    count = sum(_walk_pdf_pages(child, seen, depth + 1) for child in kids)
    if expected != count:
        raise ValueError("Incorrect PDF page count")
    return count


def _count_reachable_pdf_pages(raw: bytes) -> int | None:
    """Traverses only the trailer's /Root -> /Catalog -> /Pages tree, including object streams."""
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw), strict=True)
        catalog = reader.trailer["/Root"]
        if catalog.get("/Type") != "/Catalog":
            return None
        return _walk_pdf_pages(catalog.raw_get("/Pages"), set())
    except (pypdf.errors.PyPdfError, ValueError, TypeError, KeyError, AttributeError,
            IndexError, OverflowError, RecursionError, OSError):
        return None


def _scan_pdf_fonts_and_pages(blob: bytes, raw: bytes | None = None) -> list[dict[str, str]]:
    """Reads page structure from the original PDF, using expanded bytes only for diagnostics."""
    issues: list[dict[str, str]] = []
    if re.search(rb"/Subtype\s*/Type3\b", blob):
        issues.append({
            "code": "BITMAP_TYPE3_FONT_DETECTED",
            "match": "/Subtype /Type3",
            "message": "Compiled PDF embeds bitmap Type-3 fonts (rejected by NeurIPS/ICML/IEEE); use Type-42/Type-1.",
        })
    seen_unembedded: set[str] = set()
    leaf_pages = 0
    root_counts: list[int] = []
    all_counts: list[int] = []
    for blk in _iter_pdf_dicts(blob):
        if re.search(rb"/Type\s*/FontDescriptor\b", blk):
            fn_m = re.search(rb"/FontName\s*/([A-Za-z0-9_.+-]+)", blk)
            fname = fn_m.group(1).decode("latin-1", errors="ignore") if fn_m else "Unknown"
            if (
                fname not in seen_unembedded
                and fname.split("+")[-1] not in BASE14_PDF_FONTS
                and not re.search(rb"/FontFile[23]?\b", blk)
            ):
                seen_unembedded.add(fname)
                issues.append({"code": "UNEMBEDDED_PDF_FONT", "match": fname, "message": f"Font '{fname}' lacks an embedded /FontFile stream."})
        if re.search(rb"/Type\s*/Page\b(?!s)", blk):
            leaf_pages += 1
        elif re.search(rb"/Type\s*/Pages\b", blk):
            cm = re.search(rb"/Count\s+(\d+)", blk)
            if cm:
                c_val = int(cm.group(1))
                all_counts.append(c_val)
                if not re.search(rb"/Parent\b", blk):
                    root_counts.append(c_val)
    reachable = _count_reachable_pdf_pages(raw if raw is not None else blob)
    if not reachable:
        expected_pages = max(root_counts or all_counts or [0])
        inconsistent = expected_pages and leaf_pages and expected_pages != leaf_pages
        issues.append({
            "code": "PDF_PAGE_COUNT_CORRUPTION" if inconsistent else "INVALID_OR_CORRUPT_PDF",
            "match": f"leaf={leaf_pages}, count={expected_pages}, reachable={reachable}",
            "message": "Unable to verify a nonempty /Root -> /Catalog -> /Pages tree with consistent counts.",
        })
    return issues


def audit_compiled_pdf_and_log(
    pdf_path: pathlib.Path | None, log_path: pathlib.Path | None = None
) -> dict[str, Any]:
    """Audits compiled PDF page-tree integrity, Type-3/unembedded fonts, and TeX .log missing glyphs."""
    if pdf_path is not None and not pdf_path.is_file():
        raise FileNotFoundError(f"Compiled PDF not found: {pdf_path}")
    if log_path is not None and not log_path.is_file():
        raise FileNotFoundError(f"TeX .log file not found: {log_path}")
    issues: list[dict[str, str]] = []
    resolved_log = log_path or (pdf_path.with_suffix(".log") if (pdf_path and pdf_path.with_suffix(".log").is_file()) else None)
    if resolved_log is not None and resolved_log.is_file():
        issues.extend(_audit_tex_log_issues(resolved_log))

    if pdf_path is not None and pdf_path.is_file():
        raw = pdf_path.read_bytes()
        if not raw.lstrip().startswith(b"%PDF-"):
            issues.append({
                "code": "INVALID_OR_CORRUPT_PDF",
                "match": "missing %PDF- header",
                "message": f"File '{pdf_path.name}' is not a valid PDF document.",
            })
            return {"clean": False, "issues": issues}
        blob, truncated = _decompress_pdf_blobs(raw)
        if truncated:
            issues.append({
                "code": "PDF_STREAM_DECOMPRESSION_TRUNCATED",
                "match": ">32 MiB decompressed streams",
                "message": "PDF exceeded decompression budget; font and page scan incomplete.",
            })
        issues.extend(_scan_pdf_fonts_and_pages(blob, raw))
    return {"clean": len(issues) == 0, "issues": issues}


def _apply_balanced_macro_op(tex: str, cmd_regex: str, mode: str) -> str:
    """Deletes (`mode='drop'`) or unwraps (`mode='keep'`, `'keep2'`) balanced-brace LaTeX macros."""
    pat = re.compile(cmd_regex)
    out = tex
    search_from = 0
    while True:
        m = pat.search(out, search_from)
        if not m:
            break
        i = m.end()
        n = len(out)
        args: list[str] = []
        n_args = 2 if mode == "keep2" else 1
        ok = True
        for _ in range(n_args):
            while i < n and out[i].isspace():
                i += 1
            if i >= n or out[i] != "{":
                ok = False
                break
            depth = 1
            i += 1
            start_arg = i
            while i < n and depth > 0:
                if out[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if out[i] == "{":
                    depth += 1
                elif out[i] == "}":
                    depth -= 1
                i += 1
            args.append(out[start_arg : max(start_arg, i - 1)])
        if not ok:
            search_from = m.end()
            continue
        repl = "" if mode == "drop" else args[-1]
        out = out[: m.start()] + repl + out[i:]
        search_from = m.start()
    return out


def _strip_revision_markup(tex: str) -> str:
    """Strips nested LaTeX revision & latexdiff macros (`\\added`, `\\deleted`, `\\DIFadd`, `\\DIFdel`)."""
    out = strip_comments(tex)
    out = re.sub(r"\\DIFdelbegin\b.*?\\DIFdelend\b", "", out, flags=re.DOTALL)
    out = re.sub(r"\\DIFadd(?:begin|end)\b", "", out)
    out = _apply_balanced_macro_op(out, r"\\(?:deleted|DIFdel)\s*(?=\{)", "drop")
    out = _apply_balanced_macro_op(out, r"\\textcolor\s*(?=\{)", "keep2")
    out = _apply_balanced_macro_op(
        out, r"\\(?:added|revised|revtext|DIFadd|textbf|textit|emph)\s*(?=\{)", "keep"
    )
    return re.sub(r"\s+", " ", out).strip()


_REVISION_MATH_SPAN_RE = re.compile(
    r"\$\$[\s\S]*?\$\$|\$[^$]+\$|\\\[[\s\S]*?\\\]|\\\(.*?\\\)|"
    r"\\begin\{(equation|align|gather|multline)\*?\}[\s\S]*?\\end\{\1\*?\}"
)


def _lowercase_prose_preserve_math(text: str) -> str:
    """Lowercases prose tokens while preserving exact symbol case inside LaTeX math spans."""
    out: list[str] = []
    last = 0
    for mm in _REVISION_MATH_SPAN_RE.finditer(text):
        out.append(text[last : mm.start()].lower())
        out.append(mm.group(0))
        last = mm.end()
    out.append(text[last:].lower())
    return "".join(out)


def _matches_excerpt(excerpt: str, text: str, *, allow_unit: bool = False) -> bool:
    """Requires whole words and numbers, including signs, decimal digits and percent units."""
    left = r"(?<!\w)" if re.match(r"\w", excerpt) else ""
    right = r"(?!\w)" if re.search(r"\w$", excerpt) else ""
    if excerpt[0].isdigit():
        left += r"(?<![.+−-])(?<!\d,)"
    if excerpt[-1].isdigit():
        right += r"(?![.,]\d)" if allow_unit else r"(?![.,]\d|\\?%)"
    elif re.search(r"\d[.,]$", excerpt):
        right += r"(?!\d)"
    return bool(re.search(left + re.escape(excerpt) + right, text))


def audit_revision_package(
    main_tex: str, response_tex: str | None = None, marked_tex: str | None = None
) -> dict[str, Any]:
    """Verifies 3-way consistency across latest manuscript, response letter quotes, and marked diff."""
    issues: list[dict[str, str]] = []
    stripped_main = _strip_revision_markup(main_tex)
    norm_main = _lowercase_prose_preserve_math(stripped_main)

    if response_tex is not None:
        clean_resp = strip_comments(response_tex)
        for macro in (r"\\RevisedExcerpt\s*\{", r"\\revquote\s*\{", r"\\quotedrevision\s*\{"):
            pos = 0
            while True:
                m = re.search(macro, clean_resp[pos:])
                if not m:
                    break
                excerpt = extract_balanced_braces(clean_resp[pos + m.start() :], macro)
                pos += m.end() + len(excerpt)
                norm_exc = _lowercase_prose_preserve_math(_strip_revision_markup(excerpt)).strip()
                if len(norm_exc) < 2:
                    issues.append({
                        "code": "EMPTY_OR_TRIVIAL_REVISION_QUOTE",
                        "excerpt": norm_exc,
                        "message": "Quoted revision excerpt in response letter is empty or <2 characters.",
                    })
                elif not _matches_excerpt(norm_exc, norm_main):
                    issues.append({
                        "code": "QUOTE_NOT_IN_MANUSCRIPT",
                        "excerpt": norm_exc[:140],
                        "message": "Quoted revision excerpt in response letter does not match the current manuscript verbatim.",
                    })

        blocks = re.findall(r"\\(ReviewerComment|AuthorResponse)\s*\{", clean_resp)
        n_comm, n_resp = blocks.count("ReviewerComment"), blocks.count("AuthorResponse")
        if n_comm != n_resp:
            issues.append({
                "code": "COMMENT_RESPONSE_COUNT_MISMATCH",
                "excerpt": f"ReviewerComment={n_comm}, AuthorResponse={n_resp}",
                "message": "Number of \\ReviewerComment blocks does not equal \\AuthorResponse blocks.",
            })
        elif blocks != ["ReviewerComment", "AuthorResponse"] * n_comm:
            issues.append({
                "code": "COMMENT_RESPONSE_ORDER_MISMATCH", "excerpt": ", ".join(blocks[:6]),
                "message": "Each reviewer comment must be followed by its author response.",
            })
        elif not blocks and not re.search(r"\\(?:RevisedExcerpt|revquote|quotedrevision)\s*\{", clean_resp):
            issues.append({
                "code": "NO_RESPONSE_MACROS", "excerpt": "",
                "message": "No review/response blocks or quoted revisions were available for comparison.",
            })

    if marked_tex is not None:
        stripped_marked = _strip_revision_markup(marked_tex)
        if stripped_marked != stripped_main:
            issues.append({
                "code": "CLEAN_MARKED_TEXT_MISMATCH",
                "excerpt": "",
                "message": "Stripping revision macros from marked.tex does not yield clean main.tex verbatim.",
            })
    return {"clean": len(issues) == 0, "issues": issues}


@dataclasses.dataclass(frozen=True)
class LintOptions:
    """Configuration toggles and companion inputs for `lint_tex_source`."""

    check_abstract: bool = True
    check_consistency: bool = True
    check_deslop: bool = True
    check_priority: bool = True
    check_rivals: bool = True
    check_surface: bool = True
    bib_years: Mapping[str, int] | None = None
    baseline_tex: str | None = None
    supplement_tex: str | None = None
    macros_tex: str = ""


def _parse_declared_floats(
    clean_tex: str,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    set[str],
    list[tuple[int, str]],
    list[dict[str, str]],
]:
    """Extracts figure/table records, declared labels, section positions, and unlabeled-float issues."""
    sections_index = [
        (sm.start(), re.sub(r"\s+", " ", sm.group(1)).strip())
        for sm in SECTION_HEADING_RE.finditer(clean_tex)
    ]
    app_m = re.search(r"\\appendix\b", clean_tex)
    app_pos = app_m.start() if app_m else len(clean_tex) + 1

    def _nearest_section(pos: int) -> str:
        sec = "(preamble/root)"
        for spos, stitle in sections_index:
            if spos <= pos:
                sec = stitle
            else:
                break
        return sec

    declared_figures: list[dict[str, Any]] = []
    declared_tables: list[dict[str, Any]] = []
    declared_set: set[str] = set()
    unlabeled_issues: list[dict[str, str]] = []
    for m in FLOAT_ENV_RE.finditer(clean_tex):
        raw_kind = m.group(1).rstrip("*")
        env_type = "figure" if "figure" in raw_kind else "table"
        body = m.group(2)
        stored_body = m.group(0) if raw_kind == "longtable" else body
        outer_body = SUBFLOAT_ENV_RE.sub(" ", body)
        caption = extract_balanced_caption(body)
        parent_labels = [lb.strip() for lb in LABEL_RE.findall(outer_body) if lb.strip()]
        all_labels = [lb.strip() for lb in LABEL_RE.findall(body) if lb.strip()]
        if not parent_labels:
            unlabeled_issues.append({
                "code": "UNLABELED_VISUAL_FLOAT",
                "match": f"{env_type}: {caption[:70] or '(no caption)'}",
                "message": f"Declared {env_type} float lacks a parent \\label{{...}} and cannot be cross-referenced.",
            })
            continue
        rec = {
            "kind": env_type,
            "label": parent_labels[0],
            "all_labels": all_labels,
            "in_appendix": m.start() >= app_pos,
            "section": _nearest_section(m.start()),
            "raw_body": stored_body,
            "caption_full": caption,
            "caption_preview": caption[:200],
        }
        declared_set.update(all_labels)
        if env_type == "figure":
            declared_figures.append(rec)
        else:
            declared_tables.append(rec)
    return declared_figures, declared_tables, declared_set, sections_index, unlabeled_issues


def _collect_prose_refs(
    prose_only: str, declared_order: Sequence[str]
) -> tuple[list[str], set[str], dict[str, int]]:
    """Collects cited visual labels in reading order, expanding `\\crefrange{a}{b}` spans."""
    events: list[tuple[int, str]] = []
    for rm in REF_RE.finditer(prose_only):
        for raw_k in rm.group(1).split(","):
            if raw_k.strip():
                events.append((rm.start(), raw_k.strip()))
    for cm in CREFRANGE_RE.finditer(prose_only):
        k1, k2 = cm.group(1).strip(), cm.group(2).strip()
        if k1 in declared_order and k2 in declared_order:
            i1, i2 = declared_order.index(k1), declared_order.index(k2)
            lo, hi = min(i1, i2), max(i1, i2)
            for k_mid in declared_order[lo : hi + 1]:
                events.append((cm.start(), k_mid))
        else:
            for k in (k1, k2):
                if k:
                    events.append((cm.start(), k))
    events.sort(key=lambda t: t[0])
    first_seen_order: list[str] = []
    seen_refs: set[str] = set()
    ref_counts: dict[str, int] = {}
    for _, k in events:
        ref_counts[k] = ref_counts.get(k, 0) + 1
        if k not in seen_refs:
            seen_refs.add(k)
            first_seen_order.append(k)
    return first_seen_order, seen_refs, ref_counts


def _audit_callout_order_and_orphans(
    prose_only: str,
    declared_figures: list[dict[str, Any]],
    declared_tables: list[dict[str, Any]],
    declared_set: set[str],
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[str], dict[str, int]]:
    """Checks orphan visuals, sequential callout order (main vs appendix), and undefined `\\ref`s."""
    decl_labels = [it["label"] for it in (declared_figures + declared_tables)]
    first_seen_order, seen_refs, ref_counts = _collect_prose_refs(prose_only, decl_labels)

    orphan_visuals = [
        {"kind": it["kind"], "label": it["label"], "caption_preview": it["caption_preview"]}
        for it in (declared_figures + declared_tables)
        if not any(lb in seen_refs for lb in it["all_labels"])
    ]
    out_of_order: list[dict[str, Any]] = []
    for kind_name, full_list in (("figure", declared_figures), ("table", declared_tables)):
        for is_app in (False, True):
            decl_list = [it for it in full_list if bool(it.get("in_appendix")) == is_app]
            cited_decl: list[tuple[int, str, int]] = []
            for decl_idx, item in enumerate(decl_list, start=1):
                positions = [first_seen_order.index(lb) for lb in item["all_labels"] if lb in seen_refs]
                if positions:
                    cited_decl.append((min(positions), item["label"], decl_idx))
            cited_decl.sort(key=lambda t: t[0])
            max_decl, max_lbl = 0, ""
            for _, label, decl_idx in cited_decl:
                if decl_idx < max_decl:
                    out_of_order.append({
                        "kind": kind_name,
                        "label": label,
                        "declared_number": decl_idx,
                        "cited_after_label": max_lbl,
                        "cited_after_number": max_decl,
                    })
                else:
                    max_decl, max_lbl = decl_idx, label

    undefined_refs = sorted(
        k
        for k in seen_refs
        if k not in declared_set and k.lower().startswith(("fig:", "tab:", "tbl:", "sec:", "eq:", "alg:", "app:"))
    )
    return orphan_visuals, out_of_order, undefined_refs, ref_counts


def _build_visual_inventory(
    declared_figures: list[dict[str, Any]],
    declared_tables: list[dict[str, Any]],
    prose_only: str,
    ref_counts: Mapping[str, int],
) -> list[dict[str, Any]]:
    """Builds the structured 5-Gate Visual Inventory across declared figures and tables."""
    inventory: list[dict[str, Any]] = []
    for kind_name, decl_list in (("figure", declared_figures), ("table", declared_tables)):
        for idx, item in enumerate(decl_list, start=1):
            total_cites = sum(ref_counts.get(lb, 0) for lb in item["all_labels"])
            sub_decl = extract_subpanels_from_caption(item["caption_full"]) if kind_name == "figure" else []
            sub_cited = extract_cited_subpanels(prose_only, item["all_labels"]) if sub_decl else []
            inventory.append({
                "id": f"{'Figure' if kind_name == 'figure' else 'Table'} {idx}",
                "kind": kind_name,
                "number": idx,
                "label": item["label"],
                "section": item["section"],
                "callout_count": total_cites,
                "first_callout_sentence": extract_first_callout_sentence(prose_only, item["all_labels"]),
                "caption_first_sentence": extract_first_sentence(item["caption_full"]),
                "subpanels_declared": sub_decl,
                "subpanels_explicitly_cited": sub_cited,
                "uncited_subpanels_hint": [sp for sp in sub_decl if sp not in sub_cited] if sub_decl else [],
            })
    return inventory


def _assemble_lint_report(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Computes `counts` and `clean` directly from the assembled lint payload."""
    blocking_keys = (
        "orphan_visuals", "out_of_order_callouts", "undefined_visual_refs", "pointer_topic_sentences",
        "weak_descriptive_figure_captions", "cross_table_conflicts", "abstract_unmatched_numbers",
        "ai_slop_tells", "priority_claim_issues", "companion_supplement_issues",
        "unexplained_superior_rows", "surface_and_linkage_issues", "dropped_baseline_citations",
    )
    abs_warnings = payload["abstract_narrative"]["warnings"]
    counts = {
        "declared_figures": payload["_n_figs"],
        "declared_tables": payload["_n_tabs"],
        "declared_supplement_figures": payload["_n_sfigs"],
        "declared_supplement_tables": payload["_n_stabs"],
        "extracted_table_metric_cells": payload["_n_table_cells"],
        "abstract_narrative_warnings": len(abs_warnings),
        "section_citation_overlaps": len(payload["section_citation_overlaps"]),
        **{k: len(payload[k]) for k in blocking_keys},
    }
    clean = not abs_warnings and not any(payload[k] for k in blocking_keys)
    out = {k: v for k, v in payload.items() if not k.startswith("_")}
    out["pointer_topic_sentences"] = out["pointer_topic_sentences"][:25]
    return {"counts": counts, "clean": clean, **out}


def _is_exempt_fig1_schematic_pointer(match_text: str, fig1_labels: frozenset[str]) -> bool:
    """Allows `'Figure 1 illustrates/depicts...'` exclusively on conceptual Figure 1 schematics."""
    if not re.search(r"\b(?:illustrates?|depicts?)\b", match_text, flags=re.IGNORECASE):
        return False
    if not re.search(r"\bFig(?:ure)?\.?\b", match_text, flags=re.IGNORECASE):
        return False
    ref_m = REF_RE.search(match_text)
    return bool(ref_m and ref_m.group(1).strip() in fig1_labels)


def _merge_caption_undefined_refs(
    undefined_prose_refs: Sequence[str], captions_text: str, known_labels: set[str]
) -> list[str]:
    """Merges undefined `fig:`/`tab:`/`tbl:`/`sec:` references occurring inside float captions."""
    _, cap_seen, _ = _collect_prose_refs(captions_text, [])
    extra = {
        k
        for k in cap_seen
        if k not in known_labels and k.lower().startswith(("fig:", "tab:", "tbl:", "sec:", "eq:", "alg:", "app:"))
    }
    return sorted(set(undefined_prose_refs) | extra)


def _supplement_linkage(
    supp_exp: str, prose_and_caps: str, known_labels: set[str],
    s_figs: Mapping[int, dict[str, Any]], s_tabs: Mapping[int, dict[str, Any]],
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[str], list[dict[str, str]]]:
    """Audits supplement references, including cross-root and plain-text S-number callouts."""
    figures, tables, _, _, unlabeled = _parse_declared_floats(supp_exp)
    prose = f"{prose_and_caps}\n{FLOAT_ENV_RE.sub(' ', supp_exp)}"
    orphans, order, undefined, _ = _audit_callout_order_and_orphans(prose, figures, tables, known_labels)
    captions = "\n".join(item["caption_full"] for item in (*figures, *tables))
    undefined = _merge_caption_undefined_refs(undefined, captions, known_labels)
    mentioned: set[str] = set()
    for match in SUPP_CALLOUT_RE.finditer(prose):
        start = int(match[2])
        end = int(match[3]) if match[3] else start
        index = s_figs if match[1].lower().startswith("fig") else s_tabs
        mentioned.update(rec["label"] for n, rec in index.items() if start <= n <= end)
    return [o for o in orphans if o["label"] not in mentioned], order, undefined, unlabeled


def _pointer_sentences(prose_only: str, fig1_labels: frozenset[str]) -> list[str]:
    """Collects prose pointers with their surrounding sentences."""
    norm_prose = re.sub(r"\s+", " ", prose_only)
    return [
        norm_prose[pm.start() : (norm_prose.find(".", pm.end()) + 1 if norm_prose.find(".", pm.end()) != -1 else pm.start() + 180)].strip()[:220]
        for pm in POINTER_TOPIC_RE.finditer(norm_prose)
        if not _is_exempt_fig1_schematic_pointer(pm.group(0), fig1_labels)
    ]


def lint_tex_source(
    tex_text: str,
    options: LintOptions | None = None,
    **option_overrides: Any,
) -> dict[str, Any]:
    """Runs full Prose <-> Visual, Abstract ABT, Cross-Table, Supplement, and Surface audits."""
    opts = dataclasses.replace(options or LintOptions(), **option_overrides) if option_overrides else (options or LintOptions())
    clean_tex = expand_metric_macros(strip_comments(tex_text), opts.macros_tex)
    supp_exp = expand_metric_macros(strip_comments(opts.supplement_tex), f"{opts.macros_tex}\n{tex_text}") if opts.supplement_tex is not None else None
    declared_figures, declared_tables, declared_set, sections_index, unlabeled_issues = _parse_declared_floats(clean_tex)
    all_doc_labels = declared_set | {lb.strip() for lb in LABEL_RE.findall(clean_tex) if lb.strip()}
    supp_labels = {lb.strip() for lb in LABEL_RE.findall(supp_exp) if lb.strip()} if supp_exp else set()
    known_labels = all_doc_labels | supp_labels
    prose_only = FLOAT_ENV_RE.sub(" ", clean_tex)
    captions_text = "\n".join(it["caption_full"] for it in (*declared_figures, *declared_tables) if it["caption_full"])
    prose_and_caps = f"{prose_only}\n{captions_text}"
    orphan_visuals, out_of_order, undef_prose, ref_counts = _audit_callout_order_and_orphans(
        prose_only, declared_figures, declared_tables, known_labels
    )
    undefined_visual_refs = _merge_caption_undefined_refs(undef_prose, captions_text, known_labels)
    fig1_labels = frozenset(declared_figures[0]["all_labels"]) if declared_figures else frozenset()
    pointer_sentences = _pointer_sentences(prose_only, fig1_labels)
    weak_captions = [
        {"label": fig["label"], "caption_preview": fig["caption_preview"]}
        for fig in declared_figures
        if fig["caption_preview"] and WEAK_CAPTION_START_RE.search(fig["caption_preview"])
    ]
    abstract_info = lint_abstract_narrative(clean_tex) if opts.check_abstract else {"present": False, "sentence_count": 0, "warnings": []}
    if supp_exp is not None:
        s_figs, s_tabs, supp_table_recs = parse_supplement_floats(supp_exp)
        supp_orphans, supp_order, supp_undef, supp_unlabeled = _supplement_linkage(
            supp_exp, prose_and_caps, known_labels, s_figs, s_tabs
        )
        orphan_visuals.extend(supp_orphans)
        out_of_order.extend(supp_order)
        undefined_visual_refs = sorted(set(undefined_visual_refs) | set(supp_undef))
        unlabeled_issues.extend(supp_unlabeled)
    else:
        s_figs, s_tabs, _ = parse_supplement_floats(clean_tex, explicit_s_only=True)
        supp_table_recs = []
    combined_tables = [*declared_tables, *supp_table_recs]
    n_table_cells = sum(len(extract_table_metric_cells(t)) for t in combined_tables)
    supp_prose = FLOAT_ENV_RE.sub(" ", supp_exp) if supp_exp else ""
    combined_tex = f"{clean_tex}\n{supp_exp}" if supp_exp else clean_tex
    combined_prose = f"{prose_only}\n{supp_prose}" if supp_prose else prose_only
    has_body = bool(sections_index or declared_figures or declared_tables or unlabeled_issues)
    cited_now = extract_tex_cited_keys(combined_tex)
    surface_issues = (
        [*unlabeled_issues, *lint_surface_and_linkage(combined_tex, f"{combined_prose}\n{captions_text}", has_cite_macros=bool(cited_now))]
        if opts.check_surface
        else list(unlabeled_issues)
    )
    return _assemble_lint_report({
        "_n_figs": len(declared_figures), "_n_tabs": len(declared_tables),
        "_n_sfigs": len(s_figs), "_n_stabs": len(s_tabs), "_n_table_cells": n_table_cells,
        "visual_inventory": _build_visual_inventory(declared_figures, declared_tables, prose_only, ref_counts),
        "cross_table_conflicts": lint_cross_table_consistency(combined_tables) if opts.check_consistency else [],
        "abstract_unmatched_numbers": lint_abstract_body_numbers(clean_tex, has_body, extra_body_tex=supp_exp or "") if opts.check_consistency else [],
        "ai_slop_tells": lint_ai_slop_tells(combined_prose) if opts.check_deslop else [],
        "priority_claim_issues": lint_priority_claims(prose_only, opts.bib_years) if opts.check_priority else [],
        "section_citation_overlaps": lint_section_citation_overlap(clean_tex),
        "companion_supplement_issues": lint_companion_supplement_callouts(f"{prose_and_caps}\n{supp_prose}", s_figs, s_tabs),
        "unexplained_superior_rows": lint_unexplained_superior_rows(combined_tables, f"{prose_only}\n{supp_prose}") if opts.check_rivals else [],
        "surface_and_linkage_issues": surface_issues,
        "dropped_baseline_citations": sorted(extract_tex_cited_keys(strip_comments(opts.baseline_tex)) - cited_now) if opts.baseline_tex is not None else [],
        "orphan_visuals": orphan_visuals, "out_of_order_callouts": out_of_order,
        "undefined_visual_refs": undefined_visual_refs, "pointer_topic_sentences": pointer_sentences,
        "weak_descriptive_figure_captions": weak_captions, "abstract_narrative": abstract_info,
    })


def build_parser() -> argparse.ArgumentParser:
    """Constructs the CLI argument parser for `lint_manuscript_visuals`."""
    parser = argparse.ArgumentParser(
        description="Audit LaTeX prose <-> figure/table callouts, ordering, captions, Abstract ABT/AAA/DHY narrative, De-Slop tells, and Cross-Table/Abstract numeric consistency."
    )
    parser.add_argument("target", help="Path to root main.tex file or manuscript directory")
    parser.add_argument("--no-abstract-lint", action="store_true", help="Skip Abstract AAA/DHY narrative spectrum checks")
    parser.add_argument("--no-consistency-lint", action="store_true", help="Skip cross-table and abstract-body numeric consistency checks")
    parser.add_argument("--no-deslop-lint", action="store_true", help="Skip AI-slop prose phrase checks")
    parser.add_argument("--no-priority-lint", action="store_true", help="Skip origin-claim chronological priority checks")
    parser.add_argument("--no-rival-lint", action="store_true", help="Skip unexplained superior table-row checks")
    parser.add_argument("--no-surface-lint", action="store_true", help="Skip cross-type ref, literal bracket, and workflow leak checks")
    parser.add_argument("--supplement-tex", help="Optional companion supplementary.tex file to cross-verify S-table/figure callouts")
    parser.add_argument("--macros-tex", help="Optional metrics_macros.tex file to expand \\Metric{<id>} values")
    parser.add_argument("--pdf", help="Optional compiled manuscript .pdf to audit Type-3/unembedded fonts and page integrity")
    parser.add_argument("--tex-log", help="Optional pdflatex/xelatex .log file to detect dropped glyphs and severe overfull boxes")
    parser.add_argument("--response-tex", help="Optional rebuttal response.tex to verify quoted manuscript excerpts verbatim")
    parser.add_argument("--marked-tex", help="Optional marked diff .tex to verify clean/marked text equivalence")
    parser.add_argument("--stage-blind-pdf-pack", help="Optional isolated directory to copy ONLY compiled PDFs + Blind Referee prompt")
    parser.add_argument("--bib", help="Optional .bib path for resolving citation years in priority checks")
    parser.add_argument("--baseline-tex", help="Optional prior .tex file/dir to guard against silently dropped citations")
    parser.add_argument("--output", "-o", help="Optional JSON report output path")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if `report['clean']` is False")
    return parser


def _require_existing_path(raw_path: str | None, label: str) -> pathlib.Path | None:
    """Resolves an optional CLI path and raises `FileNotFoundError` when missing."""
    if not raw_path:
        return None
    resolved = pathlib.Path(raw_path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"{label} does not exist: {resolved}")
    return resolved


def _validate_report_destination(
    args: argparse.Namespace, base_dir: pathlib.Path, doc_roots: Sequence[pathlib.Path]
) -> None:
    """Checks aliases before staging PDFs or opening any output path."""
    if not args.output:
        return
    output = pathlib.Path(args.output).expanduser()
    resolved = output.resolve()
    if output.is_symlink() or (output.exists() and (not output.is_file() or output.stat().st_nlink > 1)):
        raise ValueError(f"Refusing aliased or non-file --output: {output}")
    if args.stage_blind_pdf_pack:
        pack = pathlib.Path(args.stage_blind_pdf_pack).expanduser().resolve()
        if resolved.is_relative_to(pack) or pack.is_relative_to(resolved):
            raise ValueError("--output must be outside the blind PDF pack")
        if sys.platform == "darwin" and pathlib.Path(str(resolved).casefold()).is_relative_to(
            pathlib.Path(str(pack).casefold())
        ):
            raise ValueError("--output aliases the blind PDF pack")
    inputs = {pathlib.Path(raw).expanduser().resolve() for raw in (
        args.target, args.pdf, args.tex_log, args.response_tex, args.marked_tex,
        args.supplement_tex, args.macros_tex, args.bib, args.baseline_tex,
    ) if raw}
    if args.pdf:
        inputs.add(pathlib.Path(args.pdf).expanduser().resolve().with_suffix(".log"))
    inputs.update(doc_roots)
    inputs.update(root.with_suffix(".pdf").resolve() for root in doc_roots)
    inputs.update(path.resolve() for path in base_dir.glob("*.pdf"))
    if resolved in inputs or (output.exists() and (
        output.suffix.lower() in {".tex", ".bib", ".pdf"}
        or any(path.exists() and output.samefile(path) for path in inputs)
    )):
        raise ValueError(f"--output would overwrite an input file: {output}")


def _run_optional_artifact_audits(
    args: argparse.Namespace,
    target_path: pathlib.Path,
    full_tex: str,
    macros_str: str,
    doc_roots: Sequence[pathlib.Path],
    report: dict[str, Any],
) -> None:
    """Runs optional PDF/.log, rebuttal/marked-diff, and blind-PDF pack audits."""
    pdf_p = _require_existing_path(args.pdf, "--pdf")
    log_p = _require_existing_path(args.tex_log, "--tex-log")
    resp_p = _require_existing_path(args.response_tex, "--response-tex")
    marked_p = _require_existing_path(args.marked_tex, "--marked-tex")
    if pdf_p is not None or log_p is not None:
        pdf_rep = audit_compiled_pdf_and_log(pdf_p, log_p)
        report["pdf_and_log_audit"] = pdf_rep
        if not pdf_rep["clean"]:
            report["clean"] = False
    if resp_p is not None or marked_p is not None:
        exp_main = expand_metric_macros(full_tex, macros_str)
        resp_str = expand_metric_macros(flatten_manuscript(resp_p), macros_str) if resp_p is not None else None
        marked_str = expand_metric_macros(flatten_manuscript(marked_p), macros_str) if marked_p is not None else None
        rev_rep = audit_revision_package(exp_main, resp_str, marked_str)
        report["revision_package_audit"] = rev_rep
        if not rev_rep["clean"]:
            report["clean"] = False
    if args.stage_blind_pdf_pack:
        pack_rep = stage_blind_pdf_pack(target_path, pathlib.Path(args.stage_blind_pdf_pack), list(doc_roots))
        report["blind_pdf_pack"] = pack_rep
        if not pack_rep["clean"]:
            report["clean"] = False


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)
    try:
        p = _require_existing_path(args.target, "Manuscript target")
        if p is None:
            raise FileNotFoundError("Manuscript target is required.")
        supp_override = _require_existing_path(args.supplement_tex, "--supplement-tex")
        macros_p = _require_existing_path(args.macros_tex, "--macros-tex")
        bib_p = _require_existing_path(args.bib, "--bib")
        base_tex_p = _require_existing_path(args.baseline_tex, "--baseline-tex")

        base_dir = p.parent if p.is_file() else p
        full_tex, supp_tex, doc_roots = discover_manuscript_roots(p, supp_override)
        _validate_report_destination(args, base_dir, doc_roots)
        if not full_tex.strip():
            raise FileNotFoundError(f"No readable manuscript .tex content found in: {p}")

        macros_str = macros_p.read_text(encoding="utf-8", errors="ignore") if macros_p else (
            (base_dir / "metrics_macros.tex").read_text(encoding="utf-8", errors="ignore")
            if (base_dir / "metrics_macros.tex").is_file()
            else ""
        )
        bib_years: dict[str, int] = {}
        for bf in ([bib_p] if bib_p else sorted(base_dir.glob("*.bib"))):
            if bf and bf.is_file():
                bib_years.update(parse_bib_years(bf.read_text(encoding="utf-8", errors="ignore")))

        baseline_str: str | None = None
        if base_tex_p is not None:
            if base_tex_p.is_file():
                baseline_str = flatten_manuscript(base_tex_p)
            else:
                b_main, b_supp, _ = discover_manuscript_roots(base_tex_p)
                baseline_str = f"{b_main}\n{b_supp or ''}"

        report = lint_tex_source(
            full_tex,
            LintOptions(
                check_abstract=not args.no_abstract_lint,
                check_consistency=not args.no_consistency_lint,
                check_deslop=not args.no_deslop_lint,
                check_priority=not args.no_priority_lint,
                check_rivals=not args.no_rival_lint,
                check_surface=not args.no_surface_lint,
                bib_years=bib_years,
                baseline_tex=baseline_str,
                supplement_tex=supp_tex,
                macros_tex=macros_str,
            ),
        )
        _run_optional_artifact_audits(args, p, full_tex, macros_str, doc_roots, report)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    out_str = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        out_file = pathlib.Path(args.output).expanduser().resolve()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(out_str, encoding="utf-8")
    else:
        sys.stdout.write(out_str)
    return 1 if (args.strict and not report["clean"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
