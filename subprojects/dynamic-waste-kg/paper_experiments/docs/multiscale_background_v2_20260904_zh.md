# 第二版：轻量共享多尺度融合与原背景外观扰动

状态：实现与结构检查完成；结构组已完成30轮训练和三域评价，见[结构组结果报告](multiscale_structure_results_20260904_zh.md)。公开集略有收益，原实验室与换背景掩膜精度下降，尚未证明迁移收益；背景增强组与组合组尚未训练。仅改 YOLO；不涉及 VLM。按用户要求，不复制粘贴实例、不把物体移入其他场景、不引入生成图片。

## 1. 研究目标与依据

目标同时覆盖：跨环境迁移，以及精确率、召回率和 mask mAP50–95。第一版分类路径证据门控作用极弱，第二版采用普通可学习尺度权重，明确不宣称不确定性建模；分支进入共享实例特征，而不是只改分类。

- [PANet，CVPR 2018](https://openaccess.thecvf.com/content_cvpr_2018/html/Liu_Path_Aggregation_Network_CVPR_2018_paper.html)：支持让定位与实例分割利用多尺度信息的方向。
- [EfficientDet，CVPR 2020](https://openaccess.thecvf.com/content_CVPR_2020/html/Tan_EfficientDet_Scalable_and_Efficient_Object_Detection_CVPR_2020_paper.html)：支持轻量可学习加权融合的设计方向。
- [Noise or Signal，ICLR 2021](https://openreview.net/pdf?id=gl3D-xY7wLq)：支持检查背景依赖的动机。

这些研究没有证明本项目第二版有效；本实现不是 PANet/BiFPN 的原样复现。YOLO 原本已有多尺度融合，新增分支的增量贡献必须通过同预算对照证明。

## 2. 结构实现

源码：`wastekg/yolo/multiscale_seg.py`。

P3/P4/P5 各投影到 32 通道（1×1 Conv、GroupNorm、SiLU）。到目标分辨率时，降采样使用平均池化，上采样使用最近邻插值。同尺度保持不变。

\[
w_{lk}=\operatorname{softmax}_k(a_{lk}),\quad
T_l=\sum_{k=3}^{5}w_{lk}\operatorname{Align}_{k\to l}(P_k(F_k)),
\quad \widetilde F_l=F_l+\tanh(g_l)Q_l(T_l).
\]

Q 为 depthwise 3×3、GroupNorm、SiLU 和 1×1 通道投影。权重在尺度边上学习，是全局尺度权重，不是每个像素的证据或类别概率。初始 w=1/3，tanh(g)=0.05；小非零幅度及归一化使分支一开始就能接收梯度，0.05 是设计起点，不是已优化参数。

在 Segment.forward 的入口只融合一次，分类、框回归、掩膜系数、掩膜原型均使用新特征。保留 P3/P4/P5 与 11 类，没有 P2、新类别或新分割损失。相比第一版，这是一组重新设计的结构变化，不能把第二版与第一版的差异归因于单独一个因素。

原模型参数 2,844,753；新模型 2,874,685；增加 29,932（约 1.05%）。不是原论文完整结构，也不保证同等比例的速度开销。

## 3. 独立增强：不换场景，只扰动原背景外观

源码：`wastekg/yolo/background_appearance.py`。

仅在训练集加载图片时，以 0.5 概率执行。根据已有实例多边形并集保护所有已标注物体，向外保护约 3 像素，并在外围用 12 像素过渡带缓和人工边界。

- 背景亮度乘数：0.8–1.2。
- 背景对比度：0.85–1.15。
- B/G/R 通道增益：分别在 0.95–1.05。
- 不改变几何、类别、框与掩膜，不用其他图片作为背景。
- 不在原图片或缓存数组上原地修改；没有分割多边形时跳过，不猜测前景。
- 新增增强本身保持保护区域像素完全不变。后续沿用的原 YOLO HSV 等增强仍可能作用于整图。
- 验证、测试不调用这个增强。copy_paste、mixup、cutmix 显式为 0；保留已有 Mosaic 设置以保持与原控制组的配置一致，未新增任何实例粘贴步骤。

应称为“原背景外观扰动”，不是新场景合成，也不是 Copy-Paste。它不能覆盖新纹理、视角、遮挡或任意光照变化。由于增强依赖标注来划分前景，仍可能形成非自然的背景—前景关系；过渡带减轻而不能消除这种风险，应通过单项对照判断是否有益。

训练素材保持原来的 501 张公开训练子集＋167 张实验室训练图；实验室每图重复引用三次，每轮 1002 条，独立图仍为 668 张。没有增加独立数据，也没有借用测试图片。

## 4. 四组独立开关

|variant|共享多尺度结构|新增背景外观扰动|目的|
|---|---|---|---|
|control|关|关|同预算原版|
|structure|开|关|结构增量|
|background|关|开|增强增量|
|combined|开|开|组合效果与交互|

所有组从同一个冻结混合微调模型 C 初始化，不从第一版证据模型或刚训练完的控制组继续训练。C SHA256 固定为 `3fc8baa299d295735b3e8ea2b2d124523ca8dcd86ef272570ca2a8b2a8f058a9`。

默认均为 30 轮、640、batch=4、workers=2、AdamW、lr0=0.0001、lrf=0.01、seed=0、warmup_bias_lr=0、patience=0，最后 10 轮关闭 Mosaic。保存独立清单、训练 CSV 与权重。先前已经完成的 `uncertainty_adaptation/control_from_mixed_seed0` 可在核对 args、数据与初始化一致后作为现有控制证据，不必立即重复；新入口也提供 control 以便独立复现。

## 5. 已完成验证

- 原始参数完整转移；自定义 Trainer 重建保留新结构。
- 640 下新分支直接影响分类、回归、掩膜系数与原型。
- 临时把幅度设为零后，输出与原模型完全一致。
- batch=4、640、AMP 的原生分割损失合成前向/反向完成，所有新增参数梯度有限且非零；无优化器更新、未启动训练。
- 合成输入上初始相对残差约 2.76%、4.35%、4.37%。这是学习路径检查，不是真实图像性能或合理幅度的保证。
- 保存、重载及预测通过。
- 增强单项和组合组均通过真实训练数据、Windows workers=2 加载检查；验证集不使用新增增强。
- 在真实实验室训练图生成预览，原始标注前景像素保持不变。
- 全部 142 项单元测试通过。

合成检查峰值 allocated 显存约 0.686 GiB，不是正式训练含 EMA、优化器与数据加载的峰值，不据此提高 batch。

[机器检查记录](../../artifacts/multiscale_background_check_20260904/verification.json)

[增强预览：左原图，右扰动后](../../artifacts/multiscale_background_check_20260904/background_preview.jpg)

## 6. VS Code 操作

只在 PowerShell 终端执行，项目约定由用户启动正式训练。优先做结构单项：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
nvidia-smi
.\.venv\Scripts\python.exe -u scripts/yolo/train_multiscale_seg.py --variant structure
```

结构单项结束并检查结果后，可独立运行增强单项：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_multiscale_seg.py --variant background
```

完成单项分析后，如需评价组合：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_multiscale_seg.py --variant combined
```

不要同时运行多个组。显存不足时，应调整相比较各组的 batch，并记录新实验名。默认写入绝对目录 `outputs/yolo_runs/multiscale_background/<variant>_from_mixed_seed0/`，已存在时拒绝覆盖，可用 --name 指定新名称。

原控制重跑入口（非当前必须）：`--variant control`。

## 7. 如何评价

先按同一验证规则冻结权重，再评价公开、原实验室与换背景数据。报告 precision、recall、mask mAP50–95、固定配对错类、同候选数量预算下框/掩膜召回、严格 IoU 下轮廓质量、多余候选及实际速度。

structure−control 衡量这版结构整体的增量；background−control 衡量原背景扰动增量；combined 需同时与两个单项比较。不得仅比较 combined 与 control 后把全部收益归为网络结构，也不把 AP 排序收益自动解释为轮廓改善。

19 张换背景图继续为开发诊断集；有限场景上的收益不能包装为普遍迁移保证。第二版结构组已完成训练与评价，增强与组合组尚未完成；全部阶段记录见[完整总报告](yolo_training_complete_review_20260904_zh.md)。
