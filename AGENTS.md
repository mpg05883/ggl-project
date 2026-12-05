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
- Outputs: each experiment has its own `experiments/<experiment>/results/` directory for all results and large outputs
  (persistent storage, not purgeable scratch). Store checkpoints in a `checkpoints/` subdirectory inside that
  experiment's `results/` directory and log them to Weights & Biases.

## Cluster rules

- Don't run heavy compute on login nodes; use `sbatch` or the interactive launchers in `cli/utils/`.
- Cluster-specific setup (SLURM conventions, storage paths, module/env quirks) lives in `docs/clusters/<name>.md`.
  Before submitting or configuring any job, read the file for the cluster you're on (e.g. `docs/clusters/<name>.md`).

## Conventions

- Experiments: one `experiments/YYYY-MM-DD_<short-name>/` folder per experiment, with a `README.md` (setup, results,
  observations) and a results notebook. `experiments/README.md` holds only brief descriptions.
- When writing each experiment's `view_results.ipynb`, download results from Weights & Biases (wandb).
- Experiment ideas are drafted in `notes/writeups/<short-name>.md` (hypothesis, variables, baselines, metrics, what
  result would change our plans) and reviewed by the user before any code is scaffolded.
- Start a new experiment folder instead of rewriting an old one.
- Bug fixes to old experiments are allowed — make them in another checkout, never inside a checkout with a running job.
- Reusable code goes in `src/ggl/`; runnable scripts use argparse. TODO: add a `scripts/` dir if the project needs one.
- sbatch scripts for an experiment go in `cli/<experiment>/` and source `cli/utils/utils.sh`. Logs go under
  `experiments/<experiment>/logs/`, plus a `*.done` marker written via `get_done_file`.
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
- Before tuning hyperparameters or writing sweep/tuning scripts, read `docs/hyperparameter_tuning.md`.
- Before designing an experiment or writing data-loading, preprocessing or model code, read `docs/datasets.md` (sources,
  splits, preprocessing) and `docs/models.md` (checkpoints, configs). Take splits from there; never re-derive or guess
  them. If a doc is missing, a stub, or doesn't cover what you need, ask the user rather than filling it in.
- Keep those docs current: when you change a split, preprocessing step or model, update the doc in the same change. They
  should describe what the code does (e.g. name the function that builds each split and its seed), not replace it.

## Git conventions

- Branch names: `<type>/<short-description>` (kebab case, 2-4 words, no dates or run IDs). Types:
  `exp`, `feat`, `fix`, `refactor`, `docs`, `chore`. Multi-person repos may add a collaborator prefix
  (`<user>/exp/lora-rank-sweep`).
- Keep `main` runnable. Change it only through a PR whose `ci` check passes, using a squash merge. Never push directly
  to `main`, and never push to a branch after its PR merges.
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

## New-experiment checklist

1. Read `docs/datasets.md` and `docs/models.md`, then draft the experiment idea in `notes/writeups/<short-name>.md`
   using the datasets, splits, and models documented there.
2. Create `experiments/YYYY-MM-DD_<short-name>/` with a `README.md` and a results notebook; copy the example
   experiment as a starting point. `run.py` is optional.
3. Mirror it in `cli/<experiment>/` with sbatch scripts that source `cli/utils/utils.sh`.
4. Add a brief entry to `experiments/README.md`.
5. Run it as a dev run first; confirm before launching expensive GPU runs or large job arrays (`--real`).

## Gotchas

- Never tune hyperparameters or choose checkpoints on the test split.
- Fit learned preprocessing (scalers, tokenizers, normalization statistics) on training data only, unless the documented
  evaluation protocol explicitly requires otherwise.
- Split by the right unit (subject, series, document), not by row, to avoid leakage across splits.
- Fix random seeds and record configs, seeds, and the source commit in each experiment's README.
- TODO: add project-specific data-integrity and domain gotchas (e.g., "Missing values are stored as -999 instead of NaN
  in the raw CSVs" or "Timestamps are local time with DST gaps, not UTC").
