# VLM 属性词表、类别知识与保守裁决规范 v1

> **历史设计**：当前规范已由[五字段有符号视觉一致性](signed_consistency_v1_zh.md)取代。本文件中的七属性、structure_cues和组合规则不再用于新实验。

配套提示词已整理：[VLM 盲属性提取提示词 v1](attribute_prompt_v1_20260908_zh.md)。其中 target_status 为证据目标对应字段，不是业务裁决状态；仍需开发样本验收。

日期：2026-09-08。状态：可审阅设计稿，尚未替换运行代码、未调用 VLM、未标定三阈值。本文承接[科学逻辑审核](attribute_kg_logic_audit_20260908_zh.md)。所列材料外观是研究用专家启发式草案，不是材料鉴定标准，也没有经过本项目属性标注验证。

## 1. 本轮确定的范围

保持 C-60 为前端；YOLO 提供框、mask、原类别和置信度。VLM 只记录目标的可见属性，独立程序读取 KG 类别知识，形成支持情况并决定接受原类、改为另一类或转人工。KG 同时保存证据与判断历史。此阶段不增加训练，不处理深度对齐，不改变框和 mask。

本规范采用“规则支持集合”作为第一版裁决机制，一致性分数作为解释量。暂不使用融合权重 α、接受分数门槛或第一第二名分差门槛。这样保留一致性检查，同时避免同时调多个连续参数。规则的条件与观察等级仍是方法的一部分，不能宣称整个系统只有三个参数。

三阈值决定调用之前的路由；本规范决定调用之后的处理。高置信直接接受的 YOLO 对象不声称经过 KG 核验。实际运行中的特殊类别强制复核政策不得静默混入纯三阈值实验；机器人执行资格另由原有门控处理。

## 2. 属性提取契约

### 2.1 输入与输出边界

VLM 只接收既定目标裁剪及目标定位辅助图、词表和观察说明。不提供 YOLO 类别、分数、Top-3、类别原型或材料候选列表。不要求输出类别、支持哪个类别、类别概率或是否改类。

目标定位辅助图仅帮助辨认目标，颜色和纹理从未叠加的 RGB 裁剪读取。场景背景、其他物体和边界叠加线都不作为目标属性证据。裁剪不清楚、多物体无法对应、候选只是碎片区域时允许无法观察，不要求补全。

每个属性记录 `value`、`observability`、`evidence`。evidence 是简短的可见现象说明，供审计使用，不由程序再次自由文本推断类别。沿用现有 ReviewResult 作为适配载体；新输出解析后进入其属性与观察等级字段，不新建一套平行运行协议。

|observability|操作定义|v1 用途|
|---|---|---|
|high|在目标对应区域清楚可见，能指出具体外观依据|可参与规则|
|medium|有线索，但受分辨率、遮挡或反光影响|留存，不能触发自动裁决|
|low|主要是猜测或弱线索|留存，不能触发自动裁决|
|unknown|无法观察、缺失或非法值|不计证据|

high 是 VLM 的自报观察等级，不是真实正确率。缺失等级不得回退 high。属性 unknown 即使配 high 也不可用。有效字符串但 evidence 空白的记录不触发规则，记作证据描述缺失；该检查不能证明描述真实。

### 2.2 核心七维词表

保留七个标准字段，减少接口迁移。每维仅记录目标的主要可见状态；互相冲突或无法确定主状态时用 unknown。所有维度均允许 unknown。以下为新协议合法值的完整集合（另加 unknown），不能继续从语义簇自动扩展词表。

|标准字段|合法值|解释与用途|
|---|---|---|
|dominant_color|white, light_gray, gray, dark_gray, black, brown, red_brown, yellow_brown, red, yellow, green, blue, beige, mixed, colorless|仅描述颜色；colorless 表示近无色，不能代替 transparency。仅审计，不参与 v1 类别裁决|
|transparency|transparent, translucent, opaque|必须观察穿过目标材料的透光现象；从孔洞看到背景不算透明。参与支持|
|glossiness|low, medium, high|按实际高光判断，不使用含类别暗示的 metallic；参与支持|
|surface_texture|smooth, rough, powdery, granular, fibrous, porous, wrinkled, layered, grooved|参与支持。粉尘覆盖不能自动说明本体 powdery；颗粒、孔隙、层状不互相等价|
|edge_fracture|smooth_edge, sharp_edge, flat_edge, broken_edge, torn_edge, folded_edge, layered_edge|描述可见边缘；不从 flat_edge 推断切割或断裂原因。参与支持，不等于锋利程度测量|
|shape_form|block_like, thin_plate, sheet_like, film_like, irregular_chunk, rod_like, fragment|仅描述当前外形。薄片不等于柔性材料；fragment 是低区分度形态|
|contamination_hint|clean, dusty, paint_residue, soil_contaminated, oil_like, mixed_contamination|记录外观干扰，不用于识别类别；clean 是有效观察值，不能归一化成缺失|

清晰看到涂层时，记录表面颜色并注明涂层，不推断涂层下面的本体颜色。oil_like 只是外观，不确认化学成分或危险属性。力学柔硬、密度、重量、可抓取性、化学组成均不由静态 RGB 属性表断言。

### 2.3 少量结构线索

七维通用词表对多种材料会相同。为避免依靠“灰色＋粗糙”改类，增加一个固定的 `structure_cues` 属性组，仅含下列六项。每项用 present / absent / unknown，另带 observability 和 evidence。每项最多计一次，不能把同一线索拆成多票。

|字段|present 的观察含义|不能直接推出|
|---|---|---|
|parallel_grain|目标上可见连续走向或纹理条带|一定是木材；印刷仿纹也可能相似|
|corrugated_core|暴露截面可见周期性波纹夹芯与面层|一定是纸板；塑料也可能有类似结构|
|facing_core_layers|暴露截面可见薄面层包覆较厚且外观不同的芯层|芯层一定是石膏|
|bead_or_cell_structure|可见结合珠粒或明显连续泡孔结构|所有泡沫都有这一外观|
|embedded_aggregate|可见不同粒块嵌在连续基体内|一定是混凝土；其他复合材料可能相似|
|surface_body_contrast|可见表面薄层与下方本体在纹理/光泽上的明显差异|一定是釉面瓷砖|

这些是额外六项观察任务，确实会增加输出长度，需在小规模试运行中检查耗时与可观察率。只有第一版规则实际使用这些字段；不额外扩展十几种材料专用属性。上述名称不把材料名放进线索标签。

absent 只在相关区域清楚可见且未呈现该结构时填写。没有拍到截面应写 unknown，不是 absent。v1 不用 absent 做材料硬排除。

### 2.4 旧记录兼容

旧 edge_shape、shape_hint、surface_condition 可分别映射到标准字段；映射在解析器完成。旧词表与新词表的对应要显式列出并版本化，不能把所有旧记录当作新协议证据。

- clear → colorless；light_green → green；light_blue → blue：仅颜色粗化，保留原值。
- sharp → sharp_edge；torn → torn_edge；folded → folded_edge；layered_break → layered_edge；irregular_broken → broken_edge。
- flat_broken 或 flat_cut → flat_edge：保留原字段，明确新值不保留成因推断。
- metallic、wood_grain、silver、rust_brown 等带材料或成因解释的旧值，不能自动生成新的 high 结构线索。
- 缺失 structure_cues 不补为 absent；历史缺失 observability 不补为 high。

历史调用可作记录，不与新提示词试运行混作同一协议数据。

## 3. KG 知识分层及11类适用边界

### 3.1 三种知识必须分开

**典型外观知识**：某类经常呈现哪些属性。匹配提供软支持，原型外取值表示未获支持，不等于逻辑矛盾。

**组合支持规则**：至少两个不同字段的可见属性共同满足一个明确模式，用于提出可接受类别；仍是可被实验否定的启发式，不是材料身份的充分必要条件。

**硬约束**：只保留契约和逻辑有效性约束，例如类别属于固定11类、证据属于同一个目标、字段合法、缺失不当作可观察。v1 的“材料物理硬排除规则表”为空。普通 RGB 图不足以支撑把颜色、形状和光泽原型当作普适排除条件。

类别操作风险、抓取策略、处置策略继续留在长期知识中，但不能反向成为材料分类证据。KG 的状态管理也不参与“投票”决定类别。

### 3.2 类别知识与组合规则候选表

下表 K01–K11 是待开发集审核的组合规则草案。AND 表示同时满足，花括号中为 OR；每个引用的属性/结构线索必须可用且 high。颜色不进入任何规则。

|ID / 类别|组合支持条件|主要混淆或适用限制|
|---|---|---|
|K01 concrete 混凝土|embedded_aggregate=present AND shape_form∈{irregular_chunk,block_like} AND surface_texture∈{rough,granular}|砂浆、人造石、含骨料制品；未露骨料时不触发|
|K02 brick 砖|surface_texture∈{porous,rough} AND shape_form∈{block_like,fragment} AND glossiness=low|混凝土、泡沫等也可满足；单凭该组合暂不授权自动接受或改类|
|K03 tile 瓷砖|surface_body_contrast=present AND shape_form=thin_plate AND surface_texture=smooth|涂层板、塑料、复合板可能相似；暂不授权自动接受或改类|
|K04 wood 木材|parallel_grain=present AND surface_texture=fibrous AND edge_fracture∈{torn_edge,broken_edge}|仿木纹及纤维板；仅见印刷纹理不足以满足纤维与边缘条件|
|K05 gypsum_board 石膏板|facing_core_layers=present AND surface_texture=powdery AND edge_fracture=layered_edge|其他夹芯板、表面浮尘；必须描述暴露芯层本身的粉状外观，不能用灰尘代替|
|K06 foam 泡沫|bead_or_cell_structure=present AND surface_texture∈{porous,granular} AND glossiness=low|细胞结构不可见的泡沫不覆盖；孔洞砖不能仅因 porous 而触发|
|K07 metal 金属|glossiness=high AND edge_fracture=folded_edge AND shape_form∈{sheet_like,rod_like}|镀膜塑料、高光薄片；暂不授权自动接受或改类，锈蚀或哑光金属可能完全不满足|
|K08 soft_plastic 软塑料|shape_form=film_like AND surface_texture=wrinkled AND transparency∈{transparent,translucent}|不透明袋不覆盖；薄纸和复合膜需审查，褶皱本身不证明柔性|
|K09 hard_plastic 硬塑料|surface_texture=smooth AND shape_form∈{fragment,sheet_like,block_like} AND glossiness∈{medium,high}|可与玻璃、瓷砖和金属共享属性；暂不授权自动接受或改类|
|K10 paperboard 纸板|corrugated_core=present AND surface_texture=fibrous AND edge_fracture=torn_edge|瓦楞塑料及复合包装；非瓦楞纸板不覆盖|
|K11 glass 玻璃|transparency∈{transparent,translucent} AND surface_texture=smooth AND edge_fracture=sharp_edge|透明硬塑料；暂不授权自动接受或改类，污染或镀层玻璃不覆盖|

K01、K04、K05、K06、K08、K10 仅是“可进入自动裁决试验”的候选规则，也没有当前实测有效性保证。K02、K03、K07、K09、K11 作为混淆提示规则，先不授权自动决定。不是放弃这些类别：高置信 YOLO 仍按路由处理，VLM 区间内这些材料可暂转人工；后续开发证据充分时再修订规则版本。

这种类别覆盖不对称必须公开。不能只报告容易触发规则的类别，也不能用“多转人工”伪装分类全面提高。如果自动支持覆盖太低，应判断词表/规则策略是否合适，而不是不停增加特例。

第一版不得由看到的测试错误临时增加例外。当前表属于基于现有种子与研究需求的设计；不是盲于既往所有测试结果的新知识。最终确认性能需要后续未用于规则修改的评价数据。

### 3.3 每条知识的最小元数据

规则 ID、类别、条件、知识类型、来源、适用范围、已知混淆类别、版本、开发审核状态、允许自动裁决与否。来源可为文献、专家整理或开发样本审核；必须如实区分。

现有 visual_prototype 来自 `wastekg/core/knowledge_base.py`，是本项目知识种子，不能仅因它写进代码就称权威知识。新增结构线索和规则表来源标为“2026-09-08 人工方案设计，待审核”；硬材料约束暂不补造来源。

## 4. 一致性分数放在哪里

它位于 VLM 属性解析之后、裁决之前，由独立程序计算。对全部11类计算；不由 VLM 打分，也不只看 YOLO Top-3。

设类别 c 的支持规则为 R_c，规则引用的字段集合为 D_c。每个字段只计一次。令 u_j=1 当且仅当值合法、非 unknown、observability=high 且证据描述非空，否则 u_j=0。令 m_cj=1 表示观察值满足该字段在规则中的取值要求，否则为0。

对每条规则报告：

\[
n_c=\sum_{j\in D_c}u_j,\qquad
Q_c=\frac{n_c}{|D_c|},\qquad
S_c=\frac{\sum_{j\in D_c}u_jm_{cj}}{n_c}\quad(n_c>0).
\]

n_c=0 时 S_c=null，不填0来伪装已知不匹配。Q_c 是该规则证据覆盖率；S_c 是可用证据的匹配比例。未满足条件记录为“未支持”，不是“明确矛盾”。

例如一个三字段规则只观察到其中一个且匹配：S=1，Q=1/3。它仍不能放行。所有条件可用且满足才触发 R_c，即 Q_c=1 且 S_c=1；这里是逻辑合取的等价表达，不是搜索得到的概率阈值。

不同规则的字段难度和数量不同，所以 S_c 不适合直接作跨类别概率排名。v1 不用 argmax S_c 作分类，不给相关属性套独立性假设，不计算概率乘积，不与 YOLO 置信度线性融合。后续如果引入学习评分器，应作为另一版本单独验证。

## 5. 保守裁决的确定性流程

### 5.1 先检查证据

解析失败、目标无法对应、原图与辅助图证据冲突，均转 review_required。单一字段缺失只使引用该字段的规则不能触发，不必废弃其他有效字段。图像传输失败不能归因于材料 unknown。

证据只含颜色、光泽单项或一段材料猜测时，没有规则能完整触发。缺少反对意见不等于支持原 YOLO 类别。

### 5.2 再求支持集合

令 B={c: R_c 的全部条件满足}，包含已授权规则和混淆提示规则；令 A 为在当前冻结版本允许自动裁决的类别集合。

自动裁决仅在以下条件同时满足时执行：

1. B 只有一个类别 c*；
2. c* 属于 A；
3. 没有目标对应或证据有效性问题。

否则 review_required。多个规则满足时不让 YOLO 分数“破平局”，不让颜色破平局。规则库中唯一得到支持，也不证明真实材料唯一可能；这是必须接受实测检验的决策假设。

规则草案的 A 候选是 {concrete, wood, gypsum_board, foam, soft_plastic, paperboard}。正式运行的 A 必须在开发阶段审核后固定；本次不在旧系统中开启这些类别的自动改类。离线试运行可以对该候选 A 计算拟议决策，但必须标注为试验输出。

### 5.3 最终状态与原始结果

|条件|实验决策标签|业务状态|类别记录|
|---|---|---|---|
|唯一获授权支持类等于 YOLO 类别|retain_verified|accepted|保留原类别，记录证据支持|
|唯一获授权支持类不同于 YOLO 类别|correct_verified|accepted|原类别另存；最终类别为程序选定类|
|无完整规则满足|abstain_insufficient|review_required|保留 YOLO 建议值，但最终确认类别为空|
|多类完整规则满足|abstain_ambiguous|review_required|保存所有支持类，不强选一个|
|仅一类满足但未授权自动决定|abstain_rule_unvalidated|review_required|保留候选支持信息|
|输出无效或目标对应失败|abstain_invalid|review_required|保留原始记录与失败原因|

这些实验标签是 reason_code，不新增六种系统枚举。verified 在这里仅表示规则核验通过，绝不表示真值确认。写入代码时须沿用现有接口的数据类型并明确 `decision_source`。

自动改类不要求先宣称原类别违反物理定律，但必须有新类别的正向组合支持；只发现原类别不典型不允许改类。证据不足不自动变成 unknown；unknown 的进入条件仍遵守系统现有明确未知/人工确认语义。

任何 accepted 都只是感知分类状态，不自动成为机器人执行许可。

## 6. 必须保留的逻辑例子

以下是待实现的契约例子，不是已完成性能测试。

|输入现象|预期处理|
|---|---|
|只有 gray，且 high|没有规则触发，review_required|
|属性齐全但观察等级缺失|不可自动接受，不能补 high|
|wood 的三条件满足，其他规则均不完整，K04 已授权|原类 wood 则保留；原类 concrete 则程序改 wood|
|仅 parallel_grain=present|不能自动改 wood|
|透光、光滑、薄片、锐边，玻璃和硬塑料提示规则同时满足|review_required；不能用高光或颜色强分|
|brick 典型组合满足，但没有独特区分线索|review_required，不把“唯一弱支持”当可靠识别|
|白色粉尘覆盖一块板，芯层未暴露|不能满足 gypsum_board 的芯层结构规则|
|所有规则都不满足|证据/知识不足，不宣告目标属于11类之外|
|两个不同目标的纤维、纹理被合并|目标对应无效，不能用组合规则通过|
|clean 被提取|保留为有效环境观察，不影响分类支持分数|

## 7. 如何确认这套规则值得用

先用已有开发/验证图做一次固定候选的小规模属性审核，再标定路由阈值。属性审核不是重新训练 YOLO。应覆盖不同材料、原背景与换背景、清楚和模糊目标，不能只挑预计可纠正的图。

逐候选人工核对：目标是否对应、每个关键属性是否被真实看见、组合规则是否符合标注类别、是否误接受或误改。unknown 属性不当错类；“无法观察”也要统计。规则修改使用的样本属于开发数据，不能再称独立测试。

冻结提示词/词表/KG规则/允许自动类集合 A 后，才对完整方法标定 Tp、Tr、Ta。若数据量允许，把开发样本划分为规则开发与阈值选择两部分，并按同物体/同拍摄序列分组防泄漏；若现有样本过少，明确作为探索性内部验证，不承诺无偏泛化估计。固定VLM响应缓存后可重复计算规则和阈值，无需反复调用API。

报告至少包括：

- 属性：逐字段可观察率、抽查正确情况及审核样本数；新增结构线索触发率。
- 裁决：逐类接受覆盖率、接受后准确率、错→对、对→错、拒答率；无接受样本的准确率记 NA。
- 净纠正：G=(N_wrong_to_right-N_right_to_wrong)/N_review，其中 N_review 为进入 VLM 复核的全部候选，含失败和拒答；另报告仅成功响应的数量，不改变主分母。
- 端到端：固定几何配对下的最终正确接受数、错误接受数、未决数、多余候选和漏检。无 GT 配对的背景候选应单列，不能被过滤后美化接受精度。
- 成本：每候选/每图请求数、延迟、token、失败率、人工负担。高拒答换来的高准确率必须和覆盖率同时看。

只改类别不会改善原始几何 IoU；类别敏感的 mask 指标可能因改类改变，但不能描述为掩膜边界质量提高。YOLO 完全漏掉的目标无法由这个候选复核流程找回。

## 8. 与当前代码的差异及下一步

|位置|当前行为|实现本规范时的工作|
|---|---|---|
|llm/reviewer.py|同一请求含 YOLO 假设核验|新协议只做盲属性提取，显式版本化|
|perception/consistency.py|缺失等级 high；语义簇半分；典型失配得0|新协议独立规范化；缺失不可用；返回 S、Q 与完整规则状态|
|perception/adjudication.py|颜色/纹理关键维，Vic与失配门槛|替换为有效性、规则支持集合与授权检查|
|perception/decision.py、pipeline.py|原类别核验与融合门槛|完整方法比较11类，保存原类/最终类/原因，保持状态接口兼容|
|core/knowledge_base.py|单一典型视觉原型|原型与版本化支持规则分离；不把典型知识改成硬排除|

本次只整理规范和文档入口。下一步按本规范实现离线解析、评分与裁决及上述契约例子，之后用少量已有验证图检查词表的实际可用性。运行代码仍以现有源码为准；本文件不应被当作已完成实现或实验结果。
