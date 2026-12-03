# AEI论文全部图件、数据与绘图程序

整理基准：2026-11-03桌面《AEI1023_中文完善稿.docx》，并纳入之后确认的可编辑框架、候选机制、历史节点缩小版、彩色掩膜、阈值组合和资源分布图。本次只整理图件包，**没有改写Word，没有新增模型推理或API调用**。

## 先打开什么

1. 双击 **`打开图件总览.html`**：本地浏览全部23个索引图件/版本，可点开高清图、SVG、PDF、程序和数据目录。无需服务器、网络或Docker。
2. 打开 **`图件总索引.md`**：查询图号、文内位置、推荐状态、数据和程序。
3. 打开 **`manuscript_figure_mapping.csv`**：核对Word中24张嵌图分别对应哪个新版，哪些属于旧阈值或历史示意。
4. 打开 **`数据口径与公式.md`**：查看每个实验的分子、分母和评价边界。

P01–P16等编号只用于归档检索，**不是重新给论文图编号**。P04b、P04c等是同主题不同展示方式，不建议全部重复放正文。

## 目录

```text
AEI_all_figures_20261103/
  README.md
  打开图件总览.html
  图件总索引.md
  figure_catalog.csv / .json           图—程序—数据逐一对应
  manuscript_figure_mapping.csv        Word的24张嵌图与新版的对应
  数据口径与公式.md
  data_catalog.csv                    数据文件实际字段、行数及校验值
  modules/
    01_framework/                     最新参考构图的框架图和YOLO机制图
    02_thresholds/                    三阈值开发、组合比较、计数解释
    03_quantitative/                  ABC、Test400、同图、归因和API汇总
    04_selected/                      缩小历史节点、双轴图、API分布等
    05_color_masks/                   I026/I045三方法彩色掩膜与原图
    06_execution_contract/            已校核事件驱动执行扩展图
    07_manuscript_support/            原稿支持图、221项风险、RGB、UI
    08_risk_retention/                Val/Test四联风险与正确保留图
    09_kg_network/                    图谱实体、关系与节点属性展示
  manuscript_snapshot/
    embedded/                         从当前Word无损提取的24张原图
    inventory.json                    原图摘要及文内位置
    contact_*.jpg                     当前Word图片缩略总览
  alternatives/                       公开域阈值旧版式，保留但不默认重绘
  previews/                           本包22项图件缩略总览
  verification/                       重绘日志与数值校核记录
  run_all.py / 重绘全部图.ps1
  requirements.txt / environment_used.json
  source_copy_manifest.json            复制来源、原始摘要
  SHA256SUMS.json                      当前包文件摘要
  tools/                              归档与校核工具，普通重绘无需运行
```

每个模块内保留数据、程序和输出的原有相对目录，便于独立修改。少量共同数据在模块间重复保存，是为了避免拆分后失去依赖；索引明确各自用途，不把重复数据当成独立样本。

## 哪些数据已经打包

- 三阈值：公开val入口曲线、原700项开发面板、阈值组合计数与选定工作点。
- 独立测试：Test400逐候选记录，包含置信度、定位判定、正误和接受状态。
- 同60图：1566逐候选记录、221项实际复核标志与结果、方法间汇总计数。
- API：281条逐请求耗时与Token记录，以及60张原图的汇总记录。
- 图像实例：I026/I045原图、框与掩膜多边形、类别、置信度、VLM判断和采用结果。
- KG：示意回放状态快照、受控连续状态记录、真实RGB案例素材、实际UI截图。
- ABC：冻结的两域Mask mAP50–95汇总值。

这是一份**论文作图可复现包**，不是完整训练数据和模型发布包。ABC图基于冻结汇总值重绘；从头重算mAP仍需模型、数据集和原评估流程。截图原始像素可重排，但未声称能从截图恢复原前端全部控件。

## 一键重绘

在本文件夹运行：

```powershell
python -X utf8 run_all.py
```

本机建议明确使用项目已有环境：

```powershell
& 'C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg\.venv\Scripts\python.exe' -X utf8 .\run_all.py
```

只重画指定模块，例如阈值与风险：

```powershell
python -X utf8 run_all.py --modules 02_thresholds,08_risk_retention
```

或查看任务：`python run_all.py --list`。

默认顺序执行以控制内存；不需要GPU、模型权重、API Key或访问E盘。依赖是matplotlib、numpy、Pillow和opencv-python；已安装版本见environment_used.json。字体推荐Microsoft YaHei及DejaVu Sans；Windows专有字体路径需要在其他操作系统上替换。

`tools/inventory.py`和`tools/assemble.py`记录本次整理方法，包含原工作区路径，不是独立重绘入口。部分原模块中`extract_sources.py`之类的脚本也仅用于从原项目重新抽取数据，**不在run_all.py调用清单里**。完整重绘使用包内冻结副本。

## 版本与证据边界

- 当前阈值是0.02/0.40/0.80。Word内仍出现0.05/0.30/0.85、0.10/0.20/0.80等历史示意，均保留在原图快照并明确标旧，未作为最终数据依据。
- 三阈值开发、独立Test400和同60图实验分开。60图与Test400有13图、23候选重合，不合并成独立样本总量。
- VLM只确认YOLO类别，不改类、不修复掩膜；复核失败或分歧进入待复核。黄色轮廓标记被暂缓对象，不代表自动输出新的正确类别。
- 条件定位有效集合的高精度，不等于完整自然候选总体同样高精度。GT匹配是离线评价依据，不是在线可用门控。
- 人工移除、软件回放、知识图谱界面和真实机器人执行是不同证据类型。
- 旧截图或参考图找不到独立生成源码时，只保留原图并指向当前替代图；不伪造“原图可完全复现”的声明。
- 归档校核发现P16原支持图的b/c标题与逐候选正误、接受状态相反，已在本包绘图副本中改为根据`correct`与`accepted`自动生成标题；没有修改数据或原稿。原程序的来源摘要仍保留。

## 验证

`verification/render_runs.json`记录各模块实际重绘的退出码与耗时；`verification/package_verification.json`记录数据计数、阈值、接受结果、Token总量、样本重合、文件齐全性和Word未修改校核。`SHA256SUMS.json`用于确认文件内容。

再次校核可运行：`python -X utf8 tools/verify_package.py`。修改数据或图后请重新运行相应模块与校核，再更新压缩包。
