"""Scaffold optional Hydra `conf/` directory and `docs/config.md`.

Called once by `/init-project` if the user opts into Hydra configs, then
deleted during Step 10 cleanup.
"""

import argparse
from pathlib import Path

CONFIG_YAML = """\
# Defaults list plus cross-cutting keys only. _self_ is first, so groups
# and experiment files override this file.
defaults:
  - _self_
  - data: example
  - model: example
  - trainer: default
  - experiment: default # select with experiment=<name> (no "+")

seed: 2021 # sweep with: -m seed=1,2,3
wandb_mode: disabled # override with wandb_mode=online for --real runs

# Set OUTPUT_DIR / DATA_DIR in the environment for persistent storage.
paths:
  output_root: ${oc.env:OUTPUT_DIR,experiments}
  output_dir: ${paths.output_root}/${exp_name}/results/${name}
  log_dir: ${paths.output_root}/${exp_name}/logs
  data_dir: ${oc.env:DATA_DIR,data}

hydra:
  job:
    chdir: false
  run:
    dir: ${paths.log_dir}/hydra/runs/${now:%Y-%m-%d_%H-%M-%S}_${name}
  sweep:
    dir: ${paths.log_dir}/hydra/sweeps/${now:%Y-%m-%d_%H-%M-%S}
    subdir: ${hydra.job.num}_${name}
  output_subdir: null
"""

DATA_EXAMPLE_YAML = """\
name: example
root: ${paths.data_dir}
"""

MODEL_EXAMPLE_YAML = """\
name: example # matches the file name
net:
  _target_: {package}.models.Example
  input_dim: 8
  hidden_dim: 128
"""

TRAINER_DEFAULT_YAML = """\
max_epochs: 20
batch_size: 32
lr: 1.0e-3
"""

EXPERIMENT_DEFAULT_YAML = """\
# @package _global_
# Settings every experiment starts from. An experiment file inherits them
# with `- default` in its defaults list and overrides what it changes.
# `exp_name` is not called `experiment`: that would collide with the
# config group of the same name.
exp_name: dev # experiment folder name
name: ${model.name}_${data.name}_seed${seed} # run name, paths derive from it
"""

EXPERIMENT_EXAMPLE_YAML = """\
# @package _global_
# Example experiment: does a lower learning rate help the example model?
# State the question and link the writeup (notes/writeups/<date>_<name>.md)
# here. Select it with experiment=example, the dataset with data=<name> and
# the seed with seed=<n>. Everything else is the default (batch 32, 20
# epochs). The run name carries the lr so sweep runs never share a folder.
defaults:
  - default
  - override /model: example
  - _self_

exp_name: 2026-01-01_example
name: ${model.name}_${data.name}_seed${seed}_lr${trainer.lr}
trainer:
  lr: 3.0e-4
"""

CONFIG_DOC_MD = """\
# Hydra config

Minimal skeleton. Rename the examples and add groups as needed.

```text
conf/
  config.yaml   defaults list, seed, paths
  data/         one file per dataset
  model/        one file per model
  trainer/      training settings
  experiment/   default.yaml + one file per experiment
```

## Rules

1. One concern per group. Swap with `trainer=dev`, `optim=adamw`.
2. Derived values use interpolation (`${{trainer.lr}}`), never copies.
3. `exp_name` (the experiment folder) and the run `name` are set once in
   `experiment/default.yaml`. An experiment inherits it with `- default`
   and overrides them to add what varies. It never renames `model.name`.
4. Experiment files are overrides only (`# @package _global_`).
5. Machine paths and secrets come from env vars.

## Entry-point usage

Pass `cfg` straight to `init_run`: it resolves OmegaConf interpolations,
logs the full config to W&B when `wandb_mode=online`, and maps `exp_name`
to both W&B `group` and `config.experiment` (so `download_wandb.py` can
query runs by experiment).

```python
import hydra
from hydra.utils import instantiate
from omegaconf import DictConfig, OmegaConf

from {package}.utils.wandb import init_run


@hydra.main(version_base=None, config_path="conf", config_name="config")
def main(cfg: DictConfig) -> None:
    print(OmegaConf.to_yaml(cfg, resolve=True))
    run = init_run(cfg, job_type="tune", name=cfg.name)
    try:
        # Instantiate pieces from the config, for example:
        # model = instantiate(cfg.model.net)
        # trainer = instantiate(
        #     cfg.trainer, callbacks=list(instantiate(cfg.callbacks).values())
        # )
        pass
    finally:
        run.finish()


if __name__ == "__main__":
    main()
```

## Outputs

Hydra logs and sweep metadata go under `experiments/<exp_name>/logs/hydra/`
(or `$OUTPUT_DIR/<exp_name>/logs/hydra/`), gitignored by
`experiments/*/logs/`:

```text
experiments/<exp_name>/logs/hydra/
  runs/<YYYY-MM-DD_HH-MM-SS>_<name>/        single runs (hydra.run.dir)
  sweeps/<YYYY-MM-DD_HH-MM-SS>/<idx>_<name>/ multirun sweeps (-m)
```

Kept experiment outputs (checkpoints, figures, metrics, downloaded W&B CSVs)
stay in `experiments/<exp_name>/results/`.

## Grow it when needed

`objective/` (loss, owns `n_outputs`), `optim/`, `callbacks/` (a dict, so
one entry can be overridden by name), `trainer/dev.yaml`,
`sweep/` (`# @package hydra.sweeper`).

## Gotchas

- Do not name a defaults option `off` or `on`: YAML reads them as booleans.
- Lists replace, they do not merge.
- Keep a `trainer` node to `Trainer` kwargs if you use `instantiate`.
"""


def scaffold_hydra_conf(root: Path, package: str = "ggl") -> list[Path]:
    """Write `conf/` YAML files and `docs/config.md` under `root`."""
    files = {
        root / "conf/config.yaml": CONFIG_YAML,
        root / "conf/data/example.yaml": DATA_EXAMPLE_YAML,
        root / "conf/model/example.yaml": MODEL_EXAMPLE_YAML.format(
            package=package
        ),
        root / "conf/trainer/default.yaml": TRAINER_DEFAULT_YAML,
        root / "conf/experiment/default.yaml": EXPERIMENT_DEFAULT_YAML,
        root / "conf/experiment/example.yaml": EXPERIMENT_EXAMPLE_YAML,
        root / "docs/config.md": CONFIG_DOC_MD.format(package=package),
    }
    created: list[Path] = []
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        created.append(path)
    return created


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Scaffold optional Hydra conf/ directory and docs/config."
    )
    parser.add_argument(
        "--package",
        default="ggl",
        help="Python package name for _target_ and imports (default: ggl).",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: current directory).",
    )
    return parser.parse_args()


def main() -> None:
    """Scaffold `conf/` and `docs/config.md`."""
    args = parse_args()
    created = scaffold_hydra_conf(args.root, package=args.package)
    for path in created:
        print(f"Created {path}")


if __name__ == "__main__":
    main()
