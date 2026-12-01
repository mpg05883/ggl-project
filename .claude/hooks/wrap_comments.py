"""Rewrap docstrings and # comments in Python files to 79 characters.

Claude Code runs this as a PostToolUse hook and passes the tool call as
JSON on stdin. It can also run by hand on files:
``python .claude/hooks/wrap_comments.py path/to/file.py``.

The width counts the indentation, the ``#`` marker and the quotes. Only
paragraphs with a line over the limit are rewrapped. Code, inline
comments, code examples, tables and pragmas stay unchanged. A single
long token, such as a URL, stays whole and can run over the limit.
Single-quoted docstrings become triple-quoted. Errors only warn, so a
broken hook never blocks an edit.
"""

import ast
import io
import json
import re
import sys
import tokenize
from dataclasses import dataclass, field
from pathlib import Path

WIDTH = 79
TRIPLE = ('"""', "'''")
BULLET = re.compile(r"(?:[-*+]|\d+[.)])\s+")
# Args-style item, such as "name (int): text" inside a section.
NAMED_ITEM = re.compile(r"[\w.*]+(?:\s*\([^)]*\))?:\s+\S")
SECTION = re.compile(r"[A-Z][\w ]*:")
TABLE = re.compile(r"[|+]|=+(?:\s+=+)+$|-+(?:\s+-+)+$")
PRAGMA = re.compile(
    r"(?:noqa|type:|fmt:|pragma|pyright:|mypy:|ruff:|isort:|-\*-)"
)
CODE_CHARS = set("()[]{}=")


@dataclass
class Line:
    """One source line split into a fixed prefix and a text body."""

    prefix: str
    body: str

    @property
    def indent(self) -> int:
        return len(self.body) - len(self.body.lstrip(" "))

    def render(self) -> str:
        return (self.prefix + self.body).rstrip()


@dataclass
class Paragraph:
    """A run of lines to reflow as one block of words."""

    lines: list[Line]
    first_indent: int
    cont_indent: int
    cont_prefix: str
    words: list[str] = field(default_factory=list)


def looks_like_code(text: str) -> bool:
    """Return True if text parses as Python and has code punctuation."""
    if not CODE_CHARS & set(text):
        return False
    try:
        ast.parse(text)
    except SyntaxError:
        return False
    return True


def item_indent(body: str, named_items: bool) -> int | None:
    """Return the hanging indent if body starts a list or Args item."""
    text = body.lstrip(" ")
    indent = len(body) - len(text)
    match = BULLET.match(text)
    if match:
        return indent + match.end()
    if named_items and indent > 0 and NAMED_ITEM.match(text):
        return indent + 4
    return None


def wrap_words(par: Paragraph, closer: str) -> list[str]:
    """Greedily wrap the paragraph's words. Long words stay whole."""
    words = list(par.words)
    if closer:
        words[-1] += closer
    first = par.lines[0].prefix + " " * par.first_indent
    rest = par.cont_prefix + " " * par.cont_indent
    out, current, lead = [], "", first
    for word in words:
        candidate = f"{current} {word}" if current else word
        if current and len(lead + candidate) > WIDTH:
            out.append(lead + current)
            current, lead = word, rest
        else:
            current = candidate
    out.append(lead + current)
    return out


def reflow(
    lines: list[Line],
    cont_prefix: str,
    named_items: bool,
    closer: str = "",
) -> list[str]:
    """Rewrap the over-long paragraphs in lines and return new text.

    closer is text that must end the last line, such as the closing
    quotes of a docstring. It counts toward the width.
    """
    out: list[str] = []
    par: Paragraph | None = None
    verbatim_above: int | None = None  # After "::", keep deeper lines.
    in_doctest = in_fence = False

    def flush(is_last: bool = False) -> None:
        nonlocal par
        if par is None:
            return
        end = closer if is_last else ""
        rendered = [ln.render() for ln in par.lines]
        rendered[-1] += end
        if any(len(r) > WIDTH for r in rendered):
            out.extend(wrap_words(par, end))
        else:
            out.extend(rendered)
        par = None

    def keep(line: Line) -> None:
        flush()
        out.append(line.render())

    for line in lines:
        text = line.body.strip()
        if in_fence:
            in_fence = not text.startswith("```")
            keep(line)
            continue
        if not text:
            in_doctest = False
            keep(line)
            continue
        if verbatim_above is not None:
            if line.indent > verbatim_above:
                keep(line)
                continue
            verbatim_above = None
        if text.startswith("```"):
            in_fence = True
            keep(line)
            continue
        if text.startswith(">>>") or in_doctest:
            in_doctest = True
            keep(line)
            continue
        hang = item_indent(line.body, named_items)
        if hang is None and (
            SECTION.fullmatch(text)
            or TABLE.match(text)
            or text.startswith(".. ")
            or looks_like_code(text)
            or (par is not None and line.indent > par.cont_indent)
        ):
            keep(line)
            continue
        if hang is not None:
            flush()
            par = Paragraph([line], line.indent, hang, cont_prefix)
        elif par is not None and line.indent == par.cont_indent:
            par.lines.append(line)
        else:
            flush()
            par = Paragraph([line], line.indent, line.indent, cont_prefix)
        par.words.extend(text.split())
        if text.endswith("::"):
            verbatim_above = par.first_indent
            flush()
    if par is not None:
        flush(is_last=True)
    elif closer:
        out[-1] += closer
    return out


def docstring_nodes(tree: ast.AST) -> list[ast.Constant]:
    """Return the docstring nodes of the module, classes and
    functions."""
    kinds = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    nodes = []
    for node in ast.walk(tree):
        if not isinstance(node, kinds) or not node.body:
            continue
        first = node.body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            nodes.append(first.value)
    return nodes


def split_literal(raw: str) -> tuple[str, str, str] | None:
    """Split a string literal into (prefix and opener, content,
    closer)."""
    match = re.match(r"([rRuU]?)('''|\"\"\"|'|\")", raw)
    if not match or not raw.endswith(match.group(2)):
        return None
    quote = match.group(2)
    content = raw[match.end() : len(raw) - len(quote)]
    if len(quote) == 1:
        # Make it triple-quoted, unless the content would break that.
        if "\n" in raw or '"' in content or "\\" in content:
            return None
        quote = '"""'
    return match.group(1) + quote, content, quote


def wrap_docstring(src: list[str], node: ast.Constant) -> list[str] | None:
    """Return the rewrapped lines of one docstring, or None to skip."""
    start, end = node.lineno - 1, node.end_lineno - 1
    col, end_col = node.col_offset, node.end_col_offset
    indent = src[start][:col]
    if indent.strip() or src[end][end_col:].strip():
        return None
    raw = "\n".join(src[start : end + 1])[col:]
    raw = raw[: len(raw) - (len(src[end]) - end_col)]
    parts = split_literal(raw)
    if parts is None:
        return None
    opener, content, closer = parts
    body = content.split("\n")
    lines = [Line(indent + opener, body[0])]
    for text in body[1:]:
        if text.startswith(indent):
            lines.append(Line(indent, text[len(indent) :]))
        else:
            lines.append(Line("", text))
    if len(body) > 1 and not body[-1].strip():
        # The closing quotes sit on their own line.
        new = reflow(lines[:-1], indent, named_items=True)
        return new + [indent + closer]
    return reflow(lines, indent, named_items=True, closer=closer)


def comment_blocks(source: str) -> list[list[tuple[int, int]]]:
    """Group standalone comments into blocks of (row, column) pairs."""
    blocks: list[list[tuple[int, int]]] = []
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for tok in tokens:
        if tok.type != tokenize.COMMENT:
            continue
        row, col = tok.start
        if tok.line[:col].strip():
            continue  # Inline comment after code: leave it.
        last = blocks[-1][-1] if blocks else None
        if last and last == (row - 1, col):
            blocks[-1].append((row, col))
        else:
            blocks.append([(row, col)])
    return blocks


def wrap_comment_block(src: list[str], block: list[tuple[int, int]]):
    """Return the rewrapped lines of one block of # comments."""
    col = block[0][1]
    indent = src[block[0][0] - 1][:col]
    prefix = indent + "# "
    out: list[str] = []
    run: list[Line] = []
    for row, _ in block:
        text = src[row - 1][col:].rstrip()
        after = text[1:]
        if after and not after.startswith(" ") or PRAGMA.match(after.strip()):
            # "#!", "#:", "##", or a tool pragma: keep it as it is.
            out.extend(reflow(run, prefix, named_items=False))
            run = []
            out.append(src[row - 1].rstrip())
            continue
        run.append(Line(prefix, after[1:]))
    out.extend(reflow(run, prefix, named_items=False))
    # reflow renders an empty "# " as "#", which matches the input.
    return out


def wrap_source(source: str) -> str:
    """Return source with its docstrings and comments rewrapped."""
    try:
        tree = ast.parse(source)
        blocks = comment_blocks(source)
    except (SyntaxError, tokenize.TokenError):
        return source
    src = source.split("\n")
    edits = []
    for node in docstring_nodes(tree):
        new = wrap_docstring(src, node)
        if new is not None:
            edits.append((node.lineno - 1, node.end_lineno, new))
    for block in blocks:
        new = wrap_comment_block(src, block)
        edits.append((block[0][0] - 1, block[-1][0], new))
    for start, stop, new in sorted(edits, reverse=True):
        src[start:stop] = new
    return "\n".join(src)


def wrap_file(path: Path) -> bool:
    """Rewrap one file in place. Return True if the file changed."""
    with path.open(encoding="utf-8", newline="") as f:
        old = f.read()
    # Keep the file's line endings (CRLF on Windows checkouts).
    eol = "\r\n" if "\r\n" in old else "\n"
    new = wrap_source(old.replace("\r\n", "\n")).replace("\n", eol)
    if new == old:
        return False
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(new)
    return True


def hook_file() -> Path | None:
    """Return the edited .py file named in the hook's stdin JSON."""
    try:
        payload = json.load(sys.stdin)
        file_path = (payload.get("tool_input") or {}).get("file_path")
    except (json.JSONDecodeError, AttributeError) as exc:
        print(f"wrap_comments: ignoring bad input: {exc}", file=sys.stderr)
        return None
    if not file_path or not file_path.endswith(".py"):
        return None
    path = Path(file_path)
    return path if path.is_file() else None


def main(argv: list[str]) -> int:
    paths = [Path(a) for a in argv] if argv else [hook_file()]
    for path in paths:
        if path is None:
            continue
        try:
            wrap_file(path)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"wrap_comments: skipping {path}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
