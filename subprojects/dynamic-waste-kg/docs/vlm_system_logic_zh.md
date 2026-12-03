# YOLO—Qwen—知识图谱当前统一逻辑

版本：2026-09-25  
状态：当前主线

本文只说明当前运行与论文主线。历史“VLM抽取离散属性—KG原型评分—加权融合”方案保留在实验文档中，用于方法演化追溯，不再作为现行接口。

## 1. 模块职责

```text
YOLO11n-seg
  -> 发现候选、生成实例掩膜、提出10类Top-1及置信度
  -> 三阈值路由
  -> 中置信候选由Qwen独立判断Top-1类别
  -> Python只比较Qwen Top-1与YOLO Top-1
  -> 结果写入三层知识图谱
```

- YOLO负责定位、掩膜和初始分类。
- Qwen只复核中置信候选的类别语义，不生成或修正掩膜。
- Python完成阈值路由、响应校验和Top-1一致裁决。
- KG保存类别先验、当前实例状态和可追溯事件，不充当分类器。
- Qwen不自动改类；不一致、`unknown`或无效响应均进入人工复核。

## 2. 当前类别与模型

正式10类为：

```text
mineral_aggregate, tile, wood, gypsum_board, foam,
metal, soft_plastic, hard_plastic, paperboard, glass
```

历史`concrete`、`brick`和InstSeg宽口径`aggregate`统一映射为`mineral_aggregate`。`unknown`是短期复核状态，不是YOLO训练类别或第11个长期类别。

当前感知前端为完整标注模型C的`best.pt`，SHA-256：

```text
76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
```

模型C保持YOLO11n-seg结构，以模型A为初始化，使用公开回放和实验室训练数据混合微调。公开test Mask mAP50–95为0.6852，实验室test为0.9237；实验室集较小且不含`gypsum_board`，不能据此宣称跨新环境普适迁移。

## 3. 三阈值路由

当前冻结工作点：

\[
(T_p,T_r,T_a)=(0.02,0.40,0.80).
\]

对YOLO置信度\(C_i\)：

\[
R(C_i)=
\begin{cases}
\text{discarded}, & C_i<T_p,\\
\text{review\_required}, & T_p\le C_i<T_r,\\
\text{VLM review}, & T_r\le C_i<T_a,\\
\text{accepted}, & C_i\ge T_a.
\end{cases}
\]

`Tp`由公开val和实验室val的类别无关Mask IoU≥0.50定位召回约束确定；`Ta`取高置信YOLO直接分支达到95%开发精度目标的最低候选点；固定`Ta`后，`Tr`取VLM Top-1一致确认分支达到95%开发精度目标的最低候选点。阈值绑定模型C、640输入、NMS IoU 0.70和`max_det=300`，不是跨模型常数。

## 4. Qwen输入、输出与采用规则

Qwen接收双图：带洋红标记的完整场景图和同一目标30%扩边的无标记裁剪图。请求不包含YOLO类别或置信度，只包含固定10类视觉参考。

当前新调用协议`pure_qwen_top1_v3`只允许：

```json
{
  "top_1_class": "wood",
  "top_2_class": "paperboard",
  "evidence_for_top_1": ["visible directional grain"],
  "evidence_against_top_1": []
}
```

令\(\hat c_i^V\)为Qwen Top-1，\(c_i^Y\)为YOLO Top-1：

\[
g_i=\mathbf 1(\hat c_i^V=c_i^Y),\qquad
z_i=\mathbf 1(C_i\ge T_a)+\mathbf 1(T_r\le C_i<T_a)g_i.
\]

只有\(z_i=1\)才自动接受，最终类别仍为YOLO原类别。VLM不同类别不能替换YOLO类别。框和掩膜始终来自YOLO。

## 5. 提示词版本的实验边界

阈值开发的700项验证缓存和独立test的400项真实调用使用历史V1五字段提示词；其`decision`字段在Top-1回放中被忽略。当前V3删除`decision`，采用规则保持Top-1一致，但提示词文本和响应schema已经变化。

因此：

- 现有独立test直接验证的是“V1实际响应＋Top-1一致裁决”；
- 它不能被描述成V3提示词已经完成400项独立验证；
- 新实验应记录`prompt_version`与请求哈希；V3正式替换前应做固定样本配对回归。

协议全文见[V3提示词](../paper_experiments/protocols/mineral10_pure_qwen_v3/prompt.md)，历史调用见[V1提示词](../paper_experiments/protocols/mineral10_pure_qwen_v1/prompt.md)。

## 6. 已有证据可以支持什么

独立公开test的中置信样本显示：定位有效且被Qwen接受时，语义接受精度估计为94.37%；但同自动输出量下，相对纯YOLO的正确结果增量95%区间跨0。因而当前可支持：

> 选择性Qwen能够对定位有效的中置信候选形成高可靠语义确认，并减少对全部候选调用大模型的需求。

当前不能支持：

- Qwen提高了Mask mAP；
- YOLO＋Qwen端到端显著优于纯YOLO；
- 当前系统已经证明机械臂抓取成功或实时闭环运行。

## 7. KG写入

- `C<Tp`：不创建`ObjectInstance`。
- `Tp≤C<Tr`：创建候选实例，`recognition_status=review_required`。
- `Tr≤C<Ta`且Top-1一致：`vlm_consistency=agree`，状态为`accepted`，建立`CONFIRMED_AS`。
- Top-1不一致、`unknown`或无效响应：保留`CANDIDATE_OF`，进入`review_required`。
- `C≥Ta`：不调用VLM，直接接受YOLO类别。
- 只有人工`HumanReviewEvent.mark_unknown`才创建`UnknownSample`。

每次真实VLM调用写入`VLMReviewEvent`，保存模型、提示词版本、请求/响应有效性、Top-1/Top-2、证据、耗时、token和阈值。

## 8. 权威入口

- [当前研究基线](current_research_baseline_20260925_zh.md)
- [纯三阈值Qwen运行说明](pure_qwen_verification_zh.md)
- [三阈值完整取值过程](../paper_experiments/docs/three_threshold_selection_complete_20260924_zh.md)
- [独立公开test结果](../paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md)
- [选择性Qwen—KG接口](selective_qwen_kg_integration_zh.md)
- [知识图谱权威设计](knowledge_seed_zh.md)
