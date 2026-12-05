# Grace Cluster (Yale YCRC): SLURM Job Submission Reference

Source: https://docs.ycrc.yale.edu/clusters/grace/ (page last updated Sept 30, 2026), plus the decommission page
https://docs.ycrc.yale.edu/clusters/grace-mccleary-decommission/ (last updated Nov 18, 2026). Written 2026-11-23.
Re-check both pages for changes.

> **Status: Grace is being decommissioned. Most nodes go on Dec 7, 2026, and Grace is fully decommissioned in Feb
> 2027. Do not start new work here.** Use Bouchet
> ([bouchet.md](bouchet.md)). This file is a reference for existing jobs and data.
>
> **Verification note:** the fetch of the main page was cut off. The partition, hardware and storage tables below come
> from a summary of the full page, not from verbatim text. Check the exact numbers on the live page before you rely on
> them.

Grace is a shared-use YCRC cluster for the Faculty of Arts and Sciences (FAS). Compute nodes use low-latency
InfiniBand. Jobs run under Slurm. New Grace accounts are approved only for groups with dedicated nodes.

## Decommission timeline

Do now (action needed before the dates):

1. Run `mymigration` on the cluster to see your own timeline.
2. Move your data off Grace with Globus. Move non-YCGA data yourself.

Dates (from the decommission page):

| Date | What happens |
|---|---|
| Phase 1 (complete) | Users without dedicated nodes, CryoEM or YCGA resources moved. These users lost Grace access on June 1. |
| Dec 7, 2026 | Most air-cooled Grace and McCleary nodes are decommissioned or move to Bouchet. The `bigmem` partition is removed. |
| Feb 2027 (date to be decided) | The remaining Grace nodes move to Bouchet. Grace is fully decommissioned. Non-YCGA users lose access. |

After Dec 7, the public Grace partitions shrink: `day` and `week` share 82 Grace nodes (and 38 McCleary nodes), `devel`
has 2 icelake nodes, `gpu` has 3 nodes with 4 A100 GPUs each, and `gpu_devel` has 1 node with 4 A100 GPUs. The 8 `bigmem`
nodes (4 TB each) move to Bouchet.

The Palmer filesystem (Grace home and scratch) is removed from Grace shortly before the February move. It goes to
Bouchet. Storage stays available through Globus for a short time after the shutdown. Gibbs stays on McCleary.

## Access

- Needs a YCRC account (request at https://research.computing.yale.edu/account-request).
- Log in with SSH: `ssh <netid>@grace.ycrc.yale.edu`. The Grace page does not list the hostname. This one follows the
  pattern on YCRC's SSH page, which uses `grace.ycrc.yale.edu` in its examples.
- Or use Open OnDemand: https://ood-grace.ycrc.yale.edu
- Login uses your NetID, CAS and Duo MFA. Off-campus access needs the Yale VPN.
- SSH keys uploaded through the YCRC key uploader take up to 10 minutes to work.
- Open OnDemand allows 4 interactive app instances at once. Closing the browser window does not end the job. Click
  "Delete" under "My Interactive Apps" instead. YCRC recommends `devel` or your group partition for interactive apps.
- System status: https://research.computing.yale.edu/system-status (the node-level monitor is VPN-only).
- Help: https://help.ycrc.yale.edu/ or research.computing@yale.edu

## Submission limits

The page cites 200 job submissions per hour (see "Rate Limits" in YCRC's Common Job Failures page). Use job arrays
(or dSQ) instead of a loop of `sbatch` calls.

## Default request values

If you do not specify them, `sbatch` and `salloc` use these values.

| Partition | Defaults |
|---|---|
| most partitions | `--time=01:00:00 --nodes=1 --ntasks=1 --cpus-per-task=1 --mem-per-cpu=5120` |
| `mpi` | `--time=01:00:00 --nodes=1 --ntasks=1 --cpus-per-task=1 --exclusive --mem=184320` |

`--cpus-per-task` and `--mem` cannot exceed one node's capacity.

**GPU and scavenge GPU jobs do not get a GPU by default.** Request one with `--gpus`, for example `--gpus=a5000:2`.
The page does not state the default partition for Grace.

## Partitions (before Dec 7, 2026)

| Partition | Purpose | Max time | Per-user limits | Per-group limits |
|---|---|---|---|---|
| `day` | Most batch jobs | 1-00:00:00 | 2500 CPUs | 4000 CPUs |
| `devel` | Interactive work, debugging | 06:00:00 | 4 CPUs, 32G mem, 1 submitted job | not listed |
| `week` | Longer CPU jobs | 7-00:00:00 | 256 CPUs | 512 CPUs |
| `gpu` | GPU jobs | 2-00:00:00 | 24 GPUs | 48 GPUs |
| `gpu_devel` | GPU debugging | 06:00:00 | 10 CPUs, 3 GPUs, 2 submitted jobs | not listed |
| `bigmem` | Very high-memory jobs (removed Dec 7) | 1-00:00:00 | 144 CPUs, 12000G mem | not listed |
| `mpi` | Multi-node parallel jobs | 1-00:00:00 | 32 nodes | 48 nodes |
| `scavenge` | Preemptable CPU jobs | 1-00:00:00 | 10000 CPUs | not listed |
| `scavenge_gpu` | Preemptable GPU jobs | 1-00:00:00 | 30 GPUs | not listed |

Private group partitions are named `pi_<groupname>` (for example `pi_anticevic`, `pi_balou`, `pi_cowles`, `pi_esi`).
Most allow up to 28 days. Three allow more: `pi_anticevic` and `pi_cholab` allow 100 days, and `pi_manohar` allows 180
days. Jobs in private partitions generally do not count toward group Fairshare.

## Hardware (before Dec 7, 2026)

### CPU nodes

| Partition | Nodes | CPUs/node | Mem/node (GiB) |
|---|---|---|---|
| day | 66 | 48 | 487 |
| day | 18 | 36 | 181 |
| devel | 9 | 36 | 181 |
| week | 18 | 48 | 487 |
| mpi | 52 | 36 | 181 |

### GPU nodes (`gpu` and `scavenge_gpu`)

| Nodes | GPU (`--gpus` type) | GPUs/node | vRAM/GPU (GB) | CPUs/node | Mem/node (GiB) |
|---|---|---|---|---|---|
| 1 | a100 | 4 | 80 | 32 | 984 |
| 2 | a100 | 4 | 80 | 48 | 984 |
| 2 | a100 | 4 | 40 | 36 | 361 |
| 4 | v100 | 4 | 16 | 36 | 370 |
| 2 | v100 | 2 | 16 | 24 | 90 |

`gpu_devel` has 1 node with 4 A100 (80 GB) GPUs, 1 node with 4 V100 GPUs, and 2 nodes with 4 RTX 3090 (24 GB) GPUs.
`scavenge_gpu` also has other GPU types (for example L40S and A5000). The summary did not list them in full.

`bigmem` has 4 nodes (32 CPUs, 3935 GiB), 2 nodes (16 CPUs, 1505 GiB) and 1 node (36 CPUs, 1505 GiB).

Pick a GPU type with `--gpus=<type>:<count>` and combine `--partition` with `--constraint` to target specific nodes.
The page does not state the exact GPU type names. Check `sinfo` on the cluster.

## Example batch scripts

These templates use the limits above. They do not come from the page. Adjust them to your job.

### CPU job

```bash
#!/bin/bash
#SBATCH --job-name=cpu_job
#SBATCH --partition=day
#SBATCH --time=04:00:00
#SBATCH --cpus-per-task=8
#SBATCH --mem-per-cpu=5G
#SBATCH --output=logs/%x-%j.out

python script.py
```

### Single-GPU job

```bash
#!/bin/bash
#SBATCH --job-name=gpu_job
#SBATCH --partition=gpu
#SBATCH --gpus=a100:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=12:00:00
#SBATCH --output=logs/%x-%j.out

python train.py
```

### Quick GPU debug (interactive)

```bash
salloc --partition=gpu_devel --gpus=1 --cpus-per-task=4 --mem=32G --time=02:00:00
```

`gpu_devel` caps each user at 10 CPUs, 3 GPUs, 2 submitted jobs and 6 hours.

## Software

Software comes from environment modules (`module avail`, `module load`). The page lists many modules. Examples
relevant to ML work: Python 3.12.3, GCC 13.3.0, CUDA 12.6.0, OpenMPI 4.1.4 and R 4.4.1. The Grace page does not say how
to load modules. See https://docs.ycrc.yale.edu/applications/modules/. Install ML packages in your own environment
(this project uses uv).

## Storage

Home and scratch are on the Palmer filesystem. Project is on Gibbs. Shortcuts are `~/project` and `~/palmer_scratch`.
Run `mydirectories` for absolute paths and `getquota` for usage.

| Space | Path | Quota | File count | Backups | Snapshots |
|---|---|---|---|---|---|
| home | `/vast/palmer/home.grace` | 125 GiB/user | 500,000 | Yes | >= 2 days |
| project | `/gpfs/gibbs/project` | 1 TiB/group (4 TiB on request) | 5,000,000 | No | >= 2 days |
| scratch | `/vast/palmer/scratch` | 10 TiB/group | 15,000,000 | No | No |

**Scratch purge:** files older than **60 days** are deleted, with an email warning one week before. Keep anything you
need in home. Project is not backed up on Grace. Extra storage can be purchased
(https://docs.ycrc.yale.edu/data/hpc-storage/).

## Notes

- The page does not state `--account` or `--qos` requirements. Ask YCRC if submissions are rejected.
- Related YCRC docs: [Run Jobs with Slurm](https://docs.ycrc.yale.edu/clusters-at-yale/job-scheduling/),
  [Request Compute Resources](https://docs.ycrc.yale.edu/clusters-at-yale/job-scheduling/resource-requests/),
  [Job Arrays (dSQ)](https://docs.ycrc.yale.edu/clusters-at-yale/job-scheduling/dsq/),
  [Common Job Failures](https://docs.ycrc.yale.edu/clusters-at-yale/job-scheduling/common-job-failures/),
  [Decommission schedule](https://docs.ycrc.yale.edu/clusters/grace-mccleary-decommission/).
