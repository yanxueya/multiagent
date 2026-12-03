"""Build the full-annotation mineral10 dataset without size/edge exclusions."""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.data.full_annotation_dataset import build_full_annotation_dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "datasets/waste11_public_nocdw_20260904_v1")
    parser.add_argument("--split-reference", type=Path, default=ROOT / "datasets/waste11_public_actionable_seqsplit_20260914_v1")
    parser.add_argument("--output", type=Path, default=ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1")
    args = parser.parse_args()
    result = build_full_annotation_dataset(args.source, args.split_reference, args.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
