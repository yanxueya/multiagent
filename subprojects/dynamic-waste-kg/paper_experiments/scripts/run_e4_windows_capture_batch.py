"""Run the frozen model C on all audited Windows E4 before/after pairs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import Any

from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wastekg.paper.e4_image_sequence import (  # noqa: E402
    build_image_sequence_events,
    detections_from_yolo_records,
    match_image_sequence_detections,
    summarize_image_sequence,
)
from wastekg.yolo.image_pipeline import records_from_yolo_result  # noqa: E402
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime  # noqa: E402


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--capture-root", type=Path, required=True)
    result.add_argument(
        "--audit-csv",
        type=Path,
        default=PROJECT_ROOT / "paper_experiments/results/e4_windows_capture_audit_20260926.csv",
    )
    result.add_argument("--weights", type=Path, required=True)
    result.add_argument("--out", type=Path, required=True)
    result.add_argument("--conf", type=float, default=0.02)
    result.add_argument("--imgsz", type=int, default=640)
    result.add_argument("--device", default="0")
    result.add_argument("--nms-iou", type=float, default=0.70)
    result.add_argument("--max-det", type=int, default=300)
    result.add_argument("--temporal-iou", type=float, default=0.30)
    result.add_argument("--tp", type=float, default=0.02)
    result.add_argument("--tr", type=float, default=0.40)
    result.add_argument("--ta", type=float, default=0.80)
    return result


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def route(confidence: float, *, tp: float, tr: float, ta: float) -> str:
    if confidence < tp:
        return "below_candidate_threshold"
    if confidence < tr:
        return "low_confidence_review"
    if confidence < ta:
        return "qwen_review"
    return "direct_yolo_accept"


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, values: list[dict[str, Any]]) -> None:
    path.write_text("\n".join(json.dumps(value, ensure_ascii=False) for value in values) + "\n", encoding="utf-8")


def save_plot(result: Any, path: Path) -> None:
    plotted_bgr = result.plot(boxes=False, labels=True, conf=True)
    Image.fromarray(plotted_bgr[:, :, ::-1]).save(path, quality=94)


def comparison(before: Path, after: Path, path: Path, title: str) -> None:
    images = [Image.open(item).convert("RGB") for item in (before, after)]
    target_h = 480
    resized: list[Image.Image] = []
    for image in images:
        ratio = target_h / image.height
        resized.append(image.resize((round(image.width * ratio), target_h), Image.Resampling.LANCZOS))
    label_h = 54
    canvas = Image.new("RGB", (sum(image.width for image in resized), target_h + label_h), "white")
    draw = ImageDraw.Draw(canvas)
    x = 0
    for label, image in zip(("C0 before", "C1 after"), resized):
        canvas.paste(image, (x, label_h))
        draw.text((x + 10, 8), label, fill="black")
        x += image.width
    draw.text((canvas.width // 2 - 90, 30), title, fill="#333333")
    canvas.save(path, quality=94)


def main() -> int:
    args = parser().parse_args()
    if not (0 <= args.tp < args.tr < args.ta <= 1):
        raise ValueError("Require 0 <= Tp < Tr < Ta <= 1")
    rows = list(csv.DictReader(args.audit_csv.open(encoding="utf-8-sig")))
    args.out.mkdir(parents=True, exist_ok=True)

    inputs: list[Path] = []
    pair_paths: dict[str, tuple[Path, Path]] = {}
    for row in rows:
        pair_id = row["pair_id"]
        before = (args.capture_root / pair_id / "rgb/C0_fixed_scene.jpg").resolve()
        after = (args.capture_root / pair_id / "rgb/C1_variant_scene.jpg").resolve()
        if not before.exists() or not after.exists():
            raise FileNotFoundError(f"Missing E4 pair: {pair_id}")
        pair_paths[pair_id] = (before, after)
        inputs.extend((before, after))

    prepare_ultralytics_runtime(PROJECT_ROOT)
    from ultralytics import YOLO, __version__ as ultralytics_version

    model = YOLO(str(args.weights.resolve()))
    predictions = model.predict(
        source=[str(path) for path in inputs],
        conf=args.conf,
        iou=args.nms_iou,
        imgsz=args.imgsz,
        device=args.device,
        max_det=args.max_det,
        save=False,
        verbose=False,
    )
    if len(predictions) != len(inputs):
        raise RuntimeError(f"Expected {len(inputs)} predictions, received {len(predictions)}")
    # Ultralytics/OpenCV may mojibake a Unicode Windows source path in
    # ``result.path`` even though inference succeeds.  Batch output order is
    # documented to follow input order, so bind by the explicit input list.
    by_input = dict(zip(inputs, predictions, strict=True))

    aggregate: list[dict[str, Any]] = []
    for row in rows:
        pair_id = row["pair_id"]
        before_path, after_path = pair_paths[pair_id]
        before_result = by_input[before_path]
        after_result = by_input[after_path]
        before_records = records_from_yolo_result(before_result, max_detections=args.max_det)
        after_records = records_from_yolo_result(after_result, max_detections=args.max_det)
        before_detections = detections_from_yolo_records("before", before_records)
        after_detections = detections_from_yolo_records("after", after_records)

        geometric = match_image_sequence_detections(
            before_detections,
            after_detections,
            iou_threshold=args.temporal_iou,
            require_same_class=False,
        )
        semantic = match_image_sequence_detections(
            before_detections,
            after_detections,
            iou_threshold=args.temporal_iou,
            require_same_class=True,
        )
        geometric_summary = summarize_image_sequence(before_detections, after_detections, geometric)
        semantic_summary = summarize_image_sequence(before_detections, after_detections, semantic)

        intended = row["stored_transition"]
        if intended == "removed":
            direction_ok = len(geometric.removed_candidates) == 1 and len(geometric.appeared_candidates) == 0
            changed = geometric.removed_candidates[0] if len(geometric.removed_candidates) == 1 else None
        else:
            direction_ok = len(geometric.removed_candidates) == 0 and len(geometric.appeared_candidates) == 1
            changed = geometric.appeared_candidates[0] if len(geometric.appeared_candidates) == 1 else None

        expected_class = row["tentative_runtime_class"]
        class_confirmed = row["needs_class_confirmation"].strip().lower() == "no" and expected_class != "unknown"
        class_match = bool(changed and changed.class_name == expected_class) if class_confirmed else None
        changed_confidence = changed.confidence if changed else None

        pair_dir = args.out / pair_id
        pair_dir.mkdir(parents=True, exist_ok=True)
        write_json(pair_dir / "before_yolo_records.json", before_records)
        write_json(pair_dir / "after_yolo_records.json", after_records)
        write_json(pair_dir / "geometry_summary.json", geometric_summary)
        write_json(pair_dir / "semantic_summary.json", semantic_summary)
        write_jsonl(pair_dir / "geometry_events.jsonl", build_image_sequence_events(before_detections, after_detections, geometric))
        write_jsonl(pair_dir / "semantic_events.jsonl", build_image_sequence_events(before_detections, after_detections, semantic))
        before_plot = pair_dir / "before_prediction.jpg"
        after_plot = pair_dir / "after_prediction.jpg"
        save_plot(before_result, before_plot)
        save_plot(after_result, after_plot)
        comparison(before_plot, after_plot, pair_dir / "comparison.jpg", pair_id)

        aggregate.append(
            {
                "pair_id": pair_id,
                "intended_transition": intended,
                "expected_class": expected_class,
                "class_truth_confirmed": class_confirmed,
                "before_detections": len(before_detections),
                "after_detections": len(after_detections),
                "geometry_matches": len(geometric.matches),
                "geometry_removed": len(geometric.removed_candidates),
                "geometry_appeared": len(geometric.appeared_candidates),
                "semantic_matches": len(semantic.matches),
                "semantic_removed": len(semantic.removed_candidates),
                "semantic_appeared": len(semantic.appeared_candidates),
                "direction_ok": direction_ok,
                "changed_candidate_id": changed.temp_id if changed else "",
                "changed_candidate_class": changed.class_name if changed else "",
                "changed_candidate_confidence": changed_confidence,
                "changed_candidate_route": route(changed_confidence, tp=args.tp, tr=args.tr, ta=args.ta) if changed_confidence is not None else "",
                "class_match": class_match,
            }
        )

    fields = list(aggregate[0])
    with (args.out / "pair_results.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(aggregate)

    removal_rows = [row for row in aggregate if row["intended_transition"] == "removed"]
    confirmed_rows = [row for row in removal_rows if row["class_truth_confirmed"]]
    summary = {
        "pair_count": len(aggregate),
        "removal_pair_count": len(removal_rows),
        "appearance_control_count": len(aggregate) - len(removal_rows),
        "direction_ok_count": sum(bool(row["direction_ok"]) for row in aggregate),
        "removal_direction_ok_count": sum(bool(row["direction_ok"]) for row in removal_rows),
        "confirmed_class_pairs": len(confirmed_rows),
        "confirmed_class_match_count": sum(row["class_match"] is True for row in confirmed_rows),
        "changed_candidate_routes": {
            name: sum(row["changed_candidate_route"] == name for row in aggregate)
            for name in ("below_candidate_threshold", "low_confidence_review", "qwen_review", "direct_yolo_accept", "")
        },
    }
    manifest = {
        "protocol": "e4_windows_capture_model_c_batch_v1",
        "capture_root": str(args.capture_root.resolve()),
        "audit_csv": str(args.audit_csv.resolve()),
        "weights": str(args.weights.resolve()),
        "weights_sha256": sha256(args.weights.resolve()),
        "ultralytics_version": ultralytics_version,
        "parameters": {
            "conf": args.conf,
            "imgsz": args.imgsz,
            "device": args.device,
            "nms_iou": args.nms_iou,
            "max_det": args.max_det,
            "temporal_iou": args.temporal_iou,
            "tp": args.tp,
            "tr": args.tr,
            "ta": args.ta,
        },
        "evidence_boundary": [
            "Manual single-object change under controlled RGB capture.",
            "No aligned depth and no robot telemetry.",
            "Direction metrics use class-agnostic mask-first temporal matching.",
            "Semantic matching is reported separately and never defines physical disappearance.",
        ],
        "summary": summary,
    }
    write_json(args.out / "manifest.json", manifest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Exported to: {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
