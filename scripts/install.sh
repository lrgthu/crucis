#!/usr/bin/env bash
set -euo pipefail

# Cross-Agent Installer, Global Pinner & Health Check Script for Crucis (https://github.com/lrgthu/crucis)
# Supports: Antigravity, Gemini CLI, Claude Code, Codex CLI, and Cursor.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROUTER_BLOCK_FILE="$REPO_ROOT/rules/GLOBAL_RESEARCH_ROUTER.md"
MANAGED_MARKER=".scientific-research-skills-managed"
REPO_CANONICAL_URL="https://github.com/lrgthu/crucis"
TARGET="antigravity"
TARGET_EXPLICIT="false"
MODE="install"
PIN_GLOBAL="false"
FORCE_OVERWRITE="false"

STAGE_TRACKER=()
BACKUP_RESTORE_PAIRS=()
cleanup_staging() {
  if [[ "${#BACKUP_RESTORE_PAIRS[@]}" -gt 0 ]]; then
    for pair in "${BACKUP_RESTORE_PAIRS[@]}"; do
      [[ -z "$pair" ]] && continue
      local bdir="${pair%%|*}"
      local fdir="${pair#*|}"
      if [[ -n "$bdir" && ( -e "$bdir" || -L "$bdir" ) && ! -e "$fdir" && ! -L "$fdir" ]]; then
        mv "$bdir" "$fdir" 2>/dev/null || true
      fi
    done
  fi
  if [[ "${#STAGE_TRACKER[@]}" -gt 0 ]]; then
    for d in "${STAGE_TRACKER[@]}"; do
      [[ -n "$d" && ( -e "$d" || -L "$d" ) ]] && rm -rf "$d" || true
    done
  fi
}
trap cleanup_staging EXIT INT TERM

PLUGINS=(
  "scientific-ideation"
  "research-literature"
  "scientific-computing"
  "scientific-writing"
  "llm-review-triage"
)

FLAT_SKILL_REL_PATHS=(
  "plugins/scientific-ideation/skills/scientific-ideation"
  "plugins/research-literature/skills/scholarly-graph-audit"
  "plugins/research-literature/skills/literature-evidence-workflow"
  "plugins/scientific-computing/skills/scientific-computing"
  "plugins/scientific-writing/skills/scientific-writing"
  "plugins/scientific-writing/skills/scientific-figures"
  "plugins/llm-review-triage/skills/llm-review-triage"
)

usage() {
  cat <<'EOF'
Usage: ./scripts/install.sh [--target antigravity|gemini|claude|codex|cursor|all] [--pin-global] [--force] [--check]

Options:
  --target, -t       Destination agent runtime (default: antigravity)
  --pin-global, -p   Pin the Crucis Default Scientific Research Router into global Always-On rules
                     (~/.gemini/config/rules/AGENTS.md, ~/.gemini/GEMINI.md, ~/.claude/CLAUDE.md, ~/.codex/AGENTS.md, ~/.cursor/rules/)
  --force, -f        Overwrite an existing target directory even if unmanaged or locally extended
  --check, -c        Verify prerequisites (uv), installed plugins/skills/scripts, and global pin state
  --help, -h         Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target|-t)
      if [[ $# -lt 2 || -z "${2:-}" || "${2:-}" == -* ]]; then
        echo "Missing target name for $1" >&2
        usage
        exit 2
      fi
      TARGET="$2"
      TARGET_EXPLICIT="true"
      shift 2
      ;;
    --pin-global|-p)
      PIN_GLOBAL="true"
      shift
      ;;
    --force|-f)
      FORCE_OVERWRITE="true"
      shift
      ;;
    --check|-c)
      MODE="check"
      shift
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

upsert_router_block() {
  local label="$1"
  local rule_file="$2"
  local max_bytes="$3"
  local is_mdc="${4:-false}"

  mkdir -p "$(dirname "$rule_file")"
  python3 - "$label" "$rule_file" "$ROUTER_BLOCK_FILE" "$max_bytes" "$is_mdc" <<'PY'
import os
import pathlib
import re
import stat
import sys
import tempfile

START_TAG = "<!-- scientific-research-skills:start -->"
END_TAG = "<!-- scientific-research-skills:end -->"
MDC_FRONTMATTER = (
    "---\n"
    "description: Crucis Unified Global Scientific Research Operating Protocol (Stages 0-3)\n"
    "globs:\n"
    "alwaysApply: true\n"
    "---\n\n"
)

label, rule_path_s, block_path_s, max_bytes_s, is_mdc_s = sys.argv[1:6]
is_mdc = is_mdc_s == "true"
raw_path = pathlib.Path(rule_path_s)
if raw_path.is_symlink():
    if not raw_path.exists():
        sys.stderr.write(
            f"[{label}] ERROR: Refusing to write through dangling symlink {raw_path}.\n"
        )
        raise SystemExit(1)
    target_path = pathlib.Path(os.path.realpath(raw_path))
else:
    target_path = raw_path
    target_path.parent.mkdir(parents=True, exist_ok=True)

block = pathlib.Path(block_path_s).read_text(encoding="utf-8").strip()
max_bytes = int(max_bytes_s)

existed = target_path.exists()
orig_mode = stat.S_IMODE(target_path.stat().st_mode) if existed else None
existing = target_path.read_text(encoding="utf-8") if existed else ""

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
    sys.stderr.write(f"[{label}] ERROR: Corrupt router markers in {target_path} (start={n_start}, end={n_end}).\n")
    raise SystemExit(1)

had_pin = False
if n_start == 1:
    s_idx = existing.index(START_TAG)
    e_idx = existing.index(END_TAG)
    if e_idx < s_idx:
        sys.stderr.write(f"[{label}] ERROR: Inverted router markers in {target_path}.\n")
        raise SystemExit(1)
    had_pin = True
    updated = existing[:s_idx] + block + existing[e_idx + len(END_TAG):]
else:
    body_check = re.sub(r"^---\r?\n.*?\r?\n---\r?\n*", "", existing, flags=re.DOTALL) if is_mdc else existing
    if body_check.strip():
        updated = existing.rstrip() + "\n\n---\n\n" + block + "\n"
    else:
        updated = (existing if is_mdc else "") + block + "\n"

encoded_len = len(updated.encode("utf-8"))
old_len = len(existing.encode("utf-8"))
if max_bytes > 0 and encoded_len > max_bytes and not (had_pin and encoded_len <= old_len):
    print(
        f"[{label}] Skipped modifying {target_path} ({encoded_len} B > {max_bytes} B cap; "
        "skills remain globally available via skills directory)."
    )
    raise SystemExit(0)

fd, tmp_name = tempfile.mkstemp(prefix=".srs_rule_", suffix=".tmp", dir=str(target_path.parent))
try:
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(updated)
    if orig_mode is not None:
        os.chmod(tmp_name, orig_mode)
    os.replace(tmp_name, target_path)
except Exception:
    if os.path.exists(tmp_name):
        os.unlink(tmp_name)
    raise
print(f"[{label}] Pinned global research router -> {raw_path} ({encoded_len} bytes)")
PY
}

skill_signature_script() {
  case "$1" in
    scientific-ideation) echo "scripts/lint_research_ideas.py" ;;
    scholarly-graph-audit) echo "scripts/scholarly_graph.py" ;;
    literature-evidence-workflow) echo "scripts/unpack_paper_corpus.py" ;;
    scientific-computing) echo "scripts/audit_scientific_python.py" ;;
    scientific-writing) echo "scripts/compile_manuscript_metrics.py" ;;
    scientific-figures) echo "scripts/figure_asset_atlas.py" ;;
    llm-review-triage) echo "scripts/audit_review_and_hedging.py" ;;
    *) echo "" ;;
  esac
}

is_known_existing_dir() {
  local dir_path="$1"
  local expected_name="$2"
  local src_dir="$3"
  local sig_script
  sig_script="$(skill_signature_script "$expected_name")"
  if [[ -L "$dir_path" || ! -d "$dir_path" ]]; then
    return 1
  fi
  python3 - "$dir_path" "$expected_name" "$src_dir" "$REPO_CANONICAL_URL" "$MANAGED_MARKER" "$sig_script" <<'PY'
import json
import pathlib
import sys

dir_p = pathlib.Path(sys.argv[1])
expected_name = sys.argv[2]
src_p = pathlib.Path(sys.argv[3])
repo_url = sys.argv[4]
marker_name = sys.argv[5]
sig_script = sys.argv[6]

for item in dir_p.rglob("*"):
    if item.is_symlink():
        raise SystemExit(1)

src_rels = {
    p.relative_to(src_p).as_posix()
    for p in src_p.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"
}
# Legacy srs-*.md agent names from pre-Crucis installs are allowed during upgrade
legacy_allowed = {
    marker_name,
    "test_scenarios.yaml",
    "agents/srs-blind-referee.md",
    "agents/srs-evidence-extractor.md",
    "agents/srs-synthesizer.md",
}
allowed_rels = src_rels | legacy_allowed | {
    r for r in src_rels if r.endswith("test_scenarios.yaml")
}
dest_rels = {
    p.relative_to(dir_p).as_posix()
    for p in dir_p.rglob("*")
    if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"
}
if not dest_rels or not dest_rels.issubset(allowed_rels):
    raise SystemExit(1)

marker_p = dir_p / marker_name
if marker_p.is_file():
    lines = {ln.strip() for ln in marker_p.read_text(encoding="utf-8", errors="ignore").splitlines()}
    if {"crucis", "scientific-research-skills"} & lines:
        raise SystemExit(0)

pjson = dir_p / "plugin.json"
if pjson.is_file():
    try:
        meta = json.loads(pjson.read_text(encoding="utf-8"))
    except Exception:
        raise SystemExit(1)
    known_repos = {repo_url, "https://github.com/lrgthu/scientific-research-skills"}
    if meta.get("name") == expected_name and meta.get("repository") in known_repos:
        raise SystemExit(0)
    raise SystemExit(1)

skill_md = dir_p / "SKILL.md"
if skill_md.is_file() and sig_script:
    sig_p = dir_p / sig_script
    if (
        f"name: {expected_name}" in skill_md.read_text(encoding="utf-8", errors="ignore")
        and sig_p.is_file()
        and "# /// script" in sig_p.read_text(encoding="utf-8", errors="ignore")
    ):
        raise SystemExit(0)
raise SystemExit(1)
PY
}

prepare_staged_runtime_dir() {
  local label="$1"
  local stage_dir="$2"
  python3 - "$label" "$stage_dir" "$REPO_ROOT/scripts/pack_runtime.py" <<'PY'
import importlib.util
import os
import pathlib
import sys

label = sys.argv[1]
stage_p = pathlib.Path(sys.argv[2])
packer_p = pathlib.Path(sys.argv[3])

for item in list(stage_p.rglob("*")):
    if not item.exists() and not item.is_symlink():
        continue
    if item.name in {".DS_Store", "test_scenarios.yaml"} and item.is_file():
        item.unlink()

if label == "antigravity":
    spec = importlib.util.spec_from_file_location("pack_runtime", packer_p)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    agents_dir = stage_p / "agents"
    if agents_dir.is_dir():
        for af in sorted(agents_dir.glob("*.md")):
            converted = mod.rewrite_antigravity_agent_markdown(
                af.read_text(encoding="utf-8"), af.stem
            )
            af.write_text(converted, encoding="utf-8")

for fp in stage_p.rglob("*"):
    if fp.is_file():
        rel_parts = fp.relative_to(stage_p).parts
        is_exec = fp.suffix.lower() in {".py", ".sh"} and "scripts" in rel_parts
        os.chmod(fp, 0o755 if is_exec else 0o644)
PY
}

atomic_sync_dir() {
  local label="$1"
  local src_dir="$2"
  local dest_parent="$3"
  local item_name="$4"
  local final_dir="$dest_parent/$item_name"

  mkdir -p "$dest_parent"
  if [[ ( -e "$final_dir" || -L "$final_dir" ) && "$FORCE_OVERWRITE" != "true" ]]; then
    if ! is_known_existing_dir "$final_dir" "$item_name" "$src_dir"; then
      echo "[$label] ERROR: Refusing to overwrite unmanaged, locally extended, or symlinked path: $final_dir (pass --force to replace)" >&2
      exit 1
    fi
  fi

  local stage_dir="$dest_parent/.srs_stage_${item_name}_$$"
  local backup_dir="$dest_parent/.srs_prev_${item_name}_$$"
  STAGE_TRACKER+=("$stage_dir")
  rm -rf "$stage_dir" "$backup_dir"
  cp -R "$src_dir" "$stage_dir"
  find "$stage_dir" -name "__pycache__" -type d -prune -exec rm -rf {} +
  prepare_staged_runtime_dir "$label" "$stage_dir"
  printf "crucis\nscientific-research-skills\n" > "$stage_dir/$MANAGED_MARKER"

  BACKUP_RESTORE_PAIRS+=("$backup_dir|$final_dir")
  if [[ -e "$final_dir" || -L "$final_dir" ]]; then
    mv "$final_dir" "$backup_dir"
  fi
  if mv "$stage_dir" "$final_dir"; then
    rm -rf "$backup_dir"
  else
    if [[ -e "$backup_dir" || -L "$backup_dir" ]]; then
      mv "$backup_dir" "$final_dir"
    fi
    rm -rf "$stage_dir"
    echo "[$label] ERROR: Failed to swap staged directory into $final_dir" >&2
    exit 1
  fi
}

verify_installed_skill_tree() {
  local src_skill="$1"
  local dst_skill="$2"
  python3 - "$src_skill" "$dst_skill" <<'PY'
import pathlib
import sys

src_p = pathlib.Path(sys.argv[1])
dst_p = pathlib.Path(sys.argv[2])
if not dst_p.is_dir() or dst_p.is_symlink():
    raise SystemExit(1)
for item in src_p.rglob("*"):
    if not item.is_file():
        continue
    if "__pycache__" in item.parts or item.name in {".DS_Store", "test_scenarios.yaml"}:
        continue
    rel = item.relative_to(src_p)
    target = dst_p / rel
    if not target.is_file() or target.is_symlink() or target.stat().st_size == 0:
        raise SystemExit(1)
raise SystemExit(0)
PY
}

check_flat_runtime() {
  local label="$1"
  local base_dir="$2"
  local required="$3"
  local missing=0
  local present=0

  for rel in "${FLAT_SKILL_REL_PATHS[@]}"; do
    local sname
    sname="$(basename "$rel")"
    if verify_installed_skill_tree "$REPO_ROOT/$rel" "$base_dir/$sname"; then
      echo "  [PRESENT] $base_dir/$sname"
      present=$((present + 1))
    else
      if [[ "$required" == "true" ]]; then
        echo "  [MISSING/INCOMPLETE] $base_dir/$sname"
      fi
      missing=$((missing + 1))
    fi
  done

  if [[ "$required" == "true" && "$missing" -gt 0 ]]; then
    return 1
  fi
  if [[ "$TARGET_EXPLICIT" == "false" && "$present" -gt 0 && "$missing" -gt 0 ]]; then
    echo "  [INCOMPLETE] $label has $present/7 skills ($missing missing)"
    return 1
  fi
  return 0
}

verify_pin_file() {
  local rf="$1"
  local required="$2"
  local max_bytes="${3:-0}"
  python3 - "$rf" "$required" "$ROUTER_BLOCK_FILE" "$max_bytes" <<'PY'
import pathlib
import re
import sys

START_TAG = "<!-- scientific-research-skills:start -->"
END_TAG = "<!-- scientific-research-skills:end -->"
p = pathlib.Path(sys.argv[1])
req = sys.argv[2] == "true"
expected_block = pathlib.Path(sys.argv[3]).read_text(encoding="utf-8").strip()
max_bytes = int(sys.argv[4])

if p.is_symlink() and not p.exists():
    print(f"  [DANGLING SYMLINK] {p}")
    raise SystemExit(1)

if not p.is_file():
    if req:
        print(f"  [MISSING PIN] {p}")
        raise SystemExit(1)
    raise SystemExit(0)

txt = p.read_text(encoding="utf-8", errors="ignore")
ns, ne = txt.count(START_TAG), txt.count(END_TAG)
if ns == 0 and ne == 0:
    sep = "\n\n---\n\n" if txt.strip() else ""
    projected_len = len((txt.rstrip() + sep + expected_block + "\n").encode("utf-8"))
    if max_bytes > 0 and projected_len > max_bytes:
        print(f"  [SKIPPED BY CAP] {p} (projected {projected_len} B > {max_bytes} B cap)")
        raise SystemExit(0)
    if req:
        print(f"  [MISSING PIN] {p}")
        raise SystemExit(1)
    raise SystemExit(0)

if ns != 1 or ne != 1 or txt.index(END_TAG) < txt.index(START_TAG):
    print(f"  [CORRUPT PIN] {p} (start={ns}, end={ne})")
    raise SystemExit(1)

s_idx = txt.index(START_TAG)
e_idx = txt.index(END_TAG) + len(END_TAG)
actual_block = txt[s_idx:e_idx].strip()
if actual_block != expected_block:
    print(f"  [STALE OR MODIFIED PIN] {p}")
    raise SystemExit(1)

if p.suffix == ".mdc":
    fm = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", txt, flags=re.DOTALL)
    if not fm or not re.search(r"(?m)^\s*alwaysApply\s*:\s*true\s*$", fm.group(1)):
        print(f"  [CORRUPT MDC] {p} (missing YAML frontmatter `alwaysApply: true`)")
        raise SystemExit(1)
print(f"  [PINNED] {p}")
PY
}

check_antigravity_plugin_integrity() {
  local pd="$1"
  local pname="$2"
  python3 - "$REPO_ROOT/plugins/$pname" "$pd" "$pname" <<'PY'
import json
import pathlib
import sys

src_plugin = pathlib.Path(sys.argv[1])
dst_plugin = pathlib.Path(sys.argv[2])
pname = sys.argv[3]

pj = dst_plugin / "plugin.json"
if not pj.is_file() or pj.is_symlink():
    raise SystemExit(1)
try:
    src_meta = json.loads((src_plugin / "plugin.json").read_text(encoding="utf-8"))
    dst_meta = json.loads(pj.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(1)
if dst_meta.get("name") != pname or dst_meta.get("version") != src_meta.get("version"):
    raise SystemExit(1)

for item in src_plugin.rglob("*"):
    if not item.is_file():
        continue
    if "__pycache__" in item.parts or item.name in {".DS_Store", "test_scenarios.yaml"}:
        continue
    rel = item.relative_to(src_plugin)
    target = dst_plugin / rel
    if not target.is_file() or target.is_symlink() or target.stat().st_size == 0:
        raise SystemExit(1)
raise SystemExit(0)
PY
}

install_claude_agents() {
  local src_agents="$REPO_ROOT/.claude-plugin/agents"
  local dest_agents="$HOME/.claude/agents"
  [[ -d "$src_agents" ]] || return 0
  mkdir -p "$dest_agents"
  local legacy_srs
  for legacy_srs in "srs-blind-referee.md" "srs-evidence-extractor.md" "srs-synthesizer.md"; do
    local legacy_f="$dest_agents/$legacy_srs"
    if [[ -f "$legacy_f" && ! -L "$legacy_f" ]] && grep -q "scientific-research-skills-managed" "$legacy_f" 2>/dev/null; then
      rm -f "$legacy_f"
    fi
  done
  for af in "$src_agents/"*.md; do
    [[ -f "$af" ]] || continue
    local aname target_f tmp_f
    aname="$(basename "$af")"
    target_f="$dest_agents/$aname"
    if [[ ( -e "$target_f" || -L "$target_f" ) && "$FORCE_OVERWRITE" != "true" ]]; then
      if [[ -L "$target_f" ]] || ! grep -q "scientific-research-skills-managed" "$target_f" 2>/dev/null; then
        echo "[claude] ERROR: Refusing to overwrite unmanaged or symlinked agent file: $target_f (pass --force to replace)" >&2
        exit 1
      fi
    fi
    tmp_f="$dest_agents/.srs_agent_${aname}_$$"
    STAGE_TRACKER+=("$tmp_f")
    cp "$af" "$tmp_f"
    mv "$tmp_f" "$target_f"
    echo "[claude] Synced subagent -> $target_f"
  done
}

check_claude_agents() {
  local dest_agents="$HOME/.claude/agents"
  local required="$1"
  local missing=0
  for af in "$REPO_ROOT/.claude-plugin/agents/"*.md; do
    [[ -f "$af" ]] || continue
    local aname
    aname="$(basename "$af")"
    if [[ -s "$dest_agents/$aname" && ! -L "$dest_agents/$aname" ]]; then
      echo "  [PRESENT] $dest_agents/$aname"
    else
      [[ "$required" == "true" ]] && echo "  [MISSING] $dest_agents/$aname"
      missing=$((missing + 1))
    fi
  done
  if [[ "$required" == "true" && "$missing" -gt 0 ]]; then
    return 1
  fi
  return 0
}

run_health_check() {
  local failures=0

  echo "=== Prerequisites ==="
  if command -v uv >/dev/null 2>&1; then
    echo "  [OK] uv: $(uv --version)"
  else
    echo "  [WARN] uv not found on PATH (install: curl -LsSf https://astral.sh/uv/install.sh | sh)"
    failures=$((failures + 1))
  fi

  echo "=== Installed Locations ==="
  local req_anty="false" req_gem="false" req_claude="false" req_codex="false" req_cursor="false"
  if [[ "$TARGET_EXPLICIT" == "true" ]]; then
    case "$TARGET" in
      antigravity) req_anty="true" ;;
      gemini) req_gem="true" ;;
      claude) req_claude="true" ;;
      codex) req_codex="true" ;;
      cursor) req_cursor="true" ;;
      all) req_anty="true"; req_gem="true"; req_claude="true"; req_codex="true"; req_cursor="true" ;;
      *) echo "Unsupported target: $TARGET" >&2; exit 1 ;;
    esac
  else
    req_anty="true"
  fi

  local anty_present=0 anty_missing=0
  for p in "${PLUGINS[@]}"; do
    local pd="$HOME/.gemini/config/plugins/$p"
    if check_antigravity_plugin_integrity "$pd" "$p"; then
      echo "  [PRESENT] $pd"
      anty_present=$((anty_present + 1))
    else
      [[ "$req_anty" == "true" ]] && echo "  [MISSING/INCOMPLETE] $pd"
      anty_missing=$((anty_missing + 1))
    fi
  done
  if [[ "$req_anty" == "true" && "$anty_missing" -gt 0 ]]; then
    failures=$((failures + 1))
  elif [[ "$TARGET_EXPLICIT" == "false" && "$anty_present" -gt 0 && "$anty_missing" -gt 0 ]]; then
    failures=$((failures + 1))
  fi

  if [[ "$TARGET_EXPLICIT" == "false" || "$req_gem" == "true" ]]; then
    check_flat_runtime "gemini" "$HOME/.gemini/skills" "$req_gem" || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_claude" == "true" ]]; then
    check_flat_runtime "claude" "$HOME/.claude/skills" "$req_claude" || failures=$((failures + 1))
    check_claude_agents "$req_claude" || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_codex" == "true" ]]; then
    check_flat_runtime "codex" "$HOME/.codex/skills" "$req_codex" || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_cursor" == "true" ]]; then
    check_flat_runtime "cursor" "$HOME/.cursor/skills" "$req_cursor" || failures=$((failures + 1))
  fi

  echo "=== Global Always-On Router Pin State ==="
  local pin_anty="false" pin_gem="false" pin_claude="false" pin_codex="false" pin_cursor="false"
  if [[ "$PIN_GLOBAL" == "true" ]]; then
    pin_anty="$req_anty"; pin_gem="$req_gem"; pin_claude="$req_claude"; pin_codex="$req_codex"; pin_cursor="$req_cursor"
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_anty" == "true" ]]; then
    verify_pin_file "$HOME/.gemini/config/rules/AGENTS.md" "$pin_anty" 24000 || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_gem" == "true" ]]; then
    verify_pin_file "$HOME/.gemini/GEMINI.md" "$pin_gem" 0 || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_claude" == "true" ]]; then
    verify_pin_file "$HOME/.claude/CLAUDE.md" "$pin_claude" 0 || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_codex" == "true" ]]; then
    verify_pin_file "$HOME/.codex/AGENTS.md" "$pin_codex" 32768 || failures=$((failures + 1))
  fi
  if [[ "$TARGET_EXPLICIT" == "false" || "$req_cursor" == "true" ]]; then
    verify_pin_file "$HOME/.cursor/rules/scientific-research-skills.mdc" "$pin_cursor" 0 || failures=$((failures + 1))
  fi

  if [[ "$failures" -gt 0 ]]; then
    exit 1
  fi
  exit 0
}

if [[ "$MODE" == "check" ]]; then
  run_health_check
fi

install_antigravity() {
  local dest="$HOME/.gemini/config/plugins"
  for p in "${PLUGINS[@]}"; do
    atomic_sync_dir "antigravity" "$REPO_ROOT/plugins/$p" "$dest" "$p"
    echo "[antigravity] Synced plugin -> $dest/$p"
  done
  if [[ "$PIN_GLOBAL" == "true" ]]; then
    upsert_router_block "antigravity" "$HOME/.gemini/config/rules/AGENTS.md" 24000 "false"
  fi
}

install_flat_skills() {
  local label="$1"
  local dest="$2"
  for rel in "${FLAT_SKILL_REL_PATHS[@]}"; do
    local sname
    sname="$(basename "$rel")"
    atomic_sync_dir "$label" "$REPO_ROOT/$rel" "$dest" "$sname"
    echo "[$label] Synced skill -> $dest/$sname"
  done
}

case "$TARGET" in
  antigravity)
    install_antigravity
    ;;
  gemini)
    install_flat_skills "gemini" "$HOME/.gemini/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "gemini" "$HOME/.gemini/GEMINI.md" 0 "false"
    fi
    ;;
  claude)
    install_flat_skills "claude" "$HOME/.claude/skills"
    install_claude_agents
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "claude" "$HOME/.claude/CLAUDE.md" 0 "false"
    fi
    ;;
  codex)
    install_flat_skills "codex" "$HOME/.codex/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "codex" "$HOME/.codex/AGENTS.md" 32768 "false"
    fi
    ;;
  cursor)
    install_flat_skills "cursor" "$HOME/.cursor/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "cursor" "$HOME/.cursor/rules/scientific-research-skills.mdc" 0 "true"
    fi
    ;;
  all)
    install_antigravity
    install_flat_skills "gemini" "$HOME/.gemini/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "gemini" "$HOME/.gemini/GEMINI.md" 0 "false"
    fi
    install_flat_skills "claude" "$HOME/.claude/skills"
    install_claude_agents
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "claude" "$HOME/.claude/CLAUDE.md" 0 "false"
    fi
    install_flat_skills "codex" "$HOME/.codex/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "codex" "$HOME/.codex/AGENTS.md" 32768 "false"
    fi
    install_flat_skills "cursor" "$HOME/.cursor/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "cursor" "$HOME/.cursor/rules/scientific-research-skills.mdc" 0 "true"
    fi
    ;;
  *)
    echo "Unsupported target: $TARGET" >&2
    usage
    exit 1
    ;;
esac

echo "Done."
