"""Serveur web NacreAI (FastAPI + Jinja2 + HTMX).

Lancer en local :  uvicorn app.main:app --reload
Dans Docker :      docker compose up app  ->  http://localhost:8000

Principes :
- les pages sont rendues côté serveur (Jinja2) ; HTMX ne sert qu'à mettre à
  jour un morceau de page sans tout recharger ;
- les images déposées restent en mémoire, ne sont jamais écrites sur disque ;
- sans résultats du pipeline, chaque page affiche un état vide ; les valeurs
  fictives n'apparaissent qu'avec NACRE_DEMO=1, et un bandeau le signale.

Branchement du modèle (format d'échange proposé, à valider en équipe) :
quand un modèle existe (outputs/model.joblib, sinon models/model_micro.joblib), un dépôt d'images appelle

    src.predict.predict(micro=[octets, ...], macro=[octets, ...]) -> dict

Seuls "verdict" ("bivalve", "gasteropode" ou "indetermine") et "confidence"
(0 à 100) sont obligatoires ; les autres champs (voir FIELDS et app/demo.py)
sont optionnels : la page masque les blocs dont la donnée manque.
Proposition : un champ optionnel "energy_wh" (nombre, mesuré par CodeCarbon dans
predict) alimente l'énergie par prédiction du panneau Supervision (page Sobriété).
"""

from __future__ import annotations

import hashlib
import importlib
import io
import logging
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image, UnidentifiedImageError
from starlette.datastructures import UploadFile  # type renvoyé par request.form()

from app import demo, monitoring, perf, results

BASE = Path(__file__).resolve().parent
DEMO = os.environ.get("NACRE_DEMO", "0") == "1"
log = logging.getLogger("nacreai")

MAX_FILES = 100                   # par source (un coquillage macro compte environ 80 images)
MAX_TOTAL_BYTES = 1024**3         # 1 Go par analyse, micro et macro ensemble (images gardées en mémoire)
# Grossissement lu dans le nom du fichier (ex. « …_200x500… ») : le modèle est entraîné sur 200×200.
# Les autres grossissements restent analysés, avec un avertissement (résultat non validé).
OTHER_MAGNIFICATION = re.compile(r"200\s*[x×]\s*(500|1500)(?!\d)", re.IGNORECASE)
MAX_RESULTS = 50                  # résultats gardés en mémoire (jamais les images)


def _taille(n: int) -> str:
    """Taille lisible : « 620,4 Mo », « 1,2 Go » ou « 1 Go »."""
    value, unit = (n / 1024**3, "Go") if n >= 1024**3 else (n / 1024**2, "Mo")
    return f"{value:.1f}".replace(".", ",").removesuffix(",0") + " " + unit


def _warm_up() -> None:
    """Charge DINOv2 et le classifieur (et télécharge les poids la première fois)."""
    try:
        warm = getattr(importlib.import_module("src.predict"), "warm_up", None)
        if warm:
            warm()
            log.info("Modèle chargé : la première analyse sera rapide")
    except Exception:  # sans réseau, on réessaiera à la première analyse
        log.exception("Préchargement du modèle impossible")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # En arrière-plan : le site répond tout de suite, le modèle est prêt quelques secondes après.
    if not DEMO and results.model_ready():
        threading.Thread(target=_warm_up, name="warm-up", daemon=True).start()
    yield


app = FastAPI(title="NacreAI", docs_url=None, redoc_url=None, lifespan=_lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
supervision = monitoring.Supervision()  # compteurs en mémoire, remis à zéro au redémarrage

# Barre du haut : « Le projet » (menu déroulant) puis les résultats.
# « Identifier » est le bouton d'action à droite ; « Pourquoi » s'ouvre depuis un résultat.
NAV_PROJET = [
    ("methode", "Méthode", "/methode", "Comment l'outil décide, et ses limites"),
    ("equipe", "L'équipe The One", "/equipe", "Qui a construit NacreAI"),
]
NAV = [
    ("donnees", "Données", "/donnees"),
    ("performances", "Performances", "/performances"),
    ("sobriete", "Sobriété", "/sobriete"),
]

CLASSES = {
    "bivalve": {"label": "Bivalve", "mark": "■", "css": "biv", "long": "Classe des bivalves"},
    "gasteropode": {"label": "Gastéropode", "mark": "▲", "css": "gas", "long": "Classe des gastéropodes"},
    "indetermine": {"label": "Indéterminé", "mark": "●", "css": "neu", "long": "Pas de conclusion fiable"},
}

# Champs optionnels d'un résultat ; absents, ils valent None et la page masque le bloc.
FIELDS = ("individu", "level", "micro", "macro", "curve", "curve_ref", "texture",
          "thickness_nm", "thickness_sd", "coherence", "similar", "energy", "threshold", "votes", "reason", "spectrum")
COHERENCE = ("pitch_um", "predicted_deg", "observed_deg", "ok")

# Courbes moyennes FICTIVES : affichées seulement en mode démo.
DEMO_REF = {"bivalve": demo.MEAN_BIVALVE, "gasteropode": demo.MEAN_GASTRO}


# --- Aides pour les graphiques SVG (calculées ici, pas dans les gabarits) ---

def svg_points(values, x0=48, dx=58, y0=220, k=3):
    """Polyligne SVG : une valeur par angle d'éclairage."""
    return " ".join(f"{x0 + i * dx},{y0 - v * k}" for i, v in enumerate(values))


def svg_band(values, spread=5, **kw):
    """Polygone SVG : moyenne ± dispersion."""
    top = svg_points([v + spread for v in values], **kw).split()
    bottom = svg_points([v - spread for v in values], **kw).split()
    return " ".join(top + bottom[::-1])


templates.env.globals.update(
    # HTMX est optionnel : sans lui, les formulaires font un envoi classique.
    htmx=(BASE / "static" / "vendor" / "htmx.min.js").is_file(),
    nav=NAV, nav_projet=NAV_PROJET, demo=DEMO, classes=CLASSES, angles=demo.ANGLES,
    svg_points=svg_points, svg_band=svg_band,
)
templates.env.filters.update(score=perf.fr_score, pct=perf.fr_pct)


def render(request: Request, template: str, page: str, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, template, {"page": page, **ctx})


def _metrics():
    return results.metrics() or (demo.metrics() if DEMO else None)


def _threshold():
    return perf.threshold(_metrics())


# --- Résultats d'identification ---

def _curve(values) -> list[float] | None:
    """Une valeur numérique par angle d'éclairage, sinon rien."""
    if not isinstance(values, list | tuple) or len(values) != len(demo.ANGLES):
        return None
    try:
        return [float(v) for v in values]
    except (TypeError, ValueError):
        return None


def _percent(value: Any) -> int | None:
    """Pourcentage entier entre 0 et 100, sinon None."""
    try:
        p = round(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    return p if 0 <= p <= 100 else None


def normalize(raw: Any, sources: str) -> dict[str, Any] | None:
    """Vérifie la réponse du modèle et met à None les champs absents ou invalides.

    Renvoie None si les deux champs obligatoires (verdict, confidence) sont invalides.
    """
    if not isinstance(raw, dict) or raw.get("verdict") not in CLASSES:
        return None
    try:
        confidence = round(float(raw["confidence"]))
    except (KeyError, TypeError, ValueError):
        return None
    if not 0 <= confidence <= 100:
        return None

    r = {k: raw.get(k) for k in FIELDS}
    r.update(verdict=raw["verdict"], confidence=confidence, sources=sources)
    try:
        r["level"] = int(r["level"]) if r["level"] is not None else None
    except (TypeError, ValueError):
        r["level"] = None
    for side in ("micro", "macro"):
        b = r[side]
        p = _percent(b.get("p")) if isinstance(b, dict) else None
        # Avis gardé seulement s'il a une classe connue et un pourcentage entre 0 et 100.
        r[side] = {"label": b["label"], "p": p} if p is not None and b.get("label") in CLASSES else None
    # Seuil réellement appliqué par le modèle (affiché sur la jauge), sinon None.
    r["threshold"] = _percent(r["threshold"]) or None
    r["curve"] = _curve(r["curve"])
    ref = r["curve_ref"] if isinstance(r["curve_ref"], dict) else {}
    r["curve_ref"] = {k: c for k in ("bivalve", "gasteropode") if (c := _curve(ref.get(k)))} or None
    coh = r["coherence"] if isinstance(r["coherence"], dict) else {}
    r["coherence"] = {k: coh.get(k) for k in COHERENCE}
    r["similar"] = [s for s in (r["similar"] or [])
                    if isinstance(s, dict) and s.get("cls") in CLASSES]
    # Vote de chaque image : gardé seulement si chaque ligne est valide (classe connue, 0-100 %).
    votes = r["votes"] if isinstance(r["votes"], list) and len(r["votes"]) <= MAX_FILES else []
    clean = [{"label": v["label"], "p": _percent(v.get("p")), "ood": v.get("ood") is True} for v in votes
             if isinstance(v, dict) and v.get("label") in CLASSES and _percent(v.get("p")) is not None]
    r["votes"] = clean if len(clean) == len(votes) else []
    # Textes courts affichés tels quels (échappés par Jinja) ; autre chose est ignoré.
    for key in ("reason", "energy", "texture"):
        r[key] = r[key] if isinstance(r[key], str) and 0 < len(r[key]) <= 300 else None
    # Spectre de Fourier : petite image PNG intégrée, rien d'autre.
    sp = r["spectrum"]
    ok = isinstance(sp, str) and sp.startswith("data:image/png;base64,") and len(sp) < 300_000
    r["spectrum"] = sp if ok else None
    return r


_RESULTS: OrderedDict[str, dict[str, Any]] = OrderedDict()


def _remember(r: dict[str, Any]) -> str:
    """Garde un résultat (pas les images) en mémoire ; renvoie son identifiant."""
    rid = secrets.token_urlsafe(8)
    _RESULTS[rid] = r
    while len(_RESULTS) > MAX_RESULTS:
        _RESULTS.popitem(last=False)
    return rid


def _lookup(exemple: str | None, rid: str | None, sources: str = "deux"):
    """Résultat à afficher et la requête qui le désigne (pour les liens), ou (None, "")."""
    if rid:
        r = _RESULTS.get(rid)
        return (r, f"id={rid}") if r else (None, "")
    if DEMO:
        name = exemple if exemple in demo.EXAMPLES else "bivalve"
        sources = sources if sources in ("micro", "macro", "deux") else "deux"
        return normalize({**demo.EXAMPLES[name], "curve_ref": DEMO_REF}, sources), f"exemple={name}"
    return None, ""


def _predict(micro: list[bytes], macro: list[bytes]) -> Any:
    """Appelle le modèle de l'équipe IA ; None s'il est absent ou s'il échoue."""
    try:
        return importlib.import_module("src.predict").predict(micro=micro, macro=macro)
    except Exception:  # un modèle cassé ne doit jamais faire tomber le site
        log.exception("Échec de la prédiction (src.predict)")
        return None


# --- Pages ---

@app.get("/", response_class=HTMLResponse)
def accueil(request: Request):
    summary = results.dataset_summary() or (demo.dataset_summary() if DEMO else None)
    return render(request, "accueil.html", "accueil", summary=summary)


@app.get("/identifier", response_class=HTMLResponse)
def identifier(request: Request):
    return render(request, "identifier.html", "identifier", state="depot")


# Limites affichées sur la page Identifier (mêmes valeurs que les contrôles).
templates.env.globals.update(max_files=MAX_FILES, max_total=MAX_TOTAL_BYTES, max_total_txt=_taille(MAX_TOTAL_BYTES))

# Version du CSS et du JS (empreinte de leur contenu), ajoutée à leur adresse :
# après une mise à jour, le navigateur charge les nouveaux fichiers au lieu de sa copie en cache.
_assets = b"".join((BASE / "static" / p).read_bytes() for p in ("css/nacre.css", "js/app.js"))
templates.env.globals["asset_v"] = hashlib.sha256(_assets).hexdigest()[:10]


@app.post("/identifier", response_class=HTMLResponse)
async def analyser(request: Request):
    form = await request.form()
    micro = [f for f in form.getlist("micro") if isinstance(f, UploadFile) and f.filename]
    macro = [f for f in form.getlist("macro") if isinstance(f, UploadFile) and f.filename]
    htmx = request.headers.get("HX-Request") == "true"
    tpl = "_analyse.html" if htmx else "identifier.html"

    if not micro and not macro:
        return render(request, tpl, "identifier", state="vide")
    if len(micro) > MAX_FILES or len(macro) > MAX_FILES:
        return render(request, tpl, "identifier", state="trop", max_files=MAX_FILES)
    # Poids total annoncé par le navigateur : refus immédiat, avant toute lecture.
    total = sum(f.size or 0 for f in micro + macro)
    if total > MAX_TOTAL_BYTES:
        return render(request, tpl, "identifier", state="trop_lourd", total=_taille(total))

    images: dict[str, list[bytes]] = {"micro": [], "macro": []}
    names: dict[str, list[str]] = {"micro": [], "macro": []}  # pour l'explication image par image
    unreadable: list[dict[str, str]] = []  # nom du fichier + raison du refus, affichés tels quels
    budget = MAX_TOTAL_BYTES                # reste autorisé ; vérifié aussi en lisant (taille non annoncée)
    for side, files in (("micro", micro), ("macro", macro)):
        for f in files:
            data = await f.read(budget + 1)
            if len(data) > budget:
                return render(request, tpl, "identifier", state="trop_lourd", total=None)
            budget -= len(data)
            reason = _check_image(data)
            if reason:
                unreadable.append({"name": f.filename, "reason": reason})
            else:
                images[side].append(data)
                names[side].append(f.filename)
    if unreadable:
        return render(request, tpl, "identifier", state="illisible", unreadable=unreadable)

    sources = "micro" if not macro else "macro" if not micro else "deux"
    if DEMO:
        url = f"/resultat?exemple=bivalve&sources={sources}"
    elif not results.model_ready():
        return render(request, tpl, "identifier", state="sans_modele")
    else:
        # Calcul lourd hors de la boucle principale : le site reste réactif.
        start = time.perf_counter()
        raw = await run_in_threadpool(_predict, images["micro"], images["macro"])
        r = normalize(raw, sources)
        supervision.record(time.perf_counter() - start, r, sources,
                           raw.get("energy_wh") if isinstance(raw, dict) else None)
        if r is None:
            return render(request, tpl, "identifier", state="erreur")
        # Le nombre d'images, pas les images : elles ne sont jamais gardées.
        r.update(n_micro=len(images["micro"]), n_macro=len(images["macro"]))
        if len(r["votes"]) == len(names["micro"]):   # un vote par image micro, dans l'ordre d'envoi
            for vote, name in zip(r["votes"], names["micro"], strict=True):
                vote["name"] = name
        # Avertissement, sans rejet : images micro dont le nom indique un autre grossissement.
        r["other_mag"] = [{"name": n, "mag": "200×" + m.group(1)} for n in names["micro"]
                          if (m := OTHER_MAGNIFICATION.search(n or ""))]
        mags = {d["name"]: d["mag"] for d in r["other_mag"]}
        for vote in r["votes"]:
            vote["mag"] = mags.get(vote.get("name"))
        url = f"/resultat?id={_remember(r)}"

    if htmx:
        return Response(status_code=204, headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


def _check_image(data: bytes) -> str:
    """Vérifie qu'une image s'ouvre, sans l'écrire sur disque. Renvoie "" ou la raison du refus."""
    if not data:
        return "fichier vide"
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        return ""
    except Image.DecompressionBombError:
        return "image trop grande en pixels"
    except (UnidentifiedImageError, OSError, ValueError):
        return "format non lu (fichier abîmé ou variante de TIFF non prise en charge)"


@app.get("/resultat", response_class=HTMLResponse)
def resultat(request: Request, exemple: str | None = None, sources: str = "deux",
             rid: str | None = Query(None, alias="id")):
    r, q = _lookup(exemple, rid, sources)
    if r is None:
        return RedirectResponse("/identifier", status_code=303)
    # Le seuil appliqué à CE résultat passe avant celui de metrics.json.
    return render(request, "resultat.html", "identifier", r=r, q=q,
                  threshold=r.get("threshold") or _threshold())


@app.get("/pourquoi", response_class=HTMLResponse)
def pourquoi(request: Request, exemple: str | None = None,
             rid: str | None = Query(None, alias="id")):
    r, q = _lookup(exemple, rid)
    return render(request, "pourquoi.html", "pourquoi", r=r, q=q)


@app.get("/donnees", response_class=HTMLResponse)
def donnees(request: Request):
    summary = results.dataset_summary() or (demo.dataset_summary() if DEMO else None)
    return render(request, "donnees.html", "donnees", s=summary)


@app.get("/performances", response_class=HTMLResponse)
def performances(request: Request):
    return render(request, "performances.html", "performances", p=perf.prepare(_metrics(), CLASSES))


@app.get("/sobriete", response_class=HTMLResponse)
def sobriete(request: Request):
    e = results.energy() or (demo.energy() if DEMO else None)
    return render(request, "sobriete.html", "sobriete", e=e,
                  sup=supervision.snapshot(), model_date=results.model_date())


@app.get("/methode", response_class=HTMLResponse)
def methode(request: Request):
    return render(request, "methode.html", "methode")


@app.get("/equipe", response_class=HTMLResponse)
def equipe(request: Request):
    return render(request, "equipe.html", "equipe")


@app.get("/supervision.json")
def supervision_json():
    """Les mêmes compteurs que le panneau Supervision, lisibles par une machine."""
    date = results.model_date()
    return {**supervision.snapshot(), "demo": DEMO, "modele": results.model_ready(),
            "modele_date": date.isoformat(timespec="minutes") if date else None}


@app.get("/sante")
def sante():
    """Sonde de santé pour Docker (healthcheck)."""
    return {"statut": "ok", "demo": DEMO, "modele": results.model_ready()}
