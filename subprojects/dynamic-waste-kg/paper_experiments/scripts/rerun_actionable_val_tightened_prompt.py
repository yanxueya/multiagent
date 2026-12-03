"""Paired rerun of the frozen ten cases with three tightened class descriptions."""
from __future__ import annotations

import argparse, base64, hashlib, json, sys, time, urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.llm.attribute_reviewer import normalize_transport_content, pilot_config

BASE=ROOT/'artifacts/actionable_val_medium_vlm_pilot_20260915'
MANIFEST=BASE/'tightened_prompt_v2_manifest.json'
SYSTEM='''You are a construction-waste visual verifier. Classify only the magenta-marked target. Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target. Use visible target evidence, not nearby objects. Select one of the supplied categories or unknown. Descriptions are possible appearances and include explicit decision boundaries. Do not infer invisible composition, density, stiffness, or mechanical properties. If the diagnostic evidence required by a description is not visible and alternatives remain plausible, return ambiguous rather than forcing a class. Return JSON only with exactly: top_1_class, top_2_class, decision, evidence_for_top_1, evidence_against_top_1. decision is supported, ambiguous, or unknown. Do not output confidence. Evidence lists contain at most three short visible observations.'''
DESCRIPTIONS={
 'concrete':['broken cement-like fragment; may expose embedded stone-like particles in a dense granular matrix'],
 'brick':['manufactured masonry fragment; often fairly uniform fine-grained body with angular or straight remnants'],
 'tile':['thin flat fragment; may have a smooth face and sharp angular fracture edges'],
 'wood':['may show directional grain, elongated fibres, splinters, or a manufactured board form'],
 'gypsum_board':['support only when a pale gypsum-like core, powdery broken cross-section, or paper-facing/core layered structure is visibly present; board shape, flatness, or white/brown colour alone is insufficient'],
 'foam':['light-looking cellular or bead-like structure; cells may appear on a surface or fracture'],
 'metal':['may show sheet folds, manufactured edges, concentrated reflections, coating, or oxidation'],
 'soft_plastic':['visibly thin film, bag, wrap, or flexible packaging with folds, wrinkles, or overlapping film layers; curvature alone is insufficient'],
 'hard_plastic':['shape-retaining solid or semi-rigid plastic object, including containers, rigid fragments, pipes, and conduits; a curved or bent pipe remains hard plastic unless it is visibly a thin film or bag'],
 'paperboard':['sheet or board with paper fibres, layered edges, corrugation, printing, folds, or torn paper edges'],
 'glass':['may transmit background, show concentrated reflections, and have sharp fracture-like edges'],
}

def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,value): Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def parse(raw):
    if raw['choices'][0].get('finish_reason')!='stop': raise ValueError('incomplete response')
    text,_=normalize_transport_content(raw['choices'][0]['message']['content']); text=text.strip()
    if text.startswith('```json') and text.endswith('```'): text=text.split('\n',1)[1][:-3].strip()
    value=json.loads(text); required={'top_1_class','top_2_class','decision','evidence_for_top_1','evidence_against_top_1'}
    if set(value)!=required or value['decision'] not in {'supported','ambiguous','unknown'}: raise ValueError('invalid schema')
    if value['top_1_class'] not in {*KNOWN_VISUAL_CLASSES,'unknown'}: raise ValueError('invalid class')
    return value

def prepare():
    if MANIFEST.exists(): raise FileExistsError(MANIFEST)
    source=load(BASE/'manifest.json')
    user='Identify the same marked target in both images. Category reference:\n'+json.dumps(DESCRIPTIONS,ensure_ascii=False)
    manifest={'status':'frozen paired prompt rerun','source_manifest':str(BASE/'manifest.json'),'source_manifest_sha256':sha(BASE/'manifest.json'),'changed_fields':['system','gypsum_board','soft_plastic','hard_plastic'],'unchanged':'same ten images, crops, hashes, YOLO records, category set and remaining descriptions','system':SYSTEM,'user':user,'items':source['items']}
    save(MANIFEST,manifest); print(json.dumps({k:v for k,v in manifest.items() if k not in ('system','user','items')},ensure_ascii=False,indent=2))

def run(provider):
    manifest=load(MANIFEST); config=pilot_config(provider); folder=BASE/f'responses_tightened_v2_{provider}'; folder.mkdir(exist_ok=True)
    for item in manifest['items']:
        target=folder/(item['id']+'.json')
        if target.exists(): continue
        if [sha(p) for p in item['paths']]!=item['hashes']: raise ValueError('input drift')
        content=[{'type':'text','text':manifest['user']}]+[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}} for p in item['paths']]
        payload={'model':config.model,'temperature':0,'enable_thinking':False,'max_tokens':1536,'messages':[{'role':'system','content':manifest['system']},{'role':'user','content':content}]}
        record={'id':item['id'],'provider':provider,'model':config.model,'state':'pending','request_sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}; start=time.perf_counter()
        try:
            request=urllib.request.Request(config.base_url+'/chat/completions',data=json.dumps(payload).encode(),headers={'Authorization':'Bearer '+config.api_key,'Content-Type':'application/json'})
            with urllib.request.urlopen(request,timeout=config.timeout) as response: raw=json.loads(response.read())
            record.update(state='completed',result=parse(raw),raw=raw)
        except Exception as exc: record.update(state='failed',error=f'{type(exc).__name__}: {exc}')
        record['seconds']=time.perf_counter()-start; save(target,record); print(provider,item['id'],record['state'],flush=True)

def report():
    manifest=load(MANIFEST); adjudication=load(BASE/'human_adjudication_20260915.json')['items']; original_manifest=load(BASE/'manifest.json')
    gt={item['id']:adjudication.get(item['id'],{}).get('human_class',item['gt']) for item in original_manifest['items']}
    output={'status':'paired prompt comparison using user-adjudicated labels where available','items':[],'groups':{}}
    for provider,old_folder in [('glm','responses'),('qwen','responses_qwen')]:
        new_folder=BASE/f'responses_tightened_v2_{provider}'; rows=[]
        for item in manifest['items']:
            old=load(BASE/old_folder/(item['id']+'.json')).get('result',{}); new=load(new_folder/(item['id']+'.json')).get('result',{})
            old_final=old.get('top_1_class') if old.get('decision')=='supported' else item['yolo']
            new_final=new.get('top_1_class') if new.get('decision')=='supported' else item['yolo']
            rows.append({'id':item['id'],'human_gt':gt[item['id']],'yolo':item['yolo'],'old_vlm':old.get('top_1_class'),'old_decision':old.get('decision'),'new_vlm':new.get('top_1_class'),'new_decision':new.get('decision'),'old_correct':old.get('top_1_class')==gt[item['id']],'new_correct':new.get('top_1_class')==gt[item['id']],'old_policy_final':old_final,'new_policy_final':new_final,'old_policy_correct':old_final==gt[item['id']],'new_policy_correct':new_final==gt[item['id']]})
        output['items']+=({'provider':provider,**row} for row in rows)
        output['groups'][provider]={'old_correct':sum(r['old_correct'] for r in rows),'new_correct':sum(r['new_correct'] for r in rows),'improved':sum(not r['old_correct'] and r['new_correct'] for r in rows),'regressed':sum(r['old_correct'] and not r['new_correct'] for r in rows),'new_ambiguous':sum(r['new_decision']=='ambiguous' for r in rows),'old_policy_correct':sum(r['old_policy_correct'] for r in rows),'new_policy_correct':sum(r['new_policy_correct'] for r in rows)}
    save(BASE/'tightened_prompt_v2_summary.json',output)
    lines=['# 收紧类别描述后的配对重测','','同一10个双图、YOLO候选和人工裁决标签；只修改soft_plastic、hard_plastic、gypsum_board的类别边界及“不足时ambiguous”规则。策略结果按supported采用VLM类别、ambiguous/unknown保留YOLO计算。','','|模型|原VLM Top-1|新VLM Top-1|新ambiguous|原策略最终|新策略最终|','|---|---:|---:|---:|---:|---:|']
    for provider,v in output['groups'].items(): lines.append(f"|{provider}|{v['old_correct']}/10|{v['new_correct']}/10|{v['new_ambiguous']}|{v['old_policy_correct']}/10|{v['new_policy_correct']}/10|")
    lines+=['','|模型|ID|人工类别|YOLO|原VLM|新VLM|新状态|','|---|---|---|---|---|---|---|']
    for r in output['items']: lines.append(f"|{r['provider']}|{r['id']}|{r['human_gt']}|{r['yolo']}|{r['old_vlm']}|{r['new_vlm']}|{r['new_decision']}|")
    lines+=['','新提示没有让所有Top-1都正确，但ambiguous能够阻止部分错误覆盖。该10例按5个旧标签错类和5个旧标签正确进行选择，且之后又有人工作真值修订，不能作为总体性能或最终阈值证据。']
    (ROOT/'paper_experiments/docs/actionable_val_tightened_prompt_v2_20260915_zh.md').write_text('\n'.join(lines)+'\n',encoding='utf-8'); print(json.dumps(output['groups'],ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('mode',choices=['prepare','run','report']); parser.add_argument('--provider',choices=['glm','qwen']); parser.add_argument('--allow-api',action='store_true'); args=parser.parse_args()
    if args.mode=='prepare': prepare()
    elif args.mode=='run':
        if not args.provider or not args.allow_api: parser.error('run requires --provider and --allow-api')
        run(args.provider)
    else: report()
