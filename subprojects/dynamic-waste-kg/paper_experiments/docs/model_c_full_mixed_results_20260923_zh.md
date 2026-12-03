# 完整标注 mineral10 模型C训练与跨域测试结果

> 2026-10-13模型B补实验已完成：按用户授权，从完整10类A初始化、仅用实验室数据微调60轮并测试两域。B公开/实验室test Mask mAP50–95为26.744%/89.248%，C为68.519%/92.367%。正式10类A/B/C对照已补齐，见[完整结果](waste10_full_B_cross_domain_results_20261013_zh.md)。B/C训练条目数、步数及选权重方法不同，按实际适配策略比较解释；不以旧11类B替代，不称严格等计算量回放消融。

## 1. 实验目的

模型C不是新的网络结构消融，而是在模型A基础上进行的混合域微调。训练中同时保留公开数据回放并加入实验室标注数据，目标是在显著提高实验室域实例分割能力的同时，限制公开域遗忘。

模型仍为 YOLO11n-seg，输入尺寸为640，类别体系为10类：

```text
mineral_aggregate, tile, wood, gypsum_board, foam,
metal, soft_plastic, hard_plastic, paperboard, glass
```

## 2. 实际训练配置与运行位置

本轮训练完整执行60轮，约用时1749.48 s（约29 min 09 s）。训练集由167张完整公开回放图像和167张实验室训练图像的3倍重复采样构成，共668个训练条目；训练内验证使用36张实验室val图像。

|项目|配置|
|---|---|
|初始化权重|完整标注10类模型A `best.pt`|
|结构|YOLO11n-seg，2,836,518参数，9.6 GFLOPs|
|epochs|60|
|imgsz / batch|640 / 4|
|optimizer|AdamW|
|lr0 / lrf|0.0001 / 0.1|
|常规增强|mosaic=1.0，fliplr=0.5，HSV为Ultralytics默认值|
|额外增强|mixup=0，copy-paste=0，cutmix=0|
|seed|0|

由于训练命令实际从工作区根目录启动，Ultralytics将run保存到了：

```text
C:\Users\12279\Documents\multiagent\runs\segment\outputs\yolo_runs\waste10_full_mixed\model_c_full_mineral10_seed0
```

这不影响训练结果，但后续命令应使用该绝对路径，避免误以为run位于子项目的`outputs`目录。

## 3. checkpoint选择方法

训练日志中的单域最优值不能直接决定最终C，因为模型C需要兼顾公开域和实验室域。为此，对模型A、C的`best.pt`、`last.pt`以及每5轮保存的checkpoint统一执行两套验证：

- 完整公开val：797张图像，20,608个实例；
- 实验室val：36张图像，92个实例。

以两域的 Mask mAP50–95 组成性能向量：

\[
\mathbf{m}(w)=\left(M_{\mathrm{public}}(w),M_{\mathrm{lab}}(w)\right).
\]

若权重 \(w_a\) 在两项指标上均不低于 \(w_b\)，并且至少一项严格更高，则认为 \(w_a\) Pareto支配 \(w_b\)：

\[
w_a \succ w_b
\iff
\begin{cases}
M_{\mathrm{public}}(w_a)\ge M_{\mathrm{public}}(w_b),\\
M_{\mathrm{lab}}(w_a)\ge M_{\mathrm{lab}}(w_b),\\
\text{至少一个不等式严格成立}.
\end{cases}
\]

该方法不使用人为加权总分。扫描结果如下：

|权重|公开val Mask mAP50–95|实验室val Mask mAP50–95|
|---|---:|---:|
|A baseline|0.6523|0.3320|
|C epoch 0|0.4338|0.5373|
|C epoch 5|0.6023|0.8678|
|C epoch 10|0.6172|0.9068|
|C epoch 15|0.6184|0.9109|
|C epoch 20|0.6213|0.9071|
|C epoch 25|0.6139|0.9117|
|C epoch 30|0.6219|0.9050|
|C epoch 35|0.6228|0.9184|
|C epoch 40|0.6228|0.9167|
|C epoch 45|0.6206|0.9168|
|C epoch 50|0.6197|0.9168|
|C epoch 55|**0.6237**|**0.9199**|
|C last|0.6215|0.9153|

`best.pt`复评结果与epoch 55 checkpoint一致，为公开val 0.6237、实验室val 0.9199，并且同时支配其余所有C checkpoint。因此最终C冻结为`best.pt`。训练日志中的epoch编号显示最优fitness出现在第56轮，该权重文件SHA-256为：

```text
76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
```

模型A仍是公开域基线；C是经过实验室域适配的稳定前端。二者分别回答不同问题，不能因C在实验室域更高就删除A。

## 4. 独立测试集总体结果

checkpoint完全由val选定后，才各运行一次独立test评估。

### 4.1 模型C绝对结果

|测试域|图像/实例|Box P|Box R|Box mAP50|Box mAP50–95|Mask P|Mask R|Mask mAP50|Mask mAP50–95|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|公开test|838 / 17,684|0.8792|0.8361|0.8858|0.7812|0.8767|0.8316|0.8771|**0.6852**|
|实验室test|36 / 107|0.9850|0.9536|0.9950|0.9631|0.9850|0.9536|0.9950|**0.9237**|

实验室test没有`gypsum_board`实例，因此实验室总体mAP是其余9个有标注类别的宏平均，不能解释为10类均达到该水平。

### 4.2 A到C的变化

|测试域|模型A Mask mAP50–95|模型C Mask mAP50–95|绝对变化|
|---|---:|---:|---:|
|公开test|0.7081|0.6852|−0.0229|
|实验室test|0.3065|0.9237|+0.6172|

实验室域提升61.72个百分点，公开域下降2.29个百分点。结果说明混合微调实现了强目标域适配，并通过公开回放把公开域损失控制在较小范围，但没有完全消除灾难性遗忘。

进一步看，公开test的Mask precision由0.9146降至0.8767，Mask recall由0.8409降至0.8316。主要变化来自精度下降，而不是大幅漏检增加。这一点会直接影响后续三阈值：A上得到的置信度工作点不能转用到C，必须重新缓存并标定。

## 5. 逐类别结果

### 5.1 公开test

|类别|C Mask P|C Mask R|C Mask mAP50–95|相对A变化|
|---|---:|---:|---:|---:|
|mineral_aggregate|0.909|0.895|0.715|−0.004|
|tile|0.947|0.932|0.819|−0.007|
|wood|0.871|0.758|0.679|−0.016|
|gypsum_board|0.942|0.984|0.886|−0.002|
|foam|0.902|0.831|0.818|−0.040|
|metal|0.825|0.733|0.499|−0.000|
|soft_plastic|0.881|0.601|0.529|−0.036|
|hard_plastic|0.884|0.855|0.634|−0.015|
|paperboard|0.649|0.800|0.639|−0.051|
|glass|0.956|0.927|0.633|−0.058|

公开域损失并非各类别均匀发生。`glass`、`paperboard`、`foam`和`soft_plastic`下降最明显；`mineral_aggregate`、`gypsum_board`和`metal`基本保持。这提示实验室训练分布对外观多样性较大的类别产生了更明显偏移。

### 5.2 实验室test

|类别|实例数|C Mask P|C Mask R|C Mask mAP50–95|
|---|---:|---:|---:|---:|
|mineral_aggregate|24|1.000|0.870|0.913|
|tile|18|1.000|0.896|0.949|
|wood|15|0.994|1.000|0.968|
|foam|12|0.932|1.000|0.984|
|metal|3|0.974|1.000|0.797|
|soft_plastic|4|0.976|1.000|0.945|
|hard_plastic|12|0.992|1.000|0.887|
|paperboard|14|0.997|1.000|0.975|
|glass|5|1.000|0.816|0.895|

实验室结果很高，但36张图像、107个实例且部分类别样本极少，例如metal仅3个、soft_plastic仅4个、glass仅5个。因此该结果可靠地说明“同一实验室域适配成功”，尚不能单独证明对新实验室、新相机或复杂堆叠场景的广泛迁移能力。

## 6. 速度

公开test评估记录的平均耗时为：预处理0.77 ms、模型推理3.72 ms、后处理1.46 ms/图。三项相加约5.95 ms/图，对应约168 FPS的纯本地评估流水线理论吞吐；该数字不包含磁盘读取、可视化、VLM网络请求或机械臂通信。

实验室小测试集测得模型推理6.12 ms/图。由于数据量和批次填充不同，不应把两套速度差异解释为模型结构发生变化。

## 7. 结论与下一步

本轮训练有效，最终C应冻结为上述`best.pt`：

1. 实验室独立test Mask mAP50–95由30.65%升至92.37%，说明实验室标注加入时机和混合微调路径正确。
2. 公开独立test由70.81%降至68.52%，代价为2.29个百分点；C适合作为当前实验室视觉前端，但不能取代A作为公开域基线。
3. C没有改变网络结构，因此本轮结果证明的是数据与域适配策略，而不是YOLO模块创新。
4. 后续不应立即再训练。模型C的完整val候选缓存与三阈值选择已经完成；后续Top-1一致规则将开发工作点修订并冻结为`Tp=0.02, Tr=0.40, Ta=0.80`。完整取值过程见[三阈值完整说明](three_threshold_selection_complete_20260924_zh.md)。
5. 独立公开test已经在该权重哈希、640输入、固定NMS、候选上限和冻结采用规则下完成。结果支持定位有效实例上的高精度语义确认，但同自动输出量下相对纯YOLO的端到端增益区间跨0，不能声称总体性能显著提升；见[独立测试结果](model_c_selective_qwen_independent_test_20260925_zh.md)。

## 8. 实验室单域B补实验及A/B/C对照

2026-10-13新增B从本文相同的完整10类A出发，使用167张实验室train微调60轮；以36张实验室val选择best.pt，再测试与A/C相同的两套test。输入640、batch=4、AdamW、lr0=0.0001、lrf=0.1、seed=0；不排除小目标、边缘目标或细长目标。类别顺序、有效GT数量、Ultralytics/Torch版本及评价设置已统一核查。

| 模型及策略 | 公开test Mask P/% | Mask R/% | Mask mAP50/% | Mask mAP50–95/% | 实验室test Mask mAP50–95/% |
|---|---:|---:|---:|---:|---:|
| A，公开基线 | 91.455 | 84.094 | 90.190 | 70.807 | 30.648 |
| B，实验室单域微调 | 55.871 | 41.681 | 38.730 | 26.744 | 89.248 |
| C，公开回放与实验室混合微调 | 87.667 | 83.157 | 87.706 | 68.519 | 92.367 |

B相对A在实验室提升58.600个百分点、在公开域下降44.063个百分点，显示本协议下单域微调具有强目标域适配及明显源域遗忘。C相对B在公开域提高41.774个百分点，实验室提高3.119个百分点，在当前测试中形成更好的两域表现。因此保留C作为后续稳定感知前端。

B/C保持相同微调轮数及主要超参数，但B每轮167条训练记录、C每轮668条，且C使用两域val进行checkpoint复评。该结果支持所采用混合适配策略的实际表现，不能单独将41.774个百分点解释成等预算条件下仅增加公开回放的因果效应。完整逐类、耗时及证据见[补实验报告](waste10_full_B_cross_domain_results_20261013_zh.md)。

## 9. 机器可读证据

- checkpoint扫描：`artifacts/waste10_full_C_checkpoint_val_scan_20260923/results.csv`
- 公开test：`artifacts/waste10_full_C_final_test_20260923/public_test/overall_metrics.json`
- 公开逐类：`artifacts/waste10_full_C_final_test_20260923/public_test/per_class_metrics.csv`
- 实验室test：`artifacts/waste10_full_C_final_test_20260923/lab_test/overall_metrics.json`
- 实验室逐类：`artifacts/waste10_full_C_final_test_20260923/lab_test/per_class_metrics.csv`
- A/B/C对照：`artifacts/waste10_full_B_supplement_20261013/abc_comparison.json`
- B公开及实验室测试：`artifacts/waste10_full_B_supplement_20261013/public_test/`、`lab_test/`
