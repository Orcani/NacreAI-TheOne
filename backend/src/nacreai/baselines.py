import csv
import hashlib
import json
import platform
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression

from .imaging import ImageValidationError, decode_image, extract_features

try:
    from sklearn.model_selection import StratifiedGroupKFold
except ImportError:  # pragma: no cover - used only with older scikit-learn
    StratifiedGroupKFold = None

FEATURE_FAMILIES = {"color", "texture", "frequency", "fusion", "micro_patch"}
MODALITIES = {"all", "micro", "macro"}
MANIFEST_COLUMNS = {"image_path", "specimen_id", "label"}
MICRO_PATCH_SIZE = 512
MICRO_PATCH_LIMIT = 16


class ExperimentInputError(ValueError):
    """Raised when an experiment manifest cannot support a safe evaluation."""


def _feature_vector(features: dict[str, Any], family: str) -> list[float]:
    values: list[float] = []
    if family in {"color", "fusion"}:
        color = features["color"]
        for key in ("rgb_mean", "rgb_std", "hsv_mean", "lab_mean"):
            values.extend(color[key])
        values.extend([color["brightness_mean"], color["brightness_std"], color["saturation_mean"]])
        values.extend(value for channel in color["rgb_histogram"] for value in channel)
    if family in {"texture", "fusion"}:
        texture = features["texture"]
        values.extend(texture["glcm"][key] for key in ("contrast", "homogeneity", "energy", "correlation"))
        values.extend(texture["lbp_histogram"])
        values.append(texture["entropy_bits"])
    if family in {"frequency", "fusion"}:
        frequency = features["frequency"]
        values.extend(frequency[key] for key in (
            "log_magnitude_mean",
            "low_frequency_power_fraction",
            "high_frequency_power_fraction",
        ))
    vector = np.asarray(values, dtype=np.float64)
    if not np.isfinite(vector).all():
        raise ExperimentInputError("Feature extraction produced a non-finite value")
    return vector.tolist()


def _micro_patch_feature_vector(rgb: np.ndarray) -> list[float]:
    """Summarize deterministic, spatially distributed native-resolution micrograph patches."""
    height, width = rgb.shape[:2]
    patches = [
        rgb[top:min(top + MICRO_PATCH_SIZE, height), left:min(left + MICRO_PATCH_SIZE, width)]
        for top in range(0, height, MICRO_PATCH_SIZE)
        for left in range(0, width, MICRO_PATCH_SIZE)
    ]
    selected = np.linspace(
        0, len(patches) - 1, min(len(patches), MICRO_PATCH_LIMIT), dtype=int,
    )
    patch_vectors = np.asarray([
        _feature_vector(extract_features(patches[index]), "fusion")
        for index in selected
    ], dtype=np.float64)
    vector = np.concatenate((patch_vectors.mean(axis=0), patch_vectors.std(axis=0)))
    if not np.isfinite(vector).all():
        raise ExperimentInputError("Micro-patch feature extraction produced a non-finite value")
    return vector.tolist()


def _canonical_modality(value: str | None) -> str:
    normalized = (value or "").strip().casefold()
    if normalized in {"micro", "microscopie", "microstructure"}:
        return "micro"
    if normalized in {"macro", "macroscopie", "reflectance", "réflectance"}:
        return "macro"
    return "unknown"


def _load_manifest(
    manifest_path: Path,
    image_root: Path,
    max_pixels: int,
    family: str,
    modality: str,
):
    with manifest_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not MANIFEST_COLUMNS.issubset(reader.fieldnames):
            required = ", ".join(sorted(MANIFEST_COLUMNS))
            raise ExperimentInputError(f"Manifest must contain columns: {required}")
        rows = list(reader)
    if not rows:
        raise ExperimentInputError("Manifest contains no image rows")

    if modality != "all" and "modality" not in reader.fieldnames:
        raise ExperimentInputError(f"Manifest must contain a modality column to select {modality!r} images")
    modality_counts = Counter(
        _canonical_modality(row.get("modality", "")) if "modality" in reader.fieldnames else "not_provided"
        for row in rows
    )
    selected_rows = [
        (row_number, row)
        for row_number, row in enumerate(rows, start=2)
        if modality == "all" or _canonical_modality(row.get("modality", "")) == modality
    ]
    if not selected_rows:
        raise ExperimentInputError(
            f"No manifest rows have modality {modality!r}; available counts: {dict(sorted(modality_counts.items()))}"
        )

    root = image_root.resolve()
    vectors: list[list[float]] = []
    labels: list[str] = []
    groups: list[str] = []
    group_labels: dict[str, str] = {}
    hash_groups: dict[str, set[str]] = defaultdict(set)
    for row_number, row in selected_rows:
        image_relative = Path(row["image_path"])
        specimen_id = row["specimen_id"].strip()
        label = row["label"].strip()
        if image_relative.is_absolute() or not specimen_id or not label:
            raise ExperimentInputError(f"Row {row_number} has an absolute image path or empty label/specimen identifier")
        image_path = (root / image_relative).resolve()
        if not image_path.is_relative_to(root):
            raise ExperimentInputError(f"Row {row_number} image path escapes the image root")
        previous_label = group_labels.setdefault(specimen_id, label)
        if previous_label != label:
            raise ExperimentInputError(f"Specimen {specimen_id!r} has inconsistent labels")
        try:
            decoded = decode_image(image_path, max_pixels=max_pixels)
        except (OSError, ImageValidationError) as exc:
            raise ExperimentInputError(f"Could not decode image on row {row_number}: {exc}") from exc
        if family == "micro_patch":
            vectors.append(_micro_patch_feature_vector(decoded.rgb))
        else:
            vectors.append(_feature_vector(extract_features(decoded.rgb), family))
        labels.append(label)
        groups.append(specimen_id)
        hash_groups[decoded.sha256].add(specimen_id)

    cross_specimen_duplicates = [digest for digest, specimen_ids in hash_groups.items() if len(specimen_ids) > 1]
    if cross_specimen_duplicates:
        raise ExperimentInputError(
            f"Found {len(cross_specimen_duplicates)} exact image duplicate(s) assigned to different specimens; "
            "review the audit and resolve these groups before training"
        )
    if len(set(groups)) < 2:
        raise ExperimentInputError("At least two distinct specimens are required for grouped holdout validation")
    return (
        np.asarray(vectors),
        np.asarray(labels),
        np.asarray(groups),
        group_labels,
        dict(sorted(modality_counts.items())),
        len(rows) - len(selected_rows),
    )


def _estimators(seed: int) -> dict[str, Any]:
    return {
        "dummy_majority": DummyClassifier(strategy="most_frequent"),
        "svm_linear": make_pipeline(StandardScaler(), SVC(kernel="linear", C=1.0)),
        "svm_rbf": make_pipeline(StandardScaler(), SVC(kernel="rbf", C=1.0)),
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed),
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200,
            class_weight="balanced",
            random_state=seed,
            n_jobs=1,
        ),
    }


def _metrics(actual: list[str], predicted: list[str], labels: list[str]) -> dict[str, Any]:
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, predicted)),
        "macro_precision": float(precision_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(actual, predicted, labels=labels, average="weighted", zero_division=0)),
        "per_class": classification_report(
            actual, predicted, labels=labels, output_dict=True, zero_division=0,
        ),
    }


def _aggregate_specimens(
    actual: list[str], predicted: list[str], groups: list[str],
) -> tuple[list[str], list[str]]:
    group_actual: dict[str, str] = {}
    group_predictions: dict[str, Counter[str]] = defaultdict(Counter)
    for label, prediction, group in zip(actual, predicted, groups, strict=True):
        group_actual[group] = label
        group_predictions[group][prediction] += 1
    specimen_ids = sorted(group_actual)
    specimen_actual = [group_actual[group] for group in specimen_ids]
    specimen_predicted = [
        sorted(group_predictions[group].items(), key=lambda item: (-item[1], item[0]))[0][0]
        for group in specimen_ids
    ]
    return specimen_actual, specimen_predicted


def _cross_validate(
    vectors: np.ndarray,
    labels: np.ndarray,
    groups: np.ndarray,
    group_labels: dict[str, str],
    class_labels: list[str],
    *,
    folds: int,
    seed: int,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    group_counts = Counter(group_labels.values())
    insufficient = {
        label: count for label, count in sorted(group_counts.items()) if count < folds
    }
    if insufficient:
        counts = ", ".join(f"{label}={count}" for label, count in insufficient.items())
        return {
            "status": "skipped",
            "method": "not_run",
            "requested_folds": folds,
            "reason": (
                f"Each class needs at least {folds} distinct specimens for {folds}-fold "
                f"grouped cross-validation; available per-class specimen counts: {counts}"
            ),
            "per_class_specimen_counts": dict(sorted(group_counts.items())),
        }, {}

    if StratifiedGroupKFold is None:
        splitter = GroupKFold(n_splits=folds)
        method = "GroupKFold"
    else:
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=seed)
        method = "StratifiedGroupKFold"

    fold_details: list[dict[str, Any]] = []
    predictions: dict[str, np.ndarray] = {
        name: np.empty(len(labels), dtype=object) for name in _estimators(seed)
    }
    assigned = np.zeros(len(labels), dtype=np.int8)
    for fold_number, (train_indices, validation_indices) in enumerate(
        splitter.split(vectors, labels, groups), start=1,
    ):
        train_groups = set(groups[train_indices])
        validation_groups = set(groups[validation_indices])
        if train_groups & validation_groups:
            raise RuntimeError("Internal validation error: specimen groups overlap in cross-validation")
        missing_classes = sorted(set(class_labels) - set(labels[train_indices]))
        if missing_classes:
            raise ExperimentInputError(
                f"Cross-validation fold {fold_number} training partition lacks classes "
                f"{missing_classes}; add specimens or reduce --cv-folds"
            )
        for name, estimator in _estimators(seed).items():
            estimator.fit(vectors[train_indices], labels[train_indices])
            predictions[name][validation_indices] = estimator.predict(vectors[validation_indices])
        assigned[validation_indices] += 1
        fold_details.append({
            "fold": fold_number,
            "train_specimen_count": len(train_groups),
            "validation_specimen_count": len(validation_groups),
            "specimen_overlap_count": 0,
            "train_class_counts": dict(sorted(Counter(
                group_labels[group] for group in train_groups
            ).items())),
            "validation_class_counts": dict(sorted(Counter(
                group_labels[group] for group in validation_groups
            ).items())),
        })

    if not np.all(assigned == 1):
        raise RuntimeError("Internal validation error: grouped CV did not predict each image exactly once")
    cv_results: dict[str, dict[str, Any]] = {}
    for name, predicted in predictions.items():
        image_predictions = predicted.tolist()
        specimen_actual, specimen_predictions = _aggregate_specimens(
            labels.tolist(), image_predictions, groups.tolist(),
        )
        cv_results[name] = {
            "image_level": _metrics(labels.tolist(), image_predictions, class_labels),
            "specimen_level": _metrics(specimen_actual, specimen_predictions, class_labels),
        }
    return {
        "status": "complete",
        "method": method,
        "requested_folds": folds,
        "fold_count": len(fold_details),
        "specimen_overlap_count": 0,
        "per_class_specimen_counts": dict(sorted(group_counts.items())),
        "folds": fold_details,
        "specimen_aggregation": "majority vote; ties resolved lexicographically",
    }, cv_results


def run_grouped_baselines(
    manifest_path: Path,
    image_root: Path,
    output_dir: Path,
    *,
    family: str = "fusion",
    modality: str = "all",
    test_size: float = 0.25,
    seed: int = 42,
    max_pixels: int = 40_000_000,
    cv_folds: int = 5,
) -> dict[str, Any]:
    if family not in FEATURE_FAMILIES:
        raise ExperimentInputError(f"Unknown feature family {family!r}; choose from {sorted(FEATURE_FAMILIES)}")
    if modality not in MODALITIES:
        raise ExperimentInputError(f"Unknown modality {modality!r}; choose from {sorted(MODALITIES)}")
    if family == "micro_patch" and modality != "micro":
        raise ExperimentInputError("The micro_patch feature family requires modality='micro'")
    if not 0 < test_size < 1:
        raise ExperimentInputError("test_size must be greater than 0 and less than 1")
    if max_pixels <= 0:
        raise ExperimentInputError("max_pixels must be positive")
    if cv_folds < 2:
        raise ExperimentInputError("cv_folds must be at least 2")
    if not manifest_path.is_file():
        raise ExperimentInputError(f"Manifest file does not exist: {manifest_path}")

    started = time.perf_counter()
    (
        vectors,
        labels,
        groups,
        group_labels,
        input_modality_counts,
        excluded_modality_count,
    ) = _load_manifest(manifest_path, image_root, max_pixels, family, modality)
    class_labels = sorted(set(labels.tolist()))
    if len(class_labels) < 2:
        raise ExperimentInputError("At least two classes are required for grouped baseline evaluation")
    group_counts = Counter(group_labels.values())
    too_few_for_holdout = {
        label: count for label, count in sorted(group_counts.items()) if count < 2
    }
    if too_few_for_holdout:
        counts = ", ".join(f"{label}={count}" for label, count in too_few_for_holdout.items())
        raise ExperimentInputError(
            "Grouped holdout requires at least two distinct specimens per class so each class "
            f"can remain represented in training; available counts: {counts}"
        )
    split = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_indices, test_indices = next(split.split(vectors, labels, groups))
    train_groups = set(groups[train_indices])
    test_groups = set(groups[test_indices])
    if train_groups & test_groups:
        raise RuntimeError("Internal validation error: specimen groups overlap between train and test")
    missing_train_classes = sorted(set(class_labels) - set(labels[train_indices]))
    if missing_train_classes:
        raise ExperimentInputError(
            "The grouped training partition is missing classes "
            f"{missing_train_classes}; add specimens or change the seed/test size"
        )

    cv_summary, cv_results = _cross_validate(
        vectors,
        labels,
        groups,
        group_labels,
        class_labels,
        folds=cv_folds,
        seed=seed,
    )
    results: dict[str, Any] = {}
    for name, estimator in _estimators(seed).items():
        model_started = time.perf_counter()
        estimator.fit(vectors[train_indices], labels[train_indices])
        image_predictions = estimator.predict(vectors[test_indices]).tolist()
        elapsed = round(time.perf_counter() - model_started, 6)
        image_actual = labels[test_indices].tolist()
        specimen_actual, specimen_predictions = _aggregate_specimens(
            image_actual, image_predictions, groups[test_indices].tolist(),
        )
        results[name] = {
            "elapsed_seconds": elapsed,
            "image_level": _metrics(image_actual, image_predictions, class_labels),
            "specimen_level": _metrics(specimen_actual, specimen_predictions, class_labels),
        }
        if cv_summary["status"] == "complete":
            results[name]["cross_validation"] = cv_results[name]
        else:
            results[name]["cross_validation"] = {
                "status": "skipped",
                "reason": cv_summary["reason"],
            }

    experiment_id = uuid.uuid4().hex
    output_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "experiment_id": experiment_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "code_version": "0.1.0",
        "seed": seed,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "feature_family": family,
        "modality_filter": modality,
        "input_modality_counts": input_modality_counts,
        "excluded_modality_count": excluded_modality_count,
        "feature_count": int(vectors.shape[1]),
        "image_count": int(len(labels)),
        "specimen_count": int(len(set(groups.tolist()))),
        "class_labels": class_labels,
        "split": {
            "method": "GroupShuffleSplit",
            "test_size": test_size,
            "train_specimen_count": len(train_groups),
            "test_specimen_count": len(test_groups),
            "specimen_overlap_count": 0,
            "train_class_counts": dict(sorted(Counter(group_labels[group] for group in train_groups).items())),
            "test_class_counts": dict(sorted(Counter(group_labels[group] for group in test_groups).items())),
            "specimen_aggregation": "majority vote; ties resolved lexicographically",
        },
        "cross_validation": cv_summary,
        "runtime": {
            "python_version": platform.python_version(),
            "scikit_learn_version": sklearn.__version__,
            "total_seconds": round(time.perf_counter() - started, 6),
        },
        "models": results,
        "scientific_note": (
            "A single grouped holdout is a baseline protocol, not a definitive performance estimate. "
            "Metrics do not establish biological identification and should not be reported without reviewing class support."
        ),
    }
    destination = output_dir / f"{experiment_id}.json"
    with destination.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=False)
        file.write("\n")
    return result
