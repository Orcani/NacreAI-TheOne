"""Lecture des résultats produits par le pipeline (dossier outputs/).

L'application ne calcule rien de lourd : elle lit ce que le pipeline a écrit.
Tant qu'un fichier n'existe pas, la page correspondante affiche un état vide
(« Rien d'inventé »). Les noms de fichiers ci-dessous sont une PROPOSITION de
format d'échange, à valider en équipe :

  outputs/dataset_summary.json  -> page Données
  outputs/metrics.json          -> page Performances
  outputs/energy.json           -> page Sobriété
  outputs/model.joblib          -> modèle prêt pour Identifier

Si outputs/model.joblib n'existe pas, l'app prend le modèle livré avec le code,
models/model_micro.joblib (copié dans l'image Docker) : le jury peut tester l'IA
sans rien installer.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

OUTPUTS_DIR = Path(os.environ.get("NACRE_OUTPUTS", "outputs"))
MODELS_DIR = Path(os.environ.get("NACRE_MODELS", "models"))  # modèle livré avec le code

try:  # le conteneur est en UTC : on affiche l'heure de Paris si la base des fuseaux est là
    PARIS: ZoneInfo | None = ZoneInfo("Europe/Paris")
except ZoneInfoNotFoundError:
    PARIS = None


def _read_json(name: str, folder: Path | None = None) -> dict[str, Any] | None:
    path = (folder or OUTPUTS_DIR) / name
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Un fichier abîmé ne doit pas faire tomber l'application.
        return None


def dataset_summary() -> dict[str, Any] | None:
    return _read_json("dataset_summary.json")


def metrics() -> dict[str, Any] | None:
    return _read_json("metrics.json")


def energy() -> dict[str, Any] | None:
    """Mesure du pipeline (outputs/) si elle existe, sinon celle livrée avec le code (models/)."""
    return _read_json("energy.json") or _read_json("energy.json", MODELS_DIR)


def model_path() -> Path | None:
    """Modèle utilisé : celui du pipeline (outputs/) s'il existe, sinon celui livré (models/)."""
    for path in (OUTPUTS_DIR / "model.joblib", MODELS_DIR / "model_micro.joblib"):
        if path.is_file():
            return path
    return None


def model_ready() -> bool:
    return model_path() is not None


def model_date() -> datetime | None:
    """Date du fichier modèle : sert de numéro de version lisible."""
    path = model_path()
    return datetime.fromtimestamp(path.stat().st_mtime, PARIS) if path else None
