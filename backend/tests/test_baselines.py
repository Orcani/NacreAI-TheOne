import csv

import pytest
from PIL import Image

from nacreai.baselines import ExperimentInputError, run_grouped_baselines


def test_baselines_split_all_images_by_specimen_and_record_metrics(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "reviewed_manifest.csv"
    rows = []
    for label, color in (("class-a", (220, 40, 40)), ("class-b", (30, 50, 220))):
        for specimen_number in range(4):
            specimen_id = f"{label}-{specimen_number}"
            for angle in range(2):
                relative_path = f"{specimen_id}-{angle}.png"
                varied_color = (color[0] - specimen_number, color[1], color[2] + specimen_number)
                Image.new("RGB", (20, 20), color=varied_color).save(image_root / relative_path)
                rows.append({
                    "image_path": relative_path,
                    "specimen_id": specimen_id,
                    "label": label,
                })
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerows(rows)

    result = run_grouped_baselines(
        manifest_path,
        image_root,
        tmp_path / "experiments",
        family="color",
        test_size=0.25,
        seed=42,
        cv_folds=3,
    )

    assert result["image_count"] == 16
    assert result["specimen_count"] == 8
    assert result["split"]["specimen_overlap_count"] == 0
    assert result["split"]["train_specimen_count"] + result["split"]["test_specimen_count"] == 8
    assert result["cross_validation"]["status"] == "complete"
    assert result["cross_validation"]["method"] == "StratifiedGroupKFold"
    assert result["cross_validation"]["fold_count"] == 3
    assert result["cross_validation"]["specimen_overlap_count"] == 0
    assert all(fold["specimen_overlap_count"] == 0 for fold in result["cross_validation"]["folds"])
    assert all(
        set(fold["validation_class_counts"]) == {"class-a", "class-b"}
        for fold in result["cross_validation"]["folds"]
    )
    assert set(result["models"]) == {
        "dummy_majority", "svm_linear", "svm_rbf", "logistic_regression", "random_forest",
    }
    assert all("specimen_level" in model for model in result["models"].values())
    assert all("cross_validation" in model for model in result["models"].values())
    repeated = run_grouped_baselines(
        manifest_path,
        image_root,
        tmp_path / "experiments",
        family="color",
        test_size=0.25,
        seed=42,
        cv_folds=3,
    )
    assert repeated["experiment_id"] != result["experiment_id"]
    assert repeated["split"] == result["split"]
    assert repeated["cross_validation"]["folds"] == result["cross_validation"]["folds"]
    for model_name in result["models"]:
        assert repeated["models"][model_name]["image_level"] == result["models"][model_name]["image_level"]
        assert repeated["models"][model_name]["cross_validation"] == result["models"][model_name]["cross_validation"]
    assert len(list((tmp_path / "experiments").glob("*.json"))) == 2


def test_baselines_skip_cross_validation_when_class_group_count_is_too_small(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "manifest.csv"
    rows = []
    for label, color in (("class-a", (220, 40, 40)), ("class-b", (30, 50, 220))):
        for specimen_number in range(2):
            relative_path = f"{label}-{specimen_number}.png"
            varied_color = (color[0] - specimen_number, color[1], color[2] + specimen_number)
            Image.new("RGB", (12, 12), color=varied_color).save(image_root / relative_path)
            rows.append({
                "image_path": relative_path,
                "specimen_id": f"{label}-{specimen_number}",
                "label": label,
            })
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerows(rows)

    result = run_grouped_baselines(
        manifest_path,
        image_root,
        tmp_path / "experiments",
        family="color",
        test_size=0.5,
        seed=42,
        cv_folds=3,
    )

    assert result["cross_validation"]["status"] == "skipped"
    assert "at least 3 distinct specimens" in result["cross_validation"]["reason"]
    assert result["models"]["svm_linear"]["cross_validation"]["status"] == "skipped"


def test_cross_validation_stratifies_specimens_not_image_counts(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "manifest.csv"
    rows = []
    for label, color in (("class-a", (220, 40, 40)), ("class-b", (30, 50, 220))):
        for specimen_number in range(5):
            specimen_id = f"{label}-{specimen_number}"
            image_count = 20 if label == "class-a" and specimen_number == 0 else 1
            for image_number in range(image_count):
                relative_path = f"{specimen_id}-{image_number}.png"
                varied_color = (
                    (color[0] - specimen_number * 10, color[1] + image_number, color[2])
                    if label == "class-a"
                    else (color[0] + specimen_number, color[1], color[2] - image_number)
                )
                Image.new("RGB", (12, 12), color=varied_color).save(image_root / relative_path)
                rows.append({
                    "image_path": relative_path,
                    "specimen_id": specimen_id,
                    "label": label,
                })
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerows(rows)

    result = run_grouped_baselines(
        manifest_path,
        image_root,
        tmp_path / "experiments",
        family="color",
        test_size=0.25,
        seed=42,
        cv_folds=5,
    )

    assert result["cross_validation"]["status"] == "complete"
    assert all(
        set(fold["validation_class_counts"]) == {"class-a", "class-b"}
        for fold in result["cross_validation"]["folds"]
    )


def test_baselines_reject_holdout_when_a_class_has_only_one_specimen(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    rows = []
    for label, color in (("class-a", (220, 40, 40)), ("class-b", (30, 50, 220))):
        relative_path = f"{label}.png"
        Image.new("RGB", (12, 12), color=color).save(image_root / relative_path)
        rows.append({"image_path": relative_path, "specimen_id": label, "label": label})
    manifest_path = tmp_path / "manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ExperimentInputError, match="at least two distinct specimens per class"):
        run_grouped_baselines(manifest_path, image_root, tmp_path / "experiments")


def test_baselines_reject_exact_duplicates_across_specimens(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    image = Image.new("RGB", (20, 20), color=(100, 120, 140))
    image.save(image_root / "one.png")
    image.save(image_root / "copy.png")
    manifest_path = tmp_path / "manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerows([
            {"image_path": "one.png", "specimen_id": "specimen-1", "label": "class-a"},
            {"image_path": "copy.png", "specimen_id": "specimen-2", "label": "class-b"},
        ])

    with pytest.raises(ExperimentInputError, match="exact image duplicate"):
        run_grouped_baselines(manifest_path, image_root, tmp_path / "experiments")


def test_micro_patch_baseline_filters_to_reviewed_micrographs(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "manifest.csv"
    rows = []
    for label, color in (("class-a", (220, 40, 40)), ("class-b", (30, 50, 220))):
        for specimen_number in range(4):
            specimen_id = f"{label}-{specimen_number}"
            for modality, adjustment in (("micro", 0), ("macro", 10)):
                relative_path = f"{specimen_id}-{modality}.png"
                varied_color = (color[0] - specimen_number, color[1] + adjustment, color[2])
                Image.new("RGB", (24, 24), color=varied_color).save(image_root / relative_path)
                rows.append({
                    "image_path": relative_path,
                    "specimen_id": specimen_id,
                    "label": label,
                    "modality": modality,
                })
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label", "modality"))
        writer.writeheader()
        writer.writerows(rows)

    result = run_grouped_baselines(
        manifest_path,
        image_root,
        tmp_path / "experiments",
        family="micro_patch",
        modality="micro",
        test_size=0.25,
        cv_folds=2,
    )

    assert result["feature_family"] == "micro_patch"
    assert result["modality_filter"] == "micro"
    assert result["input_modality_counts"] == {"macro": 8, "micro": 8}
    assert result["excluded_modality_count"] == 8
    assert result["image_count"] == 8
    assert result["specimen_count"] == 8
    assert result["feature_count"] > 0


def test_micro_patch_and_modality_filter_require_micro_metadata(tmp_path) -> None:
    image_root = tmp_path / "images"
    image_root.mkdir()
    manifest_path = tmp_path / "manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=("image_path", "specimen_id", "label"))
        writer.writeheader()
        writer.writerow({"image_path": "one.png", "specimen_id": "one", "label": "class-a"})

    with pytest.raises(ExperimentInputError, match="requires modality='micro'"):
        run_grouped_baselines(
            manifest_path,
            image_root,
            tmp_path / "experiments",
            family="micro_patch",
        )

    with pytest.raises(ExperimentInputError, match="modality column"):
        run_grouped_baselines(
            manifest_path,
            image_root,
            tmp_path / "experiments",
            modality="micro",
        )
