"""Description de la texture des images micro par transformée de Fourier 2D.

DESCRIPTIF SEULEMENT : le classifieur ne l'utilise pas. Elle aide à lire l'image :
  - période dominante (en pixels) : l'espacement le plus répété du motif (tablettes,
    terrasses, sillons). Pas de conversion en µm : il faudrait la taille d'un pixel
    au grossissement utilisé, que nous n'avons pas ;
  - orientation des motifs (0 à 180°) et anisotropie (0 = aucune direction
    privilégiée, 1 = motifs tous parallèles) ;
  - le spectre lui-même, en petite image (centre = grandes structures, bords = détails).

Seulement numpy et Pillow (déjà dans l'image), environ 10 ms par image.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np

SIZE = 512          # l'image est recadrée au carré puis réduite à 512 x 512 (vitesse, comparabilité)
THUMB = 160         # taille de la vignette du spectre
MIN_RADIUS = 3      # on ignore la composante continue et les très basses fréquences (éclairage)
ANGLE_BIN = 5       # largeur des classes d'orientation, en degrés


def _gray_square(data: bytes) -> tuple[np.ndarray, float]:
    """Image en niveaux de gris, carré central réduit à SIZE ; renvoie aussi le facteur d'échelle."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as img:
        g = img.convert("L")
        side = min(g.size)
        left, top = (g.width - side) // 2, (g.height - side) // 2
        g = g.crop((left, top, left + side, top + side)).resize((SIZE, SIZE), Image.Resampling.BILINEAR)
        return np.asarray(g, dtype=float), side / SIZE


def _thumb(spectrum: np.ndarray) -> str:
    """Spectre en image PNG (data URI), contraste logarithmique, partie centrale."""
    from PIL import Image

    c, h = SIZE // 2, SIZE // 4                       # zone centrale : la plus lisible
    s = np.log1p(spectrum[c - h:c + h, c - h:c + h])
    s = (255 * (s - s.min()) / (np.ptp(s) or 1)).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(s).resize((THUMB, THUMB), Image.Resampling.BILINEAR).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def analyse(data: bytes, thumb: bool = False) -> dict[str, Any]:
    """Période dominante (px de l'image d'origine), orientation (°) et anisotropie d'une image."""
    g, scale = _gray_square(data)
    g = (g - g.mean()) * np.outer(np.hanning(SIZE), np.hanning(SIZE))   # fenêtre : pas d'effet de bord
    spec = np.abs(np.fft.fftshift(np.fft.fft2(g))) ** 2

    y, x = np.indices(spec.shape) - SIZE // 2
    radius = np.hypot(x, y)
    ring = (radius >= MIN_RADIUS) & (radius < SIZE // 2)

    # L'énergie d'une image décroît naturellement en 1/f² : on la multiplie par r² (« blanchiment »)
    # pour que le pic désigne un motif répété, pas simplement les grandes structures.
    spec_w = spec * radius ** 2

    # Période : rayon où l'énergie (blanchie) moyenne par anneau est maximale.
    r_int = radius[ring].astype(int)
    profile = np.bincount(r_int, weights=spec_w[ring]) / np.maximum(np.bincount(r_int), 1)
    r_peak = int(np.argmax(profile[MIN_RADIUS:])) + MIN_RADIUS
    period_px = SIZE / r_peak * scale

    # Orientation : l'énergie spectrale est perpendiculaire aux motifs (on tourne de 90°).
    theta = (np.degrees(np.arctan2(y[ring], x[ring])) + 90) % 180
    hist = np.bincount((theta // ANGLE_BIN).astype(int), weights=spec_w[ring], minlength=180 // ANGLE_BIN)
    best = int(np.argmax(hist))
    anisotropy = float((hist.max() - hist.mean()) / (hist.max() + 1e-12))

    out = {"period_px": round(float(period_px), 1), "angle_deg": best * ANGLE_BIN + ANGLE_BIN // 2,
           "anisotropy": round(anisotropy, 2)}
    if thumb:
        out["spectrum"] = _thumb(spec)
    return out


def describe(images: list[bytes]) -> dict[str, Any] | None:
    """Résumé pour l'app : texte court + vignette du spectre de la première image."""
    if not images:
        return None
    rows = [analyse(d, thumb=(i == 0)) for i, d in enumerate(images)]
    period = float(np.median([r["period_px"] for r in rows]))
    aniso = float(np.median([r["anisotropy"] for r in rows]))
    force = "forte" if aniso >= 0.6 else "moyenne" if aniso >= 0.3 else "faible"
    text = (f"Période dominante ≈ {period:.0f} px · motifs orientés vers {rows[0]['angle_deg']}° "
            f"(orientation {force})")
    return {"texture": text, "spectrum": rows[0].pop("spectrum")}
