"""Prepare and report a deterministic model-C selective-Qwen calibration sample.

Preparation never uses class correctness, object size, border contact, source,
or VLM output for selection.  Public candidates are sampled by fixed hash in
six confidence bands with at most one candidate per image.  All laboratory
validation candidates above 0.20 are retained.  Qwen requests are executed by
``scripts/llm/run_pure_qwen_verifier.py`` so the production confirmation-only
rule and request validation are reused unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.perception.pure_qwen_verifier import Thresholds, decide
from wastekg.llm.pure_qwen_prompt import (
    CATEGORY_REFERENCE,
    RESPONSE_SCHEMA_VERSION,
    SYSTEM_PROMPT_V3 as SYSTEM,
    USER_PROMPT_V3 as USER,
)


CACHE_DIR = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923"
OUT = ROOT / "artifacts/waste10_full_C_vlm_threshold_calibration_20260923"
RUN = OUT / "qwen_replay_complete"
CONFIRM = OUT / "confirmation_080_085"
SEED = "waste10-full-C-vlm-threshold-calibration-v1"
BANDS = (
    (0.20, 0.30),
    (0.30, 0.60),
    (0.60, 0.80),
    (0.80, 0.90),
    (0.90, 0.95),
    (0.95, 1.0000001),
)
PUBLIC_PER_BAND = 50
TR_GRID = (0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60, 0.70, 0.80, 0.85, 0.90)
TA_GRID = (0.80, 0.85, 0.90, 0.95)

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


def rank_key(domain: str, image: str, candidate: int) -> str:
    raw = f"{SEED}|{domain}|{image}|{candidate}".encode()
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
    return [(gt_index, pred_index) for pred_index, gt_index in sorted(owners.items())]


def band_name(low: float, high: float) -> str:
    return f"{low:.2f}-{min(high, 1.0):.2f}"


def source_group(image: str) -> str:
    lower = image.lower()
    if lower.startswith("codd_"):
        return "CODD"
    if lower.startswith("instseg_"):
        parts = lower.split("_")
        return f"InstSeg-{parts[1]}" if len(parts) > 1 else "InstSeg"
    if lower.startswith("glassdebris_"):
        return "GlassDebris"
    return "other"


def expand_crop(image: Image.Image, box, padding: float = 0.30) -> Image.Image:
    x1, y1, x2, y2 = map(float, box)
    width = max(1.0, x2 - x1)
    height = max(1.0, y2 - y1)
    crop_box = (
        max(0, math.floor(x1 - padding * width)),
        max(0, math.floor(y1 - padding * height)),
        min(image.width, math.ceil(x2 + padding * width)),
        min(image.height, math.ceil(y2 + padding * height)),
    )
    crop = image.crop(crop_box)
    longest = max(crop.size)
    if longest < 512:
        scale = 512 / max(1, longest)
        crop = crop.resize(
            (max(1, round(crop.width * scale)), max(1, round(crop.height * scale))),
            Image.Resampling.LANCZOS,
        )
    crop.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    return crop


def make_pair(image_path: Path, prediction: dict, folder: Path, identifier: str):
    with Image.open(image_path) as raw:
        original = raw.convert("RGB")
    full = original.copy()
    draw = ImageDraw.Draw(full)
    points = [tuple(map(float, point)) for point in prediction["mask_polygon"]]
    line_width = max(3, round(max(full.size) / 300))
    if len(points) >= 3:
        draw.line(points + [points[0]], fill=(255, 0, 255), width=line_width)
    else:
        draw.rectangle(prediction["bbox_xyxy"], outline=(255, 0, 255), width=line_width)
    full.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
    crop = expand_crop(original, prediction["bbox_xyxy"])
    paths = [folder / f"{identifier}_full.jpg", folder / f"{identifier}_crop.jpg"]
    full.save(paths[0], quality=93)
    crop.save(paths[1], quality=93)
    return [str(path.resolve()) for path in paths]


def candidate_inventory(domain: str, cache: dict):
    rows = []
    classes = cache["classes"]
    for image_index, record in enumerate(cache["records"]):
        matrix = np.asarray(record["mask_iou"], dtype=float)
        pairs = maximum_cardinality_matches(matrix) if matrix.size else []
        owner = {pred_index: gt_index for gt_index, pred_index in pairs}
        for pred_index, prediction in enumerate(record["predictions"]):
            confidence = float(prediction["confidence"])
            if confidence < 0.20:
                continue
            gt_index = owner.get(pred_index)
            gt_class = (
                classes[str(record["gt_classes"][gt_index])]
                if gt_index is not None
                else None
            )
            rows.append(
                {
                    "domain": domain,
                    "image_index": image_index,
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
                    "rank": rank_key(domain, record["image"], prediction["candidate"]),
                }
            )
    return rows


def select_public(rows: list[dict]) -> list[dict]:
    pools = {}
    for low, high in BANDS:
        name = band_name(low, high)
        pools[name] = sorted(
            [row for row in rows if low <= row["confidence"] < high],
            key=lambda row: row["rank"],
        )
    selected = []
    used_images: set[str] = set()
    # Fill the sparsest image-level band first, preserving one public candidate
    # per image across the complete calibration sample.
    order = sorted(
        pools,
        key=lambda name: len({row["image"] for row in pools[name]}),
    )
    for name in order:
        chosen = []
        for row in pools[name]:
            if row["image"] in used_images:
                continue
            chosen.append(row)
            used_images.add(row["image"])
            if len(chosen) == PUBLIC_PER_BAND:
                break
        if len(chosen) != PUBLIC_PER_BAND:
            raise RuntimeError(f"Insufficient unique public images in band {name}: {len(chosen)}")
        for row in chosen:
            row["band"] = name
        selected.extend(chosen)
    return selected


def prepare() -> None:
    if OUT.exists():
        raise FileExistsError(OUT)
    public_cache = load(CACHE_DIR / "public_cache.json")
    lab_cache = load(CACHE_DIR / "lab_cache.json")
    OUT.mkdir(parents=True)
    pair_dir = OUT / "pairs"
    pair_dir.mkdir()

    public_inventory = candidate_inventory("public", public_cache)
    lab_inventory = candidate_inventory("lab", lab_cache)
    selected = select_public(public_inventory) + sorted(
        lab_inventory, key=lambda row: (row["image"], row["candidate"])
    )
    datasets = {
        "public": Path(public_cache["dataset"]),
        "lab": Path(lab_cache["dataset"]),
    }
    items = []
    for index, row in enumerate(selected, start=1):
        identifier = f"CVAL{index:04d}"
        image_path = datasets[row["domain"]] / "images" / "val" / row["image"]
        paths = make_pair(image_path, row["prediction"], pair_dir, identifier)
        items.append(
            {
                "id": identifier,
                "domain": row["domain"],
                "source_group": source_group(row["image"]),
                "image": row["image"],
                "candidate": row["candidate"],
                "confidence_band": next(
                    (
                        band_name(low, high)
                        for low, high in BANDS
                        if low <= row["confidence"] < high
                    ),
                    "outside",
                ),
                "yolo_class": row["yolo_class"],
                "confidence": row["confidence"],
                "gt_class": row["gt_class"],
                "localization_valid": row["localization_valid"],
                "yolo_correct": row["yolo_correct"],
                "best_mask_iou": row["best_mask_iou"],
                "selection_rank": row["rank"],
                "paths": paths,
                "hashes": [sha256(Path(path)) for path in paths],
            }
        )

    manifest = {
        "status": "model-C validation selective-Qwen calibration sample",
        "split": "val",
        "test_split_used": False,
        "seed": SEED,
        "weights": public_cache["weights"],
        "weights_sha256": public_cache["weights_sha256"],
        "source_cache_hashes": {
            "public": sha256(CACHE_DIR / "public_cache.json"),
            "lab": sha256(CACHE_DIR / "lab_cache.json"),
        },
        "selection": {
            "public": (
                "50 candidates per fixed confidence band by deterministic SHA-256 rank; "
                "at most one candidate per image; selection ignores source, class, "
                "correctness, mask size, border contact and VLM result"
            ),
            "lab": "all validation candidates with confidence >=0.20",
            "public_bands": [band_name(low, high) for low, high in BANDS],
            "public_per_band": PUBLIC_PER_BAND,
        },
        "system": SYSTEM,
        "user": USER,
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
        "items": items,
    }
    save(OUT / "manifest.json", manifest)
    summary = {
        "items": len(items),
        "public_items": sum(item["domain"] == "public" for item in items),
        "lab_items": sum(item["domain"] == "lab" for item in items),
        "qwen_calls_for_tr020_ta095": sum(
            0.20 <= item["confidence"] < 0.95 for item in items
        ),
        "public_band_counts": {
            name: sum(
                item["domain"] == "public" and item["confidence_band"] == name
                for item in items
            )
            for name in [band_name(low, high) for low, high in BANDS]
        },
        "domain_truth_counts": {
            domain: {
                "localized": sum(
                    item["domain"] == domain and item["localization_valid"] for item in items
                ),
                "yolo_correct": sum(
                    item["domain"] == domain and item["yolo_correct"] for item in items
                ),
            }
            for domain in ("public", "lab")
        },
    }
    save(OUT / "preparation.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def wilson_interval(successes: int, total: int, z: float = 1.96):
    if not total:
        return None
    proportion = successes / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    radius = (
        z
        * math.sqrt(
            proportion * (1 - proportion) / total + z * z / (4 * total * total)
        )
        / denominator
    )
    return [center - radius, center + radius]


def report() -> None:
    if not RUN.is_dir():
        raise FileNotFoundError(RUN)
    manifest = load(OUT / "manifest.json")
    run = load(RUN / "result.json")
    run_by_id = {row["id"]: row for row in run["items"]}
    if set(run_by_id) != {item["id"] for item in manifest["items"]}:
        raise ValueError("Manifest/run item mismatch")

    items = []
    for source in manifest["items"]:
        row = run_by_id[source["id"]]
        items.append({**source, "vlm_evidence": row["vlm_evidence"]})

    combinations = []
    for tr in TR_GRID:
        for ta in TA_GRID:
            if ta <= tr:
                continue
            thresholds = Thresholds(0.02, tr, ta)
            verdicts = []
            for item in items:
                verdict = decide(
                    item["yolo_class"],
                    item["confidence"],
                    thresholds,
                    item["vlm_evidence"],
                )
                verdicts.append((item, verdict))
            domain_rows = {}
            for domain in ("public", "lab"):
                selected = [(item, verdict) for item, verdict in verdicts if item["domain"] == domain]
                accepted = [item for item, verdict in selected if verdict["status"] == "accepted"]
                correct = sum(item["yolo_correct"] for item in accepted)
                ordered = sorted((item for item, _ in selected), key=lambda item: (-item["confidence"], item["id"]))
                baseline = ordered[: len(accepted)]
                baseline_correct = sum(item["yolo_correct"] for item in baseline)
                calls = sum(verdict["vlm_required"] for _, verdict in selected)
                domain_rows[domain] = {
                    "sample_candidates": len(selected),
                    "accepted": len(accepted),
                    "correct_accepted": correct,
                    "accepted_precision": correct / len(accepted) if accepted else None,
                    "accepted_precision_wilson95": wilson_interval(correct, len(accepted)),
                    "vlm_calls": calls,
                    "same_count_yolo_correct": baseline_correct,
                    "gain_correct_vs_same_count_yolo": correct - baseline_correct,
                }
            combinations.append(
                {
                    "tp": 0.02,
                    "tr": tr,
                    "ta": ta,
                    "domains": domain_rows,
                    "public_gain": domain_rows["public"]["gain_correct_vs_same_count_yolo"],
                    "lab_gain": domain_rows["lab"]["gain_correct_vs_same_count_yolo"],
                    "total_calls": sum(row["vlm_calls"] for row in domain_rows.values()),
                }
            )

    feasible = [
        row
        for row in combinations
        if row["public_gain"] > 0 and row["lab_gain"] >= 0
    ]
    if feasible:
        best_gain = max(row["public_gain"] for row in feasible)
        gain_best = [row for row in feasible if row["public_gain"] == best_gain]
        chosen = min(gain_best, key=lambda row: row["total_calls"])
        status = "positive_incremental_vlm_value_observed"
    else:
        chosen = None
        status = "no_threshold_pair_proves_positive_incremental_vlm_value"

    bands = {}
    for domain in ("public", "lab"):
        bands[domain] = {}
        for name in sorted({item["confidence_band"] for item in items}):
            subset = [
                item
                for item in items
                if item["domain"] == domain and item["confidence_band"] == name
            ]
            called = [item for item in subset if item["confidence"] < 0.95]
            accepted = [
                item
                for item in called
                if item["vlm_evidence"] is not None
                and item["vlm_evidence"]["decision"] == "supported"
                and item["vlm_evidence"]["top_1_class"] == item["yolo_class"]
            ]
            correct = sum(item["yolo_correct"] for item in accepted)
            raw_correct = sum(item["yolo_correct"] for item in called)
            errors = len(called) - raw_correct
            rejected_errors = sum(
                not item["yolo_correct"] and item not in accepted for item in called
            )
            ordered = sorted(called, key=lambda item: (-item["confidence"], item["id"]))
            same_count_correct = sum(
                item["yolo_correct"] for item in ordered[: len(accepted)]
            )
            bands[domain][name] = {
                "called": len(called),
                "raw_yolo_correct": raw_correct,
                "raw_yolo_accuracy": raw_correct / len(called) if called else None,
                "vlm_accepted": len(accepted),
                "vlm_correct_accepted": correct,
                "vlm_accept_precision": correct / len(accepted) if accepted else None,
                "correct_retention": correct / raw_correct if raw_correct else None,
                "error_rejection": rejected_errors / errors if errors else None,
                "same_count_yolo_correct": same_count_correct,
                "gain_correct_vs_same_count_yolo": correct - same_count_correct,
            }

    result = {
        "status": status,
        "selection_rule": (
            "Require positive public gain versus an equal-size YOLO confidence subset and "
            "non-negative laboratory gain; maximize public gain, then minimize calls. No "
            "cross-domain or confidence-band weighting is used."
        ),
        "structural_tp": 0.02,
        "grid": {"tr": TR_GRID, "ta": TA_GRID},
        "chosen": chosen,
        "combinations": combinations,
        "band_diagnostics": bands,
        "sample": {
            "manifest_sha256": sha256(OUT / "manifest.json"),
            "items": len(items),
            "public": sum(item["domain"] == "public" for item in items),
            "lab": sum(item["domain"] == "lab" for item in items),
            "failed_or_invalid_qwen": sum(
                item["confidence"] < 0.95 and item["vlm_evidence"] is None for item in items
            ),
        },
        "limitations": [
            "Validation-only development result; test data are not used.",
            "Original dataset labels and fixed Mask-IoU matching are used without manual overrides.",
            "Public sampling is deterministic and confidence-stratified, not a census.",
            "Laboratory validation contains few errors, so it cannot demonstrate positive semantic correction.",
        ],
    }
    save(OUT / "calibration_result.json", result)
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "combinations"},
            ensure_ascii=False,
            indent=2,
        )
    )


def prepare_confirmation() -> None:
    if CONFIRM.exists():
        raise FileExistsError(CONFIRM)
    cache = load(CACHE_DIR / "public_cache.json")
    development = load(OUT / "manifest.json")
    used_images = {
        item["image"] for item in development["items"] if item["domain"] == "public"
    }
    candidates = [
        row
        for row in candidate_inventory("public", cache)
        if 0.80 <= row["confidence"] < 0.85 and row["image"] not in used_images
    ]
    candidates.sort(
        key=lambda row: hashlib.sha256(
            f"waste10-C-confirm-080-085-v1|{row['image']}|{row['candidate']}".encode()
        ).hexdigest()
    )
    selected = []
    selected_images = set()
    for row in candidates:
        if row["image"] in selected_images:
            continue
        selected.append(row)
        selected_images.add(row["image"])
        if len(selected) == 120:
            break
    if len(selected) != 120:
        raise RuntimeError(f"Only {len(selected)} independent confirmation images available")

    CONFIRM.mkdir(parents=True)
    pair_dir = CONFIRM / "pairs"
    pair_dir.mkdir()
    dataset = Path(cache["dataset"])
    items = []
    for index, row in enumerate(selected, start=1):
        identifier = f"CCONF{index:03d}"
        image_path = dataset / "images" / "val" / row["image"]
        paths = make_pair(image_path, row["prediction"], pair_dir, identifier)
        items.append(
            {
                "id": identifier,
                "domain": "public",
                "source_group": source_group(row["image"]),
                "image": row["image"],
                "candidate": row["candidate"],
                "confidence_band": "0.80-0.85",
                "yolo_class": row["yolo_class"],
                "confidence": row["confidence"],
                "gt_class": row["gt_class"],
                "localization_valid": row["localization_valid"],
                "yolo_correct": row["yolo_correct"],
                "best_mask_iou": row["best_mask_iou"],
                "paths": paths,
                "hashes": [sha256(Path(path)) for path in paths],
            }
        )
    manifest = {
        "status": "independent validation confirmation of Tr=0.80, Ta=0.85",
        "split": "val",
        "test_split_used": False,
        "weights": cache["weights"],
        "weights_sha256": cache["weights_sha256"],
        "source_cache_sha256": sha256(CACHE_DIR / "public_cache.json"),
        "excluded_development_images": len(used_images),
        "selection": (
            "120 previously unused public-val images; one candidate per image; fixed SHA-256 "
            "rank within 0.80<=confidence<0.85; no class, correctness, size, border, source or "
            "VLM criterion"
        ),
        "system": SYSTEM,
        "user": USER,
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
        "items": items,
    }
    save(CONFIRM / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "items": len(items),
                "unique_images": len({item["image"] for item in items}),
                "raw_yolo_correct": sum(item["yolo_correct"] for item in items),
                "localized": sum(item["localization_valid"] for item in items),
                "manifest_sha256": sha256(CONFIRM / "manifest.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def report_confirmation() -> None:
    replay = CONFIRM / "qwen_replay_complete" / "result.json"
    if not replay.is_file():
        raise FileNotFoundError(replay)
    manifest = load(CONFIRM / "manifest.json")
    run = load(replay)
    run_by_id = {row["id"]: row for row in run["items"]}
    rows = []
    for item in manifest["items"]:
        result = run_by_id[item["id"]]
        accepted = result["status"] == "accepted"
        rows.append({**item, "accepted": accepted, "vlm_evidence": result["vlm_evidence"]})
    accepted = [row for row in rows if row["accepted"]]
    correct = sum(row["yolo_correct"] for row in accepted)
    ordered = sorted(rows, key=lambda row: (-row["confidence"], row["id"]))
    same_count_correct = sum(row["yolo_correct"] for row in ordered[: len(accepted)])
    raw_correct = sum(row["yolo_correct"] for row in rows)
    raw_errors = len(rows) - raw_correct
    rejected_errors = sum(not row["yolo_correct"] and not row["accepted"] for row in rows)

    rng = np.random.default_rng(20260923)
    deltas = []
    for _ in range(10000):
        indices = rng.integers(0, len(rows), len(rows))
        sample = [rows[int(index)] for index in indices]
        sample_accepted = [row for row in sample if row["accepted"]]
        sample_correct = sum(row["yolo_correct"] for row in sample_accepted)
        sample_ordered = sorted(
            sample, key=lambda row: (-row["confidence"], row["id"])
        )
        sample_baseline = sum(
            row["yolo_correct"]
            for row in sample_ordered[: len(sample_accepted)]
        )
        deltas.append(sample_correct - sample_baseline)
    interval = [float(value) for value in np.quantile(deltas, [0.025, 0.975])]
    gain = correct - same_count_correct
    result = {
        "status": (
            "confirmed_positive_incremental_value"
            if gain > 0 and interval[0] > 0
            else "positive_point_estimate_not_statistically_confirmed"
            if gain > 0
            else "no_positive_incremental_value"
        ),
        "thresholds_under_confirmation": {"Tp": 0.02, "Tr": 0.80, "Ta": 0.85},
        "candidates": len(rows),
        "raw_yolo_correct": raw_correct,
        "raw_yolo_accuracy": raw_correct / len(rows),
        "vlm_accepted": len(accepted),
        "vlm_correct_accepted": correct,
        "vlm_accept_precision": correct / len(accepted) if accepted else None,
        "vlm_accept_precision_wilson95": wilson_interval(correct, len(accepted)),
        "correct_retention": correct / raw_correct if raw_correct else None,
        "error_rejection": rejected_errors / raw_errors if raw_errors else None,
        "same_count_yolo_correct": same_count_correct,
        "gain_correct_vs_same_count_yolo": gain,
        "gain_bootstrap95": interval,
        "qwen_failed_or_invalid": sum(
            row["vlm_evidence"] is None for row in rows
        ),
        "manifest_sha256": sha256(CONFIRM / "manifest.json"),
        "decision_rule": (
            "Only claim confirmation when gain versus equal-size YOLO is positive and the "
            "image-level candidate bootstrap 95% lower bound is above zero."
        ),
    }
    save(CONFIRM / "confirmation_result.json", result)
    import importlib.util

    plotting_path = ROOT / "paper_experiments/scripts/cache_and_analyze_model_c_validation.py"
    spec = importlib.util.spec_from_file_location("model_c_threshold_plotting", plotting_path)
    plotting = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(plotting)
    plotting.plot_curves(
        {
            "public": load(CACHE_DIR / "public_cache.json"),
            "lab": load(CACHE_DIR / "lab_cache.json"),
        },
        {"Tp": 0.02, "Tr": 0.80, "Ta": 0.85},
        OUT,
        stem="threshold_curve_frozen_development",
        title="Frozen model-C development thresholds after YOLO and Qwen validation",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=("prepare", "report", "prepare-confirmation", "report-confirmation")
    )
    args = parser.parse_args()
    {
        "prepare": prepare,
        "report": report,
        "prepare-confirmation": prepare_confirmation,
        "report-confirmation": report_confirmation,
    }[args.mode]()


if __name__ == "__main__":
    main()
