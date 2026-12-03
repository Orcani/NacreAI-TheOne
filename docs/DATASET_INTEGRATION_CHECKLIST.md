# Dataset integration checklist

- [ ] Confirm organizer authorization, storage rules, and permitted dependency/model licenses.
- [ ] Copy source data only to the local `data/raw/` directory; never commit or upload it externally.
- [ ] Inspect archive layout and all annotation tables before mapping fields.
- [ ] Identify actual specimen identifiers, image relationships, available taxonomy, angle, and resolution fields.
- [ ] Run the workbook importer and verify every recognized worksheet, header, source row, and image association against the organizer package.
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

