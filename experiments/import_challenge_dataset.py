import argparse
import json
from pathlib import Path

from nacreai.data.challenge_import import import_challenge_dataset
from nacreai.data.excel_loader import WorkbookImportError


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import challenge workbook metadata and conservatively match local images.",
    )
    parser.add_argument("--workbook", type=Path, required=True, help="Organizer-provided .xlsx workbook")
    parser.add_argument("--images", type=Path, required=True, help="Root of the extracted Images directory")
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
            args.workbook,
            args.images,
            args.manifest,
            args.report,
            sheet_name=args.sheet,
        )
    except WorkbookImportError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
