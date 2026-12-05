"""Wrap Codex edits with the repository's shared comment-wrapping engine."""

import importlib.util
import json
import sys

from ruff_format import PROJECT_ROOT, edited_paths


def main() -> int:
    try:
        paths = edited_paths(json.load(sys.stdin))
    except (ValueError, AttributeError, TypeError, OSError):
        return 0
    if not paths:
        return 0
    engine_path = PROJECT_ROOT / ".codex/hooks/wrap_comments_engine.py"
    try:
        spec = importlib.util.spec_from_file_location(
            "shared_comment_wrapper", engine_path
        )
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
    except (ImportError, OSError) as exc:
        print(f"wrap_comments: {exc}, skipping", file=sys.stderr)
        return 0
    for path in paths:
        try:
            engine.wrap_file(path)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"wrap_comments: skipping {path}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
