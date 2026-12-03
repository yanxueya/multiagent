"""Restore complete source annotations while retaining a frozen image split."""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from wastekg.data.taxonomy_migration import (
    IMAGE_SUFFIXES, LEGACY_WASTE11_CLASSES, MINERAL10_CLASSES,
    LEGACY_TO_MINERAL10_IDS, remap_yolo_label_text,
)

SPLITS = ("train", "val", "test")


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _index(root: Path) -> dict[str, tuple[str, Path, Path]]:
    result = {}
    for split in SPLITS:
        images = [p for p in (root / "images" / split).iterdir()
                  if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES]
        labels = {p.stem: p for p in (root / "labels" / split).glob("*.txt")}
        if len({p.stem for p in images}) != len(images):
            raise ValueError(f"Duplicate stems: {root}/{split}")
        if {p.stem for p in images} != set(labels):
            raise ValueError(f"Image/label mismatch: {root}/{split}")
        for image in sorted(images):
            if image.stem in result:
                raise ValueError(f"Cross-split duplicate stem: {image.stem}")
            result[image.stem] = (split, image, labels[image.stem])
    return result


def _rows(path: Path) -> list[list[str]]:
    return [line.split() for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()]


def build_full_annotation_dataset(source: Path, split_reference: Path, output: Path) -> dict:
    """Only merge classes; never filter size, edges, geometry, or duplicate rows.

    The reference contributes image partition membership, never training labels.
    Its labels are read solely to audit how many annotations are restored.
    Source/reference must both use the original eleven-class schema.
    """
    source, split_reference, output = map(Path.resolve, (source, split_reference, output))
    if output.exists():
        raise FileExistsError(f"Refusing overwrite: {output}")
    for root in (source, split_reference):
        config = yaml.safe_load((root / "data.yaml").read_text(encoding="utf-8-sig"))
        names = config["names"]
        if isinstance(names, dict):
            names = [value for key, value in sorted(names.items(), key=lambda kv: int(kv[0]))]
        if tuple(names) != LEGACY_WASTE11_CLASSES:
            raise ValueError(f"Unexpected class schema: {root}")
    originals, reference = _index(source), _index(split_reference)
    if set(originals) != set(reference):
        raise ValueError("Source and frozen partition must contain exactly the same images")

    sequence_splits = {}
    planned = []
    # Validate all source/reference pairings before creating an output directory.
    for stem, (old_split, image, label) in originals.items():
        new_split, ref_image, ref_label = reference[stem]
        image_sha = _sha(image)
        if image.name != ref_image.name or image_sha != _sha(ref_image):
            raise ValueError(f"Image identity mismatch: {stem}")
        match = re.match(r"instseg_(mix\d+)_", image.name)
        if image.name.startswith("instseg_"):
            if not match:
                raise ValueError(f"Unrecognised sequence: {stem}")
            seq = match.group(1)
            if sequence_splits.setdefault(seq, new_split) != new_split:
                raise ValueError(f"Sequence leaks across partitions: {seq}")
        elif old_split != new_split:
            raise ValueError(f"Non-sequence source partition changed: {stem}")
        original_rows, reference_rows = _rows(label), _rows(ref_label)
        if Counter(map(tuple, reference_rows)) - Counter(map(tuple, original_rows)):
            raise ValueError(f"Reference rows are not a subset of original annotations: {stem}")
        # Validation also checks class IDs and polygon row structure.
        remap_yolo_label_text(label.read_text(encoding="utf-8-sig"))
        planned.append((stem, old_split, new_split, image, label, image_sha,
                        len(reference_rows), _sha(label)))

    for split in SPLITS:
        (output / "images" / split).mkdir(parents=True)
        (output / "labels" / split).mkdir(parents=True)
    split_stats = {s: {"images": 0, "instances": 0, "reference_instances": 0,
                       "restored_instances": 0, "class_counts": Counter()} for s in SPLITS}
    source_stats = defaultdict(lambda: {"images": 0, "instances": 0, "class_counts": Counter()})
    records = []
    hash_splits = defaultdict(set)
    for stem, old_split, new_split, image, label, image_sha, reference_count, label_sha in planned:
        text = label.read_text(encoding="utf-8-sig")
        mapped, _, counts = remap_yolo_label_text(text)
        out_image = output / "images" / new_split / image.name
        out_label = output / "labels" / new_split / label.name
        os.link(image, out_image)
        out_label.write_text(mapped, encoding="utf-8")
        # Verify serialized outputs, including every coordinate token in row order.
        before, after = _rows(label), _rows(out_label)
        if len(before) != len(after) or any(
            a[1:] != b[1:] or int(b[0]) != LEGACY_TO_MINERAL10_IDS[int(a[0])]
            for a, b in zip(before, after)
        ):
            raise ValueError(f"Round-trip annotation mismatch: {stem}")
        if _sha(label) != label_sha or not os.path.samefile(image, out_image):
            raise ValueError(f"Source changed during materialization: {stem}")
        n = sum(counts.values())
        stat = split_stats[new_split]
        stat["images"] += 1
        stat["instances"] += n
        stat["reference_instances"] += reference_count
        stat["restored_instances"] += n - reference_count
        stat["class_counts"].update({MINERAL10_CLASSES[k]: v for k, v in counts.items()})
        group = image.name.split("_", 1)[0].lower()
        source_stats[group]["images"] += 1
        source_stats[group]["instances"] += n
        source_stats[group]["class_counts"].update({MINERAL10_CLASSES[k]: v for k, v in counts.items()})
        hash_splits[image_sha].add(new_split)
        records.append({"image": image.name, "source_split": old_split, "split": new_split,
                        "image_sha256": image_sha, "source_label_sha256": label_sha,
                        "output_label_sha256": _sha(out_label), "instances": n,
                        "restored_instances": n - reference_count})
    config = {"path": output.as_posix(), "train": "images/train", "val": "images/val",
              "test": "images/test", "names": dict(enumerate(MINERAL10_CLASSES))}
    (output / "data.yaml").write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    manifest = {
        "source": str(source), "split_reference": str(split_reference), "output": str(output),
        "annotation_policy": "all_original_rows; class_merge_only; no_size_or_edge_filter",
        "image_storage": "hardlinks_to_source_do_not_edit_in_place",
        "label_storage": "independent_files",
        "class_mapping": LEGACY_TO_MINERAL10_IDS, "classes": MINERAL10_CLASSES,
        "splits": split_stats, "sources": dict(source_stats),
        "sequence_splits": dict(sorted(sequence_splits.items())),
        "audit": {"images": len(records), "instances": sum(s["instances"] for s in split_stats.values()),
                  "restored_instances": sum(s["restored_instances"] for s in split_stats.values()),
                  "dropped_instances": 0, "changed_polygon_rows": 0,
                  "image_identity_checks": len(records), "row_mapping_checks": "passed",
                  "cross_split_identical_image_hashes": sum(len(v) > 1 for v in hash_splits.values()),
                  "sequence_disjoint": True,
                  "counts_are_raw_annotation_rows": True},
    }
    (output / "image_manifest.json").write_text(json.dumps(records, indent=2), encoding="utf-8")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
