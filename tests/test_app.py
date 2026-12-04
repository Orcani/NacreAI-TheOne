"""Tests de l'application web : chaque page répond, et rien n'est inventé hors démo.

Lancer :  docker compose run --rm pipeline python -m pytest -q
"""

import importlib
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

PAGES = ["/", "/identifier", "/pourquoi", "/donnees", "/performances", "/sobriete", "/methode"]


def make_client(monkeypatch, tmp_path, demo):
    monkeypatch.setenv("NACRE_DEMO", "1" if demo else "0")
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))  # dossier vide : aucun résultat réel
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


def test_depot_demo_htmx_redirige(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=True)
    r = client.post("/identifier", files={"micro": ("a.png", png_bytes(), "image/png")},
                    headers={"HX-Request": "true"})
    assert r.headers["HX-Redirect"] == "/resultat?exemple=bivalve&sources=micro"


def test_sante(monkeypatch, tmp_path):
    client = make_client(monkeypatch, tmp_path, demo=False)
    assert client.get("/sante").json()["statut"] == "ok"
