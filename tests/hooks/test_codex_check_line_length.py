"""Test the Codex line-length check with real Ruff and error cases."""

import importlib.util
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

HOOK_DIR = Path(__file__).resolve().parents[2] / ".codex/hooks"


@pytest.fixture
def hook(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(HOOK_DIR))
    spec = importlib.util.spec_from_file_location(
        "codex_line_length_hook", HOOK_DIR / "check_line_length.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    import ruff_format

    ruff = ruff_format.ruff_prefix()
    monkeypatch.setattr(module, "ruff_prefix", lambda: ruff)
    monkeypatch.setattr(module, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(ruff_format, "PROJECT_ROOT", tmp_path)
    return module


def send(hook, monkeypatch, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(text))
    return hook.main()


@pytest.mark.parametrize("width", [79, 80])
@pytest.mark.parametrize("kind", ["code", "comment", "docstring"])
@pytest.mark.parametrize("patch", [False, True])
def test_actual_ruff_boundary(
    hook, monkeypatch, tmp_path, capsys, width, kind, patch
):
    if hook.ruff_prefix() is None:
        pytest.skip("Ruff is unavailable")
    words = ("word " * 20)[:width].rstrip()
    if kind == "code":
        line = 'value = "' + words[: width - 10] + '"'
    elif kind == "comment":
        line = "# " + words[: width - 2]
    else:
        line = '"""' + words[: width - 6] + '"""'
    assert len(line) == width
    target = tmp_path / "example.py"
    target.write_text(line + "\n")
    tool_input = (
        {"command": "*** Update File: example.py\n"}
        if patch
        else {"file_path": str(target)}
    )
    result = send(hook, monkeypatch, {"tool_input": tool_input})
    assert result == (0 if width == 79 else 2)
    error = capsys.readouterr().err
    assert ("Line-length violations" in error) == (width == 80)
    assert target.read_text() == line + "\n"


@pytest.mark.parametrize(
    "payload",
    [
        "invalid",
        "null",
        "[]",
        '{"tool_input": 12}',
        '{"tool_input": {"file_path": 12}}',
    ],
)
def test_invalid_input_is_safe(hook, monkeypatch, payload):
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert send(hook, monkeypatch, payload) == 0
    run.assert_not_called()


@pytest.mark.parametrize("name", ["notes.txt", "missing.py"])
def test_skips_other_or_missing_files(hook, monkeypatch, tmp_path, name):
    if name == "notes.txt":
        (tmp_path / name).write_text("word " * 50)
    run = Mock()
    monkeypatch.setattr(hook.subprocess, "run", run)
    assert send(hook, monkeypatch, {"tool_input": {"file_path": name}}) == 0
    run.assert_not_called()


@pytest.mark.parametrize("failure", ["missing", "launch", "ruff"])
def test_setup_failures_warn_without_blocking(
    hook, monkeypatch, tmp_path, capsys, failure
):
    target = tmp_path / "example.py"
    target.write_text("value = 1\n")
    monkeypatch.setattr(
        hook, "ruff_prefix", lambda: None if failure == "missing" else ["ruff"]
    )
    run = Mock(return_value=subprocess.CompletedProcess([], 2, "", "bad"))
    if failure == "launch":
        run.side_effect = OSError("unavailable")
    monkeypatch.setattr(hook.subprocess, "run", run)
    payload = {"tool_input": {"file_path": str(target)}}
    assert send(hook, monkeypatch, payload) == 0
    assert "check_line_length:" in capsys.readouterr().err
