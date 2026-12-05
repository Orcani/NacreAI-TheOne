import csv
import hashlib
import json
import posixpath
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError

from .excel_loader import AnnotationImportError, AnnotationRow, load_annotations
from .modality_detector import detect_modality

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
TAXONOMY_COLUMNS = ("classe", "ordre", "famille", "genre", "espece")
MANIFEST_COLUMNS = (
    "image_id",
    "image_path",
    "relative_path",
    "filename",
    "lot",
    "individu",
    "piece",
    "specimen_id",
    "group_id",
    "group_id_status",
    "dossier",
    "sous_dossier",
    "modality",
    "modality_confidence",
    "modality_source",
    "acquisition_type",
    "magnification",
    "lighting_angle",
    "exposure_time",
    "aperture",
    "zone",
    *TAXONOMY_COLUMNS,
    "matching_status",
    "match_method",
    "match_candidates",
    "source_sheet",
    "source_row",
    "source_metadata_json",
    "image_width",
    "image_height",
    "image_mode",
    "bit_depth",
    "page_count",
    "file_format",
    "sha256",
    "image_read_error",
)


def _path_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value.replace("\\", "/").strip())
    return posixpath.normpath(normalized).lstrip("./").casefold()


def _safe_parts(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", value.replace("\\", "/").strip())
    if not normalized or normalized.startswith("/") or (len(normalized) > 1 and normalized[1] == ":"):
        return []
    parts = [part for part in normalized.split("/") if part and part != "."]
    if any(part == ".." for part in parts):
        return []
    return parts


def _expected_paths(values: dict[str, str]) -> list[tuple[str, str]]:
    filename = values.get("nom_image", "")
    name_parts = _safe_parts(filename)
    if not name_parts:
        return []
    directories: list[str] = []
    for key in ("dossier", "sous_dossier"):
        directories.extend(_safe_parts(values.get(key, "")))
    candidates: list[tuple[str, str]] = []
    if len(name_parts) > 1:
        candidates.append(("/".join(name_parts), "path_from_filename"))
    candidates.append(("/".join([*directories, *name_parts]), "metadata_path"))
    for index in range(len(directories)):
        candidates.append(("/".join([*directories[index:], *name_parts]), "partial_metadata_path"))
    candidates.append((name_parts[-1], "filename_only"))
    unique: list[tuple[str, str]] = []
    seen: set[str] = set()
    for candidate, method in candidates:
        key = _path_key(candidate)
        if key and key not in seen:
            unique.append((candidate, method))
            seen.add(key)
    return unique


def _image_metadata(path: Path) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "image_width": "",
        "image_height": "",
        "image_mode": "",
        "bit_depth": "",
        "page_count": "",
        "file_format": "",
        "sha256": "",
        "image_read_error": "",
    }
    try:
        with Image.open(path) as image:
            metadata.update({
                "image_width": image.width,
                "image_height": image.height,
                "image_mode": image.mode,
                "page_count": getattr(image, "n_frames", 1),
                "file_format": image.format or path.suffix.lstrip(".").upper(),
            })
            mode = image.mode
            bits = image.info.get("bits")
            if isinstance(bits, int):
                metadata["bit_depth"] = bits
            elif mode.startswith("I;16"):
                metadata["bit_depth"] = 16
            elif mode == "I":
                metadata["bit_depth"] = 32
            elif mode == "F":
                metadata["bit_depth"] = 32
            elif mode in {"1", "L", "P", "RGB", "RGBA", "CMYK"}:
                metadata["bit_depth"] = 8
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        metadata["image_read_error"] = str(exc)
        metadata["file_format"] = path.suffix.lstrip(".").upper()

    digest = hashlib.sha256()
    try:
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        metadata["sha256"] = digest.hexdigest()
    except OSError as exc:
        metadata["image_read_error"] = metadata["image_read_error"] or str(exc)
    return metadata


def _taxonomy_value(value: str) -> str:
    return "" if value.strip().casefold() in {"inconnu", "unknown", "?"} else value.strip()


def _source_json(row: AnnotationRow) -> str:
    return json.dumps(row.original_values, ensure_ascii=False, sort_keys=True)


def _empty_manifest_row() -> dict[str, Any]:
    return {column: "" for column in MANIFEST_COLUMNS}


def _metadata_fields(row: AnnotationRow, relative_path: str = "") -> dict[str, Any]:
    values = row.normalized_values
    lot = values.get("lot", "")
    individual = values.get("individu", "")
    group_id = f"lot:{lot}|individu:{individual}" if lot and individual else ""
    modality = detect_modality(values, relative_path)
    return {
        "lot": lot,
        "individu": individual,
        "piece": values.get("piece", ""),
        "specimen_id": group_id,
        "group_id": group_id,
        "group_id_status": "valid" if group_id else "missing_identifiers",
        "dossier": values.get("dossier", ""),
        "sous_dossier": values.get("sous_dossier", ""),
        "modality": modality["modality"],
        "modality_confidence": modality["confidence"],
        "modality_source": modality["source"],
        "acquisition_type": values.get("dossier", ""),
        "magnification": values.get("grossissement", ""),
        "lighting_angle": values.get("angle_illumination", ""),
        "exposure_time": values.get("vitesse_obturation_s", ""),
        "aperture": values.get("ouverture", ""),
        "zone": values.get("zone", ""),
        **{column: _taxonomy_value(values.get(column, "")) for column in TAXONOMY_COLUMNS},
        "source_sheet": row.sheet_name,
        "source_row": row.source_row,
        "source_metadata_json": _source_json(row),
    }


def _discover_images(image_root: Path) -> list[Path]:
    if not image_root.is_dir():
        raise AnnotationImportError(f"Image directory does not exist: {image_root}")
    return sorted(
        (
            path for path in image_root.rglob("*")
            if path.is_file() and not path.is_symlink() and path.suffix.casefold() in IMAGE_SUFFIXES
        ),
        key=lambda path: path.relative_to(image_root).as_posix().casefold(),
    )


def _group_statuses(rows: list[AnnotationRow]) -> dict[str, str]:
    group_taxa: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for row in rows:
        metadata = _metadata_fields(row)
        group_id = str(metadata["group_id"])
        if not group_id:
            continue
        for column in TAXONOMY_COLUMNS:
            value = str(metadata[column])
            if value:
                group_taxa[group_id][column].add(value)
    return {
        group_id: (
            "taxonomy_conflict"
            if any(len(values) > 1 for values in taxa.values())
            else "valid"
        )
        for group_id, taxa in group_taxa.items()
    }


def import_challenge_dataset(
    annotations_path: Path,
    image_root: Path,
    manifest_path: Path,
    report_path: Path,
    *,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    annotations = load_annotations(annotations_path, sheet_name=sheet_name)
    images = _discover_images(image_root)
    relative_paths = [path.relative_to(image_root).as_posix() for path in images]

    by_path_exact: dict[str, list[int]] = defaultdict(list)
    by_path_normalized: dict[str, list[int]] = defaultdict(list)
    by_path_stem: dict[str, list[int]] = defaultdict(list)
    by_filename: dict[str, list[int]] = defaultdict(list)
    by_filename_stem: dict[str, list[int]] = defaultdict(list)
    for index, relative in enumerate(relative_paths):
        by_path_exact[relative].append(index)
        by_path_normalized[_path_key(relative)].append(index)
        by_path_stem[_path_key(posixpath.splitext(relative)[0])].append(index)
        basename = posixpath.basename(relative)
        by_filename[unicodedata.normalize("NFKC", basename).casefold()].append(index)
        by_filename_stem[unicodedata.normalize("NFKC", posixpath.splitext(basename)[0]).casefold()].append(index)

    row_candidates: list[list[int]] = []
    row_methods: list[str] = []
    row_statuses: list[str] = []
    for row in annotations.rows:
        candidates: list[int] = []
        method = ""
        values = row.normalized_values
        for candidate, candidate_method in _expected_paths(values):
            if candidate in by_path_exact:
                candidates = by_path_exact[candidate]
                method = "exact_path"
                break
            key = _path_key(candidate)
            if key in by_path_normalized:
                candidates = by_path_normalized[key]
                method = "normalized_path"
                break
            stem_key = _path_key(posixpath.splitext(candidate)[0])
            if stem_key in by_path_stem:
                candidates = by_path_stem[stem_key]
                method = "extension_insensitive_path"
                break
            basename = posixpath.basename(candidate)
            basename_key = unicodedata.normalize("NFKC", basename).casefold()
            if basename_key in by_filename:
                candidates = by_filename[basename_key]
                method = "filename_only" if candidate_method == "filename_only" else "normalized_filename"
                break
            stem_basename = unicodedata.normalize(
                "NFKC", posixpath.splitext(basename)[0],
            ).casefold()
            if stem_basename in by_filename_stem:
                candidates = by_filename_stem[stem_basename]
                method = "extension_insensitive_filename"
                break
        row_candidates.append(sorted(set(candidates)))
        row_methods.append(method)
        if not candidates:
            row_statuses.append("image_missing" if values.get("nom_image") else "unmatched")
        elif len(candidates) > 1:
            row_statuses.append("matched_ambiguous")
        else:
            row_statuses.append("matched_normalized")

    image_claims: dict[int, list[int]] = defaultdict(list)
    for row_index, candidates in enumerate(row_candidates):
        for image_index in candidates:
            image_claims[image_index].append(row_index)
    for row_index, candidates in enumerate(row_candidates):
        if candidates and (
            len(candidates) > 1
            or any(len(image_claims[image_index]) > 1 for image_index in candidates)
        ):
            row_statuses[row_index] = "matched_ambiguous"
        elif candidates and row_methods[row_index] == "exact_path":
            row_statuses[row_index] = "matched_exact"

    group_statuses = _group_statuses(annotations.rows)
    image_details = [_image_metadata(path) for path in images]
    manifest_rows: list[dict[str, Any]] = []
    uniquely_matched_images: set[int] = set()
    group_conflicts: set[str] = set()

    for row_index, row in enumerate(annotations.rows):
        result = _empty_manifest_row()
        candidate_paths = row_candidates[row_index]
        matched_relative_path = (
            relative_paths[candidate_paths[0]]
            if len(candidate_paths) == 1 and row_statuses[row_index] != "matched_ambiguous"
            else ""
        )
        result.update(_metadata_fields(row, matched_relative_path))
        group_id = str(result["group_id"])
        if group_id and group_statuses.get(group_id) == "taxonomy_conflict":
            result["group_id_status"] = "taxonomy_conflict"
            result["specimen_id"] = ""
            result["group_id"] = ""
            group_conflicts.add(group_id)
        candidates = row_candidates[row_index]
        result["matching_status"] = row_statuses[row_index]
        result["match_method"] = row_methods[row_index]
        result["match_candidates"] = "|".join(relative_paths[index] for index in candidates)
        if row_statuses[row_index] in {"matched_exact", "matched_normalized"} and len(candidates) == 1:
            image_index = candidates[0]
            image_path = images[image_index]
            relative = relative_paths[image_index]
            result.update({
                "image_id": hashlib.sha256(relative.encode("utf-8")).hexdigest()[:16],
                "image_path": relative,
                "relative_path": relative,
                "filename": image_path.name,
                **image_details[image_index],
            })
            uniquely_matched_images.add(image_index)
        manifest_rows.append(result)

    for image_index, image_path in enumerate(images):
        if image_index in uniquely_matched_images:
            continue
        relative = relative_paths[image_index]
        claims = image_claims.get(image_index, [])
        status = "matched_ambiguous" if claims else "metadata_missing"
        modality = detect_modality({}, relative)
        result = _empty_manifest_row()
        result.update({
            "image_id": hashlib.sha256(relative.encode("utf-8")).hexdigest()[:16],
            "image_path": relative,
            "relative_path": relative,
            "filename": image_path.name,
            "modality": modality["modality"],
            "modality_confidence": modality["confidence"],
            "modality_source": modality["source"],
            "matching_status": status,
            "match_method": "image_inventory",
            "match_candidates": "|".join(annotations.rows[index].row_id for index in claims),
            **image_details[image_index],
        })
        manifest_rows.append(result)

    counts = Counter(str(row["matching_status"]) for row in manifest_rows)
    duplicate_hashes = Counter(str(detail["sha256"]) for detail in image_details if detail["sha256"])
    report = {
        "status": "completed",
        **annotations.report,
        "image_root": str(image_root),
        "annotations_available": True,
        "image_root_available": True,
        "image_count": len(images),
        "manifest_row_count": len(manifest_rows),
        "matching_status_counts": dict(sorted(counts.items())),
        "matched_row_count": counts["matched_exact"] + counts["matched_normalized"],
        "ambiguous_row_count": sum(status == "matched_ambiguous" for status in row_statuses),
        "image_missing_row_count": sum(status == "image_missing" for status in row_statuses),
        "unmatched_row_count": sum(status == "unmatched" for status in row_statuses),
        "metadata_missing_image_count": sum(
            not image_claims.get(index) for index in range(len(images))
        ),
        "image_read_error_count": sum(bool(detail["image_read_error"]) for detail in image_details),
        "group_id_missing_row_count": sum(
            not row.normalized_values.get("lot") or not row.normalized_values.get("individu")
            for row in annotations.rows
        ),
        "group_taxonomy_conflicts": sorted(group_conflicts),
        "duplicate_content_groups": sorted(
            digest for digest, count in duplicate_hashes.items() if count > 1
        ),
        "manifest_path": str(manifest_path),
        "notes": [
            "Source annotations and images are read-only; only generated manifest and report files are written.",
            "Inconnu-like taxonomy values are preserved in source_metadata_json and blanked in canonical taxon fields.",
            "Ambiguous image associations are not automatically assigned.",
            "Group IDs use lot + individu; taxonomy conflicts invalidate the affected group IDs.",
            "The importer only processes the explicitly supplied annotation file and image root; keep jury/test data separate.",
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_manifest = manifest_path.with_suffix(manifest_path.suffix + ".tmp")
    with temporary_manifest.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(manifest_rows)
    temporary_manifest.replace(manifest_path)
    temporary_report = report_path.with_suffix(report_path.suffix + ".tmp")
    temporary_report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary_report.replace(report_path)
    return report
