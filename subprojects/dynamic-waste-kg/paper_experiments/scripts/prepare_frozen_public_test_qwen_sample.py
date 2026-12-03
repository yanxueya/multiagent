"""Freeze a probability sample for the independent public-test Qwen evaluation.

The sample is selected only by a deterministic hash within four confidence
strata.  Ground-truth matching, class correctness, object size, source and
image content never affect selection.  Localization-invalid candidates remain
eligible and count as errors if the verifier accepts them.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "artifacts/waste10_full_C_selective_qwen_independent_test_20260924"
CACHE_PATH = BASE / "public_test_cache.json"
OUT = BASE / "frozen_qwen_sample"
SEED = "waste10-full-C-independent-test-qwen-v1"
TP, TR, TA = 0.02, 0.40, 0.80
BANDS = ((0.40, 0.50), (0.50, 0.60), (0.60, 0.70), (0.70, 0.80))
N_PER_BAND = 100


def load_helper():
    path = ROOT / "paper_experiments/scripts/calibrate_model_c_vlm_thresholds.py"
    spec = importlib.util.spec_from_file_location("frozen_prompt_helper", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rank_key(image: str, candidate: int) -> str:
    raw = f"{SEED}|{image}|{candidate}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def maximum_cardinality_matches(matrix: np.ndarray, cutoff: float = 0.5):
    owners: dict[int, int] = {}

    def visit(gt_index: int, seen: set[int]) -> bool:
        for pred_index in np.argsort(-matrix[gt_index], kind="stable"):
            pred_index = int(pred_index)
            if matrix[gt_index, pred_index] < cutoff or pred_index in seen:
                continue
            seen.add(pred_index)
            if pred_index not in owners or visit(owners[pred_index], seen):
                owners[pred_index] = gt_index
                return True
        return False

    for gt_index in range(len(matrix)):
        visit(gt_index, set())
    return [(gt, pred) for pred, gt in sorted(owners.items())]


def inventory(cache: dict) -> list[dict]:
    classes = cache["classes"]
    rows = []
    for record in cache["records"]:
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        keep = [
            index
            for index, prediction in enumerate(record["predictions"])
            if float(prediction["confidence"]) >= TP
        ]
        selected_matrix = (
            matrix[:, keep]
            if keep
            else np.zeros((len(record["gt_classes"]), 0), dtype=np.float32)
        )
        pairs = maximum_cardinality_matches(selected_matrix)
        owner = {keep[local_pred]: gt for gt, local_pred in pairs}
        for pred_index in keep:
            prediction = record["predictions"][pred_index]
            confidence = float(prediction["confidence"])
            gt_index = owner.get(pred_index)
            gt_class = (
                classes[str(record["gt_classes"][gt_index])]
                if gt_index is not None
                else None
            )
            rows.append(
                {
                    "image": record["image"],
                    "candidate_index": pred_index,
                    "candidate": prediction["candidate"],
                    "prediction": prediction,
                    "confidence": confidence,
                    "yolo_class": prediction["class"],
                    "gt_index": gt_index,
                    "gt_class": gt_class,
                    "localization_valid": gt_index is not None,
                    "yolo_correct": gt_class is not None and prediction["class"] == gt_class,
                    "best_mask_iou": (
                        float(matrix[:, pred_index].max()) if len(matrix) else 0.0
                    ),
                    "selection_rank": rank_key(record["image"], prediction["candidate"]),
                }
            )
    return rows


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite frozen sample: {OUT}")
    helper = load_helper()
    cache = load(CACHE_PATH)
    dataset = Path(cache["dataset"])
    rows = inventory(cache)
    OUT.mkdir(parents=True)
    pair_dir = OUT / "pairs"
    pair_dir.mkdir()

    items = []
    strata = []
    for low, high in BANDS:
        stratum = f"{low:.2f}-{high:.2f}"
        pool = sorted(
            [row for row in rows if low <= row["confidence"] < high],
            key=lambda row: row["selection_rank"],
        )
        sample = pool[: min(N_PER_BAND, len(pool))]
        if len(sample) != N_PER_BAND:
            raise RuntimeError(f"Insufficient candidates in {stratum}: {len(sample)}")
        population_n = len(pool)
        inclusion_probability = len(sample) / population_n
        expansion_weight = population_n / len(sample)
        strata.append(
            {
                "stratum": stratum,
                "population_candidates": population_n,
                "sample_candidates": len(sample),
                "inclusion_probability": inclusion_probability,
                "expansion_weight": expansion_weight,
            }
        )
        for row in sample:
            identifier = f"CTEST{len(items) + 1:04d}"
            image_path = dataset / "images/test" / row["image"]
            paths = helper.make_pair(image_path, row["prediction"], pair_dir, identifier)
            items.append(
                {
                    "id": identifier,
                    "domain": "public_test",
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
                    "selection_rank": row["selection_rank"],
                    "inclusion_probability": inclusion_probability,
                    "expansion_weight": expansion_weight,
                    "paths": paths,
                    "hashes": [sha256(Path(path)) for path in paths],
                }
            )

    all_confidences = [
        float(prediction["confidence"])
        for record in cache["records"]
        for prediction in record["predictions"]
    ]
    branch_counts = {
        "discarded_below_tp": sum(confidence < TP for confidence in all_confidences),
        "review_required_tp_to_tr": sum(TP <= row["confidence"] < TR for row in rows),
        "vlm_review_tr_to_ta": sum(TR <= row["confidence"] < TA for row in rows),
        "direct_accept_at_or_above_ta": sum(row["confidence"] >= TA for row in rows),
    }
    manifest = {
        "status": "frozen candidate-level probability sample for independent public-test evaluation",
        "split": "public test",
        "test_used_for_retuning": False,
        "seed": SEED,
        "weights": cache["weights"],
        "weights_sha256": cache["weights_sha256"],
        "source_cache_sha256": sha256(CACHE_PATH),
        "thresholds": {"tp": TP, "tr": TR, "ta": TA},
        "selection": {
            "unit": "individual YOLO candidate",
            "method": "deterministic SHA-256 rank within four fixed confidence strata",
            "selection_uses_ground_truth": False,
            "selection_uses_localization_quality": False,
            "selection_uses_class_correctness": False,
            "selection_uses_object_size_or_source": False,
            "localization_invalid_candidates_retained": True,
            "sample_target_per_stratum": N_PER_BAND,
            "strata": strata,
        },
        "population_branch_counts": branch_counts,
        "system": helper.SYSTEM,
        "user": helper.USER,
        "items": items,
    }
    manifest_path = OUT / "manifest.json"
    save(manifest_path, manifest)
    save(
        OUT / "sample_summary.json",
        {
            "manifest_sha256": sha256(manifest_path),
            "sample_candidates": len(items),
            "sample_unique_images": len({item["image"] for item in items}),
            "population_branch_counts": branch_counts,
            "strata": strata,
            "prompt_source": "frozen validation prompt; no test-driven edits",
        },
    )
    print((OUT / "sample_summary.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
