# 三张可编辑机制图及语义校核

## 交付内容与用途

`figures/` 内包含三张图，每张提供 SVG、PNG、PDF。SVG 的文字为 text 元素，节点、背景与连线为矢量元素，没有将原截图嵌入 SVG。文字编辑需要 Microsoft YaHei；数学下标使用 DejaVu Sans 回退。Python 源码为 `draw_mechanisms.py`。这些是机制示意图，不是实验效果图或新实验结果。

- 图 01：论文总体框架。说明选择性复核怎样写入三层知识图谱，以及人工移除后的状态更新。长期知识提供属性和处置依据，不参与已经停用的属性一致性加权融合。
- 图 02：候选生成与三阈值路由。区分推理参数 conf 与模型实例置信分数，不将 C_i 当作掩膜质量或动作成功概率。
- 图 03：重点校核后的事件驱动流程。实线为当前视觉和知识状态主线；虚线为机器人软件接口及真机扩展。当前人工移除演示跳过机器人规划、门控和物理执行环节。

## 第三张原参考图的问题与修正

| 原图表述 | 当前代码/研究约定 | 修订处理 |
|---|---|---|
| recognition_status = candidate | 枚举只有 accepted / review_required / unknown；“候选”是处理阶段，不是识别状态值 | 用 CANDIDATE_OF 表达候选类别；识别状态由阈值路由赋值 |
| 类别策略 always 可强制调用 VLM | 当前冻结纯三阈值实验不使用玻璃、石膏板或其他类别例外 | 删除强制复核类别路径 |
| VLM 不同类或失败可直接 unknown | 当前纯复核入口将分歧、unknown 响应和无效响应转为 review_required | unknown 实例状态与 UnknownSample 只在明确的人工判断等相应入口产生，不由此 VLM 路径自动创建 |
| permission_status = not_required / pending_human / approved / denied | 当前实例使用 current_handling_policy，而非 permission_status 字段 | 显示实际策略字段；明确人工批准只改操作策略，不改类别 |
| 规划后 pending；执行时 executing | 当前 task_status 为 pending / processing / completed / failed；规划选中目标即 processing | 使用实际枚举，规划不增加 attempt_count |
| ExecutionEvent start/finish 都可记一次尝试 | 当前事件记录要求 physical_attempt_started=true，按唯一 action_id 防止重复记账 | 不把规划、请求或轮询计入物理尝试次数 |
| 控制器 success 表示 completed | 控制器成功后仍为 processing，需后续场景变化证据 | 区分命令执行反馈与观测到移除 |
| PERSISTED / APPEARED / NOT_OBSERVED 作为 SceneTransitionEvent 结果 | 当前 observed_outcome 为 removed / still_present / uncertain | 改为实际枚举；“未检测到”不能直接推成 removed |
| 更新 MATCHED_TO 关系 | 当前约束未定义 MATCHED_TO | 使用 FROM_SCENE / TO_SCENE / UPDATES / NEXT_SCENE；对应方法保存在 matching_method 中 |
| 将机器人闭环与论文演示画成同等已验证结果 | 当前论文用 RGB、人工目标对应及人工移除来验证状态更新；尚未证明真机抓取闭环 | 标出扩展区域和真实演示路径 |

## 应特别保留的科学边界

1. **类别接受、操作许可和执行资格分别判断。** accepted 只代表当前类别采用，不自动授权机器人动作。`current_handling_policy` 来自类别默认策略或人工决定；场景时效、运动规划与安全检查属于运行时执行资格。
2. **VLM 的采用规则只有有效 Top-1 同类确认。** V3 仍返回四个字段：`top_1_class`、`top_2_class`、`evidence_for_top_1`、`evidence_against_top_1`。Top-2 和证据供追溯，不另做分差门控，也不参与加权融合。VLM 不修改原 YOLO 类别或掩膜。
3. **定位评价不等于在线门控。** 本图没有将 GT 掩膜匹配画成部署时可执行的前置检查。任何尺寸预筛选或条件子集结果应在实验样本定义中单独写清；不能凭三阈值机制图推断已经保证单实例掩膜完整。
4. **知识图谱保留事实和历史，程序执行约束。** 状态枚举、关系端点和唯一性由程序校验；图数据库本身不证明分类正确或动作安全。
5. **人工移除与机器人动作分别记录。** `manual_removal` 不生成 ExecutionEvent，不增加 attempt_count。`robot_action` 必须指向已有且场景、对象匹配的 ExecutionEvent，再通过 VALIDATES 关联。
6. **移除是有依据的观测结论。** 当前演示采用人工对应和变化参考，不声称系统自动消除遮挡、漏检和跨帧身份歧义。`uncertain` 保持 processing；`still_present` 在人工移除路径回到 pending，在机器人动作路径置 failed。
7. **新证据不抹掉历史。** 新观测可替换当前候选、撤销旧的当前确认，历史检测及复核事件保留。不能让相互冲突的确认同时充当当前有效确认。

## 第一、二张图的说明

冻结工作点为 T_p=0.02、T_r=0.40、T_a=0.80，边界采用左闭右开区间；高置信 C_i≥T_a 直接接受，T_r≤C_i<T_a 调用 VLM，T_p≤C_i<T_r 保留为 review_required，C_i<T_p 不进入候选集合。图 02 的纵向分区不是按数值比例绘制。

YOLO11-seg 的类别分数取最大值形成当前候选的 C_i；输入 `conf` 是后处理阈值，`boxes.conf` 是保留下来的实例分数。这里没有添加 YOLO11 并不存在的独立 objectness 乘法分支。掩膜由对应系数及原型解码；实际解码、坐标还原和裁剪细节以运行库为准，示意图不声称展示了每一步张量实现。

图 01 不再将 `scene_version`、`trace_id` 画成每个 KG 节点的通用属性。当前 Scene 字段包括 scene_id、captured_at、rgb_ref、depth_ref；控制层引用与图谱业务字段须分开。当前 RGB 实证图不添加点云、三维抓取或真实机器人照片。

## 复核依据

以下为项目内相对路径，可用于对照（图未修改运行时代码）：

- `wastekg/core/schema.py`：状态枚举、节点字段与事件契约。
- `wastekg/graph/store.py`：record_planning_event、record_execution_event、record_scene_transition 以及人工/VLM 更新逻辑。
- `wastekg/graph/constraints.py`：允许关系和端点类型。
- `wastekg/perception/pure_qwen_verifier.py`：route、decide、V3 字段。
- `scripts/llm/run_pure_qwen_verifier.py`：双图载荷、不输入 YOLO 类别/置信度、缓存复用及 API 调用入口。

## 适合论文的图注

**图 01.** 选择性视觉复核与三层知识状态更新框架。YOLO 产生实例几何和类别假设；三阈值策略决定直接接受、VLM 复核或待复核。VLM 在不获得 YOLO 类别假设的条件下基于双图输入返回独立判断，程序仅在有效 Top-1 同类时确认。图谱分别存储类别知识、当前对象状态和历史事件；动作前后 RGB 及人工对应支持移除后的状态更新。

**图 02.** 候选生成与路由参数的作用位置。模型输出 C_i 与推理过滤参数 conf 分离；T_p 控制候选保留，T_r 与 T_a 控制后续语义复核和直接接受。阈值由验证阶段确定后冻结，框与掩膜在语义复核阶段保持不变。

**图 03.** 事件驱动状态更新及其机器人执行扩展。当前感知与人工移除演示用实线区域表示，规划与真机执行接口用虚线表示。类别采用、处置许可和运行时执行资格互相独立；控制器成功与观测到目标移除分别记录。历史依据通过事件及其场景、对象和类别关系保留。
