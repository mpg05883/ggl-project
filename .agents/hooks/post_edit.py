"""PostToolUse hook: format, rewrap comments, and check line length.

Antigravity passes the completed ``edit_file`` or ``write_file`` tool call
as camelCase JSON on stdin and reads a JSON object from stdout. For Python
files inside the repository (excluding ``data/``), this runs Ruff format,
rewraps docstrings and comments via ``.claude/hooks/wrap_comments.py``,
and checks ``E501,W505`` at 79 characters. Violations are returned via
``overwriteResult`` so the agent fixes them in the same turn.
"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WRAP_COMMENTS_PATH = PROJECT_ROOT / ".claude/hooks/wrap_comments.py"
RULES = "E501,W505"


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


def edited_path(payload: object) -> Path | None:
    """Return the edited Python file path if eligible, else None."""
    if not isinstance(payload, dict) or payload.get("error"):
        return None
    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return None
    args = tool_call.get("args")
    if not isinstance(args, dict):
        return None
    raw_path = args.get("Path") or args.get("path") or args.get("file_path")
    if not isinstance(raw_path, str) or not raw_path:
        return None

    cwd = Path(payload.get("cwd") or PROJECT_ROOT)
    path = Path(raw_path)
    if not path.is_absolute():
        path = cwd / path
    try:
        path = path.resolve()
    except OSError:
        return None
    if not path.is_relative_to(PROJECT_ROOT):
        return None
    if path.is_relative_to(PROJECT_ROOT / "data"):
        return None
    if path.suffix != ".py" or not path.is_file():
        return None
    return path


def wrap_comments(path: Path) -> None:
    """Rewrap docstrings and standalone comments in ``path``."""
    if not WRAP_COMMENTS_PATH.is_file():
        return
    spec = importlib.util.spec_from_file_location(
        "claude_wrap_comments", WRAP_COMMENTS_PATH
    )
    if spec is None or spec.loader is None:
        return
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.wrap_file(path)


def emit(response: dict[str, str]) -> int:
    """Write the JSON hook response to stdout and return exit code 0."""
    print(json.dumps(response))
    return 0


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError) as exc:
        print(
            f"post_edit: ignoring malformed input: {exc}",
            file=sys.stderr,
        )
        return emit({})

    path = edited_path(payload)
    if path is None:
        return emit({})

    ruff = ruff_prefix()
    if ruff is not None:
        try:
            fmt = subprocess.run(
                [*ruff, "format", str(path)],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if fmt.returncode:
                print(fmt.stdout + fmt.stderr, file=sys.stderr)
        except OSError as exc:
            print(f"post_edit: ruff format failed: {exc}", file=sys.stderr)

    try:
        wrap_comments(path)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"post_edit: wrap_comments failed: {exc}", file=sys.stderr)

    if ruff is None:
        print("post_edit: ruff not found, skipping check", file=sys.stderr)
        return emit({})

    cmd = [
        *ruff,
        "check",
        "--select",
        RULES,
        "--line-length",
        "79",
        "--config",
        "lint.pycodestyle.max-doc-length=79",
        str(path),
    ]
    try:
        result = subprocess.run(
            cmd,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as exc:
        print(f"post_edit: could not run ruff: {exc}", file=sys.stderr)
        return emit({})

    if result.returncode == 0:
        return emit({})
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 1:
        print(f"post_edit: ruff failed, skipping:\n{output}", file=sys.stderr)
        return emit({})

    message = (
        f"Edit succeeded, but line-length violations remain in {path} "
        f"(limit 79; rewrap, don't shorten):\n{output}"
    )
    return emit({"overwriteResult": message})


if __name__ == "__main__":
    sys.exit(main())
