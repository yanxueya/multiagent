"""不确定性路由：把 YOLO 候选分流到直接接受 / VLM 证据提取 / 人工复核。

系统分工（感知决策链路）:
    ① 本模块              YOLO 候选的不确定性路由（三阈值 + 风险类强制复核）
    ② evidence.py + llm/  VLM 证据提取 -- 只输出「观察到什么 + 证据多可靠」
    ③ core/knowledge_base KG 类别视觉原型（知识约束）
    ④ adjudication.py     程序化证据裁决
    ⑤ decision.py         双层融合决策表
    pipeline.py 负责把 ①-⑤ 串成完整链路并写入知识图谱。

阈值体系:
    T_p (proposal_confidence): 候选阈值，低于此值视为背景丢弃
    T_r (review_confidence):   审查阈值，低于此值进入人工复核（不调 VLM）
    T_a (accept_confidence):   可接受阈值，高于此值原则上直接接受
    强制复核类（glass / gypsum_board）: 达到审查阈值后即使高置信度也走 VLM 证据提取

裁决与决策参数（供 ④⑤ 使用）:
    T_f (fusion_threshold):    双层决策中 support 时的融合分数下限
    α  (fusion_alpha):         新路径 F = α*C_yolo + (1-α)*(S+1)/2
    T_ic (support_vic_threshold): 程序裁决 support 的 Vic 下限
    mismatch_limit:            support 允许的最大失配维数
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict

from wastekg.core.taxonomy import canonicalize_category_name


@dataclass(slots=True)
class PerceptionPolicy:
    """三阈值不确定性路由策略 + 裁决/决策参数。"""

    proposal_confidence: float = 0.25   # T_p: current model-C experimental freeze
    review_confidence: float = 0.30     # T_r: 审查阈值
    accept_confidence: float = 0.85     # T_a: 可接受阈值
    review_categories: set[str] = field(default_factory=lambda: {"glass", "gypsum_board"})
    accept_thresholds: Dict[str, float] = field(default_factory=dict)
    # ── 融合分数参数（⑤ decision 使用） ──
    fusion_alpha: float = 0.6           # α: legacy Vic path compatibility
    fusion_threshold: float = 0.55      # T_f: provisional; freeze on validation
    signed_fusion_alpha: float = 0.5    # α: five-field signed-consistency MVP
    signed_fusion_threshold: float = 0.55  # provisional; freeze on validation
    # ── 程序化证据裁决参数（④ adjudication 使用） ──
    support_vic_threshold: float = 0.8  # T_ic: support 判定的 Vic 下限
    mismatch_limit: int = 2             # support 判定允许的最大失配维数

    @property
    def high_confidence(self) -> float:
        return self.accept_confidence

    def needs_review(self, class_name: str, confidence: float) -> bool:
        """是否需要 VLM 证据提取: T_r ≤ conf < T_a，或属于强制复核类别。"""
        canonical = canonicalize_category_name(class_name)
        accept_threshold = self.accept_thresholds.get(canonical, self.accept_confidence)
        return canonical in self.review_categories or self.review_confidence <= confidence < accept_threshold

    def requires_low_confidence_review(self, class_name: str, confidence: float) -> bool:
        """是否为低置信候选: T_p ≤ conf < T_r，进入人工复核，不调 VLM。"""
        return self.proposal_confidence <= confidence < self.review_confidence

    def is_high_confidence_accept(self, class_name: str, confidence: float) -> bool:
        """是否为高置信直接接受: conf ≥ T_a，且不属于强制复核类别。"""
        canonical = canonicalize_category_name(class_name)
        accept_threshold = self.accept_thresholds.get(canonical, self.accept_confidence)
        return canonical not in self.review_categories and confidence >= accept_threshold
