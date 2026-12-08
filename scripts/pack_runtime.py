#!/usr/bin/env python3
r"""Deterministic allowlist runtime packager for scientific-research-skills.

Builds byte-reproducible directory bundles and `.zip` archives for:
- `antigravity`: Full 5-plugin suite (`plugins/*`) + `rules/GLOBAL_RESEARCH_ROUTER.md`
- `claude`: `.claude-plugin/marketplace.json` + `.claude-plugin/agents/*.md` + `plugins/*` + `docs/`
- `codex`: `.codex-plugin/marketplace.json` + flat `skills/*` + `agents/*.md` + `docs/`
- `openai`: Flat `skills/*` (with `SKILL.md`, `agents/openai.yaml`, `assets/icon.svg`, `scripts/`, `references/`, `resources/`)

Enforces strict allowlist hygiene (excludes `tests/`, `.github/`, caches, and
`test_scenarios.yaml`), rejects symlinks, refuses to clobber non-empty output
directories, and verifies that every relative Markdown link inside a built
bundle resolves inside that bundle.
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Sequence
from typing import Any

VALID_TARGETS: tuple[str, ...] = ("antigravity", "claude", "codex", "openai")
FIXED_ZIP_DT: tuple[int, int, int, int, int, int] = (2026, 1, 1, 0, 0, 0)
PLUGINS: tuple[str, ...] = (
    "scientific-ideation",
    "research-literature",
    "scientific-computing",
    "scientific-writing",
    "llm-review-triage",
)
TEXT_SUFFIXES = frozenset({".md", ".py", ".json", ".yaml", ".yml", ".svg", ".txt", ".sh"})
ALLOWED_SKILL_SUBDIRS = frozenset({"agents", "assets", "references", "resources", "scripts"})
ALLOWED_SKILL_EXTENSIONS = frozenset({".md", ".py", ".json", ".yaml", ".svg"})
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)")
EXTERNAL_SCHEMES: tuple[str, ...] = (
    "http://",
    "https://",
    "mailto:",
    "file://",
    "sidecar://",
    "conversation://",
    "customization://",
)


def _copy_allowlisted_file(src: pathlib.Path, dst: pathlib.Path) -> None:
    """Copies one verified regular non-symlink file into `dst` with normalized UTF-8 newlines."""
    if src.is_symlink():
        raise ValueError(f"Symlinks are forbidden in runtime packages: {src}")
    if not src.is_file():
        raise FileNotFoundError(f"Missing allowlisted runtime file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in TEXT_SUFFIXES or src.name == "LICENSE":
        normalized = src.read_text(encoding="utf-8").replace("\r\n", "\n")
        dst.write_text(normalized, encoding="utf-8")
    else:
        shutil.copy2(src, dst)


def _stage_skill_tree(skill_src: pathlib.Path, skill_dst: pathlib.Path) -> None:
    """Copies allowlisted runtime files of one skill (excluding `test_scenarios.yaml` and caches)."""
    if skill_src.is_symlink():
        raise ValueError(f"Symlinked skill directory forbidden: {skill_src}")
    _copy_allowlisted_file(skill_src / "SKILL.md", skill_dst / "SKILL.md")
    for sub_name in sorted(ALLOWED_SKILL_SUBDIRS):
        sub_dir = skill_src / sub_name
        if not sub_dir.exists():
            continue
        if sub_dir.is_symlink():
            raise ValueError(f"Symlinked skill subdirectory forbidden: {sub_dir}")
        for item in sorted(sub_dir.rglob("*")):
            if "__pycache__" in item.parts or item.name == ".DS_Store":
                continue
            if item.is_symlink():
                raise ValueError(f"Symlinked runtime asset forbidden: {item}")
            if item.is_file() and item.suffix.lower() in ALLOWED_SKILL_EXTENSIONS:
                rel = item.relative_to(skill_src)
                _copy_allowlisted_file(item, skill_dst / rel)


def _stage_plugin_tree(plugin_src: pathlib.Path, plugin_dst: pathlib.Path) -> None:
    """Copies one complete plugin's runtime files (`plugin.json`, `README`, `assets`, `rules`, `agents`, `skills`)."""
    for top_name in ("plugin.json", "README.md"):
        _copy_allowlisted_file(plugin_src / top_name, plugin_dst / top_name)
    for opt_dir, exts in (("assets", {".svg"}), ("rules", {".md"}), ("agents", {".md"})):
        src_d = plugin_src / opt_dir
        if not src_d.exists():
            continue
        if src_d.is_symlink():
            raise ValueError(f"Symlinked plugin subdirectory forbidden: {src_d}")
        for fp in sorted(src_d.iterdir()):
            if fp.name == ".DS_Store":
                continue
            if fp.is_symlink():
                raise ValueError(f"Symlinked file forbidden: {fp}")
            if fp.is_file() and fp.suffix.lower() in exts:
                _copy_allowlisted_file(fp, plugin_dst / opt_dir / fp.name)
    skills_root = plugin_src / "skills"
    for sdir in sorted(skills_root.iterdir()):
        if sdir.is_dir():
            _stage_skill_tree(sdir, plugin_dst / "skills" / sdir.name)


def _stage_target_tree(repo_root: pathlib.Path, target: str, bundle_dir: pathlib.Path) -> None:
    """Populates `bundle_dir` according to `target`'s exact runtime layout."""
    _copy_allowlisted_file(repo_root / "LICENSE", bundle_dir / "LICENSE")
    if target == "antigravity":
        _copy_allowlisted_file(
            repo_root / "rules/GLOBAL_RESEARCH_ROUTER.md",
            bundle_dir / "rules/GLOBAL_RESEARCH_ROUTER.md",
        )
        for pname in PLUGINS:
            _stage_plugin_tree(repo_root / "plugins" / pname, bundle_dir / "plugins" / pname)
        return

    if target == "claude":
        _copy_allowlisted_file(
            repo_root / ".claude-plugin/marketplace.json",
            bundle_dir / ".claude-plugin/marketplace.json",
        )
        c_agents = repo_root / ".claude-plugin/agents"
        if c_agents.is_dir():
            for af in sorted(c_agents.glob("*.md")):
                _copy_allowlisted_file(af, bundle_dir / ".claude-plugin/agents" / af.name)
        for doc_name in ("harnesses.md", "claude.md", "codex.md"):
            doc_p = repo_root / "docs" / doc_name
            if doc_p.is_file():
                _copy_allowlisted_file(doc_p, bundle_dir / "docs" / doc_name)
        for pname in PLUGINS:
            _stage_plugin_tree(repo_root / "plugins" / pname, bundle_dir / "plugins" / pname)
        return

    for pname in PLUGINS:
        p_src = repo_root / "plugins" / pname
        for sdir in sorted((p_src / "skills").iterdir()):
            if sdir.is_dir():
                _stage_skill_tree(sdir, bundle_dir / "skills" / sdir.name)
        if target == "codex" and (p_src / "agents").is_dir():
            for af in sorted((p_src / "agents").glob("*.md")):
                _copy_allowlisted_file(af, bundle_dir / "agents" / af.name)

    if target == "codex":
        codex_mp = repo_root / ".codex-plugin/marketplace.json"
        if codex_mp.is_file():
            _copy_allowlisted_file(codex_mp, bundle_dir / ".codex-plugin/marketplace.json")
        for doc_name in ("harnesses.md", "claude.md", "codex.md"):
            doc_p = repo_root / "docs" / doc_name
            if doc_p.is_file():
                _copy_allowlisted_file(doc_p, bundle_dir / "docs" / doc_name)


def _verify_internal_markdown_links(bundle_dir: pathlib.Path, target: str) -> None:
    """Verifies every relative Markdown link inside `bundle_dir` stays confined and resolves."""
    resolved_root = bundle_dir.resolve()
    for md_file in sorted(resolved_root.rglob("*.md")):
        txt = md_file.read_text(encoding="utf-8")
        for match in MD_LINK_RE.finditer(txt):
            raw_link = match.group(1).strip()
            if not raw_link or raw_link.startswith(EXTERNAL_SCHEMES):
                continue
            target_p = (md_file.parent / raw_link).resolve()
            if not target_p.is_relative_to(resolved_root):
                raise ValueError(
                    f"[{target}] Link escapes bundle root in {md_file.relative_to(resolved_root)}: {raw_link}"
                )
            if not target_p.exists():
                raise ValueError(
                    f"[{target}] Broken link in {md_file.relative_to(resolved_root)}: {raw_link}"
                )


def _write_deterministic_zip(bundle_dir: pathlib.Path, zip_path: pathlib.Path) -> tuple[int, str]:
    """Packs `bundle_dir` into a byte-reproducible `.zip` and returns `(file_count, sha256)`."""
    files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in files:
            rel_posix = fp.relative_to(bundle_dir).as_posix()
            info = zipfile.ZipInfo(filename=rel_posix, date_time=FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            is_exec = fp.suffix.lower() in {".py", ".sh"} and "scripts" in fp.parts
            info.external_attr = (0o100755 if is_exec else 0o100644) << 16
            zf.writestr(info, fp.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    return len(files), digest


def build_runtime_packages(
    repo_root: pathlib.Path,
    output_dir: pathlib.Path,
    *,
    targets: Sequence[str] = VALID_TARGETS,
) -> dict[str, Any]:
    """Builds and verifies deterministic runtime directories and `.zip` bundles.

    Args:
        repo_root: Repository root containing `plugins/`, `rules/`, and `LICENSE`.
        output_dir: Destination directory (must not exist or must be empty).
        targets: Sequence of target names from `VALID_TARGETS`.

    Returns:
        Summary dictionary mapping each built target to file count, zip path, and SHA-256.

    Raises:
        FileExistsError: If `output_dir` already exists and is non-empty.
        ValueError: If `targets` contains an unknown target, a symlink is encountered,
            or any packaged Markdown link is broken/external.
    """
    if not targets:
        raise ValueError("At least one packaging target must be specified.")
    unknown = [t for t in targets if t not in VALID_TARGETS]
    if unknown:
        raise ValueError(f"Unsupported runtime target(s): {unknown}; allowed: {VALID_TARGETS}")

    resolved_repo = repo_root.expanduser().resolve()
    resolved_out = output_dir.expanduser().resolve()
    if resolved_out.exists() and any(resolved_out.iterdir()):
        raise FileExistsError(f"Refusing to clobber non-empty output directory: {resolved_out}")
    resolved_out.mkdir(parents=True, exist_ok=True)

    built: dict[str, dict[str, Any]] = {}
    for target in targets:
        bundle_dir = resolved_out / target
        zip_path = resolved_out / f"scientific-research-skills-{target}.zip"
        _stage_target_tree(resolved_repo, target, bundle_dir)
        _verify_internal_markdown_links(bundle_dir, target)
        n_files, sha256 = _write_deterministic_zip(bundle_dir, zip_path)
        built[target] = {
            "bundle_dir": str(bundle_dir),
            "zip_path": str(zip_path),
            "file_count": n_files,
            "sha256": sha256,
        }
    return {"clean": True, "targets": built}


def check_runtime_packages(
    repo_root: pathlib.Path, *, targets: Sequence[str] = VALID_TARGETS
) -> dict[str, Any]:
    """Builds all requested targets in a temporary scratch directory to verify determinism."""
    with tempfile.TemporaryDirectory(prefix="srs_pack_check_") as tmp_a, tempfile.TemporaryDirectory(
        prefix="srs_pack_check_b_"
    ) as tmp_b:
        rep_a = build_runtime_packages(repo_root, pathlib.Path(tmp_a) / "dist", targets=targets)
        rep_b = build_runtime_packages(repo_root, pathlib.Path(tmp_b) / "dist", targets=targets)
        summary: dict[str, dict[str, Any]] = {}
        for target in targets:
            sha_a = rep_a["targets"][target]["sha256"]
            sha_b = rep_b["targets"][target]["sha256"]
            if sha_a != sha_b:
                raise ValueError(f"Non-deterministic ZIP build for {target}: {sha_a} != {sha_b}")
            summary[target] = {
                "file_count": rep_a["targets"][target]["file_count"],
                "sha256": sha_a,
                "deterministic": True,
            }
        return {"clean": True, "targets": summary}


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    default_repo = pathlib.Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        "-t",
        default="all",
        choices=(*VALID_TARGETS, "all"),
        help="Runtime distribution target to build (default: all).",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=pathlib.Path,
        default=None,
        help="Destination directory for built runtime bundles (required unless --check-only).",
    )
    parser.add_argument(
        "--repo-root",
        type=pathlib.Path,
        default=default_repo,
        help="Repository root directory.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Verify allowlist integrity, relative Markdown links, and deterministic ZIP hashes in temp storage.",
    )
    args = parser.parse_args(argv)

    targets = VALID_TARGETS if args.target == "all" else (args.target,)
    try:
        if args.check_only:
            report = check_runtime_packages(args.repo_root, targets=targets)
        else:
            if args.output is None:
                sys.stderr.write("Provide `--output <dir>` or pass `--check-only`.\n")
                return 2
            report = build_runtime_packages(args.repo_root, args.output, targets=targets)
    except (FileExistsError, FileNotFoundError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
