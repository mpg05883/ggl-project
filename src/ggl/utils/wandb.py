"""Weights & Biases experiment tracking and read-only run download helpers."""

import logging
import os
from argparse import Namespace
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pandas as pd
import wandb
from dotenv import load_dotenv
from wandb import Run

from ggl.utils.path import resolve_dotenv_file

logger = logging.getLogger(__name__)


def _args_to_dict(args: Namespace | Mapping[str, Any]) -> dict[str, Any]:
    """Convert a Namespace, Mapping, or OmegaConf DictConfig to a plain
    dict."""
    if isinstance(args, Namespace):
        return dict(vars(args))
    if not isinstance(args, dict):
        try:
            from omegaconf import OmegaConf

            if OmegaConf.is_config(args):
                container = OmegaConf.to_container(args, resolve=True)
                if isinstance(container, dict):
                    return container
        except ImportError:
            pass
    if isinstance(args, Mapping):
        return dict(args)
    raise TypeError(
        "Expected Namespace, Mapping, or DictConfig, "
        f"got {type(args).__name__}"
    )


def init_run(
    args: Namespace | Mapping[str, Any],
    *,
    job_type: str,
    name: str,
    group: str | None = None,
    config: dict[str, Any] | None = None,
    tags: list[str] | None = None,
    notes: str | None = None,
) -> Run:
    """Start a W&B run. Does nothing if `wandb_mode` is set to "disabled".

    Args:
        args (Namespace | Mapping[str, Any]): Parsed CLI arguments or a Hydra
            `DictConfig` / mapping. All entries (with interpolations resolved
            for OmegaConf configs) are logged as the run config.
        job_type (str): The kind of run (e.g., "tune", "final_eval"). A
            matching `job:<job_type>` tag is added automatically.
        name (str): The run name. Must not contain `:` (use `-` instead).
        group (str | None): Groups runs of one experiment. Defaults to
            `experiment` or `exp_name` from `args`.
        config (dict[str, Any] | None): Additional config values to add to the
            run config. Defaults to None.
        tags (list[str] | None): Tags for filtering runs in the UI. Defaults to
            None.
        notes (str | None): Notes for the run. Defaults to None.

    Returns:
        Run: The active run, which is a disabled run if tracking is off or
            failed to start.

    Raises:
        ValueError: If `name` contains `:`, which W&B disallows in artifact
            names.
    """
    if ":" in name:
        raise ValueError(
            f"W&B run name {name!r} cannot contain ':' (use '-' instead)."
        )

    args_dict = _args_to_dict(args)

    # If wandb_mode is set to "disabled", return a disabled run
    if args_dict.get("wandb_mode", "disabled") == "disabled":
        os.environ["WANDB_MODE"] = "disabled"
        return wandb.init(mode="disabled")

    experiment = args_dict.get("experiment") or args_dict.get("exp_name")

    # Default group to <experiment> if not provided
    if group is None and experiment is not None:
        group = experiment

    merged_config = {**args_dict, **(config or {})}
    if experiment is not None:
        merged_config.setdefault("experiment", experiment)

    merged_tags = list(tags) if tags is not None else []
    job_tag = f"job:{job_type}"
    if job_tag not in merged_tags:
        merged_tags.append(job_tag)

    load_dotenv(resolve_dotenv_file())

    kwargs: dict[str, Any] = {
        "mode": args_dict["wandb_mode"],
        "project": os.environ.get("WANDB_PROJECT"),
        "entity": os.environ.get("WANDB_ENTITY"),
        "name": name,
        "group": group,
        "job_type": job_type,
        "tags": merged_tags,
        "config": merged_config,
        "notes": notes,
    }

    try:
        return wandb.init(**kwargs)
    except Exception as e:  # noqa: BLE001 - never let tracking kill a job
        logger.warning(f"W&B tracking disabled: could not start a run ({e})")
        os.environ["WANDB_MODE"] = "disabled"
        return wandb.init(mode="disabled")


def create_slurm_config() -> dict[str, Any]:
    """Create a W&B config containing SLURM environment variables.

    Returns:
        dict[str, Any]: The W&B config.
    """
    job_id = os.environ.get("SLURM_JOB_ID")
    job_name = os.environ.get("SLURM_JOB_NAME")
    array_job_id = os.environ.get("SLURM_ARRAY_JOB_ID")
    array_task_id = os.environ.get("SLURM_ARRAY_TASK_ID")

    # Convert SLURM environment variables to integers if they are not None.
    if job_id is not None:
        job_id = int(job_id)
    if array_job_id is not None:
        array_job_id = int(array_job_id)
    if array_task_id is not None:
        array_task_id = int(array_task_id)

    return {
        "slurm_job_id": job_id,
        "slurm_job_name": job_name,
        "slurm_array_job_id": array_job_id,
        "slurm_array_task_id": array_task_id,
    }


def parse_tags(tags: Iterable[str] | None) -> dict[str, str]:
    """Parse `key:value` W&B tags into a dictionary.

    Args:
        tags (Iterable[str] | None): Tag strings from a W&B run. Tags without
            `:` are ignored.

    Returns:
        dict[str, str]: Mapping from tag key to tag value.
    """
    if not tags:
        return {}
    parsed: dict[str, str] = {}
    for tag in tags:
        if ":" in tag:
            key, value = tag.split(":", 1)
            parsed[key] = value
    return parsed


def fetch_runs(
    experiment: str,
    *,
    job_type: str | None = None,
    finished_only: bool = True,
    timeout: int = 60,
    per_page: int = 200,
) -> list[Any]:
    """Query W&B runs for an experiment (read-only).

    Reads `WANDB_ENTITY` and `WANDB_PROJECT` from the environment or `.env`.

    Args:
        experiment (str): Experiment name stored in `config.experiment`.
        job_type (str | None): Optional W&B `job_type` filter. Defaults to
            None.
        finished_only (bool): If True, return only runs with `state=finished`.
            Defaults to True.
        timeout (int): W&B API request timeout in seconds. Defaults to 60.
        per_page (int): Number of runs fetched per API page. Defaults to 200.

    Returns:
        list[Any]: Matching W&B run objects.

    Raises:
        ValueError: If `WANDB_ENTITY` or `WANDB_PROJECT` is not set.
    """
    load_dotenv(resolve_dotenv_file())
    entity = os.environ.get("WANDB_ENTITY")
    project = os.environ.get("WANDB_PROJECT")
    if not entity or not project:
        raise ValueError(
            "WANDB_ENTITY and WANDB_PROJECT must be set in .env or "
            "the environment."
        )

    filters: dict[str, Any] = {"config.experiment": experiment}
    if job_type is not None:
        filters["jobType"] = job_type
    if finished_only:
        filters["state"] = "finished"

    api = wandb.Api(timeout=timeout)
    return list(
        api.runs(f"{entity}/{project}", filters=filters, per_page=per_page)
    )


def runs_table(runs: Iterable[Any]) -> pd.DataFrame:
    """Build a one-row-per-run DataFrame from W&B runs.

    Flattens each run's config with `pd.json_normalize` and adds standard run
    metadata (`run_id`, `name`, `group`, `job_type`, `state`, `tags`) plus all
    non-underscore summary keys.

    Args:
        runs (Iterable[Any]): W&B run objects (or fakes with matching fields).

    Returns:
        pd.DataFrame: Table with one row per run.
    """
    rows: list[dict[str, Any]] = []
    for run in runs:
        raw_config = dict(getattr(run, "config", None) or {})
        flat_config: dict[str, Any] = {}
        if raw_config:
            norm = pd.json_normalize(raw_config, sep=".")
            flat_config = norm.iloc[0].to_dict()

        raw_summary = dict(getattr(run, "summary", None) or {})
        summary = {
            k: v for k, v in raw_summary.items() if not str(k).startswith("_")
        }

        tags = list(getattr(run, "tags", None) or [])
        row: dict[str, Any] = {
            **flat_config,
            **summary,
            "run_id": run.id,
            "name": run.name,
            "group": getattr(run, "group", None),
            "job_type": getattr(run, "job_type", None),
            "state": getattr(run, "state", None),
            "tags": ",".join(tags),
        }
        rows.append(row)

    return pd.DataFrame(rows)


def run_history(
    run: Any,
    keys: Iterable[str],
    x_key: str = "epoch",
) -> pd.DataFrame:
    """Fetch per-step/per-epoch metric history for one W&B run.

    Fetches each metric in its own `run.history(keys=[x_key, key])` call and
    outer-merges on `x_key`, because metrics logged at different steps return
    no rows in a single call. Metrics not logged by the run are skipped.

    Args:
        run (Any): W&B run object (or fake with `.history(keys=...)`).
        keys (Iterable[str]): Metric keys to fetch.
        x_key (str): X-axis column to merge on (e.g., `"epoch"` or `"step"`).
            Defaults to `"epoch"`.

    Returns:
        pd.DataFrame: Merged history DataFrame sorted by `x_key`.
    """
    merged: pd.DataFrame | None = None
    for key in keys:
        df = run.history(keys=[x_key, key])
        if df is None or df.empty or x_key not in df.columns:
            continue
        if key not in df.columns:
            continue
        subset = df[[x_key, key]].dropna(subset=[x_key])
        if subset.empty:
            continue
        if merged is None:
            merged = subset
        else:
            merged = pd.merge(merged, subset, on=x_key, how="outer")

    if merged is None:
        return pd.DataFrame(columns=[x_key])
    return merged.sort_values(x_key).reset_index(drop=True)


def log_results_table(
    run: Run,
    name: str,
    df: pd.DataFrame,
    *,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Log raw result rows to W&B as a `results` artifact holding a table.

    Use this for the data behind every plot (e.g., one row per instance with
    its correctness), so figures can be redrawn locally from the download.
    W&B failures are logged as warnings, never raised: tracking must not
    kill a job.

    Args:
        run (Run): Active run from `init_run`.
        name (str): Table name describing its content (e.g.,
            `per_instance_accuracy`). Must not contain `:`.
        df (pd.DataFrame): Raw rows to save.
        metadata (dict[str, Any] | None): Extra artifact metadata. Defaults to
            None.

    Returns:
        bool: True if the artifact was logged, False if tracking is disabled
            or logging failed.

    Raises:
        ValueError: If `name` contains `:`, which W&B disallows in artifact
            names (a programming error, like in `init_run`).
    """
    if ":" in name:
        raise ValueError(
            f"Table name {name!r} cannot contain ':' (use '-' instead)."
        )
    if getattr(run, "disabled", False):
        return False
    try:
        artifact = wandb.Artifact(
            name=f"{run.name or run.id}-{name}",
            type="results",
            metadata={**(metadata or {}), "table": name},
        )
        artifact.add(wandb.Table(dataframe=df), name)
        run.log_artifact(artifact)
    except Exception as e:  # noqa: BLE001 - never let tracking kill a job
        logger.warning(f"Could not log results table {name!r} ({e})")
        return False
    return True


def download_results_tables(
    runs: Iterable[Any],
    name: str,
) -> pd.DataFrame:
    """Download a results table logged by `log_results_table` for each run.

    Args:
        runs (Iterable[Any]): W&B run objects from `fetch_runs`.
        name (str): Table name passed to `log_results_table`.

    Returns:
        pd.DataFrame: Rows of all runs' tables, with `run_id` and `name`
            columns prepended. Empty if no run logged this table.

    Raises:
        ValueError: If a table already has a `run_id` or `name` column.
    """
    frames: list[pd.DataFrame] = []
    for run in runs:
        for artifact in run.logged_artifacts():
            meta = getattr(artifact, "metadata", None) or {}
            if artifact.type != "results" or meta.get("table") != name:
                continue
            df = artifact.get(name).get_dataframe()
            clash = {"run_id", "name"} & set(df.columns)
            if clash:
                raise ValueError(
                    f"Table {name!r} has reserved column(s) {sorted(clash)}; "
                    "rename them before logging."
                )
            df.insert(0, "run_id", run.id)
            df.insert(1, "name", run.name)
            frames.append(df)
    if not frames:
        return pd.DataFrame(columns=["run_id", "name"])
    return pd.concat(frames, ignore_index=True)


def write_csvs(
    out_dir: str | Path,
    runs_df: pd.DataFrame,
    history_df: pd.DataFrame | None = None,
) -> tuple[Path, Path | None]:
    """Write downloaded W&B DataFrames to CSV files.

    Args:
        out_dir (str | Path): Output directory (created if missing).
        runs_df (pd.DataFrame): One-row-per-run summary DataFrame.
        history_df (pd.DataFrame | None): Optional per-step/per-epoch history
            DataFrame. Defaults to None.

    Returns:
        tuple[Path, Path | None]: Paths to `runs.csv` and optional
            `history.csv`.
    """
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)

    runs_path = target / "runs.csv"
    runs_df.to_csv(runs_path, index=False)
    print(f"Wrote {len(runs_df)} runs to {runs_path}")

    history_path: Path | None = None
    if history_df is not None:
        history_path = target / "history.csv"
        history_df.to_csv(history_path, index=False)
        print(f"Wrote {len(history_df)} history rows to {history_path}")

    return runs_path, history_path
