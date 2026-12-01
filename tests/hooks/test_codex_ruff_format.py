"""Check portable formatting with real Ruff and Codex edit payloads."""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[2] / ".codex/hooks/ruff_format.py"


@pytest.fixture
def hook():
    spec = importlib.util.spec_from_file_location(
        "codex_format_hook", HOOK_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("kind", ["file_path", "patch", "move"])
@pytest.mark.parametrize(
    "sample", ["code", "short", "comment", "docstring", "unwrappable"]
)
def test_launcher_formats_from_subdirectory(tmp_path, kind, sample):
    project = tmp_path / "project with spaces"
    hook_dir = project / ".codex/hooks"
    hook_dir.mkdir(parents=True)
    for name in (
        "ruff_format.py",
        "wrap_comments.py",
        "check_line_length.py",
        "post_edit.py",
    ):
        shutil.copy2(HOOK_PATH.with_name(name), hook_dir / name)
    engine = project / ".claude/hooks/wrap_comments.py"
    engine.parent.mkdir(parents=True)
    shutil.copy2(
        HOOK_PATH.parents[2] / ".claude/hooks/wrap_comments.py", engine
    )
    relative = (
        ".venv/Scripts/ruff.exe"
        if sys.platform == "win32"
        else ".venv/bin/ruff"
    )
    ruff = HOOK_PATH.parents[2] / relative
    if not ruff.is_file():
        pytest.skip("Project Ruff executable is unavailable")
    destination = project / relative
    destination.parent.mkdir(parents=True)
    shutil.copy2(ruff, destination)
    source_dir = project / "src"
    source_dir.mkdir()
    target = source_dir / "example.py"
    words = " ".join(["word"] * 20)
    sources = {
        "code": "value=1\n",
        "short": "# A short comment.\n",
        "comment": f"# {words}\n",
        "docstring": f'def f():\n    """{words}"""\n    return 1\n',
        "unwrappable": f'value = "{words}"\n',
    }
    source = sources[sample]
    target.write_text(source)
    if kind == "file_path":
        tool_input = {"file_path": "example.py"}
    elif kind == "patch":
        tool_input = {"command": "*** Update File: example.py\n"}
    else:
        tool_input = {
            "command": "*** Update File: old.py\n*** Move to: example.py\n"
        }
    subprocess.run(
        ["git", "init", "--quiet", str(project)],
        check=True,
        capture_output=True,
    )
    config = json.loads((HOOK_PATH.parents[1] / "hooks.json").read_text())
    entry = config["hooks"]["PostToolUse"][0]["hooks"][0]
    key = "commandWindows" if sys.platform == "win32" else "command"
    result = subprocess.run(
        entry[key],
        shell=True,
        cwd=source_dir,
        input=json.dumps({"cwd": str(source_dir), "tool_input": tool_input}),
        capture_output=True,
        text=True,
        check=False,
    )
    expected = 2 if sample == "unwrappable" else 0
    assert result.returncode == expected, result.stdout + result.stderr
    output = target.read_text()
    if sample == "code":
        assert output == "value = 1\n"
    elif sample in ("comment", "docstring"):
        assert max(map(len, output.splitlines())) <= 79
        assert output.count("word") == source.count("word")
        compile(output, str(target), "exec")
    else:
        assert output == source
    assert ("Line-length violations" in result.stderr) == bool(expected)


def test_only_formats_existing_python_inside_project(hook, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "data").mkdir()
    for name in ("example.py", "example.txt", "data/private.py"):
        (project / name).write_text("value=1\n")
    outside = tmp_path / "outside.py"
    outside.write_text("value=1\n")
    hook.PROJECT_ROOT = project
    patch = "\n".join(
        f"*** Add File: {name}"
        for name in (
            "example.py",
            "example.py",
            "example.txt",
            "missing.py",
            "data/private.py",
            "../outside.py",
        )
    )
    assert hook.edited_paths({"tool_input": {"command": patch}}) == [
        project / "example.py"
    ]


@pytest.mark.parametrize("payload", ["invalid", "null", "[]", "{}"])
def test_bad_or_empty_input_does_not_block(hook, monkeypatch, payload):
    import io

    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(payload))
    assert hook.main() == 0
