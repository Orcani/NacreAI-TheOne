import csv
import json
import time
from io import BytesIO
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from nacreai import api
from nacreai.api import app
from nacreai.audit import run_audit
from nacreai.imaging import extract_features
from nacreai.jobs import JobManager

client = TestClient(app)


def png_bytes() -> bytes:
    image = Image.fromarray(np.full((32, 48, 3), (120, 150, 180), dtype=np.uint8))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_health_and_empty_scientific_state(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api.settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(api, "VISION_MODELS_DIR", tmp_path / "models")
    monkeypatch.setattr(api, "VISION_INFERENCE_RUNS_DIR", tmp_path / "inference_resources")
    assert client.get("/api/health").json()["status"] == "ok"
    summary = client.get("/api/dataset/summary").json()
    assert summary["image_count"] == 0
    assert client.get("/api/models").json()["total"] == 0
    environmental = client.get("/api/environmental/summary").json()
    assert environmental["measurements_available"] is False
    assert environmental["latest_inference_benchmark"] is None


def test_inference_resource_api_requires_an_active_benchmark_model(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api, "VISION_MODELS_DIR", tmp_path / "models")

    response = client.post("/api/environmental/inference-benchmark/run")

    assert response.status_code == 409
    assert response.json()["detail"] == "Select a model from a completed benchmark first"
    assert client.get("/api/environmental/inference-benchmark/jobs/not-a-job").status_code == 404


def test_image_analysis_returns_descriptive_features_without_classification() -> None:
    response = client.post("/api/images/analyze", files={"file": ("sample.png", png_bytes(), "image/png")})
    assert response.status_code == 200
    result = response.json()
    assert result["metadata"]["width"] == 48
    assert len(result["features"]["color"]["rgb_histogram"]) == 3
    assert "no biological identification" in result["interpretation"]


def test_image_analysis_rejects_non_image_payload() -> None:
    response = client.post("/api/images/analyze", files={"file": ("sample.png", b"not an image", "image/png")})
    assert response.status_code == 415


def test_upload_metadata_and_features_are_local_and_retrievable(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api.settings, "data_dir", tmp_path)
    response = client.post("/api/images/upload", files={"file": ("sample.png", png_bytes(), "image/png")})
    assert response.status_code == 201
    image_id = response.json()["image_id"]
    assert client.get(f"/api/images/{image_id}/metadata").status_code == 200
    features = client.get(f"/api/images/{image_id}/features")
    assert features.status_code == 200
    assert features.json()["metadata"]["width"] == 48
    assert client.get("/api/images/not-a-generated-id/metadata").status_code == 400


def test_dataset_gallery_search_pagination_and_image_features(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api.settings, "data_dir", tmp_path / "data")
    raw_dir = api.settings.raw_dir
    raw_dir.mkdir(parents=True)
    Image.new("RGB", (22, 14), color=(100, 130, 170)).save(raw_dir / "sample-a.png")
    Image.new("RGB", (22, 14), color=(120, 110, 150)).save(raw_dir / "sample-b.png")
    (raw_dir / "sample-copy.png").write_bytes((raw_dir / "sample-a.png").read_bytes())
    run_audit(raw_dir, api.settings.reports_dir, api.settings.max_image_pixels)

    response = client.get("/api/dataset/images?limit=1&offset=0")
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 3
    assert len(page["items"]) == 1
    image = page["items"][0]
    search = client.get("/api/dataset/images", params={"q": "sample-b"})
    assert search.json()["total"] == 1
    candidate = search.json()["items"][0]
    assert candidate["near_duplicate_of"] == "sample-a.png"
    assert candidate["near_duplicate_hamming_distance"] == 0
    duplicates = client.get("/api/dataset/images", params={"duplicates_only": True})
    assert duplicates.json()["total"] == 2
    assert any(item["duplicate_of"] == "sample-a.png" for item in duplicates.json()["items"])
    features = client.get(f"/api/dataset/images/{image['image_id']}/features")
    assert features.status_code == 200
    assert features.json()["metadata"]["width"] == 22
    assert client.get(f"/api/dataset/images/{image['image_id']}").status_code == 200


def test_dataset_gallery_serves_browser_compatible_tiff_thumbnail(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api.settings, "data_dir", tmp_path / "data")
    raw_dir = api.settings.raw_dir
    raw_dir.mkdir(parents=True)
    Image.new("RGB", (48, 32), color=(100, 130, 170)).save(raw_dir / "sample.tif")
    run_audit(raw_dir, api.settings.reports_dir, api.settings.max_image_pixels)
    image = client.get("/api/dataset/images?limit=1").json()["items"][0]

    response = client.get(f"/api/dataset/images/{image['image_id']}/thumbnail")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(response.content)) as thumbnail:
        assert thumbnail.format == "JPEG"
        assert thumbnail.size == (48, 32)
    assert (
        api.settings.reports_dir / "thumbnails" / f"{image['image_id']}.jpg"
    ).is_file()

    preview_response = client.get(f"/api/dataset/images/{image['image_id']}/preview")

    assert preview_response.status_code == 200
    assert preview_response.headers["content-type"] == "image/jpeg"
    with Image.open(BytesIO(preview_response.content)) as preview:
        assert preview.format == "JPEG"
        assert preview.size == (48, 32)
    assert (api.settings.reports_dir / "previews" / f"{image['image_id']}.jpg").is_file()


def test_challenge_import_api_matches_csv_and_reports_status(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    annotations_path = tmp_path / "dataset_nacre_train.csv"
    image_root = tmp_path / "dataset_etudiants"
    image_dir = image_root / "micro" / "lot03_ind1"
    image_dir.mkdir(parents=True)
    Image.new("RGB", (8, 6), color=(30, 60, 90)).save(image_dir / "sample.png")
    with annotations_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=("dossier", "lot", "individu", "nom_image", "famille"))
        writer.writeheader()
        writer.writerow({
            "dossier": "micro",
            "lot": 3,
            "individu": 1,
            "nom_image": "sample.png",
            "famille": "Haliotidae",
        })
    monkeypatch.setattr(api.settings, "data_dir", data_dir)
    monkeypatch.setattr(api.settings, "challenge_annotations", annotations_path)
    monkeypatch.setattr(api.settings, "challenge_images", image_root)

    before = client.get("/api/dataset/challenge/status")
    assert before.status_code == 200
    assert before.json()["status"] == "not_imported"
    assert before.json()["annotations_available"] is True
    assert before.json()["image_root_available"] is True

    started = client.post("/api/dataset/challenge/import")
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        job = client.get(f"/api/dataset/challenge/import/{job_id}").json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.02)

    assert job["status"] == "completed", job.get("error")
    imported = client.get("/api/dataset/challenge/status").json()
    assert imported["status"] == "completed"
    assert imported["annotations_available"] is True
    assert imported["matched_row_count"] == 1
    assert (data_dir / "manifests" / "nacre_manifest.csv").is_file()
    assert client.get("/api/dataset/challenge/import/unknown").status_code == 404


def test_challenge_status_detects_default_student_csv_and_image_root(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    student_root = data_dir / "raw" / "DataChallenge_Nacre" / "dataset_etudiants"
    (student_root / "micro").mkdir(parents=True)
    (student_root / "dataset_nacre_train.csv").write_text(
        "dossier,nom_image\nmicro,sample.tif\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(api.settings, "data_dir", data_dir)

    response = client.get("/api/dataset/challenge/status")

    assert response.status_code == 200
    assert response.json()["annotations_available"] is True
    assert response.json()["image_root_available"] is True
    assert "dataset_jury" in response.json()["message"]


def test_feature_values_are_finite() -> None:
    result = extract_features(np.zeros((16, 16, 3), dtype=np.uint8))
    assert np.isfinite(result["frequency"]["low_frequency_power_fraction"])


def test_baseline_endpoint_requires_review_and_uses_student_split(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    manifest_path = data_dir / "manifests" / "nacre_class_manifest_draft.csv"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(
        "image_path,specimen_id,label,modality\nmicro/sample.tif,lot:1|individu:1,Bivalve,micro\n",
        encoding="utf-8",
    )
    student_root = tmp_path / "dataset_etudiants"
    student_root.mkdir()
    jury_root = tmp_path / "dataset_jury"
    jury_root.mkdir()
    monkeypatch.setattr(api.settings, "data_dir", data_dir)
    monkeypatch.setattr(api.settings, "challenge_images", student_root)
    monkeypatch.setattr(api, "job_manager", JobManager())
    monkeypatch.setattr(api, "_active_experiment_job_id", None)
    calls: list[tuple[Path, Path, Path, dict[str, object]]] = []

    def fake_run(manifest, images, output, **options):
        calls.append((manifest, images, output, options))
        return {"experiment_id": "c" * 32}

    monkeypatch.setattr(api, "run_grouped_baselines", fake_run)

    unconfirmed = client.post("/api/experiments/run", json={"family": "fusion", "modality": "micro"})
    assert unconfirmed.status_code == 400

    monkeypatch.setattr(api.settings, "challenge_images", jury_root)
    jury_response = client.post(
        "/api/experiments/run",
        json={"family": "fusion", "modality": "micro", "confirm_reviewed_manifest": True},
    )
    assert jury_response.status_code == 400

    monkeypatch.setattr(api.settings, "challenge_images", student_root)
    started = client.post(
        "/api/experiments/run",
        json={"family": "fusion", "modality": "micro", "confirm_reviewed_manifest": True},
    )
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        job = client.get(f"/api/experiments/jobs/{job_id}").json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.02)

    assert job["status"] == "completed", job.get("error")
    assert job["result"]["experiment_id"] == "c" * 32
    assert calls == [(
        manifest_path,
        student_root,
        Path("artifacts/experiments"),
        {"family": "fusion", "modality": "micro", "max_pixels": api.settings.max_image_pixels},
    )]
    assert client.get("/api/experiments/jobs/invalid").status_code == 404


def test_pretrained_endpoint_requires_review_and_uses_student_split(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    manifest_path = data_dir / "manifests" / "nacre_class_manifest_draft.csv"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(
        "image_path,specimen_id,label,modality\nmicro/sample.tif,lot:1|individu:1,Bivalve,micro\n",
        encoding="utf-8",
    )
    student_root = tmp_path / "dataset_etudiants"
    student_root.mkdir()
    jury_root = tmp_path / "dataset_jury"
    jury_root.mkdir()
    monkeypatch.setattr(api.settings, "data_dir", data_dir)
    monkeypatch.setattr(api.settings, "challenge_images", student_root)
    monkeypatch.setattr(api, "job_manager", JobManager())
    monkeypatch.setattr(api, "_active_vision_job_id", None)
    calls: list[tuple[Path, Path, Path, Path, dict[str, object]]] = []

    def fake_run(manifest, images, experiments, models, **options):
        calls.append((manifest, images, experiments, models, options))
        return {"experiment_id": "d" * 32}

    monkeypatch.setattr(api, "run_pretrained_benchmark", fake_run)
    unconfirmed = client.post("/api/vision/benchmark/run", json={"modality": "micro"})
    assert unconfirmed.status_code == 400

    monkeypatch.setattr(api.settings, "challenge_images", jury_root)
    jury_response = client.post(
        "/api/vision/benchmark/run",
        json={"modality": "micro", "confirm_reviewed_manifest": True},
    )
    assert jury_response.status_code == 400

    monkeypatch.setattr(api.settings, "challenge_images", student_root)
    started = client.post(
        "/api/vision/benchmark/run",
        json={
            "modality": "micro",
            "backbones": ["dinov2_vit_b14"],
            "confirm_reviewed_manifest": True,
        },
    )
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        job = client.get(f"/api/vision/benchmark/jobs/{job_id}").json()
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.02)

    assert job["status"] == "completed", job.get("error")
    assert job["result"]["experiment_id"] == "d" * 32
    assert calls == [(
        manifest_path,
        student_root,
        api.VISION_EXPERIMENTS_DIR,
        api.VISION_MODELS_DIR,
        {
            "modality": "micro",
            "backbones": ["dinov2_vit_b14"],
            "max_pixels": api.settings.max_image_pixels,
        },
    )]
    assert client.get("/api/vision/benchmark/jobs/invalid").status_code == 404


def test_identification_requires_an_activated_model(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(api, "VISION_MODELS_DIR", tmp_path / "models")
    response = client.post(
        "/api/identification/predict",
        files={"files": ("sample.png", png_bytes(), "image/png")},
    )
    assert response.status_code == 409
    assert "Choose a benchmarked model" in response.json()["detail"]


def test_identification_accepts_images_above_general_upload_limit(monkeypatch) -> None:
    payload = b"x" * (api.settings.upload_max_bytes + 1)
    monkeypatch.setattr(
        api,
        "predict_images",
        lambda _models_dir, _prediction_dir, images, _max_pixels: {"received_bytes": len(images[0][1])},
    )

    response = client.post(
        "/api/identification/predict",
        files={"files": ("large.tif", payload, "image/tiff")},
    )

    assert response.status_code == 200
    assert response.json()["received_bytes"] == len(payload)


def test_identification_caps_combined_upload_size(monkeypatch) -> None:
    monkeypatch.setattr(api.settings, "identification_max_bytes", 1024 * 1024)
    payload = b"x" * (600 * 1024)

    response = client.post(
        "/api/identification/predict",
        files=[
            ("files", ("first.tif", payload, "image/tiff")),
            ("files", ("second.tif", payload, "image/tiff")),
        ],
    )

    assert response.status_code == 413
    assert response.json()["detail"] == "Combined image uploads exceed the 1 MiB identification limit"


def test_latest_explainability_image_serves_only_current_prediction_preview(tmp_path, monkeypatch) -> None:
    prediction_id = "e" * 32
    prediction_dir = tmp_path / "predictions"
    preview_dir = prediction_dir / "previews"
    preview_dir.mkdir(parents=True)
    Image.new("RGB", (12, 8), color=(100, 140, 180)).save(preview_dir / f"{prediction_id}-0.jpg")
    monkeypatch.setattr(api, "VISION_PREDICTIONS_DIR", prediction_dir)
    monkeypatch.setattr(
        api,
        "latest_prediction",
        lambda _prediction_dir: {"prediction_id": prediction_id, "items": [{}]},
    )

    response = client.get(f"/api/explainability/latest/images/{prediction_id}/0")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/explainability/latest/images/{prediction_id}/1").status_code == 404
    assert client.get(f"/api/explainability/latest/images/{'f' * 32}/0").status_code == 404


def test_identification_history_serves_saved_results_previews_and_csv(tmp_path, monkeypatch) -> None:
    prediction_dir = tmp_path / "predictions"
    history_dir = prediction_dir / "history"
    preview_dir = prediction_dir / "previews"
    history_dir.mkdir(parents=True)
    preview_dir.mkdir()
    prediction_ids = ["a" * 32, "b" * 32]
    for index, prediction_id in enumerate(prediction_ids):
        prediction = {
            "prediction_id": prediction_id,
            "generated_at": f"2026-01-0{index + 1}T00:00:00+00:00",
            "model_id": "model-1",
            "backbone_name": "ConvNeXt-Tiny",
            "items": [{
                "filename": f"shell-{index}.png",
                "sha256": "c" * 64,
                "width": 48,
                "height": 32,
                "format": "PNG",
                "predicted_label": "Bivalve",
                "confidence": 0.8,
                "class_probabilities": {"Bivalve": 0.8, "Gasteropode": 0.2},
                "nearest_specimens": [],
            }],
        }
        (history_dir / f"{prediction_id}.json").write_text(json.dumps(prediction), encoding="utf-8")
        Image.new("RGB", (12, 8), color=(100, 140, 180)).save(preview_dir / f"{prediction_id}-0.jpg")
    monkeypatch.setattr(api, "VISION_PREDICTIONS_DIR", prediction_dir)

    history = client.get("/api/identification/history")
    assert history.status_code == 200
    assert [item["prediction_id"] for item in history.json()["items"]] == prediction_ids[::-1]
    assert history.json()["items"][0]["predicted_labels"] == ["Bivalve"]

    saved = client.get(f"/api/identification/history/{prediction_ids[0]}")
    assert saved.status_code == 200
    assert saved.json()["items"][0]["filename"] == "shell-0.png"
    preview = client.get(f"/api/identification/history/{prediction_ids[0]}/images/0")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/jpeg"
    assert client.get("/api/identification/history/not-a-valid-id").status_code == 404

    exported = client.get("/api/identification/history.csv")
    assert exported.status_code == 200
    assert "attachment;" in exported.headers["content-disposition"]
    assert "shell-0.png" in exported.text
    assert "shell-1.png" in exported.text

