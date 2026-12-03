"""Repair four broken E4 asset references; preserve the full pre-update snapshot."""
from pathlib import Path
import hashlib,json,shutil
from review_live_neo4j import ROOT,OUT,connection,dump,snapshot
before=json.loads((OUT/'before_snapshot.json').read_text(encoding='utf-8'))
evidence=OUT/'evidence';evidence.mkdir(exist_ok=True)
paths={};assets=[]
for name in ['before','after']:
    source=ROOT.parent/'dynamic-waste-ui/public/data/kg-evidence'/f'e4-003218-{name}.jpg'
    target=evidence/source.name;shutil.copy2(source,target)
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    assert digest(source)==digest(target)
    paths[name]=str(target.resolve())
    assets.append({'source':str(source),'local_copy':str(target),'sha256':digest(target),
                   'provenance':'export_e4_ui_case.py copies C0/C1 source RGB bytes with shutil.copyfile'})
plan=[]
for n in before['nodes']:
    p=n['properties']
    if 'Scene' in n['labels']:
        which='before' if p['scene_id'].endswith(':C0') else 'after'
        plan.append(dict(label='Scene',key='scene_id',value=p['scene_id'],field='rgb_ref',old=p['rgb_ref'],new=paths[which]))
    elif 'ObjectInstance' in n['labels']:
        plan.append(dict(label='ObjectInstance',key='instance_id',value=p['instance_id'],field='crop_ref',old=p['crop_ref'],new=paths['before']))
    elif 'DetectionEvent' in n['labels']:
        plan.append(dict(label='DetectionEvent',key='event_id',value=p['event_id'],field='crop_ref',old=p['crop_ref'],new=paths['before']))
assert len(plan)==4
if all(Path(r['old']).is_file() for r in plan):
    dump(OUT/'reference_repair_not_needed.json',{'reason':'All original references are accessible with full permissions.',
         'database_updates':0,'local_evidence_backups':assets})
    print('All original references are accessible. No database update is needed.')
    raise SystemExit(0)
assert all(not Path(r['old']).exists() and Path(r['new']).is_file() for r in plan)
dump(OUT/'resource_reference_repair_plan.json',dict(changes=plan,assets=assets))
driver=connection()
try:
    def update(tx):
        for r in plan:
            q=f"MATCH (n:{r['label']} {{{r['key']}: $id}}) WHERE n.{r['field']} = $old SET n.{r['field']} = $new RETURN count(n) AS changed"
            count=tx.run(q,id=r['value'],old=r['old'],new=r['new']).single()['changed']
            if count!=1:raise ValueError('Concurrent change detected; transaction rolled back')
    with driver.session() as session:session.execute_write(update)
    after=snapshot(driver)
    assert len(after['nodes'])==len(before['nodes']) and after['edges']==before['edges']
    allowed={(r['label'],r['value'],r['field']) for r in plan}
    oldbyid={n['id']:n for n in before['nodes']};diff=[]
    for n in after['nodes']:
        old=oldbyid[n['id']]
        for key in old['properties'].keys()|n['properties'].keys():
            if old['properties'].get(key)!=n['properties'].get(key):diff.append((n['id'],key))
    assert len(diff)==4
    dump(OUT/'resource_reference_repair_result.json',{'updated_properties':4,'node_count':len(after['nodes']),
        'edge_count':len(after['edges']),'nodes_added_or_removed':0,'relations_changed':0,'changes':plan,'verified_differences':diff})
finally:driver.close()
print('Repaired exactly four asset references; 15 nodes and 10 relationships retained.')
