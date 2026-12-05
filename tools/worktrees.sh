#!/usr/bin/env bash
set -euo pipefail
# From root of clone: bash tools/worktrees.sh owner OR teammate
role="${1:-}"
case "$role" in
  owner) lanes=(generation exploration-ui) ;;
  teammate) lanes=(suspects interrogation-ui) ;;
  *) echo 'Usage: bash tools/worktrees.sh owner|teammate'; exit 1 ;;
esac
root="$(git rev-parse --show-toplevel)"
cd "$root"
git fetch origin
mkdir -p .worktrees
for lane in "${lanes[@]}"; do
  dest="$root/.worktrees/$lane"
  if [[ ! -d "$dest" ]]; then
    if git show-ref --verify --quiet "refs/heads/work/$lane"; then
      git worktree add "$dest" "work/$lane"
    else
      git worktree add --track -b "work/$lane" "$dest" "origin/work/$lane"
    fi
  fi
  if [[ -d "$root/course-reference" && ! -e "$dest/course-reference" ]]; then
    ln -s "$root/course-reference" "$dest/course-reference"
  fi
  printf 'Open %s in its own coding-agent session.\n' "$dest"
done
