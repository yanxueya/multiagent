# 建筑废弃物知识图谱权威设计

2026-10-16写入契约更新：[当前确认关系与连续观测写入契约](knowledge_state_contracts_20261016_zh.md)。新观测替换当前候选并撤销旧确认；历史假设留在事件中。新增端点与单出边校验、绑定具体检测事件的同场景VLM写入、迟到响应拒绝及当前类别边增量同步。以下字段表的增补以该契约和当前schema为准。

当前视觉输入与图谱写入边界见[YOLO—Qwen—KG统一逻辑](vlm_system_logic_zh.md)和[选择性Qwen接口](selective_qwen_kg_integration_zh.md)。历史属性原型保留复现，不参与当前Top-1一致裁决。


本文档同步自用户提供的《知识图谱.docx》，是当前代码、测试、UI 快照和多智能体接口的知识图谱依据。历史论文稿或实验记录与本文冲突时，以当前代码、测试和本文为准。

## 1. 系统边界

知识图谱服务于以下闭环：

```text
YOLO 候选检测
  -> 选择性 VLM 类别确认
  -> RealSense 三维状态补充
  -> 知识图谱更新
  -> LangGraph 规划
  -> ROS2 / PiPER 执行
  -> 事件回写与重新观测
```

当前固定为 10 个长期视觉类别：

```text
mineral_aggregate, tile, wood, gypsum_board, foam,
metal, soft_plastic, hard_plastic, paperboard, glass
```

`mineral_aggregate` 是当前操作类别，统一承接历史 `concrete`、`brick` 和来源数据中的宽口径矿物骨料。两种旧名称只用于数据来源追溯和历史实验，不再创建独立长期类别节点。

`unknown` 不是 YOLO 类别，也不是 `WasteCategory`。它是短期识别状态，并通过 `UnknownSample` 和 `UnknownCluster` 进入人工复核与知识演化流程。

## 2. 三层结构

| 层级 | 节点 | 职责 |
| --- | --- | --- |
| 长期知识层 | `WasteCategory` | 保存稳定类别先验和默认处理策略 |
| 短期记忆层 | `Scene`、`ObjectInstance`、`UnknownSample`、`UnknownCluster` | 保存当前场景、实例、未知样本和复核状态 |
| 事件日志层 | 八类 Event | 追加记录检测、复核、深度、规划、执行、场景转移和知识演化原因 |

长期知识不被单次观测直接修改；短期状态随观测和执行更新；事件只追加，不覆盖历史。

### 2.1 三层是语义分层，不是额外节点

Neo4j 中不创建虚构的 `Layer` 节点。节点所属层级由标签确定：

```text
WasteCategory                                      -> 长期知识层
Scene / ObjectInstance / UnknownSample / UnknownCluster -> 短期记忆层
Event 及其八种具体事件标签                          -> 事件日志层
```

三层通过真实业务关系连接，展示端应按标签计算分层布局，而不是依赖 Neo4j Browser 的力导向布局自动表现三层。

## 3. 长期知识层

### 3.1 WasteCategory 字段

```text
category_name
risk_level
fragility
graspability_prior
vlm_review_policy
default_handling_policy
visual_prototype
visual_conflicts
```

`category_name` 是 `WasteCategory` 自身的稳定业务主键，用于唯一约束、`MERGE` 和关系端点匹配，不能删除。它不等于把类别冗余写入 `ObjectInstance`：实例类别仍然只通过 `CANDIDATE_OF` 和 `CONFIRMED_AS` 关系表达。Neo4j 内部 `elementId()` 不是稳定业务标识，不能替代 `category_name`。

枚举约束：

- `risk_level`、`fragility`、`graspability_prior`：`low / medium / high`
- `vlm_review_policy`：`threshold_based / always`
- `default_handling_policy`：`auto_allowed / human_confirmation_required`

`graspability_prior` 的完整允许域始终是 `low / medium / high`。当前 10 类种子只使用了 `low` 和 `medium`，没有类别被人工指定为 `high`；这不代表 schema 忽略或删除了 `high`。

`visual_prototype`（支持集合）和 `visual_conflicts`（明确冲突集合）共用五字段：

```text
transparency
glossiness
surface_texture
edge_shape
shape_hint
```

颜色以及无法从静态图直接判断的刚性、柔性、脆性、受压状态不进入该历史属性接口。上述两字段只为旧属性一致性实验保留，当前 `pure_qwen_top1_v3` 主线不读取它们，也不把它们传给 VLM。当前方法中的 KG 价值集中在类别风险、易碎性、抓取先验、处理策略、实例状态和事件溯源；不得把历史视觉原型描述成当前复核决策依据。

### 3.1.1 visual_prototype 来源和证据等级

当前 10 类五字段支持/冲突集合是根据原知识种子和2026-09-10接口收敛人工整理的MVP原型。它们仅服务于历史属性一致性实验，当前纯Qwen复核路径不读取这些字段。仓库中尚无证明这些值由数据集统计、模型学习或独立实验标定得到的记录，因此其证据等级必须表述为：

```text
人工定义、待实验验证的长期种子先验
```

它们不是模拟测量结果，也不能作为论文中的已验证类别规律。后续如需修改，必须经过人工审核，并通过 `KnowledgeEvolutionEvent` 记录知识演化过程。

### 3.2 10 类长期种子

| 类别 | 风险 | 易碎性 | 抓取先验 | VLM 策略 | 默认处理策略 |
| --- | --- | --- | --- | --- | --- |
| `mineral_aggregate` | medium | low | low | threshold_based | human_confirmation_required |
| `tile` | medium | high | medium | threshold_based | human_confirmation_required |
| `wood` | low | low | medium | threshold_based | auto_allowed |
| `gypsum_board` | medium | high | low | threshold_based | human_confirmation_required |
| `foam` | low | low | medium | threshold_based | human_confirmation_required |
| `metal` | medium | low | medium | threshold_based | human_confirmation_required |
| `soft_plastic` | low | low | medium | threshold_based | human_confirmation_required |
| `hard_plastic` | low | low | medium | threshold_based | auto_allowed |
| `paperboard` | low | medium | medium | threshold_based | auto_allowed |
| `glass` | high | high | low | threshold_based | human_confirmation_required |

完整视觉原型值以 `wastekg/core/signed_visual_prototypes.py` 为单一规则来源，`wastekg/core/knowledge_base.py` 将其写入10类正式长期种子。`mineral_aggregate` 采用历史砖/混凝土共有外观的保守并集；因为两者原处理策略不一致，其默认处理策略取更保守的 `human_confirmation_required`。

### 3.3 明确禁止的长期属性

知识图谱不保存以下规划期信息：

```text
task_value
priority_tier
dynamic_priority_score
动作顺序
失败恢复计划
```

处理优先级只由 `action_planning_agent` 在规划时计算，不回写为长期或短期属性。

## 4. 短期记忆层

### 4.1 Scene

```text
scene_id
captured_at
rgb_ref
depth_ref
```

执行后或重新观测时创建新 `Scene`，不得覆盖旧场景。

### 4.2 ObjectInstance

```text
instance_id
yolo_confidence
recognition_status
bbox_2d
mask_ref
crop_ref
center_xyz_camera
depth_valid_ratio
observed_extent_3d
occlusion_state
vlm_consistency
current_handling_policy
task_status
attempt_count
```

关键枚举：

- `recognition_status`：`accepted / review_required / unknown`
- `vlm_consistency`（当前主线）：`agree / disagree / unknown / invalid / not_checked`
- `support / conflict` 仅允许读取旧属性融合实验，不由当前主线写入
- `current_handling_policy`：`auto_allowed / human_confirmation_required / human_review_required / robot_forbidden`
- `task_status`：`pending / processing / completed / failed`

类别不能作为 `ObjectInstance` 节点属性持久化。YOLO 候选类别使用 `CANDIDATE_OF`，确认类别使用 `CONFIRMED_AS`。

`safe_grasp_score` 可以作为 RGB-D 几何模块的临时计算结果，但不是当前知识图谱节点属性。

### 4.3 UnknownSample

```text
sample_id
crop_ref
mask_ref
yolo_topk
vlm_attributes
review_status
human_label
```

### 4.4 UnknownCluster

```text
cluster_id
member_count
prototype_attributes
representative_crop_ref
review_status
candidate_category_name
```

未知样本不得自动进入训练集、自动新增长期类别或依据单次 VLM 判断更新类别体系。

Neo4j 不保存 `null` 属性：例如 `human_label=null` 或 `candidate_category_name=null` 在业务节点上会暂时不可见，但字段仍属于 schema。UI 和审计必须从 schema 目录展示完整字段，不能根据当前节点的非空键反推字段定义。

## 5. 图关系

关系只保存 `source_id / relation / target_id`，不附加置信度、时间或其他属性。当前关系包括：

```text
Scene -[CONTAINS]-> ObjectInstance
ObjectInstance -[CANDIDATE_OF]-> WasteCategory
ObjectInstance -[CONFIRMED_AS]-> WasteCategory
ObjectInstance -[NEAR]-> ObjectInstance
ObjectInstance -[RECORDED_AS]-> UnknownSample
UnknownSample -[MEMBER_OF]-> UnknownCluster
```

事件可通过 `DETECTED`、`REVIEWS`、`UPDATES`、`CONFIRMS`、`SELECTS`、`EXECUTES_ON`、`CREATES`、`IN_SCENE`、`PROPOSED`、`CHECKS_AGAINST`、`FROM_SCENE`、`TO_SCENE`、`VALIDATES` 等关系关联对象、类别和场景；相邻场景以 `NEXT_SCENE` 连接。关系类型由 `wastekg/graph/store.py` 的白名单约束。

## 6. 事件日志层

所有事件包含：

```text
event_id
event_type
event_time
event_source
```

八类事件及固定来源：

| 事件 | event_source | 专属字段 |
| --- | --- | --- |
| `DetectionEvent` | `yolo_detector` | `yolo_confidence, bbox_2d, mask_ref, crop_ref` |
| `VLMReviewEvent` | `vlm_service` | `protocol_version, model_name, prompt_version, response_valid, top_1_class, top_2_class, evidence_for_top_1, evidence_against_top_1, agreement, reason, latency_ms, input_tokens, output_tokens, thresholds` |
| `DepthUpdateEvent` | `depth_processor` | `center_xyz_camera, depth_valid_ratio, observed_extent_3d, occlusion_state` |
| `HumanReviewEvent` | `human_reviewer` | `review_action, reason` |
| `PlanningEvent` | `task_planner` | `planned_action, reason` |
| `ExecutionEvent` | `robot_controller` | `action_id, physical_attempt_started, execution_result, failure_reason` |
| `SceneTransitionEvent` | `scene_comparator` | `transition_type, observed_outcome, matching_method, change_summary` |
| `KnowledgeEvolutionEvent` | `knowledge_updater` | `evolution_action, reason` |

事件字段和来源由 `wastekg/core/models.py` 强校验，未定义字段不能写入。

以上八项是固定的事件类型定义，不代表数据库中必须预先存在八个占位事件。只有真实流程发生后才创建对应 `Event` 实例；未发生的事件类型不得为了展示而伪造。UI 应同时展示“八类事件目录”和“当前实际事件计数”。

### 6.1 八类事件状态迁移

| 事件 | 触发条件与前置条件 | 关系 | 触发后的状态变化 |
| --- | --- | --- | --- |
| `DetectionEvent` | Scene 已建立；YOLO 或已审核标注产生 `conf >= Tp` 的10类候选 | `IN_SCENE`、`DETECTED`、`PROPOSED` | 创建/更新实例和 `CANDIDATE_OF`；新实例设 `vlm_consistency=not_checked`、`task_status=pending`、`attempt_count=0` |
| `VLMReviewEvent` | `Tr <= conf < Ta`，实例、扩充 crop 和候选类别存在，VLM 调用已发生 | `REVIEWS`、`CHECKS_AGAINST` | VLM Top-1 与 YOLO 类别一致：`agree + accepted` 并建立 `CONFIRMED_AS`；不一致、`unknown` 或响应无效：`review_required`，不自动改类、不创建 UnknownSample |
| `DepthUpdateEvent` | RealSense 为当前实例提供有效三维证据 | `IN_SCENE`、`UPDATES` | 更新 `center_xyz_camera`、`depth_valid_ratio`、`observed_extent_3d`、`occlusion_state`；重新计算当前 Scene 的 `NEAR` |
| `HumanReviewEvent` | `human_review_interrupt` 收到明确人工决定 | `REVIEWS`；确认已有类时增加 `CONFIRMS` | 按 `confirm_existing / mark_unknown / approve_robot / forbid_robot / discard_detection` 更新类别确认或处理权限 |
| `PlanningEvent` | Supervisor 基于最新 Scene 请求一个下一步动作；硬资格检查已完成 | `IN_SCENE`、有目标时 `SELECTS` | 只记录一个 `planned_action`；被选实例进入 `task_status=processing`，不增加 `attempt_count` |
| `ExecutionEvent` | 唯一 `action_id` 通过门控和 MoveIt，且真实物理动作已经开始 | `IN_SCENE`、`EXECUTES_ON` | `attempt_count += 1`；控制器成功时保持 processing，失败为 failed；随后强制重新采集并创建新 Scene |
| `SceneTransitionEvent` | 动作前后Scene均存在，且目标对应关系和可见变化已判定 | `FROM_SCENE`、`TO_SCENE`、`UPDATES`；机器人路径增加`VALIDATES`；场景间建立`NEXT_SCENE` | `removed`才设为completed；机器人动作后仍存在则failed；不确定则保持processing；人工移除不增加attempt_count |
| `KnowledgeEvolutionEvent` | unknown 经过人工确认、样本审核、必要训练和独立验证 | `UPDATES`；正式晋升时 `CREATES` | 更新 Unknown 记忆；只有 `promote_new_category` 可以创建长期类别 |

`discard_detection` 的含义是人工确认当前候选为误检。实现上把该实例移出当前 Scene 和规划候选，同时保留事件到实例的审计证据；它不是新增 `rejected` 属性，也不能用 `completed` 冒充抓取成功。

### 6.2 ID 规则

ID 只负责稳定引用，不承载类别或规划语义。原始文件名和路径保存在 `rgb_ref`、`crop_ref`、`mask_ref` 等证据字段中。

```text
Scene          scn_<13 位令牌>
ObjectInstance ins_<场景令牌>_<帧内序号>
UnknownSample  unk_<场景令牌>_<帧内序号>
Event          evt_<稳定令牌>
```

持续导入不得使用每次重启都会重新从 1 开始的 `brick_01` 作为全局主键。界面可以根据类别关系显示“砖块 01”等短标签，但该标签不能替代数据库业务 ID。

感知输入中的`temp_id`只在单个Scene内解析检测与关系，例如不同图像都可以出现`det_001`，它不能作为跨帧身份。只有上游跟踪或人工对应显式提供的`VisionDetection.stable_track_id`才能直接关联已有`ObjectInstance`；旧记录中的`metadata.stable_track_id`或`metadata.track_id`仅作兼容读取。否则仅在有效深度位置满足距离门槛时保守匹配，没有空间身份则创建新实例。`ObjectInstance.yolo_confidence`表示最新一次观测，逐帧历史置信度保存在`DetectionEvent`中。

## 7. YOLO、VLM 与状态分流

YOLO 负责定位并提出初始类别假设。当前冻结工作点绑定完整标注模型 C、640 输入和固定 NMS：

```text
Tp = 0.02
Tr = 0.40
Ta = 0.80
```

- `conf < 0.02`：证据过弱，不创建 `ObjectInstance`。
- `0.02 <= conf < 0.40`：保留 YOLO 候选并设为 `review_required`，当前不调用 VLM。
- `0.40 <= conf < 0.80`：调用纯 Qwen V3 进行选择性语义复核。
- `conf >= 0.80`：直接接受 YOLO 类别，不调用 VLM。
- 不设置玻璃、石膏板或其他类别例外；所有类别使用相同三阈值规则。

这组三阈值由公开验证集开发并冻结，再在独立公开测试集上评价。测试结果支持“定位有效实例上的高精度语义确认”，但同自动输出量下相对纯 YOLO 的端到端增益区间跨 0，因此不能声称总体性能显著提高。

VLM 接收双图输入（带洋红定位标记的原图与扩充后的无标记 crop），不知道 YOLO 的预测类别和置信度；它在10类词表加 `unknown` 中独立输出 Top-1、Top-2 和短可见证据。程序只比较 VLM Top-1 与 YOLO 候选类别：一致则确认原类别，不一致或响应失败则转人工复核。VLM 不自动改写类别；`unknown` 只能由后续 `HumanReviewEvent.mark_unknown` 正式写入未知样本层。

## 8. 规划与执行边界

知识图谱输出 `graph_state`，包括当前类别关系、识别状态、处理策略、任务状态、尝试次数、深度、遮挡和类别风险先验。派生可行性至少检查：

```text
recognition_status == accepted
current_handling_policy == auto_allowed
depth_valid_ratio >= 0.30
occlusion_state != partial
attempt_count < 2
```

资格校验是确定性函数，不是智能体或独立图节点。`action_planning_agent` 先做硬过滤，再以 depth、graspability、NEAR 数量、运动距离和 attempt_count 做无权重字典序，并且每次只选择一个动作。`execution_agent` 只调用允许的结构化相机/ROS2/MoveIt 工具，不发送自由文本命令。

只有 `physical_attempt_started=true` 的真实机械执行才增加 `attempt_count`，执行成功和失败都增加一次。MoveIt 仅规划失败或动作被拒绝时不创建 `ExecutionEvent`。控制器返回成功后对象仍为 `processing`，只有动作后新场景通过 `SceneTransitionEvent(observed_outcome=removed)` 确认目标已移除才进入 `completed`。人工移除前后图可以创建 `SceneTransitionEvent`，但不得创建 `ExecutionEvent` 或增加抓取次数。`action_id` 用于防止 LangGraph 恢复时重复执行同一物理动作。当前仓库尚未证明真实 ROS2/PiPER 闭环已经完成。

VLM确认后的状态、动作后场景公式和论文写法详见[《VLM复核与动作后场景的知识图谱更新方法》](vlm_and_post_action_kg_update_zh.md)。

## 9. 知识演化

```text
UnknownSample 累积
  -> 可选 UnknownCluster 聚类
  -> 人工确认
  -> 类别定义与视觉原型审核
  -> 数据审计和人工标注
  -> YOLO 重新训练
  -> 独立验证
  -> KnowledgeEvolutionEvent
  -> 更新长期知识
```

任何单次 YOLO、VLM 或聚类结果都不能直接修改10类长期知识。

## 10. 当前代码映射

```text
wastekg/core/models.py             # 节点、关系和事件结构
wastekg/core/knowledge_base.py     # 10 类长期种子
wastekg/graph/store.py             # 状态更新、关系和事件写入
wastekg/graph/query.py             # graph_state 可行性投影
wastekg/graph/exporters.py         # JSON/Mermaid/Neo4j 导出
wastekg/interfaces/contracts.py    # LangGraph/ROS2 输入输出契约
wastekg/interfaces/selective_qwen.py # 三阈值纯Qwen结果到KG的当前适配器
```

验证命令：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe scripts\graph\export_ui_snapshot.py
```

## 2026-09-25 当前感知—图谱接口

当前正式接口为 `pure_qwen_top1_v3`。VLM 响应不含 `decision` 和自报置信度；运行程序仅采用 Top-1 一致性作保守确认。`VLMReviewEvent` 保存模型、提示词版本、Top-1/Top-2、可见证据、有效性、耗时、token 和当次阈值，使每次确认或拒绝都可追溯。旧 `support/conflict/fusion_score` 字段只用于历史实验兼容，不能与当前主线混报。

完整状态表、输入输出示例与图关系见 [选择性 Qwen 与知识图谱接口](selective_qwen_kg_integration_zh.md)。
