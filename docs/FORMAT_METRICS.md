# Format de `outputs/metrics.json` (page Performances)

Ce fichier transmet les résultats de validation de l'équipe IA à l'application. La page **Performances** le lit. Tant qu'il n'existe pas, elle affiche « Pas encore de résultats » : rien n'est inventé.

`outputs/` n'est jamais commité ni copié dans l'image Docker. Le fichier reste sur la machine qui fait tourner l'app.

## Le plus simple : laisser `src/metrics.py` l'écrire

Avec cette fonction, tout le monde calcule de la même façon le vote par individu, la référence majoritaire et les scores par pli. Il suffit de donner les prédictions **hors pli** : chaque image est prédite par le modèle qui ne l'a pas vue à l'entraînement, par exemple avec `cross_val_predict`.

```python
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from src.metrics import enregistrer_experience

groupes = df["lot"].astype(str) + "_" + df["individu"].astype(str)   # lot_individu
cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=0)
plis = np.empty(len(y), dtype=int)
for i, (_, test) in enumerate(cv.split(X, y, groupes)):
    plis[test] = i
proba = cross_val_predict(modele, X, y, groups=groupes, cv=cv, method="predict_proba")
classes = np.unique(y)                 # ordre des colonnes de proba (tri alphabétique)
y_pred = classes[proba.argmax(axis=1)]

enregistrer_experience(
    nom="Fusion micro + macro",
    tache="Bivalve ou gastéropode (classe)",
    entrees="micro + macro",
    modele="DINOv2 ViT-S/14 figé + régression logistique",
    y_true=y, y_pred=y_pred, groupes=groupes, plis=plis,
    classes=list(classes),           # même ordre que les colonnes de proba
    proba=proba,                     # optionnel : vote « doux » et abstention
    seuil=70,                        # optionnel : seuil d'abstention, en %
    methode="StratifiedGroupKFold",
    retenue=True,                    # l'expérience présentée en détail sur la page
)
```

- **Un appel par expérience** (micro seule, macro seule, fusion, forêt aléatoire, etc.). Un nom déjà présent est remplacé, et les autres expériences sont gardées.
- **Une seule expérience retenue** : marquer `retenue=True` sur l'une d'elles retire la marque des autres.
- **Garde-fous :** la fonction refuse un individu présent dans deux plis (fuite de données) et un individu qui aurait deux vraies classes.
- **Essai sans données**, qui écrit dans un dossier temporaire et jamais dans `outputs/` :

  ```bash
  docker compose run --rm pipeline python -m src.metrics --essai
  ```

## Ce qui est calculé

| Mesure | Définition |
|---|---|
| Par image | Exactitude, macro-F1, F1 par classe, matrice de confusion. Chaque image est jugée seule. |
| Par individu | Un verdict par coquillage : moyenne des probabilités de ses images si `proba` est fourni, sinon classe la plus fréquente. Une égalité compte comme une erreur et elle est signalée (`ties`). |
| Référence majoritaire | Dans chaque pli, on prédit toujours la classe la plus fréquente de l'entraînement. Le modèle doit faire nettement mieux. |
| Par pli | Exactitude et macro-F1 par image sur les individus de test du pli, avec leurs effectifs. |
| Abstention | Si `proba` et `seuil` sont fournis : part des images sous le seuil de confiance, et exactitude sur les autres. |

## Le format, version 1

Règles :

- **Les scores sont entre 0 et 1**, comme scikit-learn les donne.
- **Exception :** `threshold` est un pourcentage (0 à 100), comme la `confidence` renvoyée par `predict`.
- **Les matrices** ont une ligne par vraie classe et une colonne par classe prédite, dans l'ordre de `classes`.
- **Tous les champs sont facultatifs**, sauf `experiments`. Un champ absent ou hors bornes masque simplement son bloc sur la page.

```json
{
  "format": 1,
  "threshold": 70,
  "experiments": [
    {
      "name": "Fusion micro + macro",
      "task": "Bivalve ou gastéropode (classe)",
      "inputs": "micro + macro",
      "model": "DINOv2 ViT-S/14 figé + régression logistique",
      "retained": true,
      "date": "2026-12-05T14:30",
      "note": "facultatif : une phrase de contexte",
      "classes": ["bivalve", "gasteropode"],
      "validation": {
        "method": "StratifiedGroupKFold",
        "groups": "lot_individu",
        "n_folds": 5,
        "individuals": {"bivalve": 7, "gasteropode": 6},
        "images": {"bivalve": 183, "gasteropode": 417}
      },
      "images": {
        "accuracy": 0.93, "macro_f1": 0.926,
        "f1": {"bivalve": 0.90, "gasteropode": 0.95},
        "confusion": [[165, 18], [24, 393]]
      },
      "individuals": {
        "vote": "moyenne des probabilités",
        "correct": 12, "total": 13, "ties": 0,
        "accuracy": 0.923, "macro_f1": 0.92,
        "confusion": [[6, 1], [0, 6]]
      },
      "baseline": {
        "rule": "classe majoritaire de l'entraînement",
        "images": {"accuracy": 0.695, "macro_f1": 0.41},
        "individuals": {"accuracy": 0.46, "macro_f1": 0.32}
      },
      "folds": [
        {"fold": 0, "images": 210, "individuals": 5, "accuracy": 0.95, "macro_f1": 0.95},
        {"fold": 1, "images": 190, "individuals": 4, "accuracy": 0.94, "macro_f1": 0.94}
      ],
      "abstention": {"threshold": 70, "rate": 0.08, "accuracy_answered": 0.96}
    }
  ]
}
```

Les valeurs ci-dessus sont des exemples, pas des résultats.

## Bonnes pratiques à garder en tête

- **Regrouper par `lot_individu`**, jamais par `individu` seul : la numérotation des individus repart à 1 dans chaque lot.
- **Mêmes plis pour toutes les expériences d'une même tâche**, sinon les scores du tableau ne se comparent pas. Un `folds.csv` commun est l'idéal.
- **« Inconnu » :** l'exclure seulement quand c'est l'étiquette visée par la tâche.
- **Dire la taille de l'échantillon :** avec 13 individus, un individu mal classé fait perdre 7,7 points. La page l'affiche d'elle-même.
