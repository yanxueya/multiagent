# 建筑废弃物实例分割：数据处理、基线训练与论文写作记录

**后续更新：831 张公开测试已完成，正式测试指标与逐类分析见 [公开测试结果报告](yolo11_baseline_public_test_results_20260904_zh.md)。下文保留各原始记录时间点。**
**后续更新：100 轮已完成。最终基线验证结果、归档权重和论文结果段落见 [训练完成报告](yolo11_baseline_completed_results_20260904_zh.md)。下文早期状态按原时间点保留。**

记录时间：2026-09-04T11:28:46+08:00（本机时区）。实验名称：`yolo11n_seg_baseline_seed0`。

本文件是当前实验的研究记录与方法写作材料，不是已完成的结果报告。数据构建已完成；训练由用户在 VS Code PowerShell 中启动；研究改进与实验室迁移尚待实验验证。所有“计划”“待核实”内容必须在正式投稿前按实际执行更新。

## 1. 研究问题与本轮实验定位

研究主张拟聚焦于“减少背景与光照依赖，提高少量实验室标注下的实例分割适配效率”。工程背景是建筑废弃物的视觉识别与后续机械臂操作，当前实验单位为 RGB 图片及其中带多边形标签的物体实例。类别分割输出可以为后续几何分析提供输入，但本轮不评价机械臂执行、抓取成功率或 RGB-D 闭环。

本轮任务是建立清理后公开来源数据上的原版 YOLO11n-seg 基线。这里“基线”指原版模型架构在指定训练集上训练后的模型；官方 COCO 预训练权重属于初始化条件。不是随机初始化从零训练，也不是从之前建筑垃圾训练得到的 best.pt 继续训练。此前加载本地 yolo11n-seg.pt 得到 segment 任务和 80 类输出，与 COCO 预训练起点一致；本轮日志显示输出类别从 80 调整至 11。

当前基线不加入新设计的模块，也不加入研究用增强组合。后续比较必须同时固定数据版本、划分、模型规模、初始化来源与训练预算，才能区分架构改进和数据变化的作用。

## 2. 最终数据组成与来源

本研究使用 CODD、Instance Segmentation 和 Glass Debris 三个来源构建 5409 张图像的实例分割集合。最终数据采用独立副本存放于本机，类别与逐图清单保持固定。数据版本标识和运行路径保留原有名称，以确保正在运行的实验可追溯。

## 数据来源核验（2026-09-04）

### CODD：已核实公开发布信息

正式名称为 Construction and Demolition Waste Object Detection Dataset (CODD)。Mendeley Data version 3 发布于 2023-12-05，DOI 为 10.17632/wds85kt64j.3，许可为 CC BY 4.0。原发布集合包含 3129 张 RGB 图像、16545 个标注目标，提供 XML 中的检测框与多边形坐标；本研究采用经类别映射和筛选后的 2660 张，不是直接沿用完整官方基准。原发布版本和本机文件尚未逐文件比对，因此 version 3 是已核实的公开版本，不作为本地下载版本的确定断言。[官方数据页](https://data.mendeley.com/datasets/wds85kt64j/3)

配套论文：Demetriou, D., Mavromatidis, P., Petrou, M. F., & Nicolaides, D. (2024). CODD: A benchmark dataset for the automated sorting of construction and demolition waste. Waste Management, 178, 35–45. DOI: 10.1016/j.wasman.2024.02.017。该研究同时面向检测框和实例分割任务。[论文发布页](https://www.sciencedirect.com/science/article/pii/S0956053X24001028)

### Instance Segmentation：本地导出已核实，公开身份有待最终对应

本地原始目录为 D:/可能有用的data/有用1. Instance Segmentation，train/valid/test 下均有 _annotations.coco.json。元数据记载 Roboflow 导出日期 2023-10-22、version 字段 1、CC BY 4.0；但 url 为 undefined 占位链接，contributor 为空，不能用该字段确定具体公开项目和发布者。version=1 也不能自动当作上游研究数据版本。

实际物体类别为 aggregate、cardboard、hard plastic、metal、soft plastic、timber。当前公开来源中，Prasad 与 Arashpour 的 ReCoDeWaste 发布页给出的六类定义与此一致，并提供实例分割下载入口。因此它是高度匹配的候选来源。作者仓库及本机另存的 ReCoDeWaste README 指向同一下载目录；但未完成下载包目录或图像哈希对应，暂不把 Instance Segmentation 与 ReCoDeWaste 写作已无疑义的同一版本。[作者仓库](https://github.com/prasadvineetv/ReCoDeWaste-Dataset)；[作者提供的数据入口](https://drive.google.com/drive/folders/1pBxoNtKkntYypRH1MG5GkSPncGJ86nF5)

作者仓库建议引用：Prasad, V., & Arashpour, M. (2025). Enhancing sorting efficiency in cluttered construction and demolition waste streams via boundary-guided grasp detection. Waste Management, 207, 115123. DOI: 10.1016/j.wasman.2025.115123。该条先作为来源核对候选，不直接替代本地数据来源证明。

本轮仅使用本地 RGB 图像与实例标签；不能因为候选上游支持 RGB-D 和抓取标注，就写成本轮使用了深度或抓取监督。

### 类别语义必须如实交代

本地 taxonomy.py 将 aggregate → concrete、cardboard → paperboard、timber → wood、hard plastic → hard_plastic、soft plastic → soft_plastic；metal 同名。ReCoDeWaste 作者对 aggregates 的定义包含多种矿物性材料。因此 concrete 在当前合并标签中存在“混凝土/骨料合并类”的语义风险，不可宣称两个来源都提供严格相同的纯混凝土真值。现有训练保持不变；正式论文逐类解释需披露这一点，下一版数据是否细分或复核应另行决定。

CODD 的 pipes → hard_plastic 同样来自当前映射代码，不是证明所有管材都属于硬塑料；其余原始类别的处理应按源码和原标注说明。原始标签转换代码还包含缺少 polygon 时退回矩形框的分支，目前未量化其实际触发次数，不能宣称所有保留标签都已确认是精确物体轮廓。

### 本研究最终使用的数据

| 来源标识 | 训练 | 验证 | 测试 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| CODD | 1874 | 398 | 388 | 2660 |
| Instance Segmentation | 1721 | 389 | 391 | 2501 |
| Glass Debris | 161 | 35 | 52 | 248 |
| 合计 | 3756 | 822 | 831 | 5409 |

来源名称与论文引用是来源层信息，表中数量则来自本地发布清单；二者不能互相替代。Glass Debris 延续既有来源说明，本次没有重新核实其公开发布页。

## 3. 样本选择与泄漏控制方法

研究数据经过标签一致性、图像重复和跨划分来源编号检查后形成最终集合。质量控制以固定最终纳入清单为准，保留评估划分边界。

具体处理包括：核对图像和标签配对；完整解码图像；检查 EXIF 方向；检查类别 ID、坐标有限性和归一化范围、多边形点数与面积；计算图像文件与解码像素哈希；识别同图不同标签；对 Roboflow 文件名去掉 .rf. 导出后缀与相关扩展名后缀进行来源编号分组。

同图同标签或同名来源编号跨集时，选择优先级为 test > val > train，保留评估划分中的样本并排除冲突划分的样本，不将原评估图转入训练。相同像素但标签存在差异的组从新版隔离，等待人工判断。同名来源编号是保守的风险代理，不能将这 94 张全部称为已人工确认的重复图。

近重复粗筛结合 dHash、纵横比和缩略图差异。但抽查发现固定背景可以使不同物体摆放的图片高度相似，因此未以粗筛候选直接批量删除。新版通过了跨划分像素完全相同和归一化文件编号重复检查，仍不能证明物体实体、视频或拍摄会话级独立。正式跨域评估必须另行补充这些分组元数据。

## 划分

| 划分 | 图片数 | 标签文件数 | 图片比例 | 有效实例数 |
| --- | --- | --- | --- | --- |
| train | 3756 | 3756 | 69.44% | 88582 |
| val | 822 | 822 | 15.20% | 19978 |
| test | 831 | 831 | 15.36% | 19023 |

保留旧分组版本的划分归属；没有把旧验证/测试图转入训练。清理跨集同名来源编号时优先保留 test，再保留 val。清理后比例接近 70/15/15，但没有为凑比例重新打散图片。训练集用于参数学习，验证集用于选择权重和超参数，测试集仅作最终评估。

## 类别与实例数

| ID | 中文 | 类别名 | 训练实例 | 验证实例 | 测试实例 | 合计 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 混凝土 | concrete | 33690 | 7532 | 6868 | 48090 |
| 1 | 砖块 | brick | 1590 | 242 | 257 | 2089 |
| 2 | 瓷砖 | tile | 1537 | 289 | 235 | 2061 |
| 3 | 木材 | wood | 9017 | 2145 | 2110 | 13272 |
| 4 | 石膏板 | gypsum_board | 1215 | 364 | 198 | 1777 |
| 5 | 泡沫 | foam | 953 | 237 | 142 | 1332 |
| 6 | 金属 | metal | 15941 | 3652 | 3556 | 23149 |
| 7 | 软塑料 | soft_plastic | 3819 | 885 | 791 | 5495 |
| 8 | 硬塑料 | hard_plastic | 15574 | 3451 | 3556 | 22581 |
| 9 | 纸板 | paperboard | 4026 | 915 | 911 | 5852 |
| 10 | 玻璃 | glass | 1220 | 266 | 399 | 1885 |

表中为按当前 Ultralytics class+box 去重口径计算的有效实例数，共 127583；标签原始有效行数为 127620。同一图片可以包含多个实例和多个类别，不能把实例数当图片数。unknown 不作为训练类别。

## 数据来源

| 来源前缀 | 训练图 | 验证图 | 测试图 | 合计 |
| --- | --- | --- | --- | --- |
| codd | 1874 | 398 | 388 | 2660 |
| glassdebris | 161 | 35 | 52 | 248 |
| instseg | 1721 | 389 | 391 | 2501 |

来源身份与版本证据见第 2 节。此训练集合未加入实验室图片或 E4 动作序列。

## 清理与质量检查

| 处理原因 | 排除图数 |
| --- | --- |
| annotation_or_image_requires_review | 2 |
| exact_duplicate | 1 |
| filename_group_cross_split | 94 |
| identical_pixels_with_different_labels | 8 |

排除操作只作用于新版选择，原始文件保留；逐图来源和排除原因见 image_manifest.csv、excluded_samples.csv。

完成全量图像解码、EXIF 方向、标签配对、类别范围、有限归一化坐标、polygon 点数/面积、完全重复、同图不同标签与跨集文件编号检查；复制后逐文件核对 SHA-256。新版三划分都包含全部 11 类，未发现跨划分的完全相同像素图或相同归一化文件编号。

仍有 4 张图含重复标签行，34 张图存在 loader 的 class+box 去重情况。这些标签保留原文，不擅自删改不同掩膜，统计已区分原始与有效口径。

缩略图近重复粗筛受固定背景影响，抽查发现物体摆放不同的图像也会相似，因此没有据此批量删除。**未进行逐实例人工掩膜审核，也没有足够元数据证明物体/拍摄会话级完全独立；这是可用于源域基线的自动审核版本，不是已证明跨场景泛化的最终评测集。** 所有模型须在同一新版测试集上重评，不能直接比较旧全量测试分数。



## 4. 统计解释与类别选择

实例数不等于独立物体实体数；同一实体可能在多张图片中出现。全数据原始有效标注行为 127620，按审计脚本模拟当前加载器 class+box 去重口径计数为 127583，相差 37。它是审计统计，不是已经完成训练后从每轮加载器导出的总量。34 张图存在该去重情况，4 张图包含重复标注行，这两种情况可能重叠，不能相加为 38 张问题图。

石膏板保留为 ID 4，共 1777 个有效实例，由 CODD 来源提供。实验室当前缺少石膏板，不能据此声称模型对该类完成目标域适配。统一类别编号有利于后续实验对接，但不是将缺失类别自动视为已评价。

混凝土 48090 个实例，泡沫 1332 个，约相差 36.1 倍。整体指标需结合各类 AP、样本数与失败示例解释。当前没有主动重采样、类别权重优化或类别合并；类别不平衡是需要报告的条件，而不是已解决的问题。

## 5. 硬件、软件与运行环境

| 项目 | 本轮记录 |
| --- | --- |
| 计算机 | 联想拯救者 Y7000P，Windows 11 x64 |
| CPU / RAM | 用户提供 Intel i7-14650HX / 16 GB；本次未重新读取硬件清单 |
| GPU | NVIDIA GeForce RTX 5060 Laptop GPU，8151 MiB |
| 驱动 | 582.05 |
| nvidia-smi 显示 CUDA | 13.0，指驱动支持能力，不等于本次 PyTorch 编译运行时 |
| Python | 3.14.4 |
| PyTorch | 2.12.0.dev20260408+cu128，开发版，论文需如实标注 |
| PyTorch CUDA | 12.8 |
| Ultralytics | 8.4.66；启动时提示新版本，没有因此升级 |
| 操作界面 | VS Code 集成 PowerShell 终端 |
| 环境 | dynamic-waste-kg/.venv，直接调用其 python.exe |

启动前已完成 CUDA 可用性与小规模 GPU 张量计算检查；本次记录时 GPU 瞬时状态见 snapshot.json。显存占用和利用率的瞬时值不能当作峰值显存、平均吞吐或训练时长。

## 6. 本轮配置与可复现命令

在 PowerShell 中执行的规范化命令如下。以下为记录，本文生成过程没有再次执行训练。

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts/yolo/train_yolo_seg.py --data datasets/waste11_public_nocdw_20260904_v1/data.yaml --model yolo11n-seg.pt --epochs 100 --imgsz 640 --batch 4 --device 0 --workers 2 --patience 100 --project outputs/yolo_runs/waste11_public_nocdw --name yolo11n_seg_baseline_seed0
```

| 配置项 | args.yaml 记录 | 解释 |
| --- | --- | --- |
| task / model | segment / yolo11n-seg.pt | 原版实例分割 nano 模型 |
| epochs / imgsz / batch | 100 / 640 / 4 | 计划最大轮数、输入尺度、每批图片数 |
| device / workers | 0 / 2 | 单 GPU、数据加载进程配置 |
| seed / deterministic | 0 / true | 固定种子与确定性请求；不保证跨平台逐位一致 |
| pretrained / resume | true / false | 预训练初始化，非旧实验断点续训 |
| optimizer | auto | 由版本实现选择实际优化器 |
| lr0 / lrf | 0.01 / 0.01 | 配置值；auto 可能覆盖初始学习率 |
| momentum / weight_decay | 0.937 / 0.0005 | 配置值；实际参数组需以运行日志为准 |
| nbs | 64 | 框架名义 batch，涉及梯度累积/权重衰减处理，不应把物理 batch 写成 64 |
| warmup_epochs | 3.0 | 预热配置 |
| amp / cache | true / false | 请求混合精度，不启用 RAM 图片缓存 |
| patience / close_mosaic | 100 / 10 | 早停耐心值，计划最后 10 轮关闭 Mosaic |
| mask_ratio / overlap_mask | 4 / true | 分割标签/掩膜处理设置 |
| val / split / plots | true / val / true | 训练验证使用 val，生成诊断图 |
| max_det / iou | 300 / 0.7 | 预测后处理配置，iou 不是 AP50–95 的评价阈值范围 |

**优化器待核实：**实际配置为 auto。当前本地 trainer.py 具有依据估算迭代数选择 MuSGD 或 AdamW 的分支，不能凭经验把该次运行写作 SGD，也不能将 args.yaml 的 lr0 当作最终生效学习率。需要保留启动终端中 optimizer 行，以及 results.csv 学习率列；必要时训练结束后查看检查点中的优化器状态。本文不据源码分支反推已实际执行结果。

增强配置为 hsv_h=0.015、hsv_s=0.7、hsv_v=0.4、translate=0.1、scale=0.5、fliplr=0.5、mosaic=1.0；degrees/shear/perspective/flipud=0，mixup/copy_paste/cutmix=0。不能将这个基线称为“无增强训练”。args.yaml 还包含跨任务通用字段，如 auto_augment 和 erasing，不能只因字段存在就声称实例分割启用了 RandAugment 或随机擦除。本轮没有引入 Albumentations 强颜色抖动或新的背景替换方法。

## 7. 启动过程与当前状态

1. 用户在 VS Code 终端进入知识图谱子项目目录。
2. 单独运行 python.exe 后进入 >>> 交互模式，将 PowerShell 命令贴入其中触发 SyntaxError；此时未启动训练，属于终端操作问题。
3. 使用 exit() 返回 PowerShell，执行包含脚本与参数的完整命令。
4. 终端显示 Ultralytics 8.4.66、Python 3.14.4、Torch CUDA 构建和 CUDA:0 RTX 5060，确认进入 GPU 训练初始化。
5. 日志显示 nc=80 被 nc=11 覆盖，这是预训练输出类别适配，并非错误。
6. 相对 project 路径被框架拼接到默认 runs/segment；实际输出位置以下方 save_dir 为准。

实际运行目录：`C:\Users\12279\Documents\multiagent\runs\segment\outputs\yolo_runs\waste11_public_nocdw\yolo11n_seg_baseline_seed0`。

快照读取到 results.csv 的 1 条数据行，epoch=1，确认至少完成第 1 轮训练与验证；尚未据此判定全部训练完成。

| 第 1 轮中间指标 | 记录值 |
| --- | --- |
| train/box_loss | 0.90234 |
| train/seg_loss | 1.49567 |
| train/cls_loss | 2.52475 |
| train/dfl_loss | 0.97786 |
| 验证 Mask precision / recall | 0.45546 / 0.55230 |
| 验证 Mask mAP50 / mAP50–95 | 0.50983 / 0.37220 |
| 验证 Box mAP50 / mAP50–95 | 0.51815 / 0.42209 |
| lr/pg0、pg1、pg2 | 均为 0.000222097 |
| results.csv 的 time 字段 | 211.264 秒，按原始字段留存，不据此预测总训练时长 |

以上仅为第 1 轮验证中间值，不是最佳权重表现，不是测试集成绩，也不是迁移性能。学习率处于预热阶段，不能据此写成全程固定学习率。

训练完成时间、实际轮数、最优轮次、训练总时长、峰值显存、最优验证指标和独立测试指标目前均不填写估计值。GPU 活动仅为瞬时观察，也可能受其他程序影响。记录不会自动更新，后续应追加新的带时间戳结果记录。

## 8. 实验室适配安排与最小研究设计（尚未执行）

实验室候选池为 waste11_lab_candidates_20260904，239 张、57 个文件名原始编号，实际 10 类目标，无石膏板。已有 19 个编号跨原 train/valid，37 对跨集近重复候选。57 个编号不能直接当作 57 个独立会话；239 张也不能当作 239 张未增强独立采集图。该池没有直接训练用 data.yaml。

下一步先恢复未增强原图，按物体、拍摄会话/视频分组，并核对与 E4 图像的关系。再固定独立实验室测试集和适配训练/验证池。所有增强仅在训练池内进行，划分先于增强。未参与模型调整的实验室测试集用于最终目标域评价。

| 实验条件 | 公开数据训练 | 实验室标注参与 | 回答的问题 |
| --- | --- | --- | --- |
| B0：本轮原版基线 | 同一公开数据版本 | 不参与 | 原模型的源域表现与待测零样本目标域表现 |
| M0：后续改进模型 | 与 B0 相同 | 不参与 | 改进是否改变跨域直接测试表现 |
| Bk：原版适配基线 | 从 B0 起点适配 | 固定 k 张未增强训练图 | 原模型在少量标注下的适配能力 |
| Mk：改进模型适配 | 从 M0 起点适配 | 与 Bk 完全相同的图 | 相同标注预算下改进是否有效 |

为保持工作量可控，可先选择两个非零标注预算，具体 k 在有效独立原图数确认后决定；本文件不预设实际完成的预算。不同预算尽量用嵌套子集，统计标注预算时按原图计算，不按增强导出文件数计算。适配阶段优化器、轮数、选模方式和是否混入公开图需先固定，再对 Bk/Mk 一致执行。

两模型在同一 k 和测试集上的 ΔAP_mask = AP_mask(Mk) − AP_mask(Bk)，用于量化相同标注量下的差异。若声称标注效率，还需展示多个预算点或达到预设性能所需标签量；只有一个预算点不能完整证明学习效率曲线。若声称减少背景与光照依赖，应补充可解释的背景/光照分组或受控扰动评价，而不能仅用整体 AP 上升推断机制。

## 9. 结果报告与论文表格占位

主要终点建议为实例掩膜 mAP50–95，同时报告掩膜 mAP50、逐类 AP、精确率和召回率；检测框指标作为辅助。源域和实验室结果分表报告。当前训练验证使用 val，不等于已经评价 test。

| 指标 | 源域验证集 | 源域独立测试集 | 实验室独立测试集 |
| --- | --- | --- | --- |
| Mask mAP50–95 | 待训练记录 | 待最终评价 | 待建立独立划分并评价 |
| Mask mAP50 | 待训练记录 | 待最终评价 | 待评价 |
| 每类 Mask AP | 待导出 | 待导出 | 仅对有目标域支持的类解释 |
| 实际训练轮数/最优轮次 | 待记录 | 不适用 | 适配实验另记 |

实验室没有石膏板时，主文应明确哪些类别有测试支持，并说明宏平均的类别集合；如比较 10 个共有类，应在所有被比较模型上统一评价集合，不能用源域 11 类平均直接相减来声称跨域性能差。单一 seed=0 的运行不能支持稳定性或统计显著性；后续预算允许时，对主要比较增加多个种子，报告均值和离散程度。

不能将旧数据测试分数与新数据测试分数直接作模型改进对照。训练耗时或显存若用于效率比较，需要固定硬件、batch、输入大小、计时边界和推理预热方式；本轮未测量的效率指标留空。

## 10. 可用于论文方法部分的中文草稿

### 10.1 数据构建与质量控制

本研究基于 CODD、Instance Segmentation 和 Glass Debris 三个来源构建建筑废弃物实例分割集合。CODD 具有可核验的数据发布页及配套论文；Instance Segmentation 的本地 COCO 导出可核验，其与候选公开来源 ReCoDeWaste 的对应关系仍需最终确认。经标签格式检查、类别统一和重复风险处理，最终集合包含 5409 张图像及 11 个类别。按照审计脚本模拟的加载器去重口径，共计 127583 个有效标注实例。当前 concrete 标签包含从 aggregate 映射的目标，类别解释需考虑不同来源的语义范围。

训练、验证和测试集分别包含 3756、822 和 831 张图像，占总量的 69.44%、15.20% 和 15.36%。构建过程保留原有划分归属，并对跨划分同名来源编号及完全重复图像实施保守排除。所有图像经过解码、标签格式与复制哈希检查。上述检查降低了已识别的重复风险，但由于拍摄会话和物体身份元数据不完整，尚不能据此保证会话级独立性。数据来源的正式引用需在投稿前补齐。

### 10.2 基线模型与训练设置

本研究选用原版 YOLO11n 实例分割模型建立源域基线，以本地 COCO 预训练权重初始化，并将输出类别数调整为 11。训练配置为输入尺度 640、批量大小 4、最大训练轮数 100，使用单张 NVIDIA GeForce RTX 5060 Laptop GPU。实现环境为 Windows 11、Python 3.14.4、PyTorch 2.12.0.dev20260408+cu128 和 Ultralytics 8.4.66。随机种子设为 0，并启用混合精度请求与确定性设置。当前实验采用自动优化器选择，实际优化器与生效学习率待运行日志确认后补入正式方法部分。

基线保留默认 HSV 扰动、平移缩放、水平翻转和 Mosaic 配置，未添加研究设计的 MixUp、Copy-Paste 或额外强颜色增强。验证集用于训练过程中的模型选择，独立测试集用于最终评价。本轮源域训练不使用实验室图像，从而为后续少量实验室标注适配实验保留清晰的数据使用边界。训练尚未完成，本文不报告最终性能结果。

### 10.3 后续研究动机（计划表述）

公开来源图像与实验室采集图像可能在背景、光照和物体呈现方式上存在差异。本研究拟在固定源域数据和目标域评价集合的条件下，比较原版模型与改进模型在零目标域标注和少量目标域标注条件下的实例分割表现，以评估其适配需求。该设计将模型改进与目标域数据使用分开比较，避免将增加实验室标注带来的收益全部归因于模型结构。

## 11. English methods draft

We assembled a source-domain instance segmentation dataset from CODD, a locally available Instance Segmentation export, and Glass Debris. The CODD release and companion paper were verified. ReCoDeWaste is a candidate provenance match for the local segmentation export, pending direct archive-level confirmation. The resulting dataset contains 5,409 images, divided into 3,756 training, 822 validation, and 831 test images. The unified annotation scheme contains 11 labels. The current concrete label also receives objects originally labeled aggregate; this mapping requires explicit consideration when interpreting class-level performance.

The baseline uses the original YOLO11n segmentation architecture initialized with locally available COCO-pretrained weights. Training is configured for 100 epochs at an input size of 640 and a batch size of four on one NVIDIA GeForce RTX 5060 Laptop GPU. The configuration uses seed 0, automatic mixed precision, and the framework's automatic optimizer selection. The effective optimizer and learning rate will be documented from the runtime record. Laboratory images are excluded from source-domain training and reserved for a separately partitioned adaptation study. Training is ongoing or not yet verified complete; no final performance claim is made here.

These checks address identified image-level duplication risks but do not establish object- or session-level independence. The proposed adaptation study will therefore use separately grouped laboratory images. Improvements in robustness, annotation efficiency, or robotic grasping performance have not yet been demonstrated.

## 12. 证据索引、续写要求与复现边界

当前快照：`C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg\artifacts\training_records\20260904T112846+0800`。其中 snapshot.json 保存时间、文件清单、文件哈希、初始化权重哈希、GPU 瞬时状态和 Git HEAD；args.yaml 保存启动配置；其他 CSV 和脚本副本保存本次数据统计与构建逻辑。源数据逐图来源及哈希仍见数据集 manifest.json、image_manifest.csv 和 excluded_samples.csv。

Git HEAD：`acac6007633dbf6ef488b977ad131a7abf6fd985`。工作区含未提交修改，因此该提交本身不足以复现当前工作区；训练入口和数据构建脚本已另存快照。本文没有复制运行中的权重，也没有重新启动训练、改动数据或修改训练配置。

后续应追加：完整终端输出中的实际 optimizer 行、第一轮/最后一轮状态、训练完成时间、最终 results.csv、best.pt/last.pt 哈希、最优权重选择依据、逐类验证与测试输出，以及新增目标域分组清单。文件修改时间只用于证据清单，不替代训练开始时间；中断时应记录恢复检查点与恢复命令，避免把重启误记为续训。

论文事实检查：不能写排除泄漏已彻底完成；不能写 239 张实验室图均为独立原图；不能写 auto=SGD；不能写默认基线无增强；不能写已提升迁移效率；不能写已验证机械臂抓取。上述内容均需要独立证据。

写作修订说明：保留实例分割与工程应用之间的边界；将训练配置与生效运行参数分开；将已完成的数据构建、启动记录和计划实验分开；以逐类支持和固定测试集约束性能比较。
