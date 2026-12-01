"""Verify the Codex hook's commit gate without making a commit."""

import importlib.util
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

HOOK_PATH = (
    Path(__file__).resolve().parents[2] / ".codex/hooks/pre_commit_check.py"
)


@pytest.fixture
def hook():
    spec = importlib.util.spec_from_file_location(
        "codex_commit_hook", HOOK_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "payload",
    [
        "invalid",
        "null",
        "[]",
        '{"tool_input": []}',
        '{"tool_input": {"command": 12}}',
        '{"tool_input": {"command": "git status"}}',
    ],
)
def test_ignores_other_commands_and_bad_input(hook, monkeypatch, payload):
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(payload))
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert hook.main() == 0
    run.assert_not_called()


@pytest.mark.parametrize(
    "tool_input",
    [
        {"command": "git commit -m test"},
        {"command": "git -C src commit -m test"},
        {"cmd": "git add src; git commit -m test"},
        {"command": ["git", "commit", "-m", "test"]},
    ],
)
@pytest.mark.parametrize("returncode", [0, 1])
def test_checks_from_project_root(
    hook, monkeypatch, capsys, tmp_path, tool_input, returncode
):
    for directory in hook.FORMAT_DIRS:
        (tmp_path / directory).mkdir()
    monkeypatch.setattr(hook, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(hook, "ruff_prefix", lambda: ["ruff"])
    payload = json.dumps({"tool_input": tool_input})
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(payload))
    run = Mock(
        return_value=subprocess.CompletedProcess([], returncode, "output", "")
    )
    monkeypatch.setattr(hook.subprocess, "run", run)

    assert hook.main() == (2 if returncode else 0)
    assert [call.args[0] for call in run.call_args_list] == [
        ["ruff", "check"],
        ["ruff", "format", "--check", *hook.FORMAT_DIRS],
    ]
    assert all(call.kwargs["cwd"] == tmp_path for call in run.call_args_list)
    assert ("Commit blocked" in capsys.readouterr().err) == bool(returncode)


def test_missing_ruff_does_not_block(hook, monkeypatch, capsys):
    monkeypatch.setattr(hook, "ruff_prefix", lambda: None)
    monkeypatch.setattr(
        hook.sys,
        "stdin",
        io.StringIO('{"tool_input": {"command": "git commit"}}'),
    )
    assert hook.main() == 0
    assert "ruff not found, skipping" in capsys.readouterr().err


def test_launch_failure_does_not_block(hook, monkeypatch, capsys):
    monkeypatch.setattr(hook, "ruff_prefix", lambda: ["ruff"])
    monkeypatch.setattr(
        hook.sys,
        "stdin",
        io.StringIO('{"tool_input": {"command": "git commit"}}'),
    )
    monkeypatch.setattr(
        hook.subprocess, "run", Mock(side_effect=OSError("bad"))
    )
    assert hook.main() == 0
    assert "bad, skipping" in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != "win32", reason="Windows hook launcher")
@pytest.mark.parametrize(
    ("source", "expected"),
    [("value = 1\n", 0), ("import os\n", 2), ("value=1\n", 2)],
)
def test_windows_launcher_preserves_exit_code(tmp_path, source, expected):
    project = tmp_path / "project with spaces"
    hook_dir = project / ".codex/hooks"
    hook_dir.mkdir(parents=True)
    shutil.copy2(HOOK_PATH, hook_dir / HOOK_PATH.name)
    ruff = HOOK_PATH.parents[2] / ".venv/Scripts/ruff.exe"
    if not ruff.is_file():
        pytest.skip("Project Ruff executable is unavailable")
    venv = project / ".venv/Scripts"
    venv.mkdir(parents=True)
    shutil.copy2(ruff, venv / "ruff.exe")
    (project / "pyproject.toml").write_text(
        '[tool.ruff.lint]\nselect = ["E4", "E7", "E9", "F"]\n'
    )
    (project / "src").mkdir()
    (project / "src/example.py").write_text(source)
    subprocess.run(
        ["git", "init", "--quiet", str(project)],
        check=True,
        capture_output=True,
    )
    config = json.loads((HOOK_PATH.parents[1] / "hooks.json").read_text())
    command = config["hooks"]["PreToolUse"][0]["hooks"][0]["commandWindows"]

    result = subprocess.run(
        command,
        shell=True,
        cwd=project / "src",
        input=json.dumps({"tool_input": {"command": "git commit --dry-run"}}),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == expected, result.stdout + result.stderr
    assert ("Commit blocked" in result.stderr) == (expected == 2)
