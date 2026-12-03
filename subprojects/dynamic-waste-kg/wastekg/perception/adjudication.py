"""程序化证据裁决：用 KG 类别视觉原型判断 VLM 证据是否支持 YOLO 候选。

系统分工（感知决策链路）:
    ① routing.py             YOLO 候选的不确定性路由
    ② evidence.py + llm/     VLM 证据提取 -- 只输出「观察到什么 + 证据多可靠」
    ③ core/knowledge_base    KG 类别视觉原型（知识约束）
    ④ 本模块                 程序化证据裁决（判定支持/冲突/不足，理由可审计）
    ⑤ decision.py            双层融合决策表
    pipeline.py 负责把 ①-⑤ 串成完整链路并写入知识图谱。

判定规则（judge_evidence_support，按优先级）:
    conflict     : 任一关键维可靠性 high 且明确矛盾（得分 0），或失配维数 > mismatch_limit
    insufficient : 关键维全部不可得（NA/unobservable），证据无法检验假设
    support      : Vic ≥ T_ic 且关键维中至少一维得分 ≥0.5 且 失配 ≤ mismatch_limit
    其余         : insufficient（保守送人工复核）

关键维依据（实验数据驱动）: surface_texture 是最强判别维
（wood 纤维 / brick 多孔 / concrete 颗粒 / 纸类层压 / tile 光滑），
dominant_color 次之；两者构成假设检验的关键维。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from wastekg.perception.evidence import RELIABILITY_HIGH
from wastekg.perception.consistency import (
    ConsistencyResult,
    compute_visual_consistency,
)

# ── 程序化判定的关键维（判别力最强的维度，来自实验数据） ────
CRITICAL_DIMENSIONS: Tuple[str, ...] = ("surface_texture", "dominant_color")


@dataclass(slots=True)
class EvidenceJudgment:
    """程序化证据裁决结果：证据是否支持 YOLO 候选类别。

    judgment ∈ {support, conflict, insufficient}:
        support      -- 证据支持候选类别
        conflict     -- 证据与候选类别明确矛盾
        insufficient -- 证据不足以检验候选（保守送人工复核）
    """

    judgment: str
    reason: str
    consistency: Optional[ConsistencyResult] = None
    # 关键维得分与可靠性快照（审计用）
    critical_scores: Dict[str, Optional[float]] = field(default_factory=dict)
    critical_reliability: Dict[str, str] = field(default_factory=dict)


def judge_evidence_support(
    vlm_attributes: Dict[str, Any],
    visual_prototype: Dict[str, List[str]],
    yolo_confidence: float,
    alpha: float = 0.6,
    evidence_reliability: Optional[Dict[str, Any]] = None,
    *,
    support_vic_threshold: float = 0.8,
    mismatch_limit: int = 2,
    critical_dimensions: Tuple[str, ...] = CRITICAL_DIMENSIONS,
) -> EvidenceJudgment:
    """程序化裁决：VLM 提取的证据是否支持 YOLO 候选类别。

    Args:
        vlm_attributes: VLM 提取的 7 维视觉属性（证据）
        visual_prototype: 候选类别的 KG 视觉原型（知识约束）
        yolo_confidence: YOLO 候选置信度
        alpha: 融合权重
        evidence_reliability: VLM 自评的每维证据可靠性
        support_vic_threshold: support 判定的 Vic 下限（T_ic）
        mismatch_limit: support 判定允许的最大失配维数
        critical_dimensions: 关键维（默认纹理 + 颜色）

    Returns:
        EvidenceJudgment: judgment + 程序生成的可审计理由
    """
    consistency = compute_visual_consistency(
        vlm_attributes,
        visual_prototype,
        yolo_confidence,
        alpha=alpha,
        evidence_reliability=evidence_reliability,
    )
    scores = consistency.attribute_scores
    reliability = consistency.evidence_reliability

    critical_scores = {dim: scores.get(dim) for dim in critical_dimensions}
    critical_reliability = {dim: reliability.get(dim, RELIABILITY_HIGH) for dim in critical_dimensions}

    # ── 规则 1: conflict ──
    for dim in critical_dimensions:
        if critical_scores[dim] == 0.0 and critical_reliability[dim] == RELIABILITY_HIGH:
            reason = (
                f"关键维 {dim}={consistency.normalized_attributes.get(dim, 'unknown')!r} "
                f"(reliability=high) 与候选原型明确矛盾"
            )
            return EvidenceJudgment("conflict", reason, consistency, critical_scores, critical_reliability)
    if consistency.mismatch_count >= mismatch_limit + 1:
        mismatched = [k for k, s in scores.items() if s == 0.0]
        reason = f"失配维数 {consistency.mismatch_count} ≥ {mismatch_limit + 1}: {', '.join(mismatched)}"
        return EvidenceJudgment("conflict", reason, consistency, critical_scores, critical_reliability)

    # ── 规则 2: insufficient（关键维全部不可得） ──
    if all(critical_scores[dim] is None for dim in critical_dimensions):
        na_dims = [dim for dim in critical_dimensions if critical_scores[dim] is None]
        reason = f"关键维 {', '.join(na_dims)} 均不可得(NA/unobservable)，证据无法检验候选假设"
        return EvidenceJudgment("insufficient", reason, consistency, critical_scores, critical_reliability)

    # ── 规则 3: support ──
    has_critical_match = any(
        critical_scores[dim] is not None and critical_scores[dim] >= 0.5 for dim in critical_dimensions
    )
    vic = consistency.visual_consistency_score
    if vic >= support_vic_threshold and has_critical_match and consistency.mismatch_count <= mismatch_limit:
        matched = [
            f"{k}={consistency.normalized_attributes[k]!r}"
            for k in critical_dimensions
            if critical_scores[k] is not None and critical_scores[k] >= 0.5
        ]
        reason = (
            f"Vic={vic:.3f} ≥ {support_vic_threshold}, 关键维匹配({'; '.join(matched)}), "
            f"失配 {consistency.mismatch_count} ≤ {mismatch_limit}"
        )
        return EvidenceJudgment("support", reason, consistency, critical_scores, critical_reliability)

    # ── 规则 4: insufficient（保守） ──
    if not has_critical_match:
        reason = f"Vic={vic:.3f} 但关键维无有效得分，证据不足以支持候选"
    else:
        reason = f"Vic={vic:.3f} < {support_vic_threshold}，证据强度不足"
    return EvidenceJudgment("insufficient", reason, consistency, critical_scores, critical_reliability)
