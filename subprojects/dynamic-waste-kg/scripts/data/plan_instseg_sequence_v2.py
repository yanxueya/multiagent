"""Plan sequence-disjoint instseg v2 and sparse manual-cleaning keyframes."""
import csv,itertools,json,re
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'datasets/waste11_public_nocdw_20260904_v1'
FILTER=ROOT/'artifacts/instseg_actionable_filter_preview_20260914'
OUT=ROOT/'artifacts/instseg_sequence_v2_plan_20260914'
CLASSES=['concrete','wood','hard_plastic','paperboard','metal','soft_plastic']
TARGET={'train':.70,'val':.15,'test':.15}
def seq(name):
    m=re.match(r'instseg_(mix[0-9]+)_rgb_([0-9]+)',name);return (m.group(1),int(m.group(2))) if m else None
def main():
    if OUT.exists():raise FileExistsError(OUT)
    OUT.mkdir()
    image_plan=list(csv.DictReader((FILTER/'image_plan.csv').open(encoding='utf-8-sig')))
    ignored=defaultdict(set)
    for r in csv.DictReader((FILTER/'ignored_instances.csv').open(encoding='utf-8-sig')):ignored[(r['split'],r['label'])].add(int(r['line']))
    records=[]; aggregate=defaultdict(Counter)
    for row in image_plan:
        parsed=seq(row['image']);
        if not parsed:continue
        sequence,frame=parsed; label=DATA/'labels'/row['split']/(Path(row['image']).stem+'.txt'); counts=Counter()
        for n,line in enumerate(label.read_text().splitlines(),1):
            if n not in ignored[(row['split'],label.name)]:counts[int(line.split()[0])]+=1
        rec={**row,'sequence':sequence,'frame':frame,'class_counts':dict(counts)};records.append(rec)
        aggregate[sequence]['images']+=1;aggregate[sequence]['kept']+=int(row['kept_instances']);aggregate[sequence]['ignored']+=int(row['ignored_instances'])
        for c,n in counts.items():aggregate[sequence][f'class_{c}']+=n
    sequences=sorted(aggregate); totals=Counter()
    for v in aggregate.values():totals.update(v)
    best=None
    # 2-3 whole sequences for val/test; remaining sequences train.
    for nv in (2,3):
      for nt in (2,3):
       for val in itertools.combinations(sequences,nv):
        rem=[s for s in sequences if s not in val]
        for test in itertools.combinations(rem,nt):
            assignment={'val':set(val),'test':set(test),'train':set(rem)-set(test)};score=0
            for split,ss in assignment.items():
                img=sum(aggregate[s]['images'] for s in ss);score+=6*((img/totals['images'])-TARGET[split])**2
                for c in range(11):
                    total=totals[f'class_{c}']
                    if total:score+=(((sum(aggregate[s][f'class_{c}'] for s in ss)/total)-TARGET[split])**2)
            score+=.01*(abs(len(assignment['val'])-2)+abs(len(assignment['test'])-2))
            if best is None or score<best[0]:best=(score,assignment)
    assignment=best[1]; lookup={s:split for split,ss in assignment.items() for s in ss}
    # Six temporally dispersed keyframes per sequence, favor 15-40 kept and low ignored ratio inside each temporal bin.
    keyframes=[]
    for sequence in sequences:
        rs=sorted((r for r in records if r['sequence']==sequence),key=lambda r:r['frame']); n=len(rs)
        for b in range(6):
            chunk=rs[b*n//6:(b+1)*n//6]; center=(chunk[0]['frame']+chunk[-1]['frame'])/2
            def cost(r):
                kept=int(r['kept_instances']);ignored_n=int(r['ignored_instances']); workload=max(0,15-kept)+max(0,kept-40)
                return (workload,ignored_n/max(kept+ignored_n,1),abs(r['frame']-center),r['image'])
            r=min(chunk,key=cost);keyframes.append({**r,'new_split':lookup[sequence],'selection_bin':b+1})
    pilot_keyframes=[]
    for sequence in sequences:
        rs=sorted((r for r in records if r['sequence']==sequence),key=lambda r:r['frame']); n=len(rs)
        for b in range(2):
            chunk=rs[b*n//2:(b+1)*n//2]; center=(chunk[0]['frame']+chunk[-1]['frame'])/2
            def cost(r):
                kept=int(r['kept_instances']);ignored_n=int(r['ignored_instances']);workload=max(0,15-kept)+max(0,40-kept)+max(0,kept-40)
                return (workload,ignored_n/max(kept+ignored_n,1),abs(r['frame']-center),r['image'])
            r=min(chunk,key=cost);pilot_keyframes.append({**r,'new_split':lookup[sequence],'selection_bin':b+1})
    summary={'status':'preview_only_no_files_moved_or_labels_changed','objective':'sequence-disjoint internal instseg split; not cross-source generalization',
        'filter_rule':'use preview edge AND short640<64 ignore list','score':best[0],'assignment':{k:sorted(v) for k,v in assignment.items()},
        'split_stats':{},'keyframes':{'per_sequence':6,'total':len(keyframes),'by_split':dict(Counter(r['new_split'] for r in keyframes)),
            'retained_instances':sum(int(r['kept_instances']) for r in keyframes),'ignored_instances':sum(int(r['ignored_instances']) for r in keyframes)},
        'pilot_keyframes':{'per_sequence':2,'total':len(pilot_keyframes),'by_split':dict(Counter(r['new_split'] for r in pilot_keyframes)),
            'retained_instances':sum(int(r['kept_instances']) for r in pilot_keyframes),'ignored_instances':sum(int(r['ignored_instances']) for r in pilot_keyframes)},
        'limitations':['class balancing uses noisy original labels','15 sequences only','same source/background family remains','keyframes require human class/mask audit before clean evaluation']}
    for split,ss in assignment.items():
        summary['split_stats'][split]={'sequences':len(ss),'images':sum(aggregate[s]['images'] for s in ss),'kept_instances':sum(aggregate[s]['kept'] for s in ss),
            'ignored_instances':sum(aggregate[s]['ignored'] for s in ss),'class_instances':{str(c):sum(aggregate[s][f'class_{c}'] for s in ss) for c in range(11)}}
    with (OUT/'all_frames_plan.csv').open('w',newline='',encoding='utf-8-sig') as f:
        fields=['new_split','sequence','frame','old_split','image','original_instances','kept_instances','ignored_instances']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in sorted(records,key=lambda x:(lookup[x['sequence']],x['sequence'],x['frame'])):w.writerow({'new_split':lookup[r['sequence']],'sequence':r['sequence'],'frame':r['frame'],'old_split':r['split'],'image':r['image'],'original_instances':r['original_instances'],'kept_instances':r['kept_instances'],'ignored_instances':r['ignored_instances']})
    with (OUT/'keyframes_for_manual_cleaning.csv').open('w',newline='',encoding='utf-8-sig') as f:
        fields=['new_split','sequence','selection_bin','frame','old_split','image','kept_instances','ignored_instances','human_status','notes']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in sorted(keyframes,key=lambda x:(x['new_split'],x['sequence'],x['frame'])):
            row={k:r.get(k,'') for k in fields};row['old_split']=r['split'];w.writerow(row)
    with (OUT/'pilot30_keyframes.csv').open('w',newline='',encoding='utf-8-sig') as f:
        fields=['new_split','sequence','selection_bin','frame','old_split','image','kept_instances','ignored_instances','human_status','minutes_spent','class_errors','mask_errors','notes']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in sorted(pilot_keyframes,key=lambda x:(x['new_split'],x['sequence'],x['frame'])):
            row={k:r.get(k,'') for k in fields};row['old_split']=r['split'];w.writerow(row)
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
