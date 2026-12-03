# 精简提示词与已有图片小规模属性实验清单

2026-09-09。已选图，尚未调用VLM；尚未运行C-60映射这20个关注实例。无需为本轮重拍照片。

## 1. 精简后的输入输出

[System发送原文](../protocols/three_threshold_v1/attribute_system_compact_v1_1.txt)；[User发送原文](../protocols/three_threshold_v1/attribute_user_compact_v1_1.txt)；[配置与哈希](../protocols/three_threshold_v1/attribute_prompt_manifest_compact_v1_1.json)。使用compact_v1_1候选版，上一版保留历史，不混用响应缓存。

提示词正文由4008字符降到2083字符，减少48.0%。这是字符计数，不是实际token计数；模型分词、图像计费与服务缓存会影响实际成本，必须以返回usage为准。

输入仍为两张同坐标目标裁剪：原RGB＋定位轮廓图；不发送整幅场景、完整研究文档、类别表或KG规则。每个候选单独一次请求，不携带历史对话。图片会消耗输入额度，因此控制候选数量也很重要。

输出契约不改：target_status与原因；7维属性＋6项结构线索；每项value、observability、evidence。只保留短观察依据，建议12字符以内，最多30字符，不要求长篇解释。保留必要词义说明，避免为了省字把“没看到”和“不存在”混淆。

max_tokens暂保留3072作为防截断上限，不意味着每次必须生成3072个token。不为了省费把上限设得过低导致不完整JSON。实际输出长度及总token在小试中记录；本轮不预报未经实测的价格或耗时。

## 2. 选哪些图

12张原图、20个预选关注实例，按现有类别标注覆盖11类。只引用现有文件，没有复制整套数据或改动原划分。实例类别来自现有标签，不是本轮人工重新鉴定；材料类别标签也不是属性真值。

|来源|图片数|关注实例数|用途|
|---|---:|---:|---|
|实验室val|4|8|原实验环境，检查目标对应、常见外观及弱光|
|公开val|6|8|补充类别与复杂背景，含实验室缺少的石膏板标注|
|已有换背景图片|2|4|换背景开发诊断；原目录名test不等于本轮独立测试|

|编号|原图（点击打开）|图中现有标注类别|本轮关注实例|
|---|---|---|---|
|P01|[train__D0002_jpg.rf.TuEyUxn17dgBJnyCJp3g.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_20260904/images/val/train__D0002_jpg.rf.TuEyUxn17dgBJnyCJp3g.jpg)|foam|foam（标签第2行）; foam（标签第1行）|
|P02|[train__D0007_jpg.rf.kpGns8zAcGNl2fTaSvGy.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_20260904/images/val/train__D0007_jpg.rf.kpGns8zAcGNl2fTaSvGy.jpg)|soft_plastic|soft_plastic（标签第2行）; soft_plastic（标签第1行）|
|P03|[train__D0019_jpg.rf.BSpvlZxrCQq1JQNDhmQc.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_20260904/images/val/train__D0019_jpg.rf.BSpvlZxrCQq1JQNDhmQc.jpg)|glass|glass（标签第2行）; glass（标签第1行）|
|P04|[train__D0020_jpg.rf.NW0DBeUUqvoc5FOSodKN.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_20260904/images/val/train__D0020_jpg.rf.NW0DBeUUqvoc5FOSodKN.jpg)|hard_plastic|hard_plastic（标签第1行）; hard_plastic（标签第2行）|
|P05|[codd_2937.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/codd_2937.jpg)|brick, concrete, foam, gypsum_board, hard_plastic, tile, wood|gypsum_board（标签第10行）|
|P06|[instseg_mix01_rgb_0150_png_jpg.rf.81ba8deb75cc3b0ac480395eaa143113.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/instseg_mix01_rgb_0150_png_jpg.rf.81ba8deb75cc3b0ac480395eaa143113.jpg)|concrete, hard_plastic, metal, paperboard, soft_plastic, wood|metal（标签第5行）|
|P07|[glassdebris_v5_train_image15_jpeg.rf.4369a3005b8a9442a59bd38f6f5a6acf.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/glassdebris_v5_train_image15_jpeg.rf.4369a3005b8a9442a59bd38f6f5a6acf.jpg)|glass|glass（标签第2行）|
|P08|[instseg_mix01_rgb_0182_png_jpg.rf.f1a9df685767200b3a9867372d496c77.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/instseg_mix01_rgb_0182_png_jpg.rf.f1a9df685767200b3a9867372d496c77.jpg)|concrete, hard_plastic, metal, paperboard, wood|paperboard（标签第5行）; paperboard（标签第7行）|
|P09|[codd_2940.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/codd_2940.jpg)|brick, foam, gypsum_board, hard_plastic, tile|tile（标签第12行）|
|P10|[instseg_mix01_rgb_0218_png_jpg.rf.1c3d1b7d4f4ffc8e9f886786eaec8d75.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_public_nocdw_20260904_v1/images/val/instseg_mix01_rgb_0218_png_jpg.rf.1c3d1b7d4f4ffc8e9f886786eaec8d75.jpg)|concrete, hard_plastic, metal, paperboard, soft_plastic, wood|wood（标签第8行）; hard_plastic（标签第19行）|
|P11|[train__5ece9e3aeb5ff0254fb7425d10c2871b_jpg.rf.sV9aDUA77Sfm0Lbeuvci.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_background_test_20260904/images/test/train__5ece9e3aeb5ff0254fb7425d10c2871b_jpg.rf.sV9aDUA77Sfm0Lbeuvci.jpg)|brick, concrete, foam, glass, hard_plastic, soft_plastic, tile, wood|brick（标签第9行）; foam（标签第15行）|
|P12|[train__9b26df8809d0b0f5ea0a275b4a92b869_jpg.rf.lbIsGkQYRGFis8n0HCXD.jpg](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/datasets/waste11_lab_background_test_20260904/images/test/train__9b26df8809d0b0f5ea0a275b4a92b869_jpg.rf.lbIsGkQYRGFis8n0HCXD.jpg)|brick, concrete, foam, paperboard, soft_plastic, wood|concrete（标签第5行）; paperboard（标签第7行）|

图片总览：

![12张图片总览](C:/Users/12279/Documents/multiagent/subprojects/dynamic-waste-kg/artifacts/attribute_pilot_plan_20260909/contact_sheet.jpg)

机器可读清单：[原图路径、图像/标签哈希、关注实例](../../artifacts/attribute_pilot_plan_20260909/selection_manifest.json)。标签行号从1开始，仅供定位与审核；不得把真值类别、真值mask或行号对应的类别提示发送给VLM。

## 3. 选图依据与限制

先按现有标签的类别覆盖选择，每图至少有2个外接框面积占整图0.5%以上的标注实例；优先补齐未覆盖类别，同等条件尽量减少无关实例数，按文件顺序确定并列。公开部分优先保证石膏板覆盖；关注实例再按类别覆盖与外接框面积确定。此阈值只是本次可观察性选样条件，不是YOLO路由阈值。

已查看12图总览：实验室图存在暗背景和较暗目标；公开图包含拥挤混合物、板状物、薄片及局部反光；换背景图存在遮挡与材质相似目标。总览不能证明每个目标具有某项内部结构，相关属性看不清应输出unknown。

本次偏向可观察、较大目标，用于检查契约与属性可用性，不代表全体难例分布。公开图及换背景图存在相近拍摄布局，不把20个物体当20个独立场景；统计保留image_id与source，正式实验按原始拍摄组隔离。文件名中的train__或train是历史导出命名，实际归属以当前清单路径为准。

这12张统一登记为开发/pilot使用。原实验室test和831张公开test不加入本轮。既往测试曾反复使用不能因此恢复独立性；以后新实验不能把本轮选图结果作为未参与设计的最终测试表现。

## 4. 实际运行顺序

1. 固定本清单，使用C-60冻结last权重，640输入、既定NMS与候选上限在12图上推理。旧C-20缓存不适用。
2. 对20个关注GT按类别无关的框IoU进行一对一候选配对（IoU至少0.5；按IoU降序，编号打破并列），只用GT确定审核对应关系。候选缓存最低分0.01，不把它当已标定Tp。候选使用其自己的预测框与mask裁剪，禁止用GT补边或改框。被漏掉的关注目标记为前端缺失，不偷偷换成成功检测对象。
3. 最多20个已配对候选调用主模型GLM一次。先看P01、P03、P05各首个可配对关注实例的3次响应，确认格式和目标对应；没有可配对项则记录缺失。无协议故障再完成剩余候选，总预算仍不超过20次逻辑请求，网络重试另记尝试数。不同时开启两种VLM。
4. 保存原始响应、解析结果、两张实际输入图片、耗时、token、错误原因。不得重抽响应挑最优。
5. 人工逐项审核可见依据，区分提取错误、无法观察、词表不足、目标对应问题。记录自动规则拟议输出，但不调整三阈值或用本小样本宣称整体精度提高。

这里20项是关注GT清单，不是已经生成的20个YOLO候选。实际VLM调用数可能少于20；图中其他候选不自动追加付费调用。此设计便于小试审查，不替代后续面向全部候选（含背景误检）的端到端评价。

## 5. 本轮验收要看什么

报告合法JSON数量/请求数、正确目标对应数、每属性可观察数量、人工核对正确/错误/无法判定数量、high属性中的错误、规则通过/改类/拒答数量、实际token与延迟。分母明确区分20个计划目标、配对候选、实际请求、有效响应；零分母写NA。

不预设“必须超过某个准确率”后反复改提示。出现格式不兼容或明确词义歧义才修订并升版；观察本就不可得时保留unknown。若多个类别共有属性、规则无区分能力，应报告规则局限，不能诱导VLM补出期望线索。

当前已有图可完成这轮实验。只有后续明确发现某个关键结构在所有现有照片中都不可见，才讨论是否放弃该结构、缩小研究主张或补少量针对性照片；本轮没有重拍要求。
