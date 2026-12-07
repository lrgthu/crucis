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
from collections.abc import Sequence
from typing import Any, NoReturn

LATEX_ESCAPE_MAP = {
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
}

UNICODE_MATH_MAP = {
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
}

# Matches non-currency inline math $...$, safe formatting macros, or \cite...{...}
PRESERVED_LATEX_TOKEN_RE = re.compile(
    r"(\$(?!\d+(?:[.,]\d+)?(?:\s*[-–—]?\s*\$|\s*(?:\(|vs\b|to\b|and\b|or\b|off\b|USD\b|EUR\b)))(?:\\.|[^$%\n]){1,120}(?<!\s)\$|"
    r"\\(?:citeauthor|Citeauthor|citealp|Citealp|citealt|Citealt|citet|Citet|citep|Citep|"
    r"autocite|Autocite|autocites|parencite|Parencite|textcite|Textcite|footcite|cite|Cite)\*?(?:\[[^\]]*\])*\{[^{}]+\}|"
    r"\\(?:textbf|textit|emph|texttt|textrm|mathrm)\{[^{}]*\})"
)
_TEXT_MACRO_WRAP_RE = re.compile(r"^\\(textbf|textit|emph|texttt|textrm|mathrm)\{([^{}]*)\}$")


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


def latex_escape(val: Any, *, protect_leading_bracket: bool = False) -> str:
    """Escapes a cell value for Booktabs LaTeX while preserving inline math and citations."""
    s = re.sub(r"\s+", " ", str(val if val is not None else "---")).strip()
    if s in {"", "—"}:
        return "---"
    parts = PRESERVED_LATEX_TOKEN_RE.split(s)
    rendered: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            wm = _TEXT_MACRO_WRAP_RE.match(part)
            if wm:
                cmd, inner = wm.group(1), wm.group(2)
                if cmd == "mathrm":
                    rendered.append(part)
                else:
                    rendered.append(f"\\{cmd}{{{_escape_plain_segment(inner)}}}")
            else:
                rendered.append(part)
        else:
            rendered.append(_escape_plain_segment(part))
    joined = "".join(rendered)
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


DEFAULT_COLUMNS = [
    ("citation_label", "Study"),
    ("method_family", "Method Family"),
    ("problem_regime", "Regime / Setting"),
    ("core_mechanism", "Core Mechanism"),
    ("key_assumptions", "Key Assumptions"),
    ("datasets_and_scale", "Datasets & Scale"),
    ("primary_metric_delta", "Reported Effect / Δ"),
    ("primary_metric_and_delta", "Reported Effect / Δ"),
    ("compute_or_complexity", "Compute / Complexity"),
    ("complexity_or_scale", "Compute / Complexity"),
    ("verified_limitation", "Verified Limitation"),
]


_META_NON_TABLE_KEYS = frozenset({
    "included",
    "exclusion_reason",
    "provenance",
    "provenance_tier",
    "provenance_anchor",
    "section_or_table",
    "verbatim_quote",
    "canonical_id",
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


def _write_csv_and_markdown(
    out_dir: pathlib.Path,
    rows: Sequence[dict[str, Any]],
    included_rows: Sequence[dict[str, Any]],
    cols: Sequence[tuple[str, str]],
) -> tuple[pathlib.Path, pathlib.Path]:
    """Writes `evidence_matrix.csv` (retaining all schema fields) and `evidence_matrix.md`."""
    csv_path = out_dir / "evidence_matrix.csv"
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

    md_lines = [
        "# Literature Evidence Matrix & Provenance Audit",
        "",
        f"- **Included Studies**: {len(included_rows)} (screened from {len(rows)} candidates)",
        "",
        "| " + " | ".join(h for _, h in cols) + " | Provenance |",
        "| " + " | ".join("---:" if is_numeric_column(included_rows, k) else ":---" for k, _ in cols) + " | :--- |",
    ]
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
        quote = r.get("verbatim_quote", "")
        md_lines.append(f"- **{label}** (`{tier}`, {anchor}): {quote}")

    excluded = [r for r in rows if r.get("included") is False]
    if excluded:
        md_lines.extend(["", "## Screened-Out Candidates (Exclusion Log)", ""])
        for ex in excluded:
            md_lines.append(
                f"- **{ex.get('citation_label') or ex.get('title')}**: Excluded — "
                f"{ex.get('exclusion_reason', 'Outside scope rubric')}"
            )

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
        f"\\multicolumn{{1}}{{r}}{{{latex_escape(h)}}}" if sp == "r" else latex_escape(h)
        for (_, h), sp in zip(cols, specs)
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


def _validate_extraction_rows(raw: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validates extraction records strictly before touching filesystem outputs."""
    rows_raw = raw["rows"] if isinstance(raw, dict) and "rows" in raw else raw
    if not isinstance(rows_raw, list):
        _fail_extraction("Extractions payload must be a JSON array or an object with a 'rows' array.")
    validated: list[dict[str, Any]] = []
    included: list[dict[str, Any]] = []
    for idx, item in enumerate(rows_raw):
        if not isinstance(item, dict):
            _fail_extraction(f"Row {idx} must be a JSON object, got {type(item).__name__}.")
        inc = item.get("included")
        if not isinstance(inc, bool):
            _fail_extraction(
                f"Row {idx} must declare boolean 'included' (true/false), got {inc!r}."
            )
        study_id = str(item.get("citation_label") or item.get("title") or "").strip()
        if not study_id:
            raise ValueError(f"Row {idx} lacks a non-empty 'citation_label' or 'title'.")
        if inc:
            anchor = str(item.get("provenance_anchor") or item.get("section_or_table") or "").strip()
            if not anchor:
                raise ValueError(
                    f"Included row {idx} ({study_id!r}) lacks a 'provenance_anchor' (or 'section_or_table')."
                )
            included.append(item)
        validated.append(item)
    return validated, included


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
    args = parser.parse_args(argv)

    src_path = pathlib.Path(args.extractions_json).expanduser()
    if not src_path.is_file():
        sys.stderr.write(f"Extractions JSON not found: {src_path}\n")
        return 2
    try:
        raw = json.loads(src_path.read_text(encoding="utf-8"))
        rows, included_rows = _validate_extraction_rows(raw)
    except (json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2
    cols = _resolve_columns(args.columns, included_rows)

    out_dir = pathlib.Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path, md_path = _write_csv_and_markdown(out_dir, rows, included_rows, cols)
    tex_path = _write_booktabs_tex(out_dir, included_rows, cols, args.caption, args.label)

    sys.stdout.write(f"Compiled {len(included_rows)} rows -> {csv_path}, {md_path}, {tex_path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
