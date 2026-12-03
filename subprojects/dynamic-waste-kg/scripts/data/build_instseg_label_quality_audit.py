"""Model-independent instseg label audit: 3 retained instances per sequence."""
import csv,hashlib,json,math,re
from collections import defaultdict
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'datasets/waste11_public_nocdw_20260904_v1';FILTER=ROOT/'artifacts/instseg_actionable_filter_preview_20260914'
OUT=ROOT/'artifacts/instseg_label_quality_audit45_20260914';SEED='instseg-label-quality-sequence-balanced-v1'
NAMES=['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
def main():
    if OUT.exists():raise FileExistsError(OUT)
    ignored=defaultdict(set)
    for r in csv.DictReader((FILTER/'ignored_instances.csv').open(encoding='utf-8-sig')):ignored[(r['split'],r['label'])].add(int(r['line']))
    pool=defaultdict(list)
    for split in ('train','val','test'):
        for label in (DATA/'labels'/split).glob('instseg*.txt'):
            m=re.match(r'instseg_(mix[0-9]+)_rgb_([0-9]+)',label.name)
            if not m:continue
            image=next(p for ext in ('.jpg','.jpeg','.png') if (p:=DATA/'images'/split/(label.stem+ext)).exists())
            for n,line in enumerate(label.read_text().splitlines(),1):
                if n in ignored[(split,label.name)]:continue
                v=list(map(float,line.split())); key=hashlib.sha256(f'{SEED}|{m.group(1)}|{m.group(2)}|{n}'.encode()).hexdigest()
                pool[m.group(1)].append({'rank':key,'sequence':m.group(1),'frame':int(m.group(2)),'old_split':split,'image':str(image),'label':str(label),'line':n,'class':NAMES[int(v[0])],'poly':list(zip(v[1::2],v[2::2]))})
    chosen=[]
    for sequence,items in sorted(pool.items()):
        used=set()
        for item in sorted(items,key=lambda x:x['rank']):
            if item['image'] in used:continue
            chosen.append(item);used.add(item['image'])
            if len(used)==3:break
    assert len(chosen)==45 and len(set(x['image'] for x in chosen))==45
    OUT.mkdir();(OUT/'pairs').mkdir();(OUT/'sheets').mkdir();public=[]
    for i,item in enumerate(chosen,1):
        rid=f'L{i:03d}'
        with Image.open(item['image']) as im:image=im.convert('RGB')
        w,h=image.size;pts=[(x*w,y*h) for x,y in item['poly']];width=max(2,round(max(w,h)/350))
        full=image.copy();ImageDraw.Draw(full).line(pts+[pts[0]],fill=(255,0,255),width=width)
        xs=[p[0] for p in pts];ys=[p[1] for p in pts];x1,x2=min(xs),max(xs);y1,y2=min(ys),max(ys);bw=x2-x1;bh=y2-y1
        box=(max(0,math.floor(x1-.3*bw)),max(0,math.floor(y1-.3*bh)),min(w,math.ceil(x2+.3*bw)),min(h,math.ceil(y2+.3*bh)))
        crop=image.crop(box);cp=[(x-box[0],y-box[1]) for x,y in pts];ImageDraw.Draw(crop).line(cp+[cp[0]],fill=(255,0,255),width=max(1,width))
        full.thumbnail((800,800));crop.thumbnail((800,800));full.save(OUT/'pairs'/(rid+'_full.jpg'),quality=92);crop.save(OUT/'pairs'/(rid+'_crop.jpg'),quality=92)
        public.append({'review_id':rid,'sequence':item['sequence'],'dataset_label':item['class'],'full_image':f'pairs/{rid}_full.jpg','crop_image':f'pairs/{rid}_crop.jpg'})
    for start in range(0,45,3):
        subset=public[start:start+3];sheet=Image.new('RGB',(1400,subset.__len__()*440),'white');d=ImageDraw.Draw(sheet)
        for k,item in enumerate(subset):
            y=k*440;d.text((10,y+5),f"{item['review_id']}   dataset label: {item['dataset_label']}",fill='black')
            for col,suffix in enumerate(('full','crop')):
                with Image.open(OUT/'pairs'/(item['review_id']+'_'+suffix+'.jpg')) as im:
                    p=im.copy();p.thumbnail((675,395));sheet.paste(p,(10+690*col+(675-p.width)//2,y+35+(395-p.height)//2))
        sheet.save(OUT/'sheets'/(f'sheet_{start//3+1:02d}.jpg'),quality=90)
    fields=['review_id','sequence','dataset_label','label_correct','corrected_class','target_single_and_clear','reason','notes']
    with (OUT/'review_form.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in public:w.writerow({k:r.get(k,'') for k in fields})
    private=[{**x,'review_id':r['review_id']} for x,r in zip(chosen,public)]
    (OUT/'source_key.json').write_text(json.dumps(private,ensure_ascii=False,indent=2),encoding='utf8')
    manifest={'status':'model-independent sequence-balanced label audit','seed':SEED,'selected':45,'per_sequence':3,'unique_images':45,
        'population':'instseg instances retained after provisional edge AND short640<64 filter','sampling':'equal sequence weighting; deterministic hash; one instance per image; not class-balanced or instance-prevalence weighted',
        'purpose':'screen label quality before deciding weak-label use or manual cleaning; not model accuracy evaluation'}
    (OUT/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(manifest,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
