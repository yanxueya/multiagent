"""Paired target-isolation experiment on a frozen 70-candidate model-C sample.

Modes:
  prepare  Freeze 10 candidates per confidence stratum and generate two image variants.
  run      Call Qwen for missing paired responses (three concurrent requests by default).
  report   Compare direct Top-1, confirmation-only, and supported-relabel behavior.

This experiment changes only crop rendering. It does not change production routing,
model weights, masks, labels, or the formal confirmation-only policy.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time
import urllib.request

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config
from wastekg.perception.pure_qwen_verifier import validate_response

SOURCE = ROOT / "artifacts/waste10_full_C_vlm_probability_recalibration_20260923"
CACHE = ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923/public_cache.json"
OUT = ROOT / "artifacts/model_c_target_isolation_pair70_20260923"
MODEL = "qwen3.8-max"
SEED = "model-c-target-isolation-pair70-v1"
VARIANTS = ("outlined", "isolated")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def rank(identifier: str) -> str:
    return sha_bytes(f"{SEED}|{identifier}".encode())


def polygon_mask(size: tuple[int, int], points, crop_box) -> Image.Image:
    x1, y1, x2, y2 = crop_box
    scale_x, scale_y = size[0] / (x2 - x1), size[1] / (y2 - y1)
    local = [((x - x1) * scale_x, (y - y1) * scale_y) for x, y in points]
    mask = Image.new("L", size, 0)
    if len(local) >= 3:
        ImageDraw.Draw(mask).polygon(local, fill=255)
    return mask


def crop_geometry(image: Image.Image, prediction: dict):
    x1, y1, x2, y2 = map(float, prediction["bbox_xyxy"])
    width, height = max(1.0, x2 - x1), max(1.0, y2 - y1)
    box = (
        max(0, math.floor(x1 - 0.30 * width)),
        max(0, math.floor(y1 - 0.30 * height)),
        min(image.width, math.ceil(x2 + 0.30 * width)),
        min(image.height, math.ceil(y2 + 0.30 * height)),
    )
    crop = image.crop(box)
    longest = max(crop.size)
    if longest < 512:
        scale = 512 / max(1, longest)
        crop = crop.resize((round(crop.width * scale), round(crop.height * scale)), Image.Resampling.LANCZOS)
    crop.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    return crop, box


def outline(image: Image.Image, mask: Image.Image) -> Image.Image:
    # A two-sided ring is visible on light and dark objects while preserving target pixels.
    radius = max(1, round(max(image.size) / 350))
    kernel = min(31, 2 * radius + 1)
    dilated = mask.filter(ImageFilter.MaxFilter(kernel))
    eroded = mask.filter(ImageFilter.MinFilter(kernel))
    ring = Image.eval(Image.fromarray(__import__("numpy").maximum(
        __import__("numpy").asarray(dilated, dtype="uint8") - __import__("numpy").asarray(mask, dtype="uint8"),
        __import__("numpy").asarray(mask, dtype="uint8") - __import__("numpy").asarray(eroded, dtype="uint8"),
    )), lambda x: 255 if x else 0)
    magenta = Image.new("RGB", image.size, (255, 0, 255))
    return Image.composite(magenta, image, ring)


def isolated_crop(crop: Image.Image, mask: Image.Image) -> Image.Image:
    # Preserve the target and a narrow natural-color boundary. Desaturate, blur, and
    # darken the remaining context instead of deleting it completely.
    context_radius = max(3, round(max(crop.size) * 0.015))
    kernel = min(61, 2 * context_radius + 1)
    keep = mask.filter(ImageFilter.MaxFilter(kernel))
    outside = ImageEnhance.Color(crop).enhance(0.08)
    outside = ImageEnhance.Brightness(outside).enhance(0.38)
    outside = outside.filter(ImageFilter.GaussianBlur(radius=max(1.0, max(crop.size) / 300)))
    return Image.composite(crop, outside, keep)


def make_images(item: dict, prediction: dict, folder: Path):
    source_full, source_crop = map(Path, item["paths"])
    with Image.open(source_full) as raw:
        full = raw.convert("RGB")
    # The saved full image is already marked and may be resized. Build crops from the
    # original image path recorded in the source pair's sibling data is unavailable here;
    # source_crop is the original-resolution 30%-expanded crop used by Qwen.
    with Image.open(source_crop) as raw:
        crop = raw.convert("RGB")
    # Reconstruct crop-local mask by mapping original coordinates through the same box.
    original_shape = item["image_shape"]
    dummy = Image.new("RGB", (original_shape[1], original_shape[0]))
    _, box = crop_geometry(dummy, prediction)
    mask = polygon_mask(crop.size, prediction["mask_polygon"], box)
    outlined = outline(crop, mask)
    isolated = outline(isolated_crop(crop, mask), mask)
    full_path = folder / f"{item['id']}_full.jpg"
    a_path = folder / f"{item['id']}_outlined.jpg"
    b_path = folder / f"{item['id']}_isolated.jpg"
    full.save(full_path, quality=93)
    outlined.save(a_path, quality=93)
    isolated.save(b_path, quality=93)
    return full_path, a_path, b_path


def make_contact_sheet(items: list[dict], output: Path) -> None:
    chosen = []
    for band in sorted({x["confidence_band"] for x in items}):
        chosen.append(next(x for x in items if x["confidence_band"] == band))
    rows = []
    for item in chosen:
        images = []
        for variant in VARIANTS:
            with Image.open(item["variant_paths"][variant][1]) as raw:
                im = raw.convert("RGB")
            im.thumbnail((600, 380))
            canvas = Image.new("RGB", (620, 430), "white")
            canvas.paste(im, ((620 - im.width) // 2, 40))
            ImageDraw.Draw(canvas).text((10, 10), f"{item['id']} {item['confidence_band']} {variant}", fill="black")
            images.append(canvas)
        row = Image.new("RGB", (1240, 430), "white")
        row.paste(images[0], (0, 0)); row.paste(images[1], (620, 0))
        rows.append(row)
    sheet = Image.new("RGB", (1240, 430 * len(rows)), "white")
    for index, row in enumerate(rows):
        sheet.paste(row, (0, 430 * index))
    sheet.save(output, quality=94)


def prepare() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing overwrite: {OUT}")
    source = load(SOURCE / "manifest.json")
    cache = load(CACHE)
    records = {row["image"]: row for row in cache["records"]}
    selected = []
    for stratum in source["selection"]["strata"]:
        pool = [row for row in source["items"] if row["confidence_band"] == stratum["stratum"]]
        selected.extend(sorted(pool, key=lambda row: rank(row["id"]))[:10])
    if len(selected) != 70:
        raise AssertionError(len(selected))
    OUT.mkdir(); image_dir = OUT / "images"; image_dir.mkdir()
    items = []
    for source_item in selected:
        record = records[source_item["image"]]
        prediction = next(p for p in record["predictions"] if int(p["candidate"]) == int(source_item["candidate"]))
        item = {k: source_item[k] for k in ("id", "image", "candidate", "confidence_band", "yolo_class", "confidence")}
        item.update(image_shape=record["shape"], selection_rank=rank(source_item["id"]), source_paths=source_item["paths"])
        full, outlined_path, isolated_path = make_images({**source_item, **item}, prediction, image_dir)
        item["variant_paths"] = {
            "outlined": [str(full.resolve()), str(outlined_path.resolve())],
            "isolated": [str(full.resolve()), str(isolated_path.resolve())],
        }
        item["variant_hashes"] = {key: [sha(Path(p)) for p in paths] for key, paths in item["variant_paths"].items()}
        items.append(item)
    system = source["system"].replace(
        "Image 2 is an expanded unmarked crop of the same target.",
        "Image 2 is an expanded crop with the same target outlined in magenta."
    )
    manifest = {
        "status": "frozen paired crop-rendering development experiment; no GT or cached VLM result used for selection",
        "seed": SEED, "model": MODEL, "source_manifest_sha256": sha(SOURCE / "manifest.json"),
        "selection": "SHA-256 rank; 10 candidates from each of seven 0.30-0.90 confidence strata",
        "variants": {
            "outlined": "original 30%-expanded crop plus magenta predicted-mask outline",
            "isolated": "same crop and outline; target plus 1.5%-long-side context kept, remaining pixels desaturated, darkened, and blurred",
        },
        "system": system, "user": source["user"], "items": items,
    }
    save(OUT / "manifest.json", manifest)
    make_contact_sheet(items, OUT / "contact_sheet_7bands.jpg")
    for variant in VARIANTS:
        (OUT / f"responses_{variant}").mkdir()
    print(json.dumps({"items": len(items), "per_band": 10, "manifest": str(OUT / 'manifest.json'),
                      "contact_sheet": str(OUT / 'contact_sheet_7bands.jpg')}, ensure_ascii=False, indent=2))


def payload(manifest: dict, item: dict, variant: str):
    content = [{"type": "text", "text": manifest["user"]}]
    for raw_path in item["variant_paths"][variant]:
        encoded = base64.b64encode(Path(raw_path).read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
    return {"model": MODEL, "temperature": 0, "enable_thinking": False, "max_tokens": 1536,
            "messages": [{"role": "system", "content": manifest["system"]},
                         {"role": "user", "content": content}]}


def request_hash(value: dict) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True).encode())


def strip_json(text: str):
    text, _ = normalize_transport_content(text)
    text = text.strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    elif text.startswith("```") and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    return text


def call_one(config, manifest, item, variant):
    target = OUT / f"responses_{variant}" / f"{item['id']}.json"
    body = payload(manifest, item, variant); expected = request_hash(body)
    if target.exists():
        record = load(target)
        if record.get("request_sha256") != expected:
            raise ValueError(f"Cache mismatch: {target}")
        return variant, item["id"], record, True
    started = time.perf_counter()
    record = {"id": item["id"], "variant": variant, "model": MODEL, "request_sha256": expected}
    try:
        request = urllib.request.Request(config.base_url + "/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + config.api_key, "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            raw = json.loads(response.read())
        if raw["choices"][0].get("finish_reason") != "stop":
            raise ValueError("Incomplete response")
        raw_content = raw["choices"][0]["message"]["content"]
        record.update(raw_content=raw_content, usage=raw.get("usage"))
        result = validate_response(json.loads(strip_json(raw_content)))
        record.update(state="completed", result=result)
    except Exception as exc:
        record.update(state="failed", error_type=type(exc).__name__, error=str(exc)[:500])
    record["seconds"] = time.perf_counter() - started
    save(target, record)
    return variant, item["id"], record, False


def run(workers: int) -> None:
    manifest = load(OUT / "manifest.json")
    for item in manifest["items"]:
        for variant in VARIANTS:
            if [sha(Path(p)) for p in item["variant_paths"][variant]] != item["variant_hashes"][variant]:
                raise ValueError(f"Input hash mismatch: {item['id']} {variant}")
    config = pilot_config("qwen")
    jobs = [(item, variant) for item in manifest["items"] for variant in VARIANTS]
    # Deterministic interleaving prevents one image condition from always running first.
    random.Random(SEED).shuffle(jobs)
    counts = {"completed": 0, "failed": 0, "reused": 0}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(call_one, config, manifest, item, variant) for item, variant in jobs]
        for index, future in enumerate(as_completed(futures), 1):
            variant, identifier, record, reused = future.result()
            counts["reused" if reused else record["state"]] += 1
            if index % 10 == 0 or index == len(futures):
                print(json.dumps({"done": index, "total": len(futures), **counts}, ensure_ascii=False), flush=True)


def exact_mcnemar(b: int, c: int) -> float:
    n = b + c
    if not n:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def report() -> None:
    manifest = load(OUT / "manifest.json")
    geo = {row["id"]: row for row in load(SOURCE / "localized_vlm_sample_diagnostic.json")["items"]}
    cache = load(CACHE)
    top2 = {(record["image"], int(pred["candidate"])): pred["top3"][1]["class_name"]
            for record in cache["records"] for pred in record["predictions"]}
    rows = []
    for item in manifest["items"]:
        base = geo[item["id"]]
        row = {**item, "unique_match": base["unique_match"], "gt_class": base["unique_gt_class"],
               "yolo_correct": base["yolo_correct_unique"],
               "yolo_top2_class": top2[(item["image"], int(item["candidate"]))]}
        for variant in VARIANTS:
            record = load(OUT / f"responses_{variant}" / f"{item['id']}.json")
            result = record.get("result", {})
            top1 = result.get("top_1_class")
            supported = record.get("state") == "completed" and result.get("decision") == "supported"
            row[variant] = {"state": record.get("state"), "top1": top1, "decision": result.get("decision"),
                "top1_correct": bool(base["unique_match"] and top1 == base["unique_gt_class"]),
                "confirm_accept": supported and top1 == item["yolo_class"],
                "relabel": supported and top1 is not None and top1 != item["yolo_class"],
                "counterfactual_correct": bool(base["unique_match"] and ((top1 == base["unique_gt_class"]) if supported and top1 != item["yolo_class"] else base["yolo_correct_unique"])),
                "usage": record.get("usage"), "seconds": record.get("seconds")}
        rows.append(row)

    def summarize(variant):
        valid = [r for r in rows if r["unique_match"] and r[variant]["state"] == "completed"]
        accepts = [r for r in valid if r[variant]["confirm_accept"]]
        relabels = [r for r in valid if r[variant]["relabel"]]
        all_accepts = [r for r in rows if r[variant]["confirm_accept"]]
        usages = [r[variant]["usage"] or {} for r in rows]
        return {"completed_all70": sum(r[variant]["state"] == "completed" for r in rows),
            "supported_all70": sum(r[variant]["decision"] == "supported" for r in rows),
            "ambiguous_all70": sum(r[variant]["decision"] == "ambiguous" for r in rows),
            "unknown_all70": sum(r[variant]["decision"] == "unknown" for r in rows),
            "confirmation_accepts_all70": len(all_accepts),
            "confirmation_accepts_unmatched": sum(not r["unique_match"] for r in all_accepts),
            "unique_matched_completed": len(valid), "yolo_correct": sum(r["yolo_correct"] for r in valid),
            "qwen_top1_correct": sum(r[variant]["top1_correct"] for r in valid),
            "confirmation_accepts": len(accepts), "confirmation_correct": sum(r["yolo_correct"] for r in accepts),
            "supported_relabels": len(relabels),
            "relabel_corrected": sum(not r["yolo_correct"] and r[variant]["counterfactual_correct"] for r in relabels),
            "relabel_damaged": sum(r["yolo_correct"] and not r[variant]["counterfactual_correct"] for r in relabels),
            "counterfactual_correct": sum(r[variant]["counterfactual_correct"] for r in valid),
            "reported_total_tokens": sum((u.get("total_tokens") or 0) for u in usages),
            "serial_http_seconds": sum((r[variant]["seconds"] or 0) for r in rows)}

    paired = [r for r in rows if r["unique_match"] and all(r[v]["state"] == "completed" for v in VARIANTS)]
    b = sum(r["outlined"]["top1_correct"] and not r["isolated"]["top1_correct"] for r in paired)
    c = sum(not r["outlined"]["top1_correct"] and r["isolated"]["top1_correct"] for r in paired)
    top2_constrained = {}
    for variant in VARIANTS:
        changed = [r for r in paired if r[variant]["decision"] == "supported"
                   and r[variant]["top1"] == r["yolo_top2_class"]]
        corrected = sum(not r["yolo_correct"] and r[variant]["top1_correct"] for r in changed)
        damaged = sum(r["yolo_correct"] and not r[variant]["top1_correct"] for r in changed)
        top2_constrained[variant] = {"changed": len(changed), "corrected": corrected,
                                     "damaged": damaged, "net_correct_change": corrected - damaged}
    result = {"status": "paired development experiment; thresholds and production rule unchanged",
        "manifest_sha256": sha(OUT / "manifest.json"), "sample_n": len(rows),
        "summaries": {variant: summarize(variant) for variant in VARIANTS},
        "by_confidence_band": {},
        "paired_top1": {"evaluable": len(paired), "outlined_only_correct": b, "isolated_only_correct": c,
                        "exact_mcnemar_p_two_sided": exact_mcnemar(b, c)},
        "supported_top2_relabel": top2_constrained,
        "limitations": ["70-item confidence-stratified development sample, not population estimate",
                        "GT-based one-to-one match is evaluation-only and not a deployment gate",
                        "predicted masks that merge objects remain mixed after isolation",
                        "single-run API responses do not quantify temporal model variability"],
        "items": rows}
    by_band = {}
    original_rows = rows
    for band in sorted({r["confidence_band"] for r in rows}):
        rows = [r for r in original_rows if r["confidence_band"] == band]
        by_band[band] = {variant: summarize(variant) for variant in VARIANTS}
    rows = original_rows
    result["by_confidence_band"] = by_band
    save(OUT / "result.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "items"}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "run", "report"))
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    {"prepare": prepare, "run": lambda: run(args.workers), "report": report}[args.mode]()


if __name__ == "__main__":
    main()
