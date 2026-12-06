import csv
import json

import numpy as np
import pytest
from PIL import Image

from nacreai import pretrained


def test_history_keeps_latest_result_created_before_history_support(tmp_path) -> None:
    prediction_dir = tmp_path / "predictions"
    prediction_dir.mkdir()
    latest = {
        "prediction_id": "a" * 32,
        "generated_at": "2026-01-01T00:00:00+00:00",
        "model_id": "model-1",
        "backbone_name": "ConvNeXt-Tiny",
        "items": [{
            "filename": "legacy.png",
            "predicted_label": "Bivalve",
            "confidence": 0.8,
            "class_probabilities": {"Bivalve": 0.8},
            "nearest_specimens": [],
        }],
    }
    (prediction_dir / "latest.json").write_text(json.dumps(latest), encoding="utf-8")

    history = pretrained.list_prediction_history(prediction_dir)

    assert history["total"] == 1
    assert history["items"][0]["prediction_id"] == latest["prediction_id"]
    assert pretrained.get_saved_prediction(prediction_dir, latest["prediction_id"]) == latest


def test_pretrained_benchmark_saves_activatable_model_and_predicts(tmp_path, monkeypatch) -> None:
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    def transform(image):
        resized = image.resize((8, 8))
        pixels = np.asarray(resized, dtype=np.float32) / 255
        return torch.from_numpy(pixels.transpose(2, 0, 1))

    class FakeTimm:
        __version__ = "test"

        @staticmethod
        def create_model(_name, *, pretrained, num_classes):
            assert pretrained is True
            assert num_classes == 0
            return torch.nn.AdaptiveAvgPool2d((1, 1))

    class FakeResourceMonitor:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def sample(self):
            return None

        def result(self, _torch, _device):
            return {
                "duration_seconds": 0.5,
                "peak_process_memory_bytes": 1000,
                "peak_gpu_memory_bytes": None,
                "gpu_energy_wh": None,
                "gpu_energy_measurement": "unavailable",
                "gpu_energy_unavailable_reason": "test fixture",
            }

    monkeypatch.setattr(pretrained, "_load_runtime", lambda: (
        torch,
        FakeTimm,
        lambda **_kwargs: transform,
        lambda _model: {},
    ))
    monkeypatch.setattr(pretrained, "_ResourceMonitor", FakeResourceMonitor)

    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "manifest.csv"
    rows = []
    for label, base_color in (("Bivalve", (210, 40, 40)), ("Gasteropode", (30, 50, 210))):
        for specimen_index in range(5):
            relative = f"{label}-{specimen_index}.png"
            color = (
                base_color[0] + specimen_index,
                base_color[1],
                base_color[2] - specimen_index,
            )
            Image.new("RGB", (16, 16), color=color).save(image_root / relative)
            rows.append({
                "image_path": relative,
                "specimen_id": f"{label}-{specimen_index}",
                "label": label,
                "modality": "micro",
            })
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label", "modality"))
        writer.writeheader()
        writer.writerows(rows)

    models_dir = tmp_path / "artifacts" / "models"
    report = pretrained.run_pretrained_benchmark(
        manifest_path,
        image_root,
        tmp_path / "artifacts" / "benchmarks",
        models_dir,
        modality="micro",
        seed=42,
    )

    assert set(report["models"]) == set(pretrained.BACKBONES)
    assert report["split"]["specimen_overlap_count"] == 0
    assert all(
        fold["specimen_overlap_count"] == 0
        for model in report["models"].values()
        for fold in model["cross_validation"]["folds"]
    )
    registered = pretrained.list_registered_models(models_dir)
    assert registered["total"] == 3
    selected = registered["items"][0]
    active = pretrained.activate_registered_model(models_dir, selected["model_id"])
    assert active["model_id"] == selected["model_id"]

    inference_report = pretrained.run_inference_resource_benchmark(
        manifest_path,
        image_root,
        tmp_path / "artifacts" / "benchmarks",
        models_dir,
        tmp_path / "artifacts" / "inference_resources",
    )
    assert inference_report["sample_count"] == 10
    assert inference_report["specimen_count"] == 10
    assert inference_report["repetitions"] == pretrained.INFERENCE_RESOURCE_REPEATS
    assert len({model["model_id"] for model in inference_report["models"]}) == 3
    assert all(len(model["repetitions"]) == 3 for model in inference_report["models"])
    assert all(model["median_gpu_energy_wh_per_image"] is None for model in inference_report["models"])
    assert all(len(model["ms_per_image_range"]) == 2 for model in inference_report["models"])
    assert pretrained.latest_inference_resource_benchmark(
        tmp_path / "artifacts" / "inference_resources"
    ) == inference_report

    manifest_path.write_text(manifest_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(pretrained.PretrainedInputError, match="manifest changed"):
        pretrained.run_inference_resource_benchmark(
            manifest_path,
            image_root,
            tmp_path / "artifacts" / "benchmarks",
            models_dir,
            tmp_path / "artifacts" / "inference_resources",
        )

    prediction_dir = tmp_path / "artifacts" / "predictions"
    prediction = pretrained.predict_images(
        models_dir,
        prediction_dir,
        [("query.png", (image_root / "Bivalve-0.png").read_bytes())],
        max_pixels=50_000_000,
    )
    assert prediction["items"][0]["predicted_label"] in {"Bivalve", "Gasteropode"}
    assert len(prediction["items"][0]["nearest_specimens"]) == 3
    preview_path = prediction_dir / "previews" / f"{prediction['prediction_id']}-0.jpg"
    assert preview_path.is_file()
    with Image.open(preview_path) as preview:
        assert preview.format == "JPEG"
        assert max(preview.size) <= 720
    assert pretrained.latest_prediction(prediction_dir) == prediction
    assert pretrained.list_prediction_history(prediction_dir)["total"] == 1
    assert pretrained.get_saved_prediction(prediction_dir, prediction["prediction_id"]) == prediction

    next_prediction = pretrained.predict_images(
        models_dir,
        prediction_dir,
        [("query.png", (image_root / "Bivalve-0.png").read_bytes())],
        max_pixels=50_000_000,
    )
    saved_previews = list((prediction_dir / "previews").glob("*.jpg"))
    assert {path.name for path in saved_previews} == {
        f"{prediction['prediction_id']}-0.jpg",
        f"{next_prediction['prediction_id']}-0.jpg",
    }
    history = pretrained.list_prediction_history(prediction_dir)
    assert history["total"] == 2
    assert history["items"][0]["prediction_id"] == next_prediction["prediction_id"]
    csv_export = pretrained.prediction_history_csv(prediction_dir)
    assert "filename" in csv_export
    assert csv_export.count("query.png") == 2
