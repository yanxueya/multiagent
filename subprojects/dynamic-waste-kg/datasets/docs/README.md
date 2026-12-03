# 数据文档目录

- **当前公开训练入口**：[完整标注10类数据](waste10_public_full_seqsplit_20260922_zh.md)。保留全部来源实例，不忽略内部或边缘小物体；仅合并砖与混凝土，沿用InstSeg序列隔离划分。共5,409图、127,620条原始标注；训练命令与核对证据见该文档。

- [砖块—混凝土语义统一与 mineral10 数据版本](waste10_mineral_migration_20260921_zh.md)：类别合并依据、完整标注A结果和10类运行时切换记录。

- **当前模型C训练入口**：[完整标注 mineral10 混合微调数据](waste10_mixed_full_ft_20260923_v1_zh.md)。167张完整公开回放＋167张实验室train×3，全部10类，无val/test图像泄漏。

- [历史：可辨认目标公开数据集 v1](waste11_public_actionable_seqsplit_20260914_v1_zh.md)：记录此前64px删标签实验；此过滤规则已撤回，仅保留其序列划分。

- [新背景图片包及模型 B 评价](../../paper_experiments/docs/lab_background_model_b_20260904_zh.md)：19 张外部评价图，未加入训练。

- [实验室已标注数据：训练 / 验证 / 测试划分](lab_dataset_20260904_zh.md)。历史11类入口为 `datasets/waste11_lab_20260904`；当前10类映射入口为 `datasets/waste10_lab_mineral_20260921_v1`。239张标注图划分保持不变，另11张为未标注预测示例。

- [YOLO11 基线训练完成结果](../../paper_experiments/docs/yolo11_baseline_completed_results_20260904_zh.md)
- [公开数据来源核验与类别映射](dataset_sources_verified_20260904_zh.md)

本次数据处理与训练的论文材料见 [2026-09-04 基线研究记录](../../paper_experiments/docs/yolo11_nocdw_baseline_research_record_20260904_zh.md)，包含配置、启动过程、时间点证据和中英文方法草稿。

完整11类历史来源：[11类独立数据集说明](waste11_public_nocdw_20260904_v1_zh.md)。包含5409张图片；完整标注保留，是新10类数据的标签来源。当前训练入口以本页首项为准。

研究安排见 [CDW 排除与实验室迁移训练方案](no_cdw_lab_training_plan_zh.md)。其中早期 `waste11_no_cdw_v1` 是引用旧文件的清单视图，后续基线训练改用 `waste11_public_nocdw_20260904_v1`。

本目录用于保存可进入 git 的数据说明文档，不保存真实数据集、图片、标注大文件或训练产物。

适合放在这里的内容：

- 数据来源说明；
- 数据清洗和合并记录；
- 类别映射说明；
- 数据审计结论；
- 中间数据处理过程说明；
- 数据集版本和冻结口径说明。

不适合放在这里的内容：

- 原始图片；
- YOLO 标签大批量文件；
- 模型权重；
- 训练输出；
- 论文补充实验说明；
- 知识图谱主线架构说明。

目录边界：

```text
data_docs/          # 可追踪的数据说明文档
datasets/           # 本地真实数据集，不进入 git
docs/               # 当前主线关键文档
paper_experiments/  # 小论文补充实验协议、脚本、结果和实验文档
```

当前已归入本目录的文档包括：

```text
data_docs/glass_debris_dataset_merge_zh.md
data_docs/cdw2026_dataset_merge_and_asbestos_strategy_zh.md
data_docs/training_records/yolo_training_result_analysis_zh.md
data_docs/training_records/yolo_e50_training_check_zh.md
data_docs/training_records/yolo_model_comparison_test_results_zh.md
```

后续继续迁移数据文档时，必须同步更新 `docs/README.md`、根 `README.md` 和所有相对链接。

- [公开与实验室混合微调数据 v1](waste11_mixed_ft_20260904_v1_zh.md)：668 张独立训练图片，引用式采样清单。
