"""Preview an instance-level actionable filter without changing dataset files."""
import csv,json,hashlib
from collections import Counter,defaultdict
from pathlib import Path
import cv2,numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'datasets/waste11_public_nocdw_20260904_v1'
OUT=ROOT/'artifacts/instseg_actionable_filter_preview_20260914'
NAMES=['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
SHORT_LIMIT=64.0; EDGE_PX=2.0
def main():
    if OUT.exists(): raise FileExistsError(OUT)
    OUT.mkdir(); rows=[]; images=[]; stats=defaultdict(Counter)
    for split in ('train','val','test'):
        for label in sorted((DATA/'labels'/split).glob('instseg*.txt')):
            image=next((p for ext in ('.jpg','.jpeg','.png') if (p:=DATA/'images'/split/(label.stem+ext)).exists()),None)
            if image is None:raise FileNotFoundError(label)
            with Image.open(image) as im:w,h=im.size
            scale=min(640/w,640/h); kept=ignored=0
            for line_no,line in enumerate(label.read_text().splitlines(),1):
                v=list(map(float,line.split())); pts=(np.asarray(list(zip(v[1::2],v[2::2])),np.float32)*np.asarray([w,h],np.float32)).astype(np.float32)
                short=min(cv2.minAreaRect(pts)[1]); edge=bool((pts[:,0]<=EDGE_PX).any() or (pts[:,1]<=EDGE_PX).any() or (pts[:,0]>=w-EDGE_PX).any() or (pts[:,1]>=h-EDGE_PX).any())
                short640=float(short*scale); ignore=edge and short640<SHORT_LIMIT; cls=NAMES[int(v[0])]
                stats[(split,cls)]['ignored' if ignore else 'kept']+=1
                kept+=not ignore;ignored+=ignore
                if ignore:rows.append({'split':split,'image':image.name,'label':label.name,'line':line_no,'class':cls,'short640':short640,'reason':'edge_and_short640_lt_64'})
            images.append({'split':split,'image':image.name,'original_instances':kept+ignored,'kept_instances':kept,'ignored_instances':ignored,'empty_after_filter':kept==0})
    with (OUT/'ignored_instances.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    with (OUT/'image_plan.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=images[0].keys());w.writeheader();w.writerows(images)
    by={f'{s}/{c}':dict(v) for (s,c),v in stats.items()}; summary={'status':'preview_only_no_dataset_changes',
        'source':str(DATA),'rule':{'source':'instseg only','edge_px_original':EDGE_PX,'short_side_at_640_lt':SHORT_LIMIT,'operator':'AND'},
        'totals':{'original':sum(x['original_instances'] for x in images),'kept':sum(x['kept_instances'] for x in images),'ignored':sum(x['ignored_instances'] for x in images),'images':len(images),'empty_images':sum(x['empty_after_filter'] for x in images)},
        'by_split':{s:{'original':sum(x['original_instances'] for x in images if x['split']==s),'kept':sum(x['kept_instances'] for x in images if x['split']==s),'ignored':sum(x['ignored_instances'] for x in images if x['split']==s),'empty_images':sum(x['empty_after_filter'] for x in images if x['split']==s)} for s in ('train','val','test')},
        'by_split_class':by,'source_manifest_sha256':hashlib.sha256((DATA/'manifest.json').read_bytes()).hexdigest(),
        'warning':'not physical graspability; does not repair wrong class labels or sequence leakage; must not overwrite v1'}
    (OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
