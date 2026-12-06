"""Lecture prudente de metrics.json pour la page Performances.

Le fichier est écrit par l'équipe IA (src/metrics.py, format dans
docs/FORMAT_METRICS.md). Ici on ne fait confiance à rien : chaque valeur est
vérifiée, et un champ absent ou abîmé vaut None, ce qui masque son bloc.
"""

from __future__ import annotations

import math
from typing import Any


def _score(x: Any) -> float | None:
    """Score entre 0 et 1, sinon None."""
    if isinstance(x, bool) or not isinstance(x, int | float) or math.isnan(x):
        return None
    return float(x) if 0 <= x <= 1 else None


def _count(x: Any) -> int | None:
    if isinstance(x, bool) or not isinstance(x, int | float) or not math.isfinite(x) \
            or x < 0 or x != int(x):
        return None
    return int(x)


def _text(x: Any) -> str | None:
    return str(x).strip() or None if isinstance(x, str | int | float) and not isinstance(x, bool) else None


def _dict(x: Any) -> dict[str, Any]:
    return x if isinstance(x, dict) else {}


def _matrix(x: Any, size: int) -> list[list[int]] | None:
    """Matrice carrée de comptes, à la taille du nombre de classes."""
    if not isinstance(x, list) or len(x) != size or size < 2:
        return None
    rows = []
    for row in x:
        if not isinstance(row, list) or len(row) != size:
            return None
        values = [_count(v) for v in row]
        if None in values:
            return None
        rows.append(values)
    return rows


def _experiment(e: dict[str, Any], labels: dict[str, dict[str, str]]) -> dict[str, Any]:
    classes = [c for c in (e.get("classes") or []) if isinstance(c, str)] \
        if isinstance(e.get("classes"), list) else []
    val, img, ind, base = (_dict(e.get(k)) for k in ("validation", "images", "individuals", "baseline"))
    total, correct = _count(ind.get("total")), _count(ind.get("correct"))
    if total is None or correct is None or correct > total or total == 0:
        total = correct = None

    folds = []
    for f in e.get("folds") or [] if isinstance(e.get("folds"), list) else []:
        f = _dict(f)
        if (s := _score(f.get("macro_f1"))) is not None:
            folds.append({"fold": _text(f.get("fold")) or str(len(folds) + 1), "macro_f1": s,
                          "accuracy": _score(f.get("accuracy")),
                          "individuals": _count(f.get("individuals")), "images": _count(f.get("images"))})
    fold_scores = [f["macro_f1"] for f in folds]

    abst = _dict(e.get("abstention"))
    seuil = abst.get("threshold")
    seuil = seuil if isinstance(seuil, int | float) and not isinstance(seuil, bool) and 0 <= seuil <= 100 else None

    def per_class(d: Any) -> list[tuple[str, int]]:
        d = _dict(d)
        return [(c, v) for c in classes if (v := _count(d.get(c))) is not None]

    view = {
        "name": _text(e.get("name")) or "Expérience sans nom",
        "task": _text(e.get("task")),
        "inputs": _text(e.get("inputs")),
        "model": _text(e.get("model")),
        "note": _text(e.get("note")),
        "date": _text(e.get("date")),
        "retained": e.get("retained") is True,
        "classes": classes,
        "labels": [labels.get(c, {}).get("label", c.capitalize()) for c in classes],
        "marks": [labels.get(c, {}).get("mark", "") for c in classes],
        "method": _text(val.get("method")),
        "groups": _text(val.get("groups")),
        "n_folds": _count(val.get("n_folds")) or (len(folds) or None),
        "ind_by_class": per_class(val.get("individuals")),
        "img_by_class": per_class(val.get("images")),
        "img_acc": _score(img.get("accuracy")),
        "img_f1": _score(img.get("macro_f1")),
        "f1_by_class": [(c, v) for c in classes if (v := _score(_dict(img.get("f1")).get(c))) is not None],
        "ind_acc": _score(ind.get("accuracy")),
        "ind_f1": _score(ind.get("macro_f1")),
        "ind_correct": correct,
        "ind_total": total,
        "ties": _count(ind.get("ties")) or 0,
        "vote": _text(ind.get("vote")),
        "base_rule": _text(base.get("rule")),
        "base_img_acc": _score(_dict(base.get("images")).get("accuracy")),
        "base_img_f1": _score(_dict(base.get("images")).get("macro_f1")),
        "base_ind_acc": _score(_dict(base.get("individuals")).get("accuracy")),
        "base_ind_f1": _score(_dict(base.get("individuals")).get("macro_f1")),
        "folds": folds,
        "fold_min": min(fold_scores) if fold_scores else None,
        "fold_max": max(fold_scores) if fold_scores else None,
        "fold_mean": sum(fold_scores) / len(fold_scores) if fold_scores else None,
        "mat_img": _matrix(img.get("confusion"), len(classes)),
        "mat_ind": _matrix(ind.get("confusion"), len(classes)),
        "abst_threshold": seuil,
        "abst_rate": _score(abst.get("rate")),
        "abst_acc": _score(abst.get("accuracy_answered")),
    }
    # Poids d'un individu dans l'exactitude par individu : dit honnêtement la taille de l'échantillon.
    view["point_per_individual"] = round(100 / total, 1) if total else None
    return view


def prepare(m: Any, labels: dict[str, dict[str, str]]) -> dict[str, Any] | None:
    """metrics.json -> ce qu'affiche la page ; None si rien d'exploitable."""
    raw = [e for e in _dict(m).get("experiments") or [] if isinstance(e, dict)] \
        if isinstance(_dict(m).get("experiments"), list) else []
    experiments = [_experiment(e, labels) for e in raw]
    if not experiments:
        return None
    retained = next((e for e in experiments if e["retained"]), experiments[0])
    return {"retained": retained, "experiments": experiments,
            "several_tasks": len({e["task"] for e in experiments}) > 1}


def threshold(m: Any) -> float | None:
    """Seuil d'abstention en % (0 à 100), utilisé par la page Résultat."""
    t = _dict(m).get("threshold")
    return t if isinstance(t, int | float) and not isinstance(t, bool) and 0 < t <= 100 else None


def fr_score(x: Any) -> str:
    """0.926 -> « 0,93 » ; absent -> « — »."""
    return "—" if _score(x) is None else f"{x:.2f}".replace(".", ",")


def fr_pct(x: Any) -> str:
    """0.695 -> « 69,5 % » ; 0.92 -> « 92 % » ; absent -> « — »."""
    if _score(x) is None:
        return "—"
    v = round(x * 100, 1)
    return (f"{v:.0f}" if v == int(v) else f"{v:.1f}".replace(".", ",")) + " %"
