# 当前模型 B 在旧 VLM 实验图片上的表现

本次使用实验室微调后的 YOLO11n-seg 模型 B，在历史 VLM 基线保留的 18 张图片上进行推理和标准实例分割评价。未训练，未调用 VLM。

## 图片与标注核对

18 张图片均已存在于本机冻结公开数据集 test 部分；与 E 盘旧消融证据中的原图逐一比较，18 张文件 SHA256 全部匹配。采用文件清单引用现有图片，没有复制新的图片数据集。

来源构成为 8 张 CODD、10 张 Instance Segmentation 图片，不是此前换背景的实验室图像。当前标准标签共有 567 个实例：concrete 201、brick 10、tile 11、wood 66、gypsum_board 3、foam 12、metal 100、soft_plastic 23、hard_plastic 122、paperboard 19；glass 无标注支持，不计入类别平均。

旧 VLM 缓存有一张 `instseg_mix01_rgb_0335_png_jpg.rf.a3a38921b62fb7abd03e58e72120474e` 没有有效标注，因此旧汇总仅评价 17 张、532 个实例。本机标准数据中该图有 35 个实例，本次评价全部 18 张。旧缓存用固定 10 类 ID 解释标签，本机用统一 11 类；此外旧匹配算法与掩膜定义不同。因此图片一致不意味着旧汇总指标可直接比较，不能把旧 VLM 分类正确率与本轮 mAP 排名。

这些图片位于当前公开数据集的 test，不是其 train；属于小规模已查看的公开测试子集，不视为新的独立跨场景实验室测试。

## 模型与设置

权重：`artifacts/lab_model_b_test_20260904/frozen_model_b/weights/best.pt`，SHA256 `f5eabf2a83b5169fc3f15ec9d39f07a395b485f824ca1966237aecc4711dbd79`。

标准评价：Ultralytics 8.4.66，imgsz=640，GPU 0，batch=4，workers=2，标准验证置信度扫描。预测展示另用 conf=0.10、NMS IoU=0.7、batch=1；图上的阈值不等于下表 P/R 取值工作点。mAP 也不同于固定阈值类别无关召回率。

|指标|检测框|实例掩膜|
|---|---:|---:|
|Precision|50.92%|53.51%|
|Recall|47.40%|41.36%|
|mAP50|43.63%|41.31%|
|mAP50–95|35.70%|29.17%|

## 解读

模型 B 在本批公开场景中的表现仍有明显不足。可视化中，部分分离摆放的物体框比较完整，但复杂堆叠图像中存在大范围掩膜、重复候选和材料混淆。具体实例正确性应以逐图标注和匹配为准，不能仅凭彩色叠图下结论。

本批 metal 的 mask mAP50–95 约 13.5%，hard_plastic 约 27.5%，concrete 约 43.3%。gypsum_board 仅有 3 个实例，结果不稳定；类别 P=1、R=0 之类值是工作点统计，不能理解为该类识别完美。

本轮验证说明“模型 B 在原实验室图像上效果好”不等于在所有公开场景都好。这可能涉及场景差异、尺度、遮挡与微调后的分布适配，但仅本轮不能确定为遗忘。若要判断实验室微调是否损害公开场景性能，需要将模型 A 在相同 18 张、相同标准标签上评价，不能拿 A 的完整 831 张平均与 B 的这 18 张直接相减。

### 后续同图对照：模型 A 已完成

随后使用冻结的公开训练模型 A，在完全相同的 18 张图片、567 个标准标注实例、imgsz=640、batch=4 与相同验证程序上完成评价，权重 SHA256 为 `5595b834388fa05ff2cf9a15f5913d043f1ad97db64af2a760b1647922f9a5bb`。结果位于 `evaluation_model_a/`。

|指标|公开训练 A|实验室微调 B|
|---|---:|---:|
|Box mAP50|81.66%|43.63%|
|Box mAP50–95|73.27%|35.70%|
|Mask mAP50|81.29%|41.31%|
|Mask mAP50–95|64.93%|29.17%|
|Mask Precision|89.75%|53.51%|
|Mask Recall|75.08%|41.36%|

该同图、同标签对照显示：B 相对 A 在此公开子集存在明确性能回退，Mask mAP50–95 下降 35.76 个百分点。这与只用实验室数据继续微调后偏向目标环境、削弱原域能力的现象一致，是“原域能力遗忘/适配偏移”的证据，但不足以证明全部公共数据或每个类别都以相同比例下降。

A 的该子集分数也低于其完整公开测试集平均，不能期待小子集自动等于大测试集指标；例如本批 gypsum_board 仅 3 个实例且表现很差，会影响逐类别平均。B 的进一步下降不能仅用“这批图难”解释，因为 A 在同一批明显更好。

后续公开图片上的 VLM 增益不宜只相对于明显退化的 B 宣称优势，应至少同时保留 A 的同图结果。若目标为一个模型同时覆盖公开与实验室环境，可使用已有公开训练数据与实验室训练数据开展混合/回放微调，并在两域验证集同时选择模型；这属于待执行实验，不在本轮启动训练。不得从本批 test 回流图片进入训练。

完整属性一致性复核可在这些候选上检查错误接受，但不能将未定位物体或不准掩膜视为其已解决的问题。

## 单张耗时

RTX 5060 Laptop GPU、FP32、batch=1、imgsz=640、conf=0.10。预热 10 次，18 张各重复 3 次，共 54 个同步计时样本：

- predict 完整调用平均：22.90 ms/张。
- P95：28.06 ms/张。
- 框架记录网络推理部分平均：11.40 ms/张。

完整调用包含本地图片读取、预处理、推理和后处理；不含加载权重、保存、掩膜多边形提取、VLM 或机器人动作。标准 val 输出的分摊速度包含不同批处理/预热条件，不替代本计时。

## 文件

- [18 张预测总览](../../artifacts/current_yolo_vlm_images_20260904/overview.jpg)
- [标准指标](../../artifacts/current_yolo_vlm_images_20260904/evaluation/overall_metrics.json)
- [逐类别指标](../../artifacts/current_yolo_vlm_images_20260904/evaluation/per_class_metrics.csv)
- [数据与原图哈希核对](../../artifacts/current_yolo_vlm_images_20260904/manifest.json)
- [预测框与掩膜](../../artifacts/current_yolo_vlm_images_20260904/predictions_conf010.json)
- [逐次耗时](../../artifacts/current_yolo_vlm_images_20260904/timing.json)

可复现脚本：`paper_experiments/scripts/run_current_yolo_on_vlm_images.py` 与 `evaluate_current_yolo_vlm_images.py`。前者拒绝覆盖已有结果；后者使用引用式图片清单直接调用验证，再复用项目指标导出模块。通用 evaluate_yolo_seg.py 目前只支持目录计数，本次未修改其行为。
