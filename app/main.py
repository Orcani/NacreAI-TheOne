"""Serveur web NacreAI (FastAPI + Jinja2 + HTMX).

Lancer en local :  uvicorn app.main:app --reload
Dans Docker :      docker compose up app  ->  http://localhost:8000

Principes :
- les pages sont rendues côté serveur (Jinja2) ; HTMX ne sert qu'à mettre à
  jour un morceau de page sans tout recharger ;
- les images déposées restent en mémoire, ne sont jamais écrites sur disque ;
- sans résultats du pipeline, chaque page affiche un état vide ; les valeurs
  fictives n'apparaissent qu'avec NACRE_DEMO=1, et un bandeau le signale.
"""

from __future__ import annotations

import io
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image, UnidentifiedImageError
from starlette.datastructures import UploadFile  # type renvoyé par request.form()

from app import demo, results

BASE = Path(__file__).resolve().parent
DEMO = os.environ.get("NACRE_DEMO", "0") == "1"

MAX_FILES = 30                    # par source (micro ou macro)
MAX_BYTES = 40 * 1024 * 1024      # 40 Mo par image (les TIFF micro sont lourds)

app = FastAPI(title="NacreAI", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

NAV = [
    ("accueil", "Accueil", "/"),
    ("identifier", "Identifier", "/identifier"),
    ("pourquoi", "Pourquoi", "/pourquoi"),
    ("donnees", "Données", "/donnees"),
    ("performances", "Performances", "/performances"),
    ("sobriete", "Sobriété", "/sobriete"),
    ("methode", "Méthode", "/methode"),
]

CLASSES = {
    "bivalve": {"label": "Bivalve", "mark": "■", "css": "biv", "long": "Classe des bivalves"},
    "gasteropode": {"label": "Gastéropode", "mark": "▲", "css": "gas", "long": "Classe des gastéropodes"},
    "indetermine": {"label": "Indéterminé", "mark": "●", "css": "neu", "long": "Pas de conclusion fiable"},
}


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
    nav=NAV, demo=DEMO, classes=CLASSES, angles=demo.ANGLES,
    svg_points=svg_points, svg_band=svg_band,
    mean_bivalve=demo.MEAN_BIVALVE, mean_gastro=demo.MEAN_GASTRO,
)


def render(request: Request, template: str, page: str, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, template, {"page": page, **ctx})


def _example(name: str | None):
    """Résultat de démonstration, ou None hors mode démo."""
    if not DEMO:
        return None
    return demo.EXAMPLES.get(name or "bivalve", demo.EXAMPLES["bivalve"])


def _threshold():
    m = results.metrics() or (demo.metrics() if DEMO else None)
    return (m or {}).get("threshold")


# --- Pages ---

@app.get("/", response_class=HTMLResponse)
def accueil(request: Request):
    summary = results.dataset_summary() or (demo.dataset_summary() if DEMO else None)
    return render(request, "accueil.html", "accueil", summary=summary)


@app.get("/identifier", response_class=HTMLResponse)
def identifier(request: Request):
    return render(request, "identifier.html", "identifier", state="depot")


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

    unreadable = [f.filename for f in micro + macro if not await _readable(f)]
    if unreadable:
        return render(request, tpl, "identifier", state="illisible", unreadable=unreadable)

    if not DEMO:
        # Le pipeline d'inférence n'est pas encore branché : on ne fabrique pas de réponse.
        return render(request, tpl, "identifier", state="sans_modele")

    sources = "micro" if not macro else "macro" if not micro else "deux"
    url = f"/resultat?exemple=bivalve&sources={sources}"
    if htmx:
        return Response(status_code=204, headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


async def _readable(upload: UploadFile) -> bool:
    """Vérifie qu'une image s'ouvre, sans l'écrire sur disque."""
    data = await upload.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        return False
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        return True
    except (UnidentifiedImageError, OSError, ValueError):
        return False


@app.get("/resultat", response_class=HTMLResponse)
def resultat(request: Request, exemple: str | None = None, sources: str = "deux"):
    res = _example(exemple)
    if res is None:
        return RedirectResponse("/identifier", status_code=303)
    return render(request, "resultat.html", "identifier", r=res, key=exemple or "bivalve",
                  sources=sources, threshold=_threshold())


@app.get("/pourquoi", response_class=HTMLResponse)
def pourquoi(request: Request, exemple: str | None = None):
    return render(request, "pourquoi.html", "pourquoi", r=_example(exemple), key=exemple or "bivalve")


@app.get("/donnees", response_class=HTMLResponse)
def donnees(request: Request):
    summary = results.dataset_summary() or (demo.dataset_summary() if DEMO else None)
    return render(request, "donnees.html", "donnees", s=summary)


@app.get("/performances", response_class=HTMLResponse)
def performances(request: Request):
    m = results.metrics() or (demo.metrics() if DEMO else None)
    return render(request, "performances.html", "performances", m=m)


@app.get("/sobriete", response_class=HTMLResponse)
def sobriete(request: Request):
    e = results.energy() or (demo.energy() if DEMO else None)
    return render(request, "sobriete.html", "sobriete", e=e)


@app.get("/methode", response_class=HTMLResponse)
def methode(request: Request):
    return render(request, "methode.html", "methode")


@app.get("/sante")
def sante():
    """Sonde de santé pour Docker (healthcheck)."""
    return {"statut": "ok", "demo": DEMO, "modele": results.model_ready()}
