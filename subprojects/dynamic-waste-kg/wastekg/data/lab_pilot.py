"""Create a reproducible laboratory pilot split; filename groups are not sessions."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import random
import re
import shutil

from wastekg.core.taxonomy import KNOWN_VISUAL_CLASSES
from wastekg.data.grouping import _write_data_yaml


def build_lab_pilot(audit: dict, output: Path, seed: int = 0) -> dict:
    output = output.resolve()
    if output.exists():
        raise ValueError(f'Refusing to overwrite {output}')
    records = audit['records']
    if any(r['issues'] for r in records) or audit['exact_duplicate_groups']:
        raise ValueError('Resolve annotation issues and exact duplicates first')
    groups = defaultdict(list)
    for r in records:
        match = re.fullmatch(r'd0*(\d+)', r['group'])
        group = f'd{int(match[1])}' if match else r['group']
        groups[group].append(r)
    # Leading-zero variants are conservatively grouped, not asserted to be the same object.
    keys = sorted(groups)
    if len(keys) < 10:
        raise ValueError('Insufficient filename groups for this pilot')
    required = {c for r in records for c in r['instance_counts']}
    n_eval = max(2, round(len(keys) * .15))
    rng = random.Random(seed)
    best = None
    for _ in range(2000):
        order = keys.copy(); rng.shuffle(order)
        split_groups = {'val': order[:n_eval], 'test': order[n_eval:2*n_eval], 'train': order[2*n_eval:]}
        sizes = {}; valid = True
        for split, selected in split_groups.items():
            rr = [r for g in selected for r in groups[g]]
            sizes[split] = len(rr)
            if {c for r in rr for c in r['instance_counts']} != required:
                valid = False; break
        if not valid:
            continue
        score = sum(abs(sizes[s]/len(records)-ratio) for s, ratio in [('train',.7),('val',.15),('test',.15)])
        if best is None or score < best[0]:
            best = (score, split_groups)
    if best is None:
        raise ValueError('No group split supports all observed classes')
    mapping = {i: KNOWN_VISUAL_CLASSES.index(c) for i,c in enumerate(audit['class_names'])}
    result_records = []; stats = {}; source_assignment = {}
    for split, selected in best[1].items():
        (output/'images'/split).mkdir(parents=True)
        (output/'labels'/split).mkdir(parents=True)
        counts = Counter()
        for group in selected:
            for r in groups[group]:
                source = Path(r['image']); label = Path(r['label'])
                if hashlib.sha256(source.read_bytes()).hexdigest() != r['image_sha256'] or hashlib.sha256(label.read_bytes()).hexdigest() != r['label_sha256']:
                    raise ValueError('Source changed after inspection')
                name = r['split']+'__'+source.name
                dest = output/'images'/split/name
                target = output/'labels'/split/(Path(name).stem+'.txt')
                shutil.copy2(source,dest)
                lines=[]
                for line in label.read_text(encoding='utf-8-sig').splitlines():
                    if not line.strip(): continue
                    tokens=line.split(); tokens[0]=str(mapping[int(tokens[0])]); lines.append(' '.join(tokens))
                target.write_text('\n'.join(lines)+'\n',encoding='utf-8')
                assert hashlib.sha256(dest.read_bytes()).hexdigest()==r['image_sha256']
                counts.update(r['instance_counts'])
                result_records.append({'image':dest.relative_to(output).as_posix(),'label':target.relative_to(output).as_posix(),
                    'source_image':str(source),'source_label':str(label),'original_group':r['group'],'group':group,
                    'split':split,'image_sha256':r['image_sha256'],'label_sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
                source_assignment[str(source)]=split
        stats[split]={'images':sum(len(groups[g]) for g in selected),'groups':len(selected),'instances':sum(counts.values()),'class_instances':dict(counts)}
    remaining = [p for p in audit['near_cross_split_candidates'] if source_assignment[records[p['a']]['image']] != source_assignment[records[p['b']]['image']]]
    _write_data_yaml(output,KNOWN_VISUAL_CLASSES)
    assert len(result_records)==len(records)
    for field in ['group','image_sha256']:
        ownership=defaultdict(set)
        for r in result_records: ownership[r[field]].add(r['split'])
        assert all(len(s)==1 for s in ownership.values())
    result={'status':'pilot_only_not_session_independent','seed':seed,'group_rule':'D numeric ID, leading zeros ignored; conservative proxy only',
        'split_selection':'2000 seeded group permutations; all observed classes required; closest image ratio to 70/15/15; no model scores used',
        'class_names':list(KNOWN_VISUAL_CLASSES),'class_id_map':mapping,'stats':stats,'records':result_records,
        'previously_flagged_near_pairs_still_cross_split':len(remaining),
        'near_pair_scope':'Only candidates from original source split audit; not a full new-split near-duplicate audit',
        'source_export_statement':'README.roboflow.txt states no preprocessing or augmentation applied',
        'limitations':['No verified session or physical object IDs','No E4 independence established','Test is an internal pilot holdout, not final laboratory generalization evidence']}
    (output/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return result
