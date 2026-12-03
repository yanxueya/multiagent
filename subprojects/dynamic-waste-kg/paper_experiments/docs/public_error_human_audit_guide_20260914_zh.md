# 公开验证集错类候选人工审核指南

## 目的

先确认哪些候选属于“YOLO定位可靠、图像证据充分、类别确实错误”，再决定是否值得做VLM纠错实验。当前审核不是让人重新标完整数据集，也不是最终测试。

已从公开val的457个初筛机会中固定抽取60个候选：低、中、高置信度各20个，每张原图最多一个，尽量分散混淆类别和目标尺寸。60项来自60张不同图片。审核图和表不显示YOLO类别与数据集标签，答案键在审核完成前不要打开。

## 你需要完成的操作

1. 依次打开`sheets/sheet_01.jpg`至`sheet_15.jpg`。每个编号左侧为原图定位，右侧为30%扩边裁剪；洋红线是同一个YOLO预测掩膜。
2. 打开`review_form.csv`，只填写下面5个判断字段及备注。建议每次审核10—15项，避免疲劳。
3. 不猜材料类别，也不要打开`answer_key.json`。第一轮只确认候选和图像是否适合用于语义纠错实验。
4. 完成60项后再解盲，用答案键判断数据标签、YOLO类别及混淆类型。解盲脚本应在表单完成后运行，避免反向修改主观判断。
5. 只有合格机会数量、图片分布和类别分布足够时，才建立“错类候选+正确对照”的固定GLM试验；否则停止，不继续调prompt。

## 第一轮完成结果与第二轮操作

第一轮表单已于2026-09-14冻结，SHA-256为`fc6e7e91e3dbf393102d873d54788a0b3dd034839b0bfba91ee77567600127f1`。60项中定位有效59、单目标59；视觉充分39、不充分19、不确定2。三项同时为yes的暂定机会为38个，尚未通过标签审核。

第二轮使用`review_form_phase2.csv`。此表保留第一轮判断，并显示`yolo_class`和`dataset_label`。只需填写：

- `label_judgement`：`dataset_label_correct / yolo_class_correct / both_plausible / neither / uncertain`；
- `corrected_material_if_needed`：只有`neither`时填写你认为的11类名称，无法判断留空；
- `phase2_notes`：说明标签是否合理及明显依据。

请不要回改第一轮字段。视觉不充分的项目仍可检查明显标签错误，但不进入自动VLM纠错组。完成后再统计真正合格错类数。

## 关于instseg逐帧数据的新审计

文件名可解析出`mix01`至`mix15`共15个序列；15个序列全部跨越train/val/test，且帧号范围交错。例如mix01在train/val/test分别为215/59/48张。现有划分清除了完全重复和同名编号，却没有实现序列级隔离。

因此，现有instseg val/test只能作为同场景、同序列分布评价，不能支撑新背景或新物体迁移结论。序列前缀和交错帧强烈表明存在场景级泄漏风险；在缺少源元数据时，不能进一步断言每一帧一定是同一个物体实例。

正式泛化实验应把同一`mixXX`整体放入一个split，或者更严格地把instseg仅作为训练/开发来源，使用不同数据源或新场景作为外部测试。当前831张公开test在这一问题修复前也不能被称为独立跨场景测试集。

## 边缘小目标如何纳入pipeline

不要从原始检测评价中静默删除。系统同时保存两种口径：

1. `all_visible_instances`：继续报告全体标注实例的检测/分割结果，披露小目标和截断目标；
2. `actionable_instances`：只有当前视野内足够完整、视觉充分并满足机械臂最小操作尺度的实例，才进入语义复核和后续动作候选。

边缘截断实例在视频中优先标记为`defer_until_complete_view`，等待后续帧完整进入视野；当前帧不调用VLM、不执行抓取。像素过小实例标记为`non_actionable_small`。这不是把它错误地当背景，而是明确说明当前不具备语义确认或机械臂操作条件。

最终最小尺度应由相机距离、标定和夹爪最小可抓尺寸确定。当前没有深度/固定几何映射，不能把32或64像素写成普遍物理阈值。第一轮仅显示：小目标13项中9项不充分、4项充分；中等目标17项中10项不充分、2项不确定、5项充分；大目标30项全部充分。该选择性错例样本不能直接拟合正式阈值。

## 每个字段怎么填

统一使用以下值，不留模糊的自然语言替代。

|字段|允许值|判断标准|
|---|---|---|
|`localization_valid`|`yes/no/uncertain`|洋红掩膜是否主要覆盖一个实际垃圾目标；形状可不完美，但不能主要落在背景或多个物体上|
|`annotation_valid`|第一轮填`hidden`|盲审时类别标签不可见；解盲后再填`yes/no/uncertain`|
|`single_target`|`yes/no/uncertain`|标记区域是否主要对应单个实例；堆叠但能分清目标可填yes|
|`visually_sufficient`|`yes/no/uncertain`|仅凭双图，是否能看到足以区分材料类别的可见证据；“大”不等于充分，“细长”不等于不充分|
|`ambiguity_reason`|见下方固定词|仅在no/uncertain时填写，可用`+`连接多个原因|
|`notes`|简短中文|例如“掩膜同时包含塑料与泡沫”“目标清晰但材料类别肉眼相近”|

`ambiguity_reason`固定词：

```text
too_small太小  
blurred模糊
occluded遮挡  
mixed_objects混合物体  
background_leakage背景泄露 
truncated截断  
similar_materials相似材质  
annotation_suspect标注可疑
other其他

 



```

## 合格复核机会

解盲后，只有同时满足以下条件才进入VLM错类组：

```text
localization_valid = yes
annotation_valid = yes
single_target = yes
visually_sufficient = yes
YOLO class != dataset label
```

任何一项为no都要分流：定位或混物体问题归YOLO/标注审计；图像证据不足归待复核，不用VLM强猜；标签可疑归数据清洗。

## 后续GLM实验怎么构成

审核后，不直接对全部合格错例调用。先按不同图片、混淆对和置信度分层，再加入数量相当的定位可靠YOLO正确对照。最终同时报告：纠正数、改坏数、双方都错、弃权、正确实例召回率、错误接受数和调用成本。

公开val用于确定规则；831张公开test保持封闭，直到候选规则、输入、GLM版本和裁决方式全部冻结。当前60项及其源图均不能再作为独立最终测试。

## 文件位置

- 审核图：`artifacts/public_error_review_pack_20260914/sheets/`
- 可逐项放大的双图：`artifacts/public_error_review_pack_20260914/pairs/`
- 填写表：`artifacts/public_error_review_pack_20260914/review_form.csv`
- 第二轮标签审核表：`artifacts/public_error_review_pack_20260914/review_form_phase2.csv`
- 第一轮汇总及instseg序列审计：`artifacts/public_error_review_pack_20260914/phase1_summary_and_sequence_audit.json`
- 冻结抽样说明：`artifacts/public_error_review_pack_20260914/manifest.json`
- 答案键：`artifacts/public_error_review_pack_20260914/answer_key.json`，审核前不要打开
- 生成脚本：`paper_experiments/scripts/build_public_error_review_pack.py`
