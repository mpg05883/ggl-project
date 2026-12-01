"""Run the CI Ruff checks before Codex executes git commit.

Codex sends hook input as JSON on stdin. Shell commands use
tool_input.command. Exit code 2 blocks the tool and sends stderr to Codex.
Other commands and hook setup problems exit 0, as in the Claude hook.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = re.compile(r"\bgit\s+(?:-\S+\s+(?:\S+\s+)?)*commit\b")
FORMAT_DIRS = ("src", "tests", "cli", "experiments")
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def ruff_prefix() -> list[str] | None:
    """Use the project Ruff first, without installing dependencies."""
    for relative in (".venv/Scripts/ruff.exe", ".venv/bin/ruff"):
        executable = PROJECT_ROOT / relative
        if executable.is_file():
            return [str(executable)]
    if shutil.which("uv"):
        return ["uv", "run", "--no-sync", "ruff"]
    if shutil.which("ruff"):
        return ["ruff"]
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        tool_input = payload.get("tool_input") or {}
        command = tool_input.get("command") or tool_input.get("cmd") or ""
    except (json.JSONDecodeError, AttributeError):
        return 0
    if isinstance(command, list) and all(
        isinstance(part, str) for part in command
    ):
        command = " ".join(command)
    if not isinstance(command, str) or not COMMIT.search(command):
        return 0

    ruff = ruff_prefix()
    if ruff is None:
        print("pre_commit_check: ruff not found, skipping", file=sys.stderr)
        return 0
    dirs = [d for d in FORMAT_DIRS if (PROJECT_ROOT / d).is_dir()]
    checks = [[*ruff, "check"], [*ruff, "format", "--check", *dirs]]

    failures = []
    for cmd in checks:
        try:
            result = subprocess.run(
                cmd,
                check=False,
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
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
