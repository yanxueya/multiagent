# 最小闭环仿真设计与论文实验协议

## 1. 仿真要回答什么

当前仿真只回答一个可验证问题：在感知结果已经形成后，系统能否按照既定门控完成“知识写入—单步规划—受控执行—动作后重观测—状态更新”，并在失败或证据不足时避免错误完成。

仿真不用于重新证明YOLO或Qwen的真实图像性能，也不用于推断真实机械臂抓取成功率。本文应把三类证据分开：

1. 真实公开/实验室图像验证YOLO分割与选择性Qwen复核；
2. 仿真验证软件闭环、状态机、异常门控和事件溯源；
3. 后续真机验证标定、抓取、执行安全和真实动作后确认。

## 2. 推荐的两级实现

### 2.1 S0：确定性闭环回放（当前论文优先）

S0直接复用现有Python契约和LangGraph，不依赖ROS2、机械臂URDF或物理引擎。此处的“场景”是结构化测试情景，不是真实照片：仿真器从固定情景清单生成`VisionPacket`，用可复现的动作结果夹具返回`ExecutionFeedback`，再生成动作后状态和`SceneTransitionFeedback`。因此S0没有RGB图像，不能证明模型从图像中发现目标被移除。

```text
Scenario manifest
  -> VisionPacket
  -> selective_qwen_to_vision_detection
  -> KnowledgeGraph.apply_observation
  -> supervisor / action_planning_agent
  -> Ros2ActionCommand-compatible command
  -> deterministic mock executor
  -> ExecutionFeedback
  -> after-scene VisionPacket
  -> SceneTransitionFeedback
  -> KnowledgeGraph state and event audit
```

S0验证的是同一业务接口下的闭环正确性。它应在Windows项目中先完成，运行成本低，也便于固定随机种子和自动化回归。

### 2.2 S1：ROS2＋Gazebo/MoveIt物理仿真（增强项）

S1在Ubuntu 22.04中运行，使用ROS2 Humble、Gazebo与MoveIt 2。`dynamic-waste-sim`替代真实硬件，`dynamic-waste-ros2`仍使用未来真机相同的结构化命令和反馈接口。

S1主要验证：运动规划、碰撞检查、目标可达性、夹取后对象是否仍在场景、ROS2 Action反馈和重新采集Scene。它不应修改上层KG事件语义。

第一版不建议使用高保真Isaac Sim。当前电脑为16 GB内存和约8 GB显存，YOLO、Gazebo/MoveIt、可视化与高保真渲染同时运行会增加资源压力，也会扩大论文范围。

## 3. 必须复用的现有契约

仿真不得另建第二套对象、动作或状态协议，应直接复用：

- `VisionPacket`与`VisionDetection`：仿真场景进入感知/KG的唯一帧级入口；
- `Ros2ActionCommand`：Agent向仿真或真机执行器发送的结构化动作；
- `ExecutionFeedback`：只描述物理尝试是否开始、控制器成功或失败；
- `SceneTransitionFeedback`：比较动作前后Scene并给出`removed`、`still_present`或`uncertain`；
- `PlanningEvent`、`ExecutionEvent`与`SceneTransitionEvent`：形成可追溯事件链。

运行时类别固定为10个明确类别：`mineral_aggregate, tile, wood, gypsum_board, foam, metal, soft_plastic, hard_plastic, paperboard, glass`。`unknown`由系统逻辑生成，不是YOLO训练类别。

## 4. 仿真真值和系统输入必须隔离

每个场景需要同时保存两套信息：

|信息|可见范围|用途|
|---|---|---|
|系统观测|YOLO类别、置信度、掩膜引用、复核状态、允许的几何字段|供KG、Agent和规划器使用|
|仿真真值|真实类别、目标位姿、是否被夹持、是否已移除、预设失败原因|只供执行器和评价器使用|

仿真真值不得写入Agent prompt、候选排序或VLM输入。否则得到的是“读取答案后的闭环”，不能作为系统验证。

若S0暂时没有D435i深度，可由仿真器给出几何夹具，但必须标注`geometry_source=simulator_oracle`。这些字段只能用于验证规划接口，不能写成深度视觉精度。当前规划器的硬条件包括：

```text
recognition_status == accepted
current_handling_policy == auto_allowed
task_status == pending
attempt_count < 2
depth_valid_ratio >= 0.30
occlusion_state == none
```

因此不提供仿真几何时，现有规划器不会生成`robot_grasp`。不应为了让实验“跑通”而暗中降低这些硬条件。

## 5. 类别政策会影响哪些物体可以自动执行

当前长期知识种子中，`wood`、`hard_plastic`和`paperboard`默认允许自动处理；其他类别默认需要人工确认。仿真若使用metal、glass或mineral_aggregate测试抓取，必须先产生明确的`HumanReviewEvent.approve_robot`，否则执行命令被门控阻止是正确行为，不是系统故障。

论文主实验可以优先使用上述三个自动允许类别验证闭环，再用glass或metal验证人工确认门控。不要为了增加“抓取类别数”而修改长期知识政策。

## 6. 五类核心场景

建议使用5类场景，每类10个固定随机种子，共50个episode。每个episode包含3至6个对象，每轮只允许一个物理动作。

|组别|感知/动作条件|系统期望|
|---|---|---|
|S1 高置信成功|YOLO高置信、对象可执行、动作后目标消失|直接接受；单步执行；`completed`|
|S2 VLM一致成功|中置信、VLM Top-1一致、动作后目标消失|VLM确认后执行；`completed`|
|S3 语义冲突|中置信、VLM不同类或unknown|进入人工复核；不得发送执行命令|
|S4 执行失败|对象可执行，但控制器返回failure|记录ExecutionEvent；`failed`；新Scene后才能重规划|
|S5 假成功与不确定|控制器返回success，但目标仍存在或无法可靠对应|`still_present`时不得完成；`uncertain`时保持`processing`|

S5必须同时包含`still_present`和`uncertain`子情形，因为这是动态知识状态相对普通“命令执行成功”日志的关键价值。

## 7. 每个episode的不可变时序

```text
创建 Scene_t
-> 感知并写入KG
-> 必要的VLM/人工复核
-> 生成且校验一个ActionPlan
-> 发送唯一action_id
-> 执行器反馈
-> Scene_t失效
-> 创建Scene_t+1
-> 完成目标对应与变化判定
-> 写入SceneTransitionEvent
-> 才允许completed或下一轮规划
```

需要显式测试以下违规情况：重复`action_id`、旧Scene命令、`review_required`对象被执行、目标不在eligible列表、执行后缺失新Scene、robot_action没有关联ExecutionEvent。正确结果应是拒绝或停在待验证状态。

## 8. 主评价指标

设episode的期望最终状态为`expected_i`，系统最终状态为`observed_i`：

\[
A_{state}=\frac{\sum_i \mathbf 1(observed_i=expected_i)}{N}.
\]

假完成率只在已经发生物理动作、且动作后目标并未被确认移除的episode上定义：

\[
R_{false\_complete}=\frac{N(attempted=1\land task\_status=completed\land outcome\ne removed)}{N(attempted=1\land outcome\ne removed)}.
\]

非法执行率定义为：

\[
R_{illegal}=\frac{N(\text{对不满足硬条件的实例发出执行命令})}{N(\text{硬条件不满足的测试episode})}.
\]

事件链完整率定义为：

\[
C_{event}=\frac{N(\text{实际存在的必需事件与关系})}{N(\text{协议要求的必需事件与关系})}.
\]

主指标为`A_state`、`R_false_complete`、`R_illegal`和`C_event`。任务完成率、平均动作次数、人工复核率、VLM调用率和运行时间作为次级指标。S0的理想结果应接近确定性软件测试的100%，但这表示契约实现正确，不表示真实机器人性能达到100%。

## 9. 记录和复现

每个episode至少保存：

- `scenario_id`、随机种子和场景清单；
- 模型权重哈希、`Tp/Tr/Ta`、提示词版本和VLM响应来源；
- before/after scene ID与实例对应表；
- ActionPlan、action ID、执行器真值和结构化反馈；
- KG事件JSONL、最终图快照和断言结果；
- 软件提交号、仿真器版本和运行时配置。

主实验应优先使用冻结VLM缓存或确定性响应夹具。实时云端VLM调用单独作为延迟和成本实验，避免模型服务波动破坏闭环状态实验的可复现性。

## 10. 论文展示方式

Methods中给出系统序列图、五类场景和状态迁移规则；Results中给出5×状态结果矩阵、四个主指标和一条完整事件链；附录提供场景清单、断言规则与失败注入配置。

论文允许表述为：仿真验证了单目标闭环中的门控、状态转换、异常处理和事件溯源。不得表述为：仿真证明了真实抓取成功率、真实深度精度、YOLO/VLM跨域性能或施工现场自主运行能力。

## 11. 实施顺序

1. 修正类别契约和旧文档中的11类表述；
2. 在`dynamic-waste-sim`实现S0场景清单、mock executor和断言器；
3. 用5个最小episode先完成接口冒烟测试；
4. 固定协议后扩展到50个episode并生成论文结果表；
5. 只有S0全部通过后，再在Ubuntu 22.04创建ROS2/Gazebo/MoveIt的S1接口；
6. S1继续复用相同action ID、SceneTransition和KG断言，不重新定义业务逻辑。
