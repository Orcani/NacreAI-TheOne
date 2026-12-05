"""Tests de src/metrics.py (calcul et écriture) et de app/perf.py (lecture prudente)."""

import importlib
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

import app.main
import app.results
from app import perf
from src import metrics

CL = ["bivalve", "gasteropode"]


def jeu(preds_par_individu, classes_par_individu, plis_par_individu):
    """Construit y_true, y_pred, groupes, plis à partir d'une description par individu."""
    y_true, y_pred, groupes, plis = [], [], [], []
    for i, (preds, c, f) in enumerate(zip(preds_par_individu, classes_par_individu, plis_par_individu,
                                          strict=True)):
        for p in preds:
            y_true.append(c)
            y_pred.append(p)
            groupes.append(f"lot{i:02d}_ind1")
            plis.append(f)
    return y_true, y_pred, groupes, plis


B, G = "bivalve", "gasteropode"


def test_vote_majoritaire_et_egalite():
    data = jeu([[B, B, G], [G, G, B], [B, G]], [B, G, B], [0, 1, 2])
    r = metrics.calculer(*data, classes=CL)
    ind = r["individuals"]
    assert ind["total"] == 3 and ind["correct"] == 2 and ind["ties"] == 1   # [B, G] : égalité = erreur
    assert r["images"]["accuracy"] == pytest.approx(5 / 8, abs=1e-4)   # 2 + 2 + 1 bonnes images
    assert r["validation"]["individuals"] == {B: 2, G: 1}


def test_vote_doux_avec_probabilites():
    data = jeu([[B, G]], [G], [0])
    proba = [[0.55, 0.45], [0.10, 0.90]]          # moyenne : gastéropode
    r = metrics.calculer(*data, classes=CL, proba=proba)
    assert r["individuals"]["correct"] == 1 and r["individuals"]["vote"] == "moyenne des probabilités"


def test_fuite_de_donnees_refusee():
    y_true, y_pred, groupes, _ = jeu([[B, B]], [B], [0])
    with pytest.raises(ValueError, match="fuite"):
        metrics.calculer(y_true, y_pred, groupes, [0, 1], classes=CL)


def test_reference_majoritaire_calculee_par_pli():
    # Pli 0 : 1 bivalve ; entraînement = 3 gastéropodes -> la référence répond gastéropode.
    data = jeu([[B], [G], [G], [G]], [B, G, G, G], [0, 1, 1, 1])
    r = metrics.calculer(*data, classes=CL)
    assert r["baseline"]["individuals"]["accuracy"] == 0.0   # pli 1 : entraînement = bivalve seul
    assert r["baseline"]["images"]["macro_f1"] == 0.0


def test_scores_par_pli_et_abstention():
    data = jeu([[B, B], [G, G], [B, G]], [B, G, B], [0, 1, 2])
    proba = [[0.9, 0.1], [0.8, 0.2], [0.2, 0.8], [0.1, 0.9], [0.6, 0.4], [0.45, 0.55]]
    r = metrics.calculer(*data, classes=CL, proba=proba, seuil=70)
    assert [f["fold"] for f in r["folds"]] == [0, 1, 2] and r["folds"][0]["macro_f1"] == 1.0
    assert r["abstention"]["rate"] == pytest.approx(2 / 6, abs=1e-4)
    assert r["abstention"]["accuracy_answered"] == 1.0


def test_enregistrer_remplace_et_une_seule_retenue(monkeypatch, tmp_path):
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))
    data = jeu([[B, B], [G, G], [B, G], [G, G]], [B, G, B, G], [0, 1, 0, 1])
    metrics.enregistrer_experience("A", "classe", "micro", "m", *data, classes=CL, retenue=True)
    metrics.enregistrer_experience("B", "classe", "macro", "m", *data, classes=CL, retenue=True)
    metrics.enregistrer_experience("A", "classe", "micro", "m2", *data, classes=CL)
    d = json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))
    assert d["format"] == 1 and [e["name"] for e in d["experiments"]] == ["B", "A"]
    assert [e["retained"] for e in d["experiments"]] == [True, False]
    assert d["experiments"][1]["model"] == "m2" and d["threshold"] is None


def test_page_affiche_un_fichier_ecrit_par_src_metrics(monkeypatch, tmp_path):
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))
    monkeypatch.setenv("NACRE_DEMO", "0")
    data = jeu([[B, B], [G, G], [B, G], [G, G]], [B, G, B, G], [0, 1, 0, 1])
    metrics.enregistrer_experience("Micro seule", "Bivalve ou gastéropode (classe)", "micro",
                                   "DINOv2", *data, classes=CL, retenue=True)
    importlib.reload(app.results)
    importlib.reload(app.main)
    page = TestClient(app.main.app).get("/performances").text
    assert "Bivalve ou gastéropode (classe)" in page and "3 / 4 bien classés" in page
    assert "un coquillage mal classé fait perdre 25,0 points" in page


@pytest.mark.parametrize("m", [
    None, [], "abîmé", {"experiments": "abîmé"}, {"experiments": [1, "x", None]}, {"experiments": []},
])
def test_prepare_sans_rien_d_exploitable(m):
    assert perf.prepare(m, {}) is None


def test_prepare_ignore_les_valeurs_abimees():
    e = {"name": "X", "classes": CL,
         "images": {"macro_f1": 1.7, "accuracy": "0.9", "confusion": [[1, 2], [3]]},
         "individuals": {"macro_f1": float("nan"), "correct": 5, "total": 3, "confusion": [[1, -1], [0, 2]]},
         "folds": [{"macro_f1": 0.8}, {"macro_f1": True}, "abîmé"],
         "validation": {"individuals": {B: 2.5, G: 4}}, "abstention": {"rate": 2}}
    r = perf.prepare({"experiments": [e]}, {})["retained"]
    assert r["img_f1"] is None and r["img_acc"] is None and r["mat_img"] is None
    assert r["ind_f1"] is None and r["ind_total"] is None and r["mat_ind"] is None
    assert [f["macro_f1"] for f in r["folds"]] == [0.8] and r["ind_by_class"] == [(G, 4)]
    assert r["abst_rate"] is None


def test_prepare_retient_la_premiere_par_defaut():
    p = perf.prepare({"experiments": [{"name": "A", "task": "t1"}, {"name": "B", "task": "t2"}]}, {})
    assert p["retained"]["name"] == "A" and p["several_tasks"]


@pytest.mark.parametrize("x, texte", [(0.926, "0,93"), (None, "—"), (1.5, "—")])
def test_fr_score(x, texte):
    assert perf.fr_score(x) == texte


@pytest.mark.parametrize("x, texte", [(0.695, "69,5 %"), (0.92, "92 %"), ("0.5", "—")])
def test_fr_pct(x, texte):
    assert perf.fr_pct(x) == texte


@pytest.mark.parametrize("t, attendu", [(70, 70), (0, None), (150, None), ("70", None), (True, None)])
def test_seuil(t, attendu):
    assert perf.threshold({"threshold": t}) == attendu


def test_essai_n_ecrit_pas_dans_outputs(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NACRE_OUTPUTS", raising=False)
    metrics._essai()
    assert '"format": 1' in capsys.readouterr().out and not (tmp_path / "outputs").exists()


def test_np_types_serialisables(monkeypatch, tmp_path):
    """Plis numpy et classes numpy : le JSON s'écrit quand même."""
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))
    y = np.array([B, B, G, G])
    metrics.enregistrer_experience("N", "t", "micro", "m", y, y, np.array(["a", "a", "b", "b"]),
                                   np.array([0, 0, 1, 1]), classes=np.array(CL))
    assert json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))["experiments"][0]["folds"]
