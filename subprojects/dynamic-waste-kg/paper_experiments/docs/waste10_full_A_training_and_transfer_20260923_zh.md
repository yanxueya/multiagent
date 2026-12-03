# 完整标注 mineral10 模型A：训练、公开测试、跨域迁移与阈值重建

## 1. 实验目的

本轮修正了此前“把全部小目标作为非任务对象过滤”的错误前提。正式公开数据只执行两项语义处理：

1. 将历史 `concrete`、`brick` 与InstSeg宽口径aggregate统一为 `mineral_aggregate`；
2. 按完整InstSeg视频序列隔离 train/val/test，避免连续帧跨划分。

原始实例不因尺寸小、位于边缘或暂时不适合机械臂抓取而从标准训练和评价标签中删除。任务尺度过滤今后只能作为部署层策略或敏感性实验，不能替代标准数据集真值。

## 2. 模型和数据冻结信息

| 项目 | 冻结值 |
|---|---|
| 模型 | YOLO11n-seg，COCO预训练初始化 |
| 类别 | 10类 mineral10 |
| 数据 | `waste10_public_full_seqsplit_20260922_v1` |
| 输入 | 640×640 |
| 轮数 | 100 epochs |
| batch | 4 |
| device | RTX 5060 Laptop GPU，CUDA device 0 |
| seed | 0，deterministic=True |
| mosaic | 训练启用，最后10轮关闭 |
| 正式权重 | `outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/weights/best.pt` |
| 权重SHA-256 | `7e11b2e44182f5e68a10c39bd86ded4383d9b84a0385217cdc709037c68ca3cc` |
| best epoch | 97 |

Ultralytics按验证集fitness选择 `best.pt`；本版本的fitness等于 Box mAP50–95 与 Mask mAP50–95 之和。因此测试集没有参与模型选择。

## 3. 总体结果

| 数据域与划分 | 图像 | Box P | Box R | Box mAP50 | Box mAP50–95 | Mask P | Mask R | Mask mAP50 | Mask mAP50–95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 公开 val | 797 | 0.8638 | 0.8090 | 0.8668 | 0.7528 | 0.8601 | 0.8028 | 0.8528 | 0.6523 |
| 公开独立 test | 838 | 0.9155 | 0.8449 | 0.9101 | 0.8110 | 0.9146 | 0.8409 | 0.9019 | **0.7081** |
| 实验室 test，零样本迁移 | 36 | 0.3961 | 0.3755 | 0.3598 | 0.3275 | 0.3905 | 0.3660 | 0.3486 | **0.3065** |

公开 test 好于 val 不是测试集调参结果。数据源构成、序列和难度不同会导致两个划分的绝对难度不同；论文应同时报告二者，不能把较高test数值解释为模型在未见环境上必然更强。

完整标注A与此前actionable A在**同一完整公开val**上的公平比较为：

| 模型 | Mask P | Mask R | Mask mAP50 | Mask mAP50–95 |
|---|---:|---:|---:|---:|
| actionable标签训练的旧A | 0.7915 | 0.4979 | 0.5356 | 0.4405 |
| 完整标注训练的新A | **0.8601** | **0.8028** | **0.8528** | **0.6523** |

这说明此前性能下降的主要原因是训练监督与完整评价口径不一致，而不是合并砖/混凝土本身。恢复全部标注后，Mask recall提高30.49个百分点，Mask mAP50–95提高21.18个百分点。

## 4. 公开独立测试的逐类Mask结果

| 类别 | 有效实例 | P | R | mAP50 | mAP50–95 |
|---|---:|---:|---:|---:|---:|
| mineral_aggregate | 7,561 | 0.9481 | 0.8843 | 0.9438 | 0.7187 |
| tile | 235 | 0.9120 | 0.9705 | 0.9799 | 0.8260 |
| wood | 1,919 | 0.9030 | 0.7958 | 0.8785 | 0.6954 |
| gypsum_board | 198 | 0.9608 | 0.9896 | 0.9826 | 0.8884 |
| foam | 142 | 0.9078 | 0.8732 | 0.9307 | 0.8579 |
| metal | 2,998 | 0.9123 | 0.6868 | 0.8353 | 0.4995 |
| soft_plastic | 751 | 0.9382 | 0.6565 | 0.7671 | 0.5658 |
| hard_plastic | 2,940 | 0.9333 | 0.8381 | 0.9096 | 0.6487 |
| paperboard | 541 | 0.7430 | 0.7697 | 0.8132 | 0.6900 |
| glass | 399 | 0.9870 | 0.9449 | 0.9782 | 0.6903 |

公开域中metal和soft_plastic的严格掩膜质量仍是主要短板。实验室零样本测试中metal和soft_plastic召回为0，进一步说明后续实验室适配仍有必要。VLM只能复核类别语义，不能修复漏检或不完整Mask，因此不能用VLM掩盖该定位问题。

## 5. 完整验证集的三阈值重建

固定本轮A、640输入、`conf_floor=0.01`、NMS IoU=0.7和`max_det=300`。不使用尺寸或边缘过滤。对第t个置信度工作点定义：

\[
G=\text{有效GT数},\quad N(t)=\text{候选数},\quad M(t)=\text{Mask IoU}\ge0.5\text{的一对一定位匹配数},
\]

\[
K(t)=\text{定位匹配且类别正确的候选数}.
\]

由此计算：

\[
R_{loc}(t)=\frac{M(t)}{G},\qquad Q_{loc}(t)=\frac{M(t)}{N(t)},
\]

\[
P_{auto}(t)=\frac{K(t)}{N(t)},\qquad R_{corr}(t)=\frac{K(t)}{G}.
\]

其中 `R_loc` 是候选定位召回，`Q_loc` 表示候选中有多少能对应一个有效GT，`P_auto` 是把阈值以上候选直接接受时的端到端正确精度代理。它们不是Ultralytics汇总Mask P/R的替代指标，只用于阈值路由分析。

采用三个预先写明的约束：

\[
T_p=\max\{t:R_{loc}(t)\ge R_{loc}(0.01)-0.01\},
\]

\[
T_r=\min\{t\ge T_p:Q_{loc}(t)\ge0.80\},
\]

\[
T_a=\min\{t>T_r:P_{auto}(t)\ge0.98\}.
\]

得到验证集结构工作点：

```text
Tp = 0.03
Tr = 0.25
Ta = 0.90
```

关键点如下：

| t | 候选数 | 每图候选 | Rloc | Qloc | 匹配后分类准确率 | Pauto |
|---:|---:|---:|---:|---:|---:|---:|
| 0.01 | 38,538 | 48.35 | 0.9431 | 0.5043 | 0.9105 | 0.4592 |
| 0.03 | 31,748 | 39.83 | 0.9339 | 0.6062 | 0.9171 | 0.5560 |
| 0.25 | 22,422 | 28.13 | 0.8912 | 0.8191 | 0.9371 | 0.7675 |
| 0.90 | 8,341 | 10.47 | 0.4014 | 0.9917 | 0.9932 | 0.9850 |

![完整验证集阈值曲线](../../artifacts/waste10_full_A_fullval_threshold_analysis_20260923/threshold_curve.png)

按这一工作点，`conf>=0.01`的38,538个候选被分为：

- 6,790个低于Tp，丢弃；
- 9,326个处于 `[Tp,Tr)`，保留为 `review_required`，不调用VLM；
- 14,081个处于 `[Tr,Ta)`，原则上进入VLM复核；
- 8,341个不低于Ta，直接接受。

这组数值尚不能直接写成最终三阈值。原因是Tr和Ta目前由定位质量与YOLO自动接受精度约束得到，还没有测量Qwen在14,081个中间候选上的增量收益。对全部候选逐一调用费用过高，下一步应从该区间等概率抽取一个预先冻结的代表性开发样本，以GT自动判定定位和类别结果，比较YOLO-only与“Qwen只确认YOLO”的接受精度、正确自动覆盖率和错误接受数；完成后才能决定是否保留、移动或取消Tr/Ta。

## 6. 当前结论

1. 合并矿物类的语义设计可以保留；本轮失误来自错误删除大量小实例监督，而不是类别合并。
2. 完整标注A已经恢复公开域检测与分割能力，可作为新的公开基线。
3. 实验室零样本Mask mAP50–95仅30.65%，新C仍需从本轮A出发做实验室适配，同时保留公开回放以避免遗忘。
4. 新A改变了类别头、候选分布和置信度分布，旧C的Qwen缓存与0.10/0.20/0.80阈值均不能复用。
5. 0.03/0.25/0.90是可复现的验证集结构起点，不是独立测试结论，也不是已证明的VLM最优组合。

## 7. 可复现证据

- 训练目录：`outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/`
- 公开val：`artifacts/waste10_full_A_seed0_val_20260923/`
- 公开test：`artifacts/waste10_full_A_seed0_test_20260923/`
- 实验室零样本test：`artifacts/waste10_full_A_seed0_lab_zeroshot_test_20260923/`
- 旧A同口径完整val：`artifacts/waste10_filtered_A_on_full_val_20260923/`
- 原始低置信缓存：`artifacts/waste10_full_A_fullval_lowconf_20260923/`
- Ultralytics去重后阈值分析：`artifacts/waste10_full_A_fullval_threshold_analysis_20260923/`
- 缓存脚本：`paper_experiments/scripts/cache_waste10_full_a_fullval.py`
- 复算与绘图脚本：`paper_experiments/scripts/finalize_waste10_full_a_threshold_cache.py`
