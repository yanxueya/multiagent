# 中置信候选100项盲审指南

## 目的

本轮建立用于选择VLM复核阈值的人工验证样本。总体为新可辨认目标val中的268个候选，条件固定为`short-side@640≥64`且`0.30≤YOLO confidence<0.85`。从中按固定SHA-256顺序抽取100项，不使用YOLO类别、正确性、公开标签、类别分差或VLM结果选样。

这100项用于估计中置信候选中的真实YOLO错误、VLM可纠正数量和误伤数量。它不能代表全部图片中的检测召回率，也不使用test。

## 查看方法

打开`artifacts/medium_confidence_human_audit100_20260915/sheets/`。共25张审核表，每张4项：左侧为带洋红轮廓的完整场景，右侧为同一目标的30%扩边无标记裁剪。审核时不要打开`answer_key.json`，其中保存了YOLO类别和置信度。

建议每次完成5张sheet，即20项，避免连续审核疲劳。填写`review_form.csv`：

- `localization_valid`：Y/N，轮廓是否主要对应一个真实物体；
- `single_target`：Y/N，掩膜是否混入两个或多个物体；
- `visually_sufficient`：Y/N/U，仅凭双图是否足以判断类别；
- `human_class`：11类之一或`unknown`；
- `review_status`：`confirmed`或`uncertain`；
- `notes`：遮挡、边缘截断、标签边界等说明。

允许类别：`concrete, brick, tile, wood, gypsum_board, foam, metal, soft_plastic, hard_plastic, paperboard, glass, unknown`。

## 类别边界

- 弯曲但能保持管状截面、具有稳定壁厚的管或导管归`hard_plastic`；只有明显薄膜、袋、包装膜和柔性褶皱才归`soft_plastic`。
- 只有可见石膏芯、粉状断面或纸面—芯层结构时归`gypsum_board`；单纯板状、白色或棕色表面不足。
- 纸纤维、瓦楞、折痕或撕裂纸边支持`paperboard`；木纹、层板纹理或木质破口支持`wood`。
- 看不清或多个类别无法排除时填`unknown`并将`review_status`设为`uncertain`，不要强行分类。

## 文件

- 审核表：`artifacts/medium_confidence_human_audit100_20260915/review_form.csv`
- 25张sheet：`artifacts/medium_confidence_human_audit100_20260915/sheets/`
- 逐项双图：`artifacts/medium_confidence_human_audit100_20260915/pairs/`
- 冻结清单：`artifacts/medium_confidence_human_audit100_20260915/manifest.json`
- 隐藏答案：`artifacts/medium_confidence_human_audit100_20260915/answer_key.json`
- 生成脚本：`paper_experiments/scripts/build_medium_confidence_human_audit100.py`

审核完成后再解盲，并在val上比较YOLO、GLM和Qwen。只有规则与阈值冻结后才进入test。

