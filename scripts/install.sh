#!/usr/bin/env bash
set -euo pipefail

# Cross-Agent Installer, Global Pinner & Health Check Script for scientific-research-skills
# Supports: Antigravity, Gemini CLI, Claude Code, Codex CLI, and Cursor.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROUTER_BLOCK_FILE="$REPO_ROOT/rules/GLOBAL_RESEARCH_ROUTER.md"
MANAGED_MARKER=".scientific-research-skills-managed"
REPO_CANONICAL_URL="https://github.com/lrgthu/scientific-research-skills"
TARGET="antigravity"
TARGET_EXPLICIT="false"
MODE="install"
PIN_GLOBAL="false"
FORCE_OVERWRITE="false"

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
  --pin-global, -p   Pin the Default Scientific Research Router into global Always-On rules
                     (~/.gemini/config/rules/AGENTS.md, ~/.gemini/GEMINI.md, ~/.claude/CLAUDE.md, ~/.codex/AGENTS.md, ~/.cursor/rules/)
  --force, -f        Overwrite an existing target directory even if unmanaged
  --check, -c        Verify prerequisites (uv), installed plugins/skills, and global pin state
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

  mkdir -p "$(dirname "$rule_file")"
  python3 - "$label" "$rule_file" "$ROUTER_BLOCK_FILE" "$max_bytes" <<'PY'
import os
import pathlib
import stat
import sys
import tempfile

START_TAG = "<!-- scientific-research-skills:start -->"
END_TAG = "<!-- scientific-research-skills:end -->"

label, rule_path_s, block_path_s, max_bytes_s = sys.argv[1:5]
raw_path = pathlib.Path(rule_path_s)
target_path = raw_path.resolve() if raw_path.is_symlink() and raw_path.exists() else raw_path
target_path.parent.mkdir(parents=True, exist_ok=True)
block = pathlib.Path(block_path_s).read_text(encoding="utf-8").strip()
max_bytes = int(max_bytes_s)

existed = target_path.exists()
orig_mode = stat.S_IMODE(target_path.stat().st_mode) if existed else None
existing = target_path.read_text(encoding="utf-8") if existed else ""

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
    sep = "\n\n---\n\n" if existing.strip() else ""
    updated = existing.rstrip() + sep + block + "\n"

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

write_cursor_mdc() {
  local mdc_file="$HOME/.cursor/rules/scientific-research-skills.mdc"
  mkdir -p "$(dirname "$mdc_file")"
  {
    printf '%s\n' "---"
    printf '%s\n' "description: Unified Global Scientific Research Operating Protocol (Stages 0-3)"
    printf '%s\n' "globs:"
    printf '%s\n' "alwaysApply: true"
    printf '%s\n\n' "---"
    cat "$ROUTER_BLOCK_FILE"
  } > "$mdc_file"
  echo "[cursor] Wrote global router rule -> $mdc_file"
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
  if [[ -L "$dir_path" ]]; then
    return 1
  fi
  if [[ -f "$dir_path/$MANAGED_MARKER" ]] && grep -q "^scientific-research-skills$" "$dir_path/$MANAGED_MARKER"; then
    return 0
  fi
  # Legacy pre-v2.7 upgrade path: verify our exact repository URL or bundled signature script
  if [[ -f "$dir_path/plugin.json" ]] && grep -Fq "\"$REPO_CANONICAL_URL\"" "$dir_path/plugin.json"; then
    return 0
  fi
  local sig_script
  sig_script="$(skill_signature_script "$expected_name")"
  if [[ -n "$sig_script" && -f "$dir_path/SKILL.md" && -f "$dir_path/$sig_script" ]]; then
    if grep -q "^name:[[:space:]]*$expected_name[[:space:]]*$" "$dir_path/SKILL.md"; then
      return 0
    fi
  fi
  return 1
}

atomic_sync_dir() {
  local label="$1"
  local src_dir="$2"
  local dest_parent="$3"
  local item_name="$4"
  local final_dir="$dest_parent/$item_name"

  mkdir -p "$dest_parent"
  if [[ ( -e "$final_dir" || -L "$final_dir" ) && "$FORCE_OVERWRITE" != "true" ]]; then
    if ! is_known_existing_dir "$final_dir" "$item_name"; then
      echo "[$label] ERROR: Refusing to overwrite unmanaged or symlinked path: $final_dir (pass --force to replace)" >&2
      exit 1
    fi
  fi

  local stage_dir="$dest_parent/.srs_stage_${item_name}_$$"
  local backup_dir="$dest_parent/.srs_prev_${item_name}_$$"
  rm -rf "$stage_dir" "$backup_dir"
  cp -R "$src_dir" "$stage_dir"
  find "$stage_dir" -name "__pycache__" -type d -prune -exec rm -rf {} +
  printf "scientific-research-skills\n" > "$stage_dir/$MANAGED_MARKER"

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

check_flat_runtime() {
  local label="$1"
  local base_dir="$2"
  local required="$3"
  local missing=0
  local present=0

  for rel in "${FLAT_SKILL_REL_PATHS[@]}"; do
    local sname
    sname="$(basename "$rel")"
    if [[ -f "$base_dir/$sname/SKILL.md" ]]; then
      echo "  [PRESENT] $base_dir/$sname"
      present=$((present + 1))
    else
      if [[ "$required" == "true" ]]; then
        echo "  [MISSING] $base_dir/$sname"
      fi
      missing=$((missing + 1))
    fi
  done

  if [[ "$required" == "true" && "$missing" -gt 0 ]]; then
    return 1
  fi
  if [[ "$present" -gt 0 && "$missing" -gt 0 ]]; then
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
import sys

START_TAG = "<!-- scientific-research-skills:start -->"
END_TAG = "<!-- scientific-research-skills:end -->"
p = pathlib.Path(sys.argv[1])
req = sys.argv[2] == "true"
block_len = len(pathlib.Path(sys.argv[3]).read_text(encoding="utf-8").strip().encode("utf-8"))
max_bytes = int(sys.argv[4])
if not p.is_file():
    if req:
        print(f"  [MISSING PIN] {p}")
        raise SystemExit(1)
    raise SystemExit(0)
txt = p.read_text(encoding="utf-8", errors="ignore")
ns, ne = txt.count(START_TAG), txt.count(END_TAG)
if ns == 0 and ne == 0:
    if max_bytes > 0 and (len(txt.encode("utf-8")) + block_len + 8) > max_bytes:
        print(f"  [SKIPPED BY CAP] {p} (exceeds {max_bytes} B cap)")
        raise SystemExit(0)
    if req:
        print(f"  [MISSING PIN] {p}")
        raise SystemExit(1)
    raise SystemExit(0)
if ns != 1 or ne != 1 or txt.index(END_TAG) < txt.index(START_TAG):
    print(f"  [CORRUPT PIN] {p} (start={ns}, end={ne})")
    raise SystemExit(1)
if p.suffix == ".mdc" and "alwaysApply: true" not in txt:
    print(f"  [CORRUPT MDC] {p} (missing alwaysApply: true frontmatter)")
    raise SystemExit(1)
print(f"  [PINNED] {p}")
PY
}

run_health_check() {
  local failures=0
  local any_runtime_present=0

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
  fi

  local anty_present=0 anty_missing=0
  for p in "${PLUGINS[@]}"; do
    local pd="$HOME/.gemini/config/plugins/$p"
    if [[ -f "$pd/plugin.json" ]]; then
      echo "  [PRESENT] $pd"
      anty_present=$((anty_present + 1))
    else
      [[ "$req_anty" == "true" ]] && echo "  [MISSING] $pd"
      anty_missing=$((anty_missing + 1))
    fi
  done
  [[ "$anty_present" -eq "${#PLUGINS[@]}" ]] && any_runtime_present=1
  if [[ "$req_anty" == "true" && "$anty_missing" -gt 0 ]] || [[ "$anty_present" -gt 0 && "$anty_missing" -gt 0 ]]; then
    failures=$((failures + 1))
  fi

  if ! check_flat_runtime "gemini" "$HOME/.gemini/skills" "$req_gem"; then
    failures=$((failures + 1))
  elif [[ -f "$HOME/.gemini/skills/scientific-ideation/SKILL.md" ]]; then
    any_runtime_present=1
  fi

  if ! check_flat_runtime "claude" "$HOME/.claude/skills" "$req_claude"; then
    failures=$((failures + 1))
  elif [[ -f "$HOME/.claude/skills/scientific-ideation/SKILL.md" ]]; then
    any_runtime_present=1
  fi

  if ! check_flat_runtime "codex" "$HOME/.codex/skills" "$req_codex"; then
    failures=$((failures + 1))
  elif [[ -f "$HOME/.codex/skills/scientific-ideation/SKILL.md" ]]; then
    any_runtime_present=1
  fi

  if ! check_flat_runtime "cursor" "$HOME/.cursor/skills" "$req_cursor"; then
    failures=$((failures + 1))
  elif [[ -f "$HOME/.cursor/skills/scientific-ideation/SKILL.md" ]]; then
    any_runtime_present=1
  fi

  if [[ "$TARGET_EXPLICIT" == "false" && "$any_runtime_present" -eq 0 ]]; then
    echo "  [MISSING] Zero complete skill runtimes installed"
    failures=$((failures + 1))
  fi

  echo "=== Global Always-On Router Pin State ==="
  local pin_anty="false" pin_gem="false" pin_claude="false" pin_codex="false" pin_cursor="false"
  if [[ "$PIN_GLOBAL" == "true" ]]; then
    if [[ "$TARGET_EXPLICIT" == "true" ]]; then
      pin_anty="$req_anty"; pin_gem="$req_gem"; pin_claude="$req_claude"; pin_codex="$req_codex"; pin_cursor="$req_cursor"
    else
      pin_anty="true"
    fi
  fi
  verify_pin_file "$HOME/.gemini/config/rules/AGENTS.md" "$pin_anty" 24000 || failures=$((failures + 1))
  verify_pin_file "$HOME/.gemini/GEMINI.md" "$pin_gem" 0 || failures=$((failures + 1))
  verify_pin_file "$HOME/.claude/CLAUDE.md" "$pin_claude" 0 || failures=$((failures + 1))
  verify_pin_file "$HOME/.codex/AGENTS.md" "$pin_codex" 32768 || failures=$((failures + 1))
  verify_pin_file "$HOME/.cursor/rules/scientific-research-skills.mdc" "$pin_cursor" 0 || failures=$((failures + 1))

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
    upsert_router_block "antigravity" "$HOME/.gemini/config/rules/AGENTS.md" 24000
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
      upsert_router_block "gemini" "$HOME/.gemini/GEMINI.md" 0
    fi
    ;;
  claude)
    install_flat_skills "claude" "$HOME/.claude/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "claude" "$HOME/.claude/CLAUDE.md" 0
    fi
    ;;
  codex)
    install_flat_skills "codex" "$HOME/.codex/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "codex" "$HOME/.codex/AGENTS.md" 32768
    fi
    ;;
  cursor)
    install_flat_skills "cursor" "$HOME/.cursor/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      write_cursor_mdc
    fi
    ;;
  all)
    install_antigravity
    install_flat_skills "gemini" "$HOME/.gemini/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "gemini" "$HOME/.gemini/GEMINI.md" 0
    fi
    install_flat_skills "claude" "$HOME/.claude/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "claude" "$HOME/.claude/CLAUDE.md" 0
    fi
    install_flat_skills "codex" "$HOME/.codex/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      upsert_router_block "codex" "$HOME/.codex/AGENTS.md" 32768
    fi
    install_flat_skills "cursor" "$HOME/.cursor/skills"
    if [[ "$PIN_GLOBAL" == "true" ]]; then
      write_cursor_mdc
    fi
    ;;
  *)
    echo "Unsupported target: $TARGET" >&2
    usage
    exit 1
    ;;
esac

echo "Done."
