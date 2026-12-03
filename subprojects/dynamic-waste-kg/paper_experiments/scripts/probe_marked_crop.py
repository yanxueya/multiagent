"""Paired marked-crop intervention, only original 46 routed candidates."""
import argparse
import copy
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFilter
import run_selective_review_pilot as pilot
BASE=pilot.OUT
OUT=BASE/'marked_crop_pair'

def prepare():
    if OUT.exists(): raise FileExistsError(OUT)
    m=pilot.read(BASE/'manifest.json'); new=copy.deepcopy(m)
    OUT.mkdir()
    new['items']=[]
    for item in m['items']:
        if not .3<=item['confidence']<.85: continue
        assert [pilot.sha(p) for p in item['paths']]==item['hashes']
        row=copy.deepcopy(item)
        pred=pilot.read(BASE/(item['image_id']+'_candidates.json'))[int(item['id'].split('_d')[1])-1]
        with Image.open(item['paths'][1]) as pic: crop=pic.convert('RGB')
        x1,y1,x2,y2=item['crop_box']; sx=crop.width/(x2-x1); sy=crop.height/(y2-y1)
        mask=Image.new('L',crop.size); ImageDraw.Draw(mask).polygon([((x-x1)*sx,(y-y1)*sy) for x,y in pred['mask_polygon']],fill=255)
        # Exterior one-pixel ring preserves all pixels inside the predicted mask.
        a=np.asarray(mask); dil=np.asarray(mask.filter(ImageFilter.MaxFilter(3)))
        ring=(dil>0)&(a==0); pixels=np.asarray(crop).copy(); pixels[ring]=[255,0,255]
        path=OUT/(item['id']+'_crop.png'); Image.fromarray(pixels).save(path)
        row['paths']=[item['paths'][0],str(path)]; row['hashes']=[pilot.sha(p) for p in row['paths']]
        row['changed_pixels']=int(ring.sum()); new['items'].append(row)
    assert len(new['items'])==46
    new['user']=m['user'].replace('its unmarked expanded crop','its expanded crop with the same target outlined in magenta')
    new['intervention']='exterior 1px magenta crop mask ring; minimal user wording updated; everything else fixed'
    new['parent_manifest_sha256']=pilot.sha(BASE/'manifest.json')
    pilot.save(OUT/'manifest.json',new)
    print('prepared',len(new['items']))

def report():
    m=pilot.read(BASE/'manifest.json'); old=pilot.read(BASE/'summary.json')['items']
    newm=pilot.read(OUT/'manifest.json'); changes=[]; updated=copy.deepcopy(old)
    for r in updated:
        if not .3<=r['confidence']<.85: continue
        rec=pilot.read(OUT/'responses'/(r['id']+'.json'))
        assert rec['state'] in ('completed','failed')
        result=rec.get('result',{})
        agree=rec['state']=='completed' and result.get('decision')=='supported' and result.get('top_1_class')==r['yolo_class']
        changes.append({'id':r['id'],'yolo_correct_fixed':r['correct'],'gt_class':r['gt_class'],
            'old_agree':r['agreement'],'new_agree':agree,'old_vlm_class':r['vlm_class'],
            'new_result':result,'state':rec['state'],'seconds':rec['seconds'],'tokens':rec.get('raw',{}).get('usage',{}).get('total_tokens',0)})
        r['agreement']=agree
    # Reuse identical accepted-set geometry evaluator, redirect only input/output.
    import rematch_selective_review_audit as rematch
    (OUT/'evaluation').mkdir(exist_ok=True)
    merged=pilot.read(BASE/'summary.json'); merged['items']=updated
    original_read=rematch.read
    rematch.read=lambda p:merged if Path(p)==BASE/'summary.json' else original_read(p)
    rematch.OUT=OUT/'evaluation'; rematch.main()
    counts=pilot.read(OUT/'evaluation/accepted_set_rematch.json')['counts']
    oldcounts=pilot.read(BASE/'case_audit/accepted_set_rematch.json')['counts']
    def routing(r): return r['confidence']>=.85 or (.3<=r['confidence']<.85 and r['agreement'])
    k=sum(routing(r) for r in updated)
    # Same count comparator computed directly by geometry evaluator in another snapshot.
    cutoff=sorted((r['confidence'] for r in updated),reverse=True)[k-1]
    merged['same_coverage_diagnostic']=[{'name':'YOLO_same_count_new','posthoc_cutoff':cutoff}]
    rematch.main()
    counts=pilot.read(OUT/'evaluation/accepted_set_rematch.json')['counts']
    gt=sum(im['gt_count'] for im in m['images'])
    compare={'YOLO030':oldcounts['YOLO_conf030'],'old_selective':oldcounts['selective_030_085'],
             'marked_selective':counts['selective_030_085'],'YOLO_same_count_new':counts['YOLO_same_count_new']}
    for v in compare.values():
        v['precision']=v['correct']/v['accepted'] if v['accepted'] else None
        v['correct_instance_recall']=v['correct']/gt
        v['gt_not_correctly_accepted']=gt-v['correct']
    summary={'gt_count':gt,'comparison':compare,'changes':changes,
             'failed':sum(r['state']=='failed' for r in changes),'tokens':sum(r['tokens'] for r in changes),
             'serial_seconds':sum(r['seconds'] for r in changes),
             'restored_correct_fixed':[r['id'] for r in changes if r['yolo_correct_fixed'] is True and not r['old_agree'] and r['new_agree']],
             'lost_correct_fixed':[r['id'] for r in changes if r['yolo_correct_fixed'] is True and r['old_agree'] and not r['new_agree']]}
    pilot.save(OUT/'paired_summary.json',summary)
    lines=['# 裁剪目标标记配对试验：面向完整实例识别的评价','',
        '目标：尽可能多地保留定位匹配且类别正确的建筑垃圾实例，为后续动作提供可审查感知输入。本实验不验证实际抓取成功。','',
        '## 设置与边界','',
        '冻结C、640输入、NMS IoU 0.7、候选上限100、0.05底线、0.30/0.85路由。原6张开发图共116个GT、144候选；对全部46个中等置信候选追加Qwen调用。其余候选处理不变，不按结果挑图。',
        '输入仍为整图与扩边30%裁剪。仅增加裁剪图预测掩膜外侧一像素洋红轮廓，并将user中的unmarked改成对应的标记描述。模型、system、类别全集、温度、token上限不变。不透露YOLO类别，不自动改类别；supported且同意YOLO才接受。',
        '这验证的是目标指向干预，不是掩膜改进、重新检测或最终三阈值学习。46次调用集中在公开图，不能推断实验室域同样获益。旧回答来自缓存，新旧调用未同时随机交错，单次API输出存在波动。','',
        '## 最终接受集合结果','',
        '按每个接受集合重新进行类别无关mask IoU≥0.5一对一匹配（640栅格），再核对类别。正确实例召回率=正确接受数/116；这是单阈值诊断，不是COCO mAP。漏检、弃权、错类都不能算正确识别。','',
        '|方案|接受数|正确接受|错误/未匹配|精确率|正确实例召回率|未正确接受GT|',
        '|---|---:|---:|---:|---:|---:|---:|']
    for name,v in compare.items():
        lines.append(f"|{name}|{v['accepted']}|{v['correct']}|{v['wrong']}|{v['precision']:.2%}|{v['correct_instance_recall']:.2%}|{v['gt_not_correctly_accepted']}|")
    lines+=['','相同数量YOLO对照为事后开发诊断，不将截断值作为正式阈值。现有标签疑似漏标未修改，未匹配不全等于类别错误。','',
        '## 逐候选变化与成本','',
        '以下按原冻结候选标签统计，与上表接受集合复配对口径分开：',
        '- 恢复接受的原正确候选：'+str(summary['restored_correct_fixed']),
        '- 新增拒绝的原正确候选：'+str(summary['lost_correct_fixed']),
        f"- 新调用46次；失败{summary['failed']}次；返回记录token合计{summary['tokens']}；各HTTP耗时之和{summary['serial_seconds']:.1f}秒（三并发，不是墙钟时间）。",
        '失败保留原始响应，不自动重试、不计为有效语义拒绝。','',
        '|候选|原同意|新同意|原YOLO正确|新VLM类别|新决策|',
        '|---|---|---|---|---|---|']
    for r in changes:
        if r['old_agree']!=r['new_agree'] or r['id'] in ['N06_d051','N06_d061','N06_d062']:
            lines.append(f"|{r['id']}|{r['old_agree']}|{r['new_agree']}|{r['yolo_correct_fixed']}|{r['new_result'].get('top_1_class')}|{r['new_result'].get('decision',r['state'])}|")
    lines+=['','## 复现与用途','',
        '脚本：`paper_experiments/scripts/probe_marked_crop.py`，prepare/run/report分别准备、实际API调用及离线报告。',
        '缓存：`artifacts/selective_review_natural6_20260914/marked_crop_pair/`，含manifest、双图引用、response、paired_summary及最终集合匹配明细。',
        '保持旧pipeline不变。语义复核不能新增漏检实例或修复错误mask。后续机械臂还需几何与执行资格检查，不能将本表的正确匹配直接称为可抓取。']
    lines+=['','## 审查结论与下一步','',
        '本轮标记比原选择性方案多保留2个正确实例，但新增1个未匹配接受，仍落后于相同接受数量的YOLO排序。不能据此替换正式pipeline或声称整体识别收益已建立。',
        'd061由brick改为metal，回答开始描述细弯杆，与标记目标相符；d051仍描述塑料，目标指向或视觉歧义未解决。d042/d047/d048仍给出与YOLO相同的类别但转为ambiguous，造成新增弃权。单次响应变化不能全归因于标记。',
        'd062的真实标签为soft_plastic，YOLO为concrete，VLM两次均为brick：拦截错误YOLO不等于识别出了正确类别。当前仅同意才接受的复核规则没有纠正类别能力，更无法新增漏检。因此不能把错误拦截率替代正确实例召回率。',
        '面向最初目标，保留完整候选记录并区分“发现”“类别确认”“待复核”，不要在对象清单中抹去弃权目标；但待复核也不计为已准确识别。后续行动资格与感知候选清单分开。此处是后续设计建议，本轮没有修改KG或动作接口。',
        '下一步应在固定定位匹配的实例上，先量化VLM真正修正错类的潜力与损害正确类别的风险，再决定是否设计受约束的类别修正机制。不能直接改为无条件采用VLM类别；本轮没有验证该机制。若语义纠错潜力不足，应将资源转向YOLO定位/掩膜与数据，而不是持续追加prompt规则。',
        'evaluation中的all_review混合了新中置信回答和旧区间外缓存，仅为复用诊断程序的附带输出，不是新全量标记试验，不能作为该方法结果引用。正式对比仅使用本报告四行。']
    (pilot.ROOT/'paper_experiments/docs/marked_crop_pair_results_20260914_zh.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k!='changes'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['prepare','run','report']); a=p.parse_args()
    if a.mode=='prepare': prepare()
    elif a.mode=='run': pilot.OUT=OUT; pilot.run()
    else: report()
