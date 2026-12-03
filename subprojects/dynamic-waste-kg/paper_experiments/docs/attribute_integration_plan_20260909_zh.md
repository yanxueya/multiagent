# 属性协议接入实施计划

依据用户批准的v1.2提示词与2026-09-09审查。目标：在KG子项目提供C-60→两图→盲属性请求→严格解析→待人工审核的可复现pilot入口。仅新实验使用；旧历史实验保留，但当前入口明确指向新协议。不训练、不由代理调用付费API。

1. 写本地契约测试：新JSON保留、非法字段/未知联动/截断拒绝、请求无YOLO类别、只两图、请求前失败不计网络调用、pilot不进入旧融合。
2. wastekg/llm/attribute_reviewer.py：复用配置与ReviewResult，单独封装冻结提示词、严格校验、HTTP尝试与原响应审计。扩展ReviewResult为兼容默认字段。
3. wastekg/yolo/attribute_evidence.py：原RGB扩边20%，同步缩放，预测mask所有外轮廓，PNG，两图哈希。无mask回退框。
4. wastekg/paper/attribute_pilot.py及scripts/llm/run_attribute_pilot.py：prepare仅推理/配对/保存；run显式允许网络才请求，支持分批与已完成缓存跳过，崩溃中的请求禁止静默重发。
5. pipeline显式隔离新protocol状态；候选通用入口改为C-60。旧历史smoke入口加弃用说明，不覆盖旧结果。
6. 运行针对性测试与12张现有图的本地prepare，核对权重、候选、掩膜、响应预检、状态与计数；更新运行文档。正式KG规则改类需属性pilot后确认，当前所有VLM结果均待审核。

验证不包含真实API可用性与属性准确率；这两项须后续用户启动小试确认。所有新配置、输入图片及代码摘要写入准备清单；提示词不因单图结果临时改变。
