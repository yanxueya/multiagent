# 面向 Advanced Engineering Informatics 的相似研究、可借鉴方法与论文定位

检索日期：2026-09-26  
适用基线：完整10类模型C、`Tp=0.02, Tr=0.40, Ta=0.80`、Qwen Top-1一致确认、三层动态知识图谱、尚未完成真实机械臂闭环  

## 1. 先给结论

没有检索到一篇与本研究完全相同、同时覆盖“建筑废弃物实例分割—选择性VLM语义复核—动态知识状态—动作后状态更新”的论文。最接近的研究分布在四条文献线上：

1. 建筑垃圾视觉识别与机器人分拣；
2. 施工场景中的视觉语言模型；
3. 视觉数据到知识图谱或场景语义的转换；
4. 机器人动态场景表示、任务验证与选择性预测。

这意味着本研究存在可辨认的交叉创新空间，但也意味着论文不能只写成“YOLO后接VLM，再把结果存入Neo4j”。对于 Advanced Engineering Informatics（AEI），更合适的核心问题是：

> 在建筑废弃物机器人分拣中，如何把存在定位和语义不确定性的视觉检测结果，以受控计算成本转换为可审计、可约束后续动作的工程知识状态？

对应的方法主线应为：

```text
实例级视觉感知
  -> 基于验证集标定的选择性语义复核
  -> 证据与状态分离的知识表示
  -> 受规则约束的单步动作规划
  -> 动作后重观测和事件化状态更新
```

该定位比“改进YOLO精度”更符合AEI。AEI明确强调知识表示、推理与知识密集型工程任务，并要求新方法通过定量与定性实验验证一般性、能力和可扩展性；只把成熟算法应用到新场景，通常需要额外证明新的能力、一般性或规模优势。[AEI aims and scope](https://shop.elsevier.com/journals/advanced-engineering-informatics/1474-0346)

## 2. 与本研究最相似的论文

### 2.1 第一梯队：最应该精读和对照

|论文|与本研究相似之处|最值得借鉴|必须保持的区别|
|---|---|---|---|
|Li et al., *A digital twin system for Task-Replanning and Human-Robot control of robot manipulation*, AEI, 2024, 102570, [DOI](https://doi.org/10.1016/j.aei.2024.102570)|动态操作场景、分层语义表示、状态变化、任务重规划、双向反馈|系统总览图；把场景映射、状态表示、反馈策略和实验验证拆成独立章节；用案例验证状态变化后的响应|该文包含真实机器人、四层数字孪生和GNN-LSTM重规划。本研究目前不能声称数字孪生、学习式任务规划或真机闭环|
|Cui et al., *Beyond the images: Comprehensible unsafe behaviour recognition boosted by joint inference graph with multi-hop reasoning*, AEI, 2025, 103454, [DOI](https://doi.org/10.1016/j.aei.2025.103454)|施工图像、计算机视觉、外部知识图谱、从“识别”扩展到可解释判断|明确区分图像事实与外部知识；通过知识图谱支持超越像素的工程判断；用具体工作场景验证|该文依靠法规和事故知识进行多跳推理；本研究KG当前主要做策略约束、状态维护和溯源，不能宣称已实现同等的多跳知识推理|
|Pfitzner et al., *From data to knowledge: Construction process analysis through continuous image capturing, object detection, and knowledge graph creation*, Automation in Construction, 2024, 105451, [DOI](https://doi.org/10.1016/j.autcon.2024.105451)|施工图像、目标检测、时空关联、知识图谱、从数据转成工程知识|“data-information-knowledge”论证；持续观测与时空链接；用查询得到工程指标，而不只展示图谱截图|该文研究施工过程分析；本研究聚焦实例级废弃物状态和动作资格，不应把施工进度指标照搬进来|
|Chen and Yin, *Tailored vision-language framework for automated hazard identification and report generation in construction sites*, AEI, 2025, 103478, [DOI](https://doi.org/10.1016/j.aei.2025.103478)|施工领域VLM、领域词表和提示、结构化输出、真实场景验证|把VLM基座、领域数据、提示设计、比较基线和现场案例分开评价；证明领域适配而非只给几个成功例|该文将微调VLM作为主要识别器；本研究的VLM是受阈值控制的确认器，并且不生成掩膜、不自动改类|
|Wang et al., *Vision-based robotic system for on-site construction and demolition waste sorting and recycling*, Journal of Building Engineering, 2020, 101769, [DOI](https://doi.org/10.1016/j.jobe.2020.101769)|建筑垃圾、实例分割、RGB-D、机器人分拣、实验室和现场验证|用机器人任务说明为何需要实例掩膜；按感知、定位、抓取和系统案例组织验证|该文已有机器人原型。本研究当前只验证二维感知和知识状态，不能把未来D435i/ROS2写成已完成|
|Chen et al., *Robot for automatic waste sorting on construction sites*, Automation in Construction, 2022, 104387, [DOI](https://doi.org/10.1016/j.autcon.2022.104387)|施工垃圾机器人、RGB-D、目标识别、三维抓取、光照和空间密度实验|把环境因素作为实验变量；分别评价导航、识别和抓取；通过实验室与现场两级证据控制主张|该文验证了真实抓取。本研究可以引用其说明后续接口需求，不能把软件闭环仿真等同于物理抓取|

### 2.2 第二梯队：直接支撑方法设计

|论文|对本研究的作用|
|---|---|
|Hu, *Mutual information-enhanced digital twin promotes vision-guided robotic grasping*, AEI, 2022, 101562, [DOI](https://doi.org/10.1016/j.aei.2022.101562)|说明感知不确定性必须与动作决策联系，并通过物理—信息反馈降低不确定性。可用于论证“动作后重观测”的必要性，但互信息公式不能在未实现时借用。|
|Liu et al., *A knowledge graph-based data representation approach for IIoT-enabled cognitive manufacturing*, AEI, 2022, 101515, [DOI](https://doi.org/10.1016/j.aei.2021.101515)|支撑多层知识表示、异构时序数据融合和感知—认知分层。可借鉴其“数据层—过程层—决策层”组织方式。|
|Kuzminykh et al., *Promoting circularity of construction materials through demolition digitalisation at the preparation stage*, AEI, 2024, 102755, [DOI](https://doi.org/10.1016/j.aei.2024.102755)|支撑建筑拆除废弃物的信息需求和数字化语义，但研究重点是openBIM和循环利用。可用于强调KG字段应由任务信息需求驱动，而不是材料百科。|
|Wen et al., *Systematic knowledge modeling and extraction methods for manufacturing process planning based on knowledge graph*, AEI, 2023, 102172, [DOI](https://doi.org/10.1016/j.aei.2023.102172)|可借鉴本体/图谱构建步骤、知识查询和过程顺序表达。适合支持“长期知识与事件知识分离”。|
|Rosinol et al., *3D Dynamic Scene Graphs: Actionable Spatial Perception with Places, Objects, and Humans*, 2020, [arXiv](https://arxiv.org/abs/2002.06289)|支撑“场景图必须包含可用于规划的实体、关系和时间信息”。本研究现阶段只有二维实例和事件，适合作为未来RGB-D扩展依据。|
|Ekpo et al., *VeriGraph: Scene Graphs for Execution Verifiable Robot Planning*, 2024/ICRA 2026, [arXiv](https://arxiv.org/abs/2411.10446)|最适合支撑“图不是存储终点，而是动作可行性验证的中间表示”。可对应本项目对`review_required`、旧Scene命令、重复action_id和假完成的阻止。|
|Geifman and El-Yaniv, *Selective Classification for Deep Neural Networks*, NeurIPS 2017, [paper](https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html)|为三阈值提供“风险—覆盖率”和拒识选项的理论背景。重点是选择性输出以交换风险和覆盖，不是保证二级模型必然提升总体mAP。|
|Geifman and El-Yaniv, *SelectiveNet: A Deep Neural Network with an Integrated Reject Option*, ICML 2019, [paper](https://proceedings.mlr.press/v97/geifman19a.html)|说明选择性预测也可端到端学习。由于本研究采用冻结YOLO和后处理阈值，应该把它作为理论对照，而不能称为SelectiveNet式训练。|

### 2.3 第三梯队：用于视觉前端和局限性讨论

|论文|对本研究的作用|
|---|---|
|*Real-time instance segmentation of recyclables from highly cluttered construction and demolition waste streams*, Journal of Environmental Management, 2024, 123365, [DOI](https://doi.org/10.1016/j.jenvman.2024.123365)|与当前公开密集场景最接近。文中指出尺度变化、遮挡、污染和高拥挤显著限制分割性能，并报告patch inference和域迁移策略。可支撑“定位质量是VLM复核上限”的讨论。|
|Gao et al., *Machine learning in construction and demolition waste management: Progress, challenges, and future directions*, Automation in Construction, 2024, 105380, [ScienceDirect](https://www.sciencedirect.com/science/article/abs/pii/S092658052400116X)|适合作为综述性缺口来源，说明现有研究偏重单个识别模型，工程工作流、可解释决策和部署验证仍是关键问题。|
|Chan et al., *Context-aware vision-language model agent enriched with domain-specific ontology for construction site safety monitoring*, Automation in Construction, 2025, 106305, [DOI](https://doi.org/10.1016/j.autcon.2025.106305)|可借鉴“领域本体约束提示”和真实工地评价，但该文做了领域微调与层次提示。本研究当前验证表明详细类别描述未必增益，因此应突出精简类别集、双图定位和保守裁决，而不是堆叠知识文本。|

## 3. 这些论文共同告诉我们什么

### 3.1 AEI关心的不是模型堆叠，而是知识密集型任务如何被可靠支持

AEI官方范围和审稿表均反复要求：明确的工程信息学原创贡献、知识的显式表示和使用、技术与逻辑一致性、与既有AEI工作的对照、扎实的定量/定性验证，以及具有代表性的知识密集型工程案例。[AEI aims and scope](https://shop.elsevier.com/journals/advanced-engineering-informatics/1474-0346)；[AEI reviewer form](https://legacyfileshare.elsevier.com/promis_misc/622240reviewform.pdf)

因此，本研究中三部分的职责必须写清：

- YOLO提供对象候选、类别假设和实例掩膜；
- VLM只在指定置信区间提供额外语义判断；
- KG把类别知识、实例状态、复核证据、策略约束和事件历史组织为规划可读取的事实。

如果KG只是把YOLO结果换一种格式保存，缺乏工程信息学贡献；如果VLM只是重复输出类别，缺乏必要性；如果仿真只是把预设答案写回图谱，也不能证明闭环能力。

### 3.2 本研究真正可成立的差异点

现有CDW机器人论文重点解决识别、导航和抓取，施工VLM论文重点解决开放语义理解，视觉—KG论文重点解决知识组织，机器人场景图论文重点解决规划表示。本研究可以主张的交叉差异是：

> 一种面向建筑废弃物分拣的选择性感知到任务状态方法：通过验证集标定的三阈值控制高成本VLM调用，用保守一致确认避免VLM直接覆盖实例分割结果，并将感知、复核、策略和动作后观测写入事件化知识状态，从而为单步机器人任务提供可追溯的执行门控。

该主张有三个边界：

1. 当前Qwen不修复掩膜，也不能提高Mask mAP；
2. 独立测试的总体净增益区间跨0，不能声称显著提高端到端识别性能；
3. 当前未完成真机，仿真只能证明状态机、门控和事件链正确，不能证明抓取成功率。

### 3.3 为什么三层知识图谱仍然有必要

三层结构不应解释为“图数据库比普通数据库更准确”，而应解释为三类时间尺度和职责的分离：

|层|保存内容|对应工程问题|
|---|---|---|
|长期知识|类别、风险、易碎性、默认处理策略|这个类别通常允许怎样处理？|
|短期实例状态|当前Scene中的对象、识别状态、复核状态、任务状态|当前画面中的这个实例现在能否进入规划？|
|追加式事件|Detection、VLMReview、HumanReview、Planning、Execution、SceneTransition|状态为什么变化，依据来自哪里，动作是否被可靠确认？|

该结构与AEI多层知识表示及机器人动态场景图研究一致，但本研究的特点是把`unknown/review_required`和动作后确认作为一等状态，而不是只保留最终类别。

## 4. 建议的论文研究问题

建议只保留三个研究问题，避免论文过宽：

**RQ1：选择性复核。** 在固定实例分割模型下，验证集标定的三阈值能否以较低VLM调用比例，从中置信候选中形成比YOLO置信度排序更可靠的语义确认？

**RQ2：知识状态。** 如何把检测、VLM确认、人工复核、处理策略和动作事件表示为职责分离、可查询、可追溯的动态知识状态？

**RQ3：闭环门控。** 在单目标、单步动作条件下，该知识状态能否阻止证据不足对象执行、重复命令、旧场景命令和未经动作后观测确认的假完成？

RQ1由真实公开/实验室图像回答；RQ2由模式、能力问题和查询案例回答；RQ3由确定性闭环回放或后续ROS2仿真回答。三类证据不能互相替代。

## 5. 建议的论文贡献写法

可使用以下三项贡献，前提是对应实验完成：

1. **选择性感知复核机制。** 提出并在验证集上顺序标定`Tp/Tr/Ta`，将候选保留、人工复核、VLM复核和高置信直通分开；在独立测试中同时报告条件语义精度、端到端接受精度、覆盖率、VLM调用率、延迟和token，而不是把接受精度误写成mAP提升。
2. **事件化工程知识状态。** 构建长期类别知识、短期实例状态和追加式事件层，显式区分视觉假设、语义确认、人工裁决、执行反馈与动作后场景证据，并以统一契约向规划器提供状态。
3. **受控闭环验证。** 通过真实图像感知试验和确定性闭环故障注入，验证系统对语义冲突、执行失败、假成功、重复命令和旧Scene命令的处理，并公开每个状态转换的证据链。

不建议继续把“轻量多尺度YOLO结构”“C-KD”或失败的背景更换实验写成贡献。它们可以简短放入附录的探索实验，正文只说明最终前端为何选定。

## 6. AEI论文建议结构

### 1 Introduction

按“工程任务—信息断裂—研究缺口—研究问题—贡献”组织：

1. 建筑废弃物机器人分拣依赖实例级定位、类别和操作状态；
2. 单一视觉模型只能给出候选和置信度，无法表达何时复核、为何接受、动作后是否真正移除；
3. VLM具有语义能力，但直接作为检测器或自动改类会引入定位缺失、幻觉和成本；
4. KG可以组织知识和状态，但现有工作较少连接选择性视觉复核与动作后证据；
5. 提出选择性感知—动态知识状态框架。

### 2 Related work

建议四节：

1. CDW视觉识别与机器人分拣；
2. 建筑环境中的VLM与语义验证；
3. 施工图像、场景图与知识图谱；
4. 选择性预测和不确定性路由。

末尾用一张二维比较表说明现有方法是否包含：实例掩膜、选择性VLM、知识状态、事件溯源、动作后更新、真机/仿真验证。

### 3 Methodology

建议顺序：

1. 问题定义和符号；
2. YOLO实例候选；
3. 三阈值标定与VLM Top-1一致确认；
4. VisionPacket和证据契约；
5. 三层动态知识状态；
6. 单步动作资格与动作后状态更新；
7. 实现边界。

### 4 Experiments

拆成三个实验块：

1. **视觉前端：** 模型A/C、公开域和实验室域、Mask P/R/mAP、推理时间；
2. **选择性复核：** YOLO-only、VLM-all或抽样全复核、三阈值选择性Qwen，比较准确性—覆盖率—调用率—延迟—token；
3. **知识状态闭环：** 五类场景、50个episode、状态正确率、假完成率、非法执行率和事件链完整率。

### 5 Results and discussion

结果必须按RQ回答，不按模块逐个宣传。尤其应主动讨论：

- 公开test中条件语义精度94.37%，但端到端接受精度66.05%；
- 同自动输出量下只比YOLO多约82个正确结果，95%区间跨0；
- 主要瓶颈是实例定位有效性，不是类别描述不足；
- 选择性调用占`C>=Tp`候选14.96%，但公开密集场景仍不实时；
- 实验室Mask mAP高于公开域反映场景更简单和域内适配，不代表现场泛化。

### 6 Conclusion

结论应写“建立从不确定视觉证据到可审计任务状态的原型方法”，并把RGB-D、ROS2和真机抓取列为后续验证，不写成已完成能力。

## 7. 投稿AEI前最需要补齐的证据

### 7.1 必须项

1. **S0闭环实验已完成。** 5类场景×10个固定种子的结果为状态转换正确率50/50、假完成率0/20、非法执行率0/10和事件链完整率360/360；详见[S0确定性闭环回放结果](s0_closed_loop_simulation_results_20260926_zh.md)。该结果完成了软件契约和门控验证，但不能替代真实抓取实验。
2. **给出KG能力问题和查询结果。** 至少展示：为什么对象未被接受、哪些对象可自动处理、某动作由哪些证据触发、控制器成功后为何仍未完成、一个实例经历了哪些事件。
3. **完成三种策略公平比较。** YOLO-only、全量/概率抽样VLM、三阈值选择性VLM必须共享候选集合、GT匹配和输出预算；同时报告风险—覆盖、成本和延迟。
4. **统一提示词证据。** 当前400项独立test使用历史V1响应并按V3裁决规则重放。投稿时要么继续明确披露该边界，要么对预注册子样本做V3回归，不能把V1调用说成V3实测。
5. **展示代表性失败案例。** 至少包含定位无效但VLM语义同意、VLM拦截正确、VLM拒绝正确YOLO、执行反馈成功但动作后目标仍在四类案例。

### 7.2 强烈建议项

1. 增加一个未参与阈值选择的新场景或新拍摄批次，哪怕规模不大，也用于检查路由规则是否稳定；
2. 使用图像簇或序列为统计单元补充置信区间，避免连续帧造成虚假的样本量；
3. 给出KG模式复杂度、单Scene写入/查询时间、事件增长量等轻量可扩展性指标；
4. 如果条件允许，在Ubuntu 22.04上增加ROS2/Gazebo/MoveIt接口演示，但仍把它表述为软件与运动规划接口验证。

### 7.3 当前不值得优先做

- 继续更换YOLO小模块，除非有明确的定位错误机制和预注册对照；
- 用更多类别自然语言描述反复调prompt；既有实验未显示稳定收益；
- 把项目包装成完整数字孪生；当前缺少物理同步、几何模型和持续双向状态一致性；
- 为追求公式数量引入未验证的融合分数或互信息项。

## 8. 当前投稿可行性判断

### 8.1 有利因素

- 题目同时具备土木/施工废弃物场景和工程信息学方法；
- 已有真实公开与实验室视觉数据、冻结阈值、独立test、成本和延迟记录；
- 对VLM能力边界的分析较诚实，能够区分语义确认与Mask质量；
- 三层KG、结构化契约和动作后事件可以形成明确的信息模型贡献。

### 8.2 主要风险

- 当前端到端视觉净收益没有达到统计显著，不能把“提高识别准确率”作为唯一贡献；
- KG若没有查询、门控消融和闭环实验，会被认为是系统集成或数据库展示；
- 未完成真机，工程有效性必须依靠严格的软件闭环和故障注入实验补强；
- 论文范围过宽时，YOLO、VLM、KG、多智能体、ROS2、机械臂每部分都容易显得浅。

### 8.3 综合判断

在完成S0闭环、KG能力问题和公平成本—覆盖比较后，论文与AEI范围是匹配的。当前直接投稿风险偏高，因为已有结果能够证明“选择性语义确认”和“状态表示原型”，但还没有充分证明知识状态对工程决策可靠性的实际增益。

若不补闭环验证，而主要保留建筑垃圾识别和机器人应用，Automation in Construction或Journal of Building Engineering可能比AEI更自然；若把知识表示、状态验证和工程决策支持做扎实，AEI才是更有逻辑的目标。

## 9. 推荐标题

首选：

> **From uncertain visual detections to auditable task states: A selective vision-language verification and knowledge-graph framework for construction waste sorting**

备选：

> **Selective vision-language verification and event-sourced knowledge states for robotic construction waste sorting**

不建议使用：

- `An improved YOLO...`：模型结构不是当前稳定贡献；
- `Digital twin...`：现有系统尚不满足完整数字孪生证据；
- `Fully autonomous robotic sorting...`：尚未完成真实机器人闭环。

## 10. 文献综述中可直接使用的缺口表述

> Existing studies on robotic construction-waste sorting have primarily advanced instance-level recognition, localization, and grasping, whereas construction-oriented VLM studies have focused on open-ended semantic interpretation and report generation. In parallel, knowledge-graph and dynamic-scene-graph research has demonstrated the value of explicit semantic representations for engineering analysis and robot planning. However, limited attention has been paid to the controlled transformation of uncertain instance-segmentation outputs into auditable task states, particularly when high-cost vision-language verification should be invoked selectively and when post-action observations must be distinguished from controller-reported success. This gap motivates a selective perception-to-state framework that separates localization, semantic confirmation, knowledge representation, and state-transition evidence.

这段可以作为后续英文稿的基础，但正式投稿前仍需结合全文参考文献编号统一改写。

