# NACREAI Project Status

## Challenge integration: initial files received

The local package has been structurally inspected and the student CSV has been imported. The separate jury/test split remains excluded. The full student image audit and scientific/model validation are not yet reviewed; import success confirms path associations, not image quality or biological findings.

| Area | Status | Current behavior and boundary |
| --- | --- | --- |
| Organizer annotations | Implemented and imported | Reads UTF-8 CSV or `.xlsx`, normalizes French headers, records source rows, and preserves source values in the manifest. The real 1,394-row student CSV imported successfully. |
| Image association | Real student import completed | All 1,394 rows matched exactly; zero ambiguous or missing paths. Five matched TIFF files are flagged as unreadable. Multiple claims and non-unique matches remain unresolved rather than assigned. |
| Specimen grouping | Partial, no taxonomy conflicts detected | Uses `lot + individu`; the student CSV has 28 such groups and no within-group conflict for the provided taxonomy columns. Confirm biological grouping before experiments; multiple pieces remain in each specimen group. |
| Modality/acquisition metadata | Partial | Records explicit metadata/path evidence for micro or macro, plus selected CSV/XLSX acquisition fields. Baselines can filter a reviewed `modality` column; conflicting evidence remains unknown and is excluded from modality-filtered runs. Exposure/angle-aware analysis is not implemented. |
| Micrograph features | Exploratory | `micro_patch` extracts fusion descriptors from up to 16 deterministic 512×512 patches and aggregates their mean and standard deviation. It is not a calibrated measure of nacre microstructure and has not been validated on challenge images. |
| TIFF and high-resolution analysis | Partial | Student images are RGB 8-bit TIFF. Micro images are 2048×1536 with a 160×120 thumbnail frame; macro images are 8288×5520 (~45.8 MP). The default pixel limit is 50 million. Generic features convert to 8-bit RGB and downsample; native high-bit-depth and acquisition-aware macro analysis remain unimplemented. |
| Taxonomy and labels | Partial | Taxonomy columns are imported and unknown-like values remain in source metadata while canonical values are blanked. A human-reviewed `image_path,specimen_id,label` CSV is still required by the baseline runner. |
| Supervised experiments | Implemented for reviewed single-label manifests | Classic baselines and user-selected combinations of frozen DINOv2 ViT-B/14, ConvNeXt-Tiny, and EfficientNetV2-S feature extractors can be compared from Model benchmark. The pretrained workflow saves reusable logistic-regression heads for inference. Challenge acquisition effects, hierarchical taxonomy, and a final evaluation protocol are not configured. |
| AI identification | Implemented after model selection | Accepts up to 12 local image uploads and predicts only the reviewed manifest labels. Class scores are not calibrated and are not biological probabilities. |
| Explainability | Latest prediction evidence view implemented | Displays a reduced local preview, per-class classifier scores, and nearest labeled training specimens with cosine-similarity scales. Original identification uploads are not retained; no causal saliency map is computed. |
| Green AI | Comparative resource view implemented | Visualizes recorded runtime, peak process RAM, peak PyTorch GPU allocation, and measured NVML GPU energy when available. CPU/whole-system energy and emissions are not measured. |
| Frontend import workflow | Implemented | Dataset Explorer reports file availability, starts a local background import, polls job status, and displays import counts/errors. |
| Privacy and Docker | Implemented for local workflow | Raw input is mounted read-only and excluded from the build context; generated manifest/report directories and the latest reduced identification preview are local and git-ignored. Original identification uploads are not retained. |
| Student data import | Complete | Generated `data/manifests/nacre_manifest.csv` and `data/reports/nacre_import_report.json`. Report: 1,394 exact matches, 0 ambiguous, 0 missing, 5 unreadable image files, and no content-duplicate groups. |
| Initial structural findings | Preliminary | Student split: 981 micro images and 413 macro images; 778 Gastéropode and 616 Bivalve annotations; 28 lot+individual groups. Five macro TIFF files in `lot20_ind3` have invalid all-zero headers. Review these and the full audit report. |
| Jury/test split | Isolated | 351 image rows with no taxonomic labels in the supplied test CSV. Keep this split out of training, feature/model selection, and manual tuning; use only according to official evaluation rules. |
| Scientific validation | Exploratory only | The pretrained benchmark below uses specimen-grouped holdout and five-fold CV, but does not establish biological validity or independent generalization. Rerun the classical baseline with the corrected specimen-stratified CV before relying on its earlier result. No final biological evaluation or whole-system energy measurement has been performed. |

## Pretrained benchmark (2026-12-05)

The completed exploratory run used all reviewed modalities: 1,388 student images from 28 specimen groups. The jury/test split was not used. Scores are specimen-level macro-F1; grouped CV uses five folds.

| Backbone | Holdout macro-F1 | Grouped CV macro-F1 | Elapsed |
| --- | ---: | ---: | ---: |
| DINOv2 ViT-B/14 | 0.708 | 0.821 | 841.2 s |
| ConvNeXt-Tiny | 0.857 | 0.856 | 647.2 s |
| EfficientNetV2-S | 0.857 | 0.927 | 633.3 s |

EfficientNetV2-S has the highest grouped CV score in this run; ConvNeXt-Tiny and EfficientNetV2-S tie on the single grouped holdout. These exploratory scores are based on only 28 specimen groups and do not replace an independently justified final evaluation. The active local model is EfficientNetV2-S; generated model artifacts and reports remain local and are not committed.

## Import workflow

Default input paths:

```text
data/raw/DataChallenge_Nacre/dataset_etudiants/dataset_nacre_train.csv
data/raw/DataChallenge_Nacre/dataset_etudiants/{micro,macro}/
```

Run **Import annotations** in Dataset Explorer, or use `experiments/import_challenge_dataset.py`. The `dataset_jury` tree is intentionally not part of the default import or audit. Outputs are `data/manifests/nacre_manifest.csv` and `data/reports/nacre_import_report.json`. The importer reads source files only; review its report and manifest before building labels or running experiments. Explicit paths can be set with `NACREAI_CHALLENGE_ANNOTATIONS` and `NACREAI_CHALLENGE_IMAGES`.

## Next steps

1. Review the generated manifest and report against representative source CSV rows and images.
2. Consult the CSV dictionary and confirm units, taxonomic levels, and what `lot`, `individu`, and `piece` mean biologically.
3. Investigate the five unreadable TIFFs with the organizers; do not repair or discard source files without authorization.
4. Review the student-only image audit, duplicate candidates, TIFF thumbnails/pages, dimensions, exposures, magnifications, lighting angles, and modality distribution.
5. Rerun the corrected classic baseline and review the class support and acquisition/modality effects in the pretrained results.
6. Before scientific conclusions, decide whether native bit depth, TIFF thumbnail/page handling, patch-based microtexture, and acquisition-aware splits are required. Define a final, independently justified evaluation protocol and keep all current results explicitly exploratory.
