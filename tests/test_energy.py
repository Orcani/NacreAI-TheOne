"""Tests de src/energy.py, avec un faux traceur CodeCarbon (rapide et déterministe)."""

import importlib
import json
import types

import pytest
from fastapi.testclient import TestClient

import app.main
import app.results
from src import energy


class FauxSuivi:
    """Imite OfflineEmissionsTracker : 0,01 kWh et 0,4 g de CO₂ par mesure."""

    def __init__(self, kwh=0.01, kg=0.0004):
        self.kwh, self.kg = kwh, kg

    def start(self):
        pass

    def stop(self):
        self.final_emissions_data = types.SimpleNamespace(
            energy_consumed=self.kwh, cpu_power=12.0, ram_power=10.0)
        return self.kg


@pytest.fixture
def sortie(monkeypatch, tmp_path):
    monkeypatch.setenv("NACRE_OUTPUTS", str(tmp_path))
    monkeypatch.setattr(energy, "_nouveau_suivi", FauxSuivi)
    return tmp_path


def lire(dossier):
    return json.loads((dossier / "energy.json").read_text(encoding="utf-8"))


def test_etapes_cumulees_dans_l_ordre(sortie):
    with energy.mesurer("entrainement"):
        pass
    with energy.mesurer("prediction", n=50) as m:
        pass
    assert m.wh == pytest.approx(10 / 50) and m.co2_g == pytest.approx(0.4 / 50)
    data = lire(sortie)
    assert data["steps"][0] is None                       # extraction pas encore mesurée
    assert data["steps"][1] == {"name": "Entraînement", "wh": "10 Wh", "detail": "0,4 gCO₂e"}
    assert data["steps"][2]["wh"] == "0,2 Wh" and data["steps"][2]["detail"].startswith("Moyenne sur 50")
    assert "Estimation CodeCarbon" in data["methode"]


def test_parties_et_pourcentages(sortie, monkeypatch):
    monkeypatch.setattr(energy, "_nouveau_suivi", lambda: FauxSuivi(kwh=0.003))
    with energy.mesurer_partie("DINOv2", "micro, modèle figé"):
        pass
    monkeypatch.setattr(energy, "_nouveau_suivi", lambda: FauxSuivi(kwh=0.001))
    with energy.mesurer_partie("Texture", "micro"):
        pass
    parts = {p["name"]: p for p in lire(sortie)["parts"]}
    assert parts["DINOv2"]["pct"] == 75 and parts["Texture"]["pct"] == 25


def test_mesure_isolee_n_ecrit_rien(sortie):
    with energy.mesurer() as m:
        pass
    assert m.wh == pytest.approx(10) and not (sortie / "energy.json").exists()


def test_codecarbon_en_panne_ne_casse_pas_le_calcul(sortie, monkeypatch):
    def panne():
        raise RuntimeError("pas de CodeCarbon")

    monkeypatch.setattr(energy, "_nouveau_suivi", panne)
    resultat = []
    with energy.mesurer("extraction") as m:
        resultat.append(42)                                # le calcul a bien lieu
    assert resultat == [42] and m.wh is None and not (sortie / "energy.json").exists()


def test_etape_inconnue_refusee():
    with pytest.raises(ValueError):
        energy.mesurer("fusion")


@pytest.mark.parametrize("wh, texte", [(8.04, "8,04 Wh"), (0.018, "0,018 Wh"), (0.0009, "0,9 mWh")])
def test_format_wh(wh, texte):
    assert energy.format_wh(wh) == texte


def test_page_sobriete_lit_un_fichier_partiel(sortie, monkeypatch):
    """Fichier écrit par src/energy.py avec une seule étape : la page s'affiche."""
    with energy.mesurer("prediction", n=10):
        pass
    monkeypatch.setenv("NACRE_DEMO", "0")
    importlib.reload(app.results)
    importlib.reload(app.main)
    page = TestClient(app.main.app).get("/sobriete").text
    assert "Pas encore mesuré" in page and "1 Wh" in page and "Estimation CodeCarbon" in page
