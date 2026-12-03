import argparse
import json
from pathlib import Path

from nacreai.audit import run_audit
from nacreai.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit local image files without modifying source data.")
    parser.add_argument("--data", type=Path, default=Path("data/raw"), help="Directory containing authorized raw images")
    parser.add_argument("--reports", type=Path, default=Path("data/reports"), help="Output directory for audit reports")
    parser.add_argument("--max-image-pixels", type=int, default=get_settings().max_image_pixels)
    args = parser.parse_args()
    if args.max_image_pixels <= 0:
        parser.error("--max-image-pixels must be positive")
    result = run_audit(args.data, args.reports, args.max_image_pixels)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

