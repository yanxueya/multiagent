"""双层融合决策表：程序裁决结果 × 融合分数 -> 最终识别状态。

系统分工（感知决策链路）:
    ① routing.py             YOLO 候选的不确定性路由
    ② evidence.py + llm/     VLM 证据提取
    ③ core/knowledge_base    KG 类别视觉原型
    ④ adjudication.py        程序化证据裁决
    ⑤ 本模块                 双层融合决策表
    pipeline.py 负责把 ①-⑤ 串成完整链路并写入知识图谱。

决策表:
    support      + S_fusion ≥ T_f -> accepted
    support      + S_fusion < T_f -> review_required
    conflict                      -> unknown
    insufficient                  -> review_required
"""

from __future__ import annotations

from typing import Optional, Tuple

from wastekg.perception.consistency import ConsistencyResult
from wastekg.perception.routing import PerceptionPolicy

# 最终识别状态值域（写入图谱 recognition_status）
STATUS_ACCEPTED = "accepted"
STATUS_REVIEW_REQUIRED = "review_required"
STATUS_UNKNOWN = "unknown"


def apply_two_tier_decision(
    judgment: str,
    consistency: Optional[ConsistencyResult],
    policy: PerceptionPolicy,
) -> Tuple[str, bool]:
    """双层决策: 程序裁决(judgment) × 融合分数(S_fusion) -> (识别状态, 是否需人工)。

    Args:
        judgment: 程序裁决结果 support | conflict | insufficient
            （legacy 路径下也可能是 VLM 直接给出的判定）
        consistency: 一致性评分结果（含 S_fusion）；None 时 support 无法确认 -> 保守复核
        policy: 感知策略（提供 T_f）

    Returns:
        (recognition_status, need_human_review)
    """
    if judgment == "support":
        if consistency is not None and consistency.fusion_score >= policy.fusion_threshold:
            return STATUS_ACCEPTED, False
        return STATUS_REVIEW_REQUIRED, True
    if judgment == "conflict":
        return STATUS_UNKNOWN, True
    # insufficient / 其他: 保守送人工复核
    return STATUS_REVIEW_REQUIRED, True
