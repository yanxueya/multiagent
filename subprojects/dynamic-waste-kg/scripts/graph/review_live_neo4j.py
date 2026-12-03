"""Read-only live KG audit. Local credentials are never printed or exported."""
from pathlib import Path
import argparse,collections,contextlib,io,json,os,runpy,sys,subprocess
from neo4j import GraphDatabase
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.core.schema import knowledge_schema_snapshot,INSTANCE_ATTRIBUTE_ENUMS,EVENT_DEFINITIONS
from wastekg.graph.constraints import ENDPOINTS,SINGLE_OUT,REQUIRED

OUT=ROOT/'artifacts/neo4j_live_review_20261103';OUT.mkdir(exist_ok=True)
def connection():
    for name in ['.env.neo4j','.env']:
        path=ROOT/name
        if path.exists():
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                if '=' not in line or line.lstrip().startswith('#'):continue
                k,v=line.split('=',1);k=k.strip();v=v.strip().strip('"').strip("'")
                if k in {'NEO4J_PASSWORD','NEO4J_URI','NEO4J_USER','NEO4J_DATABASE'}:k='WASTEKG_'+k
                if k.startswith('WASTEKG_NEO4J_') and k not in os.environ:os.environ[k]=v
    password=os.environ.get('WASTEKG_NEO4J_PASSWORD','')
    if not password:
        proc=subprocess.run(['docker','inspect','dynamic-waste-neo4j'],capture_output=True,text=True,encoding='utf-8')
        if proc.returncode:raise RuntimeError('Local container configuration is inaccessible')
        env=json.loads(proc.stdout)[0]['Config'].get('Env',[])
        auth=next((v.split('=',1)[1] for v in env if v.startswith('NEO4J_AUTH=')),'')
        if '/' in auth:
            user,password=auth.split('/',1);os.environ['WASTEKG_NEO4J_USER']=user;os.environ['WASTEKG_NEO4J_PASSWORD']=password
    if not password:raise RuntimeError('No configured Neo4j password found')
    return GraphDatabase.driver(os.getenv('WASTEKG_NEO4J_URI','bolt://localhost:7687'),auth=(os.getenv('WASTEKG_NEO4J_USER','neo4j'),password))
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
def snapshot(driver):
    def read(tx):
        nodes=tx.run('MATCH (n) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS properties').data()
        edges=tx.run('MATCH (s)-[r]->(t) RETURN elementId(r) AS id, elementId(s) AS source, elementId(t) AS target, type(r) AS relation, properties(r) AS properties').data()
        return dict(nodes=nodes,edges=edges)
    with driver.session(database=os.getenv('WASTEKG_NEO4J_DATABASE','neo4j')) as session:
        s=session.execute_read(read);s['constraints']=session.run('SHOW CONSTRAINTS').data()
    return s
def extended(s):
    # The user-approved Browser catalog describes types, not recorded events.
    catalog_nodes=[n for n in s['nodes'] if {'KGSchemaDefinition','SchemaCatalog'} & set(n['labels'])]
    catalog_edges=[e for e in s['edges'] if e['relation'].startswith('SCHEMA_')]
    s={'nodes':[n for n in s['nodes'] if not {'KGSchemaDefinition','SchemaCatalog'} & set(n['labels'])],
       'edges':[e for e in s['edges'] if not e['relation'].startswith('SCHEMA_')]}
    nodes={n['id']:n for n in s['nodes']};out=collections.defaultdict(list);errors=[];field_warnings=[]
    def kind(n):
        return n['properties'].get('event_type') if 'Event' in n['labels'] else next((x for x in n['labels'] if x in ['WasteCategory','Scene','ObjectInstance','UnknownSample','UnknownCluster']),None)
    ids=collections.defaultdict(list)
    for n in nodes.values():
        p=n['properties'];k=kind(n)
        key=next((key for key in ['category_name','scene_id','instance_id','sample_id','cluster_id','event_id'] if key in p),None)
        if key:ids[(k,p[key])].append(n['id'])
        if k=='ObjectInstance':
            for f,values in INSTANCE_ATTRIBUTE_ENUMS.items():
                if f in p and p[f] not in values:errors.append({'type':'invalid_instance_enum','id':p.get('instance_id'),'field':f,'value':p[f]})
            if p.get('attempt_count',0)<0:errors.append({'type':'negative_attempt_count','id':p.get('instance_id')})
            extra=set(p)-set(knowledge_schema_snapshot()['node_fields']['ObjectInstance'])
            if extra:field_warnings.append({'id':p.get('instance_id'),'extra_properties':sorted(extra)})
        if k in EVENT_DEFINITIONS:
            for f,values in EVENT_DEFINITIONS[k]['attribute_enums'].items():
                if f in p and p[f] not in values:errors.append({'type':'invalid_event_enum','id':p.get('event_id'),'field':f,'value':p[f]})
    for (k,key),duplicates in ids.items():
        if len(duplicates)>1:errors.append({'type':'duplicate_business_id','kind':k,'id':key,'nodes':duplicates})
    for e in s['edges']:
        out[e['source']].append(e);pair=(kind(nodes[e['source']]),kind(nodes[e['target']]))
        if e['relation'] not in ENDPOINTS or pair not in ENDPOINTS[e['relation']]:errors.append({'type':'invalid_endpoint','edge':e['id'],'relation':e['relation'],'pair':pair})
    for id,n in nodes.items():
        p=n['properties'];k=kind(n);counts=collections.Counter(e['relation'] for e in out[id])
        for r,count in counts.items():
            if r in SINGLE_OUT and count>1:errors.append({'type':'duplicate_outgoing','id':id,'relation':r,'count':count})
        if k in REQUIRED:
            required=set(REQUIRED[k])
            if k=='VLMReviewEvent' and p.get('protocol_version')=='pure_qwen_top1_v3':required|={'CHECKS_AGAINST','IN_SCENE'}
            for r in required:
                if counts[r]!=1:errors.append({'type':'missing_event_relation','id':p.get('event_id'),'relation':r,'count':counts[r]})
        if k=='ObjectInstance':
            conf=[e for e in out[id] if e['relation']=='CONFIRMED_AS']
            if p.get('recognition_status')=='accepted' and len(conf)!=1:errors.append({'type':'accepted_without_unique_confirmation','id':p.get('instance_id')})
            if p.get('recognition_status')!='accepted' and conf:errors.append({'type':'confirmation_on_nonaccepted','id':p.get('instance_id')})
    return dict(node_count=len(nodes),edge_count=len(s['edges']),schema_definition_nodes=len(catalog_nodes),schema_display_edges=len(catalog_edges),errors=errors,extra_field_warnings=field_warnings,
        node_types=dict(collections.Counter(kind(n) for n in nodes.values())))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=['before','after'],default='before');args=parser.parse_args()
    driver=connection()
    try:
        s=snapshot(driver);dump(OUT/f'{args.phase}_snapshot.json',s)
        b=io.StringIO()
        with contextlib.redirect_stdout(b):runpy.run_path(str(ROOT/'scripts/graph/audit_neo4j.py'),run_name='__main__')
    except SystemExit as e:
        if e.code not in (None,0):raise
    finally:driver.close()
    report=json.loads(b.getvalue());dump(OUT/f'{args.phase}_standard_audit.json',report)
    more=extended(s);dump(OUT/f'{args.phase}_extended_audit.json',more)
    print(json.dumps({'summary':more,'categories':report['category_schema'],'events':report['event_schema']['violations'],'unexpected_relations':report['relation_schema']['unexpected']},ensure_ascii=False))
if __name__=='__main__':main()
