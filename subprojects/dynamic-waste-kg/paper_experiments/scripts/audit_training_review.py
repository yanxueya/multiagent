"""Read existing evidence for the consolidated report; no inference or training."""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime
prepare_ultralytics_runtime(ROOT)
from ultralytics import YOLO


def main():
    records = json.loads((ROOT/'artifacts/training_inventory_20260904.json').read_text(encoding='utf-8'))
    main_runs = [r for r in records if any(s in r['run'] for s in ['lab_adaptation','mixed_adaptation','uncertainty_adaptation','multiscale_background','waste11_public_nocdw'])]
    evidence = {}
    keys = [f'metrics/{m}({kind})' for kind in ['B','M'] for m in ['precision','recall','mAP50','mAP50-95']]
    for r in main_runs:
        run=Path(r['run'])
        with (run/'results.csv').open(encoding='utf-8-sig') as f:
            rows=[{k.strip():v.strip() for k,v in row.items()} for row in csv.DictReader(f)]
        ckpt=YOLO(str(run/'weights/best.pt')).ckpt
        metrics=ckpt['train_metrics']
        matches=[int(row['epoch']) for row in rows if all(abs(float(row[k])-float(metrics[k]))<1e-7 for k in keys)]
        assert len(matches)==1, (run,matches)
        item=dict(best_csv_epoch=matches[0], checkpoint_metrics=metrics,
            best_sha256=hashlib.sha256((run/'weights/best.pt').read_bytes()).hexdigest(),
            last_sha256=hashlib.sha256((run/'weights/last.pt').read_bytes()).hexdigest())
        evidence[run.name]=item
        print(run.name, 'best epoch', matches[0], flush=True)
    (ROOT/'artifacts/training_review_checkpoint_audit_20260904.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
