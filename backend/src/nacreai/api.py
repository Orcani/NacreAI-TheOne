import json
import os
import platform
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import psutil
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from .audit import run_audit
from .config import get_settings
from .data.challenge_import import import_challenge_dataset
from .imaging import ImageValidationError, decode_image, extract_features, image_metadata
from .jobs import job_manager

settings = get_settings()
app = FastAPI(title="NacreAI API", version="0.1.0", description="Local-first scientific image analysis API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "nacreai-api"}


@app.get("/api/system/info")
def system_info() -> dict[str, object]:
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "memory_total_bytes": psutil.virtual_memory().total,
        "dataset_available": settings.raw_dir.exists() and any(settings.raw_dir.rglob("*")),
        "gpu_required": False,
    }


@app.get("/api/dataset/summary")
def dataset_summary() -> dict[str, object]:
    summary_path = settings.reports_dir / "audit_summary.json"
    if summary_path.is_file():
        return json.loads(summary_path.read_text(encoding="utf-8"))
    return {
        "image_count": 0,
        "specimen_count": 0,
        "class_count": 0,
        "annotations_status": "not_available",
        "dataset_available": False,
        "message": "No audited dataset is available. Add authorized files under data/raw and run an audit.",
    }


@app.get("/api/dataset/specimens")
def dataset_specimens() -> dict[str, object]:
    return {"items": [], "total": 0, "message": "Specimen annotations are not configured."}


@app.get("/api/dataset/challenge/status")
def challenge_import_status() -> dict[str, object]:
    report_path = settings.reports_dir / "nacre_import_report.json"
    if report_path.is_file():
        return json.loads(report_path.read_text(encoding="utf-8"))
    workbook_available = settings.challenge_workbook_path.is_file()
    images_available = settings.challenge_images_path.is_dir()
    return {
        "status": "not_imported",
        "workbook_available": workbook_available,
        "image_root_available": images_available,
        "message": (
            "Place Dataset_nacre.xlsx and the extracted Images folder under "
            "data/raw/challenge-2026, or configure NACREAI_CHALLENGE_WORKBOOK and "
            "NACREAI_CHALLENGE_IMAGES."
        ),
    }


@app.post("/api/dataset/challenge/import", status_code=202)
def start_challenge_import() -> dict[str, object]:
    if not settings.challenge_workbook_path.is_file():
        raise HTTPException(status_code=404, detail="Challenge workbook not found at the configured path")
    if not settings.challenge_images_path.is_dir():
        raise HTTPException(status_code=404, detail="Challenge Images directory not found at the configured path")
    job = job_manager.submit(
        "challenge workbook import",
        lambda: import_challenge_dataset(
            settings.challenge_workbook_path,
            settings.challenge_images_path,
            settings.data_dir / "manifests" / "nacre_manifest.csv",
            settings.reports_dir / "nacre_import_report.json",
        ),
    )
    return job_manager.get(job.job_id) or {}


@app.get("/api/dataset/challenge/import/{job_id}")
def challenge_import_job(job_id: str) -> dict[str, object]:
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Challenge import job not found")
    return job


@app.get("/api/dataset/images")
def dataset_images(
    q: str = Query(default="", max_length=200),
    duplicates_only: bool = False,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=24, ge=1, le=100),
) -> dict[str, object]:
    manifest_path = settings.reports_dir / "dataset_manifest.csv"
    if not manifest_path.is_file():
        return {"items": [], "total": 0, "offset": offset, "limit": limit}
    import csv

    with manifest_path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    query = q.strip().casefold()
    if query:
        rows = [
            row for row in rows
            if query in row["relative_path"].casefold() or query in row["image_id"].casefold()
        ]
    if duplicates_only:
        rows = [row for row in rows if row.get("duplicate_of") or row.get("near_duplicate_of")]
    total = len(rows)
    items = [
        {
            "image_id": row["image_id"],
            "relative_path": row["relative_path"],
            "format": row["format"],
            "width": int(row["width"]),
            "height": int(row["height"]),
            "size_bytes": int(row["size_bytes"]),
            "duplicate_of": row.get("duplicate_of") or None,
            "near_duplicate_of": row.get("near_duplicate_of") or None,
            "near_duplicate_hamming_distance": (
                int(row["near_duplicate_hamming_distance"])
                if row.get("near_duplicate_hamming_distance")
                else None
            ),
        }
        for row in rows[offset:offset + limit]
    ]
    return {"items": items, "total": total, "offset": offset, "limit": limit}


@app.get("/api/dataset/distribution")
def dataset_distribution() -> dict[str, object]:
    path = settings.reports_dir / "class_distribution.csv"
    items: list[dict[str, object]] = []
    if path.is_file():
        import csv

        with path.open(newline="", encoding="utf-8") as file:
            items = list(csv.DictReader(file))
    return {"items": items, "available": bool(items)}


@app.post("/api/audit/run", status_code=202)
def start_audit() -> dict[str, object]:
    job = job_manager.submit(
        "dataset audit",
        lambda: run_audit(settings.raw_dir, settings.reports_dir, settings.max_image_pixels),
    )
    return job_manager.get(job.job_id) or {}


@app.get("/api/audit/status/{job_id}")
def audit_status(job_id: str) -> dict[str, object]:
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Audit job not found")
    return job


@app.get("/api/audit/report")
def audit_report() -> dict[str, object]:
    path = settings.reports_dir / "audit_summary.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No audit report is available")
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_dataset_image(image_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{16}", image_id):
        raise HTTPException(status_code=400, detail="Invalid image identifier")
    manifest_path = settings.reports_dir / "dataset_manifest.csv"
    if not manifest_path.is_file():
        raise HTTPException(status_code=404, detail="No audited dataset manifest is available")
    import csv

    with manifest_path.open(newline="", encoding="utf-8") as file:
        row = next((item for item in csv.DictReader(file) if item["image_id"] == image_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail="Dataset image not found")
    raw_root = settings.raw_dir.resolve()
    image_path = (raw_root / row["relative_path"]).resolve()
    if not image_path.is_relative_to(raw_root) or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Dataset image is not available")
    return image_path


@app.get("/api/dataset/images/{image_id}")
def get_dataset_image(image_id: str) -> FileResponse:
    return FileResponse(_resolve_dataset_image(image_id))


@app.get("/api/dataset/images/{image_id}/features")
def get_dataset_image_features(image_id: str) -> dict[str, object]:
    path = _resolve_dataset_image(image_id)
    try:
        decoded = decode_image(path, max_pixels=settings.max_image_pixels)
    except ImageValidationError as exc:
        raise HTTPException(status_code=422, detail="Dataset image can no longer be decoded") from exc
    return {
        "metadata": image_metadata(decoded),
        "features": extract_features(decoded.rgb),
        "interpretation": "Descriptive image measurements only; no biological identification is available without authorized labeled data.",
    }


@app.post("/api/images/upload", status_code=201)
async def upload_image(file: Annotated[UploadFile, File()]) -> dict[str, object]:
    raw = await file.read(settings.upload_max_bytes + 1)
    if len(raw) > settings.upload_max_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the upload size limit")
    try:
        decoded = decode_image(raw, max_pixels=settings.max_image_pixels)
    except ImageValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    image_id = uuid.uuid4().hex
    extension = {"JPEG": ".jpg", "PNG": ".png", "TIFF": ".tiff", "WEBP": ".webp", "BMP": ".bmp"}[
        decoded.image_format
    ]
    destination = settings.processed_dir / f"{image_id}{extension}"
    destination.write_bytes(raw)
    metadata = {**image_metadata(decoded), "image_id": image_id, "filename": Path(file.filename or "image").name}
    (settings.processed_dir / f"{image_id}.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


@app.post("/api/images/analyze")
async def analyze_image(file: Annotated[UploadFile, File()]) -> dict[str, object]:
    raw = await file.read(settings.upload_max_bytes + 1)
    if len(raw) > settings.upload_max_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the upload size limit")
    try:
        decoded = decode_image(raw, max_pixels=settings.max_image_pixels)
    except ImageValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    return {
        "metadata": image_metadata(decoded),
        "features": extract_features(decoded.rgb),
        "interpretation": "Descriptive image measurements only; no biological identification is available without authorized labeled data.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/images/{image_id}/metadata")
def uploaded_image_metadata(image_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", image_id):
        raise HTTPException(status_code=400, detail="Invalid image identifier")
    path = settings.processed_dir / f"{image_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Uploaded image not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/images/{image_id}/features")
def uploaded_image_features(image_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", image_id):
        raise HTTPException(status_code=400, detail="Invalid image identifier")
    for extension in (".jpg", ".png", ".tiff", ".webp", ".bmp"):
        path = settings.processed_dir / f"{image_id}{extension}"
        if path.is_file():
            try:
                decoded = decode_image(path, max_pixels=settings.max_image_pixels)
            except ImageValidationError as exc:
                raise HTTPException(status_code=422, detail="Stored image can no longer be decoded") from exc
            return {"metadata": image_metadata(decoded), "features": extract_features(decoded.rgb)}
    raise HTTPException(status_code=404, detail="Uploaded image not found")


@app.get("/api/models")
def models() -> dict[str, object]:
    return {"items": [], "total": 0, "message": "No trained models are available."}


@app.get("/api/experiments")
def experiments() -> dict[str, object]:
    directory = Path("artifacts/experiments")
    if not directory.is_dir():
        return {"items": [], "total": 0}
    items = []
    for path in sorted(directory.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        items.append({
            "experiment_id": record["experiment_id"],
            "created_at": record["created_at"],
            "feature_family": record["feature_family"],
            "modality_filter": record.get("modality_filter", "all"),
            "image_count": record["image_count"],
            "specimen_count": record["specimen_count"],
            "models": list(record["models"]),
        })
    return {"items": items, "total": len(items)}


@app.get("/api/experiments/{experiment_id}")
def experiment(experiment_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", experiment_id):
        raise HTTPException(status_code=400, detail="Invalid experiment identifier")
    path = Path("artifacts/experiments") / f"{experiment_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Experiment not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/environmental/summary")
def environmental_summary() -> dict[str, object]:
    return {
        "measurements_available": False,
        "message": "No energy measurements have been collected.",
        "metrics": {},
    }


@app.get("/api/reports")
def reports() -> dict[str, object]:
    if not settings.reports_dir.exists():
        return {"items": []}
    return {"items": [path.name for path in sorted(settings.reports_dir.iterdir()) if path.is_file()]}



