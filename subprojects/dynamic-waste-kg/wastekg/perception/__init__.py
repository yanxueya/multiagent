"""感知决策模块。

当前正式主线:
    pure_qwen_verifier.py  三阈值路由 + 独立VLM Top-1一致性确认。
    当前主线经 wastekg.interfaces.selective_qwen 写入知识图谱，不自动改类。

以下模块属于历史属性/KG融合实验兼容路径:
    ① routing.py             YOLO 候选的不确定性路由（T_p/T_r/T_a 三阈值 + 风险类强制复核）
    ② evidence.py + llm/     VLM 证据提取 -- 当前盲提取5维属性 + 可观察程度，
                             不做类别判定（不是分类器）
    ③ core/knowledge_base.py KG 类别视觉原型（知识约束；pipeline.get_visual_prototype 查询）
    ④ adjudication.py        程序化证据裁决 judge_evidence_support（关键维规则，理由可审计）
    ⑤ decision.py            双层融合决策表（judgment × S_fusion -> 终态）

    pipeline.py              历史链路编排: ①路由 -> ②VLM证据 -> ③KG原型 -> ④裁决 -> ⑤决策 -> 写图谱
    signed_consistency.py    当前五字段有符号一致性与融合
    consistency.py           历史KG原型逐维打分（Vic / S_fusion）
    vision_bridge.py         感知记录 <-> VisionPacket 桥接
"""

from .adjudication import CRITICAL_DIMENSIONS, EvidenceJudgment, judge_evidence_support
from .consistency import ConsistencyResult, compute_visual_consistency
from .decision import (
    STATUS_ACCEPTED,
    STATUS_REVIEW_REQUIRED,
    STATUS_UNKNOWN,
    apply_two_tier_decision,
)
from .evidence import (
    RELIABILITY_CERTAIN,
    RELIABILITY_UNCERTAIN,
    RELIABILITY_UNOBSERVABLE,
    RELIABILITY_WEIGHTS,
    LightweightReviewer,
    ReviewResult,
)
from .pipeline import (
    PerceptionPolicy,
    apply_perception_records_to_graph,
    build_records_with_optional_review,
    get_visual_prototype,
)
from .routing import PerceptionPolicy as _PerceptionPolicy  # noqa: F401  (真实定义处)
from .signed_consistency import (
    ContrastiveConsistency,
    SignedConsistency,
    derive_information_weights,
    fuse_hypothesis,
    score_contrastive_hypothesis,
    score_hypothesis,
)
from .vision_bridge import build_vision_packet_from_records, relation_hint_from_record, vision_detection_from_record

__all__ = [
    # ① 路由
    "PerceptionPolicy",
    # ② VLM 证据契约
    "LightweightReviewer",
    "ReviewResult",
    "RELIABILITY_CERTAIN",
    "RELIABILITY_UNCERTAIN",
    "RELIABILITY_UNOBSERVABLE",
    "RELIABILITY_WEIGHTS",
    # ③ KG 原型查询
    "get_visual_prototype",
    # ④ 程序化裁决
    "CRITICAL_DIMENSIONS",
    "EvidenceJudgment",
    "judge_evidence_support",
    "ConsistencyResult",
    "compute_visual_consistency",
    "SignedConsistency",
    "score_hypothesis",
    "derive_information_weights",
    "score_contrastive_hypothesis",
    "ContrastiveConsistency",
    "fuse_hypothesis",
    # ⑤ 双层决策
    "STATUS_ACCEPTED",
    "STATUS_REVIEW_REQUIRED",
    "STATUS_UNKNOWN",
    "apply_two_tier_decision",
    # 编排与桥接
    "apply_perception_records_to_graph",
    "build_records_with_optional_review",
    "build_vision_packet_from_records",
    "relation_hint_from_record",
    "vision_detection_from_record",
]
