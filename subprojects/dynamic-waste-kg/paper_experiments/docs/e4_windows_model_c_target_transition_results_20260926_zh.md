# 模型C在E4单目标变化图像上的目标级状态更新结果

> **科学性审查修订（2026-09-26）：本页数值保留为事后诊断，不作为正式无人工干预性能。** 原始GT模板为空，本次类别参考与目标对应由助手目检整理，尚非用户或独立标注人员确认的GT。目标判定现已改为目标与对帧全部候选的直接最大IoU，不再受整图贪心分配顺序影响；修正后为16/17个方向事件、其中移除15/16、出现1/1。`003356`因对帧最大IoU为0.36518而不再判为移除。当前仍缺少“指定目标保持存在”的独立负例，不能据此声称自动动作判定准确率。12/14依赖重复候选选择，同一目标取最高置信重叠候选时按同一暂定参考变为10/14（仅敏感性检查）。详见[科学研究范式审查](research_paradigm_audit_20260926_zh.md)。本页“已确认”“人工类别”等旧措辞应按此处的暂定目检参考理解。

实验日期：2026-09-26  
证据范围：固定相机、人工单目标变化、RGB二维实例分割；不包含机械臂执行、深度信息或ROS2遥测。

## 1. 实验问题

本实验不再要求动作后整张图的检测候选数严格减少1。候选阈值 \(T_p=0.02\) 的用途是尽量保留候选，因此整图中会出现低置信噪声、同一物体的跨类别重复掩膜，以及遮挡解除造成的掩膜形状变化。把这些现象都计为动作失败，会混淆两个不同问题：

1. 已知动作目标在动作后是否仍然存在；
2. 场景中所有非目标候选是否完全稳定。

当前一次只人工移除一个物体，未来机械臂执行时动作规划器也会预先给出`target_instance_id`。因此，正式判据改为**目标条件下的动作后重观测**：只判断已知动作目标能否在下一帧找到几何对应实例，其余候选作为场景诊断，不决定该目标是否被移除。

## 2. 数据、模型与冻结参数

- 原始目录：`E:\博论相关\test_my\windows_e4_capture`；
- 17组固定视角图像对，均为640×480 RGB图；
- 16组按保存顺序为单对象移除，1组为单对象出现的方向性对照；
- 当前冻结模型C权重SHA-256：`76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79`；
- 输入尺寸640，候选阈值0.02，NMS IoU 0.70，`max_det=300`；
- 前后帧关联使用掩膜优先IoU，关联阈值 \(\tau_m=0.30\)；
- 三阈值路由保持 \(T_p=0.02,T_r=0.40,T_a=0.80\)。

34张图与项目数据集的41,111张图进行SHA-256精确重复检查，仅发现首组C0图的两个副本，且都在`predict_only`目录，不属于train/val/test。该检查排除了字节级数据泄漏，但这些图仍来自同一实验室短时采集，不能解释为跨场景独立样本。

## 3. 目标级判定方法

### 3.1 几何关联

动作前目标掩膜为 \(M_i^0\)，动作后第 \(j\) 个候选掩膜为 \(M_j^1\)。掩膜重叠定义为：

\[
\operatorname{IoU}_{ij}=\frac{|M_i^0\cap M_j^1|}{|M_i^0\cup M_j^1|}.
\]

整图候选仍可通过一对一关联用于场景诊断，但**已知动作目标的状态判定不依赖整图贪心分配**。对移除目标，直接计算该目标与动作后全部候选的最大几何重叠；对出现目标则交换前后帧。关联不要求类别一致，因为同一物理对象的类别预测可能变化。

对移除目标，目标级转移指示量为：

\[
z_i=\mathbb{1}\!\left(\max_j \operatorname{IoU}_{ij}<\tau_m\right),
\]

其中 \(z_i=1\)表示对帧没有候选达到阈值，因而产生移除候选事件。该式消除了无关候选竞争造成的分配伪差异，但漏检、遮挡、掩膜漂移仍会造成假移除，因此事件必须表述为重观测证据，而不是物理抓取成功的充分证明。

### 3.2 目标对应来源

由于原始`ground_truth_template.csv`为空，当前`target_instance_id`由前后图目检并与YOLO目标掩膜对应。它模拟未来动作规划器提供的已知目标ID，因此结果应表述为**人工目标对应条件下的状态转移检测**，不能表述为系统自动发现了被移除对象。

### 3.3 重复语义假设诊断

对同一帧内目标候选 \(i\) 与其他候选 \(k\)，若

\[
\operatorname{IoU}(M_i,M_k)\ge0.50,
\]

则记为同一空间目标的重叠候选。该统计用于发现跨类别重复掩膜，不作为三阈值中的第四个在线门控阈值。知识状态中应把它们视为一个物理实例的多个语义假设，而不是多个可抓取对象。

## 4. 结果

|指标|分子/分母|结果|解释|
|---|---:|---:|---|
|全部目标方向事件|16/17|94.12%|含15个移除和1个出现事件；条件是目标已人工对应|
|移除目标转移检出|15/16|93.75%|已知动作目标与C1全部候选的最大IoU低于0.30|
|出现方向对照|1/1|100.00%|已知出现目标与C0全部候选的最大IoU低于0.30；仅一个对照|
|暂定目检类别一致率|12/14|85.71%|3个类别未形成暂定参考，不进入分母；不作为独立GT准确率|
|\(T_p\)下存在重叠语义候选的目标|6/17|35.29%|包含低置信重复候选|
|\(T_r\)下仍存在重叠语义候选的目标|3/17|17.65%|中等以上置信度的跨类别重复掩膜|

三阈值路由分布为：

|路由|条件|目标数|比例|
|---|---|---:|---:|
|低置信人工/重拍处理|\(0.02\le p<0.40\)|2|11.76%|
|Qwen语义复核|\(0.40\le p<0.80\)|4|23.53%|
|YOLO直接接受|\(p\ge0.80\)|11|64.71%|

先前“整图恰好减少一个候选且不增加候选”的严格计数在16组移除图中只有5组满足。该值不是目标移除识别率，而是全场景候选完全稳定率；它主要受0.02候选噪声和跨类别重复掩膜影响。因此不再用它决定目标动作是否成功，但保留为前端稳定性诊断。

## 5. 错误分析

按当前暂定目检参考，两处语义不一致为：

1. `..._003229`：白色硬塑料圆管被识别为`tile`，置信度0.9569，进入YOLO直接接受区。该错误说明高置信度不能保证跨外观类别正确；当前三阈值只确认方案不会修正它。
2. `..._003408`：短白色硬塑料管被识别为`mineral_aggregate`，置信度0.5326，处于Qwen复核区。该样本可用于后续检验VLM是否能够拦截错误语义，但本报告尚未调用VLM，不能提前记为纠正成功。

在 \(T_r=0.40\) 以上仍有3个目标出现几乎重合的跨类别掩膜：

- `..._003122`：`paperboard` 0.7043 与 `wood` 0.6804，掩膜IoU 0.9824，人工类别为`wood`；
- `..._003653`：`wood` 0.5285 与 `tile` 0.4640，掩膜IoU 0.9916，人工类别为`wood`；
- `..._003818`：`tile` 0.6410 与 `mineral_aggregate` 0.6136，掩膜IoU 0.9906，人工类别为`mineral_aggregate`。

若简单执行“重叠候选只保留最高置信度”，第一和第三例会保留错误类别。因此更合理的表示是：空间上合并为同一`ObjectInstance`，同时保留多个`CANDIDATE_OF`语义假设，并把冲突交给现有Qwen复核或人工复核。该设计不会增加新的三阈值，只修正“一个物体被重复计数”的知识表示问题。

`..._003356`的目标与动作后某候选最大IoU为0.36518。旧版整图贪心关联因候选竞争未把该候选分配给目标，曾误记为移除；直接目标对应规则将其改为“仍有几何对应/转移未确认”。这是一项保守修正，也说明当前掩膜几何证据仍需目标保持负例才能估计误报率。

## 6. 对知识图谱更新的含义

动作前场景记为 \(S_t\)，动作后场景记为 \(S_{t+1}\)，目标实例为 \(o_i\)。本批人工移除实验对应：

```text
Scene(S_t) --NEXT_SCENE--> Scene(S_t+1)
SceneTransitionEvent
  --FROM_SCENE--> S_t
  --TO_SCENE--> S_t+1
  --UPDATES--> o_i
```

事件属性为：

```json
{
  "transition_type": "manual_removal",
  "observed_outcome": "removed",
  "matching_method": "mask_iou",
  "change_summary": {
    "temporal_iou_threshold": 0.30,
    "target_correspondence": "manual_visual_audit",
    "rgb_only": true
  }
}
```

事件写入后，目标`task_status`可从`processing`更新为`completed`，但`attempt_count`不增加，因为没有发生机械臂物理执行。未来接入机械臂时，同一接口改用`transition_type=robot_action`并关联真实`ExecutionEvent`；只有动作后视觉证据为`removed`时才完成任务。

## 7. 可视化与复现文件

论文级示例图：

![目标级动作后视觉验证](../../artifacts/e4_windows_capture_model_c_20260926/figures/e4_target_transition_examples.jpg)

图中(a)展示类别正确且直接接受的移除目标；(b)展示移除判断正确但存在跨类别重叠假设的目标；(c)展示目标确实移除、但高置信YOLO类别错误的反例。该图有意同时呈现成功和失败，避免用挑选样本掩盖语义局限。

机器可读结果：

- `artifacts/e4_windows_capture_model_c_20260926/target_transition_results.csv`；
- `artifacts/e4_windows_capture_model_c_20260926/target_transition_summary.json`；
- `artifacts/e4_windows_capture_model_c_20260926/kg_evidence/e4_scene_transition_events.jsonl`；
- `artifacts/e4_windows_capture_model_c_20260926/kg_evidence/e4_scene_transition_evidence_summary.json`；
- `artifacts/e4_windows_capture_model_c_20260926/kg_demo_003218/`：用真实图像测量生成的目标级KG快照、事件流、Mermaid与Neo4j导入语句；
- `paper_experiments/results/e4_windows_target_assignments_20260926.csv`；
- `artifacts/e4_windows_capture_model_c_20260926/*/geometry_events.jsonl`。

复现命令：

```powershell
.\.venv\Scripts\python.exe -u paper_experiments\scripts\evaluate_e4_target_transitions.py `
  --results artifacts\e4_windows_capture_model_c_20260926 `
  --audit-csv paper_experiments\results\e4_windows_capture_audit_20260926.csv `
  --assignments paper_experiments\results\e4_windows_target_assignments_20260926.csv `
  --tp 0.02 --tr 0.40 --ta 0.80 --duplicate-iou 0.50

.\.venv\Scripts\python.exe -u paper_experiments\scripts\build_e4_kg_transition_evidence.py `
  --target-results artifacts\e4_windows_capture_model_c_20260926\target_transition_results.csv `
  --out artifacts\e4_windows_capture_model_c_20260926\kg_evidence `
  --temporal-iou 0.30

.\.venv\Scripts\python.exe -u scripts\graph\build_e4_measured_transition_demo.py `
  --results artifacts\e4_windows_capture_model_c_20260926 `
  --capture-root "E:\博论相关\test_my\windows_e4_capture" `
  --pair-id comparison_scene_001_20260717_003218 `
  --output artifacts\e4_windows_capture_model_c_20260926\kg_demo_003218
```

## 8. 可支持的论文结论

这17组图支持以下有限结论：在固定视角、目标ID已知和单对象变化的受控条件下，类别无关的掩膜几何对应可以把目标消失/出现转化为可审计的场景转移事件；物理实例状态与类别语义必须分离保存。修正后的方向事件为16/17，其中移除15/16、出现1/1。它们不能证明自动目标发现、真实机械臂抓取成功或跨场景长期运行；样本来自同一采集会话且缺少目标保持负例，只能作为原型可行性证据。
