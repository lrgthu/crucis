"""Preflight and stage an installer batch. Only install.sh publishes files."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

import pack_runtime as runtime

REPO = Path(__file__).absolute().parent.parent
# Legacy Compatibility. Keep these names stable across host upgrades.
MARKER = ".scientific-research-skills-managed"
AGENT_MANIFEST = MARKER + ".json"
START_TAG = "<!-- scientific-research-skills:start -->"
END_TAG = "<!-- scientific-research-skills:end -->"
PINS = {
    "antigravity": (".gemini/config/rules/AGENTS.md", 24000),
    "gemini": (".gemini/GEMINI.md", 0),
    "claude": (".claude/CLAUDE.md", 0),
    "codex": (".codex/AGENTS.md", 32768),
    "cursor": (".cursor/rules/scientific-research-skills.mdc", 0),
}
MDC_FRONTMATTER = (
    "---\n"
    "description: Crucis Unified Global Scientific Research Operating Protocol (Stages 0-3)\n"
    "globs:\n"
    "alwaysApply: true\n"
    "---\n\n"
)


def digest(path: Path) -> str:
    """Return the SHA-256 of a regular, non-link file."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"[MODIFIED] Unexpected link or special file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root: Path) -> dict[str, str]:
    """Hash every file and reject even empty unmanaged directories."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"[MODIFIED] Expected a real directory: {root}")
    files = {}
    for base, dirs, names in os.walk(root, onerror=raise_walk_error):
        if not dirs and not names:
            raise ValueError(f"[MODIFIED] Empty directory: {base}")
        for name in dirs:
            if (Path(base) / name).is_symlink():
                raise ValueError(f"[MODIFIED] Symlink: {Path(base) / name}")
        for name in names:
            path = Path(base) / name
            if path != root / MARKER:
                files[path.relative_to(root).as_posix()] = digest(path)
    return files


def raise_walk_error(exc: OSError) -> None:
    """Fail closed if a directory cannot be read."""
    raise exc


def write_manifest(path: Path, identity: str, hashes: dict[str, str]) -> None:
    """Record relative path -> SHA-256, version and target identity."""
    data = {"crucis": runtime.RELEASE_VERSION, "target": identity, "sha256": hashes}
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_manifest(path: Path, identity: str) -> dict[str, str] | None:
    """Load a prior manifest without opening paths supplied by its contents."""
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"[MODIFIED] Invalid manifest path: {path}")
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes())
    except (UnicodeError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("target") != identity:
        return None
    hashes = data.get("sha256")
    version = data.get("crucis")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return None
    if not isinstance(hashes, dict) or not hashes:
        return None
    if any(not isinstance(h, str) or not re.fullmatch("[0-9a-f]{64}", h) for h in hashes.values()):
        return None
    return hashes


def verify(dest, recorded, actual, expected, check):
    """Allow an intact prior release or an exact byte-identical adoption."""
    if check:
        missing = set(expected) - set(actual)
        if missing:
            raise ValueError(f"[MISSING] {dest}: {sorted(missing)}")
        if recorded is None:
            raise ValueError(f"[MISSING] Valid ownership manifest for {dest}")
        if recorded != actual or actual != expected:
            raise ValueError(f"[MODIFIED] {dest}")
        print(f"[PRESENT] {dest}")
    elif actual != expected and actual != recorded:
        raise ValueError(f"[MODIFIED] Refusing to overwrite {dest} (pass --force to replace)")


class Batch:
    """Create the complete publication plan before the first swap."""

    def __init__(self, batch, check, force):
        self.root = batch
        self.check = check
        self.force = force and not check
        self.destinations: list[Path] = []
        self.parents: dict[Path, None] = {}
        self.resolved_parents: set[Path] = set()
        self.home = batch.parent

    def reserve(self, dest: Path) -> Path:
        """Associate a staged file or directory with its destination."""
        runtime.reject_symlink_components(dest.parent)
        if not self.check:
            if any(dest == d or dest in d.parents or d in dest.parents for d in self.destinations):
                raise ValueError(f"Overlapping destinations: {dest}")
            ancestor = next(p for p in dest.parents if p.exists())
            if not ancestor.is_dir():
                raise ValueError(f"Expected directory: {ancestor}")
            for parent in reversed(tuple(dest.parents)):
                if parent != ancestor and ancestor in parent.parents:
                    canon_parent = parent.resolve()
                    if canon_parent not in self.resolved_parents:
                        self.resolved_parents.add(canon_parent)
                        self.parents[parent] = None
            if ancestor.stat().st_dev != self.root.stat().st_dev:
                raise ValueError(f"Cannot atomically swap across filesystems: {dest}")
        stage = self.root / "stage" / str(len(self.destinations))
        self.destinations.append(dest)
        return stage

    def tree(self, host, name, src, dest):
        """Stage a plugin or skill, normalize executable modes, and verify ownership."""
        stage = self.reserve(dest)
        if host == "antigravity":
            runtime._stage_plugin_tree(src, stage, REPO, antigravity_agents=True)
        else:
            runtime._stage_skill_tree(src, stage, REPO)
        expected = inventory(stage)
        for rel in expected:
            path = stage / rel
            path.chmod(0o755 if runtime._is_bundle_executable(stage, path) else 0o644)
        identity = f"{host}/{name}"
        write_manifest(stage / MARKER, identity, expected)
        if self.force:
            return
        if not dest.is_symlink() and not dest.exists():
            if self.check:
                raise ValueError(f"[MISSING] {dest}")
            return
        actual = inventory(dest)
        recorded = read_manifest(dest / MARKER, identity)
        verify(dest, recorded, actual, expected, self.check)

    def agents(self):
        """Manage only Crucis agents in the shared Claude agents directory."""
        folder = self.home / ".claude/agents"
        sidecar = folder / AGENT_MANIFEST
        runtime.reject_symlink_components(folder)
        expected, actual = {}, {}
        for agent in runtime.AGENT_PLUGINS:
            name = f"{agent}.md"
            dest = folder / name
            stage = self.reserve(dest)
            src = REPO / ".claude-plugin/agents" / name
            runtime._copy_allowlisted_file(src, stage, REPO)
            runtime._verify_name(stage, agent)
            stage.chmod(0o644)
            expected[name] = digest(stage)
            if not self.force and (dest.exists() or dest.is_symlink()):
                actual[name] = digest(dest)
        identity = "claude/agents"
        write_manifest(self.reserve(sidecar), identity, expected)
        if self.force:
            return
        recorded = read_manifest(sidecar, identity)
        if sidecar.exists() and (recorded is None or recorded.keys() != expected.keys()):
            raise ValueError(f"[MODIFIED] Invalid Claude agent manifest: {sidecar}")
        if self.check or actual or recorded:
            verify(folder, recorded, actual, expected, self.check)

    def pin(self, host, requested, explicit_codex):
        """Preserve user text and modes and support dotfile symlinks at the leaf."""
        rel, cap = PINS[host]
        raw = self.home / rel
        runtime.reject_symlink_components(raw.parent)
        if raw.is_symlink() and not raw.exists():
            raise ValueError(f"Dangling router symlink: {raw}")
        target = raw.resolve() if raw.is_symlink() else raw
        if target.exists() and not target.is_file():
            raise ValueError(f"Invalid pin file: {target}")
        src = REPO / "rules/GLOBAL_RESEARCH_ROUTER.md"
        runtime._assert_confined_non_symlink(src, REPO)
        block = src.read_text(encoding="utf-8").strip()
        text = target.read_bytes().decode("utf-8") if target.exists() else ""
        mdc = host == "cursor"
        updated = replace_block(text, block, mdc)
        length = len(updated.encode())
        pinned = START_TAG in text
        if cap and length > cap and not (pinned and length <= len(text.encode())):
            print(f"[SKIPPED BY CAP] {raw} ({length} B > {cap} B)")
            if self.check and ((requested and explicit_codex) or pinned):
                raise ValueError(f"Required pin unavailable: {raw}")
            return
        if self.check:
            if not pinned and not requested:
                return
            if not pinned:
                raise ValueError(f"[MISSING PIN] {raw}")
            if block not in text or (mdc and not re.match(
                r"(?s)^---\r?\n(?:(?!\n---).)*?\nalwaysApply:[ \t]*true[ \t]*\r?\n", text
            )):
                raise ValueError(f"[MODIFIED] Stale or invalid pin: {raw}")
            print(f"[PINNED] {raw}")
        else:
            stage = self.reserve(target)
            stage.write_text(updated, encoding="utf-8")
            stage.chmod(stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o600)

    def prepare(self, target, explicit, pin):
        """Stage each requested host and write a NUL-separated destination journal."""
        for host in PINS:
            required = target in ("all", host)
            if not required and (explicit or not self.check):
                continue
            nested = host == "antigravity"
            base = self.home / (".gemini/config/plugins" if nested else f".{host}/skills")
            names = runtime.PLUGINS if nested else runtime.SKILL_PLUGINS
            if required or any((base / name).exists() for name in names):
                for name in names:
                    src = REPO / "plugins" / name
                    if not nested:
                        src = REPO / "plugins" / runtime.SKILL_PLUGINS[name] / "skills" / name
                    self.tree(host, name, src, base / name)
                if host == "claude":
                    self.agents()
            if self.check or pin:
                self.pin(host, required and pin, target == "codex")
        if not self.check:
            (self.root / "parents").write_bytes(b"".join(os.fsencode(d) + b"\0" for d in self.parents))
            (self.root / "plan").write_bytes(b"".join(os.fsencode(d) + b"\0" for d in self.destinations))


def replace_block(existing: str, block: str, is_mdc: bool) -> str:
    """Update only the marked block and the Cursor frontmatter."""
    if is_mdc:
        fm_match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n*", existing, flags=re.DOTALL)
        if fm_match:
            fm_body = fm_match.group(1)
            rest_body = existing[fm_match.end():]
            if re.search(r"(?m)^\s*alwaysApply\s*:", fm_body):
                fm_body = re.sub(r"(?m)^\s*alwaysApply\s*:.*$", "alwaysApply: true", fm_body)
            else:
                fm_body = fm_body.rstrip() + "\nalwaysApply: true"
            existing = f"---\n{fm_body}\n---\n\n" + rest_body
        elif existing.strip():
            existing = MDC_FRONTMATTER + existing.lstrip()
        else:
            existing = MDC_FRONTMATTER

    n_start = existing.count(START_TAG)
    n_end = existing.count(END_TAG)
    if (n_start != n_end) or n_start > 1:
        raise ValueError("Corrupt router markers")
    if n_start:
        start, end = existing.index(START_TAG), existing.index(END_TAG)
        if end < start:
            raise ValueError("Inverted router markers")
        return existing[:start] + block + existing[end + len(END_TAG):]
    body_check = re.sub(r"^---\r?\n.*?\r?\n---\r?\n*", "", existing, flags=re.DOTALL) if is_mdc else existing
    if body_check.strip():
        return existing.rstrip() + "\n\n---\n\n" + block + "\n"
    return (existing if is_mdc else "") + block + "\n"


def main() -> int:
    """Validate the whole batch. Never publish a partial plan."""
    batch, target, explicit, mode, pin, force = sys.argv[1:]
    try:
        job = Batch(Path(batch), mode == "check", force == "true")
        job.prepare(target, explicit == "true", pin == "true")
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
