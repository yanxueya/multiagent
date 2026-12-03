"""Quantify candidate edge/small filters on instseg labels; read-only dataset audit."""
import json
from collections import Counter,defaultdict
from pathlib import Path
import cv2,numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'datasets/waste11_public_nocdw_20260904_v1'
OUT=ROOT/'artifacts/instseg_actionability_audit_20260914'
NAMES=['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
def main():
    stats=defaultdict(Counter); examples=[]
    for split in ('train','val','test'):
        for label in (DATA/'labels'/split).glob('instseg*.txt'):
            image=next((p for ext in ('.jpg','.jpeg','.png') if (p:=DATA/'images'/split/(label.stem+ext)).exists()),None)
            if image is None: raise FileNotFoundError(label)
            with Image.open(image) as im:w,h=im.size
            scale=min(640/w,640/h); image_flag=False
            for line_no,line in enumerate(label.read_text().splitlines(),1):
                v=list(map(float,line.split())); pts=(np.asarray(list(zip(v[1::2],v[2::2])),np.float32)*np.asarray([w,h],np.float32)).astype(np.float32)
                if len(pts)<3:continue
                cls=NAMES[int(v[0])]; short,long=sorted(cv2.minAreaRect(pts)[1]); area=abs(cv2.contourArea(pts))
                edge=bool((pts[:,0]<=2).any() or (pts[:,1]<=2).any() or (pts[:,0]>=w-2).any() or (pts[:,1]>=h-2).any())
                short640=short*scale; area640=area*scale*scale
                s=stats[(split,cls)];s['total']+=1;s['edge']+=edge
                for t in (16,32,64):s[f'edge_short{t}']+=edge and short640<t;s[f'short{t}']+=short640<t
                s['edge_area1024']+=edge and area640<1024;s['area1024']+=area640<1024
                if edge and short640<32:
                    image_flag=True
                    if len(examples)<100:examples.append({'split':split,'image':str(image),'label_line':line_no,'class':cls,'short640':short640,'area640':area640})
            stats[(split,'__images__')]['total']+=1;stats[(split,'__images__')]['with_edge_short32']+=image_flag
    overall=Counter()
    for (sp,c),v in stats.items():
        if c!='__images__':overall.update(v)
    result={'definition':'edge: any polygon point within 2 original pixels of image boundary; scale=min(640/w,640/h); descriptive only',
        'overall':dict(overall),'by_split_class':{f'{sp}/{c}':dict(v) for (sp,c),v in stats.items()},'examples_first100':examples,
        'warning':'pixel criteria do not prove physical graspability; filtering must be frozen before training/evaluation and reported in all-object plus actionable views'}
    OUT.mkdir(exist_ok=True);(OUT/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result['overall'],indent=2));print({k:v for k,v in result['by_split_class'].items() if k.endswith('/__images__')})
if __name__=='__main__':main()
