"""Tests de src.predict sans télécharger DINOv2 : seulement la partie calcul du verdict."""

import numpy as np

import src.predict as sp
from src.predict import class_key, nearest, out_of_domain, predict, summarize


def test_class_key_retire_accents_et_majuscules():
    assert class_key("Gastéropode") == "gasteropode"
    assert class_key("Gasteropode") == "gasteropode"
    assert class_key(" Bivalve ") == "bivalve"


def test_summarize_moyenne_des_images():
    # Deux images : l'une penche bivalve, l'autre gastéropode ; la moyenne tranche.
    proba = np.array([[0.9, 0.1], [0.4, 0.6]])
    r = summarize(proba, ["Bivalve", "Gasteropode"])
    assert r["confidence"] == 65.0
    assert r["micro"] == {"label": "bivalve", "p": 65.0}


def test_sous_le_seuil_abstention_mais_avis_micro_garde():
    # 65 % < 70 % : l'outil s'abstient, mais dit vers quoi penche la micro.
    r = summarize(np.array([[0.9, 0.1], [0.4, 0.6]]), ["Bivalve", "Gasteropode"])
    assert r["verdict"] == "indetermine"
    assert r["level"] == 0
    assert r["threshold"] == 70.0
    assert r["micro"]["label"] == "bivalve"


def test_au_dessus_du_seuil_verdict():
    r = summarize(np.array([[0.2, 0.8], [0.1, 0.9]]), ["Bivalve", "Gastéropode"])
    assert r["verdict"] == "gasteropode"
    assert r["confidence"] == 85.0
    assert r["level"] == 1


def test_seuil_exactement_atteint_donne_un_verdict():
    r = summarize(np.array([[0.7, 0.3]]), ["Bivalve", "Gasteropode"])
    assert r["verdict"] == "bivalve"


def test_sans_image_micro_pas_de_verdict():
    assert predict(micro=[], macro=[b"macro"]) is None


def test_un_vote_par_image_dans_l_ordre():
    r = summarize(np.array([[0.9, 0.1], [0.4, 0.6]]), ["Bivalve", "Gasteropode"])
    assert r["votes"] == [{"label": "bivalve", "p": 90.0}, {"label": "gasteropode", "p": 60.0}]


class _Scaler:
    def transform(self, X):
        return np.asarray(X, dtype=float)


class _Clf:
    classes_ = np.array(["Bivalve", "Gasteropode"])

    def predict_proba(self, X):
        # Probabilité bivalve = 0,9 si la 1re coordonnée est négative, sinon 0,2.
        pb = np.where(np.asarray(X)[:, 0] < 0, 0.9, 0.2)
        return np.column_stack([pb, 1 - pb])


def _bundle(**extra):
    return {"scaler": _Scaler(), "classifier": _Clf(), **extra}


def _fake(monkeypatch, X, bundle):
    monkeypatch.setattr(sp, "_load", lambda: {"bundle": bundle})
    monkeypatch.setattr(sp, "_features", lambda micro, loaded: np.asarray(X, dtype=float))


OOD = {"centres": np.array([[-1.0, 0.0], [1.0, 0.0]]), "seuil_distance": 2.0}
VOISINS = {"ids": ["lot01_ind1", "lot02_ind1", "lot03_ind1"], "classes": ["Bivalve", "Gastéropode", "Bivalve"],
           "vecteurs": np.array([[-1.0, 0.1], [1.0, 0.0], [-1.0, -0.5]])}


def test_hors_domaine_distance():
    Xs = np.array([[-1.0, 0.0], [10.0, 10.0]])
    assert out_of_domain(Xs, _bundle(hors_domaine=OOD)).tolist() == [False, True]
    assert out_of_domain(Xs, _bundle()).tolist() == [False, False]   # ancien modèle : pas de contrôle


def test_voisins_les_plus_proches():
    sim = nearest(np.array([[-1.0, 0.1]]), _bundle(voisins=VOISINS), k=2)
    assert [s["id"] for s in sim] == ["lot01_ind1", "lot03_ind1"]
    assert sim[0]["cls"] == "bivalve" and sim[0]["d"] == "0,00"
    assert nearest(np.array([[-1.0, 0.1]]), _bundle()) == []


def test_predict_ecarte_les_images_hors_domaine(monkeypatch):
    _fake(monkeypatch, [[-1.0, 0.0], [10.0, 10.0]], _bundle(hors_domaine=OOD, voisins=VOISINS))
    r = predict(micro=[b"a", b"b"], macro=[])
    assert r["verdict"] == "bivalve" and r["confidence"] == 90.0   # seule l'image 1 compte
    assert [v["ood"] for v in r["votes"]] == [False, True]
    assert "1 image sur 2 écartée" in r["reason"]
    assert r["similar"][0]["id"] == "lot01_ind1"


def test_predict_toutes_hors_domaine_abstention(monkeypatch):
    _fake(monkeypatch, [[10.0, 10.0]], _bundle(hors_domaine=OOD))
    r = predict(micro=[b"a"], macro=[])
    assert r["verdict"] == "indetermine" and r["level"] == 0 and r["threshold"] == 70.0
    assert "trop différentes" in r["reason"] and r["similar"] == []


def test_predict_ancien_modele_sans_controle(monkeypatch):
    _fake(monkeypatch, [[-1.0, 0.0]], _bundle())
    r = predict(micro=[b"a"], macro=[])
    assert r["verdict"] == "bivalve" and "reason" not in r and r["similar"] == []
