"""Build a publication-scale figure for audited E4 target transitions."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


DEFAULT_EXAMPLES = (
    "comparison_scene_001_20260717_003218",
    "comparison_scene_001_20260717_003818",
    "comparison_scene_001_20260717_003229",
)


def font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "arialbd.ttf" if bold else "arial.ttf"
    path = Path("C:/Windows/Fonts") / name
    return ImageFont.truetype(str(path), size=size)


def fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    scale = min(size[0] / image.width, size[1] / image.height)
    result = image.resize(
        (max(1, round(image.width * scale)), max(1, round(image.height * scale))),
        Image.Resampling.LANCZOS,
    )
    canvas = Image.new("RGB", size, "white")
    canvas.paste(result, ((size[0] - result.width) // 2, (size[1] - result.height) // 2))
    return canvas


def crop_with_margin(image: Image.Image, bbox: list[float], margin: float = 0.35) -> Image.Image:
    x1, y1, x2, y2 = bbox
    width = max(1.0, x2 - x1)
    height = max(1.0, y2 - y1)
    pad = margin * max(width, height)
    left = max(0, int(x1 - pad))
    top = max(0, int(y1 - pad))
    right = min(image.width, int(x2 + pad))
    bottom = min(image.height, int(y2 + pad))
    return image.crop((left, top, right, bottom))


def overlay_polygon(image: Image.Image, polygon: list[list[float]]) -> Image.Image:
    base = image.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    points = [(float(x), float(y)) for x, y in polygon]
    if len(points) >= 3:
        draw.polygon(points, fill=(255, 191, 0, 80), outline=(255, 191, 0, 255), width=5)
    return Image.alpha_composite(base, overlay).convert("RGB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-root", type=Path, required=True)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--assignments", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--examples", nargs="*", default=list(DEFAULT_EXAMPLES))
    args = parser.parse_args()

    assignments = {
        row["pair_id"]: row
        for row in csv.DictReader(args.assignments.open(encoding="utf-8-sig"))
    }
    results = {
        row["pair_id"]: row
        for row in csv.DictReader((args.results / "target_transition_results.csv").open(encoding="utf-8-sig"))
    }

    canvas = Image.new("RGB", (3000, 2320), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((90, 45), "Target-specific post-action visual verification", fill="#111111", font=font(54, bold=True))
    draw.text(
        (90, 115),
        "Yellow mask: recorded action target in C0.  C1 crop uses the same image region.",
        fill="#444444",
        font=font(32),
    )
    headers = ("C0 full scene", "C0 target evidence", "C1 same region", "Auditable result")
    x_positions = (90, 830, 1570, 2310)
    for x, label in zip(x_positions, headers):
        draw.text((x, 195), label, fill="#222222", font=font(34, bold=True))

    row_height = 650
    image_size = (650, 500)
    for index, pair_id in enumerate(args.examples):
        assignment = assignments[pair_id]
        result = results[pair_id]
        pair_dir = args.capture_root / pair_id / "rgb"
        before = Image.open(pair_dir / "C0_fixed_scene.jpg").convert("RGB")
        after = Image.open(pair_dir / "C1_variant_scene.jpg").convert("RGB")
        records = json.loads((args.results / pair_id / "before_yolo_records.json").read_text(encoding="utf-8"))
        target = next(item for item in records if item["temp_id"] == assignment["target_detection_id"])
        polygon = target.get("mask_polygon") or target.get("boundary_points") or []
        bbox = target.get("bbox_xyxy") or target.get("metadata", {}).get("bbox_xyxy")
        highlighted = overlay_polygon(before, polygon)
        before_crop = crop_with_margin(highlighted, bbox)
        after_crop = crop_with_margin(after, bbox)

        y = 270 + index * row_height
        row_label = chr(ord("a") + index)
        draw.text((30, y + 8), row_label, fill="#111111", font=font(38, bold=True))
        canvas.paste(fit(highlighted, image_size), (90, y))
        canvas.paste(fit(before_crop, image_size), (830, y))
        canvas.paste(fit(after_crop, image_size), (1570, y))

        class_match = result["class_match"]
        if class_match == "True":
            semantic = "class correct"
            color = "#18794e"
        elif class_match == "False":
            semantic = "class error"
            color = "#b42318"
        else:
            semantic = "class unconfirmed"
            color = "#6b7280"
        lines = [
            pair_id.replace("comparison_scene_001_", "scene "),
            f"YOLO: {result['target_yolo_class']} ({float(result['target_yolo_confidence']):.3f})",
            f"Reference: {result['expected_class']}",
            f"Route: {result['target_route']}",
            "Transition: removed",
            semantic,
            f"overlapping hypotheses @Tr: {result['overlapping_sibling_count_tr']}",
        ]
        for line_index, line in enumerate(lines):
            draw.text(
                (2310, y + 24 + line_index * 57),
                line,
                fill=color if line == semantic else "#222222",
                font=font(29, bold=line in {semantic, "Transition: removed"}),
            )
        draw.line((80, y + row_height - 55, 2920, y + row_height - 55), fill="#d1d5db", width=3)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out, quality=96, dpi=(300, 300))
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
