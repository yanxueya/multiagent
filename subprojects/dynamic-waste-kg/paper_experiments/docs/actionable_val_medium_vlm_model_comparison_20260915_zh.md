# 中置信候选上的GLM与Qwen配对比较

> 人工复核更新：用户确认A01数据集标签正确、A05与A09为YOLO正确、A06为VLM正确，并指出A07是弯管造成的软硬塑料歧义。按人工口径，GLM为5/10、自动替换净收益0；Qwen为6/10、净收益+1。下方原始dataset-label统计保留用于追溯，当前结论以[类别边界审计](plastic_gypsum_label_boundary_audit_20260915_zh.md)为准。

## 实验口径

两种VLM使用完全相同的10个双图输入、类别描述、提示词和YOLO候选。样本从新可辨认目标val中确定性选择：5个YOLO已匹配错类和5个已匹配正确类别。该平衡压力测试用于比较纠错与误伤，不估计真实数据分布准确率。

## 汇总结果

|方法|VLM Top-1正确|纠正YOLO错误|改坏YOLO正确|自动替换净收益|
|---|---:|---:|---:|---:|
|GLM-4.5V|4/10|2/5|3/5|-1|
|Qwen3.8-max|5/10|3/5|3/5|0|

Qwen比GLM多纠正一例：A04中YOLO将`soft_plastic`判断为`hard_plastic`，Qwen恢复为`soft_plastic`，GLM则判断为`tile`。两者共同纠正A02、A03中的`foam`，共同误伤A06、A07、A09，并且都未正确解决A01、A05。

## 结论

Qwen在本批样本上略好于GLM，但自动替换仅达到净收益0，仍未超过YOLO原始5/10。两种模型都会把三个正确YOLO结果改坏，因此问题不只是GLM模型能力不足；双图目标的可见证据、类别边界和公开标签质量都会限制复核结果。

当前可保留VLM作为中置信语义冲突检测器，不能据此授权任何一个VLM自动改类。若后续使用GLM是出于成本考虑，本轮结果没有显示更换Qwen即可解决核心问题。

结构化结果：`artifacts/actionable_val_medium_vlm_pilot_20260915/summary.json`与`summary_qwen.json`。
