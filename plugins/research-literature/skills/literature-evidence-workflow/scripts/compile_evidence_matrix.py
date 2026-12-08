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
import json
import math
import pathlib
import re
import sys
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
    r"^\\(?:citeauthor|Citeauthor|citeyear|Citeyear|citealp|Citealp|citealt|Citealt|"
    r"citet|Citet|citep|Citep|autocites?|Autocites?|parencites?|Parencites?|"
    r"textcites?|Textcites?|footcites?|cites?|Cite|cite)\*?(?:\[[^\]]*\])*\{[A-Za-z0-9_:,./\s-]+\}"
)
_WRAP_MACRO_HEAD_RE = re.compile(r"^\\(textbf|textit|emph|texttt|textrm|mathrm)\{")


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
    """Distinguishes genuine LaTeX inline math `$...$` from paired currency `$10 ... $50`."""
    if not body or body[0].isspace() or body[-1].isspace():
        return False
    if re.search(r"(?<!\\)[&%]", body):
        return False
    # Reject currency opening like `$10) ...` or `$50 - ` or `$1,000 `
    if re.match(
        r"^\d+(?:,\d{3})*(?:\.\d+)?[kKmMbBtT]?\s*(?:[-–—)]|\b(?:to|vs|and|or|off|USD|EUR)\b)",
        body,
        flags=re.IGNORECASE,
    ):
        return False
    p_depth = 0
    for ch in body:
        if ch == "(":
            p_depth += 1
        elif ch == ")":
            p_depth -= 1
            if p_depth < 0:
                return False
    return p_depth == 0


def _sanitize_inline_math_body(body: str) -> str:
    """Normalizes UTF-8 mathematical symbols inside `$...$` into `pdflatex`-safe TeX commands."""
    return "".join(UNICODE_IN_MATH_MAP.get(ch, ch) for ch in body)


def _scan_latex_tokens(s: str) -> str:
    """Tokenizes and escapes `s`, supporting nested `\\textbf{$...$}`, long math, and currency `$`."""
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
                    depth += (1 if s[j] == "{" else (-1 if s[j] == "}" else 0))
                    j += 1
                if depth == 0:
                    inner = s[i + mw.end() : j - 1]
                    body_esc = _sanitize_inline_math_body(inner) if cmd == "mathrm" else _scan_latex_tokens(inner)
                    out.append(f"\\{cmd}{{{body_esc}}}")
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
    """Escapes pipes and newlines inside a Markdown table cell."""
    s = re.sub(r"\s+", " ", str(val if val is not None else "—")).strip()
    return s.replace("|", r"\|")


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
        writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction="ignore")
        writer.writeheader()
        for r in included_rows:
            row_copy = dict(r)
            if not row_copy.get("provenance_anchor") and row_copy.get("section_or_table"):
                row_copy["provenance_anchor"] = row_copy["section_or_table"]
            writer.writerow(row_copy)


def _write_csv_and_markdown(
    out_dir: pathlib.Path,
    rows: Sequence[dict[str, Any]],
    included_rows: Sequence[dict[str, Any]],
    cols: Sequence[tuple[str, str]],
    not_run_rows: Sequence[dict[str, Any]] = (),
) -> tuple[pathlib.Path, pathlib.Path]:
    """Writes `evidence_matrix.csv` (retaining all schema fields) and `evidence_matrix.md`."""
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
        "| " + " | ".join(h for _, h in cols) + " | Provenance |",
        "| " + " | ".join("---:" if is_numeric_column(included_rows, k) else ":---" for k, _ in cols) + " | :--- |",
    ])
    for r in included_rows:
        anchor = r.get("provenance_anchor") or r.get("section_or_table") or ""
        prov_badge = f"`{r.get('provenance_tier', 'unspecified')}` {anchor}".strip()
        cells = [md_escape(r.get(k, "—")) for k, _ in cols] + [md_escape(prov_badge)]
        md_lines.append("| " + " | ".join(cells) + " |")

    md_lines.extend(["", "## Verbatim Evidence & Provenance Anchors", ""])
    for r in included_rows:
        label = r.get("citation_label") or r.get("title") or "Study"
        tier = r.get("provenance_tier", "unspecified")
        anchor = r.get("provenance_anchor") or r.get("section_or_table") or "N/A"
        md_lines.append(f"- **{label}** (`{tier}`, {anchor}): {r.get('verbatim_quote', '')}")

    excluded = [r for r in rows if r.get("included") is False and not _is_not_run_row(r)]
    if excluded:
        md_lines.extend(["", "## Screened-Out Candidates (Exclusion Log)", ""])
        for ex in excluded:
            md_lines.append(
                f"- **{ex.get('citation_label') or ex.get('title')}**: Excluded — "
                f"{ex.get('exclusion_reason', 'Outside scope rubric')}"
            )
    if not_run_rows:
        md_lines.extend(["", "## Incomplete / Not-Run Extractions (Coverage Gap — Not Screened Out)", ""])
        for nr in not_run_rows:
            nr_label = nr.get("citation_label") or nr.get("title") or nr.get("canonical_id") or "Unknown"
            nr_reason = nr.get("failure_reason") or "Worker timed out or did not return an extraction record"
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


def _validate_extraction_rows(
    raw: Any, manifest_tiers: Mapping[str, str] | None = None
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validates extraction records strictly (enforcing string types, `not_run` status, and manifest tiers)."""
    rows_raw = raw["rows"] if isinstance(raw, dict) and "rows" in raw else raw
    if not isinstance(rows_raw, list):
        _fail_extraction("Extractions payload must be a JSON array or an object with a 'rows' array.")
    validated: list[dict[str, Any]] = []
    included: list[dict[str, Any]] = []
    for idx, orig_item in enumerate(rows_raw):
        if not isinstance(orig_item, dict):
            _fail_extraction(f"Row {idx} must be a JSON object, got {type(orig_item).__name__}.")
        item = dict(orig_item)
        not_run = _is_not_run_row(item)
        inc = item.get("included")
        if not_run:
            if inc is True:
                _fail_extraction(f"Row {idx} has status='not_run' and cannot declare included=true.")
        elif not isinstance(inc, bool):
            _fail_extraction(
                f"Row {idx} must declare boolean 'included' (true/false) or status='not_run', got {inc!r}."
            )
        raw_label = (
            item.get("citation_label")
            if item.get("citation_label") is not None
            else (item.get("title") if item.get("title") is not None else (item.get("canonical_id") if not_run else None))
        )
        if not isinstance(raw_label, str) or not raw_label.strip():
            _fail_extraction(f"Row {idx} must declare a non-empty string 'citation_label' or 'title'.")
        study_id = raw_label.strip()
        cid = item.get("canonical_id") or item.get("paper_id")
        if manifest_tiers is not None and isinstance(cid, str) and cid in manifest_tiers:
            auth_tier = manifest_tiers[cid]
            claimed_tier = item.get("provenance_tier")
            if isinstance(claimed_tier, str) and claimed_tier and claimed_tier != auth_tier:
                _fail_extraction(
                    f"Row {idx} ({study_id!r}) claimed provenance_tier={claimed_tier!r} "
                    f"disagrees with manifest tier {auth_tier!r}."
                )
            item["provenance_tier"] = auth_tier
        if inc is True:
            raw_anchor = item.get("provenance_anchor") if item.get("provenance_anchor") is not None else item.get("section_or_table")
            if not isinstance(raw_anchor, str) or not raw_anchor.strip():
                _fail_extraction(
                    f"Included row {idx} ({study_id!r}) lacks a non-empty string 'provenance_anchor'."
                )
            raw_tier = item.get("provenance_tier")
            if raw_tier is not None and (not isinstance(raw_tier, str) or raw_tier not in _VALID_PROVENANCE_TIERS):
                _fail_extraction(
                    f"Included row {idx} ({study_id!r}) has invalid provenance_tier={raw_tier!r}; "
                    f"expected one of {sorted(_VALID_PROVENANCE_TIERS)}."
                )
            raw_quote = item.get("verbatim_quote")
            if raw_quote is not None and not isinstance(raw_quote, str):
                _fail_extraction(f"Included row {idx} ({study_id!r}) 'verbatim_quote' must be a string.")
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
        str(r.get("canonical_id") or r.get("paper_id")).strip()
        for r in rows
        if (r.get("canonical_id") or r.get("paper_id"))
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
    tiers: dict[str, str] = {}
    labels: dict[str, str] = {}
    for p in (m_data.get("papers") or []):
        if not isinstance(p, dict):
            continue
        cid = str(p.get("canonical_id") or p.get("paper_id") or "").strip()
        if not cid:
            continue
        if p.get("provenance_tier"):
            tiers[cid] = str(p["provenance_tier"])
        labels[cid] = str(p.get("title") or cid).strip()
    return tiers, labels


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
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
    args = parser.parse_args(argv)

    src_path = pathlib.Path(args.extractions_json).expanduser()
    if not src_path.is_file():
        sys.stderr.write(f"Extractions JSON not found: {src_path}\n")
        return 2
    manifest_tiers: dict[str, str] | None = None
    manifest_labels: dict[str, str] | None = None
    if args.manifest:
        m_path = pathlib.Path(args.manifest).expanduser()
        if not m_path.is_file():
            sys.stderr.write(f"Corpus manifest JSON not found: {m_path}\n")
            return 2
        try:
            manifest_tiers, manifest_labels = _load_manifest_maps(m_path)
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            sys.stderr.write(f"Invalid corpus manifest JSON {m_path}: {exc}\n")
            return 2
    try:
        raw = json.loads(src_path.read_text(encoding="utf-8"))
        rows, included_rows = _validate_extraction_rows(raw, manifest_tiers=manifest_tiers)
    except (json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    not_run_rows = _collect_not_run_rows(rows, manifest_labels=manifest_labels)
    cols = _resolve_columns(args.columns, included_rows)

    out_dir = pathlib.Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path, md_path = _write_csv_and_markdown(out_dir, rows, included_rows, cols, not_run_rows=not_run_rows)
    tex_path = _write_booktabs_tex(out_dir, included_rows, cols, args.caption, args.label)

    sys.stdout.write(f"Compiled {len(included_rows)} rows -> {csv_path}, {md_path}, {tex_path}\n")
    if not_run_rows and args.strict:
        sys.stderr.write(
            f"[INCOMPLETE_EXTRACTION_WORKERS] {len(not_run_rows)} paper(s) have status='not_run' "
            "or missing extraction records (not_run != 0 findings).\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
