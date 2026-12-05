# Hydra config template

Minimal skeleton. Copy it, rename the examples, add groups as needed.

```text
conf/
  config.yaml   defaults list, seed, paths
  data/         one file per dataset
  model/        one file per model
  trainer/      training settings
  experiment/   default.yaml + one file per experiment
main.py         prints the resolved config
```

## Rules

1. One concern per group. Swap with `trainer=dev`, `optim=adamw`.
2. Derived values use interpolation (`${trainer.lr}`), never copies.
3. `exp_name` (the experiment folder) and the run `name` are set once in
   `experiment/default.yaml`. An experiment inherits it with `- default`
   and overrides them to add what varies. It never renames `model.name`.
4. Experiment files are overrides only (`# @package _global_`).
5. Machine paths and secrets come from env vars.

## Grow it when needed

`objective/` (loss, owns `n_outputs`), `optim/`, `callbacks/` (a dict, so
one entry can be overridden by name), `trainer/dev.yaml`,
`sweep/` (`# @package hydra.sweeper`).

## Gotchas

- Do not name a defaults option `off` or `on`: YAML reads them as booleans.
- Lists replace, they do not merge.
- Keep a `trainer` node to `Trainer` kwargs if you use `instantiate`.
