"""Download W&B runs for 2026-01-01_example to local CSVs (read-only)."""

import argparse
import os
from pathlib import Path

import pandas as pd

from ggl.utils.path import resolve_results_dir
from ggl.utils.wandb import (
    download_results_tables,
    fetch_runs,
    run_history,
    runs_table,
    write_csvs,
)

DEFAULT_EXPERIMENT = "2026-01-01_example"


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for downloading W&B runs."""
    parser = argparse.ArgumentParser(
        description="Download W&B runs for this experiment to local CSVs."
    )
    parser.add_argument(
        "--experiment",
        default=DEFAULT_EXPERIMENT,
        help="Experiment name in config.experiment.",
    )
    parser.add_argument(
        "--job-type",
        default=None,
        help="Optional W&B job_type filter (e.g., tune, final_eval).",
    )
    parser.add_argument(
        "--history",
        nargs="+",
        default=None,
        help="Optional metric keys to download per-step/epoch history.",
    )
    parser.add_argument(
        "--tables",
        nargs="+",
        default=None,
        help=(
            "Names of results tables to download (see log_results_table), "
            "written to <out-dir>/tables/<name>.csv."
        ),
    )
    parser.add_argument(
        "--x-key",
        default="epoch",
        help="X-axis column for history merging (default: epoch).",
    )
    parser.add_argument(
        "--all-states",
        action="store_true",
        help="Include unfinished runs (default: finished runs only).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help=(
            "Output folder (default: experiments/<experiment>/results/wandb)."
        ),
    )
    return parser.parse_args()


def main() -> None:
    """Fetch W&B runs and write runs.csv (and optional history.csv)."""
    args = parse_args()
    out_dir = args.out_dir or resolve_results_dir(
        args.experiment, subdirs=["wandb"]
    )

    runs = fetch_runs(
        args.experiment,
        job_type=args.job_type,
        finished_only=not args.all_states,
    )
    runs_df = runs_table(runs)

    history_df: pd.DataFrame | None = None
    if args.history:
        frames = []
        for run in runs:
            df = run_history(run, args.history, x_key=args.x_key)
            if not df.empty:
                df.insert(0, "run_id", run.id)
                df.insert(1, "name", run.name)
                frames.append(df)
        history_df = (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame(columns=["run_id", "name", args.x_key])
        )

    write_csvs(out_dir, runs_df, history_df)

    if args.tables:
        # Keep downloaded artifact files with the other results instead of
        # in a stray ./artifacts folder.
        os.environ["WANDB_ARTIFACT_DIR"] = str(Path(out_dir) / "artifacts")
    for table in args.tables or []:
        table_df = download_results_tables(runs, table)
        if table_df.empty:
            print(f"Warning: no runs logged a results table named {table!r}.")
        table_path = Path(out_dir) / "tables" / f"{table}.csv"
        table_path.parent.mkdir(parents=True, exist_ok=True)
        table_df.to_csv(table_path, index=False)
        print(f"Wrote {len(table_df)} rows to {table_path}")


if __name__ == "__main__":
    main()
