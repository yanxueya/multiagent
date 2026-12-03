"""Build a 10-class dataset by merging legacy concrete and brick labels."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.data.taxonomy_migration import materialize_mineral10_dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Legacy waste11 dataset root")
    parser.add_argument("--output", required=True, help="New mineral10 dataset root")
    parser.add_argument(
        "--include-predict-only",
        action="store_true",
        help="Also hard-link images/predict_only when present",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    manifest = materialize_mineral10_dataset(
        args.source,
        args.output,
        include_predict_only=args.include_predict_only,
    )
    compact = {
        "output_dataset": manifest["output_dataset"],
        "schema_version": manifest["schema_version"],
        "splits": manifest["splits"],
        "mineral10_class_counts": manifest["mineral10_class_counts"],
        "runtime_cutover": manifest["runtime_cutover"],
    }
    print(json.dumps(compact, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
