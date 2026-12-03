import argparse
import json
from pathlib import Path

from nacreai.baselines import ExperimentInputError, run_grouped_baselines
from nacreai.config import get_settings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run CPU-first baseline models with specimen-grouped holdout and cross-validation.",
    )
    parser.add_argument("--manifest", type=Path, required=True, help="Reviewed CSV with image_path,specimen_id,label")
    parser.add_argument("--images", type=Path, default=Path("data/raw"), help="Root directory for relative image paths")
    parser.add_argument("--output", type=Path, default=Path("artifacts/experiments"))
    parser.add_argument(
        "--features",
        choices=("color", "texture", "frequency", "fusion", "micro_patch"),
        default="fusion",
    )
    parser.add_argument(
        "--modality",
        choices=("all", "micro", "macro"),
        default="all",
        help="Optionally evaluate only reviewed rows from one image modality",
    )
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--cv-folds", type=int, default=5, help="Grouped CV folds; CV is skipped if any class has too few specimens")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-image-pixels", type=int, default=get_settings().max_image_pixels)
    args = parser.parse_args()
    try:
        result = run_grouped_baselines(
            args.manifest,
            args.images,
            args.output,
            family=args.features,
            modality=args.modality,
            test_size=args.test_size,
            seed=args.seed,
            max_pixels=args.max_image_pixels,
            cv_folds=args.cv_folds,
        )
    except ExperimentInputError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
