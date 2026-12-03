"""Inventory existing CSV/args without loading or training models."""
import csv
import json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]
records = []
for root in [ROOT/'outputs/yolo_runs', ROOT.parents[1]/'runs']:
    for path in sorted(root.rglob('results.csv')):
        with path.open(encoding='utf-8-sig') as stream:
            rows = [{k.strip(): v.strip() for k,v in row.items()} for row in csv.DictReader(stream)]
        args_path = path.parent/'args.yaml'
        args = yaml.safe_load(args_path.read_text(encoding='utf-8')) if args_path.exists() else {}
        best = max(rows, key=lambda row: float(row.get('metrics/mAP50-95(M)', 0))) if rows else {}
        records.append(dict(run=str(path.parent), csv_rows=len(rows), config=args,
            last=rows[-1] if rows else {}, peak_mask_validation=best,
            best_exists=(path.parent/'weights/best.pt').exists(), last_exists=(path.parent/'weights/last.pt').exists()))
out = ROOT/'artifacts/training_inventory_20260904.json'
out.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
for r in records:
    a=r['config']; p=r['peak_mask_validation']
    print(json.dumps(dict(run=r['run'], epochs=r['csv_rows'], planned=a.get('epochs'), model=a.get('model'),
        batch=a.get('batch'), optimizer=a.get('optimizer'), lr0=a.get('lr0'), patience=a.get('patience'),
        last_epoch=r['last'].get('epoch'), seconds=r['last'].get('time'),
        peak_epoch=p.get('epoch'), peak_mask=p.get('metrics/mAP50-95(M)'), best=r['best_exists']), ensure_ascii=False))
