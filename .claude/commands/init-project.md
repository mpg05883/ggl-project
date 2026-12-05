---
description: Initialize a project from this template, rename "ggl", and set up Codecov coverage uploads.
disable-model-invocation: true
---

Initialize this project from the template. Run once. Do not read anything in `notes/meetings/`. Do not commit.

"Machinery lines" in `AGENTS.md` are the two lines that point to this command: the sentence under the title that
starts "If this file still contains `TODO:` placeholders" and the `TODO: run /init-project ...` line in the
Project overview. They do not count as TODOs to fill in.

## Steps

1. Read `AGENTS.md` and `README.md` and list every remaining `TODO:` line, ignoring the machinery lines.

2. Ask the questions in four batches, not one per TODO. Every question accepts "Skip / I don't know" as an answer.
   - Ask every question in a dialog box with the AskUserQuestion tool, one tool call per batch (at most four
     questions per call; split a larger batch into several calls). Do not ask any batch question as chat text:
     the dialog hides the chat, so chat questions go unseen and the run looks like it stopped.
   - AskUserQuestion rejects the whole call if any question has fewer than two options. Give every question
     2-4 options: "Skip / I don't know" plus at least one real choice. The dialog adds an "Other" box for typed
     answers automatically, so don't add your own "Other" option. For free-text questions, say in the question
     text to type the answer in "Other".
   - Second options for free-text questions (use these, or something equally concrete from the repo):
     overview: a 1-4 line draft built from the repo name, `README.md` and `gh repo view` (mark it as a draft);
     email: the resolved `git config user.email` value as "(Recommended)"; datasets
     and components: "None yet"; gotchas: "None yet (keep universal
     leakage rules only)".
   - Use an option's text only if the user picks it. A typed "Other" answer replaces the options.
   - After a batch's dialog returns, call AskUserQuestion for the next batch right away, in the same turn.
     Do not end the turn between batches. After Batch 4, continue with step 3.
   - If AskUserQuestion is not available, ask each batch as plain numbered questions in one chat message and
     wait for the reply.
   - Batch 1: the project name (recommended default: the GitHub repo name, see step 5; resolve it before asking),
     a 1-4 line overview of what the project is, and the email for `#SBATCH --mail-user=`
     (recommended default: `git config user.email`). Resolve the repo name, README and git email before the dialog.
   - Batch 2: the data and the main components (which datasets; which models or modules).
   - Batch 3: compute.
     - Which cluster does it run on (projects run locally and on a cluster)?
   - Batch 4: project-specific gotchas and data-integrity rules (the file already keeps the 4 universal leakage rules
     always on; ask only for dataset-, model-, or protocol-specific gotchas to add, e.g., "Missing values are stored
     as -999 instead of NaN in the raw CSVs" or "Timestamps are local time with DST gaps, not UTC"), whether the
     project needs a `scripts/` directory, and whether the project wants a `conf/` directory with Hydra (`hydra-core`)
     for YAML configs (options: `No — keep argparse only`, `Yes — install hydra-core, scaffold conf/ and docs/config.md`,
     `Skip / I don't know`).

3. If an answer is skipped or "don't know", leave that TODO in place. Never invent answers or fill in
   plausible-sounding defaults.

4. Write the answers into `AGENTS.md` and `README.md`: replace the matching TODOs, and update the Project overview and
   layout to match (for example, add `scripts/` if wanted, and remove the `TODO: add a scripts/ dir` note either way
   once answered).
   - Overview: write the README's one-paragraph description from the Batch 1 and 2 answers (what the project studies,
     the data, the main components), keeping it consistent with the Project overview in `AGENTS.md`. If those answers
     were skipped, leave the README TODO in place.
   - Compute: always keep the "Cluster rules" section in `AGENTS.md` and write the Compute line as
     "local and <cluster>".
   - Mail: set `#SBATCH --mail-user=` in every `cli/**/run.sh` to the email given.
   - Config (Hydra): if the user answered Yes to `conf/` in Batch 4, run `uv add hydra-core`, keep `conf/`, add
     `conf/` to `Project Structure` in `README.md`, add a 1-line pointer in `AGENTS.md` under `## Conventions`
     ("Before adding or modifying configs in `conf/` or writing Hydra entry points, read `docs/config.md` and keep
     it current when config groups change."), and create `docs/config.md` covering:
     - Layout (`conf/config.yaml`, `data/`, `model/`, `trainer/`, `experiment/default.yaml` + per-experiment overrides).
     - Rules: (1) one concern per group (`trainer=dev`, `optim=adamw`); (2) derived values use interpolation
       (`${trainer.lr}`), never copies; (3) `exp_name` and `name` are set once in `experiment/default.yaml`, inherited
       via `- default`, and overridden to add what varies (never rename `model.name`); (4) experiment files are
       overrides only (`# @package _global_`); (5) machine paths and secrets come from env vars.
     - Entry-point usage: `@hydra.main(version_base=None, config_path="conf", config_name="config")` passing `cfg`
       straight to `init_run(cfg, job_type="tune", name=cfg.name)` (resolves interpolations, logs full config when
       `wandb_mode=online`, maps `exp_name` to W&B `group` and `config.experiment`) and using
       `hydra.utils.instantiate(cfg.model.net)` / `instantiate(cfg.trainer, callbacks=...)`, with `run.finish()` in
       `finally`.
     - Growth patterns (`objective/`, `optim/`, `callbacks/` as a dict, `trainer/dev.yaml`, `sweep/` with
       `# @package hydra.sweeper`) and gotchas (never name a defaults option `off`/`on` since YAML parses them as
       booleans; lists replace rather than merge; keep `trainer` to `Trainer` kwargs when using `instantiate`).
     If the user answered No, delete `conf/` and do not install `hydra-core` or create `docs/config.md`. If skipped,
     leave `conf/` as-is without installing `hydra-core` or creating `docs/config.md`.

5. Rename `ggl` to the project name:
   - Default package name: the GitHub repo's name, lowercased, with spaces replaced by underscores (repo `GIFT Eval`
     gives `gift_eval`). Get the repo name from `gh repo view --json name -q .name`, or failing that from the
     `origin` remote URL (`git remote get-url origin`, last path segment without `.git`). If neither works, derive it
     from the project name given in Batch 1 the same way.
   - Make sure the result is Python-safe: letters, digits and underscores only (replace any other character with an
     underscore), not starting with a digit, not a Python keyword. The Batch 1 answer is the confirmation.
     Ask again only if the answer needed changes to become Python-safe.
   - Rename every whole-word `ggl`: `src/ggl/`, `tests/ggl/`, `cli/tests/ggl.sh` (use `git mv`), imports,
     `pyproject.toml` (project name and the hatch `packages` entry), `AGENTS.md` (title), `README.md`,
     and the files under `experiments/`. Find them with `grep -rIlw ggl . --exclude-dir=.git --exclude-dir=.venv
     --exclude-dir=worktrees --exclude=uv.lock`. Don't hand-edit `uv.lock`.
   - Run `uv sync`, `uv run ruff check .` and `uv run pytest`, and report the results. If anything
     fails, show the failure to the user before fixing it.

6. Set up Codecov using `docs/codecov.md` after renaming the package:
   - Keep coverage enabled by default. Confirm that the default dev group includes
     `pytest-cov`, coverage targets `src/`, and CI uploads `coverage.xml`
     with Codecov OIDC authentication.
   - Follow the repository connection and verification steps in the guide.
     Record the new repository's dashboard URL in the README.
   - Generate the local coverage report and report the measured coverage.
     If account access or an initial pushed CI run is still needed, name
     that exact remaining action. Do not claim Codecov is connected yet.
   - Initialize the README's CI and Codecov badges with
     `uv run python cli/utils/init_readme_badges.py --repository OWNER/REPO`.
     Resolve OWNER/REPO from the new repository's GitHub metadata or origin.
     Do not use the Python package name or keep the template's repository.
     For a private repository, obtain its Codecov badge image URL as the
     guide describes. Pass it with `--codecov-badge-url` when available.
     If the remote or badge access is unavailable, report what is pending.

7. Ask the user for authorization to change repository settings. If they agree, enable squash/auto-merge and
   auto-delete branches with `gh repo edit --enable-auto-merge --enable-squash-merge --delete-branch-on-merge`, and
   apply the `main` ruleset with
   `gh api repos/OWNER/REPO/rulesets --method POST --input .github/rulesets/protect-main.json`. Resolve OWNER/REPO as
   in step 6. Report the ruleset id, or the exact error. If they decline, or the plan does not support rulesets, say
   so and point to "One-time GitHub setup" in `README.md`.

8. If `CLAUDE.md` exists and contains only `@AGENTS.md`, leave it alone.

9. Show the full `git diff` (and `git status` for new or renamed files).

10. Cleanup, in two parts:
   - Always: remove from `README.md` the `[!IMPORTANT]` callout under the title and the whole "Starting a New Project"
     section (through the line before the next `##` heading). Delete `cli/utils/init_readme_badges.py` and
     `docs/codecov.md` once step 6 is complete. Delete the example experiment folders
     (`experiments/2026-01-01_example/`, `cli/2026-01-01_example/`) only if the user asks.
   - Only if no non-machinery `TODO:` remains in `AGENTS.md`: delete `.claude/commands/init-project.md` and
     `.agents/skills/source-command-init-project/SKILL.md`, and remove both machinery lines from `AGENTS.md`. If any
     TODOs remain, keep them and both lines, and tell the user which TODOs are left, including any in `README.md`
     and `cli/` scripts.
