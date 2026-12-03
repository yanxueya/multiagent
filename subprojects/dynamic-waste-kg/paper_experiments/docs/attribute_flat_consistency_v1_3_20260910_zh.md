# 扁平属性协议与统一一致性裁决 v1.3

> **历史协议**：本协议已完成3次真实调用，但已由[五字段有符号视觉一致性](signed_consistency_v1_zh.md)取代。保留本文只为复现实验，不能作为当前提示词或评分依据。

## 1. 当前决定

VLM 只观察指定实例，不输出类别，也不直接修改 YOLO 结果。输入仍为同一范围的两张图：图 1 为无标记裁剪，用于读取外观；图 2 为带洋红色定位标记的同范围裁剪，用于指出关注目标。每个目标调用一次 VLM。

响应改为固定的扁平字段。7 个视觉属性与 6 个结构线索均写成：

```text
[value, observability, evidence]
```

三个位置分别保存受控词表值、可观察性和不超过 30 个汉字的局部依据。因此，结构更浅，但没有删除审计信息。

结构线索只允许 `present` 或 `unknown`。`absent` 已取消：未看到、未暴露和看不清均记为 `unknown`，程序不能把“没有观察到”误当作“观察到不存在”。

## 2. 统一一致性分数

11 个类别使用同一公式和同一数量的规则条件。类别 c 的三个正证据条件组成集合 D_c。对条件 i，VLM 输出值 a_i 和可观察性 o_i；类别知识给出允许值集合 A_ic。定义：

```text
r(o_i) = 1.00 (high), 0.50 (medium), 0.25 (low), 0 (unknown)
m_ic   = 1[a_i ∈ A_ic]
C_c    = (1 / |D_c|) Σ_{i∈D_c} r(o_i)m_ic,  |D_c| = 3
```

`C_c` 是一个 0 到 1 的正证据一致性分数。固定分母为 3，因此不可观察条件贡献 0 并降低总分，不会因为只观察到一个吻合属性就得到满分。所有类别同样使用三个条件，分数可在同一尺度下比较。

当前候选门槛暂设为 0.80。其离散含义清楚：三个高可靠吻合得到 1.00；两个高可靠加一个中可靠吻合得到 0.8333，可以越过门槛；只有两个高可靠吻合得到 0.6667，不能越过门槛。程序仅在最高分唯一且不低于 0.80 时输出 `supported`；并列最高输出 `ambiguous`；最高分不足则输出 `insufficient`。

0.80 目前是冻结的 pilot 候选值，不是已经从测试集调出的最优阈值。正式数值只能在开发/验证样本上确定，之后锁定并在独立测试集报告，不能用测试集反复调参。

## 3. 规则表示

每类均为三个可审计条件：

|类别|条件 1|条件 2|条件 3|
|---|---|---|---|
|concrete|embedded_aggregate=present|shape_form∈{irregular_chunk, block_like}|surface_texture∈{rough, granular}|
|brick|surface_texture∈{porous, rough}|shape_form∈{block_like, fragment}|glossiness=low|
|tile|surface_body_contrast=present|shape_form=thin_plate|surface_texture=smooth|
|wood|parallel_grain=present|surface_texture=fibrous|edge_fracture∈{torn_edge, broken_edge}|
|gypsum_board|facing_core_layers=present|surface_texture=powdery|edge_fracture=layered_edge|
|foam|bead_or_cell_structure=present|surface_texture∈{porous, granular}|glossiness=low|
|metal|glossiness=high|edge_fracture=folded_edge|shape_form∈{sheet_like, rod_like}|
|soft_plastic|shape_form=film_like|surface_texture=wrinkled|transparency∈{transparent, translucent}|
|hard_plastic|surface_texture=smooth|shape_form∈{fragment, sheet_like, block_like}|glossiness∈{medium, high}|
|paperboard|corrugated_core=present|surface_texture=fibrous|edge_fracture=torn_edge|
|glass|transparency∈{transparent, translucent}|surface_texture=smooth|edge_fracture=sharp_edge|

这张表是可复现实验假设，而不是先验真理。尤其是表面受污染、目标断面未暴露或塑料不透明时，规则可能不给出足够支持。pilot 应报告各类别覆盖率、唯一支持率、并列率和错误支持率，再决定是否修正规则。

## 4. 与 YOLO 和 KG 的关系

三个 YOLO 阈值只决定丢弃、人工复核、调用 VLM 或直接接受。进入 VLM 分支后，程序读取扁平属性，调用统一公式计算 11 个 `C_c`。类别规则可以由 KG 保存和提供，但实际集合匹配、求和、阈值比较和并列检测由确定性程序执行。

pilot 阶段把以下字段写入元数据：11 类得分、每个条件贡献、裁决状态、唯一支持类别或并列类别。即使出现唯一支持类别，也暂不覆盖 YOLO 类别，仍保持 `review_required`，以便先验证规则。这避免把尚未标定的 0.80 门槛悄悄变成线上自动决策。

KG 在这里的独立作用是保存版本化类别规则、实例证据、裁决结果和来源关系，支持查询与追溯。若准确率提高直接来自属性规则，应归因于“VLM 属性证据 + 程序化规则裁决”；仅当另行比较有无图谱状态、溯源或跨场景记忆时，才把相应系统收益归因于 KG。

## 5. 当前验证状态

- 新协议：`attribute_evidence_flat_v1_3`。
- 12 张已有图片、20 个目标已重新准备并通过本地完整性检查。
- 每个目标两张证据图，每个目标计划一次 VLM 调用。
- 本轮修改没有发起远程 VLM 请求。
- 解析、禁用 `absent`、统一打分、缺失证据惩罚、唯一最高/并列退避和双图盲输入均有自动测试。

正式调用前以提示词清单中的 SHA-256 为版本身份；改动提示词后必须新建版本，不能把不同提示词的结果混为同一实验。
