# 公开数据来源核验与类别映射说明

> **历史来源核验记录。** 本文表中的 `3756/822/831` 和 `aggregate -> concrete` 是2026-09-04旧划分、旧11类映射；它们仍可用于追溯来源，但不是当前训练入口。当前正式数据采用序列隔离的 `3774/797/838` 划分，并将 `concrete + brick + InstSeg aggregate` 统一为 `mineral_aggregate`。当前口径见[完整标注10类公开数据](waste10_public_full_seqsplit_20260922_zh.md)与[类别迁移说明](waste10_mineral_migration_20260921_zh.md)。

## 数据来源核验（2026-09-04）

### CODD：已核实公开发布信息

正式名称为 Construction and Demolition Waste Object Detection Dataset (CODD)。Mendeley Data version 3 发布于 2023-12-05，DOI 为 10.17632/wds85kt64j.3，许可为 CC BY 4.0。原发布集合包含 3129 张 RGB 图像、16545 个标注目标，提供 XML 中的检测框与多边形坐标；本研究采用经类别映射和筛选后的 2660 张，不是直接沿用完整官方基准。原发布版本和本机文件尚未逐文件比对，因此 version 3 是已核实的公开版本，不作为本地下载版本的确定断言。[官方数据页](https://data.mendeley.com/datasets/wds85kt64j/3)

配套论文：Demetriou, D., Mavromatidis, P., Petrou, M. F., & Nicolaides, D. (2024). CODD: A benchmark dataset for the automated sorting of construction and demolition waste. Waste Management, 178, 35–45. DOI: 10.1016/j.wasman.2024.02.017。该研究同时面向检测框和实例分割任务。[论文发布页](https://www.sciencedirect.com/science/article/pii/S0956053X24001028)

### Instance Segmentation：本地导出已核实，公开身份有待最终对应

本地原始目录为 D:/可能有用的data/有用1. Instance Segmentation，train/valid/test 下均有 _annotations.coco.json。元数据记载 Roboflow 导出日期 2023-10-22、version 字段 1、CC BY 4.0；但 url 为 undefined 占位链接，contributor 为空，不能用该字段确定具体公开项目和发布者。version=1 也不能自动当作上游研究数据版本。

实际物体类别为 aggregate、cardboard、hard plastic、metal、soft plastic、timber。当前公开来源中，Prasad 与 Arashpour 的 ReCoDeWaste 发布页给出的六类定义与此一致，并提供实例分割下载入口。因此它是高度匹配的候选来源。作者仓库及本机另存的 ReCoDeWaste README 指向同一下载目录；但未完成下载包目录或图像哈希对应，暂不把 Instance Segmentation 与 ReCoDeWaste 写作已无疑义的同一版本。[作者仓库](https://github.com/prasadvineetv/ReCoDeWaste-Dataset)；[作者提供的数据入口](https://drive.google.com/drive/folders/1pBxoNtKkntYypRH1MG5GkSPncGJ86nF5)

作者仓库建议引用：Prasad, V., & Arashpour, M. (2025). Enhancing sorting efficiency in cluttered construction and demolition waste streams via boundary-guided grasp detection. Waste Management, 207, 115123. DOI: 10.1016/j.wasman.2025.115123。该条先作为来源核对候选，不直接替代本地数据来源证明。

本轮仅使用本地 RGB 图像与实例标签；不能因为候选上游支持 RGB-D 和抓取标注，就写成本轮使用了深度或抓取监督。

### 历史类别语义及后续修正

2026-09-04版本曾将 aggregate 映射为 concrete；后续审计确认 ReCoDeWaste/InstSeg 的 aggregates 包含多种矿物性材料，因此当前10类版本已将 `aggregate`、`concrete` 和 `brick` 统一映射为 `mineral_aggregate`。`cardboard -> paperboard`、`timber -> wood`、`hard plastic -> hard_plastic`、`soft plastic -> soft_plastic`，metal 同名。正式论文不能把 InstSeg 的 aggregate 写成纯混凝土真值。

CODD 的 pipes → hard_plastic 同样来自当前映射代码，不是证明所有管材都属于硬塑料；其余原始类别的处理应按源码和原标注说明。原始标签转换代码还包含缺少 polygon 时退回矩形框的分支，目前未量化其实际触发次数，不能宣称所有保留标签都已确认是精确物体轮廓。

### 本研究最终使用的数据

| 来源标识 | 训练 | 验证 | 测试 | 合计 |
| --- | ---: | ---: | ---: | ---: |
| CODD | 1874 | 398 | 388 | 2660 |
| Instance Segmentation | 1721 | 389 | 391 | 2501 |
| Glass Debris | 161 | 35 | 52 | 248 |
| 合计 | 3756 | 822 | 831 | 5409 |

来源名称与论文引用是来源层信息，表中数量则来自本地发布清单；二者不能互相替代。Glass Debris 延续既有来源说明，本次没有重新核实其公开发布页。

本地原始 Instance Segmentation 数量：

- train: 1784 张，72089 条原始 annotation。
- valid: 500 张，25438 条原始 annotation。
- test: 221 张，13103 条原始 annotation。
