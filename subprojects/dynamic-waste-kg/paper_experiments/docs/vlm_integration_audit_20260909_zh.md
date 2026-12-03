# VLM 调用、YOLO 衔接与阈值实际运行审查

后续实施见[新属性pilot运行说明](attribute_pilot_runtime_20260909_zh.md)。下列问题是修复前审查快照；新入口已统一双图、C-60、解析和日志，旧历史适配器仍保留，未把旧风险门控直接改成试验策略。

2026-09-09。只读源码、读取允许公开的配置字段，并做无网络模拟检查；没有付费调用、训练或运行逻辑修改。用户已认可v1.2提示词，但它尚未接入运行代码。本报告区分实际代码和设计协议。

## 1. 当前配置

本审查进程通过LLMReviewerConfig.from_environment读取到：SiliconFlow，模型zai-org/GLM-4.5V，temperature=0，max_tokens=400，timeout=30秒，response_format_json=false，disable_thinking=true。未输出密钥。配置优先级为环境变量、.env、本地配置、类默认值；其他终端或脚本覆盖可能不同，不能仅看类中1200的默认值推断实际预算。

调用路径是一次review构造一条chat/completions请求，图像转data URL放在同一user消息中，不是每张图片独立一次调用。当前未实现通用重试；普通review返回值未保留usage、request ID、finish_reason等完整响应审计信息，个别实验封装可额外记录原始响应。JSON模式关闭与已有接口经验一致；本次未验证远端服务可用性、权限或计费。

## 2. 当前默认路由

|置信度s|普通类别|glass、gypsum_board|
|---|---|---|
|s<0.05|丢弃|丢弃|
|0.05≤s<0.30|人工复核，不调用VLM|相同|
|0.30≤s<0.85|调用VLM|相同|
|s≥0.85|直接接受YOLO|仍调用VLM|

前提是reviewer已配置；缺少reviewer时应调用的分支转人工。accept_thresholds还允许逐类覆盖。本表是PerceptionPolicy默认值，不是已通过验证数据优化的三阈值。已用三类×七个边界分数的21条模拟记录核对实际流水线。

旧内部门槛仍存在：fusion_alpha=0.6，fusion_threshold=0.55，support_vic_threshold=0.8，mismatch_limit=2。新方案的规则集合裁决尚未替换这些参数。

## 3. 主要问题（按接入优先级）

1. **新提示词没有被运行代码加载。** reviewer.py使用内嵌旧提示词，同次请求带YOLO类别并要求hypothesis_check；不是用户认可的盲属性提取。对wastekg和scripts搜索没有新schema/结构线索的接入。
2. **新响应会被旧解析器误处理。** 新输出没有hypothesis_check或顶层evidence_reliability，无法进入旧属性路径，跌入类别兼容分支。将合法格式样例直接送入旧解析器，实测decision=conflict、class_name=unknown、保留属性数0。故不能只换提示文本。target_status、structure_cues、逐项evidence也尚未按新契约处理。
3. **图片协议不一致。** visual_review_evidence.py默认每侧15%扩边、JPEG95、橙色半透明填充；_visual_evidence_paths默认发送整图、裁剪、高亮三图。虽然可用send_original_image=false发送两图，仍不是新约定的20%扩边、PNG、洋红色纯轮廓两图。
4. **常用旧入口仍使用旧C。** scripts/yolo/predict_candidates.py固定旧20轮C；run_model_c_vlm_smoke.py同样使用旧C且推理conf=0.1，会提前过滤0.05–0.1区间。新C-60应使用artifacts/replay_bc60_evaluation_20260908/c/frozen/last.pt，而不能凭输出model='C'判身份。新pilot的0.01仅为候选池下限，不是Tp；实际阈值尚未标定。
5. **旧裁决仍有单属性放行问题。** 模拟concrete、score=0.30、只观察gray且high，流水线输出accepted。旧代码还把缺失观察等级回退为high，并只比较原YOLO类别。它没有实施新方案的跨类正向支持与保守改类规则。
6. **实际调用计数不准确。** actual_vlm_called在review方法之前即置true；缺少图像时，构造请求前抛ValueError，仍记录为已调用。本次离线复现确认。应区分计划复核、开始HTTP请求、收到响应、格式有效四种事件；否则成本统计不可靠。
7. **预算与异常校验未对齐。** 实际400输出上限与13项证据协议不一致，存在截断风险；不能断言一定截断。旧解析允许剥离围栏或截取JSON，没有严格schema验证及finish_reason检查。需要显式实验配置和响应校验，不能依赖本机环境默认值。

## 4. 正确的接入顺序

先接入v1.2文本、对应两图构建器和严格响应解析器；显式绑定C-60与模型配置；补全调用/响应成本审计。用离线模拟确认目标不可观察、格式错误等只会未决，不会被当成材料冲突。随后才跑已经选好的12图/最多20候选属性pilot。

该pilot是预选目标属性可用性检查，不以默认0.30–0.85区间限制全部试验对象，也不冒充完整路由实验；需标明selection_mode=attribute_pilot，逐项记未检出和未调用。盲属性提取的结果先保存并人工审核，不接旧融合规则自动接受。

正式三阈值实验再接入确认后的裁决规则，使用开发/验证数据标定Tp、Tr、Ta。纯三阈值离线实验显式关闭类别强制复核例外；线上原政策不静默更改。原本0.05/0.30/0.85仅保留为历史/默认比较起点。

## 5. 可复核依据

- [离线模拟原始结果](../../artifacts/vlm_integration_audit_20260909/offline_checks.json)：21个路由边界样例、新schema误解析、调用计数反例。模拟属性不是真实图像结果。
- [路由代码](../../wastekg/perception/routing.py)、[流水线](../../wastekg/perception/pipeline.py)。
- [请求与解析器](../../wastekg/llm/reviewer.py)、[旧图片构建器](../../wastekg/yolo/visual_review_evidence.py)。
- [候选入口](../../scripts/yolo/predict_candidates.py)、[旧单图调用入口](../scripts/run_model_c_vlm_smoke.py)。

结论：旧路径具备请求与状态流转骨架，但尚不具备新协议的端到端运行一致性；当前不宜直接拿它跑正式新实验。本次是审查结果，不是已完成修复声明。
