# 全验证集YOLO语义复核机会审计

结论：公开验证集确有足够多的潜在语义复核机会，值得先核对标签与可辨认性；实验室现有验证集没有匹配后错类，不能靠该集合证明VLM纠错收益。此前停止结论仅适用于6图小试，不能扩展到整个数据范围。

在公开集C≥0.30时，495个匹配错类占18934个匹配实例的2.61%。即使全部纠正且不损害任何正确实例，当前固定匹配口径下，正确实例召回率最多增加约2.48个百分点；剩余问题属于未匹配或定位不足。由此可见，应精准筛选复核机会，不能全面改类。

高定位IoU错类中122个置信度≥0.85，说明“高置信度永远不需要复核”会遗漏机会；151个低于0.30，219个位于0.30–0.85。这仅是开发诊断，不据此修改阈值。候选上限100可能限制密集图片的召回，本轮为保持原pipeline口径未改变该上限。

本轮先选全部验证图片再推理：公开822张、实验室36张。不调用VLM、不训练、不改类别/标注，不依据最终测试集挑选复核案例。

固定C权重、imgsz640、rect=False、batch1、NMS IoU0.7、max_det100。每个置信度接受集合独立进行类别无关mask IoU≥0.5贪心一对一配对，之后才检查类别。cv2圆整栅格640，与此前PIL栅格可能存在少量边界差异，不直接拼接旧指标。

## YOLO当前表现

|域|阈值|GT实例|候选|匹配|正确类别|错类|未匹配候选|无匹配GT|精确率|正确实例召回率|匹配后分类准确率|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|public|0.05|19989|26217|19346|18607|739|6871|643|70.97%|93.09%|96.18%|
|public|0.3|19989|21230|18934|18439|495|2296|1055|86.85%|92.25%|97.39%|
|public|0.85|19989|14536|14383|14250|133|153|5606|98.03%|71.29%|99.08%|
|lab|0.05|92|93|90|90|0|3|2|96.77%|97.83%|100.00%|
|lab|0.3|92|92|90|90|0|2|2|97.83%|97.83%|100.00%|
|lab|0.85|92|84|83|83|0|1|9|98.81%|90.22%|100.00%|

精确率=匹配且类别正确/候选；正确实例召回率=匹配且类别正确/GT；匹配后分类准确率=类别正确/已匹配。三者分母不同。不是mAP。无匹配GT包含定位不足，不全等于模型未发现；未匹配候选包含重复、定位不足及潜在标注问题。

## 是否有值得检查的语义复核机会

在0.05保留集合中发现739个匹配后错类，分布在315张图。提高定位要求至mask IoU≥0.75后，有492个候选，来自255张图、255个不同文件内容哈希。
这里称为潜在复核机会：定位重叠较高且当前标签不一致，不代表已经人工确认标注正确、视觉清晰或VLM能够纠正。不能把定位IoU作为上线可获取的门控。

|置信度区间|高定位IoU错类数|涉及图片数|
|---|---:|---:|
|low|151|111|
|middle|219|143|
|high|122|93|

排除已扫描的既往pilot文件名后剩余457个高IoU错类。此排除仅覆盖脚本列出的既往manifest，不是整个项目全部VLM历史的穷尽审查，也不代表独立新场景。

## 高IoU候选的类别混淆

|YOLO→标注|数量|
|---|---:|
|concrete→wood|52|
|wood→concrete|35|
|metal→hard_plastic|34|
|concrete→metal|32|
|metal→concrete|26|
|concrete→hard_plastic|23|
|hard_plastic→metal|21|
|soft_plastic→hard_plastic|19|
|soft_plastic→metal|19|
|hard_plastic→concrete|15|
|wood→hard_plastic|14|
|concrete→soft_plastic|14|
|concrete→paperboard|13|
|brick→tile|12|
|gypsum_board→foam|11|
|wood→paperboard|11|
|soft_plastic→concrete|11|
|paperboard→wood|10|
|metal→soft_plastic|10|
|paperboard→concrete|9|
|hard_plastic→soft_plastic|9|
|foam→concrete|8|
|hard_plastic→paperboard|8|
|hard_plastic→foam|7|
|hard_plastic→wood|7|
|wood→metal|7|
|brick→concrete|6|
|tile→brick|5|
|foam→hard_plastic|5|
|paperboard→hard_plastic|5|
|concrete→brick|3|
|concrete→tile|3|
|hard_plastic→gypsum_board|3|
|tile→concrete|3|
|wood→gypsum_board|2|
|gypsum_board→tile|2|
|wood→foam|2|
|tile→hard_plastic|2|
|soft_plastic→wood|2|
|paperboard→metal|2|
|foam→gypsum_board|1|
|gypsum_board→brick|1|
|foam→brick|1|
|wood→brick|1|
|tile→gypsum_board|1|
|paperboard→soft_plastic|1|
|brick→wood|1|
|metal→wood|1|
|metal→paperboard|1|
|brick→hard_plastic|1|

## 解释与下一步边界

此前6图小试不能代表这里全部图片。若完整验证集确有更多跨图错类，值得先人工审核这些机会；但之前改坏正确实例的证据仍然有效，后续不能只选错例。
候选清单用于机制审计，按YOLO错误挑选后的集合不能用于宣称自然场景pipeline准确率。若做VLM验证，应有两套明确用途：完整图片自然样本评估整体收益；错类与正确对照评估纠错机制，分别报告。
人工审核首先核对标签、单实例定位和可辨认性；同图实例不可当作独立图片。公开数据可能含相邻帧、同场景，文件内容哈希仅排除完全相同文件，不证明场景独立。实验室现有文档记录近似图分组，但不能保证会话/物体完全独立。
此次未进行新的付费调用，不提前选择正式阈值。可靠错类候选及所有图片统计均保存，可先审核，再决定是否存在足够独立样本支撑一次固定协议实验。

## 复现与产物

`paper_experiments/scripts/audit_review_opportunities.py`：完整验证集推理，支持每图缓存续跑。
`paper_experiments/scripts/report_review_opportunities.py`：离线报告。
`artifacts/review_opportunities_fullval_20260914/summary.json`：汇总；`image_index.json`：每图统计；`wrong_candidates.json`：全部错类；`reliable_opportunities.json`：高IoU且不在已扫描pilot中的潜在机会。
