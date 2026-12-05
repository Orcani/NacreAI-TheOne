import argparse
import json
from pathlib import Path

from nacreai.data.challenge_import import import_challenge_dataset
from nacreai.data.excel_loader import AnnotationImportError
from nacreai.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import challenge CSV/XLSX annotations and conservatively match local images.",
    )
    parser.add_argument(
        "--annotations",
        "--workbook",
        dest="annotations",
        type=Path,
        default=get_settings().challenge_annotations_path,
        help="Organizer-provided UTF-8 CSV or .xlsx annotations file",
    )
    parser.add_argument(
        "--images",
        type=Path,
        default=get_settings().challenge_images_path,
        help="Root directory containing the micro/ and macro/ image folders",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/manifests/nacre_manifest.csv"),
        help="Generated enriched manifest path",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("data/reports/nacre_import_report.json"),
        help="Generated import report path",
    )
    parser.add_argument("--sheet", help="Optional worksheet name; by default all recognized annotation sheets are read")
    args = parser.parse_args()
    try:
        result = import_challenge_dataset(
            args.annotations,
            args.images,
            args.manifest,
            args.report,
            sheet_name=args.sheet,
        )
    except AnnotationImportError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
