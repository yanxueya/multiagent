# 可辨认目标公开数据集 v1

> 当前决策修订（2026-09-22最终确认）：保留全部原始标注，边缘小物体也不忽略。撤回尺寸过滤，已生成[完整标注10类新版](waste10_public_full_seqsplit_20260922_zh.md)。本页下文仅记录既有v1构建历史；旧数据和本轮权重保留，不就地改写。

> 2026-09-22训练后复核：本版本通过删除InstSeg的小实例标注行实现任务范围变更，图片中的这些物体仍然存在。当前标准YOLO训练器没有读取`ignored_instances.csv`来屏蔽负样本损失，因此“删标签”不能表述为“训练损失忽略区域”。新训练序列中金属标注由16,431条减为400条（删除97.57%），细长目标亦受64px短边规则影响。后续扩展训练前应先处理该问题。见[新A训练结果的追加诊断](../../paper_experiments/docs/mineral10_A_training_review_20260922_zh.md)。

## 目的与版本关系

`waste11_public_actionable_seqsplit_20260914_v1` 是 `waste11_public_nocdw_20260904_v1` 的可逆派生版本。原始版本没有被覆盖或删除。本版本将 `instseg` 的同一 `mixXX` 连续序列置于同一 split，并删除人眼在 640 输入尺度下难以可靠辨认的小实例。

它定义的是“当前 RGB 画面中具备基本视觉辨认尺度的实例”，不是物理可抓取性真值。真实可抓取性仍需深度、尺寸、遮挡和夹爪约束。

## 固定过滤规则

仅过滤 `instseg` 来源。对每个分割多边形计算最小面积外接矩形，将图像按保持宽高比缩放到 640 输入尺度，记外接矩形短边为：

\[
d_{640}=\min(w_r,h_r)\min(640/W,640/H).
\]

保留规则为 `d_640 >= 64 pixels`。`CODD` 与 `glassdebris` 标注不变，因为这次观察和阈值推导针对 `instseg` 逐帧大场景。被过滤实例完整记录在 `ignored_instances.csv`，过滤后没有目标的图片仍作为负样本保留。

## 划分规则

- train：`mix01, mix02, mix04, mix06, mix07, mix10, mix11, mix12, mix13, mix14, mix15`；
- val：`mix05, mix08`；
- test：`mix03, mix09`。

其他来源沿用原划分。该做法消除了同一序列相邻帧跨 split 的明显泄漏，但 `instseg` 内部测试仍属于同一数据来源，不能单独证明跨背景迁移能力。

## 数据规模

| split | 图片 | 保留实例 | 过滤实例 | 空标注图片 |
|---|---:|---:|---:|---:|
| train | 3,774 | 20,372 | 68,944 | 27 |
| val | 797 | 4,459 | 16,156 | 0 |
| test | 838 | 3,963 | 13,726 | 6 |
| 合计 | 5,409 | 28,794 | 98,826 | 33 |

原版本共 127,620 个实例，其中 110,530 个来自 `instseg`。本规则过滤 `instseg` 的 98,826 个实例，即 89.41%，保留 11,704 个。这个比例说明任务范围发生显著变化，后续模型必须重新训练；旧模型结果只能作为原任务定义下的历史基线。

训练集保留实例数为：`concrete 4883`、`brick 1590`、`tile 1537`、`wood 1517`、`gypsum_board 1215`、`foam 953`、`metal 400`、`soft_plastic 1535`、`hard_plastic 3002`、`paperboard 2520`、`glass 1220`。11类仍全部存在，但 `metal` 已明显成为少数类。

## 使用边界

- 过滤只解决视觉尺度问题，不修复剩余的错类别或不准确掩膜。
- 历史v1的构建过滤仅作用于InstSeg；此前推理另有全来源64px候选过滤，因此两者不能称为完全统一口径。当前已撤回该全局短边过滤建议；后续须分别明确训练监督、评价忽略和VLM路由范围。
- 论文应区分全部目标与可辨认目标口径，不能把主动忽略的小目标记作识别正确。
- 正式训练前仍应抽查保留实例质量，尤其是 `metal`、`hard_plastic` 和 `concrete`。

## 文件与复现

- 数据配置：`datasets/waste11_public_actionable_seqsplit_20260914_v1/data.yaml`
- 构建清单：`datasets/waste11_public_actionable_seqsplit_20260914_v1/manifest.json`
- 过滤台账：`datasets/waste11_public_actionable_seqsplit_20260914_v1/ignored_instances.csv`
- 构建脚本：`scripts/data/build_actionable_sequence_dataset.py`
- 推理入口：`scripts/yolo/predict_candidates.py --min-short-side-640 64`
