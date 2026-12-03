"""把 LangGraph 工具契约映射到 KG，并在提交后刷新 Neo4j/UI 镜像。"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class WasteKgRuntimeAdapter:
    """为候选读取、人工复核和受控事件写入提供统一 KG 后端。"""

    graph: Any
    transient_objects: dict[str, Any]
    neo4j_mirror: Any | None = None
    ui_snapshot_path: str | Path | None = None

    def candidate_loader(self, scene_id: str, instance_ids: list[str], goal: dict[str, Any]) -> list[dict[str, Any]]:
        context = self._planning_context(goal, scene_id=scene_id)
        allowed = set(instance_ids)
        return [item for item in context["candidates"] if item["instance_id"] in allowed and item["scene_id"] == scene_id]

    def review_payload_loader(self, instance_ids: list[str], state: dict[str, Any]) -> list[dict[str, Any]]:
        payload: list[dict[str, Any]] = []
        for instance_id in instance_ids:
            instance = self.graph.instances.get(instance_id)
            if instance is None:
                continue
            payload.append(
                {
                    "instance_id": instance_id,
                    "candidate_class": self.graph.resolve_instance_category(instance_id),
                    "recognition_status": instance.recognition_status,
                    "current_handling_policy": instance.current_handling_policy,
                    "crop_ref": instance.crop_ref,
                    "mask_ref": instance.mask_ref,
                }
            )
        return payload

    def knowledge_query_runner(self, goal: dict[str, Any]) -> dict[str, Any]:
        query = str(goal.get("query", "summary"))
        return {
            "status": "complete",
            "result_ref": f"kg://history/{query}",
            "summary": {
                "scene_count": len(self.graph.scenes),
                "instance_count": len(self.graph.instances),
                "event_count": len(self.graph.events),
            },
        }

    def action_already_executed(self, action_id: str) -> bool:
        return bool(self.graph.has_execution_action(action_id))

    def write_backend(self, request: dict[str, Any]) -> dict[str, Any]:
        write_type = str(request["write_type"])
        payload = dict(request["payload"])
        if write_type == "perception":
            return self._write_perception(payload)
        if write_type == "planning":
            return self._write_planning(payload)
        if write_type == "human_review":
            return self._write_human_review(payload)
        if write_type == "execution":
            return self._write_execution(payload)
        if write_type == "scene_transition":
            return self._write_scene_transition(payload)
        raise ValueError(f"Unsupported KG write_type: {write_type}")

    def _write_perception(self, payload: dict[str, Any]) -> dict[str, Any]:
        observation_ref = str(payload.get("observation_ref", ""))
        if not observation_ref or observation_ref not in self.transient_objects:
            raise ValueError("Perception KG write requires a resolvable observation_ref")
        observation = self.transient_objects.pop(observation_ref)
        applied = self.graph.apply_observation(observation)
        transition_payload = payload.get("scene_transition")
        transition_event = None
        if transition_payload:
            transition = dict(transition_payload)
            if str(transition.get("after_scene_id", applied["scene_id"])) != str(applied["scene_id"]):
                raise ValueError("scene_transition.after_scene_id must match the committed perception scene")
            transition_event = self.graph.record_scene_transition(
                str(transition["before_scene_id"]),
                str(applied["scene_id"]),
                str(transition["target_instance_id"]),
                transition_type=str(transition["transition_type"]),
                observed_outcome=str(transition["observed_outcome"]),
                matching_method=str(transition["matching_method"]),
                change_summary=dict(transition.get("change_summary", {})),
                execution_event_id=str(transition.get("execution_event_id", "")),
            )
        context = self._planning_context({}, scene_id=str(applied["scene_id"]))
        return self._publish_after_commit({
            "status": "committed",
            "kg_summary_ref": f"kg://scene/{applied['scene_id']}",
            "eligible_instance_ids": list(context["eligible_instance_ids"]),
            "review_instance_ids": [item["instance_id"] for item in context["review_required"]],
            "active_instance_ids": [item["instance_id"] for item in context["candidates"]],
            "created_instance_ids": list(applied["created_instances"]),
            "updated_instance_ids": list(applied["updated_instances"]),
            "post_action_verified": transition_event is not None,
            "scene_transition_event_id": transition_event.event_id if transition_event is not None else "",
        })

    def _write_planning(self, payload: dict[str, Any]) -> dict[str, Any]:
        plan = dict(payload["action_plan"])
        event = self.graph.record_planning_event(
            str(plan["scene_id"]),
            str(plan.get("target_instance_id", "")),
            planned_action=str(payload["planned_action"]),
            reason=str(payload.get("reason", "")),
            action_id=str(plan.get("action_id", "")),
        )
        return self._publish_after_commit({"status": "committed", "event_id": event.event_id})

    def _write_human_review(self, payload: dict[str, Any]) -> dict[str, Any]:
        for item in payload.get("review_results", []):
            self.graph.apply_human_review(
                str(item["instance_id"]),
                review_action=str(item["review_action"]),
                reason=str(item.get("reason", "")),
                confirmed_category=item.get("confirmed_category"),
            )
        context = self._planning_context({}, scene_id=str(payload.get("scene_id", "")))
        return self._publish_after_commit({
            "status": "committed",
            "remaining_review_instance_ids": [item["instance_id"] for item in context["review_required"]],
            "eligible_instance_ids": list(context["eligible_instance_ids"]),
            "active_instance_ids": [item["instance_id"] for item in context["candidates"]],
        })

    def _write_execution(self, payload: dict[str, Any]) -> dict[str, Any]:
        result = dict(payload["execution_result"])
        event = self.graph.record_execution_event(
            str(result["scene_id"]),
            str(result["target_instance_id"]),
            action_id=str(result["action_id"]),
            physical_attempt_started=bool(result["physical_attempt_started"]),
            execution_result=str(result["execution_status"]),
            failure_reason=str(result.get("failure_reason", "")),
        )
        return self._publish_after_commit({"status": "committed", "event_id": event.event_id})

    def _write_scene_transition(self, payload: dict[str, Any]) -> dict[str, Any]:
        event = self.graph.record_scene_transition(
            str(payload["before_scene_id"]),
            str(payload["after_scene_id"]),
            str(payload["target_instance_id"]),
            transition_type=str(payload["transition_type"]),
            observed_outcome=str(payload["observed_outcome"]),
            matching_method=str(payload["matching_method"]),
            change_summary=dict(payload.get("change_summary", {})),
            execution_event_id=str(payload.get("execution_event_id", "")),
        )
        return self._publish_after_commit({
            "status": "committed",
            "event_id": event.event_id,
            "observed_outcome": event.attributes["observed_outcome"],
            "task_status": self.graph.instances[str(payload["target_instance_id"])].task_status,
        })

    def _publish_after_commit(self, result: dict[str, Any]) -> dict[str, Any]:
        """内存提交成功后刷新外部镜像；失败状态显式返回而不伪装成功。"""

        published = dict(result)
        if self.neo4j_mirror is not None:
            try:
                counts = self.neo4j_mirror.sync_graph(self.graph)
                published["neo4j_sync"] = {"status": "synced", "counts": dict(counts)}
            except Exception as exc:  # 外部存储故障不能抹去已经提交的内存事实。
                published["neo4j_sync"] = {"status": "failed", "error_type": type(exc).__name__}
        if self.ui_snapshot_path is not None:
            from wastekg.graph.exporters import graph_to_json_snapshot

            output = Path(self.ui_snapshot_path)
            output.parent.mkdir(parents=True, exist_ok=True)
            temporary = output.with_suffix(output.suffix + ".tmp")
            temporary.write_text(json.dumps(graph_to_json_snapshot(self.graph), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temporary.replace(output)
            published["ui_snapshot"] = {"status": "published", "path": str(output)}
        return published

    def _planning_context(self, goal: dict[str, Any], *, scene_id: str = "") -> dict[str, Any]:
        from wastekg.graph.query import build_planning_context

        return build_planning_context(
            self.graph,
            task={
                "target_categories": list(goal.get("target_categories", [])),
                "max_candidates": int(goal.get("max_candidates", 100)),
                "scene_id": scene_id,
            },
        )
