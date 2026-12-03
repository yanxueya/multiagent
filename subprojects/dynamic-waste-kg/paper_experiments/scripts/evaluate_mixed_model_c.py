"""Freeze completed C, choose best/last using validation only, then evaluate tests."""
from pathlib import Path
import sys,json,shutil,hashlib,csv
KG=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(KG))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(KG)
from ultralytics import YOLO
from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.yolo.evaluation import build_segmentation_evaluation_summary,write_evaluation_artifacts

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    out=KG/'artifacts/model_c_mixed_evaluation_20260904';out.mkdir(exist_ok=False)
    run=KG/'outputs/yolo_runs/mixed_adaptation/model_c_mixed_v1_seed0'
    frozen=out/'frozen';frozen.mkdir()
    for name in ['best.pt','last.pt']:shutil.copy2(run/'weights'/name,frozen/name)
    for name in ['args.yaml','results.csv']:shutil.copy2(run/name,frozen/name)
    rows=list(csv.DictReader((frozen/'results.csv').open()))
    results={}
    sources={'public':KG/'datasets/waste11_public_nocdw_20260904_v1/data.yaml',
             'lab':KG/'datasets/waste11_lab_20260904/data.yaml',
             'background':KG/'datasets/waste11_lab_background_test_20260904/data.yaml',
             'historical18':KG/'artifacts/current_yolo_vlm_images_20260904/data.yaml'}
    sizes={'public_val':822,'lab_val':36,'public_test':831,'lab_test':36,'background_test':19,'historical18_test':18}
    def evaluate(checkpoint,domain,split):
        key=f'{checkpoint}_{domain}_{split}';dest=out/key
        print('START '+key,flush=True)
        m=YOLO(str(frozen/(checkpoint+'.pt'))).val(data=str(sources[domain]),split=split,imgsz=640,batch=4,
            device=0,workers=2,plots=True,project=str(dest),name='ultralytics',exist_ok=True)
        s=build_segmentation_evaluation_summary(class_names=KNOWN_VISUAL_CLASSES,box_metric=m.box,mask_metric=m.seg,
            class_instance_counts=m.nt_per_class,speed_ms=m.speed,split=split,image_count=sizes[f'{domain}_{split}'])
        write_evaluation_artifacts(s,dest,metadata={'weights_sha256':sha(frozen/(checkpoint+'.pt')),'data_yaml':str(sources[domain]),'imgsz':640,'batch':4})
        results[key]=s['overall'];(out/'progress.json').write_text(json.dumps(results,indent=2))
        print('DONE '+key+' '+json.dumps(s['overall']),flush=True)
    for checkpoint in ['best','last']:
        for domain in ['public','lab']:evaluate(checkpoint,domain,'val')
    scores={c:sum(results[f'{c}_{d}_val']['mask']['map50_95'] for d in ['public','lab'])/2 for c in ['best','last']}
    selected=max(scores,key=scores.get)
    selection={'rule':'Equal mean public/lab full validation mask mAP50-95 among best and last; best wins exact tie. Written before test evaluation.',
               'scores':scores,'selected':selected,'sha256':sha(frozen/(selected+'.pt')),'epochs_recorded':len(rows),'csv_training_seconds':float(rows[-1]['time'])}
    (out/'selection.json').write_text(json.dumps(selection,indent=2));print('SELECTED '+json.dumps(selection),flush=True)
    for domain in ['public','lab','background','historical18']:evaluate(selected,domain,'test')
    print('ALL EVALUATIONS COMPLETE',flush=True)

if __name__=='__main__':main()
