# Dataset integration checklist

- [ ] Confirm organizer authorization, storage rules, and permitted dependency/model licenses.
- [ ] Copy source data only to the local `data/raw/` directory; never commit or upload it externally.
- [ ] Keep `dataset_etudiants` and `dataset_jury` separate; inspect the CSV dictionary and annotation tables before mapping fields.
- [ ] Identify actual specimen identifiers, image relationships, available taxonomy, angle, and resolution fields.
- [x] Run the CSV/XLSX annotation importer on the student split: 1,394 exact matches; 5 matched TIFFs flagged as unreadable.
- [ ] Review the generated report/manifest and compare representative rows and image associations against the organizer files.
- [ ] Keep the jury/test CSV and images out of training, feature selection, and model tuning; use them only under the official evaluation rules.
- [ ] Resolve ambiguous matches, taxonomy conflicts, missing specimen identifiers, and unannotated images before building a supervised manifest.
- [ ] Check formats, dimensions, EXIF orientation, duplicate hashes, and unreadable files using the audit.
- [ ] Verify bit depth, TIFF page count, exposure, magnification, lighting angle, and modality-specific analysis needs; the current feature pipeline is 8-bit RGB and single-frame.
- [ ] Review duplicate images across specimen groups before establishing the split protocol.
- [ ] Produce a reviewed manifest preserving source paths and original files.
- [ ] Include a reviewed `modality` value when comparing micrographs and macro reflectance images; inspect the recorded excluded/unknown counts.
- [ ] Confirm all images from one specimen remain in one validation partition.
- [ ] For micrographs, assess whether the exploratory 512-pixel patch descriptors preserve relevant scales; for macro images, assess exposure/angle confounding before interpreting results.
- [ ] Record class counts and limitations before training.
- [ ] Keep performance and environmental reporting strictly tied to completed, reproducible measurements.

