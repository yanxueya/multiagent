"""验证 test interfaces 相关功能。"""

import unittest

from wastekg import (
    ExecutionFeedback,
    KnowledgeGraph,
    PlannerRequest,
    SceneTransitionFeedback,
    VisionDetection,
    VisionPacket,
    build_langgraph_state,
    build_ros2_action_command,
    seed_default_categories,
    vision_packet_to_observation,
    apply_execution_feedback,
    apply_scene_transition_feedback,
)


class InterfaceTests(unittest.TestCase):
    def test_vision_packet_routes_vlm_conflict_to_unknown_without_override(self) -> None:
        packet = VisionPacket(
            frame_id="frame_001",
            source="camera",
            detections=[
                VisionDetection(
                    temp_id="d1",
                    yolo_class_name="brick",
                    yolo_confidence=0.71,
                    llm_class_name="glass",
                    llm_confidence=0.86,
                    center_xyz=(0.1, 0.1, 0.0),
                    risk_hint="medium",
                )
            ],
        )

        obs = vision_packet_to_observation(packet)
        self.assertEqual(obs.objects[0].class_name, "mineral_aggregate")
        self.assertEqual(obs.objects[0].confidence, 0.71)
        self.assertEqual(obs.objects[0].metadata["review_status"], "review_conflict")
        self.assertEqual(obs.objects[0].metadata["recognition_status"], "unknown")

    def test_unknown_llm_review_is_not_ignored_when_less_confident(self) -> None:
        packet = VisionPacket(
            frame_id="frame_hazard",
            source="camera",
            detections=[
                VisionDetection(
                    temp_id="d1",
                    yolo_class_name="gypsum_board",
                    yolo_confidence=0.90,
                    llm_class_name="unknown",
                    llm_confidence=0.75,
                    center_xyz=(0.1, 0.1, 0.0),
                    risk_hint="high",
                )
            ],
        )

        obs = vision_packet_to_observation(packet)

        self.assertEqual(obs.objects[0].class_name, "gypsum_board")
        self.assertEqual(obs.objects[0].confidence, 0.90)
        self.assertEqual(obs.objects[0].metadata["review_status"], "human_review_required")
        self.assertEqual(obs.objects[0].metadata["recognition_status"], "unknown")
        self.assertEqual(obs.objects[0].metadata["yolo_confidence"], 0.90)
        self.assertEqual(obs.objects[0].metadata["llm_confidence"], 0.75)

    def test_uncertain_visual_review_requires_human_review_even_if_category_matches(self) -> None:
        detection = VisionDetection(
            temp_id="d1",
            yolo_class_name="glass",
            yolo_confidence=0.80,
            llm_class_name="glass",
            llm_confidence=0.0,
            metadata={"need_human_review": True, "review_decision": "uncertain"},
        )

        self.assertEqual(detection.review_status(), "human_review_required")
        self.assertEqual(detection.resolved_confidence(), 0.80)

    def test_langgraph_state_contains_control_fields_and_kg_reference_only(self) -> None:
        graph = KnowledgeGraph()
        seed_default_categories(graph)
        graph.apply_observation(
            vision_packet_to_observation(
                VisionPacket(
                    frame_id="frame_002",
                    source="camera",
                    detections=[
                        VisionDetection(
                            temp_id="d1",
                            yolo_class_name="glass",
                            yolo_confidence=0.92,
                            center_xyz=(0.0, 0.0, 0.0),
                            risk_hint="medium",
                        )
                    ],
                )
            )
        )

        state = build_langgraph_state(
            graph,
            PlannerRequest(task_id="task_001", objective="sort_glass", target_categories=["glass"]),
        )
        self.assertEqual(state["operation_mode"], "human_collaboration")
        self.assertEqual(state["current_scene_id"], "frame_002")
        self.assertEqual(state["review_instance_ids"], ["glass_01"])
        self.assertEqual(state["kg_summary_ref"], "kg://scene/frame_002")
        self.assertNotIn("planning_context", state)
        self.assertNotIn("long_term_knowledge", state)

    def test_ros2_feedback_only_records_a_started_physical_attempt(self) -> None:
        graph = KnowledgeGraph()
        seed_default_categories(graph)
        graph.apply_observation(
            vision_packet_to_observation(
                VisionPacket(
                    frame_id="frame_003",
                    source="camera",
                    detections=[
                        VisionDetection(
                            temp_id="d1",
                            yolo_class_name="mineral_aggregate",
                            yolo_confidence=0.95,
                            center_xyz=(0.0, 0.0, 0.0),
                            risk_hint="low",
                        )
                    ],
                )
            )
        )

        planning_only_action = build_ros2_action_command("pick", "mineral_aggregate_01")
        planning_only_result = apply_execution_feedback(
            graph,
            ExecutionFeedback(
                action_id=planning_only_action.action_id,
                target_instance_id="mineral_aggregate_01",
                status="refused",
                message="moveit_plan_failed",
                physical_attempt_started=False,
            ),
        )
        self.assertFalse(planning_only_result["event_recorded"])
        self.assertEqual(graph.instances["mineral_aggregate_01"].task_status, "pending")
        self.assertEqual(graph.instances["mineral_aggregate_01"].attempt_count, 0)

        action = build_ros2_action_command("pick", "mineral_aggregate_01", {"gripper": "close"}, requires_confirmation=False)
        result = apply_execution_feedback(
            graph,
            ExecutionFeedback(
                action_id=action.action_id,
                target_instance_id="mineral_aggregate_01",
                status="success",
                message="removed",
                physical_attempt_started=True,
            ),
        )
        self.assertEqual(result["status"], "success")
        self.assertTrue(result["event_recorded"])
        self.assertEqual(graph.instances["mineral_aggregate_01"].task_status, "processing")
        self.assertEqual(graph.instances["mineral_aggregate_01"].attempt_count, 1)
        self.assertEqual(graph.events[-1].event_type, "ExecutionEvent")
        self.assertTrue(result["post_action_observation_required"])

        graph.apply_observation(
            vision_packet_to_observation(VisionPacket(frame_id="frame_004", source="camera", detections=[]))
        )
        transition = apply_scene_transition_feedback(
            graph,
            SceneTransitionFeedback(
                before_scene_id="frame_003",
                after_scene_id="frame_004",
                target_instance_id="mineral_aggregate_01",
                transition_type="robot_action",
                observed_outcome="removed",
                matching_method="manual_correspondence",
                change_summary={"target_visible_after": False},
                execution_event_id=result["execution_event_id"],
            ),
        )
        self.assertEqual(transition["task_status"], "completed")
        self.assertEqual(graph.instances["mineral_aggregate_01"].attempt_count, 1)
        self.assertEqual(graph.events[-1].event_type, "SceneTransitionEvent")

    def test_manual_removal_uses_scene_transition_without_execution_event(self) -> None:
        graph = KnowledgeGraph()
        seed_default_categories(graph)
        graph.apply_observation(
            vision_packet_to_observation(
                VisionPacket(
                    frame_id="manual_before",
                    source="camera",
                    detections=[
                        VisionDetection(temp_id="m1", yolo_class_name="wood", yolo_confidence=0.91)
                    ],
                )
            )
        )
        graph.apply_observation(
            vision_packet_to_observation(VisionPacket(frame_id="manual_after", source="camera", detections=[]))
        )
        result = apply_scene_transition_feedback(
            graph,
            SceneTransitionFeedback(
                before_scene_id="manual_before",
                after_scene_id="manual_after",
                target_instance_id="wood_01",
                transition_type="manual_removal",
                observed_outcome="removed",
                matching_method="manual_correspondence",
                change_summary={"operator_reported_target": "wood_01"},
            ),
        )
        self.assertEqual(result["task_status"], "completed")
        self.assertEqual(graph.instances["wood_01"].attempt_count, 0)
        self.assertFalse(any(event.event_type == "ExecutionEvent" for event in graph.events))
        self.assertEqual(graph.events[-1].event_type, "SceneTransitionEvent")
        self.assertTrue(
            any(
                edge.source_id == "manual_before"
                and edge.relation == "NEXT_SCENE"
                and edge.target_id == "manual_after"
                for edge in graph.edges.values()
            )
        )


if __name__ == "__main__":
    unittest.main()
