# NACREAI Project Status

## Challenge integration: pending real files

The official challenge workbook and image package have not yet been validated in this workspace. The implementation below is exercised only with synthetic test fixtures; it must not be interpreted as a successful import of the organizers' actual dataset.

| Area | Status | Current behavior and boundary |
| --- | --- | --- |
| Organizer Excel workbook | Implemented, schema pending verification | Reads `.xlsx` annotation sheets, normalizes known French headers, records worksheet/row provenance, and preserves original cell values in the manifest. |
| Image association | Implemented, real layout pending verification | Tries relative paths and normalized/extension-insensitive paths before filename fallback. Multiple claims and non-unique matches are reported as ambiguous, not assigned. |
| Specimen grouping | Partial | Uses `lot + individu`; missing identifiers are flagged and taxonomy conflicts invalidate the affected group ID. Confirm that these fields identify the correct biological unit before experiments. |
| Modality/acquisition metadata | Partial | Records explicit metadata/path evidence for micro or macro, plus selected workbook acquisition fields. Baselines can filter a reviewed `modality` column; conflicting evidence remains unknown and is excluded from modality-filtered runs. Exposure/angle-aware analysis is not implemented. |
| Micrograph features | Exploratory | `micro_patch` extracts fusion descriptors from up to 16 deterministic 512×512 patches and aggregates their mean and standard deviation. It is not a calibrated measure of nacre microstructure and has not been validated on challenge images. |
| TIFF and high-resolution analysis | Partial | The manifest records image mode, estimated bit depth, and page count. The generic feature path converts to 8-bit RGB, downsamples to a maximum 1024-pixel side, and analyzes one decoded frame. The experimental patch feature is micro-only; native high-bit-depth, multipage, and acquisition-aware macro analysis remain unimplemented. |
| Taxonomy and labels | Partial | Taxonomy columns are imported and unknown-like values remain in source metadata while canonical values are blanked. A human-reviewed `image_path,specimen_id,label` CSV is still required by the baseline runner. |
| Supervised experiments | Implemented for reviewed single-label manifests | Grouped holdout/CV supports optional modality filtering and the exploratory micro-patch feature family. Challenge acquisition effects, hierarchical taxonomy, and a final evaluation protocol are not configured. |
| Frontend import workflow | Implemented | Dataset Explorer reports file availability, starts a local background import, polls job status, and displays import counts/errors. |
| Privacy and Docker | Implemented for local workflow | Raw input is mounted read-only and excluded from the build context; generated manifest/report directories are local and git-ignored. |
| Scientific validation | Not started | No real-data matching review, model evaluation, biological interpretation, or energy measurement has been performed. |

## Import workflow

Default input paths:

```text
data/raw/challenge-2026/Dataset_nacre.xlsx
data/raw/challenge-2026/Images/
```

Run **Import workbook** in Dataset Explorer, or use `experiments/import_challenge_dataset.py`. Outputs are `data/manifests/nacre_manifest.csv` and `data/reports/nacre_import_report.json`. The importer reads source files only; review its report and manifest before building labels or running experiments. Explicit paths can be set with `NACREAI_CHALLENGE_WORKBOOK` and `NACREAI_CHALLENGE_IMAGES`.

## Required when the package arrives

1. Inspect the archive and workbook sheets; confirm real headers, units, taxonomic levels, filename/path conventions, and what `lot`, `individu`, and `piece` mean.
2. Run the synthetic tests, then import the actual package locally. Compare representative manifest rows back to source workbook cells and image files.
3. Manually resolve ambiguous matches, missing images, taxonomy conflicts, and all specimen-grouping uncertainties. Never convert unresolved matches into labels automatically.
4. Audit image formats, dimensions, corruption, duplicates, TIFF page count, bit depth, orientation, exposures, magnifications, lighting angles, and modality distribution.
5. Before scientific analysis, decide whether native bit depth, multipage handling, patch-based microtexture, and acquisition-aware splits are required. The current generic feature pipeline is not a substitute.
6. Produce and review a single-target label CSV with `image_path,specimen_id,label`; verify specimen groups and class support before running exploratory baselines.
7. Define a final, independently justified evaluation protocol before reporting model performance. Keep all results explicitly marked exploratory until then.
