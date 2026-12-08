#!/usr/bin/env python3
r"""Read-only Stage 0 -> Stage 3 polymorphic research artifact & gate status inspector.

Discovers research lifecycle progress across a workspace or session directory by
filename, permission bits, and whitelisted scalar/count JSON fields only (never
echoing untrusted free-text prose or reviewer strings into command suggestions).
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import json
import os
import pathlib
import stat
import sys
import types
from collections.abc import Mapping, Sequence
from typing import Any

SKIP_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".ruff_cache",
    ".pytest_cache",
    ".mypy_cache",
})

ALLOWED_GENRES = frozenset({
    "prescriptive_method",
    "diagnostic_refutation",
    "benchmark_audit",
})

STAGE_ORDER: Mapping[str, int] = types.MappingProxyType({
    "STAGE_0_UNINITIALIZED": 0,
    "STAGE_0_IDEATION": 1,
    "STAGE_1_LITERATURE": 2,
    "STAGE_2_SCIENTIFIC_COMPUTING": 3,
    "STAGE_3_WRITING_AND_VISUALS": 4,
    "STAGE_3_REVIEW_TRIAGE": 5,
})


def _walk_bounded_files(root_dir: pathlib.Path, max_depth: int) -> list[pathlib.Path]:
    """Collects regular files under `root_dir` up to `max_depth` relative levels."""
    found: list[pathlib.Path] = []
    base_parts = len(root_dir.parts)
    for cur_root, dirnames, filenames in os.walk(root_dir, followlinks=False):
        cur_p = pathlib.Path(cur_root)
        rel_depth = len(cur_p.parts) - base_parts
        dirnames[:] = sorted(
            d for d in dirnames if d not in SKIP_DIRS and (rel_depth + 1) < max_depth
        )
        for fname in sorted(filenames):
            if fname == ".DS_Store":
                continue
            fp = cur_p / fname
            if fp.is_file() and not fp.is_symlink():
                found.append(fp)
    return found


def _safe_load_json(path: pathlib.Path) -> Any:
    """Loads small JSON metadata files (`<= 8 MiB`) safely, returning None on parse failure."""
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _summarize_stage0_and_stage1(
    by_name: Mapping[str, list[pathlib.Path]], root_dir: pathlib.Path
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    """Summarizes Stage-0 ideation and Stage-1 literature artifacts using scalar counts only."""
    alerts: list[dict[str, str]] = []
    idea_files = [*by_name.get("ideas_spec.json", ()), *by_name.get("candidate_ideas.json", ())]
    cand_count = 0
    idea_rel = ""
    if idea_files:
        idea_rel = str(idea_files[0].relative_to(root_dir))
        pdata = _safe_load_json(idea_files[0])
        if isinstance(pdata, Mapping) and isinstance(pdata.get("candidates"), list):
            cand_count = len(pdata["candidates"])

    stage0 = {
        "ideas_spec": idea_rel or None,
        "candidate_count": cand_count,
        "murder_board_present": bool(by_name.get("murder_board.md")),
    }

    manifest_files = by_name.get("corpus_manifest.json", [])
    manifest_papers = 0
    if manifest_files:
        mdata = _safe_load_json(manifest_files[0])
        if isinstance(mdata, Mapping) and isinstance(mdata.get("papers"), list):
            manifest_papers = len(mdata["papers"])

    ext_files = by_name.get("extractions.json", [])
    ext_total = 0
    not_run_n = 0
    if ext_files:
        edata = _safe_load_json(ext_files[0])
        rows = edata.get("rows") if isinstance(edata, Mapping) else edata
        if isinstance(rows, list):
            ext_total = len(rows)
            not_run_n = sum(
                1
                for r in rows
                if isinstance(r, Mapping) and str(r.get("status") or "").lower() == "not_run"
            )
        if manifest_papers > ext_total:
            not_run_n = max(not_run_n, manifest_papers - ext_total)
        if not_run_n > 0:
            alerts.append({
                "code": "INCOMPLETE_NOT_RUN_EXTRACTIONS",
                "severity": "ERROR",
                "target": str(ext_files[0].relative_to(root_dir)),
                "message": f"{not_run_n} corpus paper(s) remain `not_run` or missing (`not_run != 0 findings`).",
            })

    stage1 = {
        "lineage_graph_present": bool(by_name.get("lineage_graph.json")),
        "citation_map_present": bool(by_name.get("citation_map.html")),
        "corpus_manifest_papers": manifest_papers,
        "extracted_records": ext_total,
        "not_run_records": not_run_n,
        "evidence_matrix_present": bool(by_name.get("evidence_matrix.csv")),
        "bib_audit_present": bool(by_name.get("bib_audit_report.json")),
    }
    return stage0, stage1, alerts


def _summarize_stage2(
    all_files: Sequence[pathlib.Path], root_dir: pathlib.Path
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Summarizes Stage-2 scientific-computing layout, raw-data immutability, and provenance sidecars."""
    alerts: list[dict[str, str]] = []
    raw_files = [
        fp for fp in all_files
        if len(fp.relative_to(root_dir).parts) >= 3
        and fp.relative_to(root_dir).parts[:2] == ("data", "raw")
    ]
    writable_raw = [
        str(fp.relative_to(root_dir))
        for fp in raw_files
        if (stat.S_IMODE(fp.stat().st_mode) & 0o222) != 0
    ]
    if writable_raw:
        alerts.append({
            "code": "WRITABLE_RAW_DATA_FILES",
            "severity": "WARNING",
            "target": "data/raw",
            "message": f"{len(writable_raw)} file(s) under `data/raw/` are writable (expected `0444` read-only).",
        })
    prov_files = [fp for fp in all_files if fp.name.endswith("_provenance.json")]
    stage2 = {
        "pyproject_present": (root_dir / "pyproject.toml").is_file(),
        "src_dir_present": (root_dir / "src").is_dir(),
        "tests_dir_present": (root_dir / "tests").is_dir(),
        "raw_data_file_count": len(raw_files),
        "writable_raw_data_count": len(writable_raw),
        "provenance_sidecar_count": len(prov_files),
    }
    return stage2, alerts


def _summarize_stage3_and_review(
    all_files: Sequence[pathlib.Path],
    by_name: Mapping[str, list[pathlib.Path]],
    root_dir: pathlib.Path,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    """Summarizes Stage-3 writing/figures and on-demand review-triage artifacts."""
    alerts: list[dict[str, str]] = []
    reg_files = by_name.get("metrics_registry.json", [])
    reg_rel = str(reg_files[0].relative_to(root_dir)) if reg_files else None
    genre = None
    metric_count = 0
    if reg_files:
        rdata = _safe_load_json(reg_files[0])
        if isinstance(rdata, Mapping):
            raw_g = str(rdata.get("paper_genre") or "prescriptive_method").strip()
            genre = raw_g if raw_g in ALLOWED_GENRES else "invalid"
            if isinstance(rdata.get("metrics"), list):
                metric_count = len(rdata["metrics"])
        if not by_name.get("metrics_macros.tex"):
            alerts.append({
                "code": "MISSING_COMPILED_METRICS_MACROS",
                "severity": "WARNING",
                "target": reg_rel or "metrics_registry.json",
                "message": "`metrics_registry.json` exists without `metrics_macros.tex`; run `compile_manuscript_metrics.py compile`.",
            })

    tex_files = [
        fp for fp in all_files
        if fp.suffix.lower() == ".tex" and fp.name not in {"metrics_macros.tex", "comparison_table.tex"}
    ]
    pdf_files = [fp for fp in all_files if fp.suffix.lower() == ".pdf"]
    blind_ready = bool(by_name.get("BLIND_REFEREE_PROMPT.md"))
    if tex_files and pdf_files and not blind_ready:
        alerts.append({
            "code": "MISSING_BLIND_PDF_PACK",
            "severity": "INFO",
            "target": str(tex_files[0].relative_to(root_dir)),
            "message": "Manuscript `.tex` and `.pdf` found without a staged `blind_pdf_pack`.",
        })
    stage3 = {
        "metrics_registry": reg_rel,
        "paper_genre": genre,
        "metric_count": metric_count,
        "metrics_macros_present": bool(by_name.get("metrics_macros.tex")),
        "tex_file_count": len(tex_files),
        "pdf_file_count": len(pdf_files),
        "blind_pdf_pack_ready": blind_ready,
    }

    ledger_files = [*by_name.get("triage_ledger.json", ()), *by_name.get("ledger.json", ())]
    round_idx = None
    soul_verified = None
    if ledger_files:
        ldata = _safe_load_json(ledger_files[0])
        soul = ldata.get("soul_anchor") if isinstance(ldata, Mapping) and isinstance(ldata.get("soul_anchor"), Mapping) else {}
        if isinstance(soul.get("round_index"), int) and not isinstance(soul.get("round_index"), bool):
            round_idx = soul["round_index"]
        if isinstance(soul.get("appendix_vs_abstract_verified"), bool):
            soul_verified = soul["appendix_vs_abstract_verified"]
    review = {
        "triage_ledger": str(ledger_files[0].relative_to(root_dir)) if ledger_files else None,
        "round_index": round_idx,
        "appendix_vs_abstract_verified": soul_verified,
    }
    return stage3, review, alerts


def _recommend_stage_and_commands(
    stage0: Mapping[str, Any],
    stage1: Mapping[str, Any],
    stage2: Mapping[str, Any],
    stage3: Mapping[str, Any],
    review: Mapping[str, Any],
) -> tuple[str, list[str]]:
    """Determines current lifecycle stage and top 1-3 deterministic next CLI actions."""
    cmds: list[str] = []
    if review["triage_ledger"]:
        detected = "STAGE_3_REVIEW_TRIAGE"
        cmds.append(f"audit_review_and_hedging.py summarize-ledger {review['triage_ledger']} --strict")
    elif stage3["metrics_registry"] or stage3["tex_file_count"] > 0:
        detected = "STAGE_3_WRITING_AND_VISUALS"
    elif stage2["src_dir_present"] or stage2["provenance_sidecar_count"] > 0 or stage2["raw_data_file_count"] > 0:
        detected = "STAGE_2_SCIENTIFIC_COMPUTING"
    elif stage1["lineage_graph_present"] or stage1["corpus_manifest_papers"] > 0 or stage1["evidence_matrix_present"]:
        detected = "STAGE_1_LITERATURE"
    elif stage0["ideas_spec"]:
        detected = "STAGE_0_IDEATION"
    else:
        detected = "STAGE_0_UNINITIALIZED"

    if stage0["ideas_spec"] and stage3["metrics_registry"]:
        cmds.append(
            f"compile_manuscript_metrics.py check-prereg {stage0['ideas_spec']} {stage3['metrics_registry']} --strict"
        )
    if stage3["metrics_registry"] and not stage3["metrics_macros_present"]:
        cmds.append(
            f"compile_manuscript_metrics.py compile {stage3['metrics_registry']} --tex-macros metrics_macros.tex --strict"
        )
    if stage3["tex_file_count"] > 0 and not stage3["blind_pdf_pack_ready"]:
        cmds.append("lint_manuscript_visuals.py . --stage-blind-pdf-pack ./blind_pdf_pack --strict")
    if stage1["not_run_records"] > 0:
        cmds.append("compile_evidence_matrix.py extractions.json --manifest corpus_manifest.json --out-dir ./matrix --strict")
    if stage2["src_dir_present"] and len(cmds) < 3:
        cmds.append("audit_scientific_python.py --strict src/")
    if stage0["ideas_spec"] and not stage0["murder_board_present"] and len(cmds) < 3:
        cmds.append(f"lint_research_ideas.py {stage0['ideas_spec']} --markdown-out murder_board.md --strict")
    if not cmds:
        cmds.append("lint_research_ideas.py --init-template ./ideation/ideas_spec.json")
    return detected, cmds[:3]


def inspect_workspace_status(
    root_dir: pathlib.Path, *, max_depth: int = 4
) -> dict[str, Any]:
    """Inspects a research workspace across Stages 0-3 without side effects.

    Args:
        root_dir: Workspace or scratch directory path to inspect.
        max_depth: Maximum directory traversal depth in `[1, 8]`.

    Returns:
        Prompt-injection-safe status dictionary containing detected stage,
        per-stage scalar summaries, gate alerts, and top 1-3 next CLI commands.

    Raises:
        FileNotFoundError: If `root_dir` does not exist or is not a directory.
        ValueError: If `max_depth` lies outside `[1, 8]`.
    """
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or not 1 <= max_depth <= 8:
        raise ValueError(f"max_depth must be an integer in [1, 8], got {max_depth!r}.")
    resolved = root_dir.expanduser().resolve()
    if not resolved.is_dir():
        raise FileNotFoundError(f"Workspace directory not found: {resolved}")

    all_files = _walk_bounded_files(resolved, max_depth)
    by_name: dict[str, list[pathlib.Path]] = {}
    for fp in all_files:
        by_name.setdefault(fp.name, []).append(fp)

    stage0, stage1, alerts_01 = _summarize_stage0_and_stage1(by_name, resolved)
    stage2, alerts_2 = _summarize_stage2(all_files, resolved)
    stage3, review, alerts_3 = _summarize_stage3_and_review(all_files, by_name, resolved)
    detected, next_cmds = _recommend_stage_and_commands(stage0, stage1, stage2, stage3, review)
    alerts = alerts_01 + alerts_2 + alerts_3
    has_err = any(a["severity"] == "ERROR" for a in alerts)
    return {
        "clean": not has_err,
        "detected_stage": detected,
        "stage_ordinal": STAGE_ORDER[detected],
        "stages": {
            "stage_0_ideation": stage0,
            "stage_1_literature": stage1,
            "stage_2_computing": stage2,
            "stage_3_writing": stage3,
            "review_triage": review,
        },
        "gate_alerts": alerts,
        "recommended_next_commands": next_cmds,
    }


def render_status_markdown(report: Mapping[str, Any]) -> str:
    """Formats `inspect_workspace_status` output into a concise Markdown status card."""
    st = report["stages"]
    lines = [
        f"# Scientific Research Lifecycle Status (`{report['detected_stage']}`)",
        "",
        "| Lifecycle Stage | Key Discovered Artifacts & Scalar Metrics |",
        "| :--- | :--- |",
        f"| **0. Ideation** | `ideas_spec`: `{st['stage_0_ideation']['ideas_spec']}` (`candidates={st['stage_0_ideation']['candidate_count']}`, `murder_board={st['stage_0_ideation']['murder_board_present']}`) |",
        f"| **1. Literature** | `lineage={st['stage_1_literature']['lineage_graph_present']}`, `manifest_papers={st['stage_1_literature']['corpus_manifest_papers']}`, `extracted={st['stage_1_literature']['extracted_records']}`, `not_run={st['stage_1_literature']['not_run_records']}`, `matrix={st['stage_1_literature']['evidence_matrix_present']}` |",
        f"| **2. Computing** | `src={st['stage_2_computing']['src_dir_present']}`, `raw_files={st['stage_2_computing']['raw_data_file_count']}` (`writable={st['stage_2_computing']['writable_raw_data_count']}`), `provenance_sidecars={st['stage_2_computing']['provenance_sidecar_count']}` |",
        f"| **3. Writing & Visuals** | `registry`: `{st['stage_3_writing']['metrics_registry']}` (`genre={st['stage_3_writing']['paper_genre']}`, `macros={st['stage_3_writing']['metrics_macros_present']}`), `tex={st['stage_3_writing']['tex_file_count']}`, `pdf={st['stage_3_writing']['pdf_file_count']}`, `blind_pack={st['stage_3_writing']['blind_pdf_pack_ready']}` |",
        f"| **AI Review Triage** | `ledger`: `{st['review_triage']['triage_ledger']}` (`round={st['review_triage']['round_index']}`, `soul_verified={st['review_triage']['appendix_vs_abstract_verified']}`) |",
        "",
        "## Recommended Next CLI Commands",
    ]
    for cmd in report["recommended_next_commands"]:
        lines.append(f"- `{cmd}`")
    if report["gate_alerts"]:
        lines.extend(["", "## Active Gate Alerts"])
        for al in report["gate_alerts"]:
            lines.append(f"- **[{al['severity']}] `{al['code']}`** (`{al['target']}`): {al['message']}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "workspace_dir",
        nargs="?",
        type=pathlib.Path,
        default=pathlib.Path("."),
        help="Target research workspace or scratch directory (default: current directory).",
    )
    parser.add_argument("--max-depth", type=int, default=4, help="Max directory scan depth in [1, 8].")
    parser.add_argument("--markdown", action="store_true", help="Render concise Markdown card instead of JSON.")
    parser.add_argument("--output", "-o", type=pathlib.Path, default=None, help="Optional output file path.")
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any ERROR-severity gate alert is active.")
    args = parser.parse_args(argv)

    try:
        report = inspect_workspace_status(args.workspace_dir, max_depth=args.max_depth)
    except (FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 2

    rendered = (
        render_status_markdown(report)
        if args.markdown
        else (json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if (args.strict and not report["clean"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
