import json
import os
import platform
import re
import uuid
import warnings
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import psutil
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool

from .audit import run_audit
from .baselines import run_grouped_baselines
from .config import get_settings
from .data.challenge_import import import_challenge_dataset
from .imaging import (
    ImageValidationError,
    SUPPORTED_FORMATS,
    decode_image,
    extract_features,
    image_metadata,
)
from .jobs import job_manager
from .pretrained import (
    MAX_IDENTIFICATION_IMAGES,
    PretrainedInputError,
    VisionRuntimeError,
    activate_registered_model,
    get_saved_prediction,
    latest_prediction,
    latest_inference_resource_benchmark,
    list_benchmarks,
    list_prediction_history,
    list_registered_models,
    prediction_history_csv,
    predict_images,
    run_inference_resource_benchmark,
    run_pretrained_benchmark,
)

settings = get_settings()
_thumbnail_generation_lock = Lock()
_experiment_submission_lock = Lock()
_vision_submission_lock = Lock()
_vision_operation_lock = Lock()
_active_experiment_job_id: str | None = None
_active_vision_job_id: str | None = None
VISION_EXPERIMENTS_DIR = Path("artifacts/pretrained_experiments")
VISION_INFERENCE_RUNS_DIR = VISION_EXPERIMENTS_DIR / "inference_resources"
VISION_MODELS_DIR = Path("artifacts/models")
VISION_PREDICTIONS_DIR = Path("artifacts/predictions")
app = FastAPI(title="NacreAI API", version="0.1.0", description="Local-first scientific image analysis API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.allowed_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class BaselineRunRequest(BaseModel):
    family: Literal["color", "texture", "frequency", "fusion", "micro_patch"] = "fusion"
    modality: Literal["all", "micro", "macro"] = "micro"
    confirm_reviewed_manifest: bool = False


class PretrainedRunRequest(BaseModel):
    modality: Literal["all", "micro", "macro"] = "micro"
    backbones: list[Literal["dinov2_vit_b14", "convnext_tiny", "efficientnetv2_s"]] = Field(
        default_factory=lambda: ["dinov2_vit_b14", "convnext_tiny", "efficientnetv2_s"],
        min_length=1,
    )
    confirm_reviewed_manifest: bool = False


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
    annotations_available = settings.challenge_annotations_path.is_file()
    images_available = settings.challenge_images_path.is_dir()
    return {
        "status": "not_imported",
        "annotations_available": annotations_available,
        "image_root_available": images_available,
        "message": (
            "Expected student data: data/raw/DataChallenge_Nacre/dataset_etudiants/"
            "dataset_nacre_train.csv and its micro/macro image folders. "
            "The separate dataset_jury test set is not used for training. "
            "Override paths with NACREAI_CHALLENGE_ANNOTATIONS and NACREAI_CHALLENGE_IMAGES."
        ),
    }


@app.post("/api/dataset/challenge/import", status_code=202)
def start_challenge_import() -> dict[str, object]:
    if not settings.challenge_annotations_path.is_file():
        raise HTTPException(status_code=404, detail="Challenge annotation file not found at the configured path")
    if not settings.challenge_images_path.is_dir():
        raise HTTPException(status_code=404, detail="Challenge student image directory not found at the configured path")
    job = job_manager.submit(
        "challenge annotation import",
        lambda: import_challenge_dataset(
            settings.challenge_annotations_path,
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
        lambda: run_audit(settings.audit_images_path, settings.reports_dir, settings.max_image_pixels),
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
    raw_root = settings.audit_images_path.resolve()
    image_path = (raw_root / row["relative_path"]).resolve()
    if not image_path.is_relative_to(raw_root) or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Dataset image is not available")
    return image_path


@app.get("/api/dataset/images/{image_id}")
def get_dataset_image(image_id: str) -> FileResponse:
    return FileResponse(_resolve_dataset_image(image_id))


def _cached_dataset_preview(
    image_id: str,
    cache_directory: str,
    max_size: tuple[int, int],
) -> FileResponse:
    image_path = _resolve_dataset_image(image_id)
    preview_path = settings.reports_dir / cache_directory / f"{image_id}.jpg"
    if not preview_path.is_file():
        with _thumbnail_generation_lock:
            if not preview_path.is_file():
                try:
                    with warnings.catch_warnings():
                        warnings.filterwarnings(
                            "ignore",
                            message=r"Metadata Warning, tag 33723 had too many entries: \d+, expected 1",
                            category=UserWarning,
                            module=r"PIL\.TiffImagePlugin",
                        )
                        warnings.simplefilter("error", Image.DecompressionBombWarning)
                        with Image.open(image_path) as image:
                            if image.width * image.height > settings.max_image_pixels:
                                raise HTTPException(
                                    status_code=413,
                                    detail="Dataset image exceeds the configured pixel limit",
                                )
                            if (image.format or "").upper() not in SUPPORTED_FORMATS:
                                raise HTTPException(status_code=415, detail="Unsupported dataset image format")
                            preview = ImageOps.exif_transpose(image)
                            preview.thumbnail(max_size, Image.Resampling.LANCZOS)
                            output = BytesIO()
                            preview.convert("RGB").save(output, format="JPEG", quality=85)
                    preview_path.parent.mkdir(parents=True, exist_ok=True)
                    temporary_path = preview_path.with_suffix(".tmp")
                    temporary_path.write_bytes(output.getvalue())
                    temporary_path.replace(preview_path)
                except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
                    raise HTTPException(status_code=422, detail="Dataset image cannot be decoded") from exc
    return FileResponse(
        preview_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )


@app.get("/api/dataset/images/{image_id}/thumbnail")
def get_dataset_image_thumbnail(image_id: str) -> FileResponse:
    return _cached_dataset_preview(image_id, "thumbnails", (640, 480))


@app.get("/api/dataset/images/{image_id}/preview")
def get_dataset_image_preview(image_id: str) -> FileResponse:
    return _cached_dataset_preview(image_id, "previews", (2048, 2048))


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
    return list_registered_models(VISION_MODELS_DIR)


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


@app.post("/api/experiments/run", status_code=202)
def start_experiment(request: BaselineRunRequest) -> dict[str, object]:
    global _active_experiment_job_id

    if not request.confirm_reviewed_manifest:
        raise HTTPException(
            status_code=400,
            detail="Review the class manifest and confirm before starting a baseline.",
        )
    if request.family == "micro_patch" and request.modality != "micro":
        raise HTTPException(
            status_code=400,
            detail="The micro_patch feature family requires the micro modality.",
        )

    manifest_path = settings.data_dir / "manifests" / "nacre_class_manifest_draft.csv"
    image_root = settings.challenge_images_path
    if not manifest_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The class manifest draft is missing. Import annotations and prepare the draft first.",
        )
    if not image_root.is_dir():
        raise HTTPException(status_code=404, detail="The configured student image directory does not exist.")
    if "dataset_jury" in {part.casefold() for part in image_root.parts}:
        raise HTTPException(status_code=400, detail="The jury split cannot be used for baseline experiments.")

    with _experiment_submission_lock:
        if _active_experiment_job_id:
            active_job = job_manager.get(_active_experiment_job_id)
            if active_job and active_job["status"] in {"queued", "running"}:
                raise HTTPException(status_code=409, detail="A baseline experiment is already running.")
            _active_experiment_job_id = None

        job = job_manager.submit(
            "baseline experiment",
            lambda: run_grouped_baselines(
                manifest_path,
                image_root,
                Path("artifacts/experiments"),
                family=request.family,
                modality=request.modality,
                max_pixels=settings.max_image_pixels,
            ),
        )
        _active_experiment_job_id = job.job_id
    return job_manager.get(job.job_id) or {}


@app.get("/api/experiments/jobs/{job_id}")
def experiment_job(job_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise HTTPException(status_code=404, detail="Experiment job not found")
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Experiment job not found")
    return job


@app.get("/api/experiments/{experiment_id}")
def experiment(experiment_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", experiment_id):
        raise HTTPException(status_code=400, detail="Invalid experiment identifier")
    path = Path("artifacts/experiments") / f"{experiment_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Experiment not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/vision/benchmark/run", status_code=202)
def start_pretrained_benchmark(request: PretrainedRunRequest) -> dict[str, object]:
    global _active_vision_job_id

    if not request.confirm_reviewed_manifest:
        raise HTTPException(
            status_code=400,
            detail="Review the class manifest and confirm before starting pretrained-model evaluation.",
        )
    if len(set(request.backbones)) != len(request.backbones):
        raise HTTPException(status_code=400, detail="Choose each pretrained backbone only once.")
    manifest_path = settings.data_dir / "manifests" / "nacre_class_manifest_draft.csv"
    image_root = settings.challenge_images_path
    if not manifest_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The class manifest draft is missing. Import annotations and prepare the draft first.",
        )
    if not image_root.is_dir():
        raise HTTPException(status_code=404, detail="The configured student image directory does not exist.")
    if "dataset_jury" in {part.casefold() for part in image_root.parts}:
        raise HTTPException(status_code=400, detail="The jury split cannot be used for model evaluation.")

    with _vision_submission_lock:
        if _active_vision_job_id:
            active_job = job_manager.get(_active_vision_job_id)
            if active_job and active_job["status"] in {"queued", "running"}:
                raise HTTPException(status_code=409, detail="A pretrained-model benchmark is already running.")
            _active_vision_job_id = None

        def run_benchmark() -> dict[str, object]:
            with _vision_operation_lock:
                return run_pretrained_benchmark(
                    manifest_path,
                    image_root,
                    VISION_EXPERIMENTS_DIR,
                    VISION_MODELS_DIR,
                    modality=request.modality,
                    backbones=request.backbones,
                    max_pixels=settings.max_image_pixels,
                )

        job = job_manager.submit(
            "pretrained model benchmark",
            run_benchmark,
        )
        _active_vision_job_id = job.job_id
    return job_manager.get(job.job_id) or {}


@app.get("/api/vision/benchmark/jobs/{job_id}")
def pretrained_benchmark_job(job_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise HTTPException(status_code=404, detail="Pretrained benchmark job not found")
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Pretrained benchmark job not found")
    return job


@app.get("/api/vision/benchmarks")
def pretrained_benchmarks() -> dict[str, object]:
    return list_benchmarks(VISION_EXPERIMENTS_DIR)


@app.get("/api/vision/benchmarks/{experiment_id}")
def pretrained_benchmark(experiment_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", experiment_id):
        raise HTTPException(status_code=400, detail="Invalid pretrained benchmark identifier")
    path = VISION_EXPERIMENTS_DIR / f"{experiment_id}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Pretrained benchmark not found")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/vision/models/{model_id}/activate")
def activate_vision_model(model_id: str) -> dict[str, object]:
    try:
        selected = activate_registered_model(VISION_MODELS_DIR, model_id)
    except PretrainedInputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"active_model_id": selected["model_id"], "model": selected}


@app.post("/api/identification/predict")
async def identify_images(files: Annotated[list[UploadFile], File()]) -> dict[str, object]:
    if len(files) > MAX_IDENTIFICATION_IMAGES:
        raise HTTPException(
            status_code=413,
            detail=f"Upload at most {MAX_IDENTIFICATION_IMAGES} images per request",
        )
    if not _vision_operation_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A pretrained benchmark is using the local vision device. Retry shortly.")
    try:
        images: list[tuple[str, bytes]] = []
        total_bytes = 0
        for file in files:
            remaining_bytes = settings.identification_max_bytes - total_bytes
            raw = await file.read(remaining_bytes + 1)
            total_bytes += len(raw)
            if total_bytes > settings.identification_max_bytes:
                limit_mib = settings.identification_max_bytes / (1024 * 1024)
                raise HTTPException(
                    status_code=413,
                    detail=f"Combined image uploads exceed the {limit_mib:g} MiB identification limit",
                )
            images.append((Path(file.filename or "image").name, raw))
        return await run_in_threadpool(
            predict_images,
            VISION_MODELS_DIR,
            VISION_PREDICTIONS_DIR,
            images,
            settings.max_image_pixels,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PretrainedInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VisionRuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ImageValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    finally:
        _vision_operation_lock.release()


@app.get("/api/identification/history")
def identification_history() -> dict[str, object]:
    return list_prediction_history(VISION_PREDICTIONS_DIR)


@app.get("/api/identification/history.csv")
def export_identification_history_csv() -> Response:
    return Response(
        content=prediction_history_csv(VISION_PREDICTIONS_DIR),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="nacreai-identification-history.csv"'},
    )


@app.get("/api/identification/history/{prediction_id}")
def saved_identification(prediction_id: str) -> dict[str, object]:
    result = get_saved_prediction(VISION_PREDICTIONS_DIR, prediction_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Saved identification was not found")
    return result


@app.get("/api/identification/history/{prediction_id}/images/{image_index}")
def saved_identification_image(prediction_id: str, image_index: int) -> FileResponse:
    result = get_saved_prediction(VISION_PREDICTIONS_DIR, prediction_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Saved identification preview was not found")
    items = result.get("items", [])
    if image_index < 0 or image_index >= len(items):
        raise HTTPException(status_code=404, detail="Saved identification preview was not found")
    preview_path = VISION_PREDICTIONS_DIR / "previews" / f"{prediction_id}-{image_index}.jpg"
    if not preview_path.is_file():
        raise HTTPException(status_code=404, detail="Saved identification preview was not found")
    return FileResponse(preview_path, media_type="image/jpeg")


@app.get("/api/explainability/latest")
def latest_explainability() -> dict[str, object]:
    result = latest_prediction(VISION_PREDICTIONS_DIR)
    if result is None:
        raise HTTPException(status_code=404, detail="Run an AI identification first to view its similarity explanation")
    return result


@app.get("/api/explainability/latest/images/{prediction_id}/{image_index}")
def latest_explainability_image(prediction_id: str, image_index: int) -> FileResponse:
    result = latest_prediction(VISION_PREDICTIONS_DIR)
    if result is None or result["prediction_id"] != prediction_id:
        raise HTTPException(status_code=404, detail="Prediction preview was not found")
    items = result.get("items", [])
    if image_index < 0 or image_index >= len(items):
        raise HTTPException(status_code=404, detail="Prediction preview was not found")
    preview_path = VISION_PREDICTIONS_DIR / "previews" / f"{prediction_id}-{image_index}.jpg"
    if not preview_path.is_file():
        raise HTTPException(status_code=404, detail="Prediction preview was not found")
    return FileResponse(preview_path, media_type="image/jpeg")


@app.get("/api/environmental/summary")
def environmental_summary() -> dict[str, object]:
    registered = list_registered_models(VISION_MODELS_DIR)
    measured = [
        {
            "experiment_id": item["experiment_id"],
            "model_id": item["model_id"],
            "model_name": item["display_name"],
            "metrics": item["metrics"]["resources"],
        }
        for item in registered["items"]
    ]
    return {
        "measurements_available": bool(measured),
        "message": (
            "Measurements cover benchmark runtime, process memory, GPU memory, and NVML GPU energy when available. "
            "They do not include whole-system CPU energy."
            if measured else "No pretrained-model resource measurements have been collected."
        ),
        "active_model_id": registered["active_model_id"],
        "runs": measured,
        "latest_inference_benchmark": latest_inference_resource_benchmark(VISION_INFERENCE_RUNS_DIR),
    }


@app.post("/api/environmental/inference-benchmark/run", status_code=202)
def start_inference_resource_benchmark() -> dict[str, object]:
    global _active_vision_job_id

    registered = list_registered_models(VISION_MODELS_DIR)
    if registered["active_model_id"] is None:
        raise HTTPException(status_code=409, detail="Select a model from a completed benchmark first")
    manifest_path = settings.data_dir / "manifests" / "nacre_class_manifest_draft.csv"
    image_root = settings.challenge_images_path
    if not manifest_path.is_file():
        raise HTTPException(status_code=404, detail="The reviewed class manifest is missing")
    if not image_root.is_dir():
        raise HTTPException(status_code=404, detail="The configured student image directory does not exist")
    if "dataset_jury" in {part.casefold() for part in image_root.parts}:
        raise HTTPException(status_code=400, detail="The jury split cannot be used for resource comparisons")

    with _vision_submission_lock:
        if _active_vision_job_id:
            active_job = job_manager.get(_active_vision_job_id)
            if active_job and active_job["status"] in {"queued", "running"}:
                raise HTTPException(status_code=409, detail="A pretrained vision operation is already running")
            _active_vision_job_id = None

        def measure_inference_resources() -> dict[str, object]:
            with _vision_operation_lock:
                return run_inference_resource_benchmark(
                    manifest_path,
                    image_root,
                    VISION_EXPERIMENTS_DIR,
                    VISION_MODELS_DIR,
                    VISION_INFERENCE_RUNS_DIR,
                    max_pixels=settings.max_image_pixels,
                )

        job = job_manager.submit("inference resource comparison", measure_inference_resources)
        _active_vision_job_id = job.job_id
    return job_manager.get(job.job_id) or {}


@app.get("/api/environmental/inference-benchmark/jobs/{job_id}")
def inference_resource_benchmark_job(job_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise HTTPException(status_code=404, detail="Inference resource job not found")
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Inference resource job not found")
    return job


@app.get("/api/reports")
def reports() -> dict[str, object]:
    if not settings.reports_dir.exists():
        return {"items": []}
    return {"items": [path.name for path in sorted(settings.reports_dir.iterdir()) if path.is_file()]}



