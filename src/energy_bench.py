"""Mesure réelle (CodeCarbon) des trois étapes et du détail d'une prédiction.

Lancer :  make energie   (ou : docker compose run --rm -T pipeline python -m src.energy_bench)

Les mesures se font sur des IMAGES SYNTHÉTIQUES, jamais sur les données du challenge :
le calcul de DINOv2 et de la régression logistique ne dépend que de la taille des
entrées (image ramenée à 224 x 224, vecteurs de 768 nombres), pas de ce qu'elles montrent.
On reproduit donc exactement le volume de calcul :
  - extraction : autant d'images que dans l'entraînement du modèle livré
    (nombre lu dans le modèle : scaler.n_samples_seen_) ;
  - entraînement : standardisation + régression logistique (mêmes réglages que
    experiments/step2_classe_micro.py) sur des vecteurs de même taille ;
  - une prédiction : une image micro, de la lecture au verdict ;
  - détail d'une prédiction : DINOv2, classifieur et contrôles, texture Fourier.

Résultat : outputs/energy.json (lu par la page Sobriété). Copié dans models/energy.json,
il est livré avec le code pour que la page soit remplie chez le jury.
"""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import numpy as np

N_PRED = 10          # répétitions pour une moyenne stable (une prédiction est courte)
SIZE = (1024, 768)   # taille des images synthétiques (la préparation les ramène à 224 x 224)


def _image(seed: int = 0) -> bytes:
    from PIL import Image

    rng = np.random.default_rng(seed)
    buf = io.BytesIO()
    Image.fromarray(rng.integers(0, 256, (SIZE[1], SIZE[0], 3), dtype=np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def main() -> None:
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    from src import predict
    from src.energy import format_wh, mesurer, mesurer_partie
    from src.texture import describe

    loaded = predict._load()                 # chargement et téléchargement : hors mesure
    bundle = loaded["bundle"]
    n_train = int(round(float(bundle["scaler"].n_samples_seen_)))
    img = _image()
    print(f"Images d'entraînement à reproduire : {n_train}")

    with mesurer("extraction") as m1:        # une fois pour tout le jeu d'entraînement
        X = predict._features([img] * n_train, loaded)

    y = np.array(["Bivalve", "Gasteropode"] * (n_train // 2 + 1))[:n_train]
    X = X + np.random.default_rng(1).normal(0, 1e-3, X.shape)   # vecteurs distincts : vrai travail d'optimisation
    with mesurer("entrainement") as m2:
        Xs = StandardScaler().fit(X).transform(X)
        LogisticRegression(C=0.1, max_iter=1000, random_state=42).fit(Xs, y)

    with mesurer("prediction", n=N_PRED) as m3:   # une image micro, de la lecture au verdict
        for _ in range(N_PRED):
            predict._compute([img])

    # Détail d'une prédiction, par composant.
    with mesurer_partie("DINOv2", "description de l'image (réseau figé)", n=N_PRED):
        for _ in range(N_PRED):
            feats = predict._features([img], loaded)
    with mesurer_partie("Classifieur et contrôles", "régression logistique, hors domaine, voisins", n=N_PRED):
        for _ in range(N_PRED):
            xs = bundle["scaler"].transform(feats)
            bundle["classifier"].predict_proba(xs)
            predict.out_of_domain(xs, bundle)
            predict.nearest(xs, bundle)
    with mesurer_partie("Texture", "transformée de Fourier 2D (descriptive)", n=N_PRED):
        for _ in range(N_PRED):
            describe([img])

    # Méthode précise de CES mesures, affichée sur la page Sobriété.
    path = Path(os.environ.get("NACRE_OUTPUTS", "outputs")) / "energy.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["methode"] = (f"Mesuré avec CodeCarbon sur des images synthétiques de même taille ({n_train} pour "
                       "l'extraction ; une image par prédiction). Pas de capteur matériel : puissance du "
                       "processeur estimée, électricité française.")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    for m in (m1, m2, m3):
        wh = format_wh(m.wh) if m.wh is not None else "—"
        print(f"{m.etape:<13} {wh:>12}  {(m.secondes or 0) * m.n:.1f} s au total")
    print(f"Écrit : {path}")


if __name__ == "__main__":
    main()
