"""Make the 203-validation and 237-test localization counts auditable."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/count_derivation_203_237_20260928"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def band_counts(rows):
    bands = ((.40, .50), (.50, .60), (.60, .70), (.70, .80))
    return [
        {
            "band": f"{lo:.2f}-{hi:.2f}",
            "sample_candidates": sum(lo <= float(r["confidence"]) < hi for r in rows),
            "localized_iou50": sum(lo <= float(r["confidence"]) < hi and bool(r["localized"]) for r in rows),
            "not_localized": sum(lo <= float(r["confidence"]) < hi and not bool(r["localized"]) for r in rows),
        }
        for lo, hi in bands
    ]


def main():
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    val_fixed = load(ROOT / "artifacts/same_pool_confirmation_20260928/result.json")
    val_manifest = load(ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json")
    test_manifest = load(ROOT / "artifacts/waste10_full_C_selective_qwen_independent_test_20260924/frozen_qwen_sample/manifest.json")

    val_rows = [r for r in val_fixed["items"]["all"] if .40 <= float(r["confidence"]) < .80]
    old_by_key = {(x["image"], int(x["candidate"])): bool(x["localization_valid"])
                  for x in val_manifest["items"] if .40 <= float(x["confidence"]) < .80}
    val_differences = [
        {"image": r["image"], "candidate": r["candidate"],
         "old_manifest_localized": old_by_key[(r["image"], int(r["candidate"]))],
         "tp002_fixed_localized": bool(r["localized"])}
        for r in val_rows
        if old_by_key[(r["image"], int(r["candidate"]))] != bool(r["localized"])
    ]
    test_rows = [
        {"image": x["image"], "candidate": int(x["candidate"]), "confidence": float(x["confidence"]),
         "localized": bool(x["localization_valid"])}
        for x in test_manifest["items"]
    ]
    result = {
        "validation_203": {
            "starting_sample": 700,
            "starting_strata": "seven fixed confidence strata, 100 candidates each",
            "interval_filter": "retain 0.40<=C<0.80: four strata x 100",
            "after_interval_filter": len(val_rows),
            "matching_population": "for every validation image, all model-C candidates C>=Tp=0.02",
            "matching_rule": "class-agnostic one-to-one maximum-cardinality predicted-mask/GT-mask IoU>=0.50; fixed before interval/VLM analysis",
            "per_band": band_counts(val_rows),
            "localized_iou50": sum(r["localized"] for r in val_rows),
            "not_localized": sum(not r["localized"] for r in val_rows),
            "arithmetic": "45+40+51+67=203; 400-203=197",
            "old_manifest_warning": {
                "old_count": sum(old_by_key.values()),
                "reason": "the original validation manifest matched before applying the frozen Tp=0.02 eligible population, allowing sub-Tp predictions to compete for GT",
                "changed_flags": len(val_differences),
                "differences": val_differences,
            },
        },
        "test_237": {
            "starting_sample": len(test_rows),
            "starting_strata": "four fixed confidence strata 0.40-0.80, 100 candidates each",
            "matching_population": "for every test image, all model-C candidates C>=Tp=0.02",
            "matching_rule": "class-agnostic one-to-one maximum-cardinality predicted-mask/GT-mask IoU>=0.50; fixed before sampling outcomes and VLM analysis",
            "per_band": band_counts(test_rows),
            "localized_iou50": sum(r["localized"] for r in test_rows),
            "not_localized": sum(not r["localized"] for r in test_rows),
            "arithmetic": "35+55+66+81=237; 400-237=163",
        },
    }
    assert result["validation_203"]["localized_iou50"] == 203
    assert result["test_237"]["localized_iou50"] == 237
    OUT.mkdir(parents=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
