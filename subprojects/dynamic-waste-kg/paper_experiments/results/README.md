# 小论文实验结果索引

E4数据解释修订：目标判定已从事后贪心未匹配改为直接最大IoU，修正结果为16/17（移除15/16、出现1/1）；12/14依赖重复候选选取及助手目检参考，不能作为独立自动性能。见[2026-09-26研究范式审查](../docs/research_paradigm_audit_20260926_zh.md)。

## 人工标注知识图谱示例

`annotated_kg_examples/` 由 `scripts/graph/build_annotated_kg_examples.py` 生成，包含三张人工标注图片的说明性 KG 快照、事件流、Neo4j Cypher 和假设清单。该目录中的置信度和执行事件属于流程夹具，不是模型测量或真实机器人验证结果。

## 已固定证据

- E0 数据审计：`artifacts/e0_waste11_grouped_v1_r3`
- E1 分割测试：`artifacts/e1_test_evaluation_r2`
- E2 单图证据与失败回退：`artifacts/e2_visual_vlm_smoke_val_fallback_r2`
- E2 GLM-4.5V 单图视觉复核：`artifacts/e2_glm45v_single_image_smoke_r3`
- E2 GLM-4.5V 20 图小批量复核：`artifacts/paper/e2_vlm_glm45v_batch20_r3_focused`
- E3 保守任务路由：`artifacts/paper/e3_policy_routing`
- E4 软件事件回放：`artifacts/paper/e4_event_replay`
- E4 严格图片序列候选审查：`artifacts/paper/e4_image_sequence_candidates`
- E4 Windows原始采集审计：`e4_windows_capture_audit_20260926.csv`
- E4 Windows动作目标对应表：`e4_windows_target_assignments_20260926.csv`
- E4 Windows模型C结果与KG事件证据：`artifacts/e4_windows_capture_model_c_20260926/`

## E3 分层知识状态与保守路由

- 案例数：15
- Policy Consistency Rate：1.0000
- Restriction Recall：1.0000
- Unsafe Automation Rate：0.0000
- Human Escalation Rate：0.5333

解释：在当前保守策略库和受控案例中，敏感类别、低置信度和复核异常对象不会被自动路由。该实验不证明视觉模型永远不会误检，因此论文中仍需保留“依赖前端风险线索”的限制。

## E4 软件事件回放

- 案例数：32
- Instance Update Success Rate：1.0000
- Event Chain Completeness：1.0000
- State Version Consistency：1.0000
- Temporal Policy Consistency：1.0000

解释：该结果证明软件层面的短期状态和事件链可以被连续记录与复查，但不能写成真实机械臂抓取验证。

## E4 严格图片序列候选审查

- 输出目录：`artifacts/paper/e4_image_sequence_candidates`
- 候选审查图：`label_subset_strict_candidates.jpg`
- 放大候选图：`top_label_strict_candidates_large.jpg`
- 旧数据严格 before/after 移除对：未确认

解释：该结论只适用于此前从普通数据集筛出的旧候选。2026-09-26重新扫描原始`windows_e4_capture`后，另确认17组专门采集的图像对，其中16组按保存顺序为单对象移除，1组为单对象出现。冻结模型C的目标级诊断经直接最大IoU修正后为16/17，其中移除15/16、出现1/1；14个暂定类别参考目标中12个类别一致。详见`../docs/e4_windows_capture_audit_20260926_zh.md`与`../docs/e4_windows_model_c_target_transition_results_20260926_zh.md`。

## E2 GLM-4.5V 20 图小批量复核

- 输出目录：`artifacts/paper/e2_vlm_glm45v_batch20_r3_focused`
- 图像数：20
- 检测目标数：18
- 触发复核目标数：17
- 有效 VLM 结构化响应数：13
- 有效 VLM 响应率：0.7647
- 人工复核目标数：9
- 平均端到端耗时：4.4690 秒/目标
- 决策分布：`agree=8`，`change=0`，`uncertain=5`，`review_error=4`，`not_reviewed=1`

解释：第三轮使用轻量证据模式，只发送 crop 和 mask overlay，并设置 5 秒请求间隔。剩余 4 个失败样本均为硅基流动 `HTTP 429 TPM limit reached`，不是本地图谱或 VLM 解析逻辑错误。论文中应将该结果写作小批量 smoke validation，而不是最终 VLM 性能评估。

## 当前结论边界

本文现阶段可以支撑“受控二维实例分割到可审计知识状态的原型验证”。在未接入 RealSense 深度、夹爪标定和 ROS2 执行前，不能写成真实机械臂自动分拣系统验证。
