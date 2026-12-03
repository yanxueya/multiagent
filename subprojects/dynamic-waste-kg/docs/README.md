# 文档导航

当前确认与连续场景写入：[KG状态契约与测试](knowledge_state_contracts_20261016_zh.md)。补齐旧确认撤销、事件来源关联、端点和唯一性检查；论文风险曲线与A/B对照见[补充验证](../paper_experiments/docs/选择性风险与连续知识状态验证_20261016.md)。

研究方法与证据边界审查：[视觉流水线与动态知识图谱科学性审查](../paper_experiments/docs/research_paradigm_audit_20260926_zh.md)。涉及E4指标修订、阈值适用范围与跨帧身份接口问题。

当前运行时为10类mineral10。先读[当前研究基线](current_research_baseline_20260925_zh.md)，再按任务阅读数据、提示词、阈值或知识图谱专文。当前方法为[纯三阈值Qwen复核](pure_qwen_verification_zh.md)：无类别例外，只确认YOLO、不改类；冻结工作点为`Tp=0.02, Tr=0.40, Ta=0.80`。

本轮文档修订范围、发现的问题和剩余历史断链见[Markdown一致性复核报告](document_consistency_audit_20260925_zh.md)。

提示词版本必须区分：历史V1五字段提示词生成了既有验证与独立test缓存；当前V3四字段提示词用于新调用。两者采用规则均为Top-1一致，但不能混称同一实验提示词。

> 本页后续提到的旧11类、属性一致性、C-KD、actionable过滤和早期论文稿均属于历史记录。旧文中的“当前、最新、推荐”只表示其写作日期当时的状态，不能覆盖本页及当前研究基线。

本文档是当前主线文档入口。`docs/` 只保留运行系统所需的关键说明；论文写作材料、实验记录和数据处理记录分别归入相邻子目录。

后续整理原则：主 `docs/` 只保留当前主线和最关键内容。小论文补充实验文档应迁移到 `paper_experiments/docs/`；数据来源、数据合并、数据清洗和中间数据处理说明应迁移到 `datasets/docs/`。不要把中间测试记录继续堆在主 `docs/`。

---

## 1. 核心架构与方法

- [选择性 Qwen 与三层知识图谱接口](selective_qwen_kg_integration_zh.md)：当前三阈值视觉主线如何写入长期知识、短期实例状态和事件日志。
- [VLM复核与动作后场景的知识图谱更新方法](vlm_and_post_action_kg_update_zh.md)：分类状态、执行报告和动作后视觉确认的两阶段更新及论文写法。

优先阅读：

- [知识图谱权威设计](knowledge_seed_zh.md)
- [全项目架构审计与四张逻辑图](architecture_review/README.md)
- [三层知识图谱运行与联动指南](knowledge_graph_runtime_zh.md)
- [单张实验室图片接入 KG 与 Neo4j 示例（历史11类）](single_image_kg_example_zh.md)
- [三张人工标注图片的 KG 构建与事件流示例](annotated_image_kg_walkthrough_zh.md)
- [YOLO + 大模型接入指南](yolo_llm_integration_zh.md)
- [历史通用大模型复核器配置说明](llm_reviewer_config_zh.md)
- [RealSense RGB-D 接入知识图谱教程](realsense_rgbd_pipeline_zh.md)
- [Neo4j 存储规范](neo4j_storage_zh.md)
- [Neo4j具体名称与完整事件/动作类型展示](neo4j_schema_display_zh.md)：Browser标题配置、8类事件与14种动作定义；定义目录与实测实例分别计数。
- [独立三层知识图谱工作台](../visualizations/kg_atlas/README.md)：当前E4单目标投影、完整动作定义和八类事件目录；与操作控制台分开。

当前核心逻辑：

```text
10 个明确视觉类别（mineral_aggregate + 其余9类）
  + YOLO 实例分割
  + 选择性Qwen类别确认
  + unknown 人工复核入口
  + 长期知识层 / 短期记忆层 / 事件日志层
```

---

## 2. 新手教程

适合从零开始操作：

- [新手指南](beginner_guide.md)
- [从零开始运行完整流程](full_beginner_pipeline_zh.md)
- [Neo4j 新手可视化教程](neo4j_beginner_visualization_zh.md)
- [DeepSeek/通用大模型和虚拟环境说明](deepseek_reviewer_and_venv_zh.md)
- [本机开发环境画像](local_environment_profile_zh.md)

---

## 3. 数据集与 YOLO 训练

用于理解训练数据、合并过程和模型结果：

- [补拍后模型训练、LLM 复核与动作前后知识图谱更新操作手册](post_capture_training_llm_kg_guide_zh.md)
- [数据集处理与感知流水线](dataset_and_perception_pipeline_zh.md)
- [眼在手上场景的最小数据采集与标注方案](../datasets/docs/minimal_eye_in_hand_collection_zh.md)
- [历史11类 YOLO 模型训练结果图文说明](current_yolo_training_results_zh.md)
- [Glass Debris 数据合并记录](../datasets/docs/glass_debris_dataset_merge_zh.md)
- [2026.6.15 建筑垃圾数据合并记录](../datasets/docs/cdw2026_dataset_merge_and_asbestos_strategy_zh.md)
- [YOLO 训练结果解读与优化方案](../datasets/docs/training_records/yolo_training_result_analysis_zh.md)
- [YOLO11n-seg 50 Epoch 训练检查报告](../datasets/docs/training_records/yolo_e50_training_check_zh.md)
- [YOLO11n/YOLO11s/YOLOv9c 实例分割模型对比测试结果](../datasets/docs/training_records/yolo_model_comparison_test_results_zh.md)

注意：部分旧文档标题或文件名中仍可能出现 `asbestos`、`waste11` 或 `waste12`，它们代表历史实验记录或历史目录名。当前稳定设计以10个明确视觉类别和系统逻辑 `unknown` 为准；历史 `concrete/brick` 在运行时折叠为 `mineral_aggregate`，`asbestos_suspect` 不作为当前视觉类别或默认长期类别。

---

## 4. 小论文实验与结果

用于论文实验组织和结果沉淀，统一位于 `paper_experiments/docs/`：

- [小论文实验执行指令](../paper_experiments/docs/小论文实验执行指令.md)
- [小论文实验完善指令完整修订版](../paper_experiments/docs/小论文实验完善指令_完整修订版.md)
- [E0-E4 实验结果与反馈解释](../paper_experiments/docs/e0_e4_experiment_results_and_feedback_explanation_zh.md)
- [E1 YOLO11n waste11 测试结果](../paper_experiments/docs/e1_yolo11n_waste11_test_result_zh.md)
- [E4 严格移除审核总结](../paper_experiments/docs/e4_strict_removal_audit_summary_zh.md)
- [E4 Windows原始单对象变化图像审计](../paper_experiments/docs/e4_windows_capture_audit_20260926_zh.md)
- [E4 Windows模型C目标级状态更新结果](../paper_experiments/docs/e4_windows_model_c_target_transition_results_20260926_zh.md)
- [小论文进一步完善稿 v5：历史稿](../paper_experiments/docs/小论文进一步完善稿_任务状态构建_YOLO_VLM_DKG_unknown_2026-07-01.md)
- [小论文完善稿 v4：历史稿](../paper_experiments/docs/小论文完善稿_策略感知任务状态构建_DKG_VLM_2026-06-25.md)

更结构化的实验协议、脚本和结果索引在：

```text
paper_experiments/
  protocols/
  scripts/
  results/
  e4_image_sequences/
```

当前主线开发时，优先读 `paper_experiments/README.md`、`paper_experiments/protocols/` 和 `paper_experiments/results/README.md`，不要直接把这里的中间论文稿嵌入系统架构。

---

## 5. 论文草稿

用于后续投稿写作：

- [期刊论文格式中文草稿](../paper_experiments/docs/journal_manuscript_draft_zh.md)
- [小论文进一步完善稿 v5：历史稿](../paper_experiments/docs/小论文进一步完善稿_任务状态构建_YOLO_VLM_DKG_unknown_2026-07-01.md)
- [论文方法与系统设计沉淀文档（历史补充写作材料，非系统规范）](../paper_experiments/docs/paper_method_system_design_zh.md)

---

## 6. 历史与工作区文件

以下目录保留历史计划和工作稿，不建议作为当前方法依据：

```text
docs/superpowers/
docs/working/
```

如果文档之间出现冲突，优先级建议为：

```text
knowledge_seed_zh.md
  > 当前代码和测试
  > 子项目 README
  > paper_experiments/protocols/
  > 其他历史记录
```

更准确的冲突优先级以仓库根目录 `AGENTS.md` 为准；论文草稿和补充写作材料不作为系统契约。

## 核心感知更新（2026-09-04）

- [程序化证据裁决与融合决策](yolo_vlm_math_framework.md)
- [CDW 排除视图与实验室迁移训练方案](../datasets/docs/no_cdw_lab_training_plan_zh.md)

核心变化已并入本机，原有规划、类别和机械臂门控边界保持。E 盘基线/消融代码硬编码了实验室 10 类映射与旧权重路径，暂存于本机 artifacts/core_merge_20260904/deferred_experiments，尚未纳入主线。
