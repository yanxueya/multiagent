# 可辨认目标验证集：YOLO+qwen3.8-max十例压力测试

本轮是有意平衡的开发诊断，不是准确率估计。候选来自新val；固定C-60、640输入、short-side@640≥64、0.30≤C<0.85；本轮不使用类别分差门槛。

|ID|YOLO|GT|C|分差|VLM|状态|替换后|
|---|---|---|---:|---:|---|---|---|
|A01|foam|hard_plastic|0.815|0.663|gypsum_board|supported|错误|
|A02|hard_plastic|foam|0.618|0.611|foam|supported|正确|
|A03|hard_plastic|foam|0.401|0.395|foam|supported|正确|
|A04|hard_plastic|soft_plastic|0.724|0.693|soft_plastic|supported|正确|
|A05|paperboard|hard_plastic|0.769|0.738|gypsum_board|supported|错误|
|A06|gypsum_board|gypsum_board|0.626|0.610|paperboard|supported|错误|
|A07|hard_plastic|hard_plastic|0.846|0.846|soft_plastic|supported|错误|
|A08|paperboard|paperboard|0.467|0.459|paperboard|supported|正确|
|A09|wood|wood|0.513|0.513|gypsum_board|supported|错误|
|A10|foam|foam|0.788|0.783|foam|supported|正确|

YOLO原始正确5/10；GLM Top-1正确5/10；自动替换纠正3、改坏3、净收益0。

正式系统仍不默认自动替换：不同类别的supported结果只触发语义冲突/暂缓。该批数据标签尚存在噪声，个案需结合双图人工核验。
