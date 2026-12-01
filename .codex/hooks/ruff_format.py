"""Format edited Python files with the checkout's Ruff on Windows or Unix."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def edited_paths(payload: dict) -> list[Path]:
    """Read file edits and apply_patch destinations.

    Inspect only the reported paths without scanning the repository.
    """
    tool_input = payload.get("tool_input") or {}
    paths = []
    if isinstance(tool_input.get("file_path"), str):
        paths.append(tool_input["file_path"])
    patch = tool_input.get("command", tool_input.get("patch", ""))
    if isinstance(patch, str):
        for line in patch.splitlines():
            for prefix in (
                "*** Add File: ",
                "*** Update File: ",
                "*** Move to: ",
            ):
                if line.startswith(prefix):
                    paths.append(line[len(prefix) :])
    cwd = Path(payload.get("cwd") or PROJECT_ROOT)
    result = []
    for name in paths:
        path = Path(name)
        if not path.is_absolute():
            path = cwd / path
        path = path.resolve()
        if not path.is_relative_to(PROJECT_ROOT):
            continue
        if path.is_relative_to(PROJECT_ROOT / "data"):
            continue
        if path.suffix == ".py" and path.is_file() and path not in result:
            result.append(path)
    return result


def ruff_prefix() -> list[str] | None:
    """Prefer the project environment and never install dependencies."""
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
        paths = edited_paths(json.load(sys.stdin))
    except (ValueError, AttributeError, TypeError, OSError):
        return 0
    if not paths:
        return 0
    ruff = ruff_prefix()
    if ruff is None:
        print("ruff_format: Ruff not found, skipping", file=sys.stderr)
        return 0
    try:
        result = subprocess.run(
            [*ruff, "format", *map(str, paths)],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        print(f"ruff_format: {exc}, skipping", file=sys.stderr)
        return 0
    if result.returncode:
        print(result.stdout + result.stderr, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
