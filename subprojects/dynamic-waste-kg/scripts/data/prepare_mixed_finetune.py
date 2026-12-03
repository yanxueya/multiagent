"""Prepare reference-only mixed training lists. Never starts training."""
from pathlib import Path
import sys,json,random,hashlib
from collections import Counter
import yaml
KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def label(p):return p.parents[2]/'labels'/p.parent.name/(p.stem+'.txt')
def classes(p):return {int(x.split()[0]) for x in label(p).read_text().splitlines() if x.strip()}
def select(pool,n,rng):
    shuffled=list(pool);rng.shuffle(shuffled);chosen=[];covered=set()
    for cls in range(11):
        if cls in covered:continue
        item=next(p for p in shuffled if cls in classes(p))
        if item not in chosen:chosen.append(item);covered.update(classes(item))
    chosen.extend(p for p in shuffled if p not in chosen)
    return chosen[:n]

def main():
    public=KG/'datasets/waste11_public_nocdw_20260904_v1'
    lab=KG/'datasets/waste11_lab_20260904'
    out=KG/'datasets/waste11_mixed_ft_20260904_v1'
    if out.exists():raise ValueError('Dataset configuration already exists; do not overwrite')
    rng=random.Random(0)
    pubtrain=select(sorted((public/'images/train').glob('*.jpg')),501,rng)
    pubval=select(sorted((public/'images/val').glob('*.jpg')),36,rng)
    labtrain=sorted(p for p in (lab/'images/train').iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'})
    labval=sorted(p for p in (lab/'images/val').iterdir() if p.suffix.lower() in {'.jpg','.jpeg','.png'})
    assert len(labtrain)==167 and len(labval)==36
    train=pubtrain+labtrain*3;val=pubval+labval
    heldout=[p for root in [public,lab] for split in ['val','test'] for p in (root/'images'/split).iterdir() if p.is_file()]
    heldout_hashes={digest(p) for p in heldout}
    assert not any(digest(p) in heldout_hashes for p in set(train)), 'Train/heldout exact image overlap'
    assert set().union(*(classes(p) for p in pubtrain))==set(range(11))
    assert not any(p.stem.lower().startswith('cdw') for p in train+val)
    out.mkdir()
    for name,items in [('train',train),('val',val)]:
        (out/(name+'.txt')).write_text('\n'.join(p.as_posix() for p in items)+'\n',encoding='utf-8')
    cfg={'path':out.as_posix(),'train':(out/'train.txt').as_posix(),'val':(out/'val.txt').as_posix(),
         'names':dict(enumerate(KNOWN_VISUAL_CLASSES))}
    (out/'data.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False),encoding='utf-8')
    records=[]
    for group,items in [('public_train',pubtrain),('lab_train',labtrain),('public_val',pubval),('lab_val',labval)]:
        for p in items:records.append({'group':group,'image':str(p),'label':str(label(p)),
             'image_sha256':digest(p),'label_sha256':digest(label(p)),'classes':sorted(classes(p)),
             'repetitions':3 if group=='lab_train' else 1})
    weights=KG/'artifacts/training_records/completed_baseline_20260904/weights/best.pt'
    manifest={'seed':0,'status':'prepared_not_trained','weights':str(weights),'weights_sha256':digest(weights),
              'unique_train_images':668,'train_entries':1002,'public_train_images':501,'lab_train_images':167,
              'validation_images':72,'public_val_images':36,'lab_val_images':36,'records':records,
              'selection':'Seeded shuffle with explicit public class coverage; selected only from original train/val respectively; no metric-based selection.',
              'limits':'Image sampling balanced, not class/instance balanced. Pooled validation is not mean domain mAP. Exact hashes checked; scene independence inherited, not newly verified.'}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k!='records'},indent=2))

if __name__=='__main__':main()
