"""Summarize measured Qwen latency/token use for the frozen three-threshold study.

This script reads cached API responses only. It performs no model inference and
makes no network request.
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "artifacts" / "waste10_full_C_vlm_probability_recalibration_20260923"
MANIFEST = SOURCE / "manifest.json"
RESPONSES = SOURCE / "qwen_run" / "responses_qwen"
OUT = ROOT / "artifacts" / "top1_agreement_threshold_reassessment_20260924"
FIGURE = ROOT / "paper_experiments" / "figures" / "vlm_efficiency_20260924.png"


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    position = (len(values) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def describe(rows: list[dict], key: str) -> dict:
    values = [float(row[key]) for row in rows if isinstance(row.get(key), (int, float))]
    return {
        "n": len(values),
        "mean": sum(values) / len(values),
        "median": statistics.median(values),
        "p95": percentile(values, 0.95),
        "minimum": min(values),
        "maximum": max(values),
        "total": sum(values),
    }


def load_rows() -> list[dict]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = []
    for item in manifest["items"]:
        response = json.loads((RESPONSES / f"{item['id']}.json").read_text(encoding="utf-8"))
        usage = response.get("raw", {}).get("usage", {}) or {}
        prompt_details = usage.get("prompt_tokens_details", {}) or {}
        rows.append(
            {
                **item,
                "state": response.get("state"),
                "seconds": response.get("seconds"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
                "image_tokens": prompt_details.get("image_tokens"),
                "text_tokens": prompt_details.get("text_tokens"),
                "cached_tokens": prompt_details.get("cached_tokens"),
            }
        )
    return rows


def main() -> None:
    rows = load_rows()
    selected = [row for row in rows if row["localization_valid"] and 0.40 <= row["confidence"] < 0.80]
    always_vlm = [row for row in rows if row["localization_valid"] and 0.40 <= row["confidence"] < 0.90]

    fields = [
        "id", "image", "confidence", "localization_valid", "state", "seconds",
        "prompt_tokens", "image_tokens", "text_tokens", "completion_tokens", "total_tokens",
    ]
    with (OUT / "selected_vlm_efficiency_rows.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{key: row.get(key) for key in fields} for row in selected])

    selected_stats = {key: describe(selected, key) for key in (
        "seconds", "prompt_tokens", "image_tokens", "text_tokens", "completion_tokens", "total_tokens"
    )}
    always_stats = {key: describe(always_vlm, key) for key in (
        "seconds", "prompt_tokens", "image_tokens", "text_tokens", "completion_tokens", "total_tokens"
    )}
    summary = {
        "protocol": "measured_qwen_efficiency_for_top1_agreement_workpoint_v1",
        "source": str(SOURCE.resolve()),
        "scope": "localization-valid confidence-stratified public-val development sample",
        "no_api_calls": True,
        "model": "qwen3.8-max",
        "thresholds": {"tp": 0.02, "tr": 0.40, "ta": 0.80},
        "selected_policy": {
            "eligible_candidates": len(always_vlm),
            "vlm_calls": len(selected),
            "vlm_call_rate": len(selected) / len(always_vlm),
            "completed_responses": sum(row["state"] == "completed" for row in selected),
            "response_success_rate": sum(row["state"] == "completed" for row in selected) / len(selected),
            "metrics": selected_stats,
            "amortized_vlm_seconds_per_eligible_candidate": selected_stats["seconds"]["total"] / len(always_vlm),
            "amortized_tokens_per_eligible_candidate": selected_stats["total_tokens"]["total"] / len(always_vlm),
            "amortized_vlm_seconds_per_automatic_accept": selected_stats["seconds"]["total"] / 279,
            "amortized_tokens_per_automatic_accept": selected_stats["total_tokens"]["total"] / 279,
        },
        "always_vlm_reference": {
            "vlm_calls": len(always_vlm),
            "completed_responses": sum(row["state"] == "completed" for row in always_vlm),
            "metrics": always_stats,
        },
        "savings_relative_to_always_vlm": {
            "call_reduction": 1 - len(selected) / len(always_vlm),
            "cumulative_request_seconds_reduction": 1 - selected_stats["seconds"]["total"] / always_stats["seconds"]["total"],
            "logged_total_token_reduction": 1 - selected_stats["total_tokens"]["total"] / always_stats["total_tokens"]["total"],
        },
        "accuracy_context": {
            "pure_yolo": {"vlm_calls": 0, "accepted": 370, "correct": 325, "precision": 325 / 370, "coverage": 1.0},
            "selective": {"vlm_calls": 199, "accepted": 279, "correct": 266, "precision": 266 / 279, "coverage": 279 / 370},
            "always_vlm_confirmation": {"vlm_calls": 370, "accepted": 253, "correct": 244, "precision": 244 / 253, "coverage": 253 / 370},
            "equal_coverage_net_correct_gain": 13,
            "net_correct_gain_per_100_vlm_calls": 100 * 13 / 199,
            "net_correct_gain_per_100k_logged_tokens": 100000 * 13 / selected_stats["total_tokens"]["total"],
        },
        "measurement_limits": [
            "seconds is client-side request wall time, not TTFT",
            "cumulative seconds is a serial-equivalent sum and is not parallel batch makespan",
            "token totals exclude failed requests for which the provider returned no usage",
            "the confidence-stratified development sample does not estimate scene-level latency",
            "YOLO decoding, file IO, network jitter, API queueing, and energy were not jointly instrumented",
        ],
    }
    (OUT / "vlm_efficiency_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9})
    fig, axes = plt.subplots(2, 2, figsize=(9.0, 6.5), constrained_layout=True)

    policies = summary["accuracy_context"]
    for label, key, color, marker in (
        ("Pure YOLO", "pure_yolo", "#4C78A8", "o"),
        ("Selective YOLO+VLM", "selective", "#E45756", "s"),
        ("VLM-confirm all", "always_vlm_confirmation", "#72B7B2", "^"),
    ):
        point = policies[key]
        axes[0, 0].scatter(100 * point["coverage"], 100 * point["precision"], s=70, label=label, color=color, marker=marker)
    axes[0, 0].set(xlabel="Automatic coverage (%)", ylabel="Accepted-set precision (%)", title="a  Accuracy-coverage operating points")
    axes[0, 0].grid(alpha=0.25)
    axes[0, 0].legend(frameon=False, fontsize=8)

    latency = sorted(row["seconds"] for row in selected if isinstance(row.get("seconds"), (int, float)))
    axes[0, 1].plot(latency, np.arange(1, len(latency) + 1) / len(latency), color="#E45756", linewidth=2)
    axes[0, 1].axvline(selected_stats["seconds"]["median"], color="#4C78A8", linestyle="--", label=f"median {selected_stats['seconds']['median']:.2f} s")
    axes[0, 1].axvline(selected_stats["seconds"]["p95"], color="#F2CF5B", linestyle="--", label=f"P95 {selected_stats['seconds']['p95']:.2f} s")
    axes[0, 1].set(xlabel="Qwen request wall time (s)", ylabel="Empirical CDF", title="b  VLM response-time distribution")
    axes[0, 1].set_ylim(0, 1.02)
    axes[0, 1].grid(alpha=0.25)
    axes[0, 1].legend(frameon=False, fontsize=8)

    names = ["Selected\n0.40-0.80", "All eligible\n0.40-0.90"]
    image_mean = [selected_stats["image_tokens"]["mean"], always_stats["image_tokens"]["mean"]]
    text_mean = [selected_stats["text_tokens"]["mean"], always_stats["text_tokens"]["mean"]]
    output_mean = [selected_stats["completion_tokens"]["mean"], always_stats["completion_tokens"]["mean"]]
    x = np.arange(2)
    axes[1, 0].bar(x, image_mean, color="#4C78A8", label="image input")
    axes[1, 0].bar(x, text_mean, bottom=image_mean, color="#72B7B2", label="text input")
    axes[1, 0].bar(x, output_mean, bottom=np.array(image_mean) + np.array(text_mean), color="#F2CF5B", label="output")
    axes[1, 0].set_xticks(x, names)
    axes[1, 0].set(ylabel="Mean tokens / successful call", title="c  Token composition")
    axes[1, 0].legend(frameon=False, fontsize=8)
    axes[1, 0].grid(axis="y", alpha=0.25)

    resources = [
        100 * len(selected) / len(always_vlm),
        100 * selected_stats["seconds"]["total"] / always_stats["seconds"]["total"],
        100 * selected_stats["total_tokens"]["total"] / always_stats["total_tokens"]["total"],
    ]
    bars = axes[1, 1].bar(["Calls", "Cumulative\nrequest time", "Logged\ntokens"], resources, color=["#4C78A8", "#E45756", "#72B7B2"])
    axes[1, 1].axhline(100, color="black", linewidth=1, linestyle=":", label="VLM-confirm all")
    axes[1, 1].set(ylabel="Resource use relative to VLM-confirm all (%)", title="d  Selective-routing resource use", ylim=(0, 110))
    axes[1, 1].grid(axis="y", alpha=0.25)
    for bar, value in zip(bars, resources):
        axes[1, 1].text(bar.get_x() + bar.get_width() / 2, value + 2, f"{value:.1f}%", ha="center", fontsize=8)

    fig.suptitle("Conditional efficiency of the frozen selective YOLO-Qwen verifier", fontsize=12, fontweight="bold")
    fig.text(
        0.5,
        -0.015,
        "Scope: localization-valid, confidence-stratified public-val development sample (n=370); not full-scene test performance.",
        ha="center",
        fontsize=8,
        color="#555555",
    )
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURE, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(OUT / "vlm_efficiency_summary.json")
    print(FIGURE)


if __name__ == "__main__":
    main()
