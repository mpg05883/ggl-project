import os
import sys
from argparse import Namespace
from types import MappingProxyType, ModuleType, SimpleNamespace

import pandas as pd
import pytest

from ggl.utils.wandb import (
    create_slurm_config,
    download_results_tables,
    fetch_runs,
    init_run,
    log_results_table,
    parse_tags,
    run_history,
    runs_table,
    write_csvs,
)


@pytest.fixture(autouse=True)
def isolated_environ(monkeypatch):
    """Give each test its own copy of the environment, so `WANDB_*` variables
    set by `init_run` or `load_dotenv` do not leak between tests."""
    monkeypatch.setattr(os, "environ", os.environ.copy())
    for var in ("WANDB_PROJECT", "WANDB_ENTITY", "WANDB_MODE"):
        os.environ.pop(var, None)


@pytest.fixture
def init_calls(monkeypatch, tmp_path):
    """Replace `wandb.init` with a fake that records its keyword arguments and
    point the repo `.env` at an empty temporary file."""
    calls: list[dict] = []

    def fake_init(**kwargs):
        calls.append(kwargs)
        return kwargs

    monkeypatch.setattr("ggl.utils.wandb.wandb.init", fake_init)
    monkeypatch.setattr(
        "ggl.utils.wandb.resolve_dotenv_file", lambda: tmp_path / ".env"
    )
    return calls


class TestInitRunDisabled:
    """Tests for `init_run` when tracking is off."""

    @pytest.mark.parametrize(
        "args", [Namespace(), Namespace(wandb_mode="disabled")]
    )
    def test_returns_a_disabled_run(self, init_calls, args):
        """Without `wandb_mode` (or with "disabled") a disabled run is made."""
        run = init_run(args, job_type="forecast", name="model")

        assert run == {"mode": "disabled"}
        assert init_calls == [{"mode": "disabled"}]

    def test_sets_wandb_mode_env_var(self, init_calls):
        """Child processes are told to disable tracking too."""
        init_run(Namespace(), job_type="forecast", name="model")

        assert os.environ["WANDB_MODE"] == "disabled"


class TestInitRunEnabled:
    """Tests for `init_run` when tracking is on."""

    def test_uses_project_and_entity_from_dotenv(self, init_calls, tmp_path):
        """An enabled run takes its project and entity from the repo `.env`."""
        (tmp_path / ".env").write_text(
            'WANDB_PROJECT="ChronoSense"\nWANDB_ENTITY="mpg48-yale"\n'
        )

        init_run(
            Namespace(wandb_mode="offline"), job_type="forecast", name="model"
        )

        assert init_calls[0]["project"] == "ChronoSense"
        assert init_calls[0]["entity"] == "mpg48-yale"

    def test_environment_wins_over_dotenv(
        self, init_calls, tmp_path, monkeypatch
    ):
        """Variables already set in the environment are not overridden."""
        (tmp_path / ".env").write_text("WANDB_PROJECT=from-file\n")
        monkeypatch.setenv("WANDB_PROJECT", "from-env")

        init_run(
            Namespace(wandb_mode="online"), job_type="forecast", name="model"
        )

        assert init_calls[0]["project"] == "from-env"

    @pytest.mark.parametrize("mode", ["online", "offline"])
    def test_passes_wandb_mode_to_wandb(self, init_calls, mode):
        """`wandb_mode` is passed to `wandb.init`, not only to the config."""
        init_run(Namespace(wandb_mode=mode), job_type="tune", name="model")

        assert init_calls[0]["mode"] == mode

    def test_passes_run_metadata(self, init_calls):
        """The name, job type, group, tags, and notes are passed through."""
        init_run(
            Namespace(wandb_mode="online"),
            job_type="forecast",
            name="Ridge",
            group="my-group",
            tags=["ml", "fixed_window"],
            notes="a note",
        )

        call = init_calls[0]
        assert call["name"] == "Ridge"
        assert call["job_type"] == "forecast"
        assert call["group"] == "my-group"
        assert call["tags"] == ["ml", "fixed_window", "job:forecast"]
        assert call["notes"] == "a note"

    def test_group_defaults_to_the_experiment(self, init_calls):
        """With no group, runs are grouped by the experiment name."""
        args = Namespace(wandb_mode="online", experiment="exp")

        init_run(args, job_type="forecast", name="model")

        assert init_calls[0]["group"] == "exp"

    def test_explicit_group_wins_over_the_experiment(self, init_calls):
        """A given group is not replaced by the experiment name."""
        args = Namespace(wandb_mode="online", experiment="exp")

        init_run(args, job_type="forecast", name="model", group="other")

        assert init_calls[0]["group"] == "other"

    def test_no_group_without_an_experiment(self, init_calls):
        """With neither a group nor an experiment, no group is set."""
        init_run(
            Namespace(wandb_mode="online"), job_type="forecast", name="model"
        )

        assert init_calls[0]["group"] is None

    def test_config_has_args_and_extra_config(self, init_calls):
        """The config holds every argument, plus the extra config, which wins
        on a conflict."""
        args = Namespace(wandb_mode="online", seed=1, track="fixed_window")

        init_run(
            args,
            job_type="forecast",
            name="model",
            config={"model": "Ridge", "seed": 2},
        )

        assert init_calls[0]["config"] == {
            "wandb_mode": "online",
            "seed": 2,
            "track": "fixed_window",
            "model": "Ridge",
        }

    def test_accepts_hydra_mapping_and_maps_exp_name(self, init_calls):
        """A Hydra-style mapping logs all groups and maps `exp_name` to
        `group` and `config.experiment`."""
        cfg = {
            "wandb_mode": "online",
            "exp_name": "2026-01-01_example",
            "seed": 2021,
            "model": {"name": "example", "hidden_dim": 128},
            "trainer": {"lr": 3e-4, "max_epochs": 20},
        }

        init_run(cfg, job_type="tune", name="example_seed2021")

        call = init_calls[0]
        assert call["group"] == "2026-01-01_example"
        assert call["config"]["experiment"] == "2026-01-01_example"
        assert call["config"]["model"] == {
            "name": "example",
            "hidden_dim": 128,
        }
        assert call["config"]["trainer"] == {"lr": 3e-4, "max_epochs": 20}

    def test_hydra_mapping_disabled_by_default(self, init_calls):
        """A mapping without `wandb_mode` stays disabled."""
        run = init_run(
            {"exp_name": "2026-01-01_example", "seed": 1},
            job_type="tune",
            name="example_seed1",
        )

        assert run == {"mode": "disabled"}
        assert init_calls == [{"mode": "disabled"}]

    def test_accepts_non_dict_mapping_without_omegaconf(
        self, init_calls, monkeypatch
    ):
        """A non-`dict` mapping works even when `omegaconf` is unavailable."""
        monkeypatch.setitem(sys.modules, "omegaconf", None)
        cfg = MappingProxyType({"wandb_mode": "online", "seed": 7})

        init_run(cfg, job_type="tune", name="proxy-seed7")

        assert init_calls[0]["config"] == {"wandb_mode": "online", "seed": 7}

    def test_resolves_omegaconf_dict_config(self, init_calls, monkeypatch):
        """An OmegaConf `DictConfig` is resolved via `to_container`."""

        class FakeDictConfig:
            pass

        class FakeOmegaConf:
            @staticmethod
            def is_config(obj):
                return isinstance(obj, FakeDictConfig)

            @staticmethod
            def to_container(obj, resolve=False):
                assert resolve is True
                return {"wandb_mode": "online", "exp_name": "hydra-exp"}

        fake_mod = ModuleType("omegaconf")
        fake_mod.OmegaConf = FakeOmegaConf
        monkeypatch.setitem(sys.modules, "omegaconf", fake_mod)

        init_run(FakeDictConfig(), job_type="tune", name="hydra-seed0")

        assert init_calls[0]["group"] == "hydra-exp"
        assert init_calls[0]["config"]["experiment"] == "hydra-exp"

    def test_omegaconf_non_dict_and_non_config_fall_through(
        self, init_calls, monkeypatch
    ):
        """Non-dict OmegaConf configs raise `TypeError`; plain mappings
        still succeed when `is_config` is False."""

        class FakeListConfig:
            pass

        class FakeOmegaConf:
            @staticmethod
            def is_config(obj):
                return isinstance(obj, FakeListConfig)

            @staticmethod
            def to_container(obj, resolve=False):
                return ["not-a-dict"]

        fake_mod = ModuleType("omegaconf")
        fake_mod.OmegaConf = FakeOmegaConf
        monkeypatch.setitem(sys.modules, "omegaconf", fake_mod)

        init_run(
            MappingProxyType({"wandb_mode": "online", "seed": 3}),
            job_type="tune",
            name="proxy-seed3",
        )
        assert init_calls[0]["config"] == {"wandb_mode": "online", "seed": 3}

        with pytest.raises(TypeError, match="Expected Namespace, Mapping"):
            init_run(FakeListConfig(), job_type="tune", name="bad-list")

    def test_rejects_unsupported_args_type(self, init_calls):
        """Passing a non-Namespace, non-Mapping object raises `TypeError`."""
        with pytest.raises(TypeError, match="got int"):
            init_run(42, job_type="tune", name="bad-type")
        assert init_calls == []


class TestCreateSlurmConfig:
    """Tests for `create_slurm_config`."""

    def test_returns_nones_when_slurm_vars_unset(self, monkeypatch):
        """Missing SLURM env vars map to `None`."""
        for var in (
            "SLURM_JOB_ID",
            "SLURM_JOB_NAME",
            "SLURM_ARRAY_JOB_ID",
            "SLURM_ARRAY_TASK_ID",
        ):
            monkeypatch.delenv(var, raising=False)

        assert create_slurm_config() == {
            "slurm_job_id": None,
            "slurm_job_name": None,
            "slurm_array_job_id": None,
            "slurm_array_task_id": None,
        }

    def test_parses_slurm_env_vars_as_ints(self, monkeypatch):
        """Present SLURM numeric env vars are converted to integers."""
        monkeypatch.setenv("SLURM_JOB_ID", "1001")
        monkeypatch.setenv("SLURM_JOB_NAME", "train")
        monkeypatch.setenv("SLURM_ARRAY_JOB_ID", "1000")
        monkeypatch.setenv("SLURM_ARRAY_TASK_ID", "4")

        assert create_slurm_config() == {
            "slurm_job_id": 1001,
            "slurm_job_name": "train",
            "slurm_array_job_id": 1000,
            "slurm_array_task_id": 4,
        }


class TestInitRunFailure:
    """Tests for `init_run` when W&B cannot start a run."""

    def test_falls_back_to_a_disabled_run(self, monkeypatch, tmp_path):
        """A failure to start a run never raises; a disabled run is used."""
        calls: list[dict] = []

        def failing_init(**kwargs):
            calls.append(kwargs)
            if kwargs.get("mode") != "disabled":
                raise RuntimeError("no network")
            return kwargs

        monkeypatch.setattr("ggl.utils.wandb.wandb.init", failing_init)
        monkeypatch.setattr(
            "ggl.utils.wandb.resolve_dotenv_file", lambda: tmp_path / ".env"
        )

        run = init_run(
            Namespace(wandb_mode="online"), job_type="forecast", name="m"
        )

        assert run == {"mode": "disabled"}
        assert calls[-1] == {"mode": "disabled"}
        assert os.environ["WANDB_MODE"] == "disabled"


class TestInitRunConventions:
    """Tests for W&B naming and tag conventions in `init_run`."""

    @pytest.mark.parametrize("mode", ["disabled", "online"])
    def test_rejects_colon_in_run_name(self, init_calls, mode):
        """Run names containing `:` raise `ValueError`."""
        with pytest.raises(ValueError, match="cannot contain ':'"):
            init_run(
                Namespace(wandb_mode=mode),
                job_type="tune",
                name="model:bad",
            )
        assert init_calls == []

    def test_does_not_duplicate_job_tag(self, init_calls):
        """An existing `job:<type>` tag is not appended a second time."""
        init_run(
            Namespace(wandb_mode="online"),
            job_type="tune",
            name="model-seed0",
            tags=["model:mlp", "job:tune"],
        )

        assert init_calls[0]["tags"] == ["model:mlp", "job:tune"]


class TestParseTags:
    """Tests for `parse_tags`."""

    def test_parses_key_value_tags_and_ignores_bare_tags(self):
        """`key:value` tags are parsed; bare tags and empty inputs are safe."""
        result = parse_tags(["model:mlp", "lr:1e-3", "note:a:b", "bare_tag"])

        assert result == {"model": "mlp", "lr": "1e-3", "note": "a:b"}
        assert parse_tags(None) == {}
        assert parse_tags([]) == {}


class TestFetchRuns:
    """Tests for read-only `fetch_runs`."""

    def test_queries_api_with_expected_filters(self, monkeypatch, tmp_path):
        """`fetch_runs` reads `.env` and passes `config.experiment` filter."""
        (tmp_path / ".env").write_text(
            "WANDB_ENTITY=test-ent\nWANDB_PROJECT=test-proj\n"
        )
        recorded: dict = {}

        class FakeApi:
            def __init__(self, timeout=None):
                recorded["timeout"] = timeout

            def runs(self, path, filters=None, per_page=None):
                recorded["path"] = path
                recorded["filters"] = filters
                recorded["per_page"] = per_page
                return ["r1", "r2"]

        monkeypatch.setattr("ggl.utils.wandb.wandb.Api", FakeApi)
        monkeypatch.setattr(
            "ggl.utils.wandb.resolve_dotenv_file", lambda: tmp_path / ".env"
        )

        runs = fetch_runs("2026-01-01_example", job_type="final_eval")

        assert runs == ["r1", "r2"]
        assert recorded == {
            "timeout": 60,
            "path": "test-ent/test-proj",
            "filters": {
                "config.experiment": "2026-01-01_example",
                "jobType": "final_eval",
                "state": "finished",
            },
            "per_page": 200,
        }

    def test_omits_optional_filters_when_not_requested(
        self, monkeypatch, tmp_path
    ):
        """`job_type=None` and `finished_only=False` omit those filters."""
        (tmp_path / ".env").write_text(
            "WANDB_ENTITY=test-ent\nWANDB_PROJECT=test-proj\n"
        )
        recorded: dict = {}

        class FakeApi:
            def __init__(self, timeout=None):
                pass

            def runs(self, path, filters=None, per_page=None):
                recorded["filters"] = filters
                return []

        monkeypatch.setattr("ggl.utils.wandb.wandb.Api", FakeApi)
        monkeypatch.setattr(
            "ggl.utils.wandb.resolve_dotenv_file", lambda: tmp_path / ".env"
        )

        assert fetch_runs("2026-01-01_example", finished_only=False) == []
        assert recorded["filters"] == {
            "config.experiment": "2026-01-01_example"
        }

    def test_raises_when_identity_missing(self, monkeypatch, tmp_path):
        """Missing `WANDB_ENTITY` or `WANDB_PROJECT` raises `ValueError`."""
        monkeypatch.setattr(
            "ggl.utils.wandb.resolve_dotenv_file", lambda: tmp_path / ".env"
        )
        with pytest.raises(ValueError, match="WANDB_ENTITY"):
            fetch_runs("2026-01-01_example")


class TestRunsTable:
    """Tests for `runs_table`."""

    def test_flattens_config_and_filters_private_summary(self):
        """Nested configs are flattened and `_`-prefixed summary keys drop."""
        fake_run = SimpleNamespace(
            id="abc123",
            name="mlp-seed0",
            group="2026-01-01_example",
            job_type="final_eval",
            state="finished",
            tags=["model:mlp", "job:final_eval"],
            config={"experiment": "2026-01-01_example", "opt": {"lr": 0.01}},
            summary={"val_loss": 0.12, "_runtime": 42.0, "_step": 10},
        )

        df = runs_table([fake_run])

        assert len(df) == 1
        row = df.iloc[0]
        assert row["run_id"] == "abc123"
        assert row["name"] == "mlp-seed0"
        assert row["opt.lr"] == 0.01
        assert row["val_loss"] == 0.12
        assert row["tags"] == "model:mlp,job:final_eval"
        assert "_runtime" not in df.columns
        assert "_step" not in df.columns

    def test_empty_config_still_builds_row(self):
        """A run with an empty config still yields metadata and summary."""
        fake_run = SimpleNamespace(
            id="empty1",
            name="bare-run",
            config={},
            summary={"val_loss": 0.5},
            tags=[],
        )

        df = runs_table([fake_run])

        assert len(df) == 1
        assert df.iloc[0]["run_id"] == "empty1"
        assert df.iloc[0]["val_loss"] == 0.5

    def test_empty_runs_returns_empty_dataframe(self):
        """Passing no runs returns an empty DataFrame."""
        assert runs_table([]).empty


class TestRunHistory:
    """Tests for `run_history`."""

    def test_outer_merges_metrics_and_skips_missing(self):
        """Metrics logged on different steps merge; missing keys are
        skipped."""

        class FakeRun:
            def history(self, keys):
                x_col, metric = keys
                if metric == "train_loss":
                    return pd.DataFrame(
                        {x_col: [0, 1], "train_loss": [1.0, 0.5]}
                    )
                if metric == "val_loss":
                    return pd.DataFrame(
                        {x_col: [1, 2], "val_loss": [0.6, 0.4]}
                    )
                return pd.DataFrame()

        df = run_history(
            FakeRun(),
            ["train_loss", "val_loss", "missing_metric"],
            x_key="step",
        )

        assert list(df.columns) == ["step", "train_loss", "val_loss"]
        assert list(df["step"]) == [0, 1, 2]
        assert pd.isna(df.loc[0, "val_loss"])
        assert pd.isna(df.loc[2, "train_loss"])

    def test_skips_missing_column_and_all_nan_x_rows(self):
        """Metrics absent from the returned DataFrame or with only NaN x
        values are skipped, returning an empty table when nothing matches."""

        class FakeRun:
            def history(self, keys):
                x_col, metric = keys
                if metric == "no_metric_col":
                    return pd.DataFrame({x_col: [0, 1]})
                if metric == "nan_x":
                    return pd.DataFrame({x_col: [None], "nan_x": [1.0]})
                return pd.DataFrame()

        df = run_history(
            FakeRun(),
            ["no_metric_col", "nan_x"],
            x_key="epoch",
        )

        assert df.empty
        assert list(df.columns) == ["epoch"]


class FakeArtifact:
    """Stand-in for `wandb.Artifact` that records what is added."""

    def __init__(self, name, type, metadata=None):
        self.name = name
        self.type = type
        self.metadata = metadata
        self.added = {}

    def add(self, obj, name):
        self.added[name] = obj


class FakeTable:
    """Stand-in for `wandb.Table`."""

    def __init__(self, dataframe):
        self._df = dataframe

    def get_dataframe(self):
        return self._df.copy()


class TestLogResultsTable:
    """Tests for `log_results_table`."""

    @pytest.fixture(autouse=True)
    def fake_wandb_types(self, monkeypatch):
        monkeypatch.setattr("ggl.utils.wandb.wandb.Artifact", FakeArtifact)
        monkeypatch.setattr("ggl.utils.wandb.wandb.Table", FakeTable)

    def test_logs_a_results_artifact(self):
        """The table is added to a `results` artifact and logged."""
        logged = []
        run = SimpleNamespace(
            name="mlp-seed0", id="r1", log_artifact=logged.append
        )
        df = pd.DataFrame({"idx": [0, 1], "correct": [1, 0]})

        ok = log_results_table(
            run, "per_instance_accuracy", df, metadata={"split": "test"}
        )

        assert ok is True
        (artifact,) = logged
        assert artifact.name == "mlp-seed0-per_instance_accuracy"
        assert artifact.type == "results"
        assert artifact.metadata == {
            "split": "test",
            "table": "per_instance_accuracy",
        }
        assert "per_instance_accuracy" in artifact.added

    def test_falls_back_to_run_id_when_unnamed(self):
        """A run without a name uses its id in the artifact name."""
        logged = []
        run = SimpleNamespace(name=None, id="r1", log_artifact=logged.append)

        log_results_table(run, "acc", pd.DataFrame({"a": [1]}))

        assert logged[0].name == "r1-acc"

    def test_skips_disabled_runs(self):
        """A disabled run logs nothing and reports False."""
        logged = []
        run = SimpleNamespace(
            disabled=True, name="m", id="r1", log_artifact=logged.append
        )

        assert log_results_table(run, "acc", pd.DataFrame()) is False
        assert logged == []

    def test_swallows_wandb_errors(self):
        """A logging failure warns and returns False instead of raising."""

        def boom(artifact):
            raise RuntimeError("no network")

        run = SimpleNamespace(name="m", id="r1", log_artifact=boom)

        assert log_results_table(run, "acc", pd.DataFrame()) is False

    def test_rejects_colon_in_table_name(self):
        """Table names containing `:` raise `ValueError`."""
        run = SimpleNamespace(name="m", id="r1", log_artifact=lambda a: None)

        with pytest.raises(ValueError, match="cannot contain ':'"):
            log_results_table(run, "bad:name", pd.DataFrame())


class TestDownloadResultsTables:
    """Tests for `download_results_tables`."""

    @staticmethod
    def _artifact(type_, table, df):
        return SimpleNamespace(
            type=type_,
            metadata={"table": table},
            get=lambda name: FakeTable(df),
        )

    def test_concats_matching_tables_with_run_columns(self):
        """Only matching `results` artifacts are kept, tagged by run."""
        df1 = pd.DataFrame({"idx": [0, 1], "correct": [1, 0]})
        df2 = pd.DataFrame({"idx": [0], "correct": [1]})
        run1 = SimpleNamespace(
            id="a",
            name="m-seed0",
            logged_artifacts=lambda: [
                self._artifact("results", "acc", df1),
                self._artifact("results", "other", df2),
                self._artifact("model", "acc", df2),
            ],
        )
        run2 = SimpleNamespace(
            id="b",
            name="m-seed1",
            logged_artifacts=lambda: [self._artifact("results", "acc", df2)],
        )

        out = download_results_tables([run1, run2], "acc")

        assert list(out.columns) == ["run_id", "name", "idx", "correct"]
        assert list(out["run_id"]) == ["a", "a", "b"]
        assert list(out["name"]) == ["m-seed0", "m-seed0", "m-seed1"]

    def test_rejects_tables_with_reserved_columns(self):
        """A table already holding `run_id` or `name` raises `ValueError`."""
        df = pd.DataFrame({"name": ["x"], "correct": [1]})
        run = SimpleNamespace(
            id="a",
            name="m",
            logged_artifacts=lambda: [self._artifact("results", "acc", df)],
        )

        with pytest.raises(ValueError, match="reserved column"):
            download_results_tables([run], "acc")

    def test_handles_missing_metadata_and_empty_result(self):
        """Artifacts without metadata are skipped; no match gives an empty
        frame with the run columns."""
        bare = SimpleNamespace(type="results", metadata=None)
        run = SimpleNamespace(
            id="a", name="m", logged_artifacts=lambda: [bare]
        )

        out = download_results_tables([run], "acc")

        assert out.empty
        assert list(out.columns) == ["run_id", "name"]


class TestWriteCsvs:
    """Tests for `write_csvs`."""

    def test_writes_runs_and_optional_history_csv(self, tmp_path, capsys):
        """Writes `runs.csv` and `history.csv` and prints row counts."""
        runs_df = pd.DataFrame([{"run_id": "1", "val_loss": 0.2}])
        hist_df = pd.DataFrame([{"run_id": "1", "epoch": 0, "loss": 0.5}])

        runs_path, hist_path = write_csvs(tmp_path / "wandb", runs_df, hist_df)

        assert runs_path.exists()
        assert hist_path is not None and hist_path.exists()
        out = capsys.readouterr().out
        assert "Wrote 1 runs to" in out
        assert "Wrote 1 history rows to" in out

    def test_writes_only_runs_csv_when_history_is_none(self, tmp_path):
        """Omitting `history_df` writes only `runs.csv` and returns `None`."""
        runs_df = pd.DataFrame([{"run_id": "1", "val_loss": 0.2}])

        runs_path, hist_path = write_csvs(tmp_path / "wandb", runs_df)

        assert runs_path.exists()
        assert hist_path is None
        assert not (tmp_path / "wandb" / "history.csv").exists()
