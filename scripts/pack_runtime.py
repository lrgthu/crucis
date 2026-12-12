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

RELEASE_VERSION = "1.0.1"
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
# Exact runtime inventory shared with install.sh, including source archives without Git.
SKILL_PLUGINS: dict[str, str] = {
    "llm-review-triage": "llm-review-triage",
    "literature-evidence-workflow": "research-literature",
    "scholarly-graph-audit": "research-literature",
    "scientific-computing": "scientific-computing",
    "scientific-ideation": "scientific-ideation",
    "scientific-figures": "scientific-writing",
    "scientific-writing": "scientific-writing",
}


SKILL_FILES: dict[str, tuple[str, ...]] = {
    "llm-review-triage": (
        "references/anti-hedging-and-soul-preservation.md",
        "references/lrm-critic-pathologies-and-ac-triage.md",
        "scripts/audit_review_and_hedging.py",
    ),
    "literature-evidence-workflow": (
        "references/evidence_matrix_workflow_template.py",
        "references/ml_extraction_schemas.md",
        "scripts/compile_evidence_matrix.py",
        "scripts/unpack_paper_corpus.py",
    ),
    "scholarly-graph-audit": (
        "scripts/render_citation_map.py",
        "scripts/scholarly_graph.py",
    ),
    "scientific-computing": (
        "references/google-python-scientific-style.md",
        "references/project-data-and-reproducibility.md",
        "references/testing-profiling-and-numerical-rigor.md",
        "scripts/audit_scientific_python.py",
        "scripts/scaffold_research_project.py",
    ),
    "scientific-ideation": (
        "references/crucial-experiment-and-murder-board.md",
        "references/problem-taste-and-pareto-selection.md",
        "references/strong-inference-and-anti-slop-audit.md",
        "scripts/lint_research_ideas.py",
        "scripts/research_status.py",
    ),
    "scientific-figures": (
        "references/chart-directory-and-encodings.md",
        "references/design-principles-tables-and-storytelling.md",
        "references/figure-table-assertion-evidence-audit.md",
        "references/ml-and-neuroscience-figure-workflows.md",
        "resources/palette_accessibility.py",
        "resources/publication_rcparams.py",
        "scripts/figure_asset_atlas.py",
    ),
    "scientific-writing": (
        "references/cross-artifact-consistency-audit.md",
        "references/macro-structure-and-sections.md",
        "references/micro-style-flow-and-condensing.md",
        "references/scfl-editing-and-examples.md",
        "scripts/compile_manuscript_metrics.py",
        "scripts/lint_manuscript_visuals.py",
    ),
}
AGENT_PLUGINS: dict[str, str] = {
    "crucis-blind-referee": "scientific-writing",
    "crucis-evidence-extractor": "research-literature",
    "crucis-synthesizer": "research-literature",
}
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
    files = ("SKILL.md", "agents/openai.yaml", "assets/icon.svg", *SKILL_FILES[skill_src.name])
    for rel in files:
        _copy_allowlisted_file(skill_src / rel, skill_dst / rel, repo_root)


def _stage_plugin_tree(
    plugin_src: pathlib.Path,
    plugin_dst: pathlib.Path,
    repo_root: pathlib.Path,
    *,
    antigravity_agents: bool,
) -> None:
    """Copies one complete plugin's runtime files (`plugin.json`, `README`, `assets`, `rules`, `agents`, `skills`)."""
    _assert_confined_non_symlink(plugin_src, repo_root)
    name = plugin_src.name
    files = ["plugin.json", "README.md", "assets/logo.svg"]
    if name != "llm-review-triage":
        files.append("rules/AGENTS.md")
    files.extend(f"agents/{agent}.md" for agent, owner in AGENT_PLUGINS.items() if owner == name)
    for rel in files:
        dst = plugin_dst / rel
        _copy_allowlisted_file(plugin_src / rel, dst, repo_root)
        if rel.startswith("agents/") and antigravity_agents:
            converted = rewrite_antigravity_agent_markdown(dst.read_text(encoding="utf-8"), dst.stem)
            dst.write_text(converted, encoding="utf-8")
    for skill, owner in SKILL_PLUGINS.items():
        if owner == name:
            _stage_skill_tree(plugin_src / "skills" / skill, plugin_dst / "skills" / skill, repo_root)


def _verify_catalog(payload: dict, key: str, paths: dict[str, str]) -> None:
    """Require exactly one correctly routed entry per expected identity."""
    entries = payload.get(key) if isinstance(payload, dict) else None
    field = "source" if key == "plugins" else "path"
    if not isinstance(entries, list) or len(entries) != len(paths):
        raise ValueError(f"Incomplete marketplace {key}")
    pending = paths.copy()
    for entry in entries:
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or name not in pending or entry.get(field) != pending.pop(name):
            raise ValueError(f"Invalid or duplicate marketplace {key} entry: {entry}")
        if key != "agents" and entry.get("version") != RELEASE_VERSION:
            raise ValueError(f"Marketplace version mismatch: {entry}")


def _stage_codex_marketplace(repo_root: pathlib.Path, bundle_dir: pathlib.Path) -> None:
    """Stages `.codex-plugin/marketplace.json` rewritten to match the flat `codex` bundle layout."""
    codex_mp = repo_root / ".codex-plugin/marketplace.json"
    _assert_confined_non_symlink(codex_mp, repo_root)
    if not codex_mp.is_file():
        raise FileNotFoundError(f"Missing required Codex marketplace catalog: {codex_mp}")
    payload = json.loads(codex_mp.read_text(encoding="utf-8"))
    _verify_catalog(payload, "skills", {
        k: f"./plugins/{v}/skills/{k}" for k, v in SKILL_PLUGINS.items()
    })
    _verify_catalog(payload, "agents", {
        k: f"./plugins/{v}/agents/{k}.md" for k, v in AGENT_PLUGINS.items()
    })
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
        for agent in AGENT_PLUGINS:
            af = c_agents / f"{agent}.md"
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

    for skill, owner in SKILL_PLUGINS.items():
        src = repo_root / "plugins" / owner / "skills" / skill
        _stage_skill_tree(src, bundle_dir / "skills" / skill, repo_root)
    if target == "codex":
        for agent, owner in AGENT_PLUGINS.items():
            src = repo_root / "plugins" / owner / "agents" / f"{agent}.md"
            _copy_allowlisted_file(src, bundle_dir / "agents" / src.name, repo_root)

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


def _verify_name(path: pathlib.Path, name: str) -> None:
    """Check the YAML identity rather than trusting a filename."""
    if not path.is_file():
        raise ValueError(f"Missing runtime file: {path}")
    header, delimiter, _ = path.read_text(encoding="utf-8").partition("\n---\n")
    if not delimiter or not header.startswith("---\n") or re.findall(r"(?m)^name:[ \t]*(\S+)[ \t]*$", header) != [name]:
        raise ValueError(f"Invalid runtime name in {path}, expected {name}")


def _verify_skill_dirs(bundle_dir: pathlib.Path, target: str) -> None:
    """Verifies required files and `openai.yaml` icon paths in every staged skill directory."""
    resolved_root = bundle_dir.resolve()
    nested = target in ("antigravity", "claude")
    expected = {
        resolved_root / (f"plugins/{p}/skills/{k}" if nested else f"skills/{k}")
        for k, p in SKILL_PLUGINS.items()
    }
    actual = {d for pattern in ("skills/*", "plugins/*/skills/*")
              for d in resolved_root.glob(pattern) if d.is_dir()}
    if actual != expected:
        raise ValueError(f"[{target}] Expected exact skill directories, mismatch: {actual ^ expected}")
    for sdir in sorted(actual):
        _verify_name(sdir / "SKILL.md", sdir.name)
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
    expected_agents = set()
    if target in ("antigravity", "claude"):
        expected_agents.update(resolved_root / f"plugins/{p}/agents/{a}.md"
                               for a, p in AGENT_PLUGINS.items())
    if target in ("claude", "codex"):
        parent = ".claude-plugin/agents" if target == "claude" else "agents"
        expected_agents.update(resolved_root / parent / f"{a}.md" for a in AGENT_PLUGINS)
    actual_agents = {path for pattern in ("plugins/*/agents/*.md", ".claude-plugin/agents/*.md",
                                          "agents/*.md") for path in resolved_root.glob(pattern)}
    if actual_agents != expected_agents:
        raise ValueError(f"[{target}] Incorrect agent inventory: {actual_agents ^ expected_agents}")
    for path in actual_agents:
        _verify_name(path, path.stem)
    if target in ("antigravity", "claude"):
        if {p.name for p in (resolved_root / "plugins").iterdir() if p.is_dir()} != set(PLUGINS):
            raise ValueError(f"[{target}] Incorrect plugin inventory")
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
        if (not isinstance(mp, dict) or not isinstance(mp.get("metadata"), dict)
                or mp["metadata"].get("version") != RELEASE_VERSION):
            raise ValueError("[claude] Invalid marketplace or version")
        _verify_catalog(mp, "plugins", {name: f"./plugins/{name}" for name in PLUGINS})
    if target == "codex":
        mp_file = resolved_root / ".codex-plugin/marketplace.json"
        if not mp_file.is_file():
            raise ValueError("[codex] Missing .codex-plugin/marketplace.json in bundle")
        mp = json.loads(mp_file.read_text(encoding="utf-8"))
        if not isinstance(mp, dict) or mp.get("version") != RELEASE_VERSION:
            raise ValueError("[codex] Invalid marketplace or version")
        _verify_catalog(mp, "skills", {name: f"./skills/{name}" for name in SKILL_PLUGINS})
        _verify_catalog(mp, "agents", {name: f"./agents/{name}.md" for name in AGENT_PLUGINS})


_DARWIN_OS_ROOT_SYMLINKS = frozenset({
    pathlib.Path("/var"),
    pathlib.Path("/tmp"),
    pathlib.Path("/etc"),
})


def reject_symlink_components(path: pathlib.Path) -> None:
    """Inspect lexical ancestors, including dangling links, before resolving paths."""
    for part in (*reversed(path.parents), path):
        if not part.is_symlink():
            continue
        if (
            sys.platform == "darwin"
            and part in _DARWIN_OS_ROOT_SYMLINKS
            and part.resolve() == pathlib.Path("/private") / part.name
        ):
            continue
        raise ValueError(f"Symlinked path component: {part}")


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
    reject_symlink_components(raw_repo)
    resolved_repo = raw_repo.resolve()
    reject_symlink_components(output_dir.expanduser())
    resolved_out = output_dir.expanduser().resolve()
    if resolved_out.exists() and any(resolved_out.iterdir()):
        raise FileExistsError(f"Refusing to clobber non-empty output directory: {resolved_out}")
    resolved_out.parent.mkdir(parents=True, exist_ok=True)
    built: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix=".crucis-build-", dir=resolved_out.parent) as work:
        staging = pathlib.Path(work) / "bundles"
        for target in targets:
            bundle = staging / target
            archive = staging / f"crucis-{target}.zip"
            _stage_target_tree(resolved_repo, target, bundle)
            _verify_manifest_paths(bundle, target)
            _verify_internal_markdown_links(bundle, target)
            n_files, sha256 = _normalize_and_zip_bundle(bundle, archive)
            built[target] = {
                "bundle_dir": str(resolved_out / target),
                "zip_path": str(resolved_out / archive.name),
                "file_count": n_files,
                "sha256": sha256,
            }
        staging.replace(resolved_out)
    return {"clean": True, "version": RELEASE_VERSION, "targets": built}


def check_runtime_packages(
    repo_root: pathlib.Path, *, targets: Sequence[str] = VALID_TARGETS
) -> dict[str, Any]:
    """Builds all requested targets twice (including inside a `scripts`-named ancestor) to verify determinism."""
    with tempfile.TemporaryDirectory(prefix="srs_pack_check_") as tmp_a, tempfile.TemporaryDirectory(
        prefix="srs_pack_check_b_"
    ) as tmp_b:
        rep_a = build_runtime_packages(repo_root, pathlib.Path(tmp_a).resolve() / "dist", targets=targets)
        rep_b = build_runtime_packages(
            repo_root, pathlib.Path(tmp_b).resolve() / "scripts" / "dist", targets=targets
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


def build_parser() -> argparse.ArgumentParser:
    """Construct the runtime packaging CLI."""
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = build_parser().parse_args(argv)

    targets = VALID_TARGETS if args.target == "all" else (args.target,)
    try:
        if args.check_only:
            report = check_runtime_packages(args.repo_root, targets=targets)
        else:
            if args.output is None:
                sys.stderr.write("Provide `--output <dir>` or pass `--check-only`.\n")
                return 2
            report = build_runtime_packages(args.repo_root, args.output, targets=targets)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1

    sys.stdout.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
