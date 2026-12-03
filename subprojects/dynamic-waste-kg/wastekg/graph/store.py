"""维护文档定义的三层动态知识图谱、关系和追加式事件日志。"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from math import sqrt
from typing import Any, Dict, Iterable, List, Optional, Tuple
from uuid import uuid4
from copy import deepcopy

from wastekg.core.models import (
    CategorySpec,
    DetectedObject,
    DetectedRelation,
    GraphEvent,
    ObjectInstance,
    Observation,
    RelationEdge,
    Scene,
    UnknownCluster,
    UnknownSample,
)
from wastekg.core.schema import EVENT_DEFINITIONS
from wastekg.core.taxonomy import UNKNOWN_CATEGORY, canonicalize_category_name
from wastekg.graph.constraints import validate_edge, validate_event_bundle, integrity_errors


ALLOWED_RELATIONS = {
    "CONTAINS",
    "CANDIDATE_OF",
    "CONFIRMED_AS",
    "NEAR",
    "RECORDED_AS",
    "MEMBER_OF",
    "IN_SCENE",
    "DETECTED",
    "PROPOSED",
    "REVIEWS",
    "CHECKS_AGAINST",
    "CONFIRMS",
    "UPDATES",
    "SELECTS",
    "EXECUTES_ON",
    "CREATES",
    "FROM_SCENE",
    "TO_SCENE",
    "NEXT_SCENE",
    "VALIDATES",
}


class KnowledgeGraph:
    """三层 KG：长期类别、短期场景记忆、追加式事件节点。"""

    def __init__(
        self,
        *,
        match_distance_threshold: float = 0.25,
        stale_after_seconds: int = 30,
        id_namespace: str = "",
    ) -> None:
        self.match_distance_threshold = match_distance_threshold
        self.stale_after_seconds = stale_after_seconds
        self.id_namespace = id_namespace.removeprefix("scn_").strip("_")
        self.categories: Dict[str, CategorySpec] = {}
        self.scenes: Dict[str, Scene] = {}
        self.instances: Dict[str, ObjectInstance] = {}
        self.unknown_samples: Dict[str, UnknownSample] = {}
        self.unknown_clusters: Dict[str, UnknownCluster] = {}
        self.edges: Dict[Tuple[str, str, str], RelationEdge] = {}
        self.events: List[GraphEvent] = []
        # Only explicit cross-frame tracker identifiers may enter this map.
        # ``DetectedObject.temp_id`` is frame-local and can repeat (for example
        # every YOLO image starts again at ``det_001``), so using it here would
        # silently merge unrelated objects from different scenes.
        self._track_map: Dict[str, str] = {}
        self._class_counters: Dict[str, int] = defaultdict(int)
        self._instance_counter = 0
        self._unknown_counter = 0
        self._executed_action_ids: set[str] = set()

    def register_category(self, category: CategorySpec) -> None:
        """注册长期 WasteCategory；初始种子不产生事件。"""

        self.categories[category.name] = category

    def generate_instance_id(self, candidate_class: str) -> str:
        candidate_class = canonicalize_category_name(candidate_class)
        prefix = candidate_class if candidate_class != UNKNOWN_CATEGORY else "unknown"
        self._class_counters[prefix] += 1
        if self.id_namespace:
            self._instance_counter += 1
            return f"ins_{self.id_namespace}_{self._instance_counter:02d}"
        return f"{prefix}_{self._class_counters[prefix]:02d}"

    def upsert_instance(self, instance: ObjectInstance, *, source: str = "system") -> ObjectInstance:
        """合并实例状态，不产生文档之外的通用 create/update 事件。"""

        before = self.instances.get(instance.instance_id)
        if before is None:
            instance.touch(scene_id=instance.last_seen_scene)
            self.instances[instance.instance_id] = instance
            return instance

        merged = replace(
            before,
            # ObjectInstance describes the latest observable state. Historical
            # confidences remain available in append-only DetectionEvent nodes.
            yolo_confidence=instance.yolo_confidence,
            recognition_status=instance.recognition_status or before.recognition_status,
            bbox_2d=instance.bbox_2d if instance.bbox_2d is not None else before.bbox_2d,
            mask_ref=instance.mask_ref or before.mask_ref,
            crop_ref=instance.crop_ref or before.crop_ref,
            center_xyz_camera=instance.center_xyz_camera,
            depth_valid_ratio=instance.depth_valid_ratio if instance.depth_valid_ratio > 0 else before.depth_valid_ratio,
            observed_extent_3d=instance.observed_extent_3d if any(instance.observed_extent_3d) else before.observed_extent_3d,
            occlusion_state=instance.occlusion_state if instance.occlusion_state != "unknown" else before.occlusion_state,
            vlm_consistency=instance.vlm_consistency,
            current_handling_policy=instance.current_handling_policy or before.current_handling_policy,
            task_status=instance.task_status or before.task_status,
            attempt_count=max(before.attempt_count, instance.attempt_count),
            class_name=instance.class_name or before.class_name,
            last_seen_scene=instance.last_seen_scene or before.last_seen_scene,
        )
        merged.touch(scene_id=instance.last_seen_scene or before.last_seen_scene)
        self.instances[instance.instance_id] = merged
        return merged

    def add_relation(self, edge: RelationEdge, *, source: str = "system") -> RelationEdge:
        """写入无属性关系；关系类型必须来自权威文档。"""

        relation = edge.relation.upper()
        if relation not in ALLOWED_RELATIONS:
            raise ValueError(f"Unsupported KG relation: {edge.relation}")
        normalized = RelationEdge(edge.source_id, relation, edge.target_id)
        validate_edge(self, normalized)
        if any(e.event_id == normalized.source_id for e in self.events) and normalized.key() not in self.edges:
            raise ValueError("Committed event evidence cannot be extended through add_relation")
        self.edges[normalized.key()] = normalized
        return normalized

    def validate_integrity(self) -> List[str]:
        """Audit public-writer invariants; direct mutation of dicts is unsupported."""
        return integrity_errors(self)

    def _state_evidence(self, instance_id: str) -> Dict[str, Any]:
        obj = self.instances.get(instance_id)
        if obj is None:
            return {}
        return {
            "class_name": obj.class_name,
            "recognition_status": obj.recognition_status,
            "task_status": obj.task_status,
            "confirmed_category": next((e.target_id for e in self.edges.values()
                if e.source_id == instance_id and e.relation == "CONFIRMED_AS"), None),
            "scene_id": obj.last_seen_scene,
        }

    def _clear_current_class_edges(self, instance_id: str, *, candidate: bool = False) -> None:
        relations = {"CONFIRMED_AS", "CANDIDATE_OF"} if candidate else {"CONFIRMED_AS"}
        self.edges = {k:e for k,e in self.edges.items()
                      if not (e.source_id == instance_id and e.relation in relations)}

    def apply_observation(self, observation: Observation) -> Dict[str, Any]:
        """创建 Scene、ObjectInstance、检测/复核/深度事件及文档定义关系。"""

        scene_id = str(observation.metadata.get("scene_id") or observation.frame_id)
        scene = Scene(
            scene_id=scene_id,
            captured_at=observation.timestamp,
            rgb_ref=str(observation.metadata.get("rgb_ref", "")),
            depth_ref=str(observation.metadata.get("depth_ref", "")),
        )
        self.scenes[scene_id] = scene

        resolved_ids: Dict[str, str] = {}
        created: List[str] = []
        updated: List[str] = []
        for detected in observation.objects:
            candidate_class = self._candidate_class(detected)
            instance, created_flag = self._resolve_detection(detected, candidate_class, scene_id)
            state_before = self._state_evidence(instance.instance_id)
            resolved_ids[detected.temp_id] = instance.instance_id
            (created if created_flag else updated).append(instance.instance_id)
            stable_track_id = self._stable_track_id(detected)
            if stable_track_id is not None:
                self._track_map[stable_track_id] = instance.instance_id
            self.upsert_instance(instance, source=observation.source)
            # Current links are replaceable. Historical hypotheses live on
            # DetectionEvent.PROPOSED / VLMReviewEvent.CHECKS_AGAINST.
            self._clear_current_class_edges(instance.instance_id, candidate=True)

            self.add_relation(RelationEdge(scene_id, "CONTAINS", instance.instance_id))
            if candidate_class in self.categories:
                self.add_relation(RelationEdge(instance.instance_id, "CANDIDATE_OF", candidate_class))
            detection_event = GraphEvent(
                event_type="DetectionEvent",
                attributes={
                    # DetectionEvent is an observation event, so these values
                    # must come from this frame rather than a historical max.
                    "yolo_confidence": float(detected.yolo_confidence or detected.confidence),
                    "bbox_2d": (
                        list(detected.bbox_2d or self._bbox_from_metadata(detected.metadata))
                        if (detected.bbox_2d or self._bbox_from_metadata(detected.metadata)) is not None
                        else None
                    ),
                    "mask_ref": detected.mask_ref or str(detected.metadata.get("mask_ref", "")),
                    "crop_ref": detected.crop_ref or str(detected.metadata.get("crop_ref", "")),
                    "state_before": state_before,
                    "recognition_status_after": instance.recognition_status,
                },
            )
            self._append_event(
                detection_event,
                [
                    ("IN_SCENE", scene_id),
                    ("DETECTED", instance.instance_id),
                    *(([("PROPOSED", candidate_class)]) if candidate_class in self.categories else []),
                ],
            )

            verification_protocol = str(detected.metadata.get("verification_protocol", ""))
            if verification_protocol == "pure_qwen_top1_v3" and bool(detected.metadata.get("actual_vlm_called")):
                agreement = str(detected.metadata.get("vlm_consistency_status", "invalid"))
                if agreement not in {"agree", "disagree", "unknown", "invalid"}:
                    agreement = "invalid"
                vlm_event = GraphEvent(
                    event_type="VLMReviewEvent",
                    attributes={
                        "protocol_version": verification_protocol,
                        "model_name": str(detected.metadata.get("vlm_model_name", "")),
                        "prompt_version": str(detected.metadata.get("prompt_version", "")),
                        "response_valid": bool(detected.metadata.get("vlm_response_valid")),
                        "top_1_class": str(detected.metadata.get("vlm_top_1_class", "")),
                        "top_2_class": str(detected.metadata.get("vlm_top_2_class", "")),
                        "evidence_for_top_1": list(detected.metadata.get("vlm_evidence_for_top_1", [])),
                        "evidence_against_top_1": list(detected.metadata.get("vlm_evidence_against_top_1", [])),
                        "agreement": agreement,
                        "reason": str(detected.metadata.get("verification_reason", "")),
                        "latency_ms": detected.metadata.get("vlm_latency_ms"),
                        "input_tokens": detected.metadata.get("vlm_input_tokens"),
                        "output_tokens": detected.metadata.get("vlm_output_tokens"),
                        "thresholds": dict(detected.metadata.get("thresholds", {})),
                        "detection_event_id": detection_event.event_id,
                        "state_before": state_before,
                    },
                )
                self._append_event(
                    vlm_event,
                    [
                        ("REVIEWS", instance.instance_id),
                        ("IN_SCENE", scene_id),
                        *(([("CHECKS_AGAINST", candidate_class)]) if candidate_class in self.categories else []),
                    ],
                )
            else:
                # 兼容旧属性融合实验；当前纯 Qwen 主线不会进入该分支。
                review_decision = str(detected.metadata.get("review_decision", "not_checked")).lower()
                if review_decision == "review_required" and detected.metadata.get("vlm_response_valid") and detected.metadata.get("visual_attributes"):
                    review_decision = "insufficient"
            if verification_protocol != "pure_qwen_top1_v3" and review_decision in {"support", "conflict", "insufficient"}:
                vlm_event = GraphEvent(
                    event_type="VLMReviewEvent",
                    attributes={
                        "image_quality": str(detected.metadata.get("image_quality", "limited")),
                        "visual_attributes": dict(detected.metadata.get("visual_attributes", {})),
                        "consistency": review_decision,
                        "reason": str(detected.metadata.get("review_reason", "")),
                        "visual_consistency_score": float(detected.metadata.get("visual_consistency_score", 0.0)),
                        "fusion_score": float(detected.metadata.get("fusion_score", 0.0)),
                    },
                )
                self._append_event(
                    vlm_event,
                    [
                        ("REVIEWS", instance.instance_id),
                        *(([("CHECKS_AGAINST", candidate_class)]) if candidate_class in self.categories else []),
                    ],
                )

            if instance.recognition_status == "accepted" and candidate_class in self.categories:
                self.add_relation(RelationEdge(instance.instance_id, "CONFIRMED_AS", candidate_class))
            if instance.recognition_status == "unknown":
                self._ensure_unknown_sample(instance, detected)

            if self._has_depth_update(detected):
                depth_event = GraphEvent(
                    event_type="DepthUpdateEvent",
                    attributes={
                        "center_xyz_camera": list(instance.center_xyz_camera),
                        "depth_valid_ratio": instance.depth_valid_ratio,
                        "observed_extent_3d": list(instance.observed_extent_3d),
                        "occlusion_state": instance.occlusion_state,
                    },
                )
                self._append_event(depth_event, [("IN_SCENE", scene_id), ("UPDATES", instance.instance_id)])

        relation_hints = list(observation.relations)
        relation_hints.extend(self._infer_near_relations(observation.objects))
        for relation in relation_hints:
            if relation.relation.lower() != "near":
                continue
            source_id = resolved_ids.get(relation.source_temp_id)
            target_id = resolved_ids.get(relation.target_temp_id)
            if source_id and target_id and source_id != target_id:
                self.add_relation(RelationEdge(source_id, "NEAR", target_id))

        return {
            "frame_id": observation.frame_id,
            "scene_id": scene_id,
            "created_instances": created,
            "updated_instances": updated,
            "resolved_ids": resolved_ids,
            "relation_count": len([edge for edge in self.edges.values() if edge.relation == "NEAR"]),
        }

    def apply_vlm_review(
        self, instance_id: str, detection_event_id: str, detected: DetectedObject,
    ) -> GraphEvent:
        """Apply a completed V3 call to its latest detection, without a new Scene.

        ``detected`` is produced by the existing selective-Qwen adapter. Binding
        to the detection event prevents a delayed response confirming a newer
        observation. No category or geometry is copied from the VLM response.
        """
        obj = self.instances[instance_id]
        observations = [e for e in self.events if e.event_type == "DetectionEvent"
                        and (e.event_id, "DETECTED", instance_id) in self.edges]
        if not observations or observations[-1].event_id != detection_event_id:
            raise ValueError("VLM response refers to a stale or unrelated detection")
        if any(e.event_type == "VLMReviewEvent" and e.attributes.get("detection_event_id") == detection_event_id for e in self.events):
            raise ValueError("Detection already has a recorded VLM response")
        md = detected.metadata
        if md.get("verification_protocol") != "pure_qwen_top1_v3" or not md.get("actual_vlm_called"):
            raise ValueError("Completed V3 call audit required")
        candidate = self._candidate_class(detected)
        if candidate != obj.class_name or (detection_event_id, "PROPOSED", candidate) not in self.edges:
            raise ValueError("Review hypothesis differs from its detection")
        conf = float(detected.yolo_confidence or detected.confidence)
        thresholds = dict(md.get("thresholds", {}))
        if abs(conf - obj.yolo_confidence) > 1e-9 or not (
            float(thresholds.get("tr", 2)) <= conf < float(thresholds.get("ta", -1))
        ):
            raise ValueError("Review confidence/thresholds do not match the current candidate")
        valid = bool(md.get("vlm_response_valid"))
        top1 = str(md.get("vlm_top_1_class", ""))
        agreement = "invalid" if not valid else ("unknown" if top1 == "unknown" else ("agree" if top1 == candidate else "disagree"))
        status = "accepted" if agreement == "agree" else "review_required"
        attrs = {
            "protocol_version": "pure_qwen_top1_v3", "model_name": str(md.get("vlm_model_name", "")),
            "prompt_version": str(md.get("prompt_version", "")), "response_valid": valid,
            "top_1_class": top1, "top_2_class": str(md.get("vlm_top_2_class", "")),
            "evidence_for_top_1": list(md.get("vlm_evidence_for_top_1", [])),
            "evidence_against_top_1": list(md.get("vlm_evidence_against_top_1", [])),
            "agreement": agreement, "reason": str(md.get("verification_reason", "")),
            "latency_ms": md.get("vlm_latency_ms"), "input_tokens": md.get("vlm_input_tokens"),
            "output_tokens": md.get("vlm_output_tokens"), "thresholds": thresholds,
            "detection_event_id": detection_event_id, "state_before": self._state_evidence(instance_id),
        }
        event = GraphEvent("VLMReviewEvent", attributes=attrs)
        links = [("REVIEWS", instance_id), ("CHECKS_AGAINST", candidate), ("IN_SCENE", obj.last_seen_scene)]
        validate_event_bundle(self, event, [RelationEdge(event.event_id,r,t) for r,t in links])
        self._clear_current_class_edges(instance_id)
        obj.recognition_status = status
        obj.vlm_consistency = agreement
        obj.current_handling_policy = self._handling_policy(candidate, status)
        if status == "accepted":
            self.add_relation(RelationEdge(instance_id, "CONFIRMED_AS", candidate))
        event.attributes["state_after"] = self._state_evidence(instance_id)
        self._append_event(event, links)
        return event

    def instance_evidence(self, instance_id: str) -> List[Dict[str, Any]]:
        """Ordered evidence records, not reconstructed full historical snapshots."""
        records = []
        for event in self.events:
            links = [e for e in self.edges.values() if e.source_id == event.event_id]
            if any(e.target_id == instance_id for e in links):
                records.append({**event.to_dict(), "links": [e.to_dict() for e in links]})
        return deepcopy(records)

    def apply_human_review(
        self,
        target_id: str,
        *,
        review_action: str,
        reason: str = "",
        confirmed_category: Optional[str] = None,
    ) -> Dict[str, Any]:
        """应用文档列出的五种人工审核操作。"""

        allowed = set(EVENT_DEFINITIONS["HumanReviewEvent"]["attribute_enums"]["review_action"])
        if review_action not in allowed:
            raise ValueError(f"Unsupported review_action: {review_action}")
        event = GraphEvent("HumanReviewEvent", attributes={"review_action": review_action, "reason": reason})
        relations = [("REVIEWS", target_id)]
        instance = self.instances.get(target_id)
        sample = self.unknown_samples.get(target_id)
        cluster = self.unknown_clusters.get(target_id)
        if instance is None and sample is None and cluster is None:
            raise KeyError(f"Unknown human review target: {target_id}")
        if instance is not None:
            event.attributes["state_before"] = self._state_evidence(target_id)
            if review_action == "confirm_existing":
                if not confirmed_category:
                    raise ValueError("confirm_existing requires confirmed_category")
                category = canonicalize_category_name(confirmed_category)
                if category not in self.categories:
                    raise ValueError(f"Unknown confirmed_category: {category}")
                instance.class_name = category
                instance.recognition_status = "accepted"
                instance.current_handling_policy = self.categories[category].default_handling_policy
                self._clear_current_class_edges(instance.instance_id)
                self.add_relation(RelationEdge(instance.instance_id, "CONFIRMED_AS", category))
                relations.append(("CONFIRMS", category))
            elif review_action == "mark_unknown":
                self._clear_current_class_edges(instance.instance_id)
                instance.recognition_status = "unknown"
                instance.current_handling_policy = "robot_forbidden"
                self._ensure_unknown_sample(instance, None)
            elif review_action == "approve_robot":
                instance.current_handling_policy = "auto_allowed"
            elif review_action == "forbid_robot":
                instance.current_handling_policy = "robot_forbidden"
            elif review_action == "discard_detection":
                pass
        elif review_action == "confirm_existing":
            if not confirmed_category:
                raise ValueError("confirm_existing requires confirmed_category")
            category = canonicalize_category_name(confirmed_category)
            if category not in self.categories:
                raise ValueError(f"Unknown confirmed_category: {category}")
            relations.append(("CONFIRMS", category))
            if sample is not None:
                sample.review_status = "confirmed_existing"
                sample.human_label = category
            elif cluster is not None:
                cluster.review_status = "confirmed_existing"
                cluster.candidate_category_name = category
        else:
            raise ValueError(f"{review_action} requires an ObjectInstance target")
        if instance is not None:
            event.attributes["state_after"] = self._state_evidence(target_id)
        self._append_event(event, relations)
        if instance is not None and review_action == "discard_detection":
            self._remove_instance_from_current_state(target_id, keep_event_id=event.event_id)
        return {"event_id": event.event_id, "target_id": target_id, "review_action": review_action}

    def record_planning_event(
        self,
        scene_id: str,
        instance_id: str,
        *,
        planned_action: str,
        reason: str = "",
        action_id: str = "",
    ) -> GraphEvent:
        allowed = set(EVENT_DEFINITIONS["PlanningEvent"]["attribute_enums"]["planned_action"])
        if planned_action not in allowed:
            raise ValueError(f"Unsupported planned_action: {planned_action}")
        if scene_id not in self.scenes:
            raise KeyError(f"Unknown planning scene: {scene_id}")
        if action_id and any(e.event_id == action_id for e in self.events):
            raise ValueError(f"Duplicate planning event: {action_id}")
        if instance_id and instance_id not in self.instances:
            raise KeyError(f"Unknown planning target: {instance_id}")
        if instance_id and self.instances[instance_id].last_seen_scene != scene_id:
            raise ValueError("Planning requires the target's current scene")
        if planned_action == "robot_grasp":
            obj = self.instances.get(instance_id)
            if obj is None or obj.recognition_status != "accepted" or obj.current_handling_policy != "auto_allowed":
                raise ValueError("robot_grasp requires an accepted and permitted target")
        event_kwargs = {"event_id": action_id} if action_id else {}
        event = GraphEvent("PlanningEvent", attributes={"planned_action": planned_action, "reason": reason}, **event_kwargs)
        relations = [("IN_SCENE", scene_id)]
        if instance_id:
            if instance_id not in self.instances:
                raise KeyError(f"Unknown planning target: {instance_id}")
            relations.append(("SELECTS", instance_id))
            self.instances[instance_id].task_status = "processing"
        self._append_event(event, relations)
        return event

    def record_execution_event(
        self,
        scene_id: str,
        instance_id: str,
        *,
        action_id: str,
        physical_attempt_started: bool,
        execution_result: str,
        failure_reason: str = "",
    ) -> GraphEvent:
        if not action_id:
            raise ValueError("ExecutionEvent requires action_id")
        if action_id in self._executed_action_ids:
            raise ValueError(f"Duplicate physical action_id: {action_id}")
        if not physical_attempt_started:
            raise ValueError("ExecutionEvent is only valid after a physical attempt starts")
        if execution_result not in EVENT_DEFINITIONS["ExecutionEvent"]["attribute_enums"]["execution_result"]:
            raise ValueError("execution_result must be success or failure")
        if scene_id not in self.scenes:
            raise KeyError(f"Unknown execution scene: {scene_id}")
        instance = self.instances[instance_id]
        instance.attempt_count += 1
        # 控制器报告成功只证明动作命令执行完毕；目标是否真的移除，必须由
        # 后续 SceneTransitionEvent 的图像证据确认。
        instance.task_status = "processing" if execution_result == "success" else "failed"
        event = GraphEvent(
            "ExecutionEvent",
            attributes={
                "action_id": action_id,
                "physical_attempt_started": True,
                "execution_result": execution_result,
                "failure_reason": failure_reason if execution_result == "failure" else "",
            },
        )
        self._append_event(event, [("EXECUTES_ON", instance_id), ("IN_SCENE", scene_id)])
        self._executed_action_ids.add(action_id)
        return event

    def record_scene_transition(
        self,
        before_scene_id: str,
        after_scene_id: str,
        instance_id: str,
        *,
        transition_type: str,
        observed_outcome: str,
        matching_method: str,
        change_summary: Optional[Dict[str, Any]] = None,
        execution_event_id: str = "",
    ) -> GraphEvent:
        """记录动作前后视觉变化，并把控制器结果与观测结果分开保存。"""

        if before_scene_id == after_scene_id:
            raise ValueError("SceneTransitionEvent requires two different scenes")
        for scene_id in (before_scene_id, after_scene_id):
            if scene_id not in self.scenes:
                raise KeyError(f"Unknown scene: {scene_id}")
        if instance_id not in self.instances:
            raise KeyError(f"Unknown transition target: {instance_id}")
        # Reject a branch/cycle before changing state or appending evidence.
        validate_edge(self, RelationEdge(before_scene_id, "NEXT_SCENE", after_scene_id))

        definition = EVENT_DEFINITIONS["SceneTransitionEvent"]
        for field_name, value in {
            "transition_type": transition_type,
            "observed_outcome": observed_outcome,
            "matching_method": matching_method,
        }.items():
            if value not in definition["attribute_enums"][field_name]:
                raise ValueError(f"Unsupported {field_name}: {value}")

        if transition_type == "robot_action":
            if not execution_event_id:
                raise ValueError("robot_action transition requires execution_event_id")
            execution_event = next(
                (
                    event for event in self.events
                    if event.event_id == execution_event_id and event.event_type == "ExecutionEvent"
                ),
                None,
            )
            if execution_event is None:
                raise KeyError(f"Unknown ExecutionEvent: {execution_event_id}")
            if (execution_event_id, "EXECUTES_ON", instance_id) not in self.edges:
                raise ValueError("ExecutionEvent target does not match the scene-transition target")
            if (execution_event_id, "IN_SCENE", before_scene_id) not in self.edges:
                raise ValueError("ExecutionEvent scene does not match before_scene_id")
        elif execution_event_id:
            raise ValueError("Only robot_action transition may validate an ExecutionEvent")

        instance = self.instances[instance_id]
        if observed_outcome == "removed":
            instance.task_status = "completed"
        elif observed_outcome == "still_present" and transition_type == "robot_action":
            instance.task_status = "failed"
        elif observed_outcome == "still_present":
            instance.task_status = "pending"
        else:
            instance.task_status = "processing"

        event = GraphEvent(
            "SceneTransitionEvent",
            attributes={
                "transition_type": transition_type,
                "observed_outcome": observed_outcome,
                "matching_method": matching_method,
                "change_summary": dict(change_summary or {}),
            },
        )
        relations = [
            ("FROM_SCENE", before_scene_id),
            ("TO_SCENE", after_scene_id),
            ("UPDATES", instance_id),
        ]
        if execution_event_id:
            relations.append(("VALIDATES", execution_event_id))
        self._append_event(event, relations)
        self.add_relation(RelationEdge(before_scene_id, "NEXT_SCENE", after_scene_id))
        return event

    def record_knowledge_evolution(
        self,
        target_id: str,
        *,
        evolution_action: str,
        reason: str,
        creates_category: Optional[CategorySpec] = None,
    ) -> GraphEvent:
        allowed = set(EVENT_DEFINITIONS["KnowledgeEvolutionEvent"]["attribute_enums"]["evolution_action"])
        if evolution_action not in allowed:
            raise ValueError(f"Unsupported evolution_action: {evolution_action}")
        event = GraphEvent("KnowledgeEvolutionEvent", attributes={"evolution_action": evolution_action, "reason": reason})
        relations = [("UPDATES", target_id)]
        if creates_category is not None:
            if evolution_action != "promote_new_category":
                raise ValueError("WasteCategory creation requires promote_new_category")
            self.register_category(creates_category)
            relations.append(("CREATES", creates_category.name))
        self._append_event(event, relations)
        return event

    def create_unknown_cluster(
        self,
        cluster: UnknownCluster,
        *,
        member_sample_ids: Iterable[str] = (),
    ) -> UnknownCluster:
        members = [sample_id for sample_id in member_sample_ids if sample_id in self.unknown_samples]
        cluster.member_count = len(members)
        self.unknown_clusters[cluster.cluster_id] = cluster
        for sample_id in members:
            self.add_relation(RelationEdge(sample_id, "MEMBER_OF", cluster.cluster_id))
        return cluster

    def mark_processed(self, instance_id: str, *, action: str, source: str = "executor") -> None:
        """兼容入口：只记录控制器执行完成，不直接证明目标已移除。"""

        instance = self.instances[instance_id]
        scene_id = instance.last_seen_scene or next(reversed(self.scenes), "scene_unknown")
        self.record_execution_event(
            scene_id,
            instance_id,
            action_id=f"legacy_action_{uuid4().hex[:10]}",
            physical_attempt_started=True,
            execution_result="success",
        )

    def list_active_instances(self) -> List[ObjectInstance]:
        return [instance for instance in self.instances.values() if instance.last_seen_scene and instance.task_status != "completed"]

    def has_execution_action(self, action_id: str) -> bool:
        """查询动作是否已有真实 ExecutionEvent，用于执行前幂等门控。"""

        return action_id in self._executed_action_ids or any(
            event.event_type == "ExecutionEvent" and event.attributes.get("action_id") == action_id
            for event in self.events
        )

    def resolve_instance_category(self, instance_id: str) -> str:
        """优先读取 CONFIRMED_AS，其次读取 CANDIDATE_OF。"""

        confirmed = [edge.target_id for edge in self.edges.values() if edge.source_id == instance_id and edge.relation == "CONFIRMED_AS"]
        if confirmed and self.instances[instance_id].recognition_status == "accepted":
            if len(confirmed) != 1:
                raise ValueError("Ambiguous current confirmation")
            return confirmed[-1]
        candidates = [edge.target_id for edge in self.edges.values() if edge.source_id == instance_id and edge.relation == "CANDIDATE_OF"]
        if candidates:
            return candidates[-1]
        instance = self.instances.get(instance_id)
        return instance.class_name if instance is not None else UNKNOWN_CATEGORY

    def to_dict(self) -> Dict[str, Any]:
        return {
            "categories": {name: spec.to_dict() for name, spec in self.categories.items()},
            "scenes": {scene_id: scene.to_dict() for scene_id, scene in self.scenes.items()},
            "instances": {instance_id: instance.to_dict() for instance_id, instance in self.instances.items()},
            "unknown_samples": {sample_id: sample.to_dict() for sample_id, sample in self.unknown_samples.items()},
            "unknown_clusters": {cluster_id: cluster.to_dict() for cluster_id, cluster in self.unknown_clusters.items()},
            "edges": [edge.to_dict() for edge in self.edges.values()],
            "events": [event.to_dict() for event in self.events],
        }

    def _resolve_detection(
        self,
        detected: DetectedObject,
        candidate_class: str,
        scene_id: str,
    ) -> Tuple[ObjectInstance, bool]:
        recognition_status = self._recognition_status(detected)
        vlm_consistency = self._vlm_consistency(detected)
        handling_policy = self._handling_policy(candidate_class, recognition_status)
        stable_track_id = self._stable_track_id(detected)
        if stable_track_id is not None and stable_track_id in self._track_map and self._track_map[stable_track_id] in self.instances:
            existing = self.instances[self._track_map[stable_track_id]]
            return self._merge_detection(existing, detected, candidate_class, recognition_status, vlm_consistency, handling_policy, scene_id), False
        candidate_id = self._match_existing(detected, candidate_class) if self._has_spatial_identity(detected) else None
        if candidate_id is not None:
            return self._merge_detection(self.instances[candidate_id], detected, candidate_class, recognition_status, vlm_consistency, handling_policy, scene_id), False
        instance = ObjectInstance(
            instance_id=self.generate_instance_id(candidate_class if recognition_status != "unknown" else UNKNOWN_CATEGORY),
            yolo_confidence=float(detected.yolo_confidence or detected.confidence),
            recognition_status=recognition_status,
            bbox_2d=detected.bbox_2d or self._bbox_from_metadata(detected.metadata),
            mask_ref=detected.mask_ref or str(detected.metadata.get("mask_ref", "")),
            crop_ref=detected.crop_ref or str(detected.metadata.get("crop_ref", "")),
            center_xyz_camera=detected.center_xyz,
            depth_valid_ratio=float(detected.depth_valid_ratio or detected.metadata.get("depth_valid_ratio", 0.0) or 0.0),
            observed_extent_3d=detected.observed_extent_3d,
            occlusion_state=self._normalize_occlusion(detected.occlusion_state),
            vlm_consistency=vlm_consistency,
            current_handling_policy=handling_policy,
            task_status="pending",
            attempt_count=0,
            class_name=candidate_class,
            last_seen_scene=scene_id,
        )
        return instance, True

    def _merge_detection(
        self,
        existing: ObjectInstance,
        detected: DetectedObject,
        candidate_class: str,
        recognition_status: str,
        vlm_consistency: str,
        handling_policy: str,
        scene_id: str,
    ) -> ObjectInstance:
        return replace(
            existing,
            yolo_confidence=float(detected.yolo_confidence or detected.confidence),
            recognition_status=recognition_status,
            bbox_2d=detected.bbox_2d or self._bbox_from_metadata(detected.metadata) or existing.bbox_2d,
            mask_ref=detected.mask_ref or str(detected.metadata.get("mask_ref", "")) or existing.mask_ref,
            crop_ref=detected.crop_ref or str(detected.metadata.get("crop_ref", "")) or existing.crop_ref,
            center_xyz_camera=self._blend_vector(existing.center_xyz_camera, detected.center_xyz),
            depth_valid_ratio=float(detected.depth_valid_ratio or detected.metadata.get("depth_valid_ratio", 0.0) or existing.depth_valid_ratio),
            observed_extent_3d=detected.observed_extent_3d if any(detected.observed_extent_3d) else existing.observed_extent_3d,
            occlusion_state=self._normalize_occlusion(detected.occlusion_state) if detected.occlusion_state != "unknown" else existing.occlusion_state,
            vlm_consistency=vlm_consistency,
            current_handling_policy=handling_policy,
            task_status="pending" if existing.task_status != "completed" else existing.task_status,
            class_name=candidate_class,
            last_seen_scene=scene_id,
        )

    def _candidate_class(self, detected: DetectedObject) -> str:
        original = detected.metadata.get("original_yolo_class_name") or detected.metadata.get("candidate_class") or detected.class_name
        return canonicalize_category_name(str(original))

    @staticmethod
    def _stable_track_id(detected: DetectedObject) -> Optional[str]:
        """Return an explicit cross-frame identity, never a frame-local ID.

        Upstream trackers may provide ``stable_track_id`` (preferred) or the
        compatibility key ``track_id``. An empty value means that identity is
        unresolved and the graph may only use valid 3-D spatial matching.
        """

        raw = detected.stable_track_id or detected.metadata.get("stable_track_id") or detected.metadata.get("track_id")
        if raw is None:
            return None
        normalized = str(raw).strip()
        return normalized or None

    def _recognition_status(self, detected: DetectedObject) -> str:
        explicit = str(detected.metadata.get("recognition_status", "")).lower()
        if explicit in {"accepted", "review_required", "unknown"}:
            return explicit
        decision = str(detected.metadata.get("review_decision", "")).lower()
        if detected.class_name == UNKNOWN_CATEGORY or decision in {"unknown", "conflict"}:
            return "unknown"
        if bool(detected.metadata.get("need_human_review")) or decision in {"insufficient", "review_error", "uncertain"}:
            return "review_required"
        return "accepted"

    def _vlm_consistency(self, detected: DetectedObject) -> str:
        raw = str(detected.metadata.get("vlm_consistency_status") or detected.metadata.get("review_decision") or "not_checked").lower()
        allowed = {"agree", "disagree", "unknown", "invalid", "support", "conflict"}
        return raw if raw in allowed else "not_checked"

    def _handling_policy(self, candidate_class: str, recognition_status: str) -> str:
        if recognition_status == "unknown":
            return "robot_forbidden"
        if recognition_status == "review_required":
            return "human_review_required"
        spec = self.categories.get(candidate_class)
        return spec.default_handling_policy if spec is not None else "human_review_required"

    def _ensure_unknown_sample(self, instance: ObjectInstance, detected: Optional[DetectedObject]) -> UnknownSample:
        existing = [edge.target_id for edge in self.edges.values() if edge.source_id == instance.instance_id and edge.relation == "RECORDED_AS"]
        if existing:
            return self.unknown_samples[existing[-1]]
        self._unknown_counter += 1
        sample_id = (
            f"unk_{self.id_namespace}_{self._unknown_counter:02d}"
            if self.id_namespace
            else f"unknown_sample_{self._unknown_counter:03d}"
        )
        sample = UnknownSample(
            sample_id=sample_id,
            crop_ref=instance.crop_ref,
            mask_ref=instance.mask_ref,
            yolo_topk=dict((detected.metadata.get("yolo_topk") if detected else {}) or {instance.class_name: instance.yolo_confidence}),
            vlm_attributes=dict((detected.metadata.get("visual_attributes") if detected else {}) or {}),
        )
        self.unknown_samples[sample.sample_id] = sample
        self.add_relation(RelationEdge(instance.instance_id, "RECORDED_AS", sample.sample_id))
        return sample

    def _append_event(self, event: GraphEvent, relations: Iterable[Tuple[str, str]]) -> None:
        edges = [RelationEdge(event.event_id, relation, target_id) for relation, target_id in relations]
        validate_event_bundle(self, event, edges)
        self.events.append(deepcopy(event))
        self.edges.update({edge.key(): edge for edge in edges})

    def _remove_instance_from_current_state(self, instance_id: str, *, keep_event_id: str) -> None:
        """移除误检的当前状态关系，但保留事件到该节点的审计证据。"""

        instance = self.instances[instance_id]
        instance.last_seen_scene = ""
        self._track_map = {key: value for key, value in self._track_map.items() if value != instance_id}
        retained: Dict[Tuple[str, str, str], RelationEdge] = {}
        for edge in self.edges.values():
            is_event_evidence = edge.target_id == instance_id and (
                edge.source_id == keep_event_id or any(event.event_id == edge.source_id for event in self.events)
            )
            if instance_id not in {edge.source_id, edge.target_id} or is_event_evidence:
                retained[edge.key()] = edge
        self.edges = retained

    def _match_existing(self, detected: DetectedObject, candidate_class: str) -> Optional[str]:
        best_id: Optional[str] = None
        best_distance = float("inf")
        for instance in self.instances.values():
            if self.resolve_instance_category(instance.instance_id) != candidate_class:
                continue
            distance = self._distance(instance.center_xyz_camera, detected.center_xyz)
            if distance < best_distance:
                best_distance = distance
                best_id = instance.instance_id
        return best_id if best_id is not None and best_distance <= self.match_distance_threshold else None

    def _infer_near_relations(self, detected_objects: Iterable[DetectedObject]) -> List[DetectedRelation]:
        objects = list(detected_objects)
        relations: List[DetectedRelation] = []
        for index, source in enumerate(objects):
            for target in objects[index + 1 :]:
                if not self._has_spatial_identity(source) or not self._has_spatial_identity(target):
                    continue
                if self._distance(source.center_xyz, target.center_xyz) <= 0.30:
                    relations.append(DetectedRelation(source.temp_id, "near", target.temp_id))
        return relations

    @staticmethod
    def _has_depth_update(detected: DetectedObject) -> bool:
        metadata_ratio = detected.metadata.get("depth_valid_ratio")
        try:
            metadata_has_depth = metadata_ratio is not None and float(metadata_ratio) > 0.0
        except (TypeError, ValueError):
            metadata_has_depth = False
        return bool(
            detected.depth_valid_ratio > 0.0
            or metadata_has_depth
            or any(detected.center_xyz)
            or any(detected.observed_extent_3d)
        )

    @staticmethod
    def _has_spatial_identity(detected: DetectedObject) -> bool:
        """没有有效深度时禁止仅凭同类别零坐标合并多个实例。"""

        return detected.depth_valid_ratio > 0.0 and any(detected.center_xyz)

    @staticmethod
    def _bbox_from_metadata(metadata: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
        value = metadata.get("bbox_2d")
        if isinstance(value, (list, tuple)) and len(value) == 4:
            return tuple(float(item) for item in value)  # type: ignore[return-value]
        return None

    @staticmethod
    def _normalize_occlusion(value: str) -> str:
        normalized = str(value or "unknown").lower()
        return normalized if normalized in {"none", "partial", "unknown"} else "unknown"

    @staticmethod
    def _distance(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
        return sqrt(sum((left - right) ** 2 for left, right in zip(a, b)))

    @staticmethod
    def _blend_vector(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
        return tuple((left + right) / 2.0 for left, right in zip(a, b))  # type: ignore[return-value]
