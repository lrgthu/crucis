#!/usr/bin/env python3
r"""Compiles structured per-paper extraction JSON into CSV, Markdown, and Booktabs LaTeX tables.

Enforces `scientific-figures` Booktabs publication table formatting:
- Caption ABOVE the table
- `\toprule`, `\midrule`, `\bottomrule` only (ZERO vertical bars `|`, ZERO inter-row `\hline`s)
- `tabularx` (`>{\raggedright\arraybackslash}X`) for prose columns so wide tables never overflow margins
- Left-aligned text columns (`l` / `X`), right-aligned numeric columns (`r`) with matching right-aligned headers
- Preserves inline LaTeX math (`$...$`) and `\cite{...}` commands while mapping Unicode math symbols cleanly
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import pathlib
import re
import sys
import tempfile
import types
from collections.abc import Mapping, Sequence
from typing import Any, NoReturn

LATEX_ESCAPE_MAP: Mapping[str, str] = types.MappingProxyType({
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
})

UNICODE_MATH_MAP: Mapping[str, str] = types.MappingProxyType({
    "Δ": r"$\Delta$",
    "±": r"$\pm$",
    "×": r"$\times$",
    "≤": r"$\le$",
    "≥": r"$\ge$",
    "→": r"$\to$",
    "←": r"$\leftarrow$",
    "≈": r"$\approx$",
    "≠": r"$\neq$",
    "∞": r"$\infty$",
    "α": r"$\alpha$",
    "β": r"$\beta$",
    "γ": r"$\gamma$",
    "λ": r"$\lambda$",
    "μ": r"$\mu$",
    "σ": r"$\sigma$",
})

UNICODE_IN_MATH_MAP: Mapping[str, str] = types.MappingProxyType({
    "Δ": r"\Delta ",
    "±": r"\pm ",
    "×": r"\times ",
    "≤": r"\le ",
    "≥": r"\ge ",
    "→": r"\to ",
    "←": r"\leftarrow ",
    "≈": r"\approx ",
    "≠": r"\neq ",
    "∞": r"\infty ",
    "α": r"\alpha ",
    "β": r"\beta ",
    "γ": r"\gamma ",
    "λ": r"\lambda ",
    "μ": r"\mu ",
    "σ": r"\sigma ",
    "−": "-",
})

_CITE_TOKEN_RE = re.compile(
    r"^\\(?:citeauthor|Citeauthor|citeyear|Citeyear|citeyearpar|citealp|Citealp|citealt|Citealt|"
    r"citet|Citet|citep|Citep|autocites?|Autocites?|parencites?|Parencites?|"
    r"textcites?|Textcites?|footcites?|cites?|Cite|cite)\*?(?:\[[^\]]*\])*\{[A-Za-z0-9_:,./\s-]+\}"
)
_WRAP_MACRO_HEAD_RE = re.compile(r"^\\(textbf|textit|emph|texttt|textrm)\{")
_CID_PREFIX_RE = re.compile(
    r"^(arxiv|doi|openalex|oa|openreview|s2|pmid|pmcid|local)\s*:\s*(.+)$",
    re.IGNORECASE,
)


def normalize_canonical_id(raw: Any) -> str:
    """Normalizes canonical paper IDs for strict 1-to-1 manifest <-> extraction matching."""
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    match = _CID_PREFIX_RE.match(cleaned)
    if not match:
        return cleaned
    prefix = match.group(1).lower()
    if prefix == "oa":
        prefix = "openalex"
    rest = match.group(2).strip()
    if prefix in {"arxiv", "doi", "pmid", "pmcid", "s2"}:
        rest = rest.lower()
    return f"{prefix}:{rest}"


def _escape_plain_segment(seg: str) -> str:
    """Escapes plain text characters and maps Unicode math symbols into valid LaTeX."""
    out: list[str] = []
    for ch in seg:
        if ch in UNICODE_MATH_MAP:
            out.append(UNICODE_MATH_MAP[ch])
        elif ch in LATEX_ESCAPE_MAP:
            out.append(LATEX_ESCAPE_MAP[ch])
        else:
            out.append(ch)
    return "".join(out)


def _is_valid_inline_math(body: str) -> bool:
    """Distinguishes genuine LaTeX inline math `$...$` (including `$2-1$` and `$[0, 1)$`) from currency `$`."""
    if not body or body[0].isspace() or body[-1].isspace() or body[-1] in "-–—,":
        return False
    if re.search(r"(?<!\\)[&%]", body):
        return False
    if re.match(
        r"^\d+(?:,\d{3})*(?:\.\d+)?[kKmMbBtT]?\s*(?:\)|[,;]|\b(?:to|vs|and|or|off|at|in|for|per|USD|EUR)\b)",
        body,
        flags=re.IGNORECASE,
    ):
        return False
    bracket_depth = 0
    brace_depth = 0
    i, n = 0, len(body)
    while i < n:
        ch = body[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in "([":
            bracket_depth += 1
        elif ch in ")]":
            bracket_depth -= 1
            if bracket_depth < 0:
                return False
        elif ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                return False
        i += 1
    return bracket_depth == 0 and brace_depth == 0


def _sanitize_inline_math_body(body: str) -> str:
    """Normalizes UTF-8 mathematical symbols and escapes bare `#` inside `$...$`."""
    mapped = "".join(UNICODE_IN_MATH_MAP.get(ch, ch) for ch in body)
    return re.sub(r"(?<!\\)#", r"\\#", mapped)


def _scan_latex_tokens(s: str) -> str:
    """Tokenizes and escapes `s`, supporting nested `\\textbf{$...$}`, math intervals, and currency `$`."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        if s[i : i + 2] == r"\$":
            out.append(r"\$")
            i += 2
            continue
        if s[i] == "\\":
            mc = _CITE_TOKEN_RE.match(s[i:])
            if mc:
                out.append(mc.group(0))
                i += mc.end()
                continue
            mw = _WRAP_MACRO_HEAD_RE.match(s[i:])
            if mw:
                cmd = mw.group(1)
                j, depth = i + mw.end(), 1
                while j < n and depth > 0:
                    if s[j] == "\\" and j + 1 < n:
                        j += 2
                        continue
                    depth += 1 if s[j] == "{" else (-1 if s[j] == "}" else 0)
                    j += 1
                if depth == 0:
                    inner = s[i + mw.end() : j - 1]
                    out.append(f"\\{cmd}{{{_scan_latex_tokens(inner)}}}")
                    i = j
                    continue
        if s[i] == "$":
            j = i + 1
            close_idx = -1
            while j < n:
                if s[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if s[j] == "$":
                    close_idx = j
                    break
                j += 1
            if close_idx != -1 and _is_valid_inline_math(s[i + 1 : close_idx]):
                out.append(f"${_sanitize_inline_math_body(s[i + 1 : close_idx])}$")
                i = close_idx + 1
                continue
            out.append(r"\$")
            i += 1
            continue
        out.append(_escape_plain_segment(s[i]))
        i += 1
    return "".join(out)


def latex_escape(val: Any, *, protect_leading_bracket: bool = False) -> str:
    """Escapes a cell value for Booktabs LaTeX while preserving inline math and citations."""
    s = re.sub(r"\s+", " ", str(val if val is not None else "---")).strip()
    if s in {"", "—"}:
        return "---"
    joined = _scan_latex_tokens(s)
    if protect_leading_bracket and joined.startswith("["):
        return "{}" + joined
    return joined


def md_escape(val: Any) -> str:
    """Escapes pipes and control/newline characters inside Markdown table headers, cells, and bullets."""
    s = re.sub(r"[\x00-\x1f\x7f\s]+", " ", str(val if val is not None else "—")).strip()
    return html.escape(s, quote=False).replace("|", r"\|")


def is_numeric_column(rows: Sequence[dict[str, Any]], col: str) -> bool:
    """Returns True when >=75% (rounded up) of populated cells in `col` are numeric."""
    vals = [str(r.get(col, "")).strip() for r in rows if r.get(col) not in (None, "", "—", "N/A")]
    if not vals:
        return False
    num_re = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:\s*(?:±|\+-)\s*\d+(?:\.\d+)?)?(?:\s*[%×xkMGBs]+)?$")
    return sum(1 for v in vals if num_re.match(v)) >= max(1, math.ceil(0.75 * len(vals)))


def column_tex_spec(rows: Sequence[dict[str, Any]], col: str, header: str) -> str:
    """Selects `r`, `l`, or ragged-right `X` column spec for `col`."""
    if is_numeric_column(rows, col):
        return "r"
    max_len = max([len(header)] + [len(str(r.get(col, ""))) for r in rows])
    return "l" if max_len <= 28 else r">{\raggedright\arraybackslash}X"


DEFAULT_COLUMNS: tuple[tuple[str, str], ...] = (
    ("citation_label", "Study"),
    ("method_family", "Method Family"),
    ("problem_regime", "Regime / Setting"),
    ("core_mechanism", "Core Mechanism"),
    ("key_assumptions", "Key Assumptions"),
    ("datasets_and_scale", "Datasets & Scale"),
    ("underlying_cohort_id", "Cohort / Dataset ID"),
    ("intervention_axis", "Intervention Axis"),
    ("split_and_inference_unit", "Split & Inference Unit"),
    ("primary_metric_delta", "Reported Effect / Δ"),
    ("primary_metric_and_delta", "Reported Effect / Δ"),
    ("compute_or_complexity", "Compute / Complexity"),
    ("complexity_or_scale", "Compute / Complexity"),
    ("verified_limitation", "Verified Limitation"),
)


_META_NON_TABLE_KEYS = frozenset({
    "included",
    "status",
    "failure_reason",
    "exclusion_reason",
    "provenance",
    "provenance_tier",
    "provenance_anchor",
    "section_or_table",
    "verbatim_quote",
    "canonical_id",
    "paper_id",
    "doi",
    "arxiv_id",
    "folder",
})


def _resolve_columns(
    col_arg: str | None, included_rows: Sequence[dict[str, Any]]
) -> list[tuple[str, str]]:
    """Resolves `(field_key, Header)` pairs, deduplicating headers and preserving custom schema columns."""
    if col_arg:
        cols: list[tuple[str, str]] = []
        for pair in col_arg.split(","):
            if ":" in pair:
                k, h = pair.split(":", 1)
                cols.append((k.strip(), h.strip()))
            elif pair.strip():
                cols.append((pair.strip(), pair.strip()))
        if cols:
            return cols
    ordered_keys = list(dict.fromkeys(k for r in included_rows for k in r))
    present_keys = set(ordered_keys)
    cols = []
    seen_keys: set[str] = set()
    seen_headers: set[str] = set()
    for k, h in DEFAULT_COLUMNS:
        if k in present_keys and h not in seen_headers:
            cols.append((k, h))
            seen_keys.add(k)
            seen_headers.add(h)
    for k in ordered_keys:
        if k not in seen_keys and k not in _META_NON_TABLE_KEYS:
            hdr = k.replace("_", " ").title()
            cols.append((k, hdr if hdr not in seen_headers else f"{hdr} ({k})"))
            seen_keys.add(k)
            seen_headers.add(hdr)
    if not cols:
        cols = [
            ("citation_label", "Study"),
            ("core_mechanism", "Core Mechanism"),
            ("verified_limitation", "Verified Limitation"),
        ]
    return cols


def _is_not_run_row(row: Mapping[str, Any]) -> bool:
    """Returns True when an extraction record represents an incomplete or failed subagent worker."""
    return str(row.get("status") or "").strip().lower() == "not_run"


def _csv_cell(value: Any) -> Any:
    """Quotes formula-like spreadsheet cells without changing signed numeric data."""
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped.startswith(("=", "+", "-", "@")) and not re.fullmatch(
        r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?%?", stripped
    ):
        return "'" + value
    return value


def _write_csv_table(
    csv_path: pathlib.Path,
    included_rows: Sequence[dict[str, Any]],
    cols: Sequence[tuple[str, str]],
) -> None:
    """Writes `evidence_matrix.csv` preserving all extracted schema columns."""
    extra_keys = [k for r in included_rows for k in r]
    all_keys = list(
        dict.fromkeys(
            [k for k, _ in cols]
            + extra_keys
            + ["provenance_tier", "provenance_anchor", "verbatim_quote"]
        )
    )
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([_csv_cell(k) for k in all_keys])
        for r in included_rows:
            row_copy = dict(r)
            if not row_copy.get("provenance_anchor") and row_copy.get("section_or_table"):
                row_copy["provenance_anchor"] = row_copy["section_or_table"]
            writer.writerow([_csv_cell(row_copy.get(k, "")) for k in all_keys])


def _write_csv_and_markdown(
    out_dir: pathlib.Path,
    rows: Sequence[dict[str, Any]],
    included_rows: Sequence[dict[str, Any]],
    cols: Sequence[tuple[str, str]],
    not_run_rows: Sequence[dict[str, Any]] = (),
) -> tuple[pathlib.Path, pathlib.Path]:
    """Writes `evidence_matrix.csv` (retaining all schema fields) and sanitized `evidence_matrix.md`."""
    csv_path = out_dir / "evidence_matrix.csv"
    _write_csv_table(csv_path, included_rows, cols)

    md_lines = [
        "# Literature Evidence Matrix & Provenance Audit",
        "",
        f"- **Included Studies**: {len(included_rows)} (screened from {len(rows)} extracted records)",
    ]
    if not_run_rows:
        md_lines.append(
            f"- **Not-Run / Incomplete Workers (`not_run != 0 findings`)**: {len(not_run_rows)} "
            "(coverage incomplete — re-run failed workers before certifying saturation)"
        )
    md_lines.extend([
        "",
        "| " + " | ".join(md_escape(h) for _, h in cols) + " | Provenance |",
        "| " + " | ".join("---:" if is_numeric_column(included_rows, k) else ":---" for k, _ in cols) + " | :--- |",
    ])
    for r in included_rows:
        anchor = r.get("provenance_anchor") or r.get("section_or_table") or ""
        prov_badge = f"`{md_escape(r.get('provenance_tier', 'unspecified'))}` {md_escape(anchor)}".strip()
        cells = [md_escape(r.get(k, "—")) for k, _ in cols] + [prov_badge]
        md_lines.append("| " + " | ".join(cells) + " |")

    md_lines.extend(["", "## Verbatim Evidence & Provenance Anchors", ""])
    for r in included_rows:
        label = md_escape(r.get("citation_label") or r.get("title") or "Study")
        tier = md_escape(r.get("provenance_tier", "unspecified"))
        anchor = md_escape(r.get("provenance_anchor") or r.get("section_or_table") or "N/A")
        quote = md_escape(r.get("verbatim_quote", ""))
        md_lines.append(f"- **{label}** (`{tier}`, {anchor}): {quote}")

    excluded = [r for r in rows if r.get("included") is False and not _is_not_run_row(r)]
    if excluded:
        md_lines.extend(["", "## Screened-Out Candidates (Exclusion Log)", ""])
        for ex in excluded:
            ex_label = md_escape(ex.get("citation_label") or ex.get("title") or "Study")
            raw_reason = str(ex.get("exclusion_reason") or "").strip()
            ex_reason = md_escape(raw_reason) if raw_reason else "(no exclusion reason recorded)"
            md_lines.append(f"- **{ex_label}**: Excluded — {ex_reason}")
    if not_run_rows:
        md_lines.extend(["", "## Incomplete / Not-Run Extractions (Coverage Gap — Not Screened Out)", ""])
        for nr in not_run_rows:
            nr_label = md_escape(nr.get("citation_label") or nr.get("title") or nr.get("canonical_id") or "Unknown")
            nr_reason = md_escape(nr.get("failure_reason") or "Worker timed out or did not return an extraction record")
            md_lines.append(f"- **{nr_label}** (`status: not_run`): {nr_reason}")

    md_path = out_dir / "evidence_matrix.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return csv_path, md_path


def _write_booktabs_tex(
    out_dir: pathlib.Path,
    included_rows: list[dict[str, Any]],
    cols: list[tuple[str, str]],
    caption: str,
    label: str,
) -> pathlib.Path:
    """Renders `comparison_table.tex` using clean Booktabs formatting."""
    specs = [column_tex_spec(included_rows, k, h) for k, h in cols]
    use_tabularx = any("X" in sp for sp in specs)
    env_name = "tabularx" if use_tabularx else "tabular"
    env_open = (
        f"\\begin{{tabularx}}{{\\textwidth}}{{@{{}}{''.join(specs)}@{{}}}}"
        if use_tabularx
        else f"\\begin{{tabular}}{{@{{}}{''.join(specs)}@{{}}}}"
    )
    safe_label = re.sub(r"[^A-Za-z0-9_:.-]", "_", label.strip()) or "tab:literature_comparison"
    header_cells = [
        f"\\multicolumn{{1}}{{r}}{{{latex_escape(h)}}}"
        if sp == "r"
        else latex_escape(h, protect_leading_bracket=(c_idx == 0))
        for c_idx, ((_, h), sp) in enumerate(zip(cols, specs))
    ]
    tex_lines = [
        "% Requires \\usepackage{booktabs,tabularx,array} in preamble",
        "% Formatted per Wilke Ch. 22.3 / Rougier Rule 8: zero vertical lines, zero inter-row lines, caption ABOVE",
        "\\begin{table*}[t]",
        "  \\centering",
        f"  \\caption{{{latex_escape(caption)}}}",
        f"  \\label{{{safe_label}}}",
        f"  {env_open}",
        "    \\toprule",
        "    " + " & ".join(header_cells) + " \\\\",
        "    \\midrule",
    ]
    for r in included_rows:
        row_cells = [
            latex_escape(r.get(k, "---"), protect_leading_bracket=(c_idx == 0))
            for c_idx, (k, _) in enumerate(cols)
        ]
        tex_lines.append("    " + " & ".join(row_cells) + " \\\\")
    tex_lines.extend(["    \\bottomrule", f"  \\end{{{env_name}}}", "\\end{table*}"])
    tex_path = out_dir / "comparison_table.tex"
    tex_path.write_text("\n".join(tex_lines) + "\n", encoding="utf-8")
    return tex_path


def _fail_extraction(msg: str) -> NoReturn:
    """Raises a ValueError for malformed extraction records."""
    raise ValueError(msg)


_VALID_PROVENANCE_TIERS = frozenset({"latex_source", "oa_pdf_fulltext", "abstract_only", "metadata_only"})


def _reconcile_row_manifest_tier(
    item: dict[str, Any],
    idx: int,
    study_id: str,
    manifest_tiers: Mapping[str, str] | None,
    seen_cids: set[str],
) -> None:
    """Normalizes `canonical_id`, blocks duplicates/extras, and locks manifest `provenance_tier`."""
    raw_cid = item.get("canonical_id") if item.get("canonical_id") is not None else item.get("paper_id")
    norm_cid = normalize_canonical_id(raw_cid)
    if norm_cid:
        if norm_cid in seen_cids:
            _fail_extraction(f"Duplicate extraction record for canonical_id={norm_cid!r} at row {idx}.")
        seen_cids.add(norm_cid)
        item["canonical_id"] = norm_cid
    if manifest_tiers is None:
        return
    if not norm_cid:
        _fail_extraction(
            f"Row {idx} ({study_id!r}) lacks 'canonical_id' (required when --manifest is supplied)."
        )
    if norm_cid not in manifest_tiers:
        _fail_extraction(
            f"Row {idx} ({study_id!r}) canonical_id={norm_cid!r} is absent from --manifest."
        )
    auth_tier = manifest_tiers[norm_cid]
    claimed_tier = item.get("provenance_tier")
    if claimed_tier is not None and (not isinstance(claimed_tier, str) or claimed_tier.strip() != auth_tier):
        _fail_extraction(
            f"Row {idx} ({study_id!r}) claimed provenance_tier={claimed_tier!r} "
            f"disagrees with manifest tier {auth_tier!r}."
        )
    item["provenance_tier"] = auth_tier


def _validate_included_row_fields(item: Mapping[str, Any], idx: int, study_id: str) -> None:
    """Verifies required provenance tier, anchor, and verbatim quote on `included: true` rows."""
    raw_anchor = (
        item.get("provenance_anchor")
        if item.get("provenance_anchor") is not None
        else item.get("section_or_table")
    )
    if not isinstance(raw_anchor, str) or not raw_anchor.strip():
        _fail_extraction(
            f"Included row {idx} ({study_id!r}) lacks a non-empty string 'provenance_anchor'."
        )
    raw_tier = item.get("provenance_tier")
    if not isinstance(raw_tier, str) or raw_tier not in _VALID_PROVENANCE_TIERS:
        _fail_extraction(
            f"Included row {idx} ({study_id!r}) has invalid provenance_tier={raw_tier!r}; "
            f"expected one of {sorted(_VALID_PROVENANCE_TIERS)}."
        )
    raw_quote = item.get("verbatim_quote")
    if not isinstance(raw_quote, str) or not raw_quote.strip():
        _fail_extraction(
            f"Included row {idx} ({study_id!r}) lacks a non-empty string 'verbatim_quote'."
        )


def _validate_extraction_rows(
    raw: Any, manifest_tiers: Mapping[str, str] | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validates extraction records strictly (enforcing normalized IDs, `not_run` status, and quotes)."""
    rows_raw = raw["rows"] if isinstance(raw, dict) and "rows" in raw else raw
    if not isinstance(rows_raw, list):
        _fail_extraction("Extractions payload must be a JSON array or an object with a 'rows' array.")
    validated: list[dict[str, Any]] = []
    included: list[dict[str, Any]] = []
    seen_cids: set[str] = set()
    for idx, orig_item in enumerate(rows_raw):
        if not isinstance(orig_item, dict):
            _fail_extraction(f"Row {idx} must be a JSON object, got {type(orig_item).__name__}.")
        item = dict(orig_item)
        # Legacy records omitted status or used "completed". Only boolean decisions qualify.
        status = item.get("status", "ok")
        if not isinstance(status, str) or status not in {"ok", "completed", "not_run"}:
            _fail_extraction(f"Row {idx} has unknown worker status {status!r}.")
        not_run = status == "not_run"
        item["status"] = "not_run" if not_run else "ok"
        inc = item.get("included")
        if not_run:
            if "included" not in item or inc is not None:
                _fail_extraction(f"Row {idx} with status='not_run' must declare included=null.")
        elif not isinstance(inc, bool):
            _fail_extraction(
                f"Row {idx} must declare boolean 'included' (true/false) or status='not_run', got {inc!r}."
            )
        raw_label = (
            item.get("citation_label")
            if item.get("citation_label") is not None
            else (
                item.get("title")
                if item.get("title") is not None
                else (item.get("canonical_id") if not_run else None)
            )
        )
        if not isinstance(raw_label, str) or not raw_label.strip():
            _fail_extraction(f"Row {idx} must declare a non-empty string 'citation_label' or 'title'.")
        study_id = raw_label.strip()
        _reconcile_row_manifest_tier(item, idx, study_id, manifest_tiers, seen_cids)
        if inc is True:
            _validate_included_row_fields(item, idx, study_id)
            included.append(item)
        validated.append(item)
    return validated, included


def _collect_not_run_rows(
    rows: Sequence[dict[str, Any]],
    manifest_labels: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Collects explicit `status='not_run'` rows plus any manifest papers missing from `rows`."""
    not_run = [dict(r) for r in rows if _is_not_run_row(r)]
    if not manifest_labels:
        return not_run
    seen_cids = {
        normalize_canonical_id(r.get("canonical_id") or r.get("paper_id"))
        for r in rows
        if normalize_canonical_id(r.get("canonical_id") or r.get("paper_id"))
    }
    for cid, label in manifest_labels.items():
        if cid not in seen_cids:
            not_run.append({
                "canonical_id": cid,
                "citation_label": label,
                "status": "not_run",
                "included": None,
                "failure_reason": "Missing from extractions.json (worker did not report; not_run != 0 findings)",
            })
    return not_run


def _load_manifest_maps(
    manifest_path: pathlib.Path,
) -> tuple[dict[str, str], dict[str, str]]:
    """Parses `(canonical_id -> provenance_tier, canonical_id -> display_label)` from a corpus manifest."""
    m_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(m_data, Mapping) or not isinstance(m_data.get("papers"), list):
        _fail_extraction("Corpus manifest must be a JSON object containing a 'papers' list.")
    tiers: dict[str, str] = {}
    labels: dict[str, str] = {}
    for idx, p in enumerate(m_data["papers"]):
        if not isinstance(p, Mapping):
            _fail_extraction(f"Manifest papers[{idx}] must be a JSON object.")
        cid = normalize_canonical_id(p.get("canonical_id") or p.get("paper_id"))
        if not cid:
            _fail_extraction(f"Manifest papers[{idx}] lacks a non-empty 'canonical_id'.")
        if cid in labels:
            _fail_extraction(f"Manifest contains duplicate canonical_id={cid!r}.")
        raw_tier = str(p.get("provenance_tier") or "metadata_only").strip()
        if raw_tier not in _VALID_PROVENANCE_TIERS:
            _fail_extraction(f"Manifest papers[{idx}] ({cid}) has invalid provenance_tier={raw_tier!r}.")
        tiers[cid] = raw_tier
        labels[cid] = str(p.get("title") or cid).strip()
    return tiers, labels


def _publish_matrix(
    out_dir: pathlib.Path,
    rows: Sequence[dict[str, Any]],
    included: list[dict[str, Any]],
    missing: Sequence[dict[str, Any]],
    args: argparse.Namespace,
) -> int:
    """Stages all outputs before replacing them, withholding TeX when strict coverage fails."""
    cols = _resolve_columns(args.columns, included)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".matrix-") as temp:
        stage = pathlib.Path(temp)
        csv_path, md_path = _write_csv_and_markdown(stage, rows, included, cols, not_run_rows=missing)
        outputs = [csv_path, md_path]
        if not (missing and args.strict):
            outputs.append(_write_booktabs_tex(stage, included, cols, args.caption, args.label))
        for src in outputs:
            src.replace(out_dir / src.name)
    if missing and args.strict:
        sys.stderr.write(
            f"[INCOMPLETE_EXTRACTION_WORKERS] {len(missing)} paper(s) missing or not_run "
            f"(see {out_dir / md_path.name}; comparison_table.tex withheld).\n"
        )
        return 1
    sys.stdout.write(f"Compiled {len(included)} rows -> {', '.join(str(out_dir / p.name) for p in outputs)}\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Builds the command-line parser for clients and example validation."""
    parser = argparse.ArgumentParser(description="Compile JSON paper extractions into CSV, Markdown, and Booktabs LaTeX.")
    parser.add_argument("extractions_json", help="Input JSON array (or {'rows': [...]}) of extracted paper records")
    parser.add_argument("--out-dir", required=True, help="Output directory for evidence_matrix.{csv,md} & comparison_table.tex")
    parser.add_argument(
        "--columns",
        help="Optional comma-separated field:Header pairs (e.g. 'citation_label:Study,core_mechanism:Mechanism')",
    )
    parser.add_argument(
        "--caption",
        default="Structured comparison of prior methods, assumptions, empirical regimes, and verified limitations.",
        help="Booktabs table caption (placed ABOVE table)",
    )
    parser.add_argument("--label", default="tab:literature_comparison", help="LaTeX table label")
    parser.add_argument("--manifest", help="Optional corpus_manifest.json to enforce authoritative provenance_tier per canonical_id")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any worker has status='not_run' or is missing from extractions")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)

    src_path = pathlib.Path(args.extractions_json).expanduser()
    manifest = pathlib.Path(args.manifest).expanduser() if args.manifest else None
    out_dir = pathlib.Path(args.out_dir).expanduser()
    try:
        if out_dir.is_symlink():
            raise ValueError("Refusing symlinked output directory.")
        table = out_dir / "comparison_table.tex"
        outputs = (table, out_dir / "evidence_matrix.csv", out_dir / "evidence_matrix.md")
        for src in (src_path, manifest):
            if src and any(src.resolve() == output.resolve() for output in outputs):
                raise ValueError("The extraction inputs and matrix outputs must be distinct.")
        if args.strict:
            # Invalidate the previous manuscript input even if parsing or validation fails.
            table.unlink(missing_ok=True)
        tiers, labels = _load_manifest_maps(manifest) if manifest else (None, None)
        raw = json.loads(src_path.read_text(encoding="utf-8"))
        rows, included = _validate_extraction_rows(raw, manifest_tiers=tiers)
        missing = _collect_not_run_rows(rows, manifest_labels=labels)
        return _publish_matrix(out_dir, rows, included, missing, args)
    except (OSError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
