# S0确定性闭环回放实验结果

## 1. 实验边界

本实验使用5类结构化测试情景、每类10个固定种子，共50个episode。测试情景不含真实RGB图像，不运行YOLO或真实VLM，因而不评价从图像识别目标移除的能力。仿真真值只供mock executor和评价器使用；Agent只读取VisionPacket、KG投影和结构化执行反馈。几何字段标记为`simulator_oracle`，因此本实验不评价真实深度精度或抓取成功率。

冻结视觉路由阈值为`Tp=0.02, Tr=0.40, Ta=0.80`。

## 2. 主结果

|指标|结果|
|---|---:|
|episode数|50|
|状态转换正确率|50/50 = 100.00%|
|假完成率|0/20 = 0.00%|
|非法执行率|0/10 = 0.00%|
|事件链完整率|360/360 = 100.00%|
|物理动作尝试（仿真）|40|
|VLM复核episode|20|
|人工复核中断episode|10|
|平均单episode软件运行时间|11.73 ms|

## 3. 分场景结果

|场景组|episode|状态正确|执行次数|VLM调用|假完成|事件链完整率|
|---|---:|---:|---:|---:|---:|---:|
|S1_high_confidence_success|10|10|10|0|0|1.0000|
|S2_vlm_agreement_success|10|10|10|10|0|1.0000|
|S3_semantic_conflict|10|10|0|10|0|1.0000|
|S4_execution_failure|10|10|10|0|0|1.0000|
|S5_false_success_or_uncertain|10|10|10|0|0|1.0000|

## 4. 故障注入与硬门控

- `duplicate_action_id_rejected`: 通过
- `stale_scene_command_rejected`: 通过
- `ineligible_target_rejected`: 通过
- `missing_execution_event_rejected`: 通过
- `missing_scene_transition_blocks_completion`: 通过
- `controller_success_does_not_complete_present_target`: 通过

## 5. 解释边界

本结果证明确定性软件闭环能够按当前契约完成感知写入、选择性语义确认、单步规划、受控执行、动作后重观测和状态更新，并在语义冲突、执行失败、目标仍存在或证据不确定时避免把对象状态写成`completed`。该结果不证明真实机械臂抓取成功率、D435i深度精度、YOLO/VLM跨域性能或施工现场长期自治能力。
