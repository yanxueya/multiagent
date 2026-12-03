"""Test a category-blind target-validity prompt before P2 class verification."""
from __future__ import annotations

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
from paper_experiments.scripts.run_conditional_prompt_ablation import (
    MODEL, load_joined, select,
)

OUT = ROOT / "artifacts/prompt_ablation_target_gate36_20260922_v1"
P2_ROOT = ROOT / "artifacts/prompt_ablation_conditional36_20260922_v2/responses_p2"

SYSTEM = (
    "You are a target-localization auditor. Inspect only whether the magenta marking identifies one "
    "visible physical object. Do not classify the material and do not infer object identity. Image 1 "
    "shows the full scene with the magenta mark; Image 2 is an expanded unmarked crop. Return JSON only."
)

USER = """Decide whether the marked candidate is suitable for later visual classification.

Use single_target only when all of the following are visible:
1. the marked contour mainly follows one physical object's visible region;
2. the contour does not substantially cross unrelated objects or background;
3. the same object can be identified in the crop;
4. enough of that object is visible to inspect its appearance.

Otherwise use exactly one of:
- mixed_or_ambiguous: the mark mixes objects, crosses unrelated regions, or the intended object is unclear;
- not_target: the mark is mainly background or does not delineate an independent object;
- unobservable: the intended object is too small, blurred, occluded, or poorly exposed.

Do not name or classify the material. Return exactly:
{"schema_version":"target_gate_v1","target_status":"single_target|mixed_or_ambiguous|not_target|unobservable","visible_evidence":["up to two short observations"]}"""


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def payload(item: dict) -> dict:
    content = [{"type": "text", "text": USER}]
    for raw_path in item["paths"]:
        encoded = base64.b64encode(Path(raw_path).read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
    return {
        "model": MODEL, "temperature": 0, "enable_thinking": False, "max_tokens": 384,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}],
    }


def parse_content(content: str) -> dict:
    text, _ = normalize_transport_content(content)
    text = text.strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text.split("\n", 1)[1][:-3].strip()
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {"schema_version", "target_status", "visible_evidence"}:
        raise ValueError("invalid fields")
    if value["schema_version"] != "target_gate_v1":
        raise ValueError("invalid version")
    if value["target_status"] not in {"single_target", "mixed_or_ambiguous", "not_target", "unobservable"}:
        raise ValueError("invalid target status")
    evidence = value["visible_evidence"]
    if not isinstance(evidence, list) or len(evidence) > 2 or any(not isinstance(x, str) or not x.strip() for x in evidence):
        raise ValueError("invalid evidence")
    return value


def request(item: dict, config: object, path: Path) -> dict:
    body = payload(item)
    request_sha = digest(json.dumps(body, sort_keys=True).encode())
    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("request_sha256") != request_sha:
            raise ValueError("cache mismatch")
        return record
    start = time.perf_counter()
    record = {"id": item["id"], "model": MODEL, "request_sha256": request_sha}
    try:
        req = urllib.request.Request(
            config.base_url + "/chat/completions", data=json.dumps(body).encode(),
            headers={"Authorization": "Bearer " + config.api_key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=config.timeout) as response:
            raw = json.loads(response.read())
        if raw["choices"][0].get("finish_reason") != "stop":
            raise ValueError("incomplete response")
        content = raw["choices"][0]["message"]["content"]
        record.update(state="completed", raw_content=content, result=parse_content(content), usage=raw.get("usage"))
    except Exception as exc:
        record.update(state="failed", error_type=type(exc).__name__, error=str(exc)[:500])
    record["seconds"] = time.perf_counter() - start
    dump(path, record)
    return record


def main() -> None:
    if not P2_ROOT.exists():
        raise FileNotFoundError(P2_ROOT)
    OUT.mkdir(parents=True, exist_ok=True)
    responses = OUT / "responses_target_gate"
    responses.mkdir(exist_ok=True)
    dump(OUT / "prompt.json", {"system": SYSTEM, "user": USER, "model": MODEL})
    items = select(load_joined(), 12)
    config = pilot_config("qwen")
    rows = []
    for index, item in enumerate(items, 1):
        gate = request(item, config, responses / f"{item['id']}.json")
        p2 = json.loads((P2_ROOT / f"{item['id']}.json").read_text(encoding="utf-8"))
        human = item["human"]
        acceptable = human["common_eligible"] and item["yolo_class"] == human["human_class"]
        gate_single = gate.get("state") == "completed" and gate["result"]["target_status"] == "single_target"
        p2_support = (
            p2.get("state") == "completed"
            and p2["result"]["target_status"] == "single_target"
            and p2["result"]["verdict"] == "support"
        )
        rows.append({
            "id": item["id"], "stratum": (
                "ineligible" if not human["common_eligible"] else
                "eligible_correct" if acceptable else "eligible_wrong"
            ),
            "source": human["source"], "yolo_class": item["yolo_class"],
            "human_class": human["human_class"], "acceptable": acceptable,
            "human_localization_valid": human["localization_valid"],
            "human_single_target": human["single_target"],
            "human_visually_sufficient": human["visually_sufficient"],
            "gate_state": gate.get("state"),
            "gate_target_status": gate.get("result", {}).get("target_status"),
            "p2_support": p2_support, "cascade_accepted": gate_single and p2_support,
        })
        print(f"completed {index}/{len(items)} {item['id']}", flush=True)

    completed = [row for row in rows if row["gate_state"] == "completed"]
    accepted = [row for row in completed if row["cascade_accepted"]]
    true_ready = [row for row in rows if row["stratum"] != "ineligible"]
    false_ready = [row for row in rows if row["stratum"] == "ineligible"]
    result = {
        "status": "completed category-blind target-gate plus P2 cascade diagnostic",
        "sample_size": len(rows), "model": MODEL,
        "target_gate": {
            "completed": len(completed),
            "status_counts": dict(Counter(row["gate_target_status"] for row in completed)),
            "ready_retention": sum(row["gate_target_status"] == "single_target" for row in true_ready) / len(true_ready),
            "ineligible_interception": sum(row["gate_target_status"] != "single_target" for row in false_ready) / len(false_ready),
        },
        "cascade": {
            "accepted": len(accepted),
            "correct_accepted": sum(row["acceptable"] for row in accepted),
            "accept_precision": sum(row["acceptable"] for row in accepted) / len(accepted) if accepted else None,
            "correct_retention": sum(row["cascade_accepted"] for row in rows if row["acceptable"]) / sum(row["acceptable"] for row in rows),
            "wrong_class_accepted": sum(row["cascade_accepted"] and row["stratum"] == "eligible_wrong" for row in rows),
            "ineligible_accepted": sum(row["cascade_accepted"] and row["stratum"] == "ineligible" for row in rows),
        },
        "rows": rows,
    }
    dump(OUT / "result.json", result)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
