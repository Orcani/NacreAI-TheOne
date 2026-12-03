from io import BytesIO
import time

import numpy as np
from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image

from nacreai import api
from nacreai.api import app
from nacreai.audit import run_audit
from nacreai.imaging import extract_features

client = TestClient(app)


def png_bytes() -> bytes:
    image = Image.fromarray(np.full((32, 48, 3), (120, 150, 180), dtype=np.uint8))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_health_and_empty_scientific_state() -> None:
    assert client.get("/api/health").json()["status"] == "ok"
    summary = client.get("/api/dataset/summary").json()
    assert summary["image_count"] == 0
    assert client.get("/api/models").json()["total"] == 0
    assert client.get("/api/environmental/summary").json()["measurements_available"] is False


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


def test_challenge_import_api_matches_workbook_and_reports_status(tmp_path, monkeypatch) -> None:
    data_dir = tmp_path / "data"
    workbook_path = tmp_path / "Dataset_nacre.xlsx"
    image_root = tmp_path / "Images"
    image_dir = image_root / "micro" / "lot03_ind1"
    image_dir.mkdir(parents=True)
    Image.new("RGB", (8, 6), color=(30, 60, 90)).save(image_dir / "sample.png")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Images"
    sheet.append(["dossier", "lot", "individu", "nom_image", "famille"])
    sheet.append(["micro", 3, 1, "sample.png", "Haliotidae"])
    workbook.save(workbook_path)
    monkeypatch.setattr(api.settings, "data_dir", data_dir)
    monkeypatch.setattr(api.settings, "challenge_workbook", workbook_path)
    monkeypatch.setattr(api.settings, "challenge_images", image_root)

    before = client.get("/api/dataset/challenge/status")
    assert before.status_code == 200
    assert before.json()["status"] == "not_imported"
    assert before.json()["workbook_available"] is True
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
    assert imported["matched_row_count"] == 1
    assert (data_dir / "manifests" / "nacre_manifest.csv").is_file()
    assert client.get("/api/dataset/challenge/import/unknown").status_code == 404


def test_feature_values_are_finite() -> None:
    result = extract_features(np.zeros((16, 16, 3), dtype=np.uint8))
    assert np.isfinite(result["frequency"]["low_frequency_power_fraction"])

