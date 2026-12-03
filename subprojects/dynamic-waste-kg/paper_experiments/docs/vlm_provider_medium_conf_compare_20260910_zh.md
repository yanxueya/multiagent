# 中置信候选上的 GLM-4.5V 与 Qwen3.8-Max 属性复核对照

更新日期：2026-09-10。

## 1. 为什么重新选样

首次五字段小试包含两个置信度超过 0.94 的目标。按暂定三阈值 `Tp=.05、Tr=.30、Ta=.85`，它们属于高置信直接接受区，不适合评价 VLM 在主要复核区间的实际作用。那一轮只保留为接口连通与提示词格式检查，不再解释为三阈值路由效果。

本轮改用 4 个满足 `0.30 <= C < 0.85` 的已有标注目标，完全复用冻结的 C-60 YOLO 输出、双图证据、五字段提示词和 KG 原型，无需重拍图片：

|目标|人工真值|YOLO假设|C|假设状态|
|---|---|---|---:|---|
|P05_gt10|gypsum_board|gypsum_board|0.3016|正确|
|P09_gt12|tile|gypsum_board|0.6247|错误|
|P11_gt9|brick|hard_plastic|0.3996|错误|
|P12_gt5|concrete|foam|0.5122|错误|

这组小试同时检查正确假设能否得到支持，以及错误假设能否被语义证据拦截。样本是针对失效模式选择的开发样本，不用于报告总体准确率。

## 2. 模型与接口

- GLM：`zai-org/GLM-4.5V`，SiliconFlow OpenAI-compatible API。
- Qwen：`qwen3.8-max`，阿里云百炼 DashScope OpenAI-compatible API。
- 两模型使用完全相同的 system/user prompt、字段词表、图片顺序和 JSON 解析器。
- 两模型均显式关闭思考模式；这是结构化属性抽取，不需要长推理链。
- 每个模型对每个目标只产生一个正式有效响应，结果按 provider 分目录保存。

Qwen 在未显式关闭默认思考时出现 3 次远端断连：第一次单请求失败，第二轮的两次受控尝试均失败，约 33--36 秒断开。模型 ID 与凭据已经通过 `/models` 和极小文本请求验证。根据百炼接口说明加入顶层 `enable_thinking=false` 后，4 个双图请求均第一次成功。失败响应及审计日志保留，不纳入属性结果。

## 3. 什么是 S

对 YOLO 提出的类别假设 k，VLM 输出属性值和可观测度。Python 将每个属性与 KG 中 k 类原型比较：命中支持集合时 `r_kj=+1`，命中显式冲突集合时 `r_kj=-1`，其余为 `0`。一致性分为：

`S_k = sum(o_j r_kj) / sum(o_j)`。

因此 S 表示“当前可见属性平均而言是否支持 YOLO 的这个类别假设”。S 接近 1 表示支持较多，接近 0 表示大多中性或支持与冲突抵消，接近 -1 表示存在强冲突。S 不是分类概率，也不表示该类别相对于其他 10 类更优。

最后一条边界是本轮暴露出的核心问题：如果多个类别共享 `opaque、low、rough、irregular`，一个错误类别也可能得到较高 S。

## 4. 两模型结果

|目标|模型|五字段属性|S|F (`alpha=.5`)|`T_f=.55`决策|
|---|---|---|---:|---:|---|
|P05_gt10|GLM|opaque, low, rough, irregular, shard_like|0.400|0.5008|review_required|
|P05_gt10|Qwen|opaque, low, smooth, irregular, slab_like|0.800|0.6008|accepted|
|P09_gt12|GLM|opaque, low, rough, irregular, irregular_fragment|0.400|0.6624|accepted|
|P09_gt12|Qwen|opaque, low, rough(0.5), irregular, slab_like(0.5)|0.625|0.7186|accepted|
|P11_gt9|GLM|opaque, low, smooth, angular, block_like|0.400|0.5498|review_required|
|P11_gt9|Qwen|opaque, low, smooth, regular, slab_like|0.400|0.5498|review_required|
|P12_gt5|GLM|opaque, low, rough, irregular, irregular_fragment|0.800|0.7061|accepted|
|P12_gt5|Qwen|opaque, low, rough, irregular, block_like|0.800|0.7061|accepted|

两个模型的决策模式几乎相同：都只拦下了 P11 这一项错误 YOLO 假设；P09 和 P12 两项错误假设均被接受。GLM 还拒绝了正确的 P05，Qwen则接受 P05。在这组有意选择的 1 正确、3 错误样本中，当前规则对错误假设的拦截为 1/3，不能证明已有融合方案有效。

成功响应的总 token 为 GLM 4456、Qwen 4616；服务端记录总延迟分别约 35.89 秒和 32.86 秒。Qwen 的失败尝试没有返回 usage，不能确定是否产生账单，也不计入成功调用 token。

## 5. 属性稳定性

4个目标×5字段共20个字段中，两模型取值相同14项，表面一致率为70%。分字段一致次数为：

|字段|相同/4|
|---|---:|
|transparency|4/4|
|glossiness|4/4|
|surface_texture|3/4|
|edge_shape|3/4|
|shape_hint|0/4|

`shape_hint` 在四个目标上全部不一致，说明它是当前接口中最不稳定的字段。P05中Qwen的 `smooth + slab_like` 比GLM的 `rough + shard_like`更符合大板状石膏板；P11中两个模型分别给出 `angular + block_like` 和 `regular + slab_like`。这说明不能仅凭VLM自报可观测度判断属性正确，仍需开发集人工属性标注。

## 6. 为什么当前 S 没有充分发挥 VLM

P12 的真值是 concrete，YOLO错误假设为 foam。两模型都观察到 `opaque、low、rough、irregular`，而现有 foam 原型把 `opaque、low、irregular、irregular_fragment/block_like` 都视为支持，所以错误 foam 假设得到 S=0.8。VLM实际上看到了较合理的外观，问题发生在程序把通用属性解释成了强类别证据。

P09也类似：`opaque + low` 同时支持 gypsum_board 和多个不透明低光泽类别。当前 S 只问“是否可以与该类别相容”，没有问“这些证据是否比其他类别更支持该类别”。因此降低 alpha 来增加 VLM 权重会放大错误 S，不能解决问题。

## 7. 更科学且仍保持角色边界的改进

VLM继续只提取属性，不读取YOLO类别，也不直接改类别。Python增加两个简单量：

1. 假设兼容度 `S_c`：保留当前分数；
2. 对比余量 `Delta_c = S_c - max(S_k, k != c)`：衡量YOLO假设相对最相似替代类别是否具有独特支持。

程序仍不采用替代类别作为新标签。`Delta_c`较小或为负只表示证据不具有排他性，应进入人工复核。这比单独提高VLM融合权重更安全，因为它直接处理类别原型重叠问题。

本轮离线诊断中，三个错误YOLO假设的Delta均为负：GLM分别为-0.60、-0.40、-0.20；Qwen分别为-0.375、-0.60、-0.20。它们都可被对比余量识别为“缺乏独特支持”。但正确的P05也出现GLM=-0.40、Qwen=0，说明当前原型区分度和属性提取还不足，不能立即固定Delta阈值。

同时应降低通用属性的类别证据强度。可以由KG自动计算属性值的信息量，而不是人工随意赋权。设11类中有 `n_j(v)` 类把值 v 列为支持，则：

`w_j(v) = log(11 / n_j(v)) / log(11)`。

被许多类别共享的 `opaque、low` 权重自然较低；较少类别共享的 `porous、layered、transparent` 权重较高。加权兼容度为：

`S_k^w = sum(o_j w_j r_kj) / sum(o_j w_j)`。

这一权重完全由已公开的KG原型推导，不需要声称人工可靠性，也不让VLM直接分类。最终应在validation上用YOLO假设是否正确作为二元标签，对 `C、S_c^w、Delta_c` 做逻辑回归或保序校准，得到可解释的正确性概率；独立测试集只评价，不调参。

## 8. 加权一致性与对比余量的实际离线结果

上述方案现已实现为独立离线分析，没有替换线上裁决，也没有产生新的API调用。11类原型导出的典型权重符合预期：`opaque=0.133`、`low=0.188`、`irregular=0.133`，而`porous=1.000`、`layered=0.711`、`transparent=1.000`。通用属性因此不再与稀有属性等权。

|模型|目标|YOLO是否正确|加权一致性 Sw|最强替代类/分数|Delta|
|---|---|---|---:|---|---:|
|GLM|P05 gypsum_board|是|0.2025|tile / 0.6505|-0.4480|
|GLM|P09 gypsum_board|否|0.2667|brick / 1.0000|-0.7333|
|GLM|P11 hard_plastic|否|0.4387|brick / 0.8356|-0.3969|
|GLM|P12 foam|否|0.6498|brick / 1.0000|-0.3502|
|Qwen|P05 gypsum_board|是|0.8823|tile / 0.8823|0.0000|
|Qwen|P09 gypsum_board|否|0.6076|wood / 1.0000|-0.3924|
|Qwen|P11 hard_plastic|否|0.4049|gypsum_board / 1.0000|-0.5951|
|Qwen|P12 foam|否|0.6749|brick / 1.0000|-0.3251|

三个错误YOLO假设在两个VLM下均得到负Delta，所以对比余量确实比原始S更敏感于错误假设。但正确P05在GLM下同样为负，在Qwen下也只是与tile并列。若立即采用`Delta>0`作为硬接受条件，本轮8个模型—目标组合将全部进入复核，错误接受下降但自动通过率也降为0。这说明Delta适合作为融合特征或保守否决证据，尚不适合作为未经标定的单独硬阈值。

加权后错误P09和P12的Sw仍分别可达到0.6076和0.6749，进一步证明信息权重只能抑制通用证据，不能单独解决原型重叠和VLM属性误差。最强替代类也不总是真值类别，因此替代分数只用于判断YOLO假设是否缺乏排他性，不能用于自动改类。

机器可读结果保存在`artifacts/attribute_provider_compare_20260910/weighted_contrastive_summary.json`；复现入口为`scripts/llm/analyze_contrastive_consistency.py`。

## 9. 当前决定

当前五字段提示词和双图输入可以继续保留，GLM与Qwen接口都已经跑通。暂不通过降低alpha扩大VLM作用，也不冻结`T_f=.55`。加权兼容度和对比余量已完成首轮离线消融；下一步应扩大已有开发样本的人工属性审核，重点检查`shape_hint`，并用更多正确与错误YOLO假设判断Delta应作为连续融合特征还是保守门控。在线系统没有必要同时调用两个VLM，双模型只用于开发阶段比较。
