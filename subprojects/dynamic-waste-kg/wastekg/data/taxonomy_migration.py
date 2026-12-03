"""Create a traceable mineral10 derivative of a legacy waste11 YOLO dataset.

The active runtime now uses ``mineral_aggregate`` in place of the historical
``concrete`` and ``brick`` pair. Existing source datasets, manifests and old
weights remain unchanged so historical experiments stay reproducible.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter, defaultdict
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import yaml


LEGACY_WASTE11_CLASSES: tuple[str, ...] = (
    "concrete",
    "brick",
    "tile",
    "wood",
    "gypsum_board",
    "foam",
    "metal",
    "soft_plastic",
    "hard_plastic",
    "paperboard",
    "glass",
)

MINERAL10_CLASSES: tuple[str, ...] = (
    "mineral_aggregate",
    "tile",
    "wood",
    "gypsum_board",
    "foam",
    "metal",
    "soft_plastic",
    "hard_plastic",
    "paperboard",
    "glass",
)

LEGACY_TO_MINERAL10_IDS: dict[int, int] = {
    0: 0,  # concrete -> mineral_aggregate
    1: 0,  # brick -> mineral_aggregate
    2: 1,
    3: 2,
    4: 3,
    5: 4,
    6: 5,
    7: 6,
    8: 7,
    9: 8,
    10: 9,
}

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalise_names(raw_names: object) -> tuple[str, ...]:
    if isinstance(raw_names, list):
        return tuple(str(item) for item in raw_names)
    if isinstance(raw_names, dict):
        return tuple(str(raw_names[index]) for index in sorted(raw_names, key=lambda value: int(value)))
    raise ValueError("data.yaml must define names as a list or integer-keyed mapping")


def remap_yolo_label_text(text: str) -> tuple[str, Counter[int], Counter[int]]:
    """Remap class IDs while preserving all YOLO segmentation coordinates."""

    output: list[str] = []
    old_counts: Counter[int] = Counter()
    new_counts: Counter[int] = Counter()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        fields = stripped.split()
        try:
            old_id = int(fields[0])
        except ValueError as exc:
            raise ValueError(f"Line {line_number}: invalid YOLO class id {fields[0]!r}") from exc
        if old_id not in LEGACY_TO_MINERAL10_IDS:
            raise ValueError(f"Line {line_number}: class id {old_id} is outside the legacy 11-class schema")
        if len(fields) < 7 or len(fields) % 2 == 0:
            raise ValueError(f"Line {line_number}: expected a YOLO polygon row, got {len(fields)} fields")
        new_id = LEGACY_TO_MINERAL10_IDS[old_id]
        output.append(" ".join([str(new_id), *fields[1:]]))
        old_counts[old_id] += 1
        new_counts[new_id] += 1
    result = "\n".join(output)
    if output:
        result += "\n"
    return result, old_counts, new_counts


def _source_group(filename: str) -> str:
    lowered = filename.lower()
    for prefix in ("codd_", "instseg_", "glassdebris_", "lab_"):
        if lowered.startswith(prefix):
            return prefix[:-1]
    return "other"


def _images_by_stem(directory: Path) -> dict[str, Path]:
    images: dict[str, Path] = {}
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if path.stem in images:
            raise ValueError(f"Duplicate image stem in {directory}: {path.stem}")
        images[path.stem] = path
    return images


def _counter_names(counter: Counter[int], names: tuple[str, ...]) -> dict[str, int]:
    return {names[index]: int(counter[index]) for index in range(len(names)) if counter[index]}


def materialize_mineral10_dataset(
    source_root: Path | str,
    output_root: Path | str,
    *,
    splits: Iterable[str] = ("train", "val", "test"),
    include_predict_only: bool = False,
) -> dict:
    """Build an immutable 10-class derivative using hard-linked images.

    Label files are rewritten. Image files are hard-linked where supported, so
    the derivative consumes almost no additional image storage while retaining
    normal filesystem paths for Ultralytics.
    """

    source_root = Path(source_root).resolve()
    output_root = Path(output_root).resolve()
    if not source_root.is_dir():
        raise FileNotFoundError(source_root)
    if output_root.exists():
        raise FileExistsError(f"Output already exists; refusing overwrite: {output_root}")
    source_yaml = source_root / "data.yaml"
    if not source_yaml.is_file():
        raise FileNotFoundError(source_yaml)
    source_config = yaml.safe_load(source_yaml.read_text(encoding="utf-8-sig"))
    source_names = _normalise_names(source_config.get("names"))
    if source_names != LEGACY_WASTE11_CLASSES:
        raise ValueError(
            "Source class schema does not match the expected legacy waste11 order: "
            f"{source_names!r}"
        )

    requested_splits = list(splits)
    if include_predict_only and (source_root / "images" / "predict_only").is_dir():
        requested_splits.append("predict_only")

    output_root.parent.mkdir(parents=True, exist_ok=True)
    old_total: Counter[int] = Counter()
    new_total: Counter[int] = Counter()
    by_source_old: dict[str, Counter[int]] = defaultdict(Counter)
    split_stats: dict[str, dict] = {}

    # Build directly at the new, previously non-existent path. A deeper
    # temporary path pushes several public image names beyond Windows MAX_PATH.
    output_root.mkdir()
    with nullcontext(output_root) as staging:
        hardlinks = 0
        labels_written = 0

        for split in requested_splits:
            source_images_dir = source_root / "images" / split
            if not source_images_dir.is_dir():
                raise FileNotFoundError(source_images_dir)
            images = _images_by_stem(source_images_dir)
            target_images_dir = staging / "images" / split
            target_images_dir.mkdir(parents=True)
            for image_path in images.values():
                os.link(image_path, target_images_dir / image_path.name)
                hardlinks += 1

            if split == "predict_only":
                split_stats[split] = {"images": len(images), "labels": 0, "instances": 0}
                continue

            source_labels_dir = source_root / "labels" / split
            if not source_labels_dir.is_dir():
                raise FileNotFoundError(source_labels_dir)
            labels = {path.stem: path for path in sorted(source_labels_dir.glob("*.txt"))}
            if set(images) != set(labels):
                missing_labels = sorted(set(images) - set(labels))[:5]
                missing_images = sorted(set(labels) - set(images))[:5]
                raise ValueError(
                    f"Image/label mismatch in {split}: missing_labels={missing_labels}, "
                    f"missing_images={missing_images}"
                )
            target_labels_dir = staging / "labels" / split
            target_labels_dir.mkdir(parents=True)
            split_old: Counter[int] = Counter()
            split_new: Counter[int] = Counter()
            for stem, label_path in labels.items():
                remapped, old_counts, new_counts = remap_yolo_label_text(
                    label_path.read_text(encoding="utf-8-sig")
                )
                (target_labels_dir / label_path.name).write_text(remapped, encoding="utf-8")
                labels_written += 1
                split_old.update(old_counts)
                split_new.update(new_counts)
                old_total.update(old_counts)
                new_total.update(new_counts)
                by_source_old[_source_group(images[stem].name)].update(old_counts)
            split_stats[split] = {
                "images": len(images),
                "labels": len(labels),
                "instances": int(sum(split_new.values())),
                "legacy_class_counts": _counter_names(split_old, LEGACY_WASTE11_CLASSES),
                "mineral10_class_counts": _counter_names(split_new, MINERAL10_CLASSES),
            }

        config = {
            "path": output_root.as_posix(),
            "train": "images/train",
            "val": "images/val",
            "test": "images/test",
            "names": {index: name for index, name in enumerate(MINERAL10_CLASSES)},
        }
        (staging / "data.yaml").write_text(
            yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
        mapping = [
            {
                "legacy_id": old_id,
                "legacy_class": LEGACY_WASTE11_CLASSES[old_id],
                "mineral10_id": new_id,
                "mineral10_class": MINERAL10_CLASSES[new_id],
            }
            for old_id, new_id in LEGACY_TO_MINERAL10_IDS.items()
        ]
        manifest = {
            "schema_version": "mineral10-v1",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_dataset": str(source_root),
            "source_data_yaml_sha256": _sha256(source_yaml),
            "output_dataset": str(output_root),
            "derivation": "Merge legacy concrete and brick into mineral_aggregate; shift remaining IDs.",
            "images": "Hard links to the source dataset; source images are not duplicated or modified.",
            "labels": "New files with remapped class IDs; polygon coordinates are byte-token equivalent.",
            "mapping": mapping,
            "splits": split_stats,
            "legacy_class_counts": _counter_names(old_total, LEGACY_WASTE11_CLASSES),
            "mineral10_class_counts": _counter_names(new_total, MINERAL10_CLASSES),
            "legacy_counts_by_source": {
                source: _counter_names(counts, LEGACY_WASTE11_CLASSES)
                for source, counts in sorted(by_source_old.items())
            },
            "hardlinked_images": hardlinks,
            "rewritten_labels": labels_written,
            "runtime_cutover": "mineral10_runtime_active",
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return manifest


__all__ = [
    "LEGACY_TO_MINERAL10_IDS",
    "LEGACY_WASTE11_CLASSES",
    "MINERAL10_CLASSES",
    "materialize_mineral10_dataset",
    "remap_yolo_label_text",
]
