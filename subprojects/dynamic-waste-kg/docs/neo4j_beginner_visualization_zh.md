# Neo4j 新手可视化教程

本教程只使用当前导出标签和关系。先阅读 [Neo4j 存储与导出规范](neo4j_storage_zh.md) 可了解字段边界。人机交互工作台与 Neo4j Browser 是两个界面：前者看任务状态和图像，后者检查数据库节点、关系和属性。

## 当前可复现的实测案例

已保存的 E4 案例是固定视角 RGB 图像中**人工移除一个目标**：模型 C 在 C0 帧检出 `mineral_aggregate`（置信度 0.929507），系统因高置信度直接接受类别；C1 帧中人工指定的目标位置已无该物体。图谱只投影这个目标，包含 10 个长期类别、C0/C1 两个 Scene、一个 ObjectInstance、DetectionEvent 与 SceneTransitionEvent 各一个。没有 VLMReviewEvent，也没有机器人执行。图7及其可编辑版本见 [论文 KG 图目录](../paper_experiments/figures/kg_paper_20260929/README.md)。

本机 Docker 引擎未启动时，Neo4j Browser 不会打开；可先查看已导出的 `artifacts/e4_windows_capture_model_c_20260926/kg_demo_003218/graph_snapshot.json`、`graph.mmd` 和工作台图谱页。不要把离线图或 Browser 的节点布局称为新的实验结果。

### 在 Neo4j Browser 查看 E4 局部图

先按 [运行说明](knowledge_graph_runtime_zh.md#5-启动-neo4j) 启动 Docker Desktop 与 Neo4j。随后在 PowerShell 中导入已保存的案例语句：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\graph\import_neo4j_cypher.py --cypher artifacts\e4_windows_capture_model_c_20260926\kg_demo_003218\neo4j_import.cypher
```

密码由交互提示读取，也可预先设置 `WASTEKG_NEO4J_PASSWORD` 环境变量；不要把密码写在命令行或截图里。导入脚本使用 `MERGE`，**不会清空数据库中先前的演示节点**，因此截图必须使用本案例限定查询，不能直接拍全库。

打开 `http://localhost:7474`，连接 `bolt://localhost:7687`。从 [E4 Browser 查询文件](../paper_experiments/figures/kg_paper_20260929/neo4j_e4_browser_queries.cypher) 逐条复制查询到 Browser。第一条展示十类长期知识；第二条返回 E4 的目标级局部关系，切换到 Graph 视图后可点击节点看属性；第三、四条在 Table 视图核对处理边界和事件来源。第二条应返回 6 个节点之间的 10 条关系；若返回为空，先检查导入是否成功、是否连接到同一数据库。图7使用原图和已保存掩膜，是论文中的证据图；Neo4j Browser 适合交互审查及补充截图。

## 1. 生成 Cypher

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\graph\export_demo_neo4j.py
```

也可以从真实图谱快照调用 `wastekg.graph.exporters.graph_to_neo4j_cypher()` 生成导入语句。

## 2. 导入

在 Neo4j Browser 中逐条执行生成的 `MERGE` 和 `MATCH ... MERGE` 语句，或使用项目已有导入脚本执行 Cypher 文件。导入前确认数据库地址、用户名和密码来自本机配置，不要把密码写入 Git。

## 3. 从长期类别开始

```cypher
MATCH (c:WasteCategory)
RETURN c
ORDER BY c.category_name;
```

预期只有10个 `WasteCategory`，不应出现 `unknown`。历史 `concrete/brick` 不再作为独立长期节点。

## 4. 查看场景和对象

```cypher
MATCH p=(s:Scene)-[:CONTAINS]->(i:ObjectInstance)
RETURN p;
```

对象节点只显示实例状态，类别需要通过关系查询：

```cypher
MATCH p=(i:ObjectInstance)-[:CANDIDATE_OF|CONFIRMED_AS]->(c:WasteCategory)
RETURN p;
```

## 5. 查看未知对象

```cypher
MATCH p=(i:ObjectInstance)-[:RECORDED_AS]->(u:UnknownSample)
OPTIONAL MATCH q=(u)-[:MEMBER_OF]->(cluster:UnknownCluster)
RETURN p, q;
```

`UnknownSample` 是短期记忆入口，不是长期类别。

## 6. 查看事件链

```cypher
MATCH (e:Event)
OPTIONAL MATCH p=(e)-[]->()
RETURN e, p
ORDER BY e.event_time DESC;
```

按类型过滤：

```cypher
MATCH (e:ExecutionEvent)
RETURN e
ORDER BY e.event_time DESC;
```

## 7. 推荐样式

- `WasteCategory`：绿色。
- `Scene`：紫色。
- `ObjectInstance`：蓝色。
- `UnknownSample`、`UnknownCluster`：黄色。
- `Event`：红色。

颜色只用于识别节点层级，不改变任何知识语义。

## 8. 常见问题

查询不到 `Category` 或 `Instance`：当前标签已改为 `WasteCategory` 和 `ObjectInstance`。

查询不到 `OF_CATEGORY`：当前类别关系已拆分为 `CANDIDATE_OF` 与 `CONFIRMED_AS`。

看到 `task_value` 或 `safe_grasp_score`：说明导入了旧快照，应重新用当前 exporter 生成并清理旧测试数据库。
