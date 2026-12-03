"""Build a four-image Roboflow COCO instance-segmentation review pack.

The source COCO export and the project datasets remain read-only. The output
contains a minimal Roboflow import ZIP plus a separate review-support folder.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RAW_ROOT = Path(r"D:\可能有用的data\有用1. Instance Segmentation")
DEFAULT_PLAN = ROOT / "artifacts" / "instseg_sequence_v2_plan_20260914" / "pilot30_keyframes.csv"
DEFAULT_OUTPUT = ROOT / "artifacts" / "instseg_gold_pilot4_roboflow_20260921_v3_mineral10"
CURRENT_DATASET = ROOT / "datasets" / "waste11_public_nocdw_20260904_v1"

RAW_TO_CANONICAL = {
    "aggregate": "mineral_aggregate",
    "cardboard": "paperboard",
    "hard plastic": "hard_plastic",
    "metal": "metal",
    "soft plastic": "soft_plastic",
    "timber": "wood",
}

COCO_CATEGORY_IDS = {
    "mineral_aggregate": 1,
    "wood": 2,
    "metal": 3,
    "soft_plastic": 4,
    "hard_plastic": 5,
    "paperboard": 6,
    "ignore_small": 7,
    "ignore_truncated": 8,
    "ignore_ambiguous": 9,
}

LEGACY_YOLO_CLASS_NAMES = [
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam",
    "metal", "soft_plastic", "hard_plastic", "paperboard", "glass",
]

COLORS = {
    "mineral_aggregate": "#3B82F6",
    "wood": "#8B5A2B",
    "metal": "#6B7280",
    "soft_plastic": "#EC4899",
    "hard_plastic": "#10B981",
    "paperboard": "#F59E0B",
    "ignore_small": "#EF4444",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_plan(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    selected = [row for row in rows if row["new_split"] == "test"]
    if len(selected) != 4:
        raise ValueError(f"Expected four pilot test images, found {len(selected)}")
    return selected


def load_raw_coco(raw_root: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    images: dict[str, dict] = {}
    datasets: dict[str, dict] = {}
    for split in ("train", "valid", "test"):
        annotation_path = raw_root / split / "_annotations.coco.json"
        data = json.loads(annotation_path.read_text(encoding="utf-8"))
        datasets[split] = data
        by_image: dict[int, list[dict]] = {}
        for annotation in data["annotations"]:
            by_image.setdefault(int(annotation["image_id"]), []).append(annotation)
        categories = {int(item["id"]): item["name"] for item in data["categories"]}
        for image in data["images"]:
            name = image["file_name"]
            if name in images:
                raise ValueError(f"Duplicate raw image filename across splits: {name}")
            images[name] = {
                "split": split,
                "record": image,
                "annotations": by_image.get(int(image["id"]), []),
                "categories": categories,
                "path": raw_root / split / name,
                "annotation_path": annotation_path,
            }
    return images, datasets


def polygon_points(segmentation: object) -> np.ndarray:
    if not isinstance(segmentation, list):
        return np.empty((0, 2), dtype=np.float32)
    polygons = segmentation if segmentation and isinstance(segmentation[0], list) else [segmentation]
    points: list[list[float]] = []
    for polygon in polygons:
        if isinstance(polygon, list) and len(polygon) >= 6 and len(polygon) % 2 == 0:
            points.extend(np.asarray(polygon, dtype=np.float32).reshape(-1, 2).tolist())
    return np.asarray(points, dtype=np.float32) if points else np.empty((0, 2), dtype=np.float32)


def short_side_at_640(points: np.ndarray, width: int, height: int) -> float:
    if len(points) < 3:
        return 0.0
    rect = cv2.minAreaRect(points)
    short_side = min(float(rect[1][0]), float(rect[1][1]))
    return short_side * min(640.0 / width, 640.0 / height)


def touches_border(points: np.ndarray, width: int, height: int, margin: float = 2.0) -> bool:
    if len(points) == 0:
        return False
    return bool(
        points[:, 0].min() <= margin
        or points[:, 1].min() <= margin
        or points[:, 0].max() >= width - 1 - margin
        or points[:, 1].max() >= height - 1 - margin
    )


def find_current_label(image_name: str) -> tuple[Path | None, str | None]:
    merged_name = "instseg_" + image_name
    stem = Path(merged_name).stem
    found: list[tuple[Path, str]] = []
    for split in ("train", "val", "test"):
        image_path = CURRENT_DATASET / "images" / split / merged_name
        label_path = CURRENT_DATASET / "labels" / split / f"{stem}.txt"
        if image_path.is_file() and label_path.is_file():
            found.append((label_path, split))
    if len(found) > 1:
        raise ValueError(f"Current merged image appears in multiple splits: {merged_name}")
    return found[0] if found else (None, None)


def current_yolo_counts(label_path: Path | None) -> Counter[str]:
    counts: Counter[str] = Counter()
    if label_path is None:
        return counts
    for line in label_path.read_text(encoding="utf-8-sig").splitlines():
        values = line.split()
        if not values:
            continue
        class_id = int(values[0])
        counts[LEGACY_YOLO_CLASS_NAMES[class_id]] += 1
    return counts


def draw_preview(image_path: Path, annotations: list[dict], id_to_name: dict[int, str], output: Path) -> None:
    image = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for annotation in annotations:
        name = id_to_name[int(annotation["category_id"])]
        color = COLORS.get(name, "#A855F7")
        segmentation = annotation.get("segmentation", [])
        polygons = segmentation if segmentation and isinstance(segmentation[0], list) else [segmentation]
        for polygon in polygons:
            if not isinstance(polygon, list) or len(polygon) < 6:
                continue
            points = [tuple(pair) for pair in np.asarray(polygon).reshape(-1, 2).tolist()]
            draw.line(points + [points[0]], fill=color, width=3)
        x, y, _, _ = annotation["bbox"]
        label = f"{annotation['id']}:{name}"
        box = draw.textbbox((x, y), label, font=font)
        draw.rectangle(box, fill=(255, 255, 255, 210))
        draw.text((x, y), label, fill=color, font=font)
    image.save(output, quality=95)


def write_instructions(path: Path) -> None:
    text = """# InstSeg pilot-4 Roboflow复核说明

## 导入

只将 `instseg_gold_pilot4_mineral10_roboflow_import.zip` 上传到新的Roboflow Instance Segmentation项目。
不要启用预处理、增强或自动重新划分。

## 类别

- mineral_aggregate：原aggregate；不再强行区分brick与concrete
- paperboard：原cardboard
- wood：原timber
- hard_plastic：刚性管材、硬质容器和实体塑料件
- soft_plastic：薄膜、塑料袋、柔性包装
- metal：金属
- ignore_small：人工确认目标整体过小、无法可靠辨认时使用；不要仅因物体细长而使用
- ignore_truncated：主体被图像边缘截断，需人工改类
- ignore_ambiguous：类别或实例边界无法可靠判断，需人工改类

## 每张图的审核顺序

1. 只依据原图和初始GT，从左上到右下扫描整张图，不查看YOLO预测。
2. 修正错类、掩膜缺失/外溢、两个实例粘连和重复实例。
3. 为清晰且达到任务尺度的漏标物体新增实例掩膜。
4. 贴边不等于必然截断；只有主体明显不完整时改成ignore_truncated。
5. 无法可靠区分软硬塑料或实例边界时改成ignore_ambiguous，不强迫猜测。
6. 完成一张图后，在review_manifest.csv填写human_status=complete及错误数量。

## 导出

完成后导出COCO Instance Segmentation ZIP。不要覆盖本包或项目原始数据。
建议文件名：`instseg_gold_pilot4_mineral10_reviewed.zip`。
"""
    path.write_text(text, encoding="utf-8")


def build(args: argparse.Namespace) -> Path:
    raw_root = Path(args.raw_root)
    plan_path = Path(args.plan)
    output = Path(args.output)
    if output.exists():
        raise FileExistsError(f"Output already exists; refusing overwrite: {output}")
    import_dir = output / "roboflow_import"
    support_dir = output / "review_support"
    preview_dir = support_dir / "previews"
    import_dir.mkdir(parents=True)
    preview_dir.mkdir(parents=True)

    selected = load_plan(plan_path)
    raw_images, _ = load_raw_coco(raw_root)
    output_images: list[dict] = []
    output_annotations: list[dict] = []
    manifest_rows: list[dict] = []
    source_files: list[dict] = []
    annotation_id = 1

    for new_image_id, row in enumerate(selected, start=1):
        listed_name = row["image"]
        raw_name = listed_name[len("instseg_"):] if listed_name.startswith("instseg_") else listed_name
        source = raw_images.get(raw_name)
        if source is None:
            raise FileNotFoundError(f"Raw COCO image not found: {raw_name}")
        image_record = source["record"]
        image_path: Path = source["path"]
        if not image_path.is_file():
            raise FileNotFoundError(image_path)
        width, height = int(image_record["width"]), int(image_record["height"])
        target_image = import_dir / raw_name
        shutil.copy2(image_path, target_image)
        output_images.append({
            "id": new_image_id,
            "file_name": raw_name,
            "width": width,
            "height": height,
            "license": image_record.get("license", 1),
            "date_captured": image_record.get("date_captured", ""),
        })

        raw_counts: Counter[str] = Counter()
        imported_counts: Counter[str] = Counter()
        small_count = 0
        border_count = 0
        preview_annotations: list[dict] = []
        for raw_annotation in source["annotations"]:
            raw_category = source["categories"].get(int(raw_annotation["category_id"]), "")
            if raw_category not in RAW_TO_CANONICAL:
                continue
            canonical = RAW_TO_CANONICAL[raw_category]
            raw_counts[canonical] += 1
            points = polygon_points(raw_annotation.get("segmentation", []))
            short640 = short_side_at_640(points, width, height)
            border = touches_border(points, width, height)
            if border:
                border_count += 1
            if short640 < 64.0:
                small_count += 1
            # Geometry is recorded for audit only. Do not pre-assign ignore_small:
            # the short-side rule incorrectly captures long, thin but visible items.
            import_category = canonical
            imported_counts[import_category] += 1
            annotation = {
                "id": annotation_id,
                "image_id": new_image_id,
                "category_id": COCO_CATEGORY_IDS[import_category],
                "segmentation": raw_annotation.get("segmentation", []),
                "bbox": raw_annotation.get("bbox", []),
                "area": raw_annotation.get("area", 0),
                "iscrowd": 0,
                "attributes": {
                    "source_category": raw_category,
                    "source_annotation_id": raw_annotation.get("id"),
                    "short_side_640": round(short640, 3),
                    "touches_image_border": border,
                },
            }
            output_annotations.append(annotation)
            preview_annotations.append(annotation)
            annotation_id += 1

        label_path, current_split = find_current_label(raw_name)
        yolo_counts = current_yolo_counts(label_path)
        draw_preview(
            target_image,
            preview_annotations,
            {value: key for key, value in COCO_CATEGORY_IDS.items()},
            preview_dir / raw_name,
        )
        manifest_rows.append({
            "sequence": row["sequence"],
            "frame": row["frame"],
            "raw_split": source["split"],
            "current_merged_split": current_split or "missing",
            "image": raw_name,
            "width": width,
            "height": height,
            "raw_annotations": sum(raw_counts.values()),
            "imported_valid": sum(count for name, count in imported_counts.items() if not name.startswith("ignore_")),
            "short_side_below_64_candidates": small_count,
            "touches_border_candidates": border_count,
            "current_yolo_rows": sum(yolo_counts.values()),
            "raw_minus_yolo_rows": sum(raw_counts.values()) - sum(yolo_counts.values()),
            "raw_class_counts": json.dumps(raw_counts, ensure_ascii=False, sort_keys=True),
            "current_yolo_class_counts": json.dumps(yolo_counts, ensure_ascii=False, sort_keys=True),
            "image_sha256": sha256(target_image),
            "human_status": "pending",
            "missing_added": "",
            "class_errors": "",
            "mask_errors": "",
            "ignore_truncated_final": "",
            "ignore_ambiguous_final": "",
            "minutes_spent": "",
            "notes": "",
        })
        source_files.append({
            "image": raw_name,
            "raw_split": source["split"],
            "raw_annotation_json": str(source["annotation_path"]),
            "raw_annotation_json_sha256": sha256(source["annotation_path"]),
            "current_yolo_label": str(label_path) if label_path else None,
            "current_yolo_label_sha256": sha256(label_path) if label_path else None,
        })

    categories = [
        {"id": identifier, "name": name, "supercategory": "construction_waste" if not name.startswith("ignore_") else "audit_ignore"}
        for name, identifier in COCO_CATEGORY_IDS.items()
    ]
    coco = {
        "info": {
            "description": "InstSeg pilot-4 mineral10 audited derivative starting annotations",
            "version": "pilot4-mineral10-v1",
            "source": "Local Roboflow COCO export; original files unchanged",
        },
        "licenses": [{"id": 1, "name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}],
        "categories": categories,
        "images": output_images,
        "annotations": output_annotations,
    }
    annotation_output = import_dir / "_annotations.coco.json"
    annotation_output.write_text(json.dumps(coco, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest_path = support_dir / "review_manifest.csv"
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest_rows[0]))
        writer.writeheader()
        writer.writerows(manifest_rows)
    (support_dir / "source_files.json").write_text(
        json.dumps(source_files, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    write_instructions(support_dir / "REVIEW_INSTRUCTIONS_zh.md")

    import_zip = output / "instseg_gold_pilot4_mineral10_roboflow_import.zip"
    with zipfile.ZipFile(import_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(import_dir.iterdir()):
            archive.write(path, path.name)
    checksums = {
        "import_zip": {"path": import_zip.name, "sha256": sha256(import_zip)},
        "annotation_json": {"path": str(annotation_output.relative_to(output)), "sha256": sha256(annotation_output)},
        "images": len(output_images),
        "annotations": len(output_annotations),
        "valid_annotations": sum(1 for item in output_annotations if item["category_id"] <= 6),
        "premarked_ignore_small": sum(1 for item in output_annotations if item["category_id"] == 7),
        "short_side_below_64_candidates": sum(
            1 for item in output_annotations if item.get("attributes", {}).get("short_side_640", 0) < 64.0
        ),
    }
    (output / "checksums.json").write_text(json.dumps(checksums, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), **checksums}, ensure_ascii=False, indent=2))
    return output


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", default=str(DEFAULT_RAW_ROOT))
    parser.add_argument("--plan", default=str(DEFAULT_PLAN))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    return parser.parse_args()


if __name__ == "__main__":
    build(parse_args())
