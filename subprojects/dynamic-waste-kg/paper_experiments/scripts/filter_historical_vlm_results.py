"""Build a retained-only historical result view; no inference or source edits."""
from pathlib import Path
import json,hashlib

KG=Path(__file__).resolve().parents[2]
SOURCE=Path(r'E:\博论相关\constructionwaste\multiagent-master\subprojects\dynamic-waste-kg\artifacts\baselines\0817')
OUT=KG/'artifacts/vlm_baselines_retained_20260904'

def main():
    OUT.mkdir(exist_ok=False)
    audit=[]; summaries=[]; common=None
    for name in ['glm45v_zero_shot','qwen_zero_shot','trained_yolo11s_seg','untrained_yolo11s_seg']:
        rows=[]; removed=[]
        dest=OUT/name/'per_image';dest.mkdir(parents=True)
        for path in sorted((SOURCE/name/'per_image').glob('*.json')):
            row=json.loads(path.read_text(encoding='utf-8'))
            image=str(row['image'])
            excluded=path.stem.lower().startswith('cdw') or Path(image).stem.lower().startswith('cdw')
            audit.append({'baseline':name,'image':image,'excluded':excluded,'source':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
            if excluded:
                removed.append(image);continue
            rows.append(row)
            (dest/path.name).write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
        names={r['image'] for r in rows}
        if common is None:common=names
        else:assert common==names,'Baselines do not share retained image set'
        valid=[r for r in rows if not r['label_missing'] and r['num_gt']>0]
        n_gt=sum(r['num_gt'] for r in valid)
        n_pred=sum(r['num_pred'] for r in valid)
        matched=sum(r['num_matched'] for r in valid)
        correct=sum(sum(bool(p['cls_correct']) for p in r['pairs']) for r in valid)
        assert all(len(r['pairs'])==r['num_matched'] for r in valid)
        summary={'baseline':name,'retained_images':len(rows),'labeled_evaluation_images':len(valid),
                 'num_gt':n_gt,'predictions_on_labeled_images':n_pred,'matched':matched,'class_correct_matches':correct,
                 'localization_recall':matched/n_gt if n_gt else 0,'localization_precision':matched/n_pred if n_pred else 0,
                 'class_accuracy_on_matched':correct/matched if matched else 0,'correct_instances_over_gt':correct/n_gt if n_gt else 0,
                 'mean_latency_all_retained_ms':sum(r['elapsed_ms'] for r in rows)/len(rows),
                 'scope':'Reaggregated cached historical matches; original greedy polygon/rectangle matching retained, no rematching or new calls. Precision uses labeled-image predictions only; unlabeled images excluded from metric denominators. Not directly comparable with current B experiment.'}
        summaries.append(summary)
        (dest.parent/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'retained_images.json').write_text(json.dumps(sorted(common),ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'summary.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2),encoding='utf-8')
    # Excluded names occur only in audit, never the active allowlist or per-image views.
    audit_out=KG/'artifacts/vlm_consistency_20260904/source_filter_audit.json'
    audit_out.write_text(json.dumps({'excluded_prefix':'cdw','records':audit,'active_result_root':str(OUT),
        'superseded':'Unfiltered 0817 aggregate and related ablations are historical-only; do not combine their aggregate metrics with retained results.'},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'removed_images':sorted({r['image'] for r in audit if r['excluded']}),'summaries':summaries},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
