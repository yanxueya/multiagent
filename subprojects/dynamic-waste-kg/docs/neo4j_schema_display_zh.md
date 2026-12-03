# Neo4j节点名称与事件目录

更新日期：2026-11-04。当前展示使用英文名称，类别属性直接保存在类别节点中。

## 1. 实际业务图

- `WasteCategory`：10个具体类别节点，例如wood、metal、mineral_aggregate。risk_level、fragility、graspability_prior、default_handling_policy等均为各节点自身的属性。
- `Scene`：具体场景观测，保存场景标识与图像引用。
- `ObjectInstance`：具体目标，保存当前识别状态、任务状态及观测证据引用。
- `Event`及其具体事件标签：具体事件记录，以event_id区分每一次发生。原有真实RGB移除案例含1条DetectionEvent和1条SceneTransitionEvent；新增示例的来源见第5节，历史响应回放与模拟链路不能计作新的真实实验。

主场景图不需要EntityTypeDefinition、CategoryPropertyDefinition或low/medium等独立属性值节点。已撤销这些冗余展示，所有原始类别属性及业务记录保持不变。

## 2. 独立事件与动作目录

为保留用户要求的完整8类事件与14种动作目录，使用：

- `EventType`：支持的事件类型。圆圈直接显示DetectionEvent、VLMReviewEvent等名称，不附Definition或[type]。
- `ActionType`：支持的动作值。直接显示robot_grasp、rescan、confirm_existing等，不附[action]。
- `SchemaCatalog`：上述两类目录节点的统一元数据标签，schema_only=true。它不是第四个业务知识层。

目录不等于发生记录。例如EventType中的ExecutionEvent表示系统支持该事件，但当前案例没有实际Event:ExecutionEvent。补充实例后共51节点、63关系：29个业务结构节点、40条业务关系，另有22目录节点、23条SCHEMA_目录关系。业务结构中含明确标注的回放和模拟示例，不能将这一计数表述为实测规模。

事件端点约束保存在EventType.relation_endpoints中，不再通过五个通用实体类型节点表达。目录保留触发条件、字段、允许取值、前提与状态影响；动作保留meaning与来源。所有目录内容为英文。

## 3. Neo4j Browser展示

最新查询与样式位于`artifacts/neo4j_catalog_display_20261104/`。

- A：实际场景图，排除SchemaCatalog。
- B/I：各类别属性表；G：类别节点图；H：wood节点详情。
- C：8类事件及14种动作，包含没有动作枚举的事件类型。
- D/E：事件端点和契约表；F：实际发生计数；J：动作含义。

类别标题取category_name，场景标题取display_name（Scene 0、Scene 1），实际事件取event_type，EventType/ActionType取display_name。场景scene_id仍作为唯一标识，不用作圆圈标题。运行`:style`后可把同目录wastekg.grass拖入Browser导入；具体类型样式排在SchemaCatalog通用样式之前。数据库改名不会重新渲染已经打开的旧查询结果，需重新执行查询。

## 4. 复现与校核

`configure_neo4j_schema_display.py`只创建8个EventType、14个ActionType，不再创建实体类型或属性值节点。

`enrich_neo4j_browser_content.py`只完善目录可读字段，不改变业务状态。

`prepare_neo4j_display_files.py`生成当前查询和样式；`check_neo4j_browser_enrichment.py`验证查询和当前节点数量；`review_live_neo4j.py`区分业务与目录进行审计。

精确迁移记录见`artifacts/neo4j_catalog_simplification_20261104/`：迁移前后快照、移除清单和业务数据不变的校核结果。历史快照及独立Atlas仍是各自生成时的内容，不作为本次原生Neo4j图的当前依据。

## 5. ObjectInstance实例与状态链路

当前保留原有`ins_e4_measured_01`真实人工移除记录，并新增三个示例。新增节点共有`example_group=instance_examples_20261104`，用`example_id`区分：

| example_id | 来源 | 行为与当前状态 |
| --- | --- | --- |
| replay_PRB0101 | 已缓存真实YOLO/Qwen响应，离线重放写入 | YOLO hard_plastic，置信度0.498178；Qwen Top-1相同，accepted/pending |
| replay_PRB0102 | 已缓存真实YOLO/Qwen响应，离线重放写入 | YOLO hard_plastic，置信度0.431744；Qwen Top-1 gypsum_board，review_required/pending；不自动改类 |
| demo_wood_lifecycle | ILLUSTRATIVE_NOT_MEASURED，脚本响应与模拟移除 | wood候选 → 同一Scene内确认 → Scene1模拟移除；accepted/completed |

两个历史响应案例按原始ID顺序选取0.40≤C<0.80内首个有效非unknown的同类、异类响应，不使用GT正确性挑选。因此它们展示规则执行和来源关联，不证明类别判断正确或VLM总体收益。原响应文件与SHA256随节点保存，历史提示词来源未改写；本次新增API调用为0。

木材示意使用同一个ObjectInstance，DetectionEvent保存原类别假设，VLMReviewEvent保存确认前后状态，SceneTransitionEvent通过FROM_SCENE、TO_SCENE记录场景转换并保存removed结果；三个阶段的完整状态快照另存于cases.json。保留Scene0 CONTAINS目标及D0/R0历史节点；不创建Scene1 CONTAINS已移除目标。`confirmed_category`是类别状态，`completed`是此示意的移除任务状态，二者含义不同。未增加ExecutionEvent或机器人attempt_count。

回放时间不是相机采集时间；模拟框与simulation://图像引用不是实测几何。所有示例均有evidence_kind字段，统计真实实验时必须按来源筛选。

复现脚本：`scripts/graph/add_neo4j_instance_examples.py`，默认只构建冻结快照，`--apply`增量写入本机Neo4j；拒绝覆盖不属于本例的相同ID。查询、冻结数据、导入前后备份及验证结果位于`artifacts/neo4j_instance_examples_20261104/`。之前37节点的目录校核结果是新增实例前的历史快照，新实例使用此目录的verification.json校核。

显示三个新增示例：

```cypher
MATCH p=(a)-[r]->(b)
WHERE a.example_group = 'instance_examples_20261104'
  AND NOT type(r) STARTS WITH 'SCHEMA_'
RETURN p;
```

只显示与论文示意图对应的木材链路，将条件改成`a.example_id = 'demo_wood_lifecycle'`。同目录browser_queries.cypher还提供当前状态表、历史事件表及原有真实移除案例查询。请在Browser重新运行查询，已有结果卡片不会自动刷新。
