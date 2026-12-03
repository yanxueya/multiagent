from pathlib import Path
import json
P=Path(__file__).resolve().parents[2]/'artifacts/neo4j_catalog_display_20261104'
styles="""node {
  diameter: 74px;
  color: #CFD8E3;
  border-color: #8CA0B4;
  border-width: 2px;
  text-color-internal: #243D52;
  font-size: 12px;
  caption: '<id>';
}
relationship {
  color: #9AAABD;
  shaft-width: 1.5px;
  font-size: 10px;
  text-color-external: #52677D;
  text-color-internal: #FFFFFF;
  caption: '<type>';
}
node.WasteCategory {
  color: #F8BE8F;
  border-color: #D98B4E;
  diameter: 88px;
  caption: '{category_name}';
}
node.Scene {
  color: #99CCE4;
  border-color: #428DAE;
  diameter: 85px;
  caption: '{display_name}';
}
node.ObjectInstance {
  color: #98CCAD;
  border-color: #468E67;
  diameter: 88px;
  caption: '{instance_id}';
}
node.Event {
  color: #B6A0D1;
  border-color: #7D61A4;
  diameter: 90px;
  caption: '{event_type}';
}
node.UnknownSample {
  color: #F4D77D;
  caption: '{sample_id}';
}
node.UnknownCluster {
  color: #EAB77E;
  caption: '{cluster_id}';
}
node.SchemaCatalog {
  color: #F1EDF7;
  border-color: #AE9AC8;
  caption: '{display_name}';
}
node.EventType {
  color: #E2D9EF;
  border-color: #AD94C9;
  diameter: 108px;
  caption: '{display_name}';
}
node.ActionType {
  color: #FCE6BD;
  border-color: #D0AB64;
  diameter: 96px;
  caption: '{display_name}';
}
relationship.SCHEMA_ACTION {
  color: #C7AE7F;
  caption: '{relation_name}';
}
relationship.SCHEMA_INSTANCE_OF {
  color: #98A7BB;
  caption: 'instance of';
}
"""
# Override each specific event label to avoid the Browser's label-priority choice.
defs=json.loads((P/'definition_records.json').read_text(encoding='utf-8'))
for r in defs:
    if r['label']=='EventType':
        styles+=f"node.{r['props']['event_type']} {{ color: #B6A0D1; border-color: #7D61A4; diameter: 90px; caption: '{{event_type}}'; }}\n"
# Neo4j Browser gives the first styled node label priority. Keep shared
# SchemaCatalog after specific labels, otherwise subtype colours are hidden.
generic_text = """node.SchemaCatalog {
  color: #F1EDF7;
  border-color: #AE9AC8;
  caption: '{display_name}';
}
"""
styles=styles.replace(generic_text,'')
styles+=generic_text
(P/'wastekg.grass').write_text(styles,encoding='utf-8')
(P/'应用显示样式.txt').write_text('In Neo4j Browser run :style, then drag wastekg.grass into the Browser window.\nThe GraSS below is a stylesheet, not a Cypher query.\n\n'+styles,encoding='utf-8')
queries="""// A. Recorded case: scene, object, category and event evidence.
MATCH (n) WHERE NOT n:SchemaCatalog AND NOT n:WasteCategory
OPTIONAL MATCH p=(n)-[r]->(m)
WHERE NOT type(r) STARTS WITH 'SCHEMA_' AND NOT m:SchemaCatalog
RETURN n,p;

// B. All ten categories, with immediately visible property values (table).
MATCH (c:WasteCategory)
RETURN c.category_name AS category,c.risk_level AS risk,
 c.fragility AS fragility,c.graspability_prior AS graspability_prior,
 c.default_handling_policy AS handling_policy,c.vlm_review_policy AS vlm_route
ORDER BY category;

// C. All eight event types, including those without an action enum.
MATCH (e:EventType)
OPTIONAL MATCH p=(e)-[:SCHEMA_ACTION]->(a:ActionType)
RETURN e,p;

// D. Valid relation endpoints stored on each event type.
MATCH (e:EventType)
RETURN e.event_type AS event_type,e.relation_endpoints AS valid_endpoints
ORDER BY event_type;

// E. Detailed event contracts (table).
MATCH (t:EventType)
RETURN t.display_name AS name,t.event_type AS event_type,
       t.trigger AS trigger,
       t.attributes_json AS fields,t.allowed_values_json AS allowed_values,
       t.preconditions_json AS preconditions,t.effects_json AS effects
ORDER BY event_type;

// F. Actual event counts, including zero-record types (not cached counts).
MATCH (t:EventType)
OPTIONAL MATCH (e:Event) WHERE e.event_type=t.event_type
RETURN t.event_type AS event_type,count(e) AS actual_records
ORDER BY event_type;

// G. Category nodes only: use category_name as the node caption.
MATCH (c:WasteCategory) RETURN c;

// H. Inspect a category node. Priors belong to the category itself.
MATCH (c:WasteCategory {category_name:'wood'})
RETURN c;

// I. Stored properties of each category, without duplicated attribute nodes.
MATCH (c:WasteCategory)
RETURN c.category_name AS category,properties(c) AS attributes
ORDER BY category;

// J. Action meanings and readable event effects.
MATCH (e:EventType)-[:SCHEMA_ACTION]->(a:ActionType)
RETURN e.event_type AS event_type,a.action_name AS action,a.meaning AS meaning,e.effects AS event_effects
ORDER BY event_type,action;
"""
(P/'browser_queries.cypher').write_text(queries,encoding='utf-8')
lines=['# Neo4j展示设置已准备','',
'类别属性直接存储在WasteCategory节点，不单独生成属性值节点。2026-11-04已撤销上一轮10个冗余属性节点及40条投影关系；当前37节点、26关系。类型目录与真实业务图分开查询。','',
'## 一次性应用标题样式','',
'在Neo4j Browser输入`:style`，把本目录的wastekg.grass拖入Browser窗口。GraSS不是网页或Cypher查询，不需要双击打开。标题样式保存在当前浏览器本地，数据库写入无法替代该浏览器设置。','',
'应用后类别显示category_name，真实事件显示event_type；定义显示英文display_name，不附Definition、[type]或[action]等后缀。','',
'browser_queries.cypher拆分为10个视图：A真实案例；B类别属性表；C动作目录；D事件端点；E事件契约表；F实时事件数；G类别图；H木材节点；I完整类别属性表；J动作含义。主图运行A，类别查看G/B；C/D是单独的类型说明。','',
'## 八类事件','', '|事件|当前实际记录数|定义字段数|','|---|---:|---:|']
for r in defs:
    if r['label']=='EventType':
        p=r['props'];lines.append(f"|{p['event_type']}|{p['recorded_instances']}|{len(json.loads(p['attributes_json']))}|")
lines+=['','未发生的事件有类型定义，但没有虚构实测实例。抓取、重观测等动作只在类型目录中说明，不代表机器人执行过。','',
'类型定义详情与来源见definition_records.json；原有业务节点属性与业务关系未变化的校核见verification.json。']
(P/'使用说明.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('GraSS stylesheet, paste-ready command and ten focused view queries created.')
