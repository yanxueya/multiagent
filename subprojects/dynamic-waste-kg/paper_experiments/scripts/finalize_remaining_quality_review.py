"""Normalize and summarize the completed 132-item blinded quality review."""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/remaining_quality_review132_20260916"
RESPONSES = ROOT / "artifacts/val_pure_qwen_unweighted_20260916_v2/responses_qwen"
CLASS_MAP = {
    "concrete": "concrete", "brick": "brick", "硬塑料": "hard_plastic",
    "纸板": "paperboard", "木头": "wood", "木板": "wood", "泡沫": "foam",
    "软塑料": "soft_plastic", "金属": "metal", "监护": "metal",
    "石膏板": "gypsum_board", "石膏": "gypsum_board", "玻璃": "glass",
    "unknown": "unknown", "": "unknown", "unknown木头或瓷砖吧": "unknown",
}
KNOWN = set(CLASS_MAP.values()) - {"unknown"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def ynu(value):
    value = value.strip().upper()
    if value not in {"Y", "N", "U"}:
        raise ValueError(f"Invalid Y/N/U value: {value!r}")
    return value


def source_of(image):
    if image.startswith("instseg_"):
        return "instseg"
    if image.startswith("codd_"):
        return "codd"
    if image.startswith("glassdebris_"):
        return "glassdebris"
    return "other"


def normalize_class(raw):
    raw = raw.strip()
    if "+" in raw:
        return "unknown", "multiple_materials"
    if raw not in CLASS_MAP:
        raise ValueError(f"Unmapped human class: {raw!r}")
    return CLASS_MAP[raw], None


def main():
    with (BASE / "review_form.csv").open(encoding="utf-8-sig", newline="") as handle:
        reviews = {row["review_id"]: row for row in csv.DictReader(handle)}
    answers = {row["review_id"]: row for row in load(BASE / "answer_key_DO_NOT_OPEN_BEFORE_REVIEW.json")}
    if reviews.keys() != answers.keys():
        raise ValueError("Review and answer-key IDs differ")

    normalized = []
    for review_id, review in reviews.items():
        answer = answers[review_id]
        human_class, class_issue = normalize_class(review["human_class_or_unknown"])
        group = review["same_object_group_optional"].strip()
        notes = review["notes"].strip()
        mask_comment_conflict = group.lower().startswith("mask")
        if mask_comment_conflict:
            notes = "; ".join(x for x in (notes, group) if x)
            group = ""
        elif group:
            digits = "".join(ch for ch in group if ch.isdigit())
            group = f"G{int(digits):03d}" if digits else group.upper()
        row = {
            "review_id": review_id, "image": answer["image"], "source": source_of(answer["image"]),
            "candidate_index": answer["candidate_index"], "confidence": answer["confidence"],
            "short_side_at_640": answer["short_side_at_640"],
            "localization_valid": ynu(review["localization_valid_Y_N_U"]),
            "single_target": ynu(review["single_target_Y_N_U"]),
            "mask_complete": ynu(review["mask_complete_Y_N_U"]),
            "visually_sufficient": ynu(review["visually_sufficient_Y_N_U"]),
            "human_class": human_class, "class_issue": class_issue,
            "same_object_group": group, "notes": notes,
            "mask_comment_conflict": mask_comment_conflict,
            "yolo_class": answer["yolo_class"], "qwen": answer["qwen_response"],
        }
        row["eligible"] = (
            row["localization_valid"] == row["single_target"] == row["mask_complete"]
            == row["visually_sufficient"] == "Y"
            and row["human_class"] in KNOWN and not mask_comment_conflict
        )
        normalized.append(row)

    by_source = {}
    for source in sorted({row["source"] for row in normalized}):
        rows = [row for row in normalized if row["source"] == source]
        eligible = [row for row in rows if row["eligible"]]
        yolo_correct = sum(row["yolo_class"] == row["human_class"] for row in eligible)
        qwen_correct = sum(row["qwen"]["top_1_class"] == row["human_class"] for row in eligible)
        replacement_correct = sum(
            (row["qwen"]["top_1_class"] if row["qwen"]["decision"] == "supported"
             else row["yolo_class"]) == row["human_class"] for row in eligible)
        confirmed = [row for row in eligible if row["qwen"]["decision"] == "supported"
                     and row["qwen"]["top_1_class"] == row["yolo_class"]]
        confirmed_correct = sum(row["yolo_class"] == row["human_class"] for row in confirmed)
        by_source[source] = {
            "n": len(rows),
            "localization_valid": sum(row["localization_valid"] == "Y" for row in rows),
            "single_target": sum(row["single_target"] == "Y" for row in rows),
            "mask_complete": sum(row["mask_complete"] == "Y" and not row["mask_comment_conflict"] for row in rows),
            "visually_sufficient": sum(row["visually_sufficient"] == "Y" for row in rows),
            "eligible": len(eligible),
            "yolo_correct": yolo_correct,
            "yolo_accuracy": yolo_correct / len(eligible) if eligible else None,
            "qwen_top1_correct": qwen_correct,
            "qwen_top1_accuracy": qwen_correct / len(eligible) if eligible else None,
            "replacement_correct": replacement_correct,
            "replacement_accuracy": replacement_correct / len(eligible) if eligible else None,
            "confirm_accepted": len(confirmed),
            "confirm_correct": confirmed_correct,
            "confirm_precision": confirmed_correct / len(confirmed) if confirmed else None,
        }

    eligible = [row for row in normalized if row["eligible"]]
    output = {
        "status": "completed blinded review normalized; original CSV preserved",
        "n": len(normalized), "eligible": len(eligible), "by_source": by_source,
        "quality_failures": {
            "localization_invalid": sum(row["localization_valid"] != "Y" for row in normalized),
            "multiple_target": sum(row["single_target"] != "Y" for row in normalized),
            "mask_incomplete": sum(row["mask_complete"] != "Y" or row["mask_comment_conflict"] for row in normalized),
            "visually_insufficient": sum(row["visually_sufficient"] != "Y" for row in normalized),
            "unknown_or_mixed_class": sum(row["human_class"] not in KNOWN for row in normalized),
        },
        "normalization_notes": [
            "Chinese class labels mapped to the fixed 11-class vocabulary.",
            "Q127 user entry 监护 normalized to metal after visual inspection of the perforated metal channel.",
            "Values containing + treated as multiple-material unknown and are ineligible.",
            "Four mask comments entered in the repeat-group column moved to notes and conservatively treated as mask-incomplete.",
            "Blank review_status is not used; explicit quality fields determine eligibility.",
        ],
        "repeat_groups": dict(Counter(row["same_object_group"] for row in normalized if row["same_object_group"])),
        "rows": normalized,
    }
    (BASE / "normalized_review.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    (BASE / "summary_after_review.json").write_text(
        json.dumps({k: v for k, v in output.items() if k != "rows"}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in output.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
