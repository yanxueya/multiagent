# 收紧类别描述后的配对重测

同一10个双图、YOLO候选和人工裁决标签；只修改soft_plastic、hard_plastic、gypsum_board的类别边界及“不足时ambiguous”规则。策略结果按supported采用VLM类别、ambiguous/unknown保留YOLO计算。

|模型|原VLM Top-1|新VLM Top-1|新ambiguous|原策略最终|新策略最终|
|---|---:|---:|---:|---:|---:|
|glm|5/10|5/10|2|5/10|6/10|
|qwen|6/10|7/10|2|6/10|8/10|

|模型|ID|人工类别|YOLO|原VLM|新VLM|新状态|
|---|---|---|---|---|---|---|
|glm|A01|hard_plastic|foam|concrete|concrete|supported|
|glm|A02|foam|hard_plastic|foam|foam|supported|
|glm|A03|foam|hard_plastic|foam|foam|supported|
|glm|A04|soft_plastic|hard_plastic|tile|glass|ambiguous|
|glm|A05|paperboard|paperboard|gypsum_board|gypsum_board|supported|
|glm|A06|paperboard|gypsum_board|paperboard|paperboard|supported|
|glm|A07|hard_plastic|hard_plastic|soft_plastic|soft_plastic|ambiguous|
|glm|A08|paperboard|paperboard|paperboard|paperboard|supported|
|glm|A09|wood|wood|gypsum_board|gypsum_board|supported|
|glm|A10|foam|foam|foam|foam|supported|
|qwen|A01|hard_plastic|foam|gypsum_board|gypsum_board|ambiguous|
|qwen|A02|foam|hard_plastic|foam|foam|supported|
|qwen|A03|foam|hard_plastic|foam|foam|supported|
|qwen|A04|soft_plastic|hard_plastic|soft_plastic|soft_plastic|supported|
|qwen|A05|paperboard|paperboard|gypsum_board|gypsum_board|ambiguous|
|qwen|A06|paperboard|gypsum_board|paperboard|paperboard|supported|
|qwen|A07|hard_plastic|hard_plastic|soft_plastic|hard_plastic|supported|
|qwen|A08|paperboard|paperboard|paperboard|paperboard|supported|
|qwen|A09|wood|wood|gypsum_board|gypsum_board|supported|
|qwen|A10|foam|foam|foam|foam|supported|

新提示没有让所有Top-1都正确，但ambiguous能够阻止部分错误覆盖。该10例按5个旧标签错类和5个旧标签正确进行选择，且之后又有人工作真值修订，不能作为总体性能或最终阈值证据。
