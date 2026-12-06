import csv
import hashlib
import io
import json
import os
import re
import tempfile
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .evaluation import (
    aggregate_specimen_predictions,
    calculate_metrics,
    grouped_cross_validation_splits,
)
from .imaging import ImageValidationError, decode_image


BACKBONES: dict[str, dict[str, str]] = {
    "dinov2_vit_b14": {
        "display_name": "DINOv2 ViT-B/14",
        "timm_name": "vit_base_patch14_dinov2.lvd142m",
    },
    "convnext_tiny": {
        "display_name": "ConvNeXt-Tiny",
        "timm_name": "convnext_tiny.in12k_ft_in1k",
    },
    "efficientnetv2_s": {
        "display_name": "EfficientNetV2-S",
        "timm_name": "tf_efficientnetv2_s.in21k_ft_in1k",
    },
}
MAX_CV_FOLDS = 5
MAX_IDENTIFICATION_IMAGES = 12
INFERENCE_RESOURCE_SAMPLE_LIMIT = 64
INFERENCE_RESOURCE_REPEATS = 3


class PretrainedInputError(ValueError):
    """Raised when the reviewed manifest cannot support a pretrained experiment."""


class VisionRuntimeError(RuntimeError):
    """Raised when the optional pretrained-model runtime is unavailable."""


@dataclass(frozen=True)
class ManifestSample:
    path: Path
    relative_path: str
    specimen_id: str
    label: str


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False, suffix=".tmp",
    ) as temporary:
        temporary.write(json.dumps(payload, indent=2))
        temporary_path = Path(temporary.name)
    os.replace(temporary_path, path)


def _load_runtime() -> tuple[Any, Any, Any, Any]:
    try:
        import timm
        import torch
        from timm.data import create_transform, resolve_model_data_config
    except ImportError as exc:
        raise VisionRuntimeError(
            'Pretrained models need the optional runtime. Install it with '
            '`python -m pip install -e "backend[vision]"`.'
        ) from exc
    return torch, timm, create_transform, resolve_model_data_config


def _load_manifest(
    manifest_path: Path,
    image_root: Path,
    modality: str,
) -> tuple[list[ManifestSample], np.ndarray, np.ndarray, dict[str, str], dict[str, int], int]:
    with manifest_path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not {"image_path", "specimen_id", "label"}.issubset(reader.fieldnames):
            raise PretrainedInputError("Manifest must contain image_path, specimen_id, and label columns")
        rows = list(reader)
        has_modality = "modality" in reader.fieldnames

    modality_counts = Counter(
        (row.get("modality") or "").strip().casefold() if has_modality else "not_provided"
        for row in rows
    )
    selected_rows = [
        row for row in rows
        if modality == "all" or (row.get("modality") or "").strip().casefold() == modality
    ]
    if not selected_rows:
        raise PretrainedInputError(f"No manifest rows are available for modality {modality!r}")

    root = image_root.resolve()
    samples: list[ManifestSample] = []
    labels: list[str] = []
    groups: list[str] = []
    group_labels: dict[str, str] = {}
    for row_number, row in enumerate(selected_rows, start=2):
        relative = Path(row["image_path"])
        specimen_id = row["specimen_id"].strip()
        label = row["label"].strip()
        if relative.is_absolute() or not specimen_id or not label:
            raise PretrainedInputError(f"Manifest row {row_number} has an absolute path or empty label/specimen ID")
        path = (root / relative).resolve()
        if not path.is_relative_to(root):
            raise PretrainedInputError(f"Manifest row {row_number} escapes the configured image directory")
        if not path.is_file():
            raise PretrainedInputError(f"Manifest image on row {row_number} does not exist: {relative}")
        if group_labels.setdefault(specimen_id, label) != label:
            raise PretrainedInputError(f"Specimen {specimen_id!r} has inconsistent class labels")
        samples.append(ManifestSample(path, relative.as_posix(), specimen_id, label))
        labels.append(label)
        groups.append(specimen_id)

    if len(set(labels)) < 2:
        raise PretrainedInputError("At least two annotated classes are required")
    group_counts = Counter(group_labels.values())
    insufficient = {label: count for label, count in group_counts.items() if count < 2}
    if insufficient:
        counts = ", ".join(f"{label}={count}" for label, count in sorted(insufficient.items()))
        raise PretrainedInputError(f"Grouped holdout needs at least two specimens per class; available: {counts}")
    return (
        samples,
        np.asarray(labels, dtype=object),
        np.asarray(groups, dtype=object),
        group_labels,
        dict(sorted(modality_counts.items())),
        len(rows) - len(selected_rows),
    )


def _new_encoder(backbone_id: str, torch: Any, timm: Any, create_transform: Any, resolve_config: Any):
    definition = BACKBONES[backbone_id]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    try:
        model = timm.create_model(definition["timm_name"], pretrained=True, num_classes=0)
    except Exception as exc:
        raise VisionRuntimeError(
            f"Could not load pretrained weights for {definition['display_name']}. "
            "Check the network connection and the model cache, then retry."
        ) from exc
    model.eval().to(device)
    transform = create_transform(**resolve_config(model), is_training=False)
    return model, transform, device


def _encode_images(
    inputs: list[tuple[str, bytes | Path]],
    transform: Any,
    model: Any,
    device: Any,
    torch: Any,
    max_pixels: int,
    batch_size: int,
    monitor: "_ResourceMonitor | None" = None,
    specimen_ids: list[str] | None = None,
    check_cross_specimen_duplicates: bool = False,
    preview_dir: Path | None = None,
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    from PIL import Image

    if preview_dir is not None:
        preview_dir.mkdir(parents=True, exist_ok=True)
    features: list[np.ndarray] = []
    metadata: list[dict[str, Any]] = []
    pending: list[Any] = []
    hashes_by_group: dict[str, set[str]] = {}

    def run_batch() -> None:
        if not pending:
            return
        batch = torch.stack(pending).to(device)
        with torch.inference_mode():
            with torch.autocast(
                device_type="cuda",
                dtype=torch.float16,
                enabled=device.type == "cuda",
            ):
                output = model(batch)
        features.extend(output.reshape(output.shape[0], -1).float().cpu().numpy())
        pending.clear()
        if monitor is not None:
            monitor.sample()

    if check_cross_specimen_duplicates and (specimen_ids is None or len(specimen_ids) != len(inputs)):
        raise ValueError("specimen_ids must match image inputs when duplicate checks are enabled")
    for index, (name, source) in enumerate(inputs):
        try:
            decoded = decode_image(source, max_pixels=max_pixels)
        except (OSError, ImageValidationError) as exc:
            if check_cross_specimen_duplicates:
                raise PretrainedInputError(f"Could not decode manifest image {name!r}: {exc}") from exc
            raise ImageValidationError(f"Could not decode uploaded image {name!r}: {exc}") from exc
        if check_cross_specimen_duplicates:
            assert specimen_ids is not None
            specimen_id = specimen_ids[index]
            hashes_by_group.setdefault(decoded.sha256, set()).add(specimen_id)
            if len(hashes_by_group[decoded.sha256]) > 1:
                raise PretrainedInputError(
                    "Found exact image content assigned to different specimens; "
                    "review the audit and resolve these groups before training"
                )
        image = Image.fromarray(decoded.rgb)
        pending.append(transform(image))
        if preview_dir is not None:
            image.thumbnail((720, 720), Image.Resampling.LANCZOS)
            image.save(preview_dir / f"{index}.jpg", format="JPEG", quality=82, optimize=True)
        metadata.append({
            "filename": name,
            "sha256": decoded.sha256,
            "width": decoded.width,
            "height": decoded.height,
            "format": decoded.image_format,
        })
        if len(pending) >= batch_size:
            run_batch()
    run_batch()
    if not features:
        raise PretrainedInputError("No images were available for feature extraction")
    return np.asarray(features, dtype=np.float32), metadata


def _classifier(seed: int):
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", random_state=seed),
    )


def _evaluate(
    embeddings: np.ndarray,
    labels: np.ndarray,
    groups: np.ndarray,
    group_labels: dict[str, str],
    seed: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    class_labels = sorted(set(labels.tolist()))
    holdout = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    train_indices, test_indices = next(holdout.split(embeddings, labels, groups))
    model = _classifier(seed)
    model.fit(embeddings[train_indices], labels[train_indices])
    predictions = model.predict(embeddings[test_indices]).tolist()
    specimen_actual, specimen_predicted = aggregate_specimen_predictions(
        labels[test_indices].tolist(), predictions, groups[test_indices].tolist(),
    )
    holdout_results = {
        "method": "GroupShuffleSplit",
        "test_size": 0.25,
        "train_specimen_count": len(set(groups[train_indices])),
        "test_specimen_count": len(set(groups[test_indices])),
        "specimen_overlap_count": len(set(groups[train_indices]) & set(groups[test_indices])),
        "image_level": calculate_metrics(labels[test_indices].tolist(), predictions, class_labels),
        "specimen_level": calculate_metrics(specimen_actual, specimen_predicted, class_labels),
    }

    counts = Counter(group_labels.values())
    folds = min(MAX_CV_FOLDS, min(counts.values()))
    if folds < 2:
        cross_validation: dict[str, Any] = {
            "status": "skipped",
            "method": "not_run",
            "reason": "At least two specimens per class are needed for grouped cross-validation.",
        }
    else:
        method, splits = grouped_cross_validation_splits(groups, group_labels, folds, seed)
        cv_predictions = np.empty(len(labels), dtype=object)
        assigned = np.zeros(len(labels), dtype=np.int8)
        fold_details = []
        for fold_number, (train, validation) in enumerate(splits, start=1):
            if set(groups[train]) & set(groups[validation]):
                raise RuntimeError("Internal validation error: specimen groups overlap in cross-validation")
            fold_model = _classifier(seed)
            fold_model.fit(embeddings[train], labels[train])
            cv_predictions[validation] = fold_model.predict(embeddings[validation])
            assigned[validation] += 1
            fold_details.append({
                "fold": fold_number,
                "train_specimen_count": len(set(groups[train])),
                "validation_specimen_count": len(set(groups[validation])),
                "specimen_overlap_count": 0,
                "validation_class_counts": dict(sorted(Counter(
                    group_labels[group] for group in set(groups[validation])
                ).items())),
            })
        if not np.all(assigned == 1):
            raise RuntimeError("Internal validation error: each image must be predicted once in grouped CV")
        cv_specimen_actual, cv_specimen_predicted = aggregate_specimen_predictions(
            labels.tolist(), cv_predictions.tolist(), groups.tolist(),
        )
        cross_validation = {
            "status": "complete",
            "method": method,
            "fold_count": len(fold_details),
            "specimen_overlap_count": 0,
            "folds": fold_details,
            "image_level": calculate_metrics(labels.tolist(), cv_predictions.tolist(), class_labels),
            "specimen_level": calculate_metrics(cv_specimen_actual, cv_specimen_predicted, class_labels),
        }

    final_model = _classifier(seed)
    final_model.fit(embeddings, labels)
    return {
        "holdout": holdout_results,
        "cross_validation": cross_validation,
        "inference_model": final_model,
    }, {
        "class_labels": class_labels,
        "reference_embeddings": embeddings,
        "reference_labels": labels.tolist(),
        "reference_specimen_ids": groups.tolist(),
    }


class _ResourceMonitor:
    def __init__(self) -> None:
        self.started_at = 0.0
        self.process: Any = None
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.samples: list[tuple[float, float]] = []
        self.peak_rss_bytes: int | None = None
        self.energy_unavailable_reason: str | None = None
        self.nvml: Any = None
        self.handle: Any = None

    def __enter__(self) -> "_ResourceMonitor":
        import psutil

        self.process = psutil.Process()
        self.started_at = time.perf_counter()
        try:
            import pynvml

            self.nvml = pynvml
            pynvml.nvmlInit()
            self.handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        except ImportError:
            self.energy_unavailable_reason = "nvidia-ml-py is not installed"
        except self.nvml.NVMLError as exc:
            self.energy_unavailable_reason = str(exc)
            self.nvml = None
            self.handle = None
        self.sample()
        self.thread = threading.Thread(target=self._sample_periodically, daemon=True)
        self.thread.start()
        return self

    def _sample_periodically(self) -> None:
        while not self.stop_event.wait(1.0):
            self.sample()

    def sample(self) -> None:
        if self.process is not None:
            try:
                rss = self.process.memory_info().rss
                self.peak_rss_bytes = max(self.peak_rss_bytes or 0, rss)
            except OSError:
                pass
        if self.nvml is not None and self.handle is not None:
            try:
                watts = self.nvml.nvmlDeviceGetPowerUsage(self.handle) / 1000.0
                self.samples.append((time.perf_counter(), watts))
            except self.nvml.NVMLError as exc:
                self.energy_unavailable_reason = str(exc)
                self.nvml = None
                self.handle = None

    def __exit__(self, *_: object) -> None:
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        self.sample()
        if self.nvml is not None:
            try:
                self.nvml.nvmlShutdown()
            except self.nvml.NVMLError as exc:
                self.energy_unavailable_reason = str(exc)

    def result(self, torch: Any, device: Any) -> dict[str, Any]:
        gpu_energy_wh: float | None = None
        if len(self.samples) >= 2:
            energy_joules = sum(
                (left_watts + right_watts) / 2 * (right_time - left_time)
                for (left_time, left_watts), (right_time, right_watts) in zip(
                    self.samples, self.samples[1:], strict=False,
                )
            )
            gpu_energy_wh = round(energy_joules / 3600, 6)
        reason = self.energy_unavailable_reason
        if gpu_energy_wh is None and reason is None:
            reason = "Fewer than two GPU power samples were collected"
        peak_vram = None
        if device.type == "cuda":
            peak_vram = int(torch.cuda.max_memory_allocated(device))
        return {
            "duration_seconds": round(time.perf_counter() - self.started_at, 3),
            "peak_process_memory_bytes": self.peak_rss_bytes,
            "peak_gpu_memory_bytes": peak_vram,
            "gpu_energy_wh": gpu_energy_wh,
            "gpu_energy_measurement": (
                "NVML power samples integrated with trapezoidal rule"
                if gpu_energy_wh is not None else "unavailable"
            ),
            "gpu_energy_unavailable_reason": reason,
        }


def _save_registry(models_dir: Path, records: list[dict[str, Any]]) -> None:
    registry_path = models_dir / "registry.json"
    previous: dict[str, Any] = {"active_model_id": None, "items": []}
    if registry_path.is_file():
        previous = json.loads(registry_path.read_text(encoding="utf-8"))
    known_ids = {item["model_id"] for item in previous.get("items", [])}
    items = list(previous.get("items", []))
    items.extend(record for record in records if record["model_id"] not in known_ids)
    _atomic_json(registry_path, {"active_model_id": previous.get("active_model_id"), "items": items})


def run_pretrained_benchmark(
    manifest_path: Path,
    image_root: Path,
    experiments_dir: Path,
    models_dir: Path,
    *,
    modality: str = "micro",
    backbones: list[str] | None = None,
    max_pixels: int = 50_000_000,
    seed: int = 42,
) -> dict[str, Any]:
    if modality not in {"all", "micro", "macro"}:
        raise PretrainedInputError("modality must be all, micro, or macro")
    selected_backbones = list(BACKBONES) if backbones is None else backbones
    if not selected_backbones or len(set(selected_backbones)) != len(selected_backbones):
        raise PretrainedInputError("Select one or more unique pretrained backbones")
    unknown_backbones = sorted(set(selected_backbones) - set(BACKBONES))
    if unknown_backbones:
        raise PretrainedInputError(f"Unknown pretrained backbone(s): {', '.join(unknown_backbones)}")
    if not manifest_path.is_file():
        raise PretrainedInputError(f"Manifest file does not exist: {manifest_path}")
    samples, labels, groups, group_labels, modality_counts, excluded_count = _load_manifest(
        manifest_path, image_root, modality,
    )
    class_labels = sorted(set(labels.tolist()))
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    inputs = [(sample.relative_path, sample.path) for sample in samples]
    torch, timm, create_transform, resolve_config = _load_runtime()
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    batch_size = 4 if device.type == "cuda" else 2
    experiment_id = uuid.uuid4().hex
    model_results: dict[str, Any] = {}
    artifact_payloads: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    first_backbone_id = selected_backbones[0]

    for backbone_id in selected_backbones:
        definition = BACKBONES[backbone_id]
        if device.type == "cuda":
            torch.cuda.reset_peak_memory_stats(device)
        started = time.perf_counter()
        with _ResourceMonitor() as monitor:
            encoder, transform, device = _new_encoder(
                backbone_id, torch, timm, create_transform, resolve_config,
            )
            embeddings, image_metadata = _encode_images(
                inputs,
                transform,
                encoder,
                device,
                torch,
                max_pixels,
                batch_size,
                monitor,
                specimen_ids=[sample.specimen_id for sample in samples],
                check_cross_specimen_duplicates=backbone_id == first_backbone_id,
            )
            scores, artifact_parts = _evaluate(embeddings, labels, groups, group_labels, seed)
        resources = monitor.result(torch, device)
        model_results[backbone_id] = {
            "display_name": definition["display_name"],
            "pretrained_model": definition["timm_name"],
            "embedding_dimensions": int(embeddings.shape[1]),
            "image_level": scores["holdout"]["image_level"],
            "specimen_level": scores["holdout"]["specimen_level"],
            "cross_validation": scores["cross_validation"],
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "resources": resources,
        }
        artifact_id = f"{experiment_id}__{backbone_id}"
        artifact_payloads.append((artifact_id, {
            "model_id": artifact_id,
            "backbone_id": backbone_id,
            "pretrained_model": definition["timm_name"],
            "estimator": scores["inference_model"],
            **artifact_parts,
            "reference_paths": [sample.relative_path for sample in samples],
            "image_metadata": image_metadata,
        }, {
            "model_id": artifact_id,
            "experiment_id": experiment_id,
            "backbone_id": backbone_id,
            "display_name": definition["display_name"],
            "pretrained_model": definition["timm_name"],
            "modality": modality,
            "image_count": len(samples),
            "specimen_count": len(group_labels),
            "class_labels": class_labels,
            "metrics": model_results[backbone_id],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }))
        del encoder
        if device.type == "cuda":
            torch.cuda.empty_cache()

    experiments_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)
    for artifact_id, payload, _ in artifact_payloads:
        destination = models_dir / f"{artifact_id}.joblib"
        with tempfile.NamedTemporaryFile(dir=models_dir, delete=False, suffix=".joblib.tmp") as temporary:
            temporary_path = Path(temporary.name)
        try:
            joblib.dump(payload, temporary_path, compress=3)
            os.replace(temporary_path, destination)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise
    registry_records = [record for _, _, record in artifact_payloads]
    _save_registry(models_dir, registry_records)
    group_counts = dict(sorted(Counter(group_labels.values()).items()))
    split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    train_indices, test_indices = next(split.split(np.zeros(len(groups)), labels, groups))
    report: dict[str, Any] = {
        "experiment_id": experiment_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "torch_version": torch.__version__,
        "timm_version": timm.__version__,
        "device": torch.cuda.get_device_name(device) if device.type == "cuda" else "CPU",
        "manifest_sha256": manifest_sha256,
        "modality_filter": modality,
        "input_modality_counts": modality_counts,
        "excluded_modality_count": excluded_count,
        "backbones": selected_backbones,
        "image_count": len(samples),
        "specimen_count": len(group_labels),
        "class_labels": class_labels,
        "per_class_specimen_counts": group_counts,
        "split": {
            "method": "GroupShuffleSplit",
            "test_size": 0.25,
            "train_specimen_count": len(set(groups[train_indices])),
            "test_specimen_count": len(set(groups[test_indices])),
            "specimen_overlap_count": len(set(groups[train_indices]) & set(groups[test_indices])),
        },
        "models": model_results,
        "scientific_note": (
            "Frozen ImageNet/DINO pretrained feature extractors with a logistic-regression head. "
            "Scores are exploratory and specimen-grouped; they do not establish taxonomic validity. "
            "The saved inference head is refit on all reviewed training specimens after evaluation."
        ),
    }
    _atomic_json(experiments_dir / f"{experiment_id}.json", report)
    return report


def _balanced_inference_samples(
    samples: list[ManifestSample],
    maximum: int,
) -> list[ManifestSample]:
    by_specimen: dict[str, list[ManifestSample]] = {}
    for sample in samples:
        by_specimen.setdefault(sample.specimen_id, []).append(sample)
    for specimen_samples in by_specimen.values():
        specimen_samples.sort(key=lambda sample: sample.relative_path)

    selected: list[ManifestSample] = []
    specimen_ids = sorted(by_specimen)
    depth = 0
    while len(selected) < maximum:
        added = False
        for specimen_id in specimen_ids:
            specimen_samples = by_specimen[specimen_id]
            if depth < len(specimen_samples):
                selected.append(specimen_samples[depth])
                added = True
                if len(selected) == maximum:
                    break
        if not added:
            break
        depth += 1
    return selected


def run_inference_resource_benchmark(
    manifest_path: Path,
    image_root: Path,
    experiments_dir: Path,
    models_dir: Path,
    results_dir: Path,
    *,
    max_pixels: int = 50_000_000,
) -> dict[str, Any]:
    registry = list_registered_models(models_dir)
    active_model_id = registry["active_model_id"]
    if active_model_id is None:
        raise FileNotFoundError("Select a model from a completed benchmark first")
    active_model = next(item for item in registry["items"] if item["model_id"] == active_model_id)
    experiment_id = active_model["experiment_id"]
    experiment_path = experiments_dir / f"{experiment_id}.json"
    if not experiment_path.is_file():
        raise FileNotFoundError("The active model's benchmark record is missing")
    if not manifest_path.is_file():
        raise PretrainedInputError(f"Manifest file does not exist: {manifest_path}")

    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    experiment = json.loads(experiment_path.read_text(encoding="utf-8"))
    if manifest_sha256 != experiment["manifest_sha256"]:
        raise PretrainedInputError(
            "The reviewed manifest changed since this model benchmark. "
            "Rerun the model comparison before measuring inference resources."
        )
    modality = active_model["modality"]
    samples, _, _, _, _, _ = _load_manifest(manifest_path, image_root, modality)
    selected_samples = _balanced_inference_samples(samples, INFERENCE_RESOURCE_SAMPLE_LIMIT)
    if not selected_samples:
        raise PretrainedInputError("No reviewed images are available for the inference measurement")
    inputs = [(sample.relative_path, sample.path) for sample in selected_samples]
    specimen_count = len({sample.specimen_id for sample in selected_samples})

    torch, timm, create_transform, resolve_config = _load_runtime()
    model_records = sorted(
        (item for item in registry["items"] if item["experiment_id"] == experiment_id),
        key=lambda item: item["backbone_id"],
    )
    measured_models: list[dict[str, Any]] = []
    for model_record in model_records:
        artifact = joblib.load(models_dir / f"{model_record['model_id']}.joblib")
        encoder, transform, device = _new_encoder(
            model_record["backbone_id"], torch, timm, create_transform, resolve_config,
        )
        batch_size = 4 if device.type == "cuda" else 2
        warmup_embeddings, _ = _encode_images(
            inputs[:min(batch_size, len(inputs))],
            transform,
            encoder,
            device,
            torch,
            max_pixels,
            batch_size,
        )
        artifact["estimator"].predict_proba(warmup_embeddings)
        if device.type == "cuda":
            torch.cuda.synchronize(device)

        repetition_results: list[dict[str, Any]] = []
        for _ in range(INFERENCE_RESOURCE_REPEATS):
            if device.type == "cuda":
                torch.cuda.reset_peak_memory_stats(device)
            started = time.perf_counter()
            with _ResourceMonitor() as monitor:
                embeddings, _ = _encode_images(
                    inputs,
                    transform,
                    encoder,
                    device,
                    torch,
                    max_pixels,
                    batch_size,
                    monitor,
                )
                artifact["estimator"].predict_proba(embeddings)
                if device.type == "cuda":
                    torch.cuda.synchronize(device)
            resources = monitor.result(torch, device)
            repetition_results.append({
                **resources,
                "duration_seconds": round(time.perf_counter() - started, 3),
                "gpu_energy_wh_per_image": (
                    resources["gpu_energy_wh"] / len(inputs)
                    if resources["gpu_energy_wh"] is not None else None
                ),
            })

        durations = [item["duration_seconds"] for item in repetition_results]
        milliseconds_per_image = [duration * 1000 / len(inputs) for duration in durations]
        energy_per_image = [
            item["gpu_energy_wh_per_image"]
            for item in repetition_results
            if item["gpu_energy_wh_per_image"] is not None
        ]
        process_memory = [
            item["peak_process_memory_bytes"]
            for item in repetition_results
            if item["peak_process_memory_bytes"] is not None
        ]
        gpu_memory = [
            item["peak_gpu_memory_bytes"]
            for item in repetition_results
            if item["peak_gpu_memory_bytes"] is not None
        ]
        measured_models.append({
            "model_id": model_record["model_id"],
            "backbone_id": model_record["backbone_id"],
            "model_name": model_record["display_name"],
            "specimen_macro_f1": model_record["metrics"]["specimen_level"]["macro_f1"],
            "median_duration_seconds": float(np.median(durations)),
            "median_ms_per_image": float(np.median(milliseconds_per_image)),
            "ms_per_image_range": [
                float(min(milliseconds_per_image)),
                float(max(milliseconds_per_image)),
            ],
            "median_gpu_energy_wh_per_image": (
                float(np.median(energy_per_image)) if energy_per_image else None
            ),
            "gpu_energy_wh_per_image_range": (
                [float(min(energy_per_image)), float(max(energy_per_image))]
                if energy_per_image else None
            ),
            "energy_measured_repeats": len(energy_per_image),
            "peak_process_memory_bytes": max(process_memory) if process_memory else None,
            "peak_gpu_memory_bytes": max(gpu_memory) if gpu_memory else None,
            "gpu_energy_measurement": (
                "NVML GPU device-power samples; shared-device reading, not process-isolated"
                if energy_per_image else "unavailable"
            ),
            "gpu_energy_unavailable_reason": next(
                (item["gpu_energy_unavailable_reason"] for item in repetition_results
                 if item["gpu_energy_unavailable_reason"]),
                None,
            ),
            "repetitions": repetition_results,
        })
        del encoder
        if device.type == "cuda":
            torch.cuda.empty_cache()

    result: dict[str, Any] = {
        "run_id": uuid.uuid4().hex,
        "experiment_id": experiment_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "manifest_sha256": manifest_sha256,
        "sample_sha256": hashlib.sha256(
            "\n".join(sample.relative_path for sample in selected_samples).encode("utf-8")
        ).hexdigest(),
        "modality": modality,
        "sample_count": len(inputs),
        "specimen_count": specimen_count,
        "sample_policy": (
            "At most 64 images selected round-robin across specimen IDs; "
            "all backbones use the same paths."
        ),
        "warmup_batches": 1,
        "repetitions": INFERENCE_RESOURCE_REPEATS,
        "device": (
            torch.cuda.get_device_name(torch.device("cuda"))
            if torch.cuda.is_available() else "CPU"
        ),
        "models": measured_models,
        "scientific_note": (
            "Inference-only resource comparison after one warm-up batch. "
            "Runtime includes local image decoding, preprocessing, feature extraction, and classifier scoring. "
            "GPU energy is device-level NVML power, may include other processes, and is not CO2e."
        ),
    }
    _atomic_json(results_dir / f"{result['run_id']}.json", result)
    return result


def latest_inference_resource_benchmark(results_dir: Path) -> dict[str, Any] | None:
    if not results_dir.is_dir():
        return None
    reports = sorted(
        results_dir.glob("*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not reports:
        return None
    return json.loads(reports[0].read_text(encoding="utf-8"))


def list_registered_models(models_dir: Path) -> dict[str, Any]:
    registry_path = models_dir / "registry.json"
    if not registry_path.is_file():
        return {"items": [], "total": 0, "active_model_id": None}
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    available = [
        item for item in registry.get("items", [])
        if (models_dir / f"{item['model_id']}.joblib").is_file()
    ]
    active_model_id = registry.get("active_model_id")
    return {
        "items": available,
        "total": len(available),
        "active_model_id": active_model_id if any(
            item["model_id"] == active_model_id for item in available
        ) else None,
    }


def activate_registered_model(models_dir: Path, model_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{32}__[a-z0-9_]+", model_id):
        raise PretrainedInputError("Invalid model identifier")
    registry_path = models_dir / "registry.json"
    if not registry_path.is_file():
        raise FileNotFoundError("No pretrained models have been benchmarked")
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if not any(item["model_id"] == model_id for item in registry.get("items", [])):
        raise FileNotFoundError("Pretrained model was not found")
    if not (models_dir / f"{model_id}.joblib").is_file():
        raise FileNotFoundError("Pretrained model artifact is missing")
    registry["active_model_id"] = model_id
    _atomic_json(registry_path, registry)
    return next(item for item in registry["items"] if item["model_id"] == model_id)


def predict_images(
    models_dir: Path,
    prediction_dir: Path,
    images: list[tuple[str, bytes]],
    max_pixels: int,
) -> dict[str, Any]:
    if not 1 <= len(images) <= MAX_IDENTIFICATION_IMAGES:
        raise PretrainedInputError(f"Upload between 1 and {MAX_IDENTIFICATION_IMAGES} images")
    registry = list_registered_models(models_dir)
    active_model_id = registry["active_model_id"]
    if active_model_id is None:
        raise FileNotFoundError("Choose a benchmarked model before running AI identification")
    model_path = models_dir / f"{active_model_id}.joblib"
    artifact = joblib.load(model_path)
    torch, timm, create_transform, resolve_config = _load_runtime()
    backbone_id = artifact["backbone_id"]
    encoder, transform, device = _new_encoder(
        backbone_id, torch, timm, create_transform, resolve_config,
    )
    prediction_dir.mkdir(parents=True, exist_ok=True)
    prediction_id = uuid.uuid4().hex
    preview_storage = prediction_dir / "previews"
    preview_storage.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=prediction_dir, prefix=".prediction-previews-") as temporary_dir:
        temporary_preview_dir = Path(temporary_dir)
        embeddings, metadata = _encode_images(
            images,
            transform,
            encoder,
            device,
            torch,
            max_pixels,
            4 if device.type == "cuda" else 2,
            preview_dir=temporary_preview_dir,
        )
        estimator = artifact["estimator"]
        probabilities = estimator.predict_proba(embeddings)
        class_labels = list(artifact["class_labels"])
        references = np.asarray(artifact["reference_embeddings"], dtype=np.float32)
        reference_norms = np.linalg.norm(references, axis=1)
        normalized_references = references / np.maximum(reference_norms[:, None], 1e-12)
        normalized_queries = embeddings / np.maximum(np.linalg.norm(embeddings, axis=1, keepdims=True), 1e-12)
        similarities = normalized_queries @ normalized_references.T
        items = []
        for index, image_info in enumerate(metadata):
            class_probabilities = {
                label: float(probabilities[index, class_labels.index(label)])
                for label in class_labels
            }
            predicted_label = max(class_probabilities, key=class_probabilities.get)
            nearest = []
            seen_specimens: set[str] = set()
            for reference_index in np.argsort(similarities[index])[::-1]:
                specimen_id = artifact["reference_specimen_ids"][int(reference_index)]
                if specimen_id in seen_specimens:
                    continue
                seen_specimens.add(specimen_id)
                nearest.append({
                    "specimen_id": specimen_id,
                    "label": artifact["reference_labels"][int(reference_index)],
                    "image_path": artifact["reference_paths"][int(reference_index)],
                    "cosine_similarity": float(similarities[index, reference_index]),
                })
                if len(nearest) == 3:
                    break
            items.append({
                **image_info,
                "predicted_label": predicted_label,
                "confidence": class_probabilities[predicted_label],
                "class_probabilities": class_probabilities,
                "nearest_specimens": nearest,
            })
        result: dict[str, Any] = {
            "prediction_id": prediction_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "model_id": active_model_id,
            "backbone_id": backbone_id,
            "backbone_name": BACKBONES[backbone_id]["display_name"],
            "items": items,
            "scientific_note": (
                "Confidence is the logistic-regression class probability and is not calibrated. "
                "Nearest specimens are similarity references, not causal explanations or taxonomic proof."
            ),
        }
        for index in range(len(items)):
            os.replace(
                temporary_preview_dir / f"{index}.jpg",
                preview_storage / f"{prediction_id}-{index}.jpg",
            )
        _atomic_json(prediction_dir / "history" / f"{prediction_id}.json", result)
        _atomic_json(prediction_dir / "latest.json", result)
    return result


def latest_prediction(prediction_dir: Path) -> dict[str, Any] | None:
    latest_path = prediction_dir / "latest.json"
    if not latest_path.is_file():
        return None
    return json.loads(latest_path.read_text(encoding="utf-8"))


def _saved_predictions(prediction_dir: Path) -> list[dict[str, Any]]:
    history_dir = prediction_dir / "history"
    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in history_dir.glob("*.json")
    ] if history_dir.is_dir() else []
    latest = latest_prediction(prediction_dir)
    if latest is not None and all(
        item["prediction_id"] != latest["prediction_id"] for item in records
    ):
        records.append(latest)
    return sorted(records, key=lambda item: item["generated_at"], reverse=True)


def list_prediction_history(prediction_dir: Path) -> dict[str, Any]:
    records = _saved_predictions(prediction_dir)
    return {
        "items": [
            {
                "prediction_id": item["prediction_id"],
                "generated_at": item["generated_at"],
                "backbone_name": item["backbone_name"],
                "image_count": len(item["items"]),
                "predicted_labels": sorted({
                    image["predicted_label"] for image in item["items"]
                }),
            }
            for item in records
        ],
        "total": len(records),
    }


def get_saved_prediction(prediction_dir: Path, prediction_id: str) -> dict[str, Any] | None:
    if not re.fullmatch(r"[a-f0-9]{32}", prediction_id):
        return None
    path = prediction_dir / "history" / f"{prediction_id}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    latest = latest_prediction(prediction_dir)
    if latest is not None and latest["prediction_id"] == prediction_id:
        return latest
    return None


def prediction_history_csv(prediction_dir: Path) -> str:
    output = io.StringIO(newline="")
    columns = (
        "prediction_id",
        "generated_at",
        "model_id",
        "backbone_name",
        "filename",
        "sha256",
        "width",
        "height",
        "format",
        "predicted_label",
        "confidence",
        "class_probabilities",
        "nearest_specimens",
    )
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for prediction in _saved_predictions(prediction_dir):
        for item in prediction["items"]:
            writer.writerow({
                "prediction_id": prediction["prediction_id"],
                "generated_at": prediction["generated_at"],
                "model_id": prediction["model_id"],
                "backbone_name": prediction["backbone_name"],
                "filename": item["filename"],
                "sha256": item["sha256"],
                "width": item["width"],
                "height": item["height"],
                "format": item["format"],
                "predicted_label": item["predicted_label"],
                "confidence": item["confidence"],
                "class_probabilities": json.dumps(item["class_probabilities"], ensure_ascii=False),
                "nearest_specimens": json.dumps(item["nearest_specimens"], ensure_ascii=False),
            })
    return "\ufeff" + output.getvalue()


def list_benchmarks(experiments_dir: Path) -> dict[str, Any]:
    if not experiments_dir.is_dir():
        return {"items": [], "total": 0}
    items = []
    for path in sorted(experiments_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        report = json.loads(path.read_text(encoding="utf-8"))
        items.append({
            "experiment_id": report["experiment_id"],
            "created_at": report["created_at"],
            "modality_filter": report["modality_filter"],
            "image_count": report["image_count"],
            "specimen_count": report["specimen_count"],
            "models": list(report["models"]),
        })
    return {"items": items, "total": len(items)}
