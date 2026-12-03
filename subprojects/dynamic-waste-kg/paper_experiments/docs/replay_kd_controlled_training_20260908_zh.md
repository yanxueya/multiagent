# B / C / C-KD 固定预算训练：VS Code 操作与数学定义

2026-09-08，按用户最新决定：暂缓 D435i，先做 C-KD。本文件取代上一阶段“暂不做 KD”的后续安排；此前 A/B/C 结果仍然保留。**训练由用户在 VS Code 启动。代理只完成脚本、数据列表和轻量检查，没有运行优化器更新或训练循环。**

## 1. 先回答 epoch 是否不足

旧 B 原计划 60 轮，patience=20，实际 57 轮；旧 C 原计划 30 轮，patience=10，实际 20 轮。二者都触发了早停。较少 epoch 本身不能证明欠拟合；验证指标停止改善也不等于已经找到全局最优。

还要看每轮样本数：B 每轮 167 条，C 每轮 1,002 条。batch=4 时每轮分别约 42、251 个 batch，旧 B/C 总计约 2,394、5,020 个 batch。因此旧 C 的 epoch 更少，但实际批次数更多。**只把两者改为相同 epoch 不能解决公平性问题。** batch 数也不等于优化器更新次数，因为原设置 nbs=64 会做梯度累积，预热阶段的累积次数还会变化。

旧结果可以作为不同适配方案最终状态的描述性比较，不能当作控制训练预算后的消融证据。新实验重新从同一个 A 开始；不在旧 B/C 上分别补不同轮数，也不覆盖旧文件。

## 2. 新实验三组

| 组别 | 学生初始化 | 每轮训练条目 | 轮数 | 蒸馏 |
|---|---|---|---:|---|
| B-60 | A | 167 张实验室图 ×6＝1,002 | 60 | 无 |
| C-60 | A | 501 张公开图＋167 张实验室图 ×3＝1,002 | 60 | λ=0 |
| C-KD-60 | A | 与 C-60 完全相同的列表 | 60 | 公开图使用 λ=0.25，教师 A |

统一每轮 251 个 batch、60 轮约 15,060 个 batch、60,120 次图像采样，patience=0 关闭早停。固定 batch=4、nbs=64，使学习率与梯度累积的计划一致；`kd_diagnostics.csv` 另外记录优化器调用与 AMP 跳步数，训练后再确认实际更新预算。

B 的重复条目不是新增数据。此设计对齐总采样量，**不同时对齐实验室图的曝光次数**：B 每张实验室图共曝光 360 次，C/KD 为 180 次；另一半预算用于公开回放。这回答的是“相同总预算下怎样分配适配数据”，不是固定实验室曝光量后的唯一纯因果解释。B 的过拟合风险也需从验证曲线判断。

当前最直接的 KD 消融是 **C-60 对 C-KD-60**：相同起点、采样列表、预算与增强，仅蒸馏权重不同。先跑这两组；B-60 的入口已准备好，随后再补齐三组比较。

60 轮是这次预先固定的预算，不是保证收敛的定理。若两组到末期都仍明显改善，再共同制定下一版延长预算；不能看测试集挑选给某一组单独加训练。首轮 seed=0 只能作为先导比较，可靠收益需随后配对复跑多个种子。

## 3. VS Code 中先运行 C-60

打开 PowerShell 终端，确认提示符是 `PS ...>`，不是 Python 的 `>>>`。

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts/yolo/train_replay_kd.py --group C
```

这次应看到 epochs=60、patience=0、batch=4、imgsz=640、optimizer=AdamW、lr0=0.0001。名字为 `c_e60_seed0`。终端显示 GPU 显存、epoch/batch 进度、原生监督损失及验证指标。

完成后，再运行 C-KD：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_replay_kd.py --group C-KD --lambda-kd 0.25
```

如果随后补 B-60：

```powershell
.\.venv\Scripts\python.exe -u scripts/yolo/train_replay_kd.py --group B
```

**一次只运行一组。** 启动脚本会检查 CUDA 和空闲显存；不足 4 GiB 会停止。当前读取显存空闲约 7,810 MiB，但空闲阈值不保证任何情况下都不 OOM。若出错，保留报错，不要只为 KD 单独修改 batch 后继续比较。

脚本拒绝覆盖已有 run，也拒绝悄悄自动改名。本版没有实现中断续训；若意外中断，先保留现场并核对恢复方案，不要拿旧实验的 `last.pt` 直接恢复到另一组。

## 4. 文件位置与训练后看什么

数据仅新增路径列表，不复制图片、不重划分 train/val/test：

`datasets/waste11_replay_kd_20260908_v1/`

其中 `b_train.txt` 是重复采样的实验室列表，`c_train.txt` 是原 C 混合列表，`val.txt` 是原 36 张公开＋36 张实验室验证图。脚本检查源路径属于原训练集、数量和重复次数符合设计、图像和标签存在、验证路径不与训练路径重叠；这不是一次新的感知近重复图审计。

三组输出都在：

`outputs/yolo_runs/replay_kd_20260908_v1/`

组目录分别是 `c_e60_seed0`、`c_kd_e60_seed0_lambda0.25`、`b_e60_seed0`。主要文件：

- `results.csv`、`results.png`：原生监督损失、验证曲线。
- `kd_diagnostics.csv`：KD 原始值、乘 λ 后的值、监督损失均值、公开样本曝光、参与蒸馏的 anchor 数、优化器调用及 AMP 跳步数。
- `weights/last.pt`：**本次预先指定的主比较 checkpoint，完成第 60 轮后评价**。
- `weights/best.pt`：相同验证机制产生的辅助记录，不用它替换其中一组的主结果后再声称完全同轮比较。

三组的数据/参数/模型哈希协议放在新数据列表目录的 `*_protocol.json`。若实际中断或数值异常，不能把不足 60 轮的 last 当成完成版。

训练后先核查两组轮数、末期验证曲线、KD 是否非零且有限、是否出现 AMP 跳步，再用冻结的两套完整公开/实验室评价数据统一评估。不得根据测试结果调 λ。公开 831 图和旧实验室测试已在开发中被查看，后续论文最终泛化结论仍需要独立留出的检验。

## 5. KD 的数学定义与实现边界

教师 A 是公开域模型，不是假定其在实验室更强。因此它仅约束公开回放图，实验室图使用原生 YOLO 分割监督。师生使用完全相同的增强后像素、相同网络结构与类别次序，在相同尺度、相同空间位置对齐 logits。

YOLO 的 11 个分类通道是独立 sigmoid 输出。这里采用逐通道 Bernoulli KL，而不是把 Top-3 归一化后当成完整类别分布。

设温度 τ=2，教师和学生的分类 logits 为 zᵀ、zˢ，对图片 i、anchor a、类别 c：

\[
p^T_{iac}=\sigma(z^T_{iac}/\tau),\quad p^S_{iac}=\sigma(z^S_{iac}/\tau),
\]

\[
d_{iac}=p^T_{iac}\log\frac{p^T_{iac}}{p^S_{iac}}
+(1-p^T_{iac})\log\frac{1-p^T_{iac}}{1-p^S_{iac}}.
\]

令 Fᵢ 为 anchor 中心落入该图片增强后真实框并集的位置集合。使用 GT 选区，不根据教师置信度另调阈值；区域外不加 KD。此选区是前景附近分类约束，并非掩膜 KD，框内仍可能包含背景，极小目标也可能没有 anchor 中心落入。

\[
D_i=\frac{\tau^2}{11\max(1,|F_i|)}\sum_{a\in F_i}\sum_{c=1}^{11}d_{iac},
\qquad
\overline D=\frac1B\sum_{i=1}^{B}I_{public}(i)D_i.
\]

没有前景 anchor 的图取 Dᵢ=0；不含公开图的 batch 取 D̄=0。分母使用整个 batch 大小 B，避免某个 batch 只有一张公开图时被自动放大到全 batch 的蒸馏强度。

\[
\mathcal L_{total}=\mathcal L_{YOLO}+\lambda\overline D.
\]

原生 Ultralytics 将返回的监督损失向量乘以 B；实现中相应添加 **BλD̄**，避免实际权重被 batch 大小无意缩小。原生五个监督损失的日志保持原义，KD 单独记录，不冒充分类监督损失的下降。

教师运行 eval、关闭梯度，学生可更新；仅教师加载阶段保护随机数状态。教师不进入学生参数或 EMA，保存的推理模型仍是原生 YOLO11n-seg，不需要改已有 Top-3 推理接口。

蒸馏软目标与温度机制依据 [Hinton、Vinyals、Dean，2015](https://arxiv.org/abs/1503.02531)。该论文不是本方案的直接实现：此处 Bernoulli 通道形式、公开域门控与 GT 框选区是针对现有 YOLO sigmoid 输出和防遗忘问题的工程适配，需要通过消融验证，不能写成权威论文已证明本项目会改善。

蒸馏主要希望保留公开域分类知识，不直接优化 mask 边界；对 Recall 和 mask mAP 的影响只能通过共享特征与类别预测间接产生。教师也可能有错、也可能限制学生进步。需要检查实际收益及 `kd_diagnostics.csv` 中的约束量级，不能仅凭 KD 非零就称为有效。

## 6. 为什么关掉跨图混合增强

三组都统一设 mosaic=0、mixup=0、copy_paste=0、cutmix=0。否则一个以公开图文件名标识的增强图可能混入实验室内容，I_public 不再正确。保留相同的 HSV、缩放、平移和水平翻转，师生读取相同处理后的图像。

因此 C-60 是新的受控对照，**并非只给旧 C 多加 40 轮**。不能用旧 C 与新 C-KD 的差异单独证明 KD 有效；正确比较是新 C-60 与新 C-KD-60。

公共设置：640、batch=4、nbs=64、AdamW、lr0=1e-4、lrf=0.1、weight_decay=0.0005、warmup_epochs=3、AMP=True、workers=2、seed=0、60 epoch、patience=0。首次只用 λ=0 与 0.25；其他 λ 入口存在，但不并行展开搜索。

## 7. 已完成的代码检查

核心：`wastekg/yolo/replay_kd.py`；入口：`scripts/yolo/train_replay_kd.py`。

四项轻量测试已通过，覆盖 KL 有限性与相等时为零、教师无梯度、背景/实验室 KD 梯度为零、GT anchor 对齐、λ=0 与原生损失一致、原生模型与 EMA 验证兼容。使用真实 A 检查一次前向和反向计算，但没有优化器更新或训练循环。训练脚本只执行过 `--prepare-only`。

这些检查不等于已完成 60 轮训练，更不构成性能提升证据。你运行 C-60 后，按日志逐步检查，再继续 C-KD。
