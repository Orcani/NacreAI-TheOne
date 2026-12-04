"""Lecture des résultats produits par le pipeline (dossier outputs/).

L'application ne calcule rien de lourd : elle lit ce que le pipeline a écrit.
Tant qu'un fichier n'existe pas, la page correspondante affiche un état vide
(« Rien d'inventé »). Les noms de fichiers ci-dessous sont une PROPOSITION de
format d'échange, à valider en équipe :

  outputs/dataset_summary.json  -> page Données
  outputs/metrics.json          -> page Performances
  outputs/energy.json           -> page Sobriété
  outputs/model.joblib          -> modèle prêt pour Identifier
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

OUTPUTS_DIR = Path(os.environ.get("NACRE_OUTPUTS", "outputs"))


def _read_json(name: str) -> dict[str, Any] | None:
    path = OUTPUTS_DIR / name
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
    return _read_json("energy.json")


def model_ready() -> bool:
    return (OUTPUTS_DIR / "model.joblib").is_file()
