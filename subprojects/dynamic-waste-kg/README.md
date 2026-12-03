# Dynamic Waste Knowledge Graph

2026-09-25 当前视觉复核主线：[纯三阈值Qwen复核](docs/pure_qwen_verification_zh.md)。入口`scripts/llm/run_pure_qwen_verifier.py`，不含玻璃/石膏板类别例外；V3响应不含`decision`或VLM自报置信度，有效VLM Top-1与YOLO类别一致时确认原类别，不一致或调用失败转人工复核。模型C冻结测试工作点为`Tp=0.02, Tr=0.40, Ta=0.80`；[独立公开test](paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md)支持定位有效实例上的高精度条件语义确认，但同自动输出量下相对纯YOLO的端到端增益区间跨0，不能声称总体性能显著提升。[当前感知—KG接口](docs/selective_qwen_kg_integration_zh.md)定义了状态与事件写入规则。

2026-09-10 历史VLM/KG方法：[五字段有符号视觉一致性](paper_experiments/docs/signed_consistency_v1_zh.md)。仅用于历史属性/KG实验复现。

2026-09-09 历史VLM小试入口：[C-60＋盲属性协议运行说明](paper_experiments/docs/attribute_pilot_runtime_20260909_zh.md)。scripts/llm/run_attribute_pilot.py仅用于该历史属性实验，以下旧协议内容保留其历史适用范围。

统一事实入口：[当前研究基线](docs/current_research_baseline_20260925_zh.md)。当前视觉主线见[YOLO—Qwen—KG统一逻辑](docs/vlm_system_logic_zh.md)；旧属性一致性方法只用于历史复现。


本子项目是动态建筑废弃物系统的知识图谱状态层。它负责数据处理、感知结果接入、知识状态维护、VLM/LLM 复核、RGB-D 辅助、图谱导出和面向多智能体/ROS2 的结构化接口。

当前稳定设计：

```text
10 个明确视觉类别 + 系统逻辑生成 unknown
```

10类为 `mineral_aggregate, tile, wood, gypsum_board, foam, metal, soft_plastic, hard_plastic, paperboard, glass`。历史 `concrete/brick` 在运行时统一映射为 `mineral_aggregate`，只在来源记录与旧实验中保留。YOLO负责检测、实例分割和提出类别假设；当前Qwen路径只确认YOLO类别，不自动改类；知识图谱负责长期类别先验、短期实例状态、`unknown`复核入口、事件日志和规划接口。旧的属性一致性路径只用于历史实验复现。

知识图谱的只读规划接口临时输出候选快照，包括 `recognition_status`、`current_handling_policy`、`task_status`、`attempt_count`、深度、遮挡、NEAR 数量和类别先验。完整候选不复制进 LangGraph State；State 只保存 Scene、待复核/可执行 ID 和 KG 引用。第一阶段规划器只做硬过滤与无权重字典序。

## 快速入口

1. [文档导航](docs/README.md)
2. [当前研究基线](docs/current_research_baseline_20260925_zh.md)
3. [文档一致性复核报告](docs/document_consistency_audit_20260925_zh.md)
4. [长期知识层种子说明](docs/knowledge_seed_zh.md)
5. [三层知识图谱运行与联动指南](docs/knowledge_graph_runtime_zh.md)
6. [选择性 Qwen 与三层知识图谱接口](docs/selective_qwen_kg_integration_zh.md)
7. [YOLO + Qwen接入指南](docs/yolo_llm_integration_zh.md)
8. [Neo4j 存储与可视化建议](docs/neo4j_storage_zh.md)
9. [独立三层知识图谱工作台](visualizations/kg_atlas/README.md)：图谱、动作与反馈、长期类别和事件目录；与人机交互控制台分开。

## 当前结构

```text
dynamic-waste-kg/
  wastekg/
    core/          # 类别体系、数据模型、长期知识种子
    data/          # 数据集审计、合并、冻结、分组
    yolo/          # YOLO runtime、图像预测、分割评估
    llm/           # OpenAI-compatible/DeepSeek 复核器
    perception/    # 感知流水线与 VisionPacket 适配
    rgbd/          # RealSense、RGB-D IO、几何补全
    graph/         # 内存图谱、查询、JSON/Mermaid/Neo4j 导出
    interfaces/    # LangGraph/ROS2 对接契约
    paper/         # 小论文实验可复用逻辑
  scripts/
    data/          # 数据处理命令行入口
    yolo/          # YOLO 训练、评估、样本筛选入口
    llm/           # LLM 配置检查入口
    rgbd/          # RGB-D 采集和接入入口
    graph/         # 图谱预测、Neo4j 导入导出入口
    paper/         # 论文实验样本导出入口
    tools/         # 可复用小工具
  docs/            # 当前主线关键文档
  datasets/docs/   # 数据来源、合并、清洗、审计和中间数据处理说明
  paper_experiments/
  visualizations/kg_atlas/  # 独立静态知识图谱工作台与固定E4证据图
  tests/
```

旧的根目录扁平兼容包装已移除。新代码必须导入领域子包，例如 `wastekg.core.models`、`wastekg.data.audit`、`wastekg.llm.reviewer`。

## 职责边界

`dynamic-waste-kg` 负责：

- 长期类别知识。
- 短期对象记忆。
- `unknown` 对象记忆入口。
- 事件日志。
- YOLO/RealSense/VLM 到图谱的输入适配。
- Neo4j 导出和可视化。
- 给 LangGraph 输出只读候选快照和 `graph_state`，供确定性资格校验与单步行动规划使用。

`dynamic-waste-kg` 不负责：

- LangGraph 多智能体编排。
- ROS2 机械臂控制节点。
- MoveIt 运动规划实现。
- 最终 UI。
- 完整机器人安全系统。

当前 `dynamic-waste-agent` 已提供 `WasteKgRuntimeAdapter`，可将 Agent 的只读候选查询以及感知、规划、人工复核、执行和动作后场景转移等受控写入接到本子项目的内存 `KnowledgeGraph`。`Neo4jGraphMirror` 可在每次 `kg_writer` 提交后，先确保 Schema，再以单个受控数据事务把三层图谱镜像到 Neo4j，并同步刷新 UI 快照；Agent 仍不能提交任意 Cypher。VLM复核与动作后状态迁移见[方法说明](docs/vlm_and_post_action_kg_update_zh.md)。


## 导出到 UI

`dynamic-waste-ui` 当前通过 JSON snapshot 接入知识图谱状态。刷新 UI 数据时运行：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\graph\export_ui_snapshot.py --output ..\dynamic-waste-ui\public\data\kg-snapshot.json
```

若已有真实 `KnowledgeGraph.to_dict()` 快照，可使用：

```powershell
.\.venv\Scripts\python.exe scripts\graph\export_ui_snapshot.py --input artifacts\graph_snapshot.json --output ..\dynamic-waste-ui\public\data\kg-snapshot.json
```

该导出会压缩为 UI 需要的关键字段，并确保 `unknown` 只作为短期实例状态，不作为长期类别知识。

## 运行测试

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## 训练入口

涉及训练时，AI代理只给出命令和参数建议，不在沙盒中启动训练。当前模型A与C已经完成；后续若训练新版本，必须先在数据版本文档中冻结类别映射、数据入口、初始化权重、run名称和显存配置，再由用户运行，避免误用旧11类或历史actionable数据。

## 产物边界

- `datasets/`：本地数据集，不进入 Git；`datasets/docs/` 例外，允许提交数据说明文档。
- `outputs/yolo_runs/`：YOLO/Ultralytics 训练、验证或预测产物，不进入 Git。
- `artifacts/`：临时导出、图像样本和分析产物，不进入 Git。
- `paper_experiments/`：小论文实验协议、脚本、结果索引和补充文档。
