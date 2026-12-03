"""Persist machine-readable and paper-readable S0 results."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from .runner import S0ExperimentResult


def write_s0_outputs(result: S0ExperimentResult, output_dir: str | Path) -> dict[str, str]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "manifest.json"
    results_path = output / "episodes.jsonl"
    csv_path = output / "episode_results.csv"
    summary_path = output / "summary.json"
    chain_path = output / "representative_event_chain.json"
    report_path = output / "report_zh.md"

    manifest_path.write_text(json.dumps(result.manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    results_path.write_text(
        "".join(json.dumps(item.to_dict(), ensure_ascii=False) + "\n" for item in result.episode_results),
        encoding="utf-8",
    )
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        rows = [item.to_dict() for item in result.episode_results]
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary_payload: dict[str, Any] = {
        "protocol": "s0_deterministic_closed_loop_v1",
        "thresholds": result.thresholds,
        "summary": result.summary,
        "guard_probes": result.guard_probes,
    }
    summary_path.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    chain_path.write_text(json.dumps(result.representative_event_chain, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_render_report(result), encoding="utf-8")
    return {
        "manifest": str(manifest_path),
        "episodes": str(results_path),
        "csv": str(csv_path),
        "summary": str(summary_path),
        "event_chain": str(chain_path),
        "report": str(report_path),
    }


def _render_report(result: S0ExperimentResult) -> str:
    summary = result.summary
    group_rows = []
    for group, values in summary["groups"].items():
        group_rows.append(
            f"|{group}|{values['episodes']}|{values['state_correct']}|{values['executions']}|"
            f"{values['vlm_calls']}|{values['false_completions']}|{values['event_chain_completeness']:.4f}|"
        )
    probes = "\n".join(f"- `{name}`: {'通过' if passed else '失败'}" for name, passed in result.guard_probes.items())
    return f"""# S0确定性闭环回放实验结果

## 1. 实验边界

本实验使用5类结构化测试情景、每类10个固定种子，共50个episode。测试情景不含真实RGB图像，不运行YOLO或真实VLM，因而不评价从图像识别目标移除的能力。仿真真值只供mock executor和评价器使用；Agent只读取VisionPacket、KG投影和结构化执行反馈。几何字段标记为`simulator_oracle`，因此本实验不评价真实深度精度或抓取成功率。

冻结视觉路由阈值为`Tp={result.thresholds['tp']:.2f}, Tr={result.thresholds['tr']:.2f}, Ta={result.thresholds['ta']:.2f}`。

## 2. 主结果

|指标|结果|
|---|---:|
|episode数|{summary['episode_count']}|
|状态转换正确率|{summary['state_correct_count']}/{summary['episode_count']} = {summary['state_transition_accuracy']:.2%}|
|假完成率|{summary['false_completion_numerator']}/{summary['false_completion_denominator']} = {summary['false_completion_rate']:.2%}|
|非法执行率|{summary['illegal_execution_numerator']}/{summary['illegal_execution_denominator']} = {summary['illegal_execution_rate']:.2%}|
|事件链完整率|{summary['event_checks_passed']}/{summary['event_checks_required']} = {summary['event_chain_completeness']:.2%}|
|物理动作尝试（仿真）|{summary['physical_execution_count']}|
|VLM复核episode|{summary['vlm_review_episode_count']}|
|人工复核中断episode|{summary['human_review_interrupt_count']}|
|平均单episode软件运行时间|{summary['mean_episode_runtime_ms']:.2f} ms|

## 3. 分场景结果

|场景组|episode|状态正确|执行次数|VLM调用|假完成|事件链完整率|
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(group_rows)}

## 4. 故障注入与硬门控

{probes}

## 5. 解释边界

本结果证明确定性软件闭环能够按当前契约完成感知写入、选择性语义确认、单步规划、受控执行、动作后重观测和状态更新，并在语义冲突、执行失败、目标仍存在或证据不确定时避免把对象状态写成`completed`。该结果不证明真实机械臂抓取成功率、D435i深度精度、YOLO/VLM跨域性能或施工现场长期自治能力。
"""

