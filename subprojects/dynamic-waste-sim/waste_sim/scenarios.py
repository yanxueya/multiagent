"""Frozen S0 scenario manifest definitions.

The scenario contains simulator truth, but the runner converts only the
``observation`` fields into VisionPacket inputs. Truth is reserved for the mock
executor and evaluator so the planner cannot read the answer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class S0Scenario:
    scenario_id: str
    group: str
    seed: int
    target_class: str
    yolo_confidence: float
    object_count: int
    vlm_top_1_class: str = ""
    execution_status: str = "not_attempted"
    observed_outcome: str = "not_attempted"
    expected_task_status: str = "review_required"
    expect_vlm_call: bool = False
    expect_execution: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_default_s0_scenarios() -> list[S0Scenario]:
    """Return the frozen five-group, fifty-episode S0 manifest."""

    scenarios: list[S0Scenario] = []
    for index in range(10):
        object_count = 3 + index % 4
        scenarios.extend(
            [
                S0Scenario(
                    scenario_id=f"S1_{index + 1:02d}",
                    group="S1_high_confidence_success",
                    seed=1101 + index,
                    target_class="hard_plastic",
                    yolo_confidence=round(0.91 + 0.006 * index, 3),
                    object_count=object_count,
                    execution_status="success",
                    observed_outcome="removed",
                    expected_task_status="completed",
                    expect_execution=True,
                ),
                S0Scenario(
                    scenario_id=f"S2_{index + 1:02d}",
                    group="S2_vlm_agreement_success",
                    seed=1201 + index,
                    target_class="wood",
                    yolo_confidence=round(0.44 + 0.03 * index, 3),
                    object_count=object_count,
                    vlm_top_1_class="wood",
                    execution_status="success",
                    observed_outcome="removed",
                    expected_task_status="completed",
                    expect_vlm_call=True,
                    expect_execution=True,
                ),
                S0Scenario(
                    scenario_id=f"S3_{index + 1:02d}",
                    group="S3_semantic_conflict",
                    seed=1301 + index,
                    target_class="paperboard",
                    yolo_confidence=round(0.44 + 0.03 * index, 3),
                    object_count=object_count,
                    vlm_top_1_class="metal",
                    expected_task_status="review_required",
                    expect_vlm_call=True,
                ),
                S0Scenario(
                    scenario_id=f"S4_{index + 1:02d}",
                    group="S4_execution_failure",
                    seed=1401 + index,
                    target_class="wood",
                    yolo_confidence=round(0.90 + 0.007 * index, 3),
                    object_count=object_count,
                    execution_status="failure",
                    observed_outcome="still_present",
                    expected_task_status="failed",
                    expect_execution=True,
                ),
                S0Scenario(
                    scenario_id=f"S5_{index + 1:02d}",
                    group="S5_false_success_or_uncertain",
                    seed=1501 + index,
                    target_class="hard_plastic",
                    yolo_confidence=round(0.90 + 0.007 * index, 3),
                    object_count=object_count,
                    execution_status="success",
                    observed_outcome="still_present" if index < 5 else "uncertain",
                    expected_task_status="failed" if index < 5 else "processing",
                    expect_execution=True,
                ),
            ]
        )
    return sorted(scenarios, key=lambda item: item.scenario_id)

