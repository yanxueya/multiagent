"""Unblind the completed 100-case audit and form conservative repeat groups."""
from __future__ import annotations

import csv, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'artifacts/medium_confidence_human_audit100_20260915'
ZH={'混凝土':'concrete','砖':'brick','砖块':'brick','瓷砖':'tile','木材':'wood','木板':'wood','石膏板':'gypsum_board','泡沫':'foam','金属':'metal','软塑料':'soft_plastic','硬塑料':'hard_plastic','纸板':'paperboard','玻璃':'glass','未知':'unknown','不确定':'unknown'}

def parse_image(name):
    match=re.match(r'instseg_(mix\d+)_rgb_(\d+)',name)
    return ('instseg',match.group(1),int(match.group(2))) if match else (name.split('_',1)[0],'',-1)

def box_iou(a,b):
    x1=max(a[0],b[0]); y1=max(a[1],b[1]); x2=min(a[2],b[2]); y2=min(a[3],b[3]); inter=max(0,x2-x1)*max(0,y2-y1)
    aa=max(0,a[2]-a[0])*max(0,a[3]-a[1]); bb=max(0,b[2]-b[0])*max(0,b[3]-b[1]); union=aa+bb-inter
    return inter/union if union else 0.0

def main():
    form={r['review_id']:r for r in csv.DictReader((BASE/'review_form.csv').open(encoding='utf-8-sig'))}
    key=json.loads((BASE/'answer_key.json').read_text(encoding='utf-8')); rows=[]
    for item in key:
        human=form[item['review_id']]; human_class=ZH.get(human['human_class'].strip(),human['human_class'].strip())
        src,sequence,frame=parse_image(item['image'])
        with Image.open(item['source_path']) as image: width,height=image.size
        box=item['bbox_xyxy']; normalized=[box[0]/width,box[1]/height,box[2]/width,box[3]/height]
        valid=human['localization_valid'].strip().upper()=='Y' and human['single_target'].strip().upper()=='Y' and human['visually_sufficient'].strip().upper()=='Y' and human_class in set(ZH.values())-{'unknown'}
        rows.append({**item,'source':src,'sequence':sequence,'frame':frame,'normalized_bbox':normalized,'human_class':human_class,'localization_valid':human['localization_valid'],'single_target':human['single_target'],'visually_sufficient':human['visually_sufficient'],'review_status':human['review_status'],'notes':human['notes'],'classification_eligible':valid,'yolo_correct':valid and item['yolo_class']==human_class})
    parent=list(range(len(rows)))
    def find(x):
        while parent[x]!=x: parent[x]=parent[parent[x]]; x=parent[x]
        return x
    def union(a,b):
        a=find(a); b=find(b)
        if a!=b: parent[b]=a
    for i,a in enumerate(rows):
        if a['source']!='instseg' or not a['classification_eligible']: continue
        for j in range(i):
            b=rows[j]
            if b['source']=='instseg' and b['classification_eligible'] and a['sequence']==b['sequence'] and a['human_class']==b['human_class'] and abs(a['frame']-b['frame'])<=12 and box_iou(a['normalized_bbox'],b['normalized_bbox'])>=.60:
                union(i,j)
    groups=defaultdict(list)
    for i,row in enumerate(rows): groups[find(i)].append(i)
    ordered=sorted(groups.values(),key=lambda ids:min(rows[i]['review_id'] for i in ids)); group_records=[]
    for number,ids in enumerate(ordered,1):
        gid=f'G{number:03d}'; representative=max(ids,key=lambda i:(rows[i]['short_side_at_640'],rows[i]['confidence'],-rows[i]['frame']))
        for i in ids: rows[i]['repeat_group']=gid; rows[i]['group_representative']=i==representative
        group_records.append({'group':gid,'members':[rows[i]['review_id'] for i in ids],'source':rows[representative]['source'],'sequence':rows[representative]['sequence'],'human_class':rows[representative]['human_class'],'representative':rows[representative]['review_id'],'size':len(ids)})
    eligible=[r for r in rows if r['classification_eligible']]; representatives=[r for r in eligible if r['group_representative']]
    summary={'status':'unblinded human audit with conservative observation grouping','human_rows':len(rows),'review_status_blank':sum(not r['review_status'].strip() for r in rows),'source_observations':dict(Counter(r['source'] for r in rows)),'sequences':dict(Counter(r['sequence'] for r in rows if r['sequence'])),'quality':{'localization_valid':sum(r['localization_valid'].strip().upper()=='Y' for r in rows),'single_target':sum(r['single_target'].strip().upper()=='Y' for r in rows),'visually_sufficient':sum(r['visually_sufficient'].strip().upper()=='Y' for r in rows),'classification_eligible':len(eligible)},'observation_level':{'n':len(eligible),'yolo_correct':sum(r['yolo_correct'] for r in eligible),'accuracy':sum(r['yolo_correct'] for r in eligible)/len(eligible) if eligible else None},'repeat_proxy':{'definition':'same instseg mix, same human class, frame gap <=12, normalized bbox IoU >=0.60; connected components; proxy is not an object track ID','groups':len(group_records),'multi_observation_groups':sum(len(g['members'])>1 for g in group_records),'observations_in_multi_groups':sum(len(g['members']) for g in group_records if len(g['members'])>1)},'representative_level':{'n':len(representatives),'yolo_correct':sum(r['yolo_correct'] for r in representatives),'accuracy':sum(r['yolo_correct'] for r in representatives)/len(representatives) if representatives else None}}
    (BASE/'unblinded_with_repeat_groups.json').write_text(json.dumps({'summary':summary,'groups':group_records,'items':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    fields=['review_id','source','sequence','frame','repeat_group','group_representative','localization_valid','single_target','visually_sufficient','human_class','yolo_class','confidence','classification_eligible','yolo_correct','notes']
    with (BASE/'unblinded_with_repeat_groups.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields); writer.writeheader(); writer.writerows({k:r.get(k,'') for k in fields} for r in rows)
    repeat_fields=['review_id','sequence','frame','human_class','suggested_repeat_group','same_object_group','notes']
    with (BASE/'instseg_repeat_group_review.csv').open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.DictWriter(handle,fieldnames=repeat_fields); writer.writeheader()
        for r in sorted((x for x in rows if x['source']=='instseg'),key=lambda x:(x['sequence'],x['frame'],x['review_id'])):
            writer.writerow({'review_id':r['review_id'],'sequence':r['sequence'],'frame':r['frame'],'human_class':r['human_class'],'suggested_repeat_group':r['repeat_group'],'same_object_group':'','notes':''})
    print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
