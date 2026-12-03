"""Build a reversible actionable dataset with sequence-disjoint instseg splits.

The source release is never modified.  Only instseg polygons whose oriented
short side is at least ``--min-short-side-640`` are retained.  Other sources
keep their existing split and annotations.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = ROOT / "datasets/waste11_public_nocdw_20260904_v1"
DEFAULT_PLAN = ROOT / "artifacts/instseg_sequence_v2_plan_20260914/all_frames_plan.csv"
DEFAULT_OUTPUT = ROOT / "datasets/waste11_public_actionable_seqsplit_20260914_v1"
CLASS_NAMES = [
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam",
    "metal", "soft_plastic", "hard_plastic", "paperboard", "glass",
]
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


def _source_name(filename: str) -> str:
    return filename.split("_", 1)[0].lower()


def _short_side_at_640(line: str, width: int, height: int) -> float:
    values = [float(value) for value in line.split()]
    points = np.asarray(list(zip(values[1::2], values[2::2])), dtype=np.float32)
    if len(points) < 3:
        return 0.0
    points *= np.asarray([width, height], dtype=np.float32)
    short_side = min(cv2.minAreaRect(points)[1])
    return float(short_side * min(640.0 / width, 640.0 / height))


def _image_for_label(source: Path, split: str, stem: str) -> Path:
    for extension in IMAGE_EXTENSIONS:
        candidate = source / "images" / split / f"{stem}{extension}"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"No image found for {split}/{stem}.txt")


def _sequence_split_map(plan_path: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    with plan_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            match = re.match(r"instseg_(mix\d+)_", row["image"])
            if not match:
                raise ValueError(f"Cannot parse sequence from {row['image']}")
            sequence = match.group(1)
            split = row["new_split"]
            previous = mapping.setdefault(sequence, split)
            if previous != split:
                raise ValueError(f"Sequence {sequence} appears in multiple splits")
    return mapping


def build(source: Path, plan: Path, output: Path, min_short_side_640: float) -> dict:
    if output.exists():
        raise FileExistsError(f"Output already exists: {output}")
    sequence_splits = _sequence_split_map(plan)
    for split in ("train", "val", "test"):
        (output / "images" / split).mkdir(parents=True)
        (output / "labels" / split).mkdir(parents=True)

    stats: dict[str, Counter] = defaultdict(Counter)
    class_stats: dict[tuple[str, str], Counter] = defaultdict(Counter)
    ignored_rows: list[dict] = []
    seen_images: set[str] = set()

    for old_split in ("train", "val", "test"):
        for label_path in sorted((source / "labels" / old_split).glob("*.txt")):
            image_path = _image_for_label(source, old_split, label_path.stem)
            if image_path.name in seen_images:
                raise ValueError(f"Duplicate output image name: {image_path.name}")
            seen_images.add(image_path.name)
            source_name = _source_name(image_path.name)
            new_split = old_split
            if source_name == "instseg":
                match = re.match(r"instseg_(mix\d+)_", image_path.name)
                if not match or match.group(1) not in sequence_splits:
                    raise ValueError(f"Missing sequence assignment: {image_path.name}")
                new_split = sequence_splits[match.group(1)]

            lines = [line.strip() for line in label_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            kept_lines: list[str] = []
            with Image.open(image_path) as image:
                width, height = image.size
            for line_number, line in enumerate(lines, 1):
                class_id = int(float(line.split()[0]))
                class_name = CLASS_NAMES[class_id]
                ignore = False
                short_side_640 = None
                if source_name == "instseg":
                    short_side_640 = _short_side_at_640(line, width, height)
                    ignore = short_side_640 < min_short_side_640
                if ignore:
                    stats[new_split]["ignored_instances"] += 1
                    class_stats[(new_split, class_name)]["ignored"] += 1
                    ignored_rows.append({
                        "old_split": old_split,
                        "new_split": new_split,
                        "image": image_path.name,
                        "label_line": line_number,
                        "class": class_name,
                        "short_side_at_640": f"{short_side_640:.6f}",
                        "reason": f"instseg_short_side_at_640_lt_{min_short_side_640:g}",
                    })
                else:
                    kept_lines.append(line)
                    stats[new_split]["kept_instances"] += 1
                    class_stats[(new_split, class_name)]["kept"] += 1

            shutil.copy2(image_path, output / "images" / new_split / image_path.name)
            label_text = "\n".join(kept_lines)
            if label_text:
                label_text += "\n"
            (output / "labels" / new_split / label_path.name).write_text(label_text, encoding="utf-8")
            stats[new_split]["images"] += 1
            stats[new_split][f"source_{source_name}_images"] += 1
            if not kept_lines:
                stats[new_split]["empty_label_images"] += 1

    yaml_lines = [
        f"path: {output.as_posix()}",
        "train: images/train", "val: images/val", "test: images/test", "names:",
        *[f"  {index}: {name}" for index, name in enumerate(CLASS_NAMES)],
    ]
    (output / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")
    with (output / "ignored_instances.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        fields = ["old_split", "new_split", "image", "label_line", "class", "short_side_at_640", "reason"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(ignored_rows)

    manifest = {
        "status": "materialized_reversible_child_dataset",
        "source_dataset": str(source.resolve()),
        "source_manifest_sha256": hashlib.sha256((source / "manifest.json").read_bytes()).hexdigest(),
        "output_dataset": str(output.resolve()),
        "class_names": CLASS_NAMES,
        "filter": {
            "scope": "instseg instances only",
            "measurement": "minimum side of OpenCV minimum-area rectangle after letterbox scale to 640",
            "rule": f"retain short_side_at_640 >= {min_short_side_640:g}",
            "physical_interpretation": "visual actionability proxy only; not a physical graspability measurement",
        },
        "split_policy": {
            "instseg": "whole mixXX sequences assigned by the frozen sequence plan",
            "other_sources": "preserve source release split",
            "limitation": "sequence isolation reduces frame leakage but is not an external-domain test",
        },
        "stats": {split: dict(stats[split]) for split in ("train", "val", "test")},
        "class_stats": {
            f"{split}/{name}": dict(class_stats[(split, name)])
            for split in ("train", "val", "test") for name in CLASS_NAMES
        },
        "ignored_instances": len(ignored_rows),
        "warnings": [
            "Original v1 was not modified.",
            "Filtering does not correct wrong class names or inaccurate retained masks.",
            "Empty-label images are retained as legitimate negative training examples.",
            "The threshold must be frozen before comparative training and evaluation.",
        ],
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--sequence-plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--min-short-side-640", type=float, default=64.0)
    args = parser.parse_args()
    if args.min_short_side_640 <= 0:
        parser.error("--min-short-side-640 must be positive")
    result = build(args.source, args.sequence_plan, args.output, args.min_short_side_640)
    print(json.dumps({"output": result["output_dataset"], "stats": result["stats"],
                      "ignored_instances": result["ignored_instances"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
