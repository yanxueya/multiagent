"""Build a candidate-level probability sample for model-C Qwen interval calibration."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923"
OUT = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
SEED = "waste10-C-qwen-probability-sample-v1"
BANDS = (
    (0.30, 0.40),
    (0.40, 0.50),
    (0.50, 0.60),
    (0.60, 0.70),
    (0.70, 0.80),
    (0.80, 0.85),
    (0.85, 0.90),
)
N_PER_BAND = 100


def load_helper():
    path = ROOT / "paper_experiments/scripts/calibrate_model_c_vlm_thresholds.py"
    spec = importlib.util.spec_from_file_location("model_c_vlm_sample_helper", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def sample_rank(row: dict) -> str:
    value = f"{SEED}|{row['image']}|{row['candidate']}|{row['confidence']:.12f}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite {OUT}")
    helper = load_helper()
    cache = json.loads((CACHE_DIR / "public_cache.json").read_text(encoding="utf-8"))
    inventory = helper.candidate_inventory("public", cache)
    dataset = Path(cache["dataset"])
    OUT.mkdir(parents=True)
    pair_dir = OUT / "pairs"
    pair_dir.mkdir()

    items = []
    stratum_records = []
    for low, high in BANDS:
        stratum = f"{low:.2f}-{high:.2f}"
        pool = [row for row in inventory if low <= row["confidence"] < high]
        pool.sort(key=sample_rank)
        sample = pool[: min(N_PER_BAND, len(pool))]
        n_population = len(pool)
        n_sample = len(sample)
        if n_sample == 0:
            raise RuntimeError(f"Empty stratum {stratum}")
        stratum_records.append(
            {
                "stratum": stratum,
                "population_candidates": n_population,
                "sample_candidates": n_sample,
                "inclusion_probability": n_sample / n_population,
                "expansion_weight": n_population / n_sample,
            }
        )
        for row in sample:
            identifier = f"PRB{len(items) + 1:04d}"
            image_path = dataset / "images/val" / row["image"]
            paths = helper.make_pair(image_path, row["prediction"], pair_dir, identifier)
            items.append(
                {
                    "id": identifier,
                    "domain": "public",
                    "source_group": helper.source_group(row["image"]),
                    "image": row["image"],
                    "candidate": row["candidate"],
                    "confidence_band": stratum,
                    "yolo_class": row["yolo_class"],
                    "confidence": row["confidence"],
                    "gt_class": row["gt_class"],
                    "localization_valid": row["localization_valid"],
                    "yolo_correct": row["yolo_correct"],
                    "best_mask_iou": row["best_mask_iou"],
                    "selection_rank": sample_rank(row),
                    "inclusion_probability": n_sample / n_population,
                    "expansion_weight": n_population / n_sample,
                    "paths": paths,
                    "hashes": [helper.sha256(Path(path)) for path in paths],
                }
            )

    manifest = {
        "status": "candidate-level stratified probability sample for threshold recalibration",
        "split": "public val",
        "test_split_used": False,
        "seed": SEED,
        "weights": cache["weights"],
        "weights_sha256": cache["weights_sha256"],
        "source_cache_hash": helper.sha256(CACHE_DIR / "public_cache.json"),
        "selection": {
            "unit": "individual YOLO candidate, not image",
            "method": "deterministic SHA-256 rank within each confidence stratum; simple random sampling without replacement approximation",
            "one_candidate_per_image": False,
            "n_per_stratum_target": N_PER_BAND,
            "strata": stratum_records,
        },
        "system": helper.SYSTEM,
        "user": helper.USER,
        "items": items,
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out": str(OUT),
                "items": len(items),
                "strata": stratum_records,
                "manifest_sha256": helper.sha256(OUT / "manifest.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
