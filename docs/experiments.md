# Experiments

No biological experiment has been run because the authorized challenge package is not available in this workspace. Synthetic fixtures in the tests validate software behavior only; they are not challenge results.

## Running exploratory baselines

Prepare a human-reviewed CSV with `image_path,specimen_id,label`. An optional `modality` column can select `micro` or `macro` rows:

```powershell
.\.venv\Scripts\python.exe experiments\run_baselines.py `
  --manifest data\manifests\reviewed_labels.csv `
  --images data\raw\challenge-2026\Images `
  --features fusion `
  --modality macro `
  --seed 42
```

Available feature families are `color`, `texture`, `frequency`, `fusion`, and `micro_patch`. The latter requires `--modality micro`; it aggregates descriptors from up to 16 deterministic 512×512 patches. This is an exploratory feature, not a validated physical measurement. Macro-filtered runs still use generic image descriptors and do not adjust for exposure or illumination angle.

The runner keeps each specimen group in one holdout/CV partition, requires at least two specimens per class for holdout, reports when grouped CV lacks per-class support, and rejects exact duplicate image content assigned to different specimens. Review the saved output and class support; these baselines are not a final evaluation protocol.

## What saved results contain

Each JSON run records its seed, manifest SHA-256, feature family, modality filter, class labels, grouped split/CV details, model metrics, Python and scikit-learn versions, and elapsed time. It does **not** currently record peak memory, machine hardware, energy, or a source-control commit hash. Capture those separately when a study requires them; label energy estimates clearly and never overwrite an earlier run silently.

