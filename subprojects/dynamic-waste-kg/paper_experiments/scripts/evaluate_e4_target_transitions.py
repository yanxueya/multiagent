"""Evaluate recorded E4 target instances separately from whole-frame candidate noise."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wastekg.paper.e4_image_sequence import (  # noqa: E402
    best_geometric_correspondence,
    detections_from_yolo_records,
    instance_iou,
)


def route(confidence: float, tp: float, tr: float, ta: float) -> str:
    if confidence < tp:
        return "below_candidate_threshold"
    if confidence < tr:
        return "low_confidence_review"
    if confidence < ta:
        return "qwen_review"
    return "direct_yolo_accept"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--audit-csv", type=Path, required=True)
    parser.add_argument("--assignments", type=Path, required=True)
    parser.add_argument("--tp", type=float, default=0.02)
    parser.add_argument("--tr", type=float, default=0.40)
    parser.add_argument("--ta", type=float, default=0.80)
    parser.add_argument("--temporal-iou", type=float, default=0.30)
    parser.add_argument("--duplicate-iou", type=float, default=0.50)
    args = parser.parse_args()

    audit = {row["pair_id"]: row for row in csv.DictReader(args.audit_csv.open(encoding="utf-8-sig"))}
    assignments = list(csv.DictReader(args.assignments.open(encoding="utf-8-sig")))
    rows: list[dict[str, object]] = []
    for assignment in assignments:
        pair_id = assignment["pair_id"]
        pair_dir = args.results / pair_id
        frame = assignment["target_frame"]
        records = json.loads((pair_dir / f"{frame}_yolo_records.json").read_text(encoding="utf-8"))
        detections = detections_from_yolo_records(frame, records)
        by_id = {item.temp_id: item for item in detections}
        target = by_id[assignment["target_detection_id"]]
        opposite_frame = "after" if frame == "before" else "before"
        opposite_records = json.loads(
            (pair_dir / f"{opposite_frame}_yolo_records.json").read_text(encoding="utf-8")
        )
        opposite_detections = detections_from_yolo_records(opposite_frame, opposite_records)
        correspondence, best_iou, overlap_source = best_geometric_correspondence(
            target,
            opposite_detections,
            iou_threshold=args.temporal_iou,
        )
        transition_detected = correspondence is None

        siblings = []
        for other in detections:
            if other.temp_id == target.temp_id:
                continue
            overlap, source = instance_iou(target, other)
            if overlap >= args.duplicate_iou:
                siblings.append(
                    {
                        "id": other.temp_id,
                        "class_name": other.class_name,
                        "confidence": round(other.confidence, 4),
                        "iou": round(overlap, 4),
                        "source": source,
                    }
                )

        info = audit[pair_id]
        expected_class = info["tentative_runtime_class"]
        class_truth_confirmed = info["needs_class_confirmation"].strip().lower() == "no" and expected_class != "unknown"
        class_match = target.class_name == expected_class if class_truth_confirmed else None
        rows.append(
            {
                "pair_id": pair_id,
                "intended_transition": info["stored_transition"],
                "target_detection_id": target.temp_id,
                "target_yolo_class": target.class_name,
                "target_yolo_confidence": round(target.confidence, 6),
                "target_route": route(target.confidence, args.tp, args.tr, args.ta),
                "expected_class": expected_class,
                "class_truth_confirmed": class_truth_confirmed,
                "class_match": class_match,
                "target_transition_detected": transition_detected,
                "best_opposite_detection_id": correspondence.temp_id if correspondence else "",
                "best_opposite_iou": round(best_iou, 6),
                "best_opposite_overlap_source": overlap_source,
                "overlapping_sibling_count_tp": len(siblings),
                "overlapping_sibling_count_tr": sum(item["confidence"] >= args.tr for item in siblings),
                "overlapping_siblings": json.dumps(siblings, ensure_ascii=False, separators=(",", ":")),
                "selection_basis": assignment["selection_basis"],
            }
        )

    fields = list(rows[0])
    with (args.results / "target_transition_results.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    confirmed = [row for row in rows if row["class_truth_confirmed"]]
    removals = [row for row in rows if row["intended_transition"] == "removed"]
    summary = {
        "target_pair_count": len(rows),
        "removal_target_count": len(removals),
        "target_transition_detected_count": sum(bool(row["target_transition_detected"]) for row in rows),
        "removal_transition_detected_count": sum(bool(row["target_transition_detected"]) for row in removals),
        "confirmed_class_target_count": len(confirmed),
        "confirmed_class_match_count": sum(row["class_match"] is True for row in confirmed),
        "targets_with_cross_candidate_duplicates_at_tp": sum(int(row["overlapping_sibling_count_tp"]) > 0 for row in rows),
        "targets_with_cross_candidate_duplicates_at_tr": sum(int(row["overlapping_sibling_count_tr"]) > 0 for row in rows),
        "route_counts": {
            name: sum(row["target_route"] == name for row in rows)
            for name in ("below_candidate_threshold", "low_confidence_review", "qwen_review", "direct_yolo_accept")
        },
        "evidence_boundary": (
            "Target IDs were linked by visual audit to the recorded single-object change; "
            "transition status uses direct target-to-opposite-frame maximum IoU rather than "
            "whole-frame greedy assignment; this is not automatic target discovery."
        ),
    }
    (args.results / "target_transition_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
