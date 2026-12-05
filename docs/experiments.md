# Experiments

The student CSV has been imported successfully: all 1,394 annotation paths matched exactly, with five matched but unreadable TIFFs flagged. The separate jury/test split remains untouched. A complete image-quality review and biological experiment have not been completed. Synthetic fixtures in the tests validate software behavior only; they are not challenge results. Use the student split only for training and development; keep the jury split untouched for the official evaluation.

## Running exploratory baselines

The **Model benchmark** page can start a local baseline from `data/manifests/nacre_class_manifest_draft.csv`. Review the manifest, confirm the review checkbox, choose a feature family and modality, then select **Run baseline**. The default is `fusion` features on micro images. The job runs asynchronously and the page can reconnect to it after a refresh; progress is indeterminate while features are extracted. Results are saved under `artifacts/experiments/`.

The web runner uses the configured student image directory and rejects a path named `dataset_jury`. It compares baseline classifiers and saves measured metrics; it does not save a reusable prediction model. The interface requires an explicit confirmation that the manifest was reviewed.

For a different reviewed CSV, use the command-line runner. Prepare a CSV with `image_path,specimen_id,label`; an optional `modality` column can select `micro` or `macro` rows:

```powershell
.\.venv\Scripts\python.exe experiments\run_baselines.py `
  --manifest data\manifests\reviewed_labels.csv `
  --images data\raw\DataChallenge_Nacre\dataset_etudiants `
  --features fusion `
  --modality macro `
  --seed 42
```

Available feature families are `color`, `texture`, `frequency`, `fusion`, and `micro_patch`. The latter requires `--modality micro`; it aggregates descriptors from up to 16 deterministic 512×512 patches. This is an exploratory feature, not a validated physical measurement. Macro-filtered runs still use generic image descriptors and do not adjust for exposure or illumination angle.

Both runners keep each specimen group in one holdout/CV partition, require at least two specimens per class for holdout, report when grouped CV lacks per-class support, and reject exact duplicate image content assigned to different specimens. CV folds are assigned using one label per unique specimen, so specimens with many images do not dominate stratification. Review the saved output and class support; these experiments are not a final evaluation protocol.

## What saved results contain

Baseline JSON runs record their seed, manifest SHA-256, feature family, modality filter, class labels, grouped split/CV details, model metrics, Python and scikit-learn versions, and elapsed time.

## Pretrained model comparison and inference

The **Model benchmark** page lets you select one or more frozen backbones—DINOv2 ViT-B/14, ConvNeXt-Tiny, and EfficientNetV2-S—and compare them using the same logistic-regression head. All three are selected by default. Backbone selection is independent of the micro/macro/all modality filter. Install the optional vision runtime as documented in the root README. On Windows with a supported NVIDIA GPU, include the PyTorch CUDA 12.8 index when installing; otherwise, the PyPI wheel runs on CPU.

After review confirmation, the asynchronous job reads only manifest rows matching the selected modality. It rejects exact cross-specimen duplicates, evaluates a `GroupShuffleSplit` holdout and specimen-stratified grouped CV, saves metrics in `artifacts/pretrained_experiments/`, and saves reusable classifier/reference-embedding artifacts in `artifacts/models/`. The inference heads are refit on all reviewed training specimens after metrics are computed; holdout/CV results remain the evaluation figures.

Choose a benchmarked model with **Use for identification** before uploading images. AI identification accepts up to 12 images per request and predicts only manifest labels. The original uploaded files are not retained; a reduced JPEG preview of the latest successful prediction is stored locally under `artifacts/predictions/previews/` for the Explainability page and is replaced after the next successful prediction. Confidence is an uncalibrated classifier score. Explainability shows the image preview, per-class scores, and up to three nearest labeled training specimens by cosine similarity. This is example-based evidence, not a causal explanation or taxonomic proof.

Green AI compares each saved model run with visual bars for elapsed time, peak process memory, peak PyTorch GPU allocation, and GPU energy when measured. Process RAM is sampled during the run; GPU energy integrates sampled NVML device-power readings. If NVML is unsupported or samples are unavailable, energy is reported as unavailable. CPU/whole-system energy, carbon emissions, water use, and hardware lifecycle impacts are not measured or estimated. Bars are scaled to the largest value within each metric and do not imply that different machines or workloads are directly comparable.

