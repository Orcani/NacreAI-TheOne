"""Calcul et écriture de outputs/metrics.json, le fichier lu par la page Performances.

Pourquoi ce module : que tout le monde calcule le vote par individu, la
référence majoritaire et les scores par pli DE LA MÊME FAÇON, et écrive le
même format. Format détaillé : docs/FORMAT_METRICS.md.

Utilisation, après une validation croisée par individu (prédictions « hors pli » :
chaque image est prédite par le modèle qui ne l'a PAS vue à l'entraînement,
par exemple avec sklearn.model_selection.cross_val_predict) :

    from src.metrics import enregistrer_experience

    enregistrer_experience(
        nom="Fusion micro + macro",
        tache="Bivalve ou gastéropode (classe)",
        entrees="micro + macro",
        modele="DINOv2 ViT-S/14 figé + régression logistique",
        y_true=y_true,          # vraie classe de chaque image
        y_pred=y_pred,          # classe prédite (hors pli)
        groupes=groupes,        # lot_individu de chaque image
        plis=plis,              # numéro du pli de test de chaque image
        classes=["bivalve", "gasteropode"],
        proba=proba,            # optionnel : probabilités hors pli, colonnes dans l'ordre de classes
        seuil=70,               # optionnel : seuil d'abstention en %, comparé à la confiance max
        methode="StratifiedGroupKFold",
        retenue=True,           # l'expérience présentée en détail sur la page
    )

Chaque appel ajoute l'expérience au fichier (ou remplace celle du même nom).
Essai sans données : python -m src.metrics --essai
"""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

FORMAT = 1


def _dossier() -> Path:
    return Path(os.environ.get("NACRE_OUTPUTS", "outputs"))


def _r(x: float) -> float:
    return round(float(x), 4)


def _scores(y_true: np.ndarray, y_pred: np.ndarray, classes: list[str]) -> dict[str, float]:
    return {"accuracy": _r(accuracy_score(y_true, y_pred)),
            "macro_f1": _r(f1_score(y_true, y_pred, labels=classes, average="macro", zero_division=0))}


def _vote(preds: np.ndarray, proba: np.ndarray | None, classes: list[str]) -> str | None:
    """Verdict d'un individu à partir de ses images.

    Avec probabilités : moyenne des probabilités (vote « doux »).
    Sans : classe la plus fréquente ; égalité -> None (compté comme erreur, et signalé).
    """
    if proba is not None:
        return classes[int(np.argmax(proba.mean(axis=0)))]
    compte = Counter(preds.tolist()).most_common()
    if len(compte) > 1 and compte[0][1] == compte[1][1]:
        return None
    return compte[0][0]


def calculer(y_true, y_pred, groupes, plis, classes=None, proba=None, seuil=None) -> dict[str, Any]:
    """Calcule toutes les mesures de la page Performances (sans rien écrire)."""
    y_true = np.asarray(y_true).astype(str)
    y_pred = np.asarray(y_pred).astype(str)
    groupes = np.asarray(groupes).astype(str)
    plis = np.asarray(plis)
    n = len(y_true)
    if n == 0 or not (len(y_pred) == len(groupes) == len(plis) == n):
        raise ValueError("y_true, y_pred, groupes et plis doivent avoir la même longueur (non nulle)")
    classes = [str(c) for c in classes] if classes is not None else sorted(set(y_true))
    inconnues = set(y_true) - set(classes)
    if inconnues:
        raise ValueError(f"Classes absentes de 'classes' : {sorted(inconnues)}")
    if proba is not None:
        proba = np.asarray(proba, dtype=float)
        if proba.shape != (n, len(classes)):
            raise ValueError(f"proba doit avoir la forme ({n}, {len(classes)})")

    # Garde-fous contre la fuite de données : un individu = un seul pli, une seule classe.
    individus = sorted(set(groupes))
    for g in individus:
        masque = groupes == g
        if len(set(plis[masque].tolist())) > 1:
            raise ValueError(f"L'individu {g} apparaît dans plusieurs plis : fuite de données")
        if len(set(y_true[masque])) > 1:
            raise ValueError(f"L'individu {g} a plusieurs vraies classes")

    # Par individu (vote sur ses images).
    vrai_ind, vote_ind, pli_ind = [], [], []
    for g in individus:
        masque = groupes == g
        vrai_ind.append(y_true[masque][0])
        vote_ind.append(_vote(y_pred[masque], proba[masque] if proba is not None else None, classes))
        pli_ind.append(plis[masque][0])
    vrai_ind = np.array(vrai_ind)
    egalites = sum(v is None for v in vote_ind)
    vote_ind = np.array(["(égalité)" if v is None else v for v in vote_ind])
    correct = int((vrai_ind == vote_ind).sum())

    # Référence : prédire toujours la classe majoritaire de l'entraînement du pli.
    base_img = np.empty(n, dtype=object)
    base_ind = np.empty(len(individus), dtype=object)
    pli_ind = np.array(pli_ind)
    for f in np.unique(plis):
        compte = Counter(y_true[plis != f].tolist())
        if not compte:  # un seul pli : pas d'entraînement, on prend la majorité globale
            compte = Counter(y_true.tolist())
        majoritaire = max(classes, key=lambda c: compte.get(c, 0))  # égalité : ordre de classes
        base_img[plis == f] = majoritaire
        base_ind[pli_ind == f] = majoritaire
    base_img, base_ind = base_img.astype(str), base_ind.astype(str)

    resultat: dict[str, Any] = {
        "classes": classes,
        "validation": {
            "groups": "lot_individu",
            "n_folds": int(len(np.unique(plis))),
            "individuals": {c: int((vrai_ind == c).sum()) for c in classes},
            "images": {c: int((y_true == c).sum()) for c in classes},
        },
        "images": {
            **_scores(y_true, y_pred, classes),
            "f1": dict(zip(classes, (_r(v) for v in f1_score(
                y_true, y_pred, labels=classes, average=None, zero_division=0)), strict=True)),
            "confusion": confusion_matrix(y_true, y_pred, labels=classes).tolist(),
        },
        "individuals": {
            "vote": "moyenne des probabilités" if proba is not None else "majorité des images",
            "correct": correct,
            "total": len(individus),
            "ties": egalites,
            **_scores(vrai_ind, vote_ind, classes),
            "confusion": confusion_matrix(vrai_ind, vote_ind, labels=classes).tolist(),
        },
        "baseline": {
            "rule": "classe majoritaire de l'entraînement",
            "images": _scores(y_true, base_img, classes),
            "individuals": _scores(vrai_ind, base_ind, classes),
        },
        "folds": [],
    }
    for f in np.unique(plis):
        m = plis == f
        resultat["folds"].append({
            "fold": f.item() if hasattr(f, "item") else f,
            "images": int(m.sum()),
            "individuals": int(len(set(groupes[m]))),
            # Classes présentes dans le pli seulement : un pli à une seule classe n'est pas pénalisé.
            "accuracy": _r(accuracy_score(y_true[m], y_pred[m])),
            "macro_f1": _r(f1_score(y_true[m], y_pred[m], average="macro", zero_division=0)),
        })

    if proba is not None and seuil is not None:
        if not 0 <= seuil <= 100:
            raise ValueError("seuil s'exprime en pourcentage, entre 0 et 100")
        confiance = proba.max(axis=1) * 100
        repond = confiance >= seuil
        resultat["abstention"] = {
            "threshold": seuil,
            "rate": _r(1 - repond.mean()),
            "accuracy_answered": _r(accuracy_score(y_true[repond], y_pred[repond])) if repond.any() else None,
        }
    return resultat


def _lire(chemin: Path) -> dict[str, Any]:
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def enregistrer_experience(nom: str, tache: str, entrees: str, modele: str,
                           y_true, y_pred, groupes, plis, *, classes=None, proba=None,
                           seuil=None, methode: str = "StratifiedGroupKFold",
                           retenue: bool = False, remarque: str | None = None) -> dict[str, Any]:
    """Calcule les mesures, puis ajoute ou remplace l'expérience « nom » dans outputs/metrics.json."""
    exp = {"name": nom, "task": tache, "inputs": entrees, "model": modele, "retained": retenue,
           "date": datetime.now().isoformat(timespec="minutes")}
    if remarque:
        exp["note"] = remarque
    exp.update(calculer(y_true, y_pred, groupes, plis, classes=classes, proba=proba, seuil=seuil))
    exp["validation"] = {"method": methode, **exp["validation"]}

    dossier = _dossier()
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "metrics.json"
    data = _lire(chemin)
    experiences = [e for e in data.get("experiments", [])
                   if isinstance(e, dict) and e.get("name") != nom]
    if retenue:  # une seule expérience présentée en détail
        for e in experiences:
            e["retained"] = False
        data["threshold"] = seuil  # seuil affiché sur la page Résultat
    experiences.append(exp)
    data.update({"format": FORMAT, "experiments": experiences})
    data.setdefault("threshold", None)

    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(chemin)  # écriture d'un bloc : la page ne lit jamais un fichier à moitié écrit
    return exp


def _essai() -> None:
    """Essai sur des prédictions FACTICES, écrit dans un dossier temporaire (jamais dans outputs/)."""
    import tempfile

    rng = np.random.default_rng(0)
    groupes = np.repeat([f"lot{i:02d}_ind1" for i in range(12)], 20)
    y_true = np.repeat(["bivalve"] * 7 + ["gasteropode"] * 5, 20)
    plis = np.repeat(np.arange(12) % 4, 20)
    p_biv = np.clip(np.where(y_true == "bivalve", 0.75, 0.3) + rng.normal(0, 0.2, len(y_true)), 0, 1)
    proba = np.column_stack([p_biv, 1 - p_biv])
    y_pred = np.where(p_biv >= 0.5, "bivalve", "gasteropode")
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["NACRE_OUTPUTS"] = tmp
        enregistrer_experience("Essai factice", "Bivalve ou gastéropode (classe)", "micro",
                               "aucun (prédictions tirées au hasard)", y_true, y_pred, groupes, plis,
                               classes=["bivalve", "gasteropode"], proba=proba, seuil=70, retenue=True)
        print((Path(tmp) / "metrics.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys

    if "--essai" in sys.argv:
        _essai()
    else:
        print("Usage : python -m src.metrics --essai   (prédictions factices, n'écrit pas dans outputs/)")
