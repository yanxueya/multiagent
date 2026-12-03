"""Re-score fixed-60 cached predictions; separate routing and VLM effects.

No inference, training, API calls, threshold fitting, or source edits.
"""
from pathlib import Path
import json,csv,hashlib,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from wastekg.paper.whole_target_ablation import score_boxes,selective_counts
OUT=ROOT/'artifacts/same60_low_conf_control_20261022';OUT.mkdir(exist_ok=True)
load=lambda p:json.loads(p.read_text(encoding='utf8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
kp=ROOT/'artifacts/whole_target_v3_same_images_20261016/evaluation_key.json'
vp=ROOT/'artifacts/whole_target_v3_same_images_20261016/visualization_data.json'
rp=ROOT/'artifacts/ta80_revision_20261019/result.json'
key,vis,result=load(kp),load(vp),load(rp)
sources={str(p.relative_to(ROOT)):sha(p) for p in [kp,vp,rp]}
rows=result['candidates'];byid={r['id']:r for r in rows};vbyid={v['id']:v for v in vis}
labels={'M0_Tp':'YOLO conf=0.02','M0_0.25':'YOLO conf=0.25','M0_0.40':'YOLO conf=0.40 without VLM',
        'M0_0.80':'YOLO conf=0.80 (auxiliary)','M1_whole_VLM':'Whole-image VLM','M2_selective':'Selective YOLO + VLM'}
totals={k:dict(D=0,G=0,M=0,T=0) for k in labels};per_image=[]
for im in key['images']:
    preds=[dict(id=p['id'],class_name=p['class'],bbox=p['bbox'],confidence=p['confidence']) for p in im['predictions']]
    assert all(p['confidence']>=.02 for p in preds)
    assert all(byid[p['id']]['accepted']==(p['confidence']>=.8 or
       (.4<=p['confidence']<.8 and byid[p['id']]['response_state']=='completed' and byid[p['id']]['vlm_top1']==p['class_name'])) for p in preds)
    methods={'M0_Tp':preds,'M0_0.25':[p for p in preds if p['confidence']>=.25],
       'M0_0.40':[p for p in preds if p['confidence']>=.4],
       'M0_0.80':[p for p in preds if p['confidence']>=.8],
       'M1_whole_VLM':vbyid[im['id']]['methods']['M1_whole_VLM'],
       'M2_selective':[p for p in preds if byid[p['id']]['accepted']]}
    for name,ps in methods.items():
        score=score_boxes(im['gt'],ps)
        for k in totals[name]:totals[name][k]+=score[k]
        per_image.append(dict(image_id=im['id'],method=name,**score))
for name,z in totals.items():
    cached=result['common_box_results']['all'][name]
    assert all(z[k]==cached[k] for k in ['D','G','M','T']),name
    z.update(method=labels[name],wrong_outputs=z['D']-z['T'],precision=z['T']/z['D'],
             correct_recall=z['T']/z['G'],localization_recall=z['M']/z['G'])
fixed={name:selective_counts(rows,flags) for name,flags in {
    'all_low_conf':[True]*len(rows),'threshold_only':[r['confidence']>=.4 for r in rows],
    'selective':[r['accepted'] for r in rows]}.items()}
mid=[r for r in rows if .4<=r['confidence']<.8]
scope={name:selective_counts(rr,[r['accepted'] for r in rr]) for name,rr in [
    ('all_medium',mid),('localized_medium',[r for r in mid if r['localized']]),
    ('unlocalized_medium',[r for r in mid if not r['localized']])]}
assert fixed['threshold_only']['a']-fixed['selective']['a']==scope['all_medium']['c']==37
assert fixed['threshold_only']['b']-fixed['selective']['b']==scope['all_medium']['d']==77
assert len(mid)==221 and scope['localized_medium']['d']==18
assert scope['unlocalized_medium']['d']==59
equal_correct=result['same_candidate_mask_results']['all_medium']['same_correct_retention_yolo']
assert equal_correct['a']==scope['all_medium']['a']==78
out=dict(images=len(key['images']),gt=1052,new_api_calls=0,new_inference=0,
    protocol='Same cached post-NMS predictions, score thresholding only; Box IoU >= .50 class-agnostic maximum cardinality then maximum IoU for whole-image reporting. Fixed original mask matching for candidate-level attribution.',
    source_sha256=sources,whole_image=totals,fixed_mask_stages=fixed,review_scopes=scope,
    same_correct_retention_yolo=equal_correct,per_image=per_image)
(OUT/'results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
with (OUT/'whole_image_comparison.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=list(next(iter(totals.values()))));w.writeheader();w.writerows(totals.values())
with (OUT/'candidate_attribution.csv').open('w',newline='',encoding='utf-8-sig') as f:
    fs=['id','image_id','confidence','localized','correct','yolo_class','vlm_top1','response_state','threshold_only','accepted','removed_by_vlm']
    w=csv.DictWriter(f,fieldnames=fs);w.writeheader()
    for r in rows:w.writerow({**{k:r.get(k) for k in fs[:8]},'threshold_only':r['confidence']>=.4,
           'accepted':r['accepted'],'removed_by_vlm':.4<=r['confidence']<.8 and not r['accepted']})
lines=['# 同图低置信YOLO对照及语义复核贡献核算','',
 '本次复算既定60张图、1052个原始GT，使用原有预测与Qwen缓存。未新增图像、人工标签、推理或API请求。阈值保持0.02、0.40、0.80。',
 '', '## 1 为什么需要两个补充对照','',
 'YOLO conf=0.02控制候选入口，回答完整后处理相对原始低置信输出的变化；它仍把低分暂缓与VLM复核合并在一起。YOLO conf=0.40且关闭VLM进一步控制低分暂缓，高置信直通不变，仅在[0.40,0.80)区间将同类确认开关关闭，直接采用全部YOLO类别。后者才能定位VLM确认环节的增量。常规conf=0.25保留为应用参照，不承担单独归因。',
 '', '## 2 同图输出对照','', '| 配置 | 输出D | GT G | 定位匹配M | 匹配且同类T | 错误输出D−T | 精度T/D | 正确识别召回T/G |', '|---|---:|---:|---:|---:|---:|---:|---:|']
for name in ['M0_0.25','M0_Tp','M0_0.40','M1_whole_VLM','M2_selective']:
    z=totals[name];lines.append(f"| {z['method']} | {z['D']} | {z['G']} | {z['M']} | {z['T']} | {z['wrong_outputs']} | {100*z['precision']:.2f}% | {100*z['correct_recall']:.2f}% |")
lines += ['', '此表沿用论文整图Box IoU≥0.50配对，各配置在其最终输出上独立配对。错误输出包括未匹配和错类，不是仅指错类。它是工作点精度/召回，不是mask AP或训练报告中的mAP。低置信基线为同一后NMS缓存的分数截断，未改变NMS或模型，也未声称测量了新一轮推理耗时。',
 '', '## 3 固定候选配对后的贡献分解','',
 '为防止删除候选后重新配对造成归因混淆，以下沿用论文已有固定候选—GT掩膜配对：正确表示原始掩膜匹配且类别一致。此处数值与上表最终输出Box评价不同，不混用。',
 '', '| 阶段 | 接受正确 | 接受错误 | 接受合计 | 相比前一阶段移出的正确 | 相比前一阶段移出的错误 |', '|---|---:|---:|---:|---:|---:|',
 '| conf≥0.02全部采用 | 937 | 629 | 1566 | — | — |',
 '| 仅保留conf≥0.40，无VLM | 872 | 134 | 1006 | 65 | 495 |',
 '| 加入固定三阈值VLM确认 | 835 | 57 | 892 | 37 | 77 |',
 '', '低分暂缓移除了495项错误和65项正确；VLM进一步移除了77项错误和37项正确。不能把全部572项错误拦截都归因于VLM。',
 '', '令Aᵢ表示有效VLM响应的Top-1与YOLO类别一致，Cᵢ为YOLO置信度。关闭VLM时，采用规则U₀ᵢ=1(Cᵢ≥0.40)；开启VLM时，U₁ᵢ=1(Cᵢ≥0.80)+1(0.40≤Cᵢ<0.80)Aᵢ。因此U₀ᵢ−U₁ᵢ=1(0.40≤Cᵢ<0.80)(1−Aᵢ)，两组唯一发生变化的是复核区间内未获确认的候选。Aᵢ不是GT正确性，GT仅用于离线评价。',
 '', '221项复核输入中原正确115项、错误106项。VLM保留78项正确、接受29项错误、暂缓37项正确、拦截77项错误。正确保留率78/115=67.83%；错误拦截率77/106=72.64%；确认精度78/107=72.90%。',
 '', '其中135项离线定位有效：原正确115项、错类20项；保留78项正确、2项错类，拦截18项错类。语义错误拦截率18/20=90.00%，条件确认精度78/80=97.50%。另有86项定位失效候选，59项被拒绝、27项仍被确认；这不意味着VLM能够检验或修复掩膜。',
 '', '为检验收益是否仅来自更严格筛选，在同一221项内另取按YOLO置信度排序、恰好保留78项正确的前缀：该前缀保留48项错误，而VLM确认保留29项错误，少19项。在定位有效子集中，同样保留78项正确时，错误为14项与2项。该参照借助GT离线对齐保留量，不是可部署的新阈值，也不证明总体统计显著性。',
 '', '## 4 可补入4.4.1的设计文字','',
 '在常规YOLO、整图VLM和选择性YOLO–VLM三个主方案之外，本文对固定60张图像的冻结预测增加两个候选控制对照：YOLO（conf=0.02）与系统共享候选入口，用于量化整体筛选相对完整候选输出的变化；关闭VLM的阈值对照直接采用conf≥0.40的YOLO结果，用于控制低分暂缓因素。两对照均保持模型、图像、NMS、预测掩膜及类别不变。整图结果使用统一Box配对协议，VLM增量则使用已冻结的候选—GT掩膜对应关系核算，分别报告错误拦截与正确保留，避免将入口调整、重配对或覆盖减少解释为语义识别提升。该补充分析复用既定缓存，不参与阈值再选择。',
 '', '## 5 结果解释','',
 '低置信YOLO产生更多候选，提高正确识别召回，也增加未匹配与错类输出。三阈值流程通过低分暂缓和语义确认提高自动接受结果的可靠性，代价是减少正确输出总数。与关闭VLM且保持相同分流的对照相比，VLM拒绝77项错误并暂缓37项正确；因此其贡献应表述为有代价的错误筛选。定位有效实例上的18项错类拦截提供更直接的语义复核证据；完整自然候选效果仍受定位质量限制。',
 '', '## 6 追溯','', '- results.json：源文件SHA-256、逐图评分、阶段计数。','- whole_image_comparison.csv：整图对照。','- candidate_attribution.csv：1566项逐候选采用变化。','- 全部整图计数经重新执行原评价函数，与冻结缓存逐项一致。']
report=ROOT/'paper_experiments/docs/同图低置信YOLO对照与语义复核贡献_20261022.md'
report.write_text('\n'.join(lines)+'\n',encoding='utf8')
assert all(sha(ROOT/p)==h for p,h in sources.items())
print(json.dumps({'report':str(report),'images':len(key['images']),'all_existing_scores_reproduced':True,'new_api_calls':0,'fixed_mask_stages':fixed,'review_scopes':scope},ensure_ascii=False,indent=2))
