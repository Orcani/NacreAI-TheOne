# Architecture

The React/TypeScript frontend calls the Python API over local REST. FastAPI publishes its OpenAPI document at `/openapi.json` and `/docs`.

```mermaid
flowchart LR
    Browser["React + TypeScript UI"] <-->|"Local REST API"| API["FastAPI"]
    API --> Audit["Audit background job"]
    API --> Import["Workbook import background job"]
    API --> ImageOps["Image decoding + descriptive features"]
    API --> Processed["data/processed<br/>local uploads"]
    CLI["Local CLI scripts"] --> Audit
    CLI --> Importer["Excel importer"]
    CLI --> Baselines["Grouped baseline runner"]
    Raw["data/raw<br/>source images (read-only)"] --> Audit
    Workbook["Dataset_nacre.xlsx"] --> Importer
    ChallengeImages["Extracted Images/"] --> Importer
    Import --> Importer
    Importer --> Enriched["data/manifests/nacre_manifest.csv"]
    Importer --> ImportReport["data/reports/nacre_import_report.json"]
    Enriched -. "human review and label selection" .-> Reviewed["Reviewed CSV<br/>image_path, specimen_id, label"]
    Reviewed --> Baselines
    Raw --> Baselines
    Baselines --> Modality["Optional micro/macro filter<br/>experimental micro-patch features"]
    Audit --> AuditReports["data/reports"]
    Baselines --> Experiments["artifacts/experiments"]
    Experiments --> API
```

The workbook importer preserves source-cell values and row provenance in an enriched local manifest. It uses conservative image matching and leaves ambiguous associations unresolved. A human must review that output and prepare a label CSV before supervised experiments; imported metadata is not automatically considered ground truth.

The backend owns image decoding and feature computation. A single-worker in-process job manager runs dataset audits and workbook imports asynchronously; job state is held in memory and does not survive an API restart. Grouped experiments run through local CLI scripts. Modality filtering and micro-patch features are exploratory and have not been validated against the real challenge package. The generic pipeline still converts images to 8-bit RGB and does not model macro exposure/illumination conditions.

No external storage, telemetry, model service, or GPU is required. Docker Compose mounts raw data read-only and persists generated manifests and reports locally. Dataset content is excluded from Docker build contexts and images.

