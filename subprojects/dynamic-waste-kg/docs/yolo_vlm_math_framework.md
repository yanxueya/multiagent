# YOLO/VLM 有符号一致性与融合

> **历史数学框架。** 本文对应`signed_attributes_v2`属性一致性实验，不是当前纯Qwen Top-1一致主线。当前公式、阈值和采用规则见[当前统一逻辑](vlm_system_logic_zh.md)与[三阈值完整说明](../paper_experiments/docs/three_threshold_selection_complete_20260924_zh.md)。本文中的\(S_i\)、\(F_i\)、`alpha`和`T_f`不进入当前系统。

本文只定义历史`signed_attributes_v2`数学接口。当前运行主线见[YOLO—Qwen—KG统一逻辑](vlm_system_logic_zh.md)，完整历史KG原型表见[五字段有符号视觉一致性](../paper_experiments/docs/signed_consistency_v1_zh.md)。

对实例i，YOLO输出：

```text
D_i = {B_i, M_i, c_i, C_i}
```

其中B为边界框，M为实例mask，c为Top-1类别假设，C属于[0,1]为YOLO置信度。VLM不接收c或C，只输出五字段属性值`a_ij`、可观察程度`o_ij∈{0,.5,1}`和文本证据。

KG为类别k、字段j保存支持集合`A+_kj`和冲突集合`A-_kj`，且二者不相交。定义：

```text
r_kj =  1, a_ij ∈ A+_kj
r_kj = -1, a_ij ∈ A-_kj
r_kj =  0, otherwise
```

只对YOLO假设`k=c_i`计算：

```text
S_i = sum_j(o_ij*r_kj) / sum_j(o_ij)
```

若`sum(o)=0`，S未定义并进入人工复核。可观察但中性的字段以r=0计入分母；不可观察字段不进入分母。S属于[-1,1]，表示已观察属性的平均支持方向。

为与C放在同一数值区间，定义`S'_i=(S_i+1)/2`，第一版取`alpha=.5`：

```text
F_i = alpha*C_i + (1-alpha)*S'_i
```

该映射只完成量纲范围统一。S=0映射为.5并不表示50%正确，F也不是后验概率。最终阈值`T_f`需要在validation选择；当前代码`.55`为可运行初值。三路由阈值与T_f、alpha都必须在独立测试前冻结并公开。

程序必须同时输出S的分子、分母和逐字段关系。原因是单个可见支持属性也能得到S=1，正负抵消与全部中性也都能得到S=0。只有保留这些量，结果才可解释。

新路径不使用颜色、deformation、专门结构线索、属性权重、固定三条件、11类argmax或旧Vic。历史实验仍可复现，但不得与本版配置混用。
