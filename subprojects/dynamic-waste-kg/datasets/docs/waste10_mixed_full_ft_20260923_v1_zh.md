# 完整标注 mineral10 模型C混合微调数据

## 1. 目的

该数据版本用于从完整标注公开模型A继续微调模型C，使模型适应实验室场景，同时通过公开回放抑制遗忘。它不改变YOLO结构，也不使用旧actionable标签。

入口：

```text
datasets/waste10_mixed_full_ft_20260923_v1/data_labval.yaml
```

初始化权重：

```text
outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/weights/best.pt
SHA-256: 7e11b2e44182f5e68a10c39bd86ded4383d9b84a0385217cdc709037c68ca3cc
```

## 2. 训练组成

| 组成 | 独立图像 | 每轮重复 | 每轮条目 | 标注实例 |
|---|---:|---:|---:|---:|
| 完整公开train回放 | 167 | 1 | 167 | 3,777 |
| 实验室train | 167 | 3 | 501 | 1,425（475×3） |
| 合计 | 334 | — | 668 | 5,202原始行；Ultralytics有效5,201 |

实验室监督按实例计约占27.39%。如果沿用旧方案的501张公开图，完整标签会带来约11,612个公开实例，使实验室监督只占约10.9%，不利于目标域适配。因此本轮将公开回放缩减到167张，而不是继续机械维持公开/实验室图像条目1:1。

公开167张由seed 0确定性抽取，并显式覆盖全部10类。来源为CODD 83张、InstSeg 74张、Glass debris 10张。每轮有效类别实例为：

| 类别 | 公开回放 | 实验室×3 | 合计 |
|---|---:|---:|---:|
| mineral_aggregate | 1,483 | 357 | 1,840 |
| tile | 77 | 129 | 206 |
| wood | 394 | 198 | 592 |
| gypsum_board | 66 | 0 | 66 |
| foam | 60 | 108 | 168 |
| metal | 681 | 138 | 819 |
| soft_plastic | 168 | 84 | 252 |
| hard_plastic | 597 | 132 | 729 |
| paperboard | 180 | 162 | 342 |
| glass | 71 | 117 | 188 |

实验室没有gypsum_board，因此该类完全依靠公开回放保持。

## 3. 验证与选权重

训练入口使用36张实验室val：

```text
data_labval.yaml
```

这样训练过程中的 `best.pt` 表示目标域验证最优，而不会被高密度公开图的实例数压过。训练每5轮保存一次权重。训练结束后，不能直接把这个 `best.pt` 宣布为最终C；应把 `epoch5.pt` 至 `epoch55.pt`、`last.pt` 和训练生成的 `best.pt` 分别在以下两套完整val上评价：

```text
datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml
datasets/waste10_lab_mineral_20260921_v1/data.yaml
```

该扫描已经完成。`best.pt`与第55轮保存点的复评结果一致，在全部C候选checkpoint中同时取得最高的公开val Mask mAP50–95（0.6237）和实验室val Mask mAP50–95（0.9199），因而Pareto支配其余C checkpoint。最终权重SHA-256为：

```text
76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
```

独立test结果为公开域0.6852、实验室域0.9237。完整过程见[模型C训练与跨域测试结果](../../paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md)。

## 4. 数据审计

- 10类顺序与新A完全一致；
- 668个训练条目、334张独立图，重复仅来自明确的实验室×3采样；
- Ultralytics成功解析668个条目、全部10类和5,201个有效实例；
- train与公开/实验室val、test完成SHA-256完全图像泄漏检查，无重合；
- 公开数据继续保持InstSeg序列级train/val/test隔离。

精确图片路径、标签哈希和类别ID记录在数据目录的 `manifest.json`。
