#!/usr/bin/env bash
# Short project status for the start of a Claude Code session. Local files only; never fails the session.
cd "$(git rev-parse --show-toplevel 2>/dev/null)" 2>/dev/null || exit 0
plan=docs/plans/2026-10-18-midpoint-plan.md
echo "== Project status ($(date +%F)) =="
echo "Git: $(git status -sb 2>/dev/null | head -1 | sed 's/^## //') | uncommitted files: $(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
echo "Last finished (reports/PROGRESS.md):"
grep '^- ' reports/PROGRESS.md 2>/dev/null | tail -3 | sed 's/^/  /'
echo "Not finished yet (plan tasks without a PROGRESS line):"
grep -E '^### Task [0-9]+:' "$plan" 2>/dev/null | while IFS= read -r line; do
  n=$(echo "$line" | sed -E 's/^### Task ([0-9]+):.*/\1/')
  if grep -qE "^- T$n " reports/PROGRESS.md 2>/dev/null; then
    grep -qE "^- T$n step" reports/PROGRESS.md && echo "  (partial) ${line#\#\#\# }"
  else
    echo "  ${line#\#\#\# }"
  fi
done | head -8
pending=$(grep -lE '^- Status: proposed *$' docs/decisions/[0-9][0-9][0-9][1-9]-*.md 2>/dev/null | xargs -n1 basename 2>/dev/null | tr '\n' ' ')
echo "Decisions waiting on you: ${pending:-none}"
