# 砖块—混凝土语义统一与 mineral10 数据版本

> 当前正式范围（2026-09-23）：**训练与标准评价不忽略小物体或边缘实例**。保留10类合并与InstSeg序列隔离，完整来源标注见[完整标注新版](waste10_public_full_seqsplit_20260922_zh.md)。曾经过任务尺度过滤的 actionable 数据与对应权重只作为历史敏感性实验。

状态（2026-09-23更新）：完整标注10类公开模型A已完成100轮训练，正式 `best.pt` 对应第97轮。公开 val 的 Mask mAP50–95 为65.23%，独立公开 test 为70.81%；对实验室 test 的零样本 Mask mAP50–95仅30.65%，说明恢复完整标注解决了公开集召回损失，却没有消除域迁移问题。运行时类别、KG长期种子和接口已切换为10类。旧11类模型、旧C、VLM缓存和旧三阈值均只作为历史证据保存，不能平移为新结论。详见[完整标注A训练与迁移结果](../../paper_experiments/docs/waste10_full_A_training_and_transfer_20260923_zh.md)。

## 1. 为什么不再拆分 InstSeg 的 aggregate

现有公开数据存在不可消除的监督语义冲突：

- CODD 原始标注能够区分 `bricks` 与 `concrete`；
- InstSeg/ReCoDeWaste 的 `aggregate` 原始类别包含 concrete、rock、stone 和 bricks，单靠现有标签无法恢复每个实例的可靠子类；
- 旧合并过程把 InstSeg 的 `aggregate` 全部映射为 `concrete`，会把其中外观接近砖块的实例作为“混凝土”监督，从而给模型提供互相矛盾的类别边界。

人工把 InstSeg 的所有 aggregate 重新分成砖块与混凝土，工作量大，而且大量破碎、污染或局部可见目标在 RGB 图像中没有稳定的细分类依据。继续强制细分会把标注者猜测写入训练标签。因此，新版本采用全局一致的上位类：

```text
concrete + brick + InstSeg aggregate -> mineral_aggregate
```

这里的 `mineral_aggregate` 表示砖、混凝土、石质骨料及其难以可靠细分的破碎矿物类构件。该名称描述的是当前视觉任务的操作类别，不是材料学上狭义的“骨料”。

CODD 中原来可靠的 brick/concrete 子类没有从来源记录中删除。它们保留在生成清单的 `legacy_counts_by_source` 中，用于追溯和未来扩展；当前 YOLO 训练只学习统一的 `mineral_aggregate`。

## 2. 正式的 10 类顺序

| 新 ID | 训练类别 | 旧 ID / 来源映射 |
|---:|---|---|
| 0 | `mineral_aggregate` | 旧 0 `concrete` + 旧 1 `brick`；InstSeg 原 aggregate 早期进入旧 0 |
| 1 | `tile` | 旧 2 |
| 2 | `wood` | 旧 3 |
| 3 | `gypsum_board` | 旧 4 |
| 4 | `foam` | 旧 5 |
| 5 | `metal` | 旧 6 |
| 6 | `soft_plastic` | 旧 7 |
| 7 | `hard_plastic` | 旧 8；CODD plastic 保持硬塑料口径 |
| 8 | `paperboard` | 旧 9 |
| 9 | `glass` | 旧 10 |

除类别 ID 外，YOLO 实例分割标签中的所有多边形坐标原样保留。图片通过 NTFS 硬链接复用，不复制图像内容，也不修改旧数据集。

## 3. 数据入口和实际规模

### 3.1 公开训练、验证和独立测试

正式入口：`datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml`

来源保留原始全部实例，仅执行10类映射，并按完整 InstSeg 序列隔离划分：

| 划分 | 图像数 | 实例数 | mineral_aggregate 实例数 |
|---|---:|---:|---:|
| train | 3,774 | 89,316 | 34,942 |
| val | 797 | 20,615 | 7,679 |
| test | 838 | 17,689 | 7,561 |
| 合计 | 5,409 | 127,620 | 50,182 |

完整标注版按来源汇总得到 CODD 5,500 个 `mineral_aggregate`、InstSeg 44,682 个 `mineral_aggregate`，合计50,182个。CODD源标签中的砖与混凝土差异仍可由旧数据清单追溯；当前训练标签不再保留二者的不同类别ID。Glass debris来源只提供glass。其他类别与来源计数见数据目录中的 `manifest.json`。

程序审计确认5,409张图片身份不变、127,620行标签只改变类别ID而不改变多边形坐标，跨划分无完全相同图片，InstSeg序列不跨划分。Ultralytics在 val/test 分别按内部去重规则使用20,608和17,684个有效实例，因此模型指标报告采用其有效实例口径；数据来源统计仍保留原始标注行口径。

### 3.2 实验室数据

入口：`datasets/waste10_lab_mineral_20260921_v1/data.yaml`

| 划分 | 图像数 | 实例数 | mineral_aggregate 实例数 |
|---|---:|---:|---:|
| train | 167 | 475 | 119 |
| val | 36 | 92 | 16 |
| test | 36 | 107 | 24 |
| predict_only | 11 | 无标签 | — |

实验室数据原有 65 个 concrete 与 94 个 brick 实例合并为 159 个 `mineral_aggregate`。实验室数据没有 `gypsum_board`，该类由公开数据提供监督。

程序审计未发现缺失标签、空标签、非法类别、重复标注行、不可读图片或跨划分完全重复图像。感知哈希筛查得到 5 组相似图像候选，均来自实验室相邻拍摄或相似视角；它们不是字节级重复。若后续把实验室结果用于严格跨场景泛化主张，仍应按采集场景或物体身份做人工分组复核，而不能只依赖随机图像划分。完整报告位于 `artifacts/waste10_lab_mineral_audit_20260921/`。

### 3.3 模型 C 的混合微调状态

旧入口 `datasets/waste10_mixed_mineral_ft_20260921_v1/data.yaml` 来自 actionable 版本，不能用于完整标注主线的正式 C。当前正式入口为 `datasets/waste10_mixed_full_ft_20260923_v1/data_labval.yaml`，详见[完整标注C混合微调数据](waste10_mixed_full_ft_20260923_v1_zh.md)。

- 公开 train：固定随机种子 0 抽取 167 张，并明确覆盖全部 10 类；
- 实验室 train：167 张，每张在列表中重复 3 次；
- 每轮共 668 个训练条目、334 张独立训练图；
- 验证：公开 val 36 张 + 实验室 val 36 张；
- 已用 SHA-256 检查混合训练图与两域 val/test，不存在完全相同图片重合。

上述混合清单已经用于模型 C 的60轮训练。最终 C 冻结为训练生成的 `best.pt`，与第55轮保存点复评结果一致；权重 SHA-256 为 `76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79`。完整选择过程和两域测试结果见[模型C训练与跨域测试结果](../../paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md)。不能用旧11类或 actionable 版本的 A/C 作为当前正式对照。

## 4. 新版 InstSeg 人工审核包

Roboflow 导入包：

`artifacts/instseg_gold_pilot4_roboflow_20260921_v3_mineral10/instseg_gold_pilot4_mineral10_roboflow_import.zip`

它含 4 张试点图和 188 个初始实例，原 `aggregate` 统一显示为 `mineral_aggregate`。审核时只需修正漏标、错掩膜、粘连、重复和无法判断的实例，不再要求把矿物破碎物猜成 brick 或 concrete。旧 v2 审核包保留用于追溯，不再作为最终 10 类导入入口。

## 5. 训练与评价顺序

类别变化后必须重新训练，不能仅给旧模型改类别名。推荐顺序是：

1. 已完成：用 COCO 预训练的 `yolo11n-seg.pt` 和完整公开 train 训练10类基线 A；
2. 已完成：仅由公开 val 选择 `best.pt`，随后冻结评价公开 test 与实验室 test；
3. 已完成：从完整标注 A 出发，用167张完整公开回放＋实验室训练集三倍采样训练 C；
4. 已完成：分别用公开 val 与实验室 val 扫描 checkpoint，并在两套 test 上冻结评价；
5. 已完成：重新生成模型 C 候选缓存，只用 val 确定 `Tp/Tr/Ta=(0.02,0.40,0.80)`，随后在独立公开 test 上一次性评价。旧 11 类缓存和阈值没有平移为新结论。

在 8 GB 显存电脑上保持 `imgsz=640`、`batch=4`、`workers=2`。训练由用户在 VS Code 终端启动，代理不在后台代跑。

本轮 A 的已执行命令：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts\yolo\train_yolo_seg.py --data datasets\waste10_public_full_seqsplit_20260922_v1\data.yaml --model yolo11n-seg.pt --epochs 100 --imgsz 640 --batch 4 --device 0 --workers 2 --patience 100 --close-mosaic 10 --seed 0 --project outputs\yolo_runs\waste10_full_public --name yolo11n_seg_A_full_seed0
```

模型 C 已训练完成，不应在同名目录静默重跑。实际数据、训练配置、权重选择和结果以[完整标注模型 C 结果](../../paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md)为准。

## 6. 当前系统边界

在线 `taxonomy.py`、KG长期类别节点和感知接口已切换为10类：

```text
taxonomy + KG visual classes + perception/interface contracts
```

纯Qwen类别集已切换为10类；模型 C 的三阈值仍要求显式传入。当前冻结工作点为 `Tp=0.02, Tr=0.40, Ta=0.80`，只适用于该权重、640输入和固定NMS配置。

历史 11 类论文表格继续标注为“旧类别体系实验”，不能与新 10 类 mAP 直接横向比较。论文主结果应在 10 类口径下重做 A、C、YOLO-only 与选择性 YOLO+VLM 的必要评价。

## 7. 可复现文件

- 转换实现：`wastekg/data/taxonomy_migration.py`
- 命令入口：`scripts/data/build_mineral10_dataset.py`
- 混合清单：`scripts/data/prepare_mineral10_mixed_finetune.py`
- 标签迁移测试：`tests/test_taxonomy_migration.py`
- 每套真实数据的精确计数、映射和来源记录：对应数据目录的 `manifest.json`
