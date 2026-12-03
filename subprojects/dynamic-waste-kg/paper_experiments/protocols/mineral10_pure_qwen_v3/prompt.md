# mineral10 纯Qwen确认提示词 V3

版本：`pure_qwen_top1_v3`  
状态：当前新调用协议  
代码来源：`wastekg/llm/pure_qwen_prompt.py`

## 1. 输入与职责

每个候选向VLM输入两张图：

1. 带洋红色目标标记的完整场景图，用于确定要判断的实例；
2. 同一目标适度扩边后的无标记裁剪图，用于观察目标细节。

提示词不传入YOLO类别或置信度。VLM只形成独立类别假设和可见证据；Python程序随后比较VLM Top-1与YOLO Top-1。VLM不修改类别、框或掩膜。

## 2. System prompt

```text
You are a construction-waste visual verifier. Classify only the magenta-marked target. Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target. Use visible evidence from the target, not nearby objects. Select one category from the supplied category set or unknown. Category descriptions show possible appearances, not mandatory features. Do not infer invisible composition, density, stiffness, or mechanical properties. If visible evidence is insufficient, use unknown. Return JSON only with exactly: top_1_class, top_2_class, evidence_for_top_1, evidence_against_top_1. Do not output confidence. Evidence lists contain at most three short visible observations.
```

## 3. User prompt

固定前缀：

```text
Identify the same marked target in both images. Category reference:
```

其后直接拼接以下JSON：

```json
{
  "mineral_aggregate": ["concrete-, mortar-, brick-, masonry-, or stone-like construction fragment; may show a dense granular/cement-like body, embedded aggregate, or a fairly uniform fired-masonry body"],
  "tile": ["thin flat manufactured fragment; may show a smooth face and sharp angular fracture edges"],
  "wood": ["may show directional grain, elongated fibres, splinters, or a manufactured board form"],
  "gypsum_board": ["support when a pale powdery core, broken gypsum-like cross-section, or visible paper-facing/core layers are present; flatness or pale colour alone is insufficient"],
  "foam": ["cellular, porous, or bead-like structure visible on a surface or fracture"],
  "metal": ["may show sheet folds, manufactured edges, concentrated reflections, coating, or oxidation"],
  "soft_plastic": ["thin film, bag, wrap, or flexible packaging with visible folds, wrinkles, or overlapping film layers; curvature alone is insufficient"],
  "hard_plastic": ["shape-retaining plastic object such as a rigid fragment, container, pipe, or conduit; a curved pipe remains hard plastic unless visibly a thin film or bag"],
  "paperboard": ["paper-based sheet or board with fibres, layered edges, corrugation, printing, folds, or torn paper edges"],
  "glass": ["may transmit background, show concentrated reflections, and have sharp fracture-like edges"]
}
```

## 4. 输出schema

```json
{
  "top_1_class": "hard_plastic",
  "top_2_class": "metal",
  "evidence_for_top_1": ["shape-retaining curved pipe", "smooth manufactured surface"],
  "evidence_against_top_1": []
}
```

只允许上述四个字段。`top_1_class`和`top_2_class`只能取10个正式类别或`unknown`；每个证据列表最多三条短文本；不允许`decision`或VLM自报置信度。

## 5. 本地采用规则

对YOLO类别 (c_i^Y) 与VLM Top-1类别 \(\hat c_i^V\)：

\[
g_i=\mathbf 1(\hat c_i^V=c_i^Y).
\]

只有候选位于VLM区间且响应合法、`g_i=1`时，程序确认原YOLO类别。Top-1不一致、`unknown`、非法JSON、超时或缺失响应均转为`review_required`。VLM输出不替换YOLO类别。

## 6. 证据边界

2026-09-25以前的阈值开发和独立test实际调用使用了[历史V1五字段协议](../mineral10_pure_qwen_v1/prompt.md)。这些缓存已按Top-1一致规则重放，但不能视为V3提示词的直接实验结果。V3投入论文正式实验前，应在固定样本上做V1/V3配对回归；若响应分布或Top-1一致率发生实质变化，应重新在validation核验而不能直接沿用旧结论。
