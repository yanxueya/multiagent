"""Package one measured E4 target projection for the KG UI and paper figures.

The source graph was previously built from model-C RGB predictions and an
audited before/after target pair. This command does not run inference or add
synthetic graph events.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-dir", type=Path, required=True, help="Directory with graph_snapshot.json and summary.json")
    parser.add_argument("--capture-root", type=Path, required=True, help="Root of the measured E4 RGB image pairs")
    parser.add_argument("--output", type=Path, required=True, help="UI public/data/kg-snapshot.json")
    args = parser.parse_args()

    source = json.loads((args.case_dir / "graph_snapshot.json").read_text(encoding="utf-8"))
    summary = json.loads((args.case_dir / "summary.json").read_text(encoding="utf-8"))
    pair_id = str(summary["pair_id"])
    target_id = str(summary["target_instance_id"])
    assert len(source["categories"]) == 10 and "unknown" not in source["categories"]
    assert len(source["instances"]) == 1 and target_id in source["instances"]
    assert {event["event_type"] for event in source["events"]} == {"DetectionEvent", "SceneTransitionEvent"}
    assert summary["target_route"] == "direct_yolo_accept"
    assert summary["attempt_count"] == 0

    assets = args.output.parent / "kg-evidence"
    assets.mkdir(parents=True, exist_ok=True)
    image_paths = {}
    for key, filename in (("before", "C0_fixed_scene.jpg"), ("after", "C1_variant_scene.jpg")):
        source_image = args.capture_root / pair_id / "rgb" / filename
        if not source_image.is_file():
            raise FileNotFoundError(source_image)
        destination = assets / f"e4-003218-{key}.jpg"
        shutil.copyfile(source_image, destination)
        image_paths[key] = f"/data/kg-evidence/{destination.name}"

    source["provenance"] = {
        "evidence_level": "measured_e4_target_projection",
        "model_inference_used": True,
        "training_used": False,
    }
    source["ui_case"] = {
        "case_id": pair_id,
        "target_instance_id": target_id,
        "before_image": image_paths["before"],
        "after_image": image_paths["after"],
        "target_route": summary["target_route"],
        "observed_outcome": summary["scene_transition"]["observed_outcome"],
        "scope": "one manually corresponded target; not full-scene identity tracking",
        "physical_robot_attempt": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} with {len(source['categories'])} categories, {len(source['instances'])} target and {len(source['events'])} events")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
