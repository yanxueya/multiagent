"""Offline paired YOLO / direct-VLM / confirmation comparison on frozen V3 val.

GT matching is reconstructed from the frozen YOLO cache only after VLM calls.
No detector inference, VLM request, prompt change, or route change occurs here.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "paper_experiments" / "scripts"))
from analyze_class_agnostic_mask_nms import maximum_cardinality_matches

CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
MANIFEST = ROOT / "artifacts/v3_eligibility_validation_sample_20260928/manifest.json"
KEY = MANIFEST.with_name("evaluation_key.json")
RUN = ROOT / "artifacts/frozen_v3_r1_r2_val700_20260928"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def match_labels(cache):
    """Use precisely the matching procedure of the eligibility calibration."""
    labels = {}
    for record in cache["records"]:
        predictions = record["predictions"]
        keep = [i for i, p in enumerate(predictions) if float(p["confidence"]) >= .02]
        keep.sort(key=lambda i: (-float(predictions[i]["confidence"]), i))
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        selected = matrix[:, keep] if keep and matrix.size else np.zeros((len(record["gt_classes"]), len(keep)))
        owners = {keep[pred]: gt for gt, pred in maximum_cardinality_matches(selected)}
        names = record.get("class_names", cache["classes"])
        for index in keep:
            pred = predictions[index]
            gt = owners.get(index)
            labels[(record["image"], int(pred["candidate"]))] = (
                names[str(record["gt_classes"][gt])] if gt is not None else None
            )
    return labels


def counts(rows):
    n = len(rows)
    known = [r for r in rows if r["vlm_known"]]
    return {
        "n": n,
        "localized": sum(r["localized"] for r in rows),
        "yolo_correct": sum(r["yolo_correct"] for r in rows),
        "vlm_valid": sum(r["vlm_valid"] for r in rows),
        "vlm_known": len(known),
        "vlm_unknown": sum(r["vlm_valid"] and not r["vlm_known"] for r in rows),
        "vlm_direct_correct": sum(r["vlm_correct"] for r in rows),
        "yolo_correct_on_vlm_known": sum(r["yolo_correct"] for r in known),
        "both_correct": sum(r["yolo_correct"] and r["vlm_correct"] for r in rows),
        "yolo_only_correct": sum(r["yolo_correct"] and not r["vlm_correct"] for r in rows),
        "vlm_only_correct": sum(not r["yolo_correct"] and r["vlm_correct"] for r in rows),
        "neither_correct": sum(not r["yolo_correct"] and not r["vlm_correct"] for r in rows),
        "r1_accepted": sum(r["r1_accepted"] for r in rows),
        "r1_correct": sum(r["r1_accepted"] and r["yolo_correct"] for r in rows),
        "r2_accepted": sum(r["r2_accepted"] for r in rows),
        "r2_correct": sum(r["r2_accepted"] and r["yolo_correct"] for r in rows),
        "r2_vlm_replace_accepted": sum(r["r2_vlm_replace_accepted"] for r in rows),
        "r2_vlm_replace_correct": sum(r["r2_vlm_replace_correct"] for r in rows),
    }


def main():
    manifest = read(MANIFEST)
    truth = {row["id"]: row for row in read(KEY)["items"]}
    summary = read(RUN / "summary.json")
    prior = {row["id"]: row for row in summary["rows"]}
    labels = match_labels(read(CACHE))
    rows = []
    for item in manifest["items"]:
        identifier = item["id"]
        gt = labels[(item["image"], int(item["candidate"]))]
        expected = truth[identifier]
        assert (gt is not None) == expected["localized_iou50"], identifier
        assert (gt is not None and item["yolo_class"] == gt) == expected["yolo_class_correct"], identifier
        rec = read(RUN / "responses_qwen" / (identifier + ".json"))
        top1 = rec["result"]["top_1_class"] if rec["state"] == "completed" else None
        valid = top1 is not None
        known = valid and top1 != "unknown"
        old = prior[identifier]
        rows.append({
            "id": identifier, "image": item["image"], "source_group": item["source_group"],
            "confidence": item["confidence"],
            "confidence_band": item["confidence_band"], "gt_class": gt,
            "yolo_class": item["yolo_class"], "vlm_top1": top1,
            "localized": gt is not None,
            "yolo_correct": bool(gt is not None and item["yolo_class"] == gt),
            "vlm_valid": valid, "vlm_known": known,
            "vlm_correct": bool(gt is not None and known and top1 == gt),
            "r1_accepted": old["r1_accepted"], "r2_accepted": old["r2_accepted"],
            "r2_vlm_replace_accepted": item["confidence"] >= .8 or (.4 <= item["confidence"] < .8 and known),
            "r2_vlm_replace_correct": bool(
                (item["confidence"] >= .8 and gt is not None and item["yolo_class"] == gt)
                or (.4 <= item["confidence"] < .8 and known and gt is not None and top1 == gt)
            ),
        })
    assert len(rows) == 700
    result = {
        "definition": "VLM direct means V3 Top-1 on the frozen YOLO-marked double image; geometry is unchanged",
        "invalid_and_unknown": "no automatic VLM class; included in full denominator",
        "all_E_candidates": counts(rows),
        "localized_L1": counts([r for r in rows if r["localized"]]),
        "mid_040_080_all": counts([r for r in rows if r["confidence_band"] in
                                   {"0.40-0.50", "0.50-0.60", "0.60-0.70", "0.70-0.80"}]),
        "mid_040_080_L1": counts([r for r in rows if r["localized"] and r["confidence_band"] in
                                  {"0.40-0.50", "0.50-0.60", "0.60-0.70", "0.70-0.80"}]),
        "by_band": {band: counts([r for r in rows if r["confidence_band"] == band])
                    for band in sorted({r["confidence_band"] for r in rows})},
        "rows": rows,
    }
    out = RUN / "direct_vlm_yolo_paired.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in {"rows", "by_band"}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
