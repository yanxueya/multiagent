"""Common geometry and response validation for the frozen same-image comparison."""
from __future__ import annotations

import json
import math
from copy import deepcopy
import numpy as np
from scipy.optimize import linear_sum_assignment

from wastekg.perception.pure_qwen_verifier import validate_response_v3


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def parse_json_content(content):
    text = content.strip()
    if text.startswith('```json') and text.endswith('```'):
        text = text.split('\n', 1)[1][:-3].strip()
    return json.loads(text, object_pairs_hook=strict_object)


def validate_whole_response(data):
    if not isinstance(data, dict) or set(data) != {'objects'} or not isinstance(data['objects'], list):
        raise ValueError('Invalid whole-image envelope')
    for obj in data['objects']:
        if not isinstance(obj, dict) or set(obj) != {'bbox_xyxy', 'top_1_class', 'top_2_class',
                                                    'evidence_for_top_1', 'evidence_against_top_1'}:
            raise ValueError('Invalid object fields')
        validate_response_v3({k:v for k,v in obj.items() if k != 'bbox_xyxy'})
        box = obj['bbox_xyxy']
        if not isinstance(box, list) or len(box) != 4 or any(
            isinstance(v, bool) or not isinstance(v, (int,float)) or not math.isfinite(v) or not 0 <= v <= 1
            for v in box
        ) or not (box[0] < box[2] and box[1] < box[3]):
            raise ValueError('Invalid normalized box')
    return data


def whole_coordinate_sensitivity(data):
    """Disclosed secondary scoring only: uniform integer 0..1000 -> 0..1.

    No field, category, box-order or missing-object repair. The interpretation
    assumes a 1000-unit coordinate system; results are not strict compliance.
    """
    try:
        return validate_whole_response(data),False
    except (ValueError,TypeError):
        pass
    fixed=deepcopy(data)
    if not isinstance(fixed,dict) or set(fixed)!={'objects'} or not isinstance(fixed['objects'],list) or not fixed['objects']:
        raise ValueError('Not a coordinate-only failure')
    boxes=[obj.get('bbox_xyxy') if isinstance(obj,dict) else None for obj in fixed['objects']]
    if not all(isinstance(box,list) and len(box)==4 and all(type(v) is int and 0<=v<=1000 for v in box)
               and any(v>1 for v in box) for box in boxes):
        raise ValueError('No consistent integer 1000-unit coordinate system')
    for obj in fixed['objects']:obj['bbox_xyxy']=[v/1000 for v in obj['bbox_xyxy']]
    return validate_whole_response(fixed),True


def box_iou_matrix(gt_boxes, pred_boxes):
    a = np.asarray(gt_boxes, dtype=float).reshape(-1,4)
    b = np.asarray(pred_boxes, dtype=float).reshape(-1,4)
    low = np.maximum(a[:,None,:2], b[None,:,:2])
    high = np.minimum(a[:,None,2:], b[None,:,2:])
    inter = np.maximum(high-low,0).prod(axis=-1)
    aa = np.maximum(a[:,2:]-a[:,:2],0).prod(axis=-1)
    bb = np.maximum(b[:,2:]-b[:,:2],0).prod(axis=-1)
    union = aa[:,None]+bb[None,:]-inter
    return np.divide(inter,union,out=np.zeros_like(inter),where=union>0)


def match_iou(matrix, cutoff=.5):
    """Maximize cardinality first, total IoU second, using stable input indices.

    Dummy columns permit unmatched GT. A cardinality bonus greater than all
    possible IoU sums makes the lexicographic objective exact for these scores.
    SciPy's deterministic assignment receives unchanged GT/prediction order.
    """
    matrix = np.asarray(matrix,dtype=float)
    if matrix.ndim != 2:
        raise ValueError('IoU matrix must be two dimensional')
    g,p = matrix.shape
    if not g or not p:
        return []
    if not np.isfinite(matrix).all() or (matrix<0).any() or (matrix>1).any():
        raise ValueError('Invalid IoU')
    valid = matrix >= cutoff
    bonus = min(g,p)+1
    gain = np.concatenate([np.where(valid,bonus+matrix,-bonus), np.zeros((g,g))],axis=1)
    ii,jj = linear_sum_assignment(gain,maximize=True)
    return [(int(i),int(j)) for i,j in zip(ii,jj) if j<p and valid[i,j]]


def score_boxes(gt, predictions):
    pairs=match_iou(box_iou_matrix([g['bbox'] for g in gt],[p['bbox'] for p in predictions]))
    return {'D':len(predictions),'G':len(gt),'M':len(pairs),
            'T':sum(gt[g]['class_name']==predictions[p]['class_name'] for g,p in pairs),
            'pairs':[{'gt':g,'prediction':p,'correct':gt[g]['class_name']==predictions[p]['class_name']}
                     for g,p in pairs]}


def selective_counts(rows, accepts):
    a=sum(bool(r['correct']) and bool(k) for r,k in zip(rows,accepts))
    b=sum(not r['correct'] and bool(k) for r,k in zip(rows,accepts))
    c=sum(bool(r['correct']) and not k for r,k in zip(rows,accepts))
    d=sum(not r['correct'] and not k for r,k in zip(rows,accepts))
    div=lambda n,d:n/d if d else None
    return {'N':len(rows),'a':a,'b':b,'c':c,'d':d,'accepted':a+b,
            'precision':div(a,a+b),'risk':div(b,a+b),'coverage':div(a+b,len(rows)),
            'correct_retention':div(a,a+c),'wrong_interception':div(d,b+d)}
