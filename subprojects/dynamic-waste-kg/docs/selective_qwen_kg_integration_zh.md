# 选择性 Qwen 与三层知识图谱接口

版本：2026-09-25  
状态：当前主线

## 1. 这部分解决什么问题

当前知识图谱不再承担“用属性规则重新分类”的职责。它接收已经完成三阈值路由的 YOLO/Qwen 结果，并完成三件事：

1. 保存长期类别知识，如风险、易碎性、抓取先验和默认处理策略；
2. 保存当前场景中每个候选实例的识别状态及 YOLO/VLM 证据；
3. 向后续任务规划提供可查询、可审计的状态，而不是直接生成机械臂动作。

因此，KG 本身不会提高 mAP，也不能被描述成另一个分类器。它解决的是识别结果进入规划前的状态一致性、证据溯源和安全门控问题。

## 2. 当前视觉输入

第 \(i\) 个 YOLO11-seg 候选为：

\[
D_i=(B_i,M_i,c_i,C_i),
\]

其中 \(B_i\) 为边界框，\(M_i\) 为实例掩膜，\(c_i\) 为10类中的 YOLO Top-1 类别，\(C_i\in[0,1]\) 为置信度。当前冻结阈值为：

\[
(T_p,T_r,T_a)=(0.02,0.40,0.80).
\]

路由函数定义为：

\[
R(C_i)=
\begin{cases}
\text{discarded}, & C_i<T_p,\\
\text{review\_required}, & T_p\le C_i<T_r,\\
\text{vlm\_review}, & T_r\le C_i<T_a,\\
\text{accepted}, & C_i\ge T_a.
\end{cases}
\]

只有 \(C_i\ge T_p\) 的候选可以创建 `ObjectInstance`。这避免把极弱候选写入图谱并污染短期场景状态。

## 3. VLM 复核语义

在 \([T_r,T_a)\) 内，Qwen 接收两张图：带洋红目标定位标记的原图，以及适度扩充的无标记目标裁剪。提示词不提供 YOLO 类别和置信度。VLM 输出：

```json
{
  "top_1_class": "wood",
  "top_2_class": "paperboard",
  "evidence_for_top_1": ["visible directional grain", "splintered edge"],
  "evidence_against_top_1": []
}
```

程序定义一致性状态：

\[
A_i=
\begin{cases}
\text{agree}, & \hat c_i^{V}=c_i,\\
\text{unknown}, & \hat c_i^{V}=\text{unknown},\\
\text{disagree}, & \hat c_i^{V}\ne c_i\land \hat c_i^{V}\ne\text{unknown},\\
\text{invalid}, & \text{调用失败或响应不满足 schema}.
\end{cases}
\]

最终状态为：

\[
S_i=
\begin{cases}
\text{accepted}, & C_i\ge T_a,\\
\text{accepted}, & T_r\le C_i<T_a\land A_i=\text{agree},\\
\text{review\_required}, & \text{其他保留候选}.
\end{cases}
\]

这里没有加权融合分数，也没有 VLM 自报置信度。VLM 只能确认 YOLO 原类别；`disagree`、`unknown` 和 `invalid` 都进入人工复核，不能直接产生新类别或 `UnknownSample`。

## 4. 写入三层图谱的规则

### 4.1 长期知识层

节点：`WasteCategory`。

当前10类为：

```text
mineral_aggregate, tile, wood, gypsum_board, foam,
metal, soft_plastic, hard_plastic, paperboard, glass
```

每类保存风险、易碎性、抓取先验和默认处理策略。历史 `visual_prototype` 和 `visual_conflicts` 暂保留用于复现实验，但当前 V3 路径不读取，也不传给 VLM。

### 4.2 短期记忆层

节点：`Scene`、`ObjectInstance`、`UnknownSample`、`UnknownCluster`。

每个保留候选首先建立：

```text
(Scene)-[:CONTAINS]->(ObjectInstance)
(ObjectInstance)-[:CANDIDATE_OF]->(WasteCategory)
```

当状态为 `accepted` 时才增加：

```text
(ObjectInstance)-[:CONFIRMED_AS]->(WasteCategory)
```

当状态为 `review_required` 时，只保留候选关系，不建立确认关系。只有人工事件 `mark_unknown` 才会创建：

```text
(ObjectInstance)-[:RECORDED_AS]->(UnknownSample)
```

### 4.3 事件日志层

每个候选创建 `DetectionEvent`。只有真实发生了 VLM 调用，才创建 `VLMReviewEvent`。当前事件保存：

```text
protocol_version, model_name, prompt_version, response_valid,
top_1_class, top_2_class,
evidence_for_top_1, evidence_against_top_1,
agreement, reason,
latency_ms, input_tokens, output_tokens,
thresholds
```

这使论文中的准确性、调用比例、响应时间和 token 消耗可以回溯到具体实例，而不是只保存一个最终类别。

## 5. 一个场景中的状态示例

假设同一场景有三个候选：

| 实例 | YOLO 类别/置信度 | VLM Top-1 | 结果 | 图谱关系 |
| --- | --- | --- | --- | --- |
| A | `wood / 0.91` | 未调用 | `accepted` | `CANDIDATE_OF wood` + `CONFIRMED_AS wood` |
| B | `metal / 0.62` | `metal` | `accepted, agree` | `CANDIDATE_OF metal` + `CONFIRMED_AS metal` + VLM事件 |
| C | `foam / 0.57` | `hard_plastic` | `review_required, disagree` | 仅 `CANDIDATE_OF foam` + VLM事件 |

实例 C 不会自动变成 `hard_plastic`，也不会自动变成 `unknown`。人工确认后再通过 `HumanReviewEvent` 建立最终类别关系，或明确标记为未知。

## 6. 当前代码入口

```text
wastekg/perception/pure_qwen_verifier.py
    三阈值路由、V3响应校验和Top-1一致性决策

wastekg/interfaces/selective_qwen.py
    把决策、几何引用和VLM调用审计信息转换为VisionDetection

wastekg/interfaces/contracts.py
    把VisionPacket转换为Observation

wastekg/graph/store.py
    创建Scene、ObjectInstance、关系和事件
```

核心调用示例：

```python
from wastekg import VLMCallAudit, selective_qwen_to_vision_detection
from wastekg.perception.pure_qwen_verifier import Thresholds

detection = selective_qwen_to_vision_detection(
    temp_id="obj_01",
    yolo_class_name="metal",
    yolo_confidence=0.62,
    thresholds=Thresholds(tp=0.02, tr=0.40, ta=0.80),
    response={
        "top_1_class": "metal",
        "top_2_class": "hard_plastic",
        "evidence_for_top_1": ["folded reflective sheet edge"],
        "evidence_against_top_1": [],
    },
    call_audit=VLMCallAudit(
        model_name="qwen",
        attempted=True,
        latency_ms=1380.0,
        input_tokens=820,
        output_tokens=46,
    ),
    mask_ref="masks/obj_01.png",
    crop_ref="crops/obj_01.jpg",
)
```

函数返回 `None` 时表示低于 \(T_p\)，调用方不得把该候选放入 `VisionPacket`。

## 7. 当前完成边界与下一步

当前已经完成感知结果到内存图谱的统一语义和单元测试。尚未把某一组真实实验室动作前后图片批量导入图谱，也未证明机械臂抓取成功。

下一步应选一组“动作前图像—人工拿走一个物体—动作后图像”，先离线生成两个 `Scene`，验证：

1. 每个场景的实例和类别关系是否正确；
2. 被移除目标是否能由前后图像差异和人工动作记录对应；
3. 事件是否完整记录“检测—复核—人工确认—场景更新”；
4. 规划接口是否只读取 `accepted` 且策略允许的候选。

该离线实验是接入真实机械臂之前的状态管理验证，不应写成真实抓取闭环实验。
