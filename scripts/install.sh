#!/usr/bin/env bash
set -euo pipefail

# Cross-Agent Installer, Global Pinner & Health Check Script for scientific-research-skills
# Supports: Antigravity, Gemini CLI, Claude Code, Codex CLI, and Cursor.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROUTER_BLOCK_FILE="$REPO_ROOT/rules/GLOBAL_RESEARCH_ROUTER.md"
MANAGED_MARKER=".scientific-research-skills-managed"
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
                     (~/.gemini/config/rules/AGENTS.md, ~/.gemini/GEMINI.md, ~/.claude/CLAUDE.md, ~/.codex/AGENTS.md)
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
import pathlib
import re
import sys

label, rule_path_s, block_path_s, max_bytes_s = sys.argv[1:5]
rule_path = pathlib.Path(rule_path_s)
block = pathlib.Path(block_path_s).read_text(encoding="utf-8").strip()
max_bytes = int(max_bytes_s)

existing = rule_path.read_text(encoding="utf-8") if rule_path.exists() else ""
pattern = re.compile(
    r"<!-- scientific-research-skills:start -->.*?<!-- scientific-research-skills:end -->",
    re.DOTALL,
)

if pattern.search(existing):
    updated = pattern.sub(lambda _m: block, existing)
else:
    sep = "\n\n---\n\n" if existing.strip() else ""
    updated = existing.rstrip() + sep + block + "\n"

encoded_len = len(updated.encode("utf-8"))
if max_bytes > 0 and encoded_len > max_bytes:
    print(
        f"[{label}] Skipped modifying {rule_path} ({encoded_len} B > {max_bytes} B cap; "
        "skills remain globally available via skills directory)."
    )
    raise SystemExit(0)

tmp_path = rule_path.with_suffix(rule_path.suffix + ".tmp")
tmp_path.write_text(updated, encoding="utf-8")
tmp_path.replace(rule_path)
print(f"[{label}] Pinned global research router -> {rule_path} ({encoded_len} bytes)")
PY
}

is_known_existing_dir() {
  local dir_path="$1"
  local expected_name="$2"
  if [[ -f "$dir_path/$MANAGED_MARKER" ]]; then
    return 0
  fi
  if [[ -f "$dir_path/plugin.json" ]] && grep -q "\"name\"[[:space:]]*:[[:space:]]*\"$expected_name\"" "$dir_path/plugin.json"; then
    return 0
  fi
  if [[ -f "$dir_path/SKILL.md" ]] && grep -q "^name:[[:space:]]*$expected_name[[:space:]]*$" "$dir_path/SKILL.md"; then
    return 0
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
  if [[ -e "$final_dir" && "$FORCE_OVERWRITE" != "true" ]]; then
    if ! is_known_existing_dir "$final_dir" "$item_name"; then
      echo "[$label] ERROR: Refusing to overwrite unmanaged existing path: $final_dir (pass --force to replace)" >&2
      exit 1
    fi
  fi

  local stage_dir="$dest_parent/.srs_stage_${item_name}_$$"
  local backup_dir="$dest_parent/.srs_prev_${item_name}_$$"
  rm -rf "$stage_dir" "$backup_dir"
  cp -R "$src_dir" "$stage_dir"
  find "$stage_dir" -name "__pycache__" -type d -prune -exec rm -rf {} +
  printf "scientific-research-skills\n" > "$stage_dir/$MANAGED_MARKER"

  if [[ -e "$final_dir" ]]; then
    mv "$final_dir" "$backup_dir"
  fi
  if mv "$stage_dir" "$final_dir"; then
    rm -rf "$backup_dir"
  else
    if [[ -e "$backup_dir" ]]; then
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

  for pair in \
    "gemini:$HOME/.gemini/skills:$req_gem" \
    "claude:$HOME/.claude/skills:$req_claude" \
    "codex:$HOME/.codex/skills:$req_codex" \
    "cursor:$HOME/.cursor/skills:$req_cursor"; do
    IFS=":" read -r lbl bdir req_flag <<< "$pair"
    if ! check_flat_runtime "$lbl" "$bdir" "$req_flag"; then
      failures=$((failures + 1))
    elif [[ -f "$bdir/scientific-ideation/SKILL.md" ]]; then
      any_runtime_present=1
    fi
  done

  if [[ "$TARGET_EXPLICIT" == "false" && "$any_runtime_present" -eq 0 ]]; then
    echo "  [MISSING] Zero complete skill runtimes installed"
    failures=$((failures + 1))
  fi

  echo "=== Global Always-On Router Pin State ==="
  for rf in \
    "$HOME/.gemini/config/rules/AGENTS.md" \
    "$HOME/.gemini/GEMINI.md" \
    "$HOME/.claude/CLAUDE.md" \
    "$HOME/.codex/AGENTS.md"; do
    if [[ -f "$rf" ]] && grep -q "<!-- scientific-research-skills:start -->" "$rf"; then
      if grep -q "<!-- scientific-research-skills:end -->" "$rf"; then
        echo "  [PINNED] $rf"
      else
        echo "  [CORRUPT PIN] $rf (missing end marker)"
        failures=$((failures + 1))
      fi
    fi
  done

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
      mkdir -p "$HOME/.cursor/rules"
      cp "$ROUTER_BLOCK_FILE" "$HOME/.cursor/rules/scientific-research-skills.mdc"
      echo "[cursor] Wrote global router rule -> $HOME/.cursor/rules/scientific-research-skills.mdc"
    fi
    ;;
  all)
    install_antigravity
    install_flat_skills "gemini" "$HOME/.gemini/skills"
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
      mkdir -p "$HOME/.cursor/rules"
      cp "$ROUTER_BLOCK_FILE" "$HOME/.cursor/rules/scientific-research-skills.mdc"
      echo "[cursor] Wrote global router rule -> $HOME/.cursor/rules/scientific-research-skills.mdc"
    fi
    ;;
  *)
    echo "Unsupported target: $TARGET" >&2
    usage
    exit 1
    ;;
esac

echo "Done."
