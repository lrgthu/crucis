#!/usr/bin/env python3
r"""Deterministic allowlist runtime packager for Crucis (https://github.com/lrgthu/crucis).

Builds byte-reproducible directory bundles and `.zip` archives for:
- `antigravity`: Full 5-plugin suite (`plugins/*`, native subagent frontmatter) + `rules/GLOBAL_RESEARCH_ROUTER.md`
- `claude`: `.claude-plugin/marketplace.json` + `.claude-plugin/agents/*.md` + `plugins/*` + `docs/`
- `codex`: Layout-rewritten `.codex-plugin/marketplace.json` + flat `skills/*` + `agents/*.md` + `docs/`
- `openai`: Flat `skills/*` (`SKILL.md`, `agents/openai.yaml`, `assets/icon.svg`, `scripts/`, `references/`, `resources/`)

Enforces strict allowlist hygiene (excludes `tests/`, `.github/`, caches, and
`test_scenarios.yaml`), rejects symlinks along every ancestor segment, normalizes
bundle-relative file modes (`0755` only inside bundle `scripts/`), verifies JSON/YAML
manifest paths, and validates code-fence-stripped Markdown links, images, and `#anchors`.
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
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Sequence
from typing import Any

RELEASE_VERSION = "1.0.0"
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
FENCED_CODE_RE = re.compile(r"(?ms)^([ \t]*)(`{3,}|~{3,})[^\n]*\n.*?\n\1\2[ \t]*$")
INLINE_CODE_RE = re.compile(r"(`+)([^`]*?)\1")
MD_INLINE_TARGET_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
MD_REF_DEF_RE = re.compile(r"(?m)^\s*\[[^\]]+\]:\s*(\S+)")
MD_HEADING_RE = re.compile(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$")
OPENAI_ICON_RE = re.compile(r'(?m)^\s*icon_(?:small|large)\s*:\s*["\']?([^"\'\n#]+)["\']?\s*$')
EXTERNAL_SCHEMES: tuple[str, ...] = (
    "http://",
    "https://",
    "mailto:",
    "file://",
    "sidecar://",
    "conversation://",
    "customization://",
    "data:",
)
ANTIGRAVITY_AGENT_TOOLS: dict[str, str] = {
    "crucis-blind-referee": "[read_file]",
    "crucis-evidence-extractor": "[read_file]",
    "crucis-synthesizer": "[read_file, write_file, invoke_subagent, send_message, manage_subagents]",
}


def _assert_confined_non_symlink(src: pathlib.Path, repo_root: pathlib.Path) -> None:
    """Rejects symlinks on `src` or any ancestor up to `repo_root` and checks confinement."""
    if repo_root.is_symlink():
        raise ValueError(f"Repository root cannot be a symlink: {repo_root}")
    resolved_repo = repo_root.resolve()
    cur = src
    while True:
        if cur.is_symlink():
            raise ValueError(f"Symlinks are forbidden in runtime packages: {cur}")
        if cur == repo_root or cur == cur.parent:
            break
        cur = cur.parent
    resolved_src = src.resolve()
    if not resolved_src.is_relative_to(resolved_repo):
        raise ValueError(f"Source path escapes repository root: {src}")


def _copy_allowlisted_file(src: pathlib.Path, dst: pathlib.Path, repo_root: pathlib.Path) -> None:
    """Copies one verified regular non-symlink file into `dst` with normalized UTF-8 newlines."""
    _assert_confined_non_symlink(src, repo_root)
    if not src.is_file():
        raise FileNotFoundError(f"Missing allowlisted runtime file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in TEXT_SUFFIXES or src.name == "LICENSE":
        normalized = src.read_text(encoding="utf-8").replace("\r\n", "\n")
        dst.write_text(normalized, encoding="utf-8")
    else:
        shutil.copy2(src, dst)


def rewrite_antigravity_agent_markdown(raw_md: str, agent_stem: str) -> str:
    """Converts unified subagent YAML frontmatter to Antigravity's native subagent schema."""
    fm_match = re.match(r"^---\n(.*?)\n---\n", raw_md.replace("\r\n", "\n"), flags=re.DOTALL)
    if not fm_match:
        raise ValueError(f"Subagent file missing YAML frontmatter: {agent_stem}")
    fm_text = fm_match.group(1)
    body = raw_md.replace("\r\n", "\n")[fm_match.end() :]
    name_m = re.search(r"(?m)^name:\s*(.+)$", fm_text)
    desc_m = re.search(r"(?m)^description:\s*(.+)$", fm_text)
    if not name_m or not desc_m:
        raise ValueError(f"Subagent frontmatter missing name or description: {agent_stem}")
    name_val = name_m.group(1).strip()
    desc_val = desc_m.group(1).strip()
    tools_val = ANTIGRAVITY_AGENT_TOOLS.get(name_val, "[read_file]")
    new_fm = (
        f"---\n"
        f"name: {name_val}\n"
        f"description: {desc_val}\n"
        f"subagent: true\n"
        f"mainAgent: false\n"
        f"tools: {tools_val}\n"
        f"---\n"
    )
    return new_fm + body


def _stage_skill_tree(
    skill_src: pathlib.Path, skill_dst: pathlib.Path, repo_root: pathlib.Path
) -> None:
    """Copies allowlisted runtime files of one skill and enforces required skill metadata."""
    _assert_confined_non_symlink(skill_src, repo_root)
    for req_rel in ("SKILL.md", "agents/openai.yaml", "assets/icon.svg"):
        req_p = skill_src / req_rel
        if not req_p.is_file():
            raise FileNotFoundError(f"Skill missing required runtime file {req_rel}: {skill_src}")
    _copy_allowlisted_file(skill_src / "SKILL.md", skill_dst / "SKILL.md", repo_root)
    for sub_name in sorted(ALLOWED_SKILL_SUBDIRS):
        sub_dir = skill_src / sub_name
        if not sub_dir.exists():
            continue
        _assert_confined_non_symlink(sub_dir, repo_root)
        for item in sorted(sub_dir.rglob("*")):
            if "__pycache__" in item.parts or item.name in {".DS_Store", "test_scenarios.yaml"}:
                continue
            _assert_confined_non_symlink(item, repo_root)
            if item.is_file() and item.suffix.lower() in ALLOWED_SKILL_EXTENSIONS:
                rel = item.relative_to(skill_src)
                _copy_allowlisted_file(item, skill_dst / rel, repo_root)


def _stage_plugin_tree(
    plugin_src: pathlib.Path,
    plugin_dst: pathlib.Path,
    repo_root: pathlib.Path,
    *,
    antigravity_agents: bool,
) -> None:
    """Copies one complete plugin's runtime files (`plugin.json`, `README`, `assets`, `rules`, `agents`, `skills`)."""
    _assert_confined_non_symlink(plugin_src, repo_root)
    for top_name in ("plugin.json", "README.md"):
        _copy_allowlisted_file(plugin_src / top_name, plugin_dst / top_name, repo_root)
    for opt_dir, exts in (("assets", {".svg"}), ("rules", {".md"}), ("agents", {".md"})):
        src_d = plugin_src / opt_dir
        if not src_d.exists():
            continue
        _assert_confined_non_symlink(src_d, repo_root)
        for fp in sorted(src_d.iterdir()):
            if fp.name == ".DS_Store":
                continue
            _assert_confined_non_symlink(fp, repo_root)
            if fp.is_file() and fp.suffix.lower() in exts:
                dst_fp = plugin_dst / opt_dir / fp.name
                _copy_allowlisted_file(fp, dst_fp, repo_root)
                if opt_dir == "agents" and antigravity_agents:
                    converted = rewrite_antigravity_agent_markdown(
                        dst_fp.read_text(encoding="utf-8"), fp.stem
                    )
                    dst_fp.write_text(converted, encoding="utf-8")
    skills_root = plugin_src / "skills"
    _assert_confined_non_symlink(skills_root, repo_root)
    for sdir in sorted(skills_root.iterdir()):
        _assert_confined_non_symlink(sdir, repo_root)
        if sdir.is_dir():
            _stage_skill_tree(sdir, plugin_dst / "skills" / sdir.name, repo_root)


def _stage_codex_marketplace(repo_root: pathlib.Path, bundle_dir: pathlib.Path) -> None:
    """Stages `.codex-plugin/marketplace.json` rewritten to match the flat `codex` bundle layout."""
    codex_mp = repo_root / ".codex-plugin/marketplace.json"
    _assert_confined_non_symlink(codex_mp, repo_root)
    if not codex_mp.is_file():
        raise FileNotFoundError(f"Missing required Codex marketplace catalog: {codex_mp}")
    payload = json.loads(codex_mp.read_text(encoding="utf-8"))
    for item in payload.get("skills", []):
        skill_leaf = pathlib.PurePosixPath(str(item["path"])).name
        item["path"] = f"./skills/{skill_leaf}"
    for item in payload.get("agents", []):
        agent_leaf = pathlib.PurePosixPath(str(item["path"])).name
        item["path"] = f"./agents/{agent_leaf}"
    out_mp = bundle_dir / ".codex-plugin/marketplace.json"
    out_mp.parent.mkdir(parents=True, exist_ok=True)
    out_mp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _stage_target_tree(repo_root: pathlib.Path, target: str, bundle_dir: pathlib.Path) -> None:
    """Populates `bundle_dir` according to `target`'s exact runtime layout."""
    _copy_allowlisted_file(repo_root / "LICENSE", bundle_dir / "LICENSE", repo_root)
    if target == "antigravity":
        _copy_allowlisted_file(
            repo_root / "rules/GLOBAL_RESEARCH_ROUTER.md",
            bundle_dir / "rules/GLOBAL_RESEARCH_ROUTER.md",
            repo_root,
        )
        for pname in PLUGINS:
            _stage_plugin_tree(
                repo_root / "plugins" / pname,
                bundle_dir / "plugins" / pname,
                repo_root,
                antigravity_agents=True,
            )
        return

    if target == "claude":
        _copy_allowlisted_file(
            repo_root / ".claude-plugin/marketplace.json",
            bundle_dir / ".claude-plugin/marketplace.json",
            repo_root,
        )
        c_agents = repo_root / ".claude-plugin/agents"
        _assert_confined_non_symlink(c_agents, repo_root)
        for af in sorted(c_agents.glob("*.md")):
            _copy_allowlisted_file(af, bundle_dir / ".claude-plugin/agents" / af.name, repo_root)
        for doc_name in ("harnesses.md", "claude.md", "codex.md"):
            _copy_allowlisted_file(
                repo_root / "docs" / doc_name, bundle_dir / "docs" / doc_name, repo_root
            )
        for pname in PLUGINS:
            _stage_plugin_tree(
                repo_root / "plugins" / pname,
                bundle_dir / "plugins" / pname,
                repo_root,
                antigravity_agents=False,
            )
        return

    for pname in PLUGINS:
        p_src = repo_root / "plugins" / pname
        _assert_confined_non_symlink(p_src, repo_root)
        skills_dir = p_src / "skills"
        _assert_confined_non_symlink(skills_dir, repo_root)
        for sdir in sorted(skills_dir.iterdir()):
            _assert_confined_non_symlink(sdir, repo_root)
            if sdir.is_dir():
                _stage_skill_tree(sdir, bundle_dir / "skills" / sdir.name, repo_root)
        if target == "codex" and (p_src / "agents").exists():
            _assert_confined_non_symlink(p_src / "agents", repo_root)
            for af in sorted((p_src / "agents").glob("*.md")):
                _copy_allowlisted_file(af, bundle_dir / "agents" / af.name, repo_root)

    if target == "codex":
        _stage_codex_marketplace(repo_root, bundle_dir)
        for doc_name in ("harnesses.md", "claude.md", "codex.md"):
            _copy_allowlisted_file(
                repo_root / "docs" / doc_name, bundle_dir / "docs" / doc_name, repo_root
            )


def _github_heading_slugs(md_text: str) -> set[str]:
    """Computes GitHub-flavored Markdown heading anchor slugs for one Markdown document."""
    cleaned = FENCED_CODE_RE.sub("", md_text)
    counts: dict[str, int] = {}
    slugs: set[str] = set()
    for match in MD_HEADING_RE.finditer(cleaned):
        heading = INLINE_CODE_RE.sub(r"\2", match.group(1))
        heading = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        heading = re.sub(r"<[^>]+>", "", heading).strip().lower()
        slug = re.sub(r"[^\w\- ]+", "", heading, flags=re.UNICODE)
        slug = slug.replace(" ", "-")
        if not slug:
            continue
        seen = counts.get(slug, 0)
        counts[slug] = seen + 1
        slugs.add(slug if seen == 0 else f"{slug}-{seen}")
    return slugs


def _extract_markdown_targets(md_text: str) -> list[str]:
    """Extracts non-code Markdown link and image targets from `md_text`."""
    stripped = FENCED_CODE_RE.sub("", md_text)
    stripped = INLINE_CODE_RE.sub("", stripped)
    targets: list[str] = []
    for match in MD_INLINE_TARGET_RE.finditer(stripped):
        inner = match.group(1).strip()
        if inner.startswith("<") and ">" in inner:
            inner = inner[1 : inner.index(">")].strip()
        else:
            inner = inner.split()[0].strip() if inner else ""
        if inner:
            targets.append(inner)
    for match in MD_REF_DEF_RE.finditer(stripped):
        ref_t = match.group(1).strip().strip("<>")
        if ref_t:
            targets.append(ref_t)
    return targets


def _verify_internal_markdown_links(bundle_dir: pathlib.Path, target: str) -> None:
    """Verifies every relative Markdown link, image, and `#anchor` inside `bundle_dir` resolves."""
    resolved_root = bundle_dir.resolve()
    slug_cache: dict[pathlib.Path, set[str]] = {}
    for md_file in sorted(resolved_root.rglob("*.md")):
        txt = md_file.read_text(encoding="utf-8")
        for raw_target in _extract_markdown_targets(txt):
            if raw_target.startswith(EXTERNAL_SCHEMES):
                continue
            path_part, _, frag = raw_target.partition("#")
            target_p = md_file if not path_part else (md_file.parent / path_part).resolve()
            if not target_p.is_relative_to(resolved_root):
                raise ValueError(
                    f"[{target}] Link escapes bundle root in {md_file.relative_to(resolved_root)}: {raw_target}"
                )
            if not target_p.exists():
                raise ValueError(
                    f"[{target}] Broken link in {md_file.relative_to(resolved_root)}: {raw_target}"
                )
            if frag and target_p.is_file() and target_p.suffix.lower() == ".md":
                slugs = slug_cache.setdefault(
                    target_p, _github_heading_slugs(target_p.read_text(encoding="utf-8"))
                )
                if frag.lower() not in slugs:
                    raise ValueError(
                        f"[{target}] Broken #anchor in {md_file.relative_to(resolved_root)}: {raw_target}"
                    )


def _verify_skill_dirs(bundle_dir: pathlib.Path, target: str) -> None:
    """Verifies required files and `openai.yaml` icon paths in every staged skill directory."""
    resolved_root = bundle_dir.resolve()
    skill_files = list(resolved_root.glob("skills/*/SKILL.md")) + list(
        resolved_root.glob("plugins/*/skills/*/SKILL.md")
    )
    if len(skill_files) != 7:
        raise ValueError(f"[{target}] Expected 7 staged skills, found {len(skill_files)}")
    for sk_md in sorted(skill_files):
        sdir = sk_md.parent
        yaml_p = sdir / "agents/openai.yaml"
        if not yaml_p.is_file() or not (sdir / "assets/icon.svg").is_file():
            raise ValueError(f"[{target}] Staged skill missing openai.yaml or icon.svg: {sdir}")
        for icon_m in OPENAI_ICON_RE.finditer(yaml_p.read_text(encoding="utf-8")):
            icon_p = (sdir / icon_m.group(1).strip()).resolve()
            if not icon_p.is_relative_to(sdir) or not icon_p.is_file():
                raise ValueError(f"[{target}] Broken icon path in {yaml_p}: {icon_m.group(1)}")


def _verify_manifest_paths(bundle_dir: pathlib.Path, target: str) -> None:
    """Validates all JSON/YAML manifest references inside `bundle_dir`."""
    resolved_root = bundle_dir.resolve()
    _verify_skill_dirs(resolved_root, target)
    if target in ("antigravity", "claude"):
        for pname in PLUGINS:
            pj_path = resolved_root / "plugins" / pname / "plugin.json"
            pdata = json.loads(pj_path.read_text(encoding="utf-8"))
            if pdata.get("name") != pname or pdata.get("version") != RELEASE_VERSION:
                raise ValueError(f"[{target}] Invalid name/version in {pj_path}")
            logo_rel = str(pdata.get("logo", ""))
            logo_p = (pj_path.parent / logo_rel).resolve()
            if not logo_rel or not logo_p.is_relative_to(pj_path.parent) or not logo_p.is_file():
                raise ValueError(f"[{target}] Broken plugin logo path in {pj_path}: {logo_rel}")
    if target == "claude":
        mp = json.loads((resolved_root / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        if mp.get("metadata", {}).get("version") != RELEASE_VERSION:
            raise ValueError(f"[claude] Marketplace version mismatch: {mp.get('metadata')}")
        for entry in mp.get("plugins", []):
            src_p = (resolved_root / str(entry.get("source", ""))).resolve()
            if not src_p.is_relative_to(resolved_root) or not (src_p / "plugin.json").is_file():
                raise ValueError(f"[claude] Broken marketplace plugin source: {entry}")
    if target == "codex":
        mp_file = resolved_root / ".codex-plugin/marketplace.json"
        if not mp_file.is_file():
            raise ValueError("[codex] Missing .codex-plugin/marketplace.json in bundle")
        mp = json.loads(mp_file.read_text(encoding="utf-8"))
        if mp.get("version") != RELEASE_VERSION:
            raise ValueError(f"[codex] Marketplace version mismatch: {mp.get('version')}")
        for sk in mp.get("skills", []):
            sk_p = (resolved_root / str(sk.get("path", ""))).resolve()
            if not sk_p.is_relative_to(resolved_root) or not (sk_p / "SKILL.md").is_file():
                raise ValueError(f"[codex] Broken skill path in marketplace.json: {sk}")
        for ag in mp.get("agents", []):
            ag_p = (resolved_root / str(ag.get("path", ""))).resolve()
            if not ag_p.is_relative_to(resolved_root) or not ag_p.is_file():
                raise ValueError(f"[codex] Broken agent path in marketplace.json: {ag}")


def _is_bundle_executable(bundle_dir: pathlib.Path, fp: pathlib.Path) -> bool:
    """Returns True iff `fp` is a `.py`/`.sh` script under a bundle-relative `scripts/` folder."""
    rel_parts = fp.relative_to(bundle_dir).parts
    return fp.suffix.lower() in {".py", ".sh"} and "scripts" in rel_parts


def _normalize_and_zip_bundle(bundle_dir: pathlib.Path, zip_path: pathlib.Path) -> tuple[int, str]:
    """Normalizes staged file permissions and writes a byte-reproducible `.zip` archive."""
    files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in files:
            is_exec = _is_bundle_executable(bundle_dir, fp)
            os.chmod(fp, 0o755 if is_exec else 0o644)
            rel_posix = fp.relative_to(bundle_dir).as_posix()
            info = zipfile.ZipInfo(filename=rel_posix, date_time=FIXED_ZIP_DT)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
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
        FileNotFoundError: If any required runtime file or manifest is missing.
        ValueError: If `targets` contains an unknown target, a symlink is encountered,
            or any packaged manifest/Markdown link is broken.
    """
    if not targets:
        raise ValueError("At least one packaging target must be specified.")
    unknown = [t for t in targets if t not in VALID_TARGETS]
    if unknown:
        raise ValueError(f"Unsupported runtime target(s): {unknown}; allowed: {VALID_TARGETS}")

    raw_repo = repo_root.expanduser()
    if raw_repo.is_symlink():
        raise ValueError(f"Repository root cannot be a symlink: {raw_repo}")
    resolved_repo = raw_repo.resolve()
    resolved_out = output_dir.expanduser().resolve()
    if resolved_out.exists() and any(resolved_out.iterdir()):
        raise FileExistsError(f"Refusing to clobber non-empty output directory: {resolved_out}")
    resolved_out.mkdir(parents=True, exist_ok=True)

    built: dict[str, dict[str, Any]] = {}
    for target in targets:
        bundle_dir = resolved_out / target
        zip_path = resolved_out / f"crucis-{target}.zip"
        _stage_target_tree(resolved_repo, target, bundle_dir)
        _verify_manifest_paths(bundle_dir, target)
        _verify_internal_markdown_links(bundle_dir, target)
        n_files, sha256 = _normalize_and_zip_bundle(bundle_dir, zip_path)
        built[target] = {
            "bundle_dir": str(bundle_dir),
            "zip_path": str(zip_path),
            "file_count": n_files,
            "sha256": sha256,
        }
    return {"clean": True, "version": RELEASE_VERSION, "targets": built}


def check_runtime_packages(
    repo_root: pathlib.Path, *, targets: Sequence[str] = VALID_TARGETS
) -> dict[str, Any]:
    """Builds all requested targets twice (including inside a `scripts`-named ancestor) to verify determinism."""
    with tempfile.TemporaryDirectory(prefix="srs_pack_check_") as tmp_a, tempfile.TemporaryDirectory(
        prefix="srs_pack_check_b_"
    ) as tmp_b:
        rep_a = build_runtime_packages(repo_root, pathlib.Path(tmp_a) / "dist", targets=targets)
        rep_b = build_runtime_packages(
            repo_root, pathlib.Path(tmp_b) / "scripts" / "dist", targets=targets
        )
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
        return {"clean": True, "version": RELEASE_VERSION, "targets": summary}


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
        help="Verify allowlist integrity, manifests, links, and deterministic ZIP hashes in temp storage.",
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
