# 软硬塑料与石膏板训练标签边界审计

## 人工更正对十例结论的影响

用户复核确认：A01为hard_plastic，A05为paperboard且YOLO正确，A06为paperboard且VLM正确，A09为wood且YOLO正确；A07为弯曲管材导致的软硬塑料边界问题，按当前来源定义暂归hard_plastic。原始数据标签和模型响应不覆盖，人工裁决单独保存在`human_adjudication_20260915.json`。

按上述裁决重算，YOLO为5/10；GLM为5/10，纠正3、改坏3、自动替换净收益0；Qwen为6/10，纠正4、改坏3、净收益+1。该批仍是人为平衡压力测试，不是总体准确率。人工更正改变了模型排序，证明未经审核的公开标签不适合直接充当VLM复核金标准。

## 软塑料与硬塑料应如何划分

候选上游ReCoDeWaste将hard plastic定义为HDPE类固体，包括管件、导管、胶黏剂容器、包装容器及其他实体物件；soft plastic定义为LDPE类袋、包裹膜、柔性包装和薄膜。配套论文也将HPL对应HDPE、SPL对应LDPE。由于本地Roboflow导出的上游身份尚未用文件哈希最终确认，本文将其作为高度匹配的类别语义依据，而不冒充本地文件来源证明。

本项目用于RGB标注和复核的可操作定义应收敛为：

- `hard_plastic`：正常放置时能基本保持自身三维形状的刚性或半刚性塑料制品，如瓶/桶/盒壳体、实体片件、PVC/HDPE管和导管。管子可以整体弯曲；只要它仍是有稳定壁厚和截面的成型管件，不因弯曲自动变成soft plastic。
- `soft_plastic`：依靠支撑物决定形状、容易折叠起皱的薄膜型塑料，如塑料袋、包装膜、薄包裹片。关键视觉证据是薄膜、褶皱、折叠和局部透叠，而不是“曲线形状”。
- `ambiguous_plastic`：只有RGB且看不到壁厚、截面或受力响应时，不能可靠从聚合物密度判断软硬。训练标签仍必须二选一时按物体形态和原来源定义处理；VLM复核则应允许ambiguous，不强行改类。

A07为弯曲管/导管。其弯曲是整体几何状态，不能作为soft plastic的充分证据；按ReCoDeWaste将conduits列入hard plastic的口径，应暂保留hard_plastic。当前提示词把`flexible-looking`与soft plastic关联过强，容易把弯管误判为软塑料，应改成只有明显薄膜/袋/包装膜证据才支持soft plastic。

## 训练样本检查结果

新可辨认训练集中，soft_plastic有1535个实例，抽取的12个大实例全部来自instseg，主要是透明/半透明袋和包装膜，类别形态基本一致。

hard_plastic有3002个实例。本次分别抽取6个CODD和6个instseg实例：CODD样本以刚性容器、圆形塑料件和厚片为主；instseg包含管材、板片、圆盘，但`hard_plastic_08`的掩膜明显覆盖透明塑料袋，疑似错标或重叠实例标注。这证明hard_plastic内部存在来源差异和至少一个直接可见的标签异常。

图册：

- `artifacts/material_boundary_review_20260915/soft_plastic_train_gallery.jpg`
- `artifacts/material_boundary_review_20260915/hard_plastic_train_gallery.jpg`
- `artifacts/material_boundary_review_20260915/review_items.csv`

## 为什么VLM频繁输出gypsum_board

新训练集中gypsum_board有1215个训练实例，全部来自CODD。本次12个大实例显示：部分样本能看到白色/粉状芯层和表面覆层，但大量样本只显示平整的棕色、灰色或白色板面。仅凭正面视角，它们与paperboard、涂层木板或塑料板缺少稳定可见差异。

当前类别描述以“board fragment”和“sheet-like facing”为开头，覆盖范围过宽。模型看到A05白色板片、A06棕色纸板、A09平板木材时，都容易被通用的“板状”语义吸引；而真正具有诊断意义的是破损边缘处的白色/灰白石膏芯、粉化断口以及纸面—芯层夹层结构。训练图中这些特征又并非总能看到，因此VLM不应在缺少诊断证据时强判gypsum_board。

建议将复核规则改为：`gypsum_board`只有在可见石膏芯或明确纸面—芯层结构时才能返回`supported`；只有板状、平面或白/棕色表面时必须返回`ambiguous`，不能依靠颜色和板状外形支持石膏板。paperboard需要纸纤维、瓦楞、折痕或撕裂纸边；wood需要木纹、层板纹理或木质破口。该调整是收紧支持条件，不增加新类别或融合公式。

石膏板图册：`artifacts/material_boundary_review_20260915/gypsum_board_train_gallery.jpg`。

## 对数据和后续实验的决定

1. 暂不批量改写软硬塑料标签；先对图册和A07进行人工确认，并把明显塑料袋错标列入修正清单。
2. 不再用未审核的dataset label直接统计VLM“纠错率”；开发候选至少需要人工类别裁决。
3. VLM仍只用于中置信候选复核，`supported gypsum_board`必须有诊断性截面证据；否则输出ambiguous。
4. CODD的`pipes -> hard_plastic`与`plastic -> hard_plastic`属于项目映射。前者与当前管件规则一致，后者可能把来源中未细分的柔性塑料一并并入，必须作为数据语义限制披露。

