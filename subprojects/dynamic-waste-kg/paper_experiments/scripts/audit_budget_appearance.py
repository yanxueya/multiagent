"""Check completed diagnostic identities, matching math and count conservation."""
import itertools
import platform
from importlib.metadata import version
from collections import Counter
import numpy as np
from diagnose_budget_appearance import OUT, ROOT, read, sha, pair, save


def main():
    # Small exhaustive oracle tests the lexicographic assignment objective.
    rng=np.random.default_rng(0)
    for _ in range(100):
        mat=rng.uniform(0,1,(3,3))
        expected=(-1,-1.)
        for assignment in itertools.product([-1,0,1,2],repeat=3):
            selected=[p for p in assignment if p>=0]
            if len(set(selected))!=len(selected):continue
            if any(p>=0 and mat[g,p]<.5 for g,p in enumerate(assignment)):continue
            score=(len(selected),sum(mat[g,p] for g,p in enumerate(assignment) if p>=0))
            expected=max(expected,score)
        pairs=pair(mat,.5)
        assert len(pairs)==expected[0] and abs(sum(mat[g,p] for g,p in pairs)-expected[1])<1e-9
    p=read(OUT/'protocol.json')
    label_rows={}; duplicate_rows=[]
    train_paths=[x for x in (ROOT/'datasets/waste11_mixed_ft_20260904_v1/train.txt').read_text().splitlines() if x.strip()]
    from pathlib import Path
    train_hashes={sha(Path(x)) for x in set(train_paths)}
    for r in p['inventory']:
        image=Path(r['image']);label=Path(r['label'])
        assert sha(image)==r['image_sha256'] and sha(label)==r['label_sha256']
        assert r['image_sha256'] not in train_hashes
        lines=[s for s in label.read_text().splitlines() if s.strip()]
        label_rows[image.name]=len(lines)
        if len(set(lines))!=len(lines):duplicate_rows.append(image.name)
    traces=read(OUT/'appearance_predictions.json')
    assert len(traces)==p['inference_count']==1296
    keys=[(r['model'],r['domain'],r['file'],r['condition']) for r in traces]
    assert len(set(keys))==1296
    input_hashes={}
    gt_classes={}
    cap_count=0
    for r in traces:
        ng=len(r['gt_classes']);npred=len(r['confidence'])
        assert ng==label_rows[r['file']]
        assert len(r['pred_classes'])==npred
        assert npred<=300
        cap_count+=int(npred==300)
        for k in ['box_iou','mask_iou']:
            a=np.asarray(r[k],dtype=float).reshape(ng,npred)
            assert np.isfinite(a).all() and (a>=0).all() and (a<=1+1e-6).all()
        key=(r['domain'],r['file'],r['condition'])
        if key in input_hashes:assert r['decoded_input_sha256']==input_hashes[key]
        input_hashes[key]=r['decoded_input_sha256']
        key=(r['domain'],r['file'])
        if key in gt_classes:assert gt_classes[key]==r['gt_classes']
        gt_classes[key]=r['gt_classes']
    for model,record in p['weights'].items():assert sha(Path(record['path']))==record['sha256']
    for s in read(OUT/'appearance_summary.json'):
        t=s['totals']
        assert t['box50']==t['box_correct']+t['box_wrong']
        assert t['candidates']==t['box50']+t['box_extra']
        assert t['mask75']<=t['mask50']<=t['gt']
    save(OUT/'audit.json',dict(status='passed',assignment_exhaustive_cases=100,inference_records=len(traces),
        python=platform.python_version(),versions={k:version(k) for k in ['ultralytics','torch','numpy','scipy','opencv-python']},
        paired_input_hashes_equal=True,source_hashes_unchanged=True,weights_unchanged=True,
        no_exact_train_val_image_overlap=True,exact_duplicate_label_files=duplicate_rows,
        predictions_at_max_det=cap_count,domain_instances={domain:sum(len(gc) for (d,f),gc in gt_classes.items() if d==domain) for domain in ['public','lab']},
        limitation='Exact file/image equality does not establish session/object independence; raw label rows retained.'))
    print(read(OUT/'audit.json'))


if __name__=='__main__':main()
