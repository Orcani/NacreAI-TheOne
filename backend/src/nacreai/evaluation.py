from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupKFold

try:
    from sklearn.model_selection import StratifiedGroupKFold
except ImportError:  # pragma: no cover - used only with older scikit-learn
    StratifiedGroupKFold = None


def grouped_cross_validation_splits(
    groups: np.ndarray,
    group_labels: Mapping[str, str],
    folds: int,
    seed: int,
) -> tuple[str, list[tuple[np.ndarray, np.ndarray]]]:
    unique_groups = np.asarray(sorted(group_labels))
    group_targets = np.asarray([group_labels[group] for group in unique_groups])
    group_features = np.zeros((len(unique_groups), 1), dtype=np.float32)
    if StratifiedGroupKFold is None:
        splitter = GroupKFold(n_splits=folds)
        method = "GroupKFold"
    else:
        splitter = StratifiedGroupKFold(n_splits=folds, shuffle=True, random_state=seed)
        method = "StratifiedGroupKFold"

    splits = []
    for train_group_indices, validation_group_indices in splitter.split(
        group_features, group_targets, unique_groups,
    ):
        train_groups = unique_groups[train_group_indices]
        validation_groups = unique_groups[validation_group_indices]
        splits.append((
            np.flatnonzero(np.isin(groups, train_groups)),
            np.flatnonzero(np.isin(groups, validation_groups)),
        ))
    return method, splits


def calculate_metrics(
    actual: list[str], predicted: list[str], labels: list[str],
) -> dict[str, Any]:
    return {
        "accuracy": float(accuracy_score(actual, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, predicted)),
        "macro_precision": float(precision_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(actual, predicted, labels=labels, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(actual, predicted, labels=labels, average="weighted", zero_division=0)),
        "per_class": classification_report(
            actual, predicted, labels=labels, output_dict=True, zero_division=0,
        ),
    }


def aggregate_specimen_predictions(
    actual: list[str], predicted: list[str], groups: list[str],
) -> tuple[list[str], list[str]]:
    group_actual: dict[str, str] = {}
    group_predictions: dict[str, Counter[str]] = defaultdict(Counter)
    for label, prediction, group in zip(actual, predicted, groups, strict=True):
        group_actual[group] = label
        group_predictions[group][prediction] += 1
    specimen_ids = sorted(group_actual)
    specimen_actual = [group_actual[group] for group in specimen_ids]
    specimen_predicted = [
        sorted(group_predictions[group].items(), key=lambda item: (-item[1], item[0]))[0][0]
        for group in specimen_ids
    ]
    return specimen_actual, specimen_predicted
