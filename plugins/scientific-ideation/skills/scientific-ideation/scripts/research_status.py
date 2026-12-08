#!/usr/bin/env python3
r"""Read-only Stage 0 -> Stage 3 polymorphic research artifact & gate status inspector.

Discovers research lifecycle progress across a workspace or session directory by
filename, permission bits, and whitelisted scalar/count JSON fields only (never
echoing untrusted free-text prose or reviewer strings into command suggestions).
All paths in recommended CLI commands are POSIX shell-quoted via `shlex.quote`,
and Markdown displays sanitize control characters, pipes, and backticks.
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
import re
import shlex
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

_CID_PREFIX_RE = re.compile(
    r"^(arxiv|doi|openalex|oa|openreview|s2|pmid|pmcid|local)\s*:\s*(.+)$",
    re.IGNORECASE,
)


def _normalize_cid(raw: Any) -> str:
    """Normalizes canonical paper IDs for 1-to-1 manifest <-> extraction reconciliation."""
    if not isinstance(raw, str):
        return ""
    cleaned = raw.strip()
    if not cleaned:
        return ""
    m = _CID_PREFIX_RE.match(cleaned)
    if not m:
        return cleaned
    prefix = m.group(1).lower()
    if prefix == "oa":
        prefix = "openalex"
    rest = m.group(2).strip()
    if prefix in {"arxiv", "doi", "pmid", "pmcid", "s2"}:
        rest = rest.lower()
    return f"{prefix}:{rest}"


def _md_safe(val: Any) -> str:
    """Sanitizes path/scalar display tokens for safe single-line Markdown table embedding."""
    if val is None:
        return "None"
    txt = re.sub(r"[\x00-\x1f\x7f]+", " ", str(val))
    return txt.replace("|", "\\|").replace("`", "'")


def _fmt_cmd(script: str, args: Sequence[str]) -> tuple[str, dict[str, Any]]:
    """Formats one shell-quoted CLI string and its structured argv representation."""
    quoted = " ".join([script, *(shlex.quote(a) for a in args)])
    return quoted, {"script": script, "args": list(args)}


def _walk_bounded_files(
    root_dir: pathlib.Path, max_depth: int
) -> tuple[list[pathlib.Path], int, int]:
    """Collects regular non-symlink files up to `max_depth`, recording skipped/unreadable counts."""
    found: list[pathlib.Path] = []
    unreadable_count = 0
    depth_truncated_dirs = 0
    base_parts = len(root_dir.parts)

    def _on_err(_exc: OSError) -> None:
        nonlocal unreadable_count
        unreadable_count += 1

    for cur_root, dirnames, filenames in os.walk(root_dir, followlinks=False, onerror=_on_err):
        cur_p = pathlib.Path(cur_root)
        rel_depth = len(cur_p.parts) - base_parts
        next_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in SKIP_DIRS or (cur_p / d).is_symlink():
                continue
            if (rel_depth + 1) >= max_depth:
                depth_truncated_dirs += 1
                continue
            next_dirs.append(d)
        dirnames[:] = next_dirs
        for fname in sorted(filenames):
            if fname == ".DS_Store":
                continue
            fp = cur_p / fname
            try:
                if fp.is_file() and not fp.is_symlink():
                    found.append(fp)
            except OSError:
                unreadable_count += 1
    return found, unreadable_count, depth_truncated_dirs


def _safe_load_json(path: pathlib.Path) -> Any:
    """Loads small JSON metadata files (`<= 8 MiB`) safely, returning None on parse failure."""
    try:
        if path.stat().st_size > 8 * 1024 * 1024:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _reconcile_stage1_counts(
    manifest_file: pathlib.Path | None,
    ext_file: pathlib.Path | None,
    root_dir: pathlib.Path,
) -> tuple[int, int, int, list[dict[str, str]]]:
    """Computes ID-level manifest, extracted, and `not_run` counts without masking missing papers."""
    alerts: list[dict[str, str]] = []
    manifest_ids: set[str] = set()
    manifest_papers = 0
    if manifest_file is not None:
        mdata = _safe_load_json(manifest_file)
        if isinstance(mdata, Mapping) and isinstance(mdata.get("papers"), list):
            manifest_papers = len(mdata["papers"])
            for idx, item in enumerate(mdata["papers"]):
                cid = _normalize_cid(item.get("canonical_id")) if isinstance(item, Mapping) else ""
                manifest_ids.add(cid or f"__manifest_row_{idx}")

    ext_total = 0
    explicit_not_run_ids: set[str] = set()
    anon_not_run = 0
    completed_ids: set[str] = set()
    if ext_file is not None:
        edata = _safe_load_json(ext_file)
        rows = edata.get("rows") if isinstance(edata, Mapping) else edata
        if isinstance(rows, list):
            ext_total = len(rows)
            for r in rows:
                if not isinstance(r, Mapping):
                    anon_not_run += 1
                    continue
                cid = _normalize_cid(r.get("canonical_id"))
                is_nr = str(r.get("status") or "").strip().lower() == "not_run"
                if is_nr:
                    if cid:
                        explicit_not_run_ids.add(cid)
                    else:
                        anon_not_run += 1
                elif cid:
                    completed_ids.add(cid)

    if manifest_file is not None and ext_file is None and manifest_papers > 0:
        not_run_n = manifest_papers
    else:
        missing_from_ext = manifest_ids - (completed_ids | explicit_not_run_ids)
        not_run_n = len(explicit_not_run_ids) + anon_not_run + len(missing_from_ext)

    if not_run_n > 0:
        target_p = ext_file or manifest_file
        target_rel = str(target_p.relative_to(root_dir)) if target_p else "extractions.json"
        alerts.append({
            "code": "INCOMPLETE_NOT_RUN_EXTRACTIONS",
            "severity": "ERROR",
            "target": target_rel,
            "message": f"{not_run_n} corpus paper(s) remain `not_run` or unextracted (`not_run != 0 findings`).",
        })
    return manifest_papers, ext_total, not_run_n, alerts


def _summarize_stage0_and_stage1(
    all_files: Sequence[pathlib.Path],
    by_name: Mapping[str, list[pathlib.Path]],
    root_dir: pathlib.Path,
) -> tuple[dict[str, Any], dict[str, Any], set[pathlib.Path], list[dict[str, str]]]:
    """Summarizes Stage-0 ideation and Stage-1 literature artifacts using scalar counts only."""
    idea_files = [*by_name.get("ideas_spec.json", ()), *by_name.get("candidate_ideas.json", ())]
    cand_count = 0
    idea_rel = None
    if idea_files:
        idea_rel = str(idea_files[0].relative_to(root_dir))
        pdata = _safe_load_json(idea_files[0])
        if isinstance(pdata, Mapping) and isinstance(pdata.get("candidates"), list):
            cand_count = len(pdata["candidates"])

    mb_present = any(fp.name.lower().endswith("murder_board.md") for fp in all_files)
    stage0 = {
        "ideas_spec": idea_rel,
        "candidate_count": cand_count,
        "murder_board_present": mb_present,
    }

    manifest_files = by_name.get("corpus_manifest.json", [])
    ext_files = by_name.get("extractions.json", [])
    m_file = manifest_files[0] if manifest_files else None
    e_file = ext_files[0] if ext_files else None
    manifest_papers, ext_total, not_run_n, alerts = _reconcile_stage1_counts(
        m_file, e_file, root_dir
    )
    corpus_roots = {(mf.parent / "papers").resolve() for mf in manifest_files}
    stage1 = {
        "lineage_graph_present": bool(by_name.get("lineage_graph.json")),
        "citation_map_present": bool(by_name.get("citation_map.html")),
        "corpus_manifest": str(m_file.relative_to(root_dir)) if m_file else None,
        "extractions_path": str(e_file.relative_to(root_dir)) if e_file else None,
        "corpus_manifest_papers": manifest_papers,
        "extracted_records": ext_total,
        "not_run_records": not_run_n,
        "evidence_matrix_present": bool(by_name.get("evidence_matrix.csv")),
        "bib_audit_present": bool(by_name.get("bib_audit_report.json")),
    }
    return stage0, stage1, corpus_roots, alerts


def _summarize_stage2(
    all_files: Sequence[pathlib.Path], root_dir: pathlib.Path
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Summarizes Stage-2 scientific-computing layout, raw-data immutability, and provenance sidecars."""
    alerts: list[dict[str, str]] = []
    raw_files = [
        fp
        for fp in all_files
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
    pyproj = root_dir / "pyproject.toml"
    src_d = root_dir / "src"
    tests_d = root_dir / "tests"
    stage2 = {
        "pyproject_present": pyproj.is_file() and not pyproj.is_symlink(),
        "src_dir_present": src_d.is_dir() and not src_d.is_symlink(),
        "tests_dir_present": tests_d.is_dir() and not tests_d.is_symlink(),
        "raw_data_file_count": len(raw_files),
        "writable_raw_data_count": len(writable_raw),
        "provenance_sidecar_count": len(prov_files),
    }
    return stage2, alerts


def _is_unpacked_corpus_asset(
    fp: pathlib.Path, corpus_roots: set[pathlib.Path], root_dir: pathlib.Path
) -> bool:
    """Returns True when `fp` belongs to a Stage-1 unpacked literature corpus rather than a manuscript."""
    resolved_fp = fp.resolve()
    if any(resolved_fp.is_relative_to(cr) for cr in corpus_roots):
        return True
    cur = resolved_fp.parent
    while cur.is_relative_to(root_dir) and cur != root_dir:
        if (cur / "metadata.json").is_file():
            return True
        cur = cur.parent
    return (resolved_fp.parent / "metadata.json").is_file() and fp.name in {
        "fulltext.tex",
        "tables.tex",
        "paper.pdf",
    }


def _summarize_review_ledger(
    by_name: Mapping[str, list[pathlib.Path]], root_dir: pathlib.Path
) -> dict[str, Any]:
    """Discovers a verified AI-review triage ledger (ignoring unrelated `ledger.json` files)."""
    cand_ledgers = [*by_name.get("triage_ledger.json", ()), *by_name.get("ledger.json", ())]
    verified_ledger: pathlib.Path | None = None
    round_idx = None
    soul_verified = None
    for lf in cand_ledgers:
        ldata = _safe_load_json(lf)
        if isinstance(ldata, Mapping) and (
            isinstance(ldata.get("soul_anchor"), Mapping) or isinstance(ldata.get("comments"), list)
        ):
            verified_ledger = lf
            soul = ldata.get("soul_anchor") if isinstance(ldata.get("soul_anchor"), Mapping) else {}
            r_val = soul.get("round_index")
            if isinstance(r_val, int) and not isinstance(r_val, bool):
                round_idx = r_val
            if isinstance(soul.get("appendix_vs_abstract_verified"), bool):
                soul_verified = soul["appendix_vs_abstract_verified"]
            break
    return {
        "triage_ledger": str(verified_ledger.relative_to(root_dir)) if verified_ledger else None,
        "round_index": round_idx,
        "appendix_vs_abstract_verified": soul_verified,
    }


def _summarize_stage3_and_review(
    all_files: Sequence[pathlib.Path],
    by_name: Mapping[str, list[pathlib.Path]],
    corpus_roots: set[pathlib.Path],
    root_dir: pathlib.Path,
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, str]]]:
    """Summarizes Stage-3 writing/figures and verified review-triage artifacts."""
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
        fp
        for fp in all_files
        if fp.suffix.lower() == ".tex"
        and fp.name not in {"metrics_macros.tex", "comparison_table.tex"}
        and not _is_unpacked_corpus_asset(fp, corpus_roots, root_dir)
    ]
    pdf_files = [
        fp
        for fp in all_files
        if fp.suffix.lower() == ".pdf" and not _is_unpacked_corpus_asset(fp, corpus_roots, root_dir)
    ]
    blind_ready = any(
        any(sib.suffix.lower() == ".pdf" and not sib.is_symlink() for sib in prompt_fp.parent.iterdir())
        for prompt_fp in by_name.get("BLIND_REFEREE_PROMPT.md", [])
    )
    if tex_files and pdf_files and not blind_ready:
        alerts.append({
            "code": "MISSING_BLIND_PDF_PACK",
            "severity": "INFO",
            "target": str(tex_files[0].relative_to(root_dir)),
            "message": "Manuscript `.tex` and `.pdf` found without a staged `blind_pdf_pack` containing PDFs.",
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
    return stage3, _summarize_review_ledger(by_name, root_dir), alerts


def _recommend_stage_and_commands(
    stage0: Mapping[str, Any],
    stage1: Mapping[str, Any],
    stage2: Mapping[str, Any],
    stage3: Mapping[str, Any],
    review: Mapping[str, Any],
) -> tuple[str, list[str], list[dict[str, Any]]]:
    """Determines current lifecycle stage and top 1-3 shell-quoted next CLI actions."""
    cmds: list[str] = []
    actions: list[dict[str, Any]] = []

    def _add(script: str, args: Sequence[str]) -> None:
        cmd_s, act_d = _fmt_cmd(script, args)
        cmds.append(cmd_s)
        actions.append(act_d)

    if review["triage_ledger"]:
        detected = "STAGE_3_REVIEW_TRIAGE"
        _add("audit_review_and_hedging.py", ["summarize-ledger", review["triage_ledger"], "--strict"])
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
        _add(
            "compile_manuscript_metrics.py",
            ["check-prereg", stage0["ideas_spec"], stage3["metrics_registry"], "--strict"],
        )
    if stage3["metrics_registry"] and not stage3["metrics_macros_present"]:
        _add(
            "compile_manuscript_metrics.py",
            ["compile", stage3["metrics_registry"], "--tex-macros", "metrics_macros.tex", "--strict"],
        )
    if stage3["tex_file_count"] > 0 and not stage3["blind_pdf_pack_ready"]:
        _add("lint_manuscript_visuals.py", [".", "--stage-blind-pdf-pack", "../blind_pdf_pack", "--strict"])
    if stage1["not_run_records"] > 0:
        ext_p = stage1["extractions_path"] or (
            str(pathlib.Path(stage1["corpus_manifest"]).with_name("extractions.json"))
            if stage1["corpus_manifest"]
            else "extractions.json"
        )
        m_args = [ext_p]
        if stage1["corpus_manifest"]:
            m_args.extend(["--manifest", stage1["corpus_manifest"]])
        m_args.extend(["--out-dir", "./matrix", "--strict"])
        _add("compile_evidence_matrix.py", m_args)
    if stage2["src_dir_present"] and len(cmds) < 3:
        _add("audit_scientific_python.py", ["--strict", "src/"])
    if stage0["ideas_spec"] and not stage0["murder_board_present"] and len(cmds) < 3:
        _add("lint_research_ideas.py", [stage0["ideas_spec"], "--markdown-out", "murder_board.md", "--strict"])

    if not cmds:
        if detected == "STAGE_0_IDEATION":
            _add("scholarly_graph.py", ["lineage", "<seed_paper_id>", "--output", "./lineage/lineage_graph.json"])
        elif detected == "STAGE_1_LITERATURE":
            _add("scaffold_research_project.py", ["--name", "research_study", "--dest", "."])
        elif detected == "STAGE_3_WRITING_AND_VISUALS":
            _add("lint_manuscript_visuals.py", [".", "--strict"])
        else:
            _add("lint_research_ideas.py", ["--init-template", "./ideation/ideas_spec.json"])
    return detected, cmds[:3], actions[:3]


def inspect_workspace_status(
    root_dir: pathlib.Path, *, max_depth: int = 4
) -> dict[str, Any]:
    """Inspects a research workspace across Stages 0-3 without side effects.

    Args:
        root_dir: Workspace or scratch directory path to inspect.
        max_depth: Maximum directory traversal depth in `[1, 8]`.

    Returns:
        Prompt-injection-safe status dictionary containing detected stage,
        per-stage scalar summaries, gate alerts, and shell-quoted next CLI commands.

    Raises:
        FileNotFoundError: If `root_dir` does not exist or is not a directory.
        ValueError: If `max_depth` lies outside `[1, 8]`.
    """
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or not 1 <= max_depth <= 8:
        raise ValueError(f"max_depth must be an integer in [1, 8], got {max_depth!r}.")
    resolved = root_dir.expanduser().resolve()
    if not resolved.is_dir():
        raise FileNotFoundError(f"Workspace directory not found: {resolved}")

    all_files, unreadable_n, truncated_n = _walk_bounded_files(resolved, max_depth)
    by_name: dict[str, list[pathlib.Path]] = {}
    for fp in all_files:
        by_name.setdefault(fp.name, []).append(fp)

    stage0, stage1, corpus_roots, alerts_01 = _summarize_stage0_and_stage1(all_files, by_name, resolved)
    stage2, alerts_2 = _summarize_stage2(all_files, resolved)
    stage3, review, alerts_3 = _summarize_stage3_and_review(all_files, by_name, corpus_roots, resolved)
    detected, next_cmds, next_actions = _recommend_stage_and_commands(
        stage0, stage1, stage2, stage3, review
    )
    alerts = alerts_01 + alerts_2 + alerts_3
    if unreadable_n > 0:
        alerts.append({
            "code": "UNVERIFIED_UNREADABLE_PATHS",
            "severity": "WARNING",
            "target": ".",
            "message": f"{unreadable_n} path(s) could not be read due to filesystem permissions.",
        })
    has_err = any(a["severity"] == "ERROR" for a in alerts)
    return {
        "clean": not has_err,
        "detected_stage": detected,
        "stage_ordinal": STAGE_ORDER[detected],
        "scan_coverage": {
            "max_depth": max_depth,
            "unreadable_paths": unreadable_n,
            "depth_truncated_dirs": truncated_n,
        },
        "stages": {
            "stage_0_ideation": stage0,
            "stage_1_literature": stage1,
            "stage_2_computing": stage2,
            "stage_3_writing": stage3,
            "review_triage": review,
        },
        "gate_alerts": alerts,
        "recommended_next_commands": next_cmds,
        "recommended_next_actions": next_actions,
    }


def render_status_markdown(report: Mapping[str, Any]) -> str:
    """Formats `inspect_workspace_status` output into a sanitized Markdown status card."""
    st = report["stages"]
    s0 = st["stage_0_ideation"]
    s1 = st["stage_1_literature"]
    s2 = st["stage_2_computing"]
    s3 = st["stage_3_writing"]
    rv = st["review_triage"]
    lines = [
        f"# Scientific Research Lifecycle Status (`{_md_safe(report['detected_stage'])}`)",
        "",
        "| Lifecycle Stage | Key Discovered Artifacts & Scalar Metrics |",
        "| :--- | :--- |",
        f"| **0. Ideation** | `ideas_spec`: `{_md_safe(s0['ideas_spec'])}` (`candidates={s0['candidate_count']}`, `murder_board={s0['murder_board_present']}`) |",
        f"| **1. Literature** | `lineage={s1['lineage_graph_present']}`, `manifest_papers={s1['corpus_manifest_papers']}`, `extracted={s1['extracted_records']}`, `not_run={s1['not_run_records']}`, `matrix={s1['evidence_matrix_present']}` |",
        f"| **2. Computing** | `src={s2['src_dir_present']}`, `raw_files={s2['raw_data_file_count']}` (`writable={s2['writable_raw_data_count']}`), `provenance_sidecars={s2['provenance_sidecar_count']}` |",
        f"| **3. Writing & Visuals** | `registry`: `{_md_safe(s3['metrics_registry'])}` (`genre={_md_safe(s3['paper_genre'])}`, `macros={s3['metrics_macros_present']}`), `tex={s3['tex_file_count']}`, `pdf={s3['pdf_file_count']}`, `blind_pack={s3['blind_pdf_pack_ready']}` |",
        f"| **AI Review Triage** | `ledger`: `{_md_safe(rv['triage_ledger'])}` (`round={rv['round_index']}`, `soul_verified={rv['appendix_vs_abstract_verified']}`) |",
        "",
        "## Recommended Next CLI Commands",
    ]
    for cmd in report["recommended_next_commands"]:
        lines.append(f"- `{_md_safe(cmd)}`")
    if report["gate_alerts"]:
        lines.extend(["", "## Active Gate Alerts"])
        for al in report["gate_alerts"]:
            lines.append(
                f"- **[{_md_safe(al['severity'])}] `{_md_safe(al['code'])}`** (`{_md_safe(al['target'])}`): {_md_safe(al['message'])}"
            )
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
        else (json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 1 if (args.strict and not report["clean"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
