"""Evaluate VLM semantics only on human-confirmed eligible candidates."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/val_pure_qwen_unweighted_20260916_v2"
OUT = ROOT / "artifacts/eligible_vlm_subset_20260916"
CLASSES = {
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam", "metal",
    "soft_plastic", "hard_plastic", "paperboard", "glass",
}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def eligible(item):
    audit = item.get("human_audit") or {}
    return (
        item["short_side_at_640"] >= 64
        and all(str(audit.get(key, "")).strip().upper() == "Y"
                for key in ("localization_valid", "single_target", "visually_sufficient"))
        and item.get("human") in CLASSES
    )


def evaluate(items, low, high):
    rows = []
    for item in items:
        if not eligible(item) or not (low <= item["confidence"] < high) or not item.get("paths"):
            continue
        response = load(BASE / "responses_qwen" / f"{item['id']}.json")["result"]
        rows.append({
            "id": item["id"], "yolo": item["yolo_class"], "human": item["human"],
            "qwen": response["top_1_class"], "decision": response["decision"],
        })
    n = len(rows)
    yolo_correct = sum(row["yolo"] == row["human"] for row in rows)
    qwen_correct = sum(row["qwen"] == row["human"] for row in rows)
    replacement_correct = sum(
        (row["qwen"] if row["decision"] == "supported" else row["yolo"]) == row["human"]
        for row in rows
    )
    corrected = sum(row["yolo"] != row["human"] and row["decision"] == "supported"
                    and row["qwen"] == row["human"] for row in rows)
    damaged = sum(row["yolo"] == row["human"] and row["decision"] == "supported"
                  and row["qwen"] != row["human"] for row in rows)
    confirmed = [row for row in rows if row["decision"] == "supported"
                 and row["qwen"] == row["yolo"]]
    confirmed_correct = sum(row["yolo"] == row["human"] for row in confirmed)
    return {
        "band": [low, high], "n": n,
        "yolo": {"correct": yolo_correct, "accuracy": yolo_correct / n},
        "qwen_top1": {"correct": qwen_correct, "accuracy": qwen_correct / n},
        "qwen_replacement": {"correct": replacement_correct,
                              "accuracy": replacement_correct / n,
                              "corrected": corrected, "damaged": damaged,
                              "net_gain": replacement_correct - yolo_correct},
        "conservative_confirmation": {
            "accepted": len(confirmed), "correct": confirmed_correct,
            "precision": confirmed_correct / len(confirmed) if confirmed else None,
            "coverage": len(confirmed) / n,
        },
        "items": rows,
    }


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir()
    manifest = load(BASE / "manifest.json")
    result = {
        "status": "human-confirmed eligible development subset; not full-population estimate",
        "eligibility": "short_side_at_640>=64; localization_valid=Y; single_target=Y; visually_sufficient=Y; known human class",
        "source_manifest": str(BASE / "manifest.json"),
        "bands": [evaluate(manifest["items"], 0.20, 0.80),
                  evaluate(manifest["items"], 0.20, 0.90)],
        "limitations": [
            "Human-audited development subset; not an unbiased full validation sample.",
            "Continuous-frame repeated objects may remain.",
            "Eligibility uses human labels unavailable to the online system.",
        ],
    }
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**result, "bands": [{k: v for k, v in band.items() if k != "items"}
                                          for band in result["bands"]]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
