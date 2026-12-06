"""Prédiction pour l'application : branche micro (modèle de Hadjira).

Contrat avec l'app (app/main.py) :
    predict(micro=[bytes, ...], macro=[bytes, ...]) -> dict
    {"verdict": "bivalve" | "gasteropode" | "indetermine", "confidence": 0-100,
     "micro": {"label": ..., "p": 0-100}, "macro": None, "level": 1 ou 0,
     "threshold": 70.0, "votes": [{"label": ..., "p": 0-100}, ...]}
    "votes" : la classe la plus probable de chaque image, dans l'ordre d'envoi
    (explication : le verdict est la moyenne de ces images).
    Sous le seuil, verdict « indetermine » et level 0 ; l'avis micro reste affiché.

Champs ajoutés quand ils sont disponibles :
    "energy_wh", "energy"  énergie de CETTE prédiction (estimation CodeCarbon, src/energy.py) ;
    "similar"              3 coquillages d'entraînement les plus proches, si le modèle
                           contient « voisins » (un vecteur moyen par coquillage) ;
    "reason"               pourquoi l'outil s'abstient, si le modèle contient « hors_domaine »
                           (centres des classes + distance maximale vue à l'entraînement) :
                           une image plus loin que cette distance ne ressemble à aucune
                           image d'entraînement et n'entre pas dans la moyenne.

Le modèle est le fichier outputs/model.joblib (sinon models/model_micro.joblib,
livré avec le code et copié dans l'image) produit par
experiments/step2_classe_micro.py (fonction sauvegarder_modele) : un dictionnaire
{"scaler", "classifier", "model_name", "processor_config", "extraction_version", "classes", ...}.

La préparation des images reproduit exactement celle de l'entraînement, sinon le
classifieur recevrait des vecteurs qu'il n'a jamais vus :
  1. image convertie en RGB (Pillow) ;
  2. préparation DINOv2 enregistrée dans le modèle (petit côté à 256, recadrage
     central 224 x 224, normalisation ImageNet) ;
  3. vecteur = jeton CLS + moyenne des jetons de patchs (2 x 384 = 768 valeurs) ;
  4. StandardScaler puis régression logistique ;
  5. moyenne des probabilités sur toutes les images du coquillage.

La macro n'a pas de classifieur (5 coquillages seulement) : elle n'est pas utilisée ici.
"""

from __future__ import annotations

import io
import logging
import os
import threading
import unicodedata
from pathlib import Path
from typing import Any

import numpy as np

EXTRACTION_VERSION = "dinov2_cls_mean_patches_v2"  # doit correspondre au modèle entraîné
BATCH_SIZE = 8                                     # images traitées ensemble (mémoire raisonnable sur CPU)
# Seuil d'abstention en %, fixé À L'AVANCE (pas optimisé sur nos résultats) : en dessous,
# l'outil répond « Indéterminé » et recommande une analyse en laboratoire.
THRESHOLD = 70.0

log = logging.getLogger("nacreai.predict")
_lock = threading.Lock()   # un seul chargement, même si deux analyses arrivent en même temps
_loaded: dict[str, Any] = {}


def _model_path() -> Path:
    """Même règle que app/results.py : modèle du pipeline, sinon modèle livré."""
    local = Path(os.environ.get("NACRE_OUTPUTS", "outputs")) / "model.joblib"
    return local if local.is_file() else Path(os.environ.get("NACRE_MODELS", "models")) / "model_micro.joblib"


def class_key(label: str) -> str:
    """« Gastéropode », « Gasteropode » ou « gasteropode » -> « gasteropode » (clé de l'app)."""
    sans_accents = unicodedata.normalize("NFKD", str(label)).encode("ascii", "ignore").decode()
    return sans_accents.strip().lower()


def _load() -> dict[str, Any]:
    """Charge le modèle, la préparation d'images et DINOv2 une seule fois."""
    with _lock:
        if _loaded:
            return _loaded
        import joblib
        import torch
        import transformers

        bundle = joblib.load(_model_path())
        if bundle.get("extraction_version") != EXTRACTION_VERSION:
            raise ValueError(f"Modèle incompatible : extraction {bundle.get('extraction_version')!r}, "
                             f"attendu {EXTRACTION_VERSION!r}")

        # Préparation d'images : celle enregistrée à l'entraînement, pas celle du jour en ligne.
        cfg = dict(bundle["processor_config"])
        processor_cls = getattr(transformers, cfg.get("image_processor_type", ""), None)
        if processor_cls is not None:
            processor = processor_cls.from_dict(cfg)
        else:
            processor = transformers.AutoImageProcessor.from_pretrained(bundle["model_name"])

        # Poids DINOv2 : téléchargés une fois dans le cache (HF_HOME, volume model-cache).
        revision = os.environ.get("NACRE_DINOV2_REVISION") or None  # à figer avant le rendu
        model = transformers.AutoModel.from_pretrained(bundle["model_name"], revision=revision)
        model.eval()

        _loaded.update(bundle=bundle, processor=processor, model=model, torch=torch)
        return _loaded


def warm_up() -> None:
    """Précharge le modèle au démarrage de l'app (appelé dans un fil à part)."""
    _load()


def _features(images: list[bytes], loaded: dict[str, Any]) -> np.ndarray:
    """Vecteur CLS + moyenne des patchs pour chaque image (une ligne par image)."""
    from PIL import Image

    torch, processor, model = loaded["torch"], loaded["processor"], loaded["model"]
    rows = []
    for start in range(0, len(images), BATCH_SIZE):
        batch = []
        for data in images[start:start + BATCH_SIZE]:
            with Image.open(io.BytesIO(data)) as img:
                batch.append(img.convert("RGB"))
        inputs = processor(images=batch, return_tensors="pt")
        with torch.no_grad():
            tokens = model(**inputs).last_hidden_state
        rows.append(torch.cat([tokens[:, 0, :], tokens[:, 1:, :].mean(dim=1)], dim=1).numpy())
    return np.concatenate(rows, axis=0)


def summarize(proba: np.ndarray, classes: list[str], threshold: float = THRESHOLD) -> dict[str, Any]:
    """Moyenne des probabilités sur les images -> verdict et confiance en %.

    Sous le seuil, verdict « indetermine » (abstention) et niveau 0 ; l'avis micro
    (classe la plus probable) reste donné pour l'explication.
    """
    proba = np.asarray(proba, dtype=float)
    mean = proba.mean(axis=0)
    best = int(np.argmax(mean))
    label = class_key(classes[best])
    confidence = round(float(mean[best]) * 100, 1)
    sure = confidence >= threshold
    return {"verdict": label if sure else "indetermine", "confidence": confidence,
            "micro": {"label": label, "p": confidence}, "level": 1 if sure else 0,
            "threshold": threshold,
            "votes": [{"label": class_key(classes[int(np.argmax(row))]), "p": round(float(row.max()) * 100, 1)}
                      for row in proba]}


def out_of_domain(Xs: np.ndarray, bundle: dict[str, Any]) -> np.ndarray:
    """True pour chaque image plus éloignée des centres de classe que 99 % des images d'entraînement."""
    ood = bundle.get("hors_domaine")
    if not isinstance(ood, dict):
        return np.zeros(len(Xs), dtype=bool)   # ancien modèle : pas de contrôle possible
    centres = np.asarray(ood["centres"], dtype=float)
    dist = np.linalg.norm(Xs[:, None, :] - centres[None, :, :], axis=2).min(axis=1)
    return dist > float(ood["seuil_distance"])


def nearest(Xs: np.ndarray, bundle: dict[str, Any], k: int = 3) -> list[dict[str, Any]]:
    """Coquillages d'entraînement les plus proches (distance cosinus : 0 = même direction)."""
    v = bundle.get("voisins")
    if not isinstance(v, dict) or len(Xs) == 0:
        return []
    refs = np.asarray(v["vecteurs"], dtype=float)
    sample = Xs.mean(axis=0)
    cos = refs @ sample / (np.linalg.norm(refs, axis=1) * np.linalg.norm(sample) + 1e-12)
    order = np.argsort(1 - cos)[:k]
    return [{"id": str(v["ids"][i]), "cls": class_key(v["classes"][i]),
             "d": f"{1 - cos[i]:.2f}".replace(".", ",")} for i in order]


def _compute(micro: list[bytes]) -> dict[str, Any]:
    loaded = _load()
    bundle = loaded["bundle"]
    classes = list(bundle["classifier"].classes_)
    Xs = bundle["scaler"].transform(_features(micro, loaded))
    proba = bundle["classifier"].predict_proba(Xs)
    ood = out_of_domain(Xs, bundle)

    if ood.all():
        # Aucune image ne ressemble aux images d'entraînement : on ne conclut pas.
        result = summarize(proba, classes, threshold=101.0)   # 101 % : abstention forcée
        result["threshold"] = THRESHOLD
        result["reason"] = ("Les images sont trop différentes des images micro d'entraînement "
                            "(grossissement 200×200) : l'outil ne conclut pas.")
    else:
        result = summarize(proba[~ood], classes)
        result["votes"] = summarize(proba, classes)["votes"]   # toutes les images, dans l'ordre
        if ood.any():
            result["reason"] = (f"{int(ood.sum())} image(s) sur {len(ood)} trop différente(s) des images "
                                "d'entraînement, écartée(s) de la moyenne.")
    for vote, far in zip(result["votes"], ood, strict=True):
        vote["ood"] = bool(far)
    result["similar"] = nearest(Xs[~ood] if not ood.all() else Xs[:0], bundle)
    try:   # description Fourier (non utilisée par le classifieur) : un échec ne bloque pas le verdict
        from src.texture import describe

        result.update(describe(micro) or {})
    except Exception:
        log.warning("Description de texture impossible", exc_info=True)
    result["macro"] = None  # pas de modèle macro ; level : 1 = classe atteinte, 0 = abstention
    return result


def predict(micro: list[bytes], macro: list[bytes]) -> dict[str, Any] | None:
    """Verdict à partir des images micro. Sans image micro : None (pas de modèle macro)."""
    if not micro:
        return None
    from src.energy import format_g, format_wh, mesurer

    with mesurer() as m:   # énergie de CETTE prédiction ; None si CodeCarbon échoue
        result = _compute(micro)
    if m.wh is not None:
        result["energy_wh"] = m.wh
        co2 = f" · {format_g(m.co2_g)}" if m.co2_g is not None else ""
        result["energy"] = f"{format_wh(m.wh)}{co2} (estimation CodeCarbon)"
    return result
