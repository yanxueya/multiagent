"""VLM 证据契约：证据结果模型与证据提取器协议。

系统分工（感知决策链路）:
    ① routing.py        YOLO 候选的不确定性路由（三阈值 + 风险类强制复核）
    ② 本模块 + llm/      VLM 证据提取 -- 只输出「观察到什么 + 证据多可靠」，不做类别判定
    ③ core/knowledge_base KG 类别视觉原型（知识约束）
    ④ adjudication.py    程序化证据裁决（关键维规则 + 可靠性加权）
    ⑤ decision.py        双层融合决策表
    pipeline.py 负责把 ①-⑤ 串成完整链路并写入知识图谱。

VLM 是证据提取器而非分类器:
    - ReviewResult.evidence_reliability 记录每维证据的可靠性自评
    - decision == "evidence_only" 表示 VLM 仅返回证据；
      支持/冲突的判定由 adjudication.judge_evidence_support 用 KG 原型程序化完成
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol

# ── 证据可靠性等级 ────────────────────────────────────────────
# VLM 自评的每维证据可观察程度（observability，两阶段提示词词表）；
# 兼容旧版词表 certain/uncertain/unobservable（映射到 high/medium/unknown）。
RELIABILITY_HIGH = "high"                # 图像中清晰可见
RELIABILITY_MEDIUM = "medium"            # 可观察但受距离/光照/遮挡/分辨率影响
RELIABILITY_LOW = "low"                  # 仅能看到很弱的线索
RELIABILITY_UNKNOWN = "unknown"          # 无法可靠观察 -> 该维证据不可用(NA)
# 旧版词表（向后兼容）
RELIABILITY_CERTAIN = "certain"
RELIABILITY_UNCERTAIN = "uncertain"
RELIABILITY_UNOBSERVABLE = "unobservable"

# 可靠性 -> 信任权重（consistency 打分使用）
RELIABILITY_WEIGHTS: Dict[str, float] = {
    RELIABILITY_HIGH: 1.0,
    RELIABILITY_MEDIUM: 0.5,
    RELIABILITY_LOW: 0.25,
    RELIABILITY_UNKNOWN: 0.0,
    # 旧版映射
    RELIABILITY_CERTAIN: 1.0,
    RELIABILITY_UNCERTAIN: 0.5,
    RELIABILITY_UNOBSERVABLE: 0.0,
}

# 旧版可靠性 -> 新版等价（consistency 归一化使用）
LEGACY_RELIABILITY_ALIASES: Dict[str, str] = {
    RELIABILITY_CERTAIN: RELIABILITY_HIGH,
    RELIABILITY_UNCERTAIN: RELIABILITY_MEDIUM,
    RELIABILITY_UNOBSERVABLE: RELIABILITY_UNKNOWN,
}


@dataclass(slots=True)
class ReviewResult:
    """VLM 复核结果（证据载体）。

    职责边界: VLM 是证据提取器，不是分类器。
    - visual_attributes + evidence_reliability 是核心输出（观察到什么 + 多可靠）
    - decision == "evidence_only" 表示 VLM 仅返回证据，支持/冲突判定由
      程序 + KG 原型完成（adjudication.judge_evidence_support）
    - 旧版 reviewer 可能直接返回 support/conflict/insufficient（legacy 路径兼容）
    """

    class_name: str
    confidence: float
    risk_hint: str = "unknown"
    reason: str = ""
    need_human_review: bool = False
    consistency_status: str = "not_checked"
    consistency_score: float = 0.0
    visual_attributes: Dict[str, Any] = field(default_factory=dict)
    # 每维证据可观察程度: {dim: high|medium|low|unknown}
    evidence_reliability: Dict[str, Any] = field(default_factory=dict)
    # 新有符号协议的离散可观察程度 {field: 0|0.5|1}。它不是正确率。
    attribute_observability: Dict[str, Any] = field(default_factory=dict)
    # VLM 第二阶段逐维假设检验关系: {dim: support|conflict|unknown}（证据存档，
    # 不参与程序得分计算 -- 得分由程序按 KG 原型比对得到）
    attribute_relations: Dict[str, Any] = field(default_factory=dict)
    # VLM 整体证据意见 support|mixed|insufficient|conflict（仅存档，不参与程序决策）
    vlm_overall_evidence: str = ""
    # VLM 指出的易混淆类别（存档，供人工复核参考）
    possible_confusing_classes: List[str] = field(default_factory=list)
    # ``legacy`` preserves compatibility with the initial text-only reviewer.
    decision: str = "legacy"
    # Versioned blind-attribute protocol; defaults preserve historical adapters.
    protocol_version: str = ""
    target_status: str = ""
    structure_cues: Dict[str, Any] = field(default_factory=dict)
    attribute_evidence: Dict[str, str] = field(default_factory=dict)
    call_audit: Dict[str, Any] = field(default_factory=dict)


class LightweightReviewer(Protocol):
    """证据提取器协议：任意 VLM 后端实现此协议即可接入链路。"""

    def review(
        self,
        crop_or_image_ref: Any,
        *,
        yolo_class_name: str,
        yolo_confidence: float,
        allowed_classes: List[str],
    ) -> ReviewResult:
        ...
