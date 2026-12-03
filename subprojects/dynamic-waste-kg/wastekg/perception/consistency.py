"""KG 原型逐维比对打分：VLM 证据 vs WasteCategory.visual_prototype。

系统分工（感知决策链路）:
    ① routing.py             YOLO 候选的不确定性路由
    ② evidence.py + llm/     VLM 证据提取 -- 只输出「观察到什么 + 证据多可靠」
    ③ core/knowledge_base    KG 类别视觉原型（知识约束，本模块的比对依据）
    ④ adjudication.py        程序化证据裁决（消费本模块的打分结果）
    ⑤ decision.py            双层融合决策表
    pipeline.py 负责把 ①-⑤ 串成完整链路并写入知识图谱。

数学定义:
    输入: VLM 提取的 7 维视觉属性 A = {a1, ..., a7} 及每维可靠性 R = {r1, ..., r7}
    原型: WasteCategory.visual_prototype P = {p1: [v1, v2, ...], ...}
    评分: 每个属性维度 i 的得分 s_i ∈ {1.0, 0.5, 0.0, NA}
        - 1.0: VLM 属性值 ∈ 原型值列表（完全一致）
        - 0.5: VLM 属性值与原型值列表中的值属于同一语义簇（部分一致）
        - 0.0: VLM 属性值 ∉ 原型值列表且不属于同一语义簇（不一致）
        - NA: 属性值为 unknown，或可靠性为 unobservable（无法判断）
    可靠性: r_i ∈ {high, medium, low, unknown}（VLM 自评 observability，两阶段提示词词表）
        - high         -> 得分全额计入（w=1.0）
        - medium       -> 得分 ×0.5 计入（半信任）
        - low          -> 得分 ×0.25 计入（弱线索）
        - unknown      -> 视为 NA（该维证据不可用）
        兼容旧版词表 certain|uncertain|unobservable（映射到 high|medium|unknown）
    一致性得分: Vic = Σ(w_i * s_i for non-NA) / (N - N_na)
    融合得分:   S_fusion = α * p_yolo + (1 - α) * Vic
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from wastekg.perception.evidence import (
    LEGACY_RELIABILITY_ALIASES,
    RELIABILITY_HIGH,
    RELIABILITY_UNKNOWN,
    RELIABILITY_UNOBSERVABLE,
    RELIABILITY_WEIGHTS,
)

# ── 7 维视觉属性键名 ──────────────────────────────────────────
VISUAL_ATTRIBUTE_KEYS: Tuple[str, ...] = (
    "dominant_color",
    "transparency",
    "glossiness",
    "surface_texture",
    "edge_fracture",   # reviewer.py 中可能返回 "edge_shape"
    "shape_form",      # reviewer.py 中可能返回 "shape_hint"
    "contamination_hint",
)

# reviewer.py 的键名 -> 标准键名映射
_ATTRIBUTE_KEY_ALIASES: Dict[str, str] = {
    "edge_shape": "edge_fracture",
    "shape_hint": "shape_form",
    "surface_condition": "contamination_hint",
}

# 标准键名 -> VLM 原始键名（可靠性字典按 VLM 原始键名存储，归一化时反查）
_RAW_KEY_FOR: Dict[str, str] = {std: raw for raw, std in _ATTRIBUTE_KEY_ALIASES.items()}
_RAW_KEY_FOR.setdefault("dominant_color", "dominant_color")
_RAW_KEY_FOR.setdefault("transparency", "transparency")
_RAW_KEY_FOR.setdefault("glossiness", "glossiness")
_RAW_KEY_FOR.setdefault("surface_texture", "surface_texture")

# ── VLM 提示词词表值 -> KG 原型词表值映射（两版词表兼容） ─────
# 两阶段提示词（V3）采用新词表；KG 原型(knowledge_base.visual_prototype)仍为旧词表。
# 此处把新词表值映射为原型可比对的等价值。
_VOCAB_VALUE_ALIASES: Dict[str, Dict[str, str]] = {
    "edge_fracture": {
        "smooth_edge": "blunt",
        "sharp_edge": "sharp",
        "flat_cut": "flat_broken",
        "broken_edge": "irregular_broken",
        "torn_edge": "torn",
        "folded_edge": "folded",
        "irregular_edge": "irregular_broken",
    },
    "contamination_hint": {
        "clean": "none",
        "dusty": "dust",
        "soil_contaminated": "soil",
        "mixed_contamination": "dust",
    },
    "shape_form": {
        "other": "unknown",  # "其他形状"无法归类，按 NA 处理
    },
}

# ── 语义簇定义（部分一致性判定）──────────────────────────────
# 同一簇内的值视为"部分一致"（得 0.5 分）
_SEMANTIC_CLUSTERS: Dict[str, List[List[str]]] = {
    "dominant_color": [
        ["white", "light_gray", "gray", "beige", "light_blue"],
        ["dark_gray", "black"],
        ["brown", "yellow_brown", "red_brown", "beige"],
        ["clear", "light_green", "light_blue"],
        ["silver", "rust_brown"],
    ],
    "transparency": [
        ["transparent", "translucent"],
        ["translucent", "opaque"],
    ],
    "glossiness": [
        ["low", "medium"],
        ["medium", "high"],
        ["high", "metallic"],
    ],
    "surface_texture": [
        ["rough", "granular"],
        ["smooth", "powdery"],
        ["fibrous", "wood_grain"],
        ["layered", "wrinkled", "grooved"],
        ["porous", "rough"],
    ],
    "edge_fracture": [
        ["sharp", "flat_broken"],
        ["blunt", "irregular_broken"],
        ["torn", "folded"],
        ["flat_broken", "layered_break"],
    ],
    "shape_form": [
        ["thin_plate", "sheet_like"],
        ["sheet_like", "film_like"],
        ["block_like", "irregular_chunk"],
        ["fragment", "irregular_chunk"],
        ["rod_like", "block_like"],
    ],
    "contamination_hint": [
        ["none", "dust"],
        ["dust", "soil"],
        ["paint_residue", "oil_like"],
    ],
}


# ── 程序化判定的关键维见 adjudication.py（CRITICAL_DIMENSIONS） ──


@dataclass(slots=True)
class ConsistencyResult:
    """视觉一致性评分结果。"""

    # 每个属性维度的得分: {key: 1.0 | 0.5 | 0.0 | None(NA)}
    attribute_scores: Dict[str, Optional[float]] = field(default_factory=dict)
    # 一致性得分 Vic ∈ [0, 1]（可靠性加权）
    visual_consistency_score: float = 0.0
    # 融合语义支持分数 S_fusion ∈ [0, 1]
    fusion_score: float = 0.0
    # VLM 原始属性（标准化键名后）
    normalized_attributes: Dict[str, str] = field(default_factory=dict)
    # 每维可靠性（标准化后）: {key: high|medium|low|unknown}
    evidence_reliability: Dict[str, str] = field(default_factory=dict)
    # 评分布尔摘要
    full_match_count: int = 0
    partial_match_count: int = 0
    mismatch_count: int = 0
    na_count: int = 0


def _normalize_reliability(
    raw_reliability: Optional[Dict[str, Any]],
    normalized_attributes: Dict[str, str],
) -> Dict[str, str]:
    """标准化 VLM 自评的可观察程度；缺失/非法维度按 high 处理（向后兼容旧数据）。

    词表: high|medium|low|unknown（两阶段提示词 observability）
          兼容旧版 certain|uncertain|unobservable（先经 LEGACY_RELIABILITY_ALIASES 映射）
    注意: 回退值必须是 RELIABILITY_HIGH（而非旧词表 "certain"）--
    adjudication 判定关键维矛盾时比较的正是 "high"，两个模块必须共用同一词表。
    """
    result: Dict[str, str] = {}
    for key in VISUAL_ATTRIBUTE_KEYS:
        # 可靠性字典可能按 VLM 原始键名（edge_shape/shape_hint/...）存储，
        # 先经 _RAW_KEY_FOR 反查，再按标准键名兜底。
        raw = raw_reliability.get(_RAW_KEY_FOR.get(key, key)) if raw_reliability else None
        if raw is None and raw_reliability:
            raw = raw_reliability.get(key)
        if isinstance(raw, dict):
            value = str(raw.get("reliability", raw.get("observability", ""))).strip().lower()
        else:
            value = str(raw or "").strip().lower()
        value = LEGACY_RELIABILITY_ALIASES.get(value, value)
        if value in RELIABILITY_WEIGHTS:
            result[key] = value
        else:
            result[key] = RELIABILITY_HIGH
    return result


def _normalize_attribute_key(key: str) -> str:
    """将 reviewer.py 返回的键名映射到标准键名。"""
    return _ATTRIBUTE_KEY_ALIASES.get(key, key)


def _build_allowed_vocab() -> Dict[str, frozenset]:
    """构建每维合法值集合: 两版提示词词表 ∪ KG 原型值 ∪ 语义簇值 ∪ {unknown}。

    用途: VLM 越界输出（词表外值）视为无效证据(NA)，既不支持也不矛盾 --
    程序只能对受控词表内的证据打分（协议违规的证据不可信）。
    """
    from wastekg.core.knowledge_base import DEFAULT_CATEGORY_SPECS

    vocab: Dict[str, set] = {key: {"unknown"} for key in VISUAL_ATTRIBUTE_KEYS}
    for spec in DEFAULT_CATEGORY_SPECS:
        for key, values in spec.visual_prototype.items():
            vocab.setdefault(key, {"unknown"}).update(values)
    for key, clusters in _SEMANTIC_CLUSTERS.items():
        vocab.setdefault(key, {"unknown"}).update(v for cluster in clusters for v in cluster)
    for key, values in _VOCAB_VALUE_ALIASES.items():
        vocab.setdefault(key, {"unknown"}).update(values)
        vocab[key].add(key)  # 防御: 维度名自身也放行（个别原型直接用维度名作值）
    return {key: frozenset(values) for key, values in vocab.items()}


_ALLOWED_VOCAB: Dict[str, frozenset] = _build_allowed_vocab()


def _normalize_attributes(raw_attrs: Dict[str, Any]) -> Dict[str, str]:
    """标准化 VLM 返回的视觉属性字典。

    1. 键名映射（edge_shape -> edge_fracture、surface_condition -> contamination_hint 等）
    2. 值转小写字符串
    3. 词表值映射（新词表值 -> KG 原型旧词表值，如 sharp_edge -> sharp）
    4. 词表外值 -> unknown（无效证据 NA，不参与支持/矛盾判定）
    5. 只保留 7 个标准维度
    """
    normalized: Dict[str, str] = {}
    for key, value in raw_attrs.items():
        std_key = _normalize_attribute_key(key)
        if std_key not in VISUAL_ATTRIBUTE_KEYS:
            continue
        std_value = str(value).strip().lower() if value else "unknown"
        # 词表值映射（两版词表兼容）
        std_value = _VOCAB_VALUE_ALIASES.get(std_key, {}).get(std_value, std_value)
        # 词表外值 -> 无效证据（NA）
        if std_value not in _ALLOWED_VOCAB.get(std_key, frozenset({"unknown"})):
            std_value = "unknown"
        normalized[std_key] = std_value
    # 确保所有 7 个维度都有值（缺失的填 "unknown"）
    for k in VISUAL_ATTRIBUTE_KEYS:
        if k not in normalized:
            normalized[k] = "unknown"
    return normalized


def _is_na(value: str) -> bool:
    """判断属性值是否为 NA（无法判断）。"""
    return value in ("", "unknown", "none", "null", "n/a")


def _find_cluster(attr_key: str, value: str, prototype_values: List[str]) -> bool:
    """检查 value 和 prototype_values 中的任一值是否属于同一语义簇。

    返回 True 表示"部分一致"（0.5 分）。
    """
    clusters = _SEMANTIC_CLUSTERS.get(attr_key, [])
    for cluster in clusters:
        value_in_cluster = value in cluster
        prototype_in_cluster = any(pv in cluster for pv in prototype_values)
        if value_in_cluster and prototype_in_cluster:
            return True
    return False


def _score_attribute(attr_key: str, vlm_value: str, prototype_values: List[str]) -> Optional[float]:
    """对单个属性维度评分。

    Returns:
        1.0: 完全一致（VLM 值 ∈ 原型值列表）
        0.5: 部分一致（同一语义簇）
        0.0: 不一致
        None: NA（VLM 值为 unknown）
    """
    if _is_na(vlm_value):
        return None  # NA

    # 完全一致
    if vlm_value in prototype_values:
        return 1.0

    # 部分一致（同一语义簇）
    if _find_cluster(attr_key, vlm_value, prototype_values):
        return 0.5

    # 不一致
    return 0.0


def compute_visual_consistency(
    vlm_attributes: Dict[str, Any],
    visual_prototype: Dict[str, List[str]],
    yolo_confidence: float,
    alpha: float = 0.6,
    evidence_reliability: Optional[Dict[str, Any]] = None,
) -> ConsistencyResult:
    """计算可靠性加权的视觉一致性得分 Vic 和融合语义支持分数 S_fusion。

    数学公式:
        Vic = Σ(w_i * s_i for non-NA) / (N - N_na),  w_i = 1(certain) | 0.5(uncertain)
        S_fusion = α * p_yolo + (1 - α) * Vic

    Args:
        vlm_attributes: VLM 提取的视觉属性字典
        visual_prototype: WasteCategory.visual_prototype（KG 知识约束）
        yolo_confidence: YOLO 置信度 p_yolo
        alpha: 融合权重 α ∈ [0, 1]，默认 0.6
        evidence_reliability: VLM 自评的每维可靠性 {dim: certain|uncertain|unobservable}
            缺失时全部按 certain 处理（向后兼容旧数据）

    Returns:
        ConsistencyResult: 各维度得分、Vic、S_fusion、可靠性快照
    """
    normalized = _normalize_attributes(vlm_attributes)
    reliability = _normalize_reliability(evidence_reliability, normalized)
    attribute_scores: Dict[str, Optional[float]] = {}

    full_match = 0
    partial_match = 0
    mismatch = 0
    na_count = 0

    for key in VISUAL_ATTRIBUTE_KEYS:
        vlm_value = normalized.get(key, "unknown")
        prototype_values = visual_prototype.get(key, [])

        # visual_prototype 中没有定义该维度（如 contamination_hint）
        if not prototype_values:
            # 如果原型未定义此维度，不参与评分（视为 NA）
            attribute_scores[key] = None
            na_count += 1
            continue

        # 可靠性为 unknown/unobservable -> 强制 NA（该维证据不可用）
        if reliability[key] in (RELIABILITY_UNKNOWN, RELIABILITY_UNOBSERVABLE):
            attribute_scores[key] = None
            na_count += 1
            continue

        score = _score_attribute(key, vlm_value, prototype_values)
        attribute_scores[key] = score

        if score is None:
            na_count += 1
        elif score == 1.0:
            full_match += 1
        elif score == 0.5:
            partial_match += 1
        else:
            mismatch += 1

    # 计算 Vic: 分母扣除 NA; 分子按可靠性加权
    valid_count = len(VISUAL_ATTRIBUTE_KEYS) - na_count
    if valid_count > 0:
        weighted_sum = 0.0
        for key, score in attribute_scores.items():
            if score is None:
                continue
            weight = RELIABILITY_WEIGHTS[reliability[key]]
            weighted_sum += weight * score
        vic = weighted_sum / valid_count
    else:
        vic = 0.0  # 全部 NA 时，Vic = 0

    # 融合得分: S_fusion = α * p_yolo + (1 - α) * Vic
    alpha = max(0.0, min(1.0, alpha))
    fusion_score = alpha * yolo_confidence + (1.0 - alpha) * vic

    return ConsistencyResult(
        attribute_scores=attribute_scores,
        visual_consistency_score=round(vic, 4),
        fusion_score=round(fusion_score, 4),
        normalized_attributes=normalized,
        evidence_reliability=reliability,
        full_match_count=full_match,
        partial_match_count=partial_match,
        mismatch_count=mismatch,
        na_count=na_count,
    )

