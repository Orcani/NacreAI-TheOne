# Methodology

## Scope

The authorized challenge package is now present locally, but its images and annotations are still undergoing import and audit. RGB/HSV/CIELAB summaries, quantized GLCM, uniform LBP and 2D FFT descriptors characterize the decoded photograph; they do not measure nacre nanostructure or establish biological origin.

## Current image pipeline

1. Validate the decoded image format against JPEG, PNG, TIFF, WEBP, and BMP.
2. Apply EXIF orientation and convert to RGB.
3. Reject images over the configured pixel budget.
4. Bound feature extraction to a maximum 1024-pixel longest side using bilinear resampling.
5. Compute feature summaries deterministically on the bounded RGB array.

The challenge importer separately records image mode, estimated bit depth, and TIFF/page count in its enriched manifest. This is inventory metadata only. The generic whole-image path converts decoded images to 8-bit RGB, downsamples to 1024 pixels on the longest side, and analyzes the first frame selected by Pillow. The experimental `micro_patch` path still uses that decoded 8-bit, single-frame input, then summarizes local patches; it is not a validated microstructure measurement. Neither path preserves high-bit-depth signal or aggregates TIFF pages, and the macro path does not model exposure or illumination angle. These limitations must be resolved and tested against the organizer files before making modality-specific claims.

Source images are not rewritten during audit. The audit records available non-GPS EXIF capture/camera fields, image mode, nominal bits per channel, and ICC-profile presence. Deterministic image-quality descriptors use a bilinearly resized image with a 1024-pixel maximum longest side, Rec. 601 grayscale normalized to 0–1, dark pixels at or below 25/255, bright pixels at or above 230/255, population standard deviation for contrast, and interior 4-neighbor Laplacian variance as a sharpness indicator (blank if no interior pixels exist). These are descriptive screening values, not calibrated quality labels.

Exact duplicates are identified by SHA-256 of the source file bytes. Near-duplicate screening uses a 64-bit difference hash from a bilinearly resized 9×8 grayscale image; prior images within Hamming distance 6 are listed as candidates. This lightweight method can miss transformed/cropped copies and can flag unrelated simple images. Candidates must be reviewed manually; the audit never deletes or modifies images.

## Planned supervised study

The challenge annotation importer reads UTF-8 CSV files and `.xlsx` workbooks, preserves original cell values in a JSON column, and creates a manifest with source-row provenance, taxonomy, acquisition fields, and modality evidence. It defaults to `dataset_etudiants/dataset_nacre_train.csv` and the matching student image tree; it does not include `dataset_jury`. The real student import matched all 1,394 rows exactly, with no missing or ambiguous paths; five matched TIFFs were unreadable. This confirms path associations, not whether image content is scientifically valid. Matching prioritizes paths and uses filename fallback only when the association is unambiguous. Conflicting or multiple image claims remain unresolved. Inspect the report and compare representative rows with the source CSV and images before accepting the matches.

After annotation schema review, define a CSV manifest with `image_path,specimen_id,label` linking each image to an organizer-provided specimen identifier and available taxonomy. An optional `modality` column supports `--modality micro` or `--modality macro`; excluded/unknown modality counts are recorded. The `micro_patch` feature family requires `--modality micro`: it samples up to 16 deterministic 512×512 patches distributed over each image and concatenates the mean and standard deviation of their fusion descriptors. This preserves local spatial detail better than whole-image resizing, but is an exploratory summary, not a validated microstructure measurement. Macro runs can be filtered with `--modality macro`, but currently use the generic whole-image descriptor and do not explicitly model exposure or illumination angle.

The `experiments/run_baselines.py` entry point implements a `GroupShuffleSplit` holdout plus stratified grouped cross-validation (or `GroupKFold` on older scikit-learn versions), keeping all images from a specimen together. Holdout requires at least two specimens per class; CV is skipped with explicit per-class support counts if any class has fewer groups than the requested fold count. It rejects exact byte-identical images assigned to different specimens until their provenance is reviewed. Feature scaling is inside each relevant model pipeline and is fitted separately using only the training partition of each holdout/CV fold. It compares a majority baseline, linear and RBF SVM, logistic regression, and random forest; reports image- and specimen-level metrics with class support; and stores unique JSON experiment results. A fixed seed controls the holdout, CV fold assignment, and stochastic estimators.

These baseline results are not definitive performance estimates. Review class support and use an adequately powered, independently justified test before drawing conclusions. Do not select thresholds on a final test set.

Do not begin model training until specimen grouping, class counts, duplicate handling, acquisition variation, and annotation provenance have been reviewed.

