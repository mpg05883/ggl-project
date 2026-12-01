#!/bin/bash
# Claude Code passes the tool call as JSON on stdin.
file=$(python -c '
import json, sys
try:
    data = json.load(sys.stdin)
    print((data.get("tool_input") or {}).get("file_path") or "")
except (ValueError, AttributeError):
    pass
')

# Only format Python files that exist.
if [[ "$file" == *.py && -f "$file" ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv run ruff format "$file"
  elif command -v ruff >/dev/null 2>&1; then
    ruff format "$file"
  fi
fi
exit 0