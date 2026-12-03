# 论文启发的条件式 VLM 复核方案

日期：2026-09-22  
状态：候选实验协议；尚未替换当前纯三阈值 Qwen 入口。36项配对诊断已完成，P1/P2和独立目标门控均未超过现有P0，结果见[条件式提示词配对诊断](conditional_prompt_ablation36_results_20260922_zh.md)。

## 1. 研究依据与适用边界

参考论文为 *Prompt-Guided Semantic Verification with Vision Language Model: A Post-Detection Framework for UAV-Based Vehicle Detection in Adverse Weather Conditions*（Luleå University of Technology，2025，硕士学位论文）。论文采用“YOLO 检测，再由 VLM 验证”的两阶段框架：YOLO 以较低置信度生成车辆候选，候选框扩边 10% 后裁剪并送入 Gemma-3；VLM只回答候选是否为车辆。论文比较了 zero-shot、meta-prompt、cascade、few-shot、chain-of-thought 和 region-based prompting。

论文报告，检测匹配口径下 YOLO 基线 precision 为 81.01%、recall 被定义为 100%；最佳单一 meta-prompt 达到 93.77% precision 和 98.71% recall；三阶段 cascade 达到 95.45% precision 和 96.75% recall。与此同时，few-shot、长链式推理和仅依赖整图坐标定位的 region-based prompting 明显变差。这说明简短、明确、包含正向目标和负向干扰物的语义脚手架可能有用，但提示越长、推理步骤越多并不必然越好。

该证据不能直接外推到本项目，原因包括：

1. 原论文是“车辆/非车辆”单类别二元验证，本项目是 10 类建筑废弃物实例分割；
2. 原论文主要过滤明显假阳性，本项目还存在掩膜混入邻物、重复候选和类别边界不一致；
3. 原论文使用 Gemma-3 和 NVD，未验证 Qwen、GLM 或建筑废弃物；
4. 原论文是硕士论文，且提示选择与评价集隔离方式描述有限；
5. 本项目 YOLO 在有效定位后的类别准确率已经较高，可供 VLM 改善的空间小于原论文。

因此，本项目只吸收其“条件式二元验证、简短正负语义提示、检测匹配评价和级联作为消融”的思想，不照搬模型、阈值、三次调用或性能数值。

## 2. 当前方法失败点

旧的纯 Qwen 方法让 VLM 在完整类别集中独立给出 Top-1，然后程序只在其与 YOLO 相同时接受。原始验证标签的全量回放表明，中置信区间共有 262 个候选，只有 74 个与 GT 几何匹配；Qwen 确认的 131 个候选中，90 个仍是未匹配、重复或定位不合格候选。虽然在已经几何匹配的确认项上语义精度达到 40/41，但端到端确认精度只有 40/131。

这说明当前主要问题不是 VLM 不会说出材料名，而是它没有被明确要求区分：

- 标记是否对应一个单一、可辨认的目标；
- 该目标的可见外观是否支持当前类别假设。

论文的单类“car / non-car”验证将这两件事隐式合并。本项目是多类任务，必须显式拆开，但不增加新的连续质量分数或第四个阈值。

## 3. 修订后的总体流程

YOLO11-seg 对实例 \(i\) 输出：

\[
D_i=(B_i,M_i,\hat c_i,C_i),
\]

其中 \(B_i\) 为框、\(M_i\) 为掩膜、\(\hat c_i\) 为候选类别、\(C_i\) 为 YOLO 置信度。

三阈值仍只承担外层路由：

\[
R_i=
\begin{cases}
\mathrm{discarded}, & C_i<T_p,\\
\mathrm{review\_required}, & T_p\le C_i<T_r,\\
\mathrm{VLM\_review}, & T_r\le C_i<T_a,\\
\mathrm{YOLO\_accepted}, & C_i\ge T_a.
\end{cases}
\]

当前旧模型 C 的开发工作点 \((T_p,T_r,T_a)=(0.10,0.20,0.80)\) 只作为协议联调起点。新的 10 类 YOLO 权重产生后，必须在其验证集重新选择三阈值，不能直接继承旧值。

对 \(T_r\le C_i<T_a\) 的候选，VLM 不再做开放式 10 类分类，而是接收 YOLO 候选类别 \(\hat c_i\) 及该类别的简短视觉参照，执行两个离散判断：

1. `target_status`：标记是否对应一个单一、可辨认的目标；
2. `verdict`：可见证据是否支持给定的候选类别。

定义：

\[
V_i=\mathbf 1(\mathrm{target\_status}_i=\mathrm{single\_target})
\cdot
\mathbf 1(\mathrm{verdict}_i=\mathrm{support}).
\]

最终自动接受指示量为：

\[
Z_i=\mathbf 1(C_i\ge T_a)
+\mathbf 1(T_r\le C_i<T_a)V_i.
\]

两个分支互斥，因此 \(Z_i\in\{0,1\}\)。VLM 输出 `conflict` 或 `insufficient`，目标混杂、不可见、疑似背景，以及 API/JSON 失败时，都进入 `review_required`。VLM 不修改类别、不生成新掩膜，也不输出未经标定的 0--1 置信度。

## 4. 双图输入

每个候选只进行一次请求，输入固定为两张图：

1. **图 1：上下文定位图。** 保留原场景上下文，以轮廓和候选编号标出待复核目标，用于避免 VLM 观察错对象；
2. **图 2：无覆盖的扩边 RGB 裁剪。** 保留真实颜色、纹理和边缘，用于类别验证。

这比仅给整图坐标更适合本项目。参考论文的 region-based prompting 在小目标上明显下降，而裁剪输入更稳定。扩边比例不直接照搬论文的 10%；应在固定验证子集上比较 10%、20% 和现有设置，选择候选验证精度与目标混入率的折中点。该比较改变图像预处理版本，但不改变提示词语义。

小目标放大只改善显示尺度，不能恢复原图不存在的细节。插值后的目标若仍不可辨认，VLM必须输出 `unobservable` 或 `insufficient`，不得因放大而猜测。

## 5. KG 在调用中的职责

KG 不向 VLM 提供危险度、可抓取性、密度等不可从 RGB 图像确认的信息。针对 YOLO 候选类别，KG 只提供两类短文本：

- `positive_visual_reference`：本类可见且具有类别意义的典型线索；
- `negative_contrasts`：最容易混淆的 1--2 类及可见差异。

例如候选为 `hard_plastic` 时，可以强调“保持刚性形状、表面连续、可能有模制边缘”，并指出“薄膜褶皱和塌软外形更支持 soft_plastic；多孔珠粒结构更支持 foam”。这些描述是复核提示，不是材料鉴定标准，也不得写成所有实例都必须具备的充分必要条件。

KG 的长期处置知识继续服务机械臂规划，不重复发送给 VLM。VLM 复核事件、提示版本、图像哈希和程序裁决写回 KG，用于追溯；分类判断仍由确定性 Python 规则执行。

## 6. 固定提示词接口

候选协议文件位于：

- `paper_experiments/protocols/conditional_verifier_v1/system.txt`
- `paper_experiments/protocols/conditional_verifier_v1/user_template.txt`
- `paper_experiments/protocols/conditional_verifier_v1/response_schema.json`

输出仅包含：

```json
{
  "schema_version": "conditional_verifier_v1",
  "target_status": "single_target",
  "verdict": "support",
  "visible_evidence": ["目标呈连续刚性管状", "表面平滑且有模制边缘"]
}
```

`target_status` 允许：

- `single_target`：标记主要对应一个可辨认目标；
- `mixed_or_ambiguous`：标记明显混入多个目标或无法确定主目标；
- `not_target`：标记区域主要是背景或不构成独立物体；
- `unobservable`：目标太小、模糊、遮挡或曝光异常，证据不足。

`verdict` 允许：

- `support`：可见证据支持候选类别；
- `conflict`：可见证据与候选类别明显冲突；
- `insufficient`：没有足够证据确认或否定。

只有 `single_target + support` 可以自动接受。其他组合均不自动改类。

## 7. 必须进行的三组提示消融

为避免把“告诉 VLM 候选类别”与“加入 KG 视觉描述”的贡献混在一起，正式验证至少比较：

| 版本 | VLM 输入语义 | 目的 |
|---|---|---|
| P0 | 当前独立闭集分类，不告知 YOLO 类别 | 保留现有基线 |
| P1 | 告知候选类别，只做二元支持/不支持 | 检验条件验证本身 |
| P2 | P1 + KG 正向视觉参照 + 易混淆负向对照 | 检验知识约束语义脚手架 |

三版必须使用同一候选集合、同一双图、同一 VLM、同一解码设置和同一 GT。P2 只有在超过 P1 时，才能将收益归因于 KG 提供的视觉描述；否则 KG 只保留状态管理和机械臂知识职责。

参考论文的三阶段 cascade 不进入主方法。只有当 P2 单次调用已经在完整候选上超过同数量 YOLO 基线后，才增加 P3 作为独立消融：对 P2 首次 `support` 的候选再用一个高精度负向对照提示复核，并要求两次均支持。否则直接做三次调用只会增加成本和相关错误。

## 8. 评价口径

评价集必须是新的 10 类模型验证候选全集，不能预先人工筛掉困难候选。对每个候选定义运行真值：只有与可操作 GT 达到预设 mask IoU 且类别正确，才记为可自动接受的正例；未匹配、重复、定位不合格或类别错误均为负例。

对于自动接受集合 \(\mathcal A\)，报告：

\[
P_{auto}=\frac{N_{correct,accepted}}{N_{accepted}},
\qquad
C_{auto}=\frac{N_{accepted}}{N_{candidate}(C_i\ge T_p)},
\]

\[
R_{correct}=\frac{N_{correct,accepted}}{N_{GT,actionable}}.
\]

同时报告：

1. `unmatched false-accept rate`：未匹配、重复或定位不合格候选被 VLM 接受的比例；
2. `correct retention rate`：原本正确候选被自动保留的比例；
3. `error interception rate`：原本错误候选被转入复核的比例；
4. 相同自动接受数量下，与按 YOLO 置信度排序的纯 YOLO 对照相比的净正确数：

\[
\Delta N_{same}=N_{correct,VLM}-N_{correct,YOLO\text{-}same\text{-}count}.
\]

不能只报告“复核后精度提高”，因为减少自动接受数量本身就会提高精度。主结论应来自风险--覆盖曲线及 \(\Delta N_{same}\)。

## 9. 实施顺序

1. 先训练并固定新的 10 类 YOLO A/C 权重；
2. 在 10 类验证集重新生成低置信候选缓存并选择 \(T_p,T_r,T_a\)；
3. 冻结双图生成参数、Qwen 版本、temperature=0、提示文本和 JSON schema；
4. 在同一中置信候选上依次运行 P0、P1、P2；
5. 先检查 `single_target` 判定是否减少当前大量未匹配候选的错误接受；
6. 仅当 P2 的 \(\Delta N_{same}>0\) 且结果在 bootstrap 置信区间或重复抽样下稳定时，再测试 P3 cascade；
7. 独立测试集只运行一次冻结后的最佳方案，不再调提示词或阈值。

## 10. 当前结论

可以参考该论文调整 VLM，但不能假定“给定 YOLO 类别后的二元验证”必然优于独立分类。36项配对诊断中，P1出现候选确认偏向；P2提高正确保留率但未提高接受精度；独立目标门控也不能可靠识别异常掩膜。因此三阈值继续保持不变，条件式提示仅作为后续新10类模型上的候选消融，不替换当前入口。

是否真正提升必须由新10类模型上 P0/P1/P2 的完整验证集同候选、同覆盖量比较决定。参考论文提供方法动机，不能替代本项目结果；若条件式方法仍不能降低未匹配候选错误接受率，则VLM只保留为人工复核辅助，不进入自动接受链路。
