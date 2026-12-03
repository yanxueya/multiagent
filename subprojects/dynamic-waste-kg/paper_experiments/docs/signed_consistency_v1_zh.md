# 当前主线：五字段有符号视觉一致性

更新日期：2026-09-10。本文是当前 VLM—Python—KG 视觉语义契约。旧七属性、结构线索、固定三条件及11类排名方案均为历史探索，不再指导新实验。

## 1. 固定处理链

YOLO11-seg 对实例 i 输出 D_i={B_i,M_i,c_i,C_i}。三阈值暂定 Tp=.05、Tr=.30、Ta=.85：低于Tp过滤；Tp至Tr保留为低置信候选并转人工；Tr至Ta为主要VLM复核区间；不属于强制复核类别且不低于Ta时直接接受。glass与gypsum_board强制复核是独立安全策略，实验启用时必须明示。

VLM接收同范围双图：图1为无标记裁剪，图2以洋红轮廓或矩形定位同一目标。属性从图1读取，图2只定位。提示词不提供YOLO类别、置信度或KG原型。VLM只输出结构化视觉证据。

Python仅针对YOLO假设c_i读取KG的支持与冲突集合，计算一致性S_i，再计算融合分数F_i。本版不比较11类最高分，不自动把类别改成另一类。一致性不足表示原假设未获充分支持，进入review_required；不等同于已经证明材料类别错误。

## 2. 唯一词表

VLM输出、Python校验、WasteCategory视觉原型严格共用以下五个字段：

|字段|合法值（均另允许unknown）|
|---|---|
|transparency|transparent, translucent, opaque|
|glossiness|high, medium, low|
|surface_texture|smooth, rough, granular, porous, fibrous, layered, wrinkled|
|edge_shape|sharp, angular, regular, rounded, irregular, torn|
|shape_hint|block_like, slab_like, sheet_like, shard_like, film_like, rod_like, irregular_fragment|

颜色已删除；静态图不能可靠直接测得的刚性、柔性、脆性和受压状态也已删除。原专门结构线索不进入本版接口。原则上可见但当前图片看不清的字段仍保留，输出unknown。

每项格式为[value, observability, evidence]。observability o_j只允许1、0.5、0：清晰可见、部分可见但可判断、不可可靠判断。它不是正确率。value=unknown当且仅当o_j=0。evidence是不超过30字的直接可见依据。

## 3. KG视觉原型

WasteCategory保存visual_prototype（support）和visual_conflicts（conflict），二者使用同一五字段词表且同字段不得重叠。未列入任何集合的值为neutral。原型是MVP专家知识种子，待开发样本验证，不是材料物理定律。

|类别|transparency|glossiness|surface_texture|edge_shape|shape_hint|
|---|---|---|---|---|---|
|concrete|opaque|low|rough, granular|irregular, angular|irregular_fragment, block_like|
|brick|opaque|low|rough, granular|angular, regular, irregular|block_like, irregular_fragment|
|tile|opaque|medium, low|smooth|sharp, angular|slab_like, shard_like|
|wood|opaque|low, medium|fibrous, rough|regular, irregular|slab_like, rod_like|
|gypsum_board|opaque|low|smooth, layered|regular, torn|slab_like, sheet_like|
|foam|opaque|low|porous|irregular, rounded|block_like, irregular_fragment|
|metal|opaque|high, medium|smooth|sharp, regular, irregular|sheet_like, rod_like, irregular_fragment|
|soft_plastic|neutral|neutral|smooth, wrinkled|torn, irregular|film_like, sheet_like|
|hard_plastic|neutral|high, medium|smooth|regular, rounded, irregular|block_like, rod_like, irregular_fragment|
|paperboard|opaque|low|layered, rough|regular, torn|sheet_like, slab_like|
|glass|transparent, translucent|high|smooth|sharp, irregular|shard_like, sheet_like|

软塑料透明性和光泽、硬塑料透明性可以覆盖该字段全部或几乎全部词表，若全部列为support会产生恒定加分，所以评分知识中留空为neutral。类别原型允许重叠，不为了区分类别编造视觉差异。

首轮冲突表保持稀疏：brick的transparent、fibrous/wrinkled、torn、film_like，以及paperboard的transparent。其他未列值全部中性。冲突项后续只能依据开发样本修订，并建立新知识版本。

## 4. 一致性与融合

对YOLO类别k和属性j，若值属于support则r_kj=+1；属于conflict则r_kj=-1；其他情况r_kj=0。定义：

S_k = sum_j(o_j r_kj) / sum_j(o_j)。

分母为所有可观察字段的o之和，包括可见但中性的字段；不可观察字段不进入。分母为0时S_k=null并转人工。S_k属于[-1,1]，表示已观察证据对YOLO类别假设的平均支持方向，不是分类正确概率。单个可观察支持项也可能产生S=1，因此必须同时保存分母、分子和逐项贡献。

映射S'_k=(S_k+1)/2后，第一版融合为F_i=.5C_i+.5S'_k。S=0映射为.5仅是量表中点，不表示50%正确。当前运行策略中的最终接受阈值T_f=.55仍是暂定工程值，必须在validation上与三路由阈值共同冻结；测试集只作最终评价。

## 5. 代码与版本状态

- VLM协议：signed_attributes_v2。
- KG知识：signed_visual_v2_five_fields。
- 当前提示词：attribute_system_signed_v2.txt与attribute_user_signed_v2.txt。
- Python严格拒绝额外字段、非法词、0.25等非法可观察值、unknown与0不一致以及support/conflict重叠。
- 新协议已完成3个预选目标的首次真实GLM调用：3/3一次返回严格合法JSON。逐项结果与融合诊断见[signed_attribute_smoke3_20260910_zh.md](signed_attribute_smoke3_20260910_zh.md)。该小试暴露出暂定`alpha=.5、T_f=.55`下高置信YOLO会压过弱语义证据，因此两项融合参数尚未冻结。旧`attribute_evidence_flat_v1_3`结果仍只作历史证据，不能改名或转换成新协议结果。

运行输出同时保留YOLO类别、置信度、五项VLM证据、逐项关系、S的分子和分母、S、alpha、T_f和F，确保结果可追溯。KG提供原型和状态，Python执行匹配与数值计算；分类性能改善不能全部归因于图数据库。
