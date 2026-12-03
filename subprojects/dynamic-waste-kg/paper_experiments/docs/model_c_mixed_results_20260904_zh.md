# C：混合微调结果与 A/B 对照

## 结论

首轮混合微调基本保留了公开域能力，同时维持原实验室环境的高分割精度。对换背景诊断图仅有小幅改善，不能据此宣称已实现普遍跨场景泛化。当前 C 更适合作为兼顾已知两域的候选模型；新场景能力仍需单独验证。

## 训练与模型选择

用户完成训练，实际 CSV 为 20 轮、累计 722.233 秒（约 12.04 分钟，不含全部启动与收尾开销）。计划为 30 轮、patience=10；框架 best 对应第 10 轮，last 为第 20 轮，记录与提前停止条件一致。

初始化为冻结 A；501 张公开 train 加 167 张实验室 train，每张实验室图重复采样 3 次；每轮 1002 个条目、668 张独立图。imgsz=640、batch=4、AdamW、lr0=0.0001、seed=0。详细数据见 [数据说明](../../datasets/docs/waste11_mixed_ft_20260904_v1_zh.md)，命令见 [操作记录](mixed_finetune_v1_20260904_zh.md)。

训练配置为 close_mosaic=10，但实际在 20/30 轮结束，不能按计划参数就声称已完成“最后 10 轮关闭 Mosaic”的阶段。不同训练步数使本实验属于实用适配对照，非严格等预算消融。

在测试前，对 best/last 分别运行完整公开 val（822 张）和实验室 val（36 张），按两域 mask mAP50–95 等权平均选择：

|权重|公开 val|实验室 val|两域平均|
|---|---:|---:|---:|
|best，第 10 轮|75.30%|89.39%|82.34%|
|last，第 20 轮|74.84%|90.71%|82.77%|

选择 **last.pt**，选择记录在全部 test 评价之前写入 `selection.json`。仅比较事先指定的 best/last，没有遍历所有中间 checkpoint；两域平均不保证任一域最优。

本次 C 唯一权重引用：`artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt`。

SHA256：`3fc8baa299d295735b3e8ea2b2d124523ca8dcd86ef272570ca2a8b2a8f058a9`。

## C 的测试指标

|数据|图数|Box mAP50|Box mAP50–95|Mask mAP50|Mask mAP50–95|
|---|---:|---:|---:|---:|---:|
|公开 test|831|95.79%|86.22%|95.27%|76.17%|
|实验室 test|36|99.37%|93.69%|99.37%|89.62%|
|换背景诊断|19|28.93%|23.71%|27.96%|18.29%|
|旧 VLM 公开图子集|18|79.66%|70.41%|79.21%|63.26%|

标准验证配置统一为 imgsz=640、batch=4、GPU 0、workers=2、Ultralytics 8.4.66。以上为类别平均 AP；各集有效类别不同，不跨集合直接比较分数高低。完整 P/R、逐类别结果、曲线和验证叠图保存在每个评估子目录。

## 同集合的 A/B/C 比较

指标均为 mask mAP50–95；横向同一行可比较，纵向集合不同不可相减。

|同一评价集合|A：公开训练|B：仅实验室微调|C：混合微调|
|---|---:|---:|---:|
|公开 test 831 张|76.79%|本轮未测|76.17%|
|实验室 test 36 张|38.35%|90.05%|89.62%|
|换背景 19 张|本轮未测|17.33%|18.29%|
|旧 VLM 公开图 18 张|64.93%|29.17%|63.26%|

与 A 相比，C 在完整公开 test 下降约 0.62 个百分点，在同一旧 VLM 公开子集下降约 1.67 个百分点；相较 B，旧 VLM 子集恢复约 34.09 个百分点。原实验室 test 比 B 低约 0.44 个百分点，仍明显高于 A。这个结果支持“缓解原域性能回退，同时保持实验室适配”的判断。

换背景图只比 B 高约 0.96 个百分点，没有重复试验或统计区间，不能将其称为稳定泛化提升。混合已知两域不等于覆盖未见背景、视角、遮挡与物体排列。

A/B 历史数值来自已冻结结果：`artifacts/baseline_public_test_20260904`、`artifacts/lab_labeled_before_20260904`、`artifacts/lab_model_b_test_20260904`、`artifacts/lab_background_model_b_20260904`、`artifacts/current_yolo_vlm_images_20260904/evaluation_model_a` 与 `evaluation`。本轮未重复运行 A/B 全部数据，未将未测项补成估计值。

## 下一步

已补充 [C 换背景错误分解](model_c_background_localization_20260904_zh.md)：在相同阈值下，类别无关定位覆盖明显高于 B，但分类错误与多余候选仍突出；应结合该诊断解读上述标准 mAP。

当前可保留 C 作为兼顾公开与原实验室环境的模型，A/B 继续作为基线。不要为追求单一小测试集高分而覆盖这些版本。若推进完整属性一致性复核，应固定模型和候选配置，评价错误拦截与相同覆盖率的置信度筛选对照；复核不解决漏检或不准掩膜。无需因为本轮结束就立即再次训练。

本轮未做新的单张延迟基准；model.val 输出为批次分摊速度，不能直接沿用 A/B 的单张耗时为 C 的实测。

## 产物与复现

根目录：`artifacts/model_c_mixed_evaluation_20260904/`。

- `frozen/`：本轮 best/last、训练 args 与 CSV。
- `selection.json`：测试前的选择规则、验证得分与权重哈希。
- `progress.json`：八次评价的总体指标。
- `best_public_val`、`best_lab_val`、`last_public_val`、`last_lab_val`：选择依据。
- `last_public_test`、`last_lab_test`、`last_background_test`、`last_historical18_test`：最终测试结果和图件。
- 脚本：`paper_experiments/scripts/evaluate_mixed_model_c.py`，只评估、不训练，并拒绝覆盖已有结果目录。
