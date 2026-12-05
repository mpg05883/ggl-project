"""Tests for the `.codex/hooks/wrap_comments_engine.py` hook."""

import importlib.util
from pathlib import Path

import pytest

HOOK = (
    Path(__file__).parents[2] / ".codex" / "hooks" / "wrap_comments_engine.py"
)
spec = importlib.util.spec_from_file_location("wrap_comments", HOOK)
wrap_comments = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wrap_comments)
wrap = wrap_comments.wrap_source

LONG = " ".join(["word"] * 20)

SAMPLES = [
    f"# {LONG}\nx = 1\n",
    (
        f'def f(a):\n    """{LONG}\n\n'
        f'    Args:\n        a (int): {LONG}\n    """\n'
    ),
    f'class C:\n    """{LONG}"""\n',
    "# See https://example.com/" + "a" * 80 + "\n",
]


def lines_over(text: str) -> list[str]:
    return [
        line for line in text.splitlines() if len(line) > wrap_comments.WIDTH
    ]


def test_wraps_comment_with_same_marker():
    out = wrap(f"    # {LONG}\n")
    assert not lines_over(out)
    assert all(line.startswith("    # ") for line in out.splitlines())


def test_indents_args_continuation_one_level():
    out = wrap(SAMPLES[1]).splitlines()
    start = out.index("    Args:")
    assert out[start + 1].startswith("        a (int): word")
    assert out[start + 2].startswith("            word")
    assert not lines_over("\n".join(out))


def test_makes_docstring_triple_quoted():
    src = "def f():\n    'Docstring.'\n"
    assert wrap(src) == 'def f():\n    """Docstring."""\n'


@pytest.mark.parametrize(
    "src",
    [
        f"x = 1  # inline {LONG}\n",
        "# result = function_name(argument_one, argument_two,"
        " argument_three, argument_four)\n",
        f'def f():\n    """Doc.\n\n    >>> f({"1, " * 30})\n    """\n',
        "# |" + " col |" * 15 + "\n",
        f"# noqa: E501 {LONG}\n",
    ],
)
def test_leaves_code_tables_and_pragmas(src):
    assert wrap(src) == src


def test_keeps_long_token_whole():
    out = wrap(SAMPLES[3])
    assert "# https://example.com/" + "a" * 80 in out


@pytest.mark.parametrize("src", SAMPLES)
def test_is_idempotent(src):
    once = wrap(src)
    assert wrap(once) == once


def test_keeps_crlf_line_endings(tmp_path):
    path = tmp_path / "crlf.py"
    path.write_bytes(f"# {LONG}\r\nx = 1\r\n".encode())
    assert wrap_comments.wrap_file(path)
    data = path.read_bytes()
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
