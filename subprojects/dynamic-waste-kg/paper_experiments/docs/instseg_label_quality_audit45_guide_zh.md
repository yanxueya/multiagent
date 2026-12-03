# instseg标签质量无偏初筛：45项操作说明

这一步只回答“经过边缘小目标过滤后，instseg剩余标签是否仍足够可信”。样本不依赖YOLO预测：15个mix序列各抽3个保留实例，每个实例来自不同图片，共45项。它不能评价YOLO或VLM准确率。

## 操作

打开`artifacts/instseg_label_quality_audit45_20260914/sheets/`中的15张图。每张包含3项，左侧原图、右侧裁剪，洋红线为数据集标注掩膜，标题直接显示数据集类别。

在`review_form.csv`填写：

|字段|允许值|含义|
|---|---|---|
|`label_correct`|`yes/no/uncertain`|数据集类别是否正确|
|`corrected_class`|11类名或空白|仅在明确错误且能确定正确类别时填写|
|`target_single_and_clear`|`yes/no/uncertain`|掩膜是否对应单一且足以判断的目标|
|`reason`|固定原因词|`too_small/blurred/mixed_mask/wrong_class/bad_mask/occluded/other`，可用`+`连接|
|`notes`|简短中文|必要时补充原因|

看不清时填`uncertain`，不要猜。类别正确但mask形状不理想时，`label_correct=yes`、原因填`bad_mask`；掩膜同时混入多物体则`target_single_and_clear=no`。

## 如何解释结果

抽样按序列等权，每个序列3项，不按全体实例比例加权。45项适合筛查严重标签问题，样本量不足以给出精确的全数据错误率。若错误和不确定集中在少数序列，应优先停用或重标这些序列；若普遍分布于多数序列，instseg只能作为弱标注预训练来源，不能作为干净验证/测试真值。

完成后先计算：可判断标签错误率、不可判断比例、涉及序列数、类别分布及mask问题。只有这一步完成后，才决定是否值得清洗30图/90图关键帧。

## 文件

- `artifacts/instseg_label_quality_audit45_20260914/review_form.csv`
- `artifacts/instseg_label_quality_audit45_20260914/sheets/`
- `artifacts/instseg_label_quality_audit45_20260914/pairs/`
- `artifacts/instseg_label_quality_audit45_20260914/manifest.json`
- `scripts/data/build_instseg_label_quality_audit.py`
