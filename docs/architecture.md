# Architecture

The React/TypeScript frontend calls the Python API over local REST. FastAPI publishes its OpenAPI document at `/openapi.json` and `/docs`.

```mermaid
flowchart LR
    Browser["React + TypeScript UI"] <-->|"Local REST API"| API["FastAPI"]
    API --> Audit["Audit background job"]
    API --> Import["CSV/XLSX annotation import background job"]
    API --> ImageOps["Image decoding + descriptive features"]
    API --> Processed["data/processed<br/>local uploads"]
    CLI["Local CLI scripts"] --> Audit
    CLI --> Importer["CSV/XLSX importer"]
    CLI --> Baselines["Grouped baseline runner"]
    StudentImages["dataset_etudiants<br/>micro + macro (read-only)"] --> Audit
    Annotations["dataset_nacre_train.csv"] --> Importer
    StudentImages --> Importer
    Jury["dataset_jury (held out; never training data)"]
    Import --> Importer
    Importer --> Enriched["data/manifests/nacre_manifest.csv"]
    Importer --> ImportReport["data/reports/nacre_import_report.json"]
    Enriched -. "human review and label selection" .-> Reviewed["Reviewed CSV<br/>image_path, specimen_id, label"]
    Reviewed --> Baselines
    StudentImages --> Baselines
    Baselines --> Modality["Optional micro/macro filter<br/>experimental micro-patch features"]
    Audit --> AuditReports["data/reports"]
    Baselines --> Experiments["artifacts/experiments"]
    Experiments --> API
```

The annotation importer accepts CSV/XLSX, preserves source-cell values and row provenance in an enriched local manifest, and defaults to the student CSV and image root. It uses conservative image matching and leaves ambiguous associations unresolved. The jury/test data is kept out of the default import and audit. A human must review the manifest before supervised experiments; imported metadata is not automatically considered ground truth.

The backend owns image decoding and feature computation. A single-worker in-process job manager runs dataset audits and annotation imports asynchronously; job state is held in memory and does not survive an API restart. The default 50-million-pixel safety limit covers the observed ~45.8 MP macro images. Grouped experiments run through local CLI scripts. Modality filtering and micro-patch features are exploratory and have not been validated against the real challenge package. The generic pipeline still converts images to 8-bit RGB and does not model macro exposure/illumination conditions.

No external storage, telemetry, model service, or GPU is required. Docker Compose mounts raw data read-only and persists generated manifests and reports locally. Dataset content is excluded from Docker build contexts and images.

