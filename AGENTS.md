# ggl — Agent Instructions

If this file still contains `TODO:` placeholders, tell the user to run `/init-project`. Don't ask about them yourself.

## Project overview

TODO: 1-4 lines on what this project is, the data, the model(s), and the main components.

TODO: run /init-project to fill in this file and rename "ggl" (the placeholder project name) to the real one.

Commands, setup, and directory structure are in `README.md`. This file holds the rules and context that aren't obvious
from the code.

## Boundaries

- Don't delete `experiments/<experiment>/results/` directories.
- Root `data/` directory: You may add new files (e.g., new datasets). Never modify existing files in `data/`.
  Only delete files in `data/` when the user explicitly asks.
- Only launch expensive GPU runs or large job arrays when the user explicitly asks.
- Do NOT read files in `notes/meetings/` unless explicitly requested (private meeting notes). The rest of `notes/`
  is shared context and fine to read (`notes/paper/` holds curated results, tables, and figures for the final paper).

## Environment

- Package manager: uv (NOT conda, NOT pip directly). Add dependencies with `uv add` (or `uv add --dev` for dev tools),
  not by hand-editing `pyproject.toml`, and commit `uv.lock`. `uv sync` installs the default dev group. Python version:
  see `pyproject.toml`. Virtual env: `.venv/` at the project root. mutmut runs on Linux or WSL, not native Windows.
- Secrets and local settings live in `.env` (gitignored), loaded by `load_env_vars` in `cli/utils/utils.sh`.
- Compute: local and TODO: <cluster name> — partition and resource defaults are set in the header of each `cli/`
  script (the interactive launchers also read the `PARTITION` env var).
- Outputs: each experiment has its own `experiments/<experiment>/results/` directory for all kept outputs
  (persistent storage, not purgeable scratch): checkpoints in `results/checkpoints/` (also logged to W&B), plots in
  `results/figures/`, and downloaded W&B CSVs in `results/wandb/`.

## Cluster rules

- Don't run heavy compute on login nodes; use `sbatch` or the interactive launchers in `cli/utils/`.
- Submit dev runs to the `gpu_devel` partition for GPU dev jobs and the `devel` partition for CPU dev jobs.
- **Keep hardware consistent:** Default to the same GPU type (and similar node setup) as earlier runs in the same
  experiment, and as recent experiments you want to compare against. This is a preference, not a hard rule. If you
  must deviate (queue wait, memory needs), pick the closest alternative and tell the user. Never mix GPU types within
  a single comparison (e.g., one sweep) without telling the user. The only exception is dev jobs on `gpu_devel`,
  which may use any GPU.
- **Record hardware:** Every experiment README has a "Hardware" line under Setup: GPU type and count, CPU/node type,
  and partition (take them from the job's actual allocation, not from what was requested). For W&B-logged runs, read
  `wandb.Api().run("<entity>/<project>/<run_id>").metadata` (keys `gpu`, `gpu_count`, `cpu["model"]`,
  `slurm["job_partition"]`, `host`); otherwise use `nvidia-smi` and `scontrol show job`. Before launching a real run,
  read the Hardware lines of earlier experiments and match them.
- Cluster-specific setup (SLURM conventions, storage paths, module/env quirks) lives in `docs/clusters/<name>.md`.
  Before submitting or configuring any job, read the file for the cluster you're on (e.g. `docs/clusters/<name>.md`).

## Conventions

- Experiments: one `experiments/YYYY-MM-DD_<short-name>/` folder per experiment, with a `README.md` (setup, results,
  observations) and a results notebook. `experiments/README.md` holds only brief descriptions.
- Each experiment gets a read-only `download_wandb.py` (with matching `cli/<experiment>/download_wandb.sh`) to
  download W&B runs into `results/wandb/`; `view_results.ipynb` reads those local CSVs.
- For designing and scaffolding new experiments, ablations, sweeps, baseline comparisons, or EDA, use the global
  `design-experiment` skill (drafts `notes/writeups/YYYY-MM-DD_<short-name>.md` for review before scaffolding).
- Start a new experiment folder instead of rewriting an old one.
- Bug fixes to old experiments are allowed — make them in another checkout, never inside a checkout with a running job.
- Reusable code goes in `src/ggl/`; runnable scripts use argparse. TODO: add a `scripts/` dir if the project needs one.
- sbatch scripts for an experiment go in `cli/<experiment>/` and source `cli/utils/utils.sh`. Logs go under
  `experiments/<experiment>/logs/` (SLURM logs, `*.done` markers via `get_done_file`, and Hydra single-run/sweep logs
  under `logs/hydra/{runs,sweeps}/`).
- Tests mirror `src/` (`src/ggl/utils/wandb.py` is tested in `tests/ggl/utils/test_wandb.py`).
- Keep shared fakes and builders in `tests/helpers/` and reusable fixtures in `conftest.py`. Never import one test
  module from another.
- Avoid network access and real model calls in unit tests unless the project defines a separate external test suite
  (full test conventions in `README.md`).
- Code style: ruff, line length 79. Comments and docstrings must wrap at 79 characters (counting indentation, `#`, and
  quotes), with triple quotes for docstrings and Args-style continuations indented one extra level. Before claiming
  done, run `uv run ruff format` and `uv run ruff check` on touched files unless a hook already succeeded on those edits.
- Experiment tracking uses Weights & Biases (`--real` marks an actual, possibly expensive run and turns tracking on;
  otherwise tracking is `disabled`).

- Before designing an experiment or writing data-loading, preprocessing or model code, read `docs/datasets.md` (sources,
  splits, preprocessing) and `docs/models.md` (checkpoints, configs). Take splits from there; never re-derive or guess
  them. If a doc is missing, a stub, or doesn't cover what you need, ask the user rather than filling it in.
- Keep those docs current: when you change a split, preprocessing step or model, update the doc in the same change. They
  should describe what the code does (e.g. name the function that builds each split and its seed), not replace it.

## Weights & Biases conventions

- **Off by default:** Dev and timing runs never log. Confirm with the user before any real run that logs to W&B.
- **No hard-coded identity:** Project and entity come from `WANDB_PROJECT` / `WANDB_ENTITY` in `.env`.
- **One group per experiment:** Group = the experiment folder name (`YYYY-MM-DD_<short-name>`). Don't create
  per-config or per-tuple groups.
- **Config:** Log the full resolved config with a top-level `experiment` key so runs can be queried with
  `filters={"config.experiment": ...}`.
- **Run name:** `<model>_<data>_seed<N>` (adapt with key experiment dimensions). Swept variables not in the name
  (e.g., `lr`) go in the config and in a tag.
- **Tags:** Use `key:value` strings (`model:`, `data:`, `seed:`, plus experiment-specific variables like `lr:1e-3`).
- **`job_type`:** Separate run kinds within a group (`tune`, `best_config`, `final_eval`), each with a matching
  `job:<type>` tag (`init_run` adds `job:<job_type>` automatically).
- **Artifacts:** Upload the best checkpoint as a `model` artifact named after the run with alias `best`. Result
  tables are `results` artifacts.
- **Save raw results:** Whenever an experiment produces results, log the underlying data (one row per
  instance/example, plus keys like model, seed, split) with `log_results_table`, not just summary metrics. Plots must
  be reproducible from the downloaded tables alone. Name tables by content (`per_instance_accuracy`). Never log only
  aggregates.
- **Artifact and run names:** Never use `:` (not allowed in W&B artifact names). Use `-` as the separator.
- **Tracking must never kill a job:** Catch W&B errors and fall back to `disabled` mode.
- **Read-back:** Each experiment gets a read-only `download_wandb.py` (calling `ggl.utils.wandb` helpers) and
  `cli/<experiment>/download_wandb.sh` that filter on `config.experiment` and write CSVs to gitignored
  `results/wandb/`. The results notebook reads those CSVs. `download_wandb.py` must download every table the
  experiment logs (`--tables <name>`, written to `results/wandb/tables/<name>.csv`), and the notebook plots from those
  CSVs only.

## Git conventions

- Branch names: `<type>/<short-description>` (kebab case, 2-4 words, no dates or run IDs). Types:
  `exp`, `feat`, `fix`, `refactor`, `docs`, `chore`. Multi-person repos may add a collaborator prefix
  (`<user>/exp/lora-rank-sweep`).
- Keep `main` runnable. Change it only through a PR whose `ci` check passes, using a squash merge. Never push directly
  to `main`, and never push to a branch after its PR merges.
- PRs auto-merge (squash) once `ci` passes, via `.github/workflows/auto-merge.yml`. Add the `no-auto-merge` label
  to a PR that needs a human look first. Don't merge a PR by hand before `ci` is green.
- `exp/` branches: create from `main` naming the question or variable (`exp/lora-rank-sweep`, not outcome). Keep
  scaffold, dev run, and results on `exp/<name>` and record the launch commit in the experiment README (only open a
  follow-up branch if `exp/<name>` already merged). Tag dead ends as `archive/exp/<name>` instead of merging.
- Launch long-running real jobs from a clean, committed checkout (on `main` or the experiment's branch) and never edit
  files or switch branches there while jobs are queued or running. Develop concurrently in separate worktrees
  (`<project>-wt/`). Obtain authorization before changing GitHub repository settings.
- Confirm before deleting branches or worktrees. Before removing a worktree, run `git status --ignored` inside it and
  preserve results, checkpoints, and untracked files.
- Record configs, seeds, and the code commit so results are reproducible. Full lifecycle, 5-branch cap, and weekly
  review: "Git Workflow" in `README.md`.

## Gotchas

- Never tune hyperparameters or choose checkpoints on the test split.
- Fit learned preprocessing (scalers, tokenizers, normalization statistics) on training data only, unless the documented
  evaluation protocol explicitly requires otherwise.
- Split by the right unit (subject, series, document), not by row, to avoid leakage across splits.
- Fix random seeds and record configs, seeds, and the source commit in each experiment's README.
- TODO: add project-specific data-integrity and domain gotchas (e.g., "Missing values are stored as -999 instead of NaN
  in the raw CSVs" or "Timestamps are local time with DST gaps, not UTC").
