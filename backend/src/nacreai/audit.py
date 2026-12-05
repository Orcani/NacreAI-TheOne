import csv
import hashlib
import json
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from PIL import ExifTags, Image

from .imaging import ImageValidationError, decode_image

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
NEAR_DUPLICATE_HAMMING_THRESHOLD = 6
MAX_QUALITY_SIDE = 1024
_EXIF_TAGS = {
    "capture_datetime": (36867, 36868, 306),
    "camera_make": 271,
    "camera_model": 272,
    "exposure_time": 33434,
    "f_number": 33437,
    "iso": 34855,
    "focal_length": 37386,
}
_MODE_BITS_PER_CHANNEL = {"1": 1, "L": 8, "P": 8, "RGB": 8, "RGBA": 8, "CMYK": 8, "I;16": 16, "I;16B": 16, "I;16L": 16, "I": 32, "F": 32}


def _metadata(path: Path) -> dict[str, Any]:
    with Image.open(path) as image:
        exif = image.getexif()
        exif_values: dict[int, Any] = dict(exif.items())
        try:
            exif_values.update(exif.get_ifd(ExifTags.IFD.Exif))
        except (AttributeError, KeyError, TypeError, ValueError):
            pass
        metadata = {}
        for key, tags in _EXIF_TAGS.items():
            candidate_tags = tags if isinstance(tags, tuple) else (tags,)
            value = next((exif_values[tag] for tag in candidate_tags if tag in exif_values), "")
            metadata[key] = str(value) if value != "" else ""
        bits_per_channel = _MODE_BITS_PER_CHANNEL.get(image.mode)
        metadata.update({
            "image_mode": image.mode,
            "bit_depth_bits_per_channel": bits_per_channel if bits_per_channel is not None else "",
            "icc_profile_present": "icc_profile" in image.info,
            "exif_present": bool(exif_values),
        })
        return metadata


def _quality_metrics(rgb: np.ndarray) -> dict[str, float | None]:
    height, width = rgb.shape[:2]
    scale = min(1.0, MAX_QUALITY_SIDE / max(height, width))
    if scale < 1:
        rgb = np.asarray(
            Image.fromarray(rgb).resize(
                (max(1, round(width * scale)), max(1, round(height * scale))),
                Image.Resampling.BILINEAR,
            ),
            dtype=np.uint8,
        )
    gray = (
        0.299 * rgb[:, :, 0].astype(np.float32)
        + 0.587 * rgb[:, :, 1].astype(np.float32)
        + 0.114 * rgb[:, :, 2].astype(np.float32)
    ) / 255.0
    metrics: dict[str, float] = {
        "brightness_mean": float(gray.mean()),
        "dark_pixel_fraction": float(np.mean(gray <= (25 / 255))),
        "bright_pixel_fraction": float(np.mean(gray >= (230 / 255))),
        "contrast_std": float(gray.std()),
    }
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        metrics["laplacian_variance"] = None
    else:
        center = gray[1:-1, 1:-1]
        laplacian = (
            gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
            - 4.0 * center
        )
        metrics["laplacian_variance"] = float(laplacian.var())
    return metrics


def _difference_hash(rgb: np.ndarray) -> int:
    gray = Image.fromarray(rgb).convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    pixels = np.asarray(gray, dtype=np.uint8)
    bits = pixels[:, 1:] > pixels[:, :-1]
    return int.from_bytes(np.packbits(bits.reshape(-1)).tobytes(), byteorder="big")


def _near_duplicate(
    image_hash: int,
    buckets: dict[tuple[int, int], list[tuple[int, str]]],
) -> tuple[str, int] | None:
    candidates: set[tuple[int, str]] = set()
    for band in range(8):
        byte = (image_hash >> (band * 8)) & 0xFF
        candidates.update(buckets.get((band, byte), ()))
    matches = [
        (distance, relative_path)
        for previous_hash, relative_path in candidates
        if (distance := (image_hash ^ previous_hash).bit_count()) <= NEAR_DUPLICATE_HAMMING_THRESHOLD
    ]
    if not matches:
        return None
    distance, relative_path = min(matches, key=lambda match: (match[0], match[1]))
    return relative_path, distance


def run_audit(raw_dir: Path, reports_dir: Path, max_pixels: int) -> dict[str, object]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    seen_hashes: dict[str, str] = {}
    hash_buckets: dict[tuple[int, int], list[tuple[int, str]]] = {}
    corrupt: list[dict[str, str]] = []
    quality_rows: list[dict[str, Any]] = []
    for path in sorted(raw_dir.rglob("*")):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        relative = path.relative_to(raw_dir).as_posix()
        try:
            with warnings.catch_warnings():
                # IPTC/NAA tag 33723 is not used by the audit; Pillow keeps its first value.
                warnings.filterwarnings(
                    "ignore",
                    message=r"Metadata Warning, tag 33723 had too many entries: \d+, expected 1",
                    category=UserWarning,
                    module=r"PIL\.TiffImagePlugin",
                )
                decoded = decode_image(path, max_pixels=max_pixels)
                metadata = _metadata(path)
            quality = _quality_metrics(decoded.rgb)
            duplicate_of = seen_hashes.get(decoded.sha256)
            seen_hashes.setdefault(decoded.sha256, relative)
            perceptual_hash = _difference_hash(decoded.rgb)
            near_match = None if duplicate_of else _near_duplicate(perceptual_hash, hash_buckets)
            near_duplicate_of, near_duplicate_distance = near_match or ("", "")
            for band in range(8):
                byte = (perceptual_hash >> (band * 8)) & 0xFF
                hash_buckets.setdefault((band, byte), []).append((perceptual_hash, relative))
            entry: dict[str, Any] = {
                "image_id": hashlib.sha256(f"{relative}\0{decoded.sha256}".encode()).hexdigest()[:16],
                "relative_path": relative,
                "sha256": decoded.sha256,
                "format": decoded.image_format,
                "width": decoded.width,
                "height": decoded.height,
                "size_bytes": path.stat().st_size,
                "duplicate_of": duplicate_of or "",
                "near_duplicate_of": near_duplicate_of,
                "near_duplicate_hamming_distance": near_duplicate_distance,
                "specimen_id": "",
                "order": "",
                "family": "",
                "genus": "",
                "species": "",
                **metadata,
                **quality,
            }
            entries.append(entry)
            quality_rows.append({"relative_path": relative, "status": "decoded", "error": "", **quality})
        except (OSError, ImageValidationError) as exc:
            corrupt_row = {"relative_path": relative, "error": str(exc)}
            corrupt.append(corrupt_row)
            quality_rows.append({
                "relative_path": relative,
                "status": "unreadable",
                "error": str(exc),
                "brightness_mean": "",
                "dark_pixel_fraction": "",
                "bright_pixel_fraction": "",
                "contrast_std": "",
                "laplacian_variance": "",
            })

    manifest_path = reports_dir / "dataset_manifest.csv"
    columns = [
        "image_id", "relative_path", "sha256", "format", "width", "height", "size_bytes",
        "image_mode", "bit_depth_bits_per_channel", "icc_profile_present", "exif_present",
        *_EXIF_TAGS.keys(), "brightness_mean", "dark_pixel_fraction", "bright_pixel_fraction",
        "contrast_std", "laplacian_variance", "duplicate_of", "near_duplicate_of",
        "near_duplicate_hamming_distance", "specimen_id", "order", "family", "genus", "species",
    ]
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(entries)
    _write_csv(reports_dir / "image_dimensions.csv", entries, columns)
    _write_csv(reports_dir / "duplicate_report.csv", [
        row for row in entries if row["duplicate_of"] or row["near_duplicate_of"]
    ], columns)
    _write_csv(
        reports_dir / "quality_report.csv",
        quality_rows,
        [
            "relative_path", "status", "error", "brightness_mean", "dark_pixel_fraction",
            "bright_pixel_fraction", "contrast_std", "laplacian_variance",
        ],
    )

    summary: dict[str, object] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_directory_name": raw_dir.name,
        "image_count": len(entries),
        "corrupt_count": len(corrupt),
        "exact_duplicate_count": sum(bool(row["duplicate_of"]) for row in entries),
        "near_duplicate_count": sum(bool(row["near_duplicate_of"]) for row in entries),
        "near_duplicate_method": (
            "64-bit difference hash; report prior images at Hamming distance <= "
            f"{NEAR_DUPLICATE_HAMMING_THRESHOLD} as screening candidates only"
        ),
        "quality_method": (
            f"Computed after bilinear resize to at most {MAX_QUALITY_SIDE} pixels on the longest side; "
            "Rec. 601 grayscale normalized to 0-1; dark <=25/255, bright >=230/255; "
            "contrast is population standard deviation; sharpness indicator is interior "
            "4-neighbor Laplacian variance (blank when an image has no interior pixels)"
        ),
        "specimen_count": 0,
        "class_count": 0,
        "annotations_status": "not_configured",
        "note": "No biological annotations are inferred. Connect an organizer-provided annotation table to populate taxonomic fields.",
    }
    (reports_dir / "audit_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (reports_dir / "class_distribution.csv").write_text("taxon,count\n", encoding="utf-8")
    _write_markdown(reports_dir / "audit_report.md", summary, corrupt)
    return summary


def _write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _write_markdown(path: Path, summary: dict[str, object], corrupt: list[dict[str, str]]) -> None:
    report = [
        "# Dataset audit",
        "",
        f"- Generated: {summary['generated_at']}",
        f"- Images decoded: {summary['image_count']}",
        f"- Exact duplicates: {summary['exact_duplicate_count']}",
        f"- Near-duplicate screening candidates: {summary['near_duplicate_count']}",
        f"- Unreadable/unsupported files: {summary['corrupt_count']}",
        f"- Near-duplicate method: {summary['near_duplicate_method']}; candidates are not deleted automatically.",
        f"- Quality indicators: {summary['quality_method']}.",
        "- Biological annotations: not configured; no taxonomic labels were inferred.",
        "",
        "## Files requiring attention",
        "",
    ]
    report.extend(f"- `{row['relative_path']}`: {row['error']}" for row in corrupt)
    if not corrupt:
        report.append("- None found.")
    path.write_text("\n".join(report) + "\n", encoding="utf-8")
