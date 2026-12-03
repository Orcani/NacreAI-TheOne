import re
from typing import Any


def detect_modality(metadata: dict[str, Any], relative_path: str = "") -> dict[str, Any]:
    evidence: list[tuple[str, str]] = []
    for key in ("dossier", "sous_dossier", "modality"):
        value = str(metadata.get(key, "") or "").strip().casefold()
        if value in {"micro", "microscopie", "microstructure"}:
            evidence.append(("micro", f"metadata:{key}"))
        elif value in {"macro", "macroscopie", "reflectance", "réflectance"}:
            evidence.append(("macro", f"metadata:{key}"))

    for segment in re.split(r"[/\\]+", relative_path):
        value = segment.strip().casefold()
        if value in {"micro", "microscopie", "microstructure"}:
            evidence.append(("micro", "path"))
        elif value in {"macro", "macroscopie", "reflectance", "réflectance"}:
            evidence.append(("macro", "path"))

    modalities = {modality for modality, _ in evidence}
    if len(modalities) > 1:
        return {
            "modality": "unknown",
            "confidence": 0.0,
            "source": "conflict",
            "conflict": True,
        }
    if not modalities:
        return {
            "modality": "unknown",
            "confidence": 0.0,
            "source": "not_detected",
            "conflict": False,
        }

    modality = next(iter(modalities))
    sources = {source for candidate, source in evidence if candidate == modality}
    has_metadata = any(source.startswith("metadata:") for source in sources)
    has_path = "path" in sources
    confidence = 1.0 if has_metadata and has_path else 0.85 if has_metadata else 0.6
    return {
        "modality": modality,
        "confidence": confidence,
        "source": "+".join(sorted(sources)),
        "conflict": False,
    }
