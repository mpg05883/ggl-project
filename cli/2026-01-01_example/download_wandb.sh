#!/bin/bash
# Download W&B runs for 2026-01-01_example to experiments/2026-01-01_example/results/wandb/.
#
# Read-only helper: queries the W&B API using WANDB_ENTITY and WANDB_PROJECT
# from .env and writes runs.csv (and optional history.csv).
#
# Usage from the project's root directory:
#   ./cli/2026-01-01_example/download_wandb.sh
#   ./cli/2026-01-01_example/download_wandb.sh --history train_loss
#   ./cli/2026-01-01_example/download_wandb.sh --tables per_instance_accuracy

set -e

experiment="2026-01-01_example"

source ./cli/utils/utils.sh
activate_uv_env
load_env_vars

uv run python ./experiments/${experiment}/download_wandb.py \
    --experiment "$experiment" \
    "$@"
