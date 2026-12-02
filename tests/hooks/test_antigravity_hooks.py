"""Verify Antigravity hooks without making commits or editing repo files."""

import importlib.util
import io
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

AGENTS_DIR = Path(__file__).resolve().parents[2] / ".agents"
PRE_COMMIT_PATH = AGENTS_DIR / "hooks/pre_commit_check.py"
POST_EDIT_PATH = AGENTS_DIR / "hooks/post_edit.py"


def load_module(name: str, path: Path):
    """Load a hook script by path as an isolated module."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def pre_commit_hook():
    return load_module("agy_pre_commit_check", PRE_COMMIT_PATH)


@pytest.fixture
def post_edit_hook():
    return load_module("agy_post_edit", POST_EDIT_PATH)


def test_hooks_json_schema():
    config = json.loads((AGENTS_DIR / "hooks.json").read_text())
    assert config["pre-commit-ruff"]["PreToolUse"][0]["matcher"] == (
        "run_command"
    )
    assert config["post-edit-format"]["PostToolUse"][0]["matcher"] == (
        "edit_file|write_file"
    )


@pytest.mark.parametrize(
    "payload",
    [
        "invalid",
        "null",
        "[]",
        '{"toolCall": []}',
        '{"toolCall": {"args": {"CommandLine": 12}}}',
        '{"toolCall": {"args": {"CommandLine": "git status"}}}',
    ],
)
def test_pre_commit_ignores_other_commands_and_bad_input(
    pre_commit_hook, monkeypatch, capsys, payload
):
    monkeypatch.setattr(pre_commit_hook.sys, "stdin", io.StringIO(payload))
    run = Mock()
    monkeypatch.setattr(pre_commit_hook.subprocess, "run", run)

    assert pre_commit_hook.main() == 0
    assert json.loads(capsys.readouterr().out) == {"decision": "ask"}
    run.assert_not_called()


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m test",
        "git -C src commit -m test",
        "git add src && git commit -m test",
    ],
)
@pytest.mark.parametrize("returncode", [0, 1])
def test_pre_commit_runs_ci_checks(
    pre_commit_hook, monkeypatch, capsys, tmp_path, command, returncode
):
    for directory in pre_commit_hook.FORMAT_DIRS:
        (tmp_path / directory).mkdir()
    monkeypatch.setattr(pre_commit_hook, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(pre_commit_hook, "ruff_prefix", lambda: ["ruff"])
    payload = json.dumps({"toolCall": {"args": {"CommandLine": command}}})
    monkeypatch.setattr(pre_commit_hook.sys, "stdin", io.StringIO(payload))
    run = Mock(
        return_value=subprocess.CompletedProcess([], returncode, "output", "")
    )
    monkeypatch.setattr(pre_commit_hook.subprocess, "run", run)

    assert pre_commit_hook.main() == 0
    response = json.loads(capsys.readouterr().out)
    assert [call.args[0] for call in run.call_args_list] == [
        ["ruff", "check"],
        ["ruff", "format", "--check", *pre_commit_hook.FORMAT_DIRS],
    ]
    if returncode:
        assert response["decision"] == "deny"
        assert "Commit blocked" in response["reason"]
    else:
        assert response == {"decision": "ask"}


def test_post_edit_skips_errors_non_python_and_data_dir(
    post_edit_hook, monkeypatch, capsys, tmp_path
):
    (tmp_path / "data").mkdir()
    data_py = tmp_path / "data/sample.py"
    data_py.write_text("x=1\n")
    readme = tmp_path / "README.md"
    readme.write_text("# hi\n")
    src_py = tmp_path / "ok.py"
    src_py.write_text("x=1\n")
    monkeypatch.setattr(post_edit_hook, "PROJECT_ROOT", tmp_path)
    run = Mock()
    monkeypatch.setattr(post_edit_hook.subprocess, "run", run)

    cases = [
        {"toolCall": {"args": {"Path": str(data_py)}}},
        {"toolCall": {"args": {"Path": str(readme)}}},
        {"toolCall": {"args": {"Path": str(src_py)}}, "error": "failed"},
    ]
    for case in cases:
        monkeypatch.setattr(
            post_edit_hook.sys, "stdin", io.StringIO(json.dumps(case))
        )
        assert post_edit_hook.main() == 0
        assert json.loads(capsys.readouterr().out) == {}
    run.assert_not_called()


def test_post_edit_formats_wraps_and_reports_violations(
    post_edit_hook, monkeypatch, capsys, tmp_path
):
    target = tmp_path / "example.py"
    target.write_text("x = 1\n")
    monkeypatch.setattr(post_edit_hook, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(post_edit_hook, "ruff_prefix", lambda: ["ruff"])
    wrapped = []
    monkeypatch.setattr(post_edit_hook, "wrap_comments", wrapped.append)
    payload = json.dumps({"toolCall": {"args": {"Path": str(target)}}})
    monkeypatch.setattr(post_edit_hook.sys, "stdin", io.StringIO(payload))
    run = Mock(
        side_effect=[
            subprocess.CompletedProcess([], 0, "", ""),
            subprocess.CompletedProcess([], 1, "example.py:1:80: E501", ""),
        ]
    )
    monkeypatch.setattr(post_edit_hook.subprocess, "run", run)

    assert post_edit_hook.main() == 0
    response = json.loads(capsys.readouterr().out)
    assert wrapped == [target.resolve()]
    assert "overwriteResult" in response
    assert "E501" in response["overwriteResult"]
