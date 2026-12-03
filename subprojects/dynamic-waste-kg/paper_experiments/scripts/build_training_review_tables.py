"""Refresh evidence tables in the single consolidated Markdown report."""
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/'artifacts'
REPORT=ROOT/'paper_experiments/docs/yolo_training_complete_review_20260904_zh.md'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def csv_rows(path):
    with path.open(encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def table(headers, rows):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+
                     ['|'+'|'.join(map(str,row))+'|' for row in rows])


def main():
    inventory=read(ART/'training_inventory_20260904.json')
    audit=read(ART/'training_review_checkpoint_audit_20260904.json')
    runs=dict(A='yolo11n_seg_baseline_seed0', B='model_b_yolo11n_seed0', C='model_c_mixed_v1_seed0',
              C0='control_from_mixed_seed0', U='evidence_from_mixed_seed0', M='structure_from_mixed_seed0')
    datasets={
        '公开831张':dict(A='baseline_public_test_20260904',C='model_c_mixed_evaluation_20260904/last_public_test',
            C0='uncertainty_ablation_evaluation_20260904/control_public',U='uncertainty_ablation_evaluation_20260904/evidence_public',M='multiscale_structure_evaluation_20260904/structure_public'),
        '实验室36张':dict(A='lab_labeled_before_20260904',B='lab_model_b_test_20260904',C='model_c_mixed_evaluation_20260904/last_lab_test',
            C0='uncertainty_ablation_evaluation_20260904/control_lab',U='uncertainty_ablation_evaluation_20260904/evidence_lab',M='multiscale_structure_evaluation_20260904/structure_lab'),
        '换背景19张':dict(B='lab_background_model_b_20260904',C='model_c_mixed_evaluation_20260904/last_background_test',
            C0='uncertainty_ablation_evaluation_20260904/control_background',U='uncertainty_ablation_evaluation_20260904/evidence_background',M='multiscale_structure_evaluation_20260904/structure_background'),
        '公开子集18张':dict(A='current_yolo_vlm_images_20260904/evaluation_model_a',B='current_yolo_vlm_images_20260904/evaluation',C='model_c_mixed_evaluation_20260904/last_historical18_test')}
    metrics={d:{m:read(ART/p/'overall_metrics.json') for m,p in models.items()} for d,models in datasets.items()}
    expected={m:audit[n]['last_sha256' if m=='C' else 'best_sha256'] for m,n in runs.items()}
    for domain,models in metrics.items():
        for model,obj in models.items():
            assert obj['metadata']['weights_sha256']==expected[model], (domain,model)
    blocks={}
    public=csv_rows(ROOT/'datasets/waste11_public_nocdw_20260904_v1/class_counts.csv')
    blocks['PUBLIC_CLASS_TABLE']=table(['ID','类别','公开训练实例','公开验证实例','公开测试实例'],
        [[r['id'],r['class'],r['train_instances'],r['val_instances'],r['test_instances']] for r in public])
    lab_counts=[[51,10,4],[68,6,20],[43,13,18],[66,11,15],[0,0,0],[36,13,12],[46,6,3],[28,8,4],[44,9,12],[54,11,14],[39,5,5]]
    assert [sum(r[i] for r in lab_counts) for i in range(3)]==[475,92,107]
    blocks['LAB_CLASS_TABLE']=table(['类别','训练实例','验证实例','测试实例'],[[r['class'],*counts] for r,counts in zip(public,lab_counts)])
    rows=[]
    for model,name in runs.items():
        rec=next(r for r in inventory if Path(r['run']).name==name)
        a=rec['config']
        rows.append([model,a['epochs'],rec['csv_rows'],a['optimizer'],a['lr0'],a['patience'],
            f"{float(rec['last']['time']):.3f}",f"{float(rec['last']['time'])/60:.2f}",
            'last，第20轮' if model=='C' else 'best，第'+str(audit[name]['best_csv_epoch'])+'轮'])
    blocks['TRAIN_TABLE']=table(['模型','计划轮数','实际CSV轮数','优化器配置','lr0配置','patience','CSV秒','分钟','最终评价权重'],rows)
    locpaths=dict(B='lab_background_localization_20260904',C='model_c_background_localization_20260904',
        C0='uncertainty_ablation_evaluation_20260904/control_localization',U='uncertainty_ablation_evaluation_20260904/evidence_localization',
        M='multiscale_structure_evaluation_20260904/structure_localization')
    loc={k:read(ART/v/'results.json') for k,v in locpaths.items()}
    rows=[]; strict=[]
    for cutoff in [.25,.1,.05]:
        for model,obj in loc.items():
            assert obj['weights_sha256']==expected[model]
            def item(kind,iou):
                return next(r for r in obj['totals'] if (r['confidence'],r['kind'],r['iou'])==(cutoff,kind,iou))
            b,m=item('box',.5),item('mask',.5)
            assert b['ground_truth']==m['ground_truth']==152
            assert b['candidates']==b['localized']+b['unmatched_candidates']
            rows.append([f'{cutoff:.2f}',model,b['candidates'],b['localized'],f"{b['recall']*100:.2f}%",m['localized'],f"{m['recall']*100:.2f}%",
                         b['correct_class_in_localization_matching'],b['localized']-b['correct_class_in_localization_matching'],152-b['localized'],b['unmatched_candidates']])
            b,m=item('box',.75),item('mask',.75)
            strict.append([f'{cutoff:.2f}',model,b['localized'],f"{b['recall']*100:.2f}%",m['localized'],f"{m['recall']*100:.2f}%"])
    blocks['LOCALIZATION_TABLE']=table(['conf','模型','候选','框匹配','框召回','掩膜匹配','掩膜召回','固定框配对类别正确','错类','框未匹配真值','多余框候选'],rows)
    blocks['STRICT_TABLE']=table(['conf','模型','IoU≥0.75框匹配','框召回','IoU≥0.75掩膜匹配','掩膜召回'],strict)
    rows=[]
    for domain,models in metrics.items():
        rows.append([domain]+[f"{models[m]['overall']['mask']['map50_95']*100:.2f}%" if m in models else '—' for m in runs])
    blocks['MASTER_TABLE']=table(['集合','A','B','C','C0','U','M'],rows)
    sections=[]; class_sections=[]
    for domain,models in metrics.items():
        rows=[]
        for model,obj in models.items():
            rows.append([model]+[f"{obj['overall'][kind][key]*100:.3f}" for kind in ['box','mask'] for key in ['precision','recall','map50','map50_95']])
        sections.append('**'+domain+'**\n\n'+table(['模型','B-P','B-R','B-mAP50','B-mAP50–95','M-P','M-R','M-mAP50','M-mAP50–95'],rows))
        classes={model:csv_rows(ART/datasets[domain][model]/'per_class_metrics.csv') for model in models}
        rows=[]
        for row in next(iter(classes.values())):
            class_id=row['class_id']; values=[]
            for model,items in classes.items():
                item=next(r for r in items if r['class_id']==class_id)
                assert item['instances']==row['instances'],(domain,model,class_id)
                values.append(f"{float(item['mask_map50_95'])*100:.2f}" if int(item['instances']) and item['mask_map50_95'] else '—')
            rows.append([row['class_name'],row['instances'],*values])
        class_sections.append('**'+domain+'**\n\n'+table(['类别','有效实例',*models],rows))
    blocks['METRICS_TABLES']='\n\n'.join(sections)
    blocks['CLASS_TABLES']='\n\n'.join(class_sections)
    history=[r for r in inventory if Path(r['run']).name not in runs.values()]
    rows=[]
    for i,rec in enumerate(history,1):
        a=rec['config']; peak=rec['peak_mask_validation']
        model=a['model'] if 'paper_e1' in rec['run'] else 'YOLO11n-seg旧任务'+('（既有权重继续训练）' if 'weights' in a['model'] else '')
        rows.append([f'H{i}',model,'旧11类分组版本' if 'paper_e1' in rec['run'] else '早期任务版本',a['epochs'],rec['csv_rows'],a['batch'],
            f"{float(rec['last']['time']):.3f}",peak['epoch'],f"{float(peak['metrics/mAP50-95(M)'])*100:.3f}%"])
    blocks['HISTORY_TABLE']=table(['记录','模型/路径性质','数据版本','计划轮数','CSV轮数','batch','累计秒','掩膜验证峰值轮','掩膜验证峰值'],rows)
    rows=[]
    for name in ['yolo11n_e50','yolo11n_e100','yolo11s_e50','yolov9c_e50']:
        obj=read(ART/'model_comparison_test'/name/'overall_metrics.json'); b=obj['overall']['box'];m=obj['overall']['mask']
        rows.append([name]+[f'{x*100:.3f}' for x in [b['map50_95'],m['map50'],m['map50_95'],m['precision'],m['recall']]] )
    blocks['HISTORY_TEST_TABLE']=table(['历史模型','Box mAP50–95','Mask mAP50','Mask mAP50–95','Mask P','Mask R'],rows)
    weight_paths=dict(A='training_records/completed_baseline_20260904/weights/best.pt',B='lab_model_b_test_20260904/frozen_model_b/weights/best.pt',
        C='model_c_mixed_evaluation_20260904/frozen/last.pt',C0='uncertainty_ablation_evaluation_20260904/frozen/control/best.pt',
        U='uncertainty_ablation_evaluation_20260904/frozen/evidence/best.pt',M='multiscale_structure_evaluation_20260904/frozen/best.pt')
    rows=[]
    for model,path in weight_paths.items():
        absolute=ART/path
        assert hashlib.sha256(absolute.read_bytes()).hexdigest()==expected[model]
        rows.append([model,f'[{path}]({absolute.as_posix()})',f'`{expected[model]}`'])
    blocks['WEIGHT_TABLE']=table(['模型','冻结权重','SHA256'],rows)
    text=REPORT.read_text(encoding='utf-8')
    for key,block in blocks.items():
        start=f'<!-- {key} -->';end=f'<!-- END_{key} -->'
        content=start+'\n\n'+block+'\n\n'+end
        pattern=re.escape(start)+r'.*?'+re.escape(end)
        if end in text:text=re.sub(pattern,lambda m:content,text,flags=re.S)
        else:
            assert text.count(start)==1,key
            text=text.replace(start,content)
    REPORT.write_text(text,encoding='utf-8')
    anchors=set(re.findall(r'<a id="([^"]+)"></a>',text))
    for target in re.findall(r'\]\(([^)]+)\)',text):
        if target.startswith('#'):
            assert target[1:] in anchors,target
        elif re.match(r'^[A-Za-z]:/',target):
            assert Path(target).exists(),target
    assert text.count('```')%2==0
    assert text.count('\\[')==text.count('\\]')
    previous_columns=None
    table_count=0
    for line in text.splitlines():
        if line.startswith('|') and line.endswith('|'):
            columns=len(line.split('|'))
            if previous_columns is None:table_count+=1
            else:assert columns==previous_columns,line
            previous_columns=columns
        else:previous_columns=None
    evidence=dict(source_metric_files=[str(ART/p/'overall_metrics.json') for paths in datasets.values() for p in paths.values()],
        report=str(REPORT),training_records=len(inventory),current_models=list(runs),history_records=len(history),
        tables=list(blocks),weights_sha256=expected)
    (ART/'training_review_evidence_20260904.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Updated {len(blocks)} table sections; {len(text)} characters, {len(text.splitlines())} lines; {table_count} tables and {len(anchors)} navigation anchors checked; weights and metric identities checked.')


if __name__=='__main__':
    main()
