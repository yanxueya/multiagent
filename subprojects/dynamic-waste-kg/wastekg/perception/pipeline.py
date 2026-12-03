"""感知决策链路编排：把路由 -> VLM 证据 -> KG 原型 -> 程序裁决 -> 融合决策串成完整流程并写入知识图谱。

当前 signed_attributes_v2 路径使用五个直接可见字段，只校核YOLO Top-1
类别假设；历史reviewer和旧Vic路径仍保留用于复现。

系统分工（本模块只做编排，逻辑在各角色模块中）:
    ① routing.py             YOLO 候选的不确定性路由（T_p/T_r/T_a 三阈值 + 风险类强制复核）
    ② llm/reviewer.py        VLM 证据提取 -- 提取 7 维属性 + 每维可靠性，不做类别判定
    ③ core/knowledge_base.py KG 类别视觉原型（知识约束；本模块 get_visual_prototype 是查询入口）
    ④ adjudication.py        程序化证据裁决 judge_evidence_support（关键维规则，理由可审计）
    ⑤ decision.py            双层融合决策表（judgment × S_fusion -> 终态）

链路（对每个 YOLO 候选）:
    conf < T_p                    -> 丢弃（背景）
    T_p ≤ conf < T_r              -> 人工复核（不调 VLM）
    T_r ≤ conf < T_a 或强制复核类 -> ② VLM 属性提取证据
                                     -> ③ 取候选类别的 KG 视觉原型
                                     -> ④ judge_evidence_support 程序裁决
                                     -> ⑤ 双层决策: support+S≥T_f->accepted;
                                         support+S<T_f->review_required;
                                         conflict->unknown; insufficient->review_required
    conf ≥ T_a 且非强制复核类     -> 直接接受

数学框架:
    YOLO 候选: O_y = {o_i} 每个候选含 (b_i, m_i, c_i, p_i)
    新VLM证据: 5维属性 + observability o∈{0,.5,1}
    新一致性: S = Σ(o_j*r_j)/Σ(o_j), r∈{-1,0,1}
    新融合分: F = α*C_yolo + (1-α)*(S+1)/2
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple
from time import perf_counter

from wastekg.interfaces.contracts import VisionPacket, vision_packet_to_observation
from wastekg.graph.store import KnowledgeGraph
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES, UNKNOWN_CATEGORY, canonicalize_category_name
from wastekg.core.knowledge_base import DEFAULT_CATEGORY_SPECS
from wastekg.perception.vision_bridge import build_vision_packet_from_records
from wastekg.perception.evidence import LightweightReviewer, ReviewResult
from wastekg.perception.routing import PerceptionPolicy
from wastekg.perception.consistency import ConsistencyResult, compute_visual_consistency
from wastekg.perception.adjudication import EvidenceJudgment, judge_evidence_support
from wastekg.perception.decision import apply_two_tier_decision
from wastekg.perception.rule_consistency import evaluate_review_result
from wastekg.perception.signed_consistency import score_hypothesis, fuse_hypothesis
from wastekg.core.signed_visual_prototypes import PROTOTYPES as SIGNED_PROTOTYPES

# 兼容 re-export: 历史调用方 from wastekg.perception.pipeline import PerceptionPolicy / ReviewResult 等
__all__ = [
    "PerceptionPolicy",
    "ReviewResult",
    "LightweightReviewer",
    "ConsistencyResult",
    "EvidenceJudgment",
    "compute_visual_consistency",
    "judge_evidence_support",
    "apply_two_tier_decision",
    "get_visual_prototype",
    "build_records_with_optional_review",
    "apply_perception_records_to_graph",
]


# ── ③ KG 视觉原型查询（知识约束入口） ────────────────────────
_VISUAL_PROTOTYPES: Dict[str, Dict[str, List[str]]] = {
    spec.name: dict(spec.visual_prototype) for spec in DEFAULT_CATEGORY_SPECS
}


def get_visual_prototype(class_name: str) -> Dict[str, List[str]]:
    """获取指定类别的 KG 视觉原型（visual_prototype）。"""
    canonical = canonicalize_category_name(class_name)
    return _VISUAL_PROTOTYPES.get(canonical, {})


# ── 链路编排 ───────────────────────────────────────────────────
def build_records_with_optional_review(
    yolo_records: Iterable[Dict[str, Any]],
    *,
    reviewer: Optional[LightweightReviewer] = None,
    policy: Optional[PerceptionPolicy] = None,
    allowed_classes: Optional[List[str]] = None,
    # TODO: 接入 RealSense D435i 深度图后，从此参数传入 depth_ref
    # depth_ref: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """对 YOLO 候选执行 ① 路由 -> ② VLM 证据 -> ④ 程序裁决 -> ⑤ 双层决策。

    流程:
        1. conf < T_p  -> 丢弃（背景）
        2. T_p ≤ conf < T_r -> 人工复核（不调 VLM）
        3. T_r ≤ conf < T_a  -> VLM 属性提取证据 + KG 原型程序化裁决 + 融合决策
        4. conf ≥ T_a 且非强制复核类 -> 直接接受
        5. 强制复核类（glass, gypsum_board）-> 达到审查阈值后即使高置信度也走 VLM
    """
    policy = policy or PerceptionPolicy()
    allowed_classes = allowed_classes or list(KNOWN_VISUAL_CLASSES)

    records: List[Dict[str, Any]] = []
    for raw in yolo_records:
        record = dict(raw)
        record["metadata"] = dict(raw.get("metadata", {}))
        record["metadata"].update({"actual_vlm_called": False, "vlm_response_valid": False, "vlm_latency_seconds": 0.0})
        yolo_class_name = canonicalize_category_name(str(record.get("yolo_class_name") or record.get("class_name") or record.get("label") or "unknown"))
        yolo_confidence = float(record.get("yolo_confidence", record.get("confidence", 0.0)))
        record["yolo_class_name"] = yolo_class_name
        record["yolo_confidence"] = yolo_confidence

        # ── ① 路由: 阈值 1: conf < T_p -> 背景丢弃 ──
        if yolo_confidence < policy.proposal_confidence:
            continue

        # ── ① 路由: 阈值 2: T_p ≤ conf < T_r -> 低置信候选，人工复核 ──
        if policy.requires_low_confidence_review(yolo_class_name, yolo_confidence):
            record["llm_class_name"] = ""
            record["llm_confidence"] = 0.0
            record["risk_hint"] = "unknown"
            record.setdefault("metadata", {})
            record["metadata"].update(
                {
                    "need_human_review": True,
                    "review_decision": "not_checked",
                    "recognition_status": "review_required",
                    "review_reason": f"yolo_confidence<{policy.review_confidence:.2f}",
                    "original_yolo_class_name": yolo_class_name,
                }
            )
            records.append(record)
            continue

        # ── ① 路由: 阈值 3+4: VLM 证据提取 或 高置信直接接受 ──
        if reviewer is not None and policy.needs_review(yolo_class_name, yolo_confidence):
            review_input = (
                {"visual_evidence": record["visual_evidence"]}
                if record.get("visual_evidence")
                else record.get("crop") or record.get("image_ref")
            )
            review_start = perf_counter()
            record["metadata"]["actual_vlm_called"] = True
            try:
                # ② VLM 属性提取证据（属性 + 可观察程度，最终判定由程序完成）
                review = reviewer.review(
                    review_input,
                    yolo_class_name=yolo_class_name,
                    yolo_confidence=yolo_confidence,
                    allowed_classes=allowed_classes,
                )
            except Exception as exc:
                # The perception result remains usable when a remote reviewer is
                # unavailable. It is deliberately routed to human review instead.
                review = ReviewResult(
                    class_name=yolo_class_name,
                    confidence=0.0,
                    reason="LLM review was unavailable; retained the YOLO result.",
                    need_human_review=True,
                    decision="review_error",
                )
                record.setdefault("metadata", {})["review_error_type"] = type(exc).__name__
                record.setdefault("metadata", {})["review_error_message"] = str(exc)

            record["metadata"]["vlm_latency_seconds"] = perf_counter() - review_start
            record["metadata"]["vlm_response_valid"] = review.decision not in {"review_error", "invalid"}

            # Versioned adapters distinguish a review attempt from an HTTP request.
            audit = getattr(reviewer, "last_audit", None)
            if isinstance(audit, dict):
                record["metadata"]["actual_vlm_called"] = bool(audit.get("attempts"))
                record["metadata"]["vlm_response_valid"] = bool(audit.get("response_valid"))
                record["metadata"]["vlm_call_audit"] = dict(audit)
            if review.decision == "signed_attribute_evidence":
                evidence = {
                    key: [value, review.attribute_observability[key], review.attribute_evidence[key]]
                    for key, value in review.visual_attributes.items()
                }
                consistency = score_hypothesis(
                    yolo_class_name, evidence, SIGNED_PROTOTYPES[yolo_class_name]
                )
                fusion = fuse_hypothesis(
                    yolo_confidence, consistency, alpha=policy.signed_fusion_alpha,
                    threshold=policy.signed_fusion_threshold,
                )
                record["metadata"].update({
                    "recognition_status": fusion["decision"],
                    "need_human_review": fusion["decision"] != "accepted",
                    "review_decision": "signed_consistency_v2",
                    "judged_by": "python_kg_signed_consistency",
                    "review_reason": review.reason,
                    "protocol_version": review.protocol_version,
                    "target_status": review.target_status,
                    "visual_attributes": dict(review.visual_attributes),
                    "attribute_observability": dict(review.attribute_observability),
                    "attribute_evidence": dict(review.attribute_evidence),
                    "candidate_class": yolo_class_name,
                    "consistency_category": consistency.category,
                    "semantic_consistency": consistency.score,
                    "consistency_numerator": consistency.numerator,
                    "consistency_denominator": consistency.denominator,
                    "consistency_details": dict(consistency.attributes),
                    "fusion_alpha": policy.signed_fusion_alpha,
                    "fusion_threshold": policy.signed_fusion_threshold,
                    "fused_score": fusion["score"],
                })
                record["llm_class_name"] = ""
                record["llm_confidence"] = 0.0
                records.append(record)
                continue
            if review.decision == "attribute_pilot":
                # v1.3 records one comparable score per class. During the pilot,
                # the proposal is audited but cannot overwrite the YOLO class.
                rule_results, rule_decision = evaluate_review_result(review, threshold=.8)
                record["metadata"].update({
                    "recognition_status": "review_required", "need_human_review": True,
                    "review_decision": "attribute_pilot", "judged_by": "pending_attribute_audit",
                    "review_reason": review.reason, "protocol_version": review.protocol_version,
                    "target_status": review.target_status, "visual_attributes": dict(review.visual_attributes),
                    "evidence_reliability": dict(review.evidence_reliability),
                    "attribute_evidence": dict(review.attribute_evidence),
                    "structure_cues": dict(review.structure_cues), "candidate_class": yolo_class_name,
                    "rule_consistency_version": "uniform_three_condition_v1",
                    "rule_consistency_threshold": .8,
                    "rule_consistency_scores": {k: v.score for k, v in rule_results.items()},
                    "rule_consistency_contributions": {k: dict(v.contributions) for k, v in rule_results.items()},
                    "rule_consistency_decision": rule_decision.status,
                    "rule_supported_class": rule_decision.class_name or "",
                    "rule_tied_classes": list(rule_decision.tied_classes),
                })
                record["llm_class_name"] = ""
                record["llm_confidence"] = 0.0
                records.append(record)
                continue

            llm_class_name = canonicalize_category_name(review.class_name)
            review_decision = review.decision

            # ③ 取候选类别的 KG 视觉原型 + ④ 程序化证据裁决
            visual_prototype = get_visual_prototype(yolo_class_name)
            judgment: Optional[EvidenceJudgment] = None
            if review_decision == "evidence_only" and visual_prototype and review.visual_attributes:
                judgment = judge_evidence_support(
                    vlm_attributes=review.visual_attributes,
                    visual_prototype=visual_prototype,
                    yolo_confidence=yolo_confidence,
                    alpha=policy.fusion_alpha,
                    evidence_reliability=review.evidence_reliability,
                    support_vic_threshold=policy.support_vic_threshold,
                    mismatch_limit=policy.mismatch_limit,
                )
                review_decision = judgment.judgment
            elif review_decision == "legacy":
                # 旧版文本复核器不给判定，只能从类别回显推断: 同类=support、
                # 空类(unknown)=unknown、异类=conflict（不允许 VLM 改写类别）
                if llm_class_name == yolo_class_name:
                    review_decision = "support"
                elif llm_class_name == UNKNOWN_CATEGORY:
                    review_decision = "unknown"
                else:
                    review_decision = "conflict"
            # 判定词表归一化到 decision.py 决策表的三值域:
            #   unknown(证据指向否定)      -> conflict      -> 终态 unknown
            #   insufficient/uncertain     -> review_required -> 终态 review_required（经默认分支）
            if review_decision in {"insufficient", "unknown", "uncertain"}:
                review_decision = "conflict" if review_decision == "unknown" else "review_required"

            # 一致性评分（裁决未覆盖的 legacy 路径也要算分）
            consistency_result: Optional[ConsistencyResult] = (
                judgment.consistency if judgment is not None else None
            )
            if consistency_result is None and visual_prototype and review.visual_attributes:
                consistency_result = compute_visual_consistency(
                    vlm_attributes=review.visual_attributes,
                    visual_prototype=visual_prototype,
                    yolo_confidence=yolo_confidence,
                    alpha=policy.fusion_alpha,
                    evidence_reliability=review.evidence_reliability,
                )

            # ⑤ 双层融合决策
            recognition_status, need_human = apply_two_tier_decision(
                review_decision, consistency_result, policy
            )

            record["llm_class_name"] = llm_class_name
            record["llm_confidence"] = review.confidence
            record["risk_hint"] = review.risk_hint
            record.setdefault("metadata", {})
            record["metadata"].update(
                {
                    "review_reason": judgment.reason if judgment is not None else review.reason,
                    "need_human_review": need_human or review.need_human_review,
                    "review_decision": review_decision,
                    "judged_by": "program_kg" if judgment is not None else "vlm_legacy",
                    "vlm_consistency_status": review.consistency_status if review.consistency_status != "not_checked" else review_decision,
                    "vlm_consistency_score": review.consistency_score,
                    "visual_attributes": dict(review.visual_attributes),
                    "evidence_reliability": dict(review.evidence_reliability) if review.evidence_reliability else {},
                    # VLM 第二阶段假设检验（仅存档供审计/人工复核；得分与决策由程序计算）
                    "vlm_attribute_relations": dict(review.attribute_relations) if review.attribute_relations else {},
                    "vlm_overall_evidence": review.vlm_overall_evidence,
                    "possible_confusing_classes": list(review.possible_confusing_classes),
                    "candidate_class": yolo_class_name,
                    "recognition_status": recognition_status,
                }
            )
            # ── 存储一致性和融合分数（审计证据链） ──
            if consistency_result is not None:
                record["metadata"].update(
                    {
                        "visual_consistency_score": consistency_result.visual_consistency_score,
                        "fusion_score": consistency_result.fusion_score,
                        "attribute_scores": dict(consistency_result.attribute_scores),
                        "evidence_reliability": dict(consistency_result.evidence_reliability),
                        "fusion_alpha": policy.fusion_alpha,
                        "fusion_threshold": policy.fusion_threshold,
                        "full_match_count": consistency_result.full_match_count,
                        "partial_match_count": consistency_result.partial_match_count,
                        "mismatch_count": consistency_result.mismatch_count,
                        "na_count": consistency_result.na_count,
                    }
                )

        elif policy.needs_review(yolo_class_name, yolo_confidence):
            # 需要 VLM 证据但 reviewer 不可用 -> 保守人工复核
            record.setdefault("metadata", {}).update(
                {
                    "candidate_class": yolo_class_name,
                    "need_human_review": True,
                    "review_decision": "not_checked",
                    "recognition_status": "review_required",
                }
            )
        else:
            # ── 高置信直接接受 (conf >= T_a 且非强制复核类) ──
            record.setdefault("metadata", {}).update(
                {
                    "candidate_class": yolo_class_name,
                    "recognition_status": "accepted",
                }
            )
        records.append(record)
    return records


def apply_perception_records_to_graph(
    graph: KnowledgeGraph,
    *,
    frame_id: str,
    source: str,
    yolo_records: Iterable[Dict[str, Any]],
    relation_hints: Optional[Iterable[Dict[str, Any]]] = None,
    reviewer: Optional[LightweightReviewer] = None,
    camera_pose: Optional[Dict[str, Any]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    allowed_classes: Optional[List[str]] = None,
    # TODO: 接入深度图后从此参数传入 depth 数据
    # depth_ref: Optional[str] = None,
) -> Tuple[VisionPacket, Dict[str, Any]]:
    """执行完整感知决策链路并把结果写入知识图谱。"""
    reviewed_records = build_records_with_optional_review(
        yolo_records,
        reviewer=reviewer,
        allowed_classes=allowed_classes,
    )
    packet = build_vision_packet_from_records(
        frame_id=frame_id,
        source=source,
        detections=reviewed_records,
        relation_hints=relation_hints,
        camera_pose=camera_pose,
        metadata=metadata,
    )
    result = graph.apply_observation(vision_packet_to_observation(packet))
    return packet, result
