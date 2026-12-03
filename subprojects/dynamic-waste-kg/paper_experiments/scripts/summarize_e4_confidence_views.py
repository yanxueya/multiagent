"""Recompute E4 temporal matching at frozen confidence routing boundaries."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from wastekg.paper.e4_image_sequence import detections_from_yolo_records, match_image_sequence_detections  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--temporal-iou", type=float, default=0.30)
    parser.add_argument("--thresholds", nargs="+", type=float, default=[0.02, 0.40, 0.80])
    args = parser.parse_args()

    base_rows = list(csv.DictReader((args.results / "pair_results.csv").open(encoding="utf-8-sig")))
    output_rows: list[dict[str, object]] = []
    for threshold in args.thresholds:
        for base in base_rows:
            pair_dir = args.results / base["pair_id"]
            before_records = json.loads((pair_dir / "before_yolo_records.json").read_text(encoding="utf-8"))
            after_records = json.loads((pair_dir / "after_yolo_records.json").read_text(encoding="utf-8"))
            before_records = [item for item in before_records if float(item["yolo_confidence"]) >= threshold]
            after_records = [item for item in after_records if float(item["yolo_confidence"]) >= threshold]
            before = detections_from_yolo_records("before", before_records)
            after = detections_from_yolo_records("after", after_records)
            matched = match_image_sequence_detections(
                before,
                after,
                iou_threshold=args.temporal_iou,
                require_same_class=False,
            )
            intended = base["intended_transition"]
            direction_ok = (
                len(matched.removed_candidates) == 1 and len(matched.appeared_candidates) == 0
                if intended == "removed"
                else len(matched.removed_candidates) == 0 and len(matched.appeared_candidates) == 1
            )
            output_rows.append(
                {
                    "confidence_view": threshold,
                    "pair_id": base["pair_id"],
                    "intended_transition": intended,
                    "before_detections": len(before),
                    "after_detections": len(after),
                    "matches": len(matched.matches),
                    "removed": len(matched.removed_candidates),
                    "appeared": len(matched.appeared_candidates),
                    "direction_ok": direction_ok,
                }
            )

    fields = list(output_rows[0])
    with (args.results / "confidence_view_pair_results.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(output_rows)

    summaries = []
    for threshold in args.thresholds:
        selected = [row for row in output_rows if row["confidence_view"] == threshold]
        removals = [row for row in selected if row["intended_transition"] == "removed"]
        summaries.append(
            {
                "confidence_view": threshold,
                "all_direction_ok": sum(bool(row["direction_ok"]) for row in selected),
                "all_pair_count": len(selected),
                "removal_direction_ok": sum(bool(row["direction_ok"]) for row in removals),
                "removal_pair_count": len(removals),
                "mean_before_detections": sum(int(row["before_detections"]) for row in selected) / len(selected),
                "mean_after_detections": sum(int(row["after_detections"]) for row in selected) / len(selected),
            }
        )
    (args.results / "confidence_view_summary.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summaries, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
