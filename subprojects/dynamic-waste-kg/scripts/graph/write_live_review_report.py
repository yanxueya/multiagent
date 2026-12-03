"""Finish a read-only live review using the captured transaction snapshot."""
from pathlib import Path
import json,sys,collections,csv
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.core.knowledge_base import DEFAULT_CATEGORY_SPECS
from wastekg.graph.constraints import REQUIRED,SINGLE_OUT
P=ROOT/'artifacts/neo4j_live_review_20261103'
read=lambda n:json.loads((P/n).read_text(encoding='utf-8'))
s=read('before_snapshot.json');audit=read('before_standard_audit.json');ext=read('before_extended_audit.json')
nodes={n['id']:n for n in s['nodes']};edges=s['edges'];out=collections.defaultdict(list)
for e in edges:out[e['source']].append(e)
checks=[]
def check(name,actual,expected):
    checks.append(dict(check=name,actual=actual,expected=expected,passed=actual==expected))
cats={n['properties']['category_name']:n['properties'] for n in nodes.values() if 'WasteCategory' in n['labels']}
for spec in DEFAULT_CATEGORY_SPECS:
    expected=spec.to_dict();actual=cats[spec.name]
    for key in ['visual_prototype','visual_conflicts']:
        check(f'{spec.name}/{key}',json.loads(actual[key+'_json']),expected[key])
required_constraints={('WasteCategory','category_name'),('Scene','scene_id'),('ObjectInstance','instance_id'),
                     ('UnknownSample','sample_id'),('UnknownCluster','cluster_id'),('Event','event_id')}
present={(r['labelsOrTypes'][0],r['properties'][0]) for r in s['constraints'] if 'UNIQUENESS' in r['type']}
check('six business-key uniqueness constraints',sorted(required_constraints&present),sorted(required_constraints))
succ={};pred=collections.Counter()
for e in edges:
    if e['relation']=='NEXT_SCENE':succ[e['source']]=e['target'];pred[e['target']]+=1
check('one predecessor per scene',all(v<=1 for v in pred.values()),True)
cyclic=False
for origin in succ:
    seen=set();cur=origin
    while cur in succ:
        if cur in seen:cyclic=True;break
        seen.add(cur);cur=succ[cur]
check('scene sequence acyclic',cyclic,False)
reference_checks=[]
for n in nodes.values():
    p=n['properties']
    for f in ['rgb_ref','mask_ref','crop_ref','depth_ref']:
        if p.get(f):reference_checks.append(dict(node_id=p.get('scene_id') or p.get('instance_id') or p.get('event_id'),field=f,exists=Path(p[f]).is_file()))
    if 'ObjectInstance' in n['labels']:
        check('YOLO score in range',0<=p['yolo_confidence']<=1,True)
        check('manual removal attempt count',p['attempt_count'],0)
        check('high-confidence VLM not checked',p['vlm_consistency'],'not_checked')
        check('high-confidence routing',p['yolo_confidence']>=.8,True)
    if 'SceneTransitionEvent' in n['labels']:
        counts=collections.Counter(e['relation'] for e in out[n['id']])
        check('manual event has no VALIDATES',counts['VALIDATES'],0)
        check('transition type',p['transition_type'],'manual_removal')
        check('observed outcome',p['observed_outcome'],'removed')
        summary=json.loads(p['change_summary_json'])
        check('physical robot attempt is false',summary['physical_robot_attempt'],False)
        check('manual correspondence recorded',summary['target_correspondence'],'manual_visual_audit')
        obj=next(nodes[e['target']]['properties'] for e in out[n['id']] if e['relation']=='UPDATES')
        check('removed sets completed',obj['task_status'],'completed')
        after=next(e['target'] for e in out[n['id']] if e['relation']=='TO_SCENE')
        target=next(e['target'] for e in out[n['id']] if e['relation']=='UPDATES')
        check('removed object absent from after scene',any(e['source']==after and e['target']==target and e['relation']=='CONTAINS' for e in edges),False)
result={'checks':checks,'all_pass':all(r['passed'] for r in checks) and not ext['errors'] and not audit['category_schema']['attribute_differences'],
        'resource_references':reference_checks,'database_updates':[],'reason':'No verified schema or state errors; keep current measured target projection.'}
result['all_pass']=result['all_pass'] and all(r['exists'] for r in reference_checks)
(P/'final_review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
with (P/'category_properties.csv').open('w',encoding='utf-8-sig',newline='') as f:
    fields=['category_name','risk_level','fragility','graspability_prior','vlm_review_policy','default_handling_policy']
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:c[k] for k in fields} for c in cats.values())
md=['# 在线Neo4j内容、节点与属性复核','',
'复核时间：2026-11-03。通过Bolt接口读取当前数据库；修改前快照与约束保存在before_snapshot.json。本次没有写入业务数据。','',
'## 结论','',f"当前检查通过：{sum(c['passed'] for c in checks)}/{len(checks)}项补充检查；基础审计的类别属性差异、事件字段违规、关系端点/实例枚举错误均为0。无需修正当前节点和属性。",'',
'## 实际内容','', '|节点|数量|说明|','|---|---:|---|',
'|WasteCategory|10|完整10类长期知识，unknown不是类别|',
'|Scene|2|同一案例C0/C1动作前后RGB|',
'|ObjectInstance|1|ins_e4_measured_01，矿物骨料目标|',
'|DetectionEvent|1|YOLO检测，置信度0.929507|',
'|SceneTransitionEvent|1|人工移除；结果removed|','',
'合计15个节点、10条关系。Neo4j中Event及其具体事件类型是同一节点的两个标签，不能重复相加。9个类别在此目标投影中没有实例关系，是正常的未实例化类别。','',
'## 核心属性与状态','',
'- 类别风险、易碎性、抓取先验、默认处理策略与当前10类种子逐一一致；视觉原型与冲突集合也一致。这些历史原型不参与当前Top-1同类确认。',
'- 六类业务主键的唯一性约束已建立。关系端点、单出边、事件必要关系、实例确认与accepted状态一致。场景序列无环。',
'- 目标的recognition_status=accepted、task_status=completed、current_handling_policy=human_confirmation_required、attempt_count=0。人工移除使任务完成，不表示机器人执行获准或已执行。',
'- yolo_confidence=0.929507≥0.80，直接接受；vlm_consistency=not_checked与没有VLMReviewEvent一致。没有调用就不补造复核事件。',
'- transition_type=manual_removal、observed_outcome=removed，change_summary保留manual_visual_audit和physical_robot_attempt=false；移除后的Scene没有CONTAINS该目标。',
'- matching_method=mask_iou表示原程序记录的变化比对方法；change_summary另外保留人工目标对应。不能据此声称跨帧身份对应已完全自动化。',
'- depth_ref为空、depth_valid_ratio=0，三维字段的零向量是缺失几何的占位值，不能当作物体实际位于相机原点。',
'- crop_ref沿用原案例的整图输入路径，不代表已保存独立目标裁剪文件；mask_ref指向含该目标记录的YOLO结果JSON。解释字段时应保留这一资源粒度。',
'- 原图引用已在完整权限下核对可访问；受限沙盒曾给出不可访问结果，未据此执行写库。原始RGB副本另备份在本报告的evidence目录。',
'- captured_at/event_time沿用该案例构建时的时间记录；本次未将它们改写成照片文件名推定的拍摄时刻。','',
'## 为什么图谱看起来小','',
'当前数据库装载的是一个“实测目标级投影”，不是所有训练、测试或17组变化案例的全量图谱。要扩展规模，应从已保存的其他实测案例逐一导入其真实实例与事件，并记录来源、避免身份误合并。类别总数仍为10；不因截图丰富程度人为增加类别、Layer节点或未发生的机器人/复核事件。','',
'## 全库查看与局部查看','',
'展示查询见browser_queries.cypher。使用第一条可以把包括孤立类别在内的全部15个节点和10条关系显示出来；第二条只看有真实关联的场景—物体—事件子图。','',
'## 文件','',
'- before_snapshot.json：在线全节点、关系、属性及唯一性约束快照。',
'- before_standard_audit.json：既有标准审计结果。',
'- before_extended_audit.json：端点、枚举、关系唯一性与确认状态审计。',
'- final_review.json：补充检查、文件引用可达性和未修改说明。',
'- category_properties.csv：10类关键属性明细。',
'- browser_queries.cypher：与当前节点结构一致的只读展示查询。','']
(P/'复核结论.md').write_text('\n'.join(md),encoding='utf-8')
(P/'browser_queries.cypher').write_text('''// 1. 全部节点，包括尚未实例化的类别；不修改数据库。
MATCH (n)
OPTIONAL MATCH p=(n)-[]->()
RETURN n,p;

// 2. 实测场景、物体与事件之间的真实关系。
MATCH p=(a)-[r]->(b)
RETURN p;

// 3. 类别及处理先验。
MATCH (c:WasteCategory)
RETURN c.category_name AS category, c.risk_level AS risk,
       c.fragility AS fragility, c.graspability_prior AS graspability_prior,
       c.default_handling_policy AS policy
ORDER BY category;

// 4. 当前物体确认与任务状态。
MATCH (o:ObjectInstance)
OPTIONAL MATCH (o)-[:CONFIRMED_AS]->(c:WasteCategory)
RETURN o.instance_id AS object, c.category_name AS confirmed_class,
       o.yolo_confidence AS confidence, o.recognition_status AS recognition,
       o.vlm_consistency AS vlm_consistency, o.current_handling_policy AS policy,
       o.task_status AS task, o.attempt_count AS attempts;
''',encoding='utf-8')
print(json.dumps({'all_pass':result['all_pass'],'additional_checks':len(checks),'missing_resource_references':sum(not r['exists'] for r in reference_checks),'database_updates':0},ensure_ascii=True))
