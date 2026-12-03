# 当前确认关系与连续观测写入契约

2026-10-16新增实现覆盖受控内存KG写入器、事件查询和增量Cypher导出。论文补充分析见[选择性风险与连续知识状态验证](../paper_experiments/docs/选择性风险与连续知识状态验证_20261016.md)。

## 当前状态和历史依据

`CANDIDATE_OF`表示当前观测的类别假设，`CONFIRMED_AS`表示当前有效确认。每个实例的这两种出边分别至多一条。新观测更新候选时移除旧的当前类别关系；状态为`accepted`且类别已注册时建立唯一当前确认，`review_required`或`unknown`时不保留有效确认。原类别仍保存在历史`DetectionEvent.PROPOSED`和`VLMReviewEvent.CHECKS_AGAINST`中，不把旧的当前确认边堆积为多个有效事实。

新观测的`vlm_consistency`从本次输入取得，`not_checked`不再继承上轮`agree`。检测事件新增`state_before`和`recognition_status_after`；复核事件新增`detection_event_id`、`state_before/state_after`。这些是轻量证据字段，不等同于任意时刻完整图谱快照。

## 同一观测内补入VLM结果

新增`KnowledgeGraph.apply_vlm_review(instance_id, detection_event_id, detected)`接收现有纯Qwen适配器产生的规范化感知记录。它核对目标、候选类别、置信度和最新检测事件，拒绝迟到或重复响应；仅有效Top-1同类时确认原YOLO类别，其他情况待复核。VLM事件通过`IN_SCENE`关联原Scene，通过`detection_event_id`指向具体检测，不创建新的Scene或重复DetectionEvent。重新拍摄才产生新Scene。

## 关系端点和唯一性

`wastekg.graph.constraints`统一定义20种关系的合法端点与单出边约束，检查端点存在性、错误类型、当前确认与识别状态一致性，以及线性`NEXT_SCENE`的分叉、重复前驱和环。事件及其必要关系先整体校验再提交，拒绝不完整事件。已提交事件关系不允许通过通用`add_relation`扩展；同一关系的幂等重写允许。

`validate_integrity()`复查当前关系和状态；`instance_evidence()`返回有序事件依据。保证针对受支持的写入接口，不针对绕过接口直接修改字典，也不宣称并发事务已通过验证。

## 增量镜像

原增量导出仅MERGE关系，内存中撤销的确认可能留在数据库中。现在导出仅清除本次快照所含实例的`CANDIDATE_OF/CONFIRMED_AS`，再写入当前关系；事件证据保留。语句通过已有Neo4j镜像写事务执行。本轮验证生成语句，不连接或覆盖用户在线数据库。

## 验证范围

3组模拟序列，每组4次Scene观测、8个处理状态：初始候选、同类确认、新证据、冲突或无效响应、重观测规划、新观测、再次确认、人工移除状态更新。身份由测试显式指定，图像引用和VLM响应为模拟输入。A普通当前记录与B知识状态模型在24个检查点当前状态相同；B保留24条事件依据。无API调用、模型训练或机器人执行。

83项相关测试通过，其中19项为新增契约测试。端点矩阵检查3380种关系与类型组合，30种为合法组合。该数量是软件契约覆盖数，不是视觉样本或独立实验次数。包含确认撤销与重建、迟到与重复响应、非法端点、唯一性、事件缺失关系、场景分叉和环、受测非法写入不改变既有状态，以及增量导出不保留旧确认。

当前不要求`scene_version`、`state_version`或`trace_id`持久化字段；本验证使用`scene_id`、`instance_id`、`event_id`、`detection_event_id`与明确事件关系。
