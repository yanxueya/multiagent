"""Add clearly labelled schema-definition nodes; do not invent business events."""
from pathlib import Path
import collections,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from review_live_neo4j import connection,snapshot,dump
from wastekg.core.schema import EVENT_DEFINITIONS,knowledge_schema_snapshot
from wastekg.graph.constraints import ENDPOINTS,REQUIRED
OUT=ROOT/'artifacts/neo4j_catalog_display_20261104';OUT.mkdir(exist_ok=True)
ZH={'DetectionEvent':'目标检测','VLMReviewEvent':'VLM语义复核','DepthUpdateEvent':'深度更新',
    'HumanReviewEvent':'人工复核','PlanningEvent':'任务规划','ExecutionEvent':'物理执行',
    'SceneTransitionEvent':'场景变化','KnowledgeEvolutionEvent':'知识演化',
    'Scene':'场景','ObjectInstance':'物体实例','WasteCategory':'材料类别','UnknownSample':'未知样本','UnknownCluster':'未知样本簇'}
ACTIONS={'robot_grasp':'机械臂抓取','request_human_review':'请求人工复核','rescan':'重新观测','no_action':'暂不行动',
 'confirm_existing':'确认现有类别','mark_unknown':'标为未知','approve_robot':'允许机器人处理',
 'forbid_robot':'禁止机器人处理','discard_detection':'排除误检','assign_existing_category':'归入现有类别',
 'create_unknown_cluster':'建立未知样本簇','propose_new_category':'提出新类别候选','promote_new_category':'审核后晋升新类别','discard_unknown':'排除未知样本'}
EN_CONTRACTS={
 'DetectionEvent':('A retained YOLO or audited-annotation candidate is available.',
   ['Scene exists','Candidate belongs to the 10-class vocabulary'],
   ['Create or update ObjectInstance','Record candidate category','Initialize pending task and zero attempts for a new instance']),
 'VLMReviewEvent':('A routed VLM call returns a response or an auditable failure.',
   ['Target and source detection exist','Response belongs to the same observation'],
   ['Valid matching Top-1 confirms the YOLO class','Disagreement or invalid response requires review','Keep original YOLO geometry and class']),
 'DepthUpdateEvent':('A valid depth observation becomes available.',
   ['Scene and target exist','Depth evidence is available'],
   ['Update camera-frame geometry and depth validity','Recompute spatial adjacency']),
 'HumanReviewEvent':('An explicit human decision is received.',
   ['Review target exists','Human decision is explicit'],
   ['Confirm an existing category or mark unknown','Approve or forbid robot handling without changing class','Retain audit evidence when excluding a detection']),
 'PlanningEvent':('The supervisor requests one next action from the latest scene.',
   ['Scene is current','Hard eligibility checks are complete'],
   ['Record one next action','Set the selected target task to processing','Do not increment physical attempt count']),
 'ExecutionEvent':('A gated structured action has started a physical attempt.',
   ['Action ID has not already executed','Motion planning passed','Physical attempt started'],
   ['Increment physical attempt count once','Controller success waits for observation confirmation','Controller failure sets task to failed']),
 'SceneTransitionEvent':('Two scenes and target correspondence support a visible-change assessment.',
   ['Before and after scenes exist','Target exists','Robot-action transitions reference a matching ExecutionEvent'],
   ['Removed sets task to completed','Uncertain remains processing','Robot action with target still present sets failed','Manual removal does not increment attempts']),
 'KnowledgeEvolutionEvent':('Unknown evidence passes the required review and validation gates.',
   ['Human review completed','Evidence and data audits are sufficient','New category promotion requires training and independent validation'],
   ['Update unknown memory','Create a long-term category only after promotion'])}
def j(x):return json.dumps(x,ensure_ascii=False)
def main():
    driver=connection()
    try:
        before=snapshot(driver);dump(OUT/'before_snapshot.json',before)
        events=collections.Counter(n['properties'].get('event_type') for n in before['nodes'] if 'Event' in n['labels'])
        definitions=[];links=[]
        for name,d in EVENT_DEFINITIONS.items():
            sid='event:'+name
            definitions.append({'id':sid,'label':'EventType','props':{
                'schema_id':sid,'display_name':name,'name':name,'event_type':name,
                'schema_only':True,'recorded_instances':events[name],'schema_version':'20261103',
                'event_source':d['source'],'trigger':EN_CONTRACTS[name][0],'attributes_json':j(d['attributes']),
                'allowed_values_json':j(d['attribute_enums']),'preconditions_json':j(EN_CONTRACTS[name][1]),
                'effects_json':j(EN_CONTRACTS[name][2]),'required_relations_json':j(sorted(REQUIRED[name])),
                'relation_endpoints':sorted(rel+' -> '+dst for rel,pairs in ENDPOINTS.items() for src,dst in pairs if src==name),
                'source_ref':'wastekg/core/schema.py'}})
            for field in ['planned_action','review_action','evolution_action']:
                for action in d['attribute_enums'].get(field,[]):
                    aid='action:'+name+':'+action
                    definitions.append({'id':aid,'label':'ActionType','props':{
                        'schema_id':aid,'display_name':action,'name':action,'action_name':action,
                        'owner_event_type':name,'field_name':field,'schema_only':True,'schema_version':'20261103'}})
                    links.append({'source':sid,'target':aid,'type':'SCHEMA_ACTION','props':{'relation_name':field}})
        def apply(tx):
            for row in definitions:
                tx.run(f"MERGE (n:SchemaCatalog:{row['label']} {{schema_id:$id}}) SET n += $props REMOVE n.name_zh",id=row['id'],props=row['props']).consume()
            for row in links:
                tx.run(f"MATCH (s:SchemaCatalog {{schema_id:$source}}),(t:SchemaCatalog {{schema_id:$target}}) MERGE (s)-[r:{row['type']}]->(t) SET r += $props",**row).consume()
            tx.run("MATCH (e:Event),(t:EventType) WHERE e.event_type=t.event_type MERGE (e)-[:SCHEMA_INSTANCE_OF]->(t)").consume()
        with driver.session() as session:
            session.run('CREATE CONSTRAINT kg_catalog_id IF NOT EXISTS FOR (n:SchemaCatalog) REQUIRE n.schema_id IS UNIQUE').consume()
            session.execute_write(apply)
        after=snapshot(driver);dump(OUT/'after_snapshot.json',after)
        old={n['id']:n for n in before['nodes'] if 'SchemaCatalog' not in n['labels']}
        current={n['id']:n for n in after['nodes'] if 'SchemaCatalog' not in n['labels']}
        assert old==current,'Business properties changed'
        oldedges=[e for e in before['edges'] if not e['relation'].startswith('SCHEMA_')]
        curedges=[e for e in after['edges'] if not e['relation'].startswith('SCHEMA_')]
        assert oldedges==curedges,'Business relations changed'
        summary={'business_nodes_unchanged':len(old),'business_edges_unchanged':len(oldedges),
            'event_type_definitions':8,'action_definitions':sum(d['label']=='ActionType' for d in definitions),
            'entity_type_definitions':0,'total_nodes':len(after['nodes']),'total_edges':len(after['edges']),
            'actual_event_counts':dict(events),'no_synthetic_business_events_added':True}
        dump(OUT/'verification.json',summary);dump(OUT/'definition_records.json',definitions)
        print(j(summary))
    finally:driver.close()
if __name__=='__main__':main()
