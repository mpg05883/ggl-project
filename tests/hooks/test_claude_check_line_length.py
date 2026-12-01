"""Tests for the `.claude/hooks/check_line_length.py` hook."""

import importlib.util
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

HOOK_PATH = (
    Path(__file__).resolve().parents[2] / ".claude/hooks/check_line_length.py"
)


@pytest.fixture
def hook():
    spec = importlib.util.spec_from_file_location(
        "claude_line_length_hook", HOOK_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def py_file(tmp_path):
    path = tmp_path / "module.py"
    path.write_text("x = 1\n")
    return path


def send(hook, monkeypatch, payload):
    """Give the hook a JSON payload on stdin and return its exit code."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(text))
    return hook.main()


def fake_ruff(monkeypatch, hook, returncode=0, stdout="", stderr=""):
    """Pretend `uv` exists and make every subprocess call return a result."""
    monkeypatch.setattr(hook.shutil, "which", lambda name: name)
    result = subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )
    run = Mock(return_value=result)
    monkeypatch.setattr(hook.subprocess, "run", run)
    return run


@pytest.mark.parametrize("payload", ["invalid", "null", "[]"])
def test_malformed_input_warns_and_passes(hook, monkeypatch, capsys, payload):
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, payload) == 0
    assert "malformed input" in capsys.readouterr().err
    run.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"tool_input": {}},
        {"tool_input": None},
        {"tool_input": {"file_path": ""}},
    ],
)
def test_ignores_payloads_without_a_file(hook, monkeypatch, payload):
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, payload) == 0
    run.assert_not_called()


def test_ignores_non_python_file(hook, monkeypatch, tmp_path):
    notes = tmp_path / "notes.txt"
    notes.write_text("text\n")
    run = fake_ruff(monkeypatch, hook)
    payload = {"tool_input": {"file_path": str(notes)}}
    assert send(hook, monkeypatch, payload) == 0
    run.assert_not_called()


def test_ignores_python_file_that_does_not_exist(hook, monkeypatch, tmp_path):
    run = fake_ruff(monkeypatch, hook)
    payload = {"tool_input": {"file_path": str(tmp_path / "gone.py")}}
    assert send(hook, monkeypatch, payload) == 0
    run.assert_not_called()


def test_runs_ruff_through_uv_on_the_edited_file(hook, monkeypatch, py_file):
    run = fake_ruff(monkeypatch, hook)
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 0
    run.assert_called_once()
    assert run.call_args.args[0] == [
        "uv",
        "run",
        "ruff",
        "check",
        "--select",
        "E501,W505",
        str(py_file),
    ]


def test_falls_back_to_ruff_when_uv_is_missing(hook, monkeypatch, py_file):
    run = fake_ruff(monkeypatch, hook)
    monkeypatch.setattr(
        hook.shutil, "which", lambda name: name if name == "ruff" else None
    )
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 0
    assert run.call_args.args[0][:2] == ["ruff", "check"]


def test_skips_with_a_warning_when_ruff_is_missing(
    hook, monkeypatch, capsys, py_file
):
    run = fake_ruff(monkeypatch, hook)
    monkeypatch.setattr(hook.shutil, "which", lambda name: None)
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 0
    assert "ruff not found" in capsys.readouterr().err
    run.assert_not_called()


def test_violation_exits_2_and_reports_to_claude(
    hook, monkeypatch, capsys, py_file
):
    report = "E501 Line too long (100 > 79)"
    fake_ruff(monkeypatch, hook, returncode=1, stdout=report)
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 2
    err = capsys.readouterr().err
    assert str(py_file) in err
    assert "limit 79" in err
    assert report in err


def test_ruff_crash_warns_and_passes(hook, monkeypatch, capsys, py_file):
    fake_ruff(monkeypatch, hook, returncode=2, stderr="no such rule")
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 0
    assert "ruff failed" in capsys.readouterr().err


def test_launch_error_warns_and_passes(hook, monkeypatch, capsys, py_file):
    run = fake_ruff(monkeypatch, hook)
    run.side_effect = OSError("boom")
    payload = {"tool_input": {"file_path": str(py_file)}}
    assert send(hook, monkeypatch, payload) == 0
    assert "could not run ruff" in capsys.readouterr().err
