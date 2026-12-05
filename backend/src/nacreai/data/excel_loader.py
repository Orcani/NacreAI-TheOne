import csv
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


class AnnotationImportError(ValueError):
    """Raised when organizer annotations cannot be interpreted safely."""


WorkbookImportError = AnnotationImportError


KNOWN_COLUMNS = {
    "lot",
    "individu",
    "piece",
    "dossier",
    "sous_dossier",
    "nom_image",
    "classe",
    "ordre",
    "famille",
    "genre",
    "espece",
    "grossissement",
    "vitesse_obturation_s",
    "angle_illumination",
    "ouverture",
    "zone",
}


@dataclass(frozen=True)
class AnnotationRow:
    row_id: str
    sheet_name: str
    source_row: int
    original_values: dict[str, Any]
    normalized_values: dict[str, str]


@dataclass(frozen=True)
class WorkbookAnnotations:
    rows: list[AnnotationRow]
    report: dict[str, Any]


def _load_csv_annotations(annotation_path: Path) -> WorkbookAnnotations:
    with annotation_path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        original_headers = next(reader, None)
        if not original_headers:
            raise WorkbookImportError("Annotation CSV is empty")
        canonical_headers = [
            normalize_header(value, index + 1)
            for index, value in enumerate(original_headers)
        ]
        if len(canonical_headers) != len(set(canonical_headers)):
            duplicates = sorted({name for name in canonical_headers if canonical_headers.count(name) > 1})
            raise WorkbookImportError(
                f"Annotation CSV has duplicate normalized column names: {', '.join(duplicates)}"
            )
        if "nom_image" not in canonical_headers or not {
            "dossier", "sous_dossier", "lot", "individu",
        }.intersection(canonical_headers):
            raise WorkbookImportError(
                "Annotation CSV must include nom_image and an identifying column such as "
                "dossier, sous_dossier, lot, or individu"
            )

        rows: list[AnnotationRow] = []
        for source_row, values in enumerate(reader, start=2):
            if not any(value.strip() for value in values):
                continue
            padded_values = values[:len(canonical_headers)]
            padded_values.extend([""] * (len(canonical_headers) - len(padded_values)))
            original = {
                str(original_headers[index] or f"unnamed_{index + 1}").strip(): value
                for index, value in enumerate(padded_values)
            }
            normalized = {
                canonical_headers[index]: normalize_value(value)
                for index, value in enumerate(padded_values)
            }
            rows.append(AnnotationRow(
                row_id=f"CSV:{source_row}",
                sheet_name="CSV",
                source_row=source_row,
                original_values=original,
                normalized_values=normalized,
            ))

    if not rows:
        raise WorkbookImportError("Annotation CSV contains no data rows")
    return WorkbookAnnotations(
        rows=rows,
        report={
            "annotation_file": annotation_path.name,
            "source_type": "csv",
            "source_tables": [annotation_path.name],
            "annotation_row_count": len(rows),
            "unexpected_columns": sorted(set(canonical_headers) - KNOWN_COLUMNS),
            "missing_image_name_rows": sum(not row.normalized_values.get("nom_image") for row in rows),
            "missing_lot_or_individual_rows": sum(
                not row.normalized_values.get("lot") or not row.normalized_values.get("individu")
                for row in rows
            ),
        },
    )


def normalize_header(value: Any, position: int) -> str:
    if value is None or not str(value).strip():
        return f"unnamed_{position}"
    decomposed = unicodedata.normalize("NFKD", str(value))
    ascii_value = decomposed.encode("ascii", "ignore").decode("ascii").casefold()
    normalized = re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")
    aliases = {
        "vitesse_obturation": "vitesse_obturation_s",
        "vitesse_obturation_sec": "vitesse_obturation_s",
        "vitesse_obturation_seconds": "vitesse_obturation_s",
    }
    return aliases.get(normalized, normalized or f"unnamed_{position}")


def normalize_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _json_value(value: Any) -> str | int | float | bool | None:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return str(value)


def _find_header(sheet: Any) -> tuple[int, list[Any], list[str]] | None:
    max_rows = min(sheet.max_row or 30, 30)
    candidates: list[tuple[int, int, list[Any], list[str]]] = []
    for row_number, values in enumerate(
        sheet.iter_rows(min_row=1, max_row=max_rows, values_only=True),
        start=1,
    ):
        original_headers = list(values)
        canonical = [normalize_header(value, index + 1) for index, value in enumerate(original_headers)]
        if "nom_image" not in canonical:
            continue
        path_columns = {"dossier", "sous_dossier", "lot", "individu"}
        if not path_columns.intersection(canonical):
            continue
        score = len(KNOWN_COLUMNS.intersection(canonical))
        candidates.append((score, row_number, original_headers, canonical))
    if not candidates:
        return None
    candidates.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    _, row_number, original_headers, canonical = candidates[0]
    if len(canonical) != len(set(canonical)):
        duplicates = sorted({name for name in canonical if canonical.count(name) > 1})
        raise WorkbookImportError(
            f"Worksheet {sheet.title!r} has duplicate normalized column names: {', '.join(duplicates)}"
        )
    return row_number, original_headers, canonical


def load_workbook_annotations(
    workbook_path: Path,
    *,
    sheet_name: str | None = None,
) -> WorkbookAnnotations:
    if not workbook_path.is_file():
        raise WorkbookImportError(f"Annotation file does not exist: {workbook_path}")
    if workbook_path.suffix.casefold() == ".csv":
        if sheet_name:
            raise WorkbookImportError("A worksheet cannot be selected from a CSV annotation file")
        try:
            return _load_csv_annotations(workbook_path)
        except UnicodeDecodeError as exc:
            raise WorkbookImportError(f"Could not decode annotation CSV as UTF-8: {exc}") from exc
    if workbook_path.suffix.casefold() != ".xlsx":
        raise WorkbookImportError("Annotation file must be a UTF-8 CSV or an .xlsx workbook")

    try:
        workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    except Exception as exc:
        raise WorkbookImportError(f"Could not open workbook: {exc}") from exc

    rows: list[AnnotationRow] = []
    sheet_reports: list[dict[str, Any]] = []
    unexpected_columns: set[str] = set()
    selected_sheets: list[str] = []
    try:
        if sheet_name and sheet_name not in workbook.sheetnames:
            raise WorkbookImportError(f"Worksheet {sheet_name!r} is not present in the workbook")

        for sheet in workbook.worksheets:
            header = _find_header(sheet)
            if header is None:
                sheet_reports.append({
                    "name": sheet.title,
                    "selected": False,
                    "rows_read": 0,
                    "reason": "No image annotation header found",
                })
                continue
            if sheet_name and sheet.title != sheet_name:
                sheet_reports.append({
                    "name": sheet.title,
                    "selected": False,
                    "rows_read": 0,
                    "reason": "A different worksheet was explicitly selected",
                })
                continue

            header_row, original_headers, canonical_headers = header
            selected_sheets.append(sheet.title)
            unexpected_columns.update(set(canonical_headers) - KNOWN_COLUMNS)
            row_count = 0
            for source_row, values in enumerate(
                sheet.iter_rows(min_row=header_row + 1, values_only=True),
                start=header_row + 1,
            ):
                if not any(value is not None and str(value).strip() for value in values):
                    continue
                padded_values = list(values[:len(canonical_headers)])
                padded_values.extend([None] * (len(canonical_headers) - len(padded_values)))
                original = {
                    str(original_headers[index] or f"unnamed_{index + 1}").strip(): _json_value(value)
                    for index, value in enumerate(padded_values)
                }
                normalized = {
                    canonical_headers[index]: normalize_value(value)
                    for index, value in enumerate(padded_values)
                }
                row_count += 1
                rows.append(AnnotationRow(
                    row_id=f"{sheet.title}:{source_row}",
                    sheet_name=sheet.title,
                    source_row=source_row,
                    original_values=original,
                    normalized_values=normalized,
                ))
            sheet_reports.append({
                "name": sheet.title,
                "selected": True,
                "header_row": header_row,
                "columns": canonical_headers,
                "rows_read": row_count,
                "reason": "Image annotation table",
            })
    finally:
        workbook.close()

    if not selected_sheets:
        raise WorkbookImportError(
            "No worksheet with an image name and identifying columns was found; "
            "expected columns such as nom_image, dossier, and sous_dossier"
        )
    if not rows:
        raise WorkbookImportError("The selected annotation worksheet(s) contain no data rows")

    report = {
        "workbook": workbook_path.name,
        "annotation_file": workbook_path.name,
        "source_type": "xlsx",
        "worksheets": sheet_reports,
        "selected_sheets": selected_sheets,
        "annotation_row_count": len(rows),
        "unexpected_columns": sorted(unexpected_columns),
        "missing_image_name_rows": sum(not row.normalized_values.get("nom_image") for row in rows),
        "missing_lot_or_individual_rows": sum(
            not row.normalized_values.get("lot") or not row.normalized_values.get("individu")
            for row in rows
        ),
    }
    return WorkbookAnnotations(rows=rows, report=report)


def load_annotations(
    annotation_path: Path,
    *,
    sheet_name: str | None = None,
) -> WorkbookAnnotations:
    return load_workbook_annotations(annotation_path, sheet_name=sheet_name)
