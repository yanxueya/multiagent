"""Read-only cache audit for the AEI1023 manuscript; no inference or API calls."""
from pathlib import Path
import json, hashlib, collections, sys
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/aei1023_full_audit'; OUT.mkdir(exist_ok=True)
load=lambda p:json.loads(Path(p).read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
sys.path.insert(0,str(ROOT))
from wastekg.paper.whole_target_ablation import score_boxes,selective_counts
same=ROOT/'artifacts/whole_target_v3_same_images_20261016'
key=load(same/'evaluation_key.json'); vis=load(same/'visualization_data.json')
vby={r['id']:r for r in vis}
old=load(ROOT/'artifacts/same60_low_conf_control_20261022/results.json')
result=load(ROOT/'artifacts/ta80_revision_20261019/result.json')
byid={r['id']:r for r in result['candidates']}
totals={k:dict(D=0,G=0,M=0,T=0) for k in old['whole_image']}
for im in key['images']:
    ps=[dict(id=p['id'],class_name=p['class'],bbox=p['bbox'],confidence=p['confidence']) for p in im['predictions']]
    configs={'M0_Tp':ps,'M0_0.25':[p for p in ps if p['confidence']>=.25],
      'M0_0.40':[p for p in ps if p['confidence']>=.4], 'M0_0.80':[p for p in ps if p['confidence']>=.8],
      'M1_whole_VLM':vby[im['id']]['methods']['M1_whole_VLM'],
      'M2_selective':[p for p in ps if byid[p['id']]['accepted']]}
    for name,preds in configs.items():
        z=score_boxes(im['gt'],preds)
        for f in totals[name]:totals[name][f]+=z[f]
for name,z in totals.items():
    assert all(z[k]==old['whole_image'][name][k] for k in z),name
val=load(ROOT/'artifacts/single_val_manuscript_20261019/analysis.json')
cal=load(ROOT/'artifacts/joint_threshold_revision_20261019/calibration.json')
assert val['sample']=={'candidates':700,'images':327,'localized':408,'correct':351}
assert cal['chosen']['ta']==.8 and cal['chosen']['tr']==.4
src=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923'
vm=load(src/'manifest.json')
testdir=ROOT/'artifacts/threshold_ta90_test600_20261019'
tm=load(testdir/'manifest.json'); tk=load(testdir/'evaluation_key.json')
tr=[r for r in tk['items'] if .4<=r['confidence']<.8]
assert len(tr)==400 and len({r['image'] for r in tr})==247
failure={}; detailed={}; prompts=load(same/'manifest.json')['prompts']
for name,rows,folder in [('val700',vm['items'],src/'qwen_run/responses_qwen'),('test400',tr,testdir/'responses_qwen')]:
    records=[load(folder/(r['id']+'.json')) for r in rows]
    failure[name]=dict(collections.Counter(r.get('state') for r in records))
    errors=[r for r in records if r.get('state')!='completed']
    detailed[name]=[{'id':r.get('id',r.get('candidate_id')),'keys':list(r),'error':r.get('error'), 'response_text':str(r.get('raw_content',''))[:120]} for r in errors]
    if name=='test400':
        trial=[]
        for r,rec in zip(rows,records):
            trial.append({'correct':r['yolo_correct'],'localized':r['localization_valid'],
                'accepted':rec['state']=='completed' and rec['result']['top_1_class']==r['yolo_class']})
        scored={name:selective_counts(rr,[r['accepted'] for r in rr]) for name,rr in [('all',trial),('localized',[r for r in trial if r['localized']])]}
        assert [scored['all'][x] for x in ['a','b','c','d']]==[122,72,66,140]
        assert [scored['localized'][x] for x in ['N','a','b','c','d']]==[237,122,8,66,41]
same_names={Path(r['image']).name for r in key['images']}
overlap=sorted(same_names & {r['image'] for r in tr})
sourcefiles=[src/'manifest.json',testdir/'manifest.json',same/'manifest.json',same/'evaluation_key.json',ROOT/'artifacts/single_val_manuscript_20261019/analysis.json',ROOT/'artifacts/same60_low_conf_control_20261022/results.json']
out={'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in sourcefiles},'box_results_recomputed':totals,
 'test400_counts_recomputed':scored,'failure_states':failure,'failure_records':detailed,
 'same60_test400_image_overlap':len(overlap),'overlap_names':overlap,
 'target_user_prompts_identical':vm['user']==prompts['instance_user']==tm['prompts']['instance_user'],
 'target_system_prompts_identical':vm['system']==prompts['instance_system'],
 'whole_and_test_system_identical':prompts['instance_system']==tm['prompts']['instance_system'],
 'new_api_calls':0,'new_inference':0}
(OUT/'source_evidence_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in out.items() if k not in ['source_sha256','failure_records','overlap_names']},ensure_ascii=False,indent=2))
print('FAILURE_EXAMPLES',json.dumps({k:v[:3] for k,v in detailed.items()},ensure_ascii=False,indent=2))
