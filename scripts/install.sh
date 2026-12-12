#!/usr/bin/env bash
set -euo pipefail

# Cross-Agent Installer, Global Pinner & Health Check Script for Crucis (https://github.com/lrgthu/crucis)
# Supports: Antigravity, Gemini CLI, Claude Code, Codex CLI, and Cursor.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="antigravity"
TARGET_EXPLICIT="false"
MODE="install"
PIN_GLOBAL="false"
FORCE_OVERWRITE="false"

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

case "$TARGET" in
  antigravity|gemini|claude|codex|cursor|all) ;;
  *) echo "Unsupported target: $TARGET" >&2; exit 1 ;;
esac

# The helper preflights every destination and stages only pack_runtime's inventory.
# Keep one private transaction directory on the destination filesystem. Journal
# paths as NUL-delimited records, then keep parallel arrays for reverse rollback.
if [[ -z "${HOME:-}" || "$HOME" != /* || ! -d "$HOME" || -L "$HOME" ]]; then
  echo "Expected a real, absolute HOME directory" >&2
  exit 1
fi
if [[ "$MODE" == check ]]; then
  command -v uv >/dev/null || { echo "[MISSING] uv" >&2; exit 1; }
  echo "[OK] uv: $(uv --version)"
fi

batch=""
locked=false
lock="$HOME/.crucis-install.lock"
committed=false
destinations=()
backups=()
stages=()
created=()
count=0

cleanup_staging() {
  local rc=$? i dest backup stage
  trap - EXIT
  trap '' INT TERM
  set +e
  if [[ "$committed" != true ]]; then
    for ((i=count-1; i>=0; i--)); do
      dest="${destinations[i]}"
      backup="${backups[i]}"
      stage="${stages[i]}"
      # The journal precedes both renames. A missing stage means we
      # published this item, even if interrupted immediately after mv.
      if [[ ! -e "$stage" && ! -L "$stage" && ( -e "$dest" || -L "$dest" ) ]]; then
        mv "$dest" "$stage" || { rc=1; continue; }
      fi
      if [[ -e "$backup" || -L "$backup" ]]; then
        mv "$backup" "$dest" || rc=1
      fi
    done
    # Only remove empty ancestors that this install created.
    for ((i=${#created[@]}-1; i>=0; i--)); do
      rmdir "${created[i]}" 2>/dev/null || true
    done
  fi
  if [[ -n "$batch" ]]; then
    if [[ "$committed" != true && -n "$(ls -A "$batch/backup" 2>/dev/null)" ]]; then
      echo "Rollback incomplete. Backups retained in $batch/backup" >&2
      rc=1
    else
      rm -rf "$batch"
    fi
  fi
  if [[ "$locked" == true ]]; then rmdir "$lock"; fi
  exit "$rc"
}
trap cleanup_staging EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ "$MODE" == install ]]; then
  mkdir "$lock" || { echo "Another installation may be active: $lock" >&2; exit 1; }
  locked=true
fi
batch="$(mktemp -d "$HOME/.crucis-batch.XXXXXXXX")"
mkdir "$batch/stage" "$batch/backup"
python3 -B "$REPO_ROOT/scripts/install_runtime.py" "$batch" "$TARGET" "$TARGET_EXPLICIT" \
  "$MODE" "$PIN_GLOBAL" "$FORCE_OVERWRITE"

if [[ "$MODE" == install ]]; then
  while IFS= read -r -d '' parent; do
    mkdir "$parent"
    created+=("$parent")
  done < "$batch/parents"
  while IFS= read -r -d '' dest; do
    stage="$batch/stage/$count"
    backup="$batch/backup/$count"
    destinations+=("$dest")
    backups+=("$backup")
    stages+=("$stage")
    count=$((count+1))
    if [[ -e "$dest" || -L "$dest" ]]; then
      mv "$dest" "$backup"
    fi
    mv "$stage" "$dest"
    echo "[SYNCED] $dest"
  done < "$batch/plan"
  echo "Done."
fi
committed=true
