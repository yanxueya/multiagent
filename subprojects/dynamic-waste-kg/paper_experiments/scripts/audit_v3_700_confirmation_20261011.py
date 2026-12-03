"""Offline provenance and confirmation audit; never invokes an API or training.

Preserves historical inputs and the pre-E evaluation key. Reconstructs selection
without GT fields, checks request identity, and independently recalculates the
post-E fixed-pool diagnostic. Acceptance never changes the GT assignment.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from analyze_class_agnostic_mask_nms import mask_nms_keep, maximum_cardinality_matches
from prepare_v3_eligibility_validation_sample_20260928 import (
    BANDS, assign_repeat_clusters, stable_rank,
)
from run_frozen_v3_r1_r2_20260928 import MODEL, payload_for, request_hash
from wastekg.perception.pure_qwen_verifier import Thresholds, decide, validate_response_v3

OUT = ROOT / "artifacts/v3_700_confirmation_audit_20261011"
PANEL = ROOT / "artifacts/v3_eligibility_validation_sample_20260928"
RUN = ROOT / "artifacts/frozen_v3_r1_r2_val700_20260928"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
ELIGIBILITY = ROOT / "artifacts/vlm_input_eligibility_calibration_20260928/result.json"
PREVIOUS_AUDIT = ROOT / "artifacts/current_experiment_logic_audit_20260929/result.json"
OLD = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ratio(n, d):
    return {"numerator": n, "denominator": d, "value": n / d if d else None}


def four_cells(rows, policy):
    a = sum(r["correct"] and r[policy] for r in rows)
    b = sum(not r["correct"] and r[policy] for r in rows)
    c = sum(r["correct"] and not r[policy] for r in rows)
    d = sum(not r["correct"] and not r[policy] for r in rows)
    return {"N": len(rows), "a": a, "b": b, "c": c, "d": d,
            "baseline_precision": ratio(a + c, len(rows)),
            "accepted_precision": ratio(a, a + b),
            "coverage": ratio(a + b, len(rows)),
            "correct_retention": ratio(a, a + c),
            "wrong_interception": ratio(d, b + d),
            "correct_rejection": ratio(c, a + c)}


def reconstruct_selection(eligibility, cache):
    # Only these observable fields are available to the reconstruction.
    rows = [{k: r[k] for k in ("image", "candidate", "confidence", "bbox_xyxy")}
            for r in eligibility["items"] if r["p_nms05"]]
    assign_repeat_clusters(rows, {r["image"]: r["shape"] for r in cache["records"]})
    pools = {f"{lo:.2f}-{hi:.2f}": sorted(
        [r for r in rows if lo <= r["confidence"] < hi], key=stable_rank)
        for lo, hi in BANDS}
    selected = {b: [] for b in pools}
    images, clusters = set(), set()
    while any(len(v) < 100 for v in selected.values()):
        progress = False
        for band in selected:
            if len(selected[band]) == 100:
                continue
            row = next((r for r in pools[band] if r["image"] not in images
                        and r["sequence_cluster_id"] not in clusters), None)
            if row is not None:
                selected[band].append({**row, "global_image_unique": True})
                images.add(row["image"])
                clusters.add(row["sequence_cluster_id"])
                progress = True
        if not progress:
            break
    for band in selected:
        for row in pools[band]:
            if len(selected[band]) == 100:
                break
            if row["sequence_cluster_id"] in clusters:
                continue
            selected[band].append({**row, "global_image_unique": False})
            clusters.add(row["sequence_cluster_id"])
    return [r for b in selected for r in selected[b]], pools


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    manifest = read(PANEL / "manifest.json")
    key = read(PANEL / "evaluation_key.json")
    cache, eligibility = read(CACHE), read(ELIGIBILITY)
    summary, previous = read(RUN / "summary.json"), read(PREVIOUS_AUDIT)
    old = read(OLD)
    assert sha(CACHE) == manifest["source_cache_sha256"]
    assert sha(ELIGIBILITY) == manifest["eligibility_result_sha256"]
    assert sha(manifest["weights"]) == manifest["weights_sha256"]
    assert sha(PANEL / "manifest.json") == summary["source_manifest_sha256"]
    assert sha(PANEL / "evaluation_key.json") == summary["evaluation_key_sha256"]
    reconstructed, pools = reconstruct_selection(eligibility, cache)
    assert len(reconstructed) == len(manifest["items"]) == 700
    for generated, frozen in zip(reconstructed, manifest["items"]):
        assert all(generated[k] == frozen[k] for k in (
            "image", "candidate", "confidence", "sequence_cluster_id", "global_image_unique"))
        assert stable_rank(generated) == frozen["selection_rank"]
        assert not any(k in frozen for k in ("localized", "gt_class", "correct", "yolo_correct"))
    print("Selection exactly reproduced from observable fields: 700/700", flush=True)
    saved = {r["id"]: r for r in summary["rows"]}
    keys = {r["id"]: r for r in key["items"]}
    elig = {(r["image"], r["candidate"]): r for r in eligibility["items"]}
    prior = {r["id"]: r for r in previous["sensitivity_rows"]}
    items_by_image = defaultdict(list)
    rows = []
    timings, r2_timings, usage, r2_usage, states = [], [], Counter(), Counter(), Counter()
    reused = 0
    for item in manifest["items"]:
        assert [sha(p) for p in item["paths"]] == item["hashes"]
        response = read(RUN / "responses_qwen" / (item["id"] + ".json"))
        assert response["model"] == MODEL
        assert request_hash(payload_for(manifest, item, MODEL, "image/jpeg")) == response["request_sha256"]
        evidence = validate_response_v3(response["result"]) if response["state"] == "completed" else None
        decision = decide(item["yolo_class"], item["confidence"], Thresholds(.02, .4, .8), evidence)
        row = dict(saved[item["id"]])
        assert (decision["status"] == "accepted") == row["r2_accepted"]
        assert bool(evidence and evidence["top_1_class"] == item["yolo_class"]) == row["r1_accepted"]
        assert row["localized"] == keys[item["id"]]["localized_iou50"]
        assert row["correct"] == keys[item["id"]]["yolo_class_correct"]
        row.update(candidate=item["candidate"], cluster=item["sequence_cluster_id"],
                   shape_eligible=elig[(item["image"], item["candidate"])]["shape_eligible"],
                   edge_complete_2px=elig[(item["image"], item["candidate"])]["edge_complete_2px"],
                   pre_E_localized=row["localized"], pre_E_correct=row["correct"])
        rows.append(row)
        items_by_image[item["image"]].append(row)
        states[response["state"]] += 1
        timings.append(response["seconds"])
        if row["r2_calls"]:
            r2_timings.append(response["seconds"])
        reused += bool(response.get("cache_reused_from"))
        api_usage = response.get("raw", {}).get("usage", {})
        for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage[name] += api_usage.get(name, 0)
            if row["r2_calls"]:
                r2_usage[name] += api_usage.get(name, 0)
    print("Verified 1400 input hashes, 700 request hashes and runtime decisions", flush=True)
    # Evaluate on the full post-E C>=.02 per-image candidate pool, not on only the
    # 700 sampled candidates and not separately on each policy's accepted set.
    records = {r["image"]: r for r in cache["records"]}
    for ordinal, (image, selected) in enumerate(items_by_image.items(), 1):
        record = records[image]
        dataset = Path(cache["dataset"])
        assert sha(dataset / "images/val" / image) == record["image_sha256"]
        assert sha(dataset / "labels/val" / Path(image).with_suffix(".txt").name) == record["label_sha256"]
        preds = record["predictions"]
        before = sorted([i for i, p in enumerate(preds) if p["confidence"] >= .02],
                        key=lambda i: (-preds[i]["confidence"], i))
        after = mask_nms_keep(record, .02, .50)
        matrix = np.asarray(record["mask_iou"], dtype=np.float32)
        owners = {}
        for label, indices in (("before", before), ("after", after)):
            sub = matrix[:, indices] if matrix.size and indices else np.zeros((len(record["gt_classes"]), len(indices)))
            owners[label] = {indices[p]: g for g, p in maximum_cardinality_matches(sub)}
        pred_indices = {p["candidate"]: i for i, p in enumerate(preds)}
        for row in selected:
            index = pred_indices[row["candidate"]]
            assert index in after
            old_gt = owners["before"].get(index)
            new_gt = owners["after"].get(index)
            names = cache["classes"]
            old_correct = old_gt is not None and names[str(record["gt_classes"][old_gt])] == preds[index]["class"]
            assert (old_gt is not None) == row["pre_E_localized"]
            assert old_correct == row["pre_E_correct"]
            new_class = names[str(record["gt_classes"][new_gt])] if new_gt is not None else None
            row.update(localized=new_gt is not None,
                       correct=new_class is not None and new_class == preds[index]["class"],
                       gt_class=new_class, gt_index=new_gt,
                       max_mask_iou=float(matrix[:, index].max()) if matrix.size else 0.0)
            assert row["localized"] == prior[row["id"]]["localized"]
            assert row["correct"] == prior[row["id"]]["correct"]
        if ordinal % 100 == 0:
            print(f"Independently checked fixed GT pairing: {ordinal}/{len(items_by_image)} images", flush=True)
    metrics = {}
    for scope, condition in {
        "all700": lambda r: True,
        "medium400": lambda r: .4 <= r["confidence"] < .8,
        "medium_localized": lambda r: .4 <= r["confidence"] < .8 and r["localized"],
        "all_localized": lambda r: r["localized"],
        "low100": lambda r: r["confidence"] < .4,
        "high200": lambda r: r["confidence"] >= .8,
    }.items():
        selected = [r for r in rows if condition(r)]
        metrics[scope] = {p: four_cells(selected, p) for p in ("r1_accepted", "r2_accepted")}
    pre = [{**r, "localized": r["pre_E_localized"], "correct": r["pre_E_correct"]} for r in rows]
    original_metrics = {"all700": four_cells(pre, "r2_accepted"),
                        "medium400": four_cells([r for r in pre if .4 <= r["confidence"] < .8], "r2_accepted"),
                        "medium_localized": four_cells([r for r in pre if .4 <= r["confidence"] < .8 and r["localized"]], "r2_accepted")}
    strata = []
    for lo, hi in BANDS:
        band = f"{lo:.2f}-{hi:.2f}"
        selected = [r for r in rows if r["band"] == band]
        strata.append({"band": band, "population": len(pools[band]), "sample": len(selected),
                       "localized": sum(r["localized"] for r in selected),
                       "yolo_correct": sum(r["correct"] for r in selected),
                       "vlm_confirmed": sum(r["r1_accepted"] for r in selected),
                       **{f"vlm_{k}": v for k, v in four_cells(selected, "r1_accepted").items() if k in ("a", "b", "c", "d")}})
    sources = Counter("InstSeg" if r["source_group"].startswith("InstSeg") else r["source_group"] for r in rows)
    classes = Counter(i["yolo_class"] for i in manifest["items"])
    result = {"scope": "offline re-audit of frozen V3 validation diagnostic panel; no API calls, training, label edits or original cache changes",
              "fingerprints": {str(p.relative_to(ROOT)): sha(p) for p in (PANEL / "manifest.json", PANEL / "evaluation_key.json", CACHE, ELIGIBILITY, RUN / "summary.json", OLD)},
              "selection_reproduced": 700, "pair_hashes_verified": 1400, "request_hashes_verified": 700,
              "runtime_decisions_verified": 700, "source_images_verified": len(items_by_image),
              "source_labels_verified": len(items_by_image), "sample": 700, "images": len(items_by_image),
              "repeat_proxy_clusters": len({r["cluster"] for r in rows}), "sources": dict(sources),
              "yolo_classes": dict(classes), "size_ineligible_but_included": sum(not r["shape_eligible"] for r in rows),
              "edge_incomplete_but_included": sum(not r["edge_complete_2px"] for r in rows),
              "old_panel": {"samples":len(old["items"]), "images":len({i["image"] for i in old["items"]}),
                            "overlap_candidate_keys":len({(i["image"],i["candidate"]) for i in old["items"]} & {(r["image"],r["candidate"]) for r in rows})},
              "pre_E_historical_label_metrics": original_metrics,
              "post_E_fixed_pool_label_metrics": metrics, "strata": strata,
              "states":dict(states), "cached_calls_reused":reused, "new_API_calls_this_audit":0,
              "original_run_new_calls":sum(read(RUN/'responses_qwen'/(r['id']+'.json')).get('http_attempts_this_run',0) for r in rows),
              "known_usage":dict(usage), "counterfactual_R2_known_usage":dict(r2_usage),
              "latency_seconds": {"all_median":statistics.median(timings), "R2_median":statistics.median(r2_timings)},
              "rows":rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(OUT / "candidate_audit.csv", rows)
    write_csv(OUT / "strata_counts.csv", strata)
    print(json.dumps({k:v for k,v in result.items() if k not in ("rows", "fingerprints", "yolo_classes", "strata")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
