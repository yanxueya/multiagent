# instseg逐帧数据问题与修复决策

## 结论

当前`waste11_public_nocdw_20260904_v1`保持不动，作为历史公开基线版本。现有C权重继续可用于复现实验，但其公开val/test不能作为跨新场景泛化证据。

新建版本必须同时处理两个问题：`instseg`序列跨split泄漏，以及实例标签噪声。小目标按实例处理，不删除整张图片。现已独立生成`waste11_public_actionable_seqsplit_20260914_v1`；原始v1、图片和权重没有被覆盖。

## 人工审核的直接证据

第一轮60个冲突候选盲审：定位有效59、单目标59；视觉充分39、不充分19、不确定2。第二轮用户已确认并修正笔误：`D=dataset label正确`、`Y=YOLO class正确`，其余为`UNCERTAIN`。

在39个视觉充分候选中：18项选D、16项选Y、5项UNCERTAIN。进一步要求定位有效且单目标后剩38项：17项D，16项Y，5项UNCERTAIN。由于样本预先限定为YOLO与数据集标签冲突，不能据16/38估计全数据标签错误率；但它证明潜在复核机会中存在大量标签争议，不能把全部冲突当作YOLO错误或VLM测试真值。当前真正值得后续语义复核的人工确认错类只有17项。

第二轮表中的`annotation_valid`仍保留第一轮的`hidden`，具体标签判断由`label_judgement`承载。原始表和哈希保持不改，汇总文件单独生成。

## 序列泄漏

`instseg`含`mix01`至`mix15`共15个可解析序列。15个序列全部跨train/val/test，且帧号范围交错。现有清洗排除了完全重复图和同名编号，却没有隔离相邻帧或整个拍摄序列。

因此当前高mAP同时包含模型对相同背景、重复物体外观和相邻帧分布的学习。它仍可作为同分布基线，但不能支持“迁移到新背景、新物体”的主张。确切的同一物体身份缺少源元数据，不能只凭文件名断言每帧均为同一实例。

## instseg对类别体系的影响

当前公开数据标签行约127620条，其中instseg为110530条。按来源标签统计：

- CODD：15203，覆盖brick、concrete、tile、hard_plastic、foam、gypsum_board、wood；
- instseg：110530，覆盖concrete、wood、hard_plastic、paperboard、metal、soft_plastic；
- glassdebris：1887，只覆盖glass。

若直接删除instseg，公开数据将失去metal、soft_plastic和paperboard来源，并大幅减少wood/hard_plastic，因此不建议直接整源删除。它应降为“待清洗的弱标注/预训练来源”，不能继续主导干净验证和外部测试。

## 边缘小目标规模

统计定义：多边形任一点距离原图边界不超过2像素视为edge；原图几何按`min(640/w,640/h)`缩放，最小旋转包围矩形短边为`short640`。这是描述性代理，不等于物理抓取尺寸。

|规则|涉及实例|占110530比例|
|---|---:|---:|
|贴边|24155|21.85%|
|贴边且short640<16|4886|4.42%|
|贴边且short640<32|12401|11.22%|
|贴边且short640<64|20772|18.79%|
|全部short640<32|58761|53.16%|
|全部short640<64|98826|89.41%|

含“贴边且short640<32”目标的图片为train 1650/1721、val 371/389、test 377/391，共2398/2501。按图片删除会丢失约95.9%的instseg图片，不能采用。`short640≥64`会删除约89.4%的instseg标注，因此它只能被解释为新的可辨认目标任务范围，而不是轻量清洗。

## 2026-09-14物化结果

用户复核后确认大量实例过小、肉眼无法可靠分辨，因此最终采用对所有instseg实例生效的`short640≥64`规则，而不再局限于贴边实例。独立版本共保留28794个公开实例，过滤98826个instseg实例；train/val/test分别保留20372/4459/3963个实例。33张图片过滤后为空标注，并作为负样本保留。

这一选择显著降低了metal等以细小碎片为主的类别数量，训练集metal仅余400个实例。后续必须重新训练并按类别报告结果；不得把旧模型在原始高密度标注上的指标与新版本指标直接作同口径比较。过滤台账与完整规则见`datasets/docs/waste11_public_actionable_seqsplit_20260914_v1_zh.md`。

## v2建议设计

### 1. 冻结旧版本

旧数据、旧划分和C权重不改名、不覆盖，论文中标为“原来源划分的同分布基线”。以后修复结果不能与旧结果混称同一个数据集版本。

### 2. 定义两个任务视图

- `full_perception`：保留全部有效标注，评价模型对公开来源原任务的检测和分割能力；
- `actionable_perception`：忽略当前帧边缘截断、视觉证据不足或小于操作尺度的目标，只评价可供机械臂进一步处理的实例。

“忽略”表示不进入VLM和动作队列，并记录`non_actionable_small`或`defer_until_complete_view`；不应伪装成模型已正确识别。视频中的边缘截断目标优先等待后续完整帧。

### 3. 先用保守实例规则生成候选，不立即定稿

第一版仅把“贴边且short640<32”作为人工复核候选，不直接作为最终删除规则。它恰好针对用户指出的“边缘过小”，影响11.22%实例，远小于删除全部小目标。抽查其误删率后，才能冻结阈值。训练和评价必须使用同一预先声明规则。

像素阈值只能描述固定输入下的视觉可辨认性。机械臂最小可抓尺寸最终需要相机标定、距离/深度和夹爪几何确定；当前不能把32像素解释为物理可抓阈值。

用户进一步确认可以忽略边缘过小实例。依据第一轮“全部30个大目标均视觉充分、32–64像素目标仍有较多不充分”的开发观察，已额外生成更保守的预览规则：`edge AND short640<64`。该规则在instseg中拟忽略20772/110530个实例（18.79%），保留89758个；train/val/test分别忽略14362/3311/3099个。2501张图片过滤后均至少保留一个实例，不需要删除图片。

上述边缘规则仍保留为历史预览。最终物化版本采用全部`short640<64`过滤，且不修改v1。它可能忽略仍可辨认的小目标，因而必须在论文中称为任务范围定义或actionable子集，而不是数据清洗自动纠错；完整台账允许逐项撤销。

### 4. instseg按序列分组

同一`mixXX`必须整体属于一个split，不能再随机分帧。由于只有15组，单次划分方差会较大，应报告各序列和类别分布。更稳妥的主结论是：instseg用于训练/开发，跨来源或新拍摄场景作为外部测试；仅在instseg内部划分不能证明新背景迁移。

### 5. 不全量重标110530个实例

从每个序列稀疏抽取间隔较远、目标相对完整的关键帧，利用旧mask作为标注建议，人工校正类别、删除混合mask、标记忽略实例。先建一个干净核心集，再决定其规模。相邻帧不能同时分散到训练和评估。

可采用两阶段训练进行实验比较：大规模原instseg弱标注预训练，随后在干净核心集/实验室训练集微调；并与完全不使用弱标注instseg的模型比较。只有独立测试改善，才能说明弱标注预训练有价值。

### 6. 验证集和测试集要求

验证集用于选择实例过滤规则、阈值和权重；测试集在所有规则冻结后只评一次。现有831张公开test包含与训练相同的instseg序列，修复前不作为跨场景最终测试。真正迁移评价应使用未在训练中出现的新序列、不同数据来源或新的实验室背景/物体组合。

## 下一步实施顺序

1. 确认第二轮缩写含义，冻结人工审核结果；
2. 从12401个“贴边且short640<32”实例分层抽查，估计规则是否误删仍可辨认目标；
3. 按`mixXX`生成序列级划分候选及类别统计，不覆盖旧数据；
4. 生成v2清单预览，报告每类保留/忽略数量和空标签图片；
5. 用户审核清单后再物化全新数据集；
6. 重新训练才可与旧C进行公平对照。

## 已生成的序列级划分预览

在不移动图片、不修改标签的前提下，按过滤后实例数量和六类分布搜索得到：

|新划分|完整序列|图片|保留实例|忽略边缘小实例|
|---|---|---:|---:|---:|
|train|mix01、mix02、mix04、mix06、mix07、mix10、mix11、mix12、mix13、mix14、mix15|1739|62864|14312|
|val|mix05、mix08|364|14503|3562|
|test|mix03、mix09|398|12391|2898|

图片比例约69.5%/14.6%/15.9%，六个instseg类别在三组均有实例。类别平衡依据仍是带噪旧标签；该划分只能作为序列隔离的内部测试，不能替代跨来源或新背景测试。

已准备两级关键帧清单：扩展版每序列6帧，共90图、3468个拟保留实例；首次工作量试验每序列2帧，共30图、1185个拟保留实例。即使30图也需要核对约1185个mask/类别，不建议未估算单图用时就直接全部重标。

更科学的下一步应是从30图中先随机抽取与模型结果无关的标签实例，估计原始标签错误率；此前60项来自YOLO—标签冲突集合，不能估计全数据噪声率。只有无偏抽查确认噪声严重，才决定将instseg整体降为弱标注预训练集，或投入关键帧重标。

## 审计文件

- `artifacts/instseg_actionability_audit_20260914/summary.json`
- `artifacts/public_error_review_pack_20260914/review_form.csv`
- `artifacts/public_error_review_pack_20260914/review_form_phase2.csv`
- `artifacts/public_error_review_pack_20260914/phase1_summary_and_sequence_audit.json`
- `paper_experiments/scripts/audit_instseg_actionability.py`
- `paper_experiments/scripts/unblind_public_error_review.py`
- `artifacts/public_error_review_pack_20260914/phase2_summary.json`
- `artifacts/instseg_actionable_filter_preview_20260914/summary.json`
- `artifacts/instseg_actionable_filter_preview_20260914/ignored_instances.csv`
- `artifacts/instseg_actionable_filter_preview_20260914/image_plan.csv`
- `scripts/data/preview_instseg_actionable_filter.py`
- `artifacts/instseg_sequence_v2_plan_20260914/summary.json`
- `artifacts/instseg_sequence_v2_plan_20260914/all_frames_plan.csv`
- `artifacts/instseg_sequence_v2_plan_20260914/pilot30_keyframes.csv`
- `artifacts/instseg_sequence_v2_plan_20260914/keyframes_for_manual_cleaning.csv`
- `scripts/data/plan_instseg_sequence_v2.py`
