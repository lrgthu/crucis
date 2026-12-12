#!/usr/bin/env python3
r"""Read-only Stage 0 -> Stage 3 polymorphic research artifact & gate status inspector.

Discovers research lifecycle progress across a workspace or session directory by
filename, permission bits, and whitelisted scalar/count JSON fields only (never
echoing untrusted free-text prose or reviewer strings into command suggestions).
All paths in recommended CLI commands are POSIX shell-quoted via `shlex.quote`,
and fenced Markdown commands preserve the corresponding argv verbatim.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import hashlib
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
    return txt.replace("|", "\\|").replace("`", "&#96;")


def _fmt_cmd(script: str, args: Sequence[str]) -> tuple[str, dict[str, Any]]:
    """Formats one shell-quoted CLI string and its structured argv representation."""
    argv = [f"./{a}" if a.startswith("-") and "/" in a else a for a in args]
    return shlex.join([script, *argv]), {"script": script, "args": argv}


def _walk_bounded_files(
    root_dir: pathlib.Path, max_depth: int
) -> tuple[list[pathlib.Path], list[pathlib.Path], int, int]:
    """Collects regular non-symlink files up to `max_depth`, recording skipped/unreadable counts."""
    found: list[pathlib.Path] = []
    source_dirs: list[pathlib.Path] = []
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
            if d == "src":
                source_dirs.append(cur_p / d)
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
    return found, source_dirs, unreadable_count, depth_truncated_dirs


def _safe_load_json(path: pathlib.Path) -> Any:
    """Reads a bounded regular JSON file. Callers must flag unavailable evidence."""
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def _coverage_error(path: pathlib.Path, root_dir: pathlib.Path) -> dict[str, str]:
    """Reports an unreadable or malformed artifact without echoing its contents."""
    return {
        "code": "UNVERIFIABLE_JSON_ARTIFACT",
        "severity": "ERROR",
        "target": str(path.relative_to(root_dir)),
        "message": "Expected valid JSON with the required fields in a readable file of at most 8 MiB.",
    }


def _reconcile_stage1_counts(
    manifest_file: pathlib.Path | None,
    ext_file: pathlib.Path | None,
    root_dir: pathlib.Path,
) -> tuple[int, int, int, list[dict[str, str]]]:
    """Counts only unambiguous completed records in a single corpus."""
    alerts: list[dict[str, str]] = []
    manifest_ids: set[str] = set()
    if manifest_file is not None:
        data = _safe_load_json(manifest_file)
        papers = data.get("papers") if isinstance(data, Mapping) else None
        if isinstance(papers, list):
            manifest_ids = {
                _normalize_cid(paper.get("canonical_id")) for paper in papers if isinstance(paper, Mapping)
            } - {""}
        if not isinstance(papers, list) or not manifest_ids or len(manifest_ids) != len(papers):
            alerts.append(_coverage_error(manifest_file, root_dir))

    completed: set[str] = set()
    incomplete: set[str] = set()
    anonymous = 0
    if ext_file is not None:
        data = _safe_load_json(ext_file)
        rows = data.get("rows") if isinstance(data, Mapping) else data
        if not isinstance(rows, list) or not rows:
            alerts.append(_coverage_error(ext_file, root_dir))
            rows = []
        for row in rows:
            cid = _normalize_cid(row.get("canonical_id")) if isinstance(row, Mapping) else ""
            if not cid:
                anonymous += 1
                continue
            # A missing status is supported only for the legacy boolean contract.
            valid = row.get("status", "ok") in ("ok", "completed") and isinstance(row.get("included"), bool)
            if (manifest_file and cid not in manifest_ids) or cid in completed or not valid:
                incomplete.add(cid)
            else:
                completed.add(cid)
    completed -= incomplete
    not_run_n = len((manifest_ids - completed) | incomplete) + anonymous
    if not_run_n:
        target = ext_file or manifest_file
        alerts.append({
            "code": "INCOMPLETE_NOT_RUN_EXTRACTIONS",
            "severity": "ERROR",
            "target": str(target.relative_to(root_dir)) if target else "extractions.json",
            "message": f"{not_run_n} corpus record(s) missing, invalid, duplicated or unfinished.",
        })
    return len(manifest_ids), len(completed), not_run_n, alerts


def _nearest_corpus_file(
    target: pathlib.Path, choices: Sequence[pathlib.Path]
) -> pathlib.Path | None:
    """Finds one nearest file in the same directory tree, never guessing on ties."""
    distances: dict[pathlib.Path, int] = {}
    for choice in choices:
        a, b = target.parent, choice.parent
        if a.is_relative_to(b) or b.is_relative_to(a):
            distances[choice] = abs(len(a.parts) - len(b.parts))
        elif a.parent == b.parent and "corpus" in (a.name, b.name):
            distances[choice] = 2
    distance = min(distances.values(), default=None)
    nearest = [p for p, d in distances.items() if d == distance]
    return nearest[0] if len(nearest) == 1 else None


def _summarize_corpora(
    manifests: Sequence[pathlib.Path], extractions: Sequence[pathlib.Path], root_dir: pathlib.Path
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Pairs reciprocal nearest neighbors and reports all unpaired artifacts."""
    pairs: list[tuple[pathlib.Path | None, pathlib.Path | None]] = []
    unused = set(extractions)
    for manifest in manifests:
        ext = _nearest_corpus_file(manifest, extractions)
        if ext is not None and _nearest_corpus_file(ext, manifests) == manifest:
            unused.remove(ext)
            pairs.append((manifest, ext))
        else:
            pairs.append((manifest, None))
    pairs.extend((None, ext) for ext in sorted(unused))
    alerts: list[dict[str, str]] = []
    scopes: list[dict[str, Any]] = []
    for manifest, ext in pairs:
        n_papers, n_done, n_missing, findings = _reconcile_stage1_counts(manifest, ext, root_dir)
        if ext is not None and manifests and manifest is None:
            findings.append({
                "code": "UNPAIRED_EXTRACTIONS",
                "severity": "ERROR",
                "target": str(ext.relative_to(root_dir)),
                "message": "Cannot identify a unique nearby corpus manifest for these extractions.",
            })
        alerts.extend(findings)
        scopes.append({
            "corpus_manifest": str(manifest.relative_to(root_dir)) if manifest else None,
            "extractions_path": str(ext.relative_to(root_dir)) if ext else None,
            "corpus_manifest_papers": n_papers,
            "extracted_records": n_done,
            "not_run_records": n_missing,
            "clean": not findings,
        })
    # Preserve the original singular paths for consumers and recommended commands.
    focus = next((scope for scope in scopes if not scope["clean"]), scopes[0] if scopes else {})
    return {
        "corpora": scopes,
        "corpus_manifest": focus.get("corpus_manifest"),
        "extractions_path": focus.get("extractions_path"),
        "corpus_manifest_papers": sum(s["corpus_manifest_papers"] for s in scopes),
        "extracted_records": sum(s["extracted_records"] for s in scopes),
        "not_run_records": sum(s["not_run_records"] for s in scopes),
    }, alerts


def _summarize_stage0_and_stage1(
    all_files: Sequence[pathlib.Path],
    by_name: Mapping[str, list[pathlib.Path]],
    root_dir: pathlib.Path,
) -> tuple[dict[str, Any], dict[str, Any], set[pathlib.Path], list[dict[str, str]]]:
    """Summarizes Stage-0 ideation and Stage-1 literature artifacts using scalar counts only."""
    stage1, alerts = _summarize_corpora(
        by_name.get("corpus_manifest.json", []), by_name.get("extractions.json", []), root_dir
    )
    idea_files = [*by_name.get("ideas_spec.json", ()), *by_name.get("candidate_ideas.json", ())]
    cand_count = 0
    idea_rel = None
    if idea_files:
        idea_rel = str(idea_files[0].relative_to(root_dir))
        pdata = _safe_load_json(idea_files[0])
        if isinstance(pdata, Mapping) and isinstance(pdata.get("candidates"), list):
            cand_count = len(pdata["candidates"])
        else:
            alerts.append(_coverage_error(idea_files[0], root_dir))
    stage0 = {
        "ideas_spec": idea_rel,
        "candidate_count": cand_count,
        "murder_board_present": any(fp.name.lower().endswith("murder_board.md") for fp in all_files),
    }
    # An arbitrary project metadata.json must not hide manuscript files.
    corpus_roots = set()
    for path in by_name.get("metadata.json", []):
        meta = _safe_load_json(path)
        if isinstance(meta, Mapping) and _normalize_cid(meta.get("canonical_id")) and meta.get("provenance_tier"):
            corpus_roots.add(path.parent)
    stage1.update({
        "lineage_graph_present": any(fp.match("*lineage*.json") for fp in all_files),
        "citation_map_present": any(fp.match("*citation_map*.html") for fp in all_files),
        "evidence_matrix_present": bool(by_name.get("evidence_matrix.csv")),
        "bib_audit_present": bool(by_name.get("bib_audit_report.json")),
    })
    return stage0, stage1, corpus_roots, alerts


def _summarize_stage2(
    all_files: Sequence[pathlib.Path], root_dir: pathlib.Path, source_dirs: Sequence[pathlib.Path]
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
    projects = {root_dir} | {fp.parent for fp in all_files if fp.name == "pyproject.toml"}
    projects.update(directory.parent for directory in source_dirs)
    stage2 = {
        "pyproject_present": any(fp.name == "pyproject.toml" for fp in all_files),
        "src_dir_present": bool(source_dirs),
        "src_dir": str(source_dirs[0].relative_to(root_dir)) if source_dirs else None,
        "tests_dir_present": any((p / "tests").is_dir() and not (p / "tests").is_symlink() for p in projects),
        "raw_data_file_count": len(raw_files),
        "writable_raw_data_count": len(writable_raw),
        "provenance_sidecar_count": len(prov_files),
    }
    return stage2, alerts


def _summarize_review_ledger(
    by_name: Mapping[str, list[pathlib.Path]], root_dir: pathlib.Path
) -> dict[str, Any]:
    """Discovers the latest structured review ledger without echoing free text."""
    review: dict[str, Any] = {
        "triage_ledger": None, "round_index": None, "appendix_vs_abstract_verified": None,
    }
    for name, paths in by_name.items():
        if not (name.endswith(".json") and "ledger" in name):
            continue
        for path in paths:
            data = _safe_load_json(path)
            if not isinstance(data, Mapping):
                continue
            soul, comments = data.get("soul_anchor"), data.get("comments")
            if not isinstance(soul, Mapping) or not soul or not isinstance(comments, list) or not comments:
                continue
            if not all(isinstance(c, Mapping) and c for c in comments):
                continue
            round_idx = soul.get("round_index", soul.get("review_round", 1))
            if isinstance(round_idx, bool) or not isinstance(round_idx, int) or round_idx < 1:
                continue
            if round_idx > (review["round_index"] or 0):
                verified = soul.get("appendix_vs_abstract_verified")
                review.update({
                    "triage_ledger": str(path.relative_to(root_dir)),
                    "round_index": round_idx,
                    "appendix_vs_abstract_verified": verified if isinstance(verified, bool) else None,
                })
    return review


def _pdf_digest(path: pathlib.Path) -> str:
    """Checks pack hashes without holding large PDFs in memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _blind_pack_ready(pack: pathlib.Path) -> bool:
    """Recognizes an isolated sibling prompt and PDF set, checking any recorded hashes."""
    try:
        if pack.is_symlink() or not pack.is_dir():
            return False
        markers = (".git", "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".claude", ".codex", ".cursorrules")
        stops = {pathlib.Path.home().resolve()}
        if os.environ.get("TMPDIR"):
            stops.add(pathlib.Path(os.environ["TMPDIR"]).resolve())
        for ancestor in (pack, *pack.parents):
            if ancestor in stops or ancestor.parent == ancestor:
                break
            if any((ancestor / marker).exists() for marker in markers):
                return False
        entries = list(pack.iterdir())
        if any(p.is_symlink() or not p.is_file() for p in entries):
            return False
        prompt = pack / "BLIND_REFEREE_PROMPT.md"
        pdfs = {p.name for p in entries if p.suffix.lower() == ".pdf"}
        if not pdfs or len(pdfs) + 1 != len(entries) or not prompt.is_file() or prompt.stat().st_size > 8 * 1024 * 1024:
            return False
        text = prompt.read_text(encoding="utf-8")
        declared = re.findall(r"<!--\s*srs_staged_pdfs:\s*(.*?)\s*-->", text)
        hashes = re.findall(r"<!--\s*srs_pdf_sha256:\s*(.*?)\s*-->", text)
        if "srs_staged_pdfs" in text or "srs_pdf_sha256" in text:
            if len(declared) != 1 or len(hashes) != int("srs_pdf_sha256" in text):
                return False
            names = json.loads(declared[0])
            if not isinstance(names, list) or sorted(names) != sorted(pdfs):
                return False
            if hashes and json.loads(hashes[0]) != {n: _pdf_digest(pack / n) for n in pdfs}:
                return False
        return bool(text.strip())
    except (OSError, ValueError, TypeError, RecursionError):
        return False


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
        else:
            alerts.append(_coverage_error(reg_files[0], root_dir))
        if not by_name.get("metrics_macros.tex"):
            alerts.append({
                "code": "MISSING_COMPILED_METRICS_MACROS",
                "severity": "WARNING",
                "target": reg_rel or "metrics_registry.json",
                "message": "`metrics_registry.json` exists without `metrics_macros.tex`; run `compile_manuscript_metrics.py compile`.",
            })

    manuscript_files = [fp for fp in all_files if corpus_roots.isdisjoint(fp.parents)]
    tex_files = [
        fp
        for fp in manuscript_files
        if fp.suffix.lower() == ".tex"
        and fp.name not in {"metrics_macros.tex", "comparison_table.tex"}
    ]
    pdf_files = [fp for fp in manuscript_files if fp.suffix.lower() == ".pdf"]
    pack = root_dir.parent / f"{root_dir.name}_blind_pdf_pack"
    blind_ready = _blind_pack_ready(pack)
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
        "blind_pdf_pack_path": f"../{pack.name}",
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
    elif any(stage1[k] for k in ("lineage_graph_present", "citation_map_present", "corpora", "evidence_matrix_present")):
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
        _add("lint_manuscript_visuals.py", [".", "--stage-blind-pdf-pack", stage3["blind_pdf_pack_path"], "--strict"])
    if any(not scope["clean"] for scope in stage1["corpora"]):
        ext_p = stage1["extractions_path"] or (
            str(pathlib.Path(stage1["corpus_manifest"]).with_name("extractions.json"))
            if stage1["corpus_manifest"]
            else "extractions.json"
        )
        m_args = [ext_p]
        if stage1["corpus_manifest"]:
            m_args.extend(["--manifest", stage1["corpus_manifest"]])
        m_args.extend(["--out-dir", str(pathlib.Path(ext_p).with_name("matrix")), "--strict"])
        _add("compile_evidence_matrix.py", m_args)
    if stage2["src_dir_present"] and len(cmds) < 3:
        _add("audit_scientific_python.py", ["--strict", stage2["src_dir"]])
    if stage0["ideas_spec"] and not stage0["murder_board_present"] and len(cmds) < 3:
        _add("lint_research_ideas.py", [stage0["ideas_spec"], "--markdown-out", "murder_board.md", "--strict"])

    if not cmds:
        if detected == "STAGE_0_IDEATION":
            _add("scholarly_graph.py", ["lineage", "--seeds", "<seed_paper_id>", "--output", "./lineage/lineage_graph.json"])
        elif detected == "STAGE_1_LITERATURE":
            _add("scaffold_research_project.py", [".", "--name", "research_study"])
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

    all_files, source_dirs, unreadable_n, truncated_n = _walk_bounded_files(resolved, max_depth)
    by_name: dict[str, list[pathlib.Path]] = {}
    for fp in all_files:
        by_name.setdefault(fp.name, []).append(fp)

    stage0, stage1, corpus_roots, alerts_01 = _summarize_stage0_and_stage1(all_files, by_name, resolved)
    stage2, alerts_2 = _summarize_stage2(all_files, resolved, source_dirs)
    stage3, review, alerts_3 = _summarize_stage3_and_review(all_files, by_name, corpus_roots, resolved)
    detected, next_cmds, next_actions = _recommend_stage_and_commands(
        stage0, stage1, stage2, stage3, review
    )
    alerts = alerts_01 + alerts_2 + alerts_3
    if unreadable_n > 0:
        alerts.append({
            "code": "UNVERIFIED_UNREADABLE_PATHS",
            "severity": "ERROR",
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
        # A code fence preserves existing POSIX quoting, including embedded
        # backticks. Keep control characters out of copyable shell commands.
        if re.search(r"[\x00-\x1f\x7f]", cmd):
            lines.append("Path contains a control character. Use the JSON `recommended_next_actions` argv.")
        else:
            lines.extend(["", "```sh", cmd, "```"])
    if report["gate_alerts"]:
        lines.extend(["", "## Active Gate Alerts"])
        for al in report["gate_alerts"]:
            lines.append(
                f"- **[{_md_safe(al['severity'])}] `{_md_safe(al['code'])}`** (`{_md_safe(al['target'])}`): {_md_safe(al['message'])}"
            )
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    """Builds the workspace status parser."""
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)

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
