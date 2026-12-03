"""Freeze completed blind review and create phase-2 label audit form."""
import csv,json,hashlib,re
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PACK=ROOT/'artifacts/public_error_review_pack_20260914'
DATA=ROOT/'datasets/waste11_public_nocdw_20260904_v1'

def norm(v):
    x=v.strip().lower()
    return {'y':'yes','n':'no'}.get(x,x)

def main():
    form=list(csv.DictReader((PACK/'review_form.csv').open(encoding='utf-8-sig')))
    if len(form)!=60 or any(not r['localization_valid'].strip() or not r['single_target'].strip() or not r['visually_sufficient'].strip() for r in form):
        raise ValueError('Blind form is not complete')
    original_hash=hashlib.sha256((PACK/'review_form.csv').read_bytes()).hexdigest()
    key={r['review_id']:r for r in json.loads((PACK/'answer_key.json').read_text(encoding='utf8'))}
    rows=[]
    for r in form:
        k=key[r['review_id']]
        rows.append({**r,'localization_valid':norm(r['localization_valid']),'single_target':norm(r['single_target']),
            'visually_sufficient':norm(r['visually_sufficient']),'yolo_class':k['yolo_class'],
            'dataset_label':k['dataset_label'],'confidence':k['confidence'],'mask_iou':k['mask_iou'],
            'label_judgement':'','corrected_material_if_needed':'','phase2_notes':''})
    fields=list(rows[0])
    with (PACK/'review_form_phase2.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader();w.writerows(rows)
    seq=defaultdict(Counter); ranges=defaultdict(lambda:defaultdict(list))
    for split in ('train','val','test'):
        for p in (DATA/'images'/split).glob('instseg*'):
            m=re.match(r'instseg_(.+)_rgb_([0-9]+)',p.name)
            if m: seq[m.group(1)][split]+=1;ranges[m.group(1)][split].append(int(m.group(2)))
    blind={'review_form_sha256':original_hash,'n':len(rows),
        'localization':Counter(r['localization_valid'] for r in rows),
        'single_target':Counter(r['single_target'] for r in rows),
        'visual_sufficiency':Counter(r['visually_sufficient'] for r in rows),
        'visually_sufficient_by_confidence':{b:Counter(r['visually_sufficient'] for r in rows if key[r['review_id']]['confidence_band']==b) for b in ('low','middle','high')},
        'visually_sufficient_by_size':{b:Counter(r['visually_sufficient'] for r in rows if key[r['review_id']]['size_band']==b) for b in ('small','medium','large')},
        'provisional_eligible_before_label_audit':sum(r['localization_valid']=='yes' and r['single_target']=='yes' and r['visually_sufficient']=='yes' for r in rows)}
    result={'blind_review':blind,'instseg_sequence_split_audit':{
        'sequences':{q:dict(v) for q,v in seq.items()},'sequence_count':len(seq),
        'cross_split_sequence_count':sum(len(v)>1 for v in seq.values()),
        'frame_ranges':{q:{s:[min(v),max(v),len(v)] for s,v in d.items()} for q,d in ranges.items()},
        'interpretation':'sequence prefix and interleaved frame ranges show sequence-level split leakage; exact object identity is plausible but not proven without source metadata'}}
    (PACK/'phase1_summary_and_sequence_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=dict),encoding='utf8')
    print(json.dumps(blind,ensure_ascii=False,indent=2,default=dict))
if __name__=='__main__':main()
