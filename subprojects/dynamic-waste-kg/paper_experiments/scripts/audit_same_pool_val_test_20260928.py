"""Audit validation and frozen test VLM results on identical candidate pools.

This script makes no API calls and changes no runtime thresholds. It reports
raw stratified-sample counts and expansion-weighted estimates separately.
"""
from __future__ import annotations

import json
from pathlib import Path

from evaluate_shape_aware_confirmation_gate import geometry


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "same_pool_val_test_20260928"


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def fourfold(rows: list[dict], weighted: bool = False) -> dict:
    weight = (lambda row: float(row["weight"])) if weighted else (lambda row: 1.0)
    a = sum(weight(row) for row in rows if row["correct"] and row["accept"])
    b = sum(weight(row) for row in rows if not row["correct"] and row["accept"])
    c = sum(weight(row) for row in rows if row["correct"] and not row["accept"])
    d = sum(weight(row) for row in rows if not row["correct"] and not row["accept"])
    n = a + b + c + d
    return {
        "n": n,
        "a_correct_accept": a,
        "b_wrong_accept": b,
        "c_correct_reject": c,
        "d_wrong_reject": d,
        "yolo_correct": a + c,
        "yolo_precision": ratio(a + c, n),
        "accepted": a + b,
        "accepted_precision": ratio(a, a + b),
        "coverage": ratio(a + b, n),
        "correct_retention": ratio(a, a + c),
        "error_rejection": ratio(d, b + d),
    }


def same_k(rows: list[dict]) -> dict:
    accepted = sum(row["accept"] for row in rows)
    ranked = sorted(rows, key=lambda row: (-row["confidence"], row["image"], row["candidate"]))
    correct = sum(row["correct"] for row in ranked[:accepted])
    qwen_correct = sum(row["correct"] and row["accept"] for row in rows)
    return {
        "k": accepted,
        "qwen_selected_correct": qwen_correct,
        "same_pool_yolo_topk_correct": correct,
        "delta_correct_at_k": qwen_correct - correct,
    }


def build_rows(manifest: dict, replay: dict, cache: dict) -> list[dict]:
    responses = {row["id"]: row for row in replay["items"]}
    predictions = {
        (record["image"], int(prediction["candidate"])): (record, prediction)
        for record in cache["records"]
        for prediction in record["predictions"]
    }
    rows = []
    for item in manifest["items"]:
        key = (item["image"], int(item["candidate"]))
        record, prediction = predictions[key]
        response = responses[item["id"]]
        evidence = response.get("vlm_evidence") or {}
        valid = bool(response.get("vlm_response_valid"))
        geom = geometry(record["shape"], prediction)
        rows.append(
            {
                "id": item["id"],
                "image": item["image"],
                "candidate": int(item["candidate"]),
                "source_group": item.get("source_group"),
                "band": item["confidence_band"],
                "confidence": float(item["confidence"]),
                "weight": float(item["expansion_weight"]),
                "localized": bool(item["localization_valid"]),
                "correct": bool(item["yolo_correct"]),
                "response_valid": valid,
                "accept": valid and evidence.get("top_1_class") == item["yolo_class"],
                "historical_size_eligible": bool(geom["shape_eligible"]),
            }
        )
    return rows


def summarize(name: str, manifest: dict, replay: dict, cache: dict) -> dict:
    rows = build_rows(manifest, replay, cache)
    output = {
        "split": manifest["split"],
        "sample_design": manifest["selection"],
        "response_protocol": replay["protocol"],
        "items": len(rows),
        "unique_images": len({row["image"] for row in rows}),
        "groups": [],
        "bands": [],
    }
    for eligibility in ("all", "historical_size"):
        eligible = rows if eligibility == "all" else [row for row in rows if row["historical_size_eligible"]]
        for localized_only in (False, True):
            selected = [row for row in eligible if not localized_only or row["localized"]]
            output["groups"].append(
                {
                    "eligibility": eligibility,
                    "gt_localized_only": localized_only,
                    "raw": fourfold(selected),
                    "weighted": fourfold(selected, weighted=True),
                    "same_k_raw": same_k(selected),
                    "invalid_responses": sum(not row["response_valid"] for row in selected),
                }
            )
    for band in sorted({row["band"] for row in rows}):
        selected = [row for row in rows if row["band"] == band]
        output["bands"].append(
            {
                "band": band,
                "raw_all": fourfold(selected),
                "raw_localized": fourfold([row for row in selected if row["localized"]]),
            }
        )
    return output


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    val_root = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923"
    test_root = ROOT / "artifacts" / "waste10_full_C_selective_qwen_independent_test_20260924"
    val = summarize(
        "val",
        load(val_root / "manifest.json"),
        load(val_root / "qwen_replay_final" / "result.json"),
        load(ROOT / "artifacts" / "waste10_full_C_validation_thresholds_20260923" / "public_cache.json"),
    )
    test = summarize(
        "test",
        load(test_root / "frozen_qwen_sample" / "manifest.json"),
        load(test_root / "frozen_qwen_sample" / "qwen_replay" / "result.json"),
        load(test_root / "public_test_cache.json"),
    )
    result = {
        "status": "paired same-candidate audit; no API calls and no threshold changes",
        "acceptance": "valid VLM Top-1 equals YOLO class; no relabeling",
        "eligibility_note": "historical_size is an observable sensitivity rule, not proof of localization or physical graspability",
        "validation": val,
        "test": test,
    }
    OUT.mkdir(parents=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    compact = {
        split: {
            "items": result[split]["items"],
            "unique_images": result[split]["unique_images"],
            "groups": result[split]["groups"],
        }
        for split in ("validation", "test")
    }
    print(json.dumps(compact, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
