"""Mesure de l'énergie des étapes du pipeline avec CodeCarbon (licence MIT).

Utilisation dans le code de l'équipe IA, trois lignes par étape :

    from src.energy import mesurer

    with mesurer("extraction"):            # une fois, sur toutes les images
        X = extraire_caracteristiques(images)

    with mesurer("entrainement"):          # à chaque nouvelle version du modèle
        modele.fit(X, y)

    with mesurer("prediction", n=50):      # série de 50 prédictions, moyenne par prédiction
        for echantillon in echantillons[:50]:
            predict(**echantillon)

    with mesurer_partie("Texture", "micro : Fourier, Gabor, LBP, GLCM", n=50):
        ...                                 # détail d'une prédiction, par composant

Chaque mesure met à jour outputs/energy.json, le fichier que lit la page
Sobriété. Pour l'énergie d'une seule prédiction en direct (champ "energy_wh"
renvoyé par predict), sans écrire de fichier :

    with mesurer() as m:
        verdict = ...
    return {"verdict": verdict, "confidence": c, "energy_wh": m.wh}

Méthode, à dire honnêtement : ce poste n'a pas de capteur d'énergie lisible
(RAPL absent sous WSL et Docker). CodeCarbon ESTIME donc la puissance du
processeur (puissance nominale × part de charge de notre processus) et compte
un forfait pour la mémoire, puis applique l'intensité carbone de la France.
Mode hors ligne : aucune donnée n'est envoyée sur Internet.

Si CodeCarbon est absent ou échoue, le code mesuré s'exécute quand même :
la mesure vaut simplement None. Une mesure ne doit jamais casser le pipeline.
"""

from __future__ import annotations

import json
import logging
import os
import time
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("nacreai.energie")

PAYS = "FRA"
METHODE = ("Estimation CodeCarbon : puissance nominale du processeur × charge de notre "
           "processus, forfait mémoire, électricité française. Pas de capteur matériel.")

# Les trois étapes affichées sur la page Sobriété, dans cet ordre.
ETAPES = {
    "extraction": "Extraction des caractéristiques",
    "entrainement": "Entraînement",
    "prediction": "Une prédiction",
}


@dataclass
class Mesure:
    """Résultat d'une mesure ; tout vaut None tant qu'elle n'est pas finie (ou si elle a échoué)."""

    etape: str | None = None
    n: int = 1
    wh: float | None = None          # énergie par unité (divisée par n)
    co2_g: float | None = None       # CO₂ équivalent par unité, en grammes
    secondes: float | None = None    # durée par unité
    cpu_w: float | None = None       # puissance processeur moyenne estimée
    ram_w: float | None = None       # puissance mémoire (forfait CodeCarbon)


def _dossier() -> Path:
    return Path(os.environ.get("NACRE_OUTPUTS", "outputs"))


def _nouveau_suivi() -> Any:
    """Crée le traceur CodeCarbon (isolé ici pour pouvoir le remplacer dans les tests)."""
    from codecarbon import OfflineEmissionsTracker

    with warnings.catch_warnings():  # CodeCarbon 3 annonce le retrait futur de save_to_file
        warnings.simplefilter("ignore", FutureWarning)
        return OfflineEmissionsTracker(
            country_iso_code=PAYS,
            tracking_mode="process",       # seulement notre processus, pas tout le PC
            measure_power_secs=1,          # un relevé par seconde : les étapes sont courtes
            save_to_file=False,            # rien sur disque : on écrit nous-mêmes energy.json
            log_level="error",
            allow_multiple_runs=True,
        )


def format_wh(wh: float) -> str:
    """0.018 -> « 0,018 Wh » ; 0.0009 -> « 0,9 mWh » ; 8.04 -> « 8,04 Wh »."""
    if wh < 0.001:
        return f"{wh * 1000:.2g} mWh".replace(".", ",")
    return f"{wh:.3g} Wh".replace(".", ",")


def format_g(g: float) -> str:
    if g < 0.01:
        return f"{g * 1000:.2g} mgCO₂e".replace(".", ",")
    return f"{g:.2g} gCO₂e".replace(".", ",")


def _lire(chemin: Path) -> dict[str, Any]:
    try:
        data = json.loads(chemin.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire(m: Mesure, partie: tuple[str, str] | None) -> None:
    """Met à jour outputs/energy.json (format lu par la page Sobriété)."""
    dossier = _dossier()
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / "energy.json"
    data = _lire(chemin)
    brut = {"wh": m.wh, "co2_g": m.co2_g, "secondes": m.secondes, "n": m.n,
            "cpu_w": m.cpu_w, "ram_w": m.ram_w, "date": datetime.now().isoformat(timespec="seconds")}

    if partie is None:
        mesures = data.get("mesures") if isinstance(data.get("mesures"), dict) else {}
        mesures[m.etape] = brut
        data["mesures"] = mesures
        # Liste dans l'ordre fixe des étapes ; None = pas encore mesurée.
        data["steps"] = [
            {"name": nom, "wh": format_wh(x["wh"]),
             "detail": (f"Moyenne sur {x['n']} · " if x.get("n", 1) > 1 else "") + format_g(x["co2_g"])}
            if (x := mesures.get(cle)) and x.get("wh") is not None else None
            for cle, nom in ETAPES.items()
        ]
    else:
        nom, quoi = partie
        parties = [p for p in data.get("parties_brutes", []) if isinstance(p, dict) and p.get("name") != nom]
        parties.append({"name": nom, "what": quoi, **brut})
        data["parties_brutes"] = parties
        total = sum(p["wh"] for p in parties if p.get("wh")) or 1
        data["parts"] = [{"name": p["name"], "what": p["what"], "wh": format_wh(p["wh"]),
                          "pct": round(100 * p["wh"] / total)} for p in parties if p.get("wh")]

    data["methode"] = METHODE
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(chemin)  # écriture d'un bloc : la page ne lit jamais un fichier à moitié écrit


@contextmanager
def _mesure(etape: str | None, n: int, partie: tuple[str, str] | None) -> Iterator[Mesure]:
    if n < 1:
        raise ValueError("n doit valoir au moins 1")
    m = Mesure(etape=etape, n=n)
    suivi = None
    try:
        suivi = _nouveau_suivi()
        suivi.start()
    except Exception:  # CodeCarbon absent ou en panne : on calcule quand même
        log.warning("Mesure d'énergie indisponible (%s)", etape or "prédiction", exc_info=True)
        suivi = None
    debut = time.perf_counter()
    try:
        yield m
    finally:
        duree = time.perf_counter() - debut
        if suivi is not None:
            try:
                kg = suivi.stop() or 0.0
                d = suivi.final_emissions_data
                m.wh = d.energy_consumed * 1000 / n      # kWh -> Wh, par unité
                m.co2_g = kg * 1000 / n
                m.secondes = duree / n
                m.cpu_w, m.ram_w = d.cpu_power, d.ram_power
            except Exception:
                log.warning("Mesure d'énergie interrompue (%s)", etape or "prédiction", exc_info=True)
        if m.wh is not None and (etape is not None or partie is not None):
            try:
                _ecrire(m, partie)
            except OSError:
                log.warning("Impossible d'écrire energy.json", exc_info=True)


def mesurer(etape: str | None = None, n: int = 1):
    """Mesure une étape ("extraction", "entrainement", "prediction") ou, sans étape, un calcul isolé.

    n : nombre de répétitions dans le bloc ; le résultat est donné par unité.
    """
    if etape is not None and etape not in ETAPES:
        raise ValueError(f"Étape inconnue : {etape!r} (attendu : {', '.join(ETAPES)})")
    return _mesure(etape, n, None)


def mesurer_partie(nom: str, quoi: str, n: int = 1):
    """Mesure un composant d'une prédiction (ex. « Texture ») pour le détail de la page Sobriété."""
    return _mesure(None, n, (nom, quoi))


def _essai() -> None:
    """Essai sur un calcul FACTICE, écrit dans un dossier temporaire (jamais dans outputs/)."""
    import tempfile

    import numpy as np
    from sklearn.ensemble import RandomForestClassifier

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["NACRE_OUTPUTS"] = tmp
        rng = np.random.default_rng(0)
        with mesurer("extraction") as m1:              # fausses « images » : bruit aléatoire
            X = np.stack([np.abs(np.fft.fft2(rng.random((256, 256)))).mean(axis=0)[:64]
                          for _ in range(300)])
        y = rng.integers(0, 2, len(X))
        with mesurer("entrainement") as m2:
            modele = RandomForestClassifier(n_estimators=200, random_state=0).fit(X, y)
        with mesurer("prediction", n=50) as m3:
            for i in range(50):
                modele.predict(X[i:i + 1])
        for m in (m1, m2, m3):
            print(f"{m.etape:<13} {format_wh(m.wh) if m.wh is not None else '—':>12}"
                  f"  {m.secondes or 0:.3f} s/unité  CPU {m.cpu_w or 0:.1f} W  mémoire {m.ram_w or 0:.1f} W")
        print("\nenergy.json (factice, dossier temporaire supprimé ensuite) :")
        print((Path(tmp) / "energy.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    import sys

    if "--essai" in sys.argv:
        _essai()
    else:
        print("Usage : python -m src.energy --essai   (calcul factice, n'écrit pas dans outputs/)")
