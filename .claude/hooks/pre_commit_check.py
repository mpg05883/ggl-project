"""PreToolUse hook: run the CI ruff checks before Claude runs git commit.

Claude Code passes the tool call as JSON on stdin. For a Bash command that
contains `git commit`, this runs the same two checks as CI. Exit code 2
blocks the commit and sends the ruff output back to Claude. Any other
command, or any unexpected problem, exits 0 so work is never blocked by a
broken hook.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = re.compile(r"\bgit\s+(?:-\S+\s+(?:\S+\s+)?)*commit\b")
FORMAT_DIRS = ("src", "tests", "cli", "experiments")


def ruff_prefix() -> list[str] | None:
    """Return the ruff command prefix, or None when ruff is missing."""
    if shutil.which("uv"):
        return ["uv", "run", "ruff"]
    if shutil.which("ruff"):
        return ["ruff"]
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command") or ""
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not COMMIT.search(command):
        return 0

    ruff = ruff_prefix()
    if ruff is None:
        print("pre_commit_check: ruff not found, skipping", file=sys.stderr)
        return 0
    dirs = [d for d in FORMAT_DIRS if Path(d).is_dir()]
    checks = [[*ruff, "check"], [*ruff, "format", "--check", *dirs]]

    failures = []
    for cmd in checks:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
        except OSError as exc:
            print(f"pre_commit_check: {exc}, skipping", file=sys.stderr)
            return 0
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip()
            failures.append(f"$ {' '.join(cmd)}\n{output}")

    if not failures:
        return 0
    print(
        "Commit blocked: fix these ruff errors, then commit again.\n\n"
        + "\n\n".join(failures),
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
