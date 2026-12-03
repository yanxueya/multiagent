"""Frozen final development audit: GLM, 46 existing ROIs, three decision rules."""
import argparse
import copy
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import run_selective_review_pilot as pilot
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
BASE=pilot.OUT
OUT=BASE/'final_glm_audit'

def prepare():
    if OUT.exists(): raise FileExistsError(OUT)
    m=pilot.read(BASE/'marked_crop_pair/manifest.json')
    m['provider']='glm'; m['model']=pilot.pilot_config('glm').model
    m['protocol']={'frozen_before_calls':True,'calls':46,'no_retries':True,
        'baseline':'accept YOLO C>=.30',
        'conflict_defer':'same baseline; only supported different known class defers',
        'supported_replace':'same baseline; only supported different known class replaces; uncertain/failure retains YOLO',
        'stop':'no net correction gain => stop automatic VLM correction in this pipeline; no prompt or threshold sweeps',
        'limits':'development only, 6 images; class errors scarce; no universal claim'}
    OUT.mkdir(); pilot.save(OUT/'manifest.json',m)
    print(m['model'],len(m['items']))

def report():
    m=pilot.read(OUT/'manifest.json'); source=pilot.read(BASE/'manifest.json')
    rows=copy.deepcopy(pilot.read(BASE/'summary.json')['items']); changes=[]
    for r in rows:
        r['replacement']=r['yolo_class']; r['conflict']=False
        if not .3<=r['confidence']<.85: continue
        rec=pilot.read(OUT/'responses'/(r['id']+'.json'))
        assert rec['state'] in ('completed','failed')
        v=rec.get('result',{}); cls=v.get('top_1_class')
        conflict=rec['state']=='completed' and v.get('decision')=='supported' and cls in KNOWN_VISUAL_CLASSES and cls!=r['yolo_class']
        r['conflict']=conflict
        if conflict: r['replacement']=cls
        changes.append({'id':r['id'],'yolo':r['yolo_class'],'gt_fixed':r['gt_class'],'conflict':conflict,
            'new_class':r['replacement'],'response':v,'state':rec['state'],
            'tokens':rec.get('raw',{}).get('usage',{}).get('total_tokens',0),'seconds':rec['seconds']})
    policies={'YOLO':lambda r:r['confidence']>=.3,
              'conflict_defer':lambda r:r['confidence']>=.3 and not r['conflict'],
              'supported_replace':lambda r:r['confidence']>=.3}
    results={k:[] for k in policies}
    for im in source['images']:
        with Image.open(im['path']) as pic: w,h=pic.size
        def mask(poly):
            pic=Image.new('1',(640,640)); ImageDraw.Draw(pic).polygon(poly,fill=1); return np.asarray(pic,dtype=bool)
        gt=[]
        for line in Path(im['label_path']).read_text().splitlines():
            v=list(map(float,line.split())); gt.append((KNOWN_VISUAL_CLASSES[int(v[0])],mask([(x*640,y*640) for x,y in zip(v[1::2],v[2::2])])))
        preds=pilot.read(BASE/(im['id']+'_candidates.json')); local=[r for r in rows if r['image_id']==im['id']]; edges=[]
        for r in local:
            p=preds[int(r['id'].split('_d')[1])-1]; pm=mask([(x/w*640,y/h*640) for x,y in p['mask_polygon']])
            for j,(_,gm) in enumerate(gt):
                u=np.logical_or(pm,gm).sum(); iou=float(np.logical_and(pm,gm).sum()/u) if u else 0
                if iou>=.5: edges.append((iou,r['id'],j))
        for name,accept in policies.items():
            chosen={r['id']:r for r in local if accept(r)}; used=set(); matched={}
            for iou,rid,j in sorted(edges,reverse=True):
                if rid in chosen and rid not in matched and j not in used: matched[rid]=(j,iou); used.add(j)
            for rid,r in chosen.items():
                pair=matched.get(rid); cls=r['replacement'] if name=='supported_replace' else r['yolo_class']
                results[name].append({'id':rid,'class':cls,'gt':gt[pair[0]][0] if pair else None,
                    'correct':bool(pair and cls==gt[pair[0]][0]),'iou':pair[1] if pair else None})
    gtcount=sum(im['gt_count'] for im in source['images'])
    counts={k:{'accepted':len(v),'correct':sum(r['correct'] for r in v),'wrong':sum(not r['correct'] for r in v),
        'unmatched':sum(r['gt'] is None for r in v),'precision':sum(r['correct'] for r in v)/len(v),
        'recall':sum(r['correct'] for r in v)/gtcount} for k,v in results.items()}
    pairs=list(zip(results['YOLO'],results['supported_replace']))
    assert all(a['id']==b['id'] and a['gt']==b['gt'] for a,b in pairs)
    fixed=[a['id'] for a,b in pairs if a['gt'] is not None and not a['correct'] and b['correct']]
    broken=[a['id'] for a,b in pairs if a['correct'] and not b['correct']]
    summary={'model':m['model'],'counts':counts,'corrected':fixed,'damaged':broken,'net_gain':len(fixed)-len(broken),
        'failed':sum(r['state']=='failed' for r in changes),'tokens':sum(r['tokens'] for r in changes),
        'serial_http_seconds':sum(r['seconds'] for r in changes),'changes':changes,'matching':results}
    pilot.save(OUT/'summary.json',summary)
    lines=['# GLM最终语义纠错审计','',
        '目的：检验VLM是否能在固定YOLO定位上增加正确实例识别，而非只通过拒绝降低错误。此轮不修改正式pipeline。','',
        '## 冻结协议','',
        f"模型：{m['model']}。原46个中等置信候选，整图+外侧一像素标记裁剪，原system与类别名prompt。温度0、max_tokens1536、enable_thinking=False（请求参数，不保证供应商内部实现）。不告诉YOLO类别。无训练、无自动重试、无阈值或prompt扫描。协议先于调用保存。",
        '6图116个GT，候选底线0.05；评价集合为C≥0.30。≥0.85保持YOLO。46项调用均来自公开域；实验室图没有路由调用，因此不是实验室纠错能力验证。',
        '不确定/unknown/失败均保留YOLO：复核没有证据，不等于YOLO错误。只有supported且为不同的11类之一，才触发冲突。分别测试暂缓确认和替换类别。','',
        '## 最终实例结果','',
        '各接受集合类别无关mask IoU≥0.5贪心一对一配对（640栅格）；再核对类别。不是COCO AP或抓取成功率。未匹配包含重复/定位/疑似漏标，不能都称材料错类。','',
        '|规则|接受|正确|错误/未匹配|精确率|正确实例召回率|','|---|---:|---:|---:|---:|---:|']
    for k,v in counts.items(): lines.append(f"|{k}|{v['accepted']}|{v['correct']}|{v['wrong']}|{v['precision']:.2%}|{v['recall']:.2%}|")
    lines+=['',f"纠正错类：{fixed}；改坏正确类别：{broken}；净收益：{summary['net_gain']}。",
        f"API失败{summary['failed']}/46；返回token合计{summary['tokens']}；HTTP时间累计{summary['serial_http_seconds']:.1f}秒，三并发，不等于墙钟耗时。",
        '','## 所有明确冲突','', '|实例|YOLO|当前集合GT|GLM|','|---|---|---|---|']
    base={r['id']:r for r in results['YOLO']}
    for r in changes:
        if r['conflict']: lines.append(f"|{r['id']}|{r['yolo']}|{base[r['id']]['gt']}|{r['new_class']}|")
    lines+=['','## 结论与停止条件','',
        ('净收益未改善：按事先协议停止本轮自动VLM类别修正方向，不再在这批图上改prompt、阈值或继续付费重试。保留YOLO为稳定感知前端；VLM不接管自动类别结果。' if summary['net_gain']<=0 else '出现开发集净增益，但仅为小样本线索；不得直接上线或称普遍有效，需要独立数据验证。'),
        '这说明当前模型、图像和规则组合的适用边界，不证明所有VLM无效。重复使用6图且有效语义错类很少，不做显著性或泛化声明。几何漏检和mask错误仍需检测端解决。',
        '场景候选记录与行动资格分离：不确定候选保留在清单但不宣称已确认或可抓取。此次仅审计，无KG/机械臂接口变更。',
        '','## 复现','',
        '`paper_experiments/scripts/final_glm_review_audit.py`；缓存`artifacts/selective_review_natural6_20260914/final_glm_audit/`。manifest含冻结规则，responses保存原始回答，summary含全部配对与变化。']
    (pilot.ROOT/'paper_experiments/docs/final_glm_review_audit_20260914_zh.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('changes','matching')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run','report']); a=p.parse_args()
    if a.mode=='prepare': prepare()
    elif a.mode=='report': report()
    else:
        config=pilot.pilot_config('glm'); pilot.pilot_config=lambda _:config; pilot.OUT=OUT; pilot.run()
