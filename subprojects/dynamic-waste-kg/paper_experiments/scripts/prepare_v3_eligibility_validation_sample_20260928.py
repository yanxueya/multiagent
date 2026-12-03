"""Freeze the V3 validation sample after observable eligibility calibration.

Selection uses no GT, class correctness, or VLM response. A separate evaluation
key is written for later analysis and must not be used by the API runner.
"""
from __future__ import annotations

from collections import defaultdict, deque
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.pure_qwen_prompt import RESPONSE_SCHEMA_VERSION, SYSTEM_PROMPT_V3, USER_PROMPT_V3


CACHE_PATH = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
ELIGIBILITY_PATH = ROOT / "artifacts/vlm_input_eligibility_calibration_20260928/result.json"
OUT = ROOT / "artifacts/v3_eligibility_validation_sample_20260928"
SEED = "v3-eligibility-validation-sample-20260928-v1"
BANDS = ((.30, .40), (.40, .50), (.50, .60), (.60, .70), (.70, .80), (.80, .85), (.85, .90))
N_PER_BAND = 100


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stable_rank(row: dict) -> str:
    raw = f"{SEED}|{row['image']}|{row['candidate']}|{row['confidence']:.12f}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def source_group(name: str) -> str:
    lower = name.lower()
    if lower.startswith("codd_"):
        return "CODD"
    if lower.startswith("instseg_"):
        parts = lower.split("_")
        return f"InstSeg-{parts[1]}" if len(parts) > 1 else "InstSeg"
    if lower.startswith("glassdebris_"):
        return "GlassDebris"
    return "other"


def instseg_frame(name: str):
    match = re.match(r"instseg_(mix\d+)_rgb_(\d+)", name.lower())
    return (match.group(1), int(match.group(2))) if match else None


def box_iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    aa = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    bb = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = aa + bb - inter
    return inter / union if union else 0.0


def assign_repeat_clusters(rows: list[dict], shapes: dict[str, list[int]]) -> None:
    parent = list(range(len(rows)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[b] = a

    by_sequence = defaultdict(list)
    for index, row in enumerate(rows):
        parsed = instseg_frame(row["image"])
        if not parsed:
            continue
        sequence, frame = parsed
        height, width = shapes[row["image"]]
        x1, y1, x2, y2 = row["bbox_xyxy"]
        row["_sequence"], row["_frame"] = sequence, frame
        row["_normalized_box"] = [x1 / width, y1 / height, x2 / width, y2 / height]
        by_sequence[sequence].append(index)
    for sequence, indices in by_sequence.items():
        indices.sort(key=lambda i: rows[i]["_frame"])
        active = deque()
        for current in indices:
            frame = rows[current]["_frame"]
            while active and frame - rows[active[0]]["_frame"] > 12:
                active.popleft()
            for previous in active:
                if box_iou(rows[current]["_normalized_box"], rows[previous]["_normalized_box"]) >= .60:
                    union(current, previous)
            active.append(current)
    roots = {}
    next_id = 1
    for index, row in enumerate(rows):
        parsed = instseg_frame(row["image"])
        if parsed:
            root = find(index)
            if root not in roots:
                roots[root] = f"SEQ{next_id:05d}"
                next_id += 1
            row["sequence_cluster_id"] = roots[root]
        else:
            row["sequence_cluster_id"] = f"IMG:{row['image']}"
        for key in ("_sequence", "_frame", "_normalized_box"):
            row.pop(key, None)


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    cache = load(CACHE_PATH)
    eligibility = load(ELIGIBILITY_PATH)
    rows = [dict(row) for row in eligibility["items"] if row["p_nms05"]]
    records = {record["image"]: record for record in cache["records"]}
    predictions = {
        (record["image"], int(pred["candidate"])): pred
        for record in cache["records"] for pred in record["predictions"]
    }
    shapes = {record["image"]: record["shape"] for record in cache["records"]}
    assign_repeat_clusters(rows, shapes)
    used_images, used_clusters = set(), set()
    selected_by_band = {f"{lo:.2f}-{hi:.2f}": [] for lo, hi in BANDS}
    pools = {}
    for low, high in BANDS:
        band = f"{low:.2f}-{high:.2f}"
        pools[band] = sorted([r for r in rows if low <= r["confidence"] < high], key=stable_rank)

    # Round-robin gives every band the same opportunity to claim an unused image/cluster.
    while any(len(selected_by_band[b]) < N_PER_BAND for b in selected_by_band):
        progress = False
        for band in selected_by_band:
            if len(selected_by_band[band]) >= N_PER_BAND:
                continue
            candidate = next((r for r in pools[band]
                              if r["image"] not in used_images and r["sequence_cluster_id"] not in used_clusters
                              and r not in selected_by_band[band]), None)
            if candidate is None:
                continue
            selected_by_band[band].append(candidate)
            used_images.add(candidate["image"])
            used_clusters.add(candidate["sequence_cluster_id"])
            progress = True
        if not progress:
            break

    # If strict global uniqueness cannot fill a stratum, keep cluster uniqueness and
    # allow another candidate from a previously used image; every fallback is recorded.
    fallback = 0
    for band, selected in selected_by_band.items():
        chosen_keys = {(r["image"], r["candidate"]) for r in selected}
        for row in pools[band]:
            if len(selected) >= N_PER_BAND:
                break
            key = (row["image"], row["candidate"])
            if key in chosen_keys or row["sequence_cluster_id"] in used_clusters:
                continue
            row = dict(row)
            row["image_uniqueness_fallback"] = True
            selected.append(row)
            chosen_keys.add(key)
            used_clusters.add(row["sequence_cluster_id"])
            fallback += 1

    if any(len(v) < N_PER_BAND for v in selected_by_band.values()):
        raise RuntimeError({k: len(v) for k, v in selected_by_band.items()})

    helper_path = ROOT / "paper_experiments/scripts/calibrate_model_c_vlm_thresholds.py"
    spec = importlib.util.spec_from_file_location("v3_pair_helper", helper_path)
    helper = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(helper)
    dataset = Path(cache["dataset"])
    pair_dir = OUT / "pairs"
    pair_dir.mkdir(parents=True)
    items, key_items, strata = [], [], []
    for band, selected in selected_by_band.items():
        population = len(pools[band])
        strata.append({
            "stratum": band, "eligible_population_candidates": population,
            "sample_candidates": len(selected),
            "inclusion_probability_approx": len(selected) / population,
            "expansion_weight_approx": population / len(selected),
        })
        for row in selected:
            identifier = f"EVALV3{len(items) + 1:04d}"
            prediction = predictions[(row["image"], int(row["candidate"]))]
            paths = helper.make_pair(dataset / "images/val" / row["image"], prediction, pair_dir, identifier)
            public = {
                "id": identifier, "split": "public val", "source_group": source_group(row["image"]),
                "image": row["image"], "candidate": int(row["candidate"]), "confidence_band": band,
                "yolo_class": row["yolo_class"], "confidence": row["confidence"],
                "eligibility": {"class_agnostic_mask_nms_iou": .50, "survived": True},
                "sequence_cluster_id": row["sequence_cluster_id"],
                "global_image_unique": not row.get("image_uniqueness_fallback", False),
                "paths": paths, "hashes": [sha256(Path(p)) for p in paths],
                "selection_rank": stable_rank(row),
            }
            items.append(public)
            key_items.append({
                "id": identifier, "image": row["image"], "candidate": int(row["candidate"]),
                "localized_iou50": bool(row["localized"]), "yolo_class_correct": bool(row["correct"]),
            })
    manifest = {
        "status": "frozen V3 validation sample after observable E; no GT or VLM result used for selection",
        "seed": SEED, "split": "public val", "test_split_used": False,
        "weights": cache["weights"], "weights_sha256": cache["weights_sha256"],
        "source_cache_sha256": sha256(CACHE_PATH), "eligibility_result_sha256": sha256(ELIGIBILITY_PATH),
        "eligibility_E": "candidate survives confidence-descending class-agnostic predicted-mask NMS at mask IoU 0.50 within the C>=0.02 image-level population",
        "size_and_border": "recorded only for later stratified sensitivity; not used to select E",
        "selection": {
            "unit": "individual E=1 YOLO candidate", "target_per_stratum": N_PER_BAND,
            "method": "deterministic SHA-256; global unique image and repeat-proxy cluster preferred",
            "repeat_proxy": "InstSeg same mix, frame gap<=12 and normalized bbox IoU>=0.60 connected component; no class/GT used",
            "global_image_uniqueness_fallback_items": fallback, "strata": strata,
        },
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
        "system": SYSTEM_PROMPT_V3, "user": USER_PROMPT_V3, "items": items,
    }
    evaluation_key = {
        "warning": "evaluation only; do not expose to VLM or use for sample selection",
        "matching": "fixed class-agnostic one-to-one maximum-cardinality mask IoU>=0.50 on full C>=0.02 population",
        "items": key_items,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "evaluation_key.json").write_text(json.dumps(evaluation_key, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "sample": len(items), "unique_images": len({x["image"] for x in items}),
        "repeat_proxy_clusters": len({x["sequence_cluster_id"] for x in items}),
        "global_image_uniqueness_fallback_items": fallback,
        "per_band": {b: len(v) for b, v in selected_by_band.items()},
        "localized_evaluation_only": sum(x["localized_iou50"] for x in key_items),
        "yolo_correct_evaluation_only": sum(x["yolo_class_correct"] for x in key_items),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
