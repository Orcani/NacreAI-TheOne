# Architecture

The React/TypeScript frontend is independent of the Python scientific API. The frontend calls FastAPI over REST; FastAPI's OpenAPI document is published at `/openapi.json` and `/docs`.

```text
Browser (React + Vite) ── REST ── FastAPI
                                   ├── local raw image directory (read-only audit)
                                   ├── local processed uploads
                                   └── local report directory
```

The backend owns image decoding and feature computation. A one-worker in-process job manager runs dataset audits asynchronously; job state is currently in memory and therefore does not survive an API restart. No external storage, telemetry, model service, or GPU is required.

For container execution, Docker Compose mounts data directories from the host. Dataset content is excluded from Docker build contexts and images.

