# Hyperparameter Tuning

For the general hyperparameter tuning playbook, use the global `hparam-tuning` skill.

## Repo-specific rules (these override the playbook)

Fill these in for your project. Suggested starting points:

- **Approval:** propose the study plan (goal, scientific/nuisance/fixed split, search space, number of trials, estimated GPU-hours) and wait for my approval before submitting any jobs.
- **Budget:** max ___ trials and ___ GPU-hours per round.
- **Selection metric:** ___ on the validation set. Never tune on the test set.
- **Seeds:** at least ___ seeds before claiming an improvement.
- **Logging:** record hypothesis, config, seed, and git hash for every run in ___.
- **Where results go:** ___. Never overwrite existing results.
- **Cluster:** see the relevant cluster file before writing job scripts.
