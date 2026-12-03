# YOLO11n 实例分割基线：100 轮训练结果

**后续更新：831 张公开测试已完成，正式测试指标与逐类分析见 [公开测试结果报告](yolo11_baseline_public_test_results_20260904_zh.md)。下文保留各原始记录时间点。**
记录日期：2026-09-04。实验标识：yolo11n_seg_baseline_seed0。状态：100 轮训练完成，验证指标已归档；独立公开测试和实验室测试尚未执行。

## 1. 实验条件与结果来源

训练使用统一的 11 类实例分割集合：训练 3756 张、验证 822 张、测试 831 张。来源为 CODD、Instance Segmentation、Glass Debris；各来源核验程度及 aggregate → concrete 的语义限制见 [来源说明](../../datasets/docs/dataset_sources_verified_20260904_zh.md)。本轮训练未加入实验室图像。

原版 YOLO11n-seg 采用 COCO 预训练初始化，输入尺度 640、batch=4、epochs=100、seed=0、workers=2、device=0、amp=True。训练保留默认增强，未采用研究新增的 MixUp、Copy-Paste 或结构模块。软件环境为 Python 3.14.4、PyTorch 2.12.0.dev20260408+cu128、Ultralytics 8.4.66；GPU 为 RTX 5060 Laptop 8151 MiB。实际 optimizer 配置为 auto，优化器名称未从完整终端日志确认，不能写作已确认的 SGD。

结果由完整 results.csv 和 best.pt 中 train_metrics 交叉核对，未重新运行验证。best.pt 的八项 P/R/AP 汇总指标均对应 CSV 第 80 轮。checkpoint 已经后处理，epoch 字段为 -1，不能直接用该字段读出最佳轮次；此处第 80 轮是指标对应关系。不能把各指标在不同轮次的最大值拼成一行模型结果。

results.csv 共 100 行，第 100 轮 time=12696.5 秒，即 3 小时 31 分 36.5 秒。该数值按训练器累计时间字段报告，不等于包含所有加载、保存与训练后验证的端到端墙钟耗时。未实测峰值显存、推理 FPS 或部署时延，不填写估计值。

## 2. 验证集整体结果

| 指标 | best.pt 保存的验证指标 | 第 100 轮验证指标 |
| --- | ---: | ---: |
| Box Precision | 93.122% | 92.998% |
| Box Recall | 90.899% | 91.251% |
| Box mAP50 | 94.758% | 94.870% |
| Box mAP50–95 | 85.340% | 85.488% |
| Mask Precision | 93.140% | 92.812% |
| Mask Recall | 90.418% | 90.690% |
| Mask mAP50 | 94.282% | 94.295% |
| Mask mAP50–95 | 76.082% | 75.725% |


以上全部来自验证集。B 为检测框，M 为分割掩膜；mAP50–95 并非像素准确率。当前记录适合报告“基线验证性能”，不能标为 test performance 或实验室识别性能。

best.pt 对应的 Mask mAP50 为 94.282%，Mask mAP50–95 为 76.082%，二者相差 18.200 个百分点。这个差距表明较严格重叠阈值下的综合表现低于宽松阈值，但不能仅据汇总指标判定全部损失来自边界误差；分类、漏检、排序和掩膜形状均可能影响 AP。后续需结合预测图及分对象分析。

best.pt 的 Box mAP50–95 为 85.340%，比 Mask mAP50–95 高 9.258 个百分点。检测框和掩膜的评价对象不同，不能把前者作为后续分割论文的主要成绩。

## 3. 收敛过程

| 轮次 | Mask mAP50–95 | 训练 seg loss | 验证 seg loss |
| --- | ---: | ---: | ---: |
| 1 | 37.220% | 1.49567 | 0.92341 |
| 10 | 69.882% | 1.06569 | 0.75561 |
| 30 | 73.650% | 0.93069 | 0.67903 |
| 50 | 75.187% | 0.85473 | 0.62721 |
| 80 | 76.082% | 0.75299 | 0.61691 |
| 100 | 75.725% | 0.73334 | 0.62903 |


模型早期提升较快，第 1 轮至第 10 轮 Mask mAP50–95 从 37.220% 升至 69.882%。第 30 轮达到 73.650%，第 50 轮达到 75.187%，第 80 轮达到 76.082%。第 50 至第 80 轮仅增加 0.895 个百分点，反映后期收益减小。第 100 轮为 75.725%，低于选定权重 0.357 个百分点，因此正式后续评价固定使用 best.pt，而不是仅因 last.pt 更新较晚就替换它。

训练 seg loss 从 1.49567 下降至 0.73334，验证 seg loss 从 0.92341 下降至 0.62903。曲线显示总体收敛，后期验证指标存在波动。没有观察到持续明显发散，但这不足以证明没有过拟合或跨场景泛化良好。最后 10 轮的 Mosaic 关闭配置也改变了训练样本呈现方式，不能将阶段损失下降完全归于模型学习能力提升。

train/sem_loss 和 val/sem_loss 列为零，不应写成语义分割误差为零或语义分割完美；本次研究任务是实例分割。

## 4. 已有图像证据与仍缺少的指标

训练目录包含 results.png、Box/Mask PR 和 F1 曲线、混淆矩阵、标签示例和验证预测示例。已查看 results.png，曲线与逐轮统计一致。这些图是训练诊断图，尚未经过论文排版。混淆矩阵对角线不是逐类 AP，不能据图读取或编造逐类 mAP。

当前未得到可独立复核的逐类 AP 数值表、测试集统计、实验室统计以及速度测量。归档报告不补造这些指标。下一步使用项目 evaluate_yolo_seg.py 可导出独立测试集整体和逐类指标；必须明确 split=test，不能将默认 val 当成 test。

## 5. 可用于论文结果部分的中文草稿

在固定源域训练与验证划分下，原版 YOLO11n 实例分割模型完成了 100 轮训练。选定权重保存的验证结果与第 80 轮指标一致，其掩膜 mAP50 和 mAP50–95 分别为 94.282% 和 76.082%，掩膜精确率和召回率分别为 93.140% 和 90.418%。相应检测框 mAP50 和 mAP50–95 为 94.758% 和 85.340%。这些结果表明模型在当前源域验证条件下具备较好的实例识别表现，但其严格掩膜重叠评价仍低于宽松阈值评价。

训练过程表现出先快速提升、后逐渐趋稳的趋势。掩膜 mAP50–95 在第 10 轮达到 69.882%，第 50 轮达到 75.187%，随后提升幅度减小。末轮掩膜 mAP50–95 为 75.725%，较选定权重低 0.357 个百分点。因此，后续独立评价采用验证阶段选定的 best.pt。当前指标仅来自源域验证集，不用于推断独立测试、实验室适配或机械臂抓取效果。

## 6. English results draft

The original YOLO11n segmentation baseline completed 100 training epochs. The validation metrics stored in the selected checkpoint match those recorded at epoch 80. This checkpoint achieved a mask mAP50 of 94.282% and a mask mAP50–95 of 76.082%, with mask precision and recall of 93.140% and 90.418%, respectively. The corresponding box mAP50 and mAP50–95 were 94.758% and 85.340%.

Validation performance improved rapidly during early training and then approached a plateau. Mask mAP50–95 reached 69.882% at epoch 10 and 75.187% at epoch 50. The final epoch achieved 75.725%, which was 0.357 percentage points below the selected checkpoint. Subsequent evaluation will therefore use the validation-selected checkpoint. These findings describe source-domain validation performance only; independent test performance and laboratory adaptation remain to be evaluated.

## 7. 下一步评价顺序

无需另行下载新的网络数据作为前置步骤。现有集合已经保留 831 张公开测试图，完成其一次固定评价即可补齐源域基线。在此基础上可以直接转向实验室数据。

实验室无标签图片可先用于定性检查：漏检、类别混淆、物体粘连、掩膜边界和光照变化。无标签预测无法计算可信的 mAP。正式实验室基线需要独立标注，并按物体/会话划分；不能直接沿用目前 239 张候选池的原 train/valid。

当前实验室候选图含多个导出版本，已有跨原划分编号问题。应先恢复原图、分组、冻结测试子集，再做任何适配训练或模型改进。用于挑选模型和分析失败的图应放入开发/验证集合，避免反复查看测试结果指导修改。实验室测试缺少石膏板，应报告有测试支持的类别集合，不能用 10 类实验室平均与 11 类源域平均直接解释差距。

最小后续方案：原版 best.pt 的公开测试成绩 → 原版直接实验室测试 → 原版与改进模型在相同少量实验室标注下的适配对照。当前只有 seed=0，尚不能提供跨种子稳定性或统计显著性结论。

## 8. 固定基线与证据

归档位置：`C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg\artifacts\training_records\completed_baseline_20260904`。已复制 best.pt、last.pt、args.yaml、results.csv、训练曲线与部分诊断图，并保存 baseline_summary.json 中的 SHA-256。原训练目录保持不变。后续实验使用归档 best.pt 可避免误选后续运行文件。

原训练目录：`C:\Users\12279\Documents\multiagent\runs\segment\outputs\yolo_runs\waste11_public_nocdw\yolo11n_seg_baseline_seed0`。

本报告追加到 [数据处理与训练研究记录](yolo11_nocdw_baseline_research_record_20260904_zh.md)，早期时间点记录保留为历史证据。没有再次启动训练或独立测试。
