"""Convert audited E4 target transitions into schema-aligned KG event evidence."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--temporal-iou", type=float, default=0.30)
    args = parser.parse_args()

    rows = list(csv.DictReader(args.target_results.open(encoding="utf-8-sig")))
    args.out.mkdir(parents=True, exist_ok=True)
    events: list[dict[str, object]] = []
    controls: list[dict[str, object]] = []
    for row in rows:
        pair_id = row["pair_id"]
        target_id = f"{pair_id}:{row['target_detection_id']}"
        if row["intended_transition"] != "removed":
            controls.append(
                {
                    "pair_id": pair_id,
                    "control_type": "appeared_target",
                    "target_instance_id": target_id,
                    "transition_detected": row["target_transition_detected"] == "True",
                }
            )
            continue
        detected = row["target_transition_detected"] == "True"
        events.append(
            {
                "event_type": "SceneTransitionEvent",
                "source": "e4_fixed_view_rgb_reobservation",
                "attributes": {
                    "transition_type": "manual_removal",
                    "observed_outcome": "removed" if detected else "uncertain",
                    "matching_method": "mask_iou",
                    "change_summary": {
                        "temporal_iou_threshold": args.temporal_iou,
                        "target_correspondence": "manual_visual_audit",
                        "target_yolo_class": row["target_yolo_class"],
                        "target_yolo_confidence": float(row["target_yolo_confidence"]),
                        "target_route": row["target_route"],
                        "rgb_only": True,
                        "physical_robot_attempt": False,
                    },
                },
                "relations": [
                    ["FROM_SCENE", f"{pair_id}:C0"],
                    ["TO_SCENE", f"{pair_id}:C1"],
                    ["UPDATES", target_id],
                ],
            }
        )

    event_path = args.out / "e4_scene_transition_events.jsonl"
    event_path.write_text(
        "\n".join(json.dumps(event, ensure_ascii=False) for event in events) + "\n",
        encoding="utf-8",
    )
    summary = {
        "event_count": len(events),
        "manual_removal_count": len(events),
        "removed_count": sum(event["attributes"]["observed_outcome"] == "removed" for event in events),
        "uncertain_count": sum(event["attributes"]["observed_outcome"] == "uncertain" for event in events),
        "appearance_controls": controls,
        "boundary": "Offline evidence records; not robot ExecutionEvent records and not proof of grasp success.",
    }
    (args.out / "e4_scene_transition_evidence_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
