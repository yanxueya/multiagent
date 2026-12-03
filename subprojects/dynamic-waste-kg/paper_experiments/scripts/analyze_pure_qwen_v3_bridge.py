"""Compare historical V1 and newly called V3 on the same frozen candidates."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import importlib.util
import math
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.perception.pure_qwen_verifier import validate_response_v3, validate_response_v2_legacy
DEFAULT_MANIFEST = (
    ROOT / "artifacts" / "pure_qwen_v3_prompt_bridge_val_20260927" / "manifest.json"
)
DEFAULT_V1 = (
    ROOT
    / "artifacts"
    / "waste10_full_C_vlm_probability_recalibration_20260923"
    / "qwen_run"
    / "responses_qwen"
)
DEFAULT_V3 = (
    ROOT
    / "artifacts"
    / "pure_qwen_v3_prompt_bridge_val_20260927"
    / "run"
    / "responses_qwen"
)
DEFAULT_OUT = (
    ROOT
    / "artifacts"
    / "pure_qwen_v3_prompt_bridge_val_20260927"
    / "analysis.json"
)


def completed_result(path: Path, validator, expected_hashes) -> tuple[dict | None, dict | None]:
    if not path.exists():
        return None, None
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get('model') != 'qwen3.8-max' or record.get('request_sha256') not in expected_hashes:
        raise ValueError('Wrong model, prompt version or image request: ' + str(path))
    result = record.get("result") if record.get("state") == "completed" else None
    if result is not None:
        try:
            result = validator(result)
        except (ValueError, TypeError):
            result = None
    return result, record


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    if total == 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [centre - radius, centre + radius]


def usage(record: dict | None) -> tuple[int, int, float | None]:
    if not record:
        return 0, 0, None
    values = record.get("raw", {}).get("usage", {})
    input_tokens = int(values.get("prompt_tokens", 0) or 0)
    output_tokens = int(values.get("completion_tokens", 0) or 0)
    seconds = record.get("seconds")
    return input_tokens, output_tokens, float(seconds) if seconds is not None else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--v1-responses", type=Path, default=DEFAULT_V1)
    parser.add_argument("--v3-responses", type=Path, default=DEFAULT_V3)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    missing = [x['id'] for x in manifest['items'] if not (args.v3_responses / (x['id']+'.json')).exists()]
    if missing:
        raise RuntimeError(f'Batch still incomplete: {len(missing)} missing responses; no final metrics written')
    source = json.loads(Path(manifest['source_manifest']).read_text(encoding='utf-8'))
    source_items = {x['id']: x for x in source['items']}
    spec = importlib.util.spec_from_file_location('bridge_runner', ROOT/'scripts/llm/run_pure_qwen_verifier.py')
    runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
    def hashes(m, item):
        return {runner.request_hash(runner.payload_for(m,item,'qwen3.8-max',mime)) for mime in ['image/jpeg','image/png']}
    rows: list[dict] = []
    for item in manifest["items"]:
        v1, v1_record = completed_result(args.v1_responses / f"{item['id']}.json",validate_response_v2_legacy,hashes(source,source_items[item['id']]))
        v3, v3_record = completed_result(args.v3_responses / f"{item['id']}.json",validate_response_v3,hashes(manifest,item))
        v1_top1 = v1.get("top_1_class") if v1 else None
        v3_top1 = v3.get("top_1_class") if v3 else None
        input_tokens, output_tokens, seconds = usage(v3_record)
        rows.append(
            {
                "id": item["id"],
                "image": item["image"],
                "confidence_band": item["confidence_band"],
                "yolo_class": item["yolo_class"],
                "gt_class": item["gt_class"],
                "localization_valid": bool(item["localization_valid"]),
                "yolo_correct": bool(item["yolo_correct"]),
                "v1_top1": v1_top1,
                "v3_top1": v3_top1,
                "v1_accept": v1_top1 == item["yolo_class"],
                "v3_accept": v3_top1 == item["yolo_class"],
                "v3_input_tokens": input_tokens,
                "v3_output_tokens": output_tokens,
                "v3_seconds": seconds,
                "v3_response_record_present": v3_record is not None,
            }
        )

    paired = [x for x in rows if x["v1_top1"] is not None and x["v3_top1"] is not None]
    # Failures are retained as non-acceptance; do not condition gate metrics on
    # both models returning a valid response, which would inflate retention.
    localized = [x for x in rows if x["localization_valid"]]
    accepted_v3 = [x for x in localized if x["v3_accept"]]
    correct_localized = [x for x in localized if x["yolo_correct"]]
    wrong_localized = [x for x in localized if not x["yolo_correct"]]
    correct_accepted = sum(x["yolo_correct"] for x in accepted_v3)
    v3_precision = correct_accepted / len(accepted_v3) if accepted_v3 else None
    retention = (
        sum(x["v3_accept"] for x in correct_localized) / len(correct_localized)
        if correct_localized
        else None
    )
    error_rejection = (
        sum(not x["v3_accept"] for x in wrong_localized) / len(wrong_localized)
        if wrong_localized
        else None
    )
    seconds = [x["v3_seconds"] for x in rows if x["v3_seconds"] is not None]
    def gate(version):
        acc = [r for r in rows if r[version+'_accept']]
        ac = sum(r['yolo_correct'] for r in acc)
        av = sum(r['localization_valid'] for r in acc)
        total_correct = sum(r['yolo_correct'] for r in rows)
        wrong = len(rows)-total_correct
        return {'candidates':len(rows),'accepted':len(acc),'accepted_valid_localization':av,
                'accepted_correct':ac,'accepted_wrong_class':av-ac,'accepted_invalid_localization':len(acc)-av,
                'conditional_precision':ac/av if av else None,'end_to_end_precision':ac/len(acc) if acc else None,
                'correct_retention':ac/total_correct if total_correct else None,
                'error_rejection':(wrong-(len(acc)-ac))/wrong if wrong else None}
    report = {
        "scope": "validation prompt-version bridge; not an independent test or threshold search",
        "counts": {
            "manifest_candidates": len(rows),
            "unique_images": len({x["image"] for x in rows}),
            "paired_valid_responses": len(paired),
            "v3_response_records":sum(x['v3_response_record_present'] for x in rows),
            "v3_valid_responses":sum(x['v3_top1'] is not None for x in rows),
            "localized_selected_candidates": len(localized),
            "v3_accepted_localized": len(accepted_v3),
        },
        "prompt_stability": {
            "exact_top1_agreement": (
                sum(x["v1_top1"] == x["v3_top1"] for x in paired) / len(paired)
                if paired
                else None
            ),
            "acceptance_transition": dict(
                Counter(
                    f"v1_{int(x['v1_accept'])}_v3_{int(x['v3_accept'])}" for x in paired
                )
            ),
        },
        'v1_gate_all_selected_candidates':gate('v1'),
        'v3_gate_all_selected_candidates':gate('v3'),
        'interpretation':'Descriptive validation bridge only. Image-prioritized selection has no population expansion weights. Failures count as non-acceptance; token cost includes failed paid responses.',
        "v3_gate_on_localized_candidates": {
            "accepted_precision": v3_precision,
            "accepted_precision_wilson95": wilson(correct_accepted, len(accepted_v3)),
            "correct_retention": retention,
            "error_rejection": error_rejection,
        },
        "v3_cost": {
            "input_tokens": sum(x["v3_input_tokens"] for x in rows),
            "output_tokens": sum(x["v3_output_tokens"] for x in rows),
            "mean_seconds": sum(seconds) / len(seconds) if seconds else None,
        },
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
