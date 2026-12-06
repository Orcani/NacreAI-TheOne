import csv
import warnings

from PIL import Image, TiffImagePlugin, TiffTags

from nacreai.audit import run_audit


def test_audit_writes_manifest_and_detects_exact_duplicates(tmp_path) -> None:
    raw = tmp_path / "raw"
    reports = tmp_path / "reports"
    raw.mkdir()
    image = Image.new("RGB", (20, 12), color=(40, 100, 160))
    image.save(raw / "first.png")
    image.save(raw / "copy.png")

    summary = run_audit(raw, reports, max_pixels=1000)

    assert summary["image_count"] == 2
    assert summary["exact_duplicate_count"] == 1
    with (reports / "dataset_manifest.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 2
    assert len({row["image_id"] for row in rows}) == 2
    assert {row["width"] for row in rows} == {"20"}
    assert sum(bool(row["duplicate_of"]) for row in rows) == 1
    assert (reports / "audit_summary.json").is_file()
    assert "no taxonomic labels were inferred" in (reports / "audit_report.md").read_text(encoding="utf-8")


def test_audit_reports_corrupt_images_without_stopping(tmp_path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "broken.png").write_bytes(b"not an image")

    summary = run_audit(raw, tmp_path / "reports", max_pixels=1000)

    assert summary["image_count"] == 0
    assert summary["corrupt_count"] == 1
    assert "broken.png" in (tmp_path / "reports" / "audit_report.md").read_text(encoding="utf-8")


def test_audit_records_capture_metadata_quality_and_near_duplicate_screening(tmp_path) -> None:
    raw = tmp_path / "raw"
    reports = tmp_path / "reports"
    raw.mkdir()
    base = Image.new("L", (9, 8))
    for y in range(8):
        for x in range(9):
            base.putpixel((x, y), x * 20)
    near = base.copy()
    near.putpixel((4, 0), 55)
    first = raw / "first.png"
    second = raw / "near.png"
    exif = Image.Exif()
    exif[271] = "Example Camera"
    exif[272] = "Model One"
    exif[36867] = "2026:12:03 10:00:00"
    base.convert("RGB").save(first, exif=exif, icc_profile=b"synthetic-profile")
    near.save(second)
    original_bytes = {path.name: path.read_bytes() for path in (first, second)}

    summary = run_audit(raw, reports, max_pixels=1000)

    assert summary["near_duplicate_count"] == 1
    assert "Hamming distance <= 6" in summary["near_duplicate_method"]
    assert "not deleted automatically" in (reports / "audit_report.md").read_text(encoding="utf-8")
    with (reports / "dataset_manifest.csv").open(newline="", encoding="utf-8") as file:
        rows = {row["relative_path"]: row for row in csv.DictReader(file)}
    assert rows["first.png"]["image_mode"] == "RGB"
    assert rows["first.png"]["bit_depth_bits_per_channel"] == "8"
    assert rows["first.png"]["icc_profile_present"] == "True"
    assert rows["first.png"]["exif_present"] == "True"
    assert rows["first.png"]["camera_make"] == "Example Camera"
    assert rows["first.png"]["camera_model"] == "Model One"
    assert rows["first.png"]["capture_datetime"] == "2026:12:03 10:00:00"
    assert rows["near.png"]["near_duplicate_of"] == "first.png"
    assert rows["near.png"]["near_duplicate_hamming_distance"] == "1"
    assert 0 <= float(rows["first.png"]["brightness_mean"]) <= 1
    assert 0 <= float(rows["first.png"]["dark_pixel_fraction"]) <= 1
    assert 0 <= float(rows["first.png"]["bright_pixel_fraction"]) <= 1
    assert float(rows["first.png"]["contrast_std"]) > 0
    assert float(rows["first.png"]["laplacian_variance"]) >= 0
    assert {path.name: path.read_bytes() for path in (first, second)} == original_bytes


def test_audit_ignores_only_pillow_warning_for_malformed_iptc_tag(tmp_path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    tag_info = TiffImagePlugin.ImageFileDirectory_v2()
    tag_info.tagtype[33723] = TiffTags.SHORT
    with warnings.catch_warnings(record=True) as creation_warnings:
        warnings.simplefilter("always")
        tag_info[33723] = (1, 2)
        Image.new("RGB", (8, 8), (20, 30, 40)).save(raw / "metadata.tif", tiffinfo=tag_info)
    assert any("Metadata Warning, tag 33723" in str(item.message) for item in creation_warnings)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        summary = run_audit(raw, tmp_path / "reports", max_pixels=1000)

    assert summary["image_count"] == 1
    assert not any("Metadata Warning, tag 33723" in str(item.message) for item in caught)
