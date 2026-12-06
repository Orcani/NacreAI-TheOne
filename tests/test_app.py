"""Tests de l'application web : chaque page répond, et rien n'est inventé hors démo.

Lancer :  docker compose run --rm pipeline python -m pytest -q
"""

import importlib
import io
import json
import sys
import types

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PAGES = ["/", "/identifier", "/pourquoi", "/donnees", "/performances", "/sobriete", "/methode", "/equipe"]


def make_client(monkeypatch, tmp_path, demo):
    monkeypatch.setenv("NACRE_DEMO", "1" if demo else "0")
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))  # dossier vide : aucun résultat réel
    monkeypatch.setenv("NACRE_MODELS", str(tmp_path / "models"))  # pas de modèle livré non plus
    import app.main
    import app.results

    # Ordre important : results d'abord, pour que main relise la nouvelle configuration.
    importlib.reload(app.results)
    importlib.reload(app.main)
    return TestClient(app.main.app)


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("demo", [False, True])
@pytest.mark.parametrize("path", PAGES)
def test_pages_repondent(monkeypatch, tmp_path, demo, path):
    client = make_client(monkeypatch, tmp_path, demo)
    r = client.get(path)
    assert r.status_code == 200
    assert "Effets nacrés" in r.text          # bouton présent partout
    assert '<a class="navlink" href="/"' in r.text  # lien Accueil explicite, pas seulement le logo
    assert ("valeurs affichées sont fictives" in r.text) == demo


@pytest.mark.parametrize("exemple", ["bivalve", "gasteropode", "indetermine"])
def test_resultat_demo(monkeypatch, tmp_path, exemple):
    client = make_client(monkeypatch, tmp_path, demo=True)
    r = client.get(f"/resultat?exemple={exemple}")
    assert r.status_code == 200
    assert "70 %" not in r.text               # pas de seuil inventé


def test_resultat_sans_demo_redirige(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    r = client.get("/resultat", follow_redirects=False)
    assert r.status_code == 303


def test_pages_vides_sans_resultats(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    assert "Pas encore de résultats" in client.get("/performances").text
    assert "Données pas encore chargées" in client.get("/donnees").text


def test_depot_sans_modele(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    r = client.post("/identifier", files={"micro": ("a.png", png_bytes(), "image/png")})
    assert "Aucun modèle" in r.text


def test_depot_image_illisible(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    r = client.post("/identifier", files={"micro": ("abime.tif", b"pas une image", "image/tiff")})
    assert "abime.tif" in r.text
    assert "format non lu" in r.text  # la raison est donnée, fichier par fichie


def test_depot_trop_lourd_au_total(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    import app.main

    # Limite minuscule : deux petites images, micro et macro, la dépassent ensemble.
    monkeypatch.setattr(app.main, "MAX_TOTAL_BYTES", len(png_bytes()) + 10)
    r = client.post("/identifier", files=[("micro", ("a.png", png_bytes(), "image/png")),
                                          ("macro", ("b.png", png_bytes(), "image/png"))])
    assert "trop lourdes au total" in r.text


def test_depot_sous_la_limite_totale(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    import app.main

    monkeypatch.setattr(app.main, "MAX_TOTAL_BYTES", 2 * len(png_bytes()))
    r = client.post("/identifier", files=[("micro", ("a.png", png_bytes(), "image/png")),
                                          ("macro", ("b.png", png_bytes(), "image/png"))],
                    headers={"HX-Request": "true"})
    assert r.headers["HX-Redirect"] == "/resultat?exemple=bivalve&sources=deux"


def test_identifier_annonce_les_limites(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    import app.main

    html = client.get("/identifier").text
    # Le navigateur reçoit les limites du serveur pour refuser une image dès son choix.
    assert f'data-max-total="{app.main.MAX_TOTAL_BYTES}"' in html
    assert f'data-max-files="{app.main.MAX_FILES}"' in html


def test_depot_demo_htmx_redirige(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    r = client.post("/identifier", files={"micro": ("a.png", png_bytes(), "image/png")},
                    headers={"HX-Request": "true"})
    assert r.headers["HX-Redirect"] == "/resultat?exemple=bivalve&sources=micro"


def test_sante(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    assert client.get("/sante").json()["statut"] == "ok"


# --- Branchement du modèle : un faux src.predict remplace celui de l'équipe IA ---

COMPLET = {
    "verdict": "gasteropode", "confidence": 0.734 * 100, "individu": "ref_06", "level": 1,
    "micro": {"label": "gasteropode", "p": 80}, "macro": {"label": "bivalve", "p": 55},
    "curve": [47, 51, 50, 50, 44, 41, 33, 29, 22, 21], "texture": "Colonnes de tablettes",
    "thickness_nm": 470, "coherence": {"pitch_um": 1.1, "predicted_deg": 30, "observed_deg": 31, "ok": True},
    "similar": [{"id": "ref_07", "cls": "gasteropode", "d": "0,10"}],
}


def with_model(monkeypatch, tmp_path, predict):
    """App hors démo, avec un modèle prêt et un faux src.predict."""
    (tmp_path / "model.joblib").write_bytes(b"")
    monkeypatch.setitem(sys.modules, "src.predict", types.SimpleNamespace(predict=predict))
    return make_client(monkeypatch, tmp_path, demo=False)


def deposer(client, **sources):
    files = [(name, (f"{name}{i}.png", png_bytes(), "image/png"))
             for name, n in sources.items() for i in range(n)]
    return client.post("/identifier", files=files, headers={"HX-Request": "true"})


def test_vraie_prediction_parcours_complet(monkeypatch, tmp_path):
    recu = {}

    def predict(micro, macro):
        recu.update(micro=micro, macro=macro)
        return COMPLET

    client = with_model(monkeypatch, tmp_path, predict)
    url = deposer(client, micro=2, macro=1).headers["HX-Redirect"]
    assert url.startswith("/resultat?id=")
    # Le modèle reçoit les octets des images, rangés par source.
    assert len(recu["micro"]) == 2 and len(recu["macro"]) == 1
    assert recu["micro"][0] == png_bytes()

    page = client.get(url).text
    assert "Gastéropode" in page and "73 %" in page
    assert "Avis divergents" in page                   # micro et macro en désaccord
    assert "valeurs affichées sont fictives" not in page
    assert "Bivalves (moyenne)" not in page            # pas de courbe de référence inventée
    # Image déposée : « Votre échantillon », jamais l'individu renvoyé par le modèle.
    assert "Votre échantillon" in page and "individu ref_06" not in page
    assert "Images micro : 2" in page and "Images macro : 1" in page
    rid = url.split("id=")[1]
    pourquoi = client.get(f"/pourquoi?id={rid}").text
    assert "Colonnes de tablettes" in pourquoi and "Cohérent" in pourquoi


def test_prediction_minimale(monkeypatch, tmp_path):
    """Seuls verdict et confiance : les pages s'affichent sans les blocs absents."""
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {"verdict": "bivalve", "confidence": 91})
    url = deposer(client, micro=1).headers["HX-Redirect"]
    page = client.get(url)
    assert page.status_code == 200
    assert "91 %" in page.text and "Micro seule" in page.text
    assert "Avis de chaque analyse" not in page.text and "Niveau taxonomique" not in page.text
    pourquoi = client.get(url.replace("/resultat", "/pourquoi"))
    assert pourquoi.status_code == 200 and "Pas de détail" in pourquoi.text


def test_abstention_affiche_le_seuil_du_modele(monkeypatch, tmp_path):
    """Sous le seuil, « Indéterminé », avis micro gardé, trait du seuil sur la jauge."""
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {
        "verdict": "indetermine", "confidence": 62.4, "level": 0, "threshold": 70.0,
        "micro": {"label": "bivalve", "p": 62.4}, "macro": None})
    page = client.get(deposer(client, micro=1).headers["HX-Redirect"])
    assert page.status_code == 200
    assert "Indéterminé" in page.text and "62 %" in page.text
    assert "Seuil : 70 %" in page.text
    assert 'style="left: 70%"' in page.text
    assert "analyse en laboratoire recommandée" in page.text


@pytest.mark.parametrize("predict", [
    lambda micro, macro: 1 / 0,                                   # le modèle plante
    lambda micro, macro: {"verdict": "poisson", "confidence": 90},  # classe inconnue
    lambda micro, macro: {"verdict": "bivalve", "confidence": 140},  # hors 0-100
    lambda micro, macro: {"verdict": "bivalve"},                   # confiance absente
])
def test_prediction_invalide(monkeypatch, tmp_path, predict):
    client = with_model(monkeypatch, tmp_path, predict)
    r = deposer(client, micro=1)
    assert r.status_code == 200 and "L'analyse n'a pas abouti" in r.text


def test_modele_sans_src_predict(monkeypatch, tmp_path):
    client = with_model(monkeypatch, tmp_path, None)
    monkeypatch.setitem(sys.modules, "src.predict", None)  # import impossible
    assert "L'analyse n'a pas abouti" in deposer(client, micro=1).text


def test_exemple_demo_affiche_individu(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    page = client.get("/resultat?exemple=indetermine").text
    assert "Exemple préchargé · individu ref_11" in page
    assert "analyse en laboratoire recommandée" in page
    assert 'class="ring faint"' in page                # contour atténué quand l'outil s'abstient


def test_resultat_inconnu_redirige(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    assert client.get("/resultat?id=nexistepas", follow_redirects=False).status_code == 303


def test_performances_partielles(monkeypatch, tmp_path):
    """Matrice abîmée, champs manquants : la page s'affiche quand même."""
    (tmp_path / "metrics.json").write_text(json.dumps({"experiments": [{
        "name": "Micro seule", "classes": ["bivalve", "gasteropode"],
        "images": {"macro_f1": 0.8, "confusion": [[1]]}, "individuals": {"total": "?"},
    }]}), encoding="utf-8")
    client = make_client(monkeypatch, tmp_path, demo=False)
    r = client.get("/performances")
    assert r.status_code == 200 and "Micro seule" in r.text and "0,80" in r.text
    assert "Matrices de confusion" not in r.text and "Abstention" not in r.text


def test_performances_demo_complete(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    page = client.get("/performances").text
    for texte in ("Tâche évaluée", "classe majoritaire", "Score par pli", "Par individu (après vote)",
                  "44 / 48 bien classés", "Toutes les expériences", "Haliotis ou Pinctada (genre)"):
        assert texte in page


# --- Corrections P1 de l'audit Antigravity ---

def test_score_de_branche_hors_bornes_ignore(monkeypatch, tmp_path):
    """Un avis micro à 150 % ou non numérique est écarté, le reste s'affiche."""
    raw = {"verdict": "bivalve", "confidence": 80,
           "micro": {"label": "bivalve", "p": 150}, "macro": {"label": "bivalve", "p": "81.6"}}
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: raw)
    page = client.get(deposer(client, micro=1, macro=1).headers["HX-Redirect"]).text
    assert "150 %" not in page and "Bivalve · 82 %" in page


@pytest.mark.parametrize("summary", [
    {"images": 10},                                            # presque vide
    {"images": "?", "umap": {"bivalve": [[0.1, 0.2]]}},         # umap partiel, total non numérique
    {"known_by_level": [{"level": "Classe"}], "umap": "abîmé"},  # champs mal formés
])
def test_donnees_resume_partiel(monkeypatch, tmp_path, summary):
    (tmp_path / "dataset_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    client = make_client(monkeypatch, tmp_path, demo=False)
    r = client.get("/donnees")
    assert r.status_code == 200 and "Données" in r.text


def test_donnees_barre_inconnu(monkeypatch, tmp_path):
    summary = {"known_by_level": [{"level": "Ordre", "known_pct": 92}]}
    (tmp_path / "dataset_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    page = make_client(monkeypatch, tmp_path, demo=False).get("/donnees").text
    assert "width: 8%" in page and "Ordre : 8 % inconnu" in page   # barre = part d'Inconnu


def test_accueil_sans_donnees_pas_de_total(monkeypatch, tmp_path):
    page = make_client(monkeypatch, tmp_path, demo=False).get("/").text
    assert "1 394" not in page and "Annoncé : 982 micro et 413 macro" in page


def test_identifier_affiche_les_limites(monkeypatch, tmp_path):
    page = make_client(monkeypatch, tmp_path, demo=True).get("/identifier").text
    assert "100 images par source" in page
    assert "1 Go au total" in page


# --- Supervision (option A) ---

def test_supervision_compte_les_vraies_predictions(monkeypatch, tmp_path):
    reponses = iter([
        {"verdict": "bivalve", "confidence": 90, "energy_wh": 0.02},
        {"verdict": "indetermine", "confidence": 40, "energy_wh": 0.04},
        "réponse cassée",
    ])
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: next(reponses))
    for _ in range(3):
        deposer(client, micro=1)
    s = client.get("/supervision.json").json()
    assert s["predictions"] == 3 and s["reussies"] == 2 and s["echecs"] == 1
    assert s["verdicts"] == {"bivalve": 1, "indetermine": 1}
    assert s["taux_abstention"] == 50
    assert abs(s["energie_moyenne_wh"] - 0.03) < 1e-9 and s["energie_mesures"] == 2
    assert s["duree_mediane_s"] is not None and s["modele"] is True and s["modele_date"]
    page = client.get("/sobriete").text
    assert "Supervision en direct" in page and "dont 1 échec" in page and "Modèle du" in page


def test_supervision_ignore_la_demo(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    client.post("/identifier", files={"micro": ("a.png", png_bytes(), "image/png")})
    assert client.get("/supervision.json").json()["predictions"] == 0
    page = client.get("/sobriete").text
    assert "Aucune prédiction réelle" in page and "Modèle pas encore installé" in page


def test_modele_livre_utilise_si_pas_de_modele_local(monkeypatch, tmp_path):
    """Sans outputs/model.joblib, l'app prend models/model_micro.joblib (livré dans l'image)."""
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "model_micro.joblib").write_bytes(b"")
    client = make_client(monkeypatch, tmp_path, demo=False)
    assert client.get("/sante").json()["modele"] is True
    import app.results
    assert app.results.model_path() == tmp_path / "models" / "model_micro.joblib"


def test_modele_local_prioritaire(monkeypatch, tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "model_micro.joblib").write_bytes(b"")
    (tmp_path / "model.joblib").write_bytes(b"")
    make_client(monkeypatch, tmp_path, demo=False)
    import app.results
    assert app.results.model_path() == tmp_path / "model.joblib"


def test_votes_par_image_affiches_avec_les_noms(monkeypatch, tmp_path):
    """Le résultat résume le vote des images ; Pourquoi détaille chaque image, avec son nom."""
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {
        "verdict": "bivalve", "confidence": 75, "level": 1, "threshold": 70.0,
        "micro": {"label": "bivalve", "p": 75},
        "votes": [{"label": "bivalve", "p": 90}, {"label": "gasteropode", "p": 60}]})
    files = [("micro", (f"zone{i}.png", png_bytes(), "image/png")) for i in (1, 2)]
    url = client.post("/identifier", files=files, headers={"HX-Request": "true"}).headers["HX-Redirect"]
    page = client.get(url).text
    assert "Vote des images" in page and "sur 2" in page
    assert "Bivalve 1" in page and "Détail par image" in page
    pourquoi = client.get(url.replace("/resultat", "/pourquoi")).text
    assert "Le vote de chaque image" in pourquoi
    assert "zone1.png" in pourquoi and "zone2.png" in pourquoi and "60 %" in pourquoi
    assert "Pas de détail" not in pourquoi


def test_votes_invalides_ignores(monkeypatch, tmp_path):
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {
        "verdict": "bivalve", "confidence": 80, "votes": [{"label": "poisson", "p": 90}]})
    page = client.get(deposer(client, micro=1).headers["HX-Redirect"]).text
    assert "Vote des images" not in page


def test_raison_voisins_et_energie_affiches(monkeypatch, tmp_path):
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {
        "verdict": "indetermine", "confidence": 55, "level": 0, "threshold": 70.0,
        "reason": "Les images sont trop différentes des images micro d'entraînement.",
        "votes": [{"label": "bivalve", "p": 55, "ood": True}],
        "similar": [{"id": "ref_15", "cls": "bivalve", "d": "0,12"}],
        "energy": "0,02 Wh · 1 mgCO₂e (estimation CodeCarbon)", "energy_wh": 0.02})
    url = deposer(client, micro=1).headers["HX-Redirect"]
    page = client.get(url).text
    assert "trop différentes des images micro" in page
    assert "ref_15" in page and "estimation CodeCarbon" in page
    pourquoi = client.get(url.replace("/resultat", "/pourquoi")).text
    assert "Écartée" in pourquoi and "les plus ressemblants" in pourquoi


def test_images_toutes_hors_domaine_affichage_coherent(monkeypatch, tmp_path):
    """Toutes écartées : « Images non reconnues », pas d'avis micro trompeur, conseil adapté."""
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {
        "verdict": "indetermine", "confidence": 94, "level": 0, "threshold": 70.0,
        "reason": "Les images sont trop différentes des images micro d'entraînement.",
        "micro": {"label": "gasteropode", "p": 94},
        "votes": [{"label": "gasteropode", "p": 94, "ood": True}, {"label": "gasteropode", "p": 93, "ood": True}]})
    url = deposer(client, micro=2).headers["HX-Redirect"]
    page = client.get(url).text
    assert "Images non reconnues" in page and "Sous le seuil de confiance" not in page
    assert "Avis de chaque analyse" not in page
    assert "Écartées 2" in page and "Gastéropode 0" in page
    assert 'font-size: 42px">—</span>' in page and 'aria-valuenow="0"' in page   # pas de « 94 % » trompeur
    assert "Moyenne 94 %" not in client.get(url.replace("/resultat", "/pourquoi")).text


def test_autre_grossissement_averti_sans_rejet(monkeypatch, tmp_path):
    """Une image 200x500 ou 200x1500 est analysée et compte, mais elle est signalée avec la raison."""
    recu = {}

    def predict(micro, macro):
        recu["n"] = len(micro)
        return {"verdict": "gasteropode", "confidence": 95, "level": 1, "threshold": 70.0,
                "votes": [{"label": "gasteropode", "p": 95}] * 3}

    client = with_model(monkeypatch, tmp_path, predict)
    files = [("micro", (n, png_bytes(), "image/png"))
             for n in ("zone_200x200.png", "zone_200x500.png", "zone_200X1500.png")]
    url = client.post("/identifier", files=files, headers={"HX-Request": "true"}).headers["HX-Redirect"]
    assert recu["n"] == 3                                   # rien n'est rejeté
    page = client.get(url).text
    assert "2 images sur 3 à un autre grossissement que 200×200" in page
    assert "zone_200x500.png · 200×500" in page and "zone_200X1500.png · 200×1500" in page
    assert "zone_200x200.png ·" not in page
    pourquoi = client.get(url.replace("/resultat", "/pourquoi")).text
    assert pourquoi.count("non validé") == 2


def test_sans_autre_grossissement_pas_d_avertissement(monkeypatch, tmp_path):
    client = with_model(monkeypatch, tmp_path, lambda micro, macro: {"verdict": "bivalve", "confidence": 90})
    page = client.get(deposer(client, micro=1).headers["HX-Redirect"]).text
    assert "autre grossissement" not in page


def test_energie_livree_utilisee_si_pas_de_mesure_locale(monkeypatch, tmp_path):
    """Sans outputs/energy.json, la page Sobriété affiche la mesure livrée (models/energy.json)."""
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "energy.json").write_text(json.dumps({"steps": [
        {"name": "Extraction des caractéristiques", "wh": "0,246 Wh", "detail": "0,01 gCO₂e"},
        {"name": "Entraînement", "wh": "0,0027 mWh", "detail": "0,00011 mgCO₂e"},
        {"name": "Une prédiction", "wh": "0,99 mWh", "detail": "Moyenne sur 10"}]}), encoding="utf-8")
    page = make_client(monkeypatch, tmp_path, demo=False).get("/sobriete").text
    assert "0,246 Wh" in page and "0,99 mWh" in page and "Moyenne sur 10" in page
