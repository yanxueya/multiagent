"""把冻结的三阈值纯 Qwen 复核结果转换为 KG 感知契约。

该适配器是当前视觉主线进入知识图谱的唯一语义边界：VLM 不改写
YOLO 类别；Top-1 一致时确认该候选，不一致、unknown 或无效响应时
进入人工复核。低于 Tp 的候选不创建图谱实例。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional

from wastekg.core.models import BBox2D, Vector3
from wastekg.core.taxonomy import canonicalize_category_name
from wastekg.llm.pure_qwen_prompt import RESPONSE_SCHEMA_VERSION
from wastekg.perception.pure_qwen_verifier import (
    Thresholds,
    decide,
    validate_response,
)

from .contracts import VisionDetection


@dataclass(frozen=True, slots=True)
class VLMCallAudit:
    """一次 VLM 调用的可复现实验元数据。"""

    model_name: str = ""
    prompt_version: str = RESPONSE_SCHEMA_VERSION
    attempted: bool = False
    latency_ms: Optional[float] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    error_type: str = ""


def selective_qwen_to_vision_detection(
    *,
    temp_id: str,
    yolo_class_name: str,
    yolo_confidence: float,
    thresholds: Thresholds,
    response: Optional[Mapping[str, Any]] = None,
    call_audit: Optional[VLMCallAudit] = None,
    bbox_2d: Optional[BBox2D] = None,
    mask_ref: str = "",
    crop_ref: str = "",
    center_xyz: Vector3 = (0.0, 0.0, 0.0),
) -> Optional[VisionDetection]:
    """转换一个候选；返回 ``None`` 表示置信度低于 Tp，应被丢弃。"""

    canonical_class = canonicalize_category_name(yolo_class_name)
    response_dict = dict(response) if response is not None else None
    verdict = decide(canonical_class, yolo_confidence, thresholds, response_dict)
    if verdict["status"] == "discarded":
        return None

    audit = call_audit or VLMCallAudit(
        attempted=bool(verdict["vlm_required"] and response is not None)
    )
    normalized: dict[str, Any] = {}
    if verdict["vlm_response_valid"]:
        normalized = validate_response(response_dict)

    if not verdict["vlm_required"]:
        consistency = "not_checked"
    elif verdict["vlm_response_valid"]:
        top_1 = str(normalized["top_1_class"])
        if top_1 == "unknown":
            consistency = "unknown"
        elif top_1 == canonical_class:
            consistency = "agree"
        else:
            consistency = "disagree"
    elif audit.attempted:
        consistency = "invalid"
    else:
        consistency = "not_checked"

    status = str(verdict["status"])
    if status == "accepted" and consistency == "agree":
        review_status = "review_agreed"
    elif status == "accepted":
        review_status = "not_reviewed"
    else:
        review_status = "human_review_required"

    metadata = {
        "verification_protocol": RESPONSE_SCHEMA_VERSION,
        "prompt_version": audit.prompt_version,
        "vlm_model_name": audit.model_name,
        "actual_vlm_called": audit.attempted,
        "vlm_required": bool(verdict["vlm_required"]),
        "vlm_response_valid": bool(verdict["vlm_response_valid"]),
        "vlm_consistency_status": consistency,
        "recognition_status": status,
        "review_status": review_status,
        "need_human_review": status == "review_required",
        "verification_reason": str(verdict["reason"]),
        "vlm_top_1_class": str(normalized.get("top_1_class", "")),
        "vlm_top_2_class": str(normalized.get("top_2_class", "")),
        "vlm_evidence_for_top_1": list(normalized.get("evidence_for_top_1", [])),
        "vlm_evidence_against_top_1": list(normalized.get("evidence_against_top_1", [])),
        "vlm_latency_ms": audit.latency_ms,
        "vlm_input_tokens": audit.input_tokens,
        "vlm_output_tokens": audit.output_tokens,
        "vlm_error_type": audit.error_type,
        "thresholds": {"tp": thresholds.tp, "tr": thresholds.tr, "ta": thresholds.ta},
    }
    return VisionDetection(
        temp_id=temp_id,
        yolo_class_name=canonical_class,
        yolo_confidence=yolo_confidence,
        bbox_2d=bbox_2d,
        mask_ref=mask_ref,
        crop_ref=crop_ref,
        center_xyz=center_xyz,
        metadata=metadata,
    )
