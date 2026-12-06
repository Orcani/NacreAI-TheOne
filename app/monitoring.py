"""Supervision légère de l'application : compteurs en mémoire, sans dépendance.

Ce qui est compté : les prédictions réelles (pas les exemples de démonstration),
leur durée, leur verdict, leur échec éventuel et, si le modèle la fournit,
l'énergie mesurée par CodeCarbon (champ optionnel "energy_wh").
Jamais les images ni leur contenu.

Les compteurs vivent dans le processus : ils repartent de zéro à chaque
redémarrage. C'est voulu : rien n'est écrit sur disque, rien ne sort de la machine.
"""

from __future__ import annotations

import math
import threading
import time
from collections import Counter, deque
from typing import Any

WINDOW = 200  # dernières durées et énergies gardées pour les médianes et centiles


def _quantile(sorted_values: list[float], q: float) -> float | None:
    """Rang le plus proche : la valeur sous laquelle se trouvent q × 100 % des mesures."""
    if not sorted_values:
        return None
    rank = max(1, math.ceil(q * len(sorted_values)))
    return sorted_values[rank - 1]


def _duree_fr(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return "moins d'une minute"
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d}"


class Supervision:
    """Compteurs partagés entre les requêtes (protégés par un verrou)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started = time.time()
        self._verdicts: Counter[str] = Counter()
        self._sources: Counter[str] = Counter()
        self._failures = 0
        self._durations: deque[float] = deque(maxlen=WINDOW)
        self._energy: deque[float] = deque(maxlen=WINDOW)
        self._last: float | None = None

    def record(self, seconds: float, result: dict[str, Any] | None, sources: str,
               energy_wh: Any = None) -> None:
        """Enregistre une prédiction ; result vaut None si elle a échoué."""
        with self._lock:
            self._durations.append(seconds)
            self._sources[sources] += 1
            self._last = time.time()
            if result is None:
                self._failures += 1
                return
            self._verdicts[result["verdict"]] += 1
            if isinstance(energy_wh, int | float) and not isinstance(energy_wh, bool) \
                    and 0 <= energy_wh < 1000:
                self._energy.append(float(energy_wh))

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            ok = sum(self._verdicts.values())
            durations = sorted(self._durations)
            energy = list(self._energy)
            uptime = time.time() - self._started
            return {
                "depuis_s": round(uptime),
                "depuis": _duree_fr(uptime),
                "predictions": ok + self._failures,
                "reussies": ok,
                "echecs": self._failures,
                "verdicts": dict(self._verdicts),
                "sources": dict(self._sources),
                "taux_abstention": round(100 * self._verdicts["indetermine"] / ok) if ok else None,
                "duree_mediane_s": _quantile(durations, 0.5),
                "duree_p95_s": _quantile(durations, 0.95),
                "energie_moyenne_wh": sum(energy) / len(energy) if energy else None,
                "energie_mesures": len(energy),
                "derniere_il_y_a_s": round(time.time() - self._last) if self._last else None,
            }
