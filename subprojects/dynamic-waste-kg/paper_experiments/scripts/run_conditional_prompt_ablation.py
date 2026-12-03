"""Run a paired P0/P1/P2 prompt diagnostic on frozen, human-audited candidates.

P0 reuses the historical independent closed-set Qwen response. P1 and P2 use
the same images and Qwen model; only the prompt changes. This is a stratified
development diagnostic, not a population performance estimate.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config


SOURCE = ROOT / "artifacts/medium_confidence_full268_pipeline_20260915"
HUMAN = ROOT / "artifacts/full_medium262_human_review_20260916/result.json"
MODEL = "qwen3.8-max"
SEED = "conditional-prompt-ablation-20260922-v1"

POSITIVE = {
    "concrete": "broken dense cement-like body; rough heterogeneous matrix; exposed stone-like aggregate may be visible",
    "brick": "manufactured masonry fragment; comparatively uniform fine-grained body; angular or straight remnants",
    "tile": "thin flat ceramic-like fragment; smooth face and sharp angular fracture may be visible",
    "wood": "directional grain, elongated fibres, splinters, or a manufactured wood-board texture",
    "gypsum_board": "pale powdery gypsum-like core or a visible paper-facing/core layered broken edge",
    "foam": "visible cellular, porous, or bead-like structure on a surface or fracture",
    "metal": "sheet folds, manufactured metal edges, concentrated reflections, coating, rust, or perforation",
    "soft_plastic": "thin film, bag, wrap, or flexible packaging with folds, wrinkles, or overlapping film layers",
    "hard_plastic": "shape-retaining molded object, rigid fragment, container, pipe, or conduit with a continuous surface",
    "paperboard": "paper fibres, layered or corrugated edge, printing, folds, or torn paper-like edges",
    "glass": "transparent or translucent body, concentrated reflections, and sharp shard-like fracture may be visible",
}

NEGATIVE = {
    "concrete": "a uniform manufactured masonry body favors brick; regular cells or beads favor foam",
    "brick": "embedded coarse aggregate in a heterogeneous cement matrix favors concrete",
    "tile": "paper/core layering favors gypsum board or paperboard; transparent material favors glass",
    "wood": "corrugated paper layers favor paperboard; a smooth molded continuous body favors plastic",
    "gypsum_board": "paper fibres or corrugation without a powdery core favors paperboard; directional grain favors wood",
    "foam": "a dense powdery layered core favors gypsum board; a continuous molded surface favors hard plastic",
    "metal": "a nonmetallic molded surface favors hard plastic; transparent shard-like material favors glass",
    "soft_plastic": "a shape-retaining pipe, container, or rigid molded fragment favors hard plastic",
    "hard_plastic": "thin wrinkled film favors soft plastic; visible cells or beads favor foam",
    "paperboard": "directional wood grain favors wood; a pale powdery core with paper facing favors gypsum board",
    "glass": "an opaque ceramic face favors tile; a molded shape-retaining object favors hard plastic",
}

SYSTEM = (
    "You are a construction-waste candidate verifier. Verify only the magenta-marked target. "
    "Image 1 provides scene context and target location; Image 2 is an expanded unmarked crop. "
    "Do not detect new objects, change the mask, propose another class, or infer invisible properties. "
    "Use only visible evidence. Return JSON only."
)

OUTPUT_RULES = """First decide target_status:
- single_target: the mark mainly identifies one visible object with enough detail;
- mixed_or_ambiguous: multiple objects are mixed or the intended object is unclear;
- not_target: the marked region is mainly background or not an independent object;
- unobservable: too small, blurred, occluded, or poorly exposed for reliable inspection.

Then decide verdict:
- support: visible class-specific evidence supports the candidate class and no clear contradiction is visible;
- conflict: visible evidence clearly contradicts the candidate class;
- insufficient: evidence is generic or inadequate to confirm or reject the class.

If target_status is not single_target, verdict must be insufficient. Do not accept from color alone. Return exactly:
{"schema_version":"conditional_verifier_v1","target_status":"single_target|mixed_or_ambiguous|not_target|unobservable","verdict":"support|conflict|insufficient","visible_evidence":["up to two short observations"]}"""


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def selection_score(item_id: str) -> str:
    return sha_bytes(f"{SEED}|{item_id}".encode())


def user_prompt(variant: str, candidate: str) -> str:
    prefix = f"Candidate class proposed by YOLO: {candidate}.\n"
    if variant == "p2":
        prefix += (
            f"Possible supporting appearance: {POSITIVE[candidate]}.\n"
            f"Important visible contrasts: {NEGATIVE[candidate]}.\n"
        )
    return prefix + OUTPUT_RULES


def strip_json(text: str) -> str:
    text, _ = normalize_transport_content(text)
    text = text.strip()
    if text.startswith("```json") and text.endswith("```"):
        return text.split("\n", 1)[1][:-3].strip()
    if text.startswith("```") and text.endswith("```"):
        return text.split("\n", 1)[1][:-3].strip()
    return text


def validate(value) -> dict:
    fields = {"schema_version", "target_status", "verdict", "visible_evidence"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("invalid fields")
    if value["schema_version"] != "conditional_verifier_v1":
        raise ValueError("invalid schema version")
    if value["target_status"] not in {
        "single_target", "mixed_or_ambiguous", "not_target", "unobservable"
    }:
        raise ValueError("invalid target_status")
    if value["verdict"] not in {"support", "conflict", "insufficient"}:
        raise ValueError("invalid verdict")
    evidence = value["visible_evidence"]
    if not isinstance(evidence, list) or len(evidence) > 2:
        raise ValueError("invalid evidence count")
    # The prompt requests short observations, but English evidence can exceed
    # the Chinese-oriented schema length without changing the discrete verdict.
    # Keep a generous transport guard and evaluate verbosity separately.
    if any(not isinstance(x, str) or not x.strip() or len(x) > 500 for x in evidence):
        raise ValueError("invalid evidence")
    if value["target_status"] != "single_target" and value["verdict"] != "insufficient":
        raise ValueError("non-single target cannot receive a semantic verdict")
    if value["verdict"] in {"support", "conflict"} and not evidence:
        raise ValueError("semantic verdict requires visible evidence")
    return value


def payload(item: dict, variant: str) -> dict:
    content = [{"type": "text", "text": user_prompt(variant, item["yolo_class"])}]
    for raw_path in item["paths"]:
        path = Path(raw_path)
        encoded = base64.b64encode(path.read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
    return {
        "model": MODEL,
        "temperature": 0,
        "enable_thinking": False,
        "max_tokens": 512,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": content},
        ],
    }


def request_hash(value: dict) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True).encode())


def call_qwen(config, item: dict, variant: str, output: Path) -> dict:
    body = payload(item, variant)
    expected_hash = request_hash(body)
    if output.exists():
        record = json.loads(output.read_text(encoding="utf-8"))
        if record.get("request_sha256") != expected_hash or record.get("model") != MODEL:
            raise ValueError(f"cache mismatch: {output}")
        return record
    start = time.perf_counter()
    record = {
        "id": item["id"], "variant": variant, "model": MODEL,
        "request_sha256": expected_hash,
    }
    try:
        request = urllib.request.Request(
            config.base_url + "/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + config.api_key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            raw = json.loads(response.read())
        if raw["choices"][0].get("finish_reason") != "stop":
            raise ValueError("incomplete response")
        raw_content = raw["choices"][0]["message"]["content"]
        record["raw_content"] = raw_content
        result = validate(json.loads(strip_json(raw_content)))
        record.update(state="completed", result=result, usage=raw.get("usage"))
    except Exception as exc:  # Preserve failure without retrying or silently repairing.
        record.update(state="failed", error_type=type(exc).__name__, error=str(exc)[:500])
    record["seconds"] = time.perf_counter() - start
    dump(output, record)
    return record


def load_joined() -> list[dict]:
    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    combined = {
        row["id"]: row for row in json.loads(
            (SOURCE / "combined_audit_state.json").read_text(encoding="utf-8")
        )
    }
    human_rows = json.loads(HUMAN.read_text(encoding="utf-8"))["rows"]
    candidates = []
    for item in manifest["items"]:
        audit = combined[item["id"]]
        p0_path = SOURCE / "responses_qwen" / f"{item['id']}.json"
        if not p0_path.exists():
            continue
        matches = [
            row for row in human_rows
            if row["image"] == audit["image"]
            and row["yolo_class"] == item["yolo_class"]
            and abs(row["confidence"] - item["confidence"]) < 1e-10
        ]
        if len(matches) != 1:
            continue
        row = matches[0]
        p0_record = json.loads(p0_path.read_text(encoding="utf-8"))
        if p0_record.get("state") != "completed":
            continue
        candidates.append({**item, "image": row["image"], "human": row,
                           "p0": p0_record["result"]})
    return candidates


def stratum(item: dict) -> str:
    human = item["human"]
    if not human["common_eligible"]:
        return "ineligible"
    return "eligible_correct" if item["yolo_class"] == human["human_class"] else "eligible_wrong"


def select(candidates: list[dict], per_stratum: int) -> list[dict]:
    selected = []
    for group in ("eligible_correct", "eligible_wrong", "ineligible"):
        pool = sorted((x for x in candidates if stratum(x) == group), key=lambda x: selection_score(x["id"]))
        if len(pool) < per_stratum:
            raise ValueError(f"not enough {group} candidates")
        selected.extend(pool[:per_stratum])
    return selected


def p0_accept(item: dict) -> bool:
    value = item["p0"]
    return value["decision"] == "supported" and value["top_1_class"] == item["yolo_class"]


def conditional_accept(record: dict) -> bool:
    return (
        record.get("state") == "completed"
        and record["result"]["target_status"] == "single_target"
        and record["result"]["verdict"] == "support"
    )


def summarize(items: list[dict], variant: str) -> dict:
    rows = []
    for item in items:
        human = item["human"]
        acceptable = human["common_eligible"] and item["yolo_class"] == human["human_class"]
        if variant == "p0":
            accepted = p0_accept(item)
            status = "completed"
            target_status = None
            verdict = item["p0"]["decision"]
        else:
            record = item[variant]
            accepted = conditional_accept(record)
            status = record["state"]
            target_status = record.get("result", {}).get("target_status")
            verdict = record.get("result", {}).get("verdict")
        rows.append({
            "id": item["id"], "stratum": stratum(item), "source": human["source"],
            "yolo_class": item["yolo_class"], "human_class": human["human_class"],
            "confidence": item["confidence"], "acceptable": acceptable,
            "accepted": accepted, "state": status,
            "target_status": target_status, "verdict": verdict,
        })
    completed = [x for x in rows if x["state"] == "completed"]
    accepted = [x for x in completed if x["accepted"]]
    positives = [x for x in rows if x["acceptable"]]
    errors = [x for x in rows if not x["acceptable"]]
    invalid = [x for x in rows if x["stratum"] == "ineligible"]
    return {
        "variant": variant,
        "n": len(rows),
        "completed": len(completed),
        "accepted": len(accepted),
        "correct_accepted": sum(x["acceptable"] for x in accepted),
        "accept_precision": (sum(x["acceptable"] for x in accepted) / len(accepted)) if accepted else None,
        "correct_retention": (sum(x["accepted"] for x in positives) / len(positives)) if positives else None,
        "error_interception": (sum(not x["accepted"] for x in errors) / len(errors)) if errors else None,
        "wrong_class_accepted": sum(x["accepted"] and x["stratum"] == "eligible_wrong" for x in rows),
        "ineligible_accepted": sum(x["accepted"] and x["stratum"] == "ineligible" for x in rows),
        "target_status_counts": dict(Counter(x["target_status"] for x in completed)) if variant != "p0" else None,
        "verdict_counts": dict(Counter(x["verdict"] for x in completed)),
        "rows": rows,
    }


def markdown(result: dict) -> str:
    lines = [
        "# 条件式提示词 P0/P1/P2 配对诊断", "",
        "> 这是按真值状态分层的开发诊断，不是总体性能估计。P0复用旧响应；P1/P2为本轮真实Qwen调用。", "",
        "## 样本", "",
        f"固定样本 {result['sample_size']} 项：合格且YOLO正确、合格但YOLO错类、目标不合格各 {result['per_stratum']} 项。",
        "同一候选使用相同双图、Qwen3.8-Max、temperature=0，只改变提示词。", "",
        "## 结果", "",
        "|版本|完成|自动接受|正确接受|接受精度|正确保留率|错误拦截率|错类接受|不合格接受|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in ("p0", "p1", "p2"):
        x = result["summaries"][name]
        pc = lambda v: "NA" if v is None else f"{100*v:.2f}%"
        lines.append(
            f"|{name.upper()}|{x['completed']}|{x['accepted']}|{x['correct_accepted']}|{pc(x['accept_precision'])}|"
            f"{pc(x['correct_retention'])}|{pc(x['error_interception'])}|{x['wrong_class_accepted']}|{x['ineligible_accepted']}|"
        )
    lines += ["", "## 解释限制", "",
              "- 分层样本刻意提高了错类与不合格候选比例，不能把表中精度外推到完整验证集。",
              "- P0与P1/P2不是同一时间调用，API模型服务可能存在时间漂移；因此结果主要用于筛选方向。",
              "- P1/P2若不能同时减少错类接受和不合格接受，就不进入完整验证集实验。",
              "- 正式结论仍需新10类YOLO产生后，在完整val候选上冻结提示并与相同接受数量YOLO比较。", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--per-stratum", type=int, default=12)
    parser.add_argument("--allow-api", action="store_true")
    args = parser.parse_args()
    if args.out.exists() and not args.out.is_dir():
        raise FileExistsError(args.out)
    args.out.mkdir(parents=True, exist_ok=True)
    for variant in ("p1", "p2"):
        (args.out / f"responses_{variant}").mkdir(exist_ok=True)

    candidates = load_joined()
    selected = select(candidates, args.per_stratum)
    dump(args.out / "prompts.json", {
        "system": SYSTEM,
        "p1_template": "Candidate class proposed by YOLO: {candidate_class}.\n" + OUTPUT_RULES,
        "p2_template": "P1 plus class-specific positive and negative contrast descriptions",
        "positive": POSITIVE, "negative": NEGATIVE,
    })
    dump(args.out / "sample_manifest.json", {
        "status": "stratified development diagnostic; not a population estimate",
        "seed": SEED, "model": MODEL, "per_stratum": args.per_stratum,
        "source_manifest_sha256": sha_file(SOURCE / "manifest.json"),
        "items": [{k: x[k] for k in ["id", "image", "yolo_class", "confidence", "paths", "hashes"]}
                  | {"stratum": stratum(x), "human_class": x["human"]["human_class"]}
                  for x in selected],
    })
    if not args.allow_api:
        print(json.dumps({"selected": len(selected), "api_calls_required": len(selected) * 2}, indent=2))
        return

    config = pilot_config("qwen")
    for index, item in enumerate(selected, 1):
        for variant in ("p1", "p2"):
            path = args.out / f"responses_{variant}" / f"{item['id']}.json"
            item[variant] = call_qwen(config, item, variant, path)
        print(f"completed {index}/{len(selected)} {item['id']}", flush=True)

    summaries = {name: summarize(selected, name) for name in ("p0", "p1", "p2")}
    result = {
        "status": "completed paired prompt diagnostic",
        "sample_size": len(selected), "per_stratum": args.per_stratum,
        "model": MODEL, "temperature": 0, "summaries": summaries,
        "http_attempts": sum(
            1 for variant in ("p1", "p2") for item in selected
            if item[variant].get("seconds") is not None
        ),
    }
    dump(args.out / "result.json", result)
    (args.out / "report.md").write_text(markdown(result), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "summaries"}, ensure_ascii=False, indent=2))
    print(markdown(result))


if __name__ == "__main__":
    main()
