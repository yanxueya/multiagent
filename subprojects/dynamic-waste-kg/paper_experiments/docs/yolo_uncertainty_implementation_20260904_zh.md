# YOLO 分类分支证据门控：实现与训练操作

当前范围仅为 YOLO 结构改进，不涉及 VLM 调用、路由或训练监督。实现借鉴 UA-FSCM，不是原论文的完整复现。首轮评价仅见小幅且不一致的变化，尚未证明显著的分类或迁移收益。

后续完成状态：用户已完成原版与改进版各 30 轮训练，详见 [首轮同预算消融结果](yolo_uncertainty_ablation_results_20260904_zh.md)。下述操作命令作为复现记录保留，不表示需要再次启动同名训练。

## 1. 模型名称与为什么需要再训练

- A：公开数据训练的 YOLO11n-seg；当时从 yolo11n-seg.pt 通用预训练权重出发，不是随机初始化。
- B：只用实验室数据进行适配的模型。
- C：公开训练数据回放加实验室训练数据混合微调的模型，也是最近换背景错误分解使用的模型。
- 本次改进版：在混合微调模型 C 的原有参数上，新增分类分支证据门控。

新模块有尚未学习的参数，需要新开训练任务。保留网络中的原有参数可以从 C 加载，而新增参数按设计初始化；不是 resume 旧训练，也不从随机初始化重新学习整个网络。新分支幅度初始为零，因此新结构在尚未训练时与原模型推理一致，不能期望插入后立即改善准确率。

## 2. 实现内容

源码：`wastekg/yolo/uncertainty_seg.py`。

结构：P3/P4/P5 → 各尺度 32 通道投影 → 对齐与共享上下文 → 三组非负证据 → 归一化贡献与总证据门控 → 零初始化幅度的残差 → 原分类分支。

原框回归、掩膜系数和原型分支的直接输入保留。保留 11 类、640 输入，不增加 P2 或 LSRM。alpha=e+1，p=alpha/sum(alpha)，mu=3/sum(alpha)；mu 仅用于跨组特征补充，不解释为材料出错概率。softplus 证据及求和使用 FP32，补充分支再转回当前特征精度。

幅度 gamma=tanh(a)，a 初始为零。新增分支的卷积正常初始化，不全部置零。首步先让幅度参数获得梯度，后续允许证据与上下文参数获得梯度。原有归一化的 eps、momentum 等非权重设置也一并保留，避免仅复制 state_dict 导致初始化行为变化。

使用可序列化的自定义 Segment、SegmentationModel 和 Trainer。训练框架重新构建模型时仍会保留新结构；没有修改 .venv 中的 Ultralytics 文件。仅支持当前已验证的 Ultralytics 8.4.66，版本不匹配时主动报错。

原参数量 2,844,753；改进后 2,905,117；新增 60,364，约 2.12%。这是参数增量，不代表 FLOPs 或延迟只增加 2.12%。

## 3. 消融实验是否成立

目前入口服务于“在相同适配起点上的结构增量实验”：

|组别|初始化|新结构|新增训练预算|
|---|---|---|---|
|control|同一个冻结 C|无|30 轮|
|evidence|同一个冻结 C；新参数初始化|有|30 轮|

两组相同混合数据、采样、640、batch=4、AdamW、lr0=0.0001、lrf=0.01、seed=0、workers=2。显式 warmup_bias_lr=0，避免继承默认偏置预热率 0.1；关闭提前停止（patience=0）以保持轮数，最后 10 轮关闭 Mosaic。两组都新建优化器，使用各自验证集指标选权，最终实验仍应遵循相同的完整验证选权规则，不根据测试分数选模型。

不能只训练 evidence 后与未增加训练预算的旧 C 比较并归因于结构。该实验能说明模块在已经学过公开/实验室数据的模型上是否有增量收益，不能证明从整个训练起点开始都更优。

如果后续要验证完整训练流程，应让原版和改进版都从相同的通用预训练权重开始，经历相同的公开训练及实验室适配流程。随机初始化不是消融的必要条件；初始化、数据和训练预算可比才是关键。此完整流程不是当前入口默认执行的实验。

若第一轮改进有效，再增加相同容量的普通注意力/融合对照，才能区分不确定性门控与参数增加、多尺度融合的贡献。

## 4. 已完成的结构检查

检查入口：`scripts/yolo/check_uncertainty_seg.py`，不调用训练循环、不创建优化器。

- 原 C 的 561 个权重/缓冲张量完整加载，新增 25 个状态张量。
- 自定义 Trainer 的模型重建保留结构和全部权重。
- 640 输入、幅度为零时，框、类别原始分数、掩膜系数和原型均与原 C 完全一致。
- 仅激活新分支后，分类输出发生变化，框、掩膜系数和原型的直接输出不变。
- GPU 上用 batch=4、640、AMP 和合成标签执行原生分割损失的单次前向/反向，损失及新分支梯度有限且非零。检查时临时改变幅度便于观察梯度，不改变实际训练入口的零初始化。
- 检查 checkpoint 重新加载与预测路径。
- 全部 140 项单元测试通过。

检查输出：`artifacts/uncertainty_structure_check_20260904/verification.json`。合成检查的显存不是正式训练峰值，未计入完整数据加载、EMA 与优化器状态；也不代表真实分割准确率。共享梯度、正样本分配和 NMS 仍可能让训练后的几何输出改变。

## 5. 用户在 VS Code 中启动

在 PowerShell 终端操作，不是在 Python 的 >>> 提示符内。按项目约定，代理不启动正式训练。

先进入项目并检查显存：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
nvidia-smi
```

先运行原版同预算对照：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_uncertainty_seg.py --variant control
```

完成后，再运行结构改进版，两组不要同时运行：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_uncertainty_seg.py --variant evidence
```

默认加载：`artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt`。

默认数据：`datasets/waste11_mixed_ft_20260904_v1/data.yaml`，沿用现有混合训练和验证划分。

输出目录使用绝对路径：

```text
outputs/yolo_runs/uncertainty_adaptation/control_from_mixed_seed0/
outputs/yolo_runs/uncertainty_adaptation/evidence_from_mixed_seed0/
```

每组保存 args.yaml、results.csv、训练曲线、weights/best.pt、last.pt 和 experiment_manifest.json（初始化哈希、版本与实验参数）。终端显示每轮进度。目录已存在时拒绝覆盖，可通过 --name 指定新的试验名。

若显存不足，终止后将两组都改为 --batch 2，并用新的 --name 重做，保持比较口径。默认显存预检只是一项粗筛，不能保证所有批次不会 OOM。

此入口是新训练实验，不提供 resume 选项。中断后的恢复需要确认具体 checkpoint，不能将已经训练的新结构作为对照初始化。

## 6. 结果应如何判断

先比较两组自己的 YOLO 结果：mask mAP、固定几何配对错类数、同候选预算下的框/掩膜召回、多余候选、实际延迟与显存。当前 19 张换背景图继续作为开发诊断集，不在它上面选 best/last，不将反复使用后的结果称为最终独立泛化验证。

改进模型 checkpoint 依赖本项目自定义 Python 类；使用项目虚拟环境和项目 scripts 入口加载，不能当作一个无需自定义代码的标准 YOLO 权重在任意环境中使用。ONNX/TensorRT 导出和跨 Ultralytics 版本尚未验证。
