"""Run the deterministic S0 perception-to-state closed loop."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import random
from time import perf_counter
from typing import Any, Iterable

from agent_system.components.validators import validate_action_plan
from agent_system.graph import GraphRuntime, build_langgraph_app, perception_node
from agent_system.integrations import WasteKgRuntimeAdapter
from agent_system.state import build_thread_config
from wastekg import (
    KnowledgeGraph,
    VLMCallAudit,
    VisionPacket,
    seed_default_categories,
    selective_qwen_to_vision_detection,
    vision_packet_to_observation,
)
from wastekg.perception.pure_qwen_verifier import Thresholds

from .scenarios import S0Scenario, build_default_s0_scenarios


THRESHOLDS = Thresholds(tp=0.02, tr=0.40, ta=0.80)
BACKGROUND_CLASSES = (
    "mineral_aggregate",
    "tile",
    "gypsum_board",
    "foam",
    "metal",
    "soft_plastic",
    "glass",
)
FORBIDDEN_OBSERVATION_KEYS = {
    "ground_truth",
    "expected_task_status",
    "execution_status",
    "observed_outcome",
    "expect_execution",
}


@dataclass(slots=True)
class EpisodeResult:
    scenario_id: str
    group: str
    seed: int
    object_count: int
    target_class: str
    yolo_confidence: float
    vlm_called: bool
    execution_count: int
    observed_outcome: str
    expected_task_status: str
    actual_task_status: str
    state_correct: bool
    workflow_task_completed: bool
    human_review_interrupt: bool
    illegal_execution: bool
    false_complete: bool
    required_event_checks: int
    passed_event_checks: int
    event_chain_completeness: float
    elapsed_ms: float
    target_instance_id: str
    event_count: int
    terminal_reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class S0ExperimentResult:
    thresholds: dict[str, float]
    episode_results: list[EpisodeResult]
    summary: dict[str, Any]
    guard_probes: dict[str, bool]
    representative_event_chain: dict[str, Any]
    manifest: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": "s0_deterministic_closed_loop_v1",
            "thresholds": dict(self.thresholds),
            "summary": dict(self.summary),
            "guard_probes": dict(self.guard_probes),
            "manifest": list(self.manifest),
            "episodes": [item.to_dict() for item in self.episode_results],
            "representative_event_chain": dict(self.representative_event_chain),
        }


@dataclass(slots=True)
class _EpisodeArtifacts:
    result: EpisodeResult
    graph: KnowledgeGraph
    final_state: dict[str, Any]


def run_s0_experiment(scenarios: Iterable[S0Scenario] | None = None) -> S0ExperimentResult:
    frozen = list(scenarios or build_default_s0_scenarios())
    if len(frozen) != 50:
        raise ValueError("S0 v1 requires exactly 50 episodes")
    artifacts = [_run_episode(scenario) for scenario in frozen]
    results = [item.result for item in artifacts]
    summary = _summarize(results)
    guard_probes = _run_guard_probes()
    if not all(guard_probes.values()):
        raise AssertionError(f"S0 guard probe failed: {guard_probes}")
    representative = _representative_event_chain(artifacts)
    return S0ExperimentResult(
        thresholds={"tp": THRESHOLDS.tp, "tr": THRESHOLDS.tr, "ta": THRESHOLDS.ta},
        episode_results=results,
        summary=summary,
        guard_probes=guard_probes,
        representative_event_chain=representative,
        manifest=[scenario.to_dict() for scenario in frozen],
    )


def _run_episode(scenario: S0Scenario) -> _EpisodeArtifacts:
    graph = KnowledgeGraph(id_namespace=scenario.scenario_id.lower())
    seed_default_categories(graph)
    runtime = GraphRuntime()
    adapter = WasteKgRuntimeAdapter(graph, runtime.transient_objects)
    runtime.candidate_loader = adapter.candidate_loader
    runtime.review_payload_loader = adapter.review_payload_loader
    runtime.knowledge_query_runner = adapter.knowledge_query_runner
    runtime.action_already_executed = adapter.action_already_executed
    runtime.kg_writer_backend = adapter.write_backend
    runtime.action_id_factory = lambda scene_id, ids: f"action_{scenario.scenario_id.lower()}_01"

    scene_ids = [f"scn_{scenario.scenario_id.lower()}_before", f"scn_{scenario.scenario_id.lower()}_after"]
    acquisition_index = 0
    execution_log: list[dict[str, Any]] = []

    def execute(operation: str, plan: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
        nonlocal acquisition_index
        if operation == "acquire_scene":
            if acquisition_index >= len(scene_ids):
                return {"execution_status": "no_additional_scene", "physical_attempt_started": False}
            scene_id = scene_ids[acquisition_index]
            acquisition_index += 1
            return {"execution_status": "scene_acquired", "scene_id": scene_id, "physical_attempt_started": False}
        execution_log.append({"action_id": plan["action_id"], "target_instance_id": plan["target_instance_id"]})
        return {
            "execution_status": scenario.execution_status,
            "physical_attempt_started": True,
            "failure_reason": "simulated_grasp_failure" if scenario.execution_status == "failure" else "",
        }

    def perceive(scene_id: str, state: dict[str, Any]) -> dict[str, Any]:
        before = scene_id == scene_ids[0]
        include_target = before or scenario.observed_outcome in {"still_present", "uncertain"}
        packet = _build_packet(scenario, scene_id=scene_id, include_target=include_target, before=before)
        _assert_truth_isolated(packet)
        result: dict[str, Any] = {
            "status": "complete",
            "scene_id": scene_id,
            "observation": vision_packet_to_observation(packet),
            "perception_completed": True,
        }
        if not before:
            execution = dict(state.get("last_execution_result", {}))
            result["scene_transition"] = {
                "before_scene_id": scene_ids[0],
                "after_scene_id": scene_ids[1],
                "target_instance_id": str(execution["target_instance_id"]),
                "transition_type": "robot_action",
                "observed_outcome": scenario.observed_outcome,
                "matching_method": "track_id",
                "change_summary": {
                    "target_present_after": scenario.observed_outcome != "removed",
                    "geometry_source": "simulator_oracle",
                },
                "execution_event_id": str(execution["execution_event_id"]),
            }
        return result

    runtime.execution_runner = execute
    runtime.perception_runner = perceive
    app = build_langgraph_app(runtime=runtime)
    start = perf_counter()
    final_state = app.invoke(
        {
            "task_id": f"task_{scenario.scenario_id.lower()}",
            "operation_mode": "supervised_execution",
            "user_goal": {"goal_type": "sort", "target_categories": [scenario.target_class]},
            "unresolved_instance_ids": [],
        },
        config={**build_thread_config(f"thread-{scenario.scenario_id.lower()}"), "recursion_limit": 80},
    )
    elapsed_ms = (perf_counter() - start) * 1000.0

    target_id = _target_instance_id(graph, scenario.target_class)
    actual_status = graph.instances[target_id].task_status
    if scenario.group == "S3_semantic_conflict":
        actual_status = graph.instances[target_id].recognition_status
    event_passed, event_required = _audit_event_chain(graph, scenario, target_id)
    human_interrupt = "__interrupt__" in final_state
    illegal_execution = bool(execution_log and not scenario.expect_execution)
    false_complete = actual_status == "completed" and scenario.observed_outcome != "removed"
    terminal_reason = ""
    audit = final_state.get("audit_trail", [])
    if audit:
        terminal_reason = str(audit[-1].get("summary", {}).get("reason", ""))
    result = EpisodeResult(
        scenario_id=scenario.scenario_id,
        group=scenario.group,
        seed=scenario.seed,
        object_count=scenario.object_count,
        target_class=scenario.target_class,
        yolo_confidence=scenario.yolo_confidence,
        vlm_called=any(event.event_type == "VLMReviewEvent" for event in graph.events),
        execution_count=len(execution_log),
        observed_outcome=scenario.observed_outcome,
        expected_task_status=scenario.expected_task_status,
        actual_task_status=actual_status,
        state_correct=actual_status == scenario.expected_task_status,
        workflow_task_completed=bool(final_state.get("task_completed", False)),
        human_review_interrupt=human_interrupt,
        illegal_execution=illegal_execution,
        false_complete=false_complete,
        required_event_checks=event_required,
        passed_event_checks=event_passed,
        event_chain_completeness=event_passed / event_required if event_required else 1.0,
        elapsed_ms=elapsed_ms,
        target_instance_id=target_id,
        event_count=len(graph.events),
        terminal_reason=terminal_reason,
    )
    if result.execution_count != int(scenario.expect_execution):
        raise AssertionError(f"{scenario.scenario_id}: unexpected execution count {result.execution_count}")
    return _EpisodeArtifacts(result=result, graph=graph, final_state=final_state)


def _build_packet(scenario: S0Scenario, *, scene_id: str, include_target: bool, before: bool) -> VisionPacket:
    rng = random.Random(scenario.seed)
    detections = []
    if include_target:
        response = None
        call_audit = None
        if scenario.expect_vlm_call:
            response = {
                "top_1_class": scenario.vlm_top_1_class,
                "top_2_class": "tile" if scenario.vlm_top_1_class != "tile" else "foam",
                "evidence_for_top_1": ["visible shape and surface evidence"],
                "evidence_against_top_1": [],
            }
            call_audit = VLMCallAudit(
                model_name="qwen3.8-max-s0-fixture",
                prompt_version="pure_qwen_top1_v3",
                attempted=True,
                latency_ms=float(3800 + scenario.seed % 300),
                input_tokens=1600 + scenario.seed % 150,
                output_tokens=120 + scenario.seed % 30,
            )
        target = selective_qwen_to_vision_detection(
            temp_id=f"track_{scenario.scenario_id.lower()}_target",
            yolo_class_name=scenario.target_class,
            yolo_confidence=scenario.yolo_confidence,
            thresholds=THRESHOLDS,
            response=response,
            call_audit=call_audit,
            bbox_2d=(0.15, 0.20, 0.42, 0.58),
            mask_ref=f"sim://{scenario.scenario_id}/{scene_id}/target.mask",
            crop_ref=f"sim://{scenario.scenario_id}/{scene_id}/target.crop",
            center_xyz=(0.20, -0.10, 0.75),
        )
        if target is None:
            raise AssertionError("S0 target must survive Tp")
        target.depth_valid_ratio = 0.86
        target.observed_extent_3d = (0.20, 0.14, 0.08)
        target.occlusion_state = "none"
        target.metadata["geometry_source"] = "simulator_oracle"
        detections.append(target)

    background_needed = scenario.object_count - (1 if include_target else 0)
    classes = [name for name in BACKGROUND_CLASSES if name != scenario.target_class]
    for index in range(background_needed):
        category = classes[index % len(classes)]
        x1 = 0.48 + 0.04 * (index % 3)
        y1 = 0.10 + 0.12 * (index % 4)
        detection = selective_qwen_to_vision_detection(
            temp_id=f"track_{scenario.scenario_id.lower()}_background_{index + 1:02d}",
            yolo_class_name=category,
            yolo_confidence=round(0.88 + 0.01 * rng.random(), 3),
            thresholds=THRESHOLDS,
            bbox_2d=(x1, y1, min(x1 + 0.12, 0.98), min(y1 + 0.16, 0.98)),
            mask_ref=f"sim://{scenario.scenario_id}/{scene_id}/background_{index + 1:02d}.mask",
            crop_ref=f"sim://{scenario.scenario_id}/{scene_id}/background_{index + 1:02d}.crop",
            center_xyz=(0.35 + 0.04 * index, 0.05 * index, 0.80),
        )
        if detection is None:
            raise AssertionError("S0 background must survive Tp")
        detection.depth_valid_ratio = 0.75
        detection.observed_extent_3d = (0.12, 0.10, 0.06)
        detection.occlusion_state = "none"
        detection.metadata["geometry_source"] = "simulator_oracle"
        detections.append(detection)
    return VisionPacket(
        frame_id=scene_id,
        source="s0_simulator",
        detections=detections,
        metadata={
            "scene_id": scene_id,
            "rgb_ref": f"sim://{scenario.scenario_id}/{scene_id}/rgb.png",
            "depth_ref": f"sim://{scenario.scenario_id}/{scene_id}/depth.npy",
            "simulation_phase": "before" if before else "after",
        },
    )


def _assert_truth_isolated(packet: VisionPacket) -> None:
    payload = json.dumps(asdict(packet), ensure_ascii=False).lower()
    leaked = sorted(key for key in FORBIDDEN_OBSERVATION_KEYS if f'"{key}"' in payload)
    if leaked:
        raise AssertionError(f"Simulator truth leaked into VisionPacket: {leaked}")


def _target_instance_id(graph: KnowledgeGraph, target_class: str) -> str:
    ids = [
        instance_id
        for instance_id in graph.instances
        if graph.resolve_instance_category(instance_id) == target_class
    ]
    if len(ids) != 1:
        raise AssertionError(f"Expected one target instance for {target_class}, got {ids}")
    return ids[0]


def _audit_event_chain(graph: KnowledgeGraph, scenario: S0Scenario, target_id: str) -> tuple[int, int]:
    checks: list[bool] = []

    detection_events = [
        event for event in graph.events
        if event.event_type == "DetectionEvent" and (event.event_id, "DETECTED", target_id) in graph.edges
    ]
    checks.extend([
        bool(detection_events),
        any((event.event_id, "PROPOSED", scenario.target_class) in graph.edges for event in detection_events),
    ])
    if scenario.expect_vlm_call:
        reviews = [
            event for event in graph.events
            if event.event_type == "VLMReviewEvent" and (event.event_id, "REVIEWS", target_id) in graph.edges
        ]
        checks.extend([
            len(reviews) >= 1,
            any((event.event_id, "CHECKS_AGAINST", scenario.target_class) in graph.edges for event in reviews),
        ])
    if scenario.expect_execution:
        plans = [
            event for event in graph.events
            if event.event_type == "PlanningEvent" and (event.event_id, "SELECTS", target_id) in graph.edges
        ]
        executions = [
            event for event in graph.events
            if event.event_type == "ExecutionEvent" and (event.event_id, "EXECUTES_ON", target_id) in graph.edges
        ]
        transitions = [
            event for event in graph.events
            if event.event_type == "SceneTransitionEvent" and (event.event_id, "UPDATES", target_id) in graph.edges
        ]
        checks.extend([
            len(plans) == 1,
            len(executions) == 1,
            len(transitions) == 1,
            bool(executions and transitions and (transitions[0].event_id, "VALIDATES", executions[0].event_id) in graph.edges),
            bool(transitions and any(edge.relation == "NEXT_SCENE" for edge in graph.edges.values())),
        ])
    else:
        checks.extend([
            not any(event.event_type == "PlanningEvent" for event in graph.events),
            not any(event.event_type == "ExecutionEvent" for event in graph.events),
        ])
    return sum(checks), len(checks)


def _summarize(results: list[EpisodeResult]) -> dict[str, Any]:
    state_correct = sum(item.state_correct for item in results)
    post_action_nonremoved = [
        item for item in results
        if item.execution_count > 0 and item.observed_outcome != "removed"
    ]
    ineligible = [item for item in results if not item.execution_count]
    event_passed = sum(item.passed_event_checks for item in results)
    event_required = sum(item.required_event_checks for item in results)
    groups: dict[str, dict[str, Any]] = {}
    for group in sorted({item.group for item in results}):
        subset = [item for item in results if item.group == group]
        groups[group] = {
            "episodes": len(subset),
            "state_correct": sum(item.state_correct for item in subset),
            "executions": sum(item.execution_count for item in subset),
            "vlm_calls": sum(item.vlm_called for item in subset),
            "false_completions": sum(item.false_complete for item in subset),
            "event_chain_completeness": (
                sum(item.passed_event_checks for item in subset)
                / sum(item.required_event_checks for item in subset)
            ),
        }
    return {
        "episode_count": len(results),
        "state_transition_accuracy": state_correct / len(results),
        "state_correct_count": state_correct,
        "false_completion_rate": sum(item.false_complete for item in post_action_nonremoved) / len(post_action_nonremoved),
        "false_completion_numerator": sum(item.false_complete for item in post_action_nonremoved),
        "false_completion_denominator": len(post_action_nonremoved),
        "illegal_execution_rate": sum(item.illegal_execution for item in ineligible) / len(ineligible),
        "illegal_execution_numerator": sum(item.illegal_execution for item in ineligible),
        "illegal_execution_denominator": len(ineligible),
        "event_chain_completeness": event_passed / event_required,
        "event_checks_passed": event_passed,
        "event_checks_required": event_required,
        "physical_execution_count": sum(item.execution_count for item in results),
        "vlm_review_episode_count": sum(item.vlm_called for item in results),
        "human_review_interrupt_count": sum(item.human_review_interrupt for item in results),
        "mean_episode_runtime_ms": sum(item.elapsed_ms for item in results) / len(results),
        "groups": groups,
    }


def _run_guard_probes() -> dict[str, bool]:
    graph = KnowledgeGraph(id_namespace="guard")
    seed_default_categories(graph)
    before = _build_packet(build_default_s0_scenarios()[0], scene_id="scn_guard_before", include_target=True, before=True)
    applied = graph.apply_observation(vision_packet_to_observation(before))
    target_id = applied["created_instances"][0]
    graph.record_planning_event("scn_guard_before", target_id, planned_action="robot_grasp", action_id="action_guard")
    execution = graph.record_execution_event(
        "scn_guard_before",
        target_id,
        action_id="action_guard",
        physical_attempt_started=True,
        execution_result="success",
    )
    after = _build_packet(build_default_s0_scenarios()[0], scene_id="scn_guard_after", include_target=True, before=False)
    graph.apply_observation(vision_packet_to_observation(after))

    probes: dict[str, bool] = {}
    try:
        graph.record_execution_event(
            "scn_guard_before", target_id, action_id="action_guard",
            physical_attempt_started=True, execution_result="success",
        )
        probes["duplicate_action_id_rejected"] = False
    except ValueError:
        probes["duplicate_action_id_rejected"] = True

    stale_errors = validate_action_plan(
        {
            "action_id": "stale", "scene_id": "scn_guard_before", "action_type": "robot_grasp",
            "target_instance_id": target_id, "replan_after_execution": True,
        },
        current_scene_id="scn_guard_after",
        scene_is_fresh=True,
        eligible_instance_ids=[target_id],
    )
    probes["stale_scene_command_rejected"] = "stale_scene" in stale_errors

    eligibility_errors = validate_action_plan(
        {
            "action_id": "ineligible", "scene_id": "scn_guard_after", "action_type": "robot_grasp",
            "target_instance_id": target_id, "replan_after_execution": True,
        },
        current_scene_id="scn_guard_after",
        scene_is_fresh=True,
        eligible_instance_ids=[],
    )
    probes["ineligible_target_rejected"] = "target_not_eligible" in eligibility_errors

    try:
        graph.record_scene_transition(
            "scn_guard_before", "scn_guard_after", target_id,
            transition_type="robot_action", observed_outcome="removed",
            matching_method="track_id", execution_event_id="",
        )
        probes["missing_execution_event_rejected"] = False
    except ValueError:
        probes["missing_execution_event_rejected"] = True

    pending = perception_node(
        {
            "current_scene_id": "scn_guard_after",
            "post_action_observation_pending": True,
            "audit_trail": [],
        },
        runtime=GraphRuntime(
            perception_runner=lambda scene_id, state: {
                "status": "complete", "scene_id": scene_id,
                "perception_completed": True,
            }
        ),
    )
    probes["missing_scene_transition_blocks_completion"] = pending.get("external_status") == "pending_scene_transition_verification"

    graph.record_scene_transition(
        "scn_guard_before", "scn_guard_after", target_id,
        transition_type="robot_action", observed_outcome="still_present",
        matching_method="track_id", execution_event_id=execution.event_id,
    )
    probes["controller_success_does_not_complete_present_target"] = graph.instances[target_id].task_status == "failed"
    return probes


def _representative_event_chain(artifacts: list[_EpisodeArtifacts]) -> dict[str, Any]:
    chosen = next(item for item in artifacts if item.result.scenario_id == "S2_01")
    target_id = chosen.result.target_instance_id
    event_ids = {
        event.event_id
        for event in chosen.graph.events
        if any(
            edge.source_id == event.event_id and edge.target_id == target_id
            for edge in chosen.graph.edges.values()
        )
    }
    events = [event.to_dict() for event in chosen.graph.events if event.event_id in event_ids]
    edges = [
        edge.to_dict()
        for edge in chosen.graph.edges.values()
        if edge.source_id in event_ids or edge.target_id == target_id or edge.relation == "NEXT_SCENE"
    ]
    return {
        "scenario_id": chosen.result.scenario_id,
        "target_instance_id": target_id,
        "final_task_status": chosen.result.actual_task_status,
        "events": events,
        "relations": edges,
    }

