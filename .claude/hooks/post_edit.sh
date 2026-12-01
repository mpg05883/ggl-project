#!/bin/bash
# Run the edit hooks in order: format, rewrap, then check the length.
# Claude Code runs the hooks of one matcher in parallel, so they are
# chained here to stop them from racing on the same file.
input=$(cat)
dir="$CLAUDE_PROJECT_DIR/.claude/hooks"
printf '%s' "$input" | bash "$dir/ruff-format.sh"
printf '%s' "$input" | python "$dir/wrap_comments.py"
# Exit code 2 from the check sends violations back to Claude.
printf '%s' "$input" | python "$dir/check_line_length.py"
