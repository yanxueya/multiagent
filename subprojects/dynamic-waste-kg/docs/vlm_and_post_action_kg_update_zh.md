# VLM复核与动作后场景的知识图谱更新方法

> 2026-09-26科学性审查与修正：E4目标判定已由整图贪心未匹配改为直接最大IoU，结果修正为16/17（移除15/16、出现1/1）；12/14类别结果仍只是助手目检对应条件下的事后诊断，不是独立GT性能。帧内`det_*`编号误作跨帧身份和当前置信度混入历史最大值的问题已修复并加入回归测试。单目标投影仍未验证完整场景身份维护。详见[研究范式审查](../paper_experiments/docs/research_paradigm_audit_20260926_zh.md)。

本文档给出当前小论文可直接采用的知识图谱更新逻辑。它回答两个问题：VLM复核发生后，图谱究竟更新什么；拿走一个物体后，动作前后图像如何形成可审计的状态变化。当前实验证据仍限定在受控二维实例分割、选择性VLM确认和人工移除前后图，不声称已经完成真实机械臂抓取闭环。

## 1. 两类更新必须分开

系统维护两个相互独立的状态轴：

| 状态轴 | 回答的问题 | 主要事件 | 不允许的越界 |
| --- | --- | --- | --- |
| 识别状态 | “这个实例的YOLO类别是否可自动接受？” | `DetectionEvent`、`VLMReviewEvent`、`HumanReviewEvent` | VLM不直接改写YOLO类别，不把单次输出写入长期类别知识 |
| 任务状态 | “该对象是否已被选取、执行、并在动作后确认移除？” | `PlanningEvent`、`ExecutionEvent`、`SceneTransitionEvent` | 控制器返回成功不能直接等同于物体已从场景中消失 |

这种分离避免了两个常见逻辑错误：类别确认不能证明抓取成功；动作命令执行完成也不能证明目标已被移除。

## 2. VLM验证后的图谱更新

### 2.1 输入与路由

对实例 \(i\)，YOLO输出候选类别 \(c_i^Y\)、置信度 \(p_i\)、掩膜 \(M_i\) 和边界框 \(B_i\)。当前冻结阈值为：

\[
T_p=0.02,\qquad T_r=0.40,\qquad T_a=0.80.
\]

路由函数为：

\[
g(p_i)=
\begin{cases}
\text{discard}, & p_i<T_p,\\
\text{review-required}, & T_p\le p_i<T_r,\\
\text{VLM-review}, & T_r\le p_i<T_a,\\
\text{YOLO-accept}, & p_i\ge T_a.
\end{cases}
\]

只有第三个区间调用VLM。VLM接收带定位标记的原图和适当扩充的目标裁剪图，不接收YOLO预测类别及其置信度；它从固定10类词表加`unknown`中独立输出Top-1、Top-2和可见证据。

### 2.2 一致性变量与状态更新

令VLM Top-1为 \(c_i^V\)，响应有效性为 \(v_i\in\{0,1\}\)。当前程序使用最小一致性变量：

\[
A_i=
\begin{cases}
1, & v_i=1\land c_i^V=c_i^Y,\\
-1, & v_i=1\land c_i^V\ne c_i^Y,\\
0, & v_i=0\text{ 或 }c_i^V=\text{unknown}.
\end{cases}
\]

该变量不是新的分类分数，也不与YOLO置信度相加。它只控制状态迁移：

\[
recognition_i^+=
\begin{cases}
accepted, & A_i=1,\\
review\_required, & A_i\in\{-1,0\}.
\end{cases}
\]

具体图更新如下：

| 条件 | 对象状态 | 图关系 | 事件记录 |
| --- | --- | --- | --- |
| \(p_i\ge T_a\) | `accepted`, `vlm_consistency=not_checked` | 保留`CANDIDATE_OF`并建立`CONFIRMED_AS` | 只有`DetectionEvent` |
| \(T_r\le p_i<T_a\)，Top-1一致 | `accepted`, `vlm_consistency=agree` | 建立`CONFIRMED_AS`，类别仍为YOLO原类别 | 追加`VLMReviewEvent` |
| Top-1不一致 | `review_required`, `vlm_consistency=disagree` | 仅保留`CANDIDATE_OF`，不建立新的类别确认 | 追加`VLMReviewEvent` |
| `unknown`或响应无效 | `review_required`, `vlm_consistency=unknown/invalid` | 不自动改类、不自动创建`UnknownSample` | 追加失败原因和调用元数据 |

`VLMReviewEvent`保存模型名、提示词版本、Top-1/Top-2、支持/反对证据、响应有效性、耗时、输入/输出token及当次阈值。由此可从任一最终状态追溯到“为什么被接受或送人工复核”。只有后续人工执行`confirm_existing`或`mark_unknown`时，才由`HumanReviewEvent`正式确认类别或创建未知样本。

### 2.3 VLM更新的论文意义

这一环节的主张应写成“选择性语义确认与错误拦截”。VLM不生成或修正掩膜；完整原YOLO预测的指标不变，但对筛选后的输出重新评价，Mask Precision、Recall和AP可能变化，不能将这种选择效果称为掩膜几何质量提升。建议报告：

- 确认精度：\(P_{confirm}=N_{correct\ accepted}/N_{accepted}\)；
- 自动确认覆盖率：\(C_{confirm}=N_{accepted}/N_{VLM\ reviewed}\)；
- 错误拦截率：\(R_{intercept}=N_{wrong\ YOLO\ rejected}/N_{wrong\ YOLO\ reviewed}\)；
- VLM调用率：\(C_{call}=N_{VLM\ calls}/N_{eligible\ detections}\)；
- 单次调用延迟和token消耗。

独立测试必须如实报告：当前证据支持定位有效实例上的高精度确认，但同自动输出量下相对纯YOLO的端到端增益区间跨0，因此不能表述为已显著提高总体识别性能。

## 3. 动作后的图谱更新

### 3.1 为什么增加SceneTransitionEvent

原逻辑把`ExecutionEvent.execution_result=success`直接映射到`task_status=completed`。这一前提不成立：控制器成功只能说明指令执行结束，仍可能出现未夹住、运输中掉落或目标仍在原位。现在采用两阶段完成：

```text
PlanningEvent
  -> task_status = processing
ExecutionEvent(success)
  -> attempt_count += 1
  -> task_status 仍为 processing
动作后创建新 Scene
SceneTransitionEvent(removed)
  -> task_status = completed
```

### 3.2 动作前后场景表示

令动作前后场景分别为 \(S_t\) 和 \(S_{t+1}\)，目标实例为 \(o_i\)。定义目标在场景中的可见状态：

\[
q_i(S)\in\{1,0,\bot\},
\]

其中1表示经对应关系确认目标可见，0表示经有效比较确认目标不再可见，\(\bot\)表示遮挡、检测失败或对应关系不足。动作后观测结果定义为：

\[
O_i=
\begin{cases}
removed, & q_i(S_t)=1\land q_i(S_{t+1})=0,\\
still\_present, & q_i(S_t)=1\land q_i(S_{t+1})=1,\\
uncertain, & \text{otherwise}.
\end{cases}
\]

当前没有深度和真实机器人遥测时，\(q_i\)由已知“一次只人工拿走一个物体”的实验操作及人工对应关系给出，`matching_method=manual_correspondence`。这能验证图谱状态更新，但不能被称为自动抓取成功检测。未来接入机械臂后，可替换为Track ID、掩膜IoU、外观匹配及深度位置的一致性组合，而事件接口无需改变。

### 3.3 状态迁移规则

| 场景变化 | `task_status` | `attempt_count` | 解释 |
| --- | --- | --- | --- |
| 人工移除且`removed` | `completed` | 不增加 | 仅证明该实例在受控人工操作后从场景中移除 |
| 机器人执行成功但尚未重观测 | `processing` | 加1 | 控制器成功尚未被视觉证实 |
| 机器人动作后`removed` | `completed` | 保持 | 视觉证据确认动作目标已移除 |
| 机器人动作后`still_present` | `failed` | 保持 | 已执行但目标仍存在 |
| 动作后`uncertain` | `processing` | 保持 | 禁止强行判定成功，等待重拍或人工复核 |

`SceneTransitionEvent`通过`FROM_SCENE`、`TO_SCENE`和`UPDATES`连接两个场景与目标实例；机器人路径还用`VALIDATES`指向对应`ExecutionEvent`。两个场景之间建立`NEXT_SCENE`。人工移除不创建`ExecutionEvent`，因此不会伪造机械臂执行证据。

## 4. 代码和可复现实例

核心实现：

```text
wastekg/graph/store.py                       record_scene_transition
wastekg/interfaces/contracts.py              SceneTransitionFeedback
wastekg/interfaces/selective_qwen.py         VLM复核到VisionDetection
scripts/graph/build_vlm_action_update_demo.py 离线逻辑示例
```

运行：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\graph\build_vlm_action_update_demo.py
```

输出目录`artifacts/kg_update_logic_demo_20260925/`包含JSON快照、JSONL事件流、Mermaid图和Neo4j导入语句。示例产生3个检测事件、2个VLM复核事件和1个场景转移事件：高置信木材直接接受；中置信硬塑料经VLM一致确认；纸板与VLM Top-1不一致而进入人工复核；随后木材被人工移除并由场景转移事件标记为`completed`。这些数值和响应是接口夹具，只用于验证状态机和溯源完整性，不是模型性能数据。

## 5. 论文中的组织方式

### 5.1 Methods建议结构

1. **Selective visual verification**：给出三阈值路由、双图输入、Top-1一致变量 \(A_i\) 和识别状态迁移。
2. **Event-sourced knowledge state**：说明长期类别知识、短期场景/实例状态和追加式事件日志三层结构。
3. **Post-action scene transition**：给出 \(q_i(S)\)、\(O_i\) 及两阶段完成规则，强调控制器结果与视觉结果分离。
4. **Current experimental boundary**：当前仅验证人工单目标移除前后场景；真实机器人动作属于未来扩展。

### 5.2 Results应展示什么

- 一张事件链图：YOLO候选、VLM一致/不一致、对象状态和关系变化；
- 一组动作前后图：明确标出唯一人工移除目标，并列出`before Scene -> SceneTransitionEvent -> after Scene`；
- 一张状态表：动作前、执行报告后、动作后观测后的`task_status`与`attempt_count`；
- VLM确认精度、覆盖率、错误拦截率、调用率、延迟和token；
- 场景转移事件的完整率、人工标注一致率及不确定比例。

当前结果中不能报告“机械臂抓取成功率”。可报告的是“人工单目标移除序列上的场景状态更新正确性”和“事件链可追溯性”。

### 5.3 可直接用于论文的结果表模板

| 实验单元 | 样本数 | 自动完成数 | 转人工数 | 错误拦截数 | 平均延迟 | 平均token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| VLM选择性复核 | 待填 | 待填 | 待填 | 待填 | 待填 | 待填 |

| 动作后状态 | 序列数 | `removed` | `still_present` | `uncertain` | 与人工真值一致率 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 人工单目标移除 | 待填 | 待填 | 不适用/待填 | 待填 | 待填 |

论文的科学贡献应落在“把不确定视觉结论和动作后观测组织成可审计、可供后续规划读取的动态知识状态”，而不是把知识图谱描述成额外的分类器或未经验证的机器人世界模型。

## 6. 2026-09-26真实RGB前后图结果

现已在`E:\博论相关\test_my\windows_e4_capture`中找到17组专门采集的固定视角图像对：16组单目标移除和1组目标出现对照。使用冻结模型C、640输入、`conf=0.02`、NMS IoU 0.70、`max_det=300`以及类别无关的直接最大掩膜IoU（阈值0.30）后，在人工对应动作目标的条件下产生16/17个预期方向事件，其中移除15/16、出现1/1；14个暂定类别参考目标中12个YOLO类别一致。

该结果使本节3.2中的“当前由人工对应关系给出”获得了真实图像证据。实现时，物理实例关联不要求前后类别一致，否则类别翻转会被错误解释为物体移除。3个目标还出现了IoU大于0.98的跨类别重复掩膜，证明知识状态应将空间实例和语义假设分开表示：一个`ObjectInstance`可以暂存多个`CANDIDATE_OF`假设，但不能被重复计为多个可抓取对象。

完整方法、公式、逐目标结果、错误样本和论文图见`../paper_experiments/docs/e4_windows_model_c_target_transition_results_20260926_zh.md`。16/17是目标已知、人工对应条件下的受控原型事件计数，不是自动目标发现率，也不是机械臂抓取成功率。

其中`comparison_scene_001_20260717_003218`已实际写入一个目标级知识图谱示例，输出位于`artifacts/e4_windows_capture_model_c_20260926/kg_demo_003218/`。该图包含两个Scene、一个真实模型C候选、`DetectionEvent`、`SceneTransitionEvent`和`NEXT_SCENE`关系；转移后目标`task_status=completed`，`attempt_count=0`。后者很关键：它证明状态由人工移除后的图像证据更新，同时没有伪造机械臂动作次数。
