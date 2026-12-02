"""PreToolUse hook: run CI Ruff checks before Antigravity runs git commit.

Antigravity passes the tool call as camelCase JSON on stdin and reads a
JSON decision object from stdout. When a ``run_command`` call contains
``git commit``, this runs the same two Ruff checks as CI and returns
``{"decision": "deny", "reason": "..."}`` on failure. Non-commit commands
and unexpected hook errors return ``{"decision": "ask"}`` so normal
permission handling applies and work is never blocked by a broken hook.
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


def extract_command(payload: object) -> str:
    """Return the shell command string from an Antigravity PreToolUse input."""
    if not isinstance(payload, dict):
        return ""
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return ""
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return ""
    command = args.get("CommandLine") or args.get("command") or ""
    return command if isinstance(command, str) else ""


def emit(response: dict[str, str]) -> int:
    """Write the JSON hook response to stdout and return exit code 0."""
    print(json.dumps(response))
    return 0


def emit_pass() -> int:
    """Return a non-blocking decision so normal permission checks apply."""
    return emit({"decision": "ask"})


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return emit_pass()

    command = extract_command(payload)
    if not COMMIT.search(command):
        return emit_pass()

    ruff = ruff_prefix()
    if ruff is None:
        print("pre_commit_check: ruff not found, skipping", file=sys.stderr)
        return emit_pass()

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
            return emit_pass()
        if result.returncode != 0:
            output = (result.stdout + result.stderr).strip()
            failures.append(f"$ {' '.join(cmd)}\n{output}")

    if not failures:
        return emit_pass()

    reason = (
        "Commit blocked: fix these ruff errors, then commit again.\n\n"
        + "\n\n".join(failures)
    )
    return emit({"decision": "deny", "reason": reason})


if __name__ == "__main__":
    sys.exit(main())
