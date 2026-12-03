"""Run a small, reproducible GPT-5.6 Sol vision-verifier pilot via Codex CLI.

The pilot reuses the frozen dual-image inputs and prompt from the model-C Qwen
calibration artifact.  YOLO and GT labels are deliberately withheld from the
model request; they are joined only after inference for error analysis.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923"
DEFAULT_OUT = ROOT / "artifacts" / "codex_gpt56_vlm_pilot_20260924"
DEFAULT_IDS = ("PRB0501", "PRB0579", "PRB0543", "PRB0505", "PRB0516", "PRB0532")
SWEEP_BINS = ((0.30, 0.40), (0.40, 0.50), (0.50, 0.60), (0.60, 0.70), (0.70, 0.80), (0.80, 0.90))


SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "top_1_class",
        "top_2_class",
        "decision",
        "evidence_for_top_1",
        "evidence_against_top_1",
    ],
    "properties": {
        "top_1_class": {
            "type": "string",
            "enum": [
                "mineral_aggregate",
                "tile",
                "wood",
                "gypsum_board",
                "foam",
                "metal",
                "soft_plastic",
                "hard_plastic",
                "paperboard",
                "glass",
                "unknown",
            ],
        },
        "top_2_class": {
            "anyOf": [
                {
                    "type": "string",
                    "enum": [
                        "mineral_aggregate",
                        "tile",
                        "wood",
                        "gypsum_board",
                        "foam",
                        "metal",
                        "soft_plastic",
                        "hard_plastic",
                        "paperboard",
                        "glass",
                    ],
                },
                {"type": "null"},
            ]
        },
        "decision": {"type": "string", "enum": ["supported", "ambiguous", "unknown"]},
        "evidence_for_top_1": {
            "type": "array",
            "maxItems": 3,
            "items": {"type": "string"},
        },
        "evidence_against_top_1": {
            "type": "array",
            "maxItems": 3,
            "items": {"type": "string"},
        },
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning", default="medium")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--ids", nargs="+", default=list(DEFAULT_IDS))
    parser.add_argument(
        "--sample-per-bin",
        type=int,
        help="Select this many localization-valid items per frozen confidence bin by selection_rank.",
    )
    parser.add_argument("--execute", action="store_true")
    parser.add_argument(
        "--reuse-existing",
        action="store_true",
        help="Rebuild result.json from existing structured responses without new model calls.",
    )
    return parser.parse_args()


def load_inputs() -> tuple[dict, dict[str, dict], dict[str, dict]]:
    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    qwen_run = json.loads(
        (SOURCE / "qwen_replay_final" / "result.json").read_text(encoding="utf-8")
    )
    by_id = {item["id"]: item for item in manifest["items"]}
    qwen_by_id = {item["id"]: item for item in qwen_run["items"]}
    return manifest, by_id, qwen_by_id


def confirmation(response: dict, yolo_class: str) -> bool:
    return response.get("top_1_class") == yolo_class


def supported_relabel(response: dict, yolo_class: str) -> str:
    valid_classes = set(SCHEMA["properties"]["top_1_class"]["enum"]) - {"unknown"}
    top_1 = response.get("top_1_class")
    if response.get("decision") == "supported" and top_1 in valid_classes:
        return str(top_1)
    return yolo_class


def ensure_windows_root_bundle(path: Path) -> None:
    """Materialize public Windows trust roots for child CLI TLS verification."""
    if path.exists():
        return
    if not hasattr(ssl, "enum_certificates"):
        raise RuntimeError("Windows certificate enumeration is unavailable")
    seen: set[bytes] = set()
    certificates: list[str] = []
    for store_name in ("ROOT", "CA"):
        for certificate, encoding, _trust in ssl.enum_certificates(store_name):
            if encoding == "x509_asn" and certificate not in seen:
                seen.add(certificate)
                certificates.append(ssl.DER_cert_to_PEM_cert(certificate))
    path.write_text("".join(certificates), encoding="ascii")


def main() -> int:
    args = parse_args()
    manifest, by_id, qwen_by_id = load_inputs()
    selection_design = (
        "two YOLO-correct/Qwen-accepted, two YOLO-correct/Qwen-rejected, "
        "two YOLO-wrong/Qwen-rejected"
    )
    if args.sample_per_bin is not None:
        if args.sample_per_bin <= 0:
            raise ValueError("--sample-per-bin must be positive")
        selected: list[str] = []
        for lower, upper in SWEEP_BINS:
            pool = sorted(
                (
                    item
                    for item in manifest["items"]
                    if item.get("localization_valid")
                    and lower <= float(item["confidence"]) < upper
                ),
                key=lambda item: (item["selection_rank"], item["id"]),
            )
            if len(pool) < args.sample_per_bin:
                raise RuntimeError(f"Insufficient items in [{lower}, {upper}): {len(pool)}")
            selected.extend(item["id"] for item in pool[: args.sample_per_bin])
        args.ids = selected
        selection_design = (
            f"{args.sample_per_bin} localization-valid items per bin, selected by frozen "
            "selection_rank without using YOLO/VLM class correctness"
        )
    missing = [item_id for item_id in args.ids if item_id not in by_id]
    if missing:
        raise KeyError(f"Unknown sample IDs: {missing}")

    args.output.mkdir(parents=True, exist_ok=True)
    schema_path = args.output / "response_schema.json"
    schema_path.write_text(json.dumps(SCHEMA, ensure_ascii=False, indent=2), encoding="utf-8")
    certificate_path = args.output / "windows_root_ca_bundle.pem"
    ensure_windows_root_bundle(certificate_path)
    prompt = manifest["system"] + "\n\n" + manifest["user"]
    (args.output / "prompt.txt").write_text(prompt, encoding="utf-8")

    results: list[dict] = []
    for item_id in args.ids:
        item = by_id[item_id]
        output_path = args.output / f"{item_id}_response.json"
        log_path = args.output / f"{item_id}_codex.log"
        command = [
            "codex",
            "exec",
            "--ephemeral",
            "--ignore-rules",
            "--skip-git-repo-check",
            "--color",
            "never",
            "--sandbox",
            "read-only",
            "--model",
            args.model,
            "-c",
            f'model_reasoning_effort="{args.reasoning}"',
            "-c",
            'cli_auth_credentials_store="file"',
            "--output-schema",
            str(schema_path),
            "--output-last-message",
            str(output_path),
            "--image",
            *item["paths"],
            "-",
        ]
        if args.reuse_existing:
            if not output_path.exists():
                results.append({"id": item_id, "status": "missing_response"})
                print(f"{item_id}: missing response", flush=True)
                continue
            response = json.loads(output_path.read_text(encoding="utf-8"))
        elif not args.execute:
            results.append({"id": item_id, "status": "planned", "command": command})
            continue

        else:
            with tempfile.TemporaryDirectory(prefix="codex-gpt56-") as temp_home:
                shutil.copy2(Path.home() / ".codex" / "auth.json", Path(temp_home) / "auth.json")
                completed = subprocess.run(
                    command,
                    cwd=ROOT,
                    env={
                        **os.environ,
                        "CODEX_HOME": temp_home,
                        "SSL_CERT_FILE": str(certificate_path),
                    },
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    capture_output=True,
                    input=prompt,
                    check=False,
                    timeout=600,
                )
            log_path.write_text(
                completed.stdout + "\n--- STDERR ---\n" + completed.stderr,
                encoding="utf-8",
            )
            if completed.returncode != 0 or not output_path.exists():
                results.append(
                    {
                        "id": item_id,
                        "status": "failed",
                        "returncode": completed.returncode,
                        "log": str(log_path),
                    }
                )
                print(f"{item_id}: failed", flush=True)
                continue
            response = json.loads(output_path.read_text(encoding="utf-8"))
        qwen = (qwen_by_id[item_id].get("vlm_evidence") or {})
        gpt_relabel_class = supported_relabel(response, item["yolo_class"])
        qwen_relabel_class = supported_relabel(qwen, item["yolo_class"])
        results.append(
            {
                "id": item_id,
                "status": "completed",
                "domain": item["domain"],
                "source_group": item["source_group"],
                "confidence": item["confidence"],
                "yolo_class": item["yolo_class"],
                "gt_class": item["gt_class"],
                "localization_valid": item["localization_valid"],
                "yolo_correct": item["yolo_correct"],
                "gpt_response": response,
                "gpt_confirms_yolo": confirmation(response, item["yolo_class"]),
                "gpt_top1_correct": response.get("top_1_class") == item["gt_class"],
                "gpt_supported_relabel_class": gpt_relabel_class,
                "gpt_supported_relabel_correct": gpt_relabel_class == item["gt_class"],
                "qwen_response": qwen,
                "qwen_confirms_yolo": confirmation(qwen, item["yolo_class"]),
                "qwen_top1_correct": qwen.get("top_1_class") == item["gt_class"],
                "qwen_supported_relabel_class": qwen_relabel_class,
                "qwen_supported_relabel_correct": qwen_relabel_class == item["gt_class"],
                "paths": item["paths"],
            }
        )
        print(
            f"{item_id}: {response.get('decision')} / {response.get('top_1_class')}",
            flush=True,
        )

    completed_rows = [row for row in results if row["status"] == "completed"]
    summary = {
        "model": args.model,
        "reasoning_effort": args.reasoning,
        "purpose": "small paired-image model-replacement pilot; not a population estimate",
        "selection": {
            "confidence_interval": (
                "0.30 <= C < 0.90" if args.sample_per_bin is not None else "0.80 <= C < 0.85"
            ),
            "ids": args.ids,
            "design": selection_design,
            "bins": SWEEP_BINS if args.sample_per_bin is not None else None,
        },
        "decision_rule": "confirm YOLO iff valid VLM Top-1 equals YOLO class; ignore decision",
        "counts": {
            "requested": len(args.ids),
            "completed": len(completed_rows),
            "gpt_confirms": sum(row["gpt_confirms_yolo"] for row in completed_rows),
            "gpt_top1_correct": sum(row["gpt_top1_correct"] for row in completed_rows),
            "qwen_confirms": sum(row["qwen_confirms_yolo"] for row in completed_rows),
            "qwen_top1_correct": sum(row["qwen_top1_correct"] for row in completed_rows),
            "yolo_correct": sum(row["yolo_correct"] for row in completed_rows),
            "gpt_supported_relabel_correct": sum(
                row["gpt_supported_relabel_correct"] for row in completed_rows
            ),
            "qwen_supported_relabel_correct": sum(
                row["qwen_supported_relabel_correct"] for row in completed_rows
            ),
        },
        "items": results,
    }
    summary_path = args.output / ("result.json" if args.execute or args.reuse_existing else "plan.json")
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary["counts"], ensure_ascii=False))
    return 0 if len(completed_rows) == len(args.ids) else 1


if __name__ == "__main__":
    raise SystemExit(main())
