"""Tests for the `.claude/hooks/pre_commit_check.py` hook."""

import importlib.util
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

HOOK_PATH = (
    Path(__file__).resolve().parents[2] / ".claude/hooks/pre_commit_check.py"
)


@pytest.fixture
def hook():
    spec = importlib.util.spec_from_file_location(
        "claude_commit_hook", HOOK_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def project(tmp_path, monkeypatch):
    """Run the hook from a folder that has only `src` and `tests`."""
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def send(hook, monkeypatch, command):
    """Give the hook a Bash tool call on stdin and return its exit code."""
    payload = json.dumps({"tool_input": {"command": command}})
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(payload))
    return hook.main()


def fake_ruff(monkeypatch, hook, *results):
    """Pretend `uv` exists. Each ruff call returns the next result.

    Args:
        results: Tuples of (returncode, stdout). With no results, every
            call succeeds.
    """
    monkeypatch.setattr(hook.shutil, "which", lambda name: name)
    done = [
        subprocess.CompletedProcess([], returncode, stdout, "")
        for returncode, stdout in (results or [(0, "")] * 2)
    ]
    run = Mock(side_effect=done)
    monkeypatch.setattr(hook.subprocess, "run", run)
    return run


@pytest.mark.parametrize("payload", ["invalid", "null", "[]", "{}"])
def test_bad_input_passes_without_running_ruff(
    hook, monkeypatch, project, payload
):
    run = fake_ruff(monkeypatch, hook)
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(payload))
    assert hook.main() == 0
    run.assert_not_called()


@pytest.mark.parametrize(
    "command",
    ["", "ls -la", "git status", "git log --grep commit", "git push"],
)
def test_ignores_commands_that_are_not_a_commit(
    hook, monkeypatch, project, command
):
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, command) == 0
    run.assert_not_called()


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m x",
        "git -C . commit -m x",
        "git -c user.name=x commit -m x",
        "git add . && git commit -m x",
    ],
)
def test_runs_both_ruff_checks_before_a_commit(
    hook, monkeypatch, project, command
):
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, command) == 0
    assert [call.args[0] for call in run.call_args_list] == [
        ["uv", "run", "ruff", "check"],
        ["uv", "run", "ruff", "format", "--check", "src", "tests"],
    ]


def test_also_matches_commit_tree(hook, monkeypatch, project):
    """The match is loose. Extra checks are harmless, so this is allowed."""
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, "git commit-tree abc") == 0
    assert run.call_count == 2


def test_format_check_skips_folders_that_do_not_exist(
    hook, monkeypatch, tmp_path
):
    (tmp_path / "cli").mkdir()
    monkeypatch.chdir(tmp_path)
    run = fake_ruff(monkeypatch, hook)
    assert send(hook, monkeypatch, "git commit -m x") == 0
    assert run.call_args_list[1].args[0][-2:] == ["--check", "cli"]


def test_blocks_the_commit_when_ruff_check_fails(
    hook, monkeypatch, capsys, project
):
    fake_ruff(monkeypatch, hook, (1, "E501 Line too long"), (0, ""))
    assert send(hook, monkeypatch, "git commit -m x") == 2
    err = capsys.readouterr().err
    assert "Commit blocked" in err
    assert "$ uv run ruff check" in err
    assert "E501 Line too long" in err
    assert "format --check" not in err


def test_reports_every_failing_check(hook, monkeypatch, capsys, project):
    fake_ruff(monkeypatch, hook, (1, "E501 here"), (1, "would reformat"))
    assert send(hook, monkeypatch, "git commit -m x") == 2
    err = capsys.readouterr().err
    assert "E501 here" in err
    assert "would reformat" in err


def test_falls_back_to_ruff_when_uv_is_missing(hook, monkeypatch, project):
    run = fake_ruff(monkeypatch, hook)
    monkeypatch.setattr(
        hook.shutil, "which", lambda name: name if name == "ruff" else None
    )
    assert send(hook, monkeypatch, "git commit -m x") == 0
    assert run.call_args_list[0].args[0] == ["ruff", "check"]


def test_skips_with_a_warning_when_ruff_is_missing(
    hook, monkeypatch, capsys, project
):
    run = fake_ruff(monkeypatch, hook)
    monkeypatch.setattr(hook.shutil, "which", lambda name: None)
    assert send(hook, monkeypatch, "git commit -m x") == 0
    assert "ruff not found" in capsys.readouterr().err
    run.assert_not_called()


def test_launch_error_warns_and_passes(hook, monkeypatch, capsys, project):
    run = fake_ruff(monkeypatch, hook)
    run.side_effect = OSError("boom")
    assert send(hook, monkeypatch, "git commit -m x") == 0
    assert "boom" in capsys.readouterr().err
