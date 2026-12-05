# NACREAI Project Status

## Challenge integration: initial files received

The local package has been structurally inspected and the student CSV has been imported. The separate jury/test split remains excluded. The full student image audit and scientific/model validation are not yet reviewed; import success confirms path associations, not image quality or biological findings.

| Area | Status | Current behavior and boundary |
| --- | --- | --- |
| Organizer annotations | Implemented and imported | Reads UTF-8 CSV or `.xlsx`, normalizes French headers, records source rows, and preserves source values in the manifest. The real 1,394-row student CSV imported successfully. |
| Image association | Real student import completed | All 1,394 rows matched exactly; zero ambiguous or missing paths. Five matched TIFF files are flagged as unreadable. Multiple claims and non-unique matches remain unresolved rather than assigned. |
| Specimen grouping | Partial, no taxonomy conflicts detected | Uses `lot + individu`; the student CSV has 28 such groups and no within-group conflict for the provided taxonomy columns. Confirm biological grouping before experiments; multiple pieces remain in each specimen group. |
| Modality/acquisition metadata | Partial | Records explicit metadata/path evidence for micro or macro, plus selected CSV/XLSX acquisition fields. Baselines can filter a reviewed `modality` column; conflicting evidence remains unknown and is excluded from modality-filtered runs. Exposure/angle-aware analysis is not implemented. |
| Micrograph features | Exploratory | Handcrafted `fusion` combines RGB/HSV/CIELAB summaries, GLCM, LBP, and coarse 2D-FFT statistics; `micro_patch` aggregates these over up to 16 deterministic 512×512 patches. Gabor, ResNet-50, learned-plus-handcrafted feature fusion, and calibrated terrace-spacing measurement are not implemented. |
| Macro optical analysis and cross-modal fusion | Not implemented | The imported manifest has 413 macro images across 5 specimen groups, with 10 distinct illumination-angle values per group and exposure/aperture metadata. Four of those groups also have micro images. Current runners only filter modalities; they do not form angle-resolved colour curves, normalize radiometry, invert TMM, fuse per-modality probabilities, or test a micro-to-macro diffraction prediction. |
| TIFF and high-resolution analysis | Partial | Student images are RGB 8-bit TIFF. Micro images are 2048×1536 with a 160×120 thumbnail frame; macro images are 8288×5520 (~45.8 MP). The default pixel limit is 50 million. Generic features convert to 8-bit RGB and downsample; native high-bit-depth and acquisition-aware macro analysis remain unimplemented. |
| Taxonomy and labels | Partial | Taxonomy columns are imported and unknown-like values remain in source metadata while canonical values are blanked. A human-reviewed `image_path,specimen_id,label` CSV is still required by the baseline runner. |
| Supervised experiments | Implemented for reviewed single-label manifests | Classic handcrafted-feature baselines and frozen DINOv2 ViT-B/14, ConvNeXt-Tiny, or EfficientNetV2-S embeddings each use a logistic-regression classifier; the learned and handcrafted features are separate experiments, not fused. Modality can be filtered, but mixed-modality results are not evidence of micro-only performance. The pretrained workflow saves reusable heads for inference. |
| AI identification | Implemented after model selection | Accepts up to 12 local image uploads, saves result records and reduced previews locally, and provides a reopenable history plus PDF/CSV exports. Class scores are not calibrated and are not biological probabilities. |
| Explainability | Latest prediction evidence view implemented | Displays a reduced local preview, per-class classifier scores, and nearest labeled training specimens with cosine-similarity scales. Original identification uploads are not retained; no causal saliency map is computed. |
| Green AI | Comparative resource view implemented | Separates one-time benchmark resources from a repeated, same-sample inference comparison reporting median latency and optional NVML Wh/image. GPU energy is device-level, may include other processes, and is not carbon; CPU/whole-system energy and emissions are not measured. |
| Frontend import workflow | Implemented | Dataset Explorer reports file availability, starts a local background import, polls job status, and displays import counts/errors. |
| Privacy and Docker | Implemented for local workflow | Raw input is mounted read-only and excluded from the build context; generated manifest/report directories and identification history/previews are local and git-ignored. Original identification uploads are not retained. |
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

The separate `hadjira` branch contains a preliminary DINOv2 ViT-S/14 + logistic-regression run: image-level out-of-fold macro-F1 0.9264 on 600 images, 13 individuals, and two genera, using three individual-grouped folds. It mixes 510 micro and 90 macro images; all 90 macro images belong to one Haliotis individual. The 510 micro images include 170 each at `200x200`, `200x500`, and `200x1500`, and all inputs are resized to 224×224. This supports a promising exploratory classifier result, but does not establish micro-only performance, prove `200x200` is sufficient, or provide specimen-level aggregated metrics. The branch is not merged into `main`.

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
