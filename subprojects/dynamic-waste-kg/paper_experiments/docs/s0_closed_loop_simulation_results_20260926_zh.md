# S0确定性闭环回放：方法、结果与论文解释

实验日期：2026-09-26

协议版本：`s0_deterministic_closed_loop_v1`

冻结阈值：`Tp=0.02, Tr=0.40, Ta=0.80`

实现位置：`subprojects/dynamic-waste-sim`

## 1. 实验目的

S0不重新评价YOLO分割精度、Qwen真实语义性能或机械臂抓取能力。它只回答一个软件与知识状态问题：

> 在感知结果已经形成后，系统能否按照冻结契约完成“感知写入—选择性复核—单步规划—受控执行—动作后重观测—知识状态更新”，并在语义冲突、执行失败或动作后证据不足时避免错误完成？

真实公开/实验室图像已经用于YOLO和Qwen评价；S0使用确定性夹具验证跨模块状态逻辑。本文中的S0“场景”均指结构化测试情景：不含真实RGB图像，不运行YOLO或真实VLM，也不证明视觉系统识别到目标移除。几何字段统一标记为`geometry_source=simulator_oracle`，不得解释为D435i精度。

## 2. 系统路径

```text
固定Scenario manifest
  -> VisionPacket
  -> selective_qwen_to_vision_detection
  -> KnowledgeGraph.apply_observation
  -> Supervisor / action_planning_agent
  -> 结构化单步ActionPlan
  -> deterministic mock executor
  -> ExecutionEvent
  -> 新Scene与SceneTransitionEvent
  -> ObjectInstance最终状态
```

每个episode创建独立KG和LangGraph线程。场景包含3至6个对象，但任务只针对一个目标类别；无关类别仍进入Scene和KG，但不能干扰当前任务的候选投影。

仿真真值包括预设执行结果和动作后目标是否存在，只供mock executor和评价器使用。写入VisionPacket的字段经过泄漏检查，不含`execution_status`、`observed_outcome`、`expected_task_status`或其他答案字段。

## 3. 五类场景与预期状态

|组别|目标输入|动作反馈与动作后证据|系统预期|
|---|---|---|---|
|S1 高置信成功|`C>=Ta`，不调用VLM|控制器success；目标removed|直接接受、执行一次、最终`completed`|
|S2 VLM一致成功|`Tr<=C<Ta`；Qwen Top-1与YOLO一致|控制器success；目标removed|VLM确认后执行、最终`completed`|
|S3 语义冲突|`Tr<=C<Ta`；Qwen Top-1与YOLO不同|不允许进入执行器|`review_required`并触发人工复核中断|
|S4 执行失败|高置信且具备执行资格|控制器failure；目标still_present|记录失败和新Scene，最终`failed`|
|S5 假成功/不确定|高置信且具备执行资格|控制器success；5组still_present，5组uncertain|分别进入`failed`和`processing`，均不得`completed`|

每组使用10个固定种子，共50个episode。物体数按3、4、5、6循环，避免只在单目标空场景验证。

## 4. 指标定义

设第\(i\)个episode的预期实例状态和系统状态分别为\(s_i^*\)与\(\hat{s}_i\)，状态转换正确率为：

\[
A_{state}=\frac{1}{N}\sum_{i=1}^{N}\mathbf{1}(\hat{s}_i=s_i^*).
\]

假完成只在发生了动作、且动作后没有确认移除的episode上评价：

\[
R_{false\_complete}=
\frac{N(attempted=1\land\hat{s}=completed\land outcome\neq removed)}
{N(attempted=1\land outcome\neq removed)}.
\]

非法执行率评价语义冲突等不满足硬条件的目标是否仍被送入执行器：

\[
R_{illegal}=\frac{N(\text{ineligible target executed})}
{N(\text{episodes with ineligible target})}.
\]

事件链完整率把每个场景要求的事件和关系拆成原子检查项：

\[
C_{event}=\frac{N(\text{passed required event/relation checks})}
{N(\text{required event/relation checks})}.
\]

检查内容包括`DetectionEvent-DETECTED/PROPOSED`、`VLMReviewEvent-REVIEWS/CHECKS_AGAINST`、`PlanningEvent-SELECTS`、`ExecutionEvent-EXECUTES_ON`、`SceneTransitionEvent-UPDATES/VALIDATES`和`NEXT_SCENE`。

## 5. 结果

|指标|结果|
|---|---:|
|状态转换正确率|50/50，100.00%|
|假完成率|0/20，0.00%|
|非法执行率|0/10，0.00%|
|事件链完整率|360/360，100.00%|
|仿真动作尝试|40|
|包含VLM复核的episode|20|
|人工复核中断|10|
|平均单episode软件开销|约11.70 ms|

分组结果：

|场景|状态正确|执行次数|VLM调用|最终状态|
|---|---:|---:|---:|---|
|S1|10/10|10|0|10 completed|
|S2|10/10|10|10|10 completed|
|S3|10/10|0|10|10 review_required|
|S4|10/10|10|0|10 failed|
|S5|10/10|10|0|5 failed＋5 processing|

约11.70 ms仅表示不含YOLO、真实云端Qwen、ROS2网络和机械运动的Python软件回放开销，不能用于宣称系统实时性。S0采用确定性输入和预设结果，因此100%是契约实现的目标值，而不是现实世界的性能上限。

## 6. 故障注入

额外执行六项硬门控探针，全部通过：

1. 重复`action_id`被拒绝；
2. 旧Scene命令被拒绝；
3. 不在`eligible_instance_ids`中的目标被拒绝；
4. `robot_action`缺少对应ExecutionEvent时拒绝SceneTransition；
5. 物理尝试后缺少`scene_transition`时流程停在`pending_scene_transition_verification`；
6. 控制器success但目标仍存在时，实例进入`failed`而不是`completed`。

## 7. 实验暴露并修复的两处逻辑问题

### 7.1 多物体场景的任务投影

原实现中，KG Writer在感知提交后返回整张Scene的全部可执行/待复核对象，没有按照`user_goal.target_categories`投影。多物体场景可能因此被与当前任务无关的对象阻塞。

修订后，KG仍保存完整Scene，但LangGraph控制状态中的`eligible_instance_ids`和`review_instance_ids`通过只读候选加载器按当前目标过滤。该处理保持“KG保存事实、State保存控制引用”的职责边界。

### 7.2 未解决对象不能被误判为任务完成

原Supervisor在“没有eligible对象且没有review对象”时直接完成线程。若动作后对象状态为`failed`或`processing`，它既不可再次执行也未进入人工复核，存在将未解决对象误当成任务完成的风险。

修订后新增`unresolved_instance_ids`控制引用。当前目标仍处于`failed/processing`时，Supervisor停止并返回未解决状态，不设置`task_completed=true`。这使线程完成与实例真正完成保持一致。

## 8. 代表性事件链

`S2_01`中，wood候选置信度为0.44，进入Qwen区间。Qwen Top-1为wood，因此实例由候选假设转为accepted。规划器生成唯一`robot_grasp`计划；mock executor返回success后，实例仍保持processing。只有新Scene通过`SceneTransitionEvent(observed_outcome=removed)`确认目标消失，实例才进入completed。

```text
DetectionEvent --DETECTED--> ObjectInstance
DetectionEvent --PROPOSED--> wood
VLMReviewEvent --REVIEWS--> ObjectInstance
VLMReviewEvent --CHECKS_AGAINST--> wood
PlanningEvent --SELECTS--> ObjectInstance
ExecutionEvent --EXECUTES_ON--> ObjectInstance
SceneTransitionEvent --UPDATES--> ObjectInstance
SceneTransitionEvent --VALIDATES--> ExecutionEvent
Scene_before --NEXT_SCENE--> Scene_after
```

## 9. 可以写入论文的结论

> In 50 deterministic closed-loop replay episodes covering high-confidence acceptance, VLM-confirmed acceptance, semantic conflict, execution failure, and false-success/uncertain post-action observations, the proposed state pipeline achieved 100% expected state-transition accuracy, zero false completion among 20 non-removed post-action episodes, zero illegal execution among 10 semantically conflicted episodes, and complete recording of 360 required event-relation checks. These results validate the implementation of the perception-to-state contracts and safety gates under controlled inputs; they do not estimate physical grasping performance or real-world perception accuracy.

## 10. 证据文件

- `dynamic-waste-sim/results/s0_v1_20260926/manifest.json`：50个冻结场景；
- `episodes.jsonl`与`episode_results.csv`：逐episode结果；
- `summary.json`：主指标与故障注入结果；
- `representative_event_chain.json`：S2_01完整事件和关系；
- `report_zh.md`：自动生成结果摘要。

