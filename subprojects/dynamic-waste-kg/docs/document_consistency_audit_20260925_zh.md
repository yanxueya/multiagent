# 项目Markdown文档一致性复核报告

复核日期：2026-09-25  
范围：项目入口、数据合并、模型训练、提示词、三阈值、知识图谱及论文实验索引  
处理原则：不删除历史实验；修正事实错误；给旧方案加历史边界；建立当前单一入口

## 1. 复核结论

本轮发现的主要问题不是单个公式错误，而是多个时期的文档同时使用“当前、最新、最终”措辞，造成五类方案并列：旧11类、actionable小目标过滤、属性一致性融合、旧三阈值和当前10类Top-1一致复核。现已建立[当前研究基线](current_research_baseline_20260925_zh.md)，并将现行事实收敛为：

```text
10类 mineral10
完整标注公开数据 + 实验室数据
YOLO11n-seg 模型C
Tp=0.02, Tr=0.40, Ta=0.80
Qwen只确认YOLO、不改类
三层KG保存知识、状态与事件
```

当前权威文档的相对链接检查为0个断链，高风险旧术语检查为0项。加入动作后场景更新方法后，全项目排除`artifacts`、`node_modules`、`.venv`、输出和归档目录共扫描190个Markdown文件，仍有19个断链，全部位于两份历史E0/E1实验报告，指向已经不在当前位置的旧`artifacts`图片或JSON；它们不影响当前主线，但历史图文报告若要再次投稿使用，需要恢复对应产物或把链接改成非点击式证据路径。

## 2. 数据文档复核

### 2.1 当前数据事实

|项目|当前事实|
|---|---|
|类别|10类；`concrete + brick + InstSeg aggregate -> mineral_aggregate`|
|公开数据|5,409图，127,620条原始标注|
|公开划分|train 3,774 / val 797 / test 838|
|公开来源|CODD 2,660；InstSeg 2,501；GlassDebris 248|
|小目标规则|不删除内部、边缘、截断或细长小目标|
|序列规则|InstSeg完整序列不跨train/val/test|
|实验室标注|239图、674实例；167/36/36；无gypsum_board|
|模型C混合数据|公开167＋实验室167×3，共668条目、334独立图|

### 2.2 已修正的问题

1. `waste10_mineral_migration_20260921_zh.md`曾把当前模型C写成公开回放501张、总条目1002。实际正式C是公开167张、实验室167张三倍采样，总条目668，现已修正。
2. 同一文档仍写“C待训练、阈值待冻结”，现已更新为C完成、双域选权重完成、三阈值与独立test完成。
3. `waste10_public_full_seqsplit_20260922_zh.md`仍写KG/VLM尚未切换10类，现已改为当前10类接口状态。
4. `waste10_mixed_full_ft_20260923_v1_zh.md`仍写最终权重待选择，现已补入`best.pt`、验证结果、test结果和SHA-256。
5. `dataset_sources_verified_20260904_zh.md`保留旧3756/822/831划分和`aggregate -> concrete`映射。该文已明确标记为历史来源核验，并链接当前3774/797/838和`mineral_aggregate`映射。

### 2.3 仍需保留的科学边界

- 本地“Instance Segmentation”与公开ReCoDeWaste高度匹配，但尚未通过下载包目录或图像哈希完成无歧义对应；论文应把它写成待最终核验的候选来源，不能把候选论文引用当作本地数据身份证明。
- 原始来源标注存在漏标、错类和掩膜不规整风险；“完整标注”表示保留来源标签，不表示逐实例人工重标后无误。
- 连续帧序列隔离减少划分泄漏，但不能证明不同序列中没有同一实体或近似场景。
- 实验室test只有36图、107实例且类别不均衡，不足以证明跨新实验室的普适迁移。

## 3. 模型结果文档复核

当前模型C保持YOLO11n-seg结构。最终`best.pt`与第55轮保存点复评一致，SHA-256为：

```text
76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
```

|测试域|Mask P|Mask R|Mask mAP50|Mask mAP50–95|
|---|---:|---:|---:|---:|
|公开test|0.8767|0.8316|0.8771|0.6852|
|实验室test|0.9850|0.9536|0.9950|0.9237|

已修正`model_c_full_mixed_results_20260923_zh.md`中旧`0.02/0.80/0.85`阈值，改为后续冻结的`0.02/0.40/0.80`，并补充独立test“总体增益区间跨0”的结论。

旧11类`current_yolo_training_results_zh.md`虽然文件名含“current”，正文开头已明确标成历史11类。索引显示名也已改为“历史11类”，避免被当作当前模型结果。

## 4. 提示词与VLM逻辑复核

### 4.1 当前V3代码事实

代码`wastekg/llm/pure_qwen_prompt.py`声明：

```text
RESPONSE_SCHEMA_VERSION = pure_qwen_top1_v3
```

响应只有四个字段：

```text
top_1_class
top_2_class
evidence_for_top_1
evidence_against_top_1
```

没有`decision`和VLM自报置信度。`wastekg/perception/pure_qwen_verifier.py`只在Top-1与YOLO类别一致时确认原类别；Top-1不同、`unknown`、非法响应或失败均进入`review_required`。

### 4.2 发现并修正的实验版本混淆

阈值开发的700项验证缓存和独立test的400项调用实际使用历史V1五字段提示词，响应包含`decision`。后续重放忽略`decision`，只使用Top-1一致性。当前V3虽保持相同采用规则，但提示词内容和schema已经改变。

现已：

- 给V1协议添加“历史冻结、已发生调用”标识；
- 新建与代码逐项对应的V3协议；
- 在运行说明、三阈值文档和独立test中披露V1/V3边界；
- 禁止把V1缓存标记为V3输出。

这个修正很关键。否则论文会产生“先看完test结果又修改提示词，却仍把旧结果当作新协议验证”的方法学漏洞。

## 5. 三阈值复核

当前公式为：

\[
R(C_i)=
\begin{cases}
\text{discarded}, & C_i<T_p,\\
\text{review\_required}, & T_p\le C_i<T_r,\\
\text{VLM review}, & T_r\le C_i<T_a,\\
\text{accepted}, & C_i\ge T_a.
\end{cases}
\]

最终工作点：

\[
(T_p,T_r,T_a)=(0.02,0.40,0.80).
\]

复核后确认：

- `Tp`来自两域定位召回相对`conf=0.01`损失不超过1个百分点的约束；
- `Ta`来自高置信YOLO直通分支达到95%开发精度目标的最低候选点；
- 固定`Ta`后，`Tr`来自VLM Top-1一致确认分支达到95%开发精度目标的最低候选点；
- 没有使用加权综合分数；
- `localization_valid`只用于离线误差分解，不是在线第四个阈值；
- 三阈值绑定模型C、640、NMS 0.70和`max_det=300`。

独立test支持条件语义能力，但同自动输出量下的总体增益95%区间跨0。论文必须同时报告条件语义精度、端到端接受精度和同覆盖纯YOLO对照。

## 6. 知识图谱复核

当前三层结构和职责前后一致：

|层|内容|作用|
|---|---|---|
|长期知识|10个WasteCategory|风险、易碎性、抓取先验、默认处理策略|
|短期记忆|Scene、ObjectInstance、UnknownSample、UnknownCluster|当前对象、复核与任务状态|
|事件日志|八类Event|记录检测、VLM、深度、人工、规划、执行、场景转移和知识演化|

关键规则已经统一：

- `unknown`不是第11类；
- Qwen不一致不会自动改类，也不会自动创建UnknownSample；
- 只有人工`mark_unknown`创建未知样本；
- 当前`vlm_consistency`为`agree/disagree/unknown/invalid/not_checked`；
- 历史`support/conflict/fusion_score`只用于旧属性实验；
- KG保存知识和状态，Python完成路由与裁决；
- 未发生的Planning/Execution事件不能为了图示伪造；
- 当前尚未证明真实ROS2/机械臂闭环。

历史`visual_prototype`与`visual_conflicts`仍保留在长期种子中以复现旧属性实验，但当前Top-1路径不读取，也不应写成现行分类依据。

## 7. 索引和历史边界

已更新根README、子项目README、`docs/README.md`和实验文档README：

- 当前阅读顺序首先指向统一研究基线；
- 旧11类、属性一致性、C-KD和actionable方案明确为历史；
- 删除根README中可能误启动旧`waste12`训练的示例命令；
- 历史稿中的“当前/最新”被声明为日期相对状态。

没有删除任何Markdown或实验结果。若以后确需物理删除历史文件，应另行确认，并同步修复索引与引用。

## 8. 自动复核方式

脚本：`scripts/tools/audit_markdown_consistency.py`

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\tools\audit_markdown_consistency.py `
  --json artifacts\document_consistency_audit_20260925.json
```

检查内容：

1. 排除产物、依赖、归档和渲染目录后扫描全部Markdown相对链接；
2. 对当前权威文档检查旧阈值、当前11类等高风险表述；
3. 当前权威文档存在断链或高风险术语时返回非零退出码。

本轮结果：190个Markdown文件；当前权威文档0断链、0高风险术语；历史文档19个产物断链。

## 9. 当前仍需完成的唯一协议级验证

若后续新调用正式使用V3提示词，需要在validation固定一组样本，对V1与V3做配对回归，至少检查：

- 合法响应率；
- Top-1类别一致率；
- 与YOLO的一致接受率；
- 定位有效条件语义接受精度；
- 平均/P95延迟和token。

如果V3与V1存在实质分布差异，应回到validation复核`Tr/Ta`，不能在test上调参。该项不影响当前代码接口正确性，但决定论文能否把V3称为已独立验证的最终提示词。
