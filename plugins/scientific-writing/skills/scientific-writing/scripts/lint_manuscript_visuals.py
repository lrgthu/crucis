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
# dependencies = []
# ///

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import dataclasses
import json
import pathlib
import re
import shutil
import sys
from typing import Any

INPUT_RE = re.compile(r"\\(?:input|include)\{([^}]+)\}")
FLOAT_ENV_RE = re.compile(
    r"\\begin\{(figure\*?|table\*?)\}(.*?)\\end\{\1\}",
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
    r"\\begin\{(tabular\*?|tabularx|tabulary)\}(.*?)\\end\{\1\}",
    flags=re.DOTALL,
)
PROTO_TAG_RE = re.compile(
    r"(?:\bProtocol\s+([A-Za-z0-9_-]+)|\b(P[1-9](?:-[A-Za-z0-9]+)?)\b)",
    flags=re.IGNORECASE,
)
METRIC_CELL_RE = re.compile(
    r"^\s*([+-]?\d+\.\d+)\s*(?:%|\\?%)?\s*(?:(?:\+-|\\pm|±)\s*[+-]?\d+(?:\.\d+)?\s*(?:%|\\?%)?|\(\s*[+-]?\d+(?:\.\d+)?\s*\))?\s*$"
)
GENERIC_ROLE_HEADERS = {
    "method", "methods", "model", "models", "baseline", "baselines", "approach", "approaches",
    "dataset", "datasets", "benchmark", "benchmarks", "cohort", "cohorts", "region", "regions",
    "task", "tasks", "setting", "settings", "condition", "conditions", "subset", "variant", "system",
}
SKIP_INDEX_HEADERS = {"rank", "#", "id", "idx", "index", "no", "row"}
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
_SRSMETRIC_DEF_RE = re.compile(
    r"\\expandafter\\def\\csname\s*srsmetric@([^\\]+)\\endcsname\{([^{}]*)\}"
)
_METRIC_CALL_RE = re.compile(r"\\Metric\{([^{}]+)\}")


def strip_comments(tex: str) -> str:
    """Strips unescaped LaTeX `%` comments while preserving `%` inside `\\url`/`\\href`."""
    out_lines: list[str] = []
    for raw in tex.splitlines():
        stash: list[str] = []
        masked = _URL_CMD_SPAN_RE.sub(
            lambda m: (stash.append(m.group(0)), f"@@URL{len(stash) - 1}@@")[1], raw
        )
        stripped = re.sub(r"(?<!\\)((?:\\\\)*)%.*$", r"\1", masked)
        for idx, orig in enumerate(stash):
            stripped = stripped.replace(f"@@URL{idx}@@", orig)
        out_lines.append(stripped)
    return "\n".join(out_lines)


def expand_metric_macros(tex: str, extra_macros_tex: str = "") -> str:
    """Expands `\\Metric{<id>}` macros and strips macro-definition preamble lines."""
    macro_map = {
        m.group(1).strip(): m.group(2).strip()
        for m in _SRSMETRIC_DEF_RE.finditer(f"{extra_macros_tex}\n{tex}")
    }
    cleaned = re.sub(
        r"\\providecommand\{\\Metric\}\[1\]\{.*?\n\}",
        " ",
        tex,
        flags=re.DOTALL,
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
    visited: set[pathlib.Path] | None = None,
) -> str:
    """Recursively inlines `\\input{}` / `\\include{}` files in reading order."""
    if visited is None:
        visited = set()
    resolved = entry_path.resolve()
    if resolved in visited or not resolved.is_file():
        return ""
    visited.add(resolved)
    bdir = (base_dir or resolved.parent).resolve()
    raw = strip_comments(resolved.read_text(encoding="utf-8", errors="ignore"))

    def _repl(m: re.Match[str]) -> str:
        rel = m.group(1).strip()
        for cand in (
            resolved.parent / rel,
            resolved.parent / f"{rel}.tex",
            bdir / rel,
            bdir / f"{rel}.tex",
        ):
            if cand.exists() and cand.is_file():
                return "\n" + flatten_manuscript(cand, bdir, visited) + "\n"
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
    """Extracts normalized caption text from a figure or table float block."""
    raw_cap = extract_balanced_braces(block, r"\\caption(?:\[[^\]]*\])?\s*\{")
    if not raw_cap:
        return ""
    clean = re.sub(r"\\(?:textbf|textit|emph)\{([^{}]*)\}", r"\1", raw_cap)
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
    found = sorted(set(ch.lower() for ch in SUBPANEL_CAP_RE.findall(caption)))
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
    """Strips LaTeX cell formatting while preserving directional arrows (`↑` / `↓`)."""
    s = re.sub(r"(\d)\{,\}(\d)", r"\1\2", cell)
    s = s.replace("$-$", "-").replace("$+$", "+").replace("--", "-").replace(r"\ ", " ")
    s = re.sub(r"\\uparrow\b", " ↑ ", s)
    s = re.sub(r"\\downarrow\b", " ↓ ", s)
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
    s = re.sub(r"\\(?:dag|ddag|ast|star)\b", " ", s)
    s = s.replace("$", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "").replace("~", " ")
    return re.sub(r"\s+", " ", s).strip()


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


def _expand_header_row(cells: list[str]) -> list[str]:
    expanded: list[str] = []
    for c in cells:
        mc = re.search(r"\\multicolumn\{(\d+)\}\{[^}]*\}\{(.*)\}\s*$", c, flags=re.DOTALL)
        if mc:
            span = max(1, int(mc.group(1)))
            inner = _clean_latex_cell(mc.group(2))
            expanded.extend([inner] * span)
        else:
            expanded.append(_clean_latex_cell(c))
    return expanded


def _row_has_decimal_metric(row_cells: list[str]) -> bool:
    for rc in row_cells:
        if METRIC_CELL_RE.match(_clean_latex_cell(rc)):
            return True
    return False


def _expand_data_row_cells(
    drow: list[str], max_cols: int, multirow_carry: dict[int, list[Any]]
) -> list[str]:
    """Expands `\\multicolumn` and carries `\\multirow` text across table data rows."""
    expanded_drow: list[str] = []
    for raw_c in drow:
        mc = re.search(r"\\multicolumn\{(\d+)\}\{[^}]*\}\{(.*)\}\s*$", raw_c, flags=re.DOTALL)
        if mc:
            expanded_drow.extend([mc.group(2)] * max(1, int(mc.group(1))))
        else:
            expanded_drow.append(raw_c)

    cleaned_row: list[str] = []
    for c_idx in range(max(len(expanded_drow), max_cols)):
        raw_val = expanded_drow[c_idx] if c_idx < len(expanded_drow) else ""
        mr = re.search(r"\\multirow\{(\d+)\}\{[^}]*\}\{(.*)\}\s*$", raw_val, flags=re.DOTALL)
        if mr:
            span_r = max(1, int(mr.group(1)))
            txt_r = _clean_latex_cell(mr.group(2))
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


def _build_cells_from_cleaned_row(
    cleaned_row: list[str],
    active_col_headers: list[list[str]],
    leaf_counts: Mapping[str, int],
    ctx: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Extracts entity-bound decimal metric cells from one cleaned table row."""
    first_metric_col = next(
        (idx for idx, v in enumerate(cleaned_row) if METRIC_CELL_RE.match(v)),
        len(cleaned_row),
    )
    row_descriptors: list[str] = []
    row_proto_parts: list[str] = []
    skip_words = ("sites", "voxels", "samples", "params", "channels")
    for c_idx in range(first_metric_col):
        val_txt = cleaned_row[c_idx]
        if not val_txt or re.match(r"^[+-]?\d+(?:\.\d+)?%?$", val_txt) or val_txt in {"-", "--", "—", "N/A", "n/a"}:
            continue
        hdr_norm = _norm_descriptor(" ".join(active_col_headers[c_idx])) if c_idx < len(active_col_headers) else ""
        if hdr_norm in SKIP_INDEX_HEADERS or any(w in hdr_norm.split() for w in skip_words):
            continue
        row_descriptors.append(val_txt)
        p = _extract_proto_tag(val_txt)
        if p != "canonical":
            row_proto_parts.append(p)

    row_cells: list[dict[str, Any]] = []
    for c_idx, val_txt in enumerate(cleaned_row):
        mm = METRIC_CELL_RE.match(val_txt)
        if not mm:
            continue
        col_stack = active_col_headers[c_idx] if c_idx < len(active_col_headers) else []
        hdr_raw = " ".join(col_stack)
        hdr_norm_full = _norm_descriptor(hdr_raw)
        if hdr_norm_full in SKIP_INDEX_HEADERS or any(w in hdr_norm_full.split() for w in skip_words[:4]):
            continue
        num_str = mm.group(1)
        col_proto = _extract_proto_tag(hdr_raw)
        proto_cands = [p for p in [ctx["table_proto"], ctx["block_proto"], col_proto, *row_proto_parts] if p != "canonical"]
        eff_proto = "+".join(sorted(set(proto_cands))) if proto_cands else "canonical"
        chosen_col = (
            (col_stack if leaf_counts.get(_norm_descriptor(col_stack[-1]), 0) > 1 else [col_stack[-1]])
            if col_stack
            else []
        )
        entities, metric_hints = _extract_entities_and_hints([*row_descriptors, *chosen_col])
        if len(entities) >= 2:
            row_cells.append({
                "table_label": ctx["table_label"],
                "proto": eff_proto,
                "entities": frozenset(entities),
                "metric_hint": metric_hints[-1] if metric_hints else (ctx["block_metric"] or ctx["caption_metric"]),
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


def extract_table_metric_cells(table_rec: dict[str, Any]) -> list[dict[str, Any]]:
    """Extracts structured `(proto, entities, metric_hint, value)` cells from a LaTeX table."""
    body, caption = table_rec.get("raw_body", ""), table_rec.get("caption_full", "")
    table_proto = _extract_proto_tag(caption)
    table_caption_metric = _classify_metric_hint(_norm_descriptor(_clean_latex_cell(caption)))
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
                    if len(r) == 1 and r[0].lstrip().startswith(r"\multicolumn"):
                        mc = re.search(r"\\multicolumn\{\d+\}\{[^}]*\}\{(.*)\}\s*$", r[0], flags=re.DOTALL)
                        banner_txt = _clean_latex_cell(mc.group(1) if mc else r[0])
                        block_proto = _extract_proto_tag(banner_txt)
                        block_metric = _classify_metric_hint(_norm_descriptor(banner_txt))
                        pending_header_rows = []
                    else:
                        pending_header_rows.append(_expand_header_row(r))
                continue

            if pending_header_rows:
                active_col_headers = _merge_pending_headers(pending_header_rows)
                pending_header_rows = []

            max_cols = max([len(active_col_headers), *(len(r) for r in seg_rows)] or [0])
            while len(active_col_headers) < max_cols:
                active_col_headers.append([])
            leaf_counts: dict[str, int] = {}
            for ch_stack in active_col_headers:
                if ch_stack and _norm_descriptor(ch_stack[-1]):
                    ln = _norm_descriptor(ch_stack[-1])
                    leaf_counts[ln] = leaf_counts.get(ln, 0) + 1

            multirow_carry: dict[int, list[Any]] = {}
            for drow in seg_rows:
                if not _row_has_decimal_metric(drow):
                    if len(drow) == 1 and drow[0].lstrip().startswith(r"\multicolumn"):
                        mc = re.search(r"\\multicolumn\{\d+\}\{[^}]*\}\{(.*)\}\s*$", drow[0], flags=re.DOTALL)
                        block_proto = _extract_proto_tag(_clean_latex_cell(mc.group(1) if mc else drow[0]))
                    continue
                cleaned_row = _expand_data_row_cells(drow, max_cols, multirow_carry)
                ctx = {
                    "table_label": str(table_rec["label"]),
                    "table_proto": table_proto,
                    "block_proto": block_proto,
                    "block_metric": block_metric,
                    "caption_metric": table_caption_metric,
                }
                out_cells.extend(_build_cells_from_cleaned_row(cleaned_row, active_col_headers, leaf_counts, ctx))
    return out_cells


def lint_cross_table_consistency(declared_tables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flags conflicting values across tables sharing `(protocol, entities, metric)`."""
    per_table_cells: list[list[dict[str, Any]]] = [extract_table_metric_cells(t) for t in declared_tables]
    # Count how many cells share `(proto, entities)` inside each table to know if metric_hint disambiguation is required
    entity_mult_per_table: list[dict[tuple[str, frozenset[str]], int]] = []
    for cells in per_table_cells:
        counts: dict[tuple[str, frozenset[str]], int] = {}
        for c in cells:
            k = (c["proto"], c["entities"])
            counts[k] = counts.get(k, 0) + 1
        entity_mult_per_table.append(counts)

    conflicts: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str, tuple[str, ...], str]] = set()

    for i in range(len(per_table_cells)):
        for j in range(i + 1, len(per_table_cells)):
            for c1 in per_table_cells[i]:
                for c2 in per_table_cells[j]:
                    if c1["proto"] != c2["proto"] or c1["entities"] != c2["entities"]:
                        continue
                    m1, m2 = c1["metric_hint"], c2["metric_hint"]
                    if m1 and m2:
                        if m1 != m2:
                            continue
                    elif m1 or m2:
                        # One side lacks an explicit metric header; safe to match iff neither table has >1 metric column for these entities
                        if (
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


def _matches_body_number(
    av: float,
    ad: int,
    tol_a: float,
    body_parsed: Sequence[tuple[float, int]],
    unique_floats: Sequence[float],
) -> bool:
    """Checks sign-consistent direct, percentage, or pairwise diff/ratio grounding."""
    for bv, bd in body_parsed:
        tol_pair = 0.500001 * (10.0 ** (-min(ad, bd))) if bd > 0 else tol_a
        if (
            abs(av - bv) <= tol_pair
            or abs(av - 100.0 * bv) <= tol_a
            or abs(av / 100.0 - bv) <= tol_a / 100.0
        ):
            return True
    if len(unique_floats) <= 800:
        for idx_a, x in enumerate(unique_floats):
            for y in unique_floats[idx_a + 1 :]:
                if abs(abs(y - x) - abs(av)) <= tol_a:
                    return True
                if av >= 0.0 and abs(x) > 1e-9 and abs(abs(y / x) - av) <= tol_a:
                    return True
                if av >= 0.0 and abs(y) > 1e-9 and abs(abs(x / y) - av) <= tol_a:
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

    abs_nums = re.findall(r"(?<![A-Za-z0-9_.])([+-]?\d+\.\d+)(?![A-Za-z0-9_])(?!\.\d)", abs_clean)
    if not abs_nums:
        return []

    body_tokens = re.findall(r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)(?![A-Za-z0-9_])", body_rest)
    body_parsed: list[tuple[float, int]] = []
    for bt in body_tokens:
        try:
            body_parsed.append((float(bt), len(bt.split(".")[1]) if "." in bt else 0))
        except ValueError:
            continue

    unique_floats = sorted({bv for bv, _ in body_parsed})
    unmatched: list[dict[str, str]] = []
    seen_raw: set[str] = set()
    for raw_n in abs_nums:
        if raw_n in seen_raw:
            continue
        seen_raw.add(raw_n)
        av = float(raw_n)
        ad = len(raw_n.split(".")[1])
        tol_a = 0.55 * (10.0 ** (-ad))
        if not _matches_body_number(av, ad, tol_a, body_parsed, unique_floats):
            unmatched.append({
                "number": raw_n,
                "message": (
                    f"Decimal metric '{raw_n}' in Abstract does not match any sign-consistent "
                    "number (or pairwise diff/ratio) in manuscript body or tables."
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


CITE_GROUP_RE = re.compile(
    r"\\(?:citeauthor|citealp|citet|citep|autocite|parencite|textcite|cite)\*?(?:\[[^\]]*\])*\{([^}]+)\}"
)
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
    for m in CITE_GROUP_RE.finditer(clean_tex):
        for raw_k in m.group(1).split(","):
            if raw_k.strip():
                keys.add(raw_k.strip())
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
        groups = list(CITE_GROUP_RE.finditer(sent))
        if not groups and not KEY_YEAR_RE.search(sent):
            issues.append({
                "code": "UNCITED_ORIGIN_CLAIM",
                "sentence": sent[:220],
                "message": "Origin/priority claim names no source; cite the earliest primary paper.",
            })
            continue
        for gm in groups:
            keys = [k.strip() for k in gm.group(1).split(",") if k.strip()]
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
    r"^(?:supp|supplement|supplementary|appendix|companion|si)(?:[_-].*)?$",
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
    r"auc|auroc|auprc|f1|recall|precision|corr|pearson|spearman|lift|gain|z)\b)",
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
    supplement_tex: str,
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """Indexes supplement figures (`S1..SK`) and tables (`S1..SM`) from flattened TeX."""
    clean_supp = strip_comments(supplement_tex)
    s_figs: dict[int, dict[str, Any]] = {}
    s_tabs: dict[int, dict[str, Any]] = {}
    all_supp_tables: list[dict[str, Any]] = []
    fig_idx = 0
    tab_idx = 0
    for m in FLOAT_ENV_RE.finditer(clean_supp):
        env_type = m.group(1).rstrip("*")
        body = m.group(2)
        caption = extract_balanced_caption(body)
        labels = [lb.strip() for lb in LABEL_RE.findall(body) if lb.strip()]
        if env_type == "figure":
            fig_idx += 1
            cap_m = SUPP_FIG_CAP_RE.search(caption)
            snum = int(cap_m.group(1)) if cap_m else fig_idx
            s_figs[snum] = {
                "snum": snum,
                "kind": "figure",
                "label": labels[0] if labels else f"supp_fig_S{snum}",
                "caption_full": caption,
                "raw_body": body,
                "stems": _domain_word_stems(f"{caption} {body} {' '.join(labels)}"),
            }
        else:
            tab_idx += 1
            cap_m = SUPP_TAB_CAP_RE.search(caption)
            snum = int(cap_m.group(1)) if cap_m else tab_idx
            rec = {
                "snum": snum,
                "kind": "table",
                "label": labels[0] if labels else f"supp_tab_S{snum}",
                "all_labels": labels or [f"supp_tab_S{snum}"],
                "section": f"Supplement S{snum}",
                "caption_full": caption,
                "caption_preview": caption[:200],
                "raw_body": body,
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
            for snum in range(s_start, max(s_start, s_end) + 1):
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
            if s_start == s_end and s_start in index_map:
                sig = ("MISMATCH", f"{kind_label} S{s_start}:{sent[:80]}")
                if sig not in seen_sigs:
                    mismatch = _check_callout_topic_entailment(
                        sent, cm, s_start, kind_label, index_map, ubiq
                    )
                    if mismatch is not None:
                        seen_sigs.add(sig)
                        issues.append(mismatch)
    return issues


def _infer_column_direction(hdr: str) -> bool | None:
    """Infers metric polarity (`True` = higher-is-better, `False` = lower-is-better)."""
    if "↓" in hdr:
        return False
    if "↑" in hdr:
        return True
    if LOWER_METRIC_COL_RE.search(hdr):
        return False
    if HIGHER_METRIC_COL_RE.search(hdr):
        return True
    return None


def _parse_tabular_headers_and_data(tab_content: str) -> tuple[list[str], list[list[str]]]:
    """Merges multi-row Booktabs headers and collects metric data rows."""
    segments = re.split(r"\\(?:midrule|hline)\b", tab_content)
    header_rows: list[list[str]] = []
    data_rows: list[list[str]] = []
    for seg in segments:
        rows = [r for r in _split_tabular_rows(seg) if any(_clean_latex_cell(c) for c in r)]
        for r in rows:
            if _row_has_decimal_metric(r):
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
        merged.append(" ".join(parts))
    return merged, data_rows


def lint_unexplained_superior_rows(
    all_tables: list[dict[str, Any]], prose_only: str
) -> list[dict[str, Any]]:
    """Flags >=3-row directional metric columns where an undiscussed row beats all highlighted rows."""
    prose_lower = re.sub(r"\s+", " ", prose_only).lower()
    findings: list[dict[str, Any]] = []
    for tab in all_tables:
        cap_lower = tab["caption_full"].lower()
        for tm in TABULAR_ENV_RE.finditer(tab["raw_body"]):
            tab_content = _strip_leading_tabular_args(tm.group(1), tm.group(2))
            headers, data_rows = _parse_tabular_headers_and_data(tab_content)
            if len(data_rows) < 3 or not headers:
                continue
            for col_idx, hdr in enumerate(headers):
                if col_idx == 0 or SKIP_NON_SCORE_COL_RE.search(hdr):
                    continue
                hib = _infer_column_direction(hdr)
                if hib is None:
                    continue
                col_entries = _collect_rival_column_entries(data_rows, col_idx, prose_lower, cap_lower)
                highlighted = [e for e in col_entries if e["highlighted"]]
                if len(col_entries) < 3 or not highlighted:
                    continue
                best_all = max(col_entries, key=lambda e: e["val"]) if hib else min(col_entries, key=lambda e: e["val"])
                best_hi = max(highlighted, key=lambda e: e["val"]) if hib else min(highlighted, key=lambda e: e["val"])
                strictly_beats = (best_all["val"] > best_hi["val"] + 1e-9) if hib else (best_all["val"] < best_hi["val"] - 1e-9)
                if strictly_beats and not best_all["in_prose"]:
                    findings.append({
                        "table_label": tab["label"],
                        "column": hdr,
                        "winning_row": best_all["method"],
                        "winning_value": best_all["raw"],
                        "highlighted_rival": best_hi["method"],
                        "highlighted_value": best_hi["raw"],
                        "message": (
                            f"In {tab['label']} ({hdr}), undiscussed row '{best_all['method']}' ({best_all['raw']}) "
                            f"strictly outperforms highlighted '{best_hi['method']}' ({best_hi['raw']}) without prose explanation."
                        ),
                    })
    return findings


def _collect_rival_column_entries(
    data_rows: Sequence[list[str]], col_idx: int, prose_lower: str, cap_lower: str
) -> list[dict[str, Any]]:
    """Extracts competing numeric entries in column `col_idx` across `data_rows`."""
    col_entries: list[dict[str, Any]] = []
    for raw_r in data_rows:
        if col_idx >= len(raw_r):
            continue
        method_name = _clean_latex_cell(raw_r[0])
        if not method_name or NON_COMPETING_ROW_RE.search(method_name):
            continue
        raw_cell = raw_r[col_idx]
        mm = METRIC_CELL_RE.match(_clean_latex_cell(raw_cell))
        if not mm:
            continue
        m_low = method_name.lower()
        in_prose = len(m_low) >= 3 and (m_low in prose_lower or m_low in cap_lower)
        col_entries.append({
            "method": method_name,
            "val": float(mm.group(1)),
            "raw": mm.group(1),
            "highlighted": (
                r"\textbf" in raw_cell or r"\bf" in raw_cell or r"\textbf" in raw_r[0]
            ) or in_prose,
            "in_prose": in_prose,
        })
    return col_entries


def _is_candidate_manuscript_tex(tex_path: pathlib.Path, root_dir: pathlib.Path) -> bool:
    """Excludes rebuttal letters, latexdiff files, macro files, and standalone TikZ subfiles."""
    if NON_MANUSCRIPT_STEM_RE.match(tex_path.stem):
        return False
    rel_parts = tex_path.relative_to(root_dir).parts[:-1]
    return not any(p.lower() in AUX_SUBDIR_NAMES for p in rel_parts)


def discover_manuscript_roots(
    target_path: pathlib.Path, supplement_override: pathlib.Path | None = None
) -> tuple[str, str | None, list[pathlib.Path]]:
    """Resolves primary manuscript TeX and optional companion supplement TeX."""
    supp_tex: str | None = None
    doc_roots: list[pathlib.Path] = []
    supp_resolved: pathlib.Path | None = None
    if supplement_override is not None:
        supp_resolved = supplement_override.expanduser().resolve()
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
    if not roots:
        combined = "\n".join(t.read_text(encoding="utf-8", errors="ignore") for t in tex_files)
        extra_roots = [supp_resolved] if supp_resolved is not None else []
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


def stage_blind_pdf_pack(
    target_path: pathlib.Path, out_dir: pathlib.Path, doc_roots: list[pathlib.Path]
) -> dict[str, Any]:
    """Stages ONLY compiled manuscript PDFs + a First-Principles Blind Referee brief into a clean folder."""
    base_dir = target_path.parent if target_path.is_file() else target_path
    out_resolved = out_dir.expanduser().resolve()
    if out_resolved.exists():
        existing = list(out_resolved.iterdir())
        non_pack = [
            e.name for e in existing
            if e.is_dir() or (e.suffix.lower() != ".pdf" and e.name != "BLIND_REFEREE_PROMPT.md")
        ]
        if non_pack:
            raise ValueError(
                f"Refusing to stage blind PDF pack into non-empty directory containing {non_pack[:5]}."
            )
        for stale in existing:
            if stale.is_file():
                stale.unlink()
    else:
        out_resolved.mkdir(parents=True, exist_ok=True)

    candidate_pdfs: list[pathlib.Path] = []
    for root_tex in doc_roots:
        pdf_cand = root_tex.with_suffix(".pdf")
        if pdf_cand.is_file() and pdf_cand not in candidate_pdfs:
            candidate_pdfs.append(pdf_cand)
    if not candidate_pdfs and not doc_roots:
        for top_pdf in sorted(base_dir.glob("*.pdf")):
            if top_pdf.is_file() and not NON_MANUSCRIPT_STEM_RE.match(top_pdf.stem):
                candidate_pdfs.append(top_pdf)

    copied_names: list[str] = []
    for pdf_p in candidate_pdfs:
        shutil.copy2(pdf_p, out_resolved / pdf_p.name)
        copied_names.append(pdf_p.name)

    prompt_md = (
        "# Zero-Context Pure-PDF Adversarial Blind Referee Protocol\n\n"
        "> **Physical Isolation Contract**: Run this review in a **different model family** from the drafting/compliance model,\n"
        "> with `cwd` locked to this directory (`read-only`) and **zero access** to `.tex`, `.py`, `.json`, or git history.\n\n"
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
    prompt_path = out_resolved / "BLIND_REFEREE_PROMPT.md"
    prompt_path.write_text(prompt_md, encoding="utf-8")

    expected_set = {*copied_names, "BLIND_REFEREE_PROMPT.md"}
    actual_entries = list(out_resolved.iterdir())
    exact_match = (
        len(copied_names) > 0
        and all(e.is_file() for e in actual_entries)
        and {e.name for e in actual_entries} == expected_set
    )
    return {
        "clean": exact_match,
        "isolated_dir": str(out_resolved),
        "staged_pdfs": copied_names,
        "prompt_file": str(prompt_path),
        "zero_source_leakage_verified": exact_match,
        **({} if copied_names else {"error": "NO_COMPILED_MANUSCRIPT_PDF_FOUND"}),
    }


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
    log_txt = log_path.read_text(encoding="utf-8", errors="ignore")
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
        if b"/Subtype /Type3" in raw or b"/Subtype/Type3" in raw:
            issues.append({
                "code": "BITMAP_TYPE3_FONT_DETECTED",
                "match": "/Subtype /Type3",
                "message": "Compiled PDF embeds bitmap Type-3 fonts (rejected by NeurIPS/ICML/IEEE); use Type-42/Type-1.",
            })
        fd_re = re.compile(rb"<<(?:[^<>]|<[0-9A-Fa-f\s]*>)*?/Type\s*/FontDescriptor(?:[^<>]|<[0-9A-Fa-f\s]*>)*?>>", flags=re.DOTALL)
        for fd in fd_re.finditer(raw):
            blk = fd.group(0)
            fn_m = re.search(rb"/FontName\s*/([A-Za-z0-9_.+-]+)", blk)
            fname = fn_m.group(1).decode("latin-1", errors="ignore") if fn_m else "Unknown"
            if fname.split("+")[-1] not in BASE14_PDF_FONTS and not re.search(rb"/FontFile[23]?\b", blk):
                issues.append({"code": "UNEMBEDDED_PDF_FONT", "match": fname, "message": f"Font '{fname}' lacks an embedded /FontFile stream."})
        leaf_pages = len(re.findall(rb"/Type\s*/Page\b(?!s)", raw))
        pages_re = re.compile(rb"<<(?:[^<>]|<[0-9A-Fa-f\s]*>)*?/Type\s*/Pages\b(?:[^<>]|<[0-9A-Fa-f\s]*>)*?>>", flags=re.DOTALL)
        counts = [int(cm.group(1)) for pm in pages_re.finditer(raw) for cm in [re.search(rb"/Count\s+(\d+)", pm.group(0))] if cm]
        if counts and leaf_pages > 0 and max(counts) != leaf_pages:
            issues.append({
                "code": "PDF_PAGE_COUNT_CORRUPTION",
                "match": f"/Pages Count={max(counts)} vs leaf={leaf_pages}",
                "message": "PDF /Pages /Count disagrees with leaf /Page objects (truncated or malformed PDF).",
            })
    return {"clean": len(issues) == 0, "issues": issues}


def _apply_balanced_macro_op(tex: str, cmd_regex: str, mode: str) -> str:
    """Deletes (`mode='drop'`) or unwraps (`mode='keep'`, `'keep2'`) balanced-brace LaTeX macros."""
    pat = re.compile(cmd_regex)
    out = tex
    while True:
        m = pat.search(out)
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
            break
        repl = " " if mode == "drop" else args[-1]
        out = out[: m.start()] + repl + out[i:]
    return out


def _strip_revision_markup(tex: str) -> str:
    """Strips nested LaTeX revision macros (`\\added`, `\\revised`, `\\deleted`, `\\textcolor`) cleanly."""
    out = strip_comments(tex)
    out = _apply_balanced_macro_op(out, r"\\deleted\s*(?=\{)", "drop")
    out = _apply_balanced_macro_op(out, r"\\textcolor\s*(?=\{)", "keep2")
    out = _apply_balanced_macro_op(
        out, r"\\(?:added|revised|revtext|textbf|textit|emph)\s*(?=\{)", "keep"
    )
    return re.sub(r"\s+", " ", out).strip()


def audit_revision_package(
    main_tex: str, response_tex: str | None = None, marked_tex: str | None = None
) -> dict[str, Any]:
    """Verifies 3-way consistency across latest manuscript, response letter quotes, and marked diff."""
    issues: list[dict[str, str]] = []
    norm_main = _strip_revision_markup(main_tex).lower()

    if response_tex:
        clean_resp = strip_comments(response_tex)
        for macro in (r"\\RevisedExcerpt\s*\{", r"\\revquote\s*\{", r"\\quotedrevision\s*\{"):
            pos = 0
            while True:
                m = re.search(macro, clean_resp[pos:])
                if not m:
                    break
                excerpt = extract_balanced_braces(clean_resp[pos + m.start() :], macro)
                pos += m.end() + len(excerpt)
                norm_exc = _strip_revision_markup(excerpt).lower()
                if len(norm_exc.split()) >= 4 and norm_exc not in norm_main:
                    issues.append({
                        "code": "QUOTE_NOT_IN_MANUSCRIPT",
                        "excerpt": norm_exc[:140],
                        "message": "Quoted revision excerpt in response letter does not match the current manuscript verbatim.",
                    })

        n_comm = len(re.findall(r"\\ReviewerComment\b", clean_resp))
        n_resp = len(re.findall(r"\\AuthorResponse\b", clean_resp))
        if (n_comm or n_resp) and n_comm != n_resp:
            issues.append({
                "code": "COMMENT_RESPONSE_COUNT_MISMATCH",
                "excerpt": f"ReviewerComment={n_comm}, AuthorResponse={n_resp}",
                "message": "Number of \\ReviewerComment blocks does not equal \\AuthorResponse blocks.",
            })

    if marked_tex is not None:
        norm_marked = _strip_revision_markup(marked_tex).lower()
        if norm_marked != norm_main:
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
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], set[str], list[tuple[int, str]]]:
    """Extracts figure/table records, declared labels, and section positions from `clean_tex`."""
    sections_index = [
        (sm.start(), re.sub(r"\s+", " ", sm.group(1)).strip())
        for sm in SECTION_HEADING_RE.finditer(clean_tex)
    ]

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
    for m in FLOAT_ENV_RE.finditer(clean_tex):
        env_type = m.group(1).rstrip("*")
        body = m.group(2)
        caption = extract_balanced_caption(body)
        labels = [lb.strip() for lb in LABEL_RE.findall(body) if lb.strip()]
        if not labels:
            continue
        rec = {
            "kind": env_type,
            "label": labels[0],
            "all_labels": labels,
            "section": _nearest_section(m.start()),
            "raw_body": body,
            "caption_full": caption,
            "caption_preview": caption[:200],
        }
        declared_set.update(labels)
        if env_type == "figure":
            declared_figures.append(rec)
        else:
            declared_tables.append(rec)
    return declared_figures, declared_tables, declared_set, sections_index


def _audit_callout_order_and_orphans(
    prose_only: str,
    declared_figures: list[dict[str, Any]],
    declared_tables: list[dict[str, Any]],
    declared_set: set[str],
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[str], dict[str, int]]:
    """Checks orphan visuals, sequential callout order, and undefined visual `\\ref`s."""
    first_seen_order: list[str] = []
    seen_refs: set[str] = set()
    ref_counts: dict[str, int] = {}
    for rm in REF_RE.finditer(prose_only):
        for raw_k in rm.group(1).split(","):
            k = raw_k.strip()
            if k:
                ref_counts[k] = ref_counts.get(k, 0) + 1
                if k not in seen_refs:
                    seen_refs.add(k)
                    first_seen_order.append(k)

    orphan_visuals = [
        {"kind": it["kind"], "label": it["label"], "caption_preview": it["caption_preview"]}
        for it in (declared_figures + declared_tables)
        if not any(lb in seen_refs for lb in it["all_labels"])
    ]
    out_of_order: list[dict[str, Any]] = []
    for kind_name, decl_list in (("figure", declared_figures), ("table", declared_tables)):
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
        k for k in seen_refs if k not in declared_set and (k.lower().startswith("fig:") or k.lower().startswith("tab:"))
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
        "abstract_narrative_warnings": len(abs_warnings),
        "section_citation_overlaps": len(payload["section_citation_overlaps"]),
        **{k: len(payload[k]) for k in blocking_keys},
    }
    clean = not abs_warnings and not any(payload[k] for k in blocking_keys)
    out = {k: v for k, v in payload.items() if not k.startswith("_")}
    out["pointer_topic_sentences"] = out["pointer_topic_sentences"][:25]
    return {"counts": counts, "clean": clean, **out}


def lint_tex_source(
    tex_text: str,
    options: LintOptions | None = None,
    **legacy_kwargs: Any,
) -> dict[str, Any]:
    """Runs full Prose <-> Visual, Abstract ABT, Cross-Table, Supplement, and Surface audits."""
    opts = dataclasses.replace(options or LintOptions(), **legacy_kwargs) if legacy_kwargs else (options or LintOptions())
    clean_tex = expand_metric_macros(strip_comments(tex_text), opts.macros_tex)
    supp_exp = expand_metric_macros(strip_comments(opts.supplement_tex), f"{opts.macros_tex}\n{tex_text}") if opts.supplement_tex is not None else None
    declared_figures, declared_tables, declared_set, sections_index = _parse_declared_floats(clean_tex)
    prose_only = FLOAT_ENV_RE.sub(" ", clean_tex)
    orphan_visuals, out_of_order, undefined_visual_refs, ref_counts = _audit_callout_order_and_orphans(
        prose_only, declared_figures, declared_tables, declared_set
    )
    norm_prose = re.sub(r"\s+", " ", prose_only)
    pointer_sentences = [
        norm_prose[pm.start() : (norm_prose.find(".", pm.end()) + 1 if norm_prose.find(".", pm.end()) != -1 else pm.start() + 180)].strip()[:220]
        for pm in POINTER_TOPIC_RE.finditer(norm_prose)
    ]
    weak_captions = [
        {"label": fig["label"], "caption_preview": fig["caption_preview"]}
        for fig in declared_figures
        if fig["caption_preview"] and WEAK_CAPTION_START_RE.search(fig["caption_preview"])
    ]
    abstract_info = lint_abstract_narrative(clean_tex) if opts.check_abstract else {"present": False, "sentence_count": 0, "warnings": []}
    s_figs, s_tabs, supp_table_recs = parse_supplement_floats(supp_exp) if supp_exp is not None else ({}, {}, [])
    combined_tables = [*declared_tables, *supp_table_recs]
    supp_prose = FLOAT_ENV_RE.sub(" ", supp_exp) if supp_exp else ""
    has_body = bool(sections_index or declared_figures or declared_tables)
    cited_now = extract_tex_cited_keys(clean_tex)
    return _assemble_lint_report({
        "_n_figs": len(declared_figures), "_n_tabs": len(declared_tables),
        "_n_sfigs": len(s_figs), "_n_stabs": len(s_tabs),
        "visual_inventory": _build_visual_inventory(declared_figures, declared_tables, prose_only, ref_counts),
        "cross_table_conflicts": lint_cross_table_consistency(combined_tables) if opts.check_consistency else [],
        "abstract_unmatched_numbers": lint_abstract_body_numbers(clean_tex, has_body, extra_body_tex=supp_exp or "") if opts.check_consistency else [],
        "ai_slop_tells": lint_ai_slop_tells(prose_only) if opts.check_deslop else [],
        "priority_claim_issues": lint_priority_claims(prose_only, opts.bib_years) if opts.check_priority else [],
        "section_citation_overlaps": lint_section_citation_overlap(clean_tex),
        "companion_supplement_issues": lint_companion_supplement_callouts(prose_only, s_figs, s_tabs) if supp_exp is not None else [],
        "unexplained_superior_rows": lint_unexplained_superior_rows(combined_tables, f"{prose_only}\n{supp_prose}") if opts.check_rivals else [],
        "surface_and_linkage_issues": lint_surface_and_linkage(clean_tex, prose_only, has_cite_macros=bool(cited_now)) if opts.check_surface else [],
        "dropped_baseline_citations": sorted(extract_tex_cited_keys(strip_comments(opts.baseline_tex)) - cited_now) if opts.baseline_tex is not None else [],
        "orphan_visuals": orphan_visuals, "out_of_order_callouts": out_of_order,
        "undefined_visual_refs": undefined_visual_refs, "pointer_topic_sentences": pointer_sentences,
        "weak_descriptive_figure_captions": weak_captions, "abstract_narrative": abstract_info,
    })


def _build_cli_parser() -> argparse.ArgumentParser:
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


def _run_optional_artifact_audits(
    args: argparse.Namespace,
    target_path: pathlib.Path,
    full_tex: str,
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
        resp_str = flatten_manuscript(resp_p) if resp_p is not None else None
        marked_str = flatten_manuscript(marked_p) if marked_p is not None else None
        rev_rep = audit_revision_package(full_tex, resp_str, marked_str)
        report["revision_package_audit"] = rev_rep
        if not rev_rep["clean"]:
            report["clean"] = False
    if args.stage_blind_pdf_pack:
        pack_rep = stage_blind_pdf_pack(target_path, pathlib.Path(args.stage_blind_pdf_pack), doc_roots)
        report["blind_pdf_pack"] = pack_rep
        if not pack_rep["clean"]:
            report["clean"] = False


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = _build_cli_parser().parse_args(argv)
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
            baseline_str = flatten_manuscript(base_tex_p) if base_tex_p.is_file() else "\n".join(
                t.read_text(encoding="utf-8", errors="ignore") for t in sorted(base_tex_p.rglob("*.tex"))
            )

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
        _run_optional_artifact_audits(args, p, full_tex, doc_roots, report)
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    out_str = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        out_file = pathlib.Path(args.output).expanduser()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(out_str, encoding="utf-8")
    else:
        sys.stdout.write(out_str)
    return 1 if (args.strict and not report["clean"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
