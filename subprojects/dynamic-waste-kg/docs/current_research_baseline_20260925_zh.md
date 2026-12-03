# 当前研究基线：数据、模型、三阈值、提示词与知识图谱

冻结日期：2026-09-25  
用途：项目开发、实验复现与论文写作的统一事实入口

## 1. 结论摘要

当前主线是：

```text
完整标注10类数据
  -> YOLO11n-seg模型A
  -> 公开回放＋实验室数据混合微调得到模型C
  -> 三阈值选择性Qwen复核
  -> 三层动态知识图谱保存状态与证据
```

Qwen只确认YOLO原类别，不自动改类，不生成或修正掩膜。KG保存长期类别知识、短期对象状态和追加式事件，不执行视觉分类。当前研究证据支持“定位有效实例上的高可靠选择性语义确认”，尚不支持“YOLO＋Qwen端到端显著优于纯YOLO”或“Qwen提高Mask mAP”。

## 2. 当前10类体系

|ID|类别|来源语义|
|---:|---|---|
|0|`mineral_aggregate`|旧`concrete`＋`brick`＋InstSeg宽口径`aggregate`|
|1|`tile`|旧ID 2|
|2|`wood`|旧ID 3；InstSeg timber映射为wood|
|3|`gypsum_board`|旧ID 4|
|4|`foam`|旧ID 5|
|5|`metal`|旧ID 6|
|6|`soft_plastic`|旧ID 7|
|7|`hard_plastic`|旧ID 8；CODD plastic采用硬塑料口径|
|8|`paperboard`|旧ID 9；cardboard映射为paperboard|
|9|`glass`|旧ID 10|

`unknown`不参加YOLO训练，也不是长期`WasteCategory`；它只能由人工复核写入短期未知样本层。

合并砖与混凝土的原因是InstSeg的`aggregate`本身包含混凝土、砖、石和骨料，旧版强制映射到`concrete`造成跨来源监督冲突。当前做法保留来源追溯，同时将不可稳定细分的矿物类目标统一为操作类别`mineral_aggregate`。

## 3. 当前公开与实验室数据

### 3.1 公开数据

入口：`datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml`

|划分|图像|原始标注行|
|---|---:|---:|
|train|3,774|89,316|
|val|797|20,615|
|test|838|17,689|
|合计|5,409|127,620|

来源：CODD 2,660图/15,203实例，InstSeg 2,501图/110,530实例，GlassDebris 248图/1,887实例。InstSeg按完整拍摄序列隔离划分；无尺寸、边缘或掩膜质量过滤。公开test经Ultralytics内部处理使用17,684个有效实例。

### 3.2 实验室数据

入口：`datasets/waste10_lab_mineral_20260921_v1/data.yaml`

|划分|图像|实例|
|---|---:|---:|
|train|167|475|
|val|36|92|
|test|36|107|
|predict_only|11|无标签|

实验室标注共239图、674实例；没有`gypsum_board`。实验室test较小，metal、soft_plastic和glass分别只有3、4和5个实例，因此高指标只证明该受控实验室域适配成功。

### 3.3 模型C混合数据

入口：`datasets/waste10_mixed_full_ft_20260923_v1/data_labval.yaml`

|组成|独立图像|每轮条目|原始实例行|
|---|---:|---:|---:|
|完整公开train回放|167|167|3,777|
|实验室train×3|167|501|1,425|
|合计|334|668|5,202；Ultralytics有效5,201|

公开回放覆盖全部10类；训练数据与公开/实验室val、test无SHA-256完全图像重合。

## 4. 模型A与模型C

模型A由COCO预训练`yolo11n-seg.pt`在完整公开train上训练100轮。模型C保持相同YOLO11n-seg结构，从模型A继续训练60轮，目标是适配实验室域并通过公开回放限制遗忘。

|模型/测试域|Mask P|Mask R|Mask mAP50|Mask mAP50–95|
|---|---:|---:|---:|---:|
|A / 公开test|0.9146|0.8409|—|0.7081|
|A / 实验室test|—|—|—|0.3065|
|C / 公开test|0.8767|0.8316|0.8771|0.6852|
|C / 实验室test|0.9850|0.9536|0.9950|0.9237|

模型C相对A在公开域下降0.0229，在实验室域提高0.6172。该结果证明数据与域适配策略有效，不是YOLO结构创新。

模型C最终权重：

```text
SHA-256 76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
```

## 5. 三阈值

\[
(T_p,T_r,T_a)=(0.02,0.40,0.80).
\]

|区间|处理|
|---|---|
|\(C<T_p\)|丢弃，不创建实例|
|\(T_p\le C<T_r\)|保留为人工复核，不调用Qwen|
|\(T_r\le C<T_a\)|调用Qwen，只做Top-1一致确认|
|\(C\ge T_a\)|直接接受YOLO|

### 5.1 `Tp`如何得到

以`conf=0.01`为候选生成基准，要求公开val和实验室val的类别无关Mask IoU≥0.50定位召回绝对损失均不超过1个百分点：

\[
T_p=\max\{t:\forall d,\ R_d(t)\ge R_d(0.01)-0.01\}.
\]

公开域在0.02时由93.517%降为92.843%，损失0.675个百分点；0.03时损失1.068个百分点，超过约束，因此取0.02。实验室域在0.01与0.02均为97.826%。

### 5.2 `Ta`与`Tr`如何得到

高置信直通精度：

\[
P_{high}(t)=\frac{N(C_i\ge t\land y_i=1)}{N(C_i\ge t)}.
\]

`Ta=0.80`是候选点中高置信YOLO直接分支首次达到95%开发精度目标的最低点，实测95.32%。固定`Ta=0.80`后，`Tr=0.40`是VLM Top-1一致接受分支首次达到95%开发精度目标的最低点，实测95.37%。该顺序避免使用人为加权总分。

验证开发样本中，`Tr=0.40, Ta=0.80`得到279项自动接受、266项正确，接受精度95.34%，同覆盖量比纯YOLO多13项正确。三阈值绑定模型C、640输入、NMS IoU 0.70和`max_det=300`。

## 6. Qwen提示词与裁决

VLM使用带洋红标记的原图和30%扩边无标记裁剪图，不接收YOLO类别或置信度。当前V3输出四字段：Top-1、Top-2、支持证据和反对证据；不输出`decision`或自报置信度。

\[
g_i=\mathbf 1(\hat c_i^V=c_i^Y),\qquad
z_i=\mathbf 1(C_i\ge T_a)+\mathbf 1(T_r\le C_i<T_a)g_i.
\]

VLM不同类别只触发人工复核，不替换YOLO类别。

### 6.1 必须披露的版本差异

700项验证缓存和400项独立test真实调用使用历史V1五字段提示词。后续程序忽略V1的`decision`并按Top-1一致规则重放。当前V3四字段提示词尚未产生同规模独立test证据。因此论文应把“裁决规则验证”与“V3提示词验证”分开表述。

## 7. 独立公开test结论

838张公开test在`conf≥0.01`产生30,800个候选：3,339个低于`Tp`，10,273个进入人工复核，4,108个进入Qwen区间，13,080个高置信直通。

从Qwen区间四个置信层各按固定规则抽100项，共400项、来自247张图，399项返回合法响应。分层扩展到4,108个候选后：

- 定位有效条件下语义接受精度：94.37%；
- 端到端接受精度：66.05%；
- 正确结果保留率：71.40%；
- 错误候选拦截率：63.93%。

整体三阈值流水线估计自动输出15,281.05项、正确13,829.77项、精度90.50%；同数量纯YOLO Top-K正确13,748项、精度89.97%。点估计多81.77项正确结果，但bootstrap 95%区间为−64.81至+219.32，跨0，不能声称总体显著提升。

399次成功调用共691,662 token，平均1,733.49 token/次；平均延迟3.95 s，中位3.93 s，P95为5.09 s。VLM区间占`C≥Tp`候选14.96%，体现选择性调用，但公开密集场景仍不具备实时性证据。

## 8. 知识图谱的作用

三层结构：

1. 长期知识层：10个`WasteCategory`，保存风险、易碎性、抓取先验和默认处理策略；
2. 短期记忆层：`Scene`、`ObjectInstance`、`UnknownSample`、`UnknownCluster`；
3. 事件日志层：Detection、VLMReview、DepthUpdate、HumanReview、Planning、Execution、SceneTransition和KnowledgeEvolution八类事件。控制器成功不直接等于目标移除；只有动作后场景转移确认`removed`才完成对象任务。

当前VLM结果写入`agree/disagree/unknown/invalid/not_checked`。只有`accepted`实例建立`CONFIRMED_AS`；不一致或无效响应保留`CANDIDATE_OF`并进入人工复核。历史`visual_prototype`和`visual_conflicts`字段只为属性实验兼容，当前Top-1路径不读取。

KG的科学作用是把感知证据、状态迁移、人工复核和后续规划接口统一为可审计事实，不是通过图数据库提高分类准确率。

## 9. 论文中允许和禁止的主张

允许：

- 完整10类模型C在受控实验室域实现显著适配，同时公开域Mask mAP50–95下降2.29个百分点；
- 三阈值减少不必要的VLM调用，并在定位有效实例上形成高精度语义确认；
- KG提供状态一致性、事件溯源和后续规划接口。

禁止：

- 把Qwen接受精度写成Mask mAP提升；
- 宣称端到端显著优于纯YOLO；
- 把V1缓存写成V3提示词输出；
- 宣称KG本身完成分类改进；
- 宣称已经完成真实机械臂抓取、ROS2闭环或现场长期自治。

## 10. 权威文档顺序

1. 当前代码与测试；
2. [知识图谱权威设计](knowledge_seed_zh.md)；
3. 本文；
4. [当前统一逻辑](vlm_system_logic_zh.md)；
5. [完整标注10类公开数据](../datasets/docs/waste10_public_full_seqsplit_20260922_zh.md)；
6. [模型C训练与跨域测试](../paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md)；
7. [三阈值完整取值过程](../paper_experiments/docs/three_threshold_selection_complete_20260924_zh.md)；
8. [独立公开test](../paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md)；
9. [选择性Qwen—KG接口](selective_qwen_kg_integration_zh.md)。

带有“历史、旧11类、草稿、待实现、早期、V1缓存”等标识的文件只用于追溯，不得覆盖当前基线。
