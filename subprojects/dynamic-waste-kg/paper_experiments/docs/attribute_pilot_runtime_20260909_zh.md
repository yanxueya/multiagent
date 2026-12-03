# C-60＋VLM盲属性小试：已接入运行说明

> 真实调用更新：[首批3候选结果](attribute_pilot_smoke3_20260909_zh.md)。当前默认输出改为artifacts/attribute_pilot_v1_2_transport1_20260909，明确增加GLM成对box标记兼容，仍不修复JSON本体。旧准备与P01原始失败缓存保留；P01零新增请求重解析，另外两项正常各调用一次。尚未扩大到20项，建议先审核报告，不直接执行下方累计20命令。

> 输入质量补充：用户指出P11/P12问题后，已完成[裁剪与选样专项核查](p11_p12_crop_selection_audit_20260909_zh.md)。20个框配对成功不等于20个mask/目标指示合格；P11/P12四项含轮廓污染或多物体遮挡，建议先审核再决定调用。本条是审查建议，CLI尚未自动屏蔽这四项。

2026-09-09。本轮完成KG子项目内的新协议接入及本地推理检查，没有训练或远程VLM调用。用户认可的v1.2提示词原文保持不变。当前阶段是属性pilot，正式KG规则改类和三阈值标定仍在其后，不能宣称已经验证分类改善。

## 1. 统一后的入口与职责

唯一推荐的新小试入口是 `scripts/llm/run_attribute_pilot.py`，核心编排在 `wastekg/paper/attribute_pilot.py`。

|组件|当前实际实现|
|---|---|
|YOLO|冻结C-60 last权重，SHA256 057283cd9f2df4a13c42cb3e34c1ed55e89d311f97a0fabab520e3da17e22ac9|
|推理|Ultralytics8.4.66；640×640 letterbox；FP32；batch1；NMS IoU0.7；类别相关NMS；max_det300；无TTA|
|候选下限|0.01，仅保存候选池，不称Tp|
|GT使用边界|类别无关框IoU≥0.5的一对一配对，按IoU降序/编号打破并列；先对图内全部GT配对，再取清单关注GT；真值不进VLM输入、不修正框或mask|
|双图|原RGB上预测框每侧20%扩边；PNG；最长边1024、不放大；纯轮廓、无填充、无类别文字；mask为空回退预测框|
|mask坐标|按原图尺寸逆letterbox缩放；仅逐个处理选中mask，控制8GB显存使用；保留所有外轮廓|
|提示词|attribute_system_review_v1_2.txt和attribute_user_review_v1_2.txt，运行前核验哈希；不传YOLO类别/分数/GT/KG规则|
|VLM|SiliconFlow zai-org/GLM-4.5V，temperature0，max_tokens3072，timeout120秒，enable_thinking=false，不发送response_format|
|凭据|复用现有配置读取；服务或模型不匹配直接停止，不静默改用其他提供商|
|输出|严格校验13项字段、枚举、证据文本、unknown联动、target_status、finish_reason；拒绝重复JSON键、围栏/补括号、额外类别字段|
|新结果状态|ReviewResult.decision=attribute_pilot；原类别仅内部回显，属性/结构线索独立保存；全部review_required，不进入旧fusion评分或自动改类|

新适配器 `wastekg/llm/attribute_reviewer.py` 复用原配置类型和ReviewResult；`wastekg/yolo/attribute_evidence.py` 专门构建新双图。原reviewer及旧图像函数仍供历史路径兼容，不能拿它们处理新schema。原旧代码默认400 tokens不控制新入口，新入口显式固定3072；上限不是必需生成长度。

通用 `scripts/yolo/predict_candidates.py` 已改为C-60和默认候选下限0.01。旧 `paper_experiments/scripts/run_model_c_vlm_smoke.py` 是旧C历史复现实验，不作为当前入口。

## 2. 阈值如何处理

本次20个关注目标的属性小试**不应用0.30–0.85路由窗口**，否则高置信目标会被排除，无法检查不同属性是否可观察。准备记录明确保存routing_thresholds_applied=false、thresholds_calibrated=false。

旧通用PerceptionPolicy仍保留0.05/0.30/0.85及玻璃/石膏板例外，用于历史/原系统。新pilot直接调用盲属性适配器，不默认接受高分目标，不以这些旧值声称新实验已经标定。将来若通过通用流水线接入该适配器，进入VLM分支的attribute_pilot结果也会在专门分支停止，保存证据并转人工，不计算旧融合分。

正式三阈值实验需在属性与KG规则验证后另行冻结纯三阈值策略。当前没有悄悄修改线上风险策略或实现尚未经确认的自动材料改类。

## 3. 当前已准备的真实数据

- 12张图片，20个关注GT，20个成功配对候选；0个关注目标未配对。
- 4张实验室val、6张公开val、2张既有换背景开发图；关注GT标签覆盖11类。
- 各图候选数量：P01 2、P02 2、P03 2、P04 2、P05 73、P06 26、P07 7、P08 14、P09 112、P10 24、P11 93、P12 13；无图达到300上限。
- 20个关注候选分数约0.302–0.983，全部具有mask，无需bbox回退。低分候选较多的整图不自动追加API请求。
- 原图、候选缓存、双图、提示词及关键代码校验通过。已查看双图总览，部分mask含小碎片或局部误差，未用GT修补；目标对应与属性准确性仍需后续人工审核。

[准备清单](../../artifacts/attribute_pilot_v1_2_20260909/prepared.json)；[双图总览](../../artifacts/attribute_pilot_v1_2_20260909/prepared_pairs_contact.jpg)。总览里的编号/置信度仅供人工看，不进入实际VLM输入图片。

## 4. 用户在VS Code的操作

以下命令在PowerShell执行，不在Python的`>>>`中执行。

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -u scripts/llm/run_attribute_pilot.py check
```

check只核验已准备的图片、缓存和版本，不发网络请求。prepare已经完成，不需要重复执行。

需要开始付费小试时，用户执行：

```powershell
.\.venv\Scripts\python.exe -u scripts/llm/run_attribute_pilot.py run --limit 3 --allow-api
```

首批固定为P01_gt2、P03_gt2、P05_gt10，分别取预定图的首个配对目标。先查看三份响应及图片，不以是否符合期望类别为筛选依据。没有格式/目标对应方面的协议问题后，继续：

```powershell
.\.venv\Scripts\python.exe -u scripts/llm/run_attribute_pilot.py run --limit 20 --allow-api
```

limit是冻结调用顺序的累计上限，20包含前3项，不是再调用20项。已有终态缓存不重复调用；剩余最多17次逻辑请求。没有--allow-api，run拒绝执行。

若日后确需重新准备，必须指定新的空目录：

```powershell
.\.venv\Scripts\python.exe -u scripts/llm/run_attribute_pilot.py prepare --output artifacts/attribute_pilot_new_preparation --device 0
```

prepare只做本地推理与配对，拒绝覆盖已有目录。后续check/run需携带相同--output。修改核心代码或提示词后现有准备的哈希检查会拒绝通过；先明确升版并重新准备，不能手改哈希绕过检查。

## 5. 调用审计与异常

结果写在准备目录的responses/，每个候选一个JSON，包含状态、完整原响应、解析属性、每次HTTP尝试时间、可用request ID、返回model、usage与失败类型。输入不合法/缺密钥时不会伪记为HTTP调用。HTTP尝试不等于已计费成功，超时也不能假定未计费。

仅429、5xx、网络故障或超时最多重试一次同请求；格式错误和截断不重试。所有尝试都记录，因此20逻辑请求最坏可能多于20次网络尝试。未知token记null，不填0。

每次请求前独占创建pending记录，每次尝试前及结束后更新审计。程序中断后如缓存仍为pending，停止并要求核查，禁止静默重发。completed/failed终态缓存均不重抽响应；新发生失败会停止本批。用户核查后再次运行可以跳过该失败缓存继续后续候选，不能把失败样本从统计分母删掉。

旧通用流水线对新适配器读取actual_vlm_called及response_valid的真实审计状态，并保留structure_cues和attribute_evidence。历史适配器的旧计数方式仍属于历史行为，不用于新pilot成本统计。

## 6. 本地验证与尚未验证的范围

13项新契约/配对/缓存测试、6项旧流水线测试、3项旧一致性回归、11项旧reviewer测试通过。覆盖：新schema不误判为conflict；缺失/非法/截断拒绝；两图与无类别提示；多轮廓/空mask回退；新pilot不被旧融合接受；请求前错误无HTTP计数；仅传输重试；同候选缓存复用；pending阻止重发；一对一配对不重复占用候选。

此外完成实际C-60对12张图推理和20双图构建，check成功。没有运行远程VLM；因此API当日可用性、真实属性准确率、token与延迟仍未验证。KG自动规则是否改善分类也未验证，不能将本轮接线成功当作研究效果。
