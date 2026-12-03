# GPT-5.6 Sol 双图语义复核小试（2026-09-24）

> 用户已确认正式规则忽略`decision`，只判断Top-1是否与YOLO一致。按该规则，本轮6项中GPT接受4项、3项正确，接受精度75%；Qwen接受3项且3项正确。完整新规则与跨区间结果见[Top-1一致性确认与三阈值区间重估](top1_agreement_interval_reassessment_20260924_zh.md)。

## 1. 目的与边界

本轮只回答一个问题：在模型C、双图输入、类别参考、结构化输出和“只确认YOLO、不改类”规则全部不变时，将Qwen3.8-Max替换为`gpt-5.6-sol`，是否出现值得扩大验证的改善迹象。

这不是总体性能试验。样本只有6项，而且为了覆盖典型成功与失败模式，依据已有Qwen结果进行了诊断性分层，不能据此估计完整验证集准确率或宣称GPT-5.6优于Qwen。

## 2. 冻结条件

- YOLO：当前完整标注10类模型C。
- 候选范围：`0.80 <= C < 0.85`，且缓存记录为`localization_valid=true`。
- 输入：图1为整图中的洋红色目标标记；图2为同一实例的扩边无标记裁剪图。
- 类别：`mineral_aggregate, tile, wood, gypsum_board, foam, metal, soft_plastic, hard_plastic, paperboard, glass`，另允许`unknown`。
- GPT模型：`gpt-5.6-sol`，`reasoning_effort=medium`。
- 提示词：完全复用700项Qwen概率样本实验中的系统提示词和类别说明；不向VLM提供YOLO类别、YOLO置信度或GT。
- 裁决：VLM Top-1等于YOLO类别时确认原YOLO类别，忽略`decision`；Top-1不一致时进入`review_required`。VLM不修改类别或掩膜。

确认变量为：

\[
v_i=\mathbf 1\left(\hat c_i^{V}=c_i^{Y}\right).
\]

其中，\(\hat c_i^{V}\)为VLM Top-1，\(c_i^{Y}\)为YOLO类别；\(d_i\)仅保留用于审计。

## 3. 诊断样本设计

固定6项包含：

- 2项YOLO正确且Qwen确认；
- 2项YOLO正确但Qwen未确认；
- 2项YOLO错误且Qwen成功拦截。

该设计用于观察GPT-5.6能否修复Qwen的假拒绝，同时维持对YOLO错误的拦截。它故意提高难例比例，因此不能当作自然分布抽样。

## 4. 逐项结果

|ID|来源|YOLO / GT|YOLO正确|GPT-5.6输出|GPT确认YOLO|Qwen输出|Qwen确认YOLO|
|---|---|---|---:|---|---:|---|---:|
|PRB0501|CODD|hard_plastic / hard_plastic|是|ambiguous, hard_plastic|是|supported, hard_plastic|是|
|PRB0579|InstSeg-mix05|soft_plastic / soft_plastic|是|supported, metal|否|supported, soft_plastic|是|
|PRB0543|CODD|wood / wood|是|supported, wood|是|supported, gypsum_board|否|
|PRB0505|InstSeg-mix08|mineral_aggregate / mineral_aggregate|是|supported, mineral_aggregate|是|ambiguous, mineral_aggregate|是|
|PRB0516|InstSeg-mix05|wood / mineral_aggregate|否|ambiguous, mineral_aggregate|否|supported, mineral_aggregate|否|
|PRB0532|InstSeg-mix05|paperboard / hard_plastic|否|ambiguous, paperboard|是|ambiguous, gypsum_board|否|

## 5. 小样本指标

|指标|GPT-5.6 Sol|Qwen3.8-Max|
|---|---:|---:|
|VLM Top-1正确|4/6（66.67%）|4/6（66.67%）|
|自动确认数|4/6（66.67%）|3/6（50.00%）|
|自动确认精度|3/4（75.00%）|3/3（100%）|
|YOLO正确项保留率|3/4（75.00%）|3/4（75.00%）|
|YOLO错误项拦截率|1/2（50.00%）|2/2（100%）|

## 6. 解读

忽略`decision`后，GPT-5.6确认了`PRB0501`，也确认了Qwen拒绝的正确样本`PRB0543`；但它把错误YOLO样本`PRB0532`再次判断为paperboard并予以接受，同时在`PRB0579`上与正确YOLO不一致。最终GPT与Qwen都保留3个正确YOLO，但GPT额外接受1个错误项，所以接受精度为75%，低于Qwen的100%。

逐图检查还说明，不能把全部差异简单归因于模型能力。`PRB0579`是具有金属光泽和印刷表面的软包装，视觉上容易与薄金属混淆；`PRB0532`位于图像上边缘，目标只显示为缺少诊断细节的白色片材。由于当前规则忽略`ambiguous`，后者会因Top-1与错误YOLO一致而被接受。这是提高正确保留率所付出的错误接受风险，必须通过接受精度和错误拦截率公开报告。

这组结果仍有研究价值：更强或更新的VLM不会自动改善选择性复核系统，模型的弃权倾向和类别混淆结构同样会改变正确保留率与错误拦截率。后续若扩大验证，应固定同一批候选做配对比较，而不是为不同VLM重新选图；主要比较自动确认精度、正确保留率、错误拦截率和调用成本。

当前最稳妥的结论是：`gpt-5.6-sol`已经跑通，可作为新的VLM候选，但6项诊断结果不支持立即替换Qwen。建议下一步在冻结的`0.80 <= C < 0.85`候选中做不少于30项的来源分层配对测试，并预先固定采用规则；若目标是总体阈值选择，则仍需回到完整验证集，不能用本轮6项挑阈值。

后续已完成跨`0.30–0.90`六个置信段的30项预试验，结果见[Top-1一致性确认与三阈值区间重估](top1_agreement_interval_reassessment_20260924_zh.md)。在`Tr=0.40, Ta=0.80`下，GPT自动接受15项、14项正确（93.33%）；同图Qwen接受19项、18项正确（94.74%），当前仍不支持以GPT替换Qwen。

## 7. 可复现文件

- 执行脚本：`paper_experiments/scripts/run_codex_gpt56_pilot.py`
- 机器可读结果：`artifacts/codex_gpt56_vlm_pilot_20260924/result.json`
- 固定提示词：`artifacts/codex_gpt56_vlm_pilot_20260924/prompt.txt`
- 结构化响应：`artifacts/codex_gpt56_vlm_pilot_20260924/PRB*_response.json`
- 双图输入：`artifacts/waste10_full_C_vlm_probability_recalibration_20260923/pairs/PRB*_full.jpg`与`PRB*_crop.jpg`

## 8. 运行说明

本轮没有OpenAI API key，使用本机Codex工作版的ChatGPT登录态调用。脚本在临时目录中使用一次性认证副本，执行后自动删除；项目中不保存令牌。Windows代理环境下，脚本从系统证书存储导出公开根证书供子进程完成TLS验证，不关闭证书校验。
