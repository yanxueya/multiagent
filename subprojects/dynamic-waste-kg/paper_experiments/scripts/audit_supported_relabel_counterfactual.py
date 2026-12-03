"""Cached feasibility diagnostic; never changes production predictions or calls VLM."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"


def main():
    source = json.loads((ART / "localized_vlm_sample_diagnostic.json").read_text(encoding="utf-8"))
    categories = {row["yolo_class"] for row in source["items"]}
    items = []
    for row in source["items"]:
        change = (row["qwen_valid"] and row["qwen_decision"] == "supported"
                  and row["qwen_top1"] in categories and row["qwen_top1"] != row["yolo_class"])
        before = bool(row["yolo_correct_unique"])
        after = bool(row["qwen_top1_correct_unique"]) if change else before
        items.append({"id": row["id"], "image": row["image"],
                      "confidence_band": row["confidence_band"],
                      "unique_match": row["unique_match"], "change": change,
                      "yolo_correct": before, "counterfactual_correct": after})

    def summarize(rows):
        return {"n": len(rows), "changed": sum(r["change"] for r in rows),
                "before_correct": sum(r["yolo_correct"] for r in rows),
                "after_correct": sum(r["counterfactual_correct"] for r in rows),
                "corrected": sum(not r["yolo_correct"] and r["counterfactual_correct"] for r in rows),
                "damaged": sum(r["yolo_correct"] and not r["counterfactual_correct"] for r in rows),
                "net_correct_change": sum(int(r["counterfactual_correct"]) - int(r["yolo_correct"]) for r in rows)}

    localized = [row for row in items if row["unique_match"]]
    result = {
        "status": "post-hoc cached feasibility diagnostic; not an approved deployment rule or threshold selection",
        "rule": "Use Qwen Top-1 on supported valid-class disagreements; otherwise keep YOLO. No candidates rejected. Fixed confidence-first class-agnostic geometry assignment reused.",
        "qwen_api_calls": 0,
        "limitations": ["stratified candidate sample, not population estimate",
                        "old unmarked expanded crops remain confounded by nearby objects",
                        "fixed geometric matching sensitivity; not official mask AP",
                        "keeping YOLO on ambiguity is a counterfactual classifier, not certification of automatic-action safety",
                        "post-hoc positive net count is not independent evidence or a reason to freeze thresholds"],
        "all_sample_fixed_geometry": summarize(items),
        "localized_unique": summarize(localized),
        "localized_by_band": {band: summarize([r for r in localized if r["confidence_band"] == band])
                              for band in sorted({r["confidence_band"] for r in localized})},
        "items": items,
    }
    (ART / "supported_relabel_counterfactual.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
