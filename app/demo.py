"""Données de DÉMONSTRATION, toutes fictives.

Utilisées seulement si NACRE_DEMO=1. Chaque page l'indique par un bandeau.
Elles ont la même forme que les fichiers attendus dans outputs/ (voir
results.py) : quand le pipeline produira les vrais fichiers, les gabarits
n'auront pas à changer.
"""

from __future__ import annotations

import random

ANGLES = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90]

# Courbes « vivacité de la couleur selon l'angle » (unités arbitraires, 0-100)
MEAN_BIVALVE = [62, 58, 52, 44, 37, 31, 26, 22, 19, 17]
MEAN_GASTRO = [48, 50, 51, 49, 45, 40, 34, 28, 23, 20]


def _sim(rows):
    return [{"id": i, "cls": c, "d": d} for i, c, d in rows]


EXAMPLES = {
    "bivalve": {
        "individu": "lot03_ind1",
        "verdict": "bivalve",
        "confidence": 87,
        "level": 1,
        "micro": {"label": "bivalve", "p": 84},
        "macro": {"label": "bivalve", "p": 81},
        "curve": [60, 57, 50, 45, 36, 30, 27, 21, 20, 16],
        "texture": "Terrasses décalées, typiques des bivalves",
        "thickness_nm": 455,
        "thickness_sd": 40,
        "coherence": {"pitch_um": 0.9, "predicted_deg": 35, "observed_deg": 38, "ok": True},
        "similar": _sim([("lot03_ind2", "bivalve", "0,12"), ("lot07_ind2", "bivalve", "0,15"),
                         ("lot05_ind1", "bivalve", "0,19"), ("lot11_ind3", "bivalve", "0,23"),
                         ("lot13_ind1", "gasteropode", "0,31")]),
        "energy": "0,02 Wh · 0,001 gCO₂e",
    },
    "gasteropode": {
        "individu": "lot13_ind1",
        "verdict": "gasteropode",
        "confidence": 78,
        "level": 1,
        "micro": {"label": "gasteropode", "p": 80},
        "macro": {"label": "gasteropode", "p": 69},
        "curve": [47, 51, 50, 50, 44, 41, 33, 29, 22, 21],
        "texture": "Tablettes empilées en colonnes, typiques des gastéropodes",
        "thickness_nm": 470,
        "thickness_sd": 45,
        "coherence": {"pitch_um": 1.1, "predicted_deg": 30, "observed_deg": 31, "ok": True},
        "similar": _sim([("lot13_ind2", "gasteropode", "0,10"), ("lot14_ind2", "gasteropode", "0,17"),
                         ("lot18_ind1", "gasteropode", "0,21"), ("lot16_ind1", "gasteropode", "0,26"),
                         ("lot07_ind2", "bivalve", "0,34")]),
        "energy": "0,02 Wh · 0,001 gCO₂e",
    },
    "indetermine": {
        "individu": "lot09_ind2",
        "verdict": "indetermine",
        "confidence": 52,
        "level": 0,
        "micro": {"label": "bivalve", "p": 61},
        "macro": {"label": "gasteropode", "p": 58},
        "curve": [55, 54, 51, 47, 41, 35, 30, 25, 21, 18],
        "texture": "Motif ambigu entre terrasses et colonnes",
        "thickness_nm": 462,
        "thickness_sd": 60,
        "coherence": {"pitch_um": 0.9, "predicted_deg": 35, "observed_deg": 52, "ok": False},
        "similar": _sim([("lot09_ind1", "bivalve", "0,22"), ("lot14_ind2", "gasteropode", "0,24"),
                         ("lot05_ind1", "bivalve", "0,27"), ("lot18_ind1", "gasteropode", "0,28"),
                         ("lot11_ind3", "bivalve", "0,30")]),
        "energy": "0,02 Wh · 0,001 gCO₂e",
    },
}


def _cloud(rng, cx, cy, n, sx, sy):
    return [[round(cx + (rng.random() - 0.5) * sx, 3), round(cy + (rng.random() - 0.5) * sy, 3)]
            for _ in range(n)]


def dataset_summary():
    rng = random.Random(7)
    return {
        "images": 1395, "micro": 982, "macro": 413,  # total = micro + macro
        "individus": 48, "bivalves": 27, "gasteropodes": 21,
        "known_by_level": [
            {"level": "Classe", "known_pct": 100}, {"level": "Ordre", "known_pct": 92},
            {"level": "Famille", "known_pct": 71}, {"level": "Genre", "known_pct": 54},
            {"level": "Espèce", "known_pct": 23},
        ],
        "doubts": [
            {"id": "lot09_ind2", "label": "Bivalve", "seen": "Micro : bivalve · macro : gastéropode",
             "why": "Désaccord entre analyses"},
            {"id": "lot14_ind1", "label": "Gastéropode", "seen": "Proche du groupe des bivalves",
             "why": "Isolé sur la carte"},
            {"id": "lot06_ind3", "label": "Ostreida / Haliotidae", "seen": "Ordre et famille incompatibles",
             "why": "Incohérence taxonomique"},
        ],
        "umap": {
            "bivalve": _cloud(rng, 0.32, 0.40, 27, 0.34, 0.40),
            "gasteropode": _cloud(rng, 0.70, 0.60, 21, 0.30, 0.38),
            "inconnu": _cloud(rng, 0.52, 0.50, 6, 0.30, 0.30),
        },
    }


def _exp(name, inputs, model, img_f1, ind_f1, **extra):
    """Expérience fictive au format de metrics.json (voir docs/FORMAT_METRICS.md)."""
    return {
        "name": name, "task": "Bivalve ou gastéropode (classe)", "inputs": inputs, "model": model,
        "retained": False, "classes": ["bivalve", "gasteropode"],
        "validation": {"method": "StratifiedGroupKFold", "groups": "lot_individu", "n_folds": 5,
                       "individuals": {"bivalve": 27, "gasteropode": 21},
                       "images": {"bivalve": 610, "gasteropode": 430}},
        "images": {"macro_f1": img_f1},
        "individuals": {"macro_f1": ind_f1},
        "baseline": {"rule": "classe majoritaire de l'entraînement",
                     "images": {"accuracy": 0.587, "macro_f1": 0.37},
                     "individuals": {"accuracy": 0.5625, "macro_f1": 0.36}},
        **extra,
    }


def metrics():
    fusion = _exp("Fusion micro + macro", "micro + macro",
                  "DINOv2 ViT-S/14 figé + texture → régression logistique", 0.90, 0.915, retained=True)
    fusion["images"] = {"accuracy": 0.907, "macro_f1": 0.90, "f1": {"bivalve": 0.92, "gasteropode": 0.89},
                        "confusion": [[565, 45], [52, 378]]}
    fusion["individuals"] = {"vote": "moyenne des probabilités", "correct": 44, "total": 48, "ties": 0,
                             "accuracy": 0.917, "macro_f1": 0.915, "confusion": [[25, 2], [2, 19]]}
    fusion["folds"] = [{"fold": i + 1, "images": 208, "individuals": n, "accuracy": a, "macro_f1": f}
                       for i, (n, a, f) in enumerate([(10, 0.95, 0.94), (10, 0.89, 0.88), (9, 0.93, 0.92),
                                                      (10, 0.86, 0.85), (9, 0.92, 0.91)])]
    genre = _exp("Genre, micro seule", "micro", "DINOv2 ViT-S/14 figé → régression logistique", 0.88, 0.92)
    genre.update(task="Haliotis ou Pinctada (genre)", classes=["haliotis", "pinctada"])
    genre["validation"] = {"method": "StratifiedGroupKFold", "groups": "lot_individu", "n_folds": 3,
                           "individuals": {"haliotis": 6, "pinctada": 7}}
    genre["baseline"] = {"rule": "classe majoritaire de l'entraînement",
                         "individuals": {"accuracy": 0.538, "macro_f1": 0.35}}
    return {
        "format": 1,
        "threshold": None,  # fixé en validation, pas inventé ici
        "experiments": [
            fusion,
            _exp("Micro seule", "micro", "DINOv2 ViT-S/14 figé → régression logistique", 0.83, 0.85),
            _exp("Macro seule", "macro", "Courbe couleur CIELAB → régression logistique", 0.74, 0.77),
            _exp("Texture seule", "micro", "Fourier, Gabor, LBP, GLCM → forêt aléatoire", 0.80, 0.83),
            genre,
        ],
    }


def energy():
    # Ordres de grandeur plausibles sur un portable (CPU ≈ 30 W, France ≈ 41 gCO2e/kWh selon CodeCarbon) :
    # une prédiction ≈ 2 s, l'extraction des 1 394 images ≈ 15 min, l'entraînement < 1 min.
    return {
        "steps": [
            {"name": "Extraction des caractéristiques", "wh": "8 Wh",
             "detail": "Toutes les images · 0,4 gCO₂e", "when": "Une seule fois, puis réutilisée"},
            {"name": "Entraînement", "wh": "0,3 Wh",
             "detail": "Validation par individu comprise · 0,015 gCO₂e",
             "when": "À chaque nouvelle version du modèle"},
            {"name": "Une prédiction", "wh": "0,02 Wh", "detail": "Micro + macro · 0,001 gCO₂e",
             "when": "À chaque échantillon analysé"},
        ],
        "parts": [
            {"name": "DINOv2 ViT-S/14", "what": "micro, modèle figé", "wh": "13 mWh", "pct": 65},
            {"name": "Texture", "what": "micro : Fourier, Gabor, LBP, GLCM", "wh": "1,6 mWh", "pct": 8},
            {"name": "Courbe couleur CIELAB", "what": "macro, 10 angles", "wh": "1 mWh", "pct": 5},
            {"name": "Modèle optique", "what": "macro : estimation de l’épaisseur", "wh": "3,4 mWh", "pct": 17},
            {"name": "Classifieurs et fusion", "what": "régression logistique", "wh": "1 mWh", "pct": 5},
        ],
    }
