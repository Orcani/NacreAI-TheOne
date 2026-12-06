"""Tests de src.texture sur des motifs synthétiques (rayures de période connue)."""

import io

import numpy as np
from PIL import Image

from src.texture import analyse, describe


def stripes(period, vertical=True, size=600):
    x = np.arange(size)
    row = (127 + 120 * np.sin(2 * np.pi * x / period)).astype(np.uint8)
    img = np.tile(row, (size, 1)) if vertical else np.tile(row[:, None], (1, size))
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, format="PNG")
    return buf.getvalue()


def test_periode_retrouvee():
    r = analyse(stripes(20))
    assert abs(r["period_px"] - 20) <= 2


def test_orientation_et_anisotropie():
    v, h = analyse(stripes(20, vertical=True)), analyse(stripes(20, vertical=False))
    assert v["anisotropy"] > 0.6 and h["anisotropy"] > 0.6
    assert abs(v["angle_deg"] - h["angle_deg"]) in range(80, 101)   # perpendiculaires


def test_bruit_peu_oriente():
    rng = np.random.default_rng(0)
    buf = io.BytesIO()
    Image.fromarray(rng.integers(0, 255, (400, 400), dtype=np.uint8)).save(buf, format="PNG")
    assert analyse(buf.getvalue())["anisotropy"] < 0.6


def test_describe_texte_et_vignette():
    d = describe([stripes(20), stripes(24)])
    assert d["texture"].startswith("Période dominante ≈ ")
    assert d["spectrum"].startswith("data:image/png;base64,")
    assert describe([]) is None
