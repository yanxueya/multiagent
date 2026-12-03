"""Prepare deterministic mineral10 public/laboratory mixed fine-tuning lists."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.data.taxonomy_migration import IMAGE_SUFFIXES, MINERAL10_CLASSES


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def label_path(image_path: Path) -> Path:
    return image_path.parents[2] / "labels" / image_path.parent.name / f"{image_path.stem}.txt"


def class_ids(image_path: Path) -> set[int]:
    return {
        int(line.split()[0])
        for line in label_path(image_path).read_text(encoding="utf-8-sig").splitlines()
        if line.strip()
    }


def class_counts(image_paths: list[Path]) -> Counter[int]:
    counts: Counter[int] = Counter()
    for image_path in image_paths:
        for line in label_path(image_path).read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                counts[int(line.split()[0])] += 1
    return counts


def named_counts(counts: Counter[int]) -> dict[str, int]:
    return {
        MINERAL10_CLASSES[class_id]: int(counts[class_id])
        for class_id in range(len(MINERAL10_CLASSES))
        if counts[class_id]
    }


def source_name(image_path: Path) -> str:
    name = image_path.name.lower()
    if name.startswith("codd_"):
        return "codd"
    if name.startswith("instseg_"):
        return "instseg"
    if name.startswith("glassdebris_"):
        return "glassdebris"
    if name.startswith("lab_"):
        return "lab"
    return "other"


def images(root: Path, split: str) -> list[Path]:
    return sorted(
        path.resolve()
        for path in (root / "images" / split).iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def select_with_class_coverage(pool: list[Path], count: int, rng: random.Random) -> list[Path]:
    if count > len(pool):
        raise ValueError(f"Requested {count} images from a pool of {len(pool)}")
    shuffled = list(pool)
    rng.shuffle(shuffled)
    chosen: list[Path] = []
    covered: set[int] = set()
    for class_id in range(len(MINERAL10_CLASSES)):
        if class_id in covered:
            continue
        candidate = next((path for path in shuffled if class_id in class_ids(path)), None)
        if candidate is None:
            raise ValueError(f"Public training pool does not contain class id {class_id}")
        if candidate not in chosen:
            chosen.append(candidate)
            covered.update(class_ids(candidate))
    chosen.extend(path for path in shuffled if path not in chosen)
    return chosen[:count]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--public",
        default=str(ROOT / "datasets" / "waste10_public_full_seqsplit_20260922_v1"),
    )
    parser.add_argument(
        "--lab",
        default=str(ROOT / "datasets" / "waste10_lab_mineral_20260921_v1"),
    )
    parser.add_argument(
        "--output",
        default=str(ROOT / "datasets" / "waste10_mixed_full_ft_20260923_v1"),
    )
    parser.add_argument("--public-train-count", type=int, default=167)
    parser.add_argument("--public-val-count", type=int, default=36)
    parser.add_argument("--lab-repetitions", type=int, default=3)
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    public = Path(args.public).resolve()
    lab = Path(args.lab).resolve()
    output = Path(args.output).resolve()
    if output.exists():
        raise FileExistsError(f"Output already exists; refusing overwrite: {output}")

    rng = random.Random(args.seed)
    public_train = select_with_class_coverage(
        images(public, "train"), args.public_train_count, rng
    )
    public_val_pool = images(public, "val")
    rng.shuffle(public_val_pool)
    public_val = public_val_pool[: args.public_val_count]
    lab_train = images(lab, "train")
    lab_val = images(lab, "val")
    train_entries = public_train + lab_train * args.lab_repetitions
    val_entries = public_val + lab_val

    heldout = images(public, "val") + images(public, "test") + images(lab, "val") + images(lab, "test")
    heldout_hashes = {sha256(path) for path in heldout}
    if any(sha256(path) in heldout_hashes for path in set(train_entries)):
        raise ValueError("Exact image overlap detected between mixed train and held-out splits")
    if set().union(*(class_ids(path) for path in public_train)) != set(range(len(MINERAL10_CLASSES))):
        raise ValueError("Selected public training subset does not cover all mineral10 classes")

    public_train_counts = class_counts(public_train)
    lab_train_counts = class_counts(lab_train)
    effective_lab_counts = Counter(
        {class_id: count * args.lab_repetitions for class_id, count in lab_train_counts.items()}
    )
    effective_train_counts = public_train_counts + effective_lab_counts

    output.mkdir(parents=True)
    (output / "train.txt").write_text(
        "\n".join(path.as_posix() for path in train_entries) + "\n", encoding="utf-8"
    )
    (output / "val.txt").write_text(
        "\n".join(path.as_posix() for path in val_entries) + "\n", encoding="utf-8"
    )
    (output / "val_public_sample.txt").write_text(
        "\n".join(path.as_posix() for path in public_val) + "\n", encoding="utf-8"
    )
    (output / "val_lab.txt").write_text(
        "\n".join(path.as_posix() for path in lab_val) + "\n", encoding="utf-8"
    )
    config_common = {
        "path": output.as_posix(),
        "train": (output / "train.txt").as_posix(),
        "names": {index: name for index, name in enumerate(MINERAL10_CLASSES)},
    }
    configs = {
        "data.yaml": {**config_common, "val": (output / "val.txt").as_posix()},
        "data_labval.yaml": {**config_common, "val": (output / "val_lab.txt").as_posix()},
        "data_publicval_sample.yaml": {
            **config_common,
            "val": (output / "val_public_sample.txt").as_posix(),
        },
    }
    for filename, config in configs.items():
        (output / filename).write_text(
            yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
    manifest = {
        "schema_version": "mineral10-full-mixed-ft-v1",
        "status": "prepared_not_trained",
        "seed": args.seed,
        "public_dataset": str(public),
        "lab_dataset": str(lab),
        "initialization": "Use the selected best.pt from the new mineral10 public baseline A.",
        "public_train_unique_images": len(public_train),
        "lab_train_unique_images": len(lab_train),
        "lab_repetitions": args.lab_repetitions,
        "unique_train_images": len(set(train_entries)),
        "train_entries_per_epoch": len(train_entries),
        "public_val_images": len(public_val),
        "lab_val_images": len(lab_val),
        "validation_images": len(val_entries),
        "recommended_training_yaml": str(output / "data_labval.yaml"),
        "checkpoint_selection": "Train against lab val for target-domain progress, save every 5 epochs, then select the final C checkpoint by separate full public-val and lab-val evaluation. Do not report the training best.pt as the final two-domain model without that post-hoc check.",
        "public_train_source_images": dict(sorted(Counter(source_name(path) for path in public_train).items())),
        "public_train_class_instances": named_counts(public_train_counts),
        "lab_train_unique_class_instances": named_counts(lab_train_counts),
        "lab_train_effective_class_instances": named_counts(effective_lab_counts),
        "effective_train_class_instances": named_counts(effective_train_counts),
        "effective_public_instances": int(sum(public_train_counts.values())),
        "effective_lab_instances": int(sum(effective_lab_counts.values())),
        "effective_lab_instance_fraction": (
            sum(effective_lab_counts.values()) / sum(effective_train_counts.values())
        ),
        "selection": "Seeded sampling of 167 full-label public train images with all 10 classes; all 167 lab train images repeated three times. The reduced public replay count compensates for the much higher instance density of the restored full annotations.",
        "leakage_check": "SHA-256 exact-image check against both public and laboratory val/test splits passed.",
        "records": [
            {
                "group": group,
                "image": str(path),
                "label": str(label_path(path)),
                "image_sha256": sha256(path),
                "label_sha256": sha256(label_path(path)),
                "class_ids": sorted(class_ids(path)),
                "repetitions": args.lab_repetitions if group == "lab_train" else 1,
            }
            for group, group_paths in (
                ("public_train", public_train),
                ("lab_train", lab_train),
                ("public_val", public_val),
                ("lab_val", lab_val),
            )
            for path in group_paths
        ],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in manifest.items() if key != "records"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
