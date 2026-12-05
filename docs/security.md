# Security and privacy

- Image uploads are size-limited, decoded to validate their actual file format, and rejected above the configured pixel limit. User-provided filenames are reduced to a basename; generated storage names are random identifiers.
- Uploaded bytes are stored locally under `data/processed` by the image laboratory. AI identification does not retain original uploads; it stores prediction records under `artifacts/predictions/history/` and reduced JPEG previews (maximum side 720 pixels) under `artifacts/predictions/previews/` for each successful prediction. These artifacts stay local and are git-ignored. The frontend sends files only to the configured local API.
- CORS origins are explicit and configurable with `NACREAI_ALLOWED_ORIGINS`; credentials are disabled.
- Raw files are never altered by the audit. Do not expose the backend to untrusted networks without adding authentication, rate limiting, and operational hardening.
- Challenge data, reports, model files, and environment secrets are excluded from Git and Docker build context by default. Review generated artifacts before sharing.
- Dependencies are version-pinned in `backend/pyproject.toml` and `frontend/package.json`; review each dependency's license and the competition's distribution requirements before release.

