"""PostToolUse hook: fail when an edited Python file breaks the 79-char limit.

Codex passes the tool call as JSON on stdin. Exit code 2 sends the
Ruff output back to Codex so it can fix violations in the same turn.
Anything unexpected (bad input, no ruff) only warns, so edits are never
blocked by a broken hook.
"""

import json
import subprocess
import sys

from ruff_format import PROJECT_ROOT, edited_paths, ruff_prefix

RULES = "E501,W505"


def main() -> int:
    try:
        paths = edited_paths(json.load(sys.stdin))
    except (ValueError, AttributeError, TypeError, OSError) as exc:
        print(
            f"check_line_length: ignoring malformed input: {exc}",
            file=sys.stderr,
        )
        return 0

    if not paths:
        return 0

    ruff = ruff_prefix()
    if ruff is None:
        print("check_line_length: ruff not found, skipping", file=sys.stderr)
        return 0
    cmd = [
        *ruff,
        "check",
        "--select",
        RULES,
        "--line-length",
        "79",
        "--config",
        "lint.pycodestyle.max-doc-length=79",
        *map(str, paths),
    ]

    try:
        result = subprocess.run(
            cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, check=False
        )
    except OSError as exc:
        print(f"check_line_length: could not run ruff: {exc}", file=sys.stderr)
        return 0

    if result.returncode == 0:
        return 0
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 1:
        # 2+ means ruff itself failed (e.g. not installed in the venv).
        print(
            f"check_line_length: ruff failed, skipping:\n{output}",
            file=sys.stderr,
        )
        return 0
    print(
        f"Line-length violations in {', '.join(map(str, paths))} "
        f"(limit 79; rewrap, don't shorten):\n{output}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
