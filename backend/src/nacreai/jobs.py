import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable


@dataclass
class Job:
    job_id: str
    status: str
    progress: float
    stage: str
    created_at: str
    elapsed_seconds: float
    result: dict[str, Any] | None = None
    error: str | None = None


class JobManager:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="nacreai-job")
        self._jobs: dict[str, tuple[Job, float]] = {}
        self._lock = threading.Lock()

    def submit(self, stage: str, operation: Callable[[], dict[str, Any]]) -> Job:
        job_id = uuid.uuid4().hex
        job = Job(job_id, "queued", 0.0, stage, datetime.now(timezone.utc).isoformat(), 0.0)
        started = time.monotonic()
        with self._lock:
            self._jobs[job_id] = (job, started)
        self._executor.submit(self._run, job_id, operation)
        return job

    def _run(self, job_id: str, operation: Callable[[], dict[str, Any]]) -> None:
        with self._lock:
            job, started = self._jobs[job_id]
            job.status = "running"
        try:
            result = operation()
            with self._lock:
                job.result = result
                job.status = "completed"
                job.progress = 1.0
                job.stage = "completed"
        except Exception as exc:
            with self._lock:
                job.error = str(exc)
                job.status = "failed"
                job.stage = "failed"
        finally:
            with self._lock:
                job.elapsed_seconds = round(time.monotonic() - started, 3)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return None
            job, started = record
            if job.status in {"queued", "running"}:
                job.elapsed_seconds = round(time.monotonic() - started, 3)
            return asdict(job)


job_manager = JobManager()

