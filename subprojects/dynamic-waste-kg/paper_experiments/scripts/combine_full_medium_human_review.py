"""Combine the earlier 130 and newly reviewed 132 candidates in [0.20, 0.80)."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/val_pure_qwen_unweighted_20260916_v2"
NEW = ROOT / "artifacts/remaining_quality_review132_20260916/normalized_review.json"
OUT = ROOT / "artifacts/full_medium262_human_review_20260916"
CLASSES = {"concrete", "brick", "tile", "wood", "gypsum_board", "foam", "metal",
           "soft_plastic", "hard_plastic", "paperboard", "glass"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def metrics(rows):
    n = len(rows)
    yolo = sum(row["yolo_class"] == row["human_class"] for row in rows)
    qwen = sum(row["qwen"]["top_1_class"] == row["human_class"] for row in rows)
    replacement = sum(
        (row["qwen"]["top_1_class"] if row["qwen"]["decision"] == "supported"
         else row["yolo_class"]) == row["human_class"] for row in rows)
    corrected = sum(row["yolo_class"] != row["human_class"]
                    and row["qwen"]["decision"] == "supported"
                    and row["qwen"]["top_1_class"] == row["human_class"] for row in rows)
    damaged = sum(row["yolo_class"] == row["human_class"]
                  and row["qwen"]["decision"] == "supported"
                  and row["qwen"]["top_1_class"] != row["human_class"] for row in rows)
    confirmed = [row for row in rows if row["qwen"]["decision"] == "supported"
                 and row["qwen"]["top_1_class"] == row["yolo_class"]]
    confirmed_correct = sum(row["yolo_class"] == row["human_class"] for row in confirmed)
    return {
        "n": n,
        "yolo": {"correct": yolo, "accuracy": yolo / n if n else None},
        "qwen_top1": {"correct": qwen, "accuracy": qwen / n if n else None},
        "qwen_replacement": {"correct": replacement, "accuracy": replacement / n if n else None,
                              "corrected": corrected, "damaged": damaged,
                              "net_gain": replacement - yolo},
        "conservative_confirmation": {"accepted": len(confirmed), "correct": confirmed_correct,
            "precision": confirmed_correct / len(confirmed) if confirmed else None,
            "coverage": len(confirmed) / n if n else None},
    }


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir()
    manifest = load(BASE / "manifest.json")
    newly_reviewed = {row["review_id"]: row for row in load(NEW)["rows"]}
    answer_key = load(ROOT / "artifacts/remaining_quality_review132_20260916/answer_key_DO_NOT_OPEN_BEFORE_REVIEW.json")
    new_by_source_id = {answer["source_candidate_id"]: newly_reviewed[answer["review_id"]]
                        for answer in answer_key}
    rows = []
    for item in manifest["items"]:
        if not (0.20 <= item["confidence"] < 0.80):
            continue
        response = load(BASE / "responses_qwen" / f"{item['id']}.json")["result"]
        if item.get("human_audit"):
            audit = item["human_audit"]
            human = item.get("human") if item.get("human") in CLASSES else "unknown"
            row = {"id": item["id"], "review_wave": "earlier130", "image": item["image"],
                   "source": item["image"].split("_")[0], "confidence": item["confidence"],
                   "yolo_class": item["yolo_class"], "qwen": response, "human_class": human,
                   "localization_valid": str(audit.get("localization_valid", "")).strip().upper(),
                   "single_target": str(audit.get("single_target", "")).strip().upper(),
                   "visually_sufficient": str(audit.get("visually_sufficient", "")).strip().upper(),
                   "mask_complete": "not_reviewed"}
        else:
            source = new_by_source_id[item["id"]]
            row = {"id": item["id"], "review_wave": "remaining132", "image": item["image"],
                   "source": source["source"], "confidence": item["confidence"],
                   "yolo_class": item["yolo_class"], "qwen": response,
                   "human_class": source["human_class"],
                   "localization_valid": source["localization_valid"],
                   "single_target": source["single_target"],
                   "visually_sufficient": source["visually_sufficient"],
                   "mask_complete": "N" if source["mask_comment_conflict"] else source["mask_complete"]}
        row["common_eligible"] = (row["localization_valid"] == row["single_target"]
                                  == row["visually_sufficient"] == "Y"
                                  and row["human_class"] in CLASSES)
        row["strict_mask_eligible"] = row["common_eligible"] and row["mask_complete"] == "Y"
        rows.append(row)
    if len(rows) != 262 or set(new_by_source_id) - {row["id"] for row in rows}:
        raise ValueError("The combined population is incomplete")
    common = [row for row in rows if row["common_eligible"]]
    strict_new = [row for row in rows if row["review_wave"] == "remaining132" and row["strict_mask_eligible"]]
    output = {
        "status": "complete candidate-level human review for every 0.20-0.80 candidate",
        "population": len(rows), "review_waves": dict(Counter(row["review_wave"] for row in rows)),
        "common_eligibility": "localization valid; single target; visually sufficient; known class; size already >=64",
        "common_eligible_metrics": metrics(common),
        "strict_mask_metrics_new132_only": metrics(strict_new),
        "mask_completeness_coverage": {"reviewed": 132, "not_reviewed_in_earlier_wave": 130},
        "limitations": [
            "Candidate observations, not independent physical objects; repeated frames remain.",
            "The earlier 130-item review did not include a separate mask-completeness field.",
            "Human eligibility is an oracle analysis and is not available online.",
            "Development validation result, not an independent test result.",
        ],
        "rows": rows,
    }
    (OUT / "result.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in output.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
