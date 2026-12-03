"""Paired GLM-4.5V versus Qwen3.8-Max comparison on the frozen 0.80-0.85 set."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import select_fixed_geometry_vlm_thresholds as threshold_selection

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config
from wastekg.perception.pure_qwen_verifier import validate_response

SOURCE = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
GEOMETRY = ROOT / "artifacts/model_c_shape_aware_confirmation_gate_20260923/result.json"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
OUT = ROOT / "artifacts/model_c_fixed_geometry_vlm_model_compare_20260924"
TR, TA = 0.80, 0.85
SEED = 20260924
BOOTSTRAPS = 10000


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def request_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def payload_for(manifest, item, model):
    content = [{"type": "text", "text": manifest["user"]}]
    for path_text in item["paths"]:
        path = Path(path_text)
        encoded = base64.b64encode(path.read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + encoded}})
    return {
        "model": model,
        "temperature": 0,
        "enable_thinking": False,
        "max_tokens": 1536,
        "messages": [
            {"role": "system", "content": manifest["system"]},
            {"role": "user", "content": content},
        ],
    }


def prepare():
    if (OUT / "manifest.json").exists():
        print("manifest cached")
        return
    source = load(SOURCE / "manifest.json")
    geometry = load(GEOMETRY)
    ids = {
        row["id"] for row in geometry["items"]
        if row["shape_eligible"] and TR <= float(row["confidence"]) < TA
    }
    items = [row for row in source["items"] if row["id"] in ids]
    if len(items) != 31 or len({row["image"] for row in items}) != len(items):
        raise ValueError(f"Expected 31 unique-image candidates, got {len(items)}")
    for item in items:
        if [sha(Path(path)) for path in item["paths"]] != item["hashes"]:
            raise ValueError("Input hash drift: " + item["id"])
    manifest = {
        "status": "frozen paired VLM model comparison on validation data",
        "split": "val",
        "test_split_used": False,
        "thresholds": {"tr": TR, "ta": TA},
        "geometry_rule": "short_side@640>=64 OR (aspect>=3 AND long_side@640>=128 AND predicted_mask_area@640>=1024)",
        "selection": "all 31 geometry-eligible candidates in the existing stratified sample with 0.80<=confidence<0.85",
        "prompt_source_sha256": sha(SOURCE / "manifest.json"),
        "system": source["system"],
        "user": source["user"],
        "items": items,
    }
    save(OUT / "manifest.json", manifest)
    print(json.dumps({"items": len(items), "unique_images": len({x['image'] for x in items})}, indent=2))


def prepare_grid():
    target = OUT / "manifest_grid.json"
    if target.exists():
        print("grid manifest cached")
        return
    source = load(SOURCE / "manifest.json")
    geometry = load(GEOMETRY)
    ids = {
        row["id"] for row in geometry["items"]
        if row["shape_eligible"] and 0.30 <= float(row["confidence"]) < TA
    }
    items = [row for row in source["items"] if row["id"] in ids]
    if len(items) != 149:
        raise ValueError(f"Expected 149 candidates, got {len(items)}")
    for item in items:
        if [sha(Path(path)) for path in item["paths"]] != item["hashes"]:
            raise ValueError("Input hash drift: " + item["id"])
    save(target, {
        "status": "frozen paired VLM threshold-grid comparison on validation data",
        "split": "val", "test_split_used": False,
        "range": {"low": 0.30, "high": TA},
        "geometry_rule": "short_side@640>=64 OR (aspect>=3 AND long_side@640>=128 AND predicted_mask_area@640>=1024)",
        "selection": "all 149 geometry-eligible candidates in the existing stratified sample with 0.30<=confidence<0.85",
        "prompt_source_sha256": sha(SOURCE / "manifest.json"),
        "system": source["system"], "user": source["user"], "items": items,
    })
    print(json.dumps({"items": len(items), "unique_images": len({x['image'] for x in items})}, indent=2))


def parse_raw(raw):
    choice = raw["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise ValueError("Incomplete response")
    text, _ = normalize_transport_content(choice["message"]["content"])
    text = text.strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    return validate_response(json.loads(text))


def call_one(item, manifest, provider, config):
    response_dir = OUT / ("responses_" + provider)
    response_dir.mkdir(parents=True, exist_ok=True)
    target = response_dir / (item["id"] + ".json")
    payload = payload_for(manifest, item, config.model)
    digest = request_hash(payload)
    if target.exists():
        record = load(target)
        if record.get("model") != config.model or record.get("request_sha256") != digest:
            raise ValueError("Cache mismatch: " + item["id"])
        if record.get("state") == "pending":
            raise RuntimeError("Uncertain pending request; refusing duplicate charge: " + item["id"])
        if record.get("state") == "completed":
            return item["id"], "cached-completed"
        if not (record.get("state") == "failed" and record.get("error_type") == "HTTPError" and "429" in record.get("error", "")):
            return item["id"], "cached-" + record.get("state", "unknown")
        prior_failures = int(record.get("prior_failures", 0)) + 1
    else:
        prior_failures = 0
    record = {
        "id": item["id"], "provider": provider, "model": config.model,
        "request_sha256": digest, "state": "pending", "started_unix": time.time(),
        "prior_failures": prior_failures,
    }
    save(target, record)
    start = time.perf_counter()
    try:
        request = urllib.request.Request(
            config.base_url + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Authorization": "Bearer " + config.api_key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            raw = json.loads(response.read())
        evidence = parse_raw(raw)
        record.update(state="completed", result=evidence, raw=raw)
    except Exception as exc:
        record.update(state="failed", error_type=type(exc).__name__, error=str(exc)[:500])
    record["seconds"] = time.perf_counter() - start
    save(target, record)
    return item["id"], record["state"]


def run(provider: str, workers: int, manifest_path: Path = OUT / "manifest.json", delay: float = 0.0):
    manifest = load(manifest_path)
    config = pilot_config(provider)
    if not config.api_key:
        raise RuntimeError(provider + " API key is not configured")
    if workers == 1 and delay > 0:
        for item in manifest["items"]:
            identifier, state = call_one(item, manifest, provider, config)
            print(identifier, state, flush=True)
            if not state.startswith("cached-"):
                time.sleep(delay)
        return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(call_one, item, manifest, provider, config) for item in manifest["items"]]
        for future in as_completed(futures):
            print(*future.result(), flush=True)


def geometry_and_correctness():
    # Reuse the exact frozen geometry and confidence-first labels used for threshold selection.
    geometry = load(GEOMETRY)
    return {row["id"]: row for row in geometry["items"]}


def evidence_by_provider(provider, manifest):
    output = {}
    if provider == "qwen":
        replay = load(SOURCE / "qwen_replay_final/result.json")
        for row in replay["items"]:
            if row["id"] in {x["id"] for x in manifest["items"]}:
                output[row["id"]] = row.get("vlm_evidence")
        return output
    for item in manifest["items"]:
        record = load(OUT / ("responses_" + provider) / (item["id"] + ".json"))
        output[item["id"]] = record.get("result") if record.get("state") == "completed" else None
    return output


def summarize(rows, provider):
    accepted = [r for r in rows if r[provider + "_accepts"]]
    correct = [r for r in rows if r["correct"]]
    errors = [r for r in rows if not r["correct"]]
    return {
        "candidates": len(rows),
        "valid_responses": sum(r[provider + "_valid"] for r in rows),
        "accepted": len(accepted),
        "accepted_correct": sum(r["correct"] for r in accepted),
        "accept_precision": sum(r["correct"] for r in accepted) / len(accepted) if accepted else None,
        "correct_retained": sum(r[provider + "_accepts"] for r in correct),
        "correct_retention": sum(r[provider + "_accepts"] for r in correct) / len(correct),
        "errors_rejected": sum(not r[provider + "_accepts"] for r in errors),
        "error_rejection": sum(not r[provider + "_accepts"] for r in errors) / len(errors),
        "mean_seconds": (
            sum(r.get(provider + "_seconds", 0.0) for r in rows) /
            sum(r[provider + "_valid"] for r in rows)
            if sum(r[provider + "_valid"] for r in rows) else None
        ),
    }


def report():
    manifest = load(OUT / "manifest.json")
    labels = geometry_and_correctness()
    evidences = {p: evidence_by_provider(p, manifest) for p in ("qwen", "glm")}
    rows = []
    for item in manifest["items"]:
        label = labels[item["id"]]
        row = {
            "id": item["id"], "image": item["image"], "source_group": item["source_group"],
            "yolo_class": item["yolo_class"], "confidence": item["confidence"],
            "correct": bool(label["yolo_correct_unique"]), "weight": float(item["expansion_weight"]),
        }
        for provider in ("qwen", "glm"):
            evidence = evidences[provider].get(item["id"]) or {}
            row[provider + "_valid"] = bool(evidence)
            row[provider + "_top1"] = evidence.get("top_1_class")
            row[provider + "_decision"] = evidence.get("decision")
            row[provider + "_accepts"] = (
                evidence.get("decision") == "supported"
                and evidence.get("top_1_class") == item["yolo_class"]
            )
            if provider == "glm":
                record = load(OUT / "responses_glm" / (item["id"] + ".json"))
                row["glm_seconds"] = float(record.get("seconds", 0.0))
        rows.append(row)

    summaries = {p: summarize(rows, p) for p in ("qwen", "glm")}
    paired = {
        "both_accept": sum(r["qwen_accepts"] and r["glm_accepts"] for r in rows),
        "qwen_only_accept": sum(r["qwen_accepts"] and not r["glm_accepts"] for r in rows),
        "glm_only_accept": sum(r["glm_accepts"] and not r["qwen_accepts"] for r in rows),
        "neither_accept": sum(not r["qwen_accepts"] and not r["glm_accepts"] for r in rows),
    }

    # Same direct branch for both providers. Population comparison values are
    # obtained by applying each sample's original design weight.
    direct_n, direct_correct = 4280, 4021
    for provider in ("qwen", "glm"):
        accepts = [r for r in rows if r[provider + "_accepts"]]
        weighted_n = sum(r["weight"] for r in accepts)
        weighted_correct = sum(r["weight"] for r in accepts if r["correct"])
        summaries[provider]["estimated_auto_accepts_with_direct_branch"] = direct_n + weighted_n
        summaries[provider]["estimated_auto_correct_with_direct_branch"] = direct_correct + weighted_correct
        summaries[provider]["estimated_auto_precision_with_direct_branch"] = (
            (direct_correct + weighted_correct) / (direct_n + weighted_n)
        )

    rng = np.random.default_rng(SEED)
    precision_difference = []
    correct_accept_difference = []
    for _ in range(BOOTSTRAPS):
        draw = rng.integers(0, len(rows), len(rows))
        sample = [rows[int(i)] for i in draw]
        stats = {}
        for provider in ("qwen", "glm"):
            accepted = [r for r in sample if r[provider + "_accepts"]]
            stats[provider] = (
                sum(r["correct"] for r in accepted) / len(accepted) if accepted else np.nan,
                sum(r["correct"] for r in accepted),
            )
        if not np.isnan(stats["glm"][0]) and not np.isnan(stats["qwen"][0]):
            precision_difference.append(stats["glm"][0] - stats["qwen"][0])
        correct_accept_difference.append(stats["glm"][1] - stats["qwen"][1])

    result = {
        "status": "paired validation model comparison; not an independent test conclusion",
        "thresholds": {"tp": 0.02, "tr": TR, "ta": TA},
        "same_inputs_prompt_and_confirmation_rule": True,
        "providers": summaries,
        "paired_decisions": paired,
        "glm_minus_qwen_bootstrap95": {
            "accept_precision": [float(x) for x in np.quantile(precision_difference, [.025, .975])],
            "correct_accept_count": [float(x) for x in np.quantile(correct_accept_difference, [.025, .975])],
        },
        "items": rows,
        "limitations": [
            "Only 31 validation candidates satisfy the current interval and geometry rule.",
            "Twenty-three of the 31 candidates are from InstSeg-mix05, so source generalization is not established.",
            "The comparison diagnoses VLM choice only; it does not independently validate Tr or Ta.",
        ],
    }
    save(OUT / "comparison.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, ensure_ascii=False, indent=2))


def eligible_ranked_population():
    cache = load(CACHE)
    classes = cache["classes"]
    rows = []
    for record in cache["records"]:
        predictions = record["predictions"]
        matrix = np.asarray(record["mask_iou"], dtype=float)
        keep = [i for i, pred in enumerate(predictions) if float(pred["confidence"]) >= 0.02]
        owner = threshold_selection.confidence_first_owner(matrix, predictions, keep)
        for pred_index in keep:
            pred = predictions[pred_index]
            geometry = threshold_selection.geometry(record["shape"], pred)
            if not geometry["geometry_eligible"]:
                continue
            gt_index = owner.get(pred_index)
            gt_class = classes[str(record["gt_classes"][gt_index])] if gt_index is not None else None
            rows.append({
                "confidence": float(pred["confidence"]),
                "correct": gt_index is not None and pred["class"] == gt_class,
            })
    return sorted(rows, key=lambda row: -row["confidence"])


def report_grid():
    manifest = load(OUT / "manifest_grid.json")
    labels = geometry_and_correctness()
    evidences = {p: evidence_by_provider(p, manifest) for p in ("qwen", "glm")}
    rows = []
    for item in manifest["items"]:
        label = labels[item["id"]]
        row = {
            "id": item["id"], "image": item["image"], "source_group": item["source_group"],
            "confidence_band": item["confidence_band"], "confidence": float(item["confidence"]),
            "correct": bool(label["yolo_correct_unique"]), "weight": float(item["expansion_weight"]),
        }
        for provider in ("qwen", "glm"):
            evidence = evidences[provider].get(item["id"]) or {}
            row[provider + "_valid"] = bool(evidence)
            row[provider + "_accepts"] = (
                evidence.get("decision") == "supported"
                and evidence.get("top_1_class") == item["yolo_class"]
            )
        rows.append(row)

    ranked = eligible_ranked_population()
    cumulative = np.r_[0, np.cumsum([int(row["correct"]) for row in ranked])]
    direct_n, direct_correct = 4280, 4021
    rng = np.random.default_rng(SEED)
    grid = []
    for tr in (0.30, 0.40, 0.50, 0.60, 0.70, 0.80):
        selected = [row for row in rows if tr <= row["confidence"] < TA]
        providers = {}
        for provider in ("qwen", "glm"):
            accepted = [row for row in selected if row[provider + "_accepts"]]
            weighted_n = sum(row["weight"] for row in accepted)
            weighted_correct = sum(row["weight"] for row in accepted if row["correct"])
            total_n = direct_n + weighted_n
            total_correct = direct_correct + weighted_correct
            k = min(len(ranked), round(total_n))
            baseline = int(cumulative[k])
            correct_rows = [row for row in selected if row["correct"]]
            error_rows = [row for row in selected if not row["correct"]]
            deltas = []
            by_band = {}
            for row in selected:
                by_band.setdefault(row["confidence_band"], []).append(row)
            for _ in range(2000):
                boot_n = boot_correct = 0.0
                for band_rows in by_band.values():
                    for index in rng.integers(0, len(band_rows), len(band_rows)):
                        row = band_rows[int(index)]
                        if row[provider + "_accepts"]:
                            boot_n += row["weight"]
                            boot_correct += row["weight"] * int(row["correct"])
                boot_k = min(len(ranked), round(direct_n + boot_n))
                deltas.append(direct_correct + boot_correct - int(cumulative[boot_k]))
            providers[provider] = {
                "sample_calls": len(selected), "valid_responses": sum(r[provider + "_valid"] for r in selected),
                "sample_accepts": len(accepted),
                "sample_accept_precision": sum(r["correct"] for r in accepted) / len(accepted) if accepted else None,
                "correct_retention": sum(r[provider + "_accepts"] for r in correct_rows) / len(correct_rows) if correct_rows else None,
                "error_rejection": sum(not r[provider + "_accepts"] for r in error_rows) / len(error_rows) if error_rows else None,
                "estimated_population_calls": sum(r["weight"] for r in selected),
                "estimated_auto_accepts": total_n, "estimated_auto_correct": total_correct,
                "estimated_auto_precision": total_correct / total_n,
                "same_count_yolo_correct": baseline,
                "delta_correct_at_same_coverage": total_correct - baseline,
                "delta_bootstrap95": [float(x) for x in np.quantile(deltas, [.025, .975])],
            }
        grid.append({"tr": tr, "ta": TA, "providers": providers})

    result = {
        "status": "paired validation threshold-grid comparison; no test data",
        "geometry_fixed": True, "ta_fixed": TA,
        "grid": grid,
        "interpretation_rule": "A lower Tr is supported only when it increases correct outputs versus equal-coverage YOLO without a clearly negative bootstrap interval.",
        "limitations": [
            "Confidence-stratified validation sample with design weights; not a validation census.",
            "Source concentration and repeated physical objects in InstSeg remain possible.",
            "Thresholds selected here require one frozen test evaluation without retuning.",
        ],
    }
    save(OUT / "grid_comparison.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "prepare-grid", "run", "run-grid", "report", "report-grid"))
    parser.add_argument("--provider", choices=("glm",), default="glm")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds between sequential requests when workers=1")
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare()
    elif args.mode == "prepare-grid":
        prepare_grid()
    elif args.mode in {"run", "run-grid"}:
        if not args.allow_api:
            parser.error("run requires --allow-api")
        run(args.provider, args.workers, OUT / ("manifest_grid.json" if args.mode == "run-grid" else "manifest.json"), args.delay)
    elif args.mode == "report":
        report()
    else:
        report_grid()


if __name__ == "__main__":
    main()
