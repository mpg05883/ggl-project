"""Format, wrap prose, then check lengths without concurrent hook races."""

import subprocess
import sys
from pathlib import Path


def main() -> int:
    payload = sys.stdin.read()
    for script in (
        "ruff_format.py",
        "wrap_comments.py",
        "check_line_length.py",
    ):
        try:
            result = subprocess.run(
                [sys.executable, str(Path(__file__).with_name(script))],
                input=payload,
                text=True,
                check=False,
            )
        except OSError as exc:
            print(f"post_edit: {exc}, skipping", file=sys.stderr)
            continue
        if result.returncode == 2:
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
