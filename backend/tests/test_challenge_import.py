import csv
import json
from pathlib import Path

from openpyxl import Workbook
from PIL import Image

from nacreai.data.challenge_import import import_challenge_dataset
from nacreai.data.excel_loader import WorkbookImportError, load_workbook_annotations
from nacreai.data.modality_detector import detect_modality


def _write_workbook(path: Path, rows: list[list[object]]) -> None:
    workbook = Workbook()
    dictionary = workbook.active
    dictionary.title = "Dictionnaire"
    dictionary.append(["colonne", "description"])
    dictionary.append(["grossissement", "exemple"])
    data = workbook.create_sheet("Images")
    for row in rows:
        data.append(row)
    workbook.save(path)


def test_import_matches_paths_and_preserves_source_values(tmp_path: Path) -> None:
    images = tmp_path / "Images"
    micro = images / "micro" / "lot03_ind1"
    macro = images / "macro" / "lot20_ind1"
    micro.mkdir(parents=True)
    macro.mkdir(parents=True)
    Image.new("RGB", (12, 8), (20, 40, 60)).save(micro / "exact.tif")
    Image.new("RGB", (10, 7), (80, 60, 40)).save(micro / "extension.png")
    Image.new("RGB", (9, 6), (50, 90, 30)).save(macro / "photo.tif")

    workbook_path = tmp_path / "Dataset_nacre.xlsx"
    _write_workbook(workbook_path, [
        [
            "classe", "ordre", "famille", "genre", "espèce", "lot", "individu", "piece",
            "dossier", "sous_dossier", "nom_image", "grossissement",
            "vitesse_obturation_(s)", "angle_illumination", "ouverture", "note_extra",
        ],
        ["Gastropode", "Lepetellida", "Haliotidae", "Haliotis", "Inconnu", 3, 1, "a",
         "micro", "lot03_ind1", "exact.tif", "200x500", None, None, None, "source intacte"],
        ["Gastropode", "Lepetellida", "Haliotidae", "Haliotis", "Inconnu", 3, 1, "b",
         "micro", "lot03_ind1", "extension.jpg", "200x1500", None, None, None, "extension différente"],
        ["Bivalve", "Ostreida", "Inconnu", "Inconnu", "Inconnu", 20, 1, "a",
         "MACRO", "LOT20_IND1", "PHOTO.TIF", None, "1/4", 90, 5.6, "éclairage"],
    ])

    manifest_path = tmp_path / "out" / "nacre_manifest.csv"
    report_path = tmp_path / "reports" / "import.json"
    report = import_challenge_dataset(workbook_path, images, manifest_path, report_path)

    with manifest_path.open(newline="", encoding="utf-8-sig") as file:
        manifest = list(csv.DictReader(file))
    by_name = {row["filename"]: row for row in manifest if row["filename"]}
    assert by_name["exact.tif"]["matching_status"] == "matched_exact"
    assert by_name["extension.png"]["matching_status"] == "matched_normalized"
    assert by_name["extension.png"]["match_method"] == "extension_insensitive_path"
    assert by_name["photo.tif"]["matching_status"] == "matched_normalized"
    assert by_name["photo.tif"]["modality"] == "macro"
    assert by_name["photo.tif"]["modality_source"] == "metadata:dossier+path"
    assert by_name["exact.tif"]["specimen_id"] == "lot:3|individu:1"
    assert by_name["extension.png"]["specimen_id"] == by_name["exact.tif"]["specimen_id"]
    assert by_name["exact.tif"]["espece"] == ""
    assert json.loads(by_name["exact.tif"]["source_metadata_json"])["espèce"] == "Inconnu"
    assert json.loads(by_name["extension.png"]["source_metadata_json"])["note_extra"] == "extension différente"
    assert report["matching_status_counts"]["matched_exact"] == 1
    assert report["matching_status_counts"]["matched_normalized"] == 2
    assert json.loads(report_path.read_text(encoding="utf-8"))["selected_sheets"] == ["Images"]


def test_import_matches_organizer_csv_paths_and_normalizes_headers(tmp_path: Path) -> None:
    image_root = tmp_path / "dataset_etudiants"
    image_dir = image_root / "micro" / "lot03_ind1"
    image_dir.mkdir(parents=True)
    Image.new("RGB", (10, 8), (40, 80, 120)).save(image_dir / "P2g_3-1a_1_200x200.tif")
    annotations_path = image_root / "dataset_nacre_train.csv"
    annotations_path.write_text(
        "classe,ordre,famille,genre,espèce,lot,individu,piece,dossier,sous_dossier,"
        "nom_image,grossissement,vitesse_obturation_(s),angle_illumination,ouverture\n"
        "Gasteropode,Lepetellida,Haliotidae,Haliotis,Inconnu,3,1,a,micro,lot03_ind1,"
        "P2g_3-1a_1_200x200.tif,200x200,,,\n",
        encoding="utf-8-sig",
    )

    report = import_challenge_dataset(
        annotations_path,
        image_root,
        tmp_path / "manifest.csv",
        tmp_path / "report.json",
    )
    with (tmp_path / "manifest.csv").open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))

    assert report["source_type"] == "csv"
    assert report["annotation_row_count"] == 1
    assert report["matched_row_count"] == 1
    assert rows[0]["relative_path"] == "micro/lot03_ind1/P2g_3-1a_1_200x200.tif"
    assert rows[0]["matching_status"] == "matched_exact"
    assert rows[0]["magnification"] == "200x200"
    assert json.loads(rows[0]["source_metadata_json"])["espèce"] == "Inconnu"


def test_import_reports_ambiguous_missing_and_unannotated_images(tmp_path: Path) -> None:
    images = tmp_path / "Images"
    (images / "micro" / "a").mkdir(parents=True)
    (images / "macro" / "b").mkdir(parents=True)
    Image.new("RGB", (5, 5), (10, 20, 30)).save(images / "micro" / "a" / "same.png")
    Image.new("RGB", (5, 5), (30, 20, 10)).save(images / "macro" / "b" / "same.png")
    Image.new("RGB", (5, 5), (90, 20, 10)).save(images / "micro" / "a" / "unlisted.png")
    workbook_path = tmp_path / "metadata.xlsx"
    _write_workbook(workbook_path, [
        ["lot", "individu", "piece", "dossier", "sous_dossier", "nom_image"],
        [3, 1, "a", "", "", "same.png"],
        [3, 2, "a", "micro", "a", "missing.png"],
        [None, None, None, "macro", "b", None],
    ])

    report = import_challenge_dataset(
        workbook_path,
        images,
        tmp_path / "manifest.csv",
        tmp_path / "report.json",
    )
    with (tmp_path / "manifest.csv").open(newline="", encoding="utf-8-sig") as file:
        manifest = list(csv.DictReader(file))

    assert report["ambiguous_row_count"] == 1
    assert report["image_missing_row_count"] == 1
    assert report["unmatched_row_count"] == 1
    assert report["metadata_missing_image_count"] == 1
    assert sum(row["matching_status"] == "matched_ambiguous" for row in manifest) == 3
    assert sum(row["matching_status"] == "metadata_missing" for row in manifest) == 1


def test_import_invalidates_group_ids_when_taxonomy_conflicts(tmp_path: Path) -> None:
    images = tmp_path / "Images"
    image_dir = images / "micro" / "lot03_ind1"
    image_dir.mkdir(parents=True)
    Image.new("RGB", (4, 4), (40, 50, 60)).save(image_dir / "one.png")
    Image.new("RGB", (4, 4), (60, 50, 40)).save(image_dir / "two.png")
    workbook_path = tmp_path / "conflict.xlsx"
    _write_workbook(workbook_path, [
        ["classe", "ordre", "famille", "genre", "espece", "lot", "individu", "dossier", "sous_dossier", "nom_image"],
        ["Gastropode", "Ordre A", "Famille A", "", "", 3, 1, "micro", "lot03_ind1", "one.png"],
        ["Bivalve", "Ordre B", "Famille B", "", "", 3, 1, "micro", "lot03_ind1", "two.png"],
    ])

    report = import_challenge_dataset(
        workbook_path,
        images,
        tmp_path / "manifest.csv",
        tmp_path / "report.json",
    )
    with (tmp_path / "manifest.csv").open(newline="", encoding="utf-8-sig") as file:
        manifest = list(csv.DictReader(file))
    matched_rows = [row for row in manifest if row["image_path"]]

    assert report["group_taxonomy_conflicts"] == ["lot:3|individu:1"]
    assert len(matched_rows) == 2
    assert {row["group_id_status"] for row in matched_rows} == {"taxonomy_conflict"}
    assert {row["group_id"] for row in matched_rows} == {""}


def test_workbook_requires_identifiable_image_annotation_sheet(tmp_path: Path) -> None:
    workbook_path = tmp_path / "invalid.xlsx"
    _write_workbook(workbook_path, [["classe", "ordre"], ["Gastropode", "Ordre A"]])

    try:
        load_workbook_annotations(workbook_path)
    except WorkbookImportError as exc:
        assert "No worksheet" in str(exc)
    else:
        raise AssertionError("Expected an explicit error for a workbook without image annotations")


def test_modality_detection_flags_conflicting_sources() -> None:
    result = detect_modality({"dossier": "macro"}, "micro/lot03_ind1/image.tif")

    assert result == {
        "modality": "unknown",
        "confidence": 0.0,
        "source": "conflict",
        "conflict": True,
    }
