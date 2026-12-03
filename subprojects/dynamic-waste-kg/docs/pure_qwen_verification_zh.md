# 当前纯三阈值Qwen复核入口

2026-09-25状态：无玻璃/石膏板类别例外；Qwen只确认YOLO，不修改类别。当前采用规则只比较Qwen Top-1与YOLO类别，不使用`supported/ambiguous/unknown`决定接受。模型C公开val候选完成700项候选级概率样本复核后，冻结`Tp=0.02, Tr=0.40, Ta=0.80`并在独立公开test上按400项概率样本一次性检验。独立test支持定位有效实例上的高精度语义确认，但同自动输出数的端到端增益区间跨0。详见[Top-1一致性区间重估](../paper_experiments/docs/top1_agreement_interval_reassessment_20260924_zh.md)和[独立测试结果](../paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md)。

提示词版本必须分开报告：阈值开发与独立test的已发生调用使用历史五字段V1提示词，回放时忽略`decision`并采用Top-1一致规则；当前新调用使用四字段`pure_qwen_top1_v3`。两者裁决规则一致，但提示词并不相同，因此独立test不能被写成V3提示词的直接验证。历史协议见[矿物10类V1提示词](../paper_experiments/protocols/mineral10_pure_qwen_v1/prompt.md)，当前协议见[V3提示词](../paper_experiments/protocols/mineral10_pure_qwen_v3/prompt.md)。

## 唯一决策规则

对已完成冻结YOLO推理的候选，定义置信度c、YOLO类别y和Qwen意见v：

\[
h=\mathbf1(T_r\le c<T_a),\qquad
a=\mathbf1(y_v=y),\qquad
z=\mathbf1(c\ge T_a)+ha.
\]

其中h是是否需要调用，a是Top-1类别一致性，z是是否自动接受，两个自动接受分支互斥。所有类别均用同一规则。c<Tp为discarded；Tp<=c<Tr为review_required；复核区间内Top-1与YOLO同类时接受。Top-1不一致、非法响应、缺失缓存或网络失败均为review_required，保留yolo_class，但final_class=null。V3响应已经删除`decision`字段；可见证据只用于审计，不进入z的计算。仅accepted时final_class等于原YOLO类别。Qwen的候选类别不能用于替换final_class。框与掩膜引用原始输入，不由VLM修改。

## 执行入口

核心决策：`wastekg/perception/pure_qwen_verifier.py`。
命令行入口：`scripts/llm/run_pure_qwen_verifier.py`。

输入为冻结双图manifest：system、user、items；每项包含id、yolo_class、confidence、paths（两图）、hashes。模型与提示词、双图输入必须匹配原缓存；脚本核对完整请求哈希，不依赖同名ID认定可复用。YOLO类别与置信度作为本地裁决输入，不进入构造的请求消息。新10类实验不得读取旧11类manifest或响应缓存，也不得把V1响应标记为V3响应。

在kg子项目目录运行缓存回放：

```powershell
.\.venv\Scripts\python.exe scripts/llm/run_pure_qwen_verifier.py --manifest artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json --responses artifacts/waste10_full_C_vlm_probability_recalibration_20260923/qwen_run/responses_qwen --out artifacts/pure_qwen_top1_agreement_replay --tp 0.02 --tr 0.40 --ta 0.80
```

默认不发网络请求。明确添加`--allow-api`时，只为路由要求且不存在缓存的项调用Qwen，使用现有凭据配置，temperature=0、enable_thinking=False、max_tokens=1536。已有失败项仍为待复核，不自动重复计费。输出目录不得已存在。请使用新输出目录；新的API响应保存在该输出目录的responses_qwen中。

旧`build_records_with_optional_review`和`PerceptionPolicy`仍属属性/KG历史通用路径，其中含类别例外与融合参数，不用于当前纯Qwen三阈值实验。正式测试必须使用本入口的规则，不能直接把旧通用路径称为同一个实验系统。

## 验证记录

164项缺口清单回放：34 discarded、37 review_required、93 accepted，需要VLM的25项全部从缓存读取。268项中置信清单回放：126 accepted、142 review_required，需要VLM的268项按缓存检查。两次回放HTTP调用均为0。这里报告路由计数，不报告准确率；无人工真值的候选不能据此计算分类正确率。

## 后续样本设计

本轮概率样本在`0.30–0.90`的七个置信层各固定抽取100项，是分层验证样本，不是验证集自然频率总体。该结果属于同一val上的阈值开发。选择过程不使用加权总分：`Ta`取高置信YOLO直接分支精度首次达到95%的最低测试点，随后`Tr`取复核区间Top-1一致接受精度首次达到95%的最低测试点，由此得到`Tr=0.40, Ta=0.80`。2026-09-25已在独立test上一次性确认，未依据test反向调整阈值或提示词；test结论必须与验证集开发结果分开报告。

阈值参数必须显式传入，本入口不自动选择阈值。`0.02/0.40/0.80`是当前模型C、640输入和固定NMS下预先锁定的工作点，不是跨模型通用常数。对独立test只报告该预先锁定规则，不得依据test反向调参；旧网格与旧候选匹配口径不能用来替代当前独立检验。
